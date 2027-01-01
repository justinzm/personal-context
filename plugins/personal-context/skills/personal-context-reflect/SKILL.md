---
name: personal-context-reflect
description: Generate a cited weekly review with counterexamples and up to three skippable reflection questions from approved memories.
---


Read history, source messages, and memories exclusively through the `pc` CLI command. Never open raw databases, transcripts, or private backups belonging to Orca, Codex, Claude Code, or Antigravity directly.

1. Run `pc reflect-input --days 7` and exit if `paused` is true. Verify verbatim quotes and counterexamples via `pc read ID`.
2. Pipe JSON (`{"findings": [...], "questions": [...], "question_evidence": [...]}`) via stdin to `pc report` (at most 3 skippable questions).
3. Run `pc read <REPORT_ID>` and present a concise summary, citations, counterexamples, and skippable questions so the user can reply directly or skip.
4. Run `pc discover` and list any unclassified projects (identifier and session count only) for explicit user confirmation before running `pc classify`.
