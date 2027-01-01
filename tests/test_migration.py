import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_env():
    env = dict(os.environ)
    if os.name != "nt":
        env["TZ"] = "Asia/Shanghai"
    if not shutil.which("rg", path=env.get("PATH")):
        candidates = sorted((Path.home() / ".codex/packages/app-server-daemon/releases").glob("*/codex-path/rg"))
        if candidates:
            env["PATH"] = f"{candidates[-1].parent}{os.pathsep}{env.get('PATH', '')}"
    return env


class Migration(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.source_root = self.base / "source-vault"
        self.target_root = self.base / "target-vault"
        self.catalog = self.base / "catalog.json"
        self.sessions = []
        self.today = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)

    def run_pc(self, root, *args, data=None, ok=True):
        result = subprocess.run(
            [sys.executable, "-m", "personal_context", "--root", str(root),
             "--catalog", str(self.catalog), *args],
            cwd=REPO, check=False,
            env=test_env(),
            text=True, encoding="utf-8", capture_output=True,
            input=json.dumps(data, ensure_ascii=False) if data is not None else None,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr or result.stdout)
        return json.loads(result.stdout) if ok else result.stderr

    def session(self, session_id, project, messages, *, source="codex"):
        path = self.base / f"{session_id}-{source}.jsonl"
        path.write_text("".join(json.dumps({
            "id": str(message_id), "role": role, "text": content,
            "time": (self.today + timedelta(minutes=message_id)).isoformat(),
        }, ensure_ascii=False) + "\n" for message_id, role, content in messages), encoding="utf-8")
        self.sessions.append({"id": session_id, "project": project, "source": source,
                              "updated": self.today.isoformat(), "file": path.name})
        self.catalog.write_text(json.dumps(self.sessions), encoding="utf-8")
        return path

    def apply(self, root, memories=None, **payload):
        preview = self.run_pc(root, "preview")
        scanned = [key for session in preview["sessions"] for key in session["pending"]]
        return self.run_pc(root, "apply", data={
            "snapshot": preview["snapshot"], "scanned": scanned,
            "memories": memories or [], **payload,
        })

    @staticmethod
    def memory(session, topic, text, *, kind="决策", **fields):
        return {"kind": kind, "topic": topic, "title": text, "summary": text,
                "detail": True, "evidence": [session["messages"][-1]["key"]], **fields}

    def test_export_and_import_into_fresh_vault_preserves_memories_corrections_and_dedup(self):
        self.session("s1", "/Users/demo/project-a", [
            (1, "user", "发布前先做离线校验"),
            (2, "user", "更正：发布前还要核对签名"),
        ])
        self.run_pc(self.source_root, "classify", "/Users/demo/project-a", "personal")
        s1 = self.run_pc(self.source_root, "preview")["sessions"][0]
        decision = self.memory(s1, "发布流程", "发布前先做离线校验",
                               evidence=[s1["messages"][0]["key"]])
        saved = self.apply(self.source_root, [decision])
        mid = saved["memories"][0]
        self.session("s2", "/Users/demo/project-a", [
            (1, "user", "这条关于签名核对的纠正生效"),
        ])
        s2 = self.run_pc(self.source_root, "preview")["sessions"][0]
        self.apply(self.source_root, feedback=[{
            "action": "correct", "target": mid, "evidence": s2["messages"][0]["key"],
            "note": "发布前还要核对签名",
        }])
        self.run_pc(self.source_root, "pause")

        bundle_in_repo = REPO / "tmp-migration-should-fail.json"
        self.addCleanup(lambda: bundle_in_repo.unlink(missing_ok=True))
        self.run_pc(self.source_root, "export", str(bundle_in_repo), ok=False)

        bundle = self.base / "migration.json"
        exported = self.run_pc(self.source_root, "export", str(bundle))
        self.assertTrue(exported["paused"])
        self.assertEqual(exported["memory_count"], 1)
        self.assertTrue(bundle.is_file())
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(bundle.stat().st_mode), 0o600)

        # Refuse overwrite without --force, allow with --force
        self.run_pc(self.source_root, "export", str(bundle), ok=False)
        self.run_pc(self.source_root, "export", str(bundle), "--force")

        payload = json.loads(bundle.read_text(encoding="utf-8"))
        self.assertEqual(payload["format"], "personal-context-migration")
        self.assertEqual(payload["version"], 1)
        self.assertIn("sha256", payload)

        # Fresh initialized vault accepts import
        self.run_pc(self.target_root, "init")
        imported = self.run_pc(self.target_root, "import", str(bundle))
        self.assertTrue(imported["paused"])
        self.assertEqual(imported["memory_count"], 1)

        # Resume to inspect memories and verify correction & source reference remain readable
        self.run_pc(self.target_root, "resume")
        rendered = self.run_pc(self.target_root, "read", mid)["markdown"]
        self.assertIn("发布前先做离线校验", rendered)
        self.assertIn("发布前还要核对签名", rendered)
        self.assertIn("s1", rendered)
        self.assertIn("s2", rendered)
        results = self.run_pc(self.target_root, "search", "离线校验", "--historical")["results"]
        self.assertEqual(results[0]["id"], mid)
        self.assertEqual(results[0]["status"], "corrected")

        # After explicitly authorizing the project on target, already processed messages are not re-queued
        self.assertEqual(self.run_pc(self.target_root, "preview")["sessions"], [])
        self.run_pc(self.target_root, "classify", "/Users/demo/project-a", "personal")
        self.assertEqual(self.run_pc(self.target_root, "preview")["sessions"], [])

    def test_import_clears_authorizations_and_preserves_exclusions_and_deletions(self):
        self.session("s-personal", "/Users/demo/personal", [
            (1, "user", "保留的个人决定：采用本地优先存储"),
            (2, "user", "待删除的旧决定：使用临时云盘"),
        ])
        self.session("s-work", "/Users/demo/work", [(1, "user", "获准工作项目决定：统一错误码")])
        self.session("s-revoked", "/Users/demo/revoked", [(1, "user", "后来撤销授权的工作决定")])
        self.session("s-grant", "/Users/demo/single", [(1, "user", "单会话授权决定：保留摘要来源")])
        self.session("s-excl", "/Users/demo/personal", [(1, "user", "已排除会话不应在迁入后重采")])
        self.session("s-secret", "/Users/demo/secret", [(1, "user", "已排除项目不应被授权")])

        self.run_pc(self.source_root, "classify", "/Users/demo/personal", "personal")
        self.run_pc(self.source_root, "classify", "/Users/demo/work", "work", "--allow")
        self.run_pc(self.source_root, "classify", "/Users/demo/revoked", "work", "--allow")
        self.run_pc(self.source_root, "classify", "/Users/demo/secret", "excluded")
        self.run_pc(self.source_root, "allow-session", "s-grant")
        self.run_pc(self.source_root, "exclude", "s-excl")

        by_id = {s["id"]: s for s in self.run_pc(self.source_root, "preview")["sessions"]}
        saved = self.apply(self.source_root, [
            self.memory(by_id["s-personal"], "存储", "采用本地优先存储",
                        evidence=[by_id["s-personal"]["messages"][0]["key"]]),
            self.memory(by_id["s-personal"], "云盘", "使用临时云盘",
                        evidence=[by_id["s-personal"]["messages"][1]["key"]]),
            self.memory(by_id["s-work"], "错误码", "统一错误码"),
            self.memory(by_id["s-revoked"], "撤销", "后来撤销授权的工作决定"),
            self.memory(by_id["s-grant"], "摘要", "保留摘要来源"),
        ])
        m_keep, m_del, m_work, m_revoked, m_grant = saved["memories"]
        self.run_pc(self.source_root, "delete", m_del)
        self.run_pc(self.source_root, "classify", "/Users/demo/revoked", "work")

        # Also start an unconfirmed stage with 5+ sessions so pending_review reports it
        for i in range(4):
            self.session(f"s-stage-{i}", "/Users/demo/personal", [(1, "user", f"阶段样本 {i}")])
        self.run_pc(self.source_root, "stage", "start", "sample")

        bundle = self.base / "auth-migration.json"
        self.run_pc(self.source_root, "export", str(bundle))
        imported = self.run_pc(self.target_root, "import", str(bundle))

        review = imported["pending_review"]
        self.assertEqual(review["cleared_session_grants"], 1)
        self.assertEqual(review["unconfirmed_stage"], "sample")
        self.assertEqual(
            {(p["project"], p["kind"], p["allow"]) for p in review["projects"]},
            {
                ("/Users/demo/personal", "personal", False),
                ("/Users/demo/work", "work", True),
                ("/Users/demo/revoked", "work", False),
                ("/Users/demo/secret", "excluded", False),
            },
        )

        # Target authorizations are cleared: discover shows all unclassified, preview collects nothing
        discovered = {item["project"]: item["classification"]
                      for item in self.run_pc(self.target_root, "discover")}
        self.assertTrue(all(value is None for value in discovered.values()))
        self.assertEqual(self.run_pc(self.target_root, "preview")["sessions"], [])

        # Previously visible memories remain readable immediately; revoked & deleted stay hidden
        for mid, expected in ((m_keep, "采用本地优先存储"), (m_work, "统一错误码"), (m_grant, "保留摘要来源")):
            self.assertIn(expected, self.run_pc(self.target_root, "read", mid)["markdown"])
        self.run_pc(self.target_root, "read", m_revoked, ok=False)
        self.run_pc(self.target_root, "read", m_del, ok=False)

        # Even after re-authorizing personal project on target, deleted & excluded sources do not resurface
        self.run_pc(self.target_root, "classify", "/Users/demo/personal", "personal")
        pending_ids = {s["id"] for s in self.run_pc(self.target_root, "preview")["sessions"]}
        self.assertNotIn("s-personal", pending_ids)
        self.assertNotIn("s-excl", pending_ids)
        self.assertEqual(self.run_pc(self.target_root, "search", "临时云盘", "--historical")["results"], [])

    def test_import_refuses_non_empty_and_replace_keeps_monotonic_safety(self):
        self.session("s1", "/Users/demo/proj", [
            (1, "user", "旧决定甲：继续使用单机模式"),
            (2, "user", "保留决定乙：每周做一次复盘"),
        ])
        self.session("s-later-excl", "/Users/demo/proj", [(1, "user", "稍后排除的会话")])
        self.run_pc(self.source_root, "classify", "/Users/demo/proj", "personal")
        s1 = next(s for s in self.run_pc(self.source_root, "preview")["sessions"] if s["id"] == "s1")
        m_old, m_keep = self.apply(self.source_root, [
            self.memory(s1, "模式", "继续使用单机模式", evidence=[s1["messages"][0]["key"]]),
            self.memory(s1, "复盘", "每周做一次复盘", evidence=[s1["messages"][1]["key"]]),
        ])["memories"]

        bundle_old = self.base / "old.json"
        self.run_pc(self.source_root, "export", str(bundle_old))

        # Populate target vault, delete m_old, exclude s-later-excl, and add a local memory
        self.run_pc(self.target_root, "import", str(bundle_old))
        self.run_pc(self.target_root, "classify", "/Users/demo/proj", "personal")
        self.run_pc(self.target_root, "delete", m_old)
        self.run_pc(self.target_root, "exclude", "s-later-excl")
        self.session("s-local", "/Users/demo/proj", [(1, "user", "目标库本地决定丙")])
        local_preview = next(s for s in self.run_pc(self.target_root, "preview")["sessions"] if s["id"] == "s-local")
        m_local = self.apply(self.target_root, [
            self.memory(local_preview, "本地", "目标库本地决定丙"),
        ])["memories"][0]

        # Without --replace, import refuses and preserves target vault
        self.run_pc(self.target_root, "import", str(bundle_old), ok=False)
        self.assertIn("目标库本地决定丙", self.run_pc(self.target_root, "read", m_local)["markdown"])

        # With --replace, saves pre-import backup, clears authorizations, keeps deletion & exclusion monotonic
        replaced = self.run_pc(self.target_root, "import", str(bundle_old), "--replace")
        self.assertEqual(replaced["backup"], "pre-import")
        backup_path = self.target_root / "backups" / "pre-import.json"
        self.assertTrue(backup_path.is_file())
        self.assertNotIn("继续使用单机模式", backup_path.read_text(encoding="utf-8"))
        self.assertIn("每周做一次复盘", self.run_pc(self.target_root, "read", m_keep)["markdown"])
        self.run_pc(self.target_root, "read", m_old, ok=False)
        self.run_pc(self.target_root, "read", m_local, ok=False)

        self.assertEqual(self.run_pc(self.target_root, "preview")["sessions"], [])
        self.run_pc(self.target_root, "classify", "/Users/demo/proj", "personal")
        pending_ids = {s["id"] for s in self.run_pc(self.target_root, "preview")["sessions"]}
        self.assertNotIn("s-later-excl", pending_ids)

    def test_invalid_or_tampered_bundle_has_zero_side_effects(self):
        self.session("s1", "/Users/demo/proj", [(1, "user", "有效记忆内容")])
        self.run_pc(self.source_root, "classify", "/Users/demo/proj", "personal")
        s1 = self.run_pc(self.source_root, "preview")["sessions"][0]
        mid = self.apply(self.source_root, [self.memory(s1, "主题", "有效记忆内容")])["memories"][0]
        bundle = self.base / "valid.json"
        self.run_pc(self.source_root, "export", str(bundle))
        valid = json.loads(bundle.read_text(encoding="utf-8"))

        bad_cases = [
            ("bad-json.json", "{not json"),
            ("bad-format.json", json.dumps({**valid, "format": "wrong"})),
            ("bad-version.json", json.dumps({**valid, "version": 2})),
            ("bool-version.json", json.dumps({**valid, "version": True})),
            ("tampered.json", json.dumps({**valid, "state": {**valid["state"], "paused": True}})),
            ("missing-field.json", json.dumps({**valid, "state": {"paused": False}})),
        ]
        for filename, content in bad_cases:
            bad = self.base / filename
            bad.write_text(content, encoding="utf-8")
            self.run_pc(self.target_root, "import", str(bad), ok=False)
            self.assertFalse(self.target_root.exists())

        # Crafted bundles with valid checksum but malformed nested fields also fail cleanly
        from hashlib import sha256

        nested_bad_states = [
            ("bad-projects.json", {**valid["state"], "projects": {"/a": "not-a-dict"}}),
            ("bad-stage.json", {**valid["state"], "stage": {}}),
            ("bad-evidence.json", {**valid["state"], "evidence": {"k1": {"project": "/a"}}}),
            ("bad-spans.json", {**valid["state"], "erased_spans": {"k1": [["x", 1]]}}),
            ("bad-excluded.json", {**valid["state"], "excluded": [123]}),
        ]
        for filename, bad_state in nested_bad_states:
            checksum = sha256(json.dumps(bad_state, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
            bad = self.base / filename
            bad.write_text(json.dumps({**valid, "sha256": checksum, "state": bad_state}), encoding="utf-8")
            self.run_pc(self.target_root, "import", str(bad), ok=False)
            self.assertFalse(self.target_root.exists())

        # Existing non-empty vault with --replace also remains untouched on invalid bundle
        self.run_pc(self.target_root, "import", str(bundle))
        self.run_pc(self.target_root, "import", str(self.base / "tampered.json"), "--replace", ok=False)
        self.assertIn("有效记忆内容", self.run_pc(self.target_root, "read", mid)["markdown"])

    def test_roundtrip_mac_to_windows_style_and_back(self):
        mac_project = "/Users/mac/repo"
        win_project = r"C:\Users\win\repo"
        self.session("mac-s1", mac_project, [(1, "user", "Mac 旧决定：先写验收标准再编码")])
        self.run_pc(self.source_root, "classify", mac_project, "personal")
        mac_s1 = self.run_pc(self.source_root, "preview")["sessions"][0]
        m_mac = self.apply(self.source_root, [
            self.memory(mac_s1, "流程", "先写验收标准再编码"),
        ])["memories"][0]

        mac_to_win = self.base / "mac-to-win.json"
        self.run_pc(self.source_root, "export", str(mac_to_win))

        win_root = self.base / "win-vault"
        self.run_pc(win_root, "import", str(mac_to_win))
        mac_rendered = self.run_pc(win_root, "read", m_mac)["markdown"]
        self.assertIn("先写验收标准再编码", mac_rendered)
        self.assertIn("mac-s1", mac_rendered)

        # Windows authorizes its own project, writes a new decision, and corrects the Mac decision
        self.session("win-s1", win_project, [
            (1, "user", "Windows 新决定：用便携包迁移"),
            (2, "user", "纠错：先写验收测试再编码"),
        ])
        self.run_pc(win_root, "classify", win_project, "personal")
        win_s1 = next(s for s in self.run_pc(win_root, "preview")["sessions"] if s["id"] == "win-s1")
        m_win = self.apply(win_root, [
            self.memory(win_s1, "迁移", "用便携包迁移", evidence=[win_s1["messages"][0]["key"]]),
        ], feedback=[{
            "action": "correct", "target": m_mac,
            "evidence": win_s1["messages"][1]["key"],
            "note": "先写验收测试再编码",
        }])["memories"][0]

        win_to_mac = self.base / "win-to-mac.json"
        self.run_pc(win_root, "export", str(win_to_mac))

        final_mac = self.base / "final-mac-vault"
        self.run_pc(final_mac, "import", str(win_to_mac))
        final_mac_md = self.run_pc(final_mac, "read", m_mac)["markdown"]
        final_win_md = self.run_pc(final_mac, "read", m_win)["markdown"]
        self.assertIn("先写验收标准再编码", final_mac_md)
        self.assertIn("先写验收测试再编码", final_mac_md)
        self.assertIn("mac-s1", final_mac_md)
        self.assertIn("win-s1", final_mac_md)
        self.assertIn("用便携包迁移", final_win_md)
        self.assertIn("win-s1", final_win_md)
        # Source authorizations were not carried over as active permissions
        discovered = {item["project"]: item["classification"]
                      for item in self.run_pc(final_mac, "discover")}
        self.assertEqual(discovered.get(mac_project), None)
        self.assertEqual(discovered.get(win_project), None)
        self.assertEqual(self.run_pc(final_mac, "preview")["sessions"], [])

    def test_disjoint_excerpt_survives_delete_and_restore_on_migrated_vault(self):
        text = "甲方案：使用本地快照。乙方案：每周做一次复盘。"
        self.session("s1", "/Users/demo/proj", [(1, "user", text)])
        self.run_pc(self.source_root, "classify", "/Users/demo/proj", "personal")
        s1 = self.run_pc(self.source_root, "preview")["sessions"][0]
        key = s1["messages"][0]["key"]
        saved = self.apply(self.source_root, [
            self.memory(s1, "快照", "使用本地快照", evidence=[key],
                        quotes={key: "甲方案：使用本地快照。"}),
            self.memory(s1, "复盘", "每周做一次复盘", evidence=[key],
                        quotes={key: "乙方案：每周做一次复盘。"}),
        ])
        m_a, m_b = saved["memories"]

        bundle = self.base / "disjoint.json"
        self.run_pc(self.source_root, "export", str(bundle))
        self.run_pc(self.target_root, "import", str(bundle))
        self.run_pc(self.target_root, "backup", "with-both")
        self.run_pc(self.target_root, "delete", m_a)

        # m_b shares evidence key with deleted m_a via a disjoint excerpt and must stay readable
        self.run_pc(self.target_root, "read", m_a, ok=False)
        self.assertIn("每周做一次复盘", self.run_pc(self.target_root, "read", m_b)["markdown"])

        # Restore from backup keeps m_b readable and keeps m_a deleted
        self.run_pc(self.target_root, "restore", "with-both")
        self.run_pc(self.target_root, "read", m_a, ok=False)
        self.assertIn("每周做一次复盘", self.run_pc(self.target_root, "read", m_b)["markdown"])

        # Also verify import --replace keeps disjoint-excerpt m_b readable
        self.run_pc(self.target_root, "import", str(bundle), "--replace")
        self.run_pc(self.target_root, "read", m_a, ok=False)
        self.assertIn("每周做一次复盘", self.run_pc(self.target_root, "read", m_b)["markdown"])

    def test_restore_does_not_resurrect_migrated_evidence_when_current_state_lacks_it(self):
        from personal_context.memory import restore as restore_state
        from personal_context.store import initial_state

        current = initial_state()
        snapshot = initial_state()
        snapshot["migrated_evidence"] = ["legacy-key"]
        restored = restore_state(current, snapshot)
        self.assertNotIn("migrated_evidence", restored)

