import json
import re
from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

from .sources import AUTOMATION_MARKER, Session, inventory, messages, parse_time, redact
from .store import Invalid

INTERNAL_PREFIXES = (
    "<environment_context>",
    "<codex_internal_context>",
    "# AGENTS.md instructions",
    "<command-name>",
    "<local-command-stdout>",
    "<local-command-caveat>",
    "<system-reminder>",
)
ORCA_PAIR_WINDOW_SECONDS = 300.0


def digest(*values: str) -> str:
    return sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()[:32]


def project_allowed(state: dict[str, Any], project: str) -> bool:
    record = state["projects"].get(project, {})
    return record.get("kind") == "personal" or (
        record.get("kind") == "work" and bool(record.get("allow")))


def sources_allowed(state: dict[str, Any], projects: list[str], session_id: str) -> bool:
    # Aliases can locate a source, but only its approved original ID grants access.
    granted = session_id in state.get("session_grants", {})
    return all(state["projects"].get(project, {}).get("kind") != "excluded"
               and (granted or project_allowed(state, project)) for project in projects)


def evidence_allowed(state: dict[str, Any], record: dict[str, Any]) -> bool:
    projects = record.get("projects", [record["project"]])
    if any(state["projects"].get(project, {}).get("kind") == "excluded" for project in projects):
        return False
    if sources_allowed(state, projects, record["session"]):
        return True
    return record.get("key") in state.get("migrated_evidence", ())


def permitted(state: dict[str, Any], session: Session) -> bool:
    identities = {session.id, *session.aliases}
    return not identities.intersection(state["excluded"]) and sources_allowed(state, [session.project], session.id)


def permitted_groups(state: dict[str, Any], catalog: Path | None) -> list[list[Session]]:
    groups: dict[str, list[Session]] = {}
    for session in inventory(catalog):
        groups.setdefault(session.id, []).append(session)
    return [group for group in groups.values() if all(permitted(state, source) for source in group)]


def discover(state: dict[str, Any], catalog: Path | None) -> list[dict[str, Any]]:
    projects: dict[str, set[str]] = {}
    for session in inventory(catalog):
        projects.setdefault(session.project, set()).add(session.id)
    return [{"project": project, "classification": state["projects"].get(project),
             "sessions": len(sessions)} for project, sessions in sorted(projects.items())]


def preview(state: dict[str, Any], catalog: Path | None, *, days: int | None = None,
            since: str | None = None, only: str | None = None, limit: int | None = None,
            immediate: bool = False, recent: bool = False) -> dict[str, Any]:
    if state["paused"]:
        return {"paused": True, "sessions": []}
    if recent:
        limit = min(limit or 5, 5)
    groups = permitted_groups(state, catalog)

    since = since or (state["collection_since"] if not catalog and not only and not recent else None)
    start = parse_time(since) if since else None
    if days is not None:
        start = datetime.now().astimezone() - timedelta(days=days)
    if not catalog and start is None and not only and not recent:
        raise Invalid("先用 --recent、--days、--since 或 --session 指定导入范围")
    result: list[dict[str, Any]] = []
    blocked = set(state["blocked_messages"])
    processed = set(state["processed"])
    candidates = sorted(groups, key=lambda group: max(s.updated for s in group),
                        reverse=True)
    for group in candidates:
        identity = {value for session in group for value in (session.id, *session.aliases)}
        if only and only not in identity:
            continue
        if start and max(s.updated for s in group) < start:
            continue
        ordered = []
        for item in coalesce(group, identity, start):
            keys = set(item["source_keys"])
            if not keys & blocked:
                item["key"] = min(keys & processed, default=item["key"])
                ordered.append(item)
        ordered.sort(key=lambda row: row["time"])
        positions = [i for i, m in enumerate(ordered) if m["key"] not in processed and
                     (not immediate or m["role"] == "user")]
        selected = positions[-1:] if immediate else positions[:32]
        if selected:
            # Include adjacent discussion for attribution without replaying the whole session.
            context = ordered[max(0, selected[0] - 8):selected[-1] + 1]
            result.append({"id": group[0].id, "project": group[0].project,
                           "pending": [ordered[i]["key"] for i in selected], "messages": context})
        if limit is not None and len(result) >= limit:
            break
    return collected(result)


def collected(sessions: list[dict[str, Any]]) -> dict[str, Any]:
    snapshot = digest(json.dumps(sessions, ensure_ascii=False, sort_keys=True))
    return {"paused": False, "sessions": sessions, "snapshot": snapshot}


def coalesce(group: list[Session], identities: set[str],
             start: datetime | None) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    positions: dict[str, int] = {}
    native_prose: dict[tuple[str, str], list[int]] = defaultdict(list)
    native_by_content: dict[tuple[str, str], list[tuple[datetime, int]]] = defaultdict(list)
    projects = sorted({session.project for session in group})
    automation = any(session.automation for session in group)
    for session in sorted(group, key=lambda item: item.source == "orca"):
        mirrored: set[int] = set()
        for row in messages(session):
            role = row["role"]
            if role not in {"user", "assistant"} or row.get("generated") or not row.get("text"):
                continue
            source = row["text"].strip()
            if role == "user" and source.partition("\n")[0] == AUTOMATION_MARKER:
                automation = True
                continue
            if automation and (role == "assistant" or AUTOMATION_MARKER in source):
                continue
            time = parse_time(row["time"])
            if start and time < start:
                continue
            if not source or source.startswith(INTERNAL_PREFIXES):
                continue
            text = redact(source)
            if not re.sub(r"[\s\W_]+", "", text.replace("[凭证已过滤]", "")):
                continue
            message_id = str(row["id"])
            aliases = {message_id}
            if row.get("journal_id"):
                aliases.add(row["journal_id"])
            if row.get("client_id"):
                aliases.add(f"client:{row['client_id']}")
            for extra in row.get("aliases") or ():
                if extra:
                    aliases.add(str(extra))
            keys = {digest(sid, alias, role) for sid in identities for alias in aliases}
            position = min((positions[key] for key in keys if key in positions), default=None)
            content_digest = digest(source)
            proof = (row["turn"], content_digest) if role == "assistant" and row.get("turn") else None
            if position is None and proof and session.source == "orca":
                # A journal prose row has an ordinal, not the Codex provider's item ID.
                # Pair exact prose only within a shared turn, once per journal.
                position = next((i for i in native_prose.get(proof, []) if i not in mirrored), None)
            if position is None and session.source == "orca":
                # Claude and Antigravity Orca journals assign synthetic IDs to user turns.
                # Pair exact role+prose within a bounded window, once per journal.
                position = next(
                    (i for native_time, i in native_by_content.get((role, content_digest), [])
                     if i not in mirrored
                     and abs((time - native_time).total_seconds()) <= ORCA_PAIR_WINDOW_SECONDS),
                    None,
                )
            if position is None:
                position = len(records)
                records.append({"key": digest(session.id, message_id, role), "message": message_id,
                                "role": role, "time": time.isoformat(), "text": text,
                                "session": session.id, "identities": sorted(identities),
                                "project": session.project, "projects": projects,
                                "source": session.source, "origin": session.origin, "source_keys": []})
                if proof and session.source == "codex-db":
                    native_prose[proof].append(position)
                if session.source != "orca":
                    native_by_content[(role, content_digest)].append((time, position))
            for key in keys:
                positions[key] = position
            records[position]["source_keys"] = sorted(set(records[position]["source_keys"]) | keys)
            mirrored.add(position)
    return [row for row in records if not automation or row["role"] == "user"]
