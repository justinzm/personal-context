# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · **Español** · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Memoria local en Markdown para Orca, Codex, Claude Code y Antigravity.** Personal Context convierte las conversaciones que apruebas en notas verificables, con trazabilidad a la conversación original, disponibles en nuevas sesiones en macOS y Windows nativo.

![Las conversaciones aprobadas se convierten en notas Markdown locales recuperables en nuevas sesiones](../assets/personal-context-hero.webp)

## Qué hace

- **Recupera decisiones entre herramientas.** Encuentra elecciones previas hechas en Orca, Codex, Claude Code o Antigravity y comprueba la conversación exacta de origen.
- **Mantiene notas al día sin duplicados.** Guarda decisiones y correcciones duraderas, deduplica automáticamente registros nativos y de Orca, y actualiza de forma incremental.
- **Revisión semanal y migración portátil.** Genera revisiones semanales con evidencia y preguntas opcionales, y traslada tu bóveda entre macOS y Windows con un paquete JSON con suma SHA-256.

## Agentes compatibles

Todos los agentes comparten la misma bóveda `~/.personal-context/`, los permisos de proyecto y las reglas de exclusión/eliminación:

| Agente | Fuentes de conversación | Reglas y skills |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / rollouts (`CODEX_HOME`, predeterminado `~/.codex`) | `<codex_home>/AGENTS.md`, `<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db` (fusionado automáticamente con los IDs nativos de Codex, Claude Code y Antigravity) | Cargado mediante el agente activo |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl` (`CLAUDE_CONFIG_DIR`, predeterminado `~/.claude`) | `<claude_home>/CLAUDE.md`, `<claude_home>/skills/`, hook `SessionStart` opcional en `settings.json` |
| **Antigravity** | `conversation_summaries.db` + `transcript_full.jsonl` en `~/.gemini/antigravity`, `~/.gemini/antigravity-cli` y Orca `agy-sessions/*` (`GEMINI_HOME` / `ANTIGRAVITY_HOME`) | `<antigravity_home>/GEMINI.md`, `<antigravity_home>/config/skills/` |

## Inicio rápido

**Requisitos** · macOS o Windows nativo (PowerShell, sin WSL), Python 3.11+, Git y al menos un agente compatible (Codex, Claude Code, Antigravity u Orca). `rg` (ripgrep) es opcional (respaldo automático en Python puro). La configuración inicial de automatizaciones de chat en Orca puede requerir Node.js.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Ejecuta en el espacio de trabajo clonado (usa `python` en lugar de `python3` en Windows PowerShell):

```sh
python3 pc.py init
python3 pc.py install --target all --with-hook
python3 pc.py discover
```

`install` admite `--target codex|claude|antigravity|all` (predeterminado: `codex`) y rutas personalizadas con `--codex-home`, `--claude-home` y `--antigravity-home`. Añadir `--with-hook` registra un hook `SessionStart` en el `settings.json` de Claude Code para exponer el `session_id` actual en sesiones independientes (conserva las instrucciones y hooks existentes).

### Elegir qué incluir

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Los proyectos sin clasificar quedan excluidos (los chats de Antigravity sin espacio de trabajo se agrupan en `antigravity:no-workspace` hasta que los clasifiques). Para aprobar una sola sesión, usa `python3 pc.py allow-session SESSION_ID`. Las exclusiones siempre tienen prioridad.

### Importar historial por lotes

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Pide a `personal-context-update` procesar el lote con `--staged`, revisa fuentes y duplicados, y confirma:

```sh
python3 pc.py stage confirm 'Fuentes, duplicados y omisiones revisados'
```

Repite el proceso con `stage start three-days` y `stage start thirty-days`.

## Usar en un chat nuevo

Abre una nueva sesión en Orca, Codex, Claude Code o Antigravity tras instalar y pregunta en lenguaje natural o invoca un skill directamente:

| Skill | Cuándo usarlo |
| --- | --- |
| `personal-context` | Recuperar, guardar o corregir una decisión en la conversación actual. |
| `personal-context-update` | Procesar mensajes aprobados recientes o ponerse al día tras una omisión. |
| `personal-context-reflect` | Generar la revisión semanal y responder o saltar sus preguntas. |

## Programar actualizaciones y revisiones

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --provider codex --enable
python3 pc.py schedule status
```

Sin Orca, usa el programador nativo del sistema operativo (`launchd` en macOS, Programador de tareas en Windows):

```sh
python3 pc.py run-task daily --provider claude --dry-run
python3 pc.py schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
python3 pc.py schedule status --backend standalone
```

La actualización diaria se ejecuta a las 21:00 y la revisión semanal los domingos a las 20:00.

## Almacenamiento, migración y privacidad

Las notas, el índice y las copias de seguridad se guardan sin enlaces simbólicos en `~/.personal-context/` (`%USERPROFILE%\.personal-context` en Windows). Usa `--root` para elegir otro directorio fuera del proyecto.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

Para migrar entre equipos (macOS ↔ Windows), exporta e importa un paquete UTF-8 JSON con verificación SHA-256 (siempre fuera del repositorio):

```sh
python3 pc.py export /path/outside-repo/personal-context-migration.json
python3 pc.py import /path/outside-repo/personal-context-migration.json
```

Para eliminar una nota usa `python3 pc.py delete MEMORY_ID`. Para desactivar todo, ejecuta `python3 pc.py schedule disable` (o `--backend standalone`) y `python3 pc.py uninstall --target all`.

## Solución de problemas

Si una sesión no encuentra una decisión guardada, verifica el índice, los permisos del proyecto y que el chat se haya abierto tras la instalación. Reporta fallos reproducibles en [GitHub Issues](https://github.com/justinzm/personal-context/issues).

## Licencia

[MIT](../LICENSE)
