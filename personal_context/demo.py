"""Generate an isolated, zero-authorization sample Markdown memory vault in seconds."""
import json
import locale
import os
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .collection import preview
from .engagement import feedback, save_insights, save_report
from .install import format_cli
from .memory import apply_memories
from .render import render
from .store import (
    DEMO_MARKER_NAME,
    Invalid,
    Store,
    cli_script,
    code_root,
    initial_state,
    normalize_lang,
)


def detect_default_lang(env: Mapping[str, str] | None = None) -> str:
    environ = os.environ if env is None else env
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        val = environ.get(var, "").strip().lower()
        if val and val not in {"c", "c.utf-8", "posix"}:
            return "zh" if val.startswith("zh") else "en"
    loc = (locale.getlocale()[0] or "").lower()
    if loc.startswith(("zh", "chinese")):
        return "zh"
    return "en"


def _prepare_demo_root(output: Path | None, *, force: bool) -> Path:
    if output is None:
        root = Path(tempfile.mkdtemp(prefix="personal-context-demo-")).resolve()
        return root
    root = output.expanduser().resolve()
    protected = code_root()
    if root.is_relative_to(protected) or protected.is_relative_to(root):
        raise Invalid("沙盒输出目录必须位于项目代码目录之外")
    if root.exists():
        if not root.is_dir() or root.is_symlink():
            raise Invalid("沙盒输出路径必须是普通目录")
        entries = list(root.iterdir())
        if entries:
            marker = root / ".state" / DEMO_MARKER_NAME
            if not force:
                raise Invalid("目标沙盒目录非空，请更换空目录或显式指定 --force")
            if not marker.is_file():
                raise Invalid("目标目录包含非沙盒文件，为保护现有数据拒绝 --force 覆盖")
    return root


def _build_fixture_data(lang: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    fake_token = "ghp_" + "DemoToken9" * 4
    if lang == "en":
        sessions = [
            {
                "id": "claude-acme-01",
                "project": "/demo/acme-api",
                "source": "claude",
                "messages": [
                    ("m1", "assistant", "2026-12-27T10:00:00+00:00",
                     "We could store project notes in MongoDB Atlas with a hosted vector index."),
                    ("m2", "user", "2026-12-27T10:02:00+00:00",
                     f"No cloud vector DB for v1. Let's use local SQLite WAL plus plain Markdown notes so everything stays inspectable offline. Also rotate test token={fake_token}."),
                    ("m3", "user", "2026-12-27T10:05:00+00:00",
                     "For now we will write request validators by hand until the schema stabilizes."),
                ],
            },
            {
                "id": "codex-acme-02",
                "project": "/demo/acme-api",
                "source": "codex",
                "messages": [
                    ("m1", "user", "2026-12-29T14:20:00+00:00",
                     "Correction: hand-written validators drifted across endpoints. Standardize all API payload validation on JSON Schema."),
                ],
            },
            {
                "id": "agy-reader-03",
                "project": "/demo/mobile-reader",
                "source": "antigravity",
                "messages": [
                    ("m1", "user", "2026-12-30T09:10:00+00:00",
                     "This month's primary goal is shipping the PineReader offline demo because conference Wi-Fi is unreliable."),
                    ("m2", "assistant", "2026-12-30T09:11:00+00:00",
                     "It sounds like you always avoid operating backend servers whenever possible."),
                    ("m3", "user", "2026-12-30T09:13:00+00:00",
                     "Open question: can our local full-text index update incrementally without rebuilding the whole bundle?"),
                ],
            },
            {
                "id": "cursor-loadtest-04",
                "project": "/demo/cloud-loadtest",
                "source": "cursor",
                "messages": [
                    ("m1", "user", "2026-12-31T16:00:00+00:00",
                     "For the load-testing harness we chose a managed cloud coordinator first to simulate multi-region traffic."),
                ],
            },
        ]
        spec = {
            "storage_decision": {
                "kind": "decision", "topic": "Storage Architecture",
                "title": "Use local SQLite WAL and plain Markdown notes",
                "summary": "Chose local SQLite WAL plus human-readable Markdown files for v1 instead of a cloud vector database.",
                "reason": "Keep data inspectable offline with zero external service dependencies.",
                "dimension": "thinking", "detail": True, "tags": ["storage", "sqlite", "markdown"],
            },
            "rejected_mongo": {
                "kind": "decision", "topic": "Storage Architecture",
                "title": "Hosted MongoDB Atlas + vector index option",
                "summary": "Assistant suggested MongoDB Atlas with a hosted vector index; explicitly declined for v1.",
                "attribution": "background", "detail": True, "tags": ["mongodb", "vector-db"],
            },
            "old_validator": {
                "kind": "decision", "topic": "API Validation",
                "title": "Use temporary hand-written request validators",
                "summary": "Initially used hand-written payload validators before the API schema stabilized.",
                "detail": True, "tags": ["api", "validation"],
            },
            "new_validator": {
                "kind": "decision", "topic": "API Validation",
                "title": "Standardize API payload validation on JSON Schema",
                "summary": "Replaced hand-written checks with unified JSON Schema validation across all endpoints.",
                "reason": "Hand-written validators drifted across endpoints.",
                "detail": True, "tags": ["api", "json-schema"],
            },
            "correction_note": "Replaced by unified JSON Schema validation after endpoint drift.",
            "reader_goal": {
                "kind": "goal", "topic": "Current Priority",
                "title": "Ship PineReader offline conference demo",
                "summary": "Prioritize the PineReader offline demo package for unreliable conference Wi-Fi.",
                "reason": "Conference venue Wi-Fi is unreliable.",
                "dimension": "goals", "detail": True, "tags": ["pinereader", "offline"],
            },
            "server_hypothesis": {
                "kind": "pattern", "topic": "Infrastructure Preference",
                "title": "Possible general aversion to maintaining servers",
                "summary": "Assistant inferred a universal preference against running servers; user has not confirmed this.",
                "attribution": "inference", "detail": True,
            },
            "open_question": {
                "kind": "question", "topic": "Offline Full-Text Index",
                "title": "Verify incremental updates for offline full-text index",
                "summary": "Need to confirm whether the local full-text index supports incremental updates without full rebuilds.",
                "detail": True, "tags": ["search", "offline"],
            },
            "cloud_counter": {
                "kind": "decision", "topic": "Load-Test Deployment",
                "title": "Use managed cloud coordinator for multi-region load tests",
                "summary": "Selected a managed cloud coordinator first when multi-region traffic simulation was required.",
                "reason": "Needed multi-region traffic generation.",
                "detail": True, "tags": ["cloud", "load-testing"],
            },
            "finding": {
                "kind": "cross_project",
                "title": "Offline-first defaults under constrained or local workflows",
                "observation": "Both acme-api and mobile-reader prioritized local, offline-capable designs before considering hosted services.",
                "hypothesis": "Preference is driven by auditability and network reliability constraints rather than a blanket ban on cloud tooling.",
                "limits": "In cloud-loadtest, a managed cloud coordinator was chosen immediately when multi-region traffic was the primary constraint.",
            },
            "questions": [
                "Would incremental SQLite FTS snapshots in acme-api also answer PineReader's offline index update question?",
                "Should cloud-loadtest remain a one-off benchmark harness or become part of routine release checks?",
            ],
            "search_term": "SQLite",
            "historical_term": "validators",
        }
        return sessions, spec

    sessions = [
        {
            "id": "claude-acme-01",
            "project": "/demo/acme-api",
            "source": "claude",
            "messages": [
                ("m1", "assistant", "2026-12-27T10:00:00+08:00",
                 "可以把项目记忆存进云端 MongoDB Atlas 并搭配托管向量检索。"),
                ("m2", "user", "2026-12-27T10:02:00+08:00",
                 f"首版不用云端向量库，统一采用本地 SQLite WAL 加纯文本 Markdown，保证离线可读可审阅；顺便轮换测试令牌 token={fake_token}。"),
                ("m3", "user", "2026-12-27T10:05:00+08:00",
                 "在接口结构稳定前，参数校验暂时先手写校验函数。"),
            ],
        },
        {
            "id": "codex-acme-02",
            "project": "/demo/acme-api",
            "source": "codex",
            "messages": [
                ("m1", "user", "2026-12-29T14:20:00+08:00",
                 "更正一下：手写校验函数在多个接口间出现分叉，即日起接口参数统一改用 JSON Schema 校验。"),
            ],
        },
        {
            "id": "agy-reader-03",
            "project": "/demo/mobile-reader",
            "source": "antigravity",
            "messages": [
                ("m1", "user", "2026-12-30T09:10:00+08:00",
                 "本月首要目标是交付「松林阅读器」离线演示版，因为演示现场的无线网络不稳定。"),
                ("m2", "assistant", "2026-12-30T09:11:00+08:00",
                 "看起来你在任何项目里都一向排斥维护后端服务器。"),
                ("m3", "user", "2026-12-30T09:13:00+08:00",
                 "待验证问题：本地全文索引能否在不全量重建的前提下做增量更新？"),
            ],
        },
        {
            "id": "cursor-loadtest-04",
            "project": "/demo/cloud-loadtest",
            "source": "cursor",
            "messages": [
                ("m1", "user", "2026-12-31T16:00:00+08:00",
                 "压测调度器项目优先采用云端托管协调节点，以便直接模拟跨地域并发流量。"),
            ],
        },
    ]
    spec = {
        "storage_decision": {
            "kind": "决策", "topic": "存储架构",
            "title": "采用本地 SQLite WAL 与纯文本 Markdown",
            "summary": "首版选择本地 SQLite WAL 加人类可读的 Markdown 文件，不引入云端向量数据库。",
            "reason": "确保离线可审阅且零外部服务依赖。",
            "dimension": "思维与决策", "detail": True, "tags": ["存储", "SQLite", "Markdown"],
        },
        "rejected_mongo": {
            "kind": "决策", "topic": "存储架构",
            "title": "云端 MongoDB Atlas 与托管向量库方案",
            "summary": "助手曾建议采用 MongoDB Atlas 搭配托管向量索引，首版明确未采纳。",
            "attribution": "background", "detail": True, "tags": ["MongoDB", "向量数据库"],
        },
        "old_validator": {
            "kind": "决策", "topic": "接口校验",
            "title": "临时使用手写函数校验请求参数",
            "summary": "接口早期在结构未稳定前曾暂时采用手写参数校验函数。",
            "detail": True, "tags": ["接口", "参数校验"],
        },
        "new_validator": {
            "kind": "决策", "topic": "接口校验",
            "title": "接口参数统一改用 JSON Schema 校验",
            "summary": "以统一的 JSON Schema 校验替代早期手写校验函数。",
            "reason": "手写校验函数在多个接口间出现规则分叉。",
            "detail": True, "tags": ["接口", "JSON-Schema"],
        },
        "correction_note": "因多接口手写校验分叉，已统一替换为 JSON Schema 校验。",
        "reader_goal": {
            "kind": "目标", "topic": "当前优先事项",
            "title": "交付松林阅读器离线演示版",
            "summary": "优先完成松林阅读器离线演示包，应对现场网络不稳定环境。",
            "reason": "演示场地无线网络不稳定。",
            "dimension": "目标与状态", "detail": True, "tags": ["松林阅读器", "离线优先"],
        },
        "server_hypothesis": {
            "kind": "行为模式", "topic": "基础设施偏好",
            "title": "是否普遍排斥维护后端服务器",
            "summary": "助手推断本人一向排斥维护服务器，该普遍性结论尚未经本人确认。",
            "attribution": "inference", "detail": True,
        },
        "open_question": {
            "kind": "问题", "topic": "离线全文索引",
            "title": "验证离线全文索引的增量更新能力",
            "summary": "需确认本地全文索引能否在不全量重建包体的情况下完成增量更新。",
            "detail": True, "tags": ["全文检索", "离线索引"],
        },
        "cloud_counter": {
            "kind": "决策", "topic": "压测部署方案",
            "title": "跨地域压测优先采用云端托管协调节点",
            "summary": "在需要模拟多地域并发流量的压测项目中，直接选择了云端托管协调节点。",
            "reason": "需要快速生成跨地域并发流量。",
            "detail": True, "tags": ["云端", "压测"],
        },
        "finding": {
            "kind": "跨项目复用",
            "title": "受限网络与个人工具场景下的离线优先倾向",
            "observation": "在 acme-api 与 mobile-reader 两个独立项目中，均优先选用了本地可审阅、离线可用的存储与演示方案。",
            "hypothesis": "该倾向主要由数据可追溯性与现场网络约束驱动，而非无条件排斥云服务。",
            "limits": "在 cloud-loadtest 项目中，当核心约束变为跨地域流量模拟时，本人直接选择了云端托管协调节点。",
        },
        "questions": [
            "acme-api 的本地 SQLite 方案经验是否可以直接用于解决松林阅读器的离线索引增量更新问题？",
            "cloud-loadtest 的云端压测协调器仅用于单次基准测试，还是计划纳入常规发版检查？",
        ],
        "search_term": "SQLite",
        "historical_term": "手写",
    }
    return sessions, spec


def run_demo(output: Path | None = None, *, lang: str | None = None,
             force: bool = False) -> dict[str, Any]:
    resolved_lang = detect_default_lang() if lang is None else normalize_lang(lang)
    root = _prepare_demo_root(output, force=force)
    store = Store(root)

    sessions_data, spec = _build_fixture_data(resolved_lang)
    state = initial_state()
    if resolved_lang == "en":
        state["lang"] = "en"

    with tempfile.TemporaryDirectory(prefix="pc-demo-src-") as tmp_src:
        src_dir = Path(tmp_src)
        catalog_rows = []
        for item in sessions_data:
            sid = item["id"]
            transcript = src_dir / f"{sid}.jsonl"
            lines = [
                json.dumps({"id": mid, "role": role, "text": text, "time": ts}, ensure_ascii=False)
                for mid, role, ts, text in item["messages"]
            ]
            transcript.write_text("\n".join(lines) + "\n", encoding="utf-8")
            catalog_rows.append({
                "id": sid,
                "project": item["project"],
                "source": item["source"],
                "updated": item["messages"][-1][2],
                "file": transcript.name,
            })
            state["projects"][item["project"]] = {"kind": "personal", "allow": False}
        catalog_path = src_dir / "catalog.json"
        catalog_path.write_text(json.dumps(catalog_rows, ensure_ascii=False), encoding="utf-8")

        # Batch 1: Session 1 (storage decision, rejected MongoDB background, initial hand-written validator)
        b1 = preview(state, catalog_path, only="claude-acme-01")
        s1_msgs = b1["sessions"][0]["messages"]
        m_storage, m_bg, m_old_val = apply_memories(state, b1, {
            "snapshot": b1["snapshot"],
            "scanned": b1["sessions"][0]["pending"],
            "memories": [
                {**spec["storage_decision"], "evidence": [s1_msgs[1]["key"]]},
                {**spec["rejected_mongo"], "evidence": [s1_msgs[0]["key"]]},
                {**spec["old_validator"], "evidence": [s1_msgs[2]["key"]]},
            ],
        }, immediate=False)["memories"]

        # Batch 2: Session 2 (corrects old validator & records JSON Schema decision)
        b2 = preview(state, catalog_path, only="codex-acme-02")
        s2_key = b2["sessions"][0]["messages"][0]["key"]
        p2 = {
            "snapshot": b2["snapshot"],
            "scanned": b2["sessions"][0]["pending"],
            "memories": [{**spec["new_validator"], "evidence": [s2_key]}],
            "feedback": [{
                "action": "correct",
                "target": m_old_val,
                "evidence": s2_key,
                "note": spec["correction_note"],
            }],
        }
        m_new_val = apply_memories(state, b2, p2, immediate=False)["memories"][0]
        feedback(state, p2, b2)

        # Batch 3: Sessions 3 & 4 (goal, unconfirmed AI hypothesis, open question, cloud counterexample)
        b3 = preview(state, catalog_path)
        by_sid = {s["id"]: s["messages"] for s in b3["sessions"]}
        s3 = by_sid["agy-reader-03"]
        s4 = by_sid["cursor-loadtest-04"]
        m_goal, m_hyp, m_question, m_counter = apply_memories(state, b3, {
            "snapshot": b3["snapshot"],
            "scanned": [k for s in b3["sessions"] for k in s["pending"]],
            "memories": [
                {**spec["reader_goal"], "evidence": [s3[0]["key"]]},
                {**spec["server_hypothesis"], "evidence": [s3[1]["key"]]},
                {**spec["open_question"], "evidence": [s3[2]["key"]]},
                {**spec["cloud_counter"], "evidence": [s4[0]["key"]]},
            ],
        }, immediate=False)["memories"]

        finding_payload = {
            **spec["finding"],
            "evidence": [m_storage, m_goal],
            "counterexamples": [m_counter],
        }
        insight_id = save_insights(state, {"findings": [finding_payload]})["insights"][0]
        report_res = save_report(state, {
            "findings": [finding_payload],
            "questions": spec["questions"],
            "question_evidence": [m_storage, m_question, m_counter],
        })

    rendered_files = render(state)
    with store.locked():
        store.publish(state, rendered_files)
        (store.internal / DEMO_MARKER_NAME).write_text("personal-context-demo\n", encoding="utf-8")

    cli = format_cli(sys.executable, cli_script(), store.root)
    return {
        "demo": True,
        "lang": resolved_lang,
        "root": str(store.root),
        "memory_count": len(state["memories"]),
        "insight_id": insight_id,
        "report_id": report_res["id"],
        "sample_ids": {
            "decision": m_storage,
            "rejected_background": m_bg,
            "corrected_historical": m_old_val,
            "active_replacement": m_new_val,
            "open_question": m_question,
            "unverified_hypothesis": m_hyp,
        },
        "files": sorted(rendered_files.keys()),
        "index_markdown": rendered_files["INDEX.md"],
        "try_commands": [
            f"{cli} read index",
            f"{cli} search {spec['search_term']}",
            f"{cli} search {spec['historical_term']} --historical",
            f"{cli} read {m_storage}",
            f"{cli} read {report_res['id']}",
            f"{cli} share-review {report_res['id']}",
        ],
    }
