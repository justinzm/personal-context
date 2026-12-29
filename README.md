# Personal Context

**English** · [简体中文](translations/README.zh-CN.md) · [日本語](translations/README.ja.md) · [한국어](translations/README.ko.md) · [Deutsch](translations/README.de.md) · [Español](translations/README.es.md) · [Français](translations/README.fr.md) · [Português](translations/README.pt-BR.md) · [Русский](translations/README.ru.md)

**Local Markdown memory for Orca and Codex.** Personal Context turns chats you approve into notes you can inspect, trace back to the original conversation, and bring into a new session.

![Approved chats become local Markdown notes that can be recalled in a new conversation](assets/personal-context-hero.webp)

## What it does

- **Recall decisions.** Find earlier choices and check the conversation they came from.
- **Keep notes current.** Save durable decisions and corrections, and collect new messages without duplicating existing entries.
- **Review patterns.** Get a weekly review with evidence and optional questions you can answer in the same chat.

## Quickstart

**Requirements** · macOS, Orca, Codex, Python 3.11+, Git, and ripgrep (`rg`). Initial Orca Chat automation setup may also require Node.js.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Open the cloned folder as a workspace in Orca. Run these commands in that workspace. `install` adds three skills and a rule to the current Codex configuration. Use `install --codex-home /path/to/codex-config` if Orca uses a different configuration directory.

```sh
python3 pc.py init
python3 pc.py install
python3 pc.py discover
```

### Choose what to include

Use project identifiers returned by `discover`. Classify a personal project you want to include. Add a work project with `--allow` only when you have permission. Excluding a session is optional. Omit any example command you do not need.

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Unclassified projects stay outside the collection scope. To approve a single session, use `python3 pc.py allow-session SESSION_ID`. Project and session exclusions take precedence.

### Import conversation history

Start with five approved conversations and review the first batch.

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

In Orca, ask `$personal-context-update` to process the current batch with `--staged`. Review the notes and their sources, then record your review.

```sh
python3 pc.py stage confirm 'Reviewed sources, duplicates, and omissions'
```

Repeat the same steps with `stage start three-days`, then `stage start thirty-days`. The final confirmation sets the starting point for routine incremental updates. If you have fewer than five approved conversations, wait for a sufficient sample within your existing scope.

## Use it in a new chat

Start a new Orca chat after installation. Ask about a past decision in plain language or call a skill directly. Some project messages and the bundled skill instructions are in Chinese.

| Skill | When to use it |
| --- | --- |
| `$personal-context` | Recall, save, or correct a decision in the current chat. |
| `$personal-context-update` | Process recent approved messages or catch up after a missed update. |
| `$personal-context-reflect` | Write a weekly review and answer or skip its follow-up questions. |

> What did I decide about storage for this project? Show me the conversation the decision came from.

## Schedule updates and reviews

After confirming the import batches, pass your IANA time zone. This example uses `Asia/Shanghai`.

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --enable
python3 pc.py schedule status
```

The daily update is set for 21:00 and the weekly review for Sunday at 20:00 in the selected time zone. Check the run history in Orca Automations. You can also run either skill manually.

## Storage and privacy

Notes, the index, and backups live in `~/.personal-context/` by default. Use `--root` before the subcommand to select a directory outside the project. Original chats stay in Orca and Codex. Model processing uses your existing Codex configuration.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

To remove a saved note, use `python3 pc.py delete MEMORY_ID`. To stop the background tasks and remove the skill integration, run `python3 pc.py schedule disable` and then `python3 pc.py uninstall`.

## Troubleshooting

If a chat misses a saved decision, check the index, project permissions, and whether the chat started after installation. For scheduling problems, check the Orca run history and any pending hook review. You can report reproducible problems in [GitHub Issues](https://github.com/justinzm/personal-context/issues).

## License

[MIT](LICENSE)
