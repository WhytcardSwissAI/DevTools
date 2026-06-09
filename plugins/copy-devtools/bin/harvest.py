#!/usr/bin/env python3
"""
harvest — récolte les outils de dev depuis un index pcscan vers un hub structuré.

Filtre un index.json produit par pcscan pour ne garder que les OUTILS de dev
(serveurs MCP, plugins, extensions VSCode/Chrome, scripts/CLI) et les copie
proprement (sans artefacts de build) dans un dossier classé par catégorie.

100% générique : aucune valeur en dur. Tout vient des arguments ou d'un fichier
de config JSON optionnel (--config). Tourne sur n'importe quel PC.

Usage:
    python harvest.py --index <index.json> --dest <dossier-cible> [--config rules.json] [--dry-run]

Le format de l'index attendu est celui de pcscan (champs: path, leaf, stack,
signals, is_primary). Voir le plugin pcscan.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

# --- Règles de classification par défaut (surchargées par --config) --------

DEFAULT_RULES = {
    # Dossiers à ne jamais copier (artefacts de build / lourds)
    "build_artifacts": [
        "node_modules", ".next", "dist", "build", "out", ".turbo",
        "__pycache__", ".venv", "venv", ".cache", "coverage",
        ".pytest_cache", "target", ".output", ".nuxt", ".git",
    ],
    # category -> { stacks: [...], signals: [...], path_contains: [...] }
    # Premier match gagne, dans l'ordre des catégories ci-dessous.
    "categories": {
        "mcp-servers": {
            "stacks": ["mcp-server"],
            "signals": ["mcp-tagged"],
            "path_contains": ["mcp-servers", "03-MCP-Servers"],
        },
        "claude-plugins": {
            "stacks": [],
            "signals": ["claude-plugin"],
            "path_contains": ["04-Plugins", "/plugins/", "\\plugins\\"],
        },
        "chrome-extensions": {
            "stacks": [],
            "signals": ["chrome-extension"],
            "path_contains": ["chrome-extension", "extensions/chrome", "extensions\\chrome"],
        },
        "vscode-extensions": {
            "stacks": [],
            "signals": ["vscode-extension"],
            "path_contains": ["extensions/vscode", "extensions\\vscode"],
        },
        "scripts-tools": {
            "stacks": ["electron-desktop", "tauri-desktop"],
            "signals": [],
            "path_contains": ["06-Tools", "scripts", "tools"],
        },
    },
    # Noms (leaf) explicitement exclus — vide par défaut, à remplir via --config
    "exclude_names": [],
    # Exclure les leaf commençant par '.' (sous-dossiers cachés, pas des projets)
    "exclude_dotfiles": True,
    # Ne traiter que les entrées primaires (dédupliquées) de l'index
    "primary_only": True,
}


def load_rules(config_path):
    rules = json.loads(json.dumps(DEFAULT_RULES))  # deep copy
    if config_path:
        user = json.loads(Path(config_path).read_text(encoding="utf-8"))
        for key, val in user.items():
            if isinstance(val, dict) and isinstance(rules.get(key), dict):
                rules[key].update(val)
            else:
                rules[key] = val
    return rules


def classify(entry, rules):
    name = entry.get("leaf", "")
    stacks = set(entry.get("stack", []))
    signals = set(entry.get("signals", []))
    path = entry.get("path", "")

    if rules.get("exclude_dotfiles", True) and name.startswith("."):
        return None
    if name in set(rules.get("exclude_names", [])):
        return None

    for category, crit in rules.get("categories", {}).items():
        if stacks & set(crit.get("stacks", [])):
            return category
        if signals & set(crit.get("signals", [])):
            return category
        if any(frag in path for frag in crit.get("path_contains", [])):
            return category
    return None


def copy_clean(src: Path, dst: Path, artifacts):
    if dst.exists():
        return "exists"
    dst.parent.mkdir(parents=True, exist_ok=True)
    artifact_set = set(artifacts)

    def ignore(directory, contents):
        return [c for c in contents if c in artifact_set]

    shutil.copytree(str(src), str(dst), ignore=ignore)
    return "copied"


def dir_size_mb(path: Path):
    total = 0
    for f in path.rglob("*"):
        if f.is_file():
            try:
                total += f.stat().st_size
            except OSError:
                pass
    return total / 1024 / 1024


def existing_leaf_names(dest: Path):
    """Noms déjà présents dans dest (1 et 2 niveaux) pour éviter les doublons."""
    names = set()
    if not dest.exists():
        return names
    for sub in dest.iterdir():
        if sub.is_dir():
            names.add(sub.name)
            for subsub in sub.iterdir():
                if subsub.is_dir():
                    names.add(subsub.name)
    return names


def main(argv=None):
    parser = argparse.ArgumentParser(description="Récolte les outils de dev depuis un index pcscan.")
    parser.add_argument("--index", required=True, help="Chemin de l'index.json produit par pcscan.")
    parser.add_argument("--dest", required=True, help="Dossier hub de destination.")
    parser.add_argument("--config", help="Fichier JSON de règles (surcharge les défauts).")
    parser.add_argument("--dry-run", action="store_true", help="Affiche sans copier.")
    args = parser.parse_args(argv)

    index_path = Path(args.index)
    if not index_path.exists():
        print(f"[harvest] index introuvable: {index_path}", file=sys.stderr)
        return 2

    dest = Path(args.dest)
    rules = load_rules(args.config)
    data = json.loads(index_path.read_text(encoding="utf-8"))
    existing = existing_leaf_names(dest)

    stats = {"copied": 0, "exists": 0, "excluded": 0, "missing": 0}
    log = []

    for entry in data:
        if rules.get("primary_only", True) and not entry.get("is_primary", True):
            stats["excluded"] += 1
            continue

        category = classify(entry, rules)
        if category is None:
            stats["excluded"] += 1
            continue

        name = entry["leaf"]
        src = Path(entry["path"])

        if not src.exists():
            log.append(f"  MANQUANT  {name}")
            stats["missing"] += 1
            continue
        if name in existing:
            log.append(f"  EXISTE    {category}/{name}")
            stats["exists"] += 1
            continue

        dst = dest / category / name
        if args.dry_run:
            log.append(f"  [DRY]     {category}/{name}  <-  {src}")
            stats["copied"] += 1
        else:
            result = copy_clean(src, dst, rules["build_artifacts"])
            if result == "copied":
                log.append(f"  COPIE     {category}/{name}  ({dir_size_mb(dst):.1f}Mo)")
                stats["copied"] += 1
            else:
                log.append(f"  EXISTE    {category}/{name}")
                stats["exists"] += 1

    print("\n=== harvest ===")
    for line in log:
        print(line)
    print(
        f"\nCopies: {stats['copied']}  |  Deja present: {stats['exists']}"
        f"  |  Manquants: {stats['missing']}  |  Exclus: {stats['excluded']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
