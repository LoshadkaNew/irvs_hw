import os
import time
from contextlib import asynccontextmanager, contextmanager

import psycopg2
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


def connect():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "db"),
        port=os.getenv("DB_PORT", "5432"),
        dbname=os.getenv("DB_NAME", "appdb"),
        user=os.getenv("DB_USER", "appuser"),
        password=os.environ["DB_PASSWORD"],
        connect_timeout=3,
    )


@contextmanager
def get_cursor():
    conn = connect()
    try:
        with conn:
            with conn.cursor() as cur:
                yield cur
    finally:
        conn.close()


def init_db(attempts=10, delay=2):
    for attempt in range(1, attempts + 1):
        try:
            with get_cursor() as cur:
                cur.execute("SELECT pg_advisory_xact_lock(1)")
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS items (
                        id SERIAL PRIMARY KEY,
                        name TEXT NOT NULL
                    )
                """)
            return
        except psycopg2.OperationalError:
            if attempt == attempts:
                raise
            time.sleep(delay)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(lifespan=lifespan)


class Item(BaseModel):
    name: str


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    try:
        with get_cursor() as cur:
            cur.execute("SELECT 1")
    except psycopg2.Error:
        raise HTTPException(status_code=503, detail="database unavailable")
    return {"status": "ready"}


@app.get("/items")
def list_items():
    with get_cursor() as cur:
        cur.execute("SELECT id, name FROM items ORDER BY id")
        return [{"id": r[0], "name": r[1]} for r in cur.fetchall()]


@app.post("/items", status_code=201)
def create_item(item: Item):
    with get_cursor() as cur:
        cur.execute("INSERT INTO items (name) VALUES (%s) RETURNING id", (item.name,))
        item_id = cur.fetchone()[0]
    return {"id": item_id, "name": item.name}
