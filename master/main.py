from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from master.config import get_worker_urls
from master.registry import WorkerRegistry
from master.schemas import GenerateRequest, GenerateResponse

BASE_DIR = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = BASE_DIR / "dashboard"

app = FastAPI(
    title="Distributed Memory Grid",
    description="Master coordinator for a distributed LLM inference prototype.",
    version="1.0.0",
)
registry = WorkerRegistry(get_worker_urls())
app.mount("/assets", StaticFiles(directory=str(DASHBOARD_DIR)), name="assets")

@app.get("/", include_in_schema=False)
async def dashboard():
    return FileResponse(DASHBOARD_DIR / "index.html")

@app.get("/health")
async def health():
    nodes = await registry.status()
    return {
        "status": "ok",
        "service": "master",
        "workers_total": len(nodes),
        "workers_online": sum(n["status"] == "online" for n in nodes),
    }

@app.get("/workers")
async def workers():
    return {"workers": await registry.status()}

@app.post("/generate", response_model=GenerateResponse)
async def generate(request: GenerateRequest):
    try:
        result = await registry.generate(request.model_dump())
        return result
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Inference request failed: {exc}") from exc