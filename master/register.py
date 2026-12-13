import asyncio
import os
import time

import httpx

from master.config import (
    REQUEST_TIMEOUT,
    get_grpc_worker_addresses,
)
from master.grpc_client import GrpcWorkerClient


class WorkerRegistry:

    def __init__(self, worker_urls: list[str]):
        self.worker_urls = worker_urls
        self.grpc_worker_addresses = get_grpc_worker_addresses()

    if not available:
        raise RuntimeError("No workers configured.")
        async with self._lock:
            worker=available[self._next% len(available)]
            self._next+=1
            return worker
    try:
        client = GrpcWorkerClient(address)

        payload = await asyncio.to_thread(
            client.health
        )

        return {
            "url": address,
            "status": "online",
            "backend": payload["backend"],
            "worker_id": payload["worker_id"],
            "latency_ms": round(
                (time.perf_counter() - started) * 1000,
                1
            ),
        }

    async def inspect_http(url: str) -> dict:
        started = time.perf_counter()

        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(
                    f"{url}/health"
                )
                response.raise_for_status()
                payload = response.json()