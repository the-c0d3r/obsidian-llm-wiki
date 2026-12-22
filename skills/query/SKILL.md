---
name: query
description: Answer a question from the LLM wiki's own pages, citing them. Read-only. Use for "what does my wiki say about X", "query: X", or any question about topics the vault covers.
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *)
---

# Query

`W` stands for `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`. Write that full path in every command: no shell variable, no `python3` in front, one `wiki.py` command per Bash call with no `;` or `&&`, so the plugin's permission rules match. Read files with the Read tool, not `cat` or `sed`. Run it from the vault root.

1. `W peek` for current context.
2. `W find <words>` with 1 to 3 searches for the question's key terms. The summaries in the results decide which pages to open.
3. Read at most 5 pages in full, unless the user asks for a broader answer.
4. Answer from those pages only, citing each claim with `[[Page]]`. Say plainly what the wiki does not cover; do not fill gaps from general knowledge without labelling it as such.
5. If the answer is worth keeping, offer to save it (the `save` skill). Do not save without a yes.

Never list folders or read `index.base` to find pages; use `find`.
