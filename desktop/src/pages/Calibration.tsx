import { useEffect, useRef, useState } from "react";
import { api, Calibration as Cal, Status } from "../engine";

type Def = { k: keyof Cal; label: string; help: string; min: number; max: number; step: number; fmt: (v: number) => string };
const DEFS: Def[] = [
  { k: "sensitivity", label: "Vitesse du curseur", help: "Plus haut : un plus petit geste traverse l'écran.", min: 0.4, max: 3, step: 0.1, fmt: (v) => `${v.toFixed(1)}x` },
  { k: "smoothing", label: "Lissage", help: "Plus haut : curseur plus stable mais un peu moins vif.", min: 0, max: 1, step: 0.05, fmt: (v) => `${Math.round(v * 100)} %` },
  { k: "pinch_on", label: "Seuil de clic", help: "Écart pouce-index pour cliquer. Plus haut : clic plus facile, mais plus de clics involontaires.", min: 0.15, max: 0.45, step: 0.01, fmt: (v) => v.toFixed(2) },
  { k: "hold_to_drag", label: "Maintien pour glisser", help: "Durée de pincement avant de saisir un élément.", min: 0.2, max: 1, step: 0.05, fmt: (v) => `${v.toFixed(2)} s` },
  { k: "pose_frames", label: "Confirmation d'un geste", help: "Images identiques nécessaires avant de changer de mode. Plus haut : moins d'erreurs, un peu plus lent.", min: 1, max: 8, step: 1, fmt: (v) => `${v} img` },
  { k: "wake_hold", label: "Paume pour veille / réveil", help: "Durée de paume immobile pour mettre en veille ou réveiller.", min: 0.8, max: 4, step: 0.1, fmt: (v) => `${v.toFixed(1)} s` },
  { k: "scroll_speed", label: "Vitesse de défilement", help: "Deux doigts (vertical) et trois doigts (horizontal).", min: 0.3, max: 3, step: 0.1, fmt: (v) => `${v.toFixed(1)}x` },
];

export default function Calibration({ s }: { s: Status }) {
  const [cal, setCal] = useState<Cal>(s.config.calibration);
  const [score, setScore] = useState(s.config.min_hand_score);
  const [err, setErr] = useState("");
  const timer = useRef(0);
  useEffect(() => { setCal(s.config.calibration); setScore(s.config.min_hand_score); }, []); // eslint-disable-line
  const save = (patch: object) => {
    clearTimeout(timer.current);
    timer.current = window.setTimeout(() => api("/config", "POST", patch).then(() => setErr("")).catch((e) => setErr(e.message)), 150);
  };
  const set = (k: keyof Cal, v: number | string) => { const n = { ...cal, [k]: v } as Cal; setCal(n); save({ calibration: { [k]: v } }); };
  const pinchOk = cal.pinch_off > cal.pinch_on;
  return (
    <div className="fade">
      <h1>Calibration</h1>
      <p className="sub">Réglages appliqués immédiatement et sauvegardés. Testez avec la caméra et le contrôle activés.</p>
      {err && <div className="banner">{err}</div>}
      <div className="grid g2">
        <div className="card">
          {DEFS.map((d) => (
            <label key={d.k} className="slider">
              <span>{d.label}</span><span className="val">{d.fmt(cal[d.k] as number)}</span>
              <input type="range" min={d.min} max={d.max} step={d.step} value={cal[d.k] as number}
                onChange={(e) => set(d.k, +e.target.value)} />
              <span className="help">{d.help}</span>
            </label>))}
          {!pinchOk && <div className="banner">Le seuil de clic doit rester sous {cal.pinch_off.toFixed(2)} (seuil de relâchement).</div>}
        </div>
        <div className="grid" style={{ alignContent: "start" }}>
          <div className="card">
            <h3>Main dominante</h3>
            <div className="seg">{(["right", "left"] as const).map((h) => (
              <button key={h} className={cal.dominant === h ? "on" : ""} onClick={() => set("dominant", h)}>{h === "right" ? "Droite" : "Gauche"}</button>))}</div>
            <p className="muted" style={{ fontSize: 12 }}>Si deux mains sont visibles, seule celle-ci pilote.</p>
          </div>
          <div className="card">
            <h3>Seuil d'activation</h3>
            <label className="slider"><span>Confiance minimale de détection</span><span className="val">{Math.round(score * 100)} %</span>
              <input type="range" min={0.3} max={0.95} step={0.05} value={score} onChange={(e) => { setScore(+e.target.value); save({ min_hand_score: +e.target.value }); }} />
              <span className="help">En dessous, la main est ignorée (évite les fausses détections dans un décor chargé).</span></label>
          </div>
          <div className="card">
            <h3>Position de la caméra</h3>
            <ul className="muted" style={{ margin: 0, paddingLeft: 18, lineHeight: 1.7 }}>
              <li>Main à 40-70 cm de la caméra, coude posé si possible.</li>
              <li>Lumière face à vous, pas derrière.</li>
              <li>Main dominante : {s.hand ? `détectée (${s.hand.side === "right" ? "droite" : "gauche"}, ${Math.round(s.hand.score * 100)} %)` : "non détectée"}.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
