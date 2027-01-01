# Review gate

Every change to the vault goes through these steps. If `W peek` printed `(no git history)`, stop before drafting: tell the user the vault has no commits and ask them to commit its current state; do not commit it yourself unless they ask. `W` stands for `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`. Write that full path in every command: no shell variable, no `python3` in front, one `wiki.py` command per Bash call with no `;` or `&&`, so the plugin's permission rules match. Read files with the Read tool, not `cat` or `sed`. Run it from the vault root.

## 1-2. Check and diff

Run `W check <op-id> -m "<type>: <title>" [--delete <path>]...`. The message is the log entry: `<type>` is `ingest`, `save`, `research`, `lint` or `merge`; the title names what changed. Use the same message and `--delete` arguments in step 4.

`check` lints the drafts and checks everything `promote` would, without writing to the vault. It always writes `.drafts/<op-id>/changes.diff` and prints one summary line; you do not need to read the diff. Findings a page already had before this op print as `existing, not blocking`: leave them unless the user asked. If it refuses, it lists every problem: fix lint findings the drafts introduced and run it again; for uncommitted user edits, a raw file that would change, or links to a deleted page, fix the cause or ask the user. Do not work around it.

## 3. Review

Spawn the `wiki-reviewer` agent with: the user's request in one or two sentences, the op id, `.drafts/<op-id>/changes.diff`, the source paths as they exist now (a source captured in this op is at `.drafts/<op-id>/pages/raw/...`; none for a saved note) and the related pages you read. Wait for its verdict.

## 4. Decide

- APPLY and no `--delete`: run `W promote <op-id> -m "<same message>"`. The skills never pre-approve `promote`, so in Claude Code's default permission mode the user is asked before every write; in bypass or auto mode it runs straight away.
- ESCALATE, or any deletion: show the user the findings with their quotes, and a one-paragraph summary of the change (pages created, pages changed, pages deleted). Nothing is promoted until the user answers:
  - approve: `W promote <op-id> -m "<same message>" [--delete <path>]...`.
  - change something specific (for example "replace the old callout", or fixes on other pages the reviewer pointed to): make exactly those edits, adding pages to the op if the fixes need them, run `check` again, then promote. The user's choice is the approval; no second review. If you change anything beyond what they chose, start again at step 1.
  - rework the drafts more broadly: edit them, then start again at step 1.
  - discard: delete `.drafts/<op-id>/`.

## 5. Report

Give the user the report `promote` printed as it is: the summary line with the commit hash, then each page as new, changed or deleted, with its changed lines and Obsidian link. Add nothing to it. If a step failed, say which and leave the drafts in place; `W peek` lists unfinished operations and a rerun of `promote` is safe.

## Drafting rules (all skills)

- Op id: `<type>-<YYYYMMDD>-<slug>`, for example `ingest-20261222-bug-blind`.
- New page: Write it to `.drafts/<op-id>/pages/<vault path>`.
- Existing page: run `W draft <op-id> <vault path>`, then Edit the copy. Never retype a whole existing page.
- Change drafts with the Write and Edit tools only, never with shell commands or scripts; send several Edits in one turn when you can.
- Read any page in full before you describe it or say what it claims; a link target you have not read may say something else.
- Every page has frontmatter with `title` and a one-line `summary`. Source pages also have `url` (when from the web) and `source: "[[<raw path>]]"`, a quoted link to the capture; `promote` fills `source_hash`.
- Dates: `promote` sets `creation_date` on new pages and `modified_date` on every page it changes (`YYYY-MM-DD HH:mm`). Never write or edit those two fields yourself.
- One line per paragraph and per list item; never hard-wrap.
- Filenames: ASCII only, no `: % \ " < > | ? *`; titles may keep any characters.
- Link with `[[wikilinks]]` to pages that exist or are in the same op.
- Change only what the user asked for. Propose any other edit you think a page needs (an answered open question, a stale line) separately; do not fold it into the op.
- Never Write or Edit files under `wiki/` or `raw/` directly; only drafts.
