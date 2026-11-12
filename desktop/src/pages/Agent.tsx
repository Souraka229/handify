import { useState } from "react";
import { Brain, Ear, EarOff, Square, Trash2 } from "lucide-react";
import { api, Status } from "../engine";

const STATE: Record<string, string> = {
  idle: "En attente", running: "Travaille…", asking: "Attend votre réponse", confirm: "Attend « confirme »",
  done: "Terminé", error: "Erreur",
};

export default function Agent({ s }: { s: Status }) {
  const v = s.voice;
  const [fact, setFact] = useState("");
  const [err, setErr] = useState("");
  const call = (p: string, body?: unknown) => api(p, "POST", body).then(() => setErr("")).catch((e) => setErr(e.message));
  if (!v) return <div className="fade"><h1>Agent</h1><p className="sub">Moteur sans voix : relancez-le.</p></div>;
  const ag = v.agent;
  const wa = (s.config as { whatsapp?: string }).whatsapp ?? "web";
  return (
    <div className="fade">
      <h1>Agent</h1>
      <p className="sub">Dites ce que vous voulez faire. HANDIFY regarde l'écran, agit étape par étape et vous demande de confirmer avant d'envoyer, payer, supprimer ou fermer.</p>
      {err && <div className="banner">{err}</div>}
      {!s.control.enabled && <div className="banner warn"><span>Contrôle désactivé : j'entends, mais je n'agis pas.</span>
        <button className="btn primary" onClick={() => call("/control/enable")}>Activer le contrôle</button></div>}
      <div className="grid g2">
        <div className="grid" style={{ alignContent: "start" }}>
          <div className="card">
            <div className="row between">
              <h3 style={{ margin: 0 }}>Tâche</h3>
              <span className="pill"><span className={`dot ${ag?.state === "running" ? "ok" : ""}`} />{STATE[ag?.state ?? "idle"]}</span>
            </div>
            {ag?.task ? <p style={{ margin: "10px 0 6px" }}>« {ag.task} »</p> : <p className="muted">Aucune tâche. Ex. : « Handify, écris à Paul sur WhatsApp que j'arrive ».</p>}
            {ag?.message && <div className={"banner" + (ag.state === "asking" ? " ask" : "")}>{ag.message}</div>}
            <ol className="steps-list">{(ag?.steps ?? []).map((st) => (
              <li key={st.t} className={st.status}>{st.label}</li>))}</ol>
            {ag && ["running", "asking", "confirm"].includes(ag.state) &&
              <button className="btn stop" onClick={() => call("/agent/cancel")}><Square size={13} /> Arrêter la tâche</button>}
          </div>
          <div className="card">
            <div className="row between">
              <h3 style={{ margin: 0 }}>Mains libres</h3>
              <button className={v.hands_free ? "btn stop" : "btn primary"} onClick={() => call("/voice/handsfree", { on: !v.hands_free, wake_required: v.wake_required })}>
                {v.hands_free ? <><EarOff size={13} /> Couper le micro</> : <><Ear size={13} /> Micro toujours ouvert</>}</button>
            </div>
            {v.hands_free && <div className="pinchbar" style={{ marginTop: 10 }}><i style={{ width: `${(v.speaking ? Math.max(v.level, 0.15) : v.level) * 100}%` }} /></div>}
            <p className="muted" style={{ fontSize: 12 }}>{v.hands_free ? (v.speaking ? "Je vous entends…" : v.window > 0 ? `Je vous écoute (encore ${v.window} s sans dire « Handify »).` : "En veille : commencez par « Handify ».") : "Le micro ne s'ouvre qu'avec le bouton Parler ou Ctrl+Alt+Espace."}</p>
            <div className="seg">
              <button className={v.wake_required ? "on" : ""} onClick={() => call("/voice/handsfree", { on: v.hands_free, wake_required: true })}>Commencer par « Handify »</button>
              <button className={!v.wake_required ? "on" : ""} onClick={() => call("/voice/handsfree", { on: v.hands_free, wake_required: false })}>Tout ce que j'entends</button>
            </div>
            <p className="muted" style={{ fontSize: 12, margin: "8px 0 0" }}>« Handify » évite qu'une conversation dans la pièce ou une vidéo déclenche des actions. Après une phrase comprise, vous avez 60 s pour enchaîner sans le redire.</p>
          </div>
          <div className="card">
            <h3>Préférences</h3>
            <div className="row between"><span>Navigateur</span><b>{(s.config as { browser?: string }).browser ?? "Google Chrome"}</b></div>
            <div className="row between" style={{ marginTop: 10 }}><span>WhatsApp</span>
              <div className="seg">
                <button className={wa === "web" ? "on" : ""} onClick={() => call("/config", { whatsapp: "web" })}>Web dans Chrome</button>
                <button className={wa === "app" ? "on" : ""} onClick={() => call("/config", { whatsapp: "app" })}>Application</button>
              </div></div>
          </div>
        </div>
        <div className="card" style={{ alignSelf: "start" }}>
          <h3 className="row" style={{ gap: 8 }}><Brain size={16} /> Mémoire</h3>
          <p className="muted" style={{ fontSize: 12 }}>Ce que HANDIFY retient de vous, sur ce PC uniquement. Dites « retiens que… » ou ajoutez ici.</p>
          <form className="row" style={{ gap: 6, marginBottom: 10 }} onSubmit={(e) => { e.preventDefault(); if (fact.trim()) call("/memory/add", { text: fact }).then(() => setFact("")); }}>
            <input className="input" style={{ flex: 1 }} value={fact} onChange={(e) => setFact(e.target.value)} placeholder="Ex. : Paul = Paul Agossou sur WhatsApp" />
            <button className="btn primary" type="submit">Ajouter</button>
          </form>
          <ul className="memlist">{[...v.memory.facts].reverse().map((f) => (
            <li key={f.id}><span>{f.text}</span><button className="btn icon" title="Oublier" onClick={() => call("/memory/forget", { id: f.id })}><Trash2 size={13} /></button></li>))}
            {v.memory.facts.length === 0 && <li className="muted">Rien pour l'instant.</li>}</ul>
          {v.memory.tasks.length > 0 && <><h3 style={{ marginTop: 16 }}>Dernières tâches</h3>
            <ul className="memlist">{[...v.memory.tasks].reverse().slice(0, 6).map((t) => (
              <li key={t.t}><span>« {t.request} »<br /><small className="muted">{t.outcome}</small></span></li>))}</ul></>}
        </div>
      </div>
    </div>
  );
}
