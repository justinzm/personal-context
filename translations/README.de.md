# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **Deutsch** · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Lokales Markdown-Gedächtnis für Orca, Codex, Claude Code und Antigravity.** Personal Context verwandelt freigegebene Chats in prüfbare Markdown-Notizen mit Rückverfolgung zur Originalkonversation — auf macOS und nativem Windows.

![Freigegebene Chats werden zu lokalen Markdown-Notizen, die in neuen Gesprächen abrufbar sind](../assets/personal-context-hero.webp)

## Funktionen

- **Entscheidungen toolübergreifend abrufen.** Frühere Entscheidungen aus Orca, Codex, Claude Code oder Antigravity inklusive Originalquelle wiederfinden.
- **Aktuell und ohne Duplikate.** Dauerhafte Entscheidungen und Korrekturen speichern, Orca- und native Verläufe automatisch deduplizieren und inkrementell aktualisieren.
- **Wöchentlicher Rückblick & Gerätewechsel.** Wöchentliche Reviews mit Belegen und optionalen Fragen erhalten sowie den Speicher per SHA-256-geprüftem JSON-Paket zwischen macOS und Windows übertragen.

## Unterstützte Agents

Alle Agents teilen denselben Tresor (`~/.personal-context/`), dieselben Projektberechtigungen sowie Ausschluss- und Löschregeln:

| Agent | Gesprächsquellen | Regeln & Skills |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / Rollouts (`CODEX_HOME`, Standard `~/.codex`) | `<codex_home>/AGENTS.md`, `<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db` (automatisch mit nativen Codex-, Claude-Code- und Antigravity-IDs zusammengeführt) | Über den aktiven Agent geladen |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl` (`CLAUDE_CONFIG_DIR`, Standard `~/.claude`) | `<claude_home>/CLAUDE.md`, `<claude_home>/skills/`, optionaler `SessionStart`-Hook in `settings.json` |
| **Antigravity** | `conversation_summaries.db` + `transcript_full.jsonl` unter `~/.gemini/antigravity`, `~/.gemini/antigravity-cli` und Orca `agy-sessions/*` (`GEMINI_HOME` / `ANTIGRAVITY_HOME`) | `<antigravity_home>/GEMINI.md`, `<antigravity_home>/config/skills/` |

## Schnellstart

**Voraussetzungen** · macOS oder natives Windows (PowerShell, ohne WSL), Python 3.11+, Git und mindestens ein unterstützter Agent (Codex, Claude Code, Antigravity oder Orca). `rg` (ripgrep) ist optional (automatischer Python-Fallback). Für die erstmalige Einrichtung von Orca-Chat-Automationen kann Node.js erforderlich sein.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Im geklonten Verzeichnis ausführen (unter Windows PowerShell `python` statt `python3` verwenden):

```sh
python3 pc.py init
python3 pc.py install --target all --with-hook
python3 pc.py discover
```

`install` unterstützt `--target codex|claude|antigravity|all` (Standard: `codex`) sowie `--codex-home`, `--claude-home` und `--antigravity-home`. Mit `--with-hook` wird ein `SessionStart`-Hook in Claude Codes `settings.json` eingetragen, damit eigenständige Sitzungen ihre `session_id` für sofortige Aufzeichnung erhalten (bestehende Regeln und Hooks bleiben erhalten).

### Umfang festlegen

Verwende die von `discover` gelieferten Projektkennungen. Ordne persönliche Projekte zu und gib Arbeitsprojekte nur mit ausdrücklicher Erlaubnis über `--allow` frei.

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Nicht klassifizierte Projekte bleiben ausgeschlossen (Antigravity-Chats ohne Workspace landen bis zur Freigabe unter `antigravity:no-workspace`). Einzelne Sitzungen lassen sich mit `python3 pc.py allow-session SESSION_ID` freigeben; Ausschlüsse haben stets Vorrang.

### Verlauf schrittweise importieren

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Lasse `personal-context-update` den Batch mit `--staged` verarbeiten, prüfe Quellen sowie Duplikate und bestätige:

```sh
python3 pc.py stage confirm 'Quellen, Duplikate und Lücken geprüft'
```

Wiederhole den Ablauf für `stage start three-days` und `stage start thirty-days`.

## In neuen Chats nutzen

Starte nach der Installation eine neue Sitzung in Orca, Codex, Claude Code oder Antigravity und frage natürlich oder rufe einen Skill direkt auf:

| Skill | Verwendung |
| --- | --- |
| `personal-context` | Entscheidungen abrufen, sofort merken oder korrigieren. |
| `personal-context-update` | Neue freigegebene Nachrichten verarbeiten oder verpasste Läufe nachholen. |
| `personal-context-reflect` | Wochenrückblick erstellen und Rückfragen beantworten oder überspringen. |

## Updates und Reviews planen

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --provider codex --enable
python3 pc.py schedule status
```

Ohne Orca steht der eigenständige OS-Scheduler zur Verfügung (`launchd` unter macOS, Aufgabenplanung unter Windows):

```sh
python3 pc.py run-task daily --provider claude --dry-run
python3 pc.py schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
python3 pc.py schedule status --backend standalone
```

Standardzeiten: täglich 21:00 Uhr, Wochenrückblick sonntags 20:00 Uhr.

## Speicher, Migration und Datenschutz

Notizen, Index und Backups liegen standardmäßig symlink-frei unter `~/.personal-context/` (`%USERPROFILE%\.personal-context` unter Windows). Mit `--root` lässt sich ein anderes Verzeichnis außerhalb des Projekts wählen.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

Geräteübergreifende Migration (macOS ↔ Windows) via UTF-8-JSON-Bundle mit SHA-256-Prüfsumme (außerhalb des Repositorys):

```sh
python3 pc.py export /path/outside-repo/personal-context-migration.json
python3 pc.py import /path/outside-repo/personal-context-migration.json
```

Einzelne Einträge entfernst du mit `python3 pc.py delete MEMORY_ID`. Zum vollständigen Deaktivieren führe `python3 pc.py schedule disable` (ggf. mit `--backend standalone`) und `python3 pc.py uninstall --target all` aus.

## Fehlerbehebung

Wenn eine Entscheidung nicht gefunden wird, prüfe Index, Projektberechtigungen und ob die Sitzung nach der Installation gestartet wurde. Reproduzierbare Fehler bitte in [GitHub Issues](https://github.com/justinzm/personal-context/issues) melden.

## Lizenz

[MIT](../LICENSE)
