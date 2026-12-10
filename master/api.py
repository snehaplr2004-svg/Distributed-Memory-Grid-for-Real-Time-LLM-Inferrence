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
    memory_id: str | None = None
    created_at: str | None = None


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
        "status": "ok",
        "service": "master",
        "version": "2.0.0",
    }


@app.get("/workers")
async def workers():
    return await registry.status()


@app.post("/generate")
async def generate(request: GenerateRequest):
    try:
        return await registry.generate(request.model_dump())
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/memory/store")
async def store_memory(request: MemoryStoreRequest):
    try:
        return await registry.store_memory(
            request.model_dump()
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.post("/memory/search")
async def search_memory(request: MemorySearchRequest):
    try:
        return await registry.search_memory(
            request.model_dump()
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@app.get("/memory/count")
async def memory_count():
    try:
        return await registry.memory_count()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
