# Rapport matériel HANDIFY

Audit réalisé le 12/11/2026 sur la machine cible. Les mesures marquées « mesuré » viennent d'exécutions réelles sur cette machine ; les autres sont des estimations à confirmer par benchmark.

## Spécifications

| Élément | Valeur |
|---|---|
| OS | Windows 11 Professionnel 64 bits, build 26200 |
| CPU | Intel Core i5-1135G7 (11e gén., Tiger Lake), 4 cœurs / 8 threads, base 2,4 GHz, L3 8 Mo, AVX2 + AVX-512 + VNNI |
| RAM | 16 Go (15,7 utilisables), **une seule barrette** Samsung DDR4 2400 MT/s, donc **simple canal** (~19 Go/s) |
| GPU | Intel Iris Xe intégré (mémoire partagée), pilote 32.0.101.7085 du 03/03/2026 |
| NPU | Aucun |
| Disque | C: 72 Go libres |
| Caméra | Integrated Camera, 640×480 utilisée (mesuré : 30 FPS) |
| Micro | Réseau de microphones Intel Smart Sound + Microphone Realtek |
| Alimentation | Portable sur batterie (79 % au moment de l'audit) |
| Python | 3.11.9 (+ 3.13 Microsoft Store, non utilisé) |
| Node.js | 24.12.0 |
| Rust / cargo | **Absent** |
| Visual Studio Build Tools C++ | **Absent** |
| WebView2 | 157.0.4341.46 (présent) |
| Ollama | 0.40.14 installé, aucun modèle téléchargé |
| Accélération disponible | Vulkan (runtime présent), DirectML (présent), OpenVINO (installable). **Pas de CUDA.** |

## Mémoire disponible : le vrai goulot

Au moment de l'audit, **seulement 1,1 Go de RAM libre** (mémoire engagée 26,5 Go sur 41,8 Go de limite, donc la pagination était active). Répartition principale : Chrome 7,3 Go (53 processus), Cursor 1,7 Go, Claude Code 1,5 Go. Après arrêt de VISION AI et d'Ollama : 2,9 Go libres.

Conséquence : HANDIFY doit tenir dans **~1 à 1,5 Go** en usage courant, et ne charger aucun gros modèle en permanence.

## Mesures réelles déjà disponibles (prototype VISION AI, même machine)

| Configuration | FPS | Latence/image | RAM process | CPU process |
|---|---|---|---|---|
| MediaPipe Hand Landmarker, 1 main, 640×480 | 30,3 | 12 à 15 ms | 257 Mo | 8 à 9 % |
| + YOLOv8n ONNX (1 passe / 6 images) | 23,5 | 25 ms | 344 Mo | 19 % |
| YOLOv8n seul | | 124 ms/inférence | +53 Mo | |

| Planification LLM via Groq (texte seulement, plan JSON strict) | Latence mesurée (2 essais) |
|---|---|
| openai/gpt-oss-20b | 1,4 s et 2,4 s |
| qwen/qwen3.8-27b | 1,3 s et 1,8 s |
| openai/gpt-oss-120b | 2,2 s et 2,9 s |

## Compatibilité des modèles (estimations, à mesurer)

| Composant | Option | RAM estimée | Vitesse estimée sur cette machine |
|---|---|---|---|
| Mains | MediaPipe Hand Landmarker (float16) | ~100 Mo | **mesuré : 30 FPS** |
| Voix (STT) | Whisper base / small int8 (faster-whisper ou whisper.cpp) | 150 / 500 Mo | base : ~0,2x temps réel ; small : ~0,5x temps réel |
| Voix (STT) | sherpa-onnx streaming zipformer | ~150 Mo | streaming, < 0,3 s de retard |
| VAD | Silero VAD | ~20 Mo | < 1 ms par bloc de 30 ms |
| Mot d'activation | sherpa-onnx KWS | ~30 Mo | temps réel, CPU < 3 % |
| LLM local | Qwen3.5-2B Q4 | ~1,6 Go | ~8 jetons/s |
| LLM local | Qwen3.5-4B ou Phi-4-mini Q4 | ~3 Go | ~3 à 5 jetons/s, soit **30 à 70 s pour un plan** |

La génération de texte d'un LLM est limitée par la bande passante mémoire. En simple canal (~19 Go/s), un modèle 4B quantifié (~2,7 Go) plafonne théoriquement à ~7 jetons/s, en pratique moins. La RAM libre actuelle ne permet pas non plus de le charger sans paginer.

## Configurations recommandées

| Profil | Contenu | RAM cible |
|---|---|---|
| **Essentiel (par défaut)** | Mains + gestes + commandes vocales simples (VAD + STT léger + grammaire de commandes) + overlay | ~600 Mo |
| **Assistant** | + planificateur IA via Groq (texte uniquement, opt-in) | +50 Mo |
| **Hors ligne complet** | + LLM local Qwen3.5-2B, chargé à la demande puis déchargé | +1,6 Go pendant l'usage |

## Goulots d'étranglement identifiés

1. **RAM libre** : Chrome occupe 7 Go. Fermer des onglets ou activer « Économiseur de mémoire » dans Chrome libère plus que toute optimisation de HANDIFY.
2. **RAM simple canal** : ajouter une seconde barrette (si le portable a un emplacement libre) doublerait la bande passante, et donc la vitesse d'un LLM local et du GPU intégré.
3. **LLM local lent** : inadapté aux tâches interactives sur cette machine ; à réserver au mode hors ligne.
4. **Batterie** : la caméra + MediaPipe en continu consomment ; prévoir une fréquence d'images adaptative et un mode veille.
5. **Chaîne Rust absente** : Tauri 2 exige Rust + Visual Studio Build Tools C++ (~6 à 8 Go de disque).
