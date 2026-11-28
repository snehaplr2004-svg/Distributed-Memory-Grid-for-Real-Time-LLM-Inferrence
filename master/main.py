import asyncio
import time
import httpx
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from master.registry import WorkerRegistry
from master.schemas import GenerateRequest, GenerateResponse

app = FastAPI(title="Distributed Memory Grid - Master", version="1.0.0")
registry = WorkerRegistry()

@app.get("/")
async def root():
    return {"service": "distributed-llm-master", "docs": "/docs"}

@app.get("/health")
async def health():
    statuses = await registry.refresh()
    healthy = sum(1 for item in statuses if item.get("healthy"))
    return {"status": "ok" if healthy else "degraded",
            "healthy_workers": healthy, "total_workers": len(statuses),
            "workers": statuses}

@app.get("/workers")
async def workers():
    return {"workers": await registry.refresh()}

@app.post("/generate", response_model=GenerateResponse)
async def generate(request: GenerateRequest):
    started = time.perf_counter()
    try:
        result = await registry.generate(request.model_dump())
        return GenerateResponse(
            worker_id=result.get("worker_id", "unknown"),
            generated_text=result["generated_text"],
            elapsed_seconds=round(time.perf_counter() - started, 4)
        )
    except (RuntimeError, httpx.HTTPError, KeyError) as exc:
        raise HTTPException(status_code=503, detail=f"Inference unavailable: {exc}")

@app.websocket("/ws/generate")
async def websocket_generate(websocket: WebSocket):
    await websocket.accept()
    try:
        raw = await websocket.receive_text()
        try:
            request = GenerateRequest.model_validate_json(raw)
        except Exception as exc:
            await websocket.send_json({"type": "error", "message": str(exc)})
            await websocket.close(code=1008)
            return
        try:
            result = await registry.generate(request.model_dump())
            output = result["generated_text"]
            for index in range(0, len(output), 24):
                await websocket.send_json({
                    "type": "chunk", "text": output[index:index + 24],
                    "worker_id": result.get("worker_id", "unknown")
                })
                await asyncio.sleep(0)
            await websocket.send_json({"type": "done"})
        except Exception as exc:
            await websocket.send_json({"type": "error", "message": str(exc)})
    except WebSocketDisconnect:
        pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass