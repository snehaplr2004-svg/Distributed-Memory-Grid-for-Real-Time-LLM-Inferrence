import asyncio
import time
import uuid
from datetime import datetime, timezone

import httpx

from master.config import REQUEST_TIMEOUT


class WorkerRegistry:
    def __init__(self, worker_urls: list[str]):
        self.worker_urls = worker_urls
        self._next = 0
        self._lock = asyncio.Lock()

    async def choose_worker(self) -> str:
        if not self.worker_urls:
            raise RuntimeError("No workers configured. Set MASTER_WORKERS.")

        async with self._lock:
            worker = self.worker_urls[self._next % len(self.worker_urls)]
            self._next += 1
            return worker

    async def status(self) -> list[dict]:
        async def inspect(url: str) -> dict:
            started = time.perf_counter()

            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    response = await client.get(f"{url}/health")
                    response.raise_for_status()
                    payload = response.json()

                return {
                    "url": url,
                    "status": "online",
                    "backend": payload.get("backend", "unknown"),
                    "latency_ms": round(
                        (time.perf_counter() - started) * 1000, 1
                    ),
                }

            except Exception as exc:
                return {
                    "url": url,
                    "status": "offline",
                    "backend": "unknown",
                    "latency_ms": None,
                    "error": str(exc)[:160],
                }

        return await asyncio.gather(
            *(inspect(url) for url in self.worker_urls)
        )

    async def generate(self, payload: dict) -> dict:
        worker = await self.choose_worker()
        started = time.perf_counter()

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.post(
                f"{worker}/generate",
                json=payload,
            )
            response.raise_for_status()
            result = response.json()

        result["worker"] = worker
        result["elapsed_ms"] = round(
            (time.perf_counter() - started) * 1000, 1
        )

        return result

    async def store_memory(self, payload: dict) -> dict:
        if not self.worker_urls:
            raise RuntimeError("No workers configured.")

        # Generate one shared ID and timestamp for every replica.
        shared_payload = dict(payload)
        shared_payload["memory_id"] = (
            shared_payload.get("memory_id") or str(uuid.uuid4())
        )
        shared_payload["created_at"] = (
            shared_payload.get("created_at")
            or datetime.now(timezone.utc).isoformat()
        )

        async def store_on_worker(client, worker):
            response = await client.post(
                f"{worker}/memory/store",
                json=shared_payload,
            )
            response.raise_for_status()
            result = response.json()

            return {
                "worker": worker,
                "status": result.get("status", "stored"),
                "memory_id": result.get("memory_id"),
                "created_at": result.get("created_at"),
            }

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            tasks = [
                store_on_worker(client, worker)
                for worker in self.worker_urls
            ]

            outcomes = await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )

        successful_workers = []
        failed_workers = []

        for worker, outcome in zip(self.worker_urls, outcomes):
            if isinstance(outcome, Exception):
                failed_workers.append({
                    "worker": worker,
                    "error": str(outcome)[:200],
                })
            else:
                successful_workers.append(outcome)

        if not successful_workers:
            raise RuntimeError(
                "Memory replication failed on all workers."
            )

        return {
            "status": (
                "stored"
                if not failed_workers
                else "partially_stored"
            ),
            "memory_id": shared_payload["memory_id"],
            "created_at": shared_payload["created_at"],
            "replication_factor": len(self.worker_urls),
            "successful_replicas": len(successful_workers),
            "failed_replicas": len(failed_workers),
            "replicas": successful_workers,
            "errors": failed_workers,
        }

    async def search_memory(self, payload: dict) -> dict:
        if not self.worker_urls:
            raise RuntimeError("No workers configured.")

        async def search_worker(client, worker):
            response = await client.post(
                f"{worker}/memory/search",
                json=payload,
            )
            response.raise_for_status()

            result = response.json()

            return {
                "worker": worker,
                "results": result.get("results", []),
            }

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            tasks = [
                search_worker(client, worker)
                for worker in self.worker_urls
            ]

            outcomes = await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )

        unique_results = {}
        successful_workers = []
        errors = []

        for worker, outcome in zip(self.worker_urls, outcomes):
            if isinstance(outcome, Exception):
                errors.append({
                    "worker": worker,
                    "error": str(outcome)[:160],
                })
                continue

            successful_workers.append(worker)

            for memory in outcome["results"]:
                memory_id = memory.get("id")

                if not memory_id:
                    continue

                if memory_id not in unique_results:
                    unique_results[memory_id] = {
                        **memory,
                        "worker": worker,
                        "replicated_on": [worker],
                    }
                else:
                    existing = unique_results[memory_id]

                    if worker not in existing["replicated_on"]:
                        existing["replicated_on"].append(worker)

                    if memory.get("score", 0) > existing.get("score", 0):
                        existing["score"] = memory["score"]

        if not successful_workers:
            raise RuntimeError("Memory search failed on all workers.")

        all_results = list(unique_results.values())

        all_results.sort(
            key=lambda item: item.get("score", 0),
            reverse=True,
        )

        return {
            "query": payload["query"],
            "total_matches": len(all_results),
            "workers_queried": len(self.worker_urls),
            "workers_succeeded": len(successful_workers),
            "partial": len(errors) > 0,
            "results": all_results[:payload["limit"]],
            "errors": errors,
        }

    async def memory_count(self) -> dict:
        if not self.worker_urls:
            raise RuntimeError("No workers configured.")

        async def get_worker_ids(client, worker):
            response = await client.get(
                f"{worker}/memory/ids"
            )
            response.raise_for_status()
            result = response.json()

            return {
                "worker": worker,
                "total_memories": result["total_memories"],
                "memory_ids": result["memory_ids"],
            }

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            tasks = [
                get_worker_ids(client, worker)
                for worker in self.worker_urls
            ]

            outcomes = await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )

        worker_counts = []
        errors = []
        unique_ids = set()

        for worker, outcome in zip(self.worker_urls, outcomes):
            if isinstance(outcome, Exception):
                errors.append({
                    "worker": worker,
                    "error": str(outcome)[:160],
                })
            else:
                worker_counts.append({
                    "worker": outcome["worker"],
                    "total_memories": outcome["total_memories"],
                })
                unique_ids.update(outcome["memory_ids"])

        if not worker_counts:
            raise RuntimeError("Memory count failed on all workers.")

        return {
            "total_memories": len(unique_ids),
            "unique_memories": len(unique_ids),
            "total_replicas": sum(
                item["total_memories"] for item in worker_counts
            ),
            "workers_queried": len(self.worker_urls),
            "workers_succeeded": len(worker_counts),
            "partial": len(errors) > 0,
            "worker_counts": worker_counts,
            "errors": errors,
        }
