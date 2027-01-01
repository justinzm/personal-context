import os
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath
from unittest.mock import patch
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from personal_context.automation import (
    _find_orca_cli,
    _find_runtime_client,
    _is_absolute_workspace,
    format_precheck_cli,
    run_task,
    schedule,
    standalone_schedule,
)
from personal_context.store import Invalid, Store


def _has_timezone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except ZoneInfoNotFoundError:
        return False


class OrcaSchedule(unittest.TestCase):
    @unittest.skipIf(os.name == "nt" and not _has_timezone("Asia/Shanghai"),
                     "Windows lacks tzdata; install with: python -m pip install tzdata")
    def test_install_migrates_terminal_tasks_before_enabling_and_is_idempotent(self):
        records = {}
        events = []
        fail_after_enable = set()

        def orca(*args):
            if args[:2] == ("automations", "list"):
                return {"automations": list(records.values())}
            if args[:2] == ("worktree", "show"):
                return {"worktree": {"id": "test-workspace", "identity": {"executionHostId": "local"}}}
            if args[:2] == ("automations", "create"):
                key = str(len(records))
                weekly = "--day" in args
                self.assertEqual(args[args.index("--time") + 1], "20:00" if weekly else "21:00")
                record = {"id": key, "name": args[args.index("--name") + 1], "surface": "terminal",
                          "workspaceId": "test-workspace", "enabled": "--enabled" in args,
                          "prompt": args[args.index("--prompt") + 1], "timezone": "Asia/Shanghai",
                          "rrule": "FREQ=WEEKLY;BYDAY=SU;BYHOUR=20;BYMINUTE=0" if weekly else
                                   "FREQ=DAILY;BYHOUR=21;BYMINUTE=0",
                          "precheck": {"command": args[args.index("--precheck") + 1]}}
                records[key] = record
                events.append(("create", key, record["enabled"]))
                return {"automation": record}
            if args[:2] == ("automations", "show"):
                return {"automation": records[args[2]]}
            if args[:2] == ("automations", "edit"):
                record = records[args[2]]
                record["enabled"] = "--enabled" in args
                events.append(("edit", args[2], record["enabled"]))
                if record["enabled"] and args[2] in fail_after_enable:
                    raise Invalid("lost enable response")
                return {"automation": record}
            self.fail(f"Unexpected Orca call: {args[:2]}")

        def move_to_chat(record):
            key = record["id"]
            self.assertFalse(records[key]["enabled"])
            records[key]["surface"] = "chat"
            events.append(("chat", key))

        with (tempfile.TemporaryDirectory() as directory,
              patch("personal_context.automation.orca", orca),
              patch("personal_context.automation.set_chat_surface", move_to_chat)):
            store = Store(Path(directory))
            state = {"paused": False, "collection_since": "2026-12-01"}
            schedule(store, state, "install", zone="Asia/Shanghai", enable=True)
            self.assertEqual(events, [
                ("create", "0", False), ("chat", "0"),
                ("create", "1", False), ("chat", "1"),
                ("edit", "0", True), ("edit", "1", True),
            ])
            events.clear()
            status = schedule(store, state, "install", zone="Asia/Shanghai", enable=True)
            self.assertEqual(events, [])
            self.assertEqual([task["surface"] for task in status], ["chat", "chat"])

            for record in records.values():
                record.update(surface="terminal", enabled=False)
            fail_after_enable.add("1")
            with self.assertRaisesRegex(Invalid, "lost enable response"):
                schedule(store, state, "install", zone="Asia/Shanghai", enable=True)
            self.assertEqual(events, [
                ("chat", "0"), ("chat", "1"), ("edit", "0", True), ("edit", "1", True),
                ("edit", "1", False), ("edit", "0", False),
            ])
            self.assertFalse(any(task["enabled"] for task in records.values()))

    def test_missing_tzdata_on_windows_explains_how_to_install(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory))
            state = {"paused": False, "collection_since": "2026-12-01"}
            with (patch("personal_context.automation.orca", return_value={"automations": []}),
                  patch("personal_context.automation.os.name", "nt"),
                  patch("personal_context.automation.find_spec", return_value=None),
                  patch("personal_context.automation.ZoneInfo", side_effect=ZoneInfoNotFoundError("Asia/Shanghai")),
                  self.assertRaisesRegex(Invalid, "tzdata")):
                schedule(store, state, "install", zone="Asia/Shanghai")

    def test_windows_workspace_path_precheck_quoting_and_cli_discovery(self):
        self.assertTrue(_is_absolute_workspace(r"D:\PersonalContext", windows=True))
        self.assertTrue(_is_absolute_workspace("D:/PersonalContext", windows=True))
        self.assertTrue(_is_absolute_workspace(r"\\server\share\repo", windows=True))
        self.assertFalse(_is_absolute_workspace("current", windows=True))
        self.assertFalse(_is_absolute_workspace("id:abc", windows=True))
        self.assertFalse(_is_absolute_workspace("folder:abc", windows=True))
        self.assertTrue(_is_absolute_workspace("/Users/mac/PersonalContext", windows=False))
        self.assertFalse(_is_absolute_workspace(r"D:\PersonalContext", windows=False))

        win_pre = format_precheck_cli(
            r"C:\Program Files\Python 314\python.exe",
            PureWindowsPath(r"D:\My Repo\pc.py"),
            PureWindowsPath(r"C:\Users\Win\私人 记忆库"),
            windows=True,
        )
        self.assertEqual(
            win_pre,
            r'"C:\Program Files\Python 314\python.exe" "D:\My Repo\pc.py" --root "C:\Users\Win\私人 记忆库"',
        )
        root_backslash = format_precheck_cli(
            "python.exe",
            PureWindowsPath(r"D:\pc.py"),
            PureWindowsPath("C:\\"),
            windows=True,
        )
        self.assertTrue(root_backslash.endswith(r'--root "C:\\"'))
        posix_pre = format_precheck_cli(
            "/usr/bin/python3",
            PurePosixPath("/tmp/my repo/pc.py"),
            PurePosixPath("/tmp/my vault"),
            windows=False,
        )
        self.assertEqual(posix_pre, "/usr/bin/python3 '/tmp/my repo/pc.py' --root '/tmp/my vault'")

        with self.assertRaises(Invalid):
            format_precheck_cli("python.exe", PureWindowsPath("a\nbc.py"), PureWindowsPath("root"), windows=True)

        with tempfile.TemporaryDirectory() as directory:
            local_app = Path(directory)
            orca_exe = local_app / "Programs/orca/resources/bin/orca.exe"
            orca_exe.parent.mkdir(parents=True)
            orca_exe.touch()
            with patch("personal_context.automation.shutil.which", return_value=None):
                resolved = _find_orca_cli(windows=True, env={"LOCALAPPDATA": str(local_app)})
            self.assertEqual(resolved, str(orca_exe))
            self.assertEqual(
                _find_runtime_client(resolved),
                local_app.resolve() / "Programs/orca/resources/app.asar.unpacked/out/cli/runtime/client.js",
            )

    def test_schedule_passes_windows_path_selector_and_separate_prompt_precheck_cli(self):
        seen_selectors = []
        created = []

        def fake_orca(*args):
            if args[:2] == ("automations", "list"):
                return {"automations": created}
            if args[:2] == ("worktree", "show"):
                seen_selectors.append(args[args.index("--worktree") + 1])
                return {"worktree": {"id": "ws-1", "identity": {"executionHostId": "local"}}}
            if args[:2] == ("automations", "create"):
                record = {
                    "id": str(len(created)),
                    "name": args[args.index("--name") + 1],
                    "surface": "chat",
                    "workspaceId": "ws-1",
                    "enabled": False,
                    "prompt": args[args.index("--prompt") + 1],
                    "timezone": args[args.index("--timezone") + 1],
                    "rrule": "FREQ=WEEKLY;BYDAY=SU;BYHOUR=20;BYMINUTE=0" if "--day" in args
                             else "FREQ=DAILY;BYHOUR=23;BYMINUTE=0",
                    "precheck": {"command": args[args.index("--precheck") + 1]},
                }
                created.append(record)
                return {"automation": record}
            self.fail(f"Unexpected Orca call: {args[:2]}")

        with tempfile.TemporaryDirectory() as directory:
            store = Store(Path(directory))
            state = {"paused": False, "collection_since": "2026-12-01"}
            with (patch("personal_context.automation._is_absolute_workspace",
                        lambda value: _is_absolute_workspace(value, windows=True)),
                  patch("personal_context.automation.ZoneInfo", return_value=None),
                  patch("personal_context.automation.format_cli", return_value="& 'py' 'pc.py' --root 'vault'"),
                  patch("personal_context.automation.format_precheck_cli", return_value='"py" "pc.py" --root "vault"'),
                  patch("personal_context.automation.orca", fake_orca)):
                schedule(store, state, "install", zone="Asia/Shanghai", workspace=r"D:\PersonalContext")

        self.assertEqual(seen_selectors, [r"path:D:\PersonalContext"])
        self.assertEqual(len(created), 2)
        for task in created:
            self.assertIn("& 'py' 'pc.py' --root 'vault'", task["prompt"])
            self.assertEqual(task["precheck"]["command"], '"py" "pc.py" --root "vault" ready')

    def test_orca_calls_subprocess_with_utf8_encoding(self):
        import json
        import subprocess

        from personal_context.automation import orca

        fake = subprocess.CompletedProcess(
            args=["orca"], returncode=0,
            stdout=json.dumps({"ok": True, "result": {"automations": [{"name": "Personal Context · 每日整理"}]}},
                              ensure_ascii=False),
            stderr="",
        )
        with (patch("personal_context.automation._find_orca_cli", return_value=r"C:\Orca\orca.exe"),
              patch("personal_context.automation.subprocess.run", return_value=fake) as run_mock):
            result = orca("automations", "list")
        self.assertEqual(result["automations"][0]["name"], "Personal Context · 每日整理")
        self.assertEqual(run_mock.call_args.kwargs.get("encoding"), "utf-8")

    def test_schedule_supports_claude_and_antigravity_providers(self):
        records = {}
        providers_seen = []

        def fake_orca(*args):
            if args[:2] == ("automations", "list"):
                return {"automations": list(records.values())}
            if args[:2] == ("worktree", "show"):
                return {"worktree": {"id": "ws-1", "identity": {"executionHostId": "local"}}}
            if args[:2] == ("automations", "create"):
                key = str(len(records))
                prov = args[args.index("--provider") + 1]
                providers_seen.append(("create", prov))
                weekly = "--day" in args
                record = {
                    "id": key, "name": args[args.index("--name") + 1], "provider": prov,
                    "surface": "chat", "workspaceId": "ws-1", "enabled": False,
                    "prompt": args[args.index("--prompt") + 1], "timezone": "Asia/Shanghai",
                    "rrule": "FREQ=WEEKLY;BYDAY=SU;BYHOUR=20;BYMINUTE=0" if weekly else
                             "FREQ=DAILY;BYHOUR=21;BYMINUTE=0",
                    "precheck": {"command": args[args.index("--precheck") + 1]},
                }
                records[key] = record
                return {"automation": record}
            if args[:2] == ("automations", "edit"):
                record = records[args[2]]
                if "--provider" in args:
                    prov = args[args.index("--provider") + 1]
                    record["provider"] = prov
                    providers_seen.append(("edit", prov))
                return {"automation": record}
            self.fail(f"Unexpected Orca call: {args[:2]}")

        with (tempfile.TemporaryDirectory() as directory,
              patch("personal_context.automation.ZoneInfo", return_value=None),
              patch("personal_context.automation.orca", fake_orca)):
            store = Store(Path(directory))
            state = {"paused": False, "collection_since": "2026-12-01"}
            status = schedule(store, state, "install", zone="Asia/Shanghai", provider="claude")
            self.assertEqual([t["provider"] for t in status], ["claude", "claude"])
            status = schedule(store, state, "install", zone="Asia/Shanghai", provider="antigravity")
            self.assertEqual([t["provider"] for t in status], ["antigravity", "antigravity"])
        self.assertEqual(providers_seen, [
            ("create", "claude"), ("create", "claude"),
            ("edit", "antigravity"), ("edit", "antigravity"),
        ])

    def test_standalone_schedule_darwin_and_windows_and_run_task(self):
        import plistlib
        import subprocess

        launch_calls = []
        schtasks_calls = []

        def fake_launchctl(*args):
            launch_calls.append(args)
            return subprocess.CompletedProcess(args=["launchctl", *args], returncode=0, stdout="", stderr="")

        def fake_schtasks(*args):
            schtasks_calls.append(args)
            return subprocess.CompletedProcess(args=["schtasks", *args], returncode=0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            vault = base / "vault"
            agents = base / "LaunchAgents"
            store = Store(vault)
            store.internal.mkdir(parents=True, exist_ok=True)
            state = {"paused": False, "collection_since": "2026-12-01"}

            with (patch.dict(os.environ, {"PERSONAL_CONTEXT_LAUNCH_AGENTS": str(agents)}),
                  patch("personal_context.automation.ZoneInfo", return_value=None),
                  patch("personal_context.automation._find_provider_cli", return_value="/usr/local/bin/agy"),
                  patch("personal_context.automation._run_launchctl", fake_launchctl)):
                status = standalone_schedule(store, state, "install", zone="Asia/Shanghai",
                                             enable=True, provider="antigravity", platform="darwin")
                self.assertEqual(len(status), 2)
                self.assertTrue(all(item["enabled"] and item["unit_exists"] for item in status))
                daily_plist = plistlib.loads((agents / "com.personal-context.daily.plist").read_bytes())
                self.assertEqual(daily_plist["StartCalendarInterval"], {"Hour": 21, "Minute": 0})
                self.assertEqual(daily_plist["EnvironmentVariables"]["TZ"], "Asia/Shanghai")
                self.assertIn("antigravity", daily_plist["ProgramArguments"])

                disabled = standalone_schedule(store, state, "disable", platform="darwin")
                self.assertTrue(all(not item["enabled"] for item in disabled))
                self.assertFalse((agents / "com.personal-context.daily.plist").exists())

            with (patch("personal_context.automation.ZoneInfo", return_value=None),
                  patch("personal_context.automation._find_provider_cli", return_value=r"C:\bin\claude.exe"),
                  patch("personal_context.automation._run_schtasks", fake_schtasks)):
                win_status = standalone_schedule(store, state, "install", zone="Asia/Shanghai",
                                                 enable=False, provider="claude", platform="win32")
                self.assertEqual([item["id"] for item in win_status],
                                 ["PersonalContextDaily", "PersonalContextWeekly"])
                self.assertTrue(any("/Create" in call and "PersonalContextDaily" in call for call in schtasks_calls))
                self.assertTrue(any("/DISABLE" in call for call in schtasks_calls))

            # run_task skips cleanly when paused or unready, and formats dry-run headless command
            paused_res = run_task(store, {"paused": True, "collection_since": "2026-12-01"},
                                  "daily", provider="claude")
            self.assertTrue(paused_res["skipped"])
            with patch("personal_context.automation._find_provider_cli", return_value="/usr/local/bin/claude"):
                dry = run_task(store, {"paused": False, "collection_since": "2026-12-01"},
                               "daily", provider="claude", dry_run=True)
            self.assertTrue(dry["dry_run"])
            self.assertEqual(dry["command"][:2], ["/usr/local/bin/claude", "-p"])
