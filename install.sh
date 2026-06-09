#!/usr/bin/env bash
# DevTools — installeur macOS / Linux
# Usage : curl -fsSL https://raw.githubusercontent.com/WhytcardSwissAI/DevTools/main/install.sh | bash
# Clone (ou met à jour) le repo et expose les moteurs CLI. Aucun chemin en dur.
set -euo pipefail

REPO="${DEVTOOLS_REPO:-https://github.com/WhytcardSwissAI/DevTools.git}"
TARGET="${DEVTOOLS_HOME:-$HOME/.devtools}"

echo "[DevTools] cible : $TARGET"

command -v git >/dev/null 2>&1 || { echo "git est requis et introuvable." >&2; exit 1; }
if ! command -v python3 >/dev/null 2>&1 && ! command -v python >/dev/null 2>&1; then
  echo "[DevTools] avertissement : python introuvable, les moteurs Python ne tourneront pas." >&2
fi

if [ -d "$TARGET/.git" ]; then
  echo "[DevTools] mise à jour..."
  git -C "$TARGET" pull --ff-only
else
  echo "[DevTools] clonage..."
  git clone --depth 1 "$REPO" "$TARGET"
fi

if [ -f "$TARGET/registry.json" ] && command -v python3 >/dev/null 2>&1; then
  echo ""
  echo "[DevTools] outils disponibles :"
  python3 - "$TARGET/registry.json" <<'PY'
import json, sys
reg = json.load(open(sys.argv[1], encoding="utf-8"))
for t in reg.get("tools", []):
    print(f"  - {t['name']:<14} {t['description']}")
PY
fi

echo ""
echo "[DevTools] prêt. Exemple :"
echo "  python3 \"$TARGET/plugins/pcscan/bin/pcscan.py\" scan --roots \"\$HOME/Desktop\" --out ./out"
echo ""
echo "Dans Claude Code : /plugin marketplace add WhytcardSwissAI/DevTools"
