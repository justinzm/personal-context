"""Publish Markdown and its processing progress as a single generation."""
import errno
import json
import os
import shutil
import tempfile
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import IO, Any

if os.name == "nt":
    import msvcrt
else:
    import fcntl


LOCK_TIMEOUT_SECONDS = 30.0
LOCK_RETRY_SECONDS = 0.05
LOCK_CONTENTION_ERRNOS = {errno.EACCES, errno.EDEADLK, getattr(errno, "EDEADLOCK", errno.EDEADLK)}


class Invalid(ValueError):
    pass


PACKAGE_DIR = Path(__file__).resolve().parent
REPO = PACKAGE_DIR.parent
VIEWS = ("INDEX.md", "profile", "memory", "focus", "insights", "reviews")
LANGUAGES = ("zh", "en")
DEMO_MARKER_NAME = "demo-sandbox"


def normalize_lang(lang: str | None, *, default: str = "zh") -> str:
    if lang is None:
        return default
    if lang not in LANGUAGES:
        raise Invalid(f"不支持的语言：{lang}（可选 zh 或 en）")
    return lang


def state_lang(state: Mapping[str, Any]) -> str:
    raw = state.get("lang")
    return raw if isinstance(raw, str) and raw in LANGUAGES else "zh"


def code_root() -> Path:
    return REPO if (REPO / "pc.py").is_file() else PACKAGE_DIR


def cli_script() -> Path:
    candidate = REPO / "pc.py"
    return candidate if candidate.is_file() else PACKAGE_DIR / "cli.py"


def skills_root(lang: str = "zh") -> Path:
    if lang == "en":
        candidate = REPO / "skills_en"
        return candidate if candidate.is_dir() else PACKAGE_DIR / "_skills_en"
    repo_zh = REPO / "skills_zh"
    if repo_zh.is_dir():
        return repo_zh
    for pkg_dir in ("_skills_zh", "_skills"):
        bundled = PACKAGE_DIR / pkg_dir
        if bundled.is_dir():
            return bundled
    return REPO / "skills"


def runtime_workdir(fallback: Path | None = None) -> Path:
    if (REPO / "pc.py").is_file():
        return REPO
    return fallback if fallback is not None else Path.home()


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
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            if hasattr(os, "fchmod"):
                os.fchmod(stream.fileno(), previous_mode)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def _file_lock(stream: IO[bytes]) -> Iterator[None]:
    if os.name == "nt":
        stream.seek(0, os.SEEK_END)
        if stream.tell() == 0:
            stream.write(b"\0")
            stream.flush()
        stream.seek(0)
        deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
        while True:
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as exc:
                if exc.errno not in LOCK_CONTENTION_ERRNOS:
                    raise
                if time.monotonic() >= deadline:
                    raise Invalid("无法获取私人目录并发锁，请稍后重试") from None
                time.sleep(LOCK_RETRY_SECONDS)
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
        yield


def _remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink(missing_ok=True)
    elif path.is_dir():
        shutil.rmtree(path)


def _copy_entry(source: Path, destination: Path) -> None:
    if source.is_dir():
        staging = Path(tempfile.mkdtemp(prefix=".view-", dir=destination.parent))
        backup = destination.parent / f".old-{destination.name}-{os.getpid()}"
        moved_old = False
        try:
            shutil.copytree(source, staging, dirs_exist_ok=True)
            if destination.is_symlink() or destination.is_file():
                destination.unlink(missing_ok=True)
            elif destination.is_dir():
                _remove_path(backup)
                destination.rename(backup)
                moved_old = True
            staging.replace(destination)
            if moved_old:
                _remove_path(backup)
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            if moved_old and not destination.exists() and backup.exists():
                backup.rename(destination)
            raise
    else:
        content = source.read_text(encoding="utf-8")
        if destination.is_symlink() or destination.is_dir():
            _remove_path(destination)
        atomic_text(destination, content)


class Store:
    def __init__(self, root: Path):
        self.root = root.expanduser().resolve()
        protected = code_root()
        if self.root.is_relative_to(protected) or protected.is_relative_to(self.root):
            raise Invalid("私人目录必须位于项目目录之外，且不能包含项目目录")
        self.internal = self.root / ".state"
        self._pointer = self.internal / "current"
        self._views_manifest = self.internal / "views.json"
        self._legacy_current = self.root / "current"
        self.backup_dir = self.root / "backups"

    @property
    def current(self) -> Path:
        if self._pointer.is_file():
            name = self._pointer.read_text(encoding="utf-8").strip()
            if name.startswith("generation-") and "/" not in name and "\\" not in name:
                return self.internal / name
        return self._legacy_current

    def _is_legacy_view(self, target: Path, name: str) -> bool:
        return target.is_symlink() and target.readlink() == Path("current") / name

    def _managed_views(self) -> set[str]:
        if self._views_manifest.is_file():
            data = read_json(self._views_manifest)
            if isinstance(data, list):
                return {item for item in data if isinstance(item, str)}
        return set()

    @contextmanager
    def locked(self) -> Iterator[None]:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name == "posix" and self.root.stat().st_mode & 0o077:
            raise Invalid("私人目录权限必须为 0700")
        self.internal.mkdir(mode=0o700, exist_ok=True)
        self.backup_dir.mkdir(mode=0o700, exist_ok=True)
        with (self.internal / "lock").open("a+b") as lock, _file_lock(lock):
            self.cleanup()
            yield

    def cleanup(self) -> None:
        current = self.current
        active = current.resolve() if current.exists() else None
        (self.internal / "next").unlink(missing_ok=True)
        for staging in self.root.glob(".view-*"):
            _remove_path(staging)
        for backup in self.root.glob(".old-*"):
            _remove_path(backup)
        for generation in self.internal.glob("generation-*"):
            if generation.resolve() != active:
                shutil.rmtree(generation)

    def load(self) -> dict[str, Any]:
        return read_json(self.current / ".state.json") if self.current.exists() else initial_state()

    def controls(self) -> dict[str, Any]:
        control = self.current / ".control.json"
        if control.exists():
            loaded = read_json(control)
            loaded.setdefault("lang", "zh")
            return loaded
        return {
            "paused": False, "stage": None, "collection_since": None,
            "memory_count": 0, "processed": 0, "lang": "zh",
        }

    def publish(self, state: dict[str, Any], files: dict[str, str] | None = None) -> None:
        managed = self._managed_views()
        for name in VIEWS:
            target = self.root / name
            if (target.exists() or target.is_symlink()) and name not in managed and not self._is_legacy_view(target, name):
                raise Invalid(f"私人目录已有未受管理的 {name}，请先保留原文件")

        generation = Path(tempfile.mkdtemp(prefix="generation-", dir=self.internal))
        try:
            for name, content in (files or {}).items():
                path = generation / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding="utf-8", newline="\n")
            atomic_text(generation / ".state.json", json.dumps(state, ensure_ascii=False))
            control = {key: state[key] for key in ("paused", "collection_since")}
            control["lang"] = state_lang(state)
            control["stage"] = ({key: state["stage"][key] for key in ("name", "confirmed")}
                                if state["stage"] else None)
            control.update(memory_count=len(state["memories"]), processed=len(state["processed"]))
            atomic_text(generation / ".control.json", json.dumps(control, ensure_ascii=False))

            # Register planned views before copying so a partial sync failure never
            # locks the vault out as containing "unmanaged" files on the next publish.
            planned = sorted(managed | {name for name in VIEWS if (generation / name).exists()})
            atomic_text(self._views_manifest, json.dumps(planned, ensure_ascii=False))
            # Atomically flip the active generation pointer before refreshing root view mirrors.
            atomic_text(self._pointer, generation.name)
            synced: list[str] = []
            for name in VIEWS:
                source = generation / name
                target = self.root / name
                if source.exists():
                    _copy_entry(source, target)
                    synced.append(name)
                elif name in managed or self._is_legacy_view(target, name):
                    _remove_path(target)
            atomic_text(self._views_manifest, json.dumps(synced, ensure_ascii=False))
            if self._legacy_current.is_symlink():
                self._legacy_current.unlink(missing_ok=True)
        finally:
            self.cleanup()

    def backup(self, state: dict[str, Any], name: str = "previous") -> None:
        atomic_text(self.backup_path(name), json.dumps(state, ensure_ascii=False))

    def backup_path(self, name: str) -> Path:
        if not name or not all(c.isascii() and (c.isalnum() or c in "-_") for c in name):
            raise Invalid("备份名只接受英文字母、数字、短横线和下划线")
        return self.backup_dir / f"{name}.json"
