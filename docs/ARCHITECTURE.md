# Architecture

HANDIFY est fait de deux processus :

| Processus | Technologie | Rôle |
|---|---|---|
| Application de bureau (`desktop/`) | Tauri 2 (Rust) + React 19 + TypeScript | Interface, panneau flottant, icône de notification. Le côté Rust lance le moteur, le relance s'il tombe (5 fois par minute au plus), le coupe si l'application disparaît, et garde un STOP de secours qui relâche la souris même si le moteur ne répond plus. |
| Moteur (`engine/`) | Python 3.11, FastAPI | Caméra, vision, voix, agent, actions sur Windows. N'écoute que `127.0.0.1:8765` et exige un jeton aléatoire transmis par l'application (`HANDIFY_TOKEN`). |

L'interface interroge `/status` par WebSocket (10 fois par seconde) et appelle quelques routes POST (`/control/enable`, `/voice/toggle`, `/config`…).

## Arborescence du moteur

```
engine/handify/
├── __main__.py          point d'entrée : raccourcis globaux, surveillance du parent, serveur
├── engine.py            boucle vision temps réel, cadence adaptative, état global
├── api/server.py        API locale (jeton obligatoire, CORS limité à l'application)
├── vision/
│   ├── camera.py        capture threadée, ne garde que la dernière image
│   ├── hands.py         MediaPipe Hand Landmarker, image complétée en carré, points 3D
│   └── shape.py         doigts tendus/pliés par angles 3D avec hystérésis, écart de pincement
├── control/
│   ├── hand_control.py  machine à états : TRACK, PINCH, DRAG, SCROLL_V, SCROLL_H, CLUTCH, ASLEEP
│   └── filters.py       filtre One Euro (curseur stable à l'arrêt, vif en mouvement)
├── voice/
│   ├── vad.py           Silero VAD (ONNX)
│   ├── recorder.py      prise unique (appuyer pour parler) et écoute continue (mains libres)
│   ├── stt.py           Groq whisper-large-v3, repli faster-whisper local, score de confiance
│   ├── commands.py      ~45 commandes FR/EN sans IA, découpage des phrases
│   └── service.py       aiguillage : commande simple, réponse à l'agent, nouvelle tâche
├── agent/
│   ├── agent.py         boucle observer → agir → vérifier, appels Groq, quotas
│   ├── tools.py         outils autorisés et calcul du risque
│   ├── screen.py        lecture de la fenêtre active par UI Automation (contenu web inclus)
│   ├── windows.py       retrouver et réactiver une fenêtre déjà ouverte
│   ├── memory.py        mémoire durable (faits + dernières tâches)
│   └── planner.py       planificateur en un coup (ancien mode, gardé en repli)
├── security/gate.py     InputGate : porte unique de toutes les actions, STOP
├── windows/input.py     Win32 SendInput (souris, clavier, Unicode), conscient du DPI
├── windows/hotkey.py    Ctrl+Alt+Échap (STOP) et Ctrl+Alt+Espace (parler)
├── monitoring/perf.py   cadence adaptative (veille légère sans main), batterie
└── storage/config.py    %APPDATA%\Handify\config.json, écriture atomique
```

## Chemin d'une action

```mermaid
sequenceDiagram
  participant U as Utilisateur
  participant V as VoiceService
  participant A as Agent
  participant S as Écran (UI Automation)
  participant G as Groq
  participant P as InputGate
  U->>V: « Handify, cherche Anthropic sur LinkedIn »
  V->>V: VAD, transcription, confiance, mot d'appel
  V->>A: nouvelle tâche (phrase hors grammaire)
  A->>S: lecture de la fenêtre active
  loop jusqu'à finish
    A->>G: historique compacté + dernier écran + outils
    G-->>A: un appel d'outil
    A->>A: liste blanche + calcul du risque
    alt action à risque
      A-->>U: « dites confirme »
      U->>V: « confirme »
    end
    A->>P: action (glisser, frapper, cliquer)
    A->>S: attente du chargement puis relecture
  end
  A-->>U: résumé + mémoire mise à jour
```

## Choix importants

**Une seule porte pour agir.** La main, la voix et l'agent passent tous par `InputGate`. Elle est fermée par défaut ; `stop()` est idempotent, sûr depuis n'importe quel thread, et relâche tout bouton enfoncé. Les gestes « humains » de l'agent (curseur qui glisse, frappe lettre par lettre) vérifient la porte à chaque pas : un STOP les interrompt au milieu d'un mouvement.

**Le risque n'est jamais délégué au LLM.** Les modèles testés ne signalaient pas un envoi comme sensible et ajoutaient parfois un Entrée. `tools.risk_of()` décide : Entrée après une saisie dans une messagerie (hors champ de recherche), `type_text(submit=true)` dans une messagerie, clic sur un élément nommé Envoyer, Payer, Supprimer, Publier…, Alt+F4, Ctrl+W, Suppr.

**Lire l'écran en texte plutôt qu'en image.** Groq ne propose pas de modèle de vision ; UI Automation donne les éléments nommés avec leur rectangle en ~0,4 s. Dans Chrome, le contenu de la page est dans un document imbriqué (le premier trouvé est une coquille vide) : `screen._browser()` choisit le document qui porte le titre de la page, ajoute l'adresse, et retire le bruit (textes déjà inclus dans leur ligne, boutons de fenêtre).

**Économiser les jetons.** L'offre gratuite de Groq donne 8 000 jetons par minute et par modèle. Seul le dernier écran est envoyé en entier (`_compact`), le modèle est choisi selon le quota restant lu dans les en-têtes, et une limite déclenche une attente courte puis un autre modèle (`gpt-oss-120b`, `qwen3.8-27b`, `gpt-oss-20b`).

**Ne pas agir sur du bruit.** En mains libres, une phrase n'est traitée que si elle commence par « Handify » (ou dans les 60 s qui suivent), si la confiance de Whisper est suffisante, et, pour lancer une tâche, si elle contient au moins trois mots utiles.

**Vision robuste.** MediaPipe projette mal les points sur une image non carrée : l'image est complétée en carré. Les poses utilisent les points 3D en mètres (invariants à la rotation et à la distance) et une hystérésis par doigt. Le score gauche/droite de MediaPipe n'est pas un score de présence : il n'est plus utilisé comme filtre.

## Fichiers sur le disque

| Fichier | Contenu |
|---|---|
| `%APPDATA%\Handify\config.json` | réglages, état voulu du contrôle, préférences |
| `%APPDATA%\Handify\memory.json` | souvenirs et 30 dernières tâches |
| `%APPDATA%\Handify\engine.log` | journal du moteur (la cause de chaque STOP y est notée) |
| `%APPDATA%\Handify\session.json` | port et jeton du moteur (mode développement) |
| Gestionnaire d'identifiants Windows | clé Groq (service `handify`, compte `groq_api_key`) |

Aucun enregistrement audio ni capture d'écran n'est écrit sur le disque.
