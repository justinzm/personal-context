"""Configure and verify the two Orca workspace automations."""
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .install import SKILLS
from .sources import AUTOMATION_MARKER
from .store import REPO, Invalid, Store

TASKS = (
    ("Personal Context · 每日整理", "daily", "21:00", SKILLS[1]),
    ("Personal Context · 每周复盘", "weekly", "20:00", SKILLS[2]),
)


def orca(*args: str) -> dict[str, Any]:
    program = os.environ.get("ORCA_CLI_COMMAND", "orca")
    try:
        outcome = subprocess.run([program, *args, "--environment", "local", "--json"], cwd=REPO,
                                 capture_output=True, text=True, timeout=30, check=False)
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
    program = shutil.which(os.environ.get("ORCA_CLI_COMMAND", "orca"))
    node = shutil.which("node")
    if not program or not node:
        raise Invalid("配置 Orca 聊天任务需要运行 Orca 自带客户端的 Node.js")
    resources = Path(program).resolve().parent.parent
    client = resources / "app.asar.unpacked/out/cli/runtime/client.js"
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
            cwd=REPO, capture_output=True, timeout=25, check=False,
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


def schedule(store: Store, state: dict[str, Any], action: str, *, zone: str | None = None,
             workspace: str | None = None, enable: bool = False) -> object:
    tasks = owned_tasks()
    if action == "status":
        return [
            {field: row.get(field) for field in
             ("id", "name", "enabled", "surface", "rrule", "timezone", "workspaceId", "nextRunAt", "lastRunAt")}
            for row in tasks.values()
        ]
    if action == "disable":
        for record in tasks.values():
            if record["enabled"]:
                orca("automations", "edit", record["id"], "--disabled")
        return schedule(store, state, "status")
    if enable and (state["paused"] or state["collection_since"] is None):
        raise Invalid("启用调度前须完成分批导入并解除暂停")
    if not zone:
        raise Invalid("请明确指定经过核对的 IANA 时区")
    try:
        ZoneInfo(zone)
    except ZoneInfoNotFoundError as error:
        raise Invalid("无法识别该 IANA 时区") from error
    selector = workspace or "current"
    if workspace and workspace.startswith("/"):
        selector = f"path:{workspace}"
    found = orca("worktree", "show", "--worktree", selector)["worktree"]
    workspace_id = found["id"]
    local = found.get("identity", {}).get("executionHostId")
    if local and local != "local":
        raise Invalid("调度必须与私人目录位于同一台本机")
    interpreter = shlex.quote(str(Path(sys.executable)))
    cli = f"{interpreter} {shlex.quote(str(REPO / 'pc.py'))} --root {shlex.quote(str(store.root))}"
    for name, preset, hour, skill in TASKS:
        recorded = tasks.get(name)
        if recorded and recorded["workspaceId"] != workspace_id:
            raise Invalid("已安装任务位于另一工作区，请先核对")
        if preset == "daily":
            intent = "运行每日整理并分析关联。成功或暂停时保持静默。失败时仅在本任务报告简短错误类别，不输出输入、凭证或系统日志。"
        else:
            intent = "生成周报，在本任务会话展示简短摘要和可跳过的问题，允许本人直接回复。"
        prompt = (f"{AUTOMATION_MARKER}\n使用 {skill}。先阅读 `{REPO / 'skills' / skill / 'SKILL.md'}`，"
                  f"其中的 {{{{PC}}}} 指 `{cli}`。{intent}")
        precheck = cli + " ready"
        keep_enabled = bool(enable and recorded and recorded["enabled"] and recorded.get("surface") == "chat")
        options = ["--trigger", preset, "--time", hour, "--timezone", zone,
                   "--prompt", prompt, "--precheck", precheck, "--enabled" if keep_enabled else "--disabled"]
        if preset == "weekly":
            options += ["--day", "0"]
        expected = ("FREQ=DAILY;BYHOUR=21;BYMINUTE=0" if preset == "daily" else
                    "FREQ=WEEKLY;BYDAY=SU;BYHOUR=20;BYMINUTE=0")
        if not recorded:
            recorded = orca("automations", "create", "--name", name, "--provider", "codex",
                            "--workspace", f"id:{workspace_id}", "--workspace-mode", "existing", *options)["automation"]
        elif (recorded["enabled"] != keep_enabled or recorded["prompt"] != prompt
              or recorded["timezone"] != zone or set(recorded["rrule"].split(";")) != set(expected.split(";"))
              or (recorded.get("precheck") or {}).get("command") != precheck):
            recorded = orca("automations", "edit", recorded["id"], *options)["automation"]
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
