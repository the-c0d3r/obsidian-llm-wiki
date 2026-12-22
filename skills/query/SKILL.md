---
name: query
description: Answer a question from the LLM wiki's own pages, citing them. Read-only. Use for "what does my wiki say about X", "query: X", or any question about topics the vault covers.
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *)
---

# Query

`W` means `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`; run it from the vault root.

1. `W peek` for current context.
2. `W find <words>` with 1 to 3 searches for the question's key terms. The summaries in the results decide which pages to open.
3. Read at most 5 pages in full, unless the user asks for a broader answer.
4. Answer from those pages only, citing each claim with `[[Page]]`. Say plainly what the wiki does not cover; do not fill gaps from general knowledge without labelling it as such.
5. If the answer is worth keeping, offer to save it (the `save` skill). Do not save without a yes.

Never list folders or read `index.base` to find pages; use `find`.
