---
name: npay-installer-cli
description: Npay Connect 설치 흐름(의존성 → 테스트 → 언락 전 백업 → 부트로더 언락 → 순정 백업 → ROM 설치)이나 그와 따로 하는 ROM 빌드(`app.cli build`)를 터미널에서 진행하거나, 켜져 있는 설치 도우미 창(GUI) 세션에 붙어 상태를 보고 질문에 답할 때 써요. "설치 진행", "어디까지 했어", "창에서 묻는 거 답해 줘", "app.cli", "status", "attach", "build" 같은 요청에 써요.
---

# 설치 흐름을 CLI로 다루기

흐름은 `app/core.py` 하나에 있고 창(`app/gui.py`)과 터미널(`app/cli.py`)이 같은 코드를 써요. 체크포인트는 `work/run-state.json`이에요.

## 실행 환경

- Python은 실행기가 만든 가상 환경을 써요. macOS·Linux `work/mtk-venv/bin/python`, Windows `work\mtk-venv\Scripts\python.exe`.
- 환경이 없으면 사용자에게 실행기를 한 번 실행해 달라고 해요. 원라인 설치는 `curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh | sh`(Windows `irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 | iex`), 저장소에서는 `./NpayConnect.sh`(Windows `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`)예요. 실행기는 Python을 받아 venv를 만들고 창을 띄워요. 창 없이 준비만 하려면 `NPAY_NO_GUI=1`.
- 프로그램 폴더(원라인 설치면 `~/npay-connect`, Windows `C:\npay-connect`, `NPAY_HOME`)에서 `python -m app.cli ...`로 실행해요. 언어는 `--lang ko|en` 또는 `NPAY_LANG`.

## 창 세션이 켜져 있을 때

`work/gui-session.json`이 있고 창이 살아 있으면 진행 명령(resume, restart, from, setup, build)은 그 세션으로 가요. 터미널에서 흐름을 따로 시작하지 않아요(체크포인트가 둘로 갈라지지 않게).

창의 오른쪽 아래 버튼은 쉬는 중에는 '다음'(체크포인트의 다음 단계 하나를 묻지 않고 진행), 진행 중에는 '멈춤', 다 마치면 '처음으로'(진행 기록을 지울지 묻고 시작 화면으로)예요. 왼쪽 아래 '초기화'(빨간 글씨)는 쉬는 중에만 나오고 진행 기록을 지울지 물은 뒤 시작 화면으로 가요(백업과 빌드는 남아요). 그 옆 '이전'은 쉬는 중에만 눌리고 체크포인트의 다음 단계를 하나 앞으로 옮겨요(기기에 쓰는 단계로 돌아갈 때는 한 번 더 물어요). '계속하시겠습니까?'의 '아니요'는 진행 기록을 지울지 한 번 더 물어요. 터미널이 보낸 resume·restart·from은 끝까지 이어 가며 단계마다 진행할지 물어요. ROM 빌드는 설치 단계가 아니에요. 창 왼쪽 레일 맨 아래의 'ROM 빌드' 메뉴(빌드 목록 페이지, '새로 빌드')나 `build`로 기기 없이 언제든 만들고, 체크포인트의 단계는 바뀌지 않아요. 6단계 ROM 설치는 늘 설치할 빌드를 물어요(빌드마다 하나씩과 맨 끝 '새로 빌드하기…'). 빌드가 없으면 `빌드가 없어요. 지금 만들까요?`(빌드하기/아니요)를 묻고 그 자리에서 만들어요. 창을 다시 열 때 뜨는 '계속하시겠습니까?'는 `answer`로 답할 수 없고, 터미널에서 진행 명령을 보내면 닫히고 시작해요.

```sh
python -m app.cli status          # 단계 상태, 현재 작업, 기다리는 질문
python -m app.cli attach          # 기록을 따라가며 질문이 오면 터미널에서 답해요
python -m app.cli answer y        # 기다리는 질문에 답해요 (예/아니요 y·n, 선택은 번호, 여러 개는 1,3)
python -m app.cli resume          # 끝까지 이어서 (단계마다 물어요)
python -m app.cli from install    # 그 단계부터 (setup test dump unlock backup install)
python -m app.cli build           # ROM 빌드만 (설치 단계와 따로, 체크포인트 단계는 그대로)
python -m app.cli setup           # 1단계(의존성 설치)만
python -m app.cli stop            # 멈춤 (기기에 쓰는 중에는 거절돼요)
```

## 창이 없을 때

```sh
python -m app.cli                 # 이어서 진행 (처음이면 1단계부터)
python -m app.cli status
python -m app.cli setup           # 1단계(의존성 설치)만
python -m app.cli test            # 호스트 테스트만
python -m app.cli build           # ROM 빌드만
python -m app.cli install_rom probe --serial <시리얼>   # app/scripts/<이름>.py를 그 인자로
```

질문은 표준 입력으로 받아요. 입력이 끝나면 기본값을 쓰고 기본값이 없는 질문에서는 멈춰요. 흐름은 처음에 산출물 폴더(기본 `~/Documents/npay-connect`, `NPAY_OUTPUT_DIR`)를 물어요. 창의 시작 화면에서 이미 골랐으면 묻지 않아요. 기본값이 아니면 사용자에게 확인해요.

## 꼭 지킬 것

- **기기에 쓰기 전 경고(예/아니요, 기본 '아니요')와 ADB '계속' 경고에 에이전트가 스스로 '예'(`answer y`)라고 답하지 않아요.** 그 질문이 오면 무엇을 쓰는지 사용자에게 설명하고 사용자의 답을 받아 전해요. 스크립트를 직접 돌릴 때의 `--confirm` 값(`UNLOCK-SECCFG`, `ERASE-USERDATA:<시리얼>`, `KEEP-USERDATA:<시리얼>`, `RESTORE-A:<시리얼>`)도 사용자가 승인한 뒤에만 넣어요.
- 관리자 암호(macOS sudo)도 대신 넣지 않아요.
- 어댑터를 뽑았다 꽂기, 전원 버튼처럼 기기에서 할 일(`notice`)은 사용자에게 그대로 전해요. 자세한 안전 규칙은 `npay-device-safety` 스킬.
- 기기에 쓰는 동안(`cancellable: false`)에는 멈추지 않아요.
