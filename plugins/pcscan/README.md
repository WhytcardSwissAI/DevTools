# pcscan

Inventaire et recherche des projets présents sur un PC. Détecte les stacks et
signaux, déduplique par remote git + hash de contenu, et produit plusieurs
sorties exploitables.

## Usage

```bash
python bin/pcscan.py scan --roots <dir>... --out <dossier-sortie>
```

Sorties dans `<dossier-sortie>` :

- `index.json` — catalogue machine-lisible (consommé par `harvest`)
- `report.md` — rapport lisible (totaux, doublons)
- `catalog.csv` — tableur
- `tree.md` — arbre des projets

## Détection

- **Stacks** : next, astro, express, react-native, flutter, electron-desktop,
  tauri-desktop, rust, python, mcp-server, …
- **Signaux** : ai, auth, db, payment, i18n, scrape, chrome-extension,
  claude-plugin, mcp-tagged.
- **Dédup** : la version « primaire » d'un projet dupliqué est la plus
  récemment modifiée.

## Config optionnelle

Copier `bin/pcscan.config.example.json` en `pcscan.config.json` pour affiner
marqueurs et exclusions. Aucun chemin n'est codé en dur dans le moteur.

## Zéro hardcode

Toutes les racines et sorties sont des arguments. Le moteur tourne tel quel sur
n'importe quel PC (Windows, macOS, Linux), Python 3 stdlib uniquement.
