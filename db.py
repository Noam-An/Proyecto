"""Persistencia de salas en SQLite. Guarda el estado completo como JSON."""
import asyncio
import json
import sqlite3
import threading
import time
from pathlib import Path

DB_PATH = Path(__file__).parent / "rooms.db"

_lock = threading.Lock()
_conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
_conn.execute(
    """CREATE TABLE IF NOT EXISTS rooms (
        code TEXT PRIMARY KEY,
        data TEXT NOT NULL,
        updated_at REAL NOT NULL
    )"""
)
_conn.commit()


def _save_sync(code: str, data: dict):
    with _lock:
        _conn.execute(
            "INSERT INTO rooms(code, data, updated_at) VALUES (?,?,?) "
            "ON CONFLICT(code) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
            (code, json.dumps(data), time.time()),
        )
        _conn.commit()


def _delete_sync(code: str):
    with _lock:
        _conn.execute("DELETE FROM rooms WHERE code=?", (code,))
        _conn.commit()


def _load_all_sync() -> dict:
    with _lock:
        cur = _conn.execute("SELECT code, data FROM rooms")
        return {row[0]: json.loads(row[1]) for row in cur.fetchall()}


async def save_room(code: str, data: dict):
    await asyncio.to_thread(_save_sync, code, data)


async def delete_room(code: str):
    await asyncio.to_thread(_delete_sync, code)


async def load_all_rooms() -> dict:
    return await asyncio.to_thread(_load_all_sync)
