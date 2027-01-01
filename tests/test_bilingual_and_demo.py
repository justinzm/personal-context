import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class BilingualAndDemo(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.root = self.base / "vault-en"
        self.catalog = self.base / "catalog.json"
        self.sessions = []
        self.today = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)

    def run_pc(self, *args, root=None, use_catalog=True, data=None, ok=True):
        target_root = self.root if root is None else root
        cmd = [sys.executable, "-m", "personal_context", "--root", str(target_root)]
        if use_catalog:
            cmd += ["--catalog", str(self.catalog)]
        cmd += list(args)
        env = dict(os.environ)
        if os.name != "nt":
            env["TZ"] = "Asia/Shanghai"
        result = subprocess.run(
            cmd, cwd=REPO, check=False, env=env,
            text=True, encoding="utf-8", capture_output=True,
            input=json.dumps(data, ensure_ascii=False) if data is not None else None,
        )
        self.assertEqual(result.returncode == 0, ok, result.stderr or result.stdout)
        return json.loads(result.stdout) if ok else result.stderr

    def session(self, session_id, project, messages, *, source="claude"):
        path = self.base / f"{session_id}-{source}.jsonl"
        path.write_text("".join(json.dumps({
            "id": str(mid), "role": role, "text": text,
            "time": (self.today + timedelta(minutes=mid)).isoformat(),
        }, ensure_ascii=False) + "\n" for mid, role, text in messages), encoding="utf-8")
        self.sessions.append({
            "id": session_id, "project": project, "source": source,
            "updated": self.today.isoformat(), "file": path.name,
        })
        self.catalog.write_text(json.dumps(self.sessions, ensure_ascii=False), encoding="utf-8")
        return path

    def test_demo_en_and_zh_generates_searchable_vault_and_protects_user_dirs(self):
        demo_en = self.base / "demo-en"
        res_en = self.run_pc("demo", "--lang", "en", "--output", str(demo_en), use_catalog=False)
        self.assertTrue(res_en["demo"])
        self.assertEqual(res_en["lang"], "en")
        self.assertGreaterEqual(res_en["memory_count"], 7)
        self.assertIn("# Personal Context Index", res_en["index_markdown"])
        self.assertTrue((demo_en / "INDEX.md").is_file())
        self.assertTrue((demo_en / "profile" / "thinking.md").is_file())
        self.assertTrue((demo_en / "focus" / "questions.md").is_file())

        # Secret token must be redacted across every generated file
        for file in demo_en.rglob("*"):
            if file.is_file():
                self.assertNotIn("ghp_DemoToken9", file.read_text(encoding="utf-8"))

        # Search, historical correction lookup, and report read work on the demo vault
        hits = self.run_pc("search", "SQLite", root=demo_en, use_catalog=False)["results"]
        self.assertEqual(hits[0]["id"], res_en["sample_ids"]["decision"])
        hist = self.run_pc("search", "validators", "--historical", root=demo_en, use_catalog=False)["results"]
        self.assertTrue(any(r["id"] == res_en["sample_ids"]["corrected_historical"] and r["status"] == "corrected"
                            for r in hist))
        report_md = self.run_pc("read", res_en["report_id"], root=demo_en, use_catalog=False)["markdown"]
        self.assertIn("# Weekly Review", report_md)
        self.assertIn("## Skippable Questions", report_md)

        # Chinese demo also renders localized headings
        demo_zh = self.base / "demo-zh"
        res_zh = self.run_pc("demo", "--lang", "zh", "--output", str(demo_zh), use_catalog=False)
        self.assertEqual(res_zh["lang"], "zh")
        self.assertIn("# 个人上下文索引", res_zh["index_markdown"])

        # Refuse writing inside repository, refuse non-empty without --force, allow --force on demo sandbox
        inside_repo = REPO / "tmp-demo-should-fail"
        self.addCleanup(lambda: inside_repo.unlink(missing_ok=True))
        self.run_pc("demo", "--output", str(inside_repo), use_catalog=False, ok=False)
        self.run_pc("demo", "--lang", "en", "--output", str(demo_en), use_catalog=False, ok=False)
        self.run_pc("demo", "--lang", "en", "--output", str(demo_en), "--force", use_catalog=False)

        # Refuse --force overwrite on an unrelated non-empty user folder
        unrelated = self.base / "user-documents"
        unrelated.mkdir()
        (unrelated / "notes.txt").write_text("important user file", encoding="utf-8")
        self.run_pc("demo", "--lang", "en", "--output", str(unrelated), "--force", use_catalog=False, ok=False)
        self.assertEqual((unrelated / "notes.txt").read_text(encoding="utf-8"), "important user file")

    def test_english_workflow_enum_aliases_install_hook_restore_and_migration(self):
        self.run_pc("init", "--lang", "en")
        status = self.run_pc("status")
        self.assertEqual(status["lang"], "en")

        codex_home = self.base / "codex-en"
        claude_home = self.base / "claude-en"
        ag_home = self.base / "gemini-en"
        cursor_home = self.base / "cursor-en"
        installed = self.run_pc(
            "install", "--target", "all", "--with-hook",
            "--codex-home", str(codex_home),
            "--claude-home", str(claude_home),
            "--antigravity-home", str(ag_home),
            "--cursor-home", str(cursor_home),
        )
        self.assertEqual(installed["lang"], "en")
        self.assertIn("Use personal-context on demand before replying.",
                      (claude_home / "CLAUDE.md").read_text(encoding="utf-8"))
        self.assertIn("alwaysApply: true",
                      (cursor_home / "rules/personal-context.mdc").read_text(encoding="utf-8"))
        self.assertIn("## Lookup",
                      (claude_home / "skills/personal-context/SKILL.md").read_text(encoding="utf-8"))

        hook_out = self.run_pc("hook", "claude-session-start", use_catalog=False,
                               data={"session_id": "en-sess-42"})
        self.assertIn("PersonalContext active Claude Code session ID: `en-sess-42`",
                      hook_out["hookSpecificOutput"]["additionalContext"])

        # Extract memories using English kind, dimension, and insight category aliases
        self.session("s-a", "/demo/proj-a", [
            (1, "user", "Use local SQLite WAL storage for offline reliability."),
            (2, "user", "Need an incremental offline full-text index."),
        ])
        self.session("s-b", "/demo/proj-b", [
            (1, "user", "Verified FTS5 incremental triggers work offline."),
        ])
        self.run_pc("classify", "/demo/proj-a", "personal")
        self.run_pc("classify", "/demo/proj-b", "personal")
        batch = self.run_pc("preview")
        by_id = {s["id"]: s for s in batch["sessions"]}
        scanned = [k for s in batch["sessions"] for k in s["pending"]]
        saved = self.run_pc("apply", data={
            "snapshot": batch["snapshot"],
            "scanned": scanned,
            "memories": [
                {
                    "kind": "decision", "topic": "Storage",
                    "title": "Use local SQLite WAL storage",
                    "summary": "Adopted SQLite WAL for offline reliability.",
                    "dimension": "thinking", "detail": True,
                    "evidence": [by_id["s-a"]["messages"][0]["key"]],
                },
                {
                    "kind": "question", "topic": "Offline Search",
                    "title": "Need incremental offline full-text index",
                    "summary": "How to update local full-text search incrementally.",
                    "detail": True,
                    "evidence": [by_id["s-a"]["messages"][1]["key"]],
                },
                {
                    "kind": "fact", "topic": "FTS5",
                    "title": "FTS5 incremental triggers verified",
                    "summary": "FTS5 supports offline incremental index updates.",
                    "detail": True,
                    "evidence": [by_id["s-b"]["messages"][0]["key"]],
                },
            ],
        })
        m_dec, m_q, m_fact = saved["memories"]

        dec_md = self.run_pc("read", m_dec)["markdown"]
        self.assertIn('type: "decision"', dec_md)
        self.assertIn('source: "user_statement"', dec_md)
        self.assertIn("### Verbatim Evidence", dec_md)
        self.assertIn("- User ·", dec_md)
        self.assertIn("# Thinking & Decisions",
                      self.run_pc("read", "profile:thinking")["markdown"])
        self.assertIn("# Open Questions",
                      self.run_pc("read", "focus:questions")["markdown"])

        # Active reminder and insights accept English category names
        rem = self.run_pc("remind", data={
            "target": m_q, "evidence": [m_fact], "reply": "en-turn-1",
            "category": "question_match",
            "text": "FTS5 incremental triggers in proj-b can resolve proj-a's offline search question.",
        })
        self.assertTrue(rem["show"])

        ins = self.run_pc("insights", data={
            "findings": [{
                "kind": "cross_project",
                "title": "Shared SQLite/FTS5 offline stack",
                "observation": "Both projects rely on SQLite offline capabilities.",
                "hypothesis": "Can share a single local storage helper.",
                "evidence": [m_dec, m_fact],
                "counterexamples": [],
                "limits": "Only tested on desktop workloads so far.",
            }],
        })
        ins_md = self.run_pc("read", ins["insights"][0])["markdown"]
        self.assertIn("## Evidence", ins_md)
        self.assertIn("## Counterexamples & Limits", ins_md)

        # Backup + restore and export + import preserve English language setting
        self.run_pc("backup", "en-snap")
        self.run_pc("restore", "en-snap")
        self.assertEqual(self.run_pc("status")["lang"], "en")

        bundle = self.base / "en-migration.json"
        self.run_pc("export", str(bundle))
        migrated_root = self.base / "vault-en-imported"
        self.run_pc("import", str(bundle), root=migrated_root)
        self.assertEqual(self.run_pc("status", root=migrated_root)["lang"], "en")
        self.assertIn("# Personal Context Index",
                      self.run_pc("read", "index", root=migrated_root)["markdown"])

    def test_top_level_skills_are_standalone_for_npx_skills_add(self):
        names = ("personal-context", "personal-context-update", "personal-context-reflect")
        for name in names:
            standalone = (REPO / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(standalone.startswith(f"---\nname: {name}\ndescription: "))
            self.assertNotIn("{{PC}}", standalone)
            self.assertIn("`pc ", standalone)

            zh_tpl = (REPO / "skills_zh" / name / "SKILL.md").read_text(encoding="utf-8")
            en_tpl = (REPO / "skills_en" / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("{{PC}}", zh_tpl)
            self.assertIn("{{PC}}", en_tpl)

        codex_zh = self.base / "codex-zh"
        self.run_pc("install", "--target", "codex", "--codex-home", str(codex_zh), "--lang", "zh")
        installed_zh = (codex_zh / "skills/personal-context/SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("{{PC}}", installed_zh)
        self.assertIn("## 检索", installed_zh)


if __name__ == "__main__":
    unittest.main()
