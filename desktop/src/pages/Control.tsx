import { useEffect, useState } from "react";
import { Camera, Loader2, Mic, OctagonX, Play, Power, Square } from "lucide-react";
import { api, emergencyStop, previewUrl, STATE_LABEL, Status, VOICE_RESULT } from "../engine";

export function Stat({ label, value, unit }: { label: string; value: string | number; unit?: string }) {
  return <div className="card stat"><div className="muted">{label}</div><div className="v">{value}{unit && <small>{unit}</small>}</div></div>;
}

export default function Control({ s }: { s: Status }) {
  const [err, setErr] = useState("");
  const [src, setSrc] = useState("");
  useEffect(() => { if (s.running) previewUrl().then(setSrc); else setSrc(""); }, [s.running]);
  const run = (p: string) => api(p, "POST").then(() => setErr("")).catch((e) => setErr(e.message));
  const m = s.metrics, on = s.control.enabled;
  return (
    <div className="fade">
      <h1>Contrôle</h1>
      <p className="sub">Pilotez Windows avec la main. Rien ne bouge tant que le contrôle n'est pas activé.</p>
      {(err || s.error) && <div className="banner">{err || s.error}</div>}
      {!on && <div className="banner warn"><span>Contrôle désactivé : HANDIFY entend mais n'agit pas (voix et main).</span>
        <button className="btn primary" onClick={() => run("/control/enable")}><Power size={13} /> Activer le contrôle</button></div>}
      <div className="grid g2">
        <div className="card">
          <div className="video">{src ? <img src={src} alt="Aperçu caméra" /> : <span className="row"><Camera size={18} /> Caméra arrêtée</span>}</div>
          <div className="row" style={{ marginTop: 12, flexWrap: "wrap" }}>
            {s.running
              ? <button className="btn" onClick={() => run("/camera/stop")}><Square size={13} /> Arrêter la caméra</button>
              : <button className="btn primary" onClick={() => run("/camera/start")}><Play size={13} /> Démarrer la caméra</button>}
            <button className={on ? "btn" : "btn primary"} onClick={() => run(on ? "/control/stop" : "/control/enable")}>
              <Power size={13} /> {on ? "Désactiver le contrôle" : "Activer le contrôle"}</button>
            <button className="btn stop" onClick={() => emergencyStop()}><OctagonX size={13} /> STOP</button>
            <span className="muted" style={{ fontSize: 12 }}>ou Ctrl+Alt+Échap, partout</span>
          </div>
        </div>
        <div className="grid" style={{ alignContent: "start" }}>
          <div className="card">
            <h3>En direct</h3>
            <div className="row between"><span>Contrôle</span><span className="pill"><span className={`dot ${on ? "ok" : ""}`} />{on ? "actif" : "désactivé"}</span></div>
            <div className="row between" style={{ marginTop: 8 }}><span>Main</span><span>{s.hand ? `${s.hand.side === "right" ? "droite" : "gauche"} (${Math.round(s.hand.score * 100)} %)` : "aucune"}</span></div>
            <div className="row between" style={{ marginTop: 8 }}><span>Mode</span><b style={{ color: "var(--accent)" }}>{s.hand ? STATE_LABEL[s.control.state] : "-"}</b></div>
            {s.last.palm_progress !== undefined && s.last.palm_progress > 0 && (
              <div style={{ marginTop: 10 }}><div className="muted" style={{ fontSize: 12 }}>Paume immobile : veille / réveil</div>
                <div style={{ height: 4, background: "var(--panel-2)", borderRadius: 4 }}><div style={{ width: `${s.last.palm_progress * 100}%`, height: 4, background: "var(--accent)", borderRadius: 4 }} /></div></div>)}
          </div>
          {s.voice && (
            <div className="card">
              <div className="row between">
                <h3 style={{ margin: 0 }}>Voix</h3>
                <button className={s.voice.listening ? "btn stop" : "btn primary"} onClick={() => run("/voice/toggle")}>
                  {s.voice.busy ? <Loader2 size={13} className="spin" /> : <Mic size={13} />} {s.voice.listening ? "J'écoute…" : s.voice.busy ? "Je transcris…" : "Parler"}</button>
              </div>
              {s.voice.listening && <div className="pinchbar" style={{ marginTop: 10 }}><i style={{ width: `${s.voice.level * 100}%` }} /></div>}
              <p className="muted" style={{ fontSize: 12, margin: "8px 0" }}>Ctrl+Alt+Espace partout. Ex. : « clic », « nouvel onglet », « descends », « écris bonjour », « ouvre bloc-notes », « stop ».</p>
              {s.voice.pending && <div className="banner">En attente ({s.voice.pending}). Dites « confirme » ou « annule ».</div>}
              {s.voice.question && !s.voice.pending && <div className="banner ask">{s.voice.question} (appuyez sur Parler pour répondre)</div>}
              {s.voice.groq_error && <div className="banner">{s.voice.groq_error} Transcription locale en attendant.</div>}
              {s.voice.error && <div className="banner">{s.voice.error}</div>}
              <ul className="voicelog">{[...s.voice.history].reverse().slice(0, 4).map((h) => (
                <li key={h.t + h.text}><span>« {h.text || "…"} »{h.reply && <em className="reply">{h.reply}</em>}{h.steps && h.steps.length > 0 && <em className="steps">{h.steps.join(" → ")}</em>}</span><span className={"muted" + (h.result === "done" ? " ok" : "")}>{h.action ? h.action + " · " : ""}{VOICE_RESULT[h.result] ?? h.result}{h.src ? ` · ${h.src} ${h.stt_s}s` : ""}</span></li>))}</ul>
            </div>)}
          <div className="grid" style={{ gridTemplateColumns: "1fr 1fr" }}>
            <Stat label="Images/s" value={m.fps ?? 0} />
            <Stat label="Latence" value={m.latency_ms ?? 0} unit="ms" />
            <Stat label="CPU" value={m.cpu ?? 0} unit="%" />
            <Stat label="RAM" value={m.ram_mb ?? 0} unit="Mo" />
          </div>
          <div className="muted" style={{ fontSize: 12 }}>Cadence : {m.mode ?? "-"}{m.battery ? ` · batterie ${m.battery.percent} %${m.battery.plugged ? " (secteur)" : ""}` : ""}</div>
        </div>
      </div>
    </div>
  );
}
