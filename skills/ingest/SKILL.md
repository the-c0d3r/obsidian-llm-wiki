---
name: ingest
description: Add a source to the LLM wiki from a URL or a file in raw/. Captures web pages in full, writes a source page plus new or updated concept pages, and sends them through review. Use for "ingest <url>", "ingest raw/articles/x.md", "add this article to the wiki".
argument-hint: "<url or raw/ path>"
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *)
---

# Ingest

`W` stands for `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`. Write that full path in every command: no shell variable, no `python3` in front, one `wiki.py` command per Bash call with no `;` or `&&`, so the plugin's permission rules match. Read files with the Read tool, not `cat` or `sed`. Run it from the vault root. Read `${CLAUDE_PLUGIN_ROOT}/skills/wiki/gate.md` first; its drafting rules apply.

## 1. Already ingested?

- URL: `W lookup --url <url>`. `ingested:...` means stop and tell the user which page has it, unless they asked to re-ingest.
- File in `raw/`: `W lookup --source <path>`. `:unchanged` means stop; `:changed` means update the existing source page instead of creating one.

## 2. Capture (URLs only)

Pick an op id. Run `W capture <url> --op <op-id>`. It saves the full page into the op's drafts and prints the path and word count. If it prints `FAILED`, stop and tell the user why; suggest saving the page with Obsidian Web Clipper into `raw/` and ingesting that file. Never fetch the page another way.

## 3. Read

- The source, in full.
- `W peek` for current context.
- `W find <words>` for 2 to 4 of the source's main ideas, to see which pages exist.
- Up to 5 existing related pages, in full.

## 4. Draft

- One source page, `wiki/sources/<slug>.md`: frontmatter `title`, `summary`, `url` (web sources), `source: "[[<raw path>]]"`, `tags` (`promote` adds the dates); copy `author` and `published` from the capture's frontmatter when it has them, and never guess either. Body: what the source argues, its key claims (each traceable to the source), and links to the concept pages.
- New concept or entity pages only for ideas that will be linked from more than this one source or that the user cares about; otherwise keep the idea on the source page.
- Updates to existing pages: `W draft <op-id> <path>`, then Edit the copy to add what this source contributes, with a link to the source page.
- Write only what the source supports. Mark your own synthesis as such.

## 5. Gate

Follow `gate.md` steps 1 to 5 with message `ingest: <source title>`. Pass the raw file and the related pages you read to the reviewer.
