# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · **日本語** · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Orca と Codex のためのローカル Markdown メモリ。** Personal Context は、許可した会話から元の発言をたどれるノートを作り、新しいセッションで必要な情報を呼び出せるようにします。

![許可した会話がローカルの Markdown ノートになり、新しい会話で呼び出される流れ](../assets/personal-context-hero.webp)

## 主な機能

- **過去の決定を確認する。** 以前の選択を探し、根拠となった会話を確認できます。
- **ノートを更新する。** 重要な決定や訂正を記録し、追加メッセージを重複なく取り込みます。
- **週ごとに振り返る。** 根拠のある振り返りを作成し、同じチャットで任意の質問に回答できます。

## クイックスタート

**動作環境** · macOS、Orca、Codex、Python 3.11 以降、Git、ripgrep（`rg`）。Orca のチャットモードで初めて自動化を設定する場合は、Node.js が必要になることもあります。

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

クローンしたフォルダーを Orca でワークスペースとして開き、以下を実行します。`install` は現在の Codex 設定に 3 つのスキルと呼び出しルールを追加します。Orca が別の設定ディレクトリを使う場合は、`install --codex-home /path/to/codex-config` を指定してください。

```sh
python3 pc.py init
python3 pc.py install
python3 pc.py discover
```

### 収集範囲を選ぶ

`discover` が返したプロジェクト識別子を使います。取り込みたい個人プロジェクトを分類してください。業務プロジェクトに `--allow` を指定するのは、許可がある場合に限ります。セッションの除外は必要に応じて行います。

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

未分類のプロジェクトは収集範囲の外に置かれます。個々のセッションを許可するには `python3 pc.py allow-session SESSION_ID` を使います。プロジェクトやセッションの除外が優先されます。

### 会話履歴を取り込む

まず許可した 5 件の会話で最初の取り込みを始めます。

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Orca で `$personal-context-update` に `--staged` を使って現在のバッチを処理するよう依頼します。ノートと出典を確認し、確認結果を記録してください。

```sh
python3 pc.py stage confirm '出典と重複と抜け漏れを確認済み'
```

次に `stage start three-days`、続いて `stage start thirty-days` で同じ手順を繰り返します。最後の確認で通常の差分更新の起点が設定されます。許可した会話が 5 件に満たない場合は、現在の許可範囲内で件数がそろうまで待ちます。

## 新しいチャットで使う

インストール後に Orca で新しいチャットを開きます。以前の決定について自然な言葉で尋ねるか、スキルを直接呼び出してください。 プロジェクトのメッセージや同梱スキルの指示には中国語が使われています。

| スキル | 用途 |
| --- | --- |
| `$personal-context` | 現在のチャットで決定を検索、記録、訂正する。 |
| `$personal-context-update` | 許可された新着メッセージを整理し、実行しそびれた更新を補う。 |
| `$personal-context-reflect` | 週次の振り返りを作成し、追加の質問に回答するかスキップする。 |

> このプロジェクトの保存方式はどう決めた？ 根拠になった会話も教えて。

## 定期更新と振り返り

取り込みの各バッチを確認したら、IANA タイムゾーンを指定します。ここでは `Asia/Shanghai` を例に使います。

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --enable
python3 pc.py schedule status
```

指定したタイムゾーンの毎日 21:00 に更新し、毎週日曜 20:00 に振り返ります。実行履歴は Orca Automations で確認できます。スキルは手動でも実行できます。

## 保存先とプライバシー

ノート、索引、バックアップの既定の保存先は `~/.personal-context/` です。サブコマンドの前に `--root` を指定すると、プロジェクト外の別の場所を選べます。元の会話は Orca と Codex に残り、モデル処理には既存の Codex 設定が使われます。

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

ノートの削除には `python3 pc.py delete MEMORY_ID` を使います。バックグラウンドの自動化を停止してスキル連携を解除するには、`python3 pc.py schedule disable`、`python3 pc.py uninstall` の順に実行してください。

## トラブルシューティング

保存済みの決定が見つからない場合は、索引、プロジェクトの許可、インストール後に開始したチャットかどうかを確認してください。スケジュールが動かない場合は、Orca の実行履歴と未承認のフックを確認します。再現可能な問題は [GitHub Issues](https://github.com/justinzm/personal-context/issues) に報告できます。

## ライセンス

[MIT](../LICENSE)
