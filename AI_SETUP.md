# Personal Context · AI-Guided Setup & Onboarding Playbook

> **English** · [简体中文](AI_SETUP.zh-CN.md)
> This playbook is designed for AI coding assistants (**Codex, Claude Code, Cursor, Antigravity, Orca**, or other AI agents) to walk a user through installing, authorizing, and using Personal Context step by step.
> Open-source repository: `https://github.com/justinzm/personal-context`

---

## Mandatory Guardrails for the AI Assistant (Follow Throughout)

0. **Match the user's language**: Always converse with the user in the language they used to message you. Pass `--lang en` when configuring for English users (recommended international default for English sessions) or `--lang zh` for Chinese users (see [AI_SETUP.zh-CN.md](AI_SETUP.zh-CN.md)).
1. **Never decide privacy scope on the user's behalf**: Before running `classify`, `exclude`, or `allow-session`, always run `discover` first, present the discovered projects and session counts clearly, and **wait for explicit user confirmation on each item**.
2. **Never skip human review**: During staged historical imports, always show the distilled memory summaries and verbatim citations to the user and **wait for explicit approval** before running `stage confirm`.
3. **Never inspect raw agent chat databases directly**: All conversation discovery, transcript reads, searches, and memory writes must go exclusively through `pc` / `pc.py`. Never open raw databases or JSONL logs under `~/.codex`, `~/.claude`, `~/.cursor`, `~/.gemini`, or Cursor/Orca directories directly.
4. **Proceed one stage at a time**: After each stage, summarize what succeeded and state clearly what decision or confirmation is needed next.
5. **Fallback when terminal execution is unavailable**: If you cannot run local shell commands directly, give the user copy-pasteable commands for their OS (`macOS` vs `Windows PowerShell`) and wait for their pasted output before continuing.

---

## Stage 0 (Optional): 3-Second Zero-Authorization Sandbox Preview

If the user wants to see what Personal Context generates **before** connecting or authorizing any real local chats, run the isolated sandbox demo (makes zero network/model calls and never touches `~/.personal-context/` or real chat logs):

```sh
uvx personal-context demo --lang en    # or: pc demo --lang en / python3 pc.py demo --lang en
```

Show the user the generated `INDEX.md` preview, point out that they can open the returned `root` folder directly in **Obsidian** or VS Code, and optionally run one sample lookup from `try_commands` before moving to Stage 1.

---

## Stage 1: Environment Check & Installation

1. Check the user's environment and report the results:
   - **OS**: macOS or **native Windows (PowerShell, no WSL or admin privileges required)**.
   - **Python 3.11+**:
     - macOS: `python3 --version`
     - Windows: `python --version` (or `py -3 --version`; avoid the Microsoft Store `python3` stub and use `python` consistently).
   - **Git**: `git --version`.
   - **Installed coding agents**: Check which of Codex (`~/.codex`), Claude Code (`~/.claude`), Cursor (`~/.cursor` or Cursor `User/workspaceStorage`), Antigravity (`~/.gemini`), or Orca are present on the machine.
2. Offer two installation methods (core runtime uses **only the Python 3.11+ standard library** with zero third-party runtime packages):
   - **Option A — One-command CLI tool install via `uv` or `pipx` (Recommended if `uv` or `pipx` is installed)**:
     ```sh
     uv tool install personal-context
     # or from Git: uv tool install git+https://github.com/justinzm/personal-context.git
     # (Skills can also be added via: npx skills add justinzm/personal-context)
     ```
     *(All commands below use `pc ...`; if using Option B, replace `pc` with `python3 pc.py` on macOS or `python pc.py` on Windows.)*
   - **Option B — Clone into a permanent local directory** (choose a folder you won't move casually; if moved later, re-run `install` to refresh paths):
     ```sh
     git clone https://github.com/justinzm/personal-context.git
     cd personal-context
     ```

---

## Stage 2: Initialize Vault & Install Rules / Skills

1. Ask whether this is a **fresh setup** or a **migration from another machine**:
   - **Fresh setup**: Initialize the private vault (`~/.personal-context` on macOS, `%USERPROFILE%\.personal-context` on Windows; pass `--root <path-outside-repo>` before the subcommand to customize) with the user's preferred language (`--lang en` or `--lang zh`):
     ```sh
     pc init --lang en
     ```
   - **Migration from an existing machine**: Ask the user to place the exported JSON bundle **outside** the repository directory and run:
     ```sh
     pc import "/path/outside-repo/personal-context-migration.json"
     ```
     Remind them to delete the temporary plaintext bundle after verification.

2. Install the global dispatch rule and three skills for the user's active tools (existing `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, Cursor `.mdc` rules, and `settings.json` hooks are preserved):
   - Target a single agent (`--target codex`, `--target claude`, `--target cursor`, `--target antigravity`) or all (`--target all`).
   - Include `--with-hook` if **Claude Code** is used so standalone Claude Code sessions receive their `session_id` via `SessionStart`:
     ```sh
     pc install --target all --with-hook --lang en
     ```
   - Custom config homes can be passed via `--codex-home`, `--claude-home`, `--cursor-home`, or `--antigravity-home`.

3. **Important reminder**: Tell the user that **a new chat session** must be opened after `install` for the global rule and three skills to load.

---

## Stage 3: Discover Local Projects & Confirm Scope

1. Run metadata-only project discovery (reads zero message bodies):
   ```sh
   pc discover
   ```
2. Present each **project identifier** and **session count** in a clean table, explaining the four choices:
   - `personal`: Personal project — **approved for collection**
   - `work --allow`: Work project — **approved only with explicit `--allow`**
   - `excluded`: Explicitly excluded — **never collected** (exclusions always win)
   - Leave unclassified: **Not collected** until classified later (workspace-less Antigravity chats appear under `antigravity:no-workspace`)
3. **Wait for the user's explicit decisions**, then run only the approved commands:
   ```sh
   pc classify "<PROJECT_ID>" personal
   pc classify "<WORK_PROJECT_ID>" work --allow
   pc classify "<SENSITIVE_PROJECT_ID>" excluded
   ```
   - Single-session exclusion: `pc exclude "<SESSION_ID>"`
   - Single-session approval without widening project scope: `pc allow-session "<SESSION_ID>"`

---

## Stage 4: Staged Historical Import

> Skip this stage if the user migrated an existing vault where `pc status` already shows a non-null `collection_since` and `paused: false`.

1. Start the initial 5-session sample batch:
   ```sh
   pc stage start sample
   ```
2. **Case A — Fewer than 5 approved sessions exist**:
   - Reassure the user this is normal for a fresh setup.
   - Explain they can **start using Personal Context immediately** in new sessions (instant capture and lookup already work), and come back to run staged history import once 5 approved sessions accumulate. Proceed to Stage 6.
3. **Case B — `sample` batch started**:
   - Walk through the three batches in order: `sample` (5 sessions) → `three-days` (3 days) → `thirty-days` (30 days).
   - For each batch:
     1. Preview approved material: `pc preview --staged`
     2. Distill memories strictly following `skills_en/personal-context-update/SKILL.md` (or `skills/personal-context-update/SKILL.md` for `--lang zh`) and pipe JSON to `pc apply --staged` (use `--limit 1` in a loop if large until pending sessions are empty).
     3. Show the user the distilled notes and verbatim citations, and **ask them to verify intent, attribution, omissions, and duplicates**.
     4. Only after explicit user approval, confirm the batch:
        ```sh
        pc stage confirm "<user review summary>"
        ```
   - Confirming `thirty-days` locks in `collection_since` for routine incremental updates.

---

## Stage 5 (Optional): Schedule Daily Updates & Weekly Reviews

Ask whether the user wants automated background scheduling (daily update at 21:00, weekly review Sunday at 20:00). Skip if they prefer manual skill invocations.

If yes:
1. Verify prerequisites:
   - Stage 4 `thirty-days` is confirmed and `paused` is `false` in `pc status`.
   - **Windows users**: ensure `tzdata` is installed in the active Python environment for IANA time zones (`python -m pip install tzdata`, or install with `personal-context[windows-tz]`).
2. Confirm the user's **IANA time zone** (e.g., `America/Los_Angeles`, `Europe/London`, `Asia/Shanghai`) and preferred **provider** (`codex`, `claude`, or `antigravity`).
3. Choose the scheduler backend:
   - **With Orca (`--backend orca`, default)**:
     ```sh
     pc schedule install --timezone America/Los_Angeles --provider codex --enable
     pc schedule status
     ```
   - **Without Orca (`--backend standalone`: `launchd` on macOS, Task Scheduler on Windows)**:
     Verify the headless command first with `--dry-run`, then install:
     ```sh
     pc run-task daily --provider claude --dry-run
     pc schedule install --backend standalone --provider claude --timezone America/Los_Angeles --enable
     pc schedule status --backend standalone
     ```

---

## Stage 6: Verification & Daily Cheat Sheet

1. Run final health checks:
   ```sh
   pc status
   pc read index
   ```
2. Remind the user to **open a new chat session**, and share this quick cheat sheet:

### Everyday Usage (4 Core Workflows)
- **Recall past decisions in plain language**:
  > *"What storage architecture did we choose for this project, and why? Show the original conversation source."*
- **Capture, correct, or give feedback on the spot**:
  > *"Remember this convention: validate all API payloads with JSON Schema."* / *"Correct the older note about deployment..."* / *"Stop reminding me about this."*
- **How the 3 Skills work together**:
  - `personal-context`: Recall decisions, capture immediate changes, and handle corrections/feedback in the active chat.
  - `personal-context-update`: Distill newly approved transcripts and discover cross-project insights.
  - `personal-context-reflect`: Generate cited weekly reviews with counterexamples and up to 3 skippable questions.
- **Full data control & portability**:
  - Inspect status / index: `pc status`, `pc read index`
  - Pause / resume across restarts: `pc pause`, `pc resume`
  - Snapshot / hard-delete a memory: `pc backup <name>`, `pc delete <MEMORY_ID>`
  - Cross-machine migration: `pc export </outside/migration.json>`, `pc import </outside/migration.json>`
  - Disable schedules & uninstall cleanly: `pc schedule disable` (add `--backend standalone` if used) + `pc uninstall --target all`
