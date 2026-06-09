# DevTools — écosystème d'outils de développement WhytCard

Boîte à outils générique et capitalisable pour développer plus vite, depuis
**n'importe quel PC**. Chaque outil est calibré (CLI claire, défauts sûrs,
sorties exploitables) et **sans aucun hardcode** : ni chemin, ni nom de projet
figé. Paramétrage par arguments, config JSON ou détection automatique.

Deux façons de s'en servir : comme **marketplace de plugins Claude Code**
(usage automatique depuis Claude) ou comme **CLI brute** (usage hors Claude).

---

## 1. Utilisation via Claude Code (recommandé)

Depuis n'importe quel PC où Claude Code est installé :

```
/plugin marketplace add WhytcardSwissAI/DevTools
/plugin install pcscan
/plugin install harvest
```

Les commandes deviennent disponibles : `/pcscan`, `/harvest`, …
Mise à jour : `/plugin marketplace update whytcard-devtools`.

## 2. Utilisation en CLI brute (sans Claude)

```bash
# Windows (PowerShell)
irm https://raw.githubusercontent.com/WhytcardSwissAI/DevTools/main/install.ps1 | iex

# macOS / Linux
curl -fsSL https://raw.githubusercontent.com/WhytcardSwissAI/DevTools/main/install.sh | bash
```

Le script clone le repo et expose les moteurs (`bin/*.py`) ; ensuite :

```bash
python <repo>/plugins/pcscan/bin/pcscan.py scan --roots <dir>... --out ./out
python <repo>/plugins/copy-devtools/bin/harvest.py --index ./out/index.json --dest ./hub
```

---

## Outils disponibles

| Outil | Commande | Rôle | Stack |
|---|---|---|---|
| **pcscan** | `/pcscan` | Inventaire + dédup des projets d'un PC (stacks, signaux, doublons) → index JSON / rapport / CSV / arbre | Python (stdlib) |
| **harvest** | `/harvest` | Récolte les outils de dev d'un index pcscan vers un hub structuré, sans artefacts de build | Python (stdlib) |

Le catalogue machine-lisible complet est dans [`registry.json`](registry.json).

---

## Principes

- **Zéro hardcode** : aucun chemin/nom en dur. Tout est paramétrable.
- **Générique d'abord** : un outil doit tourner sur tout PC, pas seulement celui de son auteur.
- **Pensé produit** : CLI claire, README, défauts sûrs, sorties exploitables.
- **Boucle qualité** : un outil qui produit un faux positif ou qui est lent se corrige et se relance jusqu'à l'optimal.

## Ajouter un outil

Voir [`docs/ADDING-A-TOOL.md`](docs/ADDING-A-TOOL.md). En résumé : créer
`plugins/<nom>/` avec `.claude-plugin/plugin.json`, `commands/<nom>.md`, le moteur
dans `bin/`, un `README.md`, puis déclarer le plugin dans
`.claude-plugin/marketplace.json` et `registry.json`.

## Licence

MIT — voir [`LICENSE`](LICENSE).
