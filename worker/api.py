
import json
import os
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from worker.model_runner import runner

app = FastAPI(
    title="Distributed Memory Grid - Worker",
    description="Worker node for distributed memory and LLM inference",
    version="1.1.0"
)

DB_PATH = Path(os.getenv("WORKER_DB", "worker_memory.db"))


def get_connection():
    connection = sqlite3.connect(
        DB_PATH,
        timeout=30
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout = 30000")
    return connection


def initialize_database():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                metadata TEXT,
                created_at TEXT NOT NULL
            )
        """)


initialize_database()


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=1)
    max_new_tokens: int = Field(default=80, ge=1, le=512)
    temperature: float = Field(default=0.7, ge=0, le=2)


class MemoryRequest(BaseModel):
    content: str = Field(min_length=1)
    metadata: dict = Field(default_factory=dict)
    memory_id: str | None = None
    created_at: str | None = None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=5, ge=1, le=50)


@app.get("/")
def root():
    return {
        "service": "Distributed Memory Grid Worker",
        "status": "running"
    }


@app.get("/health")
def health():
    return {
        "status": "online",
        "backend": runner.backend,
        "database": "connected",
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@app.post("/generate")
def generate(request: GenerateRequest):
    started = time.perf_counter()

    try:
        result = runner.generate(
            prompt=request.prompt,
            max_new_tokens=request.max_new_tokens,
            temperature=request.temperature
        )

        result["elapsed_ms"] = round(
            (time.perf_counter() - started) * 1000, 2
        )
        result["worker_id"] = os.getenv("WORKER_ID", "worker-1")

        return result

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Inference failed: {str(exc)}"
        )


@app.post("/memory/store")
def store_memory(request: MemoryRequest):
    memory_id = request.memory_id or str(uuid.uuid4())
    created_at = request.created_at or datetime.now(timezone.utc).isoformat()

    metadata_json = json.dumps(
        request.metadata,
        sort_keys=True
    )

    with get_connection() as connection:

        # Atomic insert: concurrent requests with the same ID
        # cannot cause a UNIQUE constraint failure.
        cursor = connection.execute(
            """
            INSERT INTO memories (id, content, metadata, created_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING
            """,
            (
                memory_id,
                request.content,
                metadata_json,
                created_at
            )
        )

        if cursor.rowcount == 1:
            return {
                "status": "stored",
                "memory_id": memory_id,
                "created_at": created_at
            }

        # The ID already exists. Check whether its data matches.
        existing = connection.execute(
            """
            SELECT id, content, metadata, created_at
            FROM memories
            WHERE id = ?
            """,
            (memory_id,)
        ).fetchone()

        if existing is None:
            raise HTTPException(
                status_code=500,
                detail="Unable to verify existing memory."
            )

        existing_metadata = json.loads(
            existing["metadata"] or "{}"
        )

        if (
            existing["content"] != request.content
            or existing_metadata != request.metadata
        ):
            raise HTTPException(
                status_code=409,
                detail="Memory ID already exists with different content or metadata."
            )

        return {
            "status": "already_exists",
            "memory_id": memory_id,
            "created_at": existing["created_at"]
        }


@app.post("/memory/search")
def search_memory(request: SearchRequest):
    query_words = set(request.query.lower().split())

    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT id, content, metadata, created_at
            FROM memories
            """
        ).fetchall()

    matches = []

    for row in rows:
        content_words = set(row["content"].lower().split())
        score = len(query_words.intersection(content_words))

        if score > 0:
            matches.append({
                "id": row["id"],
                "content": row["content"],
                "metadata": json.loads(row["metadata"] or "{}"),
                "created_at": row["created_at"],
                "score": score
            })

    matches.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return {
        "query": request.query,
        "total_matches": len(matches),
        "results": matches[:request.limit]
    }


@app.get("/memory/count")
def memory_count():
    with get_connection() as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM memories"
        ).fetchone()[0]

    return {"total_memories": count}


@app.get("/memory/ids")
def memory_ids():
    with get_connection() as connection:
        rows = connection.execute(
            "SELECT id FROM memories ORDER BY created_at"
        ).fetchall()

    return {
        "total_memories": len(rows),
        "memory_ids": [row["id"] for row in rows]
    }
