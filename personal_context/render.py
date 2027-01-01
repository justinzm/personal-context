import json
from collections import defaultdict
from pathlib import PurePosixPath
from typing import Any

from .collection import digest, evidence_allowed
from .memory import (
    DIMENSIONS,
    active,
    current_memories,
    day,
    evidence_quote,
    memory_sort,
    visible_insights,
    visible_memories,
)
from .memory import markdown_text as md

PROFILE_FILES = dict(zip(DIMENSIONS, ("identity", "values", "capabilities", "thinking", "goals", "relationships"),
                         strict=True))
DAILY = "memory/daily/"


def memory_path(memory: dict[str, Any]) -> str:
    mid = memory["id"]
    if memory["attribution"] == "inference":
        return f"insights/hypotheses/{mid}.md"
    if memory["attribution"] == "background":
        return f"memory/background/{mid}.md"
    return f"memory/events/{mid}.md" if memory["detail"] else f"{DAILY}{day(memory['time'])}.md"


def link(memory: dict[str, Any], prefix: str = "", label: str | None = None) -> str:
    path = memory_path(memory)
    anchor = f"#{memory['id']}" if path.startswith(DAILY) else ""
    title = memory["title"] if label is None else label
    return f"[{md(title.replace(chr(10), ' '))}]({prefix}{path}{anchor})"


def evidence_line(record: dict[str, Any]) -> str:
    speaker = "本人" if record["role"] == "user" else "助手"
    return (f"- {speaker} · {record['time']} · "
            f"`{md(record['origin'])}/{md(record['session'])}/{md(record['message'])}`")


def memory_markdown(state: dict[str, Any], record: dict[str, Any],
                    visible: dict[str, dict[str, Any]]) -> str:
    mid = record["id"]
    sources = [state["evidence"][key] for key in record["evidence"]]
    correction = state["corrections"].get(mid)
    status = ("已纠正" if correction else
              "已归档" if state["reminders"].get(mid, {}).get("archived") else
              {"active": "有效" if active(record) else "已过期", "archived": "已归档",
               "stale": "已降级"}[record["status"]])
    attribution = {"user": "本人陈述", "adopted": "本人明确采纳",
                   "background": "讨论背景", "inference": "待验证的推断"}[record["attribution"]]
    meta = {"date": day(record["time"]), "type": record["kind"], "source": attribution,
            "tags": record["tags"], "status": status, "session_id": sorted({m["session"] for m in sources})}
    yaml = "\n".join(f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in meta.items())
    path = memory_path(record)
    front = f"---\n{yaml}\n---\n" if not path.startswith(DAILY) else (
        f'<a id="{mid}"></a>\n' + "\n".join(f"- {key} · {value}" for key, value in meta.items()) + "\n")
    title = f"## {md(record['title'])}\n"
    details = f"\n{md(record['summary'])}\n"
    for key, heading in (("context", "背景"), ("reason", "当时的理由"), ("scope", "适用范围"),
                         ("until", "适用截至")):
        if record[key]:
            details += f"\n- {heading} · {md(record[key])}"
    if not record["reason"] and record["kind"] == "决策":
        details += "\n- 当时的理由 · 未说明"
    if correction:
        refs = [state["evidence"][ref] for ref in correction["evidence"]
                if ref in state["evidence"] and evidence_allowed(state, state["evidence"][ref])]
        note = correction["note"] if refs and len(refs) == len(correction["evidence"]) else ""
        details += f"\n- 更正 · {md(note or '原判断已否定，新的解释未说明')}"
        for source in refs:
            details += "\n" + evidence_line(source)
    for field, label in (("archived", "归档依据"), ("stopped", "停止提醒"), ("valuable", "本人认可")):
        ref = state["reminders"].get(mid, {}).get(field)
        source = state["evidence"].get(ref)
        if source and evidence_allowed(state, source):
            details += f"\n- {label} · {md(source['text'])}\n" + evidence_line(source)
    details += "\n\n### 原始依据\n"
    for source in sources:
        details += evidence_line(source) + "\n"
        quotation = evidence_quote(record, source)
        details += "\n".join(f"  > {md(line)}" for line in quotation.splitlines()) + "\n"
    related = [other for key, other in visible.items() if key != mid and other["topic"] == record["topic"]
               and key not in state["corrections"]]
    if related:
        prefix = "../" * len(PurePosixPath(path).parent.parts)
        details += "\n### 相关记忆\n" + "".join(
            f"- {link(other, prefix)}\n" for other in sorted(related, key=memory_sort, reverse=True)[:8])
    return front + title + details


def render(state: dict[str, Any]) -> dict[str, str]:
    visible = visible_memories(state)
    files: dict[str, str] = {}
    daily: dict[str, list[str]] = defaultdict(list)
    newest = sorted(visible.values(), key=memory_sort, reverse=True)
    for record in newest:
        path = memory_path(record)
        content = memory_markdown(state, record, visible)
        if path.startswith(DAILY):
            daily[path].append(content)
        else:
            files[path] = content
    for path, entries in daily.items():
        files[path] = f"# {PurePosixPath(path).stem} 普通记忆\n\n" + "\n\n".join(entries)

    current = current_memories(state, visible)
    active_entries = [m for m in current if active(m) and not state["reminders"].get(m["id"], {}).get("archived")]
    profile = ["# 个人画像"]
    for dimension, filename in PROFILE_FILES.items():
        records = [m for m in active_entries if m["dimension"] == dimension]
        if records:
            profile.append(f"- [{dimension}]({filename}.md)")
            files[f"profile/{filename}.md"] = f"# {dimension}\n\n" + "".join(
                f"- {md(entry['summary'])} · {link(entry, '../', '依据')}\n"
                for entry in records)
    profile.append("\n## 主题认知摘要\n")
    recognized = [m for m in newest if m["attribution"] in {"user", "adopted"}]
    for topic in dict.fromkeys(m["topic"] for m in recognized):
        history = [m for m in recognized if m["topic"] == topic]
        latest = [m for m in active_entries if m["topic"] == topic]
        profile_text = [f"# {md(topic)}", "\n## 认知摘要\n"]
        profile_text += [f"- {md(entry['summary'])} · {link(entry, '../../', '依据')}" for entry in latest]
        if not latest:
            profile_text.append("当前没有已确认的判断。")
        profile_text += ["\n## 历史与变化\n"]
        profile_text += [f"- {day(entry['time'])} · {link(entry, '../../')}" for entry in history]
        name = digest(topic) + ".md"
        files[f"profile/topics/{name}"] = "\n".join(profile_text) + "\n"
        profile.append(f"- [{md(topic)}](topics/{name})")
    files["profile/INDEX.md"] = "\n".join(profile) + "\n"

    goals = [m for m in active_entries if m["kind"] == "目标"]
    questions = [m for m in active_entries if m["kind"] == "问题"]
    ideas = [m for m in active_entries if m["kind"] == "灵感"]
    for filename, title, records in (("projects", "当前项目", goals),
                                     ("questions", "未解决的问题", questions),
                                     ("ideas", "灵感", ideas)):
        if records:
            files[f"focus/{filename}.md"] = f"# {title}\n\n" + "".join(
                f"- {link(entry, '../')}\n" for entry in records)
    groups = (
        ("目标", goals),
        ("活跃项目", goals),
        ("近期关注", [m for m in active_entries if m["kind"] in {"观点", "灵感", "偏好"}]),
        ("未解决的问题", questions),
        ("近期决策", [m for m in active_entries if m["kind"] == "决策"]),
    )
    index = "# 个人上下文索引\n\n[个人画像与认知摘要](profile/INDEX.md)\n"
    for label, entries in groups:
        index += f"\n## {label}\n"
        budget = 240
        projects = set()
        for entry in entries[:12]:
            if label == "活跃项目":
                if entry["project"] in projects:
                    continue
                projects.add(entry["project"])
            title = entry["project"].rstrip("/\\").replace("\\", "/").split("/")[-1] if label == "活跃项目" else entry["title"]
            line = f"- {link(entry, label=title[:38])}\n"
            size = len(line.encode())
            if size <= budget:
                index += line
                budget -= size
    files["INDEX.md"] = index
    for key, insight in visible_insights(state).items():
        files[f"insights/{key}.md"] = insight_markdown(insight, visible)
    for key, report in state["reports"].items():
        if set(report["references"]) <= visible.keys() and not set(report["references"]) & state["corrections"].keys():
            files[f"reviews/{key}.md"] = report_markdown(report, visible)
    return files


def insight_markdown(item: dict[str, Any], visible: dict[str, dict[str, Any]]) -> str:
    references = "\n".join(f"- {link(visible[mid], '../')}" for mid in item["evidence"])
    counter = "\n".join(f"- {link(visible[mid], '../')}" for mid in item["counterexamples"])
    return (f"# {md(item['title'])}\n\n{md(item['observation'])}\n\n"
            f"待验证的解释 · {md(item['hypothesis'] or '证据不足')}\n\n"
            f"## 依据\n{references}\n\n## 反例与局限\n"
            f"{counter or '在已核对的材料中尚未找到反例。'}\n\n{md(item['limits'])}\n")


def report_markdown(report: dict[str, Any], visible: dict[str, dict[str, Any]]) -> str:
    content = f"# 周报 · {report['date']}\n\n"
    content += "\n".join(insight_markdown(item, visible) for item in report["findings"]) or "本周证据不足。"
    if report["questions"]:
        content += "\n\n## 可跳过的问题\n" + "\n".join(
            f"{index}. {md(text)}" for index, text in enumerate(report["questions"], 1))
    return content + "\n"
