---
name: wiki
description: Set up an LLM wiki vault, show its status (recent operations, unfinished ones), switch review mode, or update the active threads in hot.md. Use for "set up a wiki", "wiki status", "review everything", "update hot cache".
allowed-tools: Bash("${CLAUDE_PLUGIN_ROOT}/tool/wiki.py" *)
---

# Wiki

`W` means `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`. Every change follows the review gate in `${CLAUDE_PLUGIN_ROOT}/skills/wiki/gate.md`; read it before drafting anything.

## Set up

If the current directory has no `.vault-meta/vault.json`, ask where the new vault should go, then run `W init <dir>`. It refuses a non-empty directory. Tell the user to open the folder in Obsidian (optional) and to start Claude Code inside it.

## Status

Run `W peek`. Report the active threads, the last operations, the page count and any unfinished operations. For an unfinished operation, offer to resume it (start the gate at step 1) or discard it (delete `.drafts/<op-id>/`).

## Review mode

The vault's `CLAUDE.md` has one line `review: on-escalation` or `review: always`. Change it only when the user asks; edit that line directly (it is not a wiki page).

## Active threads

`wiki/hot.md` holds what the user is working on now. Change it only when asked: `W draft <op-id> wiki/hot.md`, edit the copy, then the gate with message `save: active threads`.

## Which skill

- A URL or file to add: `ingest`.
- Something from this conversation to keep: `save`.
- A question about the wiki's content: `query`.
- Research a topic on the web: `autoresearch`.
- Health check, broken links, duplicates, merges: `lint`.
