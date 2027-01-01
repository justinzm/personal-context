import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from personal_context.__main__ import main
from personal_context.sources import is_absolute_project, orca_db_path, orca_inventory


class LiveSourceFormats(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.root = self.home / "private"
        self.codex = self.home / ".codex"
        self.codex.mkdir()
        self.orca = orca_db_path(home=self.home, env={})
        self.orca.parent.mkdir(parents=True)
        self.project = str(self.home / "project")
        now = int(datetime.now().timestamp() * 1000)
        with contextlib.closing(sqlite3.connect(self.codex / "state_5.sqlite")) as db, db:
            db.execute("""CREATE TABLE threads (
                id, cwd, updated_at, rollout_path, thread_source, history_mode,
                archived, attached_thread_parent_id, source
            )""")
            db.execute("INSERT INTO threads VALUES ('native', ?, ?, '', 'user', 'paginated', 0, NULL, 'cli')",
                       (self.project, now // 1000))
        with contextlib.closing(sqlite3.connect(self.codex / "thread_history_1.sqlite")) as db, db:
            db.execute("""CREATE TABLE thread_items (thread_id, turn_id, item_id,
                created_at_ms, item_type, item_json, rollout_ordinal)""")
            body = json.dumps({"clientId": "client1", "content": [{"type": "text", "text": "原始本人消息"}]})
            db.execute("INSERT INTO thread_items VALUES ('native', 'turn1', '1', ?, 'userMessage', ?, 1)", (now, body))
            body = json.dumps({"phase": "final_answer", "text": "先保留备份"})
            db.execute("INSERT INTO thread_items VALUES ('native', 'turn1', '2', ?, 'agentMessage', ?, 2)",
                       (now + 1_000, body))
        with contextlib.closing(sqlite3.connect(self.orca)) as db, db:
            db.executescript("""
                CREATE TABLE agent_session_records (session_id, adopted_native_id, record_json);
                CREATE TABLE agent_session_background (session_id);
                CREATE TABLE journal_items (session_id, item_id, message_role, payload_json,
                    hidden, root, command_entry, kind, ordinal, legacy_provider_item_key, codex_turn_id);
            """)
            meta = {"provider": "codex", "launchDirectory": self.project, "updatedAt": now}
            db.execute("INSERT INTO agent_session_records VALUES ('orca', 'native', ?)", (json.dumps(meta),))
            for index, (identifier, role, turn, message) in enumerate((
                ("journal:client1", "user", None, "原始本人消息"),
                ("codex:native:turn1:3", "assistant", "turn1", "先保留备份"),
                ("journal:client2", "user", None, "先保留备份"),
                ("journal:client3", "user", None, "Orca 尚未同步的本人回复"),
            ), 1):
                item = {"observedAt": now + index * 1000, "body": {
                    "blocks": [{"type": "text", "text": message}]}}
                db.execute("INSERT INTO journal_items VALUES ('orca', ?, ?, ?, 0, 1, 0, 'message', ?, NULL, ?)",
                           (identifier, role, json.dumps(item), index, turn))
        self.addCleanup(os.umask, os.umask(0o077))

    def pc(self, *args, data=None):
        output = io.StringIO()
        with (patch.object(Path, "home", return_value=self.home),
              patch.dict(os.environ, {}, clear=True),
              patch.object(sys, "argv", ["pc.py", "--root", str(self.root), *args]),
              patch.object(sys, "stdin", io.StringIO(json.dumps(data))),
              contextlib.redirect_stdout(output)):
            self.assertEqual(main(), 0)
        return json.loads(output.getvalue())

    def test_S02_S10_merge_codex_and_orca_messages_by_native_identity(self):
        self.pc("classify", self.project, "personal")
        batch = self.pc("preview", "--session", "orca_session_id:orca")
        self.assertEqual(len(batch["sessions"]), 1)
        rows = batch["sessions"][0]["messages"]
        self.assertEqual([(row["role"], row["text"]) for row in rows], [
            ("user", "原始本人消息"), ("assistant", "先保留备份"),
            ("user", "先保留备份"), ("user", "Orca 尚未同步的本人回复"),
        ])
        self.assertEqual(rows[-1]["origin"], "orca")
        self.pc("exclude", "orca_session_id:orca")
        self.assertEqual(self.pc("preview", "--session", "native")["sessions"], [])


    def test_native_sync_does_not_reintroduce_an_erased_orca_message(self):
        history = self.codex / "thread_history_1.sqlite"
        with contextlib.closing(sqlite3.connect(history)) as db, db:
            initial = db.execute("SELECT * FROM thread_items WHERE item_type='userMessage'").fetchone()
            db.execute("DELETE FROM thread_items WHERE item_type='userMessage'")
        self.pc("classify", self.project, "personal")
        batch = self.pc("preview", "--session", "orca_session_id:orca")
        first = next(row for row in batch["sessions"][0]["messages"] if row["text"] == "原始本人消息")
        self.assertEqual(first["origin"], "orca")
        memory = self.pc("apply", "--session", "orca_session_id:orca", data={
            "snapshot": batch["snapshot"], "scanned": [first["key"]],
            "memories": [{"kind": "事实", "topic": "合并", "title": "原始本人消息",
                          "summary": "原始本人消息", "evidence": [first["key"]]}],
        })["memories"][0]
        self.pc("delete", memory)
        with contextlib.closing(sqlite3.connect(history)) as db, db:
            db.execute("INSERT INTO thread_items VALUES (?, ?, ?, ?, ?, ?, ?)", initial)
        final = self.pc("preview", "--session", "native")
        self.assertNotIn("原始本人消息", json.dumps(final, ensure_ascii=False))
        self.assertIn("Orca 尚未同步的本人回复", json.dumps(final, ensure_ascii=False))

    def test_orca_db_path_and_absolute_project_detection(self):
        appdata = self.home / "custom-roaming"
        expected_win = appdata / "orca/agent-session-domain.db"
        expected_win.parent.mkdir(parents=True)
        expected_win.touch()
        self.assertEqual(orca_db_path(windows=True, home=self.home, env={"APPDATA": str(appdata)}), expected_win)
        self.assertEqual(
            orca_db_path(windows=True, home=self.home, env={}),
            self.home / "AppData/Roaming/orca/agent-session-domain.db",
        )
        self.assertEqual(
            orca_db_path(windows=False, home=self.home, env={"APPDATA": str(appdata)}),
            self.home / "Library/Application Support/Orca/agent-session-domain.db",
        )

        self.assertTrue(is_absolute_project(r"C:\Users\win\repo", windows=True))
        self.assertTrue(is_absolute_project("D:/PersonalContext", windows=True))
        self.assertTrue(is_absolute_project(r"\\server\share\repo", windows=True))
        self.assertTrue(is_absolute_project("~/repo", windows=True))
        self.assertFalse(is_absolute_project("folder:cf9a98ec-f7a1-4915-a867-996ecf151542", windows=True))
        self.assertFalse(is_absolute_project("relative/repo", windows=True))

        self.assertTrue(is_absolute_project("/Users/mac/repo", windows=False))
        self.assertTrue(is_absolute_project("~/repo", windows=False))
        self.assertFalse(is_absolute_project(r"C:\Users\win\repo", windows=False))

    def test_orca_inventory_handles_folder_workspace_id_fallback(self):
        from personal_context.sources import Session

        win_db = self.home / "folder-test.db"
        now = int(datetime.now().timestamp() * 1000)
        with contextlib.closing(sqlite3.connect(win_db)) as db, db:
            db.executescript("""
                CREATE TABLE agent_session_records (session_id, adopted_native_id, record_json);
                CREATE TABLE agent_session_background (session_id);
            """)
            meta_folder = {
                "provider": "codex", "launchDirectory": "",
                "location": {"workspaceId": "folder:cf9a98ec-f7a1-4915-a867-996ecf151542"},
                "updatedAt": now,
            }
            db.execute("INSERT INTO agent_session_records VALUES ('orca-f', 'native-f', ?)", (json.dumps(meta_folder),))
        canonical = Session("native-f", self.project, datetime.now().astimezone(),
                            "codex-db", self.codex / "thread_history_1.sqlite", "codex")
        found = orca_inventory(win_db, [canonical])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].project, str(Path(self.project).resolve()))
        self.assertIn("orca_session_id:orca-f", canonical.aliases)

    def test_canonical_project_strips_windows_verbatim_prefix(self):
        from personal_context.sources import canonical_project

        self.assertEqual(
            canonical_project(r"\\?\D:\PersonalContext", windows=True),
            str(Path(r"D:\PersonalContext").resolve()) if os.name == "nt" else r"D:\PersonalContext",
        )
        self.assertEqual(
            canonical_project(r"\\?\UNC\server\share\repo", windows=True),
            r"\\server\share\repo",
        )
        self.assertEqual(
            canonical_project(r"D:\PersonalContext", windows=True),
            str(Path(r"D:\PersonalContext").resolve()) if os.name == "nt" else r"D:\PersonalContext",
        )

    def test_claude_inventory_messages_and_orca_dedup(self):
        claude_home = self.home / ".claude"
        project_path = str((self.home / "my-hyphen-project").resolve())
        proj_dir = claude_home / "projects" / "-encoded-my-hyphen-project"
        proj_dir.mkdir(parents=True)
        now_dt = datetime.now().astimezone()
        now_ms = int(now_dt.timestamp() * 1000)

        # Primary Claude session with user text, tool_result noise, thinking/tool_use, assistant text, and meta
        claude_sid = "3b3fce9c-e6a0-44db-b415-d38a673b9fc8"
        claude_jsonl = proj_dir / f"{claude_sid}.jsonl"
        claude_rows = [
            {"type": "queue-operation", "operation": "enqueue", "sessionId": claude_sid,
             "timestamp": now_dt.isoformat()},
            {"type": "user", "uuid": "u-1", "sessionId": claude_sid, "cwd": project_path,
             "isSidechain": False, "timestamp": now_dt.isoformat(),
             "message": {"role": "user", "content": [{"type": "text", "text": "决定采用本地 SQLite 存储"}]}},
            {"type": "user", "uuid": "u-tool", "sessionId": claude_sid, "cwd": project_path,
             "isSidechain": False, "timestamp": now_dt.isoformat(),
             "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}},
            {"type": "user", "uuid": "u-meta", "sessionId": claude_sid, "cwd": project_path,
             "isSidechain": False, "isMeta": True, "timestamp": now_dt.isoformat(),
             "message": {"role": "user", "content": "<command-name>/clear</command-name>"}},
            {"type": "assistant", "uuid": "a-think", "sessionId": claude_sid, "cwd": project_path,
             "isSidechain": False, "timestamp": now_dt.isoformat(),
             "message": {"role": "assistant", "content": [{"type": "thinking", "thinking": "内部思考"}]}},
            {"type": "assistant", "uuid": "39017b0d-37a3-426c-9206-a6b7f3446b8e",
             "sessionId": claude_sid, "cwd": project_path, "isSidechain": False,
             "timestamp": now_dt.isoformat(),
             "message": {"role": "assistant", "content": [
                 {"type": "tool_use", "id": "t1", "name": "Read", "input": {}},
                 {"type": "text", "text": "建议补充事务回滚测试"},
             ]}},
        ]
        claude_jsonl.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in claude_rows) + "\n",
                                encoding="utf-8")

        # Subagent & sidechain sessions must be excluded
        (proj_dir / "agent-sub1.jsonl").write_text(
            json.dumps({"type": "user", "uuid": "s1", "sessionId": "agent-sub1", "cwd": project_path,
                        "timestamp": now_dt.isoformat(),
                        "message": {"role": "user", "content": "子代理输入"}}) + "\n",
            encoding="utf-8",
        )
        (proj_dir / "sidechain-1.jsonl").write_text(
            json.dumps({"type": "user", "uuid": "sc1", "sessionId": "sidechain-1", "cwd": project_path,
                        "isSidechain": True, "timestamp": now_dt.isoformat(),
                        "message": {"role": "user", "content": "侧链输入"}}) + "\n",
            encoding="utf-8",
        )

        # Mirror the same Claude session in Orca with synthetic user item_id and block:<uuid>:1 assistant item_id
        with contextlib.closing(sqlite3.connect(self.orca)) as db, db:
            meta = {"provider": "claude", "launchDirectory": "",
                    "location": {"workspaceId": f"ws::{project_path}"}, "updatedAt": now_ms}
            db.execute("INSERT INTO agent_session_records VALUES ('orca-claude', ?, ?)",
                       (claude_sid, json.dumps(meta)))
            db.execute("INSERT INTO journal_items VALUES ('orca-claude', ?, 'user', ?, 0, 1, 0, 'message', 1, NULL, NULL)",
                       ("orca:1797554912953-a2b4a61e", json.dumps({
                           "observedAt": now_ms + 500,
                           "body": {"blocks": [{"type": "text", "text": "决定采用本地 SQLite 存储"}]},
                       })))
            db.execute("INSERT INTO journal_items VALUES ('orca-claude', ?, 'assistant', ?, 0, 1, 0, 'message', 2, NULL, NULL)",
                       (f"claude:{claude_sid}:block%3A39017b0d-37a3-426c-9206-a6b7f3446b8e%3A1", json.dumps({
                           "observedAt": now_ms + 1000,
                           "body": {"blocks": [{"type": "text", "text": "建议补充事务回滚测试"}]},
                       })))

        discovered = {item["project"]: item["sessions"] for item in self.pc("discover")}
        self.assertEqual(discovered.get(project_path), 1)

        self.pc("classify", project_path, "personal")
        batch = self.pc("preview", "--session", "orca_session_id:orca-claude")
        self.assertEqual(len(batch["sessions"]), 1)
        self.assertEqual(batch["sessions"][0]["id"], claude_sid)
        rows = batch["sessions"][0]["messages"]
        self.assertEqual([(r["role"], r["text"]) for r in rows], [
            ("user", "决定采用本地 SQLite 存储"),
            ("assistant", "建议补充事务回滚测试"),
        ])

        # Exclude via Orca alias must block native Claude session too
        self.pc("exclude", "orca_session_id:orca-claude")
        self.assertEqual(self.pc("preview", "--session", claude_sid)["sessions"], [])

    def test_install_and_uninstall_target_claude(self):
        claude_home = self.home / ".claude"
        claude_home.mkdir()
        rules = claude_home / "CLAUDE.md"
        initial = "# 已有 Claude 规则\r\n\r\n保持不变".encode()
        rules.write_bytes(initial)
        res = self.pc("install", "--target", "claude", "--claude-home", str(claude_home))
        self.assertTrue(res["installed"])
        installed = rules.read_bytes()
        self.assertTrue(installed.startswith(initial))
        self.assertEqual(len(list((claude_home / "skills").glob("*/SKILL.md"))), 3)
        # Idempotent
        self.pc("install", "--target", "claude", "--claude-home", str(claude_home))
        self.assertEqual(rules.read_bytes(), installed)
        # Uninstall restores exact original bytes
        self.pc("uninstall", "--target", "claude", "--claude-home", str(claude_home))
        self.assertEqual(rules.read_bytes(), initial)
        self.assertEqual(list((claude_home / "skills").glob("*/SKILL.md")), [])

    def _create_ag_root(self, root: Path, summaries: list[tuple[str, str, str, str, int]],
                        transcripts: dict[str, list[dict[str, object]]]) -> None:
        root.mkdir(parents=True, exist_ok=True)
        with contextlib.closing(sqlite3.connect(root / "conversation_summaries.db")) as db, db:
            db.execute("""CREATE TABLE conversation_summaries (
                conversation_id TEXT PRIMARY KEY,
                workspace_uris TEXT NOT NULL DEFAULT '',
                last_modified_time DATETIME NOT NULL,
                parent_conversation_id TEXT NOT NULL DEFAULT '',
                nesting_depth INTEGER NOT NULL DEFAULT 0
            )""")
            db.executemany("INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?)", summaries)
        for cid, rows in transcripts.items():
            logs = root / "brain" / cid / ".system_generated" / "logs"
            logs.mkdir(parents=True, exist_ok=True)
            (logs / "transcript_full.jsonl").write_text(
                "\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                encoding="utf-8",
            )

    def test_antigravity_inventory_messages_and_orca_dedup(self):
        now_dt = datetime.now().astimezone()
        now_ms = int(now_dt.timestamp() * 1000)
        ag_project = str((self.home / "ag workspace").resolve())
        ag_uri = Path(ag_project).as_uri()
        scratch_uri = (self.home / "Library/Application Support/orca/chat-scratch/abc").as_uri()

        ag_cid = "961b28d1-8378-40d9-a290-bba5ba8a4703"
        sub_cid = "subagent-1111-2222-3333-444444444444"
        hollow_cid = "hollow-1111-2222-3333-444444444444"
        nowork_cid = "nowork-1111-2222-3333-444444444444"

        # Desktop root has hollow summary (no brain) + workspace-less chat
        self._create_ag_root(
            self.home / ".gemini/antigravity",
            [
                (hollow_cid, json.dumps([ag_uri]), now_dt.isoformat(), "", 0),
                (nowork_cid, "", now_dt.isoformat(), "", 0),
            ],
            {
                nowork_cid: [
                    {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT",
                     "created_at": now_dt.isoformat(), "content": "无工作区对话记录"},
                ],
            },
        )
        # Orca agy-sessions root has main session + subagent session + scratch workspace
        orca_agy_root = (
            self.home / "Library/Application Support/orca/agy-sessions/ee86154c"
            if os.name != "nt" else self.home / "AppData/Roaming/orca/agy-sessions/ee86154c"
        )
        self._create_ag_root(
            orca_agy_root,
            [
                (ag_cid, json.dumps([scratch_uri, ag_uri]), now_dt.isoformat(), "", 0),
                (sub_cid, json.dumps([ag_uri]), now_dt.isoformat(), ag_cid, 1),
            ],
            {
                ag_cid: [
                    {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT",
                     "created_at": now_dt.isoformat(), "content": "确定保留离线优先策略"},
                    {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE",
                     "created_at": now_dt.isoformat(), "thinking": "中间思考", "tool_calls": [{"name": "read_file"}]},
                    {"step_index": 2, "source": "MODEL", "type": "GENERIC",
                     "created_at": now_dt.isoformat(), "content": "命令输出日志"},
                    {"step_index": 3, "source": "MODEL", "type": "PLANNER_RESPONSE",
                     "created_at": now_dt.isoformat(), "response_id": "resp-3",
                     "content": "同意，离线优先并增加本地校验"},
                ],
                sub_cid: [
                    {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT",
                     "created_at": now_dt.isoformat(), "content": "子代理内部提示"},
                ],
            },
        )

        # Mirror ag_cid in Orca journal
        with contextlib.closing(sqlite3.connect(self.orca)) as db, db:
            meta = {"provider": "antigravity", "launchDirectory": "",
                    "location": {"workspaceId": "folder:abc"}, "updatedAt": now_ms}
            db.execute("INSERT INTO agent_session_records VALUES ('orca-ag', ?, ?)",
                       (ag_cid, json.dumps(meta)))
            db.execute("INSERT INTO journal_items VALUES ('orca-ag', ?, 'user', ?, 0, 1, 0, 'message', 1, NULL, NULL)",
                       ("orca:1798784237210-741de331", json.dumps({
                           "observedAt": now_ms + 500,
                           "body": {"blocks": [{"type": "text", "text": "确定保留离线优先策略"}]},
                       })))
            db.execute("INSERT INTO journal_items VALUES ('orca-ag', ?, 'assistant', ?, 0, 1, 0, 'message', 2, ?, NULL)",
                       ("legacy:antigravity:xxx", json.dumps({
                           "observedAt": now_ms + 1000,
                           "body": {"blocks": [{"type": "text", "text": "同意，离线优先并增加本地校验"}]},
                       }), "message%3A%5B%22step-3%22%2C%22assistant%22%5D"))

        discovered = {item["project"]: item["sessions"] for item in self.pc("discover")}
        self.assertEqual(discovered.get(ag_project), 1)
        self.assertEqual(discovered.get("antigravity:no-workspace"), 1)

        self.pc("classify", ag_project, "personal")
        batch = self.pc("preview", "--session", "orca_session_id:orca-ag")
        self.assertEqual(len(batch["sessions"]), 1)
        self.assertEqual(batch["sessions"][0]["id"], ag_cid)
        rows = batch["sessions"][0]["messages"]
        self.assertEqual([(r["role"], r["text"]) for r in rows], [
            ("user", "确定保留离线优先策略"),
            ("assistant", "同意，离线优先并增加本地校验"),
        ])

        # Exclude via native conversation ID blocks Orca mirror too
        self.pc("exclude", ag_cid)
        self.assertEqual(self.pc("preview", "--session", "orca_session_id:orca-ag")["sessions"], [])

    def test_install_and_uninstall_target_antigravity_and_all(self):
        ag_home = self.home / ".gemini"
        ag_home.mkdir()
        rules = ag_home / "GEMINI.md"
        initial = "# 已有 Gemini 规则\n\n保持原样\n".encode()
        rules.write_bytes(initial)
        claude_home = self.home / ".claude"
        cursor_home = self.home / ".cursor"

        res = self.pc("install", "--target", "all",
                      "--codex-home", str(self.codex),
                      "--claude-home", str(claude_home),
                      "--antigravity-home", str(ag_home),
                      "--cursor-home", str(cursor_home))
        self.assertTrue(res["installed"])
        self.assertEqual(set(res["targets"].keys()), {"codex", "claude", "antigravity", "cursor"})
        self.assertTrue(rules.read_bytes().startswith(initial))
        self.assertEqual(len(list((ag_home / "config/skills").glob("*/SKILL.md"))), 3)
        self.assertEqual(len(list((claude_home / "skills").glob("*/SKILL.md"))), 3)
        self.assertEqual(len(list((self.codex / "skills").glob("*/SKILL.md"))), 3)
        self.assertEqual(len(list((cursor_home / "skills").glob("*/SKILL.md"))), 3)
        self.assertTrue((cursor_home / "rules/personal-context.mdc").is_file())

        self.pc("uninstall", "--target", "all",
                "--codex-home", str(self.codex),
                "--claude-home", str(claude_home),
                "--antigravity-home", str(ag_home),
                "--cursor-home", str(cursor_home))
        self.assertEqual(rules.read_bytes(), initial)
        self.assertEqual(list((ag_home / "config/skills").glob("*/SKILL.md")), [])
        self.assertFalse((claude_home / "CLAUDE.md").exists())
        self.assertFalse((self.codex / "AGENTS.md").exists())
        self.assertFalse((cursor_home / "rules/personal-context.mdc").exists())

    def test_claude_session_start_hook_install_runtime_and_uninstall(self):
        claude_home = self.home / ".claude"
        claude_home.mkdir()
        settings = claude_home / "settings.json"
        existing = {
            "outputStyle": "concise",
            "hooks": {
                "SessionStart": [{"hooks": [{"type": "command", "command": "echo existing"}]}],
            },
        }
        settings.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")

        installed = self.pc("install", "--target", "claude", "--claude-home", str(claude_home), "--with-hook")
        self.assertTrue(installed["hook_installed"])
        loaded = json.loads(settings.read_text(encoding="utf-8"))
        self.assertEqual(loaded["outputStyle"], "concise")
        self.assertEqual(len(loaded["hooks"]["SessionStart"]), 2)

        # Idempotent reinstall does not duplicate hook entry
        self.pc("install", "--target", "claude", "--claude-home", str(claude_home), "--with-hook")
        loaded_again = json.loads(settings.read_text(encoding="utf-8"))
        self.assertEqual(len(loaded_again["hooks"]["SessionStart"]), 2)

        # Runtime hook injects session_id context when active and stays silent when paused
        out = self.pc("hook", "claude-session-start", data={"session_id": "claude-live-123"})
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("claude-live-123", ctx)
        self.pc("pause")
        self.assertEqual(self.pc("hook", "claude-session-start", data={"session_id": "claude-live-123"}), {})
        self.pc("resume")

        # Uninstall removes only PersonalContext's hook entry and preserves existing hooks
        self.pc("uninstall", "--target", "claude", "--claude-home", str(claude_home))
        cleaned = json.loads(settings.read_text(encoding="utf-8"))
        self.assertEqual(cleaned["outputStyle"], "concise")
        self.assertEqual(cleaned["hooks"]["SessionStart"], existing["hooks"]["SessionStart"])

    def test_cursor_vscdb_composer_kv_legacy_chat_transcripts_and_install(self):
        from personal_context.sources import _normalize_cursor_slug

        now_dt = datetime.now().astimezone()
        now_ms = int(now_dt.timestamp() * 1000)

        cursor_user = (
            self.home / "AppData/Roaming/Cursor/User"
            if os.name == "nt"
            else self.home / "Library/Application Support/Cursor/User"
        )
        global_dir = cursor_user / "globalStorage"
        ws_dir = cursor_user / "workspaceStorage" / "hash-alpha-01"
        global_dir.mkdir(parents=True)
        ws_dir.mkdir(parents=True)

        proj_alpha = self.home / "cursor-hyphen-repo"
        proj_alpha.mkdir()
        proj_alpha_str = str(proj_alpha.resolve())
        (ws_dir / "workspace.json").write_text(
            json.dumps({"folder": proj_alpha.resolve().as_uri()}),
            encoding="utf-8",
        )

        comp_kv_id = "cursor-comp-kv-01"
        comp_ws_id = "cursor-comp-ws-02"
        chat_tab_id = "cursor-chat-tab-03"
        empty_comp_id = "cursor-comp-empty-04"

        with contextlib.closing(sqlite3.connect(global_dir / "state.vscdb")) as db, db:
            db.execute("CREATE TABLE cursorDiskKV (key TEXT PRIMARY KEY, value TEXT)")
            db.execute(
                "INSERT INTO cursorDiskKV VALUES (?, ?)",
                (
                    f"composerData:{comp_kv_id}",
                    json.dumps({
                        "composerId": comp_kv_id,
                        "lastUpdatedAt": now_ms,
                        "fullConversationHeadersOnly": [
                            {"bubbleId": "b-user-1", "type": 1},
                            {"bubbleId": "b-thought", "type": 2},
                            {"bubbleId": "b-ai-2", "type": 2},
                        ],
                    }),
                ),
            )
            db.executemany(
                "INSERT INTO cursorDiskKV VALUES (?, ?)",
                [
                    (
                        f"bubbleId:{comp_kv_id}:b-ai-2",
                        json.dumps({
                            "type": 2,
                            "text": "Adopted read-only SQLite WAL inspection.",
                            "createdAt": now_ms + 2000,
                        }),
                    ),
                    (
                        f"bubbleId:{comp_kv_id}:b-thought",
                        json.dumps({
                            "type": 2,
                            "isThought": True,
                            "text": "Internal reasoning block",
                            "createdAt": now_ms + 1000,
                        }),
                    ),
                    (
                        f"bubbleId:{comp_kv_id}:b-user-1",
                        json.dumps({
                            "type": 1,
                            "rawText": "<user_query>\nKeep Cursor SQLite strictly read-only.\n</user_query>",
                            "createdAt": now_ms,
                        }),
                    ),
                ],
            )

        with contextlib.closing(sqlite3.connect(ws_dir / "state.vscdb")) as db, db:
            db.execute("CREATE TABLE ItemTable (key TEXT PRIMARY KEY, value TEXT)")
            db.execute(
                "INSERT INTO ItemTable VALUES ('composer.composerData', ?)",
                (
                    json.dumps({
                        "allComposers": [
                            {"composerId": comp_kv_id, "lastUpdatedAt": now_ms},
                            {"composerId": empty_comp_id, "lastUpdatedAt": now_ms},
                            {
                                "composerId": comp_ws_id,
                                "lastUpdatedAt": now_ms - 5000,
                                "conversation": [
                                    {"bubbleId": "w1", "type": 1, "text": "Inline workspace composer turn"},
                                    {"bubbleId": "w2", "type": 2, "text": "Inline workspace assistant reply"},
                                ],
                            },
                        ],
                    }),
                ),
            )
            db.execute(
                "INSERT INTO ItemTable VALUES ('workbench.panel.aichat.view.aichat.chatdata', ?)",
                (
                    json.dumps({
                        "tabs": [{
                            "tabId": chat_tab_id,
                            "lastSendTime": now_ms - 9000,
                            "bubbles": [
                                {"id": "c1", "type": "user", "initText": "Legacy Cursor chat question"},
                                {"id": "c2", "type": "ai", "rawText": "Legacy Cursor chat answer"},
                            ],
                        }],
                    }),
                ),
            )

        # Also create ~/.cursor/projects/<slug>/agent-transcripts/<sid>/<sid>.jsonl for a second project
        proj_beta = self.home / "cursor-cli-beta"
        proj_beta.mkdir()
        proj_beta_str = str(proj_beta.resolve())
        slug_beta = _normalize_cursor_slug(proj_beta_str)
        at_dir = self.home / ".cursor/projects" / slug_beta / "agent-transcripts"
        cli_sid = "cursor-agent-jsonl-05"
        (at_dir / cli_sid).mkdir(parents=True)
        (at_dir / cli_sid / f"{cli_sid}.jsonl").write_text(
            "\n".join([
                json.dumps({
                    "role": "user",
                    "message": {"content": [{"type": "text", "text": "<user_query>\nPrefer stdlib GIF89a encoder.\n</user_query>"}]},
                }),
                json.dumps({
                    "role": "assistant",
                    "message": {"content": [
                        {"type": "tool_use", "name": "Shell", "input": {"cmd": "pytest"}},
                        {"type": "text", "text": "Verified pure-stdlib LZW bitstream."},
                    ]},
                }),
            ]) + "\n",
            encoding="utf-8",
        )
        # Subagent transcripts under subagents/ must be ignored
        (at_dir / "subagents").mkdir(parents=True)
        (at_dir / "subagents" / "sub-1.jsonl").write_text(
            json.dumps({"role": "user", "text": "Should not be discovered"}) + "\n",
            encoding="utf-8",
        )

        discovered = {item["project"]: item["sessions"] for item in self.pc("discover")}
        self.assertEqual(discovered.get(proj_alpha_str), 3)
        self.assertEqual(discovered.get(proj_beta_str), 1)

        self.pc("classify", proj_alpha_str, "personal")
        self.pc("classify", proj_beta_str, "personal")

        kv_batch = self.pc("preview", "--session", comp_kv_id)
        self.assertEqual(
            [(m["role"], m["text"]) for m in kv_batch["sessions"][0]["messages"]],
            [
                ("user", "Keep Cursor SQLite strictly read-only."),
                ("assistant", "Adopted read-only SQLite WAL inspection."),
            ],
        )

        ws_batch = self.pc("preview", "--session", comp_ws_id)
        self.assertEqual(len(ws_batch["sessions"][0]["messages"]), 2)

        chat_batch = self.pc("preview", "--session", chat_tab_id)
        self.assertEqual(
            [(m["role"], m["text"]) for m in chat_batch["sessions"][0]["messages"]],
            [
                ("user", "Legacy Cursor chat question"),
                ("assistant", "Legacy Cursor chat answer"),
            ],
        )

        cli_batch = self.pc("preview", "--session", cli_sid)
        self.assertEqual(
            [(m["role"], m["text"]) for m in cli_batch["sessions"][0]["messages"]],
            [
                ("user", "Prefer stdlib GIF89a encoder."),
                ("assistant", "Verified pure-stdlib LZW bitstream."),
            ],
        )

        # Verify non-destructive Cursor .mdc rule installation alongside user rules
        cursor_cfg = self.home / ".cursor"
        user_rule = cursor_cfg / "rules" / "team-style.mdc"
        user_rule.parent.mkdir(parents=True, exist_ok=True)
        user_rule.write_text("---\nalwaysApply: true\n---\nKeep functions concise.\n", encoding="utf-8")

        self.pc("install", "--target", "cursor", "--cursor-home", str(cursor_cfg))
        mdc = cursor_cfg / "rules" / "personal-context.mdc"
        self.assertTrue(mdc.read_text(encoding="utf-8").startswith("---\ndescription:"))
        self.assertTrue(user_rule.is_file())
        self.pc("uninstall", "--target", "cursor", "--cursor-home", str(cursor_cfg))
        self.assertFalse(mdc.exists())
        self.assertTrue(user_rule.is_file())


if __name__ == "__main__":
    unittest.main()
