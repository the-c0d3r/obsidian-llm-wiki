---
name: lint
description: Health check for the LLM wiki - broken links, orphan pages, missing summaries, hard-wrapped prose, and likely duplicate pages - then fix or merge through review. Use for "lint the wiki", "check the wiki", "find duplicates", "merge duplicates".
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *)
---

# Lint

`W` stands for `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`. Write that full path in every command: no shell variable, no `python3` in front, one `wiki.py` command per Bash call with no `;` or `&&`, so the plugin's permission rules match. Read files with the Read tool, not `cat` or `sed`. Run it from the vault root. Read `${CLAUDE_PLUGIN_ROOT}/skills/wiki/gate.md` before drafting fixes.

## Report

Run `W lint` and summarise the findings by type with counts and a few examples. Ask which to fix; do not fix everything unasked.

- Missing summary, hard wrap: mechanical; draft fixes (`W draft`, then Edit) in batches of up to 20 pages per op, message `lint: <what>`.
- Dead link: create the missing page only if the user wants it; otherwise relink to an existing page (`W find`) or unlink.
- Orphan: suggest pages that should link to it, or leave it; ask.

## Duplicates

Needs a local Ollama with `nomic-embed-text` (`ollama pull nomic-embed-text`). Run `W dupes`; if Ollama runs elsewhere on this machine, pass `--ollama <url>`. If it is unavailable, say so and stop.

For each pair the user wants to look at, read both pages and say whether they are the same idea. To merge:

1. Pick the page to keep. `W draft <op-id> <kept page>`, then Edit it to include what only the other page had.
2. Find pages that link to the removed one (Grep for `[[<removed title>` in `wiki/`), draft each and relink to the kept page.
3. Gate with message `merge: <removed> into <kept>` and `--delete <removed page>`. A deletion always goes to the user.
