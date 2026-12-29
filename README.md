# Personal Context

在 Orca 和 Codex 中按需找回旧决定，积累可追溯的 Markdown 记忆，并复盘跨项目关联。Python 负责访问范围、过滤和写入。已在使用的 Codex 负责理解对话和生成周报。

需要 macOS 上运行的 Orca、Codex、Python 3.11+ 和 `rg`。默认私人目录为 `~/.personal-context/`，可用 `--root` 指向项目外的独立目录。项目发现只读会话元数据。没有明确授权时保持未分类。

## 接入与初始化

在 Orca 打开本项目工作区，然后在终端运行：

```sh
python3 pc.py init
python3 pc.py discover
python3 pc.py classify '/已确认的个人项目绝对路径' personal
python3 pc.py classify '/明确授权的工作项目绝对路径' work --allow
python3 pc.py exclude ORCA_或_CODEX_会话_ID
python3 pc.py install
```

请使用 `discover` 返回的项目标识。未分类项目留待确认，排除项目用 `classify 标识 excluded`。工作项目撤销授权用 `classify 标识 work`。仅授权一条会话时用 `allow-session 会话ID`，撤销用 `revoke-session 会话ID`。项目或会话的明确排除优先，恢复会话采集权限用 `include 会话ID`。安装写入当前 Codex 配置目录，或用 `install --codex-home 路径` 指定 Orca 实际使用的目录。已有全局指令保留。打开新会话使新规则生效。

依次启动 `sample`、`three-days`、`thirty-days` 三批，每批在 Orca 用 `$personal-context-update` 整理 `preview --staged` 的输出并以相同选项写入。遇到错误先修正，再确认这批。样本不足时记录缺口，保持现有授权范围。

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
# 在 Orca 让 personal-context-update 使用 --staged 整理这一批。
python3 pc.py stage confirm '核对意图、归属、未采纳建议、遗漏、重复和画像后的结论'
```

30 天批次确认后，普通整理从固定起点增量补齐获准的消息。要回溯更早历史，手动明确指定 `--since YYYY-MM-DD` 或会话 ID，并沿用当前授权。查看原始引用时按会话与发言 ID 定位。私人目录下的 `INDEX.md` 指向当前已提交的数据，决策分别留在 `memory/events/` 与 `memory/daily/`，主题摘要与个人画像可沿链接核对。

## 日常运行

| 入口 | 用途 |
| --- | --- |
| `$personal-context` | 查旧决定或做重要判断，立即记住新变化，处理「有价值」「别再提醒」「已解决」与纠错 |
| `$personal-context-update` | 整理获准的新对话、补跑和发现跨项目关联 |
| `$personal-context-reflect` | 生成可追溯的周报，在同一个会话回复或跳过问题 |

配置前用 `readlink /etc/localtime` 核对 IANA 时区。下面以 Asia/Shanghai 为例。首次执行在当前工作区配置聊天模式，两项任务保持停用。Orca 1.4 的 CLI 缺少聊天模式选项，首次设置需要 Node.js 运行 Orca 随附的客户端。完成分批导入后，用相同命令加 `--enable` 启用。重复执行复用同名任务。

```sh
python3 pc.py schedule install --timezone Asia/Shanghai
python3 pc.py schedule status
orca automations runs --id 任务ID --json
```

每日在 21:00 整理。每周日在 20:00 复盘。启用后即可进入试运行，期间查看 Orca 的实际运行记录、异常和漏跑后的补采，并在周报会话中直接回复或跳过问题。手动补跑可用 Skill。若任务停在 Codex 的「Hooks need review」，先检查 Orca 任务终端中的待审 Hook。停在该界面的运行尚未执行整理或复盘。

## 数据控制与卸载

```sh
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py delete 记忆ID
python3 pc.py restore before-review
python3 pc.py resume
python3 pc.py schedule disable
python3 pc.py uninstall
```

暂停状态跨重启保留。删除会一并清理失效的摘要、索引、发现和报告，并更新受管理备份。恢复继续遵守现有暂停、授权、排除和删除记录。已有原始会话由 Orca 和 Codex 保留。需要完全停用时，保持暂停、停用两项任务并卸载调用规则。若使用了自定义 Codex 配置目录，卸载时传相同的 `--codex-home`。
