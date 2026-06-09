---
description: Récolter les outils de dev d'un index pcscan vers un hub structuré, sans artefacts de build
argument-hint: "--index <index.json> --dest <dossier> [--config rules.json] [--dry-run]"
---

# /harvest — Rassembler les outils de dev

Récolte, depuis un `index.json` produit par `/pcscan`, uniquement les OUTILS de
dev (serveurs MCP, plugins, extensions VSCode/Chrome, scripts/CLI) et les copie
proprement — sans `node_modules`, `.next`, `target`, etc. — dans un hub classé
par catégorie.

Le moteur est à `${CLAUDE_PLUGIN_ROOT}/bin/harvest.py` (Python 3, stdlib).

## Marche à suivre

1. Récupérer `--index` et `--dest` depuis `$ARGUMENTS`. Si l'index n'est pas
   fourni, le produire d'abord via `/pcscan`. Ne jamais supposer de chemin en dur.

2. Lancer d'abord un **dry-run** pour montrer ce qui sera copié :

   ```bash
   python "${CLAUDE_PLUGIN_ROOT}/bin/harvest.py" --index <index.json> --dest <dossier> --dry-run
   ```

3. Si le résultat convient, relancer sans `--dry-run` pour copier réellement.

4. Pour affiner le tri (exclure des noms précis, ajouter des règles de catégorie),
   passer un `--config rules.json` qui surcharge les défauts (voir le README du
   plugin pour le schéma).

5. Résumer : nombre copié, déjà présents, exclus, et l'arborescence finale du hub.

## Notes

- Classification config-driven : par stack (`mcp-server`, …), par signal
  (`claude-plugin`, `chrome-extension`, …) ou par fragment de chemin.
- Aucune liste de projets en dur : les exclusions spécifiques se déclarent dans
  le `--config`, jamais dans le code.
