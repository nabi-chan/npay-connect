---
name: npay-dev-checks
description: Npay Connect 저장소의 코드를 고친 뒤 테스트를 돌리거나, 개발 환경(Python venv, OS 임시 폴더 npay-connect/toolchain의 도구)을 준비하거나, 창(GUI)을 화면 없이 확인할 때 써요.
---

# 개발 환경과 확인

## 환경

- 도구는 `app/toolchain.lock`에 고정한 URL·SHA-256으로 임시 작업 폴더(기본 OS 임시 폴더의 `npay-connect/`, 시작 화면의 도구·다운로드 폴더나 `NPAY_TEMP`로 변경)의 `toolchain/`에 받아요(Python 3.12, Temurin JDK 21, Kotlin 2.1.21, platform-tools 37.0.3, Android cmdline-tools, Windows의 wdi-simple·llvm-mingw). 버전을 올릴 때는 배포 24시간이 지난 최신 안정판을 고르고 공식 체크섬과 대조한 SHA-256을 적어요.
- Python 패키지는 `requirements.txt`에 정확한 버전으로 고정해요. mtkclient는 커밋으로 고정해요.
- 저장소에서 실행기(`./NpayConnect.sh`, `NpayConnect.ps1`)를 돌리면 Python을 받고 `work/mtk-venv`를 만들어요. 나머지 도구는 1단계(setup)가 받아요. 저장소(`.git`이 있는 폴더)에서는 설치 모드와 프로그램 폴더 자동 삭제가 일어나지 않아요.
- 실행기 설치 모드는 `NPAY_ARCHIVE_URL`(file:// 가능)과 `NPAY_HOME`을 임시 폴더로, `NPAY_SKIP_SETUP=1`을 줘서 시험해요(`tests/test_launcher.py`).

## 테스트

```sh
QT_QPA_PLATFORM=offscreen work/mtk-venv/bin/python -m unittest discover -s tests
```

- PySide6가 없는 Python으로 돌리면 창 테스트는 건너뛰어요. 끝낼 때는 venv로 돌려 건너뜀 없이 통과하는지 봐요.
- `tests/test_ext4img.py`는 e2fsprogs(mke2fs, debugfs, e2fsck)가 있으면 실제 이미지로 확인해요.
- 2단계(test)는 이 밖에 C++ 프로토콜 테스트(`tests/protocol_test.cpp`)와 Kotlin SDK 테스트(`tests/SdkTest.kt`)도 돌려요: `python -m app.cli test`.

## 창 확인

- 사용자 화면에 창을 띄우지 않아요. `QT_QPA_PLATFORM=offscreen`으로 띄우고 `widget.grab().save(...)`로 찍어서 확인해요.
- 실행기를 시험할 때도 `QT_QPA_PLATFORM=offscreen`을 넘기고 띄운 창 프로세스는 끝나면 종료해요(SIGTERM이면 세션 파일도 지워져요).
- 프로젝트 안 작업용 임시 파일은 `temp.local/` 아래 자기 하위 폴더에 두고, 끝나면 그 하위 폴더만 지워요. 도구와 받은 GSI·HeliBoard는 임시 작업 폴더의 `toolchain/`, `downloads/`에 있어요.

## Windows

- Windows 경로(PowerShell 실행기, WinUSB 드라이버, `.bat` 도구, 콘솔 창 숨김)는 macOS에서 실행할 수 없어요. 코드로 분기를 테스트하고 실기 확인을 하지 못했으면 그렇게 보고해요.
- `.ps1`은 ASCII만 쓰고 CRLF로 저장해요. `irm | iex`는 BOM을 지우지 않고, PowerShell 5.1의 `-File`은 BOM 없는 UTF-8을 ANSI로 읽어서예요. 한글 문구는 base64로 넣고 `K` 함수로 풀어요(`tests/test_launcher.py`가 확인해요).
