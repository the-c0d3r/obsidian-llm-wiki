# Changelog

## Unreleased (1.0.0)

A rewrite inspired by claude-obsidian 1.6.0, built around a review gate and a single CLI; no code is shared. See SPEC.md.

- `tool/wiki.py`: `init`, `guard`, `peek`, `find`, `lookup`, `capture`, `draft`, `check`, `promote`, `lint`, `dupes`.
- Every change is drafted in `.drafts/`, linted, reviewed by the `wiki-reviewer` agent and committed by `promote`, one commit per operation. A hook blocks direct Write and Edit calls on `wiki/` and `raw/`.
- In Claude Code's default permission mode, only `promote` asks for approval.
- `promote` sets `creation_date` and `modified_date`, and prints a report of what it wrote: new, changed and deleted pages, their changed lines and an `obsidian://` link to each.
- Skills: `wiki`, `ingest`, `save`, `query`, `lint`, `autoresearch`; shared gate in `skills/wiki/gate.md`.
- Index is an Obsidian Base (`wiki/index.base`); no generated or hand-kept index files.
- History is git; `peek` shows recent operations at session start.
- Web pages are captured in full with Defuddle (pinned), with inline SVGs reduced to their text labels and the page's title, author and published date kept in the capture's frontmatter; WebFetch is not used for content.
- Removed from 1.6.0: `log.md`, `hot.md`, `index.md`, page addresses, the manifest, per-folder `_index.md`, log folding, multi-host adapters, bundled Obsidian syntax skills.
