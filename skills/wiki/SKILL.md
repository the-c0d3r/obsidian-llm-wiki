---
name: wiki
description: Set up an LLM wiki vault, show its status (recent operations, unfinished ones), or update the active threads in hot.md. Use for "set up a wiki", "wiki status", "update hot cache".
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" peek *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" find *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lookup *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" capture *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" draft *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" check *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" lint *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" dupes *), Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" init *)
---

# Wiki

`W` means `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`. Every change follows the review gate in `${CLAUDE_PLUGIN_ROOT}/skills/wiki/gate.md`; read it before drafting anything.

## Set up

If the current directory has no `.vault-meta/vault.json`, ask where the new vault should go, then run `W init <dir>`. It refuses a non-empty directory. Tell the user to open the folder in Obsidian (optional) and to start Claude Code inside it.

## Status

Run `W peek`. Report the active threads, the last operations, the page count and any unfinished operations. For an unfinished operation, offer to resume it (start the gate at step 1) or discard it (delete `.drafts/<op-id>/`).

## Approving changes

The user is asked when the reviewer escalates and for every deletion. To approve every change, they run Claude Code in its default permission mode: `promote` is the one `wiki.py` command the skills do not pre-approve, so Claude Code asks before each write.

## Active threads

`wiki/hot.md` holds what the user is working on now. Change it only when asked: `W draft <op-id> wiki/hot.md`, edit the copy, then the gate with message `save: active threads`.

## Which skill

- A URL or file to add: `ingest`.
- Something from this conversation to keep: `save`.
- A question about the wiki's content: `query`.
- Research a topic on the web: `autoresearch`.
- Health check, broken links, duplicates, merges: `lint`.
