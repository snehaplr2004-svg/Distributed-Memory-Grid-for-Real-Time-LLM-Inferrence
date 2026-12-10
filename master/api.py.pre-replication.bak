
import time

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from master.config import get_worker_urls
from master.registry import WorkerRegistry


app = FastAPI(
    title="GridCore - Master Coordinator",
    description="Central coordinator for distributed LLM inference and memory",
    version="2.0.0",
)

registry = WorkerRegistry(get_worker_urls())


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=1)
    max_new_tokens: int = Field(default=80, ge=1, le=512)
    temperature: float = Field(default=0.7, ge=0, le=2)


class MemoryStoreRequest(BaseModel):
    content: str = Field(min_length=1)
    metadata: dict = Field(default_factory=dict)


class MemorySearchRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=5, ge=1, le=50)


@app.get("/")
async def root():
    return {
        "system": "GridCore Distributed Memory Grid",
        "service": "Master Coordinator",
        "status": "running",
    }


@app.get("/health")
async def health():
    return {
        "status": "online",
        "service": "master",
        "configured_workers": len(registry.worker_urls),
    }


@app.get("/workers")
async def workers():
    results = await registry.status()

    return {
        "total_workers": len(results),
        "online_workers": sum(
            1 for worker in results
            if worker["status"] == "online"
        ),
        "workers": results,
    }


@app.post("/generate")
async def generate(request: GenerateRequest):
    started = time.perf_counter()

    try:
        result = await registry.generate(
            request.model_dump()
        )

        result["master_elapsed_ms"] = round(
            (time.perf_counter() - started) * 1000, 2
        )

        return result

    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Worker request failed: {str(exc)}",
        )


@app.post("/memory/store")
async def store_memory(request: MemoryStoreRequest):
    try:
        return await registry.store_memory(
            request.model_dump()
        )

    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Memory storage failed: {str(exc)}",
        )


@app.post("/memory/search")
async def search_memory(request: MemorySearchRequest):
    try:
        return await registry.search_memory(
            request.model_dump()
        )

    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Memory search failed: {str(exc)}",
        )


@app.get("/memory/count")
async def memory_count():
    try:
        return await registry.memory_count()

    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Memory count failed: {str(exc)}",
        )
