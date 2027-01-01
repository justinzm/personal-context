"""Read metadata first. Open a transcript only after filtering its canonical identity."""
import json
import os
import re
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PureWindowsPath
from typing import Any
from urllib.parse import unquote, urlparse

AUTOMATION_MARKER = "PERSONAL_CONTEXT_AUTOMATION"
NATIVE_PROVIDERS = frozenset({"codex", "claude", "antigravity"})
_CLAUDE_ORCA_BLOCK_RE = re.compile(r"^claude:[^:]+:block:([^:]+):\d+$")
_ANTIGRAVITY_STEP_RE = re.compile(r'message:\["(step-\d+)"')


@dataclass
class Session:
    id: str
    project: str
    updated: datetime
    source: str
    file: Path
    origin: str
    aliases: set[str] = field(default_factory=set)
    automation: bool = False


def parse_time(value: str | float) -> datetime:
    if isinstance(value, (int, float)):
        numeric = float(value)
        if numeric > 10**14:
            numeric /= 1_000_000_000
        elif numeric > 10**11:
            numeric /= 1_000
        return datetime.fromtimestamp(numeric).astimezone()
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    return datetime.fromisoformat(text).astimezone()


def file_uri_to_path(uri: str, *, windows: bool | None = None) -> str | None:
    if not uri or not uri.startswith("file://"):
        return None
    is_windows = os.name == "nt" if windows is None else windows
    parsed = urlparse(uri)
    raw_path = unquote(parsed.path)
    if is_windows:
        if parsed.netloc and parsed.netloc.lower() != "localhost":
            unc_tail = raw_path.replace("/", "\\")
            return f"\\\\{parsed.netloc}{unc_tail}"
        if re.match(r"^/[A-Za-z]:", raw_path):
            raw_path = raw_path[1:]
        return raw_path.replace("/", "\\")
    if parsed.netloc and parsed.netloc.lower() != "localhost":
        return f"//{parsed.netloc}{raw_path}"
    return raw_path or None


def dedupe_sessions(sessions: list[Session]) -> list[Session]:
    merged: dict[tuple[str, str], Session] = {}
    for session in sessions:
        key = (session.origin, session.id)
        existing = merged.get(key)
        if not existing:
            merged[key] = session
            continue
        aliases = existing.aliases | session.aliases
        automation = existing.automation or session.automation
        winner, loser = (session, existing) if session.updated > existing.updated else (existing, session)
        winner.aliases = aliases
        winner.automation = automation
        if not is_absolute_project(winner.project) and is_absolute_project(loser.project):
            winner.project = loser.project
        merged[key] = winner
    return list(merged.values())


def _orca_provider_aliases(item_id: str | None, legacy_key: str | None) -> list[str]:
    aliases: list[str] = []
    if item_id:
        decoded_id = unquote(item_id)
        match = _CLAUDE_ORCA_BLOCK_RE.match(decoded_id)
        if match:
            aliases.append(match.group(1))
    if legacy_key:
        decoded_legacy = unquote(legacy_key)
        match = _ANTIGRAVITY_STEP_RE.search(decoded_legacy)
        if match:
            aliases.append(match.group(1))
    return aliases


def database(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


SECRET_PATTERNS = (
    r"-----BEGIN [^-\n]*PRIVATE KEY-----.*?(?:-----END [^-\n]*PRIVATE KEY-----|\Z)",
    (r"\b(?:gh[pousr]_[\w-]{10,}|github_pat_[\w-]{10,}|sk-[\w-]{10,}|"
     r"xox[baprs]-[\w-]{10,}|AKIA[A-Z0-9]{16}|ASIA[A-Z0-9]{16}|"
     r"AIza[\w-]{30,}|eyJ[\w-]+\.eyJ[\w-]+\.[\w-]+)"),
    r"\b(?:bearer|basic)\s+[\w+/=.~:-]{8,}",
    r"""\b(?:password|passwd|pwd|credentials?|api[-_ ]?key|[\w-]*(?:token|secret|access[-_ ]?key))\b["']?\s*[:=]\s*(?:"[^"\n]*"|'[^'\n]*'|[^\s,;)}\]`]+)""",
    r"""--(?:password|passwd|token|api-key|client-secret)\b[ \t]+(?:"[^"\n]*"|'[^'\n]*'|[^\s,;)}\]]+)""",
    r"(?<=://)[^\s/@:]+:[^\s/@]+(?=@)",
    r"""(?:密码|口令|令牌|密钥)["']?\s*(?:[:=：]|是|为)\s*(?:"[^"\n]*"|'[^'\n]*'|[^\s，。；,;)}\]`]+)""",
)


def redact(text: str) -> str:
    for pattern in SECRET_PATTERNS:
        text = re.sub(pattern, "[凭证已过滤]", text, flags=re.IGNORECASE | re.DOTALL)
    return text


def text_blocks(blocks: list[dict[str, Any]]) -> str:
    return "\n".join(b["text"] for b in blocks
                     if b.get("type", b.get("kind")) in {"text", "input_text", "output_text"}
                     and isinstance(b.get("text"), str))


def orca_db_path(*, windows: bool | None = None, home: Path | None = None,
                 env: Mapping[str, str] | None = None) -> Path:
    is_windows = os.name == "nt" if windows is None else windows
    base_home = Path.home() if home is None else home
    environ = os.environ if env is None else env
    if is_windows:
        candidates: list[Path] = []
        appdata = environ.get("APPDATA")
        if appdata:
            candidates.append(Path(appdata) / "orca/agent-session-domain.db")
        candidates.append(base_home / "AppData/Roaming/orca/agent-session-domain.db")
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        return candidates[0]
    return base_home / "Library/Application Support/Orca/agent-session-domain.db"


def is_absolute_project(value: str, *, windows: bool | None = None) -> bool:
    is_windows = os.name == "nt" if windows is None else windows
    if not value:
        return False
    if value.startswith("~"):
        return True
    if is_windows:
        return PureWindowsPath(value).is_absolute()
    return value.startswith("/")


def claude_homes(*, home: Path | None = None, env: Mapping[str, str] | None = None) -> list[Path]:
    base_home = Path.home() if home is None else home
    environ = os.environ if env is None else env
    default_home = base_home / ".claude"
    configured = environ.get("CLAUDE_CONFIG_DIR")
    candidates = [Path(configured).expanduser(), default_home] if configured else [default_home]
    seen: set[Path] = set()
    result: list[Path] = []
    for path in candidates:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            result.append(resolved)
    return result


def _claude_history_index(home: Path) -> dict[str, tuple[str, datetime]]:
    history = home / "history.jsonl"
    if not history.is_file():
        return {}
    indexed: dict[str, tuple[str, datetime]] = {}
    with history.open(encoding="utf-8", errors="replace") as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            sid = row.get("sessionId")
            project = row.get("project")
            ts = row.get("timestamp")
            if not isinstance(sid, str) or not isinstance(project, str) or ts is None:
                continue
            try:
                when = parse_time(ts)
            except (ValueError, TypeError, OSError):
                continue
            existing = indexed.get(sid)
            if not existing or when > existing[1]:
                indexed[sid] = (project, when)
    return indexed


def _claude_peek_metadata(path: Path) -> tuple[str | None, str | None, datetime | None, bool]:
    """Read only header metadata fields from a Claude JSONL without storing message bodies."""
    sid: str | None = None
    project: str | None = None
    latest: datetime | None = None
    sidechain = False
    with path.open(encoding="utf-8", errors="replace") as stream:
        for count, line in enumerate(stream, 1):
            if count > 64:
                break
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                if not line.endswith("\n"):
                    break
                continue
            if not isinstance(row, dict):
                continue
            if row.get("isSidechain") is True:
                sidechain = True
                break
            if not sid and isinstance(row.get("sessionId"), str):
                sid = row["sessionId"]
            if not project and isinstance(row.get("cwd"), str) and row["cwd"]:
                project = row["cwd"]
            ts = row.get("timestamp")
            if ts is not None:
                try:
                    when = parse_time(ts)
                    if latest is None or when > latest:
                        latest = when
                except (ValueError, TypeError, OSError):
                    pass
            if sid and project:
                break
    return sid, project, latest, sidechain


def claude_inventory(home: Path) -> list[Session]:
    projects_dir = home / "projects"
    if not projects_dir.is_dir():
        return []
    history_meta = _claude_history_index(home)
    result: list[Session] = []
    for project_dir in sorted(projects_dir.iterdir()):
        if not project_dir.is_dir():
            continue
        index_meta: dict[str, dict[str, Any]] = {}
        index_file = project_dir / "sessions-index.json"
        if index_file.is_file():
            try:
                payload = json.loads(index_file.read_text(encoding="utf-8"))
                entries = payload.get("entries", []) if isinstance(payload, dict) else []
                for entry in entries:
                    if isinstance(entry, dict) and isinstance(entry.get("sessionId"), str):
                        index_meta[entry["sessionId"]] = entry
            except (OSError, json.JSONDecodeError):
                pass
        for transcript in sorted(project_dir.glob("*.jsonl")):
            if transcript.name.startswith("agent-"):
                continue
            sid = transcript.stem
            mtime = parse_time(transcript.stat().st_mtime)
            project: str | None = None
            updated = mtime
            meta = index_meta.get(sid)
            if meta is not None:
                if meta.get("isSidechain") is True:
                    continue
                if isinstance(meta.get("projectPath"), str) and meta["projectPath"]:
                    project = meta["projectPath"]
                if meta.get("modified"):
                    try:
                        updated = max(updated, parse_time(meta["modified"]))
                    except (ValueError, TypeError, OSError):
                        pass
            if not project and sid in history_meta:
                hist_project, hist_time = history_meta[sid]
                project = hist_project
                updated = max(updated, hist_time)
            if not project:
                peek_sid, peek_project, peek_time, sidechain = _claude_peek_metadata(transcript)
                if sidechain:
                    continue
                if peek_sid:
                    sid = peek_sid
                project = peek_project
                if peek_time is not None:
                    updated = max(updated, peek_time)
            if project:
                result.append(Session(sid, canonical_project(project), updated,
                                      "claude", transcript, "claude"))
    return result


def orca_agy_sessions_dirs(*, windows: bool | None = None, home: Path | None = None,
                           env: Mapping[str, str] | None = None) -> list[Path]:
    is_windows = os.name == "nt" if windows is None else windows
    base_home = Path.home() if home is None else home
    environ = os.environ if env is None else env
    candidates: list[Path] = []
    if is_windows:
        appdata = environ.get("APPDATA")
        if appdata:
            candidates.append(Path(appdata) / "orca/agy-sessions")
        candidates.append(base_home / "AppData/Roaming/orca/agy-sessions")
    else:
        candidates.append(base_home / "Library/Application Support/orca/agy-sessions")
        candidates.append(base_home / "Library/Application Support/Orca/agy-sessions")
    seen: set[Path] = set()
    result: list[Path] = []
    for path in candidates:
        if path.is_dir():
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                result.append(resolved)
    return result


def antigravity_roots(*, windows: bool | None = None, home: Path | None = None,
                      env: Mapping[str, str] | None = None) -> list[Path]:
    base_home = Path.home() if home is None else home
    environ = os.environ if env is None else env
    candidates: list[Path] = []
    configured_ag = environ.get("ANTIGRAVITY_HOME")
    if configured_ag:
        candidates.append(Path(configured_ag).expanduser())
    configured_gemini = environ.get("GEMINI_HOME")
    gemini_homes = [Path(configured_gemini).expanduser(), base_home / ".gemini"] if configured_gemini else [base_home / ".gemini"]
    for gemini_home in gemini_homes:
        candidates.append(gemini_home / "antigravity")
        candidates.append(gemini_home / "antigravity-cli")
    for agy_dir in orca_agy_sessions_dirs(windows=windows, home=home, env=env):
        for child in sorted(agy_dir.iterdir()):
            if child.is_dir():
                candidates.append(child)
    seen: set[Path] = set()
    result: list[Path] = []
    for path in candidates:
        if path.is_dir():
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                result.append(resolved)
    return result


def _is_scratch_workspace(path: str) -> bool:
    normalized = path.replace("\\", "/").casefold()
    return "/orca/chat-scratch/" in normalized or normalized.endswith("/orca/chat-scratch")


def _antigravity_workspace(raw_uris: str, *, windows: bool | None = None) -> str | None:
    if not raw_uris or not raw_uris.strip():
        return None
    uris: list[str] = []
    stripped = raw_uris.strip()
    if stripped.startswith("["):
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                uris = [item for item in parsed if isinstance(item, str)]
        except json.JSONDecodeError:
            uris = []
    else:
        uris = [part.strip() for part in stripped.splitlines() if part.strip()]
    for uri in uris:
        path = file_uri_to_path(uri, windows=windows) or (uri if is_absolute_project(uri, windows=windows) else None)
        if path and not _is_scratch_workspace(path):
            return path
    return None


def antigravity_inventory(root: Path, *, windows: bool | None = None) -> list[Session]:
    index = root / "conversation_summaries.db"
    if not index.is_file():
        return []
    result: list[Session] = []
    with closing(database(index)) as conn:
        try:
            rows = conn.execute("""
                SELECT conversation_id, workspace_uris, last_modified_time,
                       parent_conversation_id, nesting_depth
                FROM conversation_summaries
            """).fetchall()
        except sqlite3.Error:
            return []
    for cid, workspace_uris, updated_raw, parent_id, depth in rows:
        if not cid or parent_id or (depth is not None and int(depth) > 0):
            continue
        logs_dir = root / "brain" / cid / ".system_generated" / "logs"
        transcript = logs_dir / "transcript_full.jsonl"
        if not transcript.is_file():
            transcript = logs_dir / "transcript.jsonl"
        if not transcript.is_file():
            continue
        mtime = parse_time(transcript.stat().st_mtime)
        updated = mtime
        if updated_raw:
            try:
                updated = max(updated, parse_time(updated_raw))
            except (ValueError, TypeError, OSError):
                pass
        project = _antigravity_workspace(workspace_uris or "", windows=windows) or "antigravity:no-workspace"
        result.append(Session(cid, canonical_project(project, windows=windows), updated,
                              "antigravity", transcript, "antigravity"))
    return result


def inventory(catalog: Path | None) -> list[Session]:
    if catalog:
        rows = json.loads(catalog.read_text(encoding="utf-8"))
        return [Session(row["id"], row["project"], parse_time(row["updated"]),
                        "catalog", catalog.parent / row["file"], row["source"],
                        set(row.get("aliases", [])), row.get("automation", False))
                for row in rows]

    default_home = Path.home() / ".codex"
    configured_home = Path(os.environ.get("CODEX_HOME", default_home)).expanduser()
    orca = orca_db_path()
    codex_raw: list[Session] = []
    for home in {configured_home.resolve(), default_home.resolve()}:
        codex_raw.extend(codex_inventory(home))
    claude_raw: list[Session] = []
    for home in claude_homes():
        claude_raw.extend(claude_inventory(home))
    ag_raw: list[Session] = []
    for root in antigravity_roots():
        ag_raw.extend(antigravity_inventory(root))
    native = dedupe_sessions(codex_raw + claude_raw + ag_raw)
    return native + (orca_inventory(orca, native) if orca.is_file() else [])


def codex_inventory(home: Path) -> list[Session]:
    index = home / "state_5.sqlite"
    if not index.is_file():
        return []
    result = []
    with closing(database(index)) as conn:
        rows = conn.execute("""
            SELECT id, cwd, updated_at, rollout_path, thread_source, history_mode
            FROM threads WHERE archived=0 AND attached_thread_parent_id IS NULL
            AND (thread_source IN ('user', 'automation') OR
                 (thread_source IS NULL AND source IN ('cli', 'vscode', 'app-server')))
        """)
        for sid, project, updated, rollout, source, mode in rows:
            history = home / "thread_history_1.sqlite"
            uses_history = mode == "paginated" and history.is_file()
            if uses_history or Path(rollout).is_file():
                result.append(Session(sid, canonical_project(project), parse_time(updated),
                                      "codex-db" if uses_history else "codex-rollout",
                                      history if uses_history else Path(rollout),
                                      "codex", automation=source == "automation"))
    return result


def _strip_win_verbatim_prefix(value: str) -> str:
    if value.startswith("\\\\?\\UNC\\"):
        return "\\\\" + value[8:]
    if value.startswith("\\\\?\\"):
        return value[4:]
    return value


def canonical_project(value: str, *, windows: bool | None = None) -> str:
    is_windows = os.name == "nt" if windows is None else windows
    if is_windows:
        normalized = _strip_win_verbatim_prefix(value)
        if windows and os.name != "nt":
            return normalized
        path = Path(normalized).expanduser()
        resolved = str(path.resolve()) if path.is_absolute() else normalized
        return _strip_win_verbatim_prefix(resolved)
    return str(Path(value).expanduser().resolve()) if value.startswith(("/", "~")) else value


def orca_inventory(path: Path, native_sessions: list[Session]) -> list[Session]:
    by_provider_id = {(session.origin, session.id): session for session in native_sessions}
    result = []
    with closing(database(path)) as conn:
        rows = conn.execute("""
            SELECT r.session_id, r.adopted_native_id,
                   json_extract(r.record_json,'$.provider'),
                   json_extract(r.record_json,'$.launchDirectory'),
                   json_extract(r.record_json,'$.location.workspaceId'),
                   json_extract(r.record_json,'$.updatedAt'),
                   b.session_id IS NOT NULL
            FROM agent_session_records r
            LEFT JOIN agent_session_background b ON b.session_id=r.session_id
        """)
        for sid, native, provider, directory, workspace, updated, automation in rows:
            canonical = by_provider_id.get((provider, native)) if provider in NATIVE_PROVIDERS and native else None
            project = directory or (workspace.split("::", 1)[-1] if workspace else None)
            if canonical:
                canonical.aliases.update({sid, f"orca_session_id:{sid}"})
                canonical.automation |= bool(automation)
                if project and is_absolute_project(project) and not is_absolute_project(canonical.project):
                    canonical.project = canonical_project(project)
                elif not project or not is_absolute_project(project):
                    project = canonical.project
            if project and updated:
                session_id = native if provider in NATIVE_PROVIDERS and native else sid
                result.append(Session(session_id, canonical_project(project), parse_time(updated), "orca",
                                      path, sid, {sid, f"orca_session_id:{sid}"}, bool(automation)))
    return result


def messages(session: Session) -> Iterator[dict[str, Any]]:
    if session.source == "catalog":
        with session.file.open(encoding="utf-8") as transcript:
            for line in transcript:
                row = json.loads(line)
                yield row
    elif session.source == "codex-db":
        with closing(database(session.file)) as conn:
            for item_id, timestamp, kind, turn, payload in conn.execute("""
                SELECT item_id, created_at_ms, item_type, turn_id, item_json
                FROM thread_items WHERE thread_id=? AND item_type IN ('userMessage','agentMessage')
                ORDER BY rollout_ordinal
            """, (session.id,)):
                item = json.loads(payload)
                if kind == "userMessage":
                    yield {"id": item_id, "time": timestamp, "role": "user",
                           "text": text_blocks(item.get("content", [])), "client_id": item.get("clientId")}
                elif item.get("phase") not in {"commentary", "analysis"} and item.get("text"):
                    yield {"id": item_id, "time": timestamp, "role": "assistant",
                           "turn": turn, "text": item["text"]}
    elif session.source == "codex-rollout":
        with session.file.open(encoding="utf-8") as transcript:
            for ordinal, line in enumerate(transcript, 1):
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    if not line.endswith("\n"):
                        break
                    raise
                item = row.get("payload", {})
                if row.get("type") != "response_item" or item.get("type") != "message":
                    continue
                if item.get("phase") in {"commentary", "analysis"}:
                    continue
                yield {"id": item.get("id") or str(ordinal), "time": row["timestamp"],
                       "role": item["role"], "text": text_blocks(item.get("content", []))}
    elif session.source == "claude":
        with session.file.open(encoding="utf-8", errors="replace") as transcript:
            for ordinal, line in enumerate(transcript, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    if not line.endswith("\n"):
                        break
                    raise
                if not isinstance(row, dict) or row.get("isSidechain") or row.get("isMeta"):
                    continue
                role = row.get("type")
                if role not in {"user", "assistant"}:
                    continue
                message = row.get("message")
                if not isinstance(message, dict):
                    continue
                content = message.get("content")
                if isinstance(content, str):
                    text = content
                elif isinstance(content, list):
                    text = text_blocks([b for b in content if isinstance(b, dict)])
                else:
                    continue
                if not text.strip():
                    continue
                timestamp = row.get("timestamp") or session.updated.isoformat()
                yield {"id": str(row.get("uuid") or ordinal), "time": timestamp,
                       "role": role, "text": text}
    elif session.source == "antigravity":
        with session.file.open(encoding="utf-8", errors="replace") as transcript:
            for ordinal, line in enumerate(transcript, 1):
                if not line.strip():
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    if not line.endswith("\n"):
                        break
                    raise
                if not isinstance(row, dict):
                    continue
                step_type = row.get("type")
                source = row.get("source")
                content = row.get("content")
                if not isinstance(content, str) or not content.strip():
                    continue
                step_index = row.get("step_index")
                msg_id = f"step-{step_index}" if step_index is not None else str(ordinal)
                timestamp = row.get("created_at") or session.updated.isoformat()
                if step_type == "USER_INPUT" and source == "USER_EXPLICIT":
                    yield {"id": msg_id, "time": timestamp, "role": "user", "text": content}
                elif step_type == "PLANNER_RESPONSE" and source == "MODEL":
                    aliases = [str(row["response_id"])] if row.get("response_id") else []
                    yield {"id": msg_id, "aliases": aliases, "time": timestamp,
                           "role": "assistant", "text": content}
    else:
        with closing(database(session.file)) as conn:
            for item_id, provider_id, role, turn, payload in conn.execute("""
                SELECT item_id, legacy_provider_item_key, message_role, codex_turn_id, payload_json
                FROM journal_items
                WHERE session_id=? AND hidden=0 AND root=1 AND command_entry=0
                      AND kind='message' AND message_role IN ('user','assistant')
                ORDER BY ordinal
            """, (session.origin,)):
                item = json.loads(payload)
                client_id = item_id.rsplit(":", 1)[-1] if role == "user" and ":" in item_id else None
                provider_aliases = _orca_provider_aliases(item_id, provider_id)
                yield {"id": provider_id or item_id, "journal_id": item_id, "client_id": client_id,
                       "aliases": provider_aliases, "time": item["observedAt"], "role": role,
                       "turn": turn, "text": text_blocks(item["body"].get("blocks", []))}
