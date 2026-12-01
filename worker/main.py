from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from worker.model_runner import runner
import os
from fastapi import FastAPI, HTTPException

app = FastAPI(title="Inference Worker", version="1.0.0")

class WorkerGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=12000)
    max_new_tokens: int = Field(default=80, ge=1, le=512)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)

@app.get("/")
async def root():
    return {"service": "inference-worker", "backend": runner.backend}

@app.get("/health")
async def health():
    return {"status": "ok", "service": "worker", "backend": runner.backend}


@app.post("/generate")
async def generate(request: WorkerGenerateRequest):
    print("\n================================")
    print("INFERENCE REQUEST RECEIVED")
    print("WORKER:", os.getenv("WORKER_ID", "Worker"))
    print("PROMPT:", request.prompt)
    print("================================\n")

    try:
        result = runner.generate(
            request.prompt,
            request.max_new_tokens,
            request.temperature,
        )
        return result

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Worker inference error: {exc}"
        )