# Changelog

All notable changes to **Personal Context** are documented in this file.

## [0.4.1] - 2027-01-01

### Added
- **`npx skills add` & `skills.sh` Out-of-the-Box Compatibility**: Upgraded top-level `skills/*/SKILL.md` manifests to standalone, zero-placeholder English skills invoking `pc` directly so `npx skills add justinzm/personal-context` works immediately across Claude Code, Cursor, Codex, and compatible agents, while keeping full-path `{{PC}}` templates in `skills_zh/` and `skills_en/` for `pc install --lang zh|en`.
- **Official PyPI OIDC Trusted Publishing Workflow**: Added `.github/workflows/publish-pypi.yml` with `twine check --strict`, isolated wheel smoke testing, and passwordless OIDC Trusted Publishing to `pypi.org/p/personal-context` (`uvx personal-context demo` / `uv tool install personal-context`).

## [0.4.0] - 2027-01-01

### Added
- **Read-Only Cursor Conversation Adapter & Skill Target (5-Agent Shared Memory)**: Added metadata-first, read-only (`?mode=ro`) conversation discovery and extraction across Cursor global `cursorDiskKV` (`composerData` / `bubbleId`), workspace `state.vscdb` (`ItemTable` Composer & AI Chat), and `~/.cursor/projects/*/agent-transcripts/*.jsonl`, plus non-destructive rule/skill installation (`pc install --target cursor`, creating `~/.cursor/rules/personal-context.mdc` and `~/.cursor/skills/*/SKILL.md`).
- **Privacy-Safe Shareable Weekly Review Card (`pc share-review`)**: Added opt-in `pc share-review [YYYY-Www] [--output PATH] [--lang en|zh] [--include-topics]` command using only the Python 3.11+ standard library to export standalone `1200x630` SVG social cards and Markdown snippets showing aggregate verified decisions, hallucination isolation counts, and tested counterexamples with zero project paths, session IDs, or raw quotes exposed.
- **Animated Split-Screen Showcase (`assets/demo-preview.gif`)**: Added a 13.5-second animated split-screen GIF generated directly from live `pc demo` and `pc share-review` output alongside the Retina vector SVG preview.

## [0.3.1] - 2027-01-01

### Added
- **Claude Code Plugin Marketplace Manifests**: Added `.claude-plugin/marketplace.json` and `plugins/personal-context/.claude-plugin/plugin.json` with self-contained English skill manifests so Claude Code users can browse and add Personal Context directly via `/plugin marketplace add justinzm/personal-context`.
- **Visual Split-Screen Showcase & Comparison Matrix**: Added Retina-sharp `assets/demo-preview.svg` illustrating cross-agent recall (Claude Code → Codex) alongside the Obsidian-ready local Markdown vault, plus an architectural comparison table in `README.md`.
- **100% Community Health Standards**: Added `CODE_OF_CONDUCT.md`, structured GitHub Issue Forms (`bug_report.yml`, `feature_or_provider.yml`, `config.yml`), and `pull_request_template.md`.

## [0.3.0] - 2027-01-01

### Added
- **Zero-Authorization Sandbox Demo (`pc demo`)**: Generate a complete, isolated sample Markdown vault in seconds (`pc demo --lang en|zh [--output PATH]`) showcasing cross-agent citations, rejected discussion background, historical corrections, credential redaction, and a weekly review with counterexamples — zero network calls, zero LLM invocation, and zero access to real chat directories.
- **Full Bilingual Core (`--lang en|zh`)**: Added English skill manifests (`skills_en/*`), English global dispatch rules, English Claude Code `SessionStart` hook messages, English scheduled task prompts, and full English Markdown vault rendering (`INDEX.md`, `profile/`, `focus/`, `memory/`, `insights/`, `reviews/`) alongside English enum aliases (`dimension`, `category`, `kind`) while preserving 100% backward compatibility with existing Chinese vaults and migration bundles.
- **International AI Setup Playbook**: Upgraded root `AI_SETUP.md` to English (with automatic user-language adaptation instructions for AI assistants and Stage 0 sandbox preview) and added full Simplified Chinese edition at `AI_SETUP.zh-CN.md`.

## [0.2.0] - 2027-01-01

### Added
- **Claude Code & Antigravity Support**: Unified `~/.personal-context/` vault across **Codex, Orca, Claude Code, and Antigravity**, including multi-target rule/skill installation (`--target codex|claude|antigravity|all`) and optional idempotent Claude Code `SessionStart` hook registration (`--with-hook`).
- **Cross-Source Session & Message Deduplication**: Automatic merging of Orca-hosted Codex, Claude Code, and Antigravity transcripts with native logs so dual-recorded conversations are distilled once and session exclusions/deletions propagate across both sides.
- **Native Windows Support (No WSL Required)**: Symlink-free generation store (`.state/current` pointer + managed view mirrors), `msvcrt.locking` concurrency locks, pure-Python search fallback when `rg` is absent, UTF-8 stdio reconfiguration, and PowerShell/cmd-safe CLI quoting.
- **Portable Bidirectional Vault Migration**: Single-file UTF-8 JSON `export` / `import` across macOS and Windows with canonical SHA-256 checksum verification, automatic clearing of active collection grants on the destination machine, and monotonic preservation of deletions and exclusions under `--replace`.
- **Standalone OS Scheduler Backend**: Run daily updates and weekly reviews without Orca via `--backend standalone` (`launchd` on macOS, Task Scheduler on Windows) and preview headless commands with `run-task --dry-run` across `--provider codex|claude|antigravity`.
- **One-Command Package Installation**: Standard PEP 621 `pyproject.toml` exposing `pc` and `personal-context` console scripts for `uv tool install` / `pipx install`, while keeping zero third-party runtime dependencies.
- **AI-Guided Onboarding & Trust Baseline**: Added `AI_SETUP.md` interactive setup playbook with human-in-the-loop safety rules, public macOS + Windows GitHub Actions CI suite, `SECURITY.md`, and `CONTRIBUTING.md`.

## [0.1.0] - 2026-12-29

### Added
- Initial public release of Personal Context for Orca and Codex.
- Metadata-first project discovery, staged historical conversation imports (`sample`, `three-days`, `thirty-days`), credential redaction, and source-cited Markdown memory generation (`INDEX.md`, `memory/`, `profile/`, `focus/`, `insights/`, `reviews/`).
- Immediate capture, natural-language corrections, active cross-project reminders, pause/resume controls, monotonic memory deletion with backup scrubbing, and Orca Automations scheduling.
- English `README.md` with eight translations (`zh-CN`, `ja`, `ko`, `de`, `es`, `fr`, `pt-BR`, `ru`).
