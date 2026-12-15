한국어 · [English](README.en.md)

# Npay Connect용 LineageOS 23.2와 Kotlin SDK

## 면책 조항

- **공식 도구가 아니에요.** 개인이 만든 비공식 프로젝트예요. 네이버페이(네이버파이낸셜)나 단말 제조사가 만들거나 승인하지 않았고, 이들에게 지원을 받을 수 없어요. 상표는 기기를 가리키는 데만 써요.
- **허가된 기기에서만 쓰세요.** 직접 소유했거나 소유자에게 개조 허가를 받은 기기에서만 써야 해요. 빌리거나 계약으로 받은 단말은 개조가 금지돼 있을 수 있어요.
- **책임은 전적으로 사용자에게 있어요.** 이 도구는 아무 보증 없이 제공돼요([GPL-3.0](LICENSE) 제15·16조). 기기 고장, 데이터 손실, 결제 기능 상실, 계약이나 법적 문제를 포함해 사용으로 생기는 모든 결과는 사용자가 책임져요.

## 소개

네이버페이 결제 단말 **Npay Connect**(`s1551_public_combo`, MediaTek MT6768/MT6769)를 일반 Android 기기로 다시 쓰는 도구예요. 순정 커널과 vendor HAL은 그대로 두고 A 슬롯에 LineageOS 23.2(Android 16) GSI를 올린 뒤 카드 리더·LED를 다루는 하드웨어 서비스와 Kotlin SDK를 넣어요.

설치 도우미가 순정 상태 백업과 부트로더 언락부터 ROM 빌드, 설치, 부팅 검증까지 안내하고, 멈춘 곳에서 이어 할 수 있어요. 명령 한 줄로 설치하고 따로 깔 것은 없어요.

![설치 도우미](docs/screenshots/main-ko-light.png)

> **먼저 읽어 주세요.** 부트로더 언락과 ROM 설치는 기기의 사용자 데이터를 지우고 결제 단말 기능을 쓸 수 없게 만들어요. 언락 전 eMMC 전체를 백업하지만 결제 키, 보안 칩, 서버 쪽 등록 상태는 백업되지 않아요. 직접 소유한 기기에서, 위험을 이해한 뒤에만 쓰세요. 처음이라면 [입문 안내](docs/general-guides.md)부터 읽어 보세요.

## 주요 기능

| 기능 | 설명 |
| --- | --- |
| 설치 도우미 | 7단계를 차례로 진행하는 창(PySide6). '다음'을 누르면 다음 단계 하나를 진행해요. 진행 중에는 같은 버튼이 '멈춤'이 되고, '이전'은 한 단계 앞으로 돌아가요. 단계 상태, 전체 진행 막대, 진행 중인 단계의 남은 시간, 기기에서 할 일, 명령 출력을 보여 줘요. 한국어·영어 |
| 체크포인트 | 단계와 오래 걸리는 작업이 끝날 때마다 `work/run-state.json`에 남겨요. 창을 다시 열면 이어서 할지 물어요 |
| 터미널(CLI) | `python -m app.cli`. 창이 켜져 있으면 그 세션에 붙어 상태를 보고 질문에 답해요 |
| 순정 백업 | 언락 전 eMMC 전체(약 31GB)와 A 슬롯 복구 파일을 읽어 검증한 뒤 zip(약 4GB)으로 산출물 폴더에 보관해요 |
| ROM 빌드 | GSI에 리더 서비스, SELinux 정책, SDK, 기본값을 넣어요. ext4 이미지를 순수 Python으로 고쳐서 Windows에서도 빌드하고, 같은 입력이면 같은 이미지가 나와요 |
| 빌드 옵션 | Play 서비스 포함 여부, 키보드 언어(HeliBoard 4.2의 107개 언어 중 여러 개), 화면 꺼짐 시간, ADB 허용 |
| 안전장치 | 기기에 쓰기 전에 경고 대화상자(예/아니요, 기본 '아니요')로 확인해요. 시리얼, 백업 해시, bootloader 상태가 맞지 않으면 쓰지 않아요 |
| Kotlin SDK | LED, RF·IC·MSR 진단을 부르는 `npay-hardware-sdk.jar`와 셸 진단기 `npay-hw` |

## 빠른 시작

준비물은 대상 단말, 12V 정격 어댑터, 데이터용 USB-C 케이블, 디스크 여유 공간 약 50GB예요.

**macOS·Linux**

```sh
curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh | sh
```

**Windows 10/11 x64** (PowerShell)

```powershell
irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 | iex
```

실행기는 다음 순서로 진행하고, 질문은 터미널에서 받아요.

1. 코드를 프로그램 폴더(macOS·Linux `~/npay-connect`, Windows `C:\npay-connect`, `NPAY_HOME`으로 변경)에 받아요. 다시 실행하면 `work/`·`out/`은 두고 코드만 바꿔요.
2. 고정한 Python 3.12를 임시 작업 폴더(OS 임시 폴더의 `npay-connect/`, 시작 화면이나 `NPAY_TEMP`로 변경)의 `toolchain/`에 받아 SHA-256을 확인해요.
3. `work/mtk-venv`를 만들고 필요한 패키지를 설치해요.
4. 설치 도우미 창을 터미널 없이 띄워요.

처음 열면 시작 화면에서 언어와 산출물 폴더(기본 `~/Documents/npay-connect`, `NPAY_OUTPUT_DIR`)를 골라요. 순정 백업 zip은 그 아래 `backups/`, ROM 빌드는 `builds/`에 생겨요. 나머지 도구(JDK 21, Kotlin, adb·fastboot, Android SDK, Windows의 WinUSB 드라이버)는 창의 1단계가 확인하고, 물어본 뒤 설치해요.

![시작 화면](docs/screenshots/start-ko-light.png)

설치를 마치고 창을 닫으면 프로그램 폴더와 임시 작업 폴더(도구, 받은 GSI·HeliBoard)를 지워요. 언락 전 원본 백업이 프로그램 폴더 안에 있어서, 산출물 폴더에 순정 백업 zip이 있을 때만 지워요. 저장소를 직접 받아 `./NpayConnect.sh`(Windows `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`)로 실행하면 폴더를 지우지 않아요.

## 설치 흐름

| 단계 | 하는 일 | 기기에 쓰나요 |
| --- | --- | --- |
| 1. 의존성 설치 | 도구, Python 환경, 운영체제 패키지, Android SDK, (Windows) WinUSB 드라이버 | 아니요 |
| 2. 호스트 테스트 | Python, C++ 프로토콜, Kotlin SDK 테스트 | 아니요 |
| 3. 언락 전 백업 | Preloader에서 BROM·DA로 내려가 eMMC 전체를 읽고(약 80분) SHA256SUMS를 남겨요 | 아니요 |
| 4. 부트로더 언락 | seccfg에 언락 상태를 쓰고 bootloader에서 `unlocked=yes`를 확인해요. 이미 언락된 기기는 건너뛰어요 | **예** |
| 5. 순정 백업 | 순정 A 슬롯 복구 파일을 만들고 세션을 `backups/npay-connect-<시리얼>.zip`으로 묶어 다시 읽어 검증해요 | 아니요 |
| 6. ROM 빌드 | 빌드 옵션을 고르고 베이스 GSI를 받아 `builds/` 아래에 `system.img`를 만들어요 | 아니요 |
| 7. ROM 설치 | 백업·이미지 해시를 확인하고 A 슬롯에 기록한 뒤 부팅을 검증해요 | **예** |

각 단계는 이미 끝난 일을 알아보고 건너뛰어요. 기기에 쓰는 동안에는 멈출 수 없어요. 원리와 손으로 하는 방법은 [작동 원리](docs/how-it-works.md)에 있어요.

## ROM 빌드 옵션

![빌드 옵션](docs/screenshots/options-ko-light.png)

| 옵션 | 선택지 | 기본값 |
| --- | --- | --- |
| LineageOS 버전 | 23.2 (Android 16) / 22.2 (Android 15, 이전 버전) | 23.2 |
| Play 서비스 | GAPPS (포함) / VANILLA (미포함) | GAPPS |
| 키보드 언어 | HeliBoard 4.2가 지원하는 언어 중 여러 개. 목록에서 맨 앞 언어가 처음 켜져요 | 한국어, 영어(미국) |
| 화면 꺼짐 시간 | 기본값(Android 기본 1분) / 1분 / 10분 / 15분 / 30분 / 1시간 / 6시간 / 없음 | 없음 |
| ADB 허용 | 설치 뒤 첫 부팅에만 / 계속 / 끄기 | 끄기 |
| 시스템 언어 | 한국어 / 영어 | 한국어 |
| 초기 설정 | 그대로 / 건너뛰기(오프라인, 보고·수집 끔) | 그대로 |

> ADB가 켜져 있으면 USB-C에 케이블을 꽂은 누구나 승인 없이 root 셸을 얻어요. ADB를 켜는 부팅에는 USB-C를 PC 연결 모드로 바꿔 유선으로만 연결되고, 무선(5555)은 열지 않아요. '계속'을 고르면 경고로 한 번 더 확인해요. 기본값 '끄기'면 설치 뒤 자동 부팅 검증을 건너뛰고 손으로 확인하는 방법을 알려 줘요.

손으로 빌드할 때는 `python app/scripts/build_rom.py --help`를 보세요.

## 터미널에서 쓰기

창 없이 터미널에서 진행하거나, 켜져 있는 창 세션을 터미널에서 다룰 수 있어요. 에이전트 자동화에도 써요. 프로그램 폴더에서 실행해요.

```sh
PY=work/mtk-venv/bin/python        # Windows: work\mtk-venv\Scripts\python.exe
$PY -m app.cli status              # 단계 상태와 남은 예상 시간
$PY -m app.cli attach              # 켜진 창의 기록을 따라가며 질문에 답해요
$PY -m app.cli from build          # 그 단계부터 (setup test dump unlock backup build install)
$PY -m app.cli --lang en status    # 영어로
$PY -m app.cli install_rom probe --serial "$SERIAL"   # app/scripts의 스크립트를 직접
```

창이 켜져 있으면 진행 명령은 그 세션으로 가고 터미널에서 흐름을 따로 시작하지 않아요. 스크립트를 직접 실행해 기기에 쓸 때는 `--confirm "RESTORE-A:$SERIAL"`처럼 확인 값을 직접 넘겨야 해요.

## 현재 상태

| 항목 | 상태 |
| --- | --- |
| 실기기 | 2026-12-09에 한 대를 언락하고 22.2 Google 서비스판을 A 슬롯에 설치해 부팅을 확인했어요(`verify-boot` 통과, Android 15, enforcing, 리더 서비스 실행, Google 패키지 3개). 2026-12-14~15에는 23.2 Google 서비스판을 설치해 부팅, USB ADB, 부팅 스크립트를 확인했어요. 부팅 때 Orange State 경고가 떠요 |
| 카드 리더 | `npay-hw identity`가 `NC1-KIS 0010`을, KICC 기기에서는 `NC1-KIC 0012`를 돌려줘요. 카드 없이 돌린 `rf`·`ic`·`msr` 뒤에는 매번 정상 모드로 돌아왔어요. **실제 카드를 읽는 시험은 아직 안 했어요** |
| LED | MSR 파랑, IC 초록 점등을 확인했어요 |
| macOS (arm64) | 실행기, 설치 도우미, CLI 세션, 호스트 테스트 148개, 실제 GSI로 한 빌드 대조를 확인했어요. 기기 단계(언락·설치)는 지금 실행기로 실기기에서 다시 돌려 보지 않았어요 |
| Windows | 코드만 있고 **실제 Windows에서 실행해 보지 않았어요**(실행기, WinUSB 드라이버, Preloader USB 경로) |
| Linux | 확인하지 않았어요 |

남은 일은 실제 카드(RF 태그, IC 카드, 자기띠) 시험, Windows·Linux 실기 확인, 더 새 보안 패치 베이스로 옮기기예요. 지금까지의 시도와 결정은 [시행착오 기록](docs/trial-and-error.md)에 있어요.

## Kotlin SDK

```sh
python app/scripts/build_sdk.py     # out/sdk/npay-hardware-sdk-<버전>.jar, -sources.jar
```

앱의 `libs/`에 jar를 넣고 `implementation(files("libs/npay-hardware-sdk-2.0.0.jar"))`를 추가해요. 기기의 앱이면 누구나 리더 소켓을 열 수 있어요(SDK 샌드박스·격리 프로세스는 제외). 응답은 카드 내용이 아니라 종류·길이 같은 요약뿐이지만, 다른 앱이 LED를 바꾸거나 리더를 붙잡아(`BUSY`) 결제 앱을 방해할 수는 있어요. SDK 2.0.0부터 신원 응답에 모델이 실려서, 1.0.0 jar를 넣은 앱은 새 ROM에서 신원을 잘못 읽어요. 기기 셸에서는 내장 `npay-hw`로 같은 SDK를 불러요.

```kotlin
import kr.npay.connect.LedZone
import kr.npay.connect.NpayHardware

// 앱의 IO worker에서 호출해요
val hw = NpayHardware()
val module = hw.verifyModule()       // 예: "NC1-KIS 0010", "NC1-KIC 0012"
hw.setLed(LedZone.IC, red = 0, green = 255, blue = 0, brightness = 128)
val type = hw.detectRfType()         // RF 검사 위치에 태그를 대고 있어요
val length = hw.readAtrLength()      // 시험용 IC 카드를 꽂아요
val tracks = hw.readTrackLengths()   // 호출 뒤 5초 안에 시험용 자기띠 카드를 긁어요
hw.setLed(LedZone.IC, 0, 0, 0)
```

SDK는 동기 호출이고 통신이나 진단에 실패하면 `IOException`을 던져요. `ReaderException.reason`으로 신원 불일치, 프레임 오류, 시간 초과, 복귀 실패, 사용 중을 구분해요.

```sh
adb -s "$SERIAL" shell npay-hw led MSR 255 0 0 128
adb -s "$SERIAL" shell npay-hw rf      # ic, msr, recover, identity
```

## 복구

설치 중에 쓰기가 실패하면 먼저 기기 모드를 확인하세요. fastbootd에 있으면 `fastboot -s "$SERIAL" reboot bootloader`로 돌아와요. 아래 명령은 A 슬롯의 순정 system과 vbmeta를 되돌려요. 창에서는 7단계의 `restore`가 같은 일을 해요.

```sh
$PY -m app.cli install_rom restore --serial "$SERIAL" --backups <세션 폴더> --confirm "RESTORE-A:$SERIAL"
```

증상별 해결 방법은 [문제 해결](docs/troubleshooting.md)에 있어요.

## 문서

| 문서 | 내용 |
| --- | --- |
| [입문 안내](docs/general-guides.md) | 처음 쓰는 사람을 위한 개념, 준비물, 따라 하기 |
| [작동 원리](docs/how-it-works.md) | 단계별 원리와 실행기 없이 손으로 하는 방법 |
| [문제 해결](docs/troubleshooting.md) | 증상 → 원인 → 해결 |
| [시행착오 기록](docs/trial-and-error.md) | 설계·검증 근거, 실패한 시도, 아직 확인하지 못한 것 |
| [AGENTS.md](AGENTS.md) | 소스 코드와 문서 구조, 기여·에이전트 작업 규칙 |

## 개발

```sh
QT_QPA_PLATFORM=offscreen work/mtk-venv/bin/python -m unittest discover -s tests
```

도구 버전은 `app/toolchain.lock`(URL과 SHA-256), Python 패키지는 `requirements.txt`에 정확히 고정해요. 화면 문구는 `app/locales/<언어>/<화면>.json`에 두고 키는 `<화면명>.<문구>[.<추가상황>]` 형식으로 써요. 에이전트용 작업 안내는 `.agents/skills/`에 있어요(`.claude/skills`가 이 폴더를 가리켜요).

## 함께 쓰는 것과 라이선스

Copyright (C) 2026 nabi-chan. 이 저장소의 코드와 문서는 [GNU GPL 3.0 이후 버전](LICENSE)(GPL-3.0-or-later)으로 배포해요. 고쳐서 다시 배포할 때는 같은 라이선스로 소스를 함께 공개해야 해요. 아래 함께 쓰는 소프트웨어에는 각자의 라이선스가 적용돼요.

- [mtkclient](https://github.com/bkerler/mtkclient)(GPL-3.0): BROM·DA 접근. `requirements.txt`에 커밋으로 고정해요.
- [LineageOS GSI](https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/Android%2016/) (MisterZtr): 베이스 이미지예요. 기본은 23.2(Android 16)이고 22.2(Android 15)도 고를 수 있어요. 저장소에 넣지 않고 빌드 때 받아요.
- [HeliBoard 4.2](https://github.com/Helium314/HeliBoard)(GPL-3.0): 한국어를 포함한 키보드예요. APK는 빌드 때 받아요.
- Windows WinUSB 도우미 `wdi-simple.exe`: [libwdi](https://github.com/pbatard/libwdi) 1.5.1(LGPL-3.0) 빌드로, [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool)에 있는 것을 고정 커밋과 SHA-256으로 받아요. Authenticode 서명이 없어요.
- Windows 지원은 [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool)의 USB 모드와 Preloader 처리 방식을 참고했어요.
