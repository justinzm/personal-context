# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [한국어](README.ko.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · **Português** · [Русский](README.ru.md)

**Memória local em Markdown para Orca e Codex.** O Personal Context transforma conversas autorizadas em notas que você pode consultar, rastrear até a fonte e recuperar em uma nova sessão.

![Conversas autorizadas viram notas Markdown locais que podem ser recuperadas em um novo chat](../assets/personal-context-hero.webp)

## O que o projeto faz

- **Recupere decisões anteriores.** Encontre uma escolha antiga e confira a conversa original.
- **Mantenha as notas em dia.** Registre decisões e correções importantes e processe mensagens novas sem duplicar registros.
- **Reveja a semana.** Receba uma revisão semanal com fontes e perguntas opcionais que podem ser respondidas no mesmo chat.

## Início rápido

**Requisitos** · macOS, Orca, Codex, Python 3.11 ou posterior, Git e ripgrep (`rg`). A primeira configuração de automações no modo Chat do Orca pode exigir Node.js.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

Abra a pasta clonada como espaço de trabalho no Orca e execute os comandos abaixo. `install` adiciona três skills e uma regra de acionamento à configuração atual do Codex. Se o Orca usar outro diretório de configuração, indique `install --codex-home /path/to/codex-config`.

```sh
python3 pc.py init
python3 pc.py install
python3 pc.py discover
```

### Defina o escopo da coleta

Use os identificadores de projeto retornados por `discover`. Classifique o projeto pessoal que você quer incluir. Use `--allow` em um projeto de trabalho apenas se tiver autorização. Exclua sessões se necessário.

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

Projetos não classificados ficam fora do escopo. Para autorizar uma única sessão, use `python3 pc.py allow-session SESSION_ID`. As exclusões de projetos e sessões têm prioridade.

### Importe o histórico de conversas

Comece o primeiro lote com cinco conversas autorizadas.

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

No Orca, peça ao `$personal-context-update` para processar o lote atual com `--staged`. Confira as notas e suas fontes e registre o resultado da revisão.

```sh
python3 pc.py stage confirm 'Fontes, duplicatas e omissões verificadas'
```

Repita os passos com `stage start three-days` e, em seguida, com `stage start thirty-days`. A confirmação final define o ponto de partida das atualizações incrementais. Se houver menos de cinco conversas autorizadas, aguarde uma amostra suficiente dentro do escopo atual.

## Use em um novo chat

Abra um novo chat no Orca após a instalação. Pergunte em linguagem natural sobre uma decisão anterior ou chame uma skill diretamente. Algumas mensagens do projeto e as instruções das skills incluídas estão em chinês.

| Skill | Quando usar |
| --- | --- |
| `$personal-context` | Recuperar, registrar ou corrigir uma decisão no chat atual. |
| `$personal-context-update` | Processar novas mensagens autorizadas ou recuperar uma atualização que não foi executada. |
| `$personal-context-reflect` | Criar uma revisão semanal e responder ou pular as perguntas de acompanhamento. |

> O que decidi sobre o armazenamento deste projeto? Mostre a conversa em que tomei essa decisão.

## Agende atualizações e revisões

Depois de confirmar os lotes de importação, indique seu fuso horário IANA. O exemplo usa `Asia/Shanghai`.

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --enable
python3 pc.py schedule status
```

A atualização diária fica agendada para as 21h e a revisão semanal para domingo às 20h no fuso escolhido. Consulte o histórico no Orca Automations. Você também pode executar as duas skills manualmente.

## Armazenamento e privacidade

Por padrão, as notas, o índice e os backups ficam em `~/.personal-context/`. Use `--root` antes do subcomando para escolher um diretório fora do projeto. As conversas originais permanecem no Orca e no Codex. O processamento do modelo usa sua configuração atual do Codex.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

Para excluir uma nota, use `python3 pc.py delete MEMORY_ID`. Para interromper tarefas em segundo plano e remover a integração, execute `python3 pc.py schedule disable` e depois `python3 pc.py uninstall`.

## Solução de problemas

Se uma decisão salva não aparecer, confira o índice, as permissões do projeto e se o chat começou depois da instalação. Em caso de problema com o agendamento, verifique o histórico do Orca e se há hooks aguardando aprovação. Problemas reproduzíveis podem ser relatados em [GitHub Issues](https://github.com/justinzm/personal-context/issues).

## Licença

[MIT](../LICENSE)
