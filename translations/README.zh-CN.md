# Personal Context

[English](../README.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

[![CI](https://github.com/justinzm/personal-context/actions/workflows/ci.yml/badge.svg)](https://github.com/justinzm/personal-context/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/personal-context)](https://pypi.org/project/personal-context/)
[![skills.sh](https://img.shields.io/badge/skills.sh-3%20skills-111827)](https://skills.sh/justinzm/personal-context)
[![Release](https://img.shields.io/github/v/release/justinzm/personal-context)](https://github.com/justinzm/personal-context/releases)
![Python 3.11+ | Zero Deps](https://img.shields.io/badge/python-3.11%2B%20%7C%20zero%20deps-blue)
![macOS & Windows](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-informational)
[![MIT License](https://img.shields.io/badge/license-MIT-green)](../LICENSE)

**为 Claude Code、Codex、Cursor、Antigravity 与 Orca 提供本地 Markdown 记忆。** Personal Context 把你授权的对话整理成可查阅的笔记，保留原始对话出处，并在 macOS 与原生 Windows 的新会话中跨工具按需找回。

![获准的对话整理成本地 Markdown 笔记，并在新会话中找回](../assets/personal-context-hero.webp)

![动态分屏实机演示：3 秒沙盒生成、五端原话出处召回与零路径外泄的每周认知复盘分享卡](../assets/demo-preview.gif)

## 为什么选择 Personal Context？

| 对比维度 | 原生规则与自动记忆<br>(`CLAUDE.md` / `.cursor/rules`) | 向量库 / 常驻 MCP 插件<br>(如 `claude-mem` / OpenMemory) | 本地 Markdown MCP 笔记<br>(如 `basic-memory` / Obsidian MCP) | **Personal Context (`v0.4.1`)** |
| --- | --- | --- | --- | --- |
| **跨工具互通与去重** | 绑定单一工具，切工具即失忆 | 多以单端 Hook 为主，跨端易重复采集 | 需各端分别配置并维持 MCP Server | **Claude Code / Codex / Cursor / Antigravity / Orca 五端互通，消息级幂等去重** |
| **常驻开销与上下文税** | **0 进程**，但大文件每轮全量占上下文 | 需 Docker / Node / Embedding 模型及 MCP 工具定义税 | 需 Python 虚拟环境、常驻 MCP 进程与工具 Schema 开销 | **0 常驻进程 · 0 第三方依赖（纯 Python 3.11+ 标准库），局部任务 0 Token 损耗** |
| **采集方式** | 纯人工维护或单端黑盒追加 | 自动钩子全量录制压缩 | 仅记录当前对话中 AI 主动调用的写入 | **只读（`?mode=ro`）事后增量回溯五端会话 + 会中即时记住双模式** |
| **防幻觉与出处校验** | 无说话人校验与原话出处 | LLM 黑盒摘要，易把 AI 提议误记为用户决定 | 依赖模型自觉写入，无底层证据键硬校验 | **Python 强制校验原始发言键，隔离「本人采纳 / 讨论背景 / 待证推断」并附逐字引用** |
| **抗知识腐化与自省** | 旧规则堆积腐化，需人工清理 | 向量近邻新旧混杂，难调试为何召回错误 | 静态笔记持续膨胀，缺自动过期与反例机制 | **纠错自动退居 `--historical`、`until` 到期降级 + 每周寻找「反例」复盘与脱敏分享卡** |
| **隐私沙箱与后悔权** | 无项目级采集边界 | 往往默认采集全部终端会话 | 依赖单目录读写权限 | **元数据优先授权 + 密钥预脱敏 + 单调硬删除（连历史备份快照同步擦除）** |

> **选型边界（互补而非互斥）**：项目内团队共享的编码规范请继续放在仓库的 `CLAUDE.md` / `AGENTS.md` / `.cursor/rules`；需要检索数万篇外部文档库请用向量 RAG；而想为**你个人**跨项目、跨五款 AI 编程助手建立一套**零黑盒、带原话证据链、Obsidian 可直开**的长期工程决策记忆库，请用 **Personal Context**。

## 功能

- **跨工具找回旧决定。** 核对过去在 Claude Code、Codex、Cursor、Antigravity 或 Orca 中做出的选择，并定位到原始对话。
- **自动去重、持续更新。** 记录值得长期保留的决定与纠错，自动合并 Orca 托管与原生会话，增量整理不重复。
- **周期复盘、脱敏晒卡与跨机迁移。** 每周生成带反例校验和可跳过问题的复盘，支持 `pc share-review` 导出零路径外泄的 SVG/Markdown 分享卡，并支持用带 SHA-256 校验的单文件迁移包在 macOS 与 Windows 之间迁移。

## 支持的工具

五端共用同一份 `~/.personal-context/` 私人目录、项目授权与排除/删除规则：

| 工具 | 会话元数据与正文来源 | 规则与 Skill 安装位置 |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / rollout（`CODEX_HOME`，默认 `~/.codex`） | `<codex_home>/AGENTS.md`、`<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db`（自动按原生 ID 与 Codex、Claude Code、Cursor、Antigravity 合并去重） | 随当前 Agent 加载 |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl`（`CLAUDE_CONFIG_DIR`，默认 `~/.claude`） | `<claude_home>/CLAUDE.md`、`<claude_home>/skills/`，可选 `settings.json` `SessionStart` Hook |
| **Cursor** | 只读读取 `globalStorage/state.vscdb`（`cursorDiskKV` `composerData`/`bubbleId`）、`workspaceStorage/*/state.vscdb` 与 `~/.cursor/projects/*/agent-transcripts/*.jsonl`（`CURSOR_USER_DIR` / `CURSOR_HOME`） | `<cursor_home>/rules/personal-context.mdc`、`<cursor_home>/skills/` |
| **Antigravity** | `~/.gemini/antigravity`、`~/.gemini/antigravity-cli` 及 Orca `agy-sessions/*` 的 `conversation_summaries.db` + `transcript_full.jsonl`（`GEMINI_HOME` / `ANTIGRAVITY_HOME`） | `<antigravity_home>/GEMINI.md`、`<antigravity_home>/config/skills/` |

## 快速开始：让 AI 一步步帮你安装（推荐）

本项目内置了专门给 AI 阅读的安装引导文件（中文版 [AI_SETUP.zh-CN.md](../AI_SETUP.zh-CN.md) · 英文版 [AI_SETUP.md](../AI_SETUP.md)）。如果你想在连接真实对话前**先用 3 秒预览完整的本地 Markdown 记忆库效果**（零联网、不触碰真实会话，可直接用 Obsidian 打开查看），可先运行隔离沙盒命令：

```sh
uvx personal-context demo --lang zh          # 或克隆源码后运行：python3 pc.py demo --lang zh
```

正式安装无需手动记命令，只需复制下面任意一版**超短提示语**，发给你的 **Codex、Claude Code、Antigravity（或在 Orca 中打开的对话）**，AI 就会按严格的安全边界一步步带你完成环境检查、拉取、安装、授权与上手：

### 极简版提示语（适合直接复制 / 转发分享）

```text
请帮我安装并上手 Personal Context（开源仓库：https://github.com/justinzm/personal-context ）。
请先阅读安装引导文件：https://raw.githubusercontent.com/justinzm/personal-context/main/AI_SETUP.zh-CN.md （如无法直接访问网页，请先 git clone 上述仓库并读取根目录的 AI_SETUP.zh-CN.md），严格按里面的安全规则和步骤，从【阶段 1】开始一步步带我操作；涉及项目授权和历史确认必须先问我。
```

### 带工具说明版提示语（适合发给朋友）

```text
请把下面这段发给你的 Codex / Claude Code / Antigravity（推荐）或其他 AI 助手：

帮我安装并学会使用 https://github.com/justinzm/personal-context 。请读取 https://raw.githubusercontent.com/justinzm/personal-context/main/AI_SETUP.zh-CN.md （若无法联网就先 git clone 后读仓库里的 AI_SETUP.zh-CN.md），严格遵守其中的隐私与人工确认规则，从阶段 1 开始一步步引导我完成。
```

> **AI 向导的安全边界**（详见 [AI_SETUP.zh-CN.md](../AI_SETUP.zh-CN.md)）：AI 不得替你决定 `classify` 授权范围、不得跳过人工核对直接 `stage confirm`、不得直接打开各工具原始聊天数据库；所有记忆读写均通过 `pc` / `pc.py` 完成。

## 实战案例：5 分钟掌握整个项目

1. **跨工具找回旧决定（带原始出处）**
   上周你在 **Claude Code**（或 Orca）里确定了存储方案，今天切换到 **Codex** 或 **Antigravity** 开启新会话，直接问：
   > 「我们之前给这个项目选了什么存储方案？为什么当时没用 MongoDB？请给出原始对话的出处。」
   AI 会调用 `personal-context` 查出已确认决定、当初否决的备选方案（`memory/background/`），并附上带时间戳和会话 ID 的原始依据。

2. **即时记住新约定，或更正过时记忆**
   > 「记住这个长期约定：本项目接口参数统一用 JSON Schema 校验；另外把之前那条“先手写校验函数”的旧记忆更正一下。」
   AI 会通过 `pc.py apply --session <会话ID> --immediate` 记录新决定，并将旧记忆标记为已更正（历史演进仍可通过 `--historical` 追溯）。

3. **增量整理、每周复盘与脱敏分享卡片**
   使用 `personal-context-update` 自动去重并过滤密钥/口令等凭证后整理获准对话；使用 `personal-context-reflect` 生成 `reviews/YYYY-Www.md`，汇总跨项目关联、反例与最多 3 个可跳过问题。若想晒出本周 AI 协作复盘统计而不暴露任何项目路径与原话，可运行 `pc share-review --output ~/weekly-card.svg` 导出独立 SVG 社交分享卡与 Markdown 摘要。

4. **隐私边界与随时反悔**
   敏感项目用 `classify '<项目标识>' excluded` 永久排除，单条敏感会话用 `exclude '<会话ID>'`，临时停用用 `pause` / `resume`，彻底删除单条记忆用 `delete '<记忆ID>'`（原始对话仍保存在各工具中）。

5. **换电脑无缝迁移（macOS ↔ Windows）**
   旧电脑运行 `pc.py export /项目外目录/personal-context-migration.json`，复制到新电脑后执行 `pc.py import`、`pc.py install --target all --with-hook`，再用 `discover` / `classify` 确认新机器路径即可。

## 手动快速开始

**运行环境** · macOS 或原生 Windows（PowerShell，无需 WSL）、Python 3.11+（核心功能仅依赖标准库，无需虚拟环境或额外安装包）、Git，以及至少一款支持的工具（Codex / Claude Code / Antigravity / Orca）。`rg`（ripgrep）可选，缺失时检索自动回退到纯 Python。首次配置 Orca 聊天模式定时任务时可能还需要 Node.js。

### 方式 A：通过 `uv` 或 `pipx` 一键安装（自动注册 `pc` 命令）

```sh
uv tool install personal-context
# 或：pipx install personal-context

pc init
pc install --target all --with-hook
pc discover
```

> 通过工具安装后，下文所有 `python3 pc.py ...` 命令均可直接简写为 `pc ...`。Claude Code 用户也可在终端内执行 `/plugin marketplace add justinzm/personal-context` 添加插件。

### 方式 B：通过 `skills.sh` 生态安装 Agent Skills（`npx skills`）

项目已收录于 **[skills.sh/justinzm/personal-context](https://skills.sh/justinzm/personal-context)**（含 `personal-context`、`personal-context-update`、`personal-context-reflect` 三个标准 Skill）：

```sh
uv tool install personal-context
npx skills add justinzm/personal-context
pc init
pc discover
```

### 方式 C：克隆源码直接运行（零包管理器依赖）

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

在克隆后的工作区运行以下命令（Windows PowerShell 中将 `python3` 替换为 `python`；安装完成后请**新开会话**使规则与 Skill 生效）：

```sh
python3 pc.py init
python3 pc.py install --target all --with-hook
python3 pc.py discover
```

`install` 支持 `--target codex|claude|cursor|antigravity|all`（默认 `codex`）、`--lang zh|en`（默认 `zh`，可切换中英双语 Skill、全局规则、Hook 与 Markdown 渲染标题），并可用 `--codex-home`、`--claude-home`、`--cursor-home`、`--antigravity-home` 指定配置目录。附加 `--with-hook` 会在 Claude Code 的 `settings.json` 注册 `SessionStart` Hook，为独立终端运行的 Claude Code 注入当前 `session_id` 以支持即时记录与提醒（原有全局指令、Cursor `.mdc` 规则与 Hook 均会保留）。

### 设置采集范围

使用 `discover` 返回的项目标识。将想纳入的项目归为个人项目。获得授权后才用 `--allow` 纳入工作项目。按需执行会话排除命令。

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

未分类的项目暂不采集（无工作区的 Antigravity 对话会归入 `antigravity:no-workspace` 等待确认）。授权单条会话可用 `python3 pc.py allow-session SESSION_ID`。项目和会话的排除规则始终优先。

### 导入历史会话

先用五条获准的会话开始首批导入。

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

请 `personal-context-update` 用 `--staged` 处理当前批次。检查笔记和来源，再记录核对结论。

```sh
python3 pc.py stage confirm '已核对来源、重复与遗漏'
```

接着用 `stage start three-days` 和 `stage start thirty-days` 依次重复相同步骤。最后一次确认会设定日常增量整理的起点。获准会话不足五条时，在当前授权范围内等待样本充足。

## 在新会话中使用

安装后在 Orca、Codex、Claude Code 或 Antigravity 开启新会话。用自然语言询问过去的决定，也可以直接调用下面的 Skill。

| Skill | 适用场景 |
| --- | --- |
| `personal-context` | 在当前会话中找回、记住或纠正决定。 |
| `personal-context-update` | 整理获准会话里的新消息，或补跑错过的日更。 |
| `personal-context-reflect` | 生成周报，回答或跳过后续问题。 |

> 我们之前给这个项目选了什么存储方案？请给出原始对话的出处。

## 安排定时整理和复盘

完成分批导入后，指定你的 IANA 时区（例如 `Asia/Shanghai`）以及希望使用的执行器 `--provider`（`codex`、`claude` 或 `antigravity`）：

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --provider codex --enable
python3 pc.py schedule status
```

如果不使用 Orca，也可以改用本机独立调度后端（macOS 使用 `launchd`，Windows 使用任务计划程序），先用 `run-task --dry-run` 核对无头命令：

```sh
python3 pc.py run-task daily --provider claude --dry-run
python3 pc.py schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
python3 pc.py schedule status --backend standalone
```

默认在所选时区的每天 21:00 整理，每周日 20:00 复盘。在 Windows 上执行 `schedule install` 前，请先运行 `python -m pip install tzdata` 以支持 `Asia/Shanghai` 等 IANA 时区名称。

若已在旧电脑安装过早期版本，升级到最新版只需在原项目目录执行（原有 `~/.personal-context/` 记忆与项目授权均完整保留）：

```sh
git pull --ff-only
python3 pc.py install --target all --with-hook
```

## 存储、迁移与隐私

笔记、索引和备份默认保存在 `~/.personal-context/`（Windows 为 `%USERPROFILE%\.personal-context`），采用无符号链接布局。在子命令前传入 `--root` 可以选择项目之外的其他目录。原始对话仍由各工具自行保留。

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

跨机迁移（macOS ↔ Windows）可使用带 SHA-256 校验的便携 UTF-8 JSON 迁移包（禁止导出到项目仓库目录内）：

```sh
python3 pc.py export /项目外目录/personal-context-migration.json
python3 pc.py import /项目外目录/personal-context-migration.json
```

删除单条记忆可用 `python3 pc.py delete MEMORY_ID`。需要停用后台任务并卸载规则与 Hook 时，依次运行 `python3 pc.py schedule disable`（或加 `--backend standalone`）与 `python3 pc.py uninstall --target all`。

## 常见问题

新会话没有找回已记录的决定时，检查索引、项目授权和会话是否在安装后创建。调度出错时查看 Orca 运行记录、独立调度状态（`schedule status --backend standalone`）或待审 Hook。可在 [GitHub Issues](https://github.com/justinzm/personal-context/issues) 提交可复现的问题。

## 安全、贡献与更新日志

- **隐私与安全架构**：[SECURITY.md](../SECURITY.md) — 零联网请求、只读 SQLite 访问（`?mode=ro`）、元数据优先授权、敏感凭证过滤与单调硬删除。
- **开发验证与接入新工具**：[CONTRIBUTING.md](../CONTRIBUTING.md) — 运行双平台测试套件与扩展新的 AI 编程工具适配器。
- **版本更新记录**：[CHANGELOG.md](../CHANGELOG.md)。

## 许可证

[MIT](../LICENSE)
