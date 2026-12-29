"""Read metadata first. Open a transcript only after filtering its canonical identity."""
import json
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

AUTOMATION_MARKER = "PERSONAL_CONTEXT_AUTOMATION"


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


def parse_time(value: str | int) -> datetime:
    if isinstance(value, int):
        return datetime.fromtimestamp(value / 1000 if value > 10**11 else value).astimezone()
    return datetime.fromisoformat(value).astimezone()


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


def inventory(catalog: Path | None) -> list[Session]:
    if catalog:
        rows = json.loads(catalog.read_text(encoding="utf-8"))
        return [Session(row["id"], row["project"], parse_time(row["updated"]),
                        "catalog", catalog.parent / row["file"], row["source"],
                        set(row.get("aliases", [])), row.get("automation", False))
                for row in rows]

    default_home = Path.home() / ".codex"
    configured_home = Path(os.environ.get("CODEX_HOME", default_home)).expanduser()
    orca = Path.home() / "Library/Application Support/Orca/agent-session-domain.db"
    result = {}
    for home in {configured_home.resolve(), default_home.resolve()}:
        for session in codex_inventory(home):
            existing = result.get(session.id)
            if not existing or session.updated > existing.updated:
                result[session.id] = session
    codex = list(result.values())
    return codex + (orca_inventory(orca, codex) if orca.is_file() else [])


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


def canonical_project(value: str) -> str:
    return str(Path(value).expanduser().resolve()) if value.startswith(("/", "~")) else value


def orca_inventory(path: Path, codex: list[Session]) -> list[Session]:
    by_id = {session.id: session for session in codex}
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
            canonical = by_id.get(native) if provider == "codex" else None
            project = directory or (workspace.split("::", 1)[-1] if workspace else None)
            if canonical:
                canonical.aliases.update({sid, f"orca_session_id:{sid}"})
                canonical.automation |= bool(automation)
                if not project or not project.startswith(("/", "~")):
                    project = canonical.project
            if project and updated:
                result.append(Session(native if provider == "codex" and native else sid,
                                      canonical_project(project), parse_time(updated), "orca",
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
                yield {"id": provider_id or item_id, "journal_id": item_id, "client_id": client_id,
                       "time": item["observedAt"], "role": role, "turn": turn,
                       "text": text_blocks(item["body"].get("blocks", []))}
