# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · **Español** · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Memoria local en Markdown para Orca y Codex.** Personal Context convierte las conversaciones que autorizas en notas que puedes consultar, rastrear hasta su fuente y recuperar en una sesión nueva.

![Las conversaciones autorizadas se convierten en notas Markdown locales que se recuperan en un chat nuevo](../assets/personal-context-hero.webp)

## Funciones

- **Recupera decisiones anteriores.** Encuentra lo que decidiste y consulta la conversación original.
- **Mantén tus notas al día.** Guarda decisiones y correcciones importantes e incorpora mensajes nuevos sin duplicar entradas.
- **Revisa la semana.** Obtén un resumen con fuentes y preguntas opcionales que puedes responder en el mismo chat.

## Inicio rápido

**Requisitos** · macOS, Orca, Codex, Python 3.11 o posterior, Git y ripgrep (`rg`). La configuración inicial de automatizaciones en modo Chat de Orca puede requerir Node.js.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Abre la carpeta clonada como espacio de trabajo en Orca y ejecuta estos comandos allí. `install` añade tres skills y una regla de activación a la configuración actual de Codex. Si Orca usa otro directorio de configuración, indica `install --codex-home /path/to/codex-config`.

```sh
python3 pc.py init
python3 pc.py install
python3 pc.py discover
```

### Elegir el alcance

Usa los identificadores de proyecto que devuelve `discover`. Clasifica el proyecto personal que quieras incluir. Añade un proyecto de trabajo con `--allow` solo si tienes autorización. Puedes excluir sesiones si lo necesitas.

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Los proyectos sin clasificar quedan fuera del alcance. Para autorizar una sola sesión, usa `python3 pc.py allow-session SESSION_ID`. Las exclusiones de proyectos y sesiones tienen prioridad.

### Importar el historial de conversaciones

Empieza el primer lote con cinco conversaciones autorizadas.

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

En Orca, pide a `$personal-context-update` que procese el lote actual con `--staged`. Revisa las notas y sus fuentes y deja constancia de la revisión.

```sh
python3 pc.py stage confirm 'Fuentes, duplicados y omisiones revisados'
```

Repite el proceso con `stage start three-days` y luego con `stage start thirty-days`. La última confirmación fija el punto de partida de las actualizaciones incrementales. Si tienes menos de cinco conversaciones autorizadas, espera a reunir una muestra suficiente dentro del alcance actual.

## Usar en un chat nuevo

Tras la instalación, abre un chat nuevo en Orca. Pregunta en lenguaje natural por una decisión anterior o llama directamente a una skill. Algunos mensajes del proyecto y las instrucciones de las skills incluidas están en chino.

| Skill | Cuándo usarla |
| --- | --- |
| `$personal-context` | Recuperar, guardar o corregir una decisión en el chat actual. |
| `$personal-context-update` | Procesar mensajes nuevos autorizados o recuperar una actualización omitida. |
| `$personal-context-reflect` | Crear una revisión semanal y responder u omitir sus preguntas de seguimiento. |

> ¿Qué decidí sobre el almacenamiento de este proyecto? Muéstrame la conversación en la que tomé esa decisión.

## Programar actualizaciones y revisiones

Cuando hayas confirmado los lotes de importación, indica tu zona horaria IANA. Este ejemplo usa `Asia/Shanghai`.

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --enable
python3 pc.py schedule status
```

La actualización diaria está programada a las 21:00 y la revisión semanal los domingos a las 20:00 en la zona elegida. Consulta el historial en Orca Automations. También puedes ejecutar ambas skills manualmente.

## Almacenamiento y privacidad

Las notas, el índice y las copias de seguridad se guardan de forma predeterminada en `~/.personal-context/`. Indica `--root` antes del subcomando si quieres usar otro directorio fuera del proyecto. Las conversaciones originales permanecen en Orca y Codex. El procesamiento del modelo usa tu configuración de Codex.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

Para borrar una nota, usa `python3 pc.py delete MEMORY_ID`. Para detener las tareas en segundo plano y quitar la integración, ejecuta `python3 pc.py schedule disable` y después `python3 pc.py uninstall`.

## Solución de problemas

Si el chat pasa por alto una decisión guardada, comprueba el índice, los permisos del proyecto y si el chat empezó después de la instalación. Si hay problemas con la programación, revisa el historial de Orca y cualquier hook pendiente de aprobación. Puedes notificar problemas reproducibles en [GitHub Issues](https://github.com/justinzm/personal-context/issues).

## Licencia

[MIT](../LICENSE)
