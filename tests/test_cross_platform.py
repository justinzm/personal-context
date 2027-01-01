import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath
from unittest.mock import patch

from personal_context.__main__ import _configure_stdio
from personal_context.install import format_cli, install
from personal_context.memory import apply_memories, search
from personal_context.render import render
from personal_context.sources import (
    antigravity_roots,
    canonical_project,
    claude_homes,
    file_uri_to_path,
)
from personal_context.store import Invalid, Store, _copy_entry, initial_state


class CrossPlatform(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name)
        self.root = self.base / "vault"

    @staticmethod
    def _save_memory(state, *, key, session, project, kind, topic, title, summary, text, time="2026-12-30T10:00:00+08:00"):
        state["projects"][project] = {"kind": "personal", "allow": False}
        msg = {
            "key": key, "message": "1", "role": "user", "time": time, "text": text,
            "session": session, "identities": [session], "project": project,
            "projects": [project], "source": "catalog", "origin": "codex",
            "source_keys": [key],
        }
        batch = {"snapshot": "snap", "sessions": [{"id": session, "pending": [key], "messages": [msg]}]}
        return apply_memories(state, batch, {
            "snapshot": "snap", "scanned": [key],
            "memories": [{
                "kind": kind, "topic": topic, "title": title, "summary": summary,
                "detail": True, "evidence": [key],
            }],
        }, immediate=False)["memories"][0]

    def test_store_publishes_without_symlinks_and_protects_unmanaged_views(self):
        store = Store(self.root)
        with store.locked():
            state = initial_state()
            store.publish(state, render(state))
            self.assertFalse((self.root / "current").exists())
            self.assertFalse((self.root / "current").is_symlink())
            self.assertTrue((self.root / ".state" / "current").is_file())
            self.assertTrue((self.root / "INDEX.md").is_file())
            self.assertFalse((self.root / "INDEX.md").is_symlink())
            self.assertTrue((self.root / "profile" / "INDEX.md").is_file())
            self.assertFalse((self.root / "profile").is_symlink())

        # Unmanaged file in root must still be refused
        other_root = self.base / "unmanaged-vault"
        other_root.mkdir(mode=0o700)
        (other_root / "INDEX.md").write_text("user notes", encoding="utf-8")
        other = Store(other_root)
        with other.locked(), self.assertRaises(Invalid):
            state = initial_state()
            other.publish(state, render(state))
        self.assertEqual((other_root / "INDEX.md").read_text(encoding="utf-8"), "user notes")

    def test_partial_publish_failure_does_not_lock_out_vault(self):
        store = Store(self.root)
        state = initial_state()
        files = render(state)

        def fail_on_profile(source, destination):
            if destination.name == "profile":
                raise OSError("synthetic lock")
            _copy_entry(source, destination)

        with store.locked():
            with (patch("personal_context.store._copy_entry", side_effect=fail_on_profile),
                  self.assertRaises(OSError)):
                store.publish(state, files)
            # Even though INDEX.md was copied before the failure, next publish recovers cleanly
            self.assertTrue((self.root / "INDEX.md").is_file())
            store.publish(state, files)
            self.assertTrue((self.root / "profile" / "INDEX.md").is_file())

    @unittest.skipIf(os.name == "nt", "POSIX symlink legacy upgrade test")
    def test_store_reads_and_migrates_legacy_symlink_vault(self):
        store = Store(self.root)
        self.root.mkdir(mode=0o700)
        internal = self.root / ".state"
        internal.mkdir(mode=0o700)
        (self.root / "backups").mkdir(mode=0o700)
        gen = internal / "generation-legacy"
        gen.mkdir(mode=0o700)
        state = initial_state()
        for name, content in render(state).items():
            path = gen / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
        (gen / ".state.json").write_text(json.dumps(state), encoding="utf-8", newline="\n")
        (gen / ".control.json").write_text(json.dumps({
            "paused": False, "stage": None, "collection_since": None,
            "memory_count": 0, "processed": 0,
        }), encoding="utf-8", newline="\n")
        (self.root / "current").symlink_to(Path(".state") / gen.name)
        (self.root / "INDEX.md").symlink_to(Path("current") / "INDEX.md")
        (self.root / "profile").symlink_to(Path("current") / "profile")

        with store.locked():
            self.assertEqual(store.load()["paused"], False)
            state["paused"] = True
            store.publish(state, render(state))
            self.assertTrue(store.load()["paused"])
            self.assertFalse((self.root / "current").is_symlink())
            self.assertFalse((self.root / "INDEX.md").is_symlink())
            self.assertFalse((self.root / "profile").is_symlink())
            self.assertTrue((self.root / ".state" / "current").is_file())
            self.assertTrue((self.root / "INDEX.md").is_file())

    def test_search_fallback_without_rg_and_backslash_normalization(self):
        store = Store(self.root)
        state = initial_state()
        mid = self._save_memory(
            state, key="k1", session="s1", project="/demo/proj", kind="决策",
            topic="路径", title="Windows 路径格式",
            summary="配置路径使用 C:\\Data\\a.b+c 作为本地根目录",
            text="配置路径使用 C:\\Data\\a.b+c 作为本地根目录",
        )
        with store.locked():
            store.publish(state, render(state))
            with patch("personal_context.memory.shutil.which", return_value=None):
                hits = search(store, state, ["a.b+c"], historical=False)["results"]
                misses = search(store, state, ["aXb+c"], historical=False)["results"]
            self.assertEqual([h["id"] for h in hits], [mid])
            self.assertEqual(misses, [])

            fake = subprocess.CompletedProcess(
                args=["rg"], returncode=0, stdout=f"memory\\events\\{mid}.md\n", stderr="",
            )
            with (patch("personal_context.memory.shutil.which", return_value="rg"),
                  patch("personal_context.memory.subprocess.run", return_value=fake)):
                hits_win = search(store, state, ["a.b+c"], historical=False)["results"]
            self.assertEqual([h["id"] for h in hits_win], [mid])

    def test_format_cli_for_windows_powershell_and_posix(self):
        win = format_cli(
            r"C:\Program Files\Python312\python.exe",
            PureWindowsPath(r"C:\Users\O'Brien\PersonalContext\pc.py"),
            PureWindowsPath(r"C:\Users\O'Brien\.personal-context"),
            windows=True,
        )
        self.assertTrue(win.startswith("& 'C:\\Program Files\\Python312\\python.exe' "))
        self.assertIn("'C:\\Users\\O''Brien\\PersonalContext\\pc.py'", win)
        self.assertIn("--root 'C:\\Users\\O''Brien\\.personal-context'", win)

        posix = format_cli(
            "/usr/bin/python3",
            PurePosixPath("/tmp/my repo/pc.py"),
            PurePosixPath("/tmp/my vault"),
            windows=False,
        )
        self.assertEqual(posix, "/usr/bin/python3 '/tmp/my repo/pc.py' --root '/tmp/my vault'")

    def test_install_preserves_crlf_agents_md_without_doubling(self):
        home = self.base / "codex"
        home.mkdir()
        instructions = home / "AGENTS.md"
        original = "# 标题\r\n\r\n保留".encode()
        instructions.write_bytes(original)
        store = Store(self.root)
        install(store, home, remove=False)
        first = instructions.read_bytes()
        self.assertTrue(first.startswith(original))
        self.assertNotIn(b"\r\r\n", first)
        install(store, home, remove=False)
        self.assertEqual(instructions.read_bytes(), first)
        install(store, home, remove=True)
        self.assertEqual(instructions.read_bytes(), original)

    def test_configure_stdio_skips_streams_without_reconfigure(self):
        stream = io.StringIO("中文")
        with (patch.object(sys, "stdin", stream),
              patch.object(sys, "stdout", stream),
              patch.object(sys, "stderr", stream)):
            _configure_stdio()

    def test_render_active_project_label_handles_windows_and_posix_paths(self):
        state = initial_state()
        for idx, project in enumerate((r"C:\Users\win\MyRepo", "/Users/mac/OtherRepo"), 1):
            self._save_memory(
                state, key=f"k{idx}", session=f"s{idx}", project=project, kind="目标",
                topic=f"t{idx}", title=f"目标 {idx}", summary=f"推进 {project}",
                text=f"推进 {project} 目标", time=f"2026-12-30T1{idx}:00:00+08:00",
            )
        index_md = render(state)["INDEX.md"]
        self.assertIn("[MyRepo]", index_md)
        self.assertIn("[OtherRepo]", index_md)

    @unittest.skipIf(os.name == "nt", "POSIX guard test")
    def test_canonical_project_leaves_windows_paths_intact_on_posix(self):
        win = r"C:\Users\win\repo"
        self.assertEqual(canonical_project(win), win)

    def test_file_uri_to_path_and_windows_multi_provider_roots(self):
        self.assertEqual(file_uri_to_path("file:///Users/mac/my%20repo", windows=False), "/Users/mac/my repo")
        self.assertEqual(file_uri_to_path("file:///C:/Users/win/My%20Repo", windows=True), r"C:\Users\win\My Repo")
        self.assertEqual(file_uri_to_path("file://server/share/My%20Repo", windows=True), r"\\server\share\My Repo")
        self.assertIsNone(file_uri_to_path("https://example.com/repo", windows=False))

        custom_claude = self.base / "custom-claude"
        custom_claude.mkdir()
        homes = claude_homes(home=self.base, env={"CLAUDE_CONFIG_DIR": str(custom_claude)})
        self.assertEqual(homes[0], custom_claude.resolve())
        self.assertIn((self.base / ".claude").resolve(), homes)

        appdata = self.base / "AppData/Roaming"
        agy_sess = appdata / "orca/agy-sessions/session-a"
        agy_sess.mkdir(parents=True)
        ag_cli = self.base / ".gemini/antigravity-cli"
        ag_cli.mkdir(parents=True)
        roots = antigravity_roots(windows=True, home=self.base, env={"APPDATA": str(appdata)})
        self.assertIn(agy_sess.resolve(), roots)
        self.assertIn(ag_cli.resolve(), roots)

    def test_wheel_layout_fallback_for_cli_script_and_bundled_skills(self):
        import shutil as _shutil

        import personal_context.store as store_mod

        fake_site = self.base / "site-packages"
        fake_pkg = fake_site / "personal_context"
        fake_skills = fake_pkg / "_skills_zh"
        fake_skills_en = fake_pkg / "_skills_en"
        fake_pkg.mkdir(parents=True)
        (fake_pkg / "cli.py").write_text("from personal_context.__main__ import main\n", encoding="utf-8")
        _shutil.copytree(store_mod.REPO / "skills_zh", fake_skills)
        _shutil.copytree(store_mod.REPO / "skills_en", fake_skills_en)

        codex_home = self.base / "wheel-codex"
        claude_home = self.base / "wheel-claude"
        with (patch.object(store_mod, "PACKAGE_DIR", fake_pkg),
              patch.object(store_mod, "REPO", fake_site)):
            self.assertEqual(store_mod.code_root(), fake_pkg)
            self.assertEqual(store_mod.cli_script(), fake_pkg / "cli.py")
            self.assertEqual(store_mod.skills_root("zh"), fake_skills)
            self.assertEqual(store_mod.skills_root("en"), fake_skills_en)
            store = Store(self.root)
            res = install(store, targets=("codex", "claude"),
                          homes={"codex": codex_home, "claude": claude_home},
                          with_hook=True)
            self.assertTrue(res["installed"])
            skill_text = (codex_home / "skills/personal-context/SKILL.md").read_text(encoding="utf-8")
            self.assertIn(str(fake_pkg / "cli.py"), skill_text)
            hook_cfg = json.loads((claude_home / "settings.json").read_text(encoding="utf-8"))
            hook_cmd = hook_cfg["hooks"]["SessionStart"][0]["hooks"][0]["command"]
            self.assertIn(str(fake_pkg / "cli.py"), hook_cmd)
