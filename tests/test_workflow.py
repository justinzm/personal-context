import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from personal_context.__main__ import main

REPO = Path(__file__).resolve().parents[1]


class Workflow(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.root = self.base / "private"
        self.catalog = self.base / "catalog.json"
        self.sessions = []
        self.today = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)

    def run_pc(self, *args, data=None, ok=True):
        env = dict(os.environ)
        if os.name != "nt":
            env["TZ"] = "Asia/Shanghai"
        result = subprocess.run(
            [sys.executable, "-m", "personal_context", "--root", str(self.root),
             "--catalog", str(self.catalog), *args], cwd=REPO, check=False,
            env=env, text=True, encoding="utf-8", capture_output=True,
            input=json.dumps(data, ensure_ascii=False) if data is not None else None,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return json.loads(result.stdout) if ok else result.stderr

    def session(self, session_id, project, messages=None, *, source="codex"):
        path = self.base / f"{session_id}-{source}.jsonl"
        if messages is not None:
            self.write_messages(path, messages)
        self.sessions.append({"id": session_id, "project": project, "source": source,
                              "updated": self.today.isoformat(), "file": path.name})
        self.catalog.write_text(json.dumps(self.sessions), encoding="utf-8")
        return path

    def write_messages(self, path, messages):
        path.write_text("".join(json.dumps({
            "id": str(message_id), "role": role, "text": content,
            "time": (self.today + timedelta(minutes=message_id)).isoformat(),
        }, ensure_ascii=False) + "\n" for message_id, role, content in messages), encoding="utf-8")

    def apply(self, memories=None, **payload):
        preview = self.run_pc("preview")
        scanned = [key for session in preview["sessions"] for key in session["pending"]]
        return self.run_pc("apply", data={"snapshot": preview["snapshot"], "scanned": scanned, "memories": memories or [], **payload})

    @staticmethod
    def memory(session, topic, text, *, kind="决策", **fields):
        return {"kind": kind, "topic": topic, "title": text, "summary": text,
                "detail": True, "evidence": [session["messages"][-1]["key"]], **fields}

    def test_S02_incremental_commit_is_repeatable_and_preserves_speaker(self):
        rows = [(1, "assistant", "备份原文件方便回滚"), (2, "user", "认可，先备份")]
        path = self.session("a", "personal", rows)
        self.session("a", "personal", rows, source="orca")
        self.run_pc("classify", "personal", "personal")
        session = self.run_pc("preview")["sessions"][0]
        self.assertEqual(len(session["messages"]), 2)
        memory = self.memory(session, "导入", "先备份原文件", attribution="adopted")
        memory["evidence"] = [m["key"] for m in session["messages"]]
        first = self.apply([memory])
        reference = first["memories"][0]
        self.assertEqual(self.run_pc("preview")["sessions"], [])
        rendered = self.run_pc("read", reference)["markdown"]
        self.assertIn("助手", rendered)
        self.assertIn("本人", rendered)
        self.write_messages(path, rows + [(3, "user", "取消联网步骤")])
        session = self.run_pc("preview")["sessions"][0]
        self.assertEqual(len(session["pending"]), 1)
        decision = self.memory(session, "联网", "取消联网步骤")
        snapshot = self.run_pc("preview")["snapshot"]
        command = ["pc.py", "--root", str(self.root), "--catalog", str(self.catalog), "apply"]
        proposal = {"snapshot": snapshot, "scanned": session["pending"], "memories": [decision]}
        write_text = Path.write_text
        generated = []

        def fail_after_event_writes(path, *args, **kwargs):
            if path.name == "INDEX.md" and generated:
                raise OSError("synthetic disk failure")
            written = write_text(path, *args, **kwargs)
            if path.parent.name == "events":
                generated.append(path)
            return written

        old_tz = os.environ.get("TZ")
        if os.name != "nt":
            os.environ["TZ"] = "Asia/Shanghai"
            if hasattr(time, "tzset"):
                time.tzset()
        try:
            with (patch.object(Path, "write_text", fail_after_event_writes),
                  patch.object(sys, "argv", command),
                  patch.object(sys, "stdin", io.StringIO(json.dumps(proposal))),
                  contextlib.redirect_stderr(io.StringIO())):
                previous_umask = os.umask(0o077)
                try:
                    self.assertEqual(main(), 1)
                finally:
                    os.umask(previous_umask)
        finally:
            if os.name != "nt":
                if old_tz is None:
                    os.environ.pop("TZ", None)
                else:
                    os.environ["TZ"] = old_tz
                if hasattr(time, "tzset"):
                    time.tzset()
        self.assertGreater(len(generated), 0)
        self.assertEqual(len(list((self.root / "memory/events").glob("*.md"))), 1)
        self.assertEqual(self.run_pc("preview")["sessions"][0]["pending"], session["pending"])
        self.apply([decision])
        self.assertEqual(self.run_pc("preview")["sessions"], [])
        self.assertEqual(len(list((self.root / "memory/events").glob("*.md"))), 2)

    def test_S04_S07_S08_immediate_pause_delete_and_restore(self):
        self.session("a", "personal", [(1, "user", "原计划先做松林")])
        self.session("b", "personal", [(1, "user", "现在先做石桥")])
        self.session("blocked", "personal", [(1, "user", "排除后不可导入")])
        self.run_pc("classify", "personal", "personal")
        batch_a = self.run_pc("preview", "--session", "a")
        a = batch_a["sessions"][0]
        old = self.run_pc("apply", "--session", "a", data={
            "snapshot": batch_a["snapshot"], "scanned": a["pending"], "memories": [
                self.memory(a, "优先项目", "原计划先做松林", kind="目标", dimension="目标与状态")],
        })["memories"][0]
        batch_b = self.run_pc("preview", "--session", "b", "--immediate")
        b = batch_b["sessions"][0]
        new = self.run_pc("apply", "--session", "b", "--immediate", data={
            "snapshot": batch_b["snapshot"], "scanned": b["pending"], "memories": [
                self.memory(b, "优先项目", "现在先做石桥", kind="目标", dimension="目标与状态")],
        })["memories"][0]
        self.assertIn("石桥", self.run_pc("read")["markdown"])
        self.assertNotIn("松林", self.run_pc("read")["markdown"])
        self.assertEqual(self.run_pc("preview", "--session", "b")["sessions"], [])
        self.assertEqual(self.run_pc("search", "石桥")["results"][0]["id"], new)
        self.assertIn("松林", self.run_pc("read", old)["markdown"])
        self.run_pc("backup", "before-delete")
        self.run_pc("pause")
        self.assertTrue(self.run_pc("read")["paused"])
        self.assertEqual(self.run_pc("preview")["sessions"], [])
        self.run_pc("delete", old)
        self.run_pc("exclude", "blocked")
        self.run_pc("restore", "before-delete")
        self.assertTrue(self.run_pc("status")["paused"])
        self.run_pc("resume")
        self.assertEqual(self.run_pc("preview")["sessions"], [])
        self.assertEqual(self.run_pc("search", "松林", "--historical")["results"], [])
        self.assertIn("石桥", self.run_pc("read", new)["markdown"])
        self.assertNotIn("松林", "".join(p.read_text(encoding="utf-8") for p in self.root.rglob("*.json")))

    def test_S05_S06_reminders_corrections_and_archive(self):
        self.session("a", "personal", [(1, "user", "需要离线索引")])
        path = self.session("b", "personal", [(2, "user", "工具支持增量索引")])
        self.run_pc("classify", "personal", "personal")
        sessions = {s["id"]: s for s in self.run_pc("preview")["sessions"]}
        question, tool = self.apply([
            self.memory(sessions["a"], "离线索引", "需要离线索引", kind="问题"),
            self.memory(sessions["b"], "工具", "工具支持增量索引", kind="事实"),
        ])["memories"]
        candidate = {"target": question, "evidence": [tool], "reply": "turn-1",
                     "text": "验证工具能否离线增量索引", "category": "问题匹配"}
        first = self.run_pc("remind", data=candidate)
        self.assertTrue(first["show"])
        self.assertFalse(self.run_pc("remind", data={**candidate, "reply": "turn-2"})["show"])
        self.write_messages(path, [(2, "user", "工具支持增量索引"), (3, "user", "有价值"),
                                   (4, "user", "别再提醒"), (5, "user", "已经解决"),
                                   (6, "user", "这个理解不对")])
        session = self.run_pc("preview")["sessions"][0]
        by_text = {m["text"]: m["key"] for m in session["messages"]}
        actions = [("valuable", question, "有价值"), ("stop", question, "别再提醒"),
                   ("archive", question, "已经解决"), ("correct", tool, "这个理解不对")]
        self.apply(feedback=[{"action": action, "target": target, "evidence": by_text[text]}
                             for action, target, text in actions])
        self.assertFalse(self.run_pc("remind", data={**candidate, "reply": "turn-3"})["show"])
        self.assertNotIn("需要离线索引", self.run_pc("read")["markdown"])
        self.assertIn("原判断已否定", self.run_pc("read", tool)["markdown"])
        self.assertEqual(self.run_pc("search", "工具支持增量索引")["results"], [])
        self.assertEqual(self.run_pc("preview")["sessions"], [])

    def test_S05_current_session_can_trigger_first_reminder_without_prior_write(self):
        self.session("a", "personal-a", [(1, "user", "旧问题需要离线增量索引")])
        self.session("b", "personal-b", [(2, "user", "工具提供离线增量索引")])
        self.run_pc("classify", "personal-a", "personal")
        self.run_pc("classify", "personal-b", "personal")
        a = self.run_pc("preview", "--session", "a")
        question = self.run_pc("apply", "--session", "a", data={
            "snapshot": a["snapshot"], "scanned": a["sessions"][0]["pending"],
            "memories": [self.memory(a["sessions"][0], "离线索引", "旧问题需要离线增量索引", kind="问题")],
        })["memories"][0]
        b = self.run_pc("preview", "--session", "b")["sessions"][0]
        candidate = {"target": question, "current_source": b["pending"][0],
                     "category": "跨项目复用", "text": "验证这个工具能否离线增量更新旧项目的索引"}
        self.assertTrue(self.run_pc("remind", "--session", "b", data=candidate)["show"])
        self.assertFalse(self.run_pc("remind", "--session", "b", data=candidate)["show"])
        self.assertEqual(self.run_pc("preview", "--session", "b")["sessions"][0]["pending"], b["pending"])

    def test_long_session_is_reviewed_in_chunks_without_losing_new_messages(self):
        rows = [(index, "user", f"第 {index} 条虚构发言") for index in range(1, 36)]
        self.session("long", "personal", rows)
        self.run_pc("classify", "personal", "personal")
        first = self.run_pc("preview", "--limit", "1")
        self.assertEqual(len(first["sessions"][0]["pending"]), 32)
        self.run_pc("apply", "--limit", "1", data={
            "snapshot": first["snapshot"], "scanned": first["sessions"][0]["pending"],
        })
        last = self.run_pc("preview", "--limit", "1")
        self.assertEqual(len(last["sessions"][0]["pending"]), 3)
        self.assertEqual(last["sessions"][0]["messages"][-1]["text"], "第 35 条虚构发言")
        self.run_pc("apply", "--limit", "1", data={
            "snapshot": last["snapshot"], "scanned": last["sessions"][0]["pending"],
        })
        self.assertEqual(self.run_pc("preview", "--limit", "1")["sessions"], [])

    def test_search_ranks_direct_subject_over_incidental_evidence(self):
        self.session("design", "personal", [(1, "user", "记忆和认知摘要分别用 Markdown 保存")])
        self.session("schedule", "personal", [(2, "user", "Markdown 已确认，现在定每日整理于 23 点")])
        self.run_pc("classify", "personal", "personal")
        by_id = {s["id"]: s for s in self.run_pc("preview")["sessions"]}
        direct, _ = self.apply([
            self.memory(by_id["design"], "存储", "Markdown 分开保存记忆和认知摘要"),
            self.memory(by_id["schedule"], "任务", "每日整理在 23 点运行"),
        ])["memories"]
        results = self.run_pc("search", "Markdown")["results"]
        self.assertEqual(results[0]["id"], direct)

    def test_time_window_limits_context_as_well_as_pending_messages(self):
        path = self.session("a", "personal", [(1, "user", "最近本人消息")])
        old = {"id": "old", "role": "user", "text": "较早的对话正文",
               "time": (self.today - timedelta(days=40)).isoformat()}
        path.write_text(json.dumps(old, ensure_ascii=False) + "\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
        self.run_pc("classify", "personal", "personal")
        batch = self.run_pc("preview", "--days", "3")
        self.assertEqual([m["text"] for m in batch["sessions"][0]["messages"]], ["最近本人消息"])
        backfill = self.run_pc("preview", "--session", "a")
        self.assertEqual(len(backfill["sessions"][0]["messages"]), 2)

    def test_S08_deletion_drops_raw_quote_and_keeps_unrelated_statement(self):
        self.session("orca", "personal", [(1, "user", "蓝色盒子放在左边，备份保留三份")], source="orca")
        self.run_pc("classify", "personal", "personal")
        source = self.run_pc("preview")["sessions"][0]
        ref = source["pending"][0]
        left, backups = self.apply([self.memory(source, "仓储", "蓝色盒子放左边",
                                                quotes={ref: "蓝色盒子放在左边"}),
                                    self.memory(source, "仓储", "备份保留三份",
                                                quotes={ref: "备份保留三份"})])["memories"]
        self.assertNotEqual(left, backups)
        self.run_pc("backup", "older")
        self.run_pc("delete", left)
        self.assertEqual(self.run_pc("delete", left)["deleted"], left)
        self.sessions[0]["aliases"] = ["orca"]
        self.sessions[0]["id"] = "native"
        self.catalog.write_text(json.dumps(self.sessions), encoding="utf-8")
        self.run_pc("restore", "older")
        self.assertEqual(self.run_pc("preview")["sessions"], [])
        self.assertIn("备份保留三份", self.run_pc("read", backups)["markdown"])
        for file in self.root.rglob("*.json"):
            self.assertNotIn("蓝色盒子", file.read_text(encoding="utf-8"))

    def test_S09_missed_update_replays_across_days_and_is_idempotent(self):
        path = self.session("a", "personal", [(1, "user", "星期一开始项目")])
        self.run_pc("classify", "personal", "personal")
        initial = self.run_pc("preview")["sessions"][0]
        first = self.apply([self.memory(initial, "项目", "星期一开始项目")])["memories"][0]
        self.run_pc("pause")
        elapsed = [(self.today - timedelta(days=2), "发现输入限制"),
                   (self.today - timedelta(days=1), "改为本地导入")]
        with path.open("a", encoding="utf-8") as transcript:
            for message_id, (time, content) in enumerate(elapsed, 2):
                transcript.write(json.dumps({"id": str(message_id), "role": "user",
                                             "time": time.isoformat(), "text": content},
                                            ensure_ascii=False) + "\n")
        self.assertEqual(self.run_pc("preview")["sessions"], [])
        self.run_pc("resume")
        batch = self.run_pc("preview")
        session = batch["sessions"][0]
        self.assertEqual(len(session["pending"]), 2)
        candidates = [{"kind": "事实", "topic": row["text"], "title": row["text"],
                       "summary": row["text"], "evidence": [row["key"]]}
                      for row in session["messages"] if row["key"] in session["pending"]]
        self.assertEqual(self.apply(candidates)["processed"], 2)
        self.assertEqual(self.apply()["processed"], 0)
        self.assertIn("星期一开始项目", self.run_pc("read", first)["markdown"])
        self.assertEqual(len(self.run_pc("search", "改为本地导入")["results"]), 1)

    def test_correcting_latest_goal_does_not_promote_old_goal(self):
        self.session("past", "personal", [(1, "user", "原先做松林")])
        self.session("present", "personal", [(2, "user", "新的目标做石桥")])
        self.run_pc("classify", "personal", "personal")
        candidates = [self.memory(s, "首要目标", s["messages"][0]["text"], kind="目标")
                      for s in self.run_pc("preview")["sessions"]]
        _, current = self.apply(candidates)["memories"]
        self.session("feedback", "work", [(3, "user", "更正含工作场景的私人说明")])
        self.run_pc("classify", "work", "work", "--allow")
        source = self.run_pc("preview")["sessions"][0]["pending"][0]
        self.apply(feedback=[{"target": current, "action": "correct", "evidence": source,
                              "note": "工作场景的私人说明"}])
        self.assertNotIn("原先做松林", self.run_pc("read")["markdown"])
        self.assertNotIn("新的目标做石桥", self.run_pc("read")["markdown"])
        self.run_pc("classify", "work", "work")
        self.assertNotIn("工作场景", self.run_pc("read", current)["markdown"])

    def test_S10_weekly_report_cites_counterexamples_and_excludes_generated_text(self):
        for sid, data in (("a", "在甲项目先验证离线部署"), ("b", "在乙项目先验证离线部署"),
                          ("c", "丙项目先验证云端容量")):
            self.session(sid, "personal", [(1, "user", data)])
        self.run_pc("classify", "personal", "personal")
        ids = self.apply([self.memory(row, row["id"], row["messages"][0]["text"], kind="决策")
                          for row in self.run_pc("preview")["sessions"]])["memories"]
        finding = {"title": "优先验证部署条件", "observation": "两次先验证离线部署",
                   "hypothesis": "仍需验证适用条件", "evidence": ids[:2],
                   "counterexamples": ids[2:], "limits": "有一次先验证云端容量"}
        insight = self.run_pc("insights", data={"findings": [finding]})["insights"][0]
        self.assertIn("反例", self.run_pc("read", insight)["markdown"])
        report = self.run_pc("report", data={
            "findings": [finding], "questions": ["这两次有什么共同约束？", "第三次的目标是什么？"],
            "question_evidence": ids,
        })
        markdown = self.run_pc("read", report["id"])["markdown"]
        self.assertIn("反例", markdown)
        self.assertIn("先验证云端容量", markdown)
        self.session("weekly", "personal", [(1, "assistant", "AI 周报推断"),
                                          (2, "user", "第一问：现场没网络。跳过第二问")])
        self.sessions[-1]["automation"] = True
        self.catalog.write_text(json.dumps(self.sessions), encoding="utf-8")
        reply = self.run_pc("preview")["sessions"][0]
        self.assertEqual([m["role"] for m in reply["messages"]], ["user"])
        response = self.apply([self.memory(reply, "项目约束", "现场没网络", kind="事实")])["memories"][0]
        markdown = self.run_pc("read", response)["markdown"]
        self.assertIn("现场没网络", markdown)
        self.assertNotIn("AI 周报推断", markdown)
        self.run_pc("delete", ids[0])
        self.run_pc("read", report["id"], ok=False)
        self.run_pc("read", insight, ok=False)

    def test_daily_insight_error_suggests_supported_categories_for_retry(self):
        self.session("test", "personal", [(1, "user", "断网时需要保留本地样例")])
        self.run_pc("classify", "personal", "personal")
        item = self.run_pc("preview")["sessions"][0]
        evidence = self.apply([self.memory(item, "本地样例", "断网时需要保留本地样例")])["memories"][0]
        error = self.run_pc("insights", data={"findings": [{
            "kind": "未定义类别", "title": "本地样例", "observation": "有测试记录",
            "evidence": [evidence], "limits": "目前仅有一条记录",
        }]}, ok=False)
        self.assertIn("问题匹配", error)
        self.assertIn("行为模式", error)

    def test_S10_automation_prompt_does_not_become_a_user_statement(self):
        self.session("weekly", "personal", [
            (1, "user", "PERSONAL_CONTEXT_AUTOMATION\n生成隔离验收周报。"),
            (2, "assistant", "AI 周报推断和访谈问题。"),
            (3, "user", "第一问：演示数据需要重置。第二问跳过。"),
            (4, "assistant", "AI 对访谈答案的总结。"),
        ])
        self.run_pc("classify", "personal", "personal")
        reply = self.run_pc("preview", "--session", "weekly")["sessions"][0]
        self.assertEqual([(m["role"], m["text"]) for m in reply["messages"]],
                         [("user", "第一问：演示数据需要重置。第二问跳过。")])

    def test_install_is_idempotent_and_reversible(self):
        home = self.base / "codex home"
        home.mkdir()
        instructions = home / "AGENTS.md"
        initial = "# 已有指令\r\n\r\n保持原样".encode()
        instructions.write_bytes(initial)
        instructions.chmod(0o644)
        self.run_pc("install", "--codex-home", str(home))
        installed = instructions.read_bytes()
        self.assertTrue(installed.startswith(initial))
        self.run_pc("install", "--codex-home", str(home))
        self.assertEqual(instructions.read_bytes(), installed)
        self.assertEqual(len(list((home / "skills").glob("*/SKILL.md"))), 3)
        self.run_pc("uninstall", "--codex-home", str(home))
        self.assertEqual(instructions.read_bytes(), initial)
        if os.name == "posix":
            self.assertEqual(instructions.stat().st_mode & 0o777, 0o644)
        self.assertEqual(list((home / "skills").glob("*/SKILL.md")), [])

    def test_staged_import_requires_sample_and_review_before_daily_ready(self):
        for index in range(4):
            self.session(f"sample-{index}", "personal", [(1, "user", f"虚构样本 {index}")])
        self.run_pc("classify", "personal", "personal")
        self.run_pc("stage", "start", "sample", ok=False)
        self.session("sample-4", "personal", [(1, "user", "第五条虚构样本")])
        self.run_pc("stage", "start", "sample")
        self.run_pc("stage", "start", "thirty-days", ok=False)
        self.run_pc("stage", "confirm", "已检查", ok=False)
        batch = self.run_pc("preview", "--staged")
        rows = batch["sessions"]
        self.assertEqual(len(rows), 5)
        self.run_pc("apply", "--staged", data={"snapshot": batch["snapshot"], "scanned": [r["pending"][0] for r in rows],
                                              "memories": []})
        self.run_pc("stage", "confirm", "核对五条虚构样本")
        self.run_pc("stage", "start", "three-days")
        self.run_pc("stage", "confirm", "核对三天内重叠")
        self.run_pc("ready", ok=False)
        self.run_pc("stage", "start", "thirty-days")
        self.run_pc("stage", "confirm", "核对三十天范围")
        self.assertTrue(self.run_pc("ready")["collection_since"])
        self.run_pc("pause")
        self.run_pc("ready", ok=False)

    def test_unconfirmed_sample_replaces_a_session_that_is_no_longer_permitted(self):
        for index in range(7):
            self.session(f"sample-{index}", "personal", [(1, "user", f"虚构样本 {index}")])
        self.session("sample-5", "excluded", source="orca")
        self.run_pc("classify", "personal", "personal")
        self.run_pc("classify", "excluded", "excluded")

        original = self.run_pc("stage", "start", "sample")["sessions"]
        self.assertEqual(original, [f"sample-{index}" for index in range(5)])
        self.run_pc("exclude", "sample-1")
        replacement = self.run_pc("stage", "start", "sample")["sessions"]
        self.assertEqual(replacement, ["sample-0", "sample-2", "sample-3", "sample-4", "sample-6"])

    def test_session_grant_covers_one_source_and_survives_aliases_without_widening_project(self):
        self.session("native", "external", [(1, "user", "授权读取本会话的项目决定")])
        self.session("neighbor", "external")
        self.sessions[0]["aliases"] = ["orca_session_id:approved"]
        self.catalog.write_text(json.dumps(self.sessions), encoding="utf-8")
        self.run_pc("allow-session", "orca_session_id:approved")
        self.sessions[1]["aliases"] = ["orca_session_id:approved"]
        self.catalog.write_text(json.dumps(self.sessions), encoding="utf-8")
        batch = self.run_pc("preview")
        self.assertEqual([s["id"] for s in batch["sessions"]], ["native"])
        memory = self.apply([self.memory(batch["sessions"][0], "范围", "项目决定")])["memories"][0]
        self.run_pc("backup", "authorized")
        self.run_pc("classify", "external", "excluded")
        self.assertEqual(self.run_pc("preview")["sessions"], [])
        self.run_pc("read", memory, ok=False)
        self.run_pc("classify", "external", "unknown")
        self.assertIn("项目决定", self.run_pc("read", memory)["markdown"])
        self.run_pc("revoke-session", "native")
        self.run_pc("restore", "authorized")
        self.run_pc("read", memory, ok=False)
        self.assertEqual(self.run_pc("preview")["sessions"], [])

    def test_restore_applies_exclusion_to_a_historical_source_alias(self):
        self.session("native", "personal", [(1, "user", "需排除的已知历史聊天")])
        self.sessions[0]["aliases"] = ["orca_session_id:history"]
        self.catalog.write_text(json.dumps(self.sessions), encoding="utf-8")
        self.run_pc("classify", "personal", "personal")
        self.run_pc("backup", "empty")
        batch = self.run_pc("preview")["sessions"][0]
        memory = self.apply([self.memory(batch, "范围", "历史聊天")])["memories"][0]
        self.run_pc("backup", "with-memory")
        self.run_pc("restore", "empty")
        self.sessions[0]["aliases"] = []
        self.catalog.write_text(json.dumps(self.sessions), encoding="utf-8")
        self.run_pc("exclude", "orca_session_id:history")
        self.run_pc("restore", "with-memory")
        self.run_pc("read", memory, ok=False)
        self.assertEqual(self.run_pc("preview")["sessions"], [])

    def test_S01_discovery_and_exclusions_precede_body_reads(self):
        secret = "ghp_" + "A" * 36
        self.session("a", "personal", [(1, "user", "保留原文件 password=" + secret)])
        self.session("b", "personal")
        self.session("work", "work")
        self.session("unknown", "unknown")
        self.session("excluded", "excluded")
        self.run_pc("init")
        self.assertEqual(len(self.run_pc("discover")), 4)
        self.assertEqual(self.run_pc("preview")["sessions"], [])
        self.run_pc("classify", "personal", "personal")
        self.run_pc("classify", "work", "work")
        self.run_pc("classify", "excluded", "excluded")
        self.run_pc("exclude", "b")
        self.run_pc("init")
        preview = self.run_pc("preview")
        self.assertEqual([s["id"] for s in preview["sessions"]], ["a"])
        self.assertIn("[凭证已过滤]", str(preview))
        self.assertNotIn(secret, str(preview))
        self.write_messages(self.base / "work-codex.jsonl", [(1, "user", "保留审批依据 --password demo-fake-credential")])
        self.run_pc("classify", "work", "work", "--allow")
        preview = self.run_pc("preview")
        self.assertEqual({s["id"] for s in preview["sessions"]}, {"a", "work"})
        self.assertNotIn("demo-fake-credential", str(preview))
        self.assertNotIn(secret, "".join(p.read_text(encoding="utf-8") for p in self.root.rglob("*.json")))


if __name__ == "__main__":
    unittest.main()
