"""Transcription : Groq (whisper-large-v3-turbo) en priorité, Whisper base local si pas de réseau.

La clé Groq est lue dans le Gestionnaire d'identifiants Windows (service « handify »),
jamais dans un fichier. L'audio part chez Groq le temps de la transcription, rien n'est
conservé localement.
"""
from __future__ import annotations

import io
import logging
import time
import wave
from dataclasses import dataclass
from pathlib import Path

import numpy as np

log = logging.getLogger("voice.stt")
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3"  # mesuré : plus juste que turbo en français (« Écrit… », « Nouvel onglet »), même latence
# Vocabulaire des commandes : oriente Whisper (« nouvel onglet » et non « Nouvelle Honglei »)
PROMPT = {"fr": "Clic, double-clic, clic droit, nouvel onglet, copie, colle, annule, descends, écris, ouvre, stop.",
          "en": "Click, double click, right click, new tab, copy, paste, undo, scroll down, type, open, stop."}
LOCAL_MODEL = Path(__file__).resolve().parents[2] / "models" / "whisper-base"


def groq_key() -> str | None:
    try:
        import keyring
        return keyring.get_password("handify", "groq_api_key")
    except Exception:  # noqa: BLE001
        return None


def to_wav(audio: np.ndarray, sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def normalize(audio: np.ndarray, target: float = 0.5) -> np.ndarray:
    """Remonte une voix faible (micro loin) sans saturer : crête ramenée à 0,5."""
    peak = float(np.abs(audio).max()) if audio.size else 0.0
    if peak < 1e-4:
        return audio
    return (audio * min(target / peak, 8.0)).astype(np.float32)


@dataclass
class Transcript:
    text: str
    lang: str
    source: str      # "groq" ou "local"
    seconds: float
    logprob: float = 0.0     # confiance moyenne de Whisper (plus bas = plus douteux)
    no_speech: float = 0.0   # probabilité que ce ne soit pas de la parole

    @property
    def doubtful(self) -> bool:
        """Charabia probable (bruit, voix lointaine, TV) : mieux vaut ne rien faire."""
        return self.no_speech > 0.5 or self.logprob < -0.85


class STT:
    def __init__(self, language: str = "fr"):
        self.language = language  # "fr", "en" ou "auto"
        self._local = None
        self.groq_off_until = 0.0  # après un refus réseau, on ne réessaie Groq qu'au bout d'une minute
        self.groq_error: str | None = None

    def transcribe(self, audio: np.ndarray) -> Transcript:
        t0 = time.time()
        key = groq_key()
        if key and time.time() >= self.groq_off_until:
            try:
                tr = self._groq(audio, key, t0)
                self.groq_error = None
                return tr
            except Exception as e:  # noqa: BLE001
                body = getattr(getattr(e, "response", None), "text", "") or str(e)
                self.groq_error = "Accès refusé par Groq depuis ce réseau (VPN ?)" if "Access denied" in body else f"Groq : {body[:120]}"
                self.groq_off_until = time.time() + 60
                log.warning("Groq indisponible (%s) : transcription locale", self.groq_error)
        return self._local_stt(audio, t0)

    def _groq(self, audio: np.ndarray, key: str, t0: float) -> Transcript:
        import httpx
        data = {"model": GROQ_MODEL, "response_format": "verbose_json", "temperature": "0"}
        if self.language != "auto":
            data["language"] = self.language  # pas de prompt : large-v3 le recopiait au lieu de transcrire
        r = httpx.post(GROQ_URL, headers={"Authorization": f"Bearer {key}"}, data=data,
                       files={"file": ("prise.wav", to_wav(normalize(audio)), "audio/wav")}, timeout=15)
        r.raise_for_status()
        j = r.json()
        lang = j.get("language") or self.language
        lang = {"french": "fr", "english": "en"}.get(str(lang).lower(), lang)
        segs = j.get("segments") or []
        dur = sum(max(sg.get("end", 0) - sg.get("start", 0), 0.01) for sg in segs) or 1.0
        lp = sum(sg.get("avg_logprob", 0) * max(sg.get("end", 0) - sg.get("start", 0), 0.01) for sg in segs) / dur if segs else 0.0
        ns = min((sg.get("no_speech_prob", 0) for sg in segs), default=0.0)
        return Transcript(j.get("text", "").strip(), lang, "groq", time.time() - t0, round(lp, 2), round(ns, 2))

    def _local_stt(self, audio: np.ndarray, t0: float) -> Transcript:
        if self._local is None:
            from faster_whisper import WhisperModel
            self._local = WhisperModel(str(LOCAL_MODEL), device="cpu", compute_type="int8", cpu_threads=4)
        audio = normalize(audio)
        segs, info = self._local.transcribe(audio, language=None if self.language == "auto" else self.language,
                                            beam_size=1, vad_filter=False,
                                            initial_prompt=PROMPT.get(self.language))
        segs = list(segs)
        text = " ".join(s.text.strip() for s in segs).strip()
        lp = float(np.mean([s.avg_logprob for s in segs])) if segs else 0.0
        ns = float(min((s.no_speech_prob for s in segs), default=0.0))
        if _echoes_prompt(text, self.language):
            text = ""
        return Transcript(text, info.language, "local", time.time() - t0, round(lp, 2), round(ns, 2))


def _echoes_prompt(text: str, lang: str) -> bool:
    """Whisper recopie parfois son prompt quand l'audio est court ou flou : on l'écarte."""
    from handify.voice.commands import norm
    words = norm(text).split()
    vocab = set(norm(PROMPT.get(lang, "")).split())
    return len(words) >= 4 and sum(w in vocab for w in words) / len(words) >= 0.6
