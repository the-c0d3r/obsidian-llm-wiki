---
name: wiki
description: Set up an LLM wiki vault or show its status (recent operations, pages worked on, unfinished operations). Use for "set up a wiki", "wiki status", "what was I working on".
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash(python3 "${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *)
---

# Wiki

`W` stands for `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`. Write that full path in every command: no shell variable, no `python3` in front, one `wiki.py` command per Bash call with no `;` or `&&`, so the plugin's permission rules match. Read files with the Read tool, not `cat` or `sed`. Every change follows the review gate in `${CLAUDE_PLUGIN_ROOT}/skills/wiki/gate.md`; read it before drafting anything.

## Set up

If the current directory has no `.vault-meta/vault.json`, ask where the new vault should go, then run `W init <dir>`. It refuses a non-empty directory. Tell the user to open the folder in Obsidian (optional) and to start Claude Code inside it.

## Status

Run `W peek`. Report the last operations, the pages they touched, the page count and any unfinished operations. For an unfinished operation, offer to resume it (start the gate at step 1) or discard it (delete `.drafts/<op-id>/`).

## Approving changes

The user is asked when the reviewer escalates and for every deletion. To approve every change, they run Claude Code in its default permission mode: `promote` is the one `wiki.py` command the skills do not pre-approve, so Claude Code asks before each write.

## Which skill

- A URL or file to add: `ingest`.
- Something from this conversation to keep: `save`.
- A question about the wiki's content: `query`.
- Research a topic on the web: `autoresearch`.
- Health check, broken links, duplicates, merges: `lint`.
