# Personal Context · AI 引导安装与上手指南

> [English](AI_SETUP.md) · **简体中文**
> 本文件供 AI 助手（Codex、Claude Code、Cursor、Antigravity、Orca 或其他 AI）阅读并逐步引导用户完成安装与上手。
> 开源仓库：`https://github.com/justinzm/personal-context`

---

## 给 AI 助手的硬性规则（必须全程遵守）

0. **跟随用户语言**：始终使用用户向你提问的语言交流。中文用户安装/初始化时默认使用中文（`--lang zh`），英文用户传入 `--lang en`。
1. **严禁越权决定隐私范围**：在执行任何 `classify`、`exclude`、`allow-session` 之前，必须先运行 `discover`，把结果清晰展示给用户，**等用户逐项明确确认后**再执行。
2. **严禁跳过人工核对**：分批导入历史会话时，必须先把提炼出的记忆摘要与原始依据展示给用户，**等用户确认无误后**才能执行 `stage confirm`。
3. **禁止直接读取原始聊天库**：所有历史会话读取、检索与写入均必须通过 `pc` / `pc.py` 完成，不得直接打开 `~/.codex`、`~/.claude`、`~/.cursor`、`~/.gemini` 或 Cursor/Orca 的原始数据库与日志。
4. **一步一步推进**：每个阶段完成后简短汇报结果并明确告知下一步需要用户确认什么；不要一口气跳过确认环节。
5. **无终端权限时的降级**：如果你当前无法执行本机命令（如网页版对话），请按用户的操作系统给出可直接复制执行的命令，等用户贴回输出后再继续下一步。

---

## 阶段 0（可选）：3 秒零授权沙盒体验

如果用户想在连接或授权本机真实聊天记录前**先看实际生成效果**，可运行隔离沙盒命令（零联网、零模型调用，绝不触碰 `~/.personal-context/` 或真实聊天数据库）：

```sh
uvx personal-context demo --lang zh    # 或已安装后运行：pc demo --lang zh / python3 pc.py demo --lang zh
```

向用户展示生成的 `INDEX.md` 摘要，提示可直接用 **Obsidian** 或 VS Code 打开返回的 `root` 目录浏览双向链接笔记，也可运行 `try_commands` 中的检索命令体验出处回溯。

---

## 阶段 1：环境检查与安装

1. 检查用户环境并向用户汇报结果：
   - 操作系统：支持 **macOS** 和 **原生 Windows（PowerShell，无需 WSL 或管理员权限）**。
   - **Python 3.11+**：
     - macOS：`python3 --version`
     - Windows：`python --version`（或 `py -3 --version`；注意避开 Microsoft Store 的 `python3` 占位符，后续统一用 `python`）。
   - **Git**：`git --version`。
   - **已安装的受支持工具**：检查本机是否安装了 Codex、Claude Code、Cursor、Antigravity、Orca 中的至少一个（可检查命令是否存在及 `~/.codex`、`~/.claude`、`~/.cursor`、`~/.gemini` 等目录）。
2. 提供两种安装方式（核心功能仅依赖 Python 3.11+ 标准库，无第三方运行时包依赖）：
   - **方式 A — 通过 `uv` 或 `pipx` 一行安装（若本机已装 `uv` / `pipx` 推荐，无需固定源码目录）**：
     ```sh
     uv tool install personal-context
     # 或从 Git 安装：uv tool install git+https://github.com/justinzm/personal-context.git
     # （也支持通过 npx skills add justinzm/personal-context 安装 Agent Skills）
     ```
     *（采用方式 A 时，下文命令直接使用 `pc ...`；采用方式 B 时，macOS 用 `python3 pc.py ...`，Windows 用 `python pc.py ...`。）*
   - **方式 B — 克隆仓库到固定目录**（若日后移动仓库目录，重新运行一次 `install` 即可更新路径）：
     ```sh
     git clone https://github.com/justinzm/personal-context.git
     cd personal-context
     ```

---

## 阶段 2：初始化记忆库并安装规则与 Skill

1. 询问用户是**全新使用**还是**从旧电脑迁移**：
   - **全新使用**：初始化默认私人目录（macOS 为 `~/.personal-context`，Windows 为 `%USERPROFILE%\.personal-context`；如需自定义位置，可在所有子命令前加 `--root <项目目录外的绝对路径>`）：
     ```sh
     pc init --lang zh
     ```
   - **从旧电脑迁移**：让用户把旧电脑 `export` 出来的 JSON 迁移包放到**项目仓库之外**的目录，运行：
     ```sh
     pc import "<迁移包路径>"
     ```
     导入完成后提醒用户及时删除临时迁移包（内含明文记忆）。

2. 根据用户实际使用的工具安装全局调用规则与三个 Skill（已有全局指令、Cursor `.mdc` 规则和 Hook 均会自动保留，不会覆盖）：
   - 仅安装对应工具：`--target codex`、`--target claude`、`--target cursor`、`--target antigravity`
   - 或一次全部安装：`--target all`
   - 如果包含 **Claude Code**，建议附加 `--with-hook`（在 `settings.json` 注册 `SessionStart` Hook，使独立终端的 Claude Code 支持即时记录与提醒）：
     ```sh
     pc install --target all --with-hook --lang zh
     ```
   - 如使用了自定义配置目录，可按需附加 `--codex-home`、`--claude-home`、`--cursor-home`、`--antigravity-home`。

3. **重要提示**：明确告知用户——`install` 完成后，需要**新开一个会话**，全局规则和三个 Skill 才会加载生效。

---

## 阶段 3：发现本机项目并由用户授权范围

1. 运行项目发现（仅读取会话元数据，不会采集任何未授权内容）：
   ```sh
   pc discover
   ```
2. 将返回的每个**项目标识**与**会话数量**整理成简洁表格展示给用户，并向用户解释四种分类：
   - `personal`：个人项目，**允许采集**
   - `work --allow`：工作项目，**显式授权后才允许采集**
   - `excluded`：明确排除，**永不采集**（排除规则始终优先）
   - 暂不分类：保持待定，**暂不采集**（无工作区的 Antigravity 对话会归入 `antigravity:no-workspace` 等待确认）
3. **等待用户明确答复**后，逐条执行对应的分类命令：
   ```sh
   pc classify "<项目标识>" personal
   pc classify "<工作项目标识>" work --allow
   pc classify "<需排除的项目标识>" excluded
   ```
   - 如用户想单独排除某条敏感会话：`pc exclude "<SESSION_ID>"`
   - 如用户只想临时授权某一条会话：`pc allow-session "<SESSION_ID>"`

---

## 阶段 4：导入历史会话（按样本量分流）

> 若用户是从旧电脑迁移且 `pc status` 显示 `collection_since` 已有值且未暂停，可跳过本阶段。

1. 先尝试启动首批 5 条样本导入：
   ```sh
   pc stage start sample
   ```
2. **情况 A：提示获准会话少于 5 条**
   - 告诉用户这很正常（刚装完工具或刚授权的项目还没有足够历史对话）。
   - 说明**现在已经可以开始正常使用**（新开会话后即可通过 `personal-context` 查记忆或即时记住重要决定），等以后攒够 5 条获准会话再回来继续历史导入即可。直接跳到阶段 6。
3. **情况 B：成功进入 `sample` 批次**
   - 依次完成三批：`sample`（5 条）→ `three-days`（3 天）→ `thirty-days`（30 天）。
   - 每一批的标准流程：
     1. 预览待处理内容：`pc preview --staged`
     2. 严格按照 `skills/personal-context-update/SKILL.md` 的格式与归属规范提炼记忆，并通过标准输入提交给 `pc apply --staged`（如内容较多，使用 `--limit 1` 逐会话循环处理直到本批待处理为空）。
     3. 向用户展示本批整理的要点、新增记忆和原始出处摘要，**请用户核对意图、归属、遗漏与重复**。
     4. 用户明确确认无误后，再执行：
        ```sh
        pc stage confirm "<用户的核对结论>"
        ```
   - 完成 `thirty-days` 确认后，系统会固定日常增量整理的起点。

---

## 阶段 5：（可选）开启每日整理与每周复盘定时任务

询问用户是否希望开启自动后台调度（默认每天 21:00 整理、每周日 20:00 复盘）。如果用户不需要，可跳过，日后随时手动调用 Skill 整理即可。

如果用户需要开启：
1. 确认两个前置条件：
   - 已完成阶段 4 的 30 天导入且未暂停（`pc status` 中 `paused` 为 `false` 且 `collection_since` 非空）。
   - **Windows 用户**请确认当前 Python 环境已安装 `tzdata` 以支持 IANA 时区（`python -m pip install tzdata` 或通过 `personal-context[windows-tz]` 安装）。
2. 确认用户的 **IANA 时区**（例如 `Asia/Shanghai`）和期望执行任务的 **Provider**（`codex`、`claude` 或 `antigravity`）。
3. 根据用户是否使用 Orca 选择调度后端：
   - **使用 Orca（默认后端）**（首次切换 Orca 聊天模式可能还需要 Node.js）：
     ```sh
     pc schedule install --timezone Asia/Shanghai --provider codex --enable
     pc schedule status
     ```
   - **不使用 Orca（本机独立调度：`--backend standalone`，macOS 用 `launchd`，Windows 用任务计划程序）**：
     先用 `--dry-run` 核对无头执行命令，再安装并启用：
     ```sh
     pc run-task daily --provider claude --dry-run
     pc schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
     pc schedule status --backend standalone
     ```

---

## 阶段 6：验证与日常使用速查

1. 运行以下两条命令确认安装无误：
   ```sh
   pc status
   pc read index
   ```
2. 提醒用户**新开一个会话**，并把下面这份日常速查发给用户：

### 日常怎么用（4 个高频场景）
- **自然语言查旧决定**（在新会话里直接问）：
  > “我们之前给这个项目选了什么方案？请给出原始对话的出处。”
- **即时记住 / 纠正 / 反馈**（在对话里直接说）：
  > “记住这个决定：以后接口统一用 JSON Schema 校验。” / “把之前那条关于部署方式的记忆更正一下……” / “这类提醒别再发了。”
- **三个 Skill 的分工**：
  - `personal-context`：当前会话随时查旧决定、即时记住新变化、纠错与反馈。
  - `personal-context-update`：整理获准会话里的新对话，或手动补跑错过的整理。
  - `personal-context-reflect`：生成带原始依据、反例与可跳过问题的个人周报。
- **随时掌控隐私与数据**：
  - 查看状态 / 索引：`pc status`、`pc read index`
  - 临时暂停 / 恢复：`pc pause`、`pc resume`
  - 创建快照 / 删除单条记忆：`pc backup <名称>`、`pc delete <记忆ID>`
  - 跨机迁移：`pc export <项目外路径.json>`、`pc import <项目外路径.json>`
  - 停用调度并彻底卸载：`pc schedule disable`（独立调度加 `--backend standalone`）+ `pc uninstall --target all`
