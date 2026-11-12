"""API locale du moteur (127.0.0.1 uniquement, jeton obligatoire).

Le jeton empêche une page web ouverte dans le navigateur de piloter la souris via localhost.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets

from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from handify.engine import Engine
from handify.storage.config import APP_DIR

log = logging.getLogger("api")
TOKEN = os.environ.get("HANDIFY_TOKEN") or secrets.token_urlsafe(24)
ORIGINS = ["http://localhost:1420", "http://127.0.0.1:1420", "http://tauri.localhost", "tauri://localhost"]


def build_app(engine: Engine) -> FastAPI:
    app = FastAPI(title="HANDIFY engine", docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["*"], allow_headers=["*"])

    def auth(request: Request, token: str | None = Query(default=None)):
        given = request.headers.get("x-handify-token") or token or ""
        if not secrets.compare_digest(given, TOKEN):
            raise HTTPException(401, "Jeton invalide")

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/status", dependencies=[Depends(auth)])
    def status():
        return engine.status()

    @app.post("/camera/start", dependencies=[Depends(auth)])
    def cam_start():
        if not engine.start():
            raise HTTPException(503, engine.error or "Caméra indisponible")
        return {"ok": True}

    @app.post("/camera/stop", dependencies=[Depends(auth)])
    def cam_stop():
        engine.stop()
        return {"ok": True}

    @app.post("/control/enable", dependencies=[Depends(auth)])
    def ctl_enable():
        engine.gate.enable()
        return {"enabled": True}

    @app.post("/control/stop", dependencies=[Depends(auth)])
    def ctl_stop():
        engine.gate.stop("ui")
        engine.control.lost()
        return {"enabled": False}

    @app.post("/config", dependencies=[Depends(auth)])
    def config(patch: dict):
        data = engine.config.update(patch)
        engine.apply_config()
        return data

    @app.post("/voice/toggle", dependencies=[Depends(auth)])
    def voice_toggle():
        return {"listening": engine.voice.toggle()}

    @app.post("/voice/text", dependencies=[Depends(auth)])
    def voice_text(body: dict):
        """Même traitement qu'une phrase dite (tests, saisie clavier de secours)."""
        return engine.voice.handle_text(str(body.get("text", ""))[:500])

    @app.post("/voice/handsfree", dependencies=[Depends(auth)])
    def voice_handsfree(body: dict):
        engine.config.update({"hands_free": bool(body.get("on")), "wake_required": bool(body.get("wake_required", True))})
        return {"on": engine.voice.set_hands_free(bool(body.get("on")), bool(body.get("wake_required", True)))}

    @app.post("/agent/cancel", dependencies=[Depends(auth)])
    def agent_cancel():
        if engine.voice.agent:
            engine.voice.agent.cancel()
        return {"ok": True}

    @app.post("/memory/forget", dependencies=[Depends(auth)])
    def memory_forget(body: dict):
        return {"ok": engine.voice.memory.forget(int(body.get("id", 0)))}

    @app.post("/memory/add", dependencies=[Depends(auth)])
    def memory_add(body: dict):
        return engine.voice.memory.remember(str(body.get("text", ""))[:300])

    @app.get("/cameras", dependencies=[Depends(auth)])
    def cameras():
        from handify.vision.camera import Camera
        return {"cameras": [engine.config.data["camera_index"]] if engine.running else Camera.list_cameras()}

    @app.get("/preview.mjpg", dependencies=[Depends(auth)])
    async def preview():
        async def gen():
            engine.preview_clients += 1
            try:
                while engine.running:
                    j = engine.jpeg()
                    if j:
                        yield b"--f\r\nContent-Type: image/jpeg\r\n\r\n" + j + b"\r\n"
                    await asyncio.sleep(0.08)
            finally:
                engine.preview_clients -= 1
        return StreamingResponse(gen(), media_type="multipart/x-mixed-replace; boundary=f")

    @app.websocket("/ws")
    async def ws(sock: WebSocket, token: str = ""):
        if not secrets.compare_digest(token, TOKEN):
            await sock.close(code=1008)
            return
        await sock.accept()
        try:
            while True:
                await sock.send_text(json.dumps(engine.status()))
                await asyncio.sleep(0.1)
        except (WebSocketDisconnect, RuntimeError):
            pass

    return app


def write_session(port: int) -> None:
    """Pour le mode développement : l'interface lit le port et le jeton ici."""
    APP_DIR.mkdir(parents=True, exist_ok=True)
    (APP_DIR / "session.json").write_text(json.dumps({"port": port, "token": TOKEN, "pid": os.getpid()}))
