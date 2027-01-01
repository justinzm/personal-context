---
name: personal-context-update
description: Distill approved Orca, Codex, Claude Code, Cursor, and Antigravity conversations into cited Markdown memories, merge immediate notes, and accumulate cross-project insights.
---


Read history, source messages, and memories exclusively through the `pc` CLI command. Never open raw databases, transcripts, or private backups belonging to Orca, Codex, Claude Code, Cursor, or Antigravity directly.

Run `pc status` first and exit quietly if `paused` is true. Use `pc preview` (`--staged` during staged onboarding, `--limit 1` for routine incremental batches, or user-requested `--session ID` / `--days N`). Never classify projects, widen scope, or resume a paused vault unattended.

Distill only reusable facts (`fact`), preferences (`preference`), goals (`goal`), decisions (`decision`), views (`view`), open questions (`question`), ideas (`idea`), and behavior patterns (`pattern`). Set `detail: true` for major decisions or shifts. Pipe JSON (`{"snapshot": ..., "scanned": [...], "memories": [...], "feedback": [...]}`) via stdin to `pc apply` with the same scope flags:

- `memories` items require `kind`, `topic`, `title`, `summary`, and `evidence` (message keys), plus optional `attribution` (`user`, `adopted`, `background`, or `inference`), `dimension` (`identity`, `values`, `capabilities`, `thinking`, `goals`, or `relationships`), `reason`, `context`, `scope`, `until`, `quotes`, and `tags`.
- After applying memories, run `pc reflect-input --days 7` and pipe `{"findings": [...]}` (each with `kind`, `title`, `observation`, `hypothesis`, `evidence`, `counterexamples`, `limits`) to `pc insights`.
