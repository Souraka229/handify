"""Point d'entrée : python -m handify [--port 8765]"""
from __future__ import annotations

import argparse
import logging
import socket
import sys

import uvicorn

from handify.storage.config import APP_DIR


def _watch_parent(engine) -> None:
    """Si l'application de bureau disparaît (crash, arrêt brutal), le moteur coupe tout et s'arrête."""
    import os
    import threading
    import time

    import psutil
    ppid = int(os.environ.get("HANDIFY_PARENT_PID", "0") or 0)
    if not ppid:
        return

    def run():
        while True:
            time.sleep(1.5)
            if not psutil.pid_exists(ppid):
                logging.getLogger("main").warning("application parente %s disparue : arrêt du moteur", ppid)
                engine.gate.stop("parent_gone")
                engine.stop()
                os._exit(0)
    threading.Thread(target=run, name="parent-watch", daemon=True).start()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    APP_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(APP_DIR / "engine.log", encoding="utf-8"), logging.StreamHandler()])

    with socket.socket() as s:  # une seule instance
        if s.connect_ex(("127.0.0.1", a.port)) == 0:
            print(f"HANDIFY tourne déjà sur le port {a.port}", file=sys.stderr)
            return 2

    from handify.api.server import build_app, write_session
    from handify.engine import Engine
    from handify.windows.hotkey import EmergencyHotkey

    engine = Engine()
    hk = EmergencyHotkey(lambda: (engine.gate.stop("hotkey"), engine.control.lost()), on_talk=engine.voice.toggle)
    hk.start()
    _watch_parent(engine)
    write_session(a.port)
    try:
        uvicorn.run(build_app(engine), host="127.0.0.1", port=a.port, log_level="warning")
    finally:
        engine.stop()
        hk.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
