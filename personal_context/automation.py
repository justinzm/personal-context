"""Configure and verify Orca workspace automations and optional standalone OS schedulers."""
import json
import os
import plistlib
import shlex
import shutil
import subprocess
import sys
from collections.abc import Mapping
from importlib.util import find_spec
from pathlib import Path, PurePath, PureWindowsPath
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .install import SKILLS, format_cli
from .sources import AUTOMATION_MARKER
from .store import (
    Invalid,
    Store,
    atomic_text,
    cli_script,
    runtime_workdir,
    skills_root,
    state_lang,
)

PROVIDERS = ("codex", "claude", "antigravity")
BACKENDS = ("orca", "standalone")
TASKS = (
    ("Personal Context · 每日整理", "daily", "21:00", SKILLS[1]),
    ("Personal Context · 每周复盘", "weekly", "20:00", SKILLS[2]),
)
STANDALONE_LABELS = {
    "daily": "com.personal-context.daily",
    "weekly": "com.personal-context.weekly",
}
STANDALONE_WIN_NAMES = {
    "daily": "PersonalContextDaily",
    "weekly": "PersonalContextWeekly",
}


def _is_absolute_workspace(value: str, *, windows: bool | None = None) -> bool:
    is_windows = os.name == "nt" if windows is None else windows
    return PureWindowsPath(value).is_absolute() if is_windows else value.startswith("/")


def _cmd_quote(value: str) -> str:
    if "\r" in value or "\n" in value:
        raise Invalid("调度命令路径不能包含换行符")
    # Escape any embedded quotes and trailing backslashes for cmd.exe / CreateProcess.
    escaped = value.replace('"', '\\"')
    if escaped.endswith("\\"):
        escaped += "\\"
    return f'"{escaped}"'


def format_precheck_cli(executable: str, script: PurePath, root: PurePath, *,
                        windows: bool | None = None) -> str:
    is_windows = os.name == "nt" if windows is None else windows
    if is_windows:
        # Orca executes local precheck via Node spawn(command, { shell: true }),
        # which uses cmd.exe on Windows rather than PowerShell.
        return f"{_cmd_quote(executable)} {_cmd_quote(str(script))} --root {_cmd_quote(str(root))}"
    return f"{shlex.quote(executable)} {shlex.quote(str(script))} --root {shlex.quote(str(root))}"


def _find_orca_cli(*, windows: bool | None = None, env: Mapping[str, str] | None = None) -> str | None:
    is_windows = os.name == "nt" if windows is None else windows
    environ = os.environ if env is None else env
    configured = environ.get("ORCA_CLI_COMMAND")
    if configured:
        if Path(configured).is_file():
            return configured
        found = shutil.which(configured, path=environ.get("PATH"))
        if found:
            return found
    found = shutil.which("orca", path=environ.get("PATH"))
    if found:
        return found
    if is_windows:
        local_appdata = environ.get("LOCALAPPDATA")
        if local_appdata:
            for name in ("orca.exe", "orca.cmd"):
                candidate = Path(local_appdata) / "Programs/orca/resources/bin" / name
                if candidate.is_file():
                    return str(candidate)
    return None


def _find_runtime_client(program: str) -> Path:
    resources = Path(program).resolve().parent.parent
    return resources / "app.asar.unpacked/out/cli/runtime/client.js"


def orca(*args: str) -> dict[str, Any]:
    program = _find_orca_cli() or os.environ.get("ORCA_CLI_COMMAND", "orca")
    try:
        outcome = subprocess.run([program, *args, "--environment", "local", "--json"], cwd=runtime_workdir(),
                                 capture_output=True, text=True, encoding="utf-8", timeout=30, check=False)
    except subprocess.TimeoutExpired as error:
        raise Invalid("Orca 在 30 秒内未响应，请查询任务状态后重试") from error
    try:
        response = json.loads(outcome.stdout)
    except ValueError as error:
        raise Invalid("Orca 未返回可识别的结果；请确认运行时可连接") from error
    if outcome.returncode or not response.get("ok"):
        code = response.get("error", {}).get("code", "unknown")
        raise Invalid(f"Orca 操作失败 ({code})")
    return response["result"]


def set_chat_surface(record: dict[str, Any]) -> None:
    # Orca 1.4's CLI always creates terminal tasks. Its installed runtime client
    # supports the same Chat launch-setting update used by the Orca editor.
    program = _find_orca_cli()
    node = shutil.which("node")
    if not program or not node:
        raise Invalid("配置 Orca 聊天任务需要运行 Orca 自带客户端的 Node.js")
    client = _find_runtime_client(program)
    if not client.is_file():
        raise Invalid("未找到 Orca 随附运行时客户端，请在 Orca 编辑任务并选择聊天")
    script = r"""
const path = require('node:path');
const [modulePath, id, name, workspaceId, marker] = process.argv.slice(1);
const runtimeDir = path.dirname(modulePath);
const { RuntimeClient } = require(modulePath);
const { adoptSessionToolCaller, tradeSessionToolToken } = require(path.join(runtimeDir, 'session-tool-caller.js'));
const { dropForeignTerminalHandle } = require(path.join(runtimeDir, 'connection/runtime-source-fence.js'));
const { dropBorrowedPaneIdentity } = require(path.join(runtimeDir, 'claude-background-caller.js'));
const { callerChat } = require(path.join(runtimeDir, '../automations/automation-caller-chat.js'));
const localClient = () => new RuntimeClient(undefined, 10000, null, null);

async function configure() {
    await adoptSessionToolCaller(process.env, token => tradeSessionToolToken(localClient(), token));
    if (process.env.ORCA_TERMINAL_HANDLE) dropForeignTerminalHandle(process.env);
    await dropBorrowedPaneIdentity(process.env, async () => localClient());
    const client = localClient();
    const { result: { automation, owner } } = await client.call('automation.show', { id });
    if (automation.name !== name || automation.workspaceId !== workspaceId || automation.enabled
            || !automation.prompt.startsWith(marker + '\n')) {
        throw new Error('The automation changed before its launch surface could be updated');
    }
    const { result } = await client.call('automation.update', {
        id,
        ...(owner ? { expectedOwner: owner } : {}),
        updates: { launchSetupPatch: { surface: 'chat' } },
        ...callerChat(),
    });
    if (result.automation.surface !== 'chat' || result.automation.enabled) {
        throw new Error('Chat launch settings were not saved');
    }
}
configure().catch(() => { process.exitCode = 1; });
"""
    try:
        result = subprocess.run(
            [node, "-e", script, str(client), record["id"], record["name"], record["workspaceId"], AUTOMATION_MARKER],
            cwd=runtime_workdir(), capture_output=True, text=True, encoding="utf-8", timeout=25, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise Invalid("Orca 切换聊天启动超时，请检查任务状态") from error
    if result.returncode:
        raise Invalid("Orca 无法保存聊天启动，请核对所用版本和任务状态")


def owned_tasks() -> dict[str, dict[str, Any]]:
    names = {task[0] for task in TASKS}
    result = {}
    for record in orca("automations", "list")["automations"]:
        name = record["name"]
        if name in names:
            if not record["prompt"].startswith(AUTOMATION_MARKER + "\n") or name in result:
                raise Invalid("Orca 已存在同名任务，请先核对任务归属")
            result[name] = record
    return result


def _validate_timezone(zone: str | None) -> str:
    if not zone:
        raise Invalid("请明确指定经过核对的 IANA 时区")
    try:
        ZoneInfo(zone)
    except ZoneInfoNotFoundError as error:
        if os.name == "nt" and find_spec("tzdata") is None:
            raise Invalid("无法识别该 IANA 时区；Windows 请先运行 python -m pip install tzdata") from error
        raise Invalid("无法识别该 IANA 时区") from error
    return zone


def build_task_prompt(store: Store, preset: str, *, lang: str = "zh") -> str:
    skill = SKILLS[1] if preset == "daily" else SKILLS[2]
    cli = format_cli(str(Path(sys.executable)), cli_script(), store.root)
    skill_file = skills_root(lang) / skill / "SKILL.md"
    if lang == "en":
        if preset == "daily":
            intent = ("Run the daily update and analyze cross-project connections. Stay silent on success or when "
                      "paused. On failure, report only a short error category without echoing transcripts, "
                      "credentials, or raw logs.")
        else:
            intent = ("Generate the weekly review and present a concise summary with skippable questions in this "
                      "session so the user can reply directly.")
        return (f"{AUTOMATION_MARKER}\nUse {skill}. First read `{skill_file}`, "
                f"where `{{{{PC}}}}` stands for `{cli}`. {intent}")
    if preset == "daily":
        intent = "运行每日整理并分析关联。成功或暂停时保持静默。失败时仅在本任务报告简短错误类别，不输出输入、凭证或系统日志。"
    else:
        intent = "生成周报，在本任务会话展示简短摘要和可跳过的问题，允许本人直接回复。"
    return (f"{AUTOMATION_MARKER}\n使用 {skill}。先阅读 `{skill_file}`，"
            f"其中的 {{{{PC}}}} 指 `{cli}`。{intent}")


def _find_provider_cli(provider: str, *, env: Mapping[str, str] | None = None) -> str | None:
    environ = os.environ if env is None else env
    env_names = {
        "codex": "PERSONAL_CONTEXT_CODEX_CLI",
        "claude": "PERSONAL_CONTEXT_CLAUDE_CLI",
        "antigravity": "PERSONAL_CONTEXT_ANTIGRAVITY_CLI",
    }
    defaults = {
        "codex": ("codex",),
        "claude": ("claude",),
        "antigravity": ("agy", "antigravity"),
    }
    configured = environ.get(env_names[provider])
    if configured:
        if Path(configured).is_file():
            return configured
        found = shutil.which(configured, path=environ.get("PATH"))
        if found:
            return found
    for binary in defaults[provider]:
        found = shutil.which(binary, path=environ.get("PATH"))
        if found:
            return found
    return None


def build_headless_command(provider: str, prompt: str, *,
                           env: Mapping[str, str] | None = None) -> list[str]:
    if provider not in PROVIDERS:
        raise Invalid(f"不支持的执行器：{provider}")
    binary = _find_provider_cli(provider, env=env)
    if not binary:
        raise Invalid(f"未找到 {provider} 命令行工具，请确认已安装并在 PATH 中可用")
    if provider == "codex":
        return [binary, "exec", prompt]
    return [binary, "-p", prompt]


def run_task(store: Store, controls: Mapping[str, Any], preset: str, *,
             provider: str = "codex", dry_run: bool = False,
             timeout: int = 600) -> dict[str, Any]:
    if preset not in {"daily", "weekly"}:
        raise Invalid(f"不支持的任务类型：{preset}")
    if provider not in PROVIDERS:
        raise Invalid(f"不支持的执行器：{provider}")
    if controls.get("paused") or controls.get("collection_since") is None:
        return {"skipped": True, "reason": "paused_or_unready", "task": preset, "provider": provider}
    prompt = build_task_prompt(store, preset, lang=state_lang(controls))
    cmd = build_headless_command(provider, prompt)
    if dry_run:
        return {"dry_run": True, "task": preset, "provider": provider, "command": cmd}
    try:
        outcome = subprocess.run(cmd, cwd=runtime_workdir(store.root), capture_output=True, text=True,
                                 encoding="utf-8", timeout=timeout, check=False)
    except subprocess.TimeoutExpired as error:
        raise Invalid(f"独立任务超时 ({preset}/{provider})") from error
    if outcome.returncode != 0:
        raise Invalid(f"独立任务执行失败 ({preset}/{provider}, exit={outcome.returncode})")
    return {"ok": True, "skipped": False, "task": preset, "provider": provider}


def _standalone_manifest_path(store: Store) -> Path:
    return store.internal / "standalone-schedule.json"


def _launch_agents_dir(*, home: Path | None = None, env: Mapping[str, str] | None = None) -> Path:
    environ = os.environ if env is None else env
    configured = environ.get("PERSONAL_CONTEXT_LAUNCH_AGENTS")
    if configured:
        return Path(configured).expanduser()
    base_home = Path.home() if home is None else home
    return base_home / "Library/LaunchAgents"


def _launchd_plist(store: Store, preset: str, provider: str, zone: str) -> bytes:
    label = STANDALONE_LABELS[preset]
    calendar: dict[str, int] = {"Hour": 21, "Minute": 0} if preset == "daily" else {"Weekday": 0, "Hour": 20, "Minute": 0}
    payload: dict[str, Any] = {
        "Label": label,
        "ProgramArguments": [
            str(Path(sys.executable)),
            str(cli_script()),
            "--root",
            str(store.root),
            "run-task",
            preset,
            "--provider",
            provider,
        ],
        "StartCalendarInterval": calendar,
        "WorkingDirectory": str(runtime_workdir(store.root)),
        "EnvironmentVariables": {"TZ": zone},
    }
    return plistlib.dumps(payload, fmt=plistlib.FMT_XML, sort_keys=True)


def _run_launchctl(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["launchctl", *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=20, check=False)


def _run_schtasks(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["schtasks", *args], capture_output=True, text=True,
                          encoding="utf-8", timeout=20, check=False)


def standalone_schedule(store: Store, state: dict[str, Any], action: str, *,
                        zone: str | None = None, enable: bool = False,
                        provider: str = "codex", platform: str | None = None) -> list[dict[str, Any]]:
    if provider not in PROVIDERS:
        raise Invalid(f"不支持的调度执行器：{provider}")
    target_platform = sys.platform if platform is None else platform
    manifest_path = _standalone_manifest_path(store)
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    tasks_map: dict[str, dict[str, Any]] = dict(manifest.get("tasks", {}))

    if action == "status":
        result: list[dict[str, Any]] = []
        for preset in ("daily", "weekly"):
            item = tasks_map.get(preset)
            if not item:
                continue
            unit = item.get("unit")
            installed = Path(unit).is_file() if isinstance(unit, str) and target_platform == "darwin" else True
            result.append({**item, "backend": "standalone", "unit_exists": installed})
        return result

    if action == "disable":
        for preset, item in list(tasks_map.items()):
            if target_platform == "darwin":
                unit = item.get("unit")
                if isinstance(unit, str) and Path(unit).is_file():
                    uid = os.getuid() if hasattr(os, "getuid") else 0
                    _run_launchctl("bootout", f"gui/{uid}", unit)
                    Path(unit).unlink(missing_ok=True)
            elif target_platform == "win32":
                _run_schtasks("/Change", "/TN", STANDALONE_WIN_NAMES[preset], "/DISABLE")
            item["enabled"] = False
            tasks_map[preset] = item
        if tasks_map:
            manifest["tasks"] = tasks_map
            atomic_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2))
        return standalone_schedule(store, state, "status", platform=target_platform)

    if enable and (state["paused"] or state["collection_since"] is None):
        raise Invalid("启用调度前须完成分批导入并解除暂停")
    validated_zone = _validate_timezone(zone)
    if target_platform not in {"darwin", "win32"}:
        raise Invalid("独立调度目前支持 macOS (launchd) 与 Windows (Task Scheduler)")

    build_headless_command(provider, "precheck")
    new_tasks: dict[str, dict[str, Any]] = {}
    for name, preset, hour, _skill in TASKS:
        rrule = ("FREQ=DAILY;BYHOUR=21;BYMINUTE=0" if preset == "daily" else
                 "FREQ=WEEKLY;BYDAY=SU;BYHOUR=20;BYMINUTE=0")
        if target_platform == "darwin":
            agents_dir = _launch_agents_dir()
            agents_dir.mkdir(parents=True, exist_ok=True)
            plist_path = agents_dir / f"{STANDALONE_LABELS[preset]}.plist"
            uid = os.getuid() if hasattr(os, "getuid") else 0
            if enable:
                plist_bytes = _launchd_plist(store, preset, provider, validated_zone)
                plist_path.write_bytes(plist_bytes)
                _run_launchctl("bootout", f"gui/{uid}", str(plist_path))
                boot = _run_launchctl("bootstrap", f"gui/{uid}", str(plist_path))
                if boot.returncode != 0:
                    fallback = _run_launchctl("load", "-w", str(plist_path))
                    if fallback.returncode != 0:
                        raise Invalid(f"无法启用 macOS launchd 任务 ({STANDALONE_LABELS[preset]})")
            else:
                if plist_path.is_file():
                    _run_launchctl("bootout", f"gui/{uid}", str(plist_path))
                plist_path.write_bytes(_launchd_plist(store, preset, provider, validated_zone))
            new_tasks[preset] = {
                "id": STANDALONE_LABELS[preset],
                "name": name,
                "provider": provider,
                "enabled": enable,
                "rrule": rrule,
                "timezone": validated_zone,
                "unit": str(plist_path),
            }
        else:
            task_name = STANDALONE_WIN_NAMES[preset]
            tr = (f"{format_precheck_cli(str(Path(sys.executable)), cli_script(), store.root, windows=True)} "
                  f"run-task {preset} --provider {provider}")
            create_args = ["/Create", "/F", "/TN", task_name, "/TR", tr,
                           "/SC", "DAILY" if preset == "daily" else "WEEKLY", "/ST", hour]
            if preset == "weekly":
                create_args += ["/D", "SUN"]
            created = _run_schtasks(*create_args)
            if created.returncode != 0:
                raise Invalid(f"无法创建 Windows 计划任务 ({task_name})")
            if not enable:
                _run_schtasks("/Change", "/TN", task_name, "/DISABLE")
            new_tasks[preset] = {
                "id": task_name,
                "name": name,
                "provider": provider,
                "enabled": enable,
                "rrule": rrule,
                "timezone": validated_zone,
                "unit": task_name,
            }

    manifest["tasks"] = new_tasks
    atomic_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2))
    return standalone_schedule(store, state, "status", platform=target_platform)


def schedule(store: Store, state: dict[str, Any], action: str, *, zone: str | None = None,
             workspace: str | None = None, enable: bool = False,
             provider: str = "codex", backend: str = "orca") -> object:
    if backend not in BACKENDS:
        raise Invalid(f"不支持的调度后端：{backend}")
    if backend == "standalone":
        return standalone_schedule(store, state, action, zone=zone, enable=enable, provider=provider)
    if provider not in PROVIDERS:
        raise Invalid(f"不支持的调度执行器：{provider}")
    tasks = owned_tasks()
    if action == "status":
        return [
            {field: row.get(field) for field in
             ("id", "name", "provider", "enabled", "surface", "rrule", "timezone", "workspaceId", "nextRunAt", "lastRunAt")}
            for row in tasks.values()
        ]
    if action == "disable":
        for record in tasks.values():
            if record["enabled"]:
                orca("automations", "edit", record["id"], "--disabled")
        return schedule(store, state, "status")
    if enable and (state["paused"] or state["collection_since"] is None):
        raise Invalid("启用调度前须完成分批导入并解除暂停")
    zone = _validate_timezone(zone)
    selector = workspace or "current"
    if workspace and _is_absolute_workspace(workspace):
        selector = f"path:{workspace}"
    found = orca("worktree", "show", "--worktree", selector)["worktree"]
    workspace_id = found["id"]
    local = found.get("identity", {}).get("executionHostId")
    if local and local != "local":
        raise Invalid("调度必须与私人目录位于同一台本机")
    script_path = cli_script()
    lang = state_lang(state)
    precheck_cli = format_precheck_cli(str(Path(sys.executable)), script_path, store.root)
    for name, preset, hour, _skill in TASKS:
        recorded = tasks.get(name)
        if recorded and recorded["workspaceId"] != workspace_id:
            raise Invalid("已安装任务位于另一工作区，请先核对")
        prompt = build_task_prompt(store, preset, lang=lang)
        precheck = precheck_cli + " ready"
        keep_enabled = bool(enable and recorded and recorded["enabled"] and recorded.get("surface") == "chat")
        options = ["--trigger", preset, "--time", hour, "--timezone", zone,
                   "--prompt", prompt, "--precheck", precheck, "--enabled" if keep_enabled else "--disabled"]
        if preset == "weekly":
            options += ["--day", "0"]
        expected = ("FREQ=DAILY;BYHOUR=21;BYMINUTE=0" if preset == "daily" else
                    "FREQ=WEEKLY;BYDAY=SU;BYHOUR=20;BYMINUTE=0")
        if not recorded:
            recorded = orca("automations", "create", "--name", name, "--provider", provider,
                            "--workspace", f"id:{workspace_id}", "--workspace-mode", "existing", *options)["automation"]
        elif (recorded["enabled"] != keep_enabled or recorded["prompt"] != prompt
              or recorded["timezone"] != zone or set(recorded["rrule"].split(";")) != set(expected.split(";"))
              or (recorded.get("precheck") or {}).get("command") != precheck
              or ((recorded.get("provider") or "codex") != provider)):
            edit_options = ["--provider", provider, *options] if (recorded.get("provider") or "codex") != provider else options
            recorded = orca("automations", "edit", recorded["id"], *edit_options)["automation"]
        if recorded.get("surface") != "chat":
            set_chat_surface(recorded)
    configured = owned_tasks()
    if set(configured) != {task[0] for task in TASKS} or any(
            t.get("surface") != "chat" or t["workspaceId"] != workspace_id for t in configured.values()):
        raise Invalid("Orca 两项任务都需要保存聊天启动")
    if enable:
        enable_tasks(configured)
    return schedule(store, state, "status")


def enable_tasks(configured: dict[str, dict[str, Any]]) -> None:
    attempted: list[dict[str, Any]] = []
    try:
        for task in configured.values():
            if not task["enabled"]:
                attempted.append(task)
                orca("automations", "edit", task["id"], "--enabled")
        current = owned_tasks()
        if set(current) != configured.keys() or any(
                not current[name]["enabled"] or current[name].get("surface") != "chat"
                or current[name]["id"] != task["id"] or current[name]["workspaceId"] != task["workspaceId"]
                for name, task in configured.items()):
            raise Invalid("Orca 未确认两项聊天任务均已启用")
    except (Invalid, OSError) as error:
        uncertain = False
        for task in reversed(attempted):
            try:
                record = orca("automations", "show", task["id"])["automation"]
                if any(record[key] != task[key] for key in ("name", "workspaceId", "prompt")):
                    uncertain = True
                elif record["enabled"]:
                    restored = orca("automations", "edit", task["id"], "--disabled")["automation"]
                    uncertain |= restored["enabled"]
            except (Invalid, OSError):
                uncertain = True
        if uncertain:
            raise Invalid("Orca 启用失败，且无法确认本次改动已撤销，请核对两项任务状态") from error
        raise
