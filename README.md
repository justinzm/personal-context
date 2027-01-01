# Personal Context

**English** · [简体中文](translations/README.zh-CN.md) · [日本語](translations/README.ja.md) · [한국어](translations/README.ko.md) · [Deutsch](translations/README.de.md) · [Español](translations/README.es.md) · [Français](translations/README.fr.md) · [Português](translations/README.pt-BR.md) · [Русский](translations/README.ru.md)

[![CI](https://github.com/justinzm/personal-context/actions/workflows/ci.yml/badge.svg)](https://github.com/justinzm/personal-context/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/personal-context)](https://pypi.org/project/personal-context/)
[![skills.sh](https://img.shields.io/badge/skills.sh-3%20skills-111827)](https://skills.sh/justinzm/personal-context)
[![Release](https://img.shields.io/github/v/release/justinzm/personal-context)](https://github.com/justinzm/personal-context/releases)
![Python 3.11+ | Zero Deps](https://img.shields.io/badge/python-3.11%2B%20%7C%20zero%20deps-blue)
![macOS & Windows](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-informational)
[![MIT License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Local Markdown memory for Claude Code, Codex, Cursor, Antigravity, and Orca.** Personal Context turns chats you approve into notes you can inspect, trace back to the original conversation, and bring into any new session across macOS and native Windows.

![Approved chats become local Markdown notes that can be recalled in a new conversation](assets/personal-context-hero.webp)

![Animated split-screen showcase: pc demo, cited recall across Claude Code, Codex, Cursor & Antigravity, and privacy-safe weekly review cards](assets/demo-preview.gif)

## Why Personal Context?

| Dimension | Native Rules & Auto Memory<br>(`CLAUDE.md` / `.cursor/rules`) | Vector DB / Daemon MCPs<br>(e.g. `claude-mem` / OpenMemory) | Local Markdown MCPs<br>(e.g. `basic-memory` / Obsidian MCP) | **Personal Context (`v0.4.1`)** |
| --- | --- | --- | --- | --- |
| **Cross-agent sharing & dedup** | Locked to a single tool | Mostly single-agent hooks; duplicate turns | Separate MCP server config per client | **Shared across Claude Code, Codex, Cursor, Antigravity & Orca with message-level dedup** |
| **Daemon & context tax** | **`0` daemons**, but large files burn tokens every turn | Docker / Node / embedding daemons + MCP tool-schema token tax | Venv + persistent MCP server + tool-schema tokens every turn | **`0` daemons · `0` third-party deps (Python 3.11+ stdlib only); `0` token cost on local edits** |
| **Capture model** | Manual edits or single-tool auto-append | Always-on hook compression | Only saves what the AI explicitly calls mid-chat | **Read-only (`?mode=ro`) retro-extraction across 5 agent stores + instant in-chat capture** |
| **Hallucination & attribution control** | No speaker checks or citations | Black-box LLM summaries can store AI pitches as user choices | Relies on prompt compliance; no hard evidence-key check | **Python-enforced speaker keys isolating `user_statement`, `adopted`, `background` & `hypothesis` with verbatim quotes** |
| **Knowledge rot & self-reflection** | Stale rules pile up until manually pruned | Old & new vector chunks mix; hard to debug retrieval | Static notes grow indefinitely without expiry or counterexamples | **Corrections move to `--historical`, `until` auto-expires temporary prefs + weekly counterexample reviews & `pc share-review` cards** |
| **Privacy sandbox & undo** | No project-level collection boundary | Often records all terminal sessions by default | Folder-wide read/write access | **Metadata-first scope approval, pre-extraction secret redaction & monotonic hard delete (scrubs backups too)** |

> **When to use what (complementary, not mutually exclusive):** Keep team-wide repository coding rules in project `CLAUDE.md` / `AGENTS.md` / `.cursor/rules`, and use a vector RAG engine if you need semantic search over 50,000 external PDFs. Use **Personal Context** when you want your **personal engineering decisions, rejected alternatives, and lessons learned** shared cleanly across all five coding assistants — 100% human-readable in Obsidian, source-cited, and daemon-free.

## What it does

- **Recall decisions across tools.** Find earlier choices made in Claude Code, Codex, Cursor, Antigravity, or Orca and trace them back to the exact conversation.
- **Keep notes current without duplicates.** Save durable decisions and corrections, automatically deduplicate Orca-hosted and native transcripts, and collect new messages incrementally.
- **Review patterns, share privacy-safe digests & migrate anywhere.** Get weekly reviews with counterexamples, export zero-leakage SVG/Markdown summary cards (`pc share-review`), and move your vault between macOS and Windows with a portable checksummed JSON bundle.

## Supported Agents

All agents share the same `~/.personal-context/` vault, project permissions, and exclusion/deletion rules:

| Agent | Conversation sources | Rules & skills location |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / rollouts (`CODEX_HOME`, default `~/.codex`) | `<codex_home>/AGENTS.md`, `<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db` (automatically merged with Codex, Claude Code, Cursor, and Antigravity native IDs) | Loaded via active agent |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl` (`CLAUDE_CONFIG_DIR`, default `~/.claude`) | `<claude_home>/CLAUDE.md`, `<claude_home>/skills/`, optional `SessionStart` hook in `settings.json` |
| **Cursor** | Read-only `globalStorage/state.vscdb` (`cursorDiskKV` `composerData`/`bubbleId`), `workspaceStorage/*/state.vscdb`, and `~/.cursor/projects/*/agent-transcripts/*.jsonl` (`CURSOR_USER_DIR` / `CURSOR_HOME`) | `<cursor_home>/rules/personal-context.mdc`, `<cursor_home>/skills/` |
| **Antigravity** | `conversation_summaries.db` + `transcript_full.jsonl` across `~/.gemini/antigravity`, `~/.gemini/antigravity-cli`, and Orca `agy-sessions/*` (`GEMINI_HOME` / `ANTIGRAVITY_HOME`) | `<antigravity_home>/GEMINI.md`, `<antigravity_home>/config/skills/` |

## Quickstart with AI (Recommended)

Personal Context ships with an AI-ready onboarding playbook in [AI_SETUP.md](AI_SETUP.md). Instead of memorizing commands, copy this short prompt and paste it into **Codex, Claude Code, Antigravity (or an Orca chat)** — your AI will walk you through environment checks, cloning, installation, project authorization, and first-time usage step by step:

```text
Please help me install and learn Personal Context (repo: https://github.com/justinzm/personal-context ).
First read the setup playbook at https://raw.githubusercontent.com/justinzm/personal-context/main/AI_SETUP.md (if web fetch is unavailable, git clone the repo and read AI_SETUP.md in the root). Strictly follow its privacy and human-in-the-loop rules, start from Stage 1, and always ask me before classifying projects or confirming historical batches.
```

> **Safety guardrails** (see [AI_SETUP.md](AI_SETUP.md) · [简体中文指南](AI_SETUP.zh-CN.md)): the AI must never classify projects without your explicit confirmation, never skip your review before `stage confirm`, and never inspect raw agent databases directly — all reads and writes go through `pc` / `pc.py`.

### Try the 3-Second Sandbox First (Zero Authorization)

Want to inspect the generated Markdown vault in **Obsidian** or your editor before connecting any real local chat logs? Run the offline sandbox demo (makes zero network or LLM calls and never touches `~/.personal-context/`):

```sh
uvx personal-context demo --lang en          # or from a clone: python3 pc.py demo --lang en
```

## Examples: Master Personal Context in 5 Minutes

1. **Recall past decisions across tools (with exact sources)**
   Last week you chose a storage & auth design in **Claude Code** or **Orca**. Today in a new **Codex** or **Antigravity** session, simply ask:
   > "What storage option did we pick for this project, and why did we rule out MongoDB? Include the original conversation source."
   `personal-context` retrieves your confirmed choice, rejected alternatives (`memory/background/`), and verbatim evidence with timestamps and session IDs.

2. **Capture a new convention or correct outdated memory on the spot**
   > "Remember this convention: validate all API payloads with JSON Schema from now on, and correct the older note about hand-written validators."
   The agent runs `pc.py apply --session <ID> --immediate`, records the new decision with source evidence, and marks the older note as corrected (still traceable with `--historical`).

3. **Incremental updates, weekly reviews & shareable summary cards**
   Run `$personal-context-update` to distill approved conversations (auto-deduplicated with secrets redacted), and `$personal-context-reflect` to generate `reviews/YYYY-Www.md` with cross-project patterns, counterexamples, and up to 3 skippable questions. Want to share your weekly AI collaboration stats without exposing any private project names, paths, or raw quotes? Run `pc share-review --output ~/weekly-card.svg` to export a standalone `1200x630` SVG card and Markdown summary.

4. **Strict privacy controls & instant undo**
   Exclude sensitive projects (`classify '<ID>' excluded`) or single chats (`exclude '<SESSION_ID>'`), pause everything across restarts (`pause` / `resume`), or permanently purge a note (`delete '<MEMORY_ID>'`) — original transcripts remain untouched in your tools.

5. **Move between machines (macOS ↔ Windows)**
   Export a checksummed JSON bundle outside the repo (`pc.py export /outside/migration.json`), import on the new machine (`pc.py import`), run `pc.py install --target all --with-hook`, and re-confirm local project paths with `discover` + `classify`.

## Manual Quickstart

**Requirements** · macOS or native Windows (PowerShell, no WSL required), Python 3.11+ (stdlib only, no third-party packages required for core features), Git, and at least one supported agent (Codex, Claude Code, Antigravity, or Orca). `rg` (ripgrep) is optional — search automatically falls back to pure Python when absent. Initial Orca Chat automation setup may also require Node.js.

### Option A: One-command install via `uv` or `pipx` (adds `pc` to your `PATH`)

```sh
uv tool install personal-context
# or: pipx install personal-context

pc init --lang en
pc install --target all --with-hook --lang en
pc discover
```

> Every `python3 pc.py ...` command below can also be run directly as `pc ...` when installed as a tool. Claude Code users can also discover the plugin via `/plugin marketplace add justinzm/personal-context`.

### Option B: Install Agent Skills via `skills.sh` (`npx skills`)

Listed on **[skills.sh/justinzm/personal-context](https://skills.sh/justinzm/personal-context)** (`personal-context`, `personal-context-update`, `personal-context-reflect`):

```sh
uv tool install personal-context
npx skills add justinzm/personal-context
pc init --lang en
pc discover
```

### Option C: Run directly from a Git clone (zero package managers)

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Run these commands in the cloned workspace (use `python` instead of `python3` on Windows PowerShell; open a **new chat session** after `install` for rules and skills to take effect):

```sh
python3 pc.py init --lang en
python3 pc.py install --target all --with-hook --lang en
python3 pc.py discover
```

`install` supports `--target codex|claude|cursor|antigravity|all` (default: `codex`), `--lang en|zh` (selects English or Simplified Chinese skill manifests, dispatch rules, hooks, and rendered Markdown headings), and custom directories via `--codex-home`, `--claude-home`, `--cursor-home`, and `--antigravity-home`. Passing `--with-hook` registers a `SessionStart` hook in Claude Code's `settings.json` so standalone Claude Code sessions receive their current `session_id` for immediate capture and reminders (existing instructions, Cursor `.mdc` rules, and hooks are preserved).

### Choose what to include

Use project identifiers returned by `discover`. Classify a personal project you want to include. Add a work project with `--allow` only when you have permission. Excluding a session is optional.

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Unclassified projects stay outside the collection scope (Antigravity chats without a workspace are grouped under `antigravity:no-workspace` until classified). To approve a single session, use `python3 pc.py allow-session SESSION_ID`. Project and session exclusions always take precedence.

### Import conversation history

Start with five approved conversations and review the first batch.

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Ask `personal-context-update` to process the current batch with `--staged`. Review the notes and their sources, then record your review.

```sh
python3 pc.py stage confirm 'Reviewed sources, duplicates, and omissions'
```

Repeat the same steps with `stage start three-days`, then `stage start thirty-days`. The final confirmation sets the starting point for routine incremental updates. If you have fewer than five approved conversations, wait for a sufficient sample within your existing scope.

## Use it in a new chat

Start a new session in Orca, Codex, Claude Code, or Antigravity after installation. Ask about a past decision in plain language or invoke a skill directly (skills, hooks, and rendered Markdown notes follow the `--lang en|zh` setting chosen during `init` / `install`).

| Skill | When to use it |
| --- | --- |
| `personal-context` | Recall, save, or correct a decision in the current chat. |
| `personal-context-update` | Process recent approved messages or catch up after a missed update. |
| `personal-context-reflect` | Write a weekly review and answer or skip its follow-up questions. |

> What did I decide about storage for this project? Show me the conversation the decision came from.

## Schedule updates and reviews

After confirming the import batches, pass your IANA time zone (for example `Asia/Shanghai`) and desired `--provider` (`codex`, `claude`, or `antigravity`):

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --provider codex --enable
python3 pc.py schedule status
```

Don't use Orca on a machine? Use the standalone OS scheduler backend (`launchd` on macOS, Task Scheduler on Windows) and verify the headless command first with `run-task --dry-run`:

```sh
python3 pc.py run-task daily --provider claude --dry-run
python3 pc.py schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
python3 pc.py schedule status --backend standalone
```

The daily update runs at 21:00 and the weekly review runs Sunday at 20:00 in the selected time zone. On Windows, install `tzdata` (`python -m pip install tzdata`) before running `schedule install` so IANA time zone names such as `Asia/Shanghai` are recognized.

To upgrade an existing installation on any machine (preserving your `~/.personal-context/` notes and permissions):

```sh
git pull --ff-only
python3 pc.py install --target all --with-hook
```

## Storage, migration, and privacy

Notes, the index, and backups live in `~/.personal-context/` by default (`%USERPROFILE%\.personal-context` on Windows) using a symlink-free layout. Use `--root` before the subcommand to select another directory outside the project. Original chats stay in Orca, Codex, Claude Code, and Antigravity.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

To move your vault between machines (macOS ↔ Windows), export and import a portable UTF-8 JSON bundle with SHA-256 verification (always outside the project directory):

```sh
python3 pc.py export /path/outside-repo/personal-context-migration.json
python3 pc.py import /path/outside-repo/personal-context-migration.json
```

To remove a saved note, use `python3 pc.py delete MEMORY_ID`. To stop background tasks and remove integrations (including managed hooks), run `python3 pc.py schedule disable` (or `--backend standalone`) and `python3 pc.py uninstall --target all`.

## Troubleshooting

If a chat misses a saved decision, check the index, project permissions, and whether the session started after installation. For scheduling issues, check Orca run history, standalone task status (`schedule status --backend standalone`), or pending hook reviews. Report reproducible issues in [GitHub Issues](https://github.com/justinzm/personal-context/issues).

## Security, Contributing & Changelog

- **Privacy & Security Architecture**: [SECURITY.md](SECURITY.md) — zero network calls, read-only SQLite access (`?mode=ro`), metadata-first discovery, secret redaction, and monotonic hard deletion.
- **Development & New Agent Providers**: [CONTRIBUTING.md](CONTRIBUTING.md) — running the macOS/Windows test suite and adding new coding agent adapters.
- **Release History**: [CHANGELOG.md](CHANGELOG.md).

## License

[MIT](LICENSE)
