# Personal Context

[English](../README.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**为 Orca、Codex、Claude Code 与 Antigravity 提供本地 Markdown 记忆。** Personal Context 把你授权的对话整理成可查阅的笔记，保留原始对话出处，并在 macOS 与原生 Windows 的新会话中跨工具按需找回。

![获准的对话整理成本地 Markdown 笔记，并在新会话中找回](../assets/personal-context-hero.webp)

## 功能

- **跨工具找回旧决定。** 核对过去在 Orca、Codex、Claude Code 或 Antigravity 中做出的选择，并定位到原始对话。
- **自动去重、持续更新。** 记录值得长期保留的决定与纠错，自动合并 Orca 托管与原生会话，增量整理不重复。
- **周期复盘与跨机迁移。** 每周生成带原始依据和可跳过问题的复盘，并支持用带 SHA-256 校验的单文件迁移包在 macOS 与 Windows 之间迁移。

## 支持的工具

四端共用同一份 `~/.personal-context/` 私人目录、项目授权与排除/删除规则：

| 工具 | 会话元数据与正文来源 | 规则与 Skill 安装位置 |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / rollout（`CODEX_HOME`，默认 `~/.codex`） | `<codex_home>/AGENTS.md`、`<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db`（自动按原生 ID 与 Codex、Claude Code、Antigravity 合并去重） | 随当前 Agent 加载 |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl`（`CLAUDE_CONFIG_DIR`，默认 `~/.claude`） | `<claude_home>/CLAUDE.md`、`<claude_home>/skills/`，可选 `settings.json` `SessionStart` Hook |
| **Antigravity** | `~/.gemini/antigravity`、`~/.gemini/antigravity-cli` 及 Orca `agy-sessions/*` 的 `conversation_summaries.db` + `transcript_full.jsonl`（`GEMINI_HOME` / `ANTIGRAVITY_HOME`） | `<antigravity_home>/GEMINI.md`、`<antigravity_home>/config/skills/` |

## 快速开始

**运行环境** · macOS 或原生 Windows（PowerShell，无需 WSL）、Python 3.11+、Git，以及至少一款支持的工具（Codex / Claude Code / Antigravity / Orca）。`rg`（ripgrep）可选，缺失时检索自动回退到纯 Python。首次配置 Orca 聊天模式定时任务时可能还需要 Node.js。

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

在克隆后的工作区运行以下命令（Windows PowerShell 中将 `python3` 替换为 `python`）：

```sh
python3 pc.py init
python3 pc.py install --target all --with-hook
python3 pc.py discover
```

`install` 支持 `--target codex|claude|antigravity|all`（默认 `codex`），并可用 `--codex-home`、`--claude-home`、`--antigravity-home` 指定配置目录。附加 `--with-hook` 会在 Claude Code 的 `settings.json` 注册 `SessionStart` Hook，为独立终端运行的 Claude Code 注入当前 `session_id` 以支持即时记录与提醒（原有全局指令与 Hook 均会保留）。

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

默认在所选时区的每天 21:00 整理，每周日 20:00 复盘。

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

## 许可证

[MIT](../LICENSE)
