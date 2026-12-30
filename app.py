import argparse
import os
import sqlite3
import tempfile
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

import assistant
import database as db

folder = tempfile.TemporaryDirectory()
sources = {"Retail demo": Path(folder.name) / "demo.db"}
db.demo(sources["Retail demo"])
app = FastAPI(title="QueryPilot")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method == "POST" and (
        request.headers.get("origin") not in (None, str(request.base_url).rstrip("/"))
        or "application/json" not in request.headers.get("content-type", "")
    ):
        return JSONResponse({"detail": "Use the local dashboard."}, 403)
    return await call_next(request)


@app.exception_handler(sqlite3.Error)
@app.exception_handler(ValueError)
async def issue(request, exc):
    return JSONResponse({"detail": str(exc)}, 400)


class Query(BaseModel):
    source: str = "Retail demo"
    sql: str = Field("", max_length=12000)
    question: str = Field("", max_length=600)
    model: str = Field("", max_length=120)
    limit: int = Field(500, ge=1, le=1000)


def source(q):
    if q.source not in sources:
        raise HTTPException(404, "Unknown database")
    return sources[q.source]


@app.get("/api/sources")
def databases():
    return {name: db.schema(path) for name, path in sources.items()}


@app.post("/api/generate")
def generate(q: Query):
    path = source(q)
    if not q.question.strip():
        raise ValueError("Enter a question.")
    if not q.model and q.source != "Retail demo":
        raise ValueError("Choose Ollama for external data or enter SQL manually.")
    feedback = ""
    for attempt in range(2):
        sql = (
            assistant.ollama(q.question, db.schema(path), q.model, feedback)
            if q.model
            else assistant.local(q.question)
        )
        try:
            db.execute(path, sql, plan=True)
            return {"sql": sql, "repaired": bool(attempt)}
        except (sqlite3.Error, ValueError) as exc:
            if not q.model or attempt:
                raise
            feedback = f"{sql[:2000]}: {exc}"


@app.post("/api/run")
def run(q: Query):
    return db.execute(source(q), q.sql, q.limit)


@app.post("/api/plan")
def plan(q: Query):
    return db.execute(source(q), q.sql, plan=True)


app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True))

if __name__ == "__main__":
    import uvicorn

    p = argparse.ArgumentParser()
    p.add_argument("--db", type=Path)
    args = p.parse_args()
    if args.db:
        db.schema(args.db)
        sources["SQLite · " + args.db.name] = args.db
    if os.getenv("QP_POSTGRES"):
        dest = Path(folder.name) / "snapshot.db"
        db.snapshot(
            dest,
            os.environ["QP_POSTGRES"],
            [s.strip() for s in os.getenv("QP_TABLES", "").split(",") if s.strip()],
        )
        sources["PostgreSQL snapshot"] = dest
    uvicorn.run(app, host="127.0.0.1", port=8001)
