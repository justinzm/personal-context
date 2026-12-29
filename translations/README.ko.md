# Personal Context

[English](../README.md) · [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · **한국어** · [Deutsch](README.de.md) · [Español](README.es.md) · [Français](README.fr.md) · [Português](README.pt-BR.md) · [Русский](README.ru.md)

**Orca와 Codex를 위한 로컬 Markdown 메모리.** Personal Context는 허용한 대화를 원본을 확인할 수 있는 노트로 정리하고, 새 세션에서 필요한 내용을 다시 불러옵니다.

![허용한 대화를 로컬 Markdown 노트로 정리하고 새 대화에서 다시 불러오는 과정](../assets/personal-context-hero.webp)

## 주요 기능

- **이전 결정 찾아보기.** 예전에 내린 결정을 찾고 근거가 된 대화를 확인할 수 있습니다.
- **노트 업데이트하기.** 중요한 결정과 정정을 기록하고 새 메시지를 중복 없이 정리합니다.
- **매주 돌아보기.** 근거를 담은 주간 회고를 작성하고, 같은 채팅에서 선택적으로 질문에 답할 수 있습니다.

## 빠른 시작

**요구 사항** · macOS, Orca, Codex, Python 3.11 이상, Git, ripgrep(`rg`). Orca 채팅 모드 자동화를 처음 설정할 때 Node.js가 필요할 수 있습니다.

```sh
git clone https://github.com/justinzm/personal-context.git
cd personal-context
```

복제한 폴더를 Orca에서 작업 공간으로 연 뒤 다음 명령을 실행합니다. `install`은 현재 Codex 설정에 스킬 세 개와 호출 규칙을 추가합니다. Orca가 다른 설정 디렉터리를 사용하면 `install --codex-home /path/to/codex-config`를 지정하세요.

```sh
python3 pc.py init
python3 pc.py install
python3 pc.py discover
```

### 수집 범위 설정

`discover`에 표시된 프로젝트 식별자를 사용하세요. 포함할 개인 프로젝트를 분류합니다. 업무 프로젝트는 권한이 있을 때만 `--allow`로 추가하세요. 필요하면 개별 세션을 제외할 수 있습니다.

```sh
python3 pc.py classify 'PERSONAL_PROJECT_ID' personal
python3 pc.py classify 'WORK_PROJECT_ID' work --allow
python3 pc.py exclude 'SESSION_ID'
```

분류되지 않은 프로젝트는 수집 범위에서 제외됩니다. 단일 세션을 허용하려면 `python3 pc.py allow-session SESSION_ID`를 사용합니다. 프로젝트 및 세션 제외 규칙이 우선합니다.

### 대화 기록 가져오기

허용한 대화 다섯 개로 첫 번째 가져오기를 시작합니다.

```sh
python3 pc.py stage start sample
python3 pc.py preview --staged
```

Orca에서 `$personal-context-update`에 `--staged`로 현재 가져오기 작업을 처리하도록 요청합니다. 노트와 출처를 확인한 뒤 검토 결과를 기록하세요.

```sh
python3 pc.py stage confirm '출처와 중복 및 누락 확인 완료'
```

`stage start three-days`를 실행하고 같은 과정을 반복한 다음 `stage start thirty-days`로 다시 반복합니다. 마지막 확인 시 이후 증분 업데이트의 시작점이 정해집니다. 허용한 대화가 다섯 개보다 적다면 현재 권한 범위 내에서 충분한 대화가 쌓일 때까지 기다립니다.

## 새 채팅에서 사용하기

설치를 마친 뒤 Orca에서 새 채팅을 엽니다. 이전 결정에 대해 자연어로 질문하거나 스킬을 직접 호출할 수 있습니다. 일부 프로젝트 메시지와 기본 스킬 안내는 중국어로 제공됩니다.

| 스킬 | 용도 |
| --- | --- |
| `$personal-context` | 현재 채팅에서 결정을 찾거나 기록하고 수정합니다. |
| `$personal-context-update` | 새로 허용된 메시지를 정리하거나 놓친 업데이트를 보충합니다. |
| `$personal-context-reflect` | 주간 회고를 작성하고 후속 질문에 답하거나 건너뜁니다. |

> 이 프로젝트의 저장 방식을 어떻게 결정했지? 근거가 된 대화도 보여 줘.

## 업데이트 및 회고 예약

단계별 가져오기를 확인한 뒤 IANA 표준 시간대를 지정하세요. 다음은 `Asia/Shanghai`를 사용한 예입니다.

```sh
python3 pc.py schedule install --timezone Asia/Shanghai --enable
python3 pc.py schedule status
```

지정한 시간대로 매일 21:00에 업데이트하고, 매주 일요일 20:00에 회고합니다. 실행 기록은 Orca Automations에서 확인할 수 있습니다. 스킬을 수동으로 실행할 수도 있습니다.

## 저장소 및 개인정보

노트, 색인 및 백업은 기본적으로 `~/.personal-context/`에 저장됩니다. 하위 명령 앞에 `--root`를 지정하면 프로젝트 외부의 다른 디렉터리를 사용할 수 있습니다. 원본 대화는 Orca와 Codex에 보관되며, 모델 처리는 기존 Codex 설정을 따릅니다.

```sh
python3 pc.py read index
python3 pc.py status
python3 pc.py pause
python3 pc.py backup before-review
python3 pc.py resume
```

노트 하나를 삭제하려면 `python3 pc.py delete MEMORY_ID`를 사용합니다. 백그라운드 작업을 멈추고 스킬 연동을 제거하려면 `python3 pc.py schedule disable`, `python3 pc.py uninstall`을 차례로 실행하세요.

## 문제 해결

저장된 결정을 찾지 못하면 색인, 프로젝트 권한, 설치 후 시작된 채팅인지 확인하세요. 예약 실행에 문제가 있으면 Orca의 실행 기록과 검토 대기 중인 훅을 확인하세요. 재현할 수 있는 문제는 [GitHub Issues](https://github.com/justinzm/personal-context/issues)에 등록할 수 있습니다.

## 라이선스

[MIT](../LICENSE)
