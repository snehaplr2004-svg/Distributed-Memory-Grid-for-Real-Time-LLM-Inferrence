
import asyncio
import time
import httpx

from master.config import REQUEST_TIMEOUT


class WorkerRegistry:

    def __init__(self, worker_urls: list[str]):
        self.worker_urls = worker_urls
        self._next = 0
        self._lock = asyncio.Lock()
        self.worker_health = {}

    async def choose_worker(self) -> str:

        if not self.worker_urls:
            raise RuntimeError(
                "No workers configured. Set MASTER_WORKERS."
            )

        async with self._lock:
            worker = self.worker_urls[
                self._next % len(self.worker_urls)
            ]

            self._next += 1

            return worker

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
