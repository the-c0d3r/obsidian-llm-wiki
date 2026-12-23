<div align="center">

# obsidian-llm-wiki

**Let Claude build and maintain your knowledge base, without letting it write to your notes unchecked.**

[![CI](https://github.com/the-c0d3r/obsidian-llm-wiki/actions/workflows/ci.yml/badge.svg)](https://github.com/the-c0d3r/obsidian-llm-wiki/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757?logo=anthropic&logoColor=white)
![Obsidian](https://img.shields.io/badge/Obsidian-ready-7C3AED?logo=obsidian&logoColor=white)

[Quick start](#quick-start) · [How it works](#how-it-works) · [Design](SPEC.md)

</div>

Give Claude Code a URL, a file or a question. It captures the source in full, writes or updates wiki pages, and a second agent reviews the change before anything reaches your vault. Clean changes are committed to git; anything doubtful comes back to you with the evidence quoted.

Status: pre-release (1.0.0-dev). Design: [SPEC.md](SPEC.md).

## What is an LLM wiki?

An LLM wiki is a knowledge base that a language model writes and keeps up to date for you. Andrej Karpathy described the pattern in his [LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) gist (April 2026): "a pattern for building personal knowledge bases using LLMs."

The usual way to use an LLM with your documents is retrieval (RAG): the model searches them each time you ask, and in Karpathy's words, "the LLM is rediscovering knowledge from scratch on every question." An LLM wiki does that work once. As each source arrives, the model writes what it says into linked pages, so the knowledge builds up and stays current.

The pattern has three layers:

| Layer | What it is | Here |
| --- | --- | --- |
| Raw sources | The documents you collect; the model reads them but never changes them | `raw/` |
| The wiki | Markdown pages the model writes and maintains: summaries, concepts, entities, links | `wiki/` |
| The schema | Instructions telling the model how the wiki is organised | the plugin's skills |

You work with it through three operations: **ingest** a source, **query** the wiki, and **lint** it to keep it healthy. This plugin implements all three, adds `save` and `research`, and puts a review step in front of every write.

## What it looks like

From a real `research` run, shortened:

```
> research WiFi positioning systems: how they work and who operates them

Captured 8 pages. Drafted a research page and 8 source pages.

Reviewer: ESCALATE
1. unsupported  (KrebsOnSecurity source page)
   Draft:   "Brian Krebs, 2024-05-21"
   Source:  no byline; the capture shows only "2024/05" in the URL and "Update, May 22"

Options: fix it, then promote / approve as is / discard.
```

Nothing is written until you answer. Every change that goes through is one git commit, so `git log` is the wiki's history and any operation can be reverted.

## How it works

```mermaid
flowchart LR
  A([ingest / save / research]) --> B[drafts in .drafts/]
  B --> C{wiki.py check<br/>lint + dry run}
  C --> D{reviewer agent}
  D -- APPLY --> E[promote:<br/>one git commit]
  D -- ESCALATE --> F([you decide:<br/>fix, approve, discard])
  F --> E
```

## Why use it

- **You see every change before it lands.** Drafts go to `.drafts/`; a reviewer agent checks them for contradictions, duplicates, unsupported claims, content removal and prompt injection in fetched pages; a hook blocks Claude from editing `wiki/` directly.
- **Sources are kept in full.** Web pages are captured with Defuddle, not summarised by a model, so the reviewer checks claims against the real text, and so can you.
- **Plain files, no lock-in.** Markdown, YAML frontmatter and git. Obsidian is the recommended viewer; the index is an Obsidian Base, so nothing has to be regenerated.
- **Light on tokens.** A small CLI does the bookkeeping (lookups, diffs, dates, commits), so the model spends its tokens on content. In a measured comparison it used about a third fewer output tokens than the plugin it was forked from, and small edits get a shorter review.

## Quick start

```
/plugin install obsidian-llm-wiki --marketplace the-c0d3r/obsidian-llm-wiki
```

Then run `claude` in an empty folder and say "set up a wiki here". Add your first source with `ingest <url>`.

## Requirements

- Python 3.9 or newer, standard library only (the `python3` that ships with macOS is enough)
- git
- Node, for capturing web pages in full with Defuddle
- Obsidian with the core Bases plugin, to browse the index (optional)
- Optional: Ollama with `nomic-embed-text`, for the vault-wide duplicate scan
- Optional: Obsidian Web Clipper, to save an article you are reading into `raw/`; also the fallback for pages Defuddle cannot read

## Install

```
/plugin install obsidian-llm-wiki --marketplace the-c0d3r/obsidian-llm-wiki
```

On Claude Code older than v2.1.275:

```
claude plugin marketplace add the-c0d3r/obsidian-llm-wiki
claude plugin install obsidian-llm-wiki@obsidian-llm-wiki-marketplace
```

Update with `claude plugin marketplace update obsidian-llm-wiki-marketplace`, then `claude plugin update obsidian-llm-wiki@obsidian-llm-wiki-marketplace`, and restart Claude Code.

## Use

Start Claude Code in an empty folder and ask it to set up a wiki, or run `/obsidian-llm-wiki:wiki`. Then, inside the vault:

| Say | Skill | What happens |
| --- | --- | --- |
| `ingest https://example.com/article` | `ingest` | The page is captured in full into `raw/`, with charts and inline images reduced to their text labels; a source page and concept pages are drafted and reviewed |
| `save this`, `correct page X` | `save` | The selected part of the conversation becomes a note or an update; a correction is applied to every page that states the claim. After review |
| `what does my wiki say about X?` | `query` | An answer from your pages, with links; read-only |
| `research X` | `autoresearch` | Up to 3 rounds of web search; every page used is captured; a cited research page is filed after review |
| `lint the wiki`, `find duplicates` | `lint` | Broken links, orphans, missing summaries; duplicate pairs via Ollama; fixes and merges after review |
| `wiki status` | `wiki` | Recent operations and the pages they touched, unfinished ones |

Every change is drafted in `.drafts/`, checked by `wiki.py lint`, read by the reviewer agent, then written and committed by `wiki.py promote`, one commit per operation. You are asked when the reviewer finds a contradiction, a duplicate, removed content, an unsupported claim or a prompt injection, and for every deletion. To approve every change yourself, use Claude Code's default permission mode: the skills pre-approve every `wiki.py` command except `promote`, so Claude Code asks before each write. In bypass or auto mode, clean changes are committed straight away.

The plugin's hooks keep this true outside the skills too: in a vault, Claude's Write and Edit tools are blocked from changing `wiki/` and `raw/` directly, so every change goes through the gate. Your own edits in Obsidian are not affected. The plugin never reads or writes your `CLAUDE.md`.

Pages carry `creation_date` and `modified_date` (`YYYY-MM-DD HH:mm`); `promote` sets them for changes made through the plugin. For hand edits, Obsidian's Linter plugin (YAML Timestamp rule, same keys and format) keeps them in step.

## Vault layout

```
vault/
├── .drafts/                 proposed changes awaiting review (gitignored)
├── .vault-meta/
│   └── vault.json           marks the folder as a vault
├── raw/                     sources, immutable once captured
├── wiki/
│   ├── concepts/
│   ├── entities/
│   ├── questions/
│   ├── sources/             one page per source
│   └── index.base           the index, an Obsidian Base
└── .gitignore               .drafts/, dupes cache
```

## Development

```
claude --plugin-dir /path/to/obsidian-llm-wiki     # load this checkout instead of an installed copy
python3 -m unittest                                # unit and privacy tests
python3 tests/run_reviewer_evals.py                # reviewer cases against a real model (uses API credit)
claude plugin validate .
```

`tool/wiki.py --help` lists the CLI the skills use.

## Credits

Inspired by [claude-obsidian](https://github.com/AgriciDaniel/claude-obsidian) by AgriciDaniel, which this project started as a replacement for. Based on Andrej Karpathy's [LLM Wiki](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f) pattern. Web pages are captured with [Defuddle](https://github.com/kepano/defuddle).
