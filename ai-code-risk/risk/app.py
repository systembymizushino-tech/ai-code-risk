"""Web page and API. Checks wait in a SQLite queue and one worker process runs them, so they survive a restart.

  uvicorn risk.app:app
"""
import json, multiprocessing, os, sqlite3, time, uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

HERE = Path(__file__).parent


def database():
    db = sqlite3.connect(os.environ.get("RISK_DB", "risk.db"), timeout=10, isolation_level=None)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS checks (id TEXT PRIMARY KEY, created REAL, status TEXT, request TEXT, result TEXT)")
    return db


def work():
    from .score import check
    db = database()
    db.execute("UPDATE checks SET status='waiting' WHERE status='running'")  # left over from a crash
    while os.getppid() != 1:
        row = db.execute("UPDATE checks SET status='running' WHERE id=(SELECT id FROM checks WHERE status='waiting' "
                         "ORDER BY created LIMIT 1) RETURNING id, request").fetchall()
        if not row:
            time.sleep(0.2)
            continue
        identity, request = row[0][0], json.loads(row[0][1])
        try:
            status, result = "done", check(request["solutions"], request["entry"], request["tests"])
        except Exception as e:
            status, result = "failed", f"{type(e).__name__}: {e}"
        db.execute("UPDATE checks SET status=?, result=? WHERE id=?", (status, json.dumps(result), identity))


@asynccontextmanager
async def lifespan(_):
    database().close()
    worker = multiprocessing.get_context("spawn").Process(target=work)
    worker.start()
    yield
    worker.terminate()
    worker.join()


app = FastAPI(title="AI code risk checker", lifespan=lifespan)


class Test(BaseModel):
    args: list[Any]
    expected: Any


class Request(BaseModel):
    entry: str = Field(pattern=r"^[A-Za-z_]\w{0,99}$")
    tests: list[Test] = Field(min_length=1, max_length=100)
    solutions: list[str] = Field(min_length=1, max_length=50)


@app.post("/checks", status_code=202)
def create(request: Request):
    if any(len(s) > 50_000 for s in request.solutions):
        raise HTTPException(413, "A solution is longer than 50,000 characters")
    db, identity = database(), uuid.uuid4().hex
    db.execute("INSERT INTO checks VALUES (?, ?, 'waiting', ?, NULL)", (identity, time.time(), request.model_dump_json()))
    db.close()
    return {"id": identity}


@app.get("/checks/{identity}")
def read(identity: str):
    db = database()
    row = db.execute("SELECT status, result FROM checks WHERE id=?", (identity,)).fetchone()
    db.close()
    if not row:
        raise HTTPException(404, "No such check")
    return {"status": row[0], "result": json.loads(row[1]) if row[1] else None}


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(HERE / "index.html")
