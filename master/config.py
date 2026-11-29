import os

def get_worker_urls() -> list[str]:
    raw = os.getenv("MASTER_WORKERS", "http://127.0.0.1:8001")
    return [item.strip().rstrip("/") for item in raw.split(",") if item.strip()]

REQUEST_TIMEOUT = float(os.getenv("REQUEST_TIMEOUT", "120"))