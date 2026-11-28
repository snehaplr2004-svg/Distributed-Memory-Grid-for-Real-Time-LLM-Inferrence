import asyncio
import time
import httpx
from master.config import get_worker_urls, REQUEST_TIMEOUT_SECONDS

class WorkerRegistry:
    def __init__(self):
        self.urls = get_worker_urls()
        self._next_index = 0
        self._lock = asyncio.Lock()

    async def refresh(self) -> list[dict]:
        statuses = []
        async with httpx.AsyncClient(timeout=5.0) as client:
            async def check(url: str):
                try:
                    response = await client.get(f"{url}/health")
                    response.raise_for_status()
                    data = response.json()
                    return {
                        "url": url, "healthy": True,
                        "worker_id": data.get("worker_id", url),
                        "backend": data.get("backend", "unknown"),
                        "model_id": data.get("model_id"),
                        "checked_at": time.time()
                    }
                except Exception as exc:
                    return {"url": url, "healthy": False, "error": str(exc),
                            "checked_at": time.time()}
            statuses = await asyncio.gather(*(check(url) for url in self.urls))
        return list(statuses)

    async def choose(self) -> str:
        statuses = await self.refresh()
        healthy = [item["url"] for item in statuses if item.get("healthy")]
        if not healthy:
            raise RuntimeError("No healthy workers are available")
        async with self._lock:
            selected = healthy[self._next_index % len(healthy)]
            self._next_index += 1
        return selected

    async def generate(self, payload: dict) -> dict:
        url = await self.choose()
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.post(f"{url}/generate", json=payload)
            response.raise_for_status()
            result = response.json()
        result["worker_url"] = url
        return result

