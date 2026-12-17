
import asyncio
import json
import os
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

from master.config import REQUEST_TIMEOUT


RECOVERY_DB = Path(
    os.getenv("MASTER_RECOVERY_DB", "master_recovery.db")
)

RECOVERY_INTERVAL = float(
    os.getenv("RECOVERY_INTERVAL", "10")
)


class WorkerRegistry:
    def __init__(self, worker_urls: list[str]):
        self.worker_urls = worker_urls
        self._next = 0
        self._lock = asyncio.Lock()
        self._recovery_lock = asyncio.Lock()

        # Worker performance metrics
        self._metrics_lock = asyncio.Lock()
        self._worker_active = {
            worker: 0 for worker in worker_urls
        }
        self._worker_latency_ms = {
            worker: None for worker in worker_urls
        }
        self._worker_failures = {
            worker: 0 for worker in worker_urls
        }

        self.initialize_recovery_database()

    # ---------------------------------------------------------
    # Persistent replica recovery queue
    # ---------------------------------------------------------

    def get_recovery_connection(self):
        connection = sqlite3.connect(
            RECOVERY_DB,
            timeout=30
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    def initialize_recovery_database(self):
        with self.get_recovery_connection() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS pending_replications (
                    memory_id TEXT NOT NULL,
                    worker_url TEXT NOT NULL,
                    content TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (memory_id, worker_url)
                )
            """)

    def queue_failed_replication(
        self,
        worker: str,
        payload: dict,
        error: str
    ):
        now = datetime.now(timezone.utc).isoformat()

        with self.get_recovery_connection() as connection:
            connection.execute("""
                INSERT INTO pending_replications (
                    memory_id,
                    worker_url,
                    content,
                    metadata,
                    created_at,
                    attempts,
                    last_error,
                    updated_at
                )
                VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                ON CONFLICT(memory_id, worker_url)
                DO UPDATE SET
                    content = excluded.content,
                    metadata = excluded.metadata,
                    created_at = excluded.created_at,
                    last_error = excluded.last_error,
                    updated_at = excluded.updated_at
            """, (
                payload["memory_id"],
                worker,
                payload["content"],
                json.dumps(payload.get("metadata", {}), sort_keys=True),
                payload["created_at"],
                error[:500],
                now
            ))

    def mark_replica_success(self, memory_id: str, worker: str):
        with self.get_recovery_connection() as connection:
            connection.execute("""
                DELETE FROM pending_replications
                WHERE memory_id = ? AND worker_url = ?
            """, (memory_id, worker))

    def get_pending_replications(self):
        with self.get_recovery_connection() as connection:
            rows = connection.execute("""
                SELECT *
                FROM pending_replications
                ORDER BY updated_at ASC
            """).fetchall()

        return [dict(row) for row in rows]

    def update_recovery_failure(
        self,
        memory_id: str,
        worker: str,
        error: str
    ):
        now = datetime.now(timezone.utc).isoformat()

        with self.get_recovery_connection() as connection:
            connection.execute("""
                UPDATE pending_replications
                SET attempts = attempts + 1,
                    last_error = ?,
                    updated_at = ?
                WHERE memory_id = ? AND worker_url = ?
            """, (error[:500], now, memory_id, worker))

    # ---------------------------------------------------------
    # Intelligent worker selection
    # ---------------------------------------------------------

    async def choose_worker(
        self,
        excluded_workers: set[str] | None = None
    ) -> str:

        if not self.worker_urls:
            raise RuntimeError("No workers configured. Set MASTER_WORKERS.")

        excluded_workers = excluded_workers or set()

        worker_statuses = await self.status()

        candidates = [
            item for item in worker_statuses
            if item["status"] == "online"
            and item["url"] not in excluded_workers
        ]

        if not candidates:
            raise RuntimeError(
                "No healthy workers are currently available."
            )

        async with self._metrics_lock:

            def worker_score(item):
                worker = item["url"]
                active = self._worker_active.get(worker, 0)
                latency = self._worker_latency_ms.get(worker)

                if latency is None:
                    latency = item.get("latency_ms") or 1000.0

                return (active * 1000.0) + latency

            candidates.sort(key=worker_score)

            best_score = worker_score(candidates[0])

            tied = [
                item for item in candidates
                if worker_score(item) == best_score
            ]

            if len(tied) > 1:
                async with self._lock:
                    selected = tied[
                        self._next % len(tied)
                    ]
                    self._next += 1
                    return selected["url"]

            return candidates[0]["url"]

    async def _start_worker_request(self, worker: str):
        async with self._metrics_lock:
            self._worker_active[worker] = (
                self._worker_active.get(worker, 0) + 1
            )

    async def _finish_worker_request(
        self,
        worker: str,
        elapsed_ms: float,
        succeeded: bool
    ):
        async with self._metrics_lock:

            self._worker_active[worker] = max(
                0,
                self._worker_active.get(worker, 1) - 1
            )

            previous = self._worker_latency_ms.get(worker)

            if previous is None:
                self._worker_latency_ms[worker] = elapsed_ms
            else:
                self._worker_latency_ms[worker] = (
                    previous * 0.7
                    + elapsed_ms * 0.3
                )

            if succeeded:
                self._worker_failures[worker] = 0
            else:
                self._worker_failures[worker] = (
                    self._worker_failures.get(worker, 0) + 1
                )

    # ---------------------------------------------------------
    # Worker health monitoring
    # ---------------------------------------------------------

    async def status(self) -> list[dict]:

        async def inspect(url: str) -> dict:
            started = time.perf_counter()

            try:
                async with httpx.AsyncClient(timeout=3.0) as client:
                    response = await client.get(
                        f"{url}/health"
                    )
                    response.raise_for_status()
                    payload = response.json()

                health_latency = round(
                    (time.perf_counter() - started) * 1000,
                    1
                )

                async with self._metrics_lock:
                    active = self._worker_active.get(url, 0)
                    average_latency = self._worker_latency_ms.get(url)
                    failures = self._worker_failures.get(url, 0)

                return {
                    "url": url,
                    "status": "online",
                    "backend": payload.get("backend", "unknown"),
                    "latency_ms": health_latency,
                    "active_requests": active,
                    "average_inference_latency_ms": (
                        round(average_latency, 1)
                        if average_latency is not None else None
                    ),
                    "consecutive_failures": failures
                }

            except Exception as exc:
                async with self._metrics_lock:
                    active = self._worker_active.get(url, 0)
                    average_latency = self._worker_latency_ms.get(url)
                    failures = self._worker_failures.get(url, 0)

                return {
                    "url": url,
                    "status": "offline",
                    "backend": "unknown",
                    "latency_ms": None,
                    "active_requests": active,
                    "average_inference_latency_ms": (
                        round(average_latency, 1)
                        if average_latency is not None else None
                    ),
                    "consecutive_failures": failures,
                    "error": str(exc)[:160]
                }

        return await asyncio.gather(
            *(inspect(url) for url in self.worker_urls)
        )

    # ---------------------------------------------------------
    # Generation with load balancing and failover
    # ---------------------------------------------------------

    async def generate(self, payload: dict) -> dict:
        attempted_workers = []
        errors = []

        for _ in range(len(self.worker_urls)):

            worker = await self.choose_worker(
                excluded_workers=set(attempted_workers)
            )

            attempted_workers.append(worker)

            started = time.perf_counter()

            await self._start_worker_request(worker)

            try:
                async with httpx.AsyncClient(
                    timeout=REQUEST_TIMEOUT
                ) as client:

                    response = await client.post(
                        f"{worker}/generate",
                        json=payload
                    )

                    response.raise_for_status()
                    result = response.json()

                elapsed_ms = round(
                    (time.perf_counter() - started) * 1000,
                    1
                )

                await self._finish_worker_request(
                    worker,
                    elapsed_ms,
                    succeeded=True
                )

                result["worker"] = worker
                result["elapsed_ms"] = elapsed_ms
                result["attempted_workers"] = attempted_workers
                result["failover_used"] = (
                    len(attempted_workers) > 1
                )

                return result

            except Exception as exc:

                elapsed_ms = round(
                    (time.perf_counter() - started) * 1000,
                    1
                )

                await self._finish_worker_request(
                    worker,
                    elapsed_ms,
                    succeeded=False
                )

                errors.append({
                    "worker": worker,
                    "error": str(exc)[:200]
                })

        raise RuntimeError(
            "Generation failed on all available workers: "
            + json.dumps(errors)
        )

    # ---------------------------------------------------------
    # Replicated memory storage
    # ---------------------------------------------------------

    async def store_memory(self, payload: dict) -> dict:

        if not self.worker_urls:
            raise RuntimeError("No workers configured.")

        shared_payload = dict(payload)

        shared_payload["memory_id"] = (
            shared_payload.get("memory_id")
            or str(uuid.uuid4())
        )

        shared_payload["created_at"] = (
            shared_payload.get("created_at")
            or datetime.now(timezone.utc).isoformat()
        )

        async def store_on_worker(client, worker):

            response = await client.post(
                f"{worker}/memory/store",
                json=shared_payload
            )

            response.raise_for_status()
            result = response.json()

            return {
                "worker": worker,
                "status": result.get("status", "stored"),
                "memory_id": result.get("memory_id"),
                "created_at": result.get("created_at")
            }

        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT
        ) as client:

            tasks = [
                store_on_worker(client, worker)
                for worker in self.worker_urls
            ]

            outcomes = await asyncio.gather(
                *tasks,
                return_exceptions=True
            )

        successful_workers = []
        failed_workers = []

        for worker, outcome in zip(
            self.worker_urls,
            outcomes
        ):

            if isinstance(outcome, Exception):

                error = str(outcome)[:200]

                self.queue_failed_replication(
                    worker,
                    shared_payload,
                    error
                )

                failed_workers.append({
                    "worker": worker,
                    "error": error
                })

            else:

                self.mark_replica_success(
                    shared_payload["memory_id"],
                    worker
                )

                successful_workers.append(outcome)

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
            "errors": failed_workers
        }

    # ---------------------------------------------------------
    # Automatic replica recovery
    # ---------------------------------------------------------

    async def retry_pending_replications(self) -> dict:

        if self._recovery_lock.locked():
            return {
                "status": "already_running",
                "processed": 0,
                "recovered": 0,
                "failed": 0
            }

        async with self._recovery_lock:

            pending = self.get_pending_replications()

            if not pending:
                return {
                    "status": "idle",
                    "processed": 0,
                    "recovered": 0,
                    "failed": 0
                }

            recovered = 0
            failed = 0

            async with httpx.AsyncClient(
                timeout=REQUEST_TIMEOUT
            ) as client:

                async def retry_one(item):
                    nonlocal recovered, failed

                    payload = {
                        "memory_id": item["memory_id"],
                        "content": item["content"],
                        "metadata": json.loads(item["metadata"]),
                        "created_at": item["created_at"]
                    }

                    try:
                        response = await client.post(
                            f"{item['worker_url']}/memory/store",
                            json=payload
                        )

                        response.raise_for_status()

                        self.mark_replica_success(
                            item["memory_id"],
                            item["worker_url"]
                        )

                        recovered += 1

                    except Exception as exc:

                        self.update_recovery_failure(
                            item["memory_id"],
                            item["worker_url"],
                            str(exc)
                        )

                        failed += 1

                await asyncio.gather(
                    *(retry_one(item) for item in pending)
                )

            return {
                "status": "completed",
                "processed": len(pending),
                "recovered": recovered,
                "failed": failed,
                "remaining": len(
                    self.get_pending_replications()
                )
            }

    async def recovery_loop(self):

        while True:

            try:
                await self.retry_pending_replications()

            except Exception as exc:
                print(f"Recovery loop error: {exc}")

            await asyncio.sleep(RECOVERY_INTERVAL)

    def recovery_status(self) -> dict:

        pending = self.get_pending_replications()

        return {
            "pending_replications": len(pending),
            "database": str(RECOVERY_DB),
            "items": [
                {
                    "memory_id": item["memory_id"],
                    "worker": item["worker_url"],
                    "attempts": item["attempts"],
                    "last_error": item["last_error"]
                }
                for item in pending
            ]
        }

    # ---------------------------------------------------------
    # Distributed memory search
    # ---------------------------------------------------------

    async def search_memory(self, payload: dict) -> dict:

        if not self.worker_urls:
            raise RuntimeError("No workers configured.")

        async def search_worker(client, worker):

            response = await client.post(
                f"{worker}/memory/search",
                json=payload
            )

            response.raise_for_status()
            result = response.json()

            return {
                "worker": worker,
                "results": result.get("results", [])
            }

        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT
        ) as client:

            tasks = [
                search_worker(client, worker)
                for worker in self.worker_urls
            ]

            outcomes = await asyncio.gather(
                *tasks,
                return_exceptions=True
            )

        unique_results = {}
        successful_workers = []
        errors = []

        for worker, outcome in zip(
            self.worker_urls,
            outcomes
        ):

            if isinstance(outcome, Exception):

                errors.append({
                    "worker": worker,
                    "error": str(outcome)[:160]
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
                        "replicated_on": [worker]
                    }

                else:

                    existing = unique_results[memory_id]

                    if worker not in existing["replicated_on"]:
                        existing["replicated_on"].append(worker)

                    if memory.get("score", 0) > existing.get("score", 0):
                        existing["score"] = memory["score"]

        if not successful_workers:
            raise RuntimeError(
                "Memory search failed on all workers."
            )

        all_results = list(unique_results.values())

        all_results.sort(
            key=lambda item: item.get("score", 0),
            reverse=True
        )

        return {
            "query": payload["query"],
            "total_matches": len(all_results),
            "workers_queried": len(self.worker_urls),
            "workers_succeeded": len(successful_workers),
            "partial": len(errors) > 0,
            "results": all_results[:payload["limit"]],
            "errors": errors
        }

    # ---------------------------------------------------------
    # Distributed memory count
    # ---------------------------------------------------------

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
                "memory_ids": result["memory_ids"]
            }

        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT
        ) as client:

            tasks = [
                get_worker_ids(client, worker)
                for worker in self.worker_urls
            ]

            outcomes = await asyncio.gather(
                *tasks,
                return_exceptions=True
            )

        worker_counts = []
        errors = []
        unique_ids = set()

        for worker, outcome in zip(
            self.worker_urls,
            outcomes
        ):

            if isinstance(outcome, Exception):

                errors.append({
                    "worker": worker,
                    "error": str(outcome)[:160]
                })

            else:

                worker_counts.append({
                    "worker": outcome["worker"],
                    "total_memories": outcome["total_memories"]
                })

                unique_ids.update(outcome["memory_ids"])

        if not worker_counts:
            raise RuntimeError(
                "Memory count failed on all workers."
            )

        return {
            "total_memories": len(unique_ids),
            "unique_memories": len(unique_ids),
            "total_replicas": sum(
                item["total_memories"]
                for item in worker_counts
            ),
            "workers_queried": len(self.worker_urls),
            "workers_succeeded": len(worker_counts),
            "partial": len(errors) > 0,
            "worker_counts": worker_counts,
            "errors": errors
        }
