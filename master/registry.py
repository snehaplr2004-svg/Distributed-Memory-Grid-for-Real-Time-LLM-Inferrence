
import asyncio
import time
import httpx

from master.config import (
    REQUEST_TIMEOUT,
    get_grpc_worker_addresses
)


class WorkerRegistry:

    def __init__(self, worker_urls: list[str]):

        self.worker_urls = worker_urls
        self.grpc_worker_addresses = get_grpc_worker_addresses()

        self._next = 0
        self._grpc_next = 0

        self._lock = asyncio.Lock()
        self.worker_health = {}

    # HTTP worker selection
    async def choose_worker(self) -> str:

        if not self.worker_urls:
            raise RuntimeError(
                "No HTTP workers configured. Set MASTER_WORKERS."
            )

        async with self._lock:

            worker = self.worker_urls[
                self._next % len(self.worker_urls)
            ]

            self._next += 1

            return worker

    # gRPC worker selection
    async def choose_grpc_worker(self) -> str:

        if not self.grpc_worker_addresses:
            raise RuntimeError(
                "No gRPC workers configured. Set GRPC_WORKERS."
            )

        async with self._lock:

            worker = self.grpc_worker_addresses[
                self._grpc_next % len(self.grpc_worker_addresses)
            ]

            self._grpc_next += 1

            return worker

    # HTTP worker health status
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

                return {
                    "url": url,
                    "status": "online",
                    "backend": payload.get(
                        "backend", "unknown"
                    ),
                    "latency_ms": round(
                        (time.perf_counter() - started) * 1000,
                        1
                    )
                }

            except Exception as exc:

                return {
                    "url": url,
                    "status": "offline",
                    "backend": "unknown",
                    "latency_ms": None,
                    "error": str(exc)[:160]
                }

        results = await asyncio.gather(
            *(inspect(url) for url in self.worker_urls)
        )

        self.worker_health = {
            worker["url"]: worker["status"]
            for worker in results
        }

        return results

    # HTTP inference
    async def generate(self, payload: dict) -> dict:

        worker = await self.choose_worker()

        started = time.perf_counter()

        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT
        ) as client:

            response = await client.post(
                f"{worker}/generate",
                json=payload
            )

            response.raise_for_status()

            result = response.json()

        result["worker"] = worker

        result["elapsed_ms"] = round(
            (time.perf_counter() - started) * 1000,
            1
        )

        return result

    # gRPC inference

    async def generate_grpc(self, prompt: str) -> dict:

        if not self.grpc_worker_addresses:
            raise RuntimeError("No gRPC workers configured.")

        max_retries = min(
            len(self.grpc_worker_addresses),
            3
        )

        last_error = None

        for attempt in range(max_retries):

            worker = await self.choose_grpc_worker()
            started = time.perf_counter()

            from master.grpc_client import GRPCWorkerClient

            client = GRPCWorkerClient(worker)

            try:
                result = await asyncio.to_thread(
                    client.generate,
                    prompt
                )

                result["worker"] = worker
                result["elapsed_ms"] = round(
                    (time.perf_counter() - started) * 1000,
                    1
                )

                return result

            except Exception as exc:
                last_error = exc

            finally:
                await asyncio.to_thread(client.close)

        raise RuntimeError(
            f"All gRPC worker attempts failed: {last_error}"
        )




    # Register HTTP worker
    async def register_worker(self, worker_url: str):

        worker_url = worker_url.strip().rstrip("/")

        if not worker_url:
            raise ValueError("Worker URL cannot be empty")

        async with self._lock:

            if worker_url not in self.worker_urls:

                self.worker_urls.append(worker_url)
                self.worker_health[worker_url] = "unknown"

        return {
            "message": "Worker registered successfully",
            "worker": worker_url
        }

    # Unregister HTTP worker
    async def unregister_worker(self, worker_url: str):

        worker_url = worker_url.strip().rstrip("/")

        async with self._lock:

            if worker_url not in self.worker_urls:
                return False

            self.worker_urls.remove(worker_url)
            self.worker_health.pop(worker_url, None)

        return True
