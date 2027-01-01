#!/usr/bin/env python3
"""
obsidian-llm-wiki CLI. Reads and maintains an LLM wiki vault so Claude never
has to load large bookkeeping files.

The vault is --vault, else the current directory; either must contain
.vault-meta/vault.json.

Usage:
  wiki.py init DIR                         new vault from the template, under git
  wiki.py peek [--n N]                     last N operations, pages they touched, page count, unfinished ops
  wiki.py find spaced repetition           pages whose title, aliases, tags or summary match all words
  wiki.py lookup --url https://example.com/article
  wiki.py lookup --source raw/articles/foo.md
  wiki.py lint [--drafts OP_ID]            dead links, orphans, frontmatter, hard wraps; exit 1 on findings
  wiki.py dupes [--threshold 0.88] [--ollama http://127.0.0.1:11434]
  wiki.py capture URL [URL...] --op OP_ID [--dir raw/research/topic]
  wiki.py draft OP_ID wiki/concepts/X.md   copy a page into the drafts, then Edit the copy
  wiki.py check OP_ID -m "ingest: Title" [--delete wiki/x.md]   dry run: lint drafts, write changes.diff
  wiki.py promote OP_ID -m "ingest: Title" [--delete wiki/x.md] write, delete, commit
"""

from __future__ import annotations

import argparse
import datetime
import difflib
import hashlib
import html
import json
import math
import operator
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

MARKER = Path(".vault-meta") / "vault.json"
DRAFTS_DIR = ".drafts"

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


def link_path(value: object) -> str:
    """A frontmatter path written as a link or plain: `raw/x.md` from `[[raw/x.md]]` or `raw/x.md`."""
    if not isinstance(value, str):
        return ""
    m = re.fullmatch(r"\[\[([^|\]]+)(\|[^\]]*)?\]\]", value.strip())
    return (m.group(1) if m else value).strip()


def body(text: str) -> str:
    """Text after the frontmatter block."""
    m = _FM_RE.match(text)
    return text[m.end():] if m else text


def pages(vault: Path):
    """Every Markdown page under wiki/."""
    yield from sorted((vault / "wiki").rglob("*.md"))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_out(vault: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(vault), *args], capture_output=True, text=True)


def page_keys(rel: Path) -> set[str]:
    """Names a wikilink may use for the vault-relative page `rel`."""
    keys = {rel.stem.casefold(), str(rel.with_suffix("")).casefold(), str(rel).casefold()}
    if rel.parts[:1] == ("wiki",):
        inner = rel.relative_to("wiki")
        keys |= {str(inner.with_suffix("")).casefold(), str(inner).casefold()}
    return keys


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


# ── peek ─────────────────────────────────────────────────────────────────────

def recent_operations(vault: Path, n: int) -> list[str]:
    """Subjects of the last n commits, or [] when the vault is not a git repo."""
    r = subprocess.run(["git", "-C", str(vault), "log", f"-n{n}", "--format=%cs %s"],
                       capture_output=True, text=True)
    return r.stdout.splitlines() if r.returncode == 0 else []


OPERATION_RE = re.compile(r"(ingest|save|research|lint|merge): ")   # commit messages written by promote


def recent_pages(vault: Path, n: int) -> list[str]:
    """Existing wiki pages changed by wiki operations among the last n commits, most recent first.
    Bulk maintenance commits (migrations, renames) are skipped: they are not what the user worked on."""
    r = subprocess.run(["git", "-C", str(vault), "log", f"-n{n}", "--name-only", "--format=%x1e%s"],
                       capture_output=True, text=True)
    seen: list[str] = []
    for record in r.stdout.split("\x1e")[1:] if r.returncode == 0 else []:
        subject, *files = record.strip().splitlines()
        if not OPERATION_RE.match(subject):
            continue
        for line in files:
            if line.startswith("wiki/") and line.endswith(".md") and (vault / line).is_file():
                short = str(Path(line).relative_to("wiki").with_suffix(""))
                if short not in seen:
                    seen.append(short)
    return seen


def unfinished_ops(vault: Path) -> list[str]:
    drafts = vault / DRAFTS_DIR
    if not drafts.is_dir():
        return []
    return sorted(p.name for p in drafts.iterdir() if p.is_dir())


def cmd_peek(vault: Path, args: argparse.Namespace) -> None:
    ops = recent_operations(vault, args.n)
    print("## Recent operations\n")
    print("\n".join(f"- {line}" for line in ops) if ops else "(no git history)")

    touched = recent_pages(vault, args.n)
    if touched:
        print(f"\n## Recently worked on\n\n{', '.join(touched[:15])}")

    print(f"\nPages: {sum(1 for _ in pages(vault))}")
    unfinished = unfinished_ops(vault)
    if unfinished:
        print(f"Unfinished operations in {DRAFTS_DIR}/: {', '.join(unfinished)}")


# ── find ─────────────────────────────────────────────────────────────────────

def cmd_find(vault: Path, args: argparse.Namespace) -> None:
    """Print `path | title | summary` for pages matching every word, title hits first.
    When no page has every word, fall back to pages with the most words matched."""
    words = [w.lower() for arg in args.words for w in arg.split()]     # "agent memory" is two words
    hits, partial = [], []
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
        matched = sum(w in haystack for w in words)
        in_title = sum(w in f"{page.stem} {title}".lower() for w in words)
        row = (-matched, -in_title, str(page.relative_to(vault)), title, summary)
        if matched == len(words):
            hits.append(row)
        elif matched:
            partial.append(row)

    if not hits and partial:
        print("(no page matches every word; pages matching the most words first)")
        hits = partial
    if not hits:
        print("(no matches)")
        return
    hits.sort()
    for _, _, path, title, summary in hits[:args.limit]:
        print(f"{path} | {title} | {summary}")
    if len(hits) > args.limit:
        print(f"({len(hits) - args.limit} more; add words to narrow the search)")


# ── lint ─────────────────────────────────────────────────────────────────────

_LINK_RE = re.compile(r"!?\[\[([^\]]+?)\]\]")
_FENCE_RE = re.compile(r"^(```|~~~)")
_CODE_SPAN_RE = re.compile(r"`[^`\n]*`")


def link_targets(line: str) -> list[str]:
    """Wikilink targets on a line, without alias, heading or block parts."""
    targets = []
    for m in _LINK_RE.finditer(_CODE_SPAN_RE.sub("", line)):
        target = re.split(r"\\?[|#^]", m.group(1), maxsplit=1)[0].strip()   # \| inside tables
        if target:
            targets.append(target)
    return targets


def prose_lines(text: str):
    """Yield (line number, line) outside frontmatter; code fences yield as empty lines."""
    lines = text.splitlines()
    start = 0
    m = _FM_RE.match(text)
    if m:
        start = text[:m.end()].count("\n")
    in_fence = False
    for n, line in enumerate(lines[start:], start + 1):
        if _FENCE_RE.match(line.strip()):
            in_fence = not in_fence
        yield n, "" if in_fence or _FENCE_RE.match(line.strip()) else line


def is_prose(line: str) -> bool:
    """A paragraph line: not blank, heading, list, quote, table, rule, embed or HTML."""
    s = line.strip()
    return bool(s) and not re.match(r"(#|[-*+] |\d+[.)] |>|\||---|___|\*\*\*$|!\[\[|<)", s)


def is_wrapped(previous: str, line: str) -> bool:
    """Two prose lines where the first stops mid-sentence and the second continues in lowercase."""
    return (is_prose(previous) and is_prose(line)
            and not re.search(r"[.!?:;)\"'*]$", previous.rstrip())
            and line.lstrip()[:1].islower())


def link_index(vault: Path, extra: list[Path]) -> set[str]:
    """Every name a wikilink may use to reach a file: stem, file name, relative paths."""
    names: set[str] = set()
    files = [p for p in vault.rglob("*") if p.is_file()
             and not any(part.startswith(".") for part in p.relative_to(vault).parts)]
    for p in files + extra:
        rel = p.relative_to(vault) if p.is_relative_to(vault) else p
        for path in {rel, rel.relative_to("wiki") if rel.parts[:1] == ("wiki",) else rel}:
            names.add(str(path).casefold())
            if path.suffix == ".md":
                names.add(str(path.with_suffix("")).casefold())
        names.add(p.name.casefold())
        if p.suffix == ".md":
            names.add(p.stem.casefold())
    return names


def portable(name: str) -> bool:
    """Safe on every OS and sync tool: printable ASCII without : % \\ or control characters."""
    return name.isascii() and name.isprintable() and not any(c in name for c in ':%\\"<>|?*')


def lint_page(rel: Path, text: str, known: set[str]) -> list[str]:
    findings = []
    fm = frontmatter(text)
    if not portable(rel.name):
        findings.append(f"{rel}:1: filename: not portable; use ASCII without : % \\ \" < > | ? *")
    if not fm:
        findings.append(f"{rel}:1: frontmatter: missing")
    elif not fm.get("summary"):
        findings.append(f"{rel}:1: frontmatter: no summary")

    previous = ""
    for n, line in prose_lines(text):
        for target in link_targets(line):
            if target.casefold() not in known:
                findings.append(f"{rel}:{n}: dead link: [[{target}]]")
        if is_wrapped(previous, line):
            findings.append(f"{rel}:{n}: hard wrap: sentence continues on a new line")
        previous = line
    # frontmatter links (related:, sources:) count too
    m = _FM_RE.match(text)
    if m:
        for n, line in enumerate(m.group(1).splitlines(), 2):
            for target in link_targets(line):
                if target.casefold() not in known:
                    findings.append(f"{rel}:{n}: dead link: [[{target}]]")
    return findings


def orphans(vault: Path) -> list[str]:
    """Pages no other page links to."""
    all_pages = list(pages(vault))
    links = {p: {t.casefold() for t in link_targets(p.read_text(encoding="utf-8", errors="replace"))}
             for p in all_pages}
    found = []
    for page in all_pages:
        keys = page_keys(page.relative_to(vault))
        if not any(keys & targets for other, targets in links.items() if other != page):
            found.append(f"{page.relative_to(vault)}:1: orphan: no page links here")
    return found


def cmd_lint(vault: Path, args: argparse.Namespace) -> None:
    """Print `path:line: kind: detail` per finding; exit 1 when there are findings."""
    if args.drafts:
        root = vault / DRAFTS_DIR / args.drafts / "pages"
        if not root.is_dir():
            sys.exit(f"ERR: no drafts at {root.relative_to(vault)}")
        drafted = sorted(root.rglob("*.md"))
        known = link_index(vault, [vault / p.relative_to(root) for p in drafted])
        targets = [(p.relative_to(root), p) for p in drafted if p.relative_to(root).parts[:1] == ("wiki",)]
    else:
        known = link_index(vault, [])
        targets = [(p.relative_to(vault), p) for p in pages(vault)]

    findings = []
    for rel, path in targets:
        findings += lint_page(rel, path.read_text(encoding="utf-8", errors="replace"), known)
    if not args.drafts:
        findings += orphans(vault)

    for f in findings:
        print(f)
    print(f"{len(findings)} finding(s) in {len(targets)} page(s)")
    if findings:
        sys.exit(1)


# ── guard (PreToolUse hook) ──────────────────────────────────────────────────

def cmd_guard(_args: argparse.Namespace) -> None:
    """Exit 2 (block) when a Write/Edit targets wiki/ or raw/ of a vault; drafts and the rest pass."""
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return
    tool_input = event.get("tool_input") or {}
    target = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not target:
        return
    path = Path(target)
    if not path.is_absolute():
        path = Path(event.get("cwd") or os.getcwd()) / path
    path = path.resolve()
    for root in path.parents:
        if (root / MARKER).is_file():
            if path.relative_to(root).parts[:1] in (("wiki",), ("raw",)):
                sys.stderr.write(
                    f"Blocked: {path.relative_to(root)} is in an obsidian-llm-wiki vault. Changes to wiki/ "
                    f"and raw/ go through the review gate: write the change under .drafts/<op-id>/pages/ "
                    f"(or `wiki.py draft` an existing page and edit the copy), then promote it.\n")
                sys.exit(2)
            return


# ── init ─────────────────────────────────────────────────────────────────────

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "vault"


def cmd_init(args: argparse.Namespace) -> None:
    """Create a vault from the template in an empty or new directory, under git."""
    target = Path(args.dir).expanduser().resolve()
    if target.exists() and any(target.iterdir()):
        sys.exit(f"ERR: {target} is not empty; init only creates new vaults")
    shutil.copytree(TEMPLATE, target, dirs_exist_ok=True)
    # Never commit into an enclosing repository: the vault gets its own.
    git_out(target, "init", "-q")
    git_out(target, "add", "--", ".")
    r = git_out(target, "commit", "-q", "-m", "init: obsidian-llm-wiki vault")
    note = "committed" if r.returncode == 0 else "not committed (set git user.name and user.email, then commit)"
    print(f"vault created at {target}; {note}")


# ── capture ──────────────────────────────────────────────────────────────────

DEFUDDLE = "npx -y defuddle@0.19.13"
MIN_CAPTURE_CHARS = 200


_SVG_RE = re.compile(r"<svg\b.*?</svg>", re.DOTALL | re.IGNORECASE)


def figure_text(svg: str) -> str:
    """One line for an inline SVG: its aria-label, title, desc and text labels, without the geometry."""
    parts = re.findall(r'\baria-label="([^"]*)"', svg, re.IGNORECASE)
    for tag in ("title", "desc", "text"):
        parts += re.findall(rf"<{tag}\b[^>]*>(.*?)</{tag}>", svg, re.DOTALL | re.IGNORECASE)
    seen, words = set(), []
    for part in parts:
        clean = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())
        if clean and clean not in seen:
            seen.add(clean)
            words.append(clean)
    return f"[figure: {'; '.join(words)}]" if words else "[figure: no text labels; values not captured]"


def strip_svgs(markdown: str) -> str:
    """Replace inline SVG charts with their text; path coordinates cost tokens and carry nothing readable."""
    return _SVG_RE.sub(lambda m: figure_text(m.group(0)), markdown)


def url_slug(url: str) -> str:
    """Last meaningful URL path segment (or the host), lowercased to [a-z0-9-], at most 60 chars."""
    parsed = urllib.parse.urlparse(url)
    segments = [s for s in parsed.path.split("/") if s]
    base = re.sub(r"\.(html?|php|aspx?)$", "", segments[-1]) if segments else parsed.netloc
    slug = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
    return slug[:60].rstrip("-") or "page"


def unique_path(vault: Path, root: Path, rel: Path) -> Path:
    """`rel`, or `rel` with -2, -3... when the vault or the drafts already have that file."""
    candidate, n = rel, 1
    while (vault / candidate).exists() or (root / candidate).exists():
        n += 1
        candidate = rel.with_name(f"{rel.stem}-{n}{rel.suffix}")
    return candidate


def cmd_capture(vault: Path, args: argparse.Namespace) -> None:
    """Save each URL's main content as Markdown into the op's drafts; print `path | N words`."""
    folder = Path(args.dir)
    if folder.parts[:1] != ("raw",) or ".." in folder.parts:
        sys.exit("ERR: --dir must be a folder under raw/")
    root = vault / DRAFTS_DIR / args.op / "pages"
    command = os.environ.get("WIKI_DEFUDDLE", DEFUDDLE).split()
    today = datetime.date.today().isoformat()
    failed = 0
    for url in args.urls:
        try:
            r = subprocess.run([*command, "parse", url, "--json", "--md"], capture_output=True, text=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"FAILED {url}: {e}")
            failed += 1
            continue
        try:
            page = json.loads(r.stdout) if r.returncode == 0 else {}
        except ValueError:
            page = {}
        content = strip_svgs(str(page.get("content") or "")).strip()
        if r.returncode != 0 or len(content) < MIN_CAPTURE_CHARS:
            reason = r.stderr.strip().splitlines()[-1] if r.returncode != 0 and r.stderr.strip() \
                else f"only {len(content)} characters (paywall or script-only page?)"
            print(f"FAILED {url}: {reason}")
            failed += 1
            continue
        rel = unique_path(vault, root, folder / f"{url_slug(url)}-{today}.md")
        tool = "defuddle (WIKI_DEFUDDLE)" if "WIKI_DEFUDDLE" in os.environ else DEFUDDLE.split()[-1]
        # Defuddle moves the title, byline and date out of the body; keep them in the frontmatter.
        meta = [f'url: "{url}"']
        meta += [f"{key}: {json.dumps(page[key].strip(), ensure_ascii=False)}"
                 for key in ("title", "author") if isinstance(page.get(key), str) and page[key].strip()]
        published = str(page.get("published") or "")[:10]
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", published):
            meta.append(f"published: {published}")
        meta += [f"fetched: {today}", f"capture: {tool}"]
        text = "---\n" + "\n".join(meta) + f"\n---\n\n{content}\n"
        write_atomic(root / rel, text.encode("utf-8"))
        print(f"{(root / rel).relative_to(vault)} | {len(content.split())} words")
    if failed:
        sys.exit(1)


# ── promote ──────────────────────────────────────────────────────────────────

def finding_kind(rel: Path, finding: str) -> str:
    """`dead link: [[X]]` from `wiki/a.md:12: dead link: [[X]]`: a finding without its location."""
    return finding[len(f"{rel}:"):].split(":", 1)[1].strip()


def promote_problems(vault: Path, drafts: dict[Path, bytes], deletes: list[Path]) -> tuple[list[str], list[str]]:
    """(problems, warnings): problems block the promote; warnings are lint findings a drafted
    page already had before this op. Nothing is written here."""
    problems: list[str] = []
    warnings: list[str] = []
    for rel in list(drafts) + deletes:
        if rel.is_absolute() or ".." in rel.parts:
            problems.append(f"{rel}: path must stay inside the vault")
    for rel in drafts:
        if rel.parts[:1] not in (("wiki",), ("raw",)):
            problems.append(f"{rel}: drafts may only target wiki/ or raw/")
        target = vault / rel
        if rel.parts[:1] == ("raw",) and target.is_file() and target.read_bytes() != drafts[rel]:
            problems.append(f"{rel}: raw sources are immutable; it already exists with other content")
    for rel in deletes:
        if rel.parts[:1] != ("wiki",) or rel.suffix != ".md":
            problems.append(f"{rel}: only wiki pages can be deleted")
        if rel in drafts:
            problems.append(f"{rel}: both drafted and deleted")

    if git_out(vault, "rev-parse", "--is-inside-work-tree").returncode != 0:
        problems.append("vault is not a git repository")
        return problems, warnings
    if git_out(vault, "rev-parse", "--verify", "-q", "HEAD").returncode != 0:
        problems.append("vault has no commits; tell the user and ask them to commit its current state first")
        return problems, warnings
    status = git_out(vault, "status", "--porcelain", "-z", "--", *map(str, list(drafts) + deletes)).stdout
    for entry in filter(None, status.split("\0")):
        rel = Path(entry[3:])
        target = vault / rel
        ours = (rel in drafts and target.is_file()
                and without_modified(target.read_bytes()) == without_modified(drafts[rel])) or \
               (rel in deletes and not target.exists())
        if not ours:
            problems.append(f"{rel}: has uncommitted changes not made by this op; ask the user to commit them")

    # Drafts must lint clean against the vault as it will be after the promote.
    deleted_keys = set().union(*(page_keys(r) for r in deletes)) if deletes else set()
    # Findings the page already had (judged against the vault as it is now) only warn:
    # the op should change what the user asked for, not fix unrelated old problems.
    known = link_index(vault, [vault / r for r in drafts]) - deleted_keys
    known_now = link_index(vault, [])
    for rel, data in drafts.items():
        if is_wiki_page(rel):
            existing = vault / rel
            before = {finding_kind(rel, f) for f in lint_page(rel, existing.read_text(encoding="utf-8", errors="replace"),
                                                              known_now)} if existing.is_file() else set()
            for f in lint_page(rel, data.decode("utf-8", errors="replace"), known):
                (warnings if finding_kind(rel, f) in before else problems).append(f)

    # No remaining page may link to a deleted one.
    if deleted_keys:
        for page in pages(vault):
            rel = page.relative_to(vault)
            if rel in deletes or rel in drafts:
                continue
            for target in link_targets(page.read_text(encoding="utf-8", errors="replace")):
                if target.casefold() in deleted_keys:
                    problems.append(f"{rel}: still links to deleted page [[{target}]]")
    return problems, warnings


def cmd_draft(vault: Path, args: argparse.Namespace) -> None:
    """Copy existing wiki pages into an op's drafts so they can be edited in place."""
    root = vault / DRAFTS_DIR / args.op_id / "pages"
    for rel in map(Path, args.paths):
        if rel.parts[:1] != ("wiki",) or ".." in rel.parts or not (vault / rel).is_file():
            sys.exit(f"ERR: {rel} is not an existing page under wiki/")
        target = root / rel
        if not target.exists():
            write_atomic(target, (vault / rel).read_bytes())
        print(target.relative_to(vault))


def fill_source_hash(rel: Path, data: bytes, vault: Path, drafts: dict[Path, bytes]) -> bytes:
    """For a wiki/sources/ draft whose `source:` raw file exists, set `source_hash:` to its sha256."""
    if rel.parts[:2] != ("wiki", "sources") or rel.suffix != ".md":
        return data
    text = data.decode("utf-8", errors="replace")
    source = link_path(frontmatter(text).get("source"))
    if not source:
        return data
    raw = drafts.get(Path(source)) or ((vault / source).read_bytes() if (vault / source).is_file() else None)
    if raw is None:
        return data
    line = f"source_hash: {hashlib.sha256(raw).hexdigest()}"
    m = _FM_RE.match(text)
    head, rest = text[:m.end()], text[m.end():]
    if re.search(r"^source_hash:.*$", head, flags=re.MULTILINE):
        head = re.sub(r"^source_hash:.*$", line, head, count=1, flags=re.MULTILINE)
    else:
        head = re.sub(r"^(source:.*)$", rf"\1\n{line}", head, count=1, flags=re.MULTILINE)
    return (head + rest).encode("utf-8")


DATE_FORMAT = "%Y-%m-%d %H:%M"          # same as Obsidian Linter's "YYYY-MM-DD HH:mm"


def now_stamp() -> str:
    return datetime.datetime.now().strftime(DATE_FORMAT)


def is_wiki_page(rel: Path) -> bool:
    return rel.parts[:1] == ("wiki",) and rel.suffix == ".md"


def set_field(data: bytes, key: str, value: str) -> bytes:
    """Set a scalar frontmatter field, replacing it or appending it to the frontmatter."""
    text = data.decode("utf-8", errors="replace")
    m = _FM_RE.match(text)
    if not m:
        return data
    head, rest = text[:m.end(1)], text[m.end(1):]
    line = f"{key}: {value}"
    if re.search(rf"^{key}:.*$", head, flags=re.M):
        head = re.sub(rf"^{key}:.*$", lambda _: line, head, count=1, flags=re.M)
    else:
        head = f"{head}\n{line}"
    return (head + rest).encode("utf-8")


def without_modified(data: bytes) -> bytes:
    return re.sub(rb"^modified_date:.*\n", b"", data, count=1, flags=re.M)


def keep_creation_date(rel: Path, data: bytes, vault: Path) -> bytes:
    """A new wiki page without creation_date gets the current time; an existing page keeps what it has."""
    if not is_wiki_page(rel) or not _FM_RE.match(data.decode("utf-8", errors="replace")):
        return data
    if frontmatter(data.decode("utf-8", errors="replace")).get("creation_date"):
        return data
    existing = vault / rel
    if not existing.is_file():
        return set_field(data, "creation_date", now_stamp())
    created = frontmatter(existing.read_text(encoding="utf-8")).get("creation_date")
    return set_field(data, "creation_date", created) if isinstance(created, str) and created else data


REPORT_LINES = 6        # changed lines shown per page in the promote report


def report_entry(vault: Path, rel: Path, old: bytes | None, new: bytes) -> list[str]:
    """Report lines for one written page: new or changed, line counts, the changed lines, an Obsidian link."""
    text = without_modified(new).decode("utf-8", errors="replace").splitlines()
    if old is None:
        out = [f"  new      {rel}  +{len(text)}"]
    else:
        diff = list(difflib.unified_diff(
            without_modified(old).decode("utf-8", errors="replace").splitlines(), text, lineterm="", n=0))[2:]
        diff = [l for l in diff if l[0] in "+-"]
        added = sum(l[0] == "+" for l in diff)
        out = [f"  changed  {rel}  +{added} -{len(diff) - added}"]
        out += [f"             {l[:100]}" for l in diff[:REPORT_LINES]]
        if len(diff) > REPORT_LINES:
            out.append(f"             ... {len(diff) - REPORT_LINES} more")
    if rel.suffix == ".md":
        out.append("             obsidian://open?vault=%s&file=%s"
                   % (urllib.parse.quote(vault.name, safe=""), urllib.parse.quote(str(rel), safe="")))
    return out


def cmd_promote(vault: Path, args: argparse.Namespace) -> None:
    op_dir = vault / DRAFTS_DIR / args.op_id
    if not op_dir.is_dir():
        sys.exit(f"ERR: no operation at {op_dir.relative_to(vault)}")
    root = op_dir / "pages"
    drafts = {p.relative_to(root): p.read_bytes()
              for p in sorted(root.rglob("*")) if p.is_file()} if root.is_dir() else {}
    deletes = [Path(d) for d in args.delete]
    if not args.message.strip():
        sys.exit("ERR: -m must not be empty")
    drafts = {rel: fill_source_hash(rel, data, vault, drafts) for rel, data in drafts.items()}
    drafts = {rel: keep_creation_date(rel, data, vault) for rel, data in drafts.items()}

    problems, warnings = promote_problems(vault, drafts, deletes)
    if problems and not args.dry_run:
        print("\n".join(problems))
        sys.exit(f"ERR: not promoted; {len(problems)} problem(s)")
    for w in warnings:
        print(f"existing, not blocking: {w}")

    # modified_date is ignored when comparing, so a rerun after a crash sees no change;
    # only pages that really changed get a new stamp.
    changed = {rel: set_field(data, "modified_date", now_stamp()) if is_wiki_page(rel) else data
               for rel, data in drafts.items()
               if not ((vault / rel).is_file()
                       and without_modified((vault / rel).read_bytes()) == without_modified(data))}
    to_delete = [rel for rel in deletes if (vault / rel).exists()]

    if args.dry_run:
        # The diff goes to a file for the reviewer; Claude only needs the summary line.
        lines: list[str] = []
        for rel, data in changed.items():
            old = (vault / rel).read_text(encoding="utf-8", errors="replace").splitlines(keepends=True) \
                if (vault / rel).is_file() else []
            lines += difflib.unified_diff(
                old, data.decode("utf-8", errors="replace").splitlines(keepends=True),
                fromfile=f"a/{rel}" if old else "/dev/null", tofile=f"b/{rel}")
        for rel in to_delete:
            old = (vault / rel).read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
            lines += difflib.unified_diff(old, [], fromfile=f"a/{rel}", tofile="/dev/null")
        lines.append(f"\nCommit message: {args.message}\n")
        diff_path = op_dir / "changes.diff"
        write_atomic(diff_path, "".join(lines).encode("utf-8"))      # written even on refusal, to inspect
        if problems:
            print("\n".join(problems))
            sys.exit(f"ERR: not promotable; {len(problems)} problem(s); diff in {diff_path.relative_to(vault)}")
        print(f"{len(changed)} to write, {len(drafts) - len(changed)} unchanged, {len(to_delete)} to delete; "
              f"diff in {diff_path.relative_to(vault)}")
        return

    report: list[str] = []
    for rel, data in changed.items():
        old = (vault / rel).read_bytes() if (vault / rel).is_file() else None
        report += report_entry(vault, rel, old, data)
    report += [f"  deleted  {rel}" for rel in to_delete]

    for rel, data in changed.items():
        write_atomic(vault / rel, data)
    for rel in to_delete:
        (vault / rel).unlink()

    tracked = set(filter(None, git_out(vault, "ls-files", "-z", "--", *map(str, deletes)).stdout.split("\0"))) \
        if deletes else set()
    paths = [str(p) for p in drafts] + [str(p) for p in deletes if str(p) in tracked]
    commit = "nothing to commit"
    if paths:
        git_out(vault, "add", "--", *[p for p in paths if (vault / p).exists()])
        pending = git_out(vault, "status", "--porcelain", "--", *paths).stdout.strip()
        if pending:
            r = git_out(vault, "commit", "-q", "-m", args.message, "--", *paths)
            if r.returncode != 0:
                sys.exit(f"ERR: git commit failed; drafts kept, rerun after fixing:\n{r.stderr}")
            commit = "commit " + git_out(vault, "rev-parse", "--short", "HEAD").stdout.strip()
    shutil.rmtree(op_dir)
    print(f"promoted {args.op_id}: {len(changed)} written, {len(drafts) - len(changed)} unchanged, "
          f"{len(to_delete)} deleted, {commit}")
    print("\n".join(report))


# ── dupes ────────────────────────────────────────────────────────────────────

DUPES_CACHE = Path(".vault-meta") / "dupes-cache.json"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "host.docker.internal"}
EMBED_BATCH = 32
EMBED_CHARS = 8000


def ollama(url: str, path: str, payload: dict | None = None, timeout: float = 120) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(f"{url.rstrip('/')}{path}", data=data,
                                 headers={"Content-Type": "application/json"})
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # never via a proxy
    with direct.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def unit(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


def cmd_dupes(vault: Path, args: argparse.Namespace) -> None:
    """Print `similarity | page | page` for page pairs at or above the threshold, highest first."""
    host = urllib.parse.urlparse(args.ollama).hostname
    if host not in LOCAL_HOSTS:
        sys.exit(f"ERR: {args.ollama} is not local; page text is only sent to a local Ollama")
    try:
        models = [m.get("name", "") for m in ollama(args.ollama, "/api/tags", timeout=5).get("models", [])]
    except (OSError, ValueError) as e:
        sys.exit(f"ERR: Ollama not reachable at {args.ollama} ({e}); start it or pass --ollama")
    if not any(m == args.model or m.startswith(f"{args.model}:") for m in models):
        sys.exit(f"ERR: model {args.model} not pulled; run: ollama pull {args.model}")

    cache_path = vault / DUPES_CACHE
    try:
        cache = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    stored = cache.get("embeddings", {}) if cache.get("model") == args.model else {}

    entries: dict[str, tuple[str, str]] = {}          # rel -> (hash, text to embed)
    for page in pages(vault):
        # A source page always resembles the concept pages written from it; repeat
        # ingests of one source are caught by `lookup` instead.
        if page.relative_to(vault).parts[:2] == ("wiki", "sources"):
            continue
        text = page.read_text(encoding="utf-8", errors="replace")
        fm = frontmatter(text)
        if fm.get("type") == "meta":
            continue
        content = f"{fm.get('title') or page.stem}\n{fm.get('summary') or ''}\n{body(text)}"[:EMBED_CHARS]
        entries[str(page.relative_to(vault))] = (hashlib.sha256(content.encode()).hexdigest(), content)

    embeddings = {rel: stored[rel]["embedding"] for rel, (h, _) in entries.items()
                  if rel in stored and stored[rel].get("hash") == h}
    missing = [rel for rel in entries if rel not in embeddings]
    for i in range(0, len(missing), EMBED_BATCH):
        batch = missing[i:i + EMBED_BATCH]
        try:
            result = ollama(args.ollama, "/api/embed",
                            {"model": args.model, "input": [entries[r][1] for r in batch]})
        except (OSError, ValueError) as e:
            sys.exit(f"ERR: embedding failed at page {i + 1} of {len(missing)}: {e}")
        for rel, vector in zip(batch, result["embeddings"]):
            embeddings[rel] = vector

    write_atomic(cache_path, json.dumps({"model": args.model, "embeddings": {
        rel: {"hash": entries[rel][0], "embedding": embeddings[rel]} for rel in entries}}).encode("utf-8"))

    rels = sorted(embeddings)
    vectors = [unit(embeddings[r]) for r in rels]
    pairs = []
    for i in range(len(rels)):
        a = vectors[i]
        for j in range(i + 1, len(rels)):
            similarity = sum(map(operator.mul, a, vectors[j]))
            if similarity >= args.threshold:
                pairs.append((similarity, rels[i], rels[j]))
    pairs.sort(reverse=True)
    for similarity, a, b in pairs[:args.top]:
        print(f"{similarity:.3f} | {a} | {b}")
    shown = min(len(pairs), args.top)
    print(f"{len(pairs)} pair(s) at or above {args.threshold} among {len(rels)} pages "
          f"({len(missing)} embedded, {len(rels) - len(missing)} cached){'; showing top ' + str(shown) if len(pairs) > shown else ''}")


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
        value = value.rstrip("/") if key == "url" else link_path(value)
        if not value or value != needle:
            continue
        created = fm.get("creation_date") or fm.get("created")       # `created` in older vaults
        day = created[:10] if isinstance(created, str) and created else "unknown"
        result = f"ingested:{day}:{page.relative_to(vault)}"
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

    sp = sub.add_parser("init", help="create a new vault from the template")
    sp.add_argument("dir", help="new or empty directory")

    sub.add_parser("guard", help="PreToolUse hook: block direct edits to a vault's wiki/ and raw/")

    sp = sub.add_parser("peek", parents=[common],
                        help="recent operations and pages, page count, unfinished ops")
    sp.add_argument("--n", type=int, default=10, help="recent operations to list (default 10)")
    sp.set_defaults(func=cmd_peek)

    sp = sub.add_parser("find", parents=[common], help="search page titles, aliases, tags, summaries")
    sp.add_argument("words", nargs="+", help="all words must match (case-insensitive)")
    sp.add_argument("--limit", type=int, default=20, help="maximum results (default 20)")
    sp.set_defaults(func=cmd_find)

    sp = sub.add_parser("lint", parents=[common],
                        help="dead links, orphans, missing frontmatter or summary, hard wraps")
    sp.add_argument("--drafts", metavar="OP_ID", help="check one operation's draft pages instead")
    sp.set_defaults(func=cmd_lint)

    sp = sub.add_parser("capture", parents=[common], help="save web pages in full into an op's drafts")
    sp.add_argument("urls", nargs="+", help="one or more URLs")
    sp.add_argument("--op", required=True, help="operation id (folder under .drafts/)")
    sp.add_argument("--dir", default="raw/articles", help="raw/ folder to save into (default raw/articles)")
    sp.set_defaults(func=cmd_capture)

    sp = sub.add_parser("draft", parents=[common], help="copy existing pages into an op's drafts to edit")
    sp.add_argument("op_id", help="folder name under .drafts/")
    sp.add_argument("paths", nargs="+", help="vault-relative page paths under wiki/")
    sp.set_defaults(func=cmd_draft)

    sp = sub.add_parser("promote", parents=[common], help="apply an operation's drafts and commit")
    sp.add_argument("op_id", help="folder name under .drafts/")
    sp.add_argument("-m", "--message", required=True, help="commit message (the log entry)")
    sp.add_argument("--delete", action="append", default=[], metavar="PATH",
                    help="wiki page to delete (repeatable)")
    sp.set_defaults(func=cmd_promote, dry_run=False)

    sp = sub.add_parser("check", parents=[common],
                        help="everything promote checks; writes .drafts/OP_ID/changes.diff, changes nothing else")
    sp.add_argument("op_id", help="folder name under .drafts/")
    sp.add_argument("-m", "--message", required=True, help="commit message promote will use")
    sp.add_argument("--delete", action="append", default=[], metavar="PATH", help="wiki page to delete (repeatable)")
    sp.set_defaults(func=cmd_promote, dry_run=True)

    sp = sub.add_parser("dupes", parents=[common], help="likely duplicate pages, via a local Ollama")
    sp.add_argument("--model", default="nomic-embed-text", help="embedding model (default nomic-embed-text)")
    sp.add_argument("--threshold", type=float, default=0.88, help="minimum cosine similarity (default 0.88)")
    sp.add_argument("--top", type=int, default=30, help="pairs to print (default 30)")
    sp.add_argument("--ollama", default="http://127.0.0.1:11434", help="local Ollama URL")
    sp.set_defaults(func=cmd_dupes)

    sp = sub.add_parser("lookup", parents=[common], help="has this source been ingested?")
    g = sp.add_mutually_exclusive_group(required=True)
    g.add_argument("--url", help="source URL")
    g.add_argument("--source", help="raw file path, relative to the vault")
    sp.set_defaults(func=cmd_lookup)

    args = p.parse_args(argv)
    if args.command == "init":
        cmd_init(args)
    elif args.command == "guard":
        cmd_guard(args)
    else:
        args.func(resolve_vault(args.vault), args)


if __name__ == "__main__":
    main()
