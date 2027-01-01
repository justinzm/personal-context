# Contributing to Personal Context

Thank you for helping improve Personal Context! Whether you are fixing an edge case, improving cross-platform compatibility, translating documentation, or adding an adapter for another AI coding agent, this guide covers our engineering invariants and workflow.

---

## Core Design Principles

Every change must preserve five project invariants:

1. **Zero external runtime dependencies**: Core runtime code (`personal_context/`) must rely solely on the **Python 3.11+ standard library**. Optional platform helpers (such as `tzdata` on Windows for IANA time zones when no system zoneinfo database is bundled) must remain optional.
2. **Metadata-first privacy**: Never read transcript message bodies from unapproved projects or excluded sessions. Always open third-party SQLite databases in read-only mode (`?mode=ro`).
3. **Cross-platform parity (macOS & native Windows)**: Avoid symlinks, POSIX-only shell assumptions, or WSL requirements. Use atomic file replacement (`store.atomic_text`), explicit UTF-8 encoding, and platform-appropriate quoting (`install.format_cli`, `automation.format_precheck_cli`).
4. **Monotonic deletion & non-destructive installation**: Deleted memories and excluded sessions must never reappear after incremental updates, backup restores, cross-source syncs, or `import --replace`. `install` and `uninstall` must preserve user-authored content in `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, and `settings.json`.
5. **100% synthetic test data**: Never include real conversation transcripts, personal filesystem paths, or private `~/.personal-context/` data in commits, tests, or pull requests.

---

## Local Development Setup

Clone the repository and verify your Python 3.11+ environment (no virtual environment is required to run the test suite):

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

### Optional editable CLI install

If you want `pc` / `personal-context` on your `PATH` while developing:

```sh
uv tool install --editable .
# or inside a virtual environment:
python3 -m pip install -e .
```

### Running Checks Before Submitting a Change

All unit tests, type checks, and lint checks must pass with zero errors:

```sh
# macOS / Linux
python3 -m unittest discover -s tests -v

# Windows PowerShell (install tzdata if testing IANA time zone schedules)
python -m pip install tzdata
python -m unittest discover -s tests -v

# Static type checking & linting
uvx basedpyright
uvx ruff check .
```

---

## Repository Layout

| Path | Responsibility |
| --- | --- |
| `pc.py` / `personal_context/cli.py` | Thin CLI launchers delegating to `personal_context.__main__:main`. |
| `personal_context/__main__.py` | Argument parser, lock orchestration, and JSON stdout/stderr CLI contract. |
| `personal_context/sources.py` | Read-only discovery, transcript readers (`codex`, `orca`, `claude`, `antigravity`), URI/path normalization, and credential redaction (`redact`). |
| `personal_context/collection.py` | Scope filtering (`permitted_groups`), cross-source message deduplication (`coalesce`), and incremental `preview`. |
| `personal_context/memory.py` | Evidence verification, attribution rules (`user`, `adopted`, `background`, `inference`), search (`rg` + Python fallback), monotonic purge, and backup scrubbing. |
| `personal_context/render.py` | Deterministic Markdown generation (`INDEX.md`, `memory/`, `profile/`, `focus/`, `insights/`, `reviews/`). |
| `personal_context/store.py` | Symlink-free generation publishing (`.state/current`), view mirroring, backups, and cross-platform file locking. |
| `personal_context/migration.py` | Portable SHA-256 checksummed JSON `export` / `import` across macOS and Windows. |
| `personal_context/install.py` | Idempotent global rule, skill template, and Claude Code `SessionStart` hook installer/uninstaller. |
| `personal_context/automation.py` | Orca Automations and standalone OS scheduler (`launchd` / Windows Task Scheduler) setup and headless `run-task`. |
| `skills/*/SKILL.md` | Bundled agent skills (`personal-context`, `personal-context-update`, `personal-context-reflect`). |
| `tests/test_*.py` | Isolated unit and end-to-end workflow tests using temporary directories and synthetic transcripts. |

---

## How to Add a New Agent Provider

Adding support for another local AI coding tool (for example Cursor, Windsurf, Cline, Gemini CLI, or Aider) typically touches four places:

1. **Discovery & Transcript Reader (`personal_context/sources.py`)**:
   - Add a `*_homes()` / `*_roots()` helper supporting environment variable overrides and both macOS and Windows default paths.
   - Implement metadata-only session discovery returning `Session` records without parsing unapproved message bodies, filtering out subagent/sidechain or internal system turns.
   - Implement read-only message streaming yielding `{"id", "role", "text", "time"}` dicts.
   - If Orca hosts the agent, add native ID adoption and item alias pairing so `collection.coalesce()` deduplicates dual-recorded turns to a single message.
2. **Skill & Rule Installer (`personal_context/install.py`)**:
   - Register a `TargetSpec` in `TARGET_SPECS` if the agent supports global instruction files and skill directories, preserving CRLF/LF line endings and existing user instructions.
3. **Headless Automation (optional, `personal_context/automation.py`)**:
   - If the agent CLI supports non-interactive execution, add it to `PROVIDERS` and `build_headless_command()`.
4. **Tests & Documentation (`tests/test_sources.py`, `tests/test_cross_platform.py`, `README.md`)**:
   - Add synthetic fixture tests covering discovery, noise filtering, cross-source deduplication, exclusion/deletion persistence, Windows path decoding, and `install` / `uninstall` round-trips.

---

## Reporting Bugs & Suggesting Enhancements

When opening an issue on [GitHub Issues](https://github.com/justinzm/personal-context/issues), please include:
- OS (`macOS` version or `Windows` + PowerShell version) and `python --version`
- Which agent(s) are involved (`Codex`, `Claude Code`, `Antigravity`, `Orca`)
- Exact command run and sanitized error output (never paste private memory notes or raw chat logs)
