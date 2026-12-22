#!/usr/bin/env python3
"""
obsidian-llm-wiki CLI. Reads and maintains an LLM wiki vault so Claude never
has to load large bookkeeping files.

The vault is --vault, else the current directory; either must contain
.vault-meta/vault.json.

Usage:
  wiki.py peek [--n N]                     hot cache, last N operations, page count, unfinished ops
  wiki.py find spaced repetition           pages whose title, aliases, tags or summary match all words
  wiki.py lookup --url https://example.com/article
  wiki.py lookup --source raw/articles/foo.md
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

MARKER = Path(".vault-meta") / "vault.json"
DRAFTS_DIR = ".drafts"
SPECIAL_PAGES = {"index.md", "hot.md", "log.md"}   # files directly in wiki/ that are not pages

_FM_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|\Z)", re.DOTALL)


# ── vault ────────────────────────────────────────────────────────────────────

def resolve_vault(arg: str | None) -> Path:
    """Return the vault root, or exit if the location is not a vault."""
    root = Path(arg).expanduser().resolve() if arg else Path.cwd().resolve()
    if not (root / MARKER).is_file():
        where = f"--vault {arg}" if arg else f"current directory {root}"
        sys.exit(f"ERR: {where} is not a vault (missing {MARKER}). "
                 f"Pass --vault <path> or run inside the vault.")
    return root


def frontmatter(text: str) -> dict[str, str | list[str]]:
    """Top-level frontmatter fields: scalars as str, `- item` or `[a, b]` lists as list."""
    m = _FM_RE.match(text)
    if not m:
        return {}
    fields: dict[str, str | list[str]] = {}
    key = None
    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if km:
            key, value = km.group(1), km.group(2).strip()
            if value.startswith("[") and value.endswith("]"):
                fields[key] = [unquote(v) for v in value[1:-1].split(",") if v.strip()]
            elif value:
                fields[key] = unquote(value)
            else:
                fields[key] = []
        elif key and isinstance(fields.get(key), list) and re.match(r"^\s+- ", line):
            fields[key].append(unquote(line.strip()[2:]))
    return fields


def unquote(value: str) -> str:
    return value.strip().strip('"').strip("'")


def body(text: str) -> str:
    """Text after the frontmatter block."""
    m = _FM_RE.match(text)
    return text[m.end():] if m else text


def pages(vault: Path):
    """Every wiki page, excluding the special files directly in wiki/."""
    wiki = vault / "wiki"
    for page in sorted(wiki.rglob("*.md")):
        if page.parent == wiki and page.name in SPECIAL_PAGES:
            continue
        yield page


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ── peek ─────────────────────────────────────────────────────────────────────

def recent_operations(vault: Path, n: int) -> list[str]:
    """Subjects of the last n commits, or [] when the vault is not a git repo."""
    r = subprocess.run(["git", "-C", str(vault), "log", f"-n{n}", "--format=%cs %s"],
                       capture_output=True, text=True)
    return r.stdout.splitlines() if r.returncode == 0 else []


def unfinished_ops(vault: Path) -> list[str]:
    drafts = vault / DRAFTS_DIR
    if not drafts.is_dir():
        return []
    return sorted(p.name for p in drafts.iterdir() if p.is_dir())


def cmd_peek(vault: Path, args: argparse.Namespace) -> None:
    hot = vault / "wiki" / "hot.md"
    text = hot.read_text(encoding="utf-8") if hot.is_file() else ""
    print(body(text).strip() or "(hot cache is empty)")

    ops = recent_operations(vault, args.n)
    print("\n## Recent operations\n")
    print("\n".join(f"- {line}" for line in ops) if ops else "(no git history)")

    print(f"\nPages: {sum(1 for _ in pages(vault))}")
    unfinished = unfinished_ops(vault)
    if unfinished:
        print(f"Unfinished operations in {DRAFTS_DIR}/: {', '.join(unfinished)}")


# ── find ─────────────────────────────────────────────────────────────────────

def cmd_find(vault: Path, args: argparse.Namespace) -> None:
    """Print `path | title | summary` for pages matching every word; title hits first."""
    words = [w.lower() for w in args.words]
    hits = []
    for page in pages(vault):
        try:
            fm = frontmatter(page.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue
        title = str(fm.get("title") or page.stem)
        extra: list[str] = []
        for key in ("aliases", "tags"):
            value = fm.get(key)
            extra += value if isinstance(value, list) else [value] if value else []
        summary = fm.get("summary", "") if isinstance(fm.get("summary"), str) else ""
        haystack = " ".join([page.stem, title, summary, *extra]).lower()
        if all(w in haystack for w in words):
            in_title = all(w in f"{page.stem} {title}".lower() for w in words)
            hits.append((not in_title, str(page.relative_to(vault)), title, summary))

    if not hits:
        print("(no matches)")
        return
    hits.sort()
    for _, path, title, summary in hits[:args.limit]:
        print(f"{path} | {title} | {summary}")
    if len(hits) > args.limit:
        print(f"({len(hits) - args.limit} more; add words to narrow the search)")


# ── lookup ───────────────────────────────────────────────────────────────────

def source_pages(vault: Path):
    """Yield (path, frontmatter) for every page in wiki/sources/, whatever its type."""
    for page in sorted((vault / "wiki" / "sources").glob("*.md")):
        if page.name.startswith("_"):
            continue
        try:
            yield page, frontmatter(page.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            continue


def cmd_lookup(vault: Path, args: argparse.Namespace) -> None:
    """Print 'new', or 'ingested:<created>:<page>' (+ ':unchanged'/':changed'/':missing' for --source)."""
    if args.url:
        needle, key = args.url.rstrip("/"), "url"
    else:
        needle, key = args.source, "source"

    for page, fm in source_pages(vault):
        value = fm.get(key, "")
        if not isinstance(value, str):
            continue
        if key == "url":
            value = value.rstrip("/")
        if not value or value != needle:
            continue
        result = f"ingested:{fm.get('created', 'unknown')}:{page.relative_to(vault)}"
        if key == "source":
            raw = vault / args.source
            if not raw.is_file():
                result += ":missing"
            else:
                same = fm.get("source_hash") == sha256_file(raw)
                result += ":unchanged" if same else ":changed"
        print(result)
        return
    print("new")


# ── main ─────────────────────────────────────────────────────────────────────

def main(argv: list[str] | None = None) -> None:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--vault", help="vault root (default: current directory)")
    p = argparse.ArgumentParser(prog="wiki.py", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("peek", parents=[common],
                        help="hot cache, recent operations, page count, unfinished ops")
    sp.add_argument("--n", type=int, default=5, help="recent operations to list (default 5)")
    sp.set_defaults(func=cmd_peek)

    sp = sub.add_parser("find", parents=[common], help="search page titles, aliases, tags, summaries")
    sp.add_argument("words", nargs="+", help="all words must match (case-insensitive)")
    sp.add_argument("--limit", type=int, default=20, help="maximum results (default 20)")
    sp.set_defaults(func=cmd_find)

    sp = sub.add_parser("lookup", parents=[common], help="has this source been ingested?")
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--url", help="source URL")
    g.add_argument("--source", help="raw file path, relative to the vault")
    sp.set_defaults(func=cmd_lookup)

    args = p.parse_args(argv)
    args.func(resolve_vault(args.vault), args)


if __name__ == "__main__":
    main()
