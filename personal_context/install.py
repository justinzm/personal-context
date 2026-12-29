"""Install and remove the dispatch rule and the three Codex skill manifests."""
import shlex
from pathlib import Path
from typing import Any

from .collection import digest
from .store import REPO, Invalid, Store, atomic_text

SKILLS = ("personal-context", "personal-context-update", "personal-context-reflect")
HEADER = "<!-- PersonalContext managed skill -->"
START = "\n<!-- PersonalContext dispatch start -->\n"
END = "<!-- PersonalContext dispatch end -->\n"
CREATED = "<!-- PersonalContext created AGENTS.md -->\n"


def fingerprint(text: str) -> bool:
    body, marker, suffix = text.rpartition("\n<!-- PersonalContext content ")
    return bool(marker) and suffix == f"{digest(body)} -->\n"


def install(store: Store, codex_home: Path, remove: bool) -> dict[str, Any]:
    codex_home = codex_home.expanduser().resolve()
    instructions = codex_home / "AGENTS.md"
    directory = codex_home / "skills"
    text = instructions.read_bytes().decode("utf-8") if instructions.exists() else ""
    if text.count(START) != text.count(END) or text.count(START) > 1:
        raise Invalid("全局调用规则标记损坏，请先检查 AGENTS.md")
    created = not instructions.exists()
    if START in text:
        beginning, rest = text.split(START, 1)
        managed, ending = rest.split(END, 1)
        created = managed.startswith(CREATED)
        original = beginning + ending
    else:
        original = text

    cli = ("python3 " + shlex.quote(str(REPO / "pc.py")) +
           " --root " + shlex.quote(str(store.root)))
    block = (START + (CREATED if created else "") + "在回复前按需使用 personal-context。翻译与局部改动跳过，"
             "项目分析轻量检索，个人历史和重要决定深入核实。明确要求记住、纠正或反馈时也调用。"
             "用 Skill 的 Python 命令检查暂停与访问范围。日常整理和周报可分别用 personal-context-update 和 "
             "personal-context-reflect。\n" + END)

    destinations = [(name, directory / name / "SKILL.md") for name in SKILLS]
    entries = {path: path.read_text(encoding="utf-8") for _, path in destinations if path.exists()}
    modified = [path for path, content in entries.items() if not fingerprint(content)]
    if not remove and modified:
        raise Invalid("现有同名 Skill 包含本地内容，请先保留改动")
    if remove:
        if original != text:
            if created and not original and not instructions.is_symlink():
                instructions.unlink()
            else:
                atomic_text(instructions.resolve(), original, preserve_mode=True)
        for path, content in entries.items():
            if fingerprint(content):
                path.unlink()
                if not any(path.parent.iterdir()):
                    path.parent.rmdir()
    else:
        for name, path in destinations:
            path.parent.mkdir(parents=True, exist_ok=True)
            template = (REPO / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            front, body = template.split("\n---\n", 1)
            contents = f"{front}\n---\n\n{HEADER}\n\n" + body.replace("{{PC}}", cli)
            installed = contents + f"\n<!-- PersonalContext content {digest(contents)} -->\n"
            if not path.exists() or path.read_text(encoding="utf-8") != installed:
                atomic_text(path, installed)
        if original + block != text:
            atomic_text(instructions.resolve(), original + block, preserve_mode=True)
    return {"installed": not remove, "codex_home": str(codex_home),
            "preserved_skills": [str(path.parent.name) for path in modified]}
