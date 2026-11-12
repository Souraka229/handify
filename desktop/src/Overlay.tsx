import { getCurrentWindow } from "@tauri-apps/api/window";
import { invoke } from "@tauri-apps/api/core";
import { Camera, CameraOff, Ear, Hand, Mic, MicOff, OctagonX, Power } from "lucide-react";
import { api, emergencyStop, STATE_LABEL, useStatus } from "./engine";

export default function Overlay() {
  const s = useStatus();
  const on = !!s?.control.enabled;
  const state = s?.control.state ?? "";
  return (
    <div className="overlay" onMouseDown={(e) => { if ((e.target as HTMLElement).tagName !== "BUTTON") getCurrentWindow().startDragging(); }}>
      <div className="row between">
        <span className="row" style={{ gap: 6 }}>
          {s?.running ? <Camera size={15} color="var(--ok)" /> : <CameraOff size={15} color="var(--muted)" />}
          {s?.voice?.listening ? <Mic size={15} color="var(--danger)" aria-label="J'écoute" />
            : s?.voice?.hands_free ? <Ear size={15} color={s.voice.speaking ? "var(--danger)" : "var(--ok)"} aria-label="Micro toujours ouvert" />
            : <MicOff size={15} color="var(--muted)" aria-label="Micro fermé (Ctrl+Alt+Espace)" />}
          <span className={`dot ${!s ? "err" : on ? "ok" : ""}`} />
        </span>
        <span className="muted" style={{ fontSize: 11 }}>{s ? s.metrics.fps ?? 0 : "-"} FPS</span>
      </div>
      <div className="row" style={{ gap: 8 }}>
        <Hand size={18} color={s?.hand ? "var(--accent)" : "var(--muted)"} />
        <span className="state">{!s ? "Moteur…" : !on ? "Contrôle coupé" : s.voice?.agent && ["running", "asking", "confirm"].includes(s.voice.agent.state) ? (s.voice.agent.message || "Agent au travail…") : !s.running ? "Caméra arrêtée" : !s.hand ? "Aucune main" : STATE_LABEL[state] ?? state}</span>
        {s?.last.click && <span className="pill fade">clic {s.last.click === "double" ? "double" : ""}</span>}
        {s?.voice?.busy && <span className="pill fade">voix…</span>}
      </div>
      <div className="row" style={{ gap: 6 }}>
        <button className="btn stop" style={{ flex: 1 }} onClick={() => emergencyStop()}><OctagonX size={13} style={{ verticalAlign: -2 }} /> STOP</button>
        <button className="btn" title={on ? "Désactiver" : "Activer le contrôle"} disabled={!s}
          onClick={() => (on ? api("/control/stop", "POST") : api("/control/enable", "POST"))}>
          <Power size={13} color={on ? "var(--ok)" : undefined} />
        </button>
        <button className="btn" title="Masquer le panneau (icône HANDIFY pour le réafficher)" onClick={() => invoke("toggle_overlay")}>–</button>
      </div>
    </div>
  );
}
