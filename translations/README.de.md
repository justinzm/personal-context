# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · **Deutsch** · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Lokales Markdown-Gedächtnis für Orca und Codex.** Personal Context macht aus freigegebenen Gesprächen nachvollziehbare Notizen, die du in einer neuen Sitzung wieder abrufen kannst.

![Freigegebene Chats werden zu lokalen Markdown-Notizen, die in einem neuen Gespräch wieder auftauchen](../assets/personal-context-hero.webp)

## Funktionen

- **Entscheidungen wiederfinden.** Rufe frühere Entscheidungen ab und prüfe das ursprüngliche Gespräch.
- **Notizen aktuell halten.** Halte wichtige Entscheidungen und Korrekturen fest und übernimm neue Nachrichten ohne doppelte Einträge.
- **Die Woche auswerten.** Erhalte einen Rückblick mit Quellen und optionalen Fragen, die du im selben Chat beantworten kannst.

## Schnellstart

**Voraussetzungen** · macOS, Orca, Codex, Python ab 3.11, Git und ripgrep (`rg`). Bei der ersten Einrichtung von Orca-Automatisierungen im Chat-Modus kann zusätzlich Node.js erforderlich sein.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Öffne den geklonten Ordner als Arbeitsbereich in Orca und führe dort die folgenden Befehle aus. `install` fügt drei Skills und eine Aufrufregel zur aktuellen Codex-Konfiguration hinzu. Nutzt Orca ein anderes Konfigurationsverzeichnis, gib `install --codex-home /path/to/codex-config` an.

```sh
python3 pc.py init
python3 pc.py install
python3 pc.py discover
```

### Erfassungsbereich festlegen

Verwende die von `discover` ausgegebenen Projektkennungen. Klassifiziere das private Projekt, das du erfassen möchtest. Nimm ein Arbeitsprojekt mit `--allow` nur bei entsprechender Berechtigung auf. Einzelne Sitzungen kannst du bei Bedarf ausschließen.

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Nicht klassifizierte Projekte bleiben außerhalb des Erfassungsbereichs. Mit `python3 pc.py allow-session SESSION_ID` lässt sich eine einzelne Sitzung freigeben. Ausschlüsse für Projekte und Sitzungen haben Vorrang.

### Gesprächsverlauf importieren

Starte den ersten Import mit fünf freigegebenen Gesprächen.

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Bitte `$personal-context-update` in Orca, den aktuellen Stapel mit `--staged` zu verarbeiten. Prüfe die Notizen und ihre Quellen und halte das Ergebnis fest.

```sh
python3 pc.py stage confirm 'Quellen, Duplikate und Auslassungen geprüft'
```

Wiederhole den Ablauf mit `stage start three-days` und anschließend mit `stage start thirty-days`. Die letzte Bestätigung legt den Ausgangspunkt für die laufenden inkrementellen Updates fest. Sind weniger als fünf Gespräche freigegeben, warte auf genügend Gespräche im bestehenden Erfassungsbereich.

## In einem neuen Chat verwenden

Öffne nach der Installation einen neuen Orca-Chat. Frage in eigenen Worten nach einer früheren Entscheidung oder rufe einen Skill direkt auf. Einige Programmmeldungen und die mitgelieferten Skill-Anweisungen sind auf Chinesisch.

| Skill | Einsatz |
| --- | --- |
| `$personal-context` | Im aktuellen Chat eine Entscheidung abrufen, festhalten oder korrigieren. |
| `$personal-context-update` | Neue freigegebene Nachrichten verarbeiten oder ein verpasstes Update nachholen. |
| `$personal-context-reflect` | Einen Wochenrückblick erstellen und die Folgefragen beantworten oder überspringen. |

> Wofür hatte ich mich bei der Speicherung in diesem Projekt entschieden? Zeig mir bitte die Stelle im ursprünglichen Gespräch.

## Updates und Rückblicke planen

Gib nach der Bestätigung der Importstufen deine IANA-Zeitzone an. Das Beispiel verwendet `Asia/Shanghai`.

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --enable
python3 pc.py schedule status
```

Das tägliche Update ist für 21:00 Uhr geplant, der Wochenrückblick für Sonntag um 20:00 Uhr in der gewählten Zeitzone. Den Verlauf findest du in Orca Automations. Beide Skills lassen sich auch manuell starten.

## Speicherung und Datenschutz

Notizen, Index und Sicherungen liegen standardmäßig in `~/.personal-context/`. Gib `--root` vor dem Unterbefehl an, um ein Verzeichnis außerhalb des Projekts zu wählen. Die ursprünglichen Gespräche bleiben in Orca und Codex. Die Modellverarbeitung nutzt deine bestehende Codex-Konfiguration.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

Mit `python3 pc.py delete MEMORY_ID` löschst du eine Notiz. Um Hintergrundaufgaben zu stoppen und die Skill-Integration zu entfernen, führe `python3 pc.py schedule disable` und danach `python3 pc.py uninstall` aus.

## Fehlerbehebung

Fehlt eine gespeicherte Entscheidung, prüfe den Index, die Projektberechtigungen und ob der Chat nach der Installation gestartet wurde. Schau bei Planungsproblemen im Orca-Ausführungsverlauf nach ausstehenden Hook-Freigaben. Reproduzierbare Probleme kannst du in [GitHub Issues](https://github.com/justinzm/personal-context/issues) melden.

## Lizenz

[MIT](../LICENSE)
