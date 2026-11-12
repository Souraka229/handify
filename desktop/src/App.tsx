import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { Bot, Gauge, Hand, Moon, PanelTopOpen, SlidersHorizontal, Sun } from "lucide-react";
import { useStatus } from "./engine";
import Control from "./pages/Control";
import Calibration from "./pages/Calibration";
import Gestures from "./pages/Gestures";
import Agent from "./pages/Agent";

const PAGES = [
  { id: "control", label: "Contrôle", icon: Gauge, C: Control },
  { id: "agent", label: "Agent", icon: Bot, C: Agent },
  { id: "calib", label: "Calibration", icon: SlidersHorizontal, C: Calibration },
  { id: "gestures", label: "Gestes", icon: Hand, C: Gestures },
] as const;

function useTheme() {
  const [t, setT] = useState<string>(() => { try { return localStorage.getItem("theme") ?? "auto"; } catch { return "auto"; } });
  useEffect(() => {
    if (t === "auto") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", t);
    try { localStorage.setItem("theme", t); } catch { /* stockage indisponible */ }
  }, [t]);
  return [t, setT] as const;
}

export default function App() {
  const s = useStatus();
  const [page, setPage] = useState<(typeof PAGES)[number]["id"]>("control");
  const [theme, setTheme] = useTheme();
  const P = PAGES.find((p) => p.id === page)!.C;
  return (
    <div className="shell">
      <nav className="side">
        <div className="brand">HAND<b>IFY</b></div>
        {PAGES.map(({ id, label, icon: I }) => (
          <button key={id} className={`nav ${page === id ? "on" : ""}`} onClick={() => setPage(id)}><I size={16} />{label}</button>))}
        <div className="spacer" />
        <button className="nav" onClick={() => invoke("toggle_overlay")}><PanelTopOpen size={16} />Panneau flottant</button>
        <button className="nav" onClick={() => setTheme(theme === "light" ? "dark" : "light")}>
          {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}{theme === "light" ? "Mode sombre" : "Mode clair"}</button>
      </nav>
      <main>
        {s ? <P s={s} /> : (
          <div className="fade"><h1>Démarrage du moteur…</h1>
            <p className="sub">Si ce message reste affiché plus de 10 secondes, le moteur Python n'a pas pu démarrer (voir %APPDATA%\Handify\engine.log).</p>
            <button className="btn" onClick={() => invoke("restart_engine")}>Relancer le moteur</button></div>)}
      </main>
    </div>
  );
}
