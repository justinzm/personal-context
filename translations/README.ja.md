# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · **日本語** · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Orca・Codex・Claude Code・Antigravity 向けのローカル Markdown メモリ。** 承認した会話だけを検証可能な Markdown ノートに整理し、元の会話への出典を保ったまま macOS とネイティブ Windows 上の新しいセッションで呼び出せます。

![承認した会話がローカルの Markdown ノートになり、新しい会話で呼び出せる仕組み](../assets/personal-context-hero.webp)

## 主な機能

- **ツール横断で過去の決定を呼び出す。** Orca・Codex・Claude Code・Antigravity で行った判断と元の会話をすぐに確認できます。
- **重複なく最新状態を維持する。** 重要な決定や訂正を記録し、Orca 経由とネイティブ側の履歴を自動重複排除して増分更新します。
- **週次振り返りと端末間移行。** 根拠とスキップ可能な質問を含む週次レビューを生成し、SHA-256 検証付き JSON バンドルで macOS ↔ Windows 間を移行できます。

## 対応エージェント

すべてのエージェントが同一の `~/.personal-context/` 保管庫、プロジェクト権限、除外・削除ルールを共有します。

| エージェント | 会話ソース | ルール・Skill 配置先 |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / rollout（`CODEX_HOME`、既定 `~/.codex`） | `<codex_home>/AGENTS.md`、`<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db`（Codex・Claude Code・Antigravity のネイティブ ID と自動統合） | 使用中のエージェント経由 |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl`（`CLAUDE_CONFIG_DIR`、既定 `~/.claude`） | `<claude_home>/CLAUDE.md`、`<claude_home>/skills/`、任意の `settings.json` `SessionStart` Hook |
| **Antigravity** | `~/.gemini/antigravity`・`~/.gemini/antigravity-cli`・Orca `agy-sessions/*` の `conversation_summaries.db` + `transcript_full.jsonl`（`GEMINI_HOME` / `ANTIGRAVITY_HOME`） | `<antigravity_home>/GEMINI.md`、`<antigravity_home>/config/skills/` |

## クイックスタート

**動作要件** · macOS またはネイティブ Windows（PowerShell、WSL 不要）、Python 3.11+、Git、対応エージェント（Codex / Claude Code / Antigravity / Orca のいずれか）。`rg`（ripgrep）は任意（未導入時は純 Python 検索に自動フォールバック）。初回の Orca チャット自動化設定には Node.js が必要な場合があります。

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

クローンしたワークスペースで以下を実行します（Windows PowerShell では `python3` の代わりに `python` を使用）：

```sh
python3 pc.py init
python3 pc.py install --target all --with-hook
python3 pc.py discover
```

`install` は `--target codex|claude|antigravity|all`（既定 `codex`）および `--codex-home`、`--claude-home`、`--antigravity-home` に対応します。`--with-hook` を付けると Claude Code の `settings.json` に `SessionStart` Hook を登録し、単体実行時でも現在の `session_id` を即時記録・リマインドに利用できます（既存の設定と Hook は保持されます）。

### 収集対象を選ぶ

`discover` が返したプロジェクト ID を使います。対象にする個人プロジェクトを分類し、業務プロジェクトは許可がある場合のみ `--allow` を付けて追加します。

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

未分類プロジェクトは収集されません（ワークスペースなしの Antigravity 会話は `antigravity:no-workspace` として未分類扱いになります）。単一セッションの許可は `python3 pc.py allow-session SESSION_ID`、除外は常に優先されます。

### 会話履歴の段階的インポート

まず承認済み 5 セッションで初回バッチを確認します。

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

`personal-context-update` に `--staged` で現在のバッチを処理させ、出典・重複・漏れを確認したうえで確定します。

```sh
python3 pc.py stage confirm '出典・重複・漏れを確認済み'
```

同様に `stage start three-days`、次に `stage start thirty-days` を実行して確定すると、日常の増分更新の起点が設定されます。

## 新しい会話で使う

インストール後に Orca・Codex・Claude Code・Antigravity で新しいセッションを開き、自然言語で尋ねるか Skill を直接呼び出します。

| Skill | 用途 |
| --- | --- |
| `personal-context` | 現在の会話で決定を呼び出す・記録する・訂正する。 |
| `personal-context-update` | 承認済みの新しいメッセージを整理する、または未処理分を補完する。 |
| `personal-context-reflect` | 週次レビューを作成し、質問に回答またはスキップする。 |

## 自動更新と週次レビューのスケジュール

IANA タイムゾーン（例：`Asia/Shanghai`）と `--provider`（`codex` / `claude` / `antigravity`）を指定して設定します：

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --provider codex --enable
python3 pc.py schedule status
```

Orca を使わない環境では、OS ネイティブの独立スケジューラ（macOS `launchd` / Windows タスクスケジューラ）を利用できます：

```sh
python3 pc.py run-task daily --provider claude --dry-run
python3 pc.py schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
python3 pc.py schedule status --backend standalone
```

毎日 21:00 に日次整理、毎週日曜 20:00 に週次レビューが実行されます。

## 保存・移行・プライバシー

ノート・インデックス・バックアップは既定で `~/.personal-context/`（Windows は `%USERPROFILE%\.personal-context`）にシンボリックリンクなしで保存されます。`--root` でリポジトリ外の任意ディレクトリを指定でき、元の会話は各ツール側に残ります。

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

端末間移行（macOS ↔ Windows）には SHA-256 検証付き UTF-8 JSON バンドルを使用します（リポジトリ外に保存）：

```sh
python3 pc.py export /path/outside-repo/personal-context-migration.json
python3 pc.py import /path/outside-repo/personal-context-migration.json
```

単一メモリの削除は `python3 pc.py delete MEMORY_ID`、停止とアンインストールは `python3 pc.py schedule disable`（または `--backend standalone`）と `python3 pc.py uninstall --target all` を実行してください。

## トラブルシューティング

過去の決定が参照されない場合は、インデックス・プロジェクト権限・インストール後に開いたセッションかを確認してください。再現可能な不具合は [GitHub Issues](https://github.com/justinzm/personal-context/issues) へ報告してください。

## ライセンス

[MIT](../LICENSE)
