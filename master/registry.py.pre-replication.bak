
import asyncio
import time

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
        # Distribute each new memory to one worker.
        worker = await self.choose_worker()

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            response = await client.post(
                f"{worker}/memory/store",
                json=payload,
            )
            response.raise_for_status()
            result = response.json()

        result["worker"] = worker
        return result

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

            for memory in result.get("results", []):
                memory["worker"] = worker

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

        all_results = []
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
            all_results.extend(outcome["results"])

        if not successful_workers:
            raise RuntimeError("Memory search failed on all workers.")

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

        async def count_worker(client, worker):
            response = await client.get(
                f"{worker}/memory/count"
            )
            response.raise_for_status()
            result = response.json()

            return {
                "worker": worker,
                "total_memories": result["total_memories"],
            }

        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT) as client:
            tasks = [
                count_worker(client, worker)
                for worker in self.worker_urls
            ]

            outcomes = await asyncio.gather(
                *tasks,
                return_exceptions=True,
            )

        worker_counts = []
        errors = []

        for worker, outcome in zip(self.worker_urls, outcomes):
            if isinstance(outcome, Exception):
                errors.append({
                    "worker": worker,
                    "error": str(outcome)[:160],
                })
            else:
                worker_counts.append(outcome)

        if not worker_counts:
            raise RuntimeError("Memory count failed on all workers.")

        total = sum(
            item["total_memories"] for item in worker_counts
        )

        return {
            "total_memories": total,
            "workers_queried": len(self.worker_urls),
            "workers_succeeded": len(worker_counts),
            "partial": len(errors) > 0,
            "worker_counts": worker_counts,
            "errors": errors,
        }
