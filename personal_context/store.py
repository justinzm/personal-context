"""Publish Markdown and its processing progress as a single generation."""
import fcntl
import json
import os
import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class Invalid(ValueError):
    pass


REPO = Path(__file__).resolve().parents[1]
VIEWS = ("INDEX.md", "profile", "memory", "focus", "insights", "reviews")


def initial_state() -> dict[str, Any]:
    return {"paused": False, "projects": {}, "session_grants": {}, "excluded": [], "blocked_messages": [], "deleted_memories": [],
            "processed": [], "seen_sessions": [], "evidence": {}, "memories": {}, "insights": {},
            "reports": {}, "reminders": {}, "corrections": {}, "stage": None,
            "collection_since": None}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_text(path: Path, contents: str, *, preserve_mode: bool = False) -> None:
    previous_mode = path.stat().st_mode & 0o777 if preserve_mode and path.exists() else 0o600
    fd, name = tempfile.mkstemp(dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            os.fchmod(stream.fileno(), previous_mode)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


class Store:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        if self.root.is_relative_to(REPO) or REPO.is_relative_to(self.root):
            raise Invalid("私人目录必须位于项目目录之外，且不能包含项目目录")
        self.internal = self.root / ".state"
        self.current = self.root / "current"
        self.backup_dir = self.root / "backups"

    @contextmanager
    def locked(self) -> Iterator[None]:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.root.stat().st_mode & 0o077:
            raise Invalid("私人目录权限必须为 0700")
        self.internal.mkdir(mode=0o700, exist_ok=True)
        self.backup_dir.mkdir(mode=0o700, exist_ok=True)
        with (self.internal / "lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.cleanup()
            yield

    def cleanup(self) -> None:
        active = self.current.resolve()
        (self.internal / "next").unlink(missing_ok=True)
        for generation in self.internal.glob("generation-*"):
            if generation != active:
                shutil.rmtree(generation)

    def load(self) -> dict[str, Any]:
        return read_json(self.current / ".state.json") if self.current.exists() else initial_state()

    def controls(self) -> dict[str, Any]:
        control = self.current / ".control.json"
        return read_json(control) if control.exists() else {
            "paused": False, "stage": None, "collection_since": None,
            "memory_count": 0, "processed": 0,
        }

    def publish(self, state: dict[str, Any], files: dict[str, str] | None = None) -> None:
        generation = Path(tempfile.mkdtemp(prefix="generation-", dir=self.internal))
        try:
            for name, content in (files or {}).items():
                path = generation / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8")
            atomic_text(generation / ".state.json", json.dumps(state, ensure_ascii=False))
            control = {key: state[key] for key in ("paused", "collection_since")}
            control["stage"] = ({key: state["stage"][key] for key in ("name", "confirmed")}
                                if state["stage"] else None)
            control.update(memory_count=len(state["memories"]), processed=len(state["processed"]))
            atomic_text(generation / ".control.json", json.dumps(control, ensure_ascii=False))
            for name in VIEWS:
                target = self.root / name
                relative = Path("current") / name
                if target.is_symlink() and target.readlink() == relative:
                    continue
                if target.exists() or target.is_symlink():
                    raise Invalid(f"私人目录已有未受管理的 {name}，请先保留原文件")
                if (generation / name).exists():
                    target.symlink_to(relative)
            pointer = self.internal / "next"
            pointer.symlink_to(Path(".state") / generation.name)
            pointer.replace(self.current)
        finally:
            self.cleanup()

    def backup(self, state: dict[str, Any], name: str = "previous") -> None:
        atomic_text(self.backup_path(name), json.dumps(state, ensure_ascii=False))

    def backup_path(self, name: str) -> Path:
        if not name or not all(c.isascii() and (c.isalnum() or c in "-_") for c in name):
            raise Invalid("备份名只接受英文字母、数字、短横线和下划线")
        return self.backup_dir / f"{name}.json"
