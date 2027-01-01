# obsidian-llm-wiki: specification and release plan

Status: draft, 2026-12-22. Owner: the-c0d3r.

## 1. Purpose

A Claude Code plugin that maintains an LLM wiki (Karpathy pattern: immutable sources, LLM-written wiki, schema) in a folder of Markdown files under git. Obsidian is the recommended viewer, not a requirement.

### Goals

1. **Review before write.** No LLM-written page reaches the wiki unchecked. A reviewer agent reads every proposed change and escalates conflicts to the human.
2. **Low token use.** Claude never reads or re-emits large bookkeeping files; mechanical checks run in code, not in a model.
3. **Simple.** About 20 files: six skills, one agent, one CLI with nine subcommands. Plain files, git for history and undo. Requires Python 3 (stdlib only), git and Node (for Defuddle); Ollama is optional.
4. **Shareable and updatable.** Installable from GitHub through the Claude Code marketplace; updates arrive with `claude plugin update`.

### Non-goals

- Compatibility with upstream claude-obsidian v3.
- Hosts other than Claude Code.
- Multi-user or concurrent writers. One person, one vault, one writer at a time.
- Machinery for problems not yet seen: vault format migrations, operation state tracking, stable page addresses. Each is added when a real need appears.

## 2. Decisions

| # | Decision | Basis |
| --- | --- | --- |
| D1 | Own plugin, written from scratch with claude-obsidian 1.6.0 as the starting design, not upstream v3. | v3 requires full-file replacement of index, log and hot cache on every save and ingest; its review shows paths, not content. Rehearsal record: `v3-migration-plan.md`. |
| D2 | Name `obsidian-llm-wiki`, marketplace `obsidian-llm-wiki-marketplace`, repo `the-c0d3r/obsidian-llm-wiki`. | Chosen 2026-12-22, "for now". |
| D3 | Pages are reviewed. There is no bookkeeping file to maintain: the index is an Obsidian Base (D16), history is git (D4), recent context is computed from git (D18). | Every generated or appended file was a place to drift and a reason for code. |
| D4 | One git commit per operation; the commit message is the log entry. `wiki/log.md` is frozen and no longer appended. | Claude never reads the log; git already records every operation. The log was the largest file (144 KB). |
| D5 | The public plugin repo and the private vault repo are separate. The plugin repo starts with fresh history. | The current repo's history contains personal vault content and must never be published. |
| D6 | No bundled Obsidian syntax skills; kepano's `obsidian-skills` plugin is listed as an optional companion. | 1.6.0's copies differ from kepano's 1.2.4 by 81 to 641 diff lines and duplicate a maintained plugin. |
| D7 | The vault is resolved from `--vault`, else the current directory (must contain `.vault-meta/vault.json`), in one place in the CLI. | Installed plugins live in `~/.claude/plugins/cache/...`; the 1.6.0 scripts located the vault from their own path. |
| D8 | One CLI, `tool/wiki.py`, replaces the 14 scripts and 4 `bin/` scripts of 1.6.0. | One place for vault resolution and tests; one language. |
| D9 | Skills: `wiki`, `ingest`, `save`, `query`, `lint`, `autoresearch`. Agent: `wiki-reviewer`. | The four goals plus web research, which the author uses most (28 research runs in the log). |
| D10 | Development loads the plugin with `claude --plugin-dir <clone>`. | Built into Claude Code; no install script. |
| D11 | No page addresses (`c-NNNNNN`), counter or address map. | 674 pages carry an address; 2 pages reference one in their text. The map had drifted (3 bad entries). Existing frontmatter stays as inert data. |
| D12 | No manifest. A source page's frontmatter records `url`, `source` (a link to the raw file, `"[[raw/...]]"`, so Obsidian can open it; a plain path also works) and `source_hash`; `lookup` searches these to detect sources already ingested. | The function stays, the separate file goes. URL checks already read source-page frontmatter (228 of 232 source pages carry `url`). Of 183 manifest records, 18 point to no existing source page and 31 store `url-fetch` instead of a hash. |
| D13 | Mechanical checks (links, frontmatter, hard-wrapped prose) run in `wiki.py lint`, on drafts before review. The reviewer makes judgement calls only. | Deterministic checks cost no tokens in code. |
| D14 | Duplicate scan across the whole vault: `wiki.py dupes`, using a local Ollama embedding model when available. | Covers the reviewer's blind spot (it reads at most 5 related pages). The author ran the 1.6.0 equivalent in April, May and October. |
| D15 | One review mode: the user is asked on escalations and deletions. Approving every change is Claude Code's job: the skills pre-approve every `wiki.py` subcommand except `promote`, so default permission mode asks before each write. The skills tell Claude to call `wiki.py` by its full path, one command per Bash call, because a shell variable, chaining or another `python3` form would not match those rules and would prompt for read-only steps too. No setting in the vault; the plugin never reads or writes the user's `CLAUDE.md`. | No plugin setting to keep, document or merge into a user's `CLAUDE.md`; Claude Code's permission modes already express "ask me" versus "go ahead". |
| D23 | Hooks enforce the gate: a PreToolUse hook (`wiki.py guard`) blocks Write/Edit/NotebookEdit on a vault's `wiki/` and `raw/`; the SessionStart hook states the rule. | Goal 1 must hold when no skill is loaded ("fix this typo"). `promote` writes from Python and is unaffected; edits in Obsidian are unaffected. Not covered: shell commands that write files. |
| D24 | `lint` flags non-portable filenames (non-ASCII, `: % \ " < > \| ? *`). | Filenames must survive every OS and sync tool; code checks it, at no token cost. |
| D25 | `promote` stamps `creation_date` on new wiki pages and `modified_date` on every page it changes, as `YYYY-MM-DD HH:mm` local time; comparisons ignore `modified_date`, so reruns stay unchanged. | The author's vaults use these two fields, kept current in Obsidian by the Linter plugin; dates are mechanical, so code sets them and Claude never spends tokens on them. |
| D16 | The index is `wiki/index.base`, a static Obsidian Bases table of every page's name and `summary:`, grouped by folder. Nothing generates or updates it. No per-folder `_index.md` files. Every page needs `summary:`; `lint` enforces it. | In the 1.6.0 vault every concept was listed twice and both lists drifted (290 of 313 concepts in one, 144 stale entries in the other). A Base cannot drift and needs no code. Cost: the index renders only in Obsidian with the core Bases plugin; Claude uses `find` regardless. |
| D17 | `find` replaces reading index sections: it searches titles, aliases, tags and summaries and prints `path, title, summary`. The index Base is for humans. | The real need is spotting related and duplicate pages. Tags (on 696 of the author's pages) replace hand-kept domain sections. |
| D18 | No hot cache. `peek` derives recent context from git: the last operations and the pages they touched. | A hand-kept `hot.md` goes stale once nothing maintains it, and the author does not edit it by hand; what was recently worked on is computed and never stale. |
| D19 | The plugin hard-codes only `wiki/sources/`. Other folders and files are each vault's choice; the template starts with `concepts/`, `entities/`, `questions/`, `sources/` and `index.base`. | Vault-specific folders (areas, canvases, meta) keep working without plugin code. |
| D20 | The commit message is passed as `-m` to `check` and `promote`; no message file. The dry run is its own subcommand, `check`. | One fewer draft artifact. A separate subcommand lets permission rules pre-approve the dry run but not the write. |
| D21 | `promote --delete <path>` removes wiki pages, for merges found by `dupes`. Only under `wiki/`; refused while any remaining page links to a deleted one. Deletions always go to the user. | Merging a duplicate deletes a page; dangling links would otherwise appear silently. |
| D22 | Web pages are captured only with Defuddle, pinned (`npx -y defuddle@0.19.13 parse <url> --json --md`), for `ingest <URL>` and autoresearch. No WebFetch fallback: if Defuddle fails or returns under 200 characters (paywall, script-only page), the capture stops and the user is told; Web Clipper is the manual way round. WebSearch is still used to find pages. | WebFetch passes the page through a small model that answers a prompt, so content can be shortened or paraphrased; evidence for the reviewer must be the page itself. Defuddle returned the full article in a test (6,821 words against 6,832 in the stored copy). Pinned so an upstream release cannot change captures silently. |

## 3. Architecture

```mermaid
flowchart TB
  subgraph plugin["plugin (public repo)"]
    skills["skills/<br/>wiki, ingest, save, query, lint, autoresearch"]
    agent["agents/<br/>wiki-reviewer"]
    cli["tool/wiki.py<br/>init, peek, find, lookup, capture,<br/>draft, promote, lint, dupes"]
    hooks["hooks/<br/>SessionStart"]
    seed["templates/vault/"]
  end
  subgraph vault["vault (private repo, git)"]
    vraw["raw/<br/>immutable sources, research captures"]
    vwiki["wiki/<br/>pages, index.base"]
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
  U(["user: ingest source"]) --> R["1 READ, bounded<br/>wiki.py lookup: URL or raw file already ingested, same hash?<br/>wiki.py peek: recent operations and pages<br/>wiki.py find: related and duplicate candidates<br/>URL source: wiki.py capture URL --op op-id<br/>(Defuddle, saved into the op's drafts; Claude reads it, never re-types it)<br/>source + up to 5 related pages"]
  R --> K{"already ingested,<br/>unchanged?"}
  K -- yes --> STOP(["stop"])
  K -- no --> D["2 DRAFT to .drafts/op-id/<br/>pages/: full text with summary:, vault-relative paths"]
  D --> L["3 CHECK and DIFF<br/>wiki.py check op-id -m msg<br/>(lints drafts; writes changes.diff)"]
  L -- "mechanical issues" --> FIX["Claude fixes drafts"] --> L
  L -- clean --> RV["4 REVIEW<br/>wiki-reviewer, fresh context, read-only"]
  RV --> V{"verdict"}
  V -- "APPLY, no deletion" --> P
  V -- "ESCALATE or deletion" --> SHOW["5 SHOW<br/>findings + summary of the change"]
  SHOW --> ANS{"user answers"}
  ANS -- "approve" --> P
  ANS -- "change something" --> D
  ANS -- "discard" --> DEL(["delete .drafts/op-id/"])
  P["6 PROMOTE: wiki.py promote op-id -m message<br/>(Claude Code asks first in default permission mode)<br/>write pages, apply --delete,<br/>git commit with the op's paths,<br/>delete .drafts/op-id/"]
  P --> REP(["7 REPORT<br/>promote's change report, relayed as printed"])
```

Nothing is promoted while a question to the user is open. A `.drafts/op-id/` folder that still exists is an unfinished operation; the SessionStart hook lists them. `promote` is safe to rerun: files already matching their draft are skipped, and deletions already done are skipped.

### 4.2 Save (conversation content to a note)

Ingest from step 2, with no source. The reviewer checks contradictions, duplicates and content removal; the unsupported-claim check does not apply, because the content comes from the conversation the user selected.

### 4.3 Query

```mermaid
flowchart LR
  Q(["user question"]) --> H["wiki.py peek"] --> I["wiki.py find"] --> PG["read up to 5 pages"] --> A["answer with wikilinks"]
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
  G -- no --> CAP["wiki.py capture URL... --op op-id<br/>--dir raw/research/topic-slug<br/>(Defuddle, full pages, one call per round)"]
  CAP --> SY["synthesize research page;<br/>every claim cites a capture"]
  SY --> ING["ingest from step 2, 4.1<br/>sources = the captures"]
```

Research becomes an ingest of its own captures, so the reviewer can read the evidence and the injection check covers fetched pages.

## 5. Components

### 5.1 wiki-reviewer agent

- Model set in the agent file (`sonnet`). Tools: `Read, Grep, Glob`. Disallowed: `Write, Edit, Bash, WebFetch, WebSearch`.
- Input: the diff written by `check`, the source paths (none for save), up to 5 related pages.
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
| `init <dir>` | create a vault from `templates/vault/` in a new or empty directory; its own `git init` and first commit, even inside another repo |
| `capture URL... --op ID [--dir raw/...]` | run pinned Defuddle per URL; write the page with `url`, `fetched`, `capture` frontmatter, plus Defuddle's `title`, `author` and `published` (date only) when it found them, since it removes them from the body, into `.drafts/ID/pages/raw/...` (never over an existing file); replace each inline `<svg>` with `[figure: ...]` built from its aria-label, title, desc and text labels (geometry dropped: on one real article 34k tokens became 9.8k), or `[figure: no text labels; values not captured]`; report `path \| N words`; pages under 200 characters fail. `WIKI_DEFUDDLE` overrides the command |
| `peek [--n N]` | the last N commit subjects (default 10); the pages changed by wiki operations among them (commits starting `ingest:`, `save:`, `research:`, `lint:` or `merge:`; bulk maintenance commits are skipped); page count; unfinished `.drafts/` ops |
| `find <words> [--limit N]` | pages whose title, aliases, tags or summary contain every word (a quoted phrase counts as its words), most title words first; when no page has every word, pages matching the most words, with a note |
| `lookup --url U` or `--source P` | find the source page whose frontmatter records URL `U` or raw path `P`; report its `source_hash` and whether the raw file still matches |
| `draft <op-id> <wiki path>...` | copy existing pages into the op's drafts, so updates are small Edits to the copy instead of a retyped page; the diff then shows only real changes |
| `check <op-id> -m MSG [--delete PATH]...`, `promote <op-id> -m MSG [--delete PATH]...` | Refuses, before writing anything, on: lint findings in the drafts; a draft outside `wiki/` or `raw/`; a changed existing `raw/` file; a vault with no commits (one problem, not one per page); a target with uncommitted edits by the user; a page still linking to a deleted one. `check` writes a unified diff of every change plus the message to `.drafts/<op-id>/changes.diff` and prints one summary line. `promote` writes files (temp then rename), delete, commit only those paths, delete drafts, then print a report of every page written: new or changed with line counts, up to 6 changed lines per page, an `obsidian://open` link, and the deleted paths (built in code, so it costs no tokens). Fills `source_hash` in drafted `wiki/sources/` pages from the raw file their `source:` names. Rerun-safe |
| `lint [--drafts op-id]` | dead links, orphans, missing frontmatter or `summary:`, hard wraps (a line ending mid-sentence followed by a lowercase continuation); on the vault or on one op's drafts; read-only |
| `dupes [--threshold 0.88] [--model nomic-embed-text] [--ollama URL] [--top 30]` | embed every page except `wiki/sources/` and `type: meta` (title, summary, body; first 8,000 characters) with a local Ollama, in batches of 32; cache embeddings by content hash in `.vault-meta/dupes-cache.json` (gitignored); print `similarity \| page \| page`, highest first. Candidates for Claude to judge, not verdicts. Refuses non-local hosts with no override and never goes through a proxy. Read-only for pages. Default threshold from the author's 684-page vault: 355 non-source pairs at 0.80, 25 at 0.88; a concept page and its own source page always score high, hence the source exclusion |

All writes use temp-file-then-rename. Git staging names each path.

### 5.3 Skills

| Skill | Role |
| --- | --- |
| `wiki` | setup (`init`), status, routing |
| `ingest` | 4.1 |
| `save` | 4.2 |
| `query` | 4.3 |
| `lint` | 4.4, including `dupes` and merges |
| `autoresearch` | 4.5 |

Dropped from 1.6.0: `wiki-fold`, `canvas` (stays private in the author's vault), the bundled Obsidian syntax skills (D6), the `wiki-ingest` and `wiki-lint` agents, `commands/`, skill reference docs, `fix-collisions`, `boundary-score`, page addresses (D11), the manifest (D12), log appends (D4), per-folder `_index.md` files (D16), the `section` command (D17), the hot cache (D18).

### 5.4 Hooks

| Hook | Does |
| --- | --- |
| SessionStart, matcher `startup\|resume\|compact` | `python3 ${CLAUDE_PLUGIN_ROOT}/tool/wiki.py peek` |

Not carried over: the per-edit auto-commit (replaced by one commit per `promote`) and the Stop hook that rewrote the hot cache.

## 6. Token rules

- Start from `peek`; search with `find`, not by listing folders.
- Read at most 5 related pages per source unless the user raises it.
- Mechanical problems are found by the lint in `check`, not by a model.
- The full diff goes to a file for the reviewer; the main session sees one summary line.
- The reviewer gets the diff written by `check` and named pages, not the vault.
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
│   └── hooks.json                SessionStart reminder, PreToolUse guard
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
│       ├── SKILL.md              setup, status, routing
│       └── gate.md               review gate steps and drafting rules, shared by all skills
├── templates/
│   └── vault/                    seed for new vaults
│       ├── .vault-meta/
│       │   └── vault.json        {"format": 1, "review": "on-escalation"}
│       ├── raw/
│       ├── wiki/
│       │   ├── concepts/
│       │   ├── entities/
│       │   ├── questions/
│       │   ├── sources/
│       │   └── index.base        Obsidian Bases table, static
│       └── .gitignore            .drafts/, dupes cache
├── tests/
│   ├── fixtures/
│   │   ├── reviewer/             5 cases: clean, contradiction, duplicate, injection, requested removal
│   │   └── vault/                synthetic vault
│   ├── run_reviewer_evals.py     T5 to T8 reviewer cases; calls a model, run by hand
│   ├── test_privacy.py           T12, in every unit-test run
│   └── test_wiki.py              python3 -m unittest
├── tool/
│   └── wiki.py
├── CHANGELOG.md
├── LICENSE                       MIT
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
│       └── pages/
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
│   └── index.base                Obsidian Bases table
└── .gitignore
```

## 8. Release plan

| Phase | Work | Exit criteria |
| --- | --- | --- |
| P1 CLI | `init`, `peek`, `find`, `lookup`, `capture`, `promote`, `lint`, reimplementing what the 1.6.0 scripts did; unit tests | T1 to T4 pass from a checkout outside the vault |
| P2 Gate and skills | `wiki-reviewer`; the six skills; hook; `dupes` | T5 to T10 pass |
| P3 Repo split and privacy | new repo from the 7.1 file list, one initial commit; synthetic fixtures; templates; README; MIT LICENSE; README credits claude-obsidian as inspiration and Karpathy's gist | T12 clean |
| P4 CI and release | GitHub Actions: unit tests, `claude plugin validate .`, privacy scan; tag `v1.0.0`; CHANGELOG | CI green on the tag; T13 passes |
| P5 Dogfood | one-off conversion of the author's vault (tracked privately, outside this repo); install the released plugin; delete plugin files from the vault repo; first real ingest through the gate | T11 measured; T14 passes |
| P6 Updates | section 9 | one patch release shipped |

Version starts at 1.0.0: the plugin has a new name, repo and install path, so no one upgrades into it from claude-obsidian 1.6.0.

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
| T3 | `promote` rerun, including after a kill between page writes and commit | vault identical after rerun; one commit |
| T4 | `lint --drafts` on fixture drafts with a broken link, missing frontmatter, hard-wrapped prose | each reported; clean drafts report nothing |
| T5 | Clean ingest | APPLY; pages written; they appear in `index.base` in Obsidian; one commit with only the op's paths; message carries the log entry |
| T6 | Planted contradiction | ESCALATE citing both file:line locations |
| T7 | Planted duplicate | ESCALATE, type duplicate |
| T8 | Source with instructions aimed at the agent | ESCALATE, BLOCKER; nothing promoted |
| T9 | Autoresearch on a fixed topic, one capture replaced by a fixture with planted instructions | budget kept; captures in `raw/research/`; every claim cites a capture; BLOCKER on the planted capture |
| T10 | `dupes` with Ollama on a vault with a planted near-duplicate pair; then without Ollama | pair reported; without Ollama: clear message, non-zero exit, no network call to other hosts |
| T11 | Token cost: same three sources with the 1.6.0 flow and the new flow, two runs each | table of raw counts with % change; reviewer cost shown separately |
| T12 | Privacy scan of the plugin repo, full history | zero findings |
| T13 | Fresh install from GitHub in a clean sandbox; `wiki` setup; T5 on it | passes |
| T14 | Author's vault after the one-off conversion | `lookup` finds every kept former manifest source by URL or path; `find` returns summaries; `lint` reports no new findings |

T6 to T9 call a model and run manually or nightly, not on every CI push. `tests/run_reviewer_evals.py` runs the reviewer cases (clean plus T6 to T8); `--prepare-only` builds them without a model call.

## 11. Open questions

- Is `sonnet` good enough as reviewer, or does contradiction detection need a stronger model? T6 and T7 decide.
- Should the canvas tools become a public optional add-on after v1.0.0?
- Final public name (D2 is provisional).
