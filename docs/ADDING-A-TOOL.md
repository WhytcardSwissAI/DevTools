# Ajouter un outil au repo DevTools

Un outil = un **plugin** sous `plugins/<nom>/`. Il est utilisable à la fois comme
commande Claude Code (`/<nom>`) et comme CLI brute (`bin/`).

## Règles non négociables

1. **Zéro hardcode.** Aucun chemin absolu, aucun nom de projet/utilisateur figé
   dans le code. Tout passe par arguments, config JSON ou détection automatique.
2. **Multifonction et calibré.** Une CLI claire (`--help`), des défauts sûrs, des
   sorties exploitables (JSON + lisible quand pertinent).
3. **Stdlib d'abord.** Préférer la bibliothèque standard. Si une dépendance est
   indispensable, la déclarer et la rendre optionnelle quand c'est possible.
4. **Boucle qualité.** Tester sur des cas réels, corriger faux positifs et
   lenteurs, relancer jusqu'à l'optimal avant de livrer.

## Structure d'un plugin

```
plugins/<nom>/
├── .claude-plugin/
│   └── plugin.json          # name, version, description, author, license, keywords
├── commands/
│   └── <nom>.md             # slash command : frontmatter (description, argument-hint) + marche à suivre
├── bin/
│   └── <moteur>.py          # le moteur, exécutable en CLI, paramétré par args
└── README.md                # usage, schéma de config, exemples
```

Dans `commands/<nom>.md`, référencer le moteur via `${CLAUDE_PLUGIN_ROOT}/bin/…`
(variable injectée par Claude Code, jamais un chemin en dur).

## Déclarer le plugin

1. Ajouter une entrée dans `.claude-plugin/marketplace.json` (`plugins[]`).
2. Ajouter une entrée dans `registry.json` (`tools[]`) pour le catalogue CLI.
3. Mettre à jour le tableau du `README.md` racine.

## Vérifier

- `python plugins/<nom>/bin/<moteur>.py --help` fonctionne.
- Un `--dry-run` (si applicable) montre l'effet sans rien modifier.
- Aucune occurrence de chemin/nom en dur :
  `grep -rIn "C:\\\\Users\\|/home/\\|jerome\\|whytcard" plugins/<nom>/bin` doit être vide
  (hors exemples génériques dans les commentaires).
