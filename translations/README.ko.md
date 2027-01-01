# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **한국어** · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Orca, Codex, Claude Code, Antigravity를 위한 로컬 Markdown 메모리.** 승인한 대화만 검증 가능한 Markdown 노트로 정리하고, 원본 대화 출처를 유지한 채 macOS와 네이티브 Windows의 새 세션에서 불러올 수 있습니다.

![승인된 대화가 로컬 Markdown 노트로 정리되고 새 대화에서 불러와지는 흐름](../assets/personal-context-hero.webp)

## 주요 기능

- **도구 간 과거 결정 회상.** Orca, Codex, Claude Code, Antigravity에서 내린 결정을 찾고 원본 대화를 바로 확인합니다.
- **중복 없는 증분 업데이트.** 장기 결정과 정정을 기록하고 Orca 및 네이티브 기록을 자동 중복 제거합니다.
- **주간 회고 및 기기 간 마이그레이션.** 근거와 선택형 질문이 포함된 주간 리뷰를 생성하고, SHA-256 검증이 포함된 단일 JSON 번들로 macOS ↔ Windows 간 이전할 수 있습니다.

## 지원 에이전트

모든 에이전트가 동일한 `~/.personal-context/` 보관소, 프로젝트 권한 및 제외/삭제 규칙을 공유합니다.

| 에이전트 | 대화 소스 | 규칙 및 Skill 위치 |
| --- | --- | --- |
| **Codex** | `state_5.sqlite` + `thread_history_1.sqlite` / rollout (`CODEX_HOME`, 기본 `~/.codex`) | `<codex_home>/AGENTS.md`, `<codex_home>/skills/` |
| **Orca** | `agent-session-domain.db` (Codex, Claude Code, Antigravity 네이티브 ID와 자동 병합) | 활성 에이전트 통해 로드 |
| **Claude Code** | `sessions-index.json` / `history.jsonl` + `projects/<dir>/<id>.jsonl` (`CLAUDE_CONFIG_DIR`, 기본 `~/.claude`) | `<claude_home>/CLAUDE.md`, `<claude_home>/skills/`, 선택적 `settings.json` `SessionStart` Hook |
| **Antigravity** | `~/.gemini/antigravity`, `~/.gemini/antigravity-cli`, Orca `agy-sessions/*`의 `conversation_summaries.db` + `transcript_full.jsonl` (`GEMINI_HOME` / `ANTIGRAVITY_HOME`) | `<antigravity_home>/GEMINI.md`, `<antigravity_home>/config/skills/` |

## 빠른 시작

**요구 사항** · macOS 또는 네이티브 Windows(PowerShell, WSL 불필요), Python 3.11+, Git, 지원 에이전트(Codex / Claude Code / Antigravity / Orca 중 하나 이상). `rg`(ripgrep)는 선택 사항이며 없을 경우 순수 Python 검색으로 자동 대체됩니다. 최초 Orca 채팅 자동화 설정 시 Node.js가 필요할 수 있습니다.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

복제한 작업 공간에서 실행합니다(Windows PowerShell에서는 `python3` 대신 `python` 사용):

```sh
python3 pc.py init
python3 pc.py install --target all --with-hook
python3 pc.py discover
```

`install`은 `--target codex|claude|antigravity|all`(기본 `codex`)과 `--codex-home`, `--claude-home`, `--antigravity-home`을 지원합니다. `--with-hook`을 추가하면 Claude Code `settings.json`에 `SessionStart` Hook을 등록하여 독립 실행 세션에서도 현재 `session_id`를 즉시 기록 및 리마인더에 활용할 수 있습니다(기존 지침과 Hook은 보존됨).

### 수집 범위 설정

`discover`가 반환한 프로젝트 ID를 사용하여 개인 프로젝트를 분류하고, 업무 프로젝트는 권한이 있을 때만 `--allow`와 함께 추가하세요.

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

미분류 프로젝트는 수집되지 않습니다(작업 공간이 없는 Antigravity 대화는 분류 전까지 `antigravity:no-workspace`로 묶입니다). 단일 세션 허용은 `python3 pc.py allow-session SESSION_ID`이며 제외 규칙이 항상 우선합니다.

### 대화 기록 단계적 가져오기

승인된 대화 5개로 첫 배치를 검토합니다.

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

`personal-context-update`에 `--staged`로 현재 배치를 처리하게 한 뒤 출처·중복·누락을 검토하고 확정합니다.

```sh
python3 pc.py stage confirm '출처, 중복 및 누락 검토 완료'
```

`stage start three-days`, `stage start thirty-days`를 차례로 반복해 확정하면 일상 증분 업데이트의 기준점이 설정됩니다.

## 새 대화에서 사용하기

설치 후 Orca, Codex, Claude Code 또는 Antigravity에서 새 세션을 열고 자연어로 질문하거나 아래 Skill을 호출하세요.

| Skill | 사용 시점 |
| --- | --- |
| `personal-context` | 현재 대화에서 과거 결정을 조회, 저장 또는 정정할 때. |
| `personal-context-update` | 승인된 최신 메시지를 정리하거나 누락된 업데이트를 보충할 때. |
| `personal-context-reflect` | 주간 리뷰를 작성하고 후속 질문에 답하거나 건너뛸 때. |

## 정기 업데이트 및 주간 리뷰 예약

IANA 시간대(예: `Asia/Shanghai`)와 `--provider`(`codex`, `claude`, `antigravity`)를 지정하세요:

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --provider codex --enable
python3 pc.py schedule status
```

Orca를 사용하지 않는 환경에서는 독립 OS 스케줄러(macOS `launchd` / Windows 작업 스케줄러)를 사용할 수 있습니다:

```sh
python3 pc.py run-task daily --provider claude --dry-run
python3 pc.py schedule install --backend standalone --provider claude --timezone Asia/Shanghai --enable
python3 pc.py schedule status --backend standalone
```

매일 21:00 일간 정리, 매주 일요일 20:00 주간 리뷰가 실행됩니다.

## 저장소, 마이그레이션 및 개인정보 보호

노트, 인덱스 및 백업은 기본적으로 `~/.personal-context/`(Windows는 `%USERPROFILE%\.personal-context`)에 심볼릭 링크 없이 저장됩니다. `--root`로 저장소 외부 경로를 지정할 수 있으며 원본 대화는 각 도구에 그대로 남습니다.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

기기 간 이전(macOS ↔ Windows)에는 SHA-256 검증이 포함된 이식형 UTF-8 JSON 번들을 사용하세요(저장소 외부 경로 지정):

```sh
python3 pc.py export /path/outside-repo/personal-context-migration.json
python3 pc.py import /path/outside-repo/personal-context-migration.json
```

특정 메모리 삭제는 `python3 pc.py delete MEMORY_ID`, 중지 및 제거는 `python3 pc.py schedule disable`(또는 `--backend standalone`) 후 `python3 pc.py uninstall --target all`을 실행하세요.

## 문제 해결

새 대화에서 기록된 결정을 찾지 못하면 인덱스, 프로젝트 권한, 설치 이후 생성된 세션 여부를 확인하세요. 재현 가능한 문제는 [GitHub Issues](https://github.com/justinzm/personal-context/issues)에 제보할 수 있습니다.

## 라이선스

[MIT](../LICENSE)
