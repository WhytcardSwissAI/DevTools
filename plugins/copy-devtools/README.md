# harvest

Récolte, depuis un `index.json` produit par `pcscan`, uniquement les **outils de
dev** (serveurs MCP, plugins, extensions VSCode/Chrome, scripts/CLI) et les copie
proprement — sans `node_modules`, `.next`, `target`, etc. — dans un hub classé
par catégorie.

## Usage

```bash
# Aperçu (rien n'est copié)
python bin/harvest.py --index <index.json> --dest <dossier> --dry-run

# Copie réelle
python bin/harvest.py --index <index.json> --dest <dossier>

# Avec règles personnalisées
python bin/harvest.py --index <index.json> --dest <dossier> --config rules.json
```

## Catégories par défaut

`mcp-servers`, `claude-plugins`, `chrome-extensions`, `vscode-extensions`,
`scripts-tools`. Le premier critère qui matche gagne (par stack, signal, ou
fragment de chemin).

## Schéma de config (`--config`)

JSON qui surcharge les défauts. Champs supportés :

```json
{
  "build_artifacts": ["node_modules", ".next", "target"],
  "exclude_names": ["nom-de-projet-a-ignorer"],
  "exclude_dotfiles": true,
  "primary_only": true,
  "categories": {
    "mcp-servers": {
      "stacks": ["mcp-server"],
      "signals": ["mcp-tagged"],
      "path_contains": ["03-MCP-Servers"]
    }
  }
}
```

## Zéro hardcode

Aucune liste de projets spécifique dans le code : les exclusions propres à un PC
se déclarent dans `--config`. `--index` et `--dest` sont toujours explicites.
