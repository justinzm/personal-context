# Security & Privacy Policy

Personal Context processes local AI coding transcripts to build a personal Markdown memory vault. Because developer chat histories often contain proprietary architecture discussions and incidental secrets, **privacy boundaries and local-first isolation are treated as security invariants**.

---

## Security Architecture & Guarantees

### 1. Zero Network Access & Zero Third-Party Runtime Dependencies
- **100% Local-First**: Core runtime logic uses **only the Python 3.11+ standard library** (`dependencies = []`).
- **No Telemetry or Cloud Sync**: `personal-context` makes **zero outbound HTTP/network requests**. It does not run a background server, require an account, or send data to any external embedding or vector service. Analysis runs strictly through the local AI coding CLI you already use and explicitly invoke.

### 2. Read-Only Source Access & Metadata-First Authorization
- **Read-Only Transcript Inspection**: Local SQLite databases from Codex (`state_5.sqlite`, `thread_history_1.sqlite`), Cursor (`state.vscdb` in `globalStorage` and `workspaceStorage`), Orca (`agent-session-domain.db`), and Antigravity (`conversation_summaries.db`) are opened via SQLite URI read-only mode (`?mode=ro`). Original agent databases and JSONL logs are **never modified or deleted**.
- **Metadata Before Message Bodies**: `pc.py discover` inspects session metadata (project paths, session IDs, timestamps) without reading conversation prose.
- **Deny by Default**:
  - Unclassified projects remain outside collection scope.
  - Work projects (`classify <project> work`) remain blocked unless explicitly approved with `--allow`.
  - Project exclusions (`classify <project> excluded`) and session exclusions (`exclude <session_id>`) **always take precedence** over any project or single-session grant, and propagate across linked native ↔ Orca session aliases.

### 3. Pre-Extraction Credential Redaction
Before any approved transcript text appears in `preview` output, memory notes, indexes, backups, or weekly reviews, `personal_context.sources.redact()` automatically scrubs common secret formats, including:
- PEM private keys (`-----BEGIN ... PRIVATE KEY-----`)
- GitHub tokens (`ghp_*`, `gho_*`, `ghu_*`, `ghs_*`, `ghr_*`, `github_pat_*`), OpenAI/API keys (`sk-*`), Slack tokens (`xox*`), AWS access keys (`AKIA*`, `ASIA*`), Google API keys (`AIza*`), and JWTs (`eyJ*`)
- HTTP `Bearer` and `Basic` authorization headers and URL userinfo (`scheme://user:password@host`)
- Key-value or CLI flag assignments for `password`, `passwd`, `pwd`, `token`, `secret`, `api_key`, `access_key`, `client-secret`, and Chinese equivalents (`密码`, `口令`, `令牌`, `密钥`)

> **Defense in depth**: Regex redaction reduces accidental secret capture, but you should still classify sensitive repositories as `excluded` and rotate any credential pasted into an AI chat.

### 4. Vault Isolation, Permissions & Atomic Publishing
- **Code / Data Separation**: By default, notes and internal state live in `~/.personal-context/` (`%USERPROFILE%\.personal-context` on Windows). `Store` rejects any `--root` located inside—or containing—the repository directory so private notes cannot be committed by mistake.
- **File Permissions & Locking**:
  - **macOS / POSIX**: Runs under `umask(0o077)`, enforces `0700` permissions on the vault directory, writes state/files atomically at `0600` via `fsync` + `replace`, and serializes access with `fcntl.flock`.
  - **Windows**: Uses symlink-free generation pointers under user-profile NTFS ACLs and coordinates concurrent access with `msvcrt.locking`.

### 5. Monotonic Hard Deletion & Backup Scrubbing
- Running `pc.py delete <MEMORY_ID>` removes the target memory, recomputes or purges dependent topic summaries, insights, and weekly reviews, records erased evidence spans, and **scrubs managed `backups/*.json` snapshots**.
- Restoring a previous snapshot (`pc.py restore <name>`) or replacing a vault during migration (`pc.py import --replace`) **re-applies all current deletions and session exclusions before publishing**, preventing deleted memories from resurfacing.

### 6. Portable Migration Bundle Integrity
- `pc.py export` refuses output paths inside the repository, writes a schema-validated UTF-8 JSON bundle (`0600` on POSIX) with a canonical **SHA-256** checksum, and verifies integrity before `import` touches the target vault.
- Importing a bundle onto a new machine **clears active project and session collection grants** (`projects` and `session_grants`), preserving read access to already-approved historical citations while requiring explicit re-authorization of local paths on the destination machine.

---

## Supported Versions

| Version | Supported |
| --- | --- |
| `0.4.x` (`main`) | Yes |
| `0.3.x` / `0.2.x` | Security fixes via upgrade to `0.4.x` |
| `< 0.2.0` | Upgrade to `>= 0.4.0` recommended |

---

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security or privacy vulnerabilities (such as scope-bypass bugs, path traversal, shell/hook quoting flaws, or redaction bypasses).

1. **Preferred**: Submit a confidential report via **[GitHub Private Vulnerability Reporting](https://github.com/justinzm/personal-context/security/advisories/new)**.
2. **What to include**:
   - Affected command(s), OS (`macOS` / `Windows`), Python version, and agent integration (`codex`, `claude`, `cursor`, `antigravity`, or `orca`).
   - Minimal **synthetic** reproduction steps.
   - **Never attach** your real `~/.personal-context/` directory, migration JSON bundles, or raw agent chat databases (`~/.codex`, `~/.claude`, `~/.gemini`, or Orca databases).

We aim to acknowledge reports within **72 hours** and ship a tested fix and regression test before public disclosure.
