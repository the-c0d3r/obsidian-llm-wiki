# obsidian-llm-wiki

A Claude Code plugin that keeps an LLM wiki (Andrej Karpathy's pattern: immutable sources, an LLM-written wiki, a schema) in a folder of Markdown files under git. A reviewer agent checks every proposed change and asks you only when it finds a conflict. Obsidian is the recommended viewer, not a requirement.

Status: in development, not yet released. Design: [SPEC.md](SPEC.md).

## Requirements

- Claude Code
- Python 3.10 or newer (standard library only)
- git
- Node, for capturing web pages in full with Defuddle
- Obsidian with the core Bases plugin, to browse the index (optional)
- Optional: Ollama with `nomic-embed-text`, for the vault-wide duplicate scan
- Optional: Obsidian Web Clipper, to save an article you are reading into `raw/`; also the fallback for pages Defuddle cannot read

## Install

```
/plugin install obsidian-llm-wiki --marketplace the-c0d3r/obsidian-llm-wiki
```

On Claude Code versions without that form:

```
claude plugin marketplace add the-c0d3r/obsidian-llm-wiki
claude plugin install obsidian-llm-wiki@obsidian-llm-wiki-marketplace
```

Update with `claude plugin marketplace update obsidian-llm-wiki-marketplace`, then `claude plugin update obsidian-llm-wiki@obsidian-llm-wiki-marketplace`, and restart Claude Code.

## Use

Start Claude Code in an empty folder and ask it to set up a wiki, or run `/obsidian-llm-wiki:wiki`. Then, inside the vault:

| Say | Skill | What happens |
| --- | --- | --- |
| `ingest https://example.com/article` | `ingest` | The page is captured in full into `raw/`; a source page and concept pages are drafted and reviewed |
| `save this` | `save` | The selected part of the conversation becomes a note, after review |
| `what does my wiki say about X?` | `query` | An answer from your pages, with links; read-only |
| `research X` | `autoresearch` | Up to 3 rounds of web search; every page used is captured; a cited research page is filed after review |
| `lint the wiki`, `find duplicates` | `lint` | Broken links, orphans, missing summaries; duplicate pairs via Ollama; fixes and merges after review |
| `wiki status` | `wiki` | Active threads, recent operations, unfinished ones |

Every change is drafted in `.drafts/`, checked by `wiki.py lint`, read by the reviewer agent, then written and committed by `wiki.py promote`, one commit per operation. With `review: on-escalation` (the default, in the vault's `CLAUDE.md`) you are asked only when the reviewer finds a contradiction, a duplicate, removed content, an unsupported claim or a prompt injection, and for every deletion. Set `review: always` to approve each change yourself.

## Vault layout

```
vault/
├── .drafts/                 proposed changes awaiting review (gitignored)
├── .vault-meta/
│   └── vault.json
├── raw/                     sources, immutable once captured
├── wiki/
│   ├── concepts/
│   ├── entities/
│   ├── questions/
│   ├── sources/             one page per source
│   ├── hot.md               active threads, curated
│   └── index.base           the index, an Obsidian Base
└── CLAUDE.md                vault rules and review mode
```

## Development

```
claude --plugin-dir /path/to/obsidian-llm-wiki     # load this checkout instead of an installed copy
python3 -m unittest                                # unit and privacy tests
claude plugin validate .
```

`tool/wiki.py --help` lists the CLI the skills use.

## Credits

Forked from [claude-obsidian](https://github.com/AgriciDaniel/claude-obsidian) 1.6.0 by AgriciDaniel (MIT). Based on Andrej Karpathy's LLM wiki pattern. Web pages are captured with [Defuddle](https://github.com/kepano/defuddle).
