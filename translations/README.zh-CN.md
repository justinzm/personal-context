# Personal Context

[English](../README.md) · **简体中文** · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**为 Orca 和 Codex 提供本地 Markdown 记忆。** Personal Context 把你授权的对话整理成可查阅的笔记，保留原始对话来源，并在新会话中按需找回。

![获准的对话整理成本地 Markdown 笔记，并在新会话中找回](../assets/personal-context-hero.webp)

## 功能

- **找回旧决定。** 核对过去的选择，并定位到原始对话。
- **更新记忆。** 记录值得长期保留的决定和更正，增量整理新消息，避免重复条目。
- **定期复盘。** 每周根据实际记录生成带依据的复盘，并提供可以在同一会话回答或跳过的问题。

## 快速开始

**运行环境** · macOS、Orca、Codex、Python 3.11+、Git 和 ripgrep（`rg`）。首次配置 Orca 聊天模式定时任务时可能还需要 Node.js。

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

在 Orca 中把克隆后的目录打开为工作区，再执行以下命令。`install` 会在当前 Codex 配置中安装三个 Skill 和一条调用规则。如果 Orca 使用其他配置目录，可加 `--codex-home /path/to/codex-config`。

```sh
python3 pc.py init
python3 pc.py install
python3 pc.py discover
```

### 设置采集范围

使用 `discover` 返回的项目标识。将想纳入的项目归为个人项目。获得授权后才用 `--allow` 纳入工作项目。按需执行会话排除命令。

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

未分类的项目暂不采集。授权单条会话可用 `python3 pc.py allow-session SESSION_ID`。项目和会话的排除规则优先。

### 导入历史会话

先用五条获准的会话开始首批导入。

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

在 Orca 中请 `$personal-context-update` 用 `--staged` 处理当前批次。检查笔记和来源，再记录核对结论。

```sh
python3 pc.py stage confirm '已核对来源、重复与遗漏'
```

接着用 `stage start three-days` 和 `stage start thirty-days` 依次重复相同步骤。最后一次确认会设定日常增量整理的起点。获准会话不足五条时，在当前授权范围内等待样本充足。

## 在新会话中使用

安装后开启一个新的 Orca 会话。用自然语言询问过去的决定，也可以直接调用下面的 Skill。

| Skill | 适用场景 |
| --- | --- |
| `$personal-context` | 在当前会话中找回、记住或纠正决定。 |
| `$personal-context-update` | 整理获准会话里的新消息，或补跑错过的日更。 |
| `$personal-context-reflect` | 生成周报，回答或跳过后续问题。 |

> 我们之前给这个项目选了什么存储方案？请给出原始对话的出处。

## 安排定时整理和复盘

完成分批导入后，指定你的 IANA 时区。以下命令以 `Asia/Shanghai` 为例。

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --enable
python3 pc.py schedule status
```

默认在所选时区的每天 21:00 整理，每周日 20:00 复盘。可在 Orca Automations 中查看运行记录，也可手动调用对应 Skill。

## 存储与隐私

笔记、索引和备份默认保存在 `~/.personal-context/`。在子命令前传入 `--root` 可以选择项目之外的其他目录。原始对话由 Orca 和 Codex 保留，模型处理使用你现有的 Codex 配置。

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

删除单条记忆可用 `python3 pc.py delete MEMORY_ID`。需要停用后台任务并卸载 Skill 时，依次运行 `python3 pc.py schedule disable` 和 `python3 pc.py uninstall`。

## 常见问题

新会话没有找回已记录的决定时，检查索引、项目授权和会话是否在安装后创建。调度出错时查看 Orca 运行记录和待审 Hook。可在 [GitHub Issues](https://github.com/justinzm/personal-context/issues) 提交可复现的问题。

## 许可证

[MIT](../LICENSE)
