#!/usr/bin/env python3
"""
pcscan - generic PC project inventory & fast search tool.

Stdlib only. Cross-platform. No hardcoded paths.
Scans one or more roots, detects code projects (by markers), extracts what each
one IS (stack, signals, description), deduplicates real copies by last-content
update, and emits a rich, reusable report (JSON index + Markdown + CSV + tree).

Then `search` / `dupes` / `tree` query the cached index instantly.

Usage:
    python pcscan.py scan  --roots E:\\ C:\\Users\\me\\Desktop --out ./out
    python pcscan.py scan  --all-drives
    python pcscan.py search whatsapp --in name,desc,readme
    python pcscan.py search --stack next --signal payment
    python pcscan.py dupes
    python pcscan.py tree  --roots E:\\ --projects-only

Design goals: generic (sells/reuses on any machine), safe defaults, no deps.
"""
from __future__ import annotations

import argparse
import csv
import fnmatch
import hashlib
import json
import os
import re
import sys
from datetime import datetime

VERSION = "1.0.0"

# --------------------------------------------------------------------------- #
# Configuration (overridable via --config JSON, args, or auto-detection)
# --------------------------------------------------------------------------- #

# A directory is a "project root" if it directly contains one of these.
MARKERS = [
    ".git", "package.json", "Cargo.toml", "pyproject.toml", "go.mod",
    "composer.json", "tauri.conf.json", "deno.json", "pubspec.yaml",
    "pom.xml", "build.gradle", "Gemfile", "requirements.txt",
    "manifest.json", "plugin.json", "marketplace.json",
]
MARKER_GLOBS = [
    "astro.config.*", "next.config.*", "vite.config.*",
    "svelte.config.*", "nuxt.config.*",
]

# Never descend into these (noise / build artefacts) - keeps scans fast.
HEAVY_DIRS = {
    "node_modules", ".git", ".next", "dist", "build", "target", ".venv",
    "venv", "env", "vendor", ".turbo", ".cache", "out", ".svelte-kit",
    "coverage", ".pnpm-store", ".vercel", ".idea", ".vscode", "__pycache__",
    ".pytest_cache", ".gradle", "bin", "obj", ".next-devtools",
}
SYSTEM_DIRS = {
    "$RECYCLE.BIN", "$Recycle.Bin", "System Volume Information",
    "Windows", "Program Files", "Program Files (x86)", "ProgramData",
    "AppData", "Application Data",
}

# Stack detection: label -> (dep regex, marker file or None)
STACK_DEP_RULES = [
    ("next", r"\bnext\b"),
    ("astro", r"\bastro\b"),
    ("nuxt", r"\bnuxt\b"),
    ("svelte", r"@sveltejs|svelte"),
    ("vue", r"\bvue\b"),
    ("electron-desktop", r"\belectron\b"),
    ("react-native", r"react-native"),
    ("express", r"\bexpress\b|\bfastify\b|\bhono\b"),
    ("mcp-server", r"@modelcontextprotocol"),
]
SIGNAL_DEP_RULES = [
    ("auth", r"next-auth|better-auth|@clerk|lucia|@auth/"),
    ("db", r"prisma|drizzle|@supabase|@neondatabase|\bpg\b|mongoose|postgres|sqlite"),
    ("payment", r"\bstripe\b|lemonsqueezy|paddle"),
    ("ai", r"@google/genai|@google-cloud/vertexai|\bopenai\b|@anthropic|ai-sdk|@ai-sdk|langchain|ollama"),
    ("scrape", r"playwright|puppeteer|cheerio|firecrawl"),
    ("i18n", r"next-intl|i18next|paraglide|react-i18next"),
    ("realtime", r"socket\.io|\bws\b|pusher|ably|partykit"),
]

README_MAX = 400

# --------------------------------------------------------------------------- #
# Classification (for the `workspace` command). All defaults are GENERIC -
# machine-specific vocabulary belongs in --config, never hardcoded here.
# --------------------------------------------------------------------------- #

# Path fragments that mark a project as an old version / backup / scratch copy.
ARCHIVE_HINTS = [
    os.sep + "old" + os.sep, os.sep + "ancien" + os.sep, os.sep + "legacy" + os.sep,
    os.sep + "backup" + os.sep, os.sep + "_archive" + os.sep, "- copie",
    "workspace-20", "portfolio-clean", "-historic", os.sep + "trash" + os.sep,
]

# Generic functional domains: domain -> keyword substrings matched against
# leaf + pkg_name + description + keywords + readme (lowercased).
# Override or extend per machine via config {"domains": {...}}.
DEFAULT_DOMAINS = {
    "communication": ["whatsapp", "mail", "email", "discord", "slack", "chat",
                       "messaging", "sms", "telegram", "inbox"],
    "productivity": ["planner", "planning", "task", "todo", "tracker", "kanban",
                     "note", "transcription", "transcript", "prompt", "calendar", "agenda"],
    "finance": ["tax", "accounting", "invoice", "billing", "finance",
                "controlling", "budget", "expense", "fiscal"],
    "education": ["learn", "course", "exam", "quiz", "flashcard", "edtech", "tutor"],
    "ecommerce": ["shop", "store", "cart", "ecommerce", "checkout"],
    "web-builder": ["builder", "clone", "landing", "portfolio", "website",
                    "webclone", "vitrine", "template", "cms", "refonte"],
    "marketing": ["seo", "outreach", "lead", "crm", "campaign", "newsletter",
                  "growth", "revenue"],
    "games": ["game", "emulator", "gameboy", "pvp", "arcade", "puzzle"],
    "trading": ["trading", "invest", "crypto", "stock", "bourse", "farm"],
    "ai-agents": ["agent", "orchestrat", "llm", "gguf", "rag", "chatbot",
                  "copilot", "assistant", "swarm", "brain"],
    "security": ["osint", "fraud", "security", "pentest", "sysadmin",
                 "monitoring", "diagnostic", "governance"],
    "media": ["video", "audio", "image", "photo", "music", "podcast"],
    "devtools": ["cli", "sdk", "scaffold", "generator", "boilerplate"],
}


def default_roots(all_drives: bool = False) -> list[str]:
    """Generic, safe defaults: the user's home, optionally all fixed drives."""
    roots = [os.path.expanduser("~")]
    if all_drives and os.name == "nt":
        try:
            import ctypes
            bitmask = ctypes.windll.kernel32.GetLogicalDrives()
            for i in range(26):
                if bitmask & (1 << i):
                    letter = f"{chr(65 + i)}:\\"
                    if letter not in roots:
                        roots.append(letter)
        except Exception:
            pass
    elif all_drives:
        roots.append("/")
    return roots


def load_config(path: str | None) -> dict:
    if not path:
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] could not read config {path}: {exc}", file=sys.stderr)
        return {}


# --------------------------------------------------------------------------- #
# Detection
# --------------------------------------------------------------------------- #

def is_project_root(path: str) -> str | None:
    """Return the marker name if `path` is a project root, else None."""
    try:
        entries = os.listdir(path)
    except OSError:
        return None
    eset = set(entries)
    for m in MARKERS:
        if m in eset:
            return m
    for g in MARKER_GLOBS:
        for e in entries:
            if fnmatch.fnmatch(e.lower(), g):
                return e
    return None


def iter_project_roots(roots, max_depth, exclude):
    """Yield (path, marker). Stops descending once a project root is found."""
    exclude = set(exclude) | HEAVY_DIRS | SYSTEM_DIRS
    stack = [(os.path.abspath(r), 1) for r in roots if os.path.isdir(r)]
    seen = set()
    while stack:
        path, depth = stack.pop()
        rp = os.path.realpath(path)
        if rp in seen or depth > max_depth:
            continue
        seen.add(rp)
        # Skip junctions/symlinks (reparse points). os.path.islink misses Windows
        # junctions, so use the attribute-based check - otherwise a generated
        # workspace full of junctions gets re-scanned via its own links.
        if is_reparse(path):
            continue
        marker = is_project_root(path)
        if marker:
            yield path, marker
            continue
        try:
            with os.scandir(path) as it:
                for entry in it:
                    if not entry.is_dir(follow_symlinks=False):
                        continue
                    if entry.name in exclude:
                        continue
                    if is_reparse(entry.path):
                        continue
                    stack.append((entry.path, depth + 1))
        except OSError:
            continue


# --------------------------------------------------------------------------- #
# Analysis
# --------------------------------------------------------------------------- #

def read_json(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return json.load(fh)
    except Exception:  # noqa: BLE001
        return {}


def package_meta(proj: str):
    pj = os.path.join(proj, "package.json")
    if not os.path.isfile(pj):
        return None, None, None, ""
    j = read_json(pj)
    name = j.get("name")
    desc = j.get("description")
    kw = j.get("keywords")
    kw = ", ".join(kw) if isinstance(kw, list) else (kw or None)
    deps = []
    for key in ("dependencies", "devDependencies"):
        d = j.get(key)
        if isinstance(d, dict):
            deps.extend(d.keys())
    return name, desc, kw, " ".join(deps).lower()


def detect_stack(proj: str, deps: str) -> list[str]:
    st: list[str] = []
    if os.path.isfile(os.path.join(proj, "Cargo.toml")):
        st.append("rust")
    if os.path.isfile(os.path.join(proj, "pyproject.toml")) or os.path.isfile(os.path.join(proj, "requirements.txt")):
        st.append("python")
    if os.path.isfile(os.path.join(proj, "go.mod")):
        st.append("go")
    if os.path.isfile(os.path.join(proj, "pubspec.yaml")):
        st.append("flutter")
    if os.path.isdir(os.path.join(proj, "src-tauri")) or os.path.isfile(os.path.join(proj, "tauri.conf.json")) or "@tauri" in deps:
        st.append("tauri-desktop")
    for label, rx in STACK_DEP_RULES:
        if re.search(rx, deps):
            st.append(label)
    return st


def detect_signals(proj: str, deps: str, leaf: str, kw: str | None) -> list[str]:
    sig: list[str] = []
    for label, rx in SIGNAL_DEP_RULES:
        if re.search(rx, deps):
            sig.append(label)
    if os.path.isdir(os.path.join(proj, ".claude-plugin")) or os.path.isfile(os.path.join(proj, "plugin.json")):
        sig.append("claude-plugin")
    mf = os.path.join(proj, "manifest.json")
    if os.path.isfile(mf) and "manifest_version" in read_json(mf):
        sig.append("chrome-extension")
    if "mcp" in leaf.lower() or (kw and "mcp" in kw.lower()):
        if "mcp-server" not in sig:
            sig.append("mcp-tagged")
    return sig


def read_readme(proj: str) -> str | None:
    cand = None
    try:
        for e in os.listdir(proj):
            low = e.lower()
            if low.startswith("readme"):
                cand = os.path.join(proj, e)
                break
        if cand is None:
            for e in os.listdir(proj):
                if e.lower().endswith(".md"):
                    cand = os.path.join(proj, e)
                    break
    except OSError:
        return None
    if not cand:
        return None
    try:
        with open(cand, "r", encoding="utf-8", errors="ignore") as fh:
            txt = fh.read(4000)
    except OSError:
        return None
    txt = re.sub(r"```[\s\S]*?```", " ", txt)
    txt = re.sub(r"[#>*_\[\]\(\)`]", " ", txt)
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:README_MAX] or None


def content_stats(proj: str, now: float):
    """One walk: max file mtime (capped to now), file count, total size, top-sig."""
    max_mtime = 0.0
    files = 0
    size = 0
    for dirpath, dirnames, filenames in os.walk(proj):
        dirnames[:] = [d for d in dirnames if d not in HEAVY_DIRS]
        for fn in filenames:
            files += 1
            try:
                stt = os.stat(os.path.join(dirpath, fn))
            except OSError:
                continue
            size += stt.st_size
            mt = stt.st_mtime
            if max_mtime < mt <= now:
                max_mtime = mt
    if max_mtime == 0.0:
        try:
            max_mtime = min(os.path.getmtime(proj), now)
        except OSError:
            max_mtime = now
    return max_mtime, files, size


def top_signature(proj: str) -> str:
    try:
        names = sorted(
            e.lower() for e in os.listdir(proj) if e not in HEAVY_DIRS
        )
    except OSError:
        names = []
    h = hashlib.sha1("|".join(names).encode("utf-8")).hexdigest()
    return h[:12]


def git_remote(proj: str) -> str | None:
    cfg = os.path.join(proj, ".git", "config")
    if not os.path.isfile(cfg):
        return None
    in_origin = False
    try:
        with open(cfg, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                t = line.strip()
                if t.startswith("[remote "):
                    in_origin = "origin" in t
                elif t.startswith("["):
                    in_origin = False
                elif in_origin and t.lower().startswith("url"):
                    url = t.split("=", 1)[1].strip().lower()
                    url = re.sub(r"\.git$", "", url)
                    url = re.sub(r"^git@([^:]+):", r"https://\1/", url)
                    return url
    except OSError:
        return None
    return None


def identity_key(leaf, pkg, remote, sig) -> str:
    if remote:
        return f"git:{remote}"
    if pkg:
        return f"pkg:{pkg.lower()}|{sig}"
    return f"sgn:{leaf.lower()}|{sig}"


def analyze(proj: str, marker: str, now: float) -> dict:
    leaf = os.path.basename(proj.rstrip("\\/")) or proj
    name, desc, kw, deps = package_meta(proj)
    stack = detect_stack(proj, deps)
    signals = detect_signals(proj, deps, leaf, kw)
    sig = top_signature(proj)
    remote = git_remote(proj)
    mtime, files, size = content_stats(proj, now)
    return {
        "path": proj,
        "leaf": leaf,
        "drive": (os.path.splitdrive(proj)[0] or "/").rstrip(":\\") or "/",
        "parent": os.path.basename(os.path.dirname(proj)),
        "marker": marker,
        "pkg_name": name,
        "description": desc,
        "keywords": kw,
        "readme": read_readme(proj),
        "stack": stack,
        "signals": signals,
        "git_remote": remote,
        "last_update": datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M"),
        "last_update_ts": mtime,
        "file_count": files,
        "size_mb": round(size / (1024 * 1024), 2),
        "identity": identity_key(leaf, name, remote, sig),
    }


# --------------------------------------------------------------------------- #
# Dedupe
# --------------------------------------------------------------------------- #

def dedupe(items: list[dict]) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for it in items:
        groups.setdefault(it["identity"], []).append(it)
    for grp in groups.values():
        grp.sort(key=lambda x: x["last_update_ts"], reverse=True)
        primary = grp[0]
        for rank, it in enumerate(grp):
            it["is_primary"] = rank == 0
            it["copies"] = len(grp) - 1
            it["primary_path"] = primary["path"]
    return items


# --------------------------------------------------------------------------- #
# Outputs
# --------------------------------------------------------------------------- #

def write_index(items, out_dir) -> str:
    path = os.path.join(out_dir, "index.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(items, fh, ensure_ascii=False, indent=2)
    return path


def write_csv(items, out_dir) -> str:
    path = os.path.join(out_dir, "catalog.csv")
    cols = ["leaf", "is_primary", "copies", "drive", "stack", "signals",
            "last_update", "size_mb", "file_count", "description", "path"]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(cols)
        for it in sorted(items, key=lambda x: x["leaf"].lower()):
            w.writerow([
                it["leaf"], it.get("is_primary"), it.get("copies"), it["drive"],
                "+".join(it["stack"]), "+".join(it["signals"]),
                it["last_update"], it["size_mb"], it["file_count"],
                (it["description"] or "")[:160], it["path"],
            ])
    return path


def _counter(items, field):
    c: dict[str, int] = {}
    for it in items:
        vals = it[field] if isinstance(it[field], list) else [it[field]]
        for v in vals:
            if v:
                c[v] = c.get(v, 0) + 1
    return sorted(c.items(), key=lambda kv: kv[1], reverse=True)


def write_report(items, out_dir, roots) -> str:
    path = os.path.join(out_dir, "report.md")
    primaries = [i for i in items if i.get("is_primary")]
    dups = [i for i in items if not i.get("is_primary")]
    lines = []
    lines.append("# Inventaire PC - pcscan")
    lines.append("")
    lines.append(f"> Genere le {datetime.now().strftime('%Y-%m-%d %H:%M')} - pcscan v{VERSION}")
    lines.append("")
    lines.append(f"- Racines scannees : {', '.join(roots)}")
    lines.append(f"- Projets detectes : {len(items)}")
    lines.append(f"- Projets uniques (primaires) : {len(primaries)}")
    lines.append(f"- Copies/doublons : {len(dups)}")
    lines.append("")
    lines.append("## Repartition par stack")
    lines.append("")
    for name, n in _counter(items, "stack"):
        lines.append(f"- `{name}` : {n}")
    lines.append("")
    lines.append("## Repartition par signal")
    lines.append("")
    for name, n in _counter(items, "signals"):
        lines.append(f"- `{name}` : {n}")
    lines.append("")
    lines.append("## Doublons (par identite reelle)")
    lines.append("")
    by_ident: dict[str, list[dict]] = {}
    for it in items:
        if it.get("copies"):
            by_ident.setdefault(it["identity"], []).append(it)
    if not by_ident:
        lines.append("(aucun)")
    for ident, grp in sorted(by_ident.items()):
        grp.sort(key=lambda x: x["last_update_ts"], reverse=True)
        lines.append(f"### {grp[0]['leaf']}  ({len(grp)} copies)")
        for it in grp:
            tag = "KEEP" if it.get("is_primary") else "dup "
            lines.append(f"- `{tag}` {it['last_update']}  {it['path']}")
        lines.append("")
    lines.append("## Projets (primaires) par disque")
    lines.append("")
    for drive in sorted({i["drive"] for i in primaries}):
        lines.append(f"### Disque {drive}")
        lines.append("")
        rows = sorted((i for i in primaries if i["drive"] == drive),
                      key=lambda x: x["leaf"].lower())
        for it in rows:
            meta = "+".join(it["stack"] + it["signals"]) or "?"
            info = (it["description"] or it["readme"] or "").strip()
            if len(info) > 120:
                info = info[:120] + "..."
            lines.append(f"- **{it['leaf']}** `[{meta}]` {it['last_update']}")
            lines.append(f"  - {it['path']}")
            if info:
                lines.append(f"  - {info}")
        lines.append("")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path


def write_tree(roots, max_depth, exclude, out_path, projects_only):
    exclude = set(exclude) | HEAVY_DIRS | SYSTEM_DIRS
    lines = [f"# Tree (dossiers) - {datetime.now().strftime('%Y-%m-%d %H:%M')}", ""]

    def walk(path, prefix, depth):
        if depth > max_depth:
            return
        try:
            dirs = sorted(
                (e for e in os.scandir(path)
                 if e.is_dir(follow_symlinks=False) and e.name not in exclude
                 and not is_reparse(e.path)),
                key=lambda e: e.name.lower(),
            )
        except OSError:
            return
        for i, d in enumerate(dirs):
            last = i == len(dirs) - 1
            conn = "\\-- " if last else "+-- "
            marker = is_project_root(d.path)
            if projects_only and not marker and not _has_project_below(d.path, exclude, 3):
                continue
            tag = f"  [{marker}]" if marker else ""
            lines.append(f"{prefix}{conn}{d.name}{tag}")
            if marker:
                continue
            walk(d.path, prefix + ("    " if last else "|   "), depth + 1)

    for r in roots:
        if os.path.isdir(r):
            lines.append(f"{r}")
            walk(os.path.abspath(r), "", 1)
            lines.append("")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return out_path


def _has_project_below(path, exclude, budget):
    if budget <= 0:
        return False
    try:
        for e in os.scandir(path):
            if e.is_dir(follow_symlinks=False) and e.name not in exclude:
                if is_project_root(e.path) or _has_project_below(e.path, exclude, budget - 1):
                    return True
    except OSError:
        return False
    return False


# --------------------------------------------------------------------------- #
# Classification + Workspace (junction tree) helpers
# --------------------------------------------------------------------------- #

def _haystack(it: dict) -> str:
    return " ".join(str(it.get(k) or "") for k in
                    ("leaf", "pkg_name", "description", "keywords", "readme")).lower()


def domain_of(it: dict, domains: dict) -> str | None:
    hay = _haystack(it)
    best = None
    for dom, words in domains.items():
        if any(w in hay for w in words):
            return dom  # first match wins (dict order = priority)
    return best


def classify(it: dict, domains: dict) -> list[str]:
    """Return category path segments, e.g. ['apps','finance'] or ['_archive']."""
    path_low = it["path"].lower()
    if any(h in path_low for h in ARCHIVE_HINTS):
        return ["_archive"]
    st, sg = set(it["stack"]), set(it["signals"])
    leaf = it["leaf"].lower()
    if {"tauri-desktop", "electron-desktop"} & st:
        top = "desktop"
    elif "chrome-extension" in sg or "vscode-extension" in sg:
        top = "extensions"
    elif "mcp-server" in st or "mcp-tagged" in sg:
        top = "mcp-servers"
    elif "claude-plugin" in sg:
        top = "ia-plugins"
    elif re.search(r"template|monorepo|boilerplate|\bsdk\b|\blib\b|base-stack", leaf):
        top = "libs-tools"
    elif {"rust", "python", "go"} & st and not ({"next", "astro", "nuxt", "svelte", "vue"} & st):
        top = "libs-tools"
    elif "astro" in st or ("next" in st and not ({"db", "auth", "payment"} & sg)):
        top = "sites"
    elif {"next", "nuxt", "svelte", "vue"} & st:
        top = "apps"
    else:
        top = "other"
    dom = domain_of(it, domains)
    return [top, dom] if dom else [top]


_INVALID = re.compile(r'[\\/:\*\?"<>\|]+')


def slugify(name: str) -> str:
    s = _INVALID.sub("-", name).strip().strip(".")
    s = re.sub(r"\s+", "-", s)
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "unnamed"


def is_reparse(path: str) -> bool:
    """True if path is a junction / symlink (a reparse point), not a real dir."""
    try:
        import stat as _stat
        attrs = os.lstat(path).st_file_attributes  # type: ignore[attr-defined]
        return bool(attrs & _stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except (OSError, AttributeError):
        return os.path.islink(path)


def remove_link(path: str) -> bool:
    """Remove a junction/symlink ONLY (never follows into the target)."""
    try:
        os.rmdir(path)  # on Windows this unlinks a junction without touching target
        return True
    except OSError:
        try:
            os.unlink(path)
            return True
        except OSError:
            return False


def make_junction(link: str, target: str) -> tuple[bool, str]:
    if os.name == "nt":
        import subprocess
        r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target],
                           capture_output=True, text=True)
        return r.returncode == 0, (r.stderr or r.stdout).strip()
    try:
        os.symlink(target, link, target_is_directory=True)
        return True, ""
    except OSError as exc:  # noqa: BLE001
        return False, str(exc)


def clean_links(root: str) -> int:
    """Recursively remove every reparse point under root. Never descends a link."""
    removed = 0
    try:
        entries = list(os.scandir(root))
    except OSError:
        return 0
    for e in entries:
        if is_reparse(e.path):
            removed += 1 if remove_link(e.path) else 0
        elif e.is_dir(follow_symlinks=False):
            removed += clean_links(e.path)
    return removed


def prune_empty(root: str, top: str) -> None:
    try:
        entries = list(os.scandir(root))
    except OSError:
        return
    for e in entries:
        if e.is_dir(follow_symlinks=False) and not is_reparse(e.path):
            prune_empty(e.path, top)
    if root != top:
        try:
            if not os.listdir(root):
                os.rmdir(root)
        except OSError:
            pass


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def resolve_roots(args, cfg) -> list[str]:
    if getattr(args, "roots", None):
        return args.roots
    if cfg.get("roots"):
        return cfg["roots"]
    return default_roots(getattr(args, "all_drives", False))


def cmd_scan(args):
    cfg = load_config(args.config)
    roots = resolve_roots(args, cfg)
    exclude = cfg.get("exclude", [])
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)
    now = datetime.now().timestamp()

    print(f"[pcscan] scanning roots: {roots}")
    items = []
    for i, (proj, marker) in enumerate(iter_project_roots(roots, args.depth, exclude), 1):
        items.append(analyze(proj, marker, now))
        if i % 25 == 0:
            print(f"  ... {i} projects", file=sys.stderr)
    dedupe(items)

    idx = write_index(items, out_dir)
    rep = write_report(items, out_dir, roots)
    csvp = write_csv(items, out_dir)
    treep = write_tree(roots, args.depth, exclude, os.path.join(out_dir, "tree.md"), False)

    primaries = sum(1 for i in items if i.get("is_primary"))
    print(f"[pcscan] {len(items)} projects, {primaries} unique, "
          f"{len(items) - primaries} duplicates")
    print(f"[pcscan] index : {idx}")
    print(f"[pcscan] report: {rep}")
    print(f"[pcscan] csv   : {csvp}")
    print(f"[pcscan] tree  : {treep}")


def _load_index(args) -> list[dict]:
    path = args.index or os.path.join(os.path.abspath(args.out), "index.json")
    if not os.path.isfile(path):
        sys.exit(f"[pcscan] no index at {path} - run `scan` first")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def cmd_search(args):
    items = _load_index(args)
    fields = args.in_fields.split(",") if args.in_fields else \
        ["leaf", "pkg_name", "description", "keywords", "readme", "path"]
    q = (args.query or "").lower()
    res = []
    for it in items:
        if q:
            hay = " ".join(str(it.get(f) or "") for f in fields).lower()
            if q not in hay:
                continue
        if args.stack and args.stack not in it["stack"]:
            continue
        if args.signal and args.signal not in it["signals"]:
            continue
        if args.drive and it["drive"].lower() != args.drive.lower().rstrip(":\\"):
            continue
        if args.primary_only and not it.get("is_primary"):
            continue
        res.append(it)
    res.sort(key=lambda x: x["last_update_ts"], reverse=True)
    print(f"[pcscan] {len(res)} match(es)")
    for it in res:
        meta = "+".join(it["stack"] + it["signals"]) or "?"
        info = (it["description"] or it["readme"] or "")[:100]
        flag = "" if it.get("is_primary") else " (dup)"
        print(f"  {it['last_update']}  {it['leaf']}{flag}  [{meta}]")
        print(f"      {it['path']}")
        if info:
            print(f"      {info}")


def cmd_dupes(args):
    items = _load_index(args)
    by_ident: dict[str, list[dict]] = {}
    for it in items:
        if it.get("copies"):
            by_ident.setdefault(it["identity"], []).append(it)
    print(f"[pcscan] {len(by_ident)} duplicate group(s)")
    for ident, grp in sorted(by_ident.items()):
        grp.sort(key=lambda x: x["last_update_ts"], reverse=True)
        print(f"\n### {grp[0]['leaf']} ({len(grp)})")
        for it in grp:
            tag = "KEEP" if it.get("is_primary") else "dup "
            print(f"  {tag}  {it['last_update']}  {it['path']}")


def cmd_tree(args):
    cfg = load_config(args.config)
    roots = resolve_roots(args, cfg)
    out = args.out_file or "tree.md"
    p = write_tree(roots, args.depth, cfg.get("exclude", []), out, args.projects_only)
    print(f"[pcscan] tree written: {p}")


def write_workspace_index(target, plan, all_items):
    """Rich INDEX.md: per category, each link with what it is + dropped copies."""
    by_ident = {}
    for it in all_items:
        by_ident.setdefault(it["identity"], []).append(it)
    cats = {}
    for it, catdir, name, segs in plan:
        cats.setdefault("/".join(segs), []).append((it, name))
    lines = ["# Workspace - catalogue par usage", ""]
    lines.append(f"> Genere le {datetime.now().strftime('%Y-%m-%d %H:%M')} par pcscan. "
                 "Chaque entree est une jonction vers le projet d'origine (pas une copie). "
                 "En cas de doublon, le lien pointe vers la version au contenu le plus recent.")
    lines.append("")
    lines.append("ATTENTION: ne jamais faire `rmdir /S` ni `Remove-Item -Recurse` sur ces "
                 "dossiers (cela suivrait le lien et supprimerait le PROJET REEL). Pour retirer "
                 "un lien : `rmdir \"<dossier>\"` sans /S.")
    lines.append("")
    total = sum(len(v) for v in cats.values())
    lines.append(f"Total : {total} projets lies, ranges en {len(cats)} categories.")
    lines.append("")
    for cat in sorted(cats):
        rows = sorted(cats[cat], key=lambda x: x[1].lower())
        lines.append(f"## {cat}  ({len(rows)})")
        lines.append("")
        for it, name in rows:
            meta = "+".join(it["stack"] + it["signals"]) or "?"
            info = (it["description"] or it["readme"] or "").strip()
            if len(info) > 140:
                info = info[:140] + "..."
            lines.append(f"- **{name}** `[{meta}]` - maj {it['last_update']}")
            lines.append(f"  - cible : `{it['path']}`")
            if info:
                lines.append(f"  - {info}")
            others = [o for o in by_ident.get(it["identity"], []) if o["path"] != it["path"]]
            if others:
                paths = ", ".join(f"`{o['path']}` ({o['last_update']})" for o in others)
                lines.append(f"  - autres copies ecartees : {paths}")
        lines.append("")
    with open(os.path.join(target, "INDEX.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


def cmd_workspace(args):
    items = _load_index(args)
    cfg = load_config(args.config)
    # merge config domains over defaults: user keys keep priority, lists extend.
    domains: dict[str, list] = {}
    for k, v in cfg.get("domains", {}).items():
        domains[k] = list(dict.fromkeys(list(v) + DEFAULT_DOMAINS.get(k, [])))
    for k, v in DEFAULT_DOMAINS.items():
        domains.setdefault(k, v)
    target = os.path.abspath(args.target)
    pool = items if args.include_dupes else [i for i in items if i.get("is_primary")]

    os.makedirs(target, exist_ok=True)
    if args.rebuild:
        removed = clean_links(target)
        prune_empty(target, target)
        print(f"[workspace] removed {removed} old link(s)")

    used: dict[str, set] = {}
    plan = []
    for it in sorted(pool, key=lambda x: x["leaf"].lower()):
        segs = classify(it, domains)
        catdir = os.path.join(target, *segs)
        base = slugify(it["leaf"])
        names = used.setdefault(catdir.lower(), set())
        name = base
        if name.lower() in names:
            name = f"{base}--{slugify(it['parent'])}"
            n = 2
            while name.lower() in names:
                name = f"{base}--{slugify(it['parent'])}-{n}"
                n += 1
        names.add(name.lower())
        plan.append((it, catdir, name, segs))

    created = failed = missing = skipped = 0
    for it, catdir, name, segs in plan:
        if not os.path.isdir(it["path"]):
            missing += 1
            continue
        os.makedirs(catdir, exist_ok=True)
        link = os.path.join(catdir, name)
        if is_reparse(link) or os.path.exists(link):
            skipped += 1
            continue
        ok, err = make_junction(link, it["path"])
        if ok:
            created += 1
        else:
            failed += 1
            print(f"  [fail] {link} -> {it['path']}: {err}", file=sys.stderr)

    write_workspace_index(target, plan, items)
    print(f"[workspace] target: {target}")
    print(f"[workspace] {created} links created, {skipped} kept, "
          f"{failed} failed, {missing} missing targets")
    print(f"[workspace] INDEX.md written")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="pcscan", description="Generic PC project inventory & search.")
    p.add_argument("--version", action="version", version=f"pcscan {VERSION}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan", help="scan roots, build index + reports")
    s.add_argument("--roots", nargs="+", help="paths to scan (default: home; or --all-drives)")
    s.add_argument("--all-drives", action="store_true", help="add every fixed drive")
    s.add_argument("--depth", type=int, default=8, help="max directory depth (default 8)")
    s.add_argument("--out", default="pcscan-out", help="output directory")
    s.add_argument("--config", help="JSON config file (roots, exclude)")
    s.set_defaults(func=cmd_scan)

    se = sub.add_parser("search", help="query the cached index")
    se.add_argument("query", nargs="?", default="", help="text to find")
    se.add_argument("--in", dest="in_fields", help="fields: name,desc,readme,path,keywords")
    se.add_argument("--stack", help="filter by stack label (e.g. next, rust)")
    se.add_argument("--signal", help="filter by signal (e.g. ai, payment)")
    se.add_argument("--drive", help="filter by drive letter")
    se.add_argument("--primary-only", action="store_true", help="exclude duplicates")
    se.add_argument("--index", help="path to index.json")
    se.add_argument("--out", default="pcscan-out", help="dir holding index.json")
    se.set_defaults(func=cmd_search)

    d = sub.add_parser("dupes", help="list duplicate groups from the index")
    d.add_argument("--index", help="path to index.json")
    d.add_argument("--out", default="pcscan-out", help="dir holding index.json")
    d.set_defaults(func=cmd_dupes)

    t = sub.add_parser("tree", help="write a directory tree (no files)")
    t.add_argument("--roots", nargs="+", help="paths to render")
    t.add_argument("--all-drives", action="store_true")
    t.add_argument("--depth", type=int, default=8)
    t.add_argument("--projects-only", action="store_true", help="prune branches without projects")
    t.add_argument("--out-file", help="output .md file (default tree.md)")
    t.add_argument("--config", help="JSON config file")
    t.set_defaults(func=cmd_tree)

    w = sub.add_parser("workspace", help="build a classified junction tree from the index")
    w.add_argument("target", help="folder where the workspace links are created")
    w.add_argument("--index", help="path to index.json")
    w.add_argument("--out", default="pcscan-out", help="dir holding index.json")
    w.add_argument("--config", help="JSON config (roots, exclude, domains)")
    w.add_argument("--rebuild", action="store_true",
                   help="remove existing links first (safe: never touches real dirs/targets)")
    w.add_argument("--include-dupes", action="store_true",
                   help="also link duplicate copies (default: primaries only)")
    w.set_defaults(func=cmd_workspace)
    return p


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # clean accents in any console
        except Exception:  # noqa: BLE001
            pass
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
