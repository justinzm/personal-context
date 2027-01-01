"""Export and import portable, symlink-free migration bundles across macOS and Windows."""
import json
import sys
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from .collection import evidence_allowed
from .memory import erased_sources, excluded_sessions, merge_spans, purge
from .store import Invalid, atomic_text, code_root, initial_state, read_json

MIGRATION_FORMAT = "personal-context-migration"
MIGRATION_VERSION = 1


def canonical_checksum(state: dict[str, Any]) -> str:
    payload = json.dumps(state, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return sha256(payload).hexdigest()


def is_empty_state(state: dict[str, Any]) -> bool:
    template = initial_state()
    return (
        all(state.get(key, default) == default for key, default in template.items() if key != "paused")
        and not state.get("erased_spans")
        and not state.get("migrated_evidence")
    )


def validate_state(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise Invalid("迁移包状态格式无效")
    template = initial_state()
    for key, default in template.items():
        if key not in raw:
            raise Invalid(f"迁移包缺少必要状态字段: {key}")
        value = raw[key]
        if key == "stage":
            if value is not None and (not isinstance(value, dict) or not isinstance(value.get("name"), str)):
                raise Invalid("迁移包 stage 字段格式无效")
        elif key == "collection_since":
            if value is not None and not isinstance(value, str):
                raise Invalid("迁移包 collection_since 字段格式无效")
        elif not isinstance(value, type(default)):
            raise Invalid(f"迁移包字段格式无效: {key}")
    if not all(isinstance(info, dict) for info in raw["projects"].values()):
        raise Invalid("迁移包 projects 字段格式无效")
    for list_key in ("excluded", "blocked_messages", "deleted_memories", "processed", "seen_sessions"):
        if not all(isinstance(item, str) for item in raw[list_key]):
            raise Invalid(f"迁移包 {list_key} 字段包含无效项")
    for ref, entry in raw["evidence"].items():
        if (not isinstance(ref, str) or not isinstance(entry, dict)
                or not isinstance(entry.get("project"), str)
                or not isinstance(entry.get("session"), str)
                or ("key" in entry and not isinstance(entry["key"], str))):
            raise Invalid("迁移包 evidence 字段格式无效")
    if "erased_spans" in raw:
        spans = raw["erased_spans"]
        if not isinstance(spans, dict):
            raise Invalid("迁移包 erased_spans 字段格式无效")
        for ref, pairs in spans.items():
            if not isinstance(ref, str) or (
                pairs is not None and (
                    not isinstance(pairs, list)
                    or not all(
                        isinstance(p, list) and len(p) == 2
                        and all(isinstance(n, int) and not isinstance(n, bool) for n in p)
                        for p in pairs
                    )
                )
            ):
                raise Invalid("迁移包 erased_spans 字段格式无效")
    if "migrated_evidence" in raw and (
        not isinstance(raw["migrated_evidence"], list)
        or not all(isinstance(item, str) for item in raw["migrated_evidence"])
    ):
        raise Invalid("迁移包 migrated_evidence 字段格式无效")
    if "lang" in raw and raw["lang"] not in {"zh", "en"}:
        raise Invalid("迁移包 lang 字段格式无效")
    return raw


def export_bundle(state: dict[str, Any], destination: Path, *, force: bool = False) -> dict[str, Any]:
    expanded = destination.expanduser()
    target = expanded.resolve()
    protected = code_root()
    if target.is_relative_to(protected) or protected.is_relative_to(target):
        raise Invalid("迁移包必须导出到项目目录之外，避免私人记忆随代码提交")
    if target.is_dir():
        raise Invalid("导出路径必须是文件，不能是目录")
    if (expanded.exists() or expanded.is_symlink() or target.exists()) and not force:
        raise Invalid("导出文件已存在，请更换路径或显式指定 --force")
    if not target.parent.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
    checksum = canonical_checksum(state)
    bundle = {
        "format": MIGRATION_FORMAT,
        "version": MIGRATION_VERSION,
        "created_at": datetime.now().astimezone().isoformat(),
        "platform": sys.platform,
        "sha256": checksum,
        "state": state,
    }
    atomic_text(target, json.dumps(bundle, ensure_ascii=False))
    return {
        "exported": str(target),
        "version": MIGRATION_VERSION,
        "sha256": checksum,
        "memory_count": len(state["memories"]),
        "processed": len(state["processed"]),
        "paused": bool(state["paused"]),
    }


def load_bundle(source: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    path = source.expanduser().resolve()
    if not path.is_file():
        raise Invalid("找不到迁移包文件")
    try:
        bundle = read_json(path)
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        raise Invalid("迁移包不是有效的 UTF-8 JSON 文件") from exc
    if not isinstance(bundle, dict) or bundle.get("format") != MIGRATION_FORMAT:
        raise Invalid("迁移包格式标识不匹配")
    version = bundle.get("version")
    if isinstance(version, bool) or version != MIGRATION_VERSION:
        raise Invalid(f"不支持的迁移包版本: {version}")
    expected_sha = bundle.get("sha256")
    if not isinstance(expected_sha, str):
        raise Invalid("迁移包缺少 sha256 校验和")
    incoming = validate_state(bundle.get("state"))
    if canonical_checksum(incoming) != expected_sha:
        raise Invalid("迁移包校验和不匹配，文件可能已损坏或被篡改")
    return bundle, incoming


def import_bundle(current_state: dict[str, Any], source: Path, *, replace: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    path = source.expanduser().resolve()
    bundle, incoming = load_bundle(path)

    target_non_empty = not is_empty_state(current_state)
    if target_non_empty and not replace:
        raise Invalid("目标记忆库已有数据，请使用空库导入或显式指定 --replace")

    pending_review = {
        "projects": [
            {"project": project, "kind": info.get("kind"), "allow": bool(info.get("allow"))}
            for project, info in sorted(incoming["projects"].items())
        ],
        "cleared_session_grants": len(incoming.get("session_grants", {})),
        "unconfirmed_stage": (
            incoming["stage"]["name"]
            if incoming.get("stage") and not incoming["stage"].get("confirmed")
            else None
        ),
    }

    # Capture which evidence entries were visible under the source machine's rules
    # before clearing active collection authorizations for the destination machine.
    readable_keys = {
        key
        for ref, entry in incoming["evidence"].items()
        if isinstance(entry, dict) and evidence_allowed(incoming, entry)
        for key in (ref, entry.get("key", ref))
    }

    migrated = {**initial_state(), **deepcopy(incoming)}
    if "lang" not in incoming and "lang" in current_state:
        migrated["lang"] = current_state["lang"]
    migrated["projects"] = {}
    migrated["session_grants"] = {}
    if readable_keys:
        migrated["migrated_evidence"] = sorted(readable_keys)
    else:
        migrated.pop("migrated_evidence", None)

    if target_non_empty and replace:
        erased = merge_spans(erased_sources(current_state), erased_sources(migrated))
        deleted = set(current_state.get("deleted_memories", [])) | set(migrated.get("deleted_memories", []))
        excluded_input = set(current_state.get("excluded", [])) | set(migrated.get("excluded", []))
        excluded = excluded_sessions(
            migrated,
            excluded_sessions(current_state, excluded_input),
        )
        purge(migrated, erased, deleted)
        migrated["blocked_messages"] = sorted(erased)
        migrated["erased_spans"] = erased
        migrated["deleted_memories"] = sorted(deleted)
        migrated["excluded"] = sorted(excluded)

    summary = {
        "imported": str(path),
        "version": MIGRATION_VERSION,
        "source_platform": bundle.get("platform"),
        "paused": bool(migrated["paused"]),
        "memory_count": len(migrated["memories"]),
        "processed": len(migrated["processed"]),
        "pending_review": pending_review,
        "backup": "pre-import" if (target_non_empty and replace) else None,
    }
    return migrated, summary
