# Contribuer à HANDIFY

Merci de votre intérêt ! Les contributions sont bienvenues : corrections, nouvelles commandes vocales, gestes, adaptateurs d'applications, traductions, documentation.

## Mise en place

Suivez l'[installation](README.md#installation), puis :

```powershell
cd engine
.venv\Scripts\python -m pytest -q   # doit rester vert
cd ..\desktop
npx tsc --noEmit
```

## Règles

1. **Sécurité d'abord.** Toute action sur Windows passe par `InputGate`. Une action irréversible ou sortante doit être classée à risque dans `agent/tools.py`, avec un test. Le risque n'est jamais délégué au LLM.
2. **Testez sans réseau.** Les tests utilisent un faux backend (`FakeIO`), un faux écran et un faux LLM ; aucun appel à Groq.
3. **Mesurez.** Pour la vision ou la voix, indiquez dans la PR le matériel, les images/s, la latence ou le taux d'erreur avant/après.
4. **Textes affichés en français**, phrases courtes, sans jargon ; commentaires de code en français.
5. **Licences.** N'ajoutez que des dépendances ou modèles compatibles avec un usage commercial (voir [docs/RESEARCH_AND_TECH_SELECTION.md](docs/RESEARCH_AND_TECH_SELECTION.md)).

## Ajouter une commande vocale

Ajoutez une règle dans `RULES` (`engine/handify/voice/commands.py`) : motif sur le texte normalisé (minuscules, sans accents ni ponctuation) et `Action`. Ajoutez un cas dans `tests/test_voice.py`.

## Proposer une PR

Une PR par sujet, description de ce qui change et pourquoi, tests verts. Pour un changement important, ouvrez d'abord une issue pour en discuter.
