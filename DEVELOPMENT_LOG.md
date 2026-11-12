# Journal de développement HANDIFY

## 12/11/2026 : Milestone 0, découverte

### Fait
- Audit matériel complet : `hardware_report.md`.
- Recherche et licences de 17 briques : `RESEARCH_AND_TECH_SELECTION.md`.
- Clé Groq vérifiée (HTTP 200) et rangée dans le Gestionnaire d'identifiants Windows (service `handify`, compte `groq_api_key`). Elle n'est écrite dans aucun fichier.
- Benchmark réel de planification Groq : 1,3 à 2,9 s par plan JSON strict.
- RAM libérée : arrêt de VISION AI et d'Ollama (1,0 Go libre → 2,9 Go libres).

### Constats
- RAM libre très faible : Chrome occupe 7,3 Go.
- RAM en simple canal (une barrette 16 Go DDR4-2400) : LLM local lent.
- Les LLM testés ne marquent pas l'envoi d'un message comme « à confirmer » et ajoutent parfois un appui « Entrée » : le risque sera calculé par le moteur, jamais par le LLM.
- openWakeWord écarté (modèles non commerciaux), YOLOv8 écarté (AGPL).

### Décisions prises de façon autonome (réversibles)
- Nouveau dossier `C:\Users\DELL\HANDIFY`, qui reprend le code de VISION AI (MIT, le tien).
- Win32 SendInput à la place de PyAutoGUI pour la souris et le clavier.
- Grammaire de commandes sans LLM pour les actions simples.

### Décisions en attente de ton accord
1. Application de bureau : Tauri 2 (installation de Rust + VS Build Tools) ou pywebview.
2. Ce qui part chez Groq : texte seulement (recommandé), ou aussi l'audio pour une meilleure transcription.
3. Langue par défaut et mode micro : push-to-talk (recommandé) ou mot d'activation permanent.
4. LLM local hors-ligne : Qwen3.5-2B (recommandé) ou rien au départ.

## 12/11/2026 : Milestone 1, prototype (en validation)

### Décision
- Application de bureau : **Tauri 2** (accord donné par « go »). Rust 1.99 et VS Build Tools 2022 installés.

### Fait
- Moteur Python `engine/handify` : caméra, MediaPipe, machine à états du contrôle, porte de sécurité, Win32 SendInput, gestionnaire de performance adaptatif, configuration persistante (%APPDATA%\Handify), API locale avec jeton, raccourci global Ctrl+Alt+Échap.
- Application `desktop/` : fenêtre principale (Contrôle, Calibration, Gestes), panneau flottant toujours visible, icône avec STOP, STOP de secours côté Rust (relâche la souris et coupe le moteur s'il ne répond plus), chien de garde qui relance le moteur, arrêt du moteur si l'application disparaît, thème clair/sombre.
- Gestes : déplacement type trackpad avec accélération, pincement = clic, double pincement = double-clic natif, pincement maintenu = glisser, deux doigts = défilement vertical, trois doigts = horizontal, poing = pause, paume immobile = veille/réveil.

### Mesuré sur la machine
| Mesure | Valeur |
|---|---|
| Moteur dans l'app, caméra active, sans main | 29,4 FPS, 19 ms/image, CPU 9,6 %, RAM 184 Mo |
| Veille légère (pas de main, cadence réduite) | 10 FPS, CPU 4,3 %, RAM 171 Mo |
| Win32 SendInput | 0,13 ms par action, déplacement exact au pixel |
| Application Tauri (fenêtre) | 39 Mo |
| Tests automatisés | 17/17 |

### Problèmes rencontrés et corrigés
- Le curseur bougeait pendant les 2 images de stabilisation d'un pincement ou d'un poing : gel immédiat dès la 1re image.
- Un poing avec le pouce sur l'index pouvait cliquer : un pincement exige un autre doigt tendu.
- Le moteur lancé par l'app mourait sans trace (rechargement du mode dev) : journal console, chien de garde, surveillance du processus parent.
- L'interface ne réessayait pas si le premier contact avec le moteur échouait.

### Pas encore validé
- Contrôle réel avec ta main (activation du contrôle, gestes, taux de faux clics) : à faire avec toi.
- Deux mains, installateur, onboarding : milestones suivants.

## 12/11/2026 : main plus solide + milestone 2 (voix) démarré

### Décision
- Voix : Groq (« continue avec Groq ») pour la transcription, Whisper base local en secours. Micro à la demande (Ctrl+Alt+Espace ou bouton « Parler »), pas d'écoute permanente.

### Main : causes du manque de solidité trouvées et corrigées
- Poses et pincement mesurés sur des points 2D de l'image, faussés quand la main tourne ou s'incline, et sur une image 640×480 dont x et y n'ont pas la même échelle. Maintenant : points 3D en mètres de MediaPipe, angles de flexion par doigt, hystérésis.
- MediaPipe avertissait « NORM_RECT without IMAGE_DIMENSIONS » : image complétée en carré avant analyse (même coût mesuré).
- La main était rejetée quand le score gauche/droite passait sous 60 % (main de profil), ce qui coupait un glisser en plein geste. Ce score n'est plus un filtre ; la présence est jugée par MediaPipe.
- Une main perdue 1 image relâchait tout : tolérance de 250 ms.
- Pièce sombre : image éclaircie automatiquement.
- Veille involontaire en visant immobile : il faut maintenant paume + pouce écartés pendant 2 s.
- Page Calibration : doigts vus par le moteur et jauge de pincement en direct.

### Voix
- Silero VAD, prise arrêtée après 0,8 s de silence, rien sur disque.
- ~45 commandes FR/EN sans LLM (clic, onglets, fenêtres, volume, défilement, « écris … », « ouvre … », « stop »). « Ferme la fenêtre » demande « confirme ». La dictée n'ajoute jamais « Entrée ».
- Tests : 23/23.

### Bloqué
- Groq répond 403 « Access denied. Please check your network settings » sur toutes les routes depuis la sortie réseau actuelle (Norvège : VPN probable). Ce matin la clé répondait 200. En attendant : Whisper base local (~1,9 s par commande, vocabulaire de commandes injecté).
- `models/whisper-small` incomplet (pas de model.bin).

## 12/11/2026 : premier essai réel de la voix, agent Groq (début du milestone 3)

### Constaté par l'utilisateur
- Groq de nouveau joignable (~1,2 s par transcription), mais « rien ne se passe ».
- Whisper recopiait la liste de mots donnée en prompt (« Clic, double-clic, clic droit… ») : prompt retiré côté Groq, recopie filtrée en local.
- La grammaire exigeait une commande seule et exacte : « Ho, ho. Clic, clic, clic » échouait. Maintenant : mots de remplissage ignorés, répétitions fusionnées, phrases découpées (« nouvel onglet puis descends »).
- Les demandes libres n'avaient pas de destinataire.

### Fait
- Planificateur Groq (openai/gpt-oss-20b, JSON) : 0,9 à 2,5 s. Pose une question si une info manque (destinataire, texte) et garde le contexte 2 min pour la réponse.
- Le moteur vérifie chaque étape (liste blanche : ouvrir, attendre, raccourci, taper, défiler, clic) et calcule le risque : dans une messagerie, l'Entrée qui suit la dernière saisie attend « confirme » ; Alt+F4, Ctrl+W, Suppr aussi.
- Interface : réponse de l'agent, étapes prévues, question en attente.
- Tests : 27/27.

## 12/11/2026 : agent autonome, mémoire, mains libres (milestone 3)

### Demandé
- « Qu'il soit autonome, fasse des tâches comme Claude, reconnaisse quand je parle, continue seul, ait une mémoire. »
- « Ouvrir les choses comme un vrai. » WhatsApp au choix web dans Chrome ou application ; Chrome imposé ; plus besoin d'activer le micro à chaque fois.

### Fait
- Agent : boucle observer -> agir -> vérifier (Groq openai/gpt-oss-120b, outils). L'écran est lu en texte par UI Automation (fenêtre active, ~0,4 s, aucune capture d'image).
- Risque calculé par le moteur : Entrée après saisie dans une messagerie (hors champ de recherche), clic sur Envoyer/Payer/Supprimer/Publier, Alt+F4, Ctrl+W, Suppr -> « confirme ».
- Mémoire durable %APPDATA%\Handify\memory.json : faits + 30 dernières tâches, page Agent pour voir/ajouter/oublier.
- Mains libres : micro ouvert, phrases découpées par Silero VAD ; « Handify » ouvre une fenêtre de 60 s (désactivable) ; hallucinations Whisper sur bruit filtrées.
- Gestes humains : curseur qui glisse (courbe, accélération), frappe lettre par lettre, ouverture d'application vérifiée (nouvelle fenêtre au premier plan), STOP interrompt tout.
- Essai réel : « Ouvre le Bloc-notes et écris : Bonjour, je suis HANDIFY. » -> réussi (l'agent a corrigé seul un premier essai avec « Notepad »).
- Bug trouvé en vrai et corrigé : « ouvre X et écris… » était pris en entier pour un nom d'application.
- Tests : 35/35.

### Confidentialité
- En mode agent, le texte de la fenêtre active (noms des boutons, champs, messages visibles) part chez Groq.

## 12/11/2026 : « à la perfection » (essais réels sur la machine)

### Problèmes trouvés en conditions réelles et corrigés
| Problème | Cause | Correction |
|---|---|---|
| Rien ne se passait | contrôle coupé par chaque redémarrage du moteur, bouton grisé sans caméra | état du contrôle conservé (sauf STOP), activable sans caméra, bandeau d'alerte, cause de chaque STOP journalisée |
| Charabia (« Oufnu notbuk ») | whisper turbo, voix faible, bruit | whisper-large-v3, voix normalisée, phrases à faible confiance écartées (« mal entendu ») |
| Tâches lancées par « Non, oui » | aucun filtre | moins de 3 mots utiles = pas de tâche |
| Groq 429 en boucle | tout l'écran renvoyé à chaque étape, 8 000 jetons/min par modèle | seul le dernier écran est envoyé, modèle choisi selon le quota restant, attente puis repli |
| Groq 400 (outil « commentary », JSON invalide) | défaut des modèles gpt-oss | nouvel essai puis autre modèle |
| Clic sur « Ouvrir le profil » de Chrome | contenu des pages web non lu, Chrome relancé (sélecteur de profils) | lecture de la page web (document titré) + adresse, fenêtre déjà ouverte réactivée au lieu d'être relancée |
| Étapes refaites, Alt+Tab au hasard | écran lu avant la fin du chargement | attente du changement de titre après Entrée, clic, Ctrl+T… |
| Adresse tapée sans Entrée | deux étapes séparées | type_text(submit=true) |

### Mesuré
- « Dans un nouvel onglet, cherche HANDIFY Bénin sur Google » : 10 s, 3 étapes, réussi.
- « Dans un nouvel onglet, cherche Anthropic sur LinkedIn » : 12 s, 2 étapes, réussi (avant : 38 s, mauvais profil Chrome, onglet en double).
- WhatsApp Web lu correctement (champ de recherche, discussions). Envoi réel non testé (compte de l'utilisateur).
- Tests : 38/38.

## Plan

| Milestone | Contenu | Validation sur ta machine |
|---|---|---|
| 1. Prototype | App de bureau + panneau flottant, caméra, curseur (mode trackpad), clic, double-clic, glisser, scroll vertical/horizontal, calibration, STOP global | FPS, latence curseur, taux de faux clics sur 5 min |
| 2. Voix | Micro, VAD, push-to-talk, commandes FR/EN sans LLM, dictée dans un champ | Latence voix → action, précision sur 50 commandes |
| 3. Agent IA | Planificateur Groq, politique de risque, UI Automation, vérification de chaque étape, journal d'audit | Scénarios réels : ouvrir une app, ranger les fenêtres, préparer un message |
| 4. Workflows | Création en langage naturel, éditeur, déclencheurs geste/voix, SQLite, versions | Créer, tester, rejouer 3 workflows |
| 5. Interaction avancée | Deux mains, gestes dynamiques (DTW), adaptateurs Chrome/WhatsApp/VS Code/IntelliJ, accessibilité | Tests par application |
| 6. Production | Installateur, mises à jour, rapports d'erreur, documentation, revue des licences | Installation sur une session Windows propre |

## Prochaine étape
Attente de la décision 1 (application de bureau), puis démarrage du milestone 1.
