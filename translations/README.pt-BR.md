# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · **Português** · [Русский](README.ru.md)

**Memória local em Markdown para Orca, Codex, Claude Code e Antigravity.** O Personal Context transforma conversas aprovadas em notas auditáveis, com rastreabilidade até o chat original, prontas para consulta em novas sessões no macOS e no Windows nativo.

![Conversas aprovadas viram notas Markdown locais que podem ser recuperadas em novas conversas](../assets/personal-context-hero.webp)

## O que faz

- **Recupera decisões entre ferramentas.** Encontre escolhas anteriores feitas no Orca, Codex, Claude Code ou Antigravity e confira a conversa exata de origem.
- **Mantém notas atualizadas sem duplicatas.** Salve decisões e correções duráveis, deduplicando automaticamente históricos do Orca e nativos de forma incremental.
- **Revisão semanal e migração portátil.** Receba revisões semanais com evidências e perguntas opcionais, e mova seu cofre entre macOS e Windows usando um pacote JSON com verificação SHA-256.

## Agentes suportados

Todos os agentes compartilham o mesmo cofre `~/.personal-context/`, as permissões de projeto e as regras de exclusão/remoção:

| Agente | Fontes de conversa | Regras e skills |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / rollouts (`CODEX_HOME`, padrão `~/.codex`) | `<codex_home>/AGENTS.md`, `<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db` (mesclado automaticamente com os IDs nativos do Codex, Claude Code e Antigravity) | Carregado via agente ativo |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl` (`CLAUDE_CONFIG_DIR`, padrão `~/.claude`) | `<claude_home>/CLAUDE.md`, `<claude_home>/skills/`, hook `SessionStart` opcional em `settings.json` |
| **Antigravity** | `conversation_summaries.db` + `transcript_full.jsonl` em `~/.gemini/antigravity`, `~/.gemini/antigravity-cli` e Orca `agy-sessions/*` (`GEMINI_HOME` / `ANTIGRAVITY_HOME`) | `<antigravity_home>/GEMINI.md`, `<antigravity_home>/config/skills/` |

## Início rápido

**Requisitos** · macOS ou Windows nativo (PowerShell, sem WSL), Python 3.11+, Git e ao menos um agente suportado (Codex, Claude Code, Antigravity ou Orca). `rg` (ripgrep) é opcional (fallback automático em Python puro). A configuração inicial de automações de chat no Orca pode exigir Node.js.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Execute no diretório clonado (use `python` em vez de `python3` no Windows PowerShell):

```sh
python3 pc.py init
python3 pc.py install --target all --with-hook
python3 pc.py discover
```

`install` aceita `--target codex|claude|antigravity|all` (padrão: `codex`) e caminhos personalizados via `--codex-home`, `--claude-home` e `--antigravity-home`. Passar `--with-hook` registra um hook `SessionStart` no `settings.json` do Claude Code para informar o `session_id` atual em sessões independentes (preservando instruções e hooks existentes).

### Escolher o que incluir

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Projetos não classificados permanecem fora da coleta (conversas do Antigravity sem workspace ficam em `antigravity:no-workspace` até classificação). Para aprovar uma única sessão, use `python3 pc.py allow-session SESSION_ID`. Exclusões sempre têm prioridade.

### Importar histórico em etapas

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Peça ao `personal-context-update` para processar o lote com `--staged`, revise as fontes e confirme:

```sh
python3 pc.py stage confirm 'Fontes, duplicatas e omissões revisadas'
```

Repita com `stage start three-days` e `stage start thirty-days`.

## Usar em uma nova conversa

Abra uma nova sessão no Orca, Codex, Claude Code ou Antigravity após instalar e pergunte em linguagem natural ou chame uma skill diretamente:

| Skill | Quando usar |
| --- | --- |
| `personal-context` | Recuperar, salvar ou corrigir uma decisão na conversa atual. |
| `personal-context-update` | Processar mensagens aprovadas recentes ou recuperar atualizações perdidas. |
| `personal-context-reflect` | Gerar a revisão semanal e responder ou pular as perguntas. |

## Agendar atualizações e revisões

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --provider codex --enable
python3 pc.py schedule status
```

Sem o Orca, use o agendador independente do sistema (`launchd` no macOS, Agendador de Tarefas no Windows):

```sh
python3 pc.py run-task daily --provider claude --dry-run
python3 pc.py schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
python3 pc.py schedule status --backend standalone
```

A atualização diária roda às 21:00 e a revisão semanal aos domingos às 20:00.

## Armazenamento, migração e privacidade

Notas, índice e backups ficam sem links simbólicos em `~/.personal-context/` (`%USERPROFILE%\.personal-context` no Windows). Use `--root` para escolher outro diretório fora do repositório.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

Para migrar entre máquinas (macOS ↔ Windows), exporte e importe um pacote UTF-8 JSON com checksum SHA-256 (sempre fora do projeto):

```sh
python3 pc.py export /path/outside-repo/personal-context-migration.json
python3 pc.py import /path/outside-repo/personal-context-migration.json
```

Para excluir uma nota, use `python3 pc.py delete MEMORY_ID`. Para desativar e remover integrações, execute `python3 pc.py schedule disable` (ou `--backend standalone`) e `python3 pc.py uninstall --target all`.

## Solução de problemas

Se um chat não encontrar uma decisão salva, verifique o índice, as permissões do projeto e se a sessão foi iniciada após a instalação. Relate problemas reproduzíveis em [GitHub Issues](https://github.com/justinzm/personal-context/issues).

## Licença

[MIT](../LICENSE)
