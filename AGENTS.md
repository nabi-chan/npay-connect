# AGENTS.md

이 저장소에서 일하는 사람과 코딩 에이전트를 위한 안내예요. 사용자용 소개는 [README.md](README.md)에 있어요.

## 한눈에 보기

Npay Connect 결제 단말(MediaTek MT6768/MT6769)을 순정 백업 → 부트로더 언락 → LineageOS 23.2 GSI 설치로 바꾸는 도구예요. GSI 빌드는 설치 단계와 따로 하는 작업이에요. 흐름 하나(`app/core.py`)를 창(`app/gui.py`)과 터미널(`app/cli.py`)이 같이 써요. 기기를 다루는 일은 `app/scripts/`의 독립 스크립트가 하고 흐름은 그 스크립트를 하위 프로세스로 불러요. 개발할 때는 저장소에서 `./NpayConnect.sh`(Windows `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`)로 실행해요. `.git`이 있는 폴더는 설치를 마쳐도 지우지 않아요.

```
NpayConnect.sh / NpayConnect.ps1  ──(Python·venv 준비, 창을 백그라운드로)──▶  app/gui.py ─┐
                                                                                         ├─▶ app/core.py ─▶ app/scripts/*.py ─▶ 기기
work/mtk-venv/bin/python -m app.cli  ──(창이 켜져 있으면 app/session.py로 붙음)──────────────┘
```

## 소스 코드

| 경로 | 역할 |
| --- | --- |
| `NpayConnect.sh` | macOS·Linux 실행기. 파이프로 실행하면(`curl … \| sh`) 설치 모드로 main 압축본을 `NPAY_HOME`(기본 `~/npay-connect`)에 풀고 `.npay-installed`를 남겨요. 그다음 `app/toolchain.lock`의 Python을 받아 확인하고 `work/mtk-venv`를 만든 뒤 창을 nohup으로 띄워요 |
| `NpayConnect.ps1` | Windows 실행기(PowerShell 5.1, ASCII 전용으로 한국어 문구는 base64, CRLF). `irm … \| iex`면 `C:\npay-connect`에 설치하고, 같은 일을 한 뒤 창을 pythonw로 띄워요 |
| `app/core.py` | 설치 흐름(`Flow`). 6단계(setup test dump unlock backup install) 상수와 2~6단계, 설치 단계와 따로 하는 ROM 빌드(`run_build`, 6단계는 만든 빌드 중 고르거나 없으면 그 자리에서 빌드), 체크포인트(`work/run-state.json`), 시작 단계 계획, 예상 시간, 원라인 설치본 삭제 표시. `Runner`와 `SetupTools`를 상속해요 |
| `app/runner.py` | 명령 실행(`Runner`): 하위 프로세스 출력과 진행도·남은 시간, sudo 암호, 다운로드(SHA-256 대조), 디스크 공간, 기기 쓰기 경고 확인. `fmt_dur`·`fmt_bytes`·`Progress` |
| `app/setup_tools.py` | 1단계 의존성(`SetupTools`): 도구 점검표, `toolchain.lock`의 도구 받기·풀기, 패키지 관리자 설치, venv, Android SDK, Windows WinUSB |
| `app/build_options.py` | ROM 빌드 옵션(`BUILD_OPTIONS`), 베이스 GSI 배포판(`GSI_RELEASES`), HeliBoard 주소, 키보드 언어 |
| `app/folders.py` | 산출물 폴더와 도구·다운로드 폴더 확인·변경(`GSI_DIR`, `IME_APK`를 바꿔서 `folders.GSI_DIR`처럼 읽어요), 원라인 설치본 자동 삭제(프로그램 폴더와 임시 작업 폴더) |
| `app/ui.py` | 흐름과 화면 사이의 약속(`UI` 메서드, `Option`, `Abort`, `Cancelled`). 흐름은 이 메서드로만 사용자와 주고받아요 |
| `app/gui.py` | PySide6 창(`python -m app.gui`). 작업 스레드(`Worker`, `GuiUI`), 시작 화면(언어·산출물 폴더, '단말에 설치'/'ROM만 빌드' 선택), 왼쪽 레일(6단계 상태, 맨 아래 전체 진행과 빌드 개수 배지가 붙은 'ROM 빌드' 메뉴), 'ROM 빌드' 페이지(빌드 카드 목록, '새로 빌드'), 오른쪽 작업 영역(단계 배지·제목·시간, 작업 카드(작업 이름, 속도·남은 시간이나 경과 시간, 막대는 진행률을 아는 작업이면 그 값이고 모르면 경과 / 예상. 스크립트는 `NPAY_PROGRESS=1`일 때 `@@npay-progress <완료> <전체>` 줄로 알림), '지금 할 일', 기록), 아래 버튼('초기화'(쉬는 중에만, 진행 기록을 지우고 시작 화면으로), '이전'(체크포인트 한 단계 앞으로), '다음'(한 단계씩)/'멈춤'(진행 중)), 다시 열 때 계속할지 묻기, 질문을 대화상자로 묻기, 세션 서버 연결, 창 기록(`work/logs/window-*.log`) |
| `app/gui_theme.py` | 창의 테마: 색 토큰(`THEMES`, 내용만 바꾸는 `TOKENS`), 글꼴, 스타일시트·팔레트, 앱 표시·알림·단계 상태 아이콘 그리기 |
| `app/gui_widgets.py` | 창의 작은 부품: 기록의 <임시 폴더> 링크, 줄바꿈 라벨, 기록 칸, 버튼, 체크박스, 드롭다운, 진행 막대, 단계 목록 그리기, 'ROM 빌드' 메뉴 버튼, '지금 할 일' 패널 |
| `app/gui_dialogs.py` | 창의 대화상자(알림·예/아니요와 기기 쓰기 경고, 선택, 다중 선택, 빌드 옵션, 경로, 한 줄 입력)와 세션 질문 변환(`describe_question`, `check_answer`) |
| `app/cli.py` | 터미널 화면. 창 세션이 켜져 있으면 그 세션의 클라이언트가 돼요(status, attach, answer, resume, restart, from, setup, test, build, stop) |
| `app/session.py` | 창 ↔ CLI 연결. `multiprocessing.connection`(posix 소켓, Windows 명명 파이프)과 인증 키, `work/gui-session.json` |
| `app/env.py` | 도구 점검표(실제로 실행되는지 확인), PATH 설정, Android 도구 찾기, Windows WinUSB 판정 |
| `app/toolchain.py`, `app/toolchain.lock` | 임시 작업 폴더 위치(`NPAY_TEMP` → `work/temp-root` → OS 임시 폴더의 `npay-connect/`)와, 고정 URL·SHA-256으로 도구를 그 `toolchain/`에 받아 풀기 |
| `app/i18n.py`, `app/locales/<언어>/<화면>.json` | 화면 문구(한국어 해요체, 영어). 키 `<화면명>.<문구>[.<추가상황>]` |
| `app/archive.py` | 큰 파일 작업(SHA256SUMS, 백업 zip 만들기·검증·풀기, 7z 풀기) |
| `app/progress.py` | 스크립트의 진행 알림. `NPAY_PROGRESS=1`일 때만 `@@npay-progress <완료> <전체> bytes|steps` 줄을 쓰고 창의 작업 막대가 읽어요(복사·해시 도우미 포함) |
| `app/scripts/brom_unlock.py` | mtkclient로 BROM·DA까지 내려가 probe, 언락 전 백업, check, seccfg 언락 |
| `app/scripts/enter_fastboot.py` | Preloader에서 bootloader fastboot로 들어가기(macOS·Linux 직렬 포트, Windows libusb) |
| `app/scripts/stock_backup.py` | USER 사본의 super에서 순정 system_a, lpdump 텍스트, device.json 만들기 |
| `app/scripts/install_rom.py` | plan, probe, preflight, install, update, restore |
| `app/scripts/build_rom.py` | 베이스 GSI 식별, 리더 서비스·정책·SDK·기본값·키보드 넣기, 빌드 옵션, manifest |
| `app/scripts/ext4img.py` | 순수 Python ext4 편집기. 외부 도구 없이 Windows에서도 빌드해요 |
| `app/scripts/build_sdk.py` | `sdk/`를 `out/sdk/npay-hardware-sdk-<버전>.jar`와 sources jar로 패키징 |
| `app/scripts/build_hwtest.py` | `sdk/src/hwtest`(하드웨어 점검 앱)를 APK로 빌드·서명(배포용, ROM의 `--hw-test`와 같은 키) |
| `app/scripts/winusb.ps1` | Windows에서 단말 USB 모드 4개에 WinUSB 드라이버를 설치(UAC 승인) |
| `app/scripts/keyboard_languages.json` | HeliBoard 4.2가 지원하는 키보드 언어와 설정 문자열 |
| `templates/` | 이미지에 들어가는 것. 역할별 폴더: `reader/`(리더 서비스 C++, init rc, SELinux 규칙, file_contexts), `ir/`(흑백 카메라가 열려 있는 동안 IR LED를 켜는 `npay-ir` C++, init rc, SELinux 규칙, file_contexts), `boot/`(부팅 뒤 스크립트 `npay-adb`·`npay-keyboard`·`npay-defaults`와 rc, 공통 조각 `_options.j2`·`_adb_on.j2`·`_signature.j2`), `keyboard/`(HeliBoard 설정), `launcher/`(홈 기본 배치 APK 재료), `tools/`(`npay-hw`). `.j2`는 build_rom이 빌드 옵션으로 Jinja 렌더링하고, 나머지는 그대로 넣거나 컴파일해요 |
| `sdk/` | Kotlin SDK(`src/main`)와 기기 진단 CLI(`src/cli`), 버전(`VERSION`) |
| `tests/` | 호스트 테스트(Python unittest, C++ `protocol_test.cpp`·`ir_test.cpp`, Kotlin `SdkTest.kt`) |

## 문서

| 경로 | 내용 |
| --- | --- |
| `README.md`, `README.en.md` | 소개, 빠른 시작, 기능, 현재 상태 |
| `docs/general-guides(.en).md` | 입문자를 위한 개념과 따라 하기 |
| `docs/how-it-works(.en).md` | 단계별 원리와 실행기 없이 손으로 하는 방법 |
| `docs/troubleshooting(.en).md` | 증상 → 원인 → 해결 |
| `docs/trial-and-error(.en).md` | 설계·검증 근거, 실패한 시도, 결정 기록. 결정이 바뀌면 여기에 남겨요 |
| `docs/dcinside-guide.html`, `docs/dcinside-guide/` | LineageOS 23.2 기준 단계별 기술 정리(커뮤니티 게시용, 반말, 한국어만). 스타일은 태그 안에 적고, 그림은 SVG와 같은 번호의 PNG를 함께 둬요 |
| `docs/screenshots/` | README용 창 스크린샷(가짜 데이터) |
| `.agents/skills/` | 에이전트 작업 안내(스킬). `.claude/skills`가 이 폴더를 가리키는 심링크예요 |

한국어 문서는 해요체로 쓰고 영어판(`.en.md`)을 같은 구조로 함께 고쳐요.

## 생성되는 폴더

프로그램 폴더 안(gitignore)과 산출물 폴더예요.

| 경로 | 내용 |
| --- | --- |
| `work/` | venv(`mtk-venv`), 체크포인트, 세션 폴더(언락 전 백업, 로그), 창 로그(`gui.log`, 창 기록 `logs/window-*.log`)와 세션 파일, 설정(`settings.json`), 임시 작업 폴더 위치(`temp-root`) |
| 임시 작업 폴더(OS 임시 폴더의 `npay-connect/`) | `toolchain/`에 받은 도구(Python, JDK, Kotlin, platform-tools, Android SDK), `downloads/`에 받은 큰 파일(`gsi/`에 GSI `.7z`와 푼 이미지, `ime/`에 HeliBoard APK, `toolchain/`에 받은 압축본). 위치는 `NPAY_TEMP`로 바꿀 수 있고, 원라인 설치본은 설치를 마치면 프로그램 폴더와 함께 지워요(이름이 `npay-connect`일 때만) |
| `out/` | SDK jar(`out/sdk/`), 산출물 폴더를 정하기 전의 빌드 결과 |
| `.npay-installed` | 원라인 설치 표시. 이 파일이 있고 `.git`이 없어야 자동 삭제해요 |
| 산출물 폴더 | 프로그램 폴더 밖(기본 `~/Documents/npay-connect`, `NPAY_OUTPUT_DIR`). `backups/`에 순정 백업 zip, `builds/`에 ROM 빌드(`system.img`, `manifest.json`, SDK jar) |
| `archived/` | 사용자가 보관한 예전 분석 자료. 건드리지 않아요 |

## 작업 규칙

- **기기 안전:** 기기에 쓰기 전 경고(예/아니요)는 사용자에게 물어 답을 받고, 에이전트가 스스로 '예'라고 답하지 않아요. 스크립트의 `--confirm` 값과 관리자 암호도 마찬가지예요. 단말 화면을 자동 조작하지 않아요. `.agents/skills/npay-device-safety`.
- **문구:** 화면에 보이는 문자열은 `t()`와 `app/locales`로 써요. `.agents/skills/npay-ui-copy`.
- **버전 고정:** 도구는 `app/toolchain.lock`, Python 패키지는 `requirements.txt`에 정확한 버전과 해시로 고정해요. 새 버전은 배포 24시간이 지난 최신 안정판에서 고르고 공식 체크섬과 대조해요.
- **플랫폼:** macOS·Linux·Windows 분기를 같이 고쳐요. Windows는 macOS에서 실행할 수 없으니 코드로 분기를 테스트하고, 실기에서 확인하지 못했으면 그렇다고 적어요.
- **테스트:** `QT_QPA_PLATFORM=offscreen work/mtk-venv/bin/python -m unittest discover -s tests`. 창은 사용자 화면에 띄우지 않아요. `.agents/skills/npay-dev-checks`.
- **ROM 빌드 변경:** `.agents/skills/npay-build-rom`. 같은 입력이면 같은 이미지가 나와야 해요. 이미지에 넣는 설정은 `templates/`의 Jinja 템플릿으로 만들고 없는 변수는 렌더링 오류로 멈춰요(StrictUndefined).
- **개인 정보:** 시리얼, 백업 해시, 세션 로그(ME_ID, SOC_ID, eMMC CID)는 저장소에 넣지 않아요.
- **디스크:** 베이스 GSI(약 3.3GB)와 빌드 결과(약 3.1GB), 푼 백업(약 33GB)은 다 쓰면 지워요.
