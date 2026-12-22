# LLM wiki vault

This folder is an LLM wiki maintained with the obsidian-llm-wiki plugin.

review: on-escalation

## Layout

- `raw/`: sources, immutable once captured.
- `wiki/`: pages written by Claude, one idea per page. `wiki/sources/` holds one page per source.
- `wiki/hot.md`: active threads, curated.
- `wiki/index.base`: the index, an Obsidian Base; nothing maintains it by hand.

## Page rules

- Every page has frontmatter with `title` and a one-line `summary`.
- Source pages also record `url`, `source` (raw path) and `source_hash`.
- Write each paragraph and list item on one line; never hard-wrap prose.
- Link pages with `[[wikilinks]]`.

## Changes

All changes go through the plugin: drafts in `.drafts/`, review, then `promote`, one commit per operation. Set `review: always` above to approve every change yourself.
