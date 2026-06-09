---
description: Inventorier les projets d'un PC (stacks, doublons) et générer index/rapport/CSV/arbre
argument-hint: "[--roots <dir>...] [--out <dir>]"
---

# /pcscan — Inventaire des projets du PC

Lance le scanner de projets `pcscan` livré avec ce plugin pour inventorier et
dédupliquer les projets présents sur les disques indiqués.

Le moteur est à `${CLAUDE_PLUGIN_ROOT}/bin/pcscan.py` (Python 3, stdlib uniquement).

## Marche à suivre

1. Déterminer les racines à scanner depuis `$ARGUMENTS`. Si l'utilisateur n'en
   donne pas, demander ou proposer des racines par défaut adaptées à l'OS
   (ex. le Bureau de l'utilisateur courant, un disque secondaire). Ne jamais
   coder de chemin en dur — déduire du contexte.

2. Exécuter le scan :

   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/bin/pcscan.py" scan --roots <racines> --out <dossier-sortie>
   ```

   Sorties générées dans `<dossier-sortie>` : `index.json` (machine), `report.md`
   (lisible), `catalog.csv`, `tree.md`.

3. Résumer à l'utilisateur : nombre de projets, uniques, doublons, et pointer
   les fichiers de sortie cliquables.

4. Si l'utilisateur veut ensuite rassembler les outils de dev trouvés, enchaîner
   sur `/harvest` (plugin harvest) en lui passant l'`index.json` produit ici.

## Notes

- `pcscan` détecte les stacks (next, rust, python, mcp-server, tauri, …) et des
  signaux (ai, chrome-extension, claude-plugin, mcp-tagged, …).
- La déduplication se fait par remote git + hash de contenu ; la version
  "primaire" retenue est la plus récemment modifiée.
- Une config optionnelle `pcscan.config.json` peut affiner les marqueurs et
  exclusions (voir `bin/pcscan.config.example.json`).
