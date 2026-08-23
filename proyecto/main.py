"""
La Última Silla — backend del juego.
FastAPI + WebSockets. Una sola partida por proceso, persistida en SQLite
(rooms.db, clave fija "default") para que sobreviva reinicios del servidor.
Ejecutar con: uvicorn main:app --host 0.0.0.0 --port 8000
"""
import inspect

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

import db
from game import ACTIONS, GameState

SAVE_KEY = "default"

app = FastAPI(title="La Última Silla")

game = GameState()


class ConnectionManager:
    def __init__(self):
        self.connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.connections.append(ws)
        await ws.send_json({"type": "state", "data": game.to_dict()})

    def disconnect(self, ws: WebSocket):
        if ws in self.connections:
            self.connections.remove(ws)

    async def broadcast(self):
        dead = []
        payload = {"type": "state", "data": game.to_dict()}
        for ws in self.connections:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()


class Ctx:
    """Contexto pasado a cada acción; el timer lo usa para transmitir cada tick."""
    async def on_tick(self):
        await manager.broadcast()


ctx = Ctx()


async def persist():
    await db.save_room(SAVE_KEY, game.to_persist_dict())


@app.on_event("startup")
async def load_state():
    saved = await db.load_all_rooms()
    data = saved.get(SAVE_KEY)
    if data:
        loaded = GameState.from_dict(data)
        game.__dict__.update(loaded.__dict__)


# ---------------------------------------------------------------------------
# Rutas
# ---------------------------------------------------------------------------

app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def root():
    return FileResponse("static/player.html")


@app.get("/screen")
async def screen_page():
    return FileResponse("static/screen.html")


@app.get("/host")
async def host_page():
    return FileResponse("static/host.html")


@app.get("/api/state")
async def api_state():
    return JSONResponse(game.to_dict())


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            msg = await ws.receive_json()
            action = msg.get("action")
            data = msg.get("data", {})
            fn = ACTIONS.get(action)
            if not fn:
                continue
            result = fn(game, data, ctx)
            if inspect.isawaitable(result):
                result = await result
            if action == "join_player" and result:
                await ws.send_json({"type": "joined", "player_id": result})
            await persist()
            await manager.broadcast()
    except WebSocketDisconnect:
        manager.disconnect(ws)
