import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .automation import BACKENDS, PROVIDERS, run_task, schedule
from .collection import discover, preview
from .demo import run_demo
from .engagement import feedback, reminder, save_insights, save_report
from .install import (
    TARGETS,
    claude_session_start_hook,
    default_target_home,
    install,
    resolve_targets,
)
from .memory import (
    apply_memories,
    build_read,
    purge,
    reflection_inputs,
    restore,
    scrub_backups,
    search,
    source_deletion,
)
from .migration import export_bundle, import_bundle, load_bundle
from .render import render
from .share import build_share_review
from .sources import canonical_project, inventory
from .stages import STAGES, stage, staged_preview
from .store import LANGUAGES, Invalid, Store, normalize_lang, read_json, state_lang


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(prog="personal-context")
    cli.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    cli.add_argument("--root", type=Path, default=Path(
        os.environ.get("PERSONAL_CONTEXT_ROOT", Path.home() / ".personal-context")))
    cli.add_argument("--catalog", type=Path, default=os.environ.get("PERSONAL_CONTEXT_CATALOG"))
    commands = cli.add_subparsers(dest="command", required=True)
    init_cmd = commands.add_parser("init")
    init_cmd.add_argument("--lang", choices=LANGUAGES, default=None)
    for command in ("discover", "status", "pause", "resume", "ready"):
        commands.add_parser(command)
    demo_cmd = commands.add_parser("demo")
    demo_cmd.add_argument("--output", type=Path, default=None)
    demo_cmd.add_argument("--lang", choices=LANGUAGES, default=None)
    demo_cmd.add_argument("--force", action="store_true")
    classify = commands.add_parser("classify")
    classify.add_argument("project")
    classify.add_argument("kind", choices=["personal", "work", "unknown", "excluded"])
    classify.add_argument("--allow", action="store_true")
    for command in ("exclude", "include", "allow-session", "revoke-session"):
        commands.add_parser(command).add_argument("session")
    for command in ("preview", "apply"):
        collect = commands.add_parser(command)
        bounds = collect.add_mutually_exclusive_group()
        bounds.add_argument("--days", type=int)
        bounds.add_argument("--since")
        bounds.add_argument("--session")
        bounds.add_argument("--recent", action="store_true")
        bounds.add_argument("--staged", action="store_true")
        collect.add_argument("--limit", type=int)
        collect.add_argument("--immediate", action="store_true")
    commands.add_parser("read").add_argument("target", nargs="?", default="index")
    lookup = commands.add_parser("search")
    lookup.add_argument("terms", nargs="+")
    lookup.add_argument("--historical", action="store_true")
    commands.add_parser("delete").add_argument("memory")
    for command in ("backup", "restore"):
        commands.add_parser(command).add_argument("name")
    export_cmd = commands.add_parser("export")
    export_cmd.add_argument("path", type=Path)
    export_cmd.add_argument("--force", action="store_true")
    import_cmd = commands.add_parser("import")
    import_cmd.add_argument("path", type=Path)
    import_cmd.add_argument("--replace", action="store_true")
    commands.add_parser("reflect-input").add_argument("--days", type=int, default=7)
    commands.add_parser("remind").add_argument("--session")
    for command in ("insights", "report"):
        commands.add_parser(command)
    share_cmd = commands.add_parser("share-review")
    share_cmd.add_argument("report_id", nargs="?", default=None)
    share_cmd.add_argument("--output", type=Path, default=None)
    share_cmd.add_argument("--lang", choices=LANGUAGES, default=None)
    share_cmd.add_argument("--include-topics", action="store_true")
    share_cmd.add_argument("--force", action="store_true")
    batches = commands.add_parser("stage").add_subparsers(dest="stage_action", required=True)
    batches.add_parser("start").add_argument("value", choices=STAGES)
    batches.add_parser("confirm").add_argument("value", metavar="REVIEW")
    for command in ("install", "uninstall"):
        setup = commands.add_parser(command)
        setup.add_argument("--target", choices=[*TARGETS, "all"], default="codex")
        setup.add_argument("--codex-home", type=Path, default=None)
        setup.add_argument("--claude-home", type=Path, default=None)
        setup.add_argument("--antigravity-home", type=Path, default=None)
        setup.add_argument("--cursor-home", type=Path, default=None)
        if command == "install":
            setup.add_argument("--with-hook", action="store_true")
            setup.add_argument("--lang", choices=LANGUAGES, default=None)
    hook = commands.add_parser("hook").add_subparsers(dest="hook_action", required=True)
    hook.add_parser("claude-session-start")
    task_runner = commands.add_parser("run-task")
    task_runner.add_argument("preset", choices=["daily", "weekly"])
    task_runner.add_argument("--provider", choices=PROVIDERS, default="codex")
    task_runner.add_argument("--dry-run", action="store_true")
    automation = commands.add_parser("schedule").add_subparsers(dest="schedule_action", required=True)
    for command in ("status", "disable"):
        sub = automation.add_parser(command)
        sub.add_argument("--backend", choices=BACKENDS, default="orca")
    configure = automation.add_parser("install")
    configure.add_argument("--timezone", required=True)
    configure.add_argument("--workspace")
    configure.add_argument("--provider", choices=PROVIDERS, default="codex")
    configure.add_argument("--backend", choices=BACKENDS, default="orca")
    configure.add_argument("--enable", action="store_true")
    return cli


def execute(args: argparse.Namespace, store: Store, state: dict[str, Any]) -> object:
    command = args.command
    if command == "init":
        changed = False
        if getattr(args, "lang", None) is not None:
            resolved_lang = normalize_lang(args.lang)
            if state_lang(state) != resolved_lang:
                if resolved_lang == "en":
                    state["lang"] = "en"
                else:
                    state.pop("lang", None)
                changed = True
        if not store.current.exists() or changed:
            store.publish(state, render(state))
    elif command == "discover":
        return [] if state["paused"] else discover(state, args.catalog)
    elif command in {"preview", "apply"}:
        if (args.days is not None and args.days < 1) or (args.limit is not None and args.limit < 1):
            raise Invalid("天数和数量必须大于零")
        if args.immediate and not args.session:
            raise Invalid("即时记录需要指定原始会话")
        result = (staged_preview(state, args.catalog, args.limit) if args.staged else
                  preview(state, args.catalog, days=args.days, since=args.since,
                          only=args.session, limit=args.limit, immediate=args.immediate,
                          recent=args.recent))
        if command == "preview":
            return result
        if state["paused"]:
            return {"paused": True, "memories": [], "processed": 0}
        if not store.current.exists():
            store.publish(state, render(state))
        before = store.load()
        proposal = json.load(sys.stdin)
        changes = apply_memories(state, result, proposal, immediate=args.immediate)
        feedback(state, proposal, result)
        if state != before:
            store.backup(before)
            store.publish(state, render(state))
        return changes
    elif command == "stage":
        result = stage(state, args.catalog, args.stage_action, args.value)
        store.publish(state, render(state))
        return result
    elif command in {"install", "uninstall"}:
        targets = resolve_targets(args.target)
        homes = {
            "codex": args.codex_home or default_target_home("codex"),
            "claude": args.claude_home or default_target_home("claude"),
            "antigravity": args.antigravity_home or default_target_home("antigravity"),
            "cursor": args.cursor_home or default_target_home("cursor"),
        }
        explicit_lang = getattr(args, "lang", None)
        if command == "install" and explicit_lang is not None:
            resolved_lang = normalize_lang(explicit_lang)
            if state_lang(state) != resolved_lang:
                if resolved_lang == "en":
                    state["lang"] = "en"
                else:
                    state.pop("lang", None)
                if store.current.exists():
                    store.publish(state, render(state))
        else:
            resolved_lang = state_lang(state)
        return install(store, remove=command == "uninstall", targets=targets, homes=homes,
                       with_hook=bool(getattr(args, "with_hook", False)), lang=resolved_lang)
    elif command == "schedule":
        return schedule(store, state, args.schedule_action,
                        zone=getattr(args, "timezone", None),
                        workspace=getattr(args, "workspace", None),
                        enable=getattr(args, "enable", False),
                        provider=getattr(args, "provider", "codex"),
                        backend=getattr(args, "backend", "orca"))
    elif command == "read":
        return build_read(store, state, args.target)
    elif command == "search":
        return search(store, state, args.terms, historical=args.historical)
    elif command == "reflect-input":
        if args.days < 1:
            raise Invalid("复盘天数必须大于零")
        return reflection_inputs(state, args.days)
    elif command == "share-review":
        return build_share_review(
            state,
            args.report_id,
            output=args.output,
            lang=args.lang,
            include_topics=args.include_topics,
            force=args.force,
        )
    elif command in {"remind", "insights", "report"}:
        if state["paused"]:
            return {"paused": True, "show": False}
        before = store.load()
        proposal = json.load(sys.stdin)
        if command == "remind":
            current = None
            if args.session:
                batch = preview(state, args.catalog, only=args.session, immediate=True)
                candidates = [m for session in batch["sessions"] for m in session["messages"]
                              if m["key"] in session["pending"] and m["role"] == "user"]
                if candidates and candidates[-1]["key"] == proposal.get("current_source"):
                    current = candidates[-1]
            result = reminder(state, proposal, current)
        else:
            handler = save_insights if command == "insights" else save_report
            result = handler(state, proposal)
        if state != before:
            store.backup(before)
            store.publish(state, render(state))
        return result
    elif command == "delete":
        record = state["memories"].get(args.memory)
        if not record:
            if args.memory in state.get("deleted_memories", []):
                return {"deleted": args.memory}
            raise Invalid("找不到待删除的记忆")
        purge(state, source_deletion(state, args.memory), {args.memory})
        scrub_backups(store, state)
        store.publish(state, render(state))
        return {"deleted": args.memory}
    elif command == "backup":
        store.backup(state, args.name)
    elif command == "export":
        return export_bundle(state, args.path, force=args.force)
    elif command == "import":
        migrated, summary = import_bundle(state, args.path, replace=args.replace)
        if summary["backup"] is not None:
            store.backup(state, summary["backup"])
        store.publish(migrated, render(migrated))
        scrub_backups(store, migrated)
        return summary
    elif command == "restore":
        snapshot = read_json(store.backup_path(args.name))
        restored = restore(state, snapshot)
        store.backup(state)
        state = restored
        store.publish(state, render(state))
    elif command in {"pause", "resume"}:
        state["paused"] = command == "pause"
        store.publish(state, render(state))
    elif command == "classify":
        if args.allow and args.kind != "work":
            raise Invalid("--allow 用于显式授权工作项目")
        state["projects"][canonical_project(args.project)] = {"kind": args.kind, "allow": args.allow}
        store.publish(state, render(state))
    elif command in {"exclude", "include", "allow-session", "revoke-session"}:
        groups = {}
        for session in inventory(args.catalog):
            groups.setdefault(session.id, set()).update({session.id, *session.aliases})
        matches = {sid: ids for sid, ids in groups.items() if args.session in ids}
        if len(matches) > 1:
            raise Invalid("该标识对应多个会话，请指定原始会话 ID")
        matched = next(iter(matches.values()), {args.session})
        if command in {"allow-session", "revoke-session"}:
            grants = state.setdefault("session_grants", {})
            if command == "allow-session":
                if not matches:
                    raise Invalid("找不到可单独授权的会话")
                sid = next(iter(matches))
                grants[sid] = sorted(matched | set(grants.get(sid, [])))
            else:
                candidates = matches.keys() if matches else [sid for sid, aliases in grants.items()
                                                            if args.session in aliases]
                if len(candidates) > 1:
                    raise Invalid("该标识对应多个授权，请指定原始会话 ID")
                for sid in candidates:
                    grants.pop(sid, None)
        else:
            exclusions = set(state["excluded"])
            if command == "exclude":
                exclusions.update(matched)
            else:
                exclusions.difference_update(matched)
            state["excluded"] = sorted(exclusions)
        store.publish(state, render(state))
    return {"paused": state["paused"], "root": str(store.root),
            "lang": state_lang(state),
            "stage": state["stage"], "memory_count": len(state["memories"]),
            "processed": len(state["processed"])}


def _configure_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")


def main() -> int:
    _configure_stdio()
    if os.name == "posix":
        os.umask(0o077)
    args = parser().parse_args()
    try:
        if args.command == "demo":
            result = run_demo(args.output, lang=args.lang, force=args.force)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        store = Store(args.root)
        if args.command == "import":
            load_bundle(args.path)
        if args.command == "run-task":
            with store.locked():
                controls = store.controls()
            result = run_task(store, controls, args.preset, provider=args.provider, dry_run=args.dry_run)
            print(json.dumps(result, ensure_ascii=False))
            return 0
        with store.locked():
            controls = store.controls()
            if args.command in {"status", "ready"}:
                if args.command == "ready" and (controls["paused"] or controls["collection_since"] is None):
                    raise Invalid("个人上下文尚未启用")
                if controls["stage"]:
                    controls["stage"] = {key: controls["stage"][key] for key in ("name", "confirmed")}
                result = controls | {"root": str(store.root)}
            elif args.command == "hook":
                raw = sys.stdin.read()
                try:
                    hook_payload = json.loads(raw) if raw.strip() else {}
                except json.JSONDecodeError:
                    hook_payload = {}
                result = claude_session_start_hook(controls, hook_payload)
            else:
                paused_commands = {"discover", "preview", "apply", "read", "search",
                                   "reflect-input", "share-review", "remind", "insights",
                                   "report", "schedule"}
                if controls["paused"] and args.command in paused_commands:
                    result = execute(args, store, controls)
                else:
                    state = store.load()
                    if args.command != "import":
                        scrub_backups(store, state)
                    result = execute(args, store, state)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        message = str(exc) if isinstance(exc, Invalid) else f"{type(exc).__name__}，请检查来源格式、访问权限或私人目录"
        print(message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
