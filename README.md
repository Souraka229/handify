<div align="center">

# HANDIFY

**Pilotez Windows avec la main, la voix et un agent IA qui agit pour vous.**

*Control Windows with your hand, your voice and an AI agent that does the work for you.*

[![Tests](https://github.com/Souraka229/handify/actions/workflows/tests.yml/badge.svg)](https://github.com/Souraka229/handify/actions/workflows/tests.yml)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB)
![Tauri 2](https://img.shields.io/badge/Tauri-2-24C8DB)
![Licence MIT](https://img.shields.io/badge/licence-MIT-green)

</div>

HANDIFY transforme une simple webcam et un micro en interface complète pour Windows :

- **la main** remplace la souris (curseur façon trackpad, clic, double-clic, glisser, défilement) ;
- **la voix** donne des ordres (« nouvel onglet », « descends », « écris bonjour ») ;
- **l'agent IA** accomplit des tâches entières en autonomie (« dans un nouvel onglet, cherche Anthropic sur LinkedIn », « écris à Paul sur WhatsApp que j'arrive ») en regardant l'écran, en agissant étape par étape et en vérifiant chaque résultat ;
- **la mémoire** retient vos contacts et préférences d'une session à l'autre.

Tout reste sous votre contrôle : rien ne bouge tant que le contrôle n'est pas activé, **Ctrl+Alt+Échap** coupe tout instantanément, et le moteur (pas l'IA) exige votre « confirme » avant d'envoyer un message, de payer, de supprimer ou de fermer quoi que ce soit.

> **English summary.** HANDIFY is a Windows desktop app (Tauri 2 + Python engine) that turns a webcam and a microphone into a full input system: hand-tracking mouse control (MediaPipe), voice commands (Silero VAD + Whisper via Groq, local fallback), and an autonomous agent that reads the active window through UI Automation and acts step by step with Groq-hosted LLMs. Risky actions (sending, paying, deleting, closing) always wait for a spoken "confirme". MIT licensed. The UI and docs are in French.

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Installation](#installation)
- [Premier lancement](#premier-lancement)
- [Utilisation](#utilisation)
- [Sécurité et confidentialité](#sécurité-et-confidentialité)
- [Architecture](#architecture)
- [Développement](#développement)
- [Feuille de route](#feuille-de-route)
- [Licences des composants](#licences-des-composants)

## Fonctionnalités

### Contrôle à la main

| Geste | Action |
|---|---|
| Main ouverte qui bouge | Déplace le curseur (mode trackpad, accélération : lent = précis, rapide = loin) |
| Pincement pouce-index bref | Clic gauche |
| Deux pincements rapides | Double-clic (natif Windows) |
| Pincement maintenu 0,35 s | Glisser-déposer (relâcher le pincement = déposer) |
| Pincement qui se referme en poing | Annule le glisser |
| Deux doigts (index + majeur) | Défilement vertical |
| Trois doigts | Défilement horizontal |
| Poing fermé | Pause : la main bouge sans déplacer le curseur |
| Paume ouverte, pouce écarté, immobile 2 s | Veille / réveil |

La détection travaille sur les points 3D de MediaPipe (en mètres), avec une hystérésis par doigt, une tolérance de 250 ms aux pertes de suivi et un éclaircissement automatique en pièce sombre. Mesuré sur un Core i5 de 11e génération sans GPU dédié : **29 images/s, 13 à 19 ms par image, 7 % de CPU, ~230 Mo de RAM**.

### Voix

- **Appuyer pour parler** : bouton « Parler » ou **Ctrl+Alt+Espace** n'importe où.
- **Mains libres** : micro ouvert en continu, chaque phrase est découpée par Silero VAD. Par défaut, commencez par « **Handify** » ; vous avez ensuite 60 s pour enchaîner sans le redire.
- ~45 commandes instantanées en français et en anglais, sans IA : clic, double-clic, clic droit, copier, coller, annuler, onglets, fenêtres, volume, défilement, « écris … », « ouvre … », « stop ». Liste complète dans le [guide](docs/GUIDE.md#commandes-vocales).
- Transcription par Groq `whisper-large-v3` (~1,2 s), repli automatique sur Whisper base en local si le réseau manque. Les phrases incertaines (bruit, TV) sont écartées et affichées « mal entendu ».

### Agent autonome

Pour tout ce qui n'est pas une commande simple, l'agent prend le relais :

1. il **lit la fenêtre active** en texte via UI Automation (boutons, champs, liens, adresse et contenu de la page dans Chrome), sans capture d'écran ;
2. il **choisit une action** (ouvrir une application, raccourci, frappe, clic sur un élément, défilement) avec un LLM hébergé chez Groq ;
3. le **moteur exécute** comme une personne (curseur qui glisse, frappe lettre par lettre), **attend le chargement**, relit l'écran et recommence jusqu'au bout ;
4. s'il manque une information, il **pose une question** et reprend avec votre réponse.

Il réutilise les fenêtres déjà ouvertes au lieu de relancer les applications, utilise toujours **Google Chrome**, et passe par **WhatsApp Web** ou l'application WhatsApp selon votre choix.

Essais réels : « Dans un nouvel onglet, cherche Anthropic sur LinkedIn » en 12 s et 2 étapes ; « Ouvre le Bloc-notes et écris … » réussi avec correction automatique d'un premier essai.

### Mémoire

Dites « retiens que Paul, c'est Paul Agossou sur WhatsApp » : l'agent s'en souviendra les jours suivants. La page **Agent** affiche, ajoute et efface les souvenirs et les dernières tâches. Tout est stocké sur votre PC (`%APPDATA%\Handify\memory.json`).

## Installation

### Prérequis

| Outil | Version | Pourquoi |
|---|---|---|
| Windows | 10 ou 11, 64 bits | Win32 SendInput, UI Automation, Gestionnaire d'identifiants |
| Webcam + micro | n'importe lesquels | 640×480 suffit |
| [Python](https://www.python.org/downloads/) | 3.11 | moteur (MediaPipe n'est pas encore publié pour toutes les versions plus récentes) |
| [Node.js](https://nodejs.org/) | 20 ou plus | interface |
| [Rust](https://rustup.rs/) + [Visual Studio Build Tools](https://visualstudio.microsoft.com/fr/visual-cpp-build-tools/) (C++) | stable | application de bureau Tauri |
| Clé API [Groq](https://console.groq.com/keys) | gratuite | voix et agent (sans clé : commandes simples avec transcription locale) |

WebView2 est déjà présent sur Windows 10/11 à jour.

### Étapes

```powershell
git clone https://github.com/Souraka229/handify.git
cd handify\engine

# 1. Moteur Python
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

# 2. Modèles d'IA (~155 Mo, vérifiés par leur taille)
.venv\Scripts\python scripts\download_models.py

# 3. Clé Groq, rangée dans le Gestionnaire d'identifiants Windows (jamais dans un fichier)
.venv\Scripts\python -m handify.setup_key

# 4. Application de bureau
cd ..\desktop
npm install
npm run tauri dev
```

L'application lance elle-même le moteur (`engine\.venv`). Pour un autre emplacement, définissez la variable d'environnement `HANDIFY_ENGINE_DIR`.

## Premier lancement

1. Page **Contrôle** : cliquez **Activer le contrôle**. Sans cela, HANDIFY voit et entend mais n'agit pas (un bandeau le rappelle).
2. **Démarrer la caméra**, placez la main à 40-70 cm, lumière de face.
3. Page **Calibration** : les doigts reconnus s'allument et une jauge montre l'écart pouce-index. Pincez : la jauge doit passer sous le trait rouge, sinon ajustez le seuil de clic.
4. Page **Agent** : choisissez WhatsApp Web ou l'application, puis activez **Micro toujours ouvert** si vous voulez parler sans appuyer.
5. Dites : « Handify, dans un nouvel onglet, cherche la météo à Cotonou ».

En cas d'urgence : **STOP** dans l'application ou le panneau flottant, **Ctrl+Alt+Échap** partout, ou dites « stop ».

## Utilisation

Le [guide d'utilisation](docs/GUIDE.md) détaille les gestes, toutes les commandes vocales, l'agent, la mémoire, les réglages et le dépannage.

| Raccourci | Effet |
|---|---|
| **Ctrl+Alt+Échap** | STOP : coupe le contrôle et relâche tout bouton enfoncé, même si l'interface est bloquée |
| **Ctrl+Alt+Espace** | Parler à HANDIFY (une phrase) |

## Sécurité et confidentialité

- **Contrôle fermé par défaut.** Toute action sur Windows passe par une porte unique (`InputGate`) ; STOP la ferme et relâche la souris.
- **Le risque est calculé par le moteur, jamais par l'IA.** Entrée après une saisie dans une messagerie, clic sur Envoyer, Payer, Supprimer, Publier, Alt+F4, Ctrl+W, Suppr : l'agent s'arrête et attend « confirme ».
- **Liste blanche d'actions.** L'agent ne peut que : ouvrir une application, appuyer sur des touches autorisées, taper du texte, cliquer un élément lu à l'écran, faire défiler, attendre. Aucune commande système, aucun fichier.
- **API locale protégée.** Le moteur n'écoute que `127.0.0.1` et exige un jeton aléatoire (une page web ne peut pas piloter la souris).
- **Données envoyées à Groq** : l'audio de vos phrases (transcription) et, quand l'agent travaille, le texte de la fenêtre active (noms des boutons, contenu visible de la page, y compris des messages). Aucune image n'est envoyée. Rien n'est enregistré sur le disque à part la configuration et la mémoire, dans `%APPDATA%\Handify`.

Détails et signalement de failles : [SECURITY.md](SECURITY.md).

## Architecture

```mermaid
flowchart LR
  subgraph Desktop["Application de bureau (Tauri 2 + React)"]
    UI[Pages Contrôle, Agent, Calibration, Gestes] --- OV[Panneau flottant]
    RS[Rust : lance et surveille le moteur, STOP de secours]
  end
  subgraph Engine["Moteur Python (127.0.0.1, jeton)"]
    CAM[Caméra] --> MP[MediaPipe 21 points 3D] --> HC[Machine à états de la main]
    MIC[Micro] --> VAD[Silero VAD] --> STT[Whisper Groq / local] --> CMD[Commandes simples]
    STT --> AG[Agent : observer, agir, vérifier]
    AG <--> UIA[UI Automation : lecture de l'écran]
    AG <--> MEM[(Mémoire)]
    HC --> GATE{{InputGate : porte unique + STOP}}
    CMD --> GATE
    AG -->|risque calculé par le moteur| GATE
    GATE --> WIN[Win32 SendInput]
  end
  UI <-->|HTTP + WebSocket| Engine
  AG <-->|outils| GROQ[(Groq LLM)]
```

Plus de détails : [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Développement

```powershell
cd engine
.venv\Scripts\python -m pytest -q          # 38 tests, ~15 s, aucun appel réseau
.venv\Scripts\python -m handify --port 8765 # moteur seul (sans l'application)

cd ..\desktop
npx tsc --noEmit                            # vérification des types de l'interface
```

Les journaux sont dans `%APPDATA%\Handify` (`engine.log`, `engine-console.log`, `desktop.log`). Le [journal de développement](docs/DEVELOPMENT_LOG.md) retrace chaque étape, les mesures et les problèmes rencontrés en conditions réelles. Les contributions sont bienvenues : voir [CONTRIBUTING.md](CONTRIBUTING.md).

## Feuille de route

| Étape | Contenu | État |
|---|---|---|
| 1. Main | curseur, clics, glisser, défilement, calibration, STOP | fait |
| 2. Voix | VAD, appuyer pour parler, mains libres, commandes FR/EN | fait |
| 3. Agent | boucle autonome, lecture d'écran, risque, mémoire | fait, en rodage |
| 4. Workflows | créer des routines en langage naturel, déclencheurs geste/voix | à venir |
| 5. Interaction avancée | deux mains, gestes dynamiques, adaptateurs par application | à venir |
| 6. Production | installateur, mises à jour, LLM local hors-ligne | à venir |

## Licences des composants

HANDIFY est publié sous licence [MIT](LICENSE). Composants principaux : MediaPipe (Apache 2.0), OpenCV (Apache 2.0), Silero VAD (MIT), Whisper / faster-whisper (MIT), ONNX Runtime (MIT), uiautomation (Apache 2.0), FastAPI (MIT), Tauri (Apache 2.0 / MIT), React (MIT), lucide (ISC). Les modèles sont téléchargés depuis leurs sources officielles et ne sont pas redistribués dans ce dépôt. Analyse complète : [docs/RESEARCH_AND_TECH_SELECTION.md](docs/RESEARCH_AND_TECH_SELECTION.md).
