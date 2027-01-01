"""Install and remove the dispatch rule and the three skill manifests across supported agents."""
import json
import os
import shlex
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import Any

from .collection import digest
from .store import Invalid, Store, atomic_text, cli_script, normalize_lang, skills_root

SKILLS = ("personal-context", "personal-context-update", "personal-context-reflect")
TARGETS = ("codex", "claude", "antigravity", "cursor")
CLAUDE_HOOK_MARKER = "hook claude-session-start"
HEADER = "<!-- PersonalContext managed skill -->"
START = "\n<!-- PersonalContext dispatch start -->\n"
END = "<!-- PersonalContext dispatch end -->\n"
CURSOR_MDC_FRONTMATTER = (
    "---\n"
    "description: Personal Context cross-agent Markdown memory dispatch\n"
    "alwaysApply: true\n"
    "---\n"
)


@dataclass(frozen=True)
class TargetSpec:
    name: str
    rules_file: str
    skills_dir: str
    env_var: str
    default_rel: str
    created_marker: str


TARGET_SPECS: dict[str, TargetSpec] = {
    "codex": TargetSpec(
        name="codex",
        rules_file="AGENTS.md",
        skills_dir="skills",
        env_var="CODEX_HOME",
        default_rel=".codex",
        created_marker="<!-- PersonalContext created AGENTS.md -->\n",
    ),
    "claude": TargetSpec(
        name="claude",
        rules_file="CLAUDE.md",
        skills_dir="skills",
        env_var="CLAUDE_CONFIG_DIR",
        default_rel=".claude",
        created_marker="<!-- PersonalContext created CLAUDE.md -->\n",
    ),
    "antigravity": TargetSpec(
        name="antigravity",
        rules_file="GEMINI.md",
        skills_dir="config/skills",
        env_var="GEMINI_HOME",
        default_rel=".gemini",
        created_marker="<!-- PersonalContext created GEMINI.md -->\n",
    ),
    "cursor": TargetSpec(
        name="cursor",
        rules_file="rules/personal-context.mdc",
        skills_dir="skills",
        env_var="CURSOR_HOME",
        default_rel=".cursor",
        created_marker="<!-- PersonalContext created personal-context.mdc -->\n",
    ),
}


def default_target_home(target: str, *, home: Path | None = None,
                        env: Mapping[str, str] | None = None) -> Path:
    spec = TARGET_SPECS[target]
    base_home = Path.home() if home is None else home
    environ = os.environ if env is None else env
    configured = environ.get(spec.env_var)
    if configured:
        return Path(configured).expanduser()
    return base_home / spec.default_rel


def resolve_targets(target: str) -> tuple[str, ...]:
    if target == "all":
        return TARGETS
    if target not in TARGET_SPECS:
        raise Invalid(f"不支持的安装目标：{target}")
    return (target,)


def fingerprint(text: str) -> bool:
    body, marker, suffix = text.rpartition("\n<!-- PersonalContext content ")
    return bool(marker) and suffix == f"{digest(body)} -->\n"


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def format_cli(executable: str, script: PurePath, root: PurePath, *, windows: bool | None = None) -> str:
    is_windows = os.name == "nt" if windows is None else windows
    if is_windows:
        return f"& {_ps_quote(executable)} {_ps_quote(str(script))} --root {_ps_quote(str(root))}"
    return f"{shlex.quote(executable)} {shlex.quote(str(script))} --root {shlex.quote(str(root))}"


def _claude_hook_command(store: Store, *, windows: bool | None = None) -> str:
    is_windows = os.name == "nt" if windows is None else windows
    script = cli_script()
    if is_windows:
        return f'"{sys.executable}" "{script}" --root "{store.root}" {CLAUDE_HOOK_MARKER}'
    return f"{shlex.quote(sys.executable)} {shlex.quote(str(script))} --root {shlex.quote(str(store.root))} {CLAUDE_HOOK_MARKER}"


def _is_managed_claude_hook(entry: Any) -> bool:
    if not isinstance(entry, dict):
        return False
    hooks = entry.get("hooks")
    if not isinstance(hooks, list):
        return False
    return any(
        isinstance(item, dict)
        and item.get("type") == "command"
        and isinstance(item.get("command"), str)
        and CLAUDE_HOOK_MARKER in item["command"]
        for item in hooks
    )


def _sync_claude_hook(store: Store, claude_home: Path, *, enable: bool, remove: bool) -> bool:
    settings_path = claude_home / "settings.json"
    existed = settings_path.exists()
    if existed:
        try:
            data = json.loads(settings_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise Invalid("无法解析 Claude Code 的 settings.json，请先检查 JSON 格式") from exc
        if not isinstance(data, dict):
            raise Invalid("Claude Code 的 settings.json 根节点必须为 JSON 对象")
    else:
        if remove or not enable:
            return False
        data = {}

    hooks_section = data.get("hooks")
    if hooks_section is None:
        if remove or not enable:
            return False
        hooks_section = {}
    if not isinstance(hooks_section, dict):
        raise Invalid("Claude Code settings.json 中的 hooks 字段格式无效")

    session_start = hooks_section.get("SessionStart")
    if session_start is None:
        existing_entries: list[Any] = []
    elif isinstance(session_start, list):
        existing_entries = list(session_start)
    else:
        raise Invalid("Claude Code settings.json 中的 hooks.SessionStart 格式无效")

    preserved = [entry for entry in existing_entries if not _is_managed_claude_hook(entry)]
    changed = len(preserved) != len(existing_entries)

    if enable and not remove:
        managed_entry = {
            "hooks": [{
                "type": "command",
                "command": _claude_hook_command(store),
            }],
        }
        new_entries = [*preserved, managed_entry]
        if new_entries != existing_entries:
            hooks_section["SessionStart"] = new_entries
            data["hooks"] = hooks_section
            changed = True
    elif changed:
        if preserved:
            hooks_section["SessionStart"] = preserved
        else:
            hooks_section.pop("SessionStart", None)
        if hooks_section:
            data["hooks"] = hooks_section
        else:
            data.pop("hooks", None)

    if changed:
        if not existed and not data:
            return False
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        atomic_text(settings_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n", preserve_mode=existed)
    return enable and not remove


def claude_session_start_hook(controls: Mapping[str, Any], payload: Any) -> dict[str, Any]:
    if controls.get("paused") or not isinstance(payload, dict):
        return {}
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id.strip():
        return {}
    sid = session_id.strip()
    if controls.get("lang") == "en":
        context_text = (
            f"PersonalContext active Claude Code session ID: `{sid}`. "
            f"Pass `--session {sid}` when running immediate capture or active reminders."
        )
    else:
        context_text = (
            f"PersonalContext 当前 Claude Code 会话 ID 为 `{sid}`。"
            f"执行即时记录或主动提醒时，使用 `--session {sid}`。"
        )
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": context_text,
        },
    }


def _dispatch_rule_body(lang: str) -> str:
    if lang == "en":
        return (
            "Use personal-context on demand before replying. Skip pure translation or localized edits, "
            "run a lightweight check for project analysis, and verify deeply for personal history or major "
            "decisions. Also invoke it when explicitly asked to remember, correct, or record feedback. "
            "Always use the skill's Python CLI to check pause state and collection scope. Use "
            "personal-context-update for routine updates and personal-context-reflect for weekly reviews.\n"
        )
    return (
        "在回复前按需使用 personal-context。翻译与局部改动跳过，"
        "项目分析轻量检索，个人历史和重要决定深入核实。明确要求记住、纠正或反馈时也调用。"
        "用 Skill 的 Python 命令检查暂停与访问范围。日常整理和周报可分别用 personal-context-update 和 "
        "personal-context-reflect。\n"
    )


def _install_target(store: Store, target: str, target_home: Path, remove: bool, *,
                    with_hook: bool = False, lang: str = "zh") -> dict[str, Any]:
    spec = TARGET_SPECS[target]
    home = target_home.expanduser().resolve()
    instructions = home / spec.rules_file
    directory = home / spec.skills_dir
    created_marker = spec.created_marker
    text = instructions.read_bytes().decode("utf-8") if instructions.exists() else ""
    if text.count(START) != text.count(END) or text.count(START) > 1:
        raise Invalid(f"全局调用规则标记损坏，请先检查 {spec.rules_file}")
    created = not instructions.exists()
    default_prefix = CURSOR_MDC_FRONTMATTER if target == "cursor" and created else ""
    if START in text:
        beginning, rest = text.split(START, 1)
        managed, ending = rest.split(END, 1)
        created = managed.startswith(created_marker)
        original = beginning + ending
    else:
        original = default_prefix if created else text

    cli = format_cli(sys.executable, cli_script(), store.root)
    block = START + (created_marker if created else "") + _dispatch_rule_body(lang) + END

    destinations = [(name, directory / name / "SKILL.md") for name in SKILLS]
    entries = {path: path.read_text(encoding="utf-8") for _, path in destinations if path.exists()}
    modified = [path for path, content in entries.items() if not fingerprint(content)]
    if not remove and modified:
        raise Invalid("现有同名 Skill 包含本地内容，请先保留改动")
    if remove:
        if original != text:
            removable_created = created and (
                not original or (target == "cursor" and original == CURSOR_MDC_FRONTMATTER)
            )
            if removable_created and not instructions.is_symlink():
                instructions.unlink()
                if instructions.parent != home and instructions.parent.is_dir() and not any(instructions.parent.iterdir()):
                    instructions.parent.rmdir()
            else:
                atomic_text(instructions.resolve(), original, preserve_mode=True)
        for path, content in entries.items():
            if fingerprint(content):
                path.unlink()
                if not any(path.parent.iterdir()):
                    path.parent.rmdir()
    else:
        home.mkdir(parents=True, exist_ok=True)
        templates_dir = skills_root(lang)
        for name, path in destinations:
            path.parent.mkdir(parents=True, exist_ok=True)
            template = (templates_dir / name / "SKILL.md").read_text(encoding="utf-8").replace("\r\n", "\n")
            front, body = template.split("\n---\n", 1)
            contents = f"{front}\n---\n\n{HEADER}\n\n" + body.replace("{{PC}}", cli)
            installed = contents + f"\n<!-- PersonalContext content {digest(contents)} -->\n"
            if not path.exists() or path.read_text(encoding="utf-8") != installed:
                atomic_text(path, installed)
        if original + block != text:
            instructions.parent.mkdir(parents=True, exist_ok=True)
            atomic_text(instructions.resolve(), original + block, preserve_mode=True)
    hook_installed = False
    if target == "claude" and (with_hook or remove):
        hook_installed = _sync_claude_hook(store, home, enable=with_hook, remove=remove)
    result: dict[str, Any] = {
        "target": target,
        "installed": not remove,
        "home": str(home),
        "rules_file": str(instructions),
        "skills_dir": str(directory),
        "preserved_skills": [str(path.parent.name) for path in modified],
    }
    if target == "claude":
        result["hook_installed"] = hook_installed
    return result


def install(store: Store, codex_home: Path | None = None, remove: bool = False, *,
            targets: Sequence[str] | None = None,
            homes: Mapping[str, Path] | None = None,
            with_hook: bool = False,
            lang: str = "zh") -> dict[str, Any]:
    resolved_lang = normalize_lang(lang)
    selected = tuple(targets) if targets is not None else ("codex",)
    resolved_homes: dict[str, Path] = {}
    for name in selected:
        if name not in TARGET_SPECS:
            raise Invalid(f"不支持的安装目标：{name}")
        if homes and name in homes:
            resolved_homes[name] = homes[name]
        elif name == "codex" and codex_home is not None:
            resolved_homes[name] = codex_home
        else:
            resolved_homes[name] = default_target_home(name)

    results = {name: _install_target(store, name, resolved_homes[name], remove,
                                     with_hook=with_hook, lang=resolved_lang)
               for name in selected}
    payload: dict[str, Any] = {
        "installed": not remove,
        "lang": resolved_lang,
        "targets": results,
    }
    if len(selected) == 1:
        only = results[selected[0]]
        payload["preserved_skills"] = only["preserved_skills"]
        if selected[0] == "codex":
            payload["codex_home"] = only["home"]
        else:
            payload["home"] = only["home"]
        if "hook_installed" in only:
            payload["hook_installed"] = only["hook_installed"]
    else:
        payload["preserved_skills"] = sorted({skill for item in results.values() for skill in item["preserved_skills"]})
    return payload
