"""Télécharge les modèles d'IA utilisés par HANDIFY dans engine/models/ (environ 155 Mo).

Usage (depuis le dossier engine) :
    .venv\\Scripts\\python.exe scripts\\download_models.py

Les modèles ne sont pas dans le dépôt git (taille). Chaque fichier est vérifié par sa taille ;
un fichier déjà présent et complet n'est pas retéléchargé.
"""
from __future__ import annotations

import sys
from pathlib import Path

import httpx

MODELS = Path(__file__).resolve().parents[1] / "models"

FILES = [
    # (chemin local, URL officielle, taille attendue en octets, licence)
    ("hand_landmarker.task",
     "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task",
     7_819_105, "Apache 2.0 (Google MediaPipe)"),
    ("silero_vad.onnx",
     "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx",
     2_327_524, "MIT (Silero)"),
    ("whisper-base/config.json", "https://huggingface.co/Systran/faster-whisper-base/resolve/main/config.json", None, "MIT (OpenAI Whisper)"),
    ("whisper-base/tokenizer.json", "https://huggingface.co/Systran/faster-whisper-base/resolve/main/tokenizer.json", None, "MIT"),
    ("whisper-base/vocabulary.txt", "https://huggingface.co/Systran/faster-whisper-base/resolve/main/vocabulary.txt", None, "MIT"),
    ("whisper-base/model.bin", "https://huggingface.co/Systran/faster-whisper-base/resolve/main/model.bin", 145_217_532, "MIT"),
]


def fetch(rel: str, url: str, size: int | None) -> bool:
    dest = MODELS / rel
    if dest.exists() and (size is None or dest.stat().st_size == size):
        print(f"  déjà présent : {rel}")
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  téléchargement : {rel}")
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        done = 0
        with open(tmp, "wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
                done += len(chunk)
                if total:
                    print(f"\r    {done * 100 // total:3d} %  ({done >> 20} / {total >> 20} Mo)", end="", flush=True)
    print()
    if size is not None and tmp.stat().st_size != size:
        tmp.unlink(missing_ok=True)
        print(f"  ERREUR : taille inattendue pour {rel}")
        return False
    tmp.replace(dest)
    return True


def main() -> int:
    print(f"Modèles dans {MODELS}")
    ok = all(fetch(rel, url, size) for rel, url, size, _lic in FILES)
    print("Terminé." if ok else "Certains fichiers n'ont pas pu être téléchargés : relancez le script.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
