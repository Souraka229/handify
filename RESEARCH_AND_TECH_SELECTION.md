# Recherche et choix techniques HANDIFY

Sources : métadonnées GitHub (licence, dernier commit, étoiles) relevées le 12/11/2026, fiches Hugging Face, tests réels sur la machine cible (voir `hardware_report.md`).

## 1. Briques vérifiées

| Brique | Licence | Dernière activité | Usage commercial | Verdict |
|---|---|---|---|---|
| MediaPipe (Hand Landmarker) | Apache-2.0 | 12/11/2026 | Oui | **Retenu** : 30 FPS mesurés sur ta machine |
| OpenCV | Apache-2.0 | 11/11/2026 | Oui | **Retenu** (capture, prétraitement) |
| ONNX Runtime | MIT | 12/11/2026 | Oui | **Retenu** (classifieurs de gestes, sherpa-onnx) |
| OpenVINO | Apache-2.0 | 12/11/2026 | Oui | À évaluer pour le GPU Iris Xe (milestone 6) |
| whisper.cpp | MIT | 10/11/2026 | Oui | Alternative STT |
| faster-whisper | MIT | 12/11/2026 | Oui | **Retenu** pour la dictée (Whisper small int8) |
| sherpa-onnx | Apache-2.0 | 12/11/2026 | Oui (vérifier chaque modèle) | **Retenu** : STT streaming des commandes + mot d'activation |
| Silero VAD | MIT | 22/10/2026 | Oui | **Retenu** (détection de parole) |
| openWakeWord | Code Apache-2.0, **modèles pré-entraînés CC BY-NC-SA 4.0** | 30/12/2025 | **Non** avec les modèles fournis | **Écarté** : modèles non commerciaux, activité ralentie |
| llama.cpp | MIT | 12/11/2026 | Oui | **Retenu** pour le LLM local (backend Vulkan possible sur Iris Xe) |
| Ollama | MIT | 12/11/2026 | Oui | Pratique en dev, mais service séparé gourmand : non embarqué |
| Qwen3.5-2B / 4B | Apache-2.0 | 02/03/2026 | Oui | **Retenu : 2B** pour le hors-ligne (4B trop lent ici) |
| Phi-4-mini-instruct | MIT | 10/12/2025 | Oui | Alternative au 4B, même problème de vitesse |
| Groq API (gpt-oss-20b, qwen3.8-27b, whisper-large-v3-turbo) | Service payant à l'usage | | Selon CGU Groq | **Retenu en opt-in** : plans en 1,3 à 2,9 s mesurés |
| Windows UI Automation via `uiautomation` | Apache-2.0 | 02/06/2026 | Oui | **Retenu** : accès sémantique aux contrôles |
| pywinauto | BSD-3-Clause | 08/11/2026 | Oui | **Retenu** en complément (fenêtres, attentes) |
| Win32 SendInput (ctypes) | API Windows | | Oui | **Retenu** à la place de PyAutoGUI (plus rapide, pas de pause 0,1 s, gestion multi-écrans) |
| PyAutoGUI | BSD-3-Clause | 20/08/2024 | Oui | Écarté à terme (peu maintenu, lent) |
| Tauri 2 | Apache-2.0 / MIT | 12/11/2026 | Oui | **Recommandé** pour l'application de bureau |
| keyring (Gestionnaire d'identifiants Windows) | MIT | 29/10/2026 | Oui | **Retenu** : la clé Groq y est déjà stockée |

Poids YOLOv8 (Ultralytics) : AGPL-3.0, incompatible avec une distribution commerciale fermée. HANDIFY n'en a pas besoin ; s'il faut de la détection d'objets plus tard, choisir un modèle sous licence permissive.

## 2. Comparaisons et choix

### Reconnaissance vocale

| Option | Latence | Qualité FR | RAM | Choix |
|---|---|---|---|---|
| sherpa-onnx streaming zipformer | Texte au fil de la parole | Correcte sur commandes courtes | ~150 Mo | **Commandes** (réponse immédiate) |
| faster-whisper small int8 | ~0,5x temps réel (estimé) | Bonne | ~500 Mo | **Dictée** (chargé à la demande) |
| whisper.cpp base | ~0,2x temps réel | Moyenne | ~150 Mo | Repli si la RAM manque |
| Groq whisper-large-v3-turbo | Réseau + < 1 s | Excellente | 0 | Option explicite (l'audio quitte la machine) |

### Mot d'activation « Hey Handify »

sherpa-onnx propose la détection de mots-clés à vocabulaire ouvert : on écrit la phrase, pas besoin d'entraîner un modèle, et les modèles sont sous licence permissive (à confirmer modèle par modèle). openWakeWord est écarté à cause de la licence non commerciale de ses modèles.

### Compréhension du langage

Mesures réelles sur une demande type (WhatsApp + un contact), schéma JSON strict :

| Modèle | Latence | Observation |
|---|---|---|
| Groq gpt-oss-20b | 1,4 à 2,4 s | Plan propre en 4 étapes |
| Groq qwen3.8-27b | 1,3 à 1,8 s | 5 étapes, ajoute une touche finale (envoi probable) |
| Groq gpt-oss-120b | 2,2 à 2,9 s | 6 étapes, ajoute aussi une touche finale |
| Qwen3.5-2B local | ~20 à 40 s (estimé) | Hors ligne seulement |

**Constat important** : aucun modèle n'a classé l'envoi comme « à confirmer », malgré la consigne. Deux modèles ont même ajouté un appui sur une touche qui enverrait le message. **Le niveau de risque d'une étape sera donc toujours calculé par le moteur déterministe** (outil + application + paramètres), jamais repris du LLM.

### Pilotage de Windows

Ordre de préférence : 1) UI Automation (contrôles nommés : bouton « Envoyer », champ de recherche), 2) raccourcis clavier connus par application, 3) Win32 SendInput, 4) coordonnées à l'écran en dernier recours seulement.

### Application de bureau

| Option | Avantages | Inconvénients |
|---|---|---|
| **Tauri 2 + React** (recommandé) | Installateur léger (~10 Mo hors Python), icône dans la barre des tâches, fenêtre flottante toujours au premier plan, mises à jour signées, WebView2 déjà présent | Exige Rust + VS Build Tools (~6 à 8 Go, ~30 min d'installation) |
| pywebview + React | Rien à installer de plus, 100 % Python | Installateur plus lourd, fenêtre flottante et mises à jour à bricoler |
| Electron | Écosystème connu | ~150 Mo de RAM de plus : incompatible avec la RAM libre de cette machine |

## 3. Architecture recommandée

```
┌──────────────── Tauri 2 (Rust) : fenêtre principale React + panneau flottant + icône ────────────────┐
│   STOP global (raccourci clavier Ctrl+Alt+Échap, géré côté Rust : fonctionne même si Python bloque)  │
└──────────────────────────────── WebSocket local 127.0.0.1 + jeton ─────────────────────────────────┘
                                              │
┌────────────────────────────── Moteur Python 3.11 (un seul processus) ──────────────────────────────┐
│ vision (thread)  : caméra → MediaPipe → landmarks           audio (thread) : micro → VAD → KWS/STT │
│ gestures         : géométrie + angles + machine à états + DTW (gestes dynamiques)                  │
│ intent router    : 1) grammaire de commandes (« monte le son ») → action directe, sans LLM         │
│                    2) sinon planificateur IA (Groq ou LLM local) → plan JSON strict                 │
│ security/policy  : calcule le risque de chaque étape, demande confirmation, journal d'audit         │
│ agent/automation : exécute étape par étape (UI Automation > raccourcis > SendInput), vérifie         │
│ workflows        : déclencheurs, étapes, conditions, reprises, versions (SQLite)                   │
│ adapters         : chrome, whatsapp, vscode, intellij... (une classe par application)               │
│ monitoring       : gestionnaire de performance adaptatif (FPS, résolution, déchargement modèles)   │
└────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Principes :

- **Pas de LLM pour les commandes simples** : « défile vers le bas », « monte le son », « ouvre Chrome » passent par une grammaire FR/EN. Le LLM ne sert qu'aux demandes en plusieurs étapes.
- **Le plan n'est pas une permission** : chaque étape passe par la politique de sécurité, qui recalcule son niveau (lecture, faible, à confirmer, interdit).
- **Aucun code arbitraire** : le LLM choisit parmi une liste fermée d'outils typés ; pas de shell, pas de Python généré.
- **Un seul processus Python**, modèles chargés à la demande, déchargés après inactivité.
- **Local par défaut** : la caméra ne quitte jamais la machine ; vers Groq ne part que du texte, et seulement si tu l'as activé.
- **Réutilisation** : le code de VISION AI (le tien, MIT) fournit déjà la capture, MediaPipe, le filtre One Euro, la souris en mode trackpad et les tests ; il sera repris et réorganisé, pas réécrit.

## 4. Risques principaux

| Risque | Gravité | Parade |
|---|---|---|
| RAM libre très faible (Chrome 7 Go) | Élevée | Budget ~600 Mo en mode Essentiel, modèles à la demande, avertissement dans le diagnostic |
| LLM local trop lent sur cette machine | Élevée | Groq pour l'interactif, LLM local 2B pour le hors-ligne seulement |
| Agent qui agit à tort (envoi d'un message, suppression) | Critique | Risque calculé par le moteur, confirmation obligatoire, STOP global, journal d'audit |
| WhatsApp : interfaces qui changent, pas d'API officielle pour un compte personnel | Moyenne | UI Automation sur WhatsApp Desktop, message seulement préparé, envoi confirmé par toi. L'API WhatsApp Business ne pilote pas un compte personnel |
| Faux clics par gestes | Moyenne | Machine à états, hystérésis, temps de maintien, mesure du taux de fausses activations |
| Reconnaissance vocale FR en environnement bruyant | Moyenne | VAD, push-to-talk par défaut, grammaire de commandes tolérante |
| Licences des modèles | Moyenne | Vérification de chaque modèle avant intégration (déjà : openWakeWord et YOLO écartés) |
| Clé Groq | Moyenne | Stockée dans le Gestionnaire d'identifiants Windows, jamais dans le code ni sur GitHub |
