# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · **Русский**

**Локальная Markdown-память для Orca, Codex, Claude Code и Antigravity.** Personal Context превращает одобренные вами чаты в проверяемые заметки со ссылками на исходный диалог и делает их доступными в новых сессиях на macOS и нативной Windows.

![Одобренные чаты превращаются в локальные Markdown-заметки, доступные в новых диалогах](../assets/personal-context-hero.webp)

## Возможности

- **Поиск решений между инструментами.** Находите прежние решения из Orca, Codex, Claude Code или Antigravity и проверяйте исходный диалог.
- **Актуальность без дубликатов.** Сохраняйте важные решения и исправления, автоматически дедуплицируя нативные и Orca-записи с инкрементальным обновлением.
- **Еженедельные обзоры и перенос между машинами.** Получайте еженедельные обзоры с доказательствами и необязательными вопросами, а также переносите хранилище между macOS и Windows одним JSON-пакетом с проверкой SHA-256.

## Поддерживаемые агенты

Все агенты используют общее хранилище `~/.personal-context/`, права проектов и правила исключения/удаления:

| Агент | Источники диалогов | Правила и skills |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / rollout (`CODEX_HOME`, по умолчанию `~/.codex`) | `<codex_home>/AGENTS.md`, `<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db` (автоматически объединяется с нативными ID Codex, Claude Code и Antigravity) | Загружается через активного агента |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl` (`CLAUDE_CONFIG_DIR`, по умолчанию `~/.claude`) | `<claude_home>/CLAUDE.md`, `<claude_home>/skills/`, опциональный `SessionStart` hook в `settings.json` |
| **Antigravity** | `conversation_summaries.db` + `transcript_full.jsonl` в `~/.gemini/antigravity`, `~/.gemini/antigravity-cli` и Orca `agy-sessions/*` (`GEMINI_HOME` / `ANTIGRAVITY_HOME`) | `<antigravity_home>/GEMINI.md`, `<antigravity_home>/config/skills/` |

## Быстрый старт

**Требования** · macOS или нативная Windows (PowerShell, без WSL), Python 3.11+, Git и хотя бы один поддерживаемый агент (Codex, Claude Code, Antigravity или Orca). `rg` (ripgrep) необязателен (автоматический fallback на чистый Python). Для первичной настройки чат-автоматизаций Orca может понадобиться Node.js.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Выполните в склонированном каталоге (в Windows PowerShell используйте `python` вместо `python3`):

```sh
python3 pc.py init
python3 pc.py install --target all --with-hook
python3 pc.py discover
```

`install` поддерживает `--target codex|claude|antigravity|all` (по умолчанию `codex`), а также `--codex-home`, `--claude-home` и `--antigravity-home`. Флаг `--with-hook` добавляет `SessionStart` hook в `settings.json` Claude Code, чтобы автономные сессии получали текущий `session_id` (существующие инструкции и хуки сохраняются).

### Выбор области сбора

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Неклассифицированные проекты не собираются (чаты Antigravity без рабочего пространства попадают в `antigravity:no-workspace` до классификации). Для разрешения одной сессии используйте `python3 pc.py allow-session SESSION_ID`. Исключения всегда имеют приоритет.

### Поэтапный импорт истории

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Попросите `personal-context-update` обработать пакет с `--staged`, проверьте источники и подтвердите:

```sh
python3 pc.py stage confirm 'Источники, дубликаты и пропуски проверены'
```

Повторите шаги для `stage start three-days`, а затем для `stage start thirty-days`.

## Использование в новом чате

Откройте новую сессию в Orca, Codex, Claude Code или Antigravity после установки и задайте вопрос обычным языком или вызовите skill напрямую:

| Skill | Когда использовать |
| --- | --- |
| `personal-context` | Вспомнить, сохранить или исправить решение в текущем чате. |
| `personal-context-update` | Обработать свежие одобренные сообщения или догнать пропущенный запуск. |
| `personal-context-reflect` | Составить еженедельный обзор и ответить на вопросы или пропустить их. |

## Расписание обновлений и обзоров

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --provider codex --enable
python3 pc.py schedule status
```

Без Orca можно использовать автономный планировщик ОС (`launchd` на macOS, Планировщик заданий в Windows):

```sh
python3 pc.py run-task daily --provider claude --dry-run
python3 pc.py schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
python3 pc.py schedule status --backend standalone
```

Ежедневное обновление запускается в 21:00, еженедельный обзор — по воскресеньям в 20:00.

## Хранилище, миграция и приватность

Заметки, индекс и резервные копии хранятся без символических ссылок в `~/.personal-context/` (`%USERPROFILE%\.personal-context` на Windows). Укажите `--root`, чтобы выбрать другой каталог вне репозитория.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

Для переноса между машинами (macOS ↔ Windows) используйте портативный UTF-8 JSON-пакет с контрольной суммой SHA-256 (вне каталога проекта):

```sh
python3 pc.py export /path/outside-repo/personal-context-migration.json
python3 pc.py import /path/outside-repo/personal-context-migration.json
```

Удалить отдельную заметку можно командой `python3 pc.py delete MEMORY_ID`. Для отключения и удаления интеграций выполните `python3 pc.py schedule disable` (или `--backend standalone`) и `python3 pc.py uninstall --target all`.

## Устранение неполадок

Если в новом чате не находится сохранённое решение, проверьте индекс, права проекта и то, что сессия началась после установки. О воспроизводимых ошибках сообщайте в [GitHub Issues](https://github.com/justinzm/personal-context/issues).

## Лицензия

[MIT](../LICENSE)
