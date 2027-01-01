import re
import shutil
import subprocess
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from .collection import digest, evidence_allowed
from .sources import parse_time, redact
from .store import Invalid, Store, read_json

KIND_NAMES = {"fact": "事实", "preference": "偏好", "goal": "目标", "decision": "决策",
              "view": "观点", "question": "问题", "idea": "灵感", "pattern": "行为模式"}
DIMENSIONS = ("身份与经历", "价值观与偏好", "知识与能力", "思维与决策", "目标与状态", "关系与资源")
DIMENSION_ALIASES = {
    "identity": "身份与经历",
    "Identity & Experience": "身份与经历",
    "values": "价值观与偏好",
    "Values & Preferences": "价值观与偏好",
    "capabilities": "知识与能力",
    "Knowledge & Capabilities": "知识与能力",
    "thinking": "思维与决策",
    "Thinking & Decisions": "思维与决策",
    "goals": "目标与状态",
    "Goals & Status": "目标与状态",
    "relationships": "关系与资源",
    "Relationships & Resources": "关系与资源",
}


def clean(value: str, limit: int = 4000) -> str:
    if not isinstance(value, str) or len(value) > limit:
        raise Invalid("文本字段格式或长度无效")
    return redact(value.strip())


def required_text(candidate: dict[str, Any], field: str, limit: int = 4000) -> str:
    value = clean(candidate[field], limit)
    if not value:
        raise Invalid("缺少必填文本字段")
    return value


def markdown_text(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]<>#|])", r"\\\1", value)


def day(value: str) -> str:
    return parse_time(value).date().isoformat()


def memory_sort(memory: dict[str, Any]) -> tuple[str, str]:
    return parse_time(memory["time"]).isoformat(), memory["id"]


def active(memory: dict[str, Any]) -> bool:
    expiry = memory["until"]
    return (memory["status"] == "active"
            and (not expiry or date.fromisoformat(expiry) >= date.today()))


def current_memories(state: dict[str, Any], visible: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    current: dict[tuple[str, ...], dict[str, Any]] = {}
    for record in sorted(visible.values(), key=memory_sort, reverse=True):
        if record["attribution"] in {"user", "adopted"}:
            key = (record["topic"], record["kind"], record["scope"])
            if record["kind"] == "问题":
                key += (record["project"],)
            current.setdefault(key, record)
    return [record for record in current.values() if record["id"] not in state["corrections"]]


def visible_memories(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {key: record for key, record in state["memories"].items()
            if all(evidence_allowed(state, state["evidence"][ref])
                   for ref in record["evidence"])}


def visible_insights(state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    visible = visible_memories(state)
    return {key: insight for key, insight in state["insights"].items()
            if set(insight["references"]) <= visible.keys()
            and not any(m in state["corrections"] for m in insight["references"])}


def apply_memories(state: dict[str, Any], batch: dict[str, Any],
                   proposal: dict[str, Any], *, immediate: bool) -> dict[str, Any]:
    if state["paused"]:
        return {"paused": True, "memories": [], "processed": 0}
    pending = {key for session in batch["sessions"] for key in session["pending"]}
    incoming = {message["key"]: message for session in batch["sessions"] for message in session["messages"]}
    scanned = set(proposal["scanned"])
    if proposal.get("snapshot") != batch["snapshot"] or not scanned <= pending:
        raise Invalid("待处理发言已变化或失去授权，请重新预览")
    evidence = {**state["evidence"], **incoming}
    blocked = set(state["blocked_messages"])
    updated: list[str] = []
    for candidate in proposal.get("memories", []):
        raw_kind = required_text(candidate, "kind", 32)
        kind = KIND_NAMES.get(raw_kind, raw_kind)
        attribution = candidate.get("attribution", "user")
        refs = list(dict.fromkeys(candidate["evidence"]))
        if kind not in KIND_NAMES.values() or attribution not in {"user", "adopted", "background", "inference"}:
            raise Invalid("记忆类型或发言归属无效")
        if not refs or not set(refs) <= evidence.keys() - blocked:
            raise Invalid("记忆缺少可用原始依据")
        if any(not evidence_allowed(state, evidence[ref]) for ref in refs):
            raise Invalid("记忆包含未获准的项目依据")
        if any(evidence[ref]["session"] in state["excluded"] and ref not in state["evidence"]
               for ref in refs):
            raise Invalid("记忆包含已排除的会话")
        user_refs = [ref for ref in refs if evidence[ref]["role"] == "user"]
        assistant_refs = [ref for ref in refs if evidence[ref]["role"] == "assistant"]
        eligible = user_refs if attribution in {"user", "adopted"} else refs
        fresh = scanned.intersection(eligible)
        if not fresh or (attribution == "adopted" and not assistant_refs):
            raise Invalid("写入必须有本批次的新依据，明确采纳还需要助手原建议")
        if attribution == "user" and assistant_refs:
            raise Invalid("本人陈述只引用本人发言，明确采纳请另标来源")
        topic = required_text(candidate, "topic", 160)
        title = required_text(candidate, "title", 160)
        summary = required_text(candidate, "summary", 1200)
        raw_dimension = candidate.get("dimension")
        dimension = (DIMENSION_ALIASES.get(raw_dimension, raw_dimension)
                     if isinstance(raw_dimension, str) else raw_dimension)
        if dimension and dimension not in DIMENSIONS:
            raise Invalid("画像维度无效")
        if attribution in {"background", "inference"} and (dimension or immediate):
            raise Invalid("讨论背景和待验证的推断不能更新画像或作为即时记忆")
        if candidate.get("deep_trait") and (
                not candidate.get("confirmed") or attribution not in {"user", "adopted"}):
            raise Invalid("深层价值观与人格判断需要本人明确确认")
        status = candidate.get("status", "active")
        if status not in {"active", "archived", "stale"}:
            raise Invalid("记忆状态无效")
        until = candidate.get("until")
        if until:
            date.fromisoformat(until)
        primary = max(fresh, key=lambda ref: (evidence[ref]["time"], ref))
        identity = digest(primary, kind, topic.casefold(), attribution, title)
        if identity in state["corrections"]:
            continue
        refs = sorted(refs, key=lambda ref: (evidence[ref]["time"], ref))
        event = evidence[primary]
        excerpts = {}
        for ref, raw in candidate.get("quotes", {}).items():
            quotation = clean(raw, 2000)
            start = evidence[ref]["text"].find(quotation) if ref in refs else -1
            if not quotation or start < 0:
                raise Invalid("引用必须逐字出现在对应获准发言中")
            excerpts[ref] = [start, start + len(quotation), quotation]
        independent = set(candidate.get("independent_evidence", []))
        if independent and (attribution != "user" or not independent <= set(user_refs)):
            raise Invalid("独立证据必须是能单独支撑同一结论的本人陈述")
        state["evidence"].update({ref: evidence[ref] for ref in refs})
        state["memories"][identity] = {
            "id": identity, "topic": topic, "title": title, "summary": summary,
            "time": event["time"], "project": event["project"], "kind": kind,
            "attribution": attribution, "evidence": refs, "excerpts": excerpts,
            "independent_evidence": sorted(independent),
            "reason": clean(candidate.get("reason", "")), "context": clean(candidate.get("context", "")),
            "scope": clean(candidate.get("scope", ""), 160), "until": until, "status": status,
            "dimension": dimension, "detail": bool(candidate.get("detail")),
            "tags": [clean(tag, 50) for tag in candidate.get("tags", [])][:12],
        }
        updated.append(identity)
    state["processed"] = sorted(set(state["processed"]) | scanned)
    state["seen_sessions"] = sorted(set(state["seen_sessions"]) |
                                    {incoming[ref]["session"] for ref in scanned})
    return {"paused": False, "memories": updated, "processed": len(scanned)}


def invalidate(state: dict[str, Any], memory_ids: set[str]) -> None:
    state["insights"] = {key: insight for key, insight in state["insights"].items()
                         if not memory_ids.intersection(insight["references"])}
    state["reports"] = {key: report for key, report in state["reports"].items()
                        if not memory_ids.intersection(report["references"])}
    for key, entry in list(state["reminders"].items()):
        if key in memory_ids:
            del state["reminders"][key]
        elif memory_ids.intersection(entry.get("references", [])):
            for field in ("references", "replies", "seen_evidence", "valuable"):
                entry.pop(field, None)


def source_deletion(state: dict[str, Any], mid: str) -> dict[str, list[list[int]] | None]:
    record = state["memories"][mid]
    refs = set(record["evidence"]) | set(state["corrections"].get(mid, {}).get("evidence", []))
    spans: dict[str, list[list[int]] | None] = {}
    for ref in refs:
        scope = record.get("excerpts", {}).get(ref)
        for key in {ref, *state["evidence"][ref].get("source_keys", [])}:
            spans[key] = [scope[:2]] if scope else None
    return spans


def merge_spans(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    merged = dict(first)
    for ref, spans in second.items():
        if ref not in merged:
            merged[ref] = spans
        elif merged[ref] is None or spans is None:
            merged[ref] = None
        else:
            merged[ref] = [list(pair) for pair in sorted({tuple(p) for p in merged[ref] + spans})]
    return merged


def erased_excerpt(record: dict[str, Any], ref: str, erased: dict[str, Any]) -> bool:
    if ref not in erased:
        return False
    span = record.get("excerpts", {}).get(ref)
    ranges = erased[ref]
    return not span or ranges is None or any(start < span[1] and end > span[0] for start, end in ranges)


def purge(state: dict[str, Any], erased: dict[str, Any], deleted: set[str]) -> None:
    """Drop affected content, preserving disjoint excerpts and explicit independent support."""
    blocked = set(erased)
    removed = set(deleted)
    changed = set()
    for mid, record in state["memories"].items():
        if mid in removed:
            continue
        remaining = [ref for ref in record["evidence"] if not erased_excerpt(record, ref, erased)]
        if len(remaining) == len(record["evidence"]):
            continue
        if not set(record.get("independent_evidence", [])) & set(remaining):
            removed.add(mid)
            continue
        record["evidence"] = remaining
        record["excerpts"] = {k: v for k, v in record.get("excerpts", {}).items() if k in remaining}
        record["independent_evidence"] = sorted(set(record["independent_evidence"]) & set(remaining))
        record["context"] = ""
        record["reason"] = ""
        record["tags"] = []
        changed.add(mid)

    for mid in removed:
        state["memories"].pop(mid, None)
        state["corrections"].pop(mid, None)
    invalidate(state, changed | removed)
    for correction in state["corrections"].values():
        if blocked.intersection(correction["evidence"]):
            correction.update(note="", evidence=[])
    for entry in state["reminders"].values():
        for field in ("valuable", "stopped", "archived"):
            if entry.get(field) in blocked:
                entry[field] = True
    used = {ref for record in state["memories"].values() for ref in record["evidence"]}
    for key in blocked:
        if key in used and key in state["evidence"]:
            state["evidence"][key]["text"] = ""
        else:
            state["evidence"].pop(key, None)
    state["processed"] = sorted(set(state["processed"]) - blocked)
    if "migrated_evidence" in state:
        kept_migrated = set(state["migrated_evidence"]) - (blocked - used)
        if kept_migrated:
            state["migrated_evidence"] = sorted(kept_migrated)
        else:
            state.pop("migrated_evidence", None)
    state["blocked_messages"] = sorted(set(state["blocked_messages"]) | blocked)
    state["erased_spans"] = merge_spans(state.get("erased_spans", {}), erased)
    state["deleted_memories"] = sorted(set(state.get("deleted_memories", [])) | removed)


def erased_sources(state: dict[str, Any]) -> dict[str, Any]:
    saved = state.get("erased_spans", {})
    return {ref: saved.get(ref) for ref in set(state["blocked_messages"]) | set(saved)}


def scrub_backups(store: Store, state: dict[str, Any]) -> None:
    erased = erased_sources(state)
    deleted = set(state.get("deleted_memories", []))
    if erased or deleted:
        for path in store.backup_dir.glob("*.json"):
            snapshot = read_json(path)
            restored = erased_sources(snapshot)
            if merge_spans(restored, erased) != restored or not deleted <= set(snapshot.get("deleted_memories", [])):
                purge(snapshot, erased, deleted)
                store.backup(snapshot, path.stem)


def excluded_sessions(state: dict[str, Any], excluded: set[str]) -> set[str]:
    found = set(excluded)
    for entry in state["evidence"].values():
        identities = {entry["session"], *entry.get("identities", [])}
        if entry.get("source") == "orca":
            identities.update({entry["origin"], f"orca_session_id:{entry['origin']}"})
        if identities.intersection(excluded):
            found.add(entry["session"])
    return found


def restore(state: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    erased = merge_spans(erased_sources(state), erased_sources(snapshot))
    excluded = excluded_sessions(snapshot, set(state["excluded"]))
    # Old backups cannot add evidence from a currently excluded or unauthorized source.
    unavailable = {
        ref for ref, entry in snapshot["evidence"].items()
        if ref not in state["evidence"] and (
            entry["session"] in excluded or not evidence_allowed(state, entry))
    }
    deleted = set(state.get("deleted_memories", [])) | set(snapshot.get("deleted_memories", []))
    purge(snapshot, erased, deleted)
    purge(snapshot, dict.fromkeys(unavailable), set())
    snapshot["blocked_messages"] = sorted(erased)
    snapshot["erased_spans"] = erased
    snapshot["deleted_memories"] = sorted(deleted)
    for key in ("projects", "excluded", "paused", "stage", "collection_since"):
        snapshot[key] = state[key]
    if "lang" in state:
        snapshot["lang"] = state["lang"]
    else:
        snapshot.pop("lang", None)
    snapshot["session_grants"] = state.get("session_grants", {})
    if "migrated_evidence" in state:
        used = {ref for record in snapshot["memories"].values() for ref in record["evidence"]}
        kept = set(state["migrated_evidence"]) - (set(erased) - used)
        if kept:
            snapshot["migrated_evidence"] = sorted(kept)
        else:
            snapshot.pop("migrated_evidence", None)
    else:
        snapshot.pop("migrated_evidence", None)
    snapshot["excluded"] = sorted(excluded)
    for mid, correction in state["corrections"].items():
        if mid in snapshot["memories"]:
            snapshot["corrections"][mid] = correction
            for ref in correction["evidence"]:
                if ref in state["evidence"]:
                    snapshot["evidence"][ref] = state["evidence"][ref]
    invalidate(snapshot, set(snapshot["corrections"]))
    return snapshot


def build_read(store: Store, state: dict[str, Any], target: str) -> dict[str, Any]:
    if state["paused"]:
        return {"paused": True}
    from .render import memory_path

    visible = visible_memories(state)
    if target == "index":
        path = Path("INDEX.md")
    elif target == "profile":
        path = Path("profile/INDEX.md")
    elif re.fullmatch(r"profile:(identity|values|capabilities|thinking|goals|relationships)", target):
        path = Path("profile") / (target.removeprefix("profile:") + ".md")
    elif re.fullmatch(r"focus:(projects|questions|ideas)", target):
        path = Path("focus") / (target.removeprefix("focus:") + ".md")
    elif target.startswith("topic:") and re.fullmatch(r"topic:[a-f0-9]{32}", target):
        path = Path("profile/topics") / (target.removeprefix("topic:") + ".md")
        if not (store.current / path).is_file():
            raise Invalid("找不到可读取的认知摘要")
    elif target in visible:
        path = Path(memory_path(visible[target]))
    elif target in visible_insights(state):
        path = Path("insights") / f"{target}.md"
    elif target in state["reports"] and set(state["reports"][target]["references"]) <= visible.keys():
        path = Path("reviews") / f"{target}.md"
    else:
        raise Invalid("找不到可读取的记忆或报告")
    if not (store.current / path).is_file():
        raise Invalid("找不到可读取的记忆或报告")
    markdown = (store.current / path).read_text(encoding="utf-8")
    if target in visible and path.parts[:2] == ("memory", "daily"):
        from .render import memory_markdown
        markdown = memory_markdown(state, visible[target], visible)
    return {"paused": False, "path": path.as_posix(), "markdown": markdown}


def search(store: Store, state: dict[str, Any], terms: list[str], *, historical: bool) -> dict[str, Any]:
    if state["paused"]:
        return {"paused": True, "results": []}
    from .render import memory_path

    patterns = sorted({redact(term.strip()) for term in terms if term.strip()})
    if not patterns:
        raise Invalid("请提供至少一个搜索词")
    visible = visible_memories(state)
    root = store.current
    paths: dict[str, list[str]] = defaultdict(list)
    for mid, memory in visible.items():
        if historical or mid not in state["corrections"]:
            paths[memory_path(memory)].append(mid)
    if not paths:
        return {"paused": False, "results": []}
    search_dirs = [p for p in ("memory", "insights/hypotheses") if (root / p).is_dir()]
    if not search_dirs:
        return {"paused": False, "results": []}
    matched_paths: list[str] = []
    if shutil.which("rg"):
        matches = subprocess.run(
            ["rg", "--files-with-matches", "--color=never", "--fixed-strings", "--ignore-case",
             "--no-ignore", "--no-config", "--hidden", *[flag for term in patterns for flag in ("-e", term)],
             "--", *search_dirs],
            cwd=root, text=True, encoding="utf-8", capture_output=True, check=False,
        )
        if matches.returncode not in {0, 1}:
            raise Invalid("Markdown 检索失败")
        matched_paths = [line.replace("\\", "/") for line in matches.stdout.splitlines()]
    else:
        needles = [term.casefold() for term in patterns]
        for folder in search_dirs:
            for file in (root / folder).rglob("*"):
                if not file.is_file():
                    continue
                content = file.read_text(encoding="utf-8").casefold()
                if any(needle in content for needle in needles):
                    matched_paths.append(file.relative_to(root).as_posix())
    ids = [mid for path in matched_paths for mid in paths.get(path, [])]
    current = {m["id"] for m in current_memories(state, visible) if active(m)}
    # Daily files group several entries. Filter each entry by its own searchable contents.
    from .render import memory_markdown
    keywords = {term.casefold() for term in patterns}
    entries = []
    for mid in set(ids):
        memory = visible[mid]
        rendered = memory_markdown(state, memory, visible).casefold()
        hits = {term for term in keywords if term in rendered}
        if not hits:
            continue
        subject = "\n".join((memory["title"], memory["summary"], memory["topic"], *memory["tags"])).casefold()
        direct_matches = sum(term in subject for term in hits)
        relevance = (bool(direct_matches), mid in current, direct_matches, len(hits), memory_sort(memory))
        entry = {"id": mid, "title": memory["title"], "path": memory_path(memory),
                 "status": "corrected" if mid in state["corrections"] else
                 (memory["status"] if active(memory) else "historical"),
                 "attribution": memory["attribution"]}
        entries.append((relevance, entry))
    entries.sort(key=lambda item: item[0], reverse=True)
    return {"paused": False, "results": [entry for _, entry in entries[:30]]}


def evidence_quote(record: dict[str, Any], source: dict[str, Any]) -> str:
    excerpt = record.get("excerpts", {}).get(source["key"])
    return excerpt[2] if excerpt else source["text"]


def reflection_inputs(state: dict[str, Any], days: int) -> dict[str, Any]:
    if state["paused"]:
        return {"paused": True, "memories": [], "insights": []}
    cutoff = date.today() - timedelta(days=days - 1)
    visible = visible_memories(state)
    return {"paused": False, "memories": [
        memory | {"evidence": [
            state["evidence"][ref] | {"text": evidence_quote(memory, state["evidence"][ref])}
            for ref in memory["evidence"]
        ]}
        for mid, memory in visible.items()
        if mid not in state["corrections"]
        and (date.fromisoformat(day(memory["time"])) >= cutoff
             or (memory["kind"] == "问题" and active(memory)))
    ], "insights": list(visible_insights(state).values())}
