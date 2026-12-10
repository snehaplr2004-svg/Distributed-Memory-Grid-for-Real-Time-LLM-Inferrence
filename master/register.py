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