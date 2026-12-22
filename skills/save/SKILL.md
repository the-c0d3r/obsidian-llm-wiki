---
name: save
description: Save something from this conversation into the LLM wiki, as a new note or as an update or correction to an existing page, through review. Use when the user asks to keep or change specific content, such as "save this", "file this to the wiki", "update page X", "correct page X".
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *)
---

# Save

`W` stands for `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`. Write that full path in every command: no shell variable, no `python3` in front, one `wiki.py` command per Bash call with no `;` or `&&`, so the plugin's permission rules match. Read files with the Read tool, not `cat` or `sed`. Run it from the vault root. Read `${CLAUDE_PLUGIN_ROOT}/skills/wiki/gate.md` first; its drafting rules apply.

1. Save only what the user selected. If that is unclear, ask in one question.
2. `W find <words>` for the topic. If a page already covers it, propose adding to that page (`W draft`, then Edit) instead of a new one. For a correction, first Grep `wiki/` for every wording of the wrong claim and draft every page that states it in the same op; on a source page, keep what the source says and add an attributed note.
3. Draft the note: answers and analyses usually go to `wiki/questions/`, ideas to `wiki/concepts/`. Frontmatter `title`, `summary`, `tags` (`promote` adds the dates). Link to the pages it relies on.
4. Gate with message `save: <title>`. There is no source; tell the reviewer the content comes from the conversation.
