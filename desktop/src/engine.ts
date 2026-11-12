import { invoke } from "@tauri-apps/api/core";
import { useEffect, useState } from "react";

export type Calibration = {
  sensitivity: number; smoothing: number; pinch_on: number; pinch_off: number; hold_to_drag: number;
  pose_frames: number; wake_hold: number; scroll_speed: number; dominant: "right" | "left";
};
export type Status = {
  running: boolean; error: string | null;
  control: { enabled: boolean; state: string; stops: number };
  hand: { side: string; score: number; pose: string; fingers?: boolean[]; thumb?: boolean; pinch?: number; curls?: number[]; world?: boolean } | null;
  light?: { brightness: number; boost: boolean };
  voice?: Voice;
  last: { click?: string; drag?: string; scroll?: number[]; toggled?: string; palm_progress?: number; move?: boolean };
  metrics: { fps?: number; latency_ms?: number; cpu?: number; ram_mb?: number; mode?: string; battery?: { percent: number; plugged: boolean } | null };
  config: { camera_index: number; width: number; height: number; max_hands: number; min_hand_score: number; min_presence: number; calibration: Calibration };
};

export type VoiceEntry = { t: number; text: string; src?: string; stt_s?: number; result: string; action?: string; detail?: string; reply?: string; steps?: string[] };
export type Voice = { listening: boolean; busy: boolean; level: number; error: string | null; groq: boolean; groq_error: string | null; language: string; pending: string | null; question: string | null; history: VoiceEntry[];
  hands_free: boolean; speaking: boolean; wake_required: boolean; window: number;
  agent: { state: string; task: string; message: string; steps: { t: number; label: string; status: string }[] } | null;
  memory: { facts: { id: number; text: string; t: number }[]; tasks: { t: number; request: string; outcome: string }[] } };
export const VOICE_RESULT: Record<string, string> = {
  done: "fait", confirm: "dites « confirme »", disabled: "contrôle désactivé", unknown: "pas compris",
  empty: "rien entendu", expired: "confirmation expirée", error: "erreur",
  question: "question", reply: "réponse", running: "en cours", cancelled: "annulé", agent: "tâche lancée", answered: "réponse transmise",
};

let info: Promise<{ port: number; token: string }> | null = null;
export const engineInfo = () => (info ??= invoke("engine_info"));

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const { port, token } = await engineInfo();
  let r: Response;
  try {
    r = await fetch(`http://127.0.0.1:${port}${path}`, {
      method, headers: { "Content-Type": "application/json", "x-handify-token": token },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("Moteur injoignable");
  }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? `Erreur ${r.status}`);
  return r.json() as Promise<T>;
}

export async function previewUrl() {
  const { port, token } = await engineInfo();
  return `http://127.0.0.1:${port}/preview.mjpg?token=${token}&t=${Date.now()}`;
}

/** STOP : passe par Rust (fonctionne même si le moteur Python ne répond plus). */
export const emergencyStop = () => invoke<string>("emergency_stop");

/** Statut temps réel (10 Hz). null = moteur pas encore prêt. */
export function useStatus(): Status | null {
  const [s, setS] = useState<Status | null>(null);
  useEffect(() => {
    let ws: WebSocket | undefined, timer = 0, dead = false;
    const connect = async () => {
      let port: number, token: string;
      try {
        ({ port, token } = await engineInfo());
      } catch {
        info = null; // on réessaie au prochain tour au lieu de rester bloqué
        if (!dead) timer = window.setTimeout(connect, 1000);
        return;
      }
      if (dead) return;
      ws = new WebSocket(`ws://127.0.0.1:${port}/ws?token=${token}`);
      ws.onmessage = (e) => setS(JSON.parse(e.data));
      ws.onclose = () => { setS(null); if (!dead) timer = window.setTimeout(connect, 1000); };
    };
    connect();
    return () => { dead = true; clearTimeout(timer); ws?.close(); };
  }, []);
  return s;
}

export const STATE_LABEL: Record<string, string> = {
  TRACK: "Curseur", PINCH: "Pincement", DRAG: "Glisser", SCROLL_V: "Défilement vertical",
  SCROLL_H: "Défilement horizontal", CLUTCH: "Pause (poing)", ASLEEP: "En veille",
};
