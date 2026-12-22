# Review gate

Every change to the vault goes through these steps. `W` below means `"${CLAUDE_PLUGIN_ROOT}/tool/wiki.py"`; run it from the vault root.

## 1-2. Check and diff

Run `W promote <op-id> -m "<type>: <title>" [--delete <path>]... --dry-run`. The message is the log entry: `<type>` is `ingest`, `save`, `research`, `lint` or `merge`; the title names what changed. Use the same message and `--delete` arguments in step 4.

The dry run lints the drafts and checks everything `promote` would; on success it writes `.drafts/<op-id>/changes.diff` and prints one summary line. You do not need to read the diff. If it refuses, it lists every problem: fix lint findings in the drafts and run it again; for uncommitted user edits, a raw file that would change, or links to a deleted page, fix the cause or ask the user. Do not work around it.

## 3. Review

Spawn the `wiki-reviewer` agent with: the op id, `.drafts/<op-id>/changes.diff`, the source paths as they exist now (a source captured in this op is at `.drafts/<op-id>/pages/raw/...`; none for a saved note) and the related pages you read. Wait for its verdict.

## 4. Decide

Read `review:` in the vault's `CLAUDE.md` (default `on-escalation`).

- APPLY, review `on-escalation`, and no `--delete`: run the step 1-2 command without `--dry-run`.
- Otherwise (ESCALATE, review `always`, or any deletion): show the user the findings with their quotes, and a one-paragraph summary of the change (pages created, pages changed, pages deleted). Nothing is promoted until the user answers:
  - approve: promote as in step 1-2 without `--dry-run`.
  - change something: edit the drafts, then start again at step 1.
  - discard: delete `.drafts/<op-id>/`.

## 5. Report

One line: what was promoted and the commit hash `promote` printed. If a step failed, say which and leave the drafts in place; `W peek` lists unfinished operations and a rerun of `promote` is safe.

## Drafting rules (all skills)

- Op id: `<type>-<YYYYMMDD>-<slug>`, for example `ingest-20261222-bug-blind`.
- New page: Write it to `.drafts/<op-id>/pages/<vault path>`.
- Existing page: run `W draft <op-id> <vault path>`, then Edit the copy. Never retype a whole existing page.
- Every page has frontmatter with `title` and a one-line `summary`. Source pages also have `url` (when from the web) and `source: <raw path>`; `promote` fills `source_hash`.
- One line per paragraph and per list item; never hard-wrap.
- Link with `[[wikilinks]]` to pages that exist or are in the same op.
- Never Write or Edit files under `wiki/` or `raw/` directly; only drafts.
