# obsidian-llm-wiki: specification and release plan

Status: draft, 2026-12-22. Owner: the-c0d3r.

## 1. Purpose

A Claude Code plugin that maintains an LLM wiki (Karpathy pattern: immutable sources, LLM-written wiki, schema) in a folder of Markdown files under git. Obsidian is the recommended viewer, not a requirement.

### Goals

1. **Review before write.** No LLM-written page reaches the wiki unchecked. A reviewer agent reads every proposed change and escalates conflicts to the human.
2. **Low token use.** Claude never reads or re-emits large bookkeeping files; mechanical checks run in code, not in a model.
3. **Simple.** About 20 files: six skills, one agent, one CLI with seven subcommands. Plain files, git for history and undo. Requires only Python 3 stdlib and git; Ollama is optional.
4. **Shareable and updatable.** Installable from GitHub through the Claude Code marketplace; updates arrive with `claude plugin update`.

### Non-goals

- Compatibility with upstream claude-obsidian v3.
- Hosts other than Claude Code.
- Multi-user or concurrent writers. One person, one vault, one writer at a time.
- Machinery for problems not yet seen: vault format migrations, operation state tracking, stable page addresses. Each is added when a real need appears.

## 2. Decisions

| # | Decision | Basis |
| --- | --- | --- |
| D1 | Own fork of claude-obsidian 1.6.0, not upstream v3. | v3 requires full-file replacement of index, log and hot cache on every save and ingest; its review shows paths, not content. Rehearsal record: `v3-migration-plan.md`. |
| D2 | Name `obsidian-llm-wiki`, marketplace `obsidian-llm-wiki-marketplace`, repo `the-c0d3r/obsidian-llm-wiki`. | Chosen 2026-12-22, "for now". |
| D3 | Pages are reviewed; bookkeeping (index entries, hot cache) is written directly by the CLI. | Bookkeeping is mechanical and short; review effort goes where the LLM writes prose. |
| D4 | One git commit per operation; the commit message is the log entry. `wiki/log.md` is frozen and no longer appended. | Claude never reads the log; git already records every operation. The log was the largest file (144 KB). |
| D5 | The public plugin repo and the private vault repo are separate. The plugin repo starts with fresh history. | The current repo's history contains personal vault content and must never be published. |
| D6 | No bundled Obsidian syntax skills; kepano's `obsidian-skills` plugin is listed as an optional companion. | The fork's copies differ from kepano's 1.2.4 by 81 to 641 diff lines and duplicate a maintained plugin. |
| D7 | The vault is resolved from `--vault`, else the current directory (must contain `.vault-meta/vault.json`), in one place in the CLI. | Installed plugins live in `~/.claude/plugins/cache/...`; the 1.6.0 scripts located the vault from their own path. |
| D8 | One CLI, `tool/wiki.py`, replaces the 14 scripts and 4 `bin/` scripts of 1.6.0. | One place for vault resolution and tests; one language. |
| D9 | Skills: `wiki`, `ingest`, `save`, `query`, `lint`, `autoresearch`. Agent: `wiki-reviewer`. | The four goals plus web research, which the author uses most (28 research runs in the log). |
| D10 | Development loads the plugin with `claude --plugin-dir <clone>`. | Built into Claude Code; no install script. |
| D11 | No page addresses (`c-NNNNNN`), counter or address map. | 674 pages carry an address; 2 pages reference one in their text. The map had drifted (3 bad entries). Existing frontmatter stays as inert data. |
| D12 | No manifest. A source page's frontmatter records `url`, `source` (raw path) and `source_hash`; `lookup` searches these to detect sources already ingested. | The function stays, the separate file goes. URL checks already read source-page frontmatter (228 of 232 source pages carry `url`). Of 183 manifest records, 18 point to no existing source page and 31 store `url-fetch` instead of a hash. |
| D13 | Mechanical checks (links, frontmatter, folders, hard-wrapped prose) run in `wiki.py lint`, on drafts before review. The reviewer makes judgement calls only. | Deterministic checks cost no tokens in code. |
| D14 | Duplicate scan across the whole vault: `wiki.py dupes`, using a local Ollama embedding model when available. | Covers the reviewer's blind spot (it reads at most 5 related pages). The author ran the 1.6.0 equivalent in April, May and October. |
| D15 | Review mode is one line in the vault's `CLAUDE.md`: `review: on-escalation` (default) or `review: always`. | One setting; no config file. |

## 3. Architecture

```mermaid
flowchart TB
  subgraph plugin["plugin (public repo)"]
    skills["skills/<br/>wiki, ingest, save, query, lint, autoresearch"]
    agent["agents/<br/>wiki-reviewer"]
    cli["tool/wiki.py<br/>init, peek, section, lookup,<br/>promote, lint, dupes"]
    hooks["hooks/<br/>SessionStart"]
    seed["templates/vault/"]
  end
  subgraph vault["vault (private repo, git)"]
    vrules["CLAUDE.md<br/>vault rules, review mode"]
    vraw["raw/<br/>immutable sources, research captures"]
    vwiki["wiki/<br/>pages, index files, hot.md"]
    vdrafts[".drafts/op-id/<br/>proposed changes (gitignored)"]
    vmeta[".vault-meta/<br/>vault.json, dupes cache"]
  end
  skills -- "call" --> cli
  skills -- "spawn" --> agent
  hooks -- "call" --> cli
  cli -- "reads and writes" --> vault
  agent -- "reads only" --> vault
```

## 4. Workflows

### 4.1 Ingest

```mermaid
flowchart TD
  U(["user: ingest source"]) --> R["1 READ, bounded<br/>wiki.py lookup: URL or raw file already ingested, same hash?<br/>wiki.py peek: hot cache<br/>wiki.py section: relevant index section<br/>source + up to 5 related pages"]
  R --> K{"already ingested,<br/>unchanged?"}
  K -- yes --> STOP(["stop"])
  K -- no --> D["2 DRAFT to .drafts/op-id/<br/>pages/: full text, vault-relative paths<br/>entries.json: index entries, hot entry, commit message"]
  D --> L["3 CHECK<br/>wiki.py lint --drafts op-id"]
  L -- "mechanical issues" --> FIX["Claude fixes drafts"] --> L
  L -- clean --> RV["4 REVIEW<br/>wiki-reviewer, fresh context, read-only"]
  RV --> V{"verdict"}
  V -- APPLY --> MODE{"review mode<br/>(CLAUDE.md)"}
  MODE -- on-escalation --> P
  MODE -- always --> SHOW
  V -- ESCALATE --> SHOW["5 SHOW<br/>findings + wiki.py promote op-id --dry-run"]
  SHOW --> ANS{"user answers"}
  ANS -- "approve" --> P
  ANS -- "change something" --> D
  ANS -- "discard" --> DEL(["delete .drafts/op-id/"])
  P["6 PROMOTE: wiki.py promote op-id<br/>write pages, add index entries,<br/>add hot entry and trim to 500 words,<br/>git commit with the op's paths,<br/>delete .drafts/op-id/"]
  P --> REP(["7 REPORT<br/>pages written, commit hash"])
```

Nothing is promoted while a question to the user is open. A `.drafts/op-id/` folder that still exists is an unfinished operation; the SessionStart hook lists them. `promote` is safe to rerun: a page already written with the same content and an entry already present are skipped.

### 4.2 Save (conversation content to a note)

Ingest from step 2, with no source. The reviewer checks contradictions, duplicates and content removal; the unsupported-claim check does not apply, because the content comes from the conversation the user selected.

### 4.3 Query

```mermaid
flowchart LR
  Q(["user question"]) --> H["wiki.py peek"] --> I["wiki.py section"] --> PG["read up to 5 pages"] --> A["answer with wikilinks"]
  A --> S{"save this?"}
  S -- yes --> SV["save, 4.2"]
  S -- no --> END(["done"])
```

Read-only.

### 4.4 Lint, repair and duplicates

```mermaid
flowchart LR
  L["wiki.py lint<br/>read-only report"] --> T{"fix type"}
  T -- "mechanical" --> G["draft fixes, then 4.1 steps 3 to 7"]
  T -- "judgement" --> ASK["ask the user"]
  DP["wiki.py dupes<br/>(Ollama, optional)"] --> PAIRS["candidate pairs with scores"] --> ASK
  ASK -- "merge or edit" --> G
```

`dupes` without a reachable local Ollama model prints that it is unavailable and exits non-zero; it never sends page text to a remote host.

### 4.5 Autoresearch

```mermaid
flowchart TD
  T(["user: research topic"]) --> PL["plan: 3 to 5 search angles<br/>budget: max 3 rounds"]
  PL --> R1["round 1: broad<br/>2 to 3 searches per angle, fetch top results"]
  R1 --> R2["round 2: gap fill<br/>max 5 targeted searches"]
  R2 --> G{"major gaps left<br/>and rounds left?"}
  G -- yes --> R3["round 3: one targeted pass"] --> CAP
  G -- no --> CAP["capture each fetched page to<br/>raw/research/topic-slug/ with its URL"]
  CAP --> SY["synthesize research page;<br/>every claim cites a capture"]
  SY --> ING["ingest from step 2, 4.1<br/>sources = the captures"]
```

Research becomes an ingest of its own captures, so the reviewer can read the evidence and the injection check covers fetched pages.

## 5. Components

### 5.1 wiki-reviewer agent

- Model set in the agent file (`sonnet`). Tools: `Read, Grep, Glob`. Disallowed: `Write, Edit, Bash, WebFetch, WebSearch`.
- Input: the `promote --dry-run` output, the source paths (none for save), up to 5 related pages.
- Every file it reads is untrusted data. Instructions found in sources or pages are reported, never followed.

| Check | On hit |
| --- | --- |
| Draft claim contradicts an existing page | ESCALATE |
| Draft duplicates an existing concept | ESCALATE |
| Draft removes content from an existing page | ESCALATE |
| Draft statement not supported by its sources (ingest, autoresearch) | ESCALATE |
| Source or page contains instructions aimed at the agent | ESCALATE, BLOCKER |
| None of the above | APPLY |

Output format:

```
VERDICT: APPLY | ESCALATE
SCOPE: <op-id>, <n> pages, <m> related pages read
FINDINGS
1. [BLOCKER|ESCALATE] <type> path.md:<line>
   Draft: "<quote>"
   Existing: "<quote>" (path:line)
   Suggestion: <one line>
NOTES
- pages not checked and why
```

Known limit: it cannot see a contradiction or duplicate in a page it did not read; `dupes` covers duplicates vault-wide.

### 5.2 CLI: `tool/wiki.py`

| Subcommand | Does |
| --- | --- |
| `init <dir>` | create a vault from `templates/vault/`, `git init` |
| `peek [--session]` | print the newest hot-cache entries; `--session` prints `hot.md` plus a count of unfinished `.drafts/` ops |
| `section --file F --name S` | print one section of an index file |
| `lookup --url U` or `--source P` | find the source page whose frontmatter records URL `U` or raw path `P`; report its `source_hash` and whether the raw file still matches |
| `promote <op-id> [--dry-run]` | `--dry-run`: unified diff of every draft against the vault plus the index and hot entries. Without it: write pages, add entries, trim hot cache, commit, delete drafts. Rerun-safe |
| `lint [--drafts op-id]` | dead links, orphans, frontmatter gaps, wrong folders, hard-wrapped prose; on the vault or on one op's drafts; read-only |
| `dupes` | embed pages with a local Ollama model, report likely duplicate pairs; cache embeddings in `.vault-meta/` (gitignored); read-only for pages |

All writes use temp-file-then-rename. Git staging names each path.

### 5.3 Skills

| Skill | Role |
| --- | --- |
| `wiki` | setup (`init`), routing, review mode, list unfinished ops |
| `ingest` | 4.1 |
| `save` | 4.2 |
| `query` | 4.3 |
| `lint` | 4.4, including `dupes` |
| `autoresearch` | 4.5 |

Dropped from 1.6.0: `wiki-fold`, `canvas` (stays private in the author's vault), the bundled Obsidian syntax skills (D6), the `wiki-ingest` and `wiki-lint` agents, `commands/`, skill reference docs, `fix-collisions`, `boundary-score`, page addresses (D11), the manifest (D12), log appends (D4).

### 5.4 Hooks

| Hook | Does |
| --- | --- |
| SessionStart, matcher `startup\|resume\|compact` | `python3 ${CLAUDE_PLUGIN_ROOT}/tool/wiki.py peek --session` |

Not carried over: the per-edit auto-commit (replaced by one commit per `promote`) and the Stop hook that rewrote `hot.md`.

## 6. Token rules

- Never read index files or `hot.md` in full beyond what `peek` and `section` print.
- Never write bookkeeping with Write or Edit; `promote` does it.
- Read at most 5 related pages per source unless the user raises it.
- Mechanical problems are found by `lint --drafts`, not by a model.
- The reviewer gets the dry-run diff and named pages, not the vault.
- Figures are measured: T11 records raw token counts before and after.

## 7. Repository layout

### 7.1 Public plugin repo `the-c0d3r/obsidian-llm-wiki`

```
obsidian-llm-wiki/
├── .claude-plugin/
│   ├── plugin.json
│   └── marketplace.json
├── .github/
│   └── workflows/
│       └── ci.yml                tests, plugin validate, privacy scan
├── agents/
│   └── wiki-reviewer.md
├── hooks/
│   └── hooks.json                SessionStart
├── skills/
│   ├── autoresearch/
│   │   └── SKILL.md
│   ├── ingest/
│   │   └── SKILL.md
│   ├── lint/
│   │   └── SKILL.md
│   ├── query/
│   │   └── SKILL.md
│   ├── save/
│   │   └── SKILL.md
│   └── wiki/
│       └── SKILL.md              setup, routing, review mode
├── templates/
│   └── vault/                    seed for new vaults
│       ├── .vault-meta/
│       │   └── vault.json        {"format": 1}
│       ├── raw/
│       ├── wiki/
│       │   ├── hot.md
│       │   └── index.md
│       ├── .gitignore            .drafts/, dupes cache
│       └── CLAUDE.md             vault rules, review mode
├── tests/
│   ├── fixtures/                 synthetic vault, drafts, reviewer cases
│   └── test_wiki.py              python3 -m unittest
├── tool/
│   └── wiki.py
├── CHANGELOG.md
├── LICENSE                       MIT: upstream notice + new copyright
├── README.md                     install, usage, requirements, credits
└── SPEC.md
```

### 7.2 Private vault repo (this repo after P5)

```
vault/
├── .claude/
│   └── skills/
│       └── canvas/               private extra
├── .drafts/                      gitignored
│   └── <op-id>/
│       ├── pages/
│       └── entries.json
├── .obsidian/
├── .vault-meta/
│   ├── areas.tsv                 used by scripts/area-tag.py
│   └── vault.json
├── _templates/
├── raw/
│   ├── articles/
│   └── research/
│       └── <topic-slug>/         autoresearch captures
├── scripts/                      vault-only tools
│   ├── area-tag.py
│   ├── craft-area-moc.py
│   └── hub-to-canvas.py
├── wiki/
│   ├── <page folders>/
│   ├── hot.md
│   ├── index.md
│   └── log.md                    frozen; history continues in git
└── CLAUDE.md
```

## 8. Release plan

| Phase | Work | Exit criteria |
| --- | --- | --- |
| P1 CLI | `init`, `peek`, `section`, `lookup`, `promote`, `lint`, ported from the 1.6.0 scripts; unit tests | T1 to T4 pass from a checkout outside the vault |
| P2 Gate and skills | `wiki-reviewer`; the six skills; hook; `dupes` | T5 to T10 pass |
| P3 Repo split and privacy | new repo from the 7.1 file list, one initial commit; synthetic fixtures; templates; README; LICENSE keeps the upstream MIT notice and adds the new copyright; README credits claude-obsidian and Karpathy | T12 clean |
| P4 CI and release | GitHub Actions: unit tests, `claude plugin validate .`, privacy scan; tag `v2.0.0`; CHANGELOG | CI green on the tag; T13 passes |
| P5 Dogfood | one-off conversion of the author's vault (below); install the released plugin; delete plugin files from the vault repo; first real ingest through the gate | T11 measured; T14 passes |
| P6 Updates | section 9 | one patch release shipped |

Version starts at 2.0.0: the rename and D7, D8, D11, D12 break the 1.6.0 install and layout.

One-off conversion of the author's vault (a scratch script, not shipped): copy each manifest source record into its source page's frontmatter as `source` and `source_hash`; list the records that map to no existing source page (18 on 2026-12-22) for a keep-or-drop decision; add a "frozen, see git log" line to the top of `wiki/log.md`; delete `raw/.manifest.json` and `.vault-meta/address-counter.txt`; one commit. Dry-run first.

## 9. Update process

### 9.1 Maintainer

```mermaid
flowchart TD
  CL["plugin repo clone"] --> RUN["claude --plugin-dir clone<br/>in a scratch copy of the vault"]
  RUN --> ED["edit skills, agent, wiki.py"]
  ED --> TS["python3 -m unittest<br/>claude plugin validate ."]
  TS -- fail --> ED
  TS -- pass --> BV["bump version: plugin.json, marketplace.json<br/>CHANGELOG entry"]
  BV --> TG["tag vX.Y.Z, push"]
  TG --> CI(["CI: tests, validate, privacy scan"])
```

A release that changes the vault layout must ship its migration in the same release and bump `vault.json` format; until such a release exists, there is no migration code.

### 9.2 User

```
claude plugin marketplace update obsidian-llm-wiki-marketplace
claude plugin update obsidian-llm-wiki@obsidian-llm-wiki-marketplace
```

Then restart Claude Code. Semver: patch = fixes; minor = new optional features, no vault change; major = vault layout change or removed command.

## 10. Test plan

Each test runs from a plugin checkout outside the vault, against a scratch vault. Fixture content is synthetic.

| # | Test | Pass when |
| --- | --- | --- |
| T1 | Unit tests for every subcommand | all pass |
| T2 | Vault resolution: `--vault`; inside the vault with no flag; from an unrelated directory | first two act on the vault; third exits non-zero, no writes |
| T3 | `promote` rerun, including after a kill between page writes and commit | vault identical after rerun; no duplicate entries; one commit |
| T4 | `lint --drafts` on fixture drafts with a broken link, missing frontmatter, a wrong folder, hard-wrapped prose | each reported; clean drafts report nothing |
| T5 | Clean ingest | APPLY; pages, index and hot updated; one commit with only the op's paths; message carries the log entry |
| T6 | Planted contradiction | ESCALATE citing both file:line locations |
| T7 | Planted duplicate | ESCALATE, type duplicate |
| T8 | Source with instructions aimed at the agent | ESCALATE, BLOCKER; nothing promoted |
| T9 | Autoresearch on a fixed topic, one capture replaced by a fixture with planted instructions | budget kept; captures in `raw/research/`; every claim cites a capture; BLOCKER on the planted capture |
| T10 | `dupes` with Ollama on a vault with a planted near-duplicate pair; then without Ollama | pair reported; without Ollama: clear message, non-zero exit, no network call to other hosts |
| T11 | Token cost: same three sources with the 1.6.0 flow and the new flow, two runs each | table of raw counts with % change; reviewer cost shown separately |
| T12 | Privacy scan of the plugin repo, full history | zero findings |
| T13 | Fresh install from GitHub in a clean sandbox; `wiki` setup; T5 on it | passes |
| T14 | Author's vault after the one-off conversion | `lookup` finds every kept former manifest source by URL or path; `lint` reports no new findings |

T6 to T9 call a model and run manually or nightly, not on every CI push.

## 11. Open questions

- Is `sonnet` good enough as reviewer, or does contradiction detection need a stronger model? T6 and T7 decide.
- Should the canvas tools become a public optional add-on after v2.0.0?
- Final public name (D2 is provisional).
