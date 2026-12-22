# Changelog

## Unreleased (2.0.0)

Rewrite of the claude-obsidian 1.6.0 fork around a review gate and a single CLI. See SPEC.md.

- `tool/wiki.py`: `init`, `peek`, `find`, `lookup`, `capture`, `draft`, `promote`, `lint`, `dupes`.
- Every change is drafted in `.drafts/`, linted, reviewed by the `wiki-reviewer` agent and committed by `promote`, one commit per operation.
- Skills: `wiki`, `ingest`, `save`, `query`, `lint`, `autoresearch`; shared gate in `skills/wiki/gate.md`.
- Index is an Obsidian Base (`wiki/index.base`); no generated or hand-kept index files.
- History is git; `log.md` is no longer written. `hot.md` holds curated active threads only.
- Web pages are captured in full with Defuddle (pinned); WebFetch is not used for content.
- Removed from 1.6.0: page addresses, the manifest, per-folder `_index.md`, log folding, multi-host adapters, bundled Obsidian syntax skills.
