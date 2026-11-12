# HANDIFY : application de bureau

Interface Tauri 2 + React 19 de HANDIFY. Voir le [README principal](../README.md) pour l'installation complète.

```powershell
npm install
npm run tauri dev     # lance l'interface et le moteur Python (../engine/.venv)
npx tsc --noEmit      # vérification des types
npm run tauri build   # binaire Windows (le moteur Python doit être installé à côté)
```

| Fichier | Rôle |
|---|---|
| `src/App.tsx` | navigation, thème clair/sombre |
| `src/pages/Control.tsx` | caméra, activation du contrôle, voix, mesures |
| `src/pages/Agent.tsx` | tâche en cours, mains libres, préférences, mémoire |
| `src/pages/Calibration.tsx` | réglages et diagnostic de la main en direct |
| `src/Overlay.tsx` | panneau flottant toujours visible avec STOP |
| `src/engine.ts` | types et accès à l'API locale du moteur |
| `src-tauri/src/lib.rs` | lancement et surveillance du moteur, STOP de secours, icône de notification |
