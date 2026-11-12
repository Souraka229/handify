# Sécurité

HANDIFY pilote la souris et le clavier de votre PC. La sécurité est donc conçue en couches, indépendamment de l'IA.

## Garanties

| Garantie | Mise en œuvre |
|---|---|
| Rien n'agit sans votre accord | Contrôle fermé par défaut (`InputGate`) ; il ne s'ouvre que par le bouton « Activer le contrôle » |
| Arrêt immédiat | Bouton STOP, **Ctrl+Alt+Échap** (raccourci global), mot « stop » ; tout bouton de souris enfoncé est relâché. Si le moteur ne répond plus, l'application Rust relâche la souris et coupe le moteur |
| Pas d'action à risque sans confirmation | Calculée par le moteur (`agent/tools.py`), jamais par le LLM : envoi dans une messagerie, clic sur Envoyer, Payer, Supprimer, Publier, Alt+F4, Ctrl+W, Suppr |
| L'IA ne peut pas sortir de son rôle | Liste blanche d'outils : ouvrir une application, touches autorisées, frappe, clic sur un élément lu à l'écran, défilement, attente. Aucun accès aux fichiers, au terminal ou au réseau |
| Une page web ne peut pas piloter le PC | API sur `127.0.0.1` uniquement, jeton aléatoire obligatoire, CORS limité à l'application |
| Pas de secret dans les fichiers | Clé Groq dans le Gestionnaire d'identifiants Windows |
| Pas d'enregistrement caché | Aucun audio ni capture d'écran sur le disque ; le texte dicté n'est pas journalisé (seule sa longueur). Seules les demandes faites à l'agent (30 dernières) et les souvenirs sont gardés dans `memory.json`, visibles et effaçables depuis la page Agent |
| Moteur orphelin impossible | Le moteur s'arrête si l'application disparaît |

## Données envoyées à un service externe

Uniquement à **Groq** (si une clé est configurée) :

- l'audio de chaque phrase reconnue, pour la transcription ;
- quand l'agent travaille : votre demande, votre mémoire HANDIFY, et le **texte de la fenêtre active** (noms des boutons et champs, adresse et contenu visible de la page, y compris des messages affichés).

En mains libres, les phrases qui ne vous sont pas adressées (sans « Handify ») sont transcrites puis ignorées ; rien n'en est conservé. Sans clé Groq, la transcription est locale et l'agent est désactivé.

## Signaler une faille

Merci de **ne pas** ouvrir d'issue publique pour une faille. Utilisez le signalement privé de GitHub (onglet **Security**, « Report a vulnerability ») avec une description, les étapes pour reproduire et l'impact. Réponse visée sous 7 jours.
