# HTTP remains the default protocol.
self.protocol = os.getenv(
    "MASTER_PROTOCOL", "http"
).lower()

if self.protocol not in ("http", "grpc"):
    raise ValueError(
        "MASTER_PROTOCOL must be http or grpc"
    )

self._next = 0
self._lock = asyncio.Lock()

# Stores the latest known health of each worker.
self.worker_health = {}


async def choose_worker(self, workers=None) -> str:
    available = workers if workers is not None else (
        self.grpc_worker_addresses
        if self.protocol == "grpc"
        else self.worker_urls
    )

    async def status(self) -> list[dict]:
        if self.protocol == "grpc":
            async def inspect_grpc(address: str) -> dict:
                started = time.perf_counter()

                except Exception as exc:
                return {
                    "url": address,
                    "status": "offline",
                    "backend": "—",
                    "latency_ms": None,
                    "error": str(exc)[:160],
                }

        results = await asyncio.gather(
            *(
                inspect_grpc(address)
                for address in self.grpc_worker_addresses
            )
        )
self.worker_health = {
                worker["url"]: worker["status"]
                for worker in results
            }

            return results