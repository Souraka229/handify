import { Status } from "../engine";

const G: { ico: string; name: string; how: string; does: string; live: (s: Status) => boolean }[] = [
  { ico: "🖐️", name: "Main ouverte qui bouge", how: "Comme sur un trackpad : un petit geste du poignet suffit.", does: "Déplace le curseur. Lent = précis, rapide = loin.", live: (s) => s.control.state === "TRACK" && !!s.last.move },
  { ico: "🤏", name: "Pincer pouce + index", how: "Touchez puis relâchez.", does: "Clic gauche. Le curseur se fige pendant le pincement : le clic tombe là où vous visiez.", live: (s) => s.control.state === "PINCH" },
  { ico: "🤏🤏", name: "Deux pincements rapides", how: "Deux fois en moins d'une demi-seconde.", does: "Double-clic.", live: (s) => s.last.click === "double" },
  { ico: "✊🤏", name: "Pincer et maintenir", how: "Gardez le pincement, déplacez, relâchez.", does: "Glisser-déposer.", live: (s) => s.control.state === "DRAG" },
  { ico: "✌️", name: "Deux doigts levés", how: "Index + majeur, puis montez ou descendez la main.", does: "Défilement vertical.", live: (s) => s.control.state === "SCROLL_V" },
  { ico: "🤟", name: "Trois doigts levés", how: "Index + majeur + annulaire, puis bougez à gauche ou à droite.", does: "Défilement horizontal.", live: (s) => s.control.state === "SCROLL_H" },
  { ico: "✊", name: "Poing fermé", how: "Fermez la main.", does: "Pause : plus rien ne s'exécute. Replacez la main, rouvrez, continuez.", live: (s) => s.control.state === "CLUTCH" },
  { ico: "✋", name: "Paume immobile 1,5 s", how: "Face à la caméra, sans bouger.", does: "Met la main en veille, ou la réveille.", live: (s) => (s.last.palm_progress ?? 0) > 0 || s.control.state === "ASLEEP" },
];

export default function Gestures({ s }: { s: Status }) {
  return (
    <div className="fade">
      <h1>Gestes</h1>
      <p className="sub">Faites un geste devant la caméra : la ligne correspondante s'allume.</p>
      <div className="card grid">
        {G.map((g) => (
          <div key={g.name} className={`gesture ${s.hand && g.live(s) ? "live" : ""}`}>
            <span className="ico">{g.ico}</span>
            <div><b>{g.name}</b><span className="muted">{g.how}</span><div>{g.does}</div></div>
          </div>))}
      </div>
      <p className="muted" style={{ fontSize: 12, marginTop: 12 }}>Arrêt d'urgence à tout moment : Ctrl+Alt+Échap, ou STOP sur le panneau flottant.</p>
    </div>
  );
}
