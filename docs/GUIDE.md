# Guide d'utilisation

- [Gestes](#gestes)
- [Commandes vocales](#commandes-vocales)
- [Agent autonome](#agent-autonome)
- [Mémoire](#mémoire)
- [Réglages](#réglages)
- [Dépannage](#dépannage)

## Gestes

Activez le contrôle, démarrez la caméra et montrez votre main dominante (réglable dans **Calibration**).

| Geste | Action | Conseil |
|---|---|---|
| Main ouverte ou index tendu qui bouge | Déplace le curseur | Comme un trackpad : levez/posez n'importe où, le curseur ne saute pas |
| Pincement pouce-index bref | Clic gauche | Le curseur se fige dès le pincement : le clic tombe là où vous visiez |
| Deux pincements en moins de 0,45 s | Double-clic | |
| Pincement maintenu 0,35 s | Glisser | Bougez en pinçant, ouvrez pour déposer |
| Pincement qui se referme en poing | Annule le glisser | |
| Index + majeur tendus | Défilement vertical | Montez ou descendez la main |
| Index + majeur + annulaire | Défilement horizontal | |
| Poing | Pause du curseur | Pour repositionner la main sans bouger le curseur |
| Paume ouverte, pouce écarté, immobile 2 s | Veille / réveil | Une jauge montre la progression |

La page **Calibration** montre en direct les doigts reconnus et l'écart pouce-index. Placez la main à 40-70 cm, la lumière de face plutôt que derrière vous.

## Commandes vocales

Parlez avec **Ctrl+Alt+Espace**, le bouton **Parler**, ou en **mains libres** (page Agent). En mains libres, commencez par « Handify » ; pendant les 60 s suivantes, inutile de le répéter. Les accents, la ponctuation, les « euh », « bonjour », « s'il te plaît » et les répétitions (« clic, clic, clic ») sont ignorés. Vous pouvez enchaîner : « nouvel onglet puis descends ».

Ces commandes s'exécutent instantanément, sans IA :

| Action | En français | En anglais | |
|---|---|---|---|
| STOP | « stop », « stoppe », « arrete » | stop everything | |
| Double-clic | « double clic », « double clique » | double click | |
| Clic droit | « clic droit », « clique droit » | click droit, right click | |
| Clic | « clic », « clique », « clic gauche » | click, left click | |
| Copier | « copie », « copier » | copy | |
| Coller | « colle », « coller » | paste | |
| Couper | « coupe », « couper » | cut | |
| Annuler | « annule », « annuler » | undo | |
| Rétablir | « retablis », « retablir », « refais » | redo | |
| Tout sélectionner | « tout selectionner », « selectionne tout » | select all | |
| Enregistrer | « enregistre », « enregistrer », « sauvegarde » | save | |
| Entrée | « entree », « valide », « valider » | enter, press enter | |
| Échap | « echap », « echappe », « annule ca » | escape | |
| Effacer | « efface », « supprime » | backspace | |
| Espace | « espace » | space | |
| Nouvel onglet | « nouvel onglet » | new tab | |
| Fermer l'onglet | « ferme l’onglet », « ferme l onglet », « fermer l’onglet » | close tab | |
| Onglet suivant | « onglet suivant » | next tab | |
| Onglet précédent | « onglet precedent » | previous tab | |
| Rouvrir l'onglet | « rouvre l’onglet », « rouvre l onglet » | reopen tab | |
| Actualiser | « actualise », « rafraichis », « recharge » | refresh, reload | |
| Page précédente | « retour », « page precedente » | go back | |
| Page suivante | « page suivante » | go forward | |
| Fermer la fenêtre | « ferme la fenetre », « fermer la fenetre », « ferme la fenetre active » | close window | confirmation |
| Fenêtre suivante | « change de fenetre », « fenetre suivante » | switch window | |
| Réduire | « reduis », « reduire », « minimise » | minimize | |
| Agrandir | « agrandis », « agrandir », « maximise » | maximize | |
| Fenêtre à gauche | « fenetre a gauche » | window left | |
| Fenêtre à droite | « fenetre a droite » | window right | |
| Bureau | « montre le bureau », « bureau » | show desktop | |
| Menu Démarrer | « menu demarrer », « demarrer » | start menu | |
| Volume + | « monte le son », « plus fort » | volume up | |
| Volume - | « baisse le son », « moins fort » | volume down | |
| Muet | « coupe le son », « muet » | mute | |
| Lecture/Pause | « pause », « lecture » | play, play pause | |
| Défiler vers le bas | « descends », « defile vers le bas », « descend » | scroll down | |
| Défiler vers le haut | « monte », « defile vers le haut », « plus haut » | scroll up | |
| Page bas | « page bas » | page down | |
| Page haut | « page haut » | page up | |
| Haut de page | « tout en haut », « debut de la page » | top of page | |
| Bas de page | « tout en bas », « fin de la page » | bottom of page | |
| Veille | « veille », « mets toi en veille », « pause handify » | go to sleep | |
| Réveil | « reveille toi », « reveil » | wake up | |
| Écrire un texte | « écris … », « tape … », « dicte … » | type …, write … | jamais d'Entrée ajoutée |
| Ouvrir une application | « ouvre … », « lance … » | open …, launch … | fenêtre existante réutilisée |

Tout le reste (« dans un nouvel onglet, cherche … », « écris à Paul sur WhatsApp … ») part à l'agent. Une phrase de moins de trois mots utiles ne lance jamais de tâche.

## Agent autonome

L'agent lit la fenêtre active, agit, vérifie et continue jusqu'au bout. La page **Agent** montre la tâche, chaque étape et ce qu'il attend de vous.

- **Il pose une question** quand une information manque (destinataire, texte). Répondez simplement à voix haute.
- **Il attend « confirme »** avant tout envoi, paiement, suppression ou fermeture. Dites « confirme » pour continuer, « annule » pour refuser : il cherchera une autre voie ou s'arrêtera.
- **« Stop »**, le bouton **Arrêter la tâche** ou **Ctrl+Alt+Échap** l'interrompent immédiatement, même en plein mouvement de souris.

Exemples qui fonctionnent bien :

- « Dans un nouvel onglet, cherche la météo à Cotonou. »
- « Cherche Anthropic sur LinkedIn. »
- « Ouvre le Bloc-notes et écris : liste de courses. »
- « Écris à Paul sur WhatsApp que j'arrive dans dix minutes. » (attend « confirme » avant l'envoi)

Préférences (page Agent) : navigateur **Google Chrome** imposé, WhatsApp en **web dans Chrome** ou **application**.

## Mémoire

- « Retiens que Paul, c'est Paul Agossou sur WhatsApp. »
- « Retiens que je préfère les réponses courtes. »

L'agent consulte cette mémoire à chaque tâche. La page **Agent** liste les souvenirs (bouton corbeille pour en effacer un) et les dernières tâches. Fichier : `%APPDATA%\Handify\memory.json`, sur ce PC uniquement.

## Réglages

| Réglage | Où | Effet |
|---|---|---|
| Vitesse du curseur, lissage | Calibration | Plus vif ou plus stable |
| Seuil de clic | Calibration | Écart pouce-index pour cliquer ; le relâchement suit automatiquement (+0,15) |
| Maintien pour glisser | Calibration | Durée de pincement avant de saisir |
| Confirmation d'un geste | Calibration | Images identiques avant de changer de mode |
| Main dominante | Calibration | Celle qui pilote si deux mains sont visibles |
| Confiance de présence | Calibration | Plus bas : main gardée même floue ; plus haut : moins de fausses mains |
| Mains libres, mot « Handify » | Agent | Micro ouvert en continu, avec ou sans mot d'appel |
| WhatsApp web / application | Agent | Chemin utilisé par l'agent |

Tout est enregistré dans `%APPDATA%\Handify\config.json`. L'état du contrôle est conservé au redémarrage du moteur, sauf après un STOP.

## Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| HANDIFY entend mais ne fait rien | Contrôle désactivé (après un STOP) | Bouton **Activer le contrôle** (bandeau en haut des pages) |
| « mal entendu » dans l'historique | Bruit, voix lointaine, TV | Parlez plus près du micro ; en mains libres, commencez par « Handify » |
| « Groq est saturé, je patiente » | Quota gratuit de Groq (8 000 jetons/min par modèle) | Rien à faire : l'agent attend ou change de modèle |
| « Accès refusé par Groq depuis ce réseau » | VPN ou réseau bloqué par Groq | Coupez le VPN ; en attendant, transcription locale |
| La main est perdue souvent | Contre-jour, main trop loin | Lumière de face, 40-70 cm, baissez la confiance de présence |
| Clics involontaires | Seuil de clic trop haut | Baissez-le dans Calibration en surveillant la jauge |
| « Démarrage du moteur… » qui reste | Python ou modèles manquants | Vérifiez `engine\.venv` et `scripts\download_models.py`, puis `%APPDATA%\Handify\engine-console.log` |
| Ctrl+Alt+Échap sans effet | Raccourci pris par une autre application | Message dans `engine.log` ; utilisez le bouton STOP |
