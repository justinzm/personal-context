"""Generate privacy-safe, zero-leakage weekly review summary cards (SVG & Markdown)."""
from collections import Counter
from datetime import date
from html import escape
from pathlib import Path
from typing import Any

from .memory import active, current_memories, visible_insights, visible_memories
from .sources import redact
from .store import Invalid, atomic_text, code_root, normalize_lang, state_lang

PROVIDER_LABELS: dict[str, str] = {
    "claude": "Claude Code",
    "codex": "Codex",
    "cursor": "Cursor",
    "antigravity": "Antigravity",
    "orca": "Orca",
}
PROVIDER_ORDER = ("Claude Code", "Codex", "Cursor", "Antigravity", "Orca")


def _safe_topic_label(raw: str) -> str | None:
    cleaned = redact(raw).strip()
    if not cleaned or "[凭证已过滤]" in cleaned:
        return None
    if any(token in cleaned for token in ("/", "\\", "..", "~", ":")):
        return None
    cleaned = " ".join(cleaned.split())
    return cleaned[:28] if cleaned else None


def _detect_providers(state: dict[str, Any], visible: dict[str, dict[str, Any]]) -> list[str]:
    found: set[str] = set()
    for record in visible.values():
        for ref in record.get("evidence", ()):
            ev = state["evidence"].get(ref)
            if not isinstance(ev, dict):
                continue
            if ev.get("source") == "orca":
                found.add("Orca")
                continue
            origin = ev.get("origin")
            if isinstance(origin, str) and origin in PROVIDER_LABELS:
                found.add(PROVIDER_LABELS[origin])
            source = ev.get("source")
            if isinstance(source, str):
                prefix = source.split("-", 1)[0]
                if prefix in PROVIDER_LABELS:
                    found.add(PROVIDER_LABELS[prefix])
    return [label for label in PROVIDER_ORDER if label in found]


def _resolve_outputs(output: Path, report_id: str, *, force: bool) -> tuple[Path | None, Path | None]:
    raw_target = output.expanduser()
    if raw_target.is_symlink():
        raise Invalid("分享卡片输出路径不能是符号链接")
    target = raw_target.resolve()
    protected = code_root()
    if target.is_relative_to(protected) or protected.is_relative_to(target):
        raise Invalid("分享卡片输出路径必须位于项目代码目录之外")
    suffix = target.suffix.lower()
    if suffix == ".svg":
        svg_path, md_path = target, None
    elif suffix in {".md", ".markdown"}:
        svg_path, md_path = None, target
    else:
        if target.exists() and not target.is_dir():
            raise Invalid("分享卡片输出目录路径已存在同名文件")
        svg_path = target / f"personal-context-{report_id}.svg"
        md_path = target / f"personal-context-{report_id}.md"
    for candidate in (svg_path, md_path):
        if candidate is not None:
            if candidate.is_symlink():
                raise Invalid("分享卡片输出文件不能是符号链接")
            if candidate.exists() and not force:
                raise Invalid("目标分享文件已存在，请更换路径或显式指定 --force")
    return svg_path, md_path


def _render_markdown_card(report_id: str, report_date: str, metrics: dict[str, Any],
                          providers: list[str], topics: list[str], *, lang: str) -> str:
    en = lang == "en"
    tools_str = " · ".join(providers) if providers else ("Local Agents" if en else "本地编程助手")
    if en:
        lines = [
            f"### Personal Context · Weekly AI Collaboration Snapshot (`{report_id}`)",
            "",
            f"- **Connected Agents**: {tools_str} ({metrics['projects_count']} approved workspaces)",
            f"- **Verified Decisions & Notes**: **{metrics['verified_decisions']}** decisions / **{metrics['verified_memories']}** active cited notes",
            f"- **Hallucination Shield**: **{metrics['background_isolated']}** unaccepted suggestions isolated as background · **{metrics['hypotheses_held']}** unverified AI hypotheses held out of profile",
            f"- **Cognitive Reflection**: **{metrics['insights_verified']}** cross-project insights · **{metrics['counterexamples_tested']}** counterexamples tested · **{metrics['corrections_applied']}** historical evolutions",
            f"- **Open Questions**: **{metrics['open_questions']}** active · **{metrics['archived_questions']}** resolved",
        ]
        if topics:
            lines.append(f"- **Top Focus Areas**: {', '.join(f'`{t}`' for t in topics)}")
        lines += [
            "",
            f"> Generated locally on `{report_date}` with zero cloud uploads via [Personal Context](https://github.com/justinzm/personal-context).",
        ]
        return "\n".join(lines) + "\n"

    lines = [
        f"### Personal Context · 每周 AI 协作认知快照（`{report_id}`）",
        "",
        f"- **互通客户端**：{tools_str}（覆盖 {metrics['projects_count']} 个获准工作区）",
        f"- **本人确认沉淀**：**{metrics['verified_decisions']}** 项架构/工程决策 · 共 **{metrics['verified_memories']}** 条带原话出处记忆",
        f"- **防幻觉隔离盾**：拦截 **{metrics['background_isolated']}** 条未采纳建议归入讨论背景 · 隔离 **{metrics['hypotheses_held']}** 条待验证 AI 推断",
        f"- **跨项目复盘**：提炼 **{metrics['insights_verified']}** 条跨项目洞察 · 校验 **{metrics['counterexamples_tested']}** 个反例 · 记录 **{metrics['corrections_applied']}** 次认知演进更正",
        f"- **问题追踪**：**{metrics['open_questions']}** 个待验证问题 · **{metrics['archived_questions']}** 个已归档解决",
    ]
    if topics:
        lines.append(f"- **本周高频主题**：{'、'.join(f'`{t}`' for t in topics)}")
    lines += [
        "",
        f"> 生成于 `{report_date}` · 100% 纯本地 Markdown 零上传 · [Personal Context](https://github.com/justinzm/personal-context)",
    ]
    return "\n".join(lines) + "\n"


def _render_svg_card(report_id: str, report_date: str, metrics: dict[str, Any],
                     providers: list[str], topics: list[str], *, lang: str) -> str:
    en = lang == "en"
    badge_text = "PERSONAL CONTEXT · WEEKLY COGNITIVE REVIEW" if en else "PERSONAL CONTEXT · 每周 AI 协作认知复盘"
    headline = (
        "Cross-Agent Memory & Anti-Hallucination Digest"
        if en else
        "跨 AI 编程助手本地记忆与防幻觉周报摘要"
    )
    subline = (
        f"{metrics['projects_count']} Approved Workspaces  ·  {report_date}  ·  Zero Raw Transcripts Exposed"
        if en else
        f"{metrics['projects_count']} 个获准项目  ·  {report_date}  ·  零隐私路径与原话外泄"
    )

    hyp_word = "hypothesis" if metrics["hypotheses_held"] == 1 else "hypotheses"
    ins_word = "insight" if metrics["insights_verified"] == 1 else "insights"
    evo_word = "evolution" if metrics["corrections_applied"] == 1 else "evolutions"
    note_word = "note" if metrics["verified_memories"] == 1 else "notes"
    cards = (
        (
            ("VERIFIED DECISIONS", str(metrics["verified_decisions"]),
             f"{metrics['verified_memories']} active cited {note_word}", "#38BDF8"),
            ("HALLUCINATIONS BLOCKED", str(metrics["noise_filtered"]),
             f"{metrics['background_isolated']} background · {metrics['hypotheses_held']} {hyp_word}", "#34D399"),
            ("COUNTEREXAMPLES TESTED", str(metrics["counterexamples_tested"]),
             f"Across {metrics['insights_verified']} cross-project {ins_word}", "#A78BFA"),
            ("OPEN QUESTIONS", str(metrics["open_questions"]),
             f"{metrics['archived_questions']} archived · {metrics['corrections_applied']} {evo_word}", "#FBBF24"),
        )
        if en else
        (
            ("本人确认决策", str(metrics["verified_decisions"]),
             f"共 {metrics['verified_memories']} 条带原话出处有效记忆", "#38BDF8"),
            ("防幻觉隔离噪声", str(metrics["noise_filtered"]),
             f"{metrics['background_isolated']} 条未采纳背景 · {metrics['hypotheses_held']} 条待证推断", "#34D399"),
            ("反例交叉校验", str(metrics["counterexamples_tested"]),
             f"支撑 {metrics['insights_verified']} 条跨项目认知洞察", "#A78BFA"),
            ("待验证关键问题", str(metrics["open_questions"]),
             f"{metrics['archived_questions']} 项已解决归档 · {metrics['corrections_applied']} 次更正", "#FBBF24"),
        )
    )

    active_set = set(providers)
    pill_parts: list[str] = []
    px = 64
    for label in PROVIDER_ORDER:
        is_on = label in active_set
        w = max(92, len(label) * 9 + 34)
        fill = "#0F2942" if is_on else "#131C2E"
        stroke = "#38BDF8" if is_on else "#253248"
        dot_color = "#34D399" if is_on else "#475569"
        txt_color = "#F8FAFC" if is_on else "#64748B"
        pill_parts.append(
            f'<g transform="translate({px}, 168)">'
            f'<rect width="{w}" height="32" rx="16" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>'
            f'<circle cx="16" cy="16" r="4" fill="{dot_color}"/>'
            f'<text x="28" y="21" fill="{txt_color}" font-size="13" font-weight="600">{escape(label)}</text>'
            f'</g>'
        )
        px += w + 12

    tile_parts: list[str] = []
    for idx, (label, big_num, detail, accent) in enumerate(cards):
        tx = 64 + idx * 272
        tile_parts.append(
            f'<g transform="translate({tx}, 228)">'
            f'<rect width="256" height="176" rx="16" fill="#111C2F" stroke="#24324A" stroke-width="1.2"/>'
            f'<rect x="0" y="0" width="256" height="4" rx="2" fill="{accent}"/>'
            f'<text x="22" y="38" fill="#94A3B8" font-size="12.5" font-weight="700" letter-spacing="0.6">{escape(label)}</text>'
            f'<text x="22" y="108" fill="#F8FAFC" font-size="54" font-weight="800">{escape(big_num)}</text>'
            f'<text x="22" y="148" fill="#CBD5E1" font-size="13">{escape(detail)}</text>'
            f'</g>'
        )

    v_cnt = metrics["verified_memories"]
    b_cnt = metrics["background_isolated"]
    h_cnt = metrics["hypotheses_held"]
    total_bar = max(1, v_cnt + b_cnt + h_cnt)
    bar_w = 1072
    w_v = int(round(bar_w * (v_cnt / total_bar)))
    w_b = int(round(bar_w * (b_cnt / total_bar)))
    w_h = max(0, bar_w - w_v - w_b)
    if v_cnt + b_cnt + h_cnt == 0:
        w_v, w_b, w_h = bar_w, 0, 0

    bar_title = (
        "ATTRIBUTION INTEGRITY BREAKDOWN (VERIFIED PROFILE VS. ISOLATED AI SUGGESTIONS)"
        if en else
        "记忆归属纯净度分布（本人确认画像 vs 被隔离的 AI 建议与未证实推断）"
    )
    leg_v = f"Confirmed ({v_cnt})" if en else f"本人确认/采纳 ({v_cnt})"
    leg_b = f"Discussion Background ({b_cnt})" if en else f"仅讨论背景 ({b_cnt})"
    leg_h = f"Unverified Hypotheses ({h_cnt})" if en else f"待验证推断 ({h_cnt})"

    topic_line = ""
    if topics:
        prefix = "Approved Topics: " if en else "授权展示主题："
        topic_line = (
            f'<text x="64" y="546" fill="#94A3B8" font-size="13.5">'
            f'{escape(prefix)}<tspan fill="#E2E8F0" font-weight="600">{escape("  ·  ".join(topics))}</tspan></text>'
        )

    footer_left = (
        "100% Local Markdown  ·  Python Stdlib Only  ·  Obsidian Ready"
        if en else
        "100% 纯本地 Markdown  ·  零第三方依赖  ·  Obsidian 直开"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="630" viewBox="0 0 1200 630" role="img" aria-label="{escape(headline)}">
  <defs>
    <linearGradient id="bgGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#080E1A"/>
      <stop offset="55%" stop-color="#0D1627"/>
      <stop offset="100%" stop-color="#091322"/>
    </linearGradient>
    <linearGradient id="borderGrad" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#38BDF8" stop-opacity="0.55"/>
      <stop offset="50%" stop-color="#34D399" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#A78BFA" stop-opacity="0.45"/>
    </linearGradient>
  </defs>
  <rect width="1200" height="630" fill="url(#bgGrad)"/>
  <rect x="24" y="24" width="1152" height="582" rx="24" fill="none" stroke="url(#borderGrad)" stroke-width="1.6"/>

  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, 'PingFang SC', 'Microsoft YaHei', sans-serif">
    <rect x="64" y="54" width="356" height="28" rx="14" fill="#0F2942" stroke="#1E4976"/>
    <text x="80" y="73" fill="#38BDF8" font-size="12" font-weight="700" letter-spacing="0.9">{escape(badge_text)}</text>

    <rect x="976" y="52" width="160" height="34" rx="17" fill="#112623" stroke="#10B981" stroke-opacity="0.6"/>
    <text x="1056" y="74" text-anchor="middle" fill="#34D399" font-size="14" font-weight="700" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">{escape(report_id)}</text>

    <text x="64" y="120" fill="#F8FAFC" font-size="30" font-weight="800">{escape(headline)}</text>
    <text x="64" y="148" fill="#94A3B8" font-size="14.5">{escape(subline)}</text>

    {"".join(pill_parts)}
    {"".join(tile_parts)}

    <g transform="translate(64, 434)">
      <text x="0" y="0" fill="#94A3B8" font-size="12" font-weight="700" letter-spacing="0.6">{escape(bar_title)}</text>
      <rect x="0" y="14" width="{bar_w}" height="16" rx="8" fill="#1E293B"/>
      <rect x="0" y="14" width="{w_v}" height="16" rx="6" fill="#38BDF8"/>
      <rect x="{w_v}" y="14" width="{w_b}" height="16" fill="#34D399"/>
      <rect x="{w_v + w_b}" y="14" width="{w_h}" height="16" rx="6" fill="#A78BFA"/>

      <circle cx="8" cy="52" r="5" fill="#38BDF8"/>
      <text x="20" y="57" fill="#CBD5E1" font-size="13">{escape(leg_v)}</text>
      <circle cx="240" cy="52" r="5" fill="#34D399"/>
      <text x="252" y="57" fill="#CBD5E1" font-size="13">{escape(leg_b)}</text>
      <circle cx="495" cy="52" r="5" fill="#A78BFA"/>
      <text x="507" y="57" fill="#CBD5E1" font-size="13">{escape(leg_h)}</text>
    </g>

    {topic_line}

    <line x1="64" y1="564" x2="1136" y2="564" stroke="#1E293B" stroke-width="1"/>
    <text x="64" y="588" fill="#64748B" font-size="13">{escape(footer_left)}</text>
    <text x="1136" y="588" text-anchor="end" fill="#38BDF8" font-size="13.5" font-weight="600" font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace">github.com/justinzm/personal-context</text>
  </g>
</svg>
"""


def build_share_review(state: dict[str, Any], report_id: str | None = None, *,
                       output: Path | None = None, lang: str | None = None,
                       include_topics: bool = False, force: bool = False) -> dict[str, Any]:
    if state["paused"]:
        return {"paused": True}
    resolved_lang = state_lang(state) if lang is None else normalize_lang(lang)
    visible = visible_memories(state)
    valid_reports = {
        rid: rep
        for rid, rep in state["reports"].items()
        if set(rep["references"]) <= visible.keys()
        and not (set(rep["references"]) & state["corrections"].keys())
    }
    if report_id is not None:
        if report_id not in valid_reports:
            raise Invalid(f"找不到可导出的周报：{report_id}")
        chosen_id = report_id
        chosen_report = valid_reports[chosen_id]
        findings_list = chosen_report.get("findings", [])
        report_date = str(chosen_report.get("date") or date.today().isoformat())
    elif valid_reports:
        chosen_id = max(valid_reports.keys())
        chosen_report = valid_reports[chosen_id]
        findings_list = chosen_report.get("findings", [])
        report_date = str(chosen_report.get("date") or date.today().isoformat())
    else:
        today = date.today()
        iso_year, iso_week, _ = today.isocalendar()
        chosen_id = f"{iso_year}-W{iso_week:02}"
        findings_list = list(visible_insights(state).values())
        report_date = today.isoformat()

    current = current_memories(state, visible)
    active_entries = [
        m for m in current
        if active(m) and not state["reminders"].get(m["id"], {}).get("archived")
    ]
    verified_decisions = sum(1 for m in active_entries if m["kind"] == "决策")
    verified_total = len(active_entries)
    background_isolated = sum(
        1 for mid, m in visible.items()
        if m["attribution"] == "background" and mid not in state["corrections"]
    )
    hypotheses_held = sum(
        1 for mid, m in visible.items()
        if m["attribution"] == "inference" and mid not in state["corrections"]
    )
    open_questions = sum(1 for m in active_entries if m["kind"] == "问题")
    archived_questions = sum(
        1 for mid, m in visible.items()
        if m["kind"] == "问题"
        and (m["status"] == "archived" or bool(state["reminders"].get(mid, {}).get("archived")))
    )
    corrections_applied = sum(1 for mid in state["corrections"] if mid in visible)
    counterexample_ids = {
        mid for item in findings_list for mid in item.get("counterexamples", ())
    }
    projects_count = len({m["project"] for m in visible.values() if m.get("project")})

    metrics = {
        "projects_count": projects_count,
        "verified_memories": verified_total,
        "verified_decisions": verified_decisions,
        "background_isolated": background_isolated,
        "hypotheses_held": hypotheses_held,
        "noise_filtered": background_isolated + hypotheses_held,
        "insights_verified": len(findings_list),
        "counterexamples_tested": len(counterexample_ids),
        "open_questions": open_questions,
        "archived_questions": archived_questions,
        "corrections_applied": corrections_applied,
    }
    providers = _detect_providers(state, visible)

    topics: list[str] = []
    if include_topics:
        counts: Counter[str] = Counter()
        for entry in active_entries:
            safe = _safe_topic_label(str(entry.get("topic", "")))
            if safe:
                counts[safe] += 1
        topics = [name for name, _ in counts.most_common(4)]

    markdown_card = _render_markdown_card(
        chosen_id, report_date, metrics, providers, topics, lang=resolved_lang
    )
    svg_card = _render_svg_card(
        chosen_id, report_date, metrics, providers, topics, lang=resolved_lang
    )

    written: dict[str, str] = {}
    if output is not None:
        svg_path, md_path = _resolve_outputs(output, chosen_id, force=force)
        if svg_path is not None:
            svg_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_text(svg_path, svg_card)
            written["svg_path"] = str(svg_path)
        if md_path is not None:
            md_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_text(md_path, markdown_card)
            written["markdown_path"] = str(md_path)

    return {
        "paused": False,
        "report_id": chosen_id,
        "date": report_date,
        "lang": resolved_lang,
        "anonymized": not include_topics,
        "providers": providers,
        "topics": topics,
        "metrics": metrics,
        "written": written,
        "markdown": markdown_card,
        "svg": svg_card,
    }
