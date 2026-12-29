from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .collection import collected, permitted_groups, preview
from .store import Invalid

STAGES = ("sample", "three-days", "thirty-days")


def stage(state: dict[str, Any], catalog: Path | None, action: str,
          value: str) -> dict[str, Any]:
    if state["paused"]:
        raise Invalid("暂停期间不能推进分批导入")
    current = state["stage"]
    if action == "start":
        index = STAGES.index(value)
        prior = STAGES[index - 1] if index else None
        restarting_sample = bool(current and current["name"] == value == "sample" and not current["confirmed"])
        if current and current["name"] == value and not restarting_sample:
            return current
        if not restarting_sample and (
                (current["name"] if current else None) != prior or (prior and not current["confirmed"])):
            raise Invalid("分批导入须按 5 条、3 天、30 天推进，先确认上批结果")
        if value == "sample":
            groups = sorted(permitted_groups(state, catalog),
                            key=lambda group: max(s.updated for s in group), reverse=True)
            identities = [group[0].id for group in groups]
            if len(identities) < 5:
                raise Invalid("获准会话少于 5 条，记录验证缺口并等待足量样本")
            retained = [sid for sid in current["sessions"] if sid in identities] if restarting_sample else []
            selected = list(dict.fromkeys(retained + identities))[:5]
            cutoff = None
        else:
            selected = None
            cutoff = (datetime.now().astimezone() -
                      timedelta(days=3 if value == "three-days" else 30)).isoformat()
        current = {"name": value, "sessions": selected, "since": cutoff,
                   "confirmed": False, "review": None}
        state["stage"] = current
    elif not current:
        raise Invalid("先开始一批导入")
    elif not current["confirmed"]:
        if not value.strip():
            raise Invalid("须记录本人核对意图、归属、遗漏、重复与画像的结果")
        if staged_preview(state, catalog)["sessions"]:
            raise Invalid("本批仍有尚未检查的获准发言")
        if current["sessions"] and not set(current["sessions"]) <= set(state["seen_sessions"]):
            raise Invalid("样本没有足量可核对的本人或助手发言")
        from .sources import redact
        current["confirmed"] = True
        current["review"] = redact(value)
        if current["name"] == "thirty-days":
            state["collection_since"] = current["since"]
    return current


def staged_preview(state: dict[str, Any], catalog: Path | None,
                   limit: int | None = None) -> dict[str, Any]:
    if state["paused"]:
        return {"paused": True, "sessions": []}
    current = state["stage"]
    if not current:
        raise Invalid("尚未开始分批导入")
    if current["sessions"] is None:
        return preview(state, catalog, since=current["since"], limit=limit)
    found = []
    for sid in current["sessions"]:
        found.extend(preview(state, catalog, only=sid)["sessions"])
        if limit is not None and len(found) >= limit:
            break
    return collected(found)
