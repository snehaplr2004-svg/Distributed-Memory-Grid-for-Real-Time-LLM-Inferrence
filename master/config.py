
import os

def get_worker_urls() -> list[str]:
    raw = os.getenv(
        "MASTER_WORKERS",
        "http://127.0.0.1:8001"
    )

    return [
        item.strip().rstrip("/")
        for item in raw.split(",")
        if item.strip()
    ]


def get_grpc_worker_addresses() -> list[str]:
    raw = os.getenv(
        "GRPC_WORKERS",
        "localhost:50051"
    )

    return [
        item.strip()
        for item in raw.split(",")
        if item.strip()
    ]


REQUEST_TIMEOUT = float(
    os.getenv("REQUEST_TIMEOUT", "120")
)

GRPC_TIMEOUT = float(
    os.getenv("GRPC_TIMEOUT", "30")
)

MAX_WORKER_RETRIES = int(
    os.getenv("MAX_WORKER_RETRIES", "3")
)
