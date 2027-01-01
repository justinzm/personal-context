from datetime import date
from typing import Any

from .collection import digest
from .memory import (
    active,
    clean,
    current_memories,
    invalidate,
    required_text,
    visible_memories,
)
from .store import Invalid, state_lang

CATEGORIES = {"历史经验", "目标关联", "问题匹配", "跨项目复用", "认知冲突", "行为模式"}
CATEGORY_ALIASES = {
    "past_experience": "历史经验",
    "history": "历史经验",
    "Past Experience": "历史经验",
    "goal_alignment": "目标关联",
    "Goal Alignment": "目标关联",
    "question_match": "问题匹配",
    "Question Match": "问题匹配",
    "cross_project": "跨项目复用",
    "Cross-Project Reuse": "跨项目复用",
    "cognitive_conflict": "认知冲突",
    "Cognitive Conflict": "认知冲突",
    "behavior_pattern": "行为模式",
    "pattern": "行为模式",
    "Behavior Pattern": "行为模式",
}


def reminder(state: dict[str, Any], proposal: dict[str, Any],
             current: dict[str, Any] | None = None) -> dict[str, Any]:
    visible = visible_memories(state)
    target = proposal["target"]
    basis = proposal.get("evidence", [])
    refs = {target, *basis}
    reply = current["key"] if current else required_text(proposal, "reply", 200)
    raw_category = proposal["category"]
    category = CATEGORY_ALIASES.get(raw_category, raw_category) if isinstance(raw_category, str) else raw_category
    if category not in CATEGORIES:
        raise Invalid("主动关联类型无效")
    if ((not basis and not current) or target in basis or not refs <= visible.keys()
            or refs & state["corrections"].keys()
            or not active(visible[target])
            or any(visible[mid]["attribution"] not in {"user", "adopted"} for mid in refs)):
        return {"show": False}
    if any(reply in entry.get("replies", []) for entry in state["reminders"].values()):
        return {"show": False}
    if target not in {m["id"] for m in current_memories(state, visible)}:
        return {"show": False}
    entry = state["reminders"].setdefault(target, {})
    used = set(entry.get("seen_evidence", []))
    raw_refs = {ref for mid in basis for ref in visible[mid]["evidence"]}
    new_current = current is not None and not entry.get("seen_current")
    if entry.get("stopped") or entry.get("archived") or not (raw_refs - used or new_current):
        return {"show": False}
    text = required_text(proposal, "text", 500)
    entry["replies"] = (entry.get("replies", []) + [reply])[-100:]
    entry["seen_evidence"] = sorted(used | raw_refs)
    entry["references"] = sorted(set(entry.get("references", [])) | refs)
    if new_current:
        entry["seen_current"] = True
    locator = {key: current[key] for key in ("session", "message", "origin")} if current else None
    return {"show": True, "target": target, "text": text, "evidence": sorted(refs),
            "current_source": locator}


def feedback(state: dict[str, Any], proposal: dict[str, Any], batch: dict[str, Any]) -> None:
    if not proposal.get("feedback"):
        return
    fresh = set(proposal["scanned"])
    evidence = {m["key"]: m for s in batch["sessions"] for m in s["messages"]}
    visible = visible_memories(state)
    for item in proposal["feedback"]:
        target = item["target"]
        key = item["evidence"]
        action = item["action"]
        if target not in visible or key not in fresh or key not in evidence or evidence[key]["role"] != "user":
            raise Invalid("反馈需要已确认的目标与本批次本人发言")
        state["evidence"][key] = evidence[key]
        if action == "correct":
            state["corrections"][target] = {"note": clean(item.get("note", "")), "evidence": [key]}
            invalidate(state, {target})
        else:
            entry = state["reminders"].setdefault(target, {})
            if action == "valuable" and (entry.get("seen_evidence") or entry.get("seen_current")):
                entry.setdefault("valuable", key)
            elif action == "stop":
                entry["stopped"] = key
            elif action == "archive" and visible[target]["kind"] == "问题":
                entry["archived"] = key
                state["memories"][target]["status"] = "archived"
            else:
                raise Invalid("反馈类型与目标不匹配")


def findings(state: dict[str, Any], candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    visible = visible_memories(state)
    results = []
    for candidate in candidates:
        evidence = sorted(set(candidate["evidence"]))
        counter = sorted(set(candidate.get("counterexamples", [])))
        refs = sorted(set(evidence + counter))
        if (not evidence or not set(refs) <= (visible.keys() - state["corrections"].keys())
                or set(evidence) & set(counter)):
            raise Invalid("发现需要可追溯的依据，反例必须独立列出")
        raw_kind = candidate.get("kind", "行为模式")
        kind = CATEGORY_ALIASES.get(raw_kind, raw_kind) if isinstance(raw_kind, str) else raw_kind
        if kind not in CATEGORIES:
            raise Invalid("发现类别须为" + "、".join(sorted(CATEGORIES)))
        sources = {state["evidence"][ref]["session"] for mid in evidence
                   for ref in visible[mid]["evidence"] if state["evidence"][ref]["role"] == "user"}
        if not sources:
            raise Invalid("发现需要本人发言作为依据")
        limits = required_text(candidate, "limits")
        if len(sources) < 2 and kind == "行为模式":
            prefix = (
                "Only one independent session currently supports this observation; "
                "evidence is insufficient to confirm a recurring pattern. "
                if state_lang(state) == "en"
                else "当前仅有一个独立会话的依据，证据不足以确认重复模式。 "
            )
            limits = prefix + limits
        results.append({"id": digest(kind, *evidence, *counter), "kind": kind,
                        "title": required_text(candidate, "title", 160),
                        "observation": required_text(candidate, "observation"),
                        "hypothesis": clean(candidate.get("hypothesis", "")),
                        "evidence": evidence, "counterexamples": counter,
                        "references": refs, "limits": limits})
    return results


def save_insights(state: dict[str, Any], proposal: dict[str, Any]) -> dict[str, Any]:
    entries = findings(state, proposal["findings"])
    for entry in entries:
        state["insights"][entry["id"]] = entry
    return {"insights": [entry["id"] for entry in entries]}


def save_report(state: dict[str, Any], proposal: dict[str, Any]) -> dict[str, Any]:
    entries = findings(state, proposal.get("findings", []))
    questions = [clean(question, 300) for question in proposal.get("questions", [])]
    if len(questions) > 3 or any(not question for question in questions):
        raise Invalid("周报允许最多三个非空问题")
    refs = {mid for item in entries for mid in item["references"]}
    question_refs = set(proposal.get("question_evidence", []))
    if questions and not question_refs:
        raise Invalid("需要为访谈问题提供原始记忆依据")
    refs.update(question_refs)
    visible = visible_memories(state)
    if not refs <= visible.keys() - state["corrections"].keys():
        raise Invalid("访谈问题包含当前不可用的依据")
    today = date.today()
    year, week, _ = today.isocalendar()
    rid = f"{year}-W{week:02}"
    state["reports"][rid] = {"date": today.isoformat(), "findings": entries,
                             "questions": questions, "references": sorted(refs)}
    return {"id": rid, "questions": questions}
