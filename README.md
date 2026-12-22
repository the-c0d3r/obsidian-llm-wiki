# obsidian-llm-wiki

A Claude Code plugin that keeps an LLM wiki (Andrej Karpathy's pattern: immutable sources, an LLM-written wiki, a schema) in a folder of Markdown files under git. A reviewer agent checks every proposed change and asks you only when it finds a conflict. Obsidian is the recommended viewer, not a requirement.

Status: in development, not yet released. Design: [SPEC.md](SPEC.md).

## Requirements

- Claude Code
- Python 3 (standard library only)
- git
- Node, for capturing web pages in full with Defuddle
- Obsidian with the core Bases plugin, to browse the index (optional)
- Optional: Ollama, for the vault-wide duplicate scan
- Optional: Obsidian Web Clipper, to save an article you are reading into `raw/`; also the fallback for pages Defuddle cannot read

## Credits

Forked from [claude-obsidian](https://github.com/AgriciDaniel/claude-obsidian) 1.6.0 by AgriciDaniel (MIT). Based on Andrej Karpathy's LLM wiki pattern.
