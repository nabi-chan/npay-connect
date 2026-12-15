한국어 · [English](how-it-works.en.md)

# Npay Connect에 LineageOS 23.2 올리기: 작동 원리와 손으로 하는 방법

설치 도우미가 진행하는 7단계(의존성 설치 → 호스트 테스트 → 언락 전 백업 → 부트로더 언락 → 순정 백업 → ROM 빌드 → ROM 설치)의 원리와, 실행기 없이 손으로 하는 방법이에요. 설치 도우미로 진행한다면 [README](../README.md)의 빠른 시작만 따르면 돼요.

단계마다 **원리**, 스크립트의 **핵심 코드**, 직접 실행할 **명령**, 코드에 넣지 않은 확인인 **반드시 확인할 것**을 적어요. 코드 블록은 `app/scripts/`의 스크립트를 줄인 읽기용 발췌이고, 실행은 스크립트(`python app/scripts/<이름>.py`)로 해요. **각 단계의 "반드시 확인할 것"을 모두 통과한 뒤에 다음으로 넘어가세요.** 판단 근거와 실패한 시도는 [시행착오 기록](trial-and-error.md)에 있어요.

빌드 재료는 `templates/`(카드 리더 서비스 C++ 소스, SELinux 정책, init 설정, 부팅 뒤 기본값 스크립트. 일부는 Jinja 템플릿)와 `sdk/`(Kotlin SDK와 진단 CLI)예요. 모든 명령은 프로그램 폴더(원라인 설치면 `~/npay-connect`, 저장소를 받았으면 그 폴더)에서 실행해요.

## 먼저 읽을 것

### 대상 기기

이 과정은 **한 가지 보드**를 대상으로 만들었어요. 다른 기기에 쓰면 부팅하지 못하는 상태가 될 수 있어요.

| 항목 | 값 |
| --- | --- |
| 모델 | Npay connect 1 (본체 라벨 인증번호 `R-R-Npay-NPC0108`, 제조사 하나시스) |
| SoC | MediaTek MT6768/MT6769 |
| fastboot product | bootloader `s1551_public_combo`, fastbootd `Npay_connect` |
| 저장장치 | eMMC 32GB (USER 31,272,730,624바이트, boot1·boot2 각 4,194,304바이트) |
| 전원 | 본체 배터리 없음. 12V 정격 어댑터로만 동작. 볼륨 버튼 없음 |

시작 전에 본체 라벨로 모델을 확인하세요. 이후 단계에서도 `fastboot getvar product`가 `s1551_public_combo`가 아니면 멈춰요.

### 위험과 책임

- 결제 단말이에요. 본인 소유가 아닌 단말(대여·리스·가맹 계약에 묶인 단말)에는 하지 마세요. 진행하면 순정 결제 앱과 서비스는 쓸 수 없게 돼요.
- 언락은 기기의 보안 설정(seccfg)을 바꿔요. 언락 뒤 순정 사용자 데이터는 읽지 못할 수 있어요.
- 설치 뒤에는 **다시 잠그지 마세요.** 부팅 검증을 끈 상태로 서명되지 않은 시스템을 올리므로, 잠그면 부팅하지 못할 가능성이 높아요.
- 언락 상태에서는 부팅할 때마다 Orange State 경고 화면이 잠깐 뜨지만 정상이에요.
- 순정으로 돌아갈 수 있는 사본은 이 과정에서 만드는 백업 하나뿐이에요. 잃어버리면 되돌릴 방법이 없어요.

### 알아 두면 좋은 개념

| 개념 | 이 과정에서의 의미 |
| --- | --- |
| **BROM** | SoC 안의 읽기 전용 부트 코드. 전원이 들어오면 가장 먼저 실행돼요. USB에 `0E8D:0003`으로 보여요. 저장장치를 직접 읽고 쓰는 경로가 여기서 열려요. |
| **Preloader** | eMMC에 있는 첫 번째 부트로더. DRAM을 초기화하고 다음 단계를 띄워요. 전원을 넣으면 USB에 `0E8D:2000` 직렬 포트로 잠깐 보여요. |
| **DA (Download Agent)** | BROM이나 Preloader에 올려 eMMC를 읽고 쓰게 하는 작은 프로그램. [mtkclient](https://github.com/bkerler/mtkclient)에 포함된 `MTK_DA_V5.bin`을 써요. |
| **kamakiri** | BROM의 보안 검사를 우회하는 공개 기법. mtkclient가 구현해요. |
| **seccfg** | 부트로더 잠금 상태를 담은 작은 파티션. lock state 1이 잠김, 3이 언락이에요. 언락 단계에서 기기에 쓰는 유일한 곳이에요. |
| **GPT** | eMMC USER 영역의 파티션 표. 앞쪽(LBA 1)과 맨 끝에 한 벌씩 있고 CRC로 보호돼요. |
| **LK, bootloader fastboot** | Preloader 다음의 부트로더. `fastboot` 명령에 응답하고 `getvar unlocked` 등으로 상태를 알려 줘요(`is-userspace=no`). |
| **fastbootd** | Android 쪽에서 도는 fastboot(`is-userspace=yes`). 동적 파티션(`system_a` 등)은 여기서만 크기를 바꾸고 쓸 수 있어요. |
| **A/B 슬롯** | 파티션이 `_a`, `_b` 두 벌 있어요. 이 기기는 A 슬롯으로 부팅하고 B 슬롯은 비어 있어요. 이 과정은 A 슬롯만 바꿔요. |
| **super, LP 메타데이터** | `system_a`, `vendor_a` 같은 파티션은 실제 파티션이 아니라 `super` 안에 LP 메타데이터로 정의된 논리 파티션이에요. 메타데이터는 각 파티션을 super 안의 구간(extent) 목록으로 적고, 이 기기는 A 슬롯 파티션을 `main_a` 그룹으로 묶어요. |
| **GSI** | 여러 기기에서 부팅하도록 만든 범용 system 이미지. 커널과 vendor(하드웨어 드라이버)는 순정 것을 그대로 두고 `system_a`만 바꿔요. |
| **AVB, vbmeta** | 부팅 때 각 파티션이 서명된 그대로인지 검사하는 장치. 바꾼 system을 부팅하려면 vbmeta에 검증 해제 플래그를 넣어요. |
| **SELinux 정책** | Android의 강제 접근 제어. 카드 리더 서비스가 UART와 LED에 접근하도록 규칙(CIL)을 system 정책에 덧붙여요. |
| **ext4** | GSI의 system 이미지 형식. 블록 그룹마다 블록·아이노드 비트맵과 아이노드 표가 있고, 파일 내용은 extent로, 이름은 디렉터리 항목으로, SELinux 라벨은 확장 속성(xattr)으로 적혀요. 6단계에서 이 구조를 직접 고쳐요. |

### 전체 흐름

```mermaid
flowchart TD
    S1[1. 의존성 설치<br>호스트만] --> S2[2. 호스트 테스트<br>호스트만]
    S2 --> S3[3. 언락 전 백업<br>읽기만, 약 80분]
    S3 --> S4[4. 부트로더 언락<br>seccfg에 쓰기]
    S4 --> S5[5. 순정 백업<br>복구 파일과 zip]
    S5 --> S6[6. ROM 빌드<br>호스트만]
    S6 --> S7[7. ROM 설치<br>system_a, vbmeta_a, userdata<br>부팅 검증]
```

| 단계 | 기기 상태 | 기기에 쓰는 것 | 걸리는 시간 |
| --- | --- | --- | --- |
| 1. 의존성 설치 | 필요 없음 | 없음 | 30분~1시간 (다운로드 약 5GB) |
| 2. 호스트 테스트 | 필요 없음 | 없음 | 몇 분 |
| 3. 언락 전 백업 | Preloader → BROM | 없음 | 약 80분 |
| 4. 부트로더 언락 | Preloader → BROM, 확인은 bootloader | seccfg | 1분 + 확인 |
| 5. 순정 백업 | 시리얼을 모를 때만 bootloader | 없음 | 10~20분 |
| 6. ROM 빌드 | 필요 없음 | 없음 | 5분 안팎 |
| 7. ROM 설치 | bootloader ↔ fastbootd, 검증은 Android | system_a, vbmeta_a, (처음이면) userdata | 10분 안팎 + 초기 설정 |

설치 도우미도 같은 순서로 진행하고, 단계와 오래 걸리는 작업이 끝날 때마다 `work/run-state.json`에 체크포인트를 남겨요. 창의 '다음'은 체크포인트의 다음 단계 하나만 진행해요. 손으로 할 때는 어디까지 했는지 직접 기록해 두세요.

설치 도우미는 처음 열 때 시작 화면에서 언어와 산출물 폴더(기본 `~/Documents/npay-connect`, 환경 변수 `NPAY_OUTPUT_DIR`)를 골라요. 시작 화면을 거치지 않았으면(CLI 등) 흐름이 시작할 때 산출물 폴더를 한 번 물어요. 순정 백업 zip은 그 아래 `backups/`, ROM 빌드는 `builds/`에 둬요. 프로그램 폴더 안은 고를 수 없어요. 원라인 설치본(`.npay-installed`가 있고 `.git`이 없는 폴더)은 흐름이 끝난 뒤 창을 닫을 때(CLI는 프로세스가 끝날 때) 프로그램 폴더와 임시 작업 폴더를 지워요. 임시 작업 폴더는 이름이 `npay-connect`일 때만 지워요. 세션 폴더(언락 전 원본 백업)는 기본으로 산출물 폴더의 `sessions/`에 두지만 프로그램 폴더 안을 고를 수도 있으므로, 산출물 폴더에 순정 백업 zip이 있을 때만 지우고 없으면 남겨 두고 알려요.

## 준비물

### 하드웨어

- 대상 단말과 12V 정격 어댑터. 과정 내내 어댑터를 여러 번 뽑았다 꽂아요.
- 데이터 전송이 되는 USB-C 케이블. 단말과 호스트를 계속 연결해 둬요.
- 호스트 컴퓨터. macOS arm64에서 확인했고, Windows 10/11 x64(WSL 없이 네이티브)와 Linux는 확인하지 않았어요([확인한 범위](#확인한-범위-2026-12-13)).
- 첫 부팅 뒤 단말과 호스트가 함께 연결할 Wi-Fi.

### 디스크 공간

| 용도 | 크기 |
| --- | --- |
| 언락 전 eMMC 백업(세션 폴더, 산출물 폴더의 `sessions/`) | 약 33GB |
| 백업 zip(산출물 폴더 `backups/`) | 약 4GB (eMMC 대부분이 0이라 크게 줄어들어요) |
| GSI 아카이브와 푼 이미지(OS 임시 폴더의 `npay-connect/downloads/gsi/`) | 1GB + 3.3GB |
| 이미지 작업 공간과 결과(산출물 폴더 `builds/`) | 약 7GB |
| Python 환경(`work/mtk-venv`) | 약 1.3GB |
| 도구와 Android SDK·NDK(OS 임시 폴더의 `npay-connect/toolchain`) | 약 3GB |

넉넉히 **50GB**를 비워 두세요.

### 소프트웨어 버전

도구의 다운로드 주소와 SHA-256은 [`app/toolchain.lock`](../app/toolchain.lock)에, Python 패키지는 [`requirements.txt`](../requirements.txt)에 고정돼 있어요.

| 도구 | 버전 | 쓰는 곳 |
| --- | --- | --- |
| Python | 3.12.16 ([python-build-standalone](https://github.com/astral-sh/python-build-standalone) 20261211) | 실행기, 모든 스크립트 |
| mtkclient | 커밋 `f591dcffa90684ea6e6973c373dd06a8a0a5c640` (2.1.4) | 언락 전 백업과 언락 |
| pyusb | 1.3.1 | mtkclient, Windows의 Preloader USB 경로 |
| pyserial | 3.5 | macOS·Linux의 Preloader 직렬 포트 |
| py7zr | 1.1.4 | GSI 아카이브(.7z) 풀기 |
| Jinja2 | 3.1.6 (MarkupSafe 3.0.4) | `templates/`의 이미지 파일을 빌드 옵션으로 렌더링 |
| PySide6 | 6.12.1 | 설치 도우미 창 |
| libusb | 1.0 | mtkclient의 USB 통신 (Windows는 mtkclient에 든 DLL) |
| Android platform-tools | 37.0.3 | `adb`, `fastboot` |
| Eclipse Temurin JDK | 21.0.13.1+2 | kotlinc, d8, sdkmanager |
| Kotlin 컴파일러 | 2.1.21 | SDK와 진단 CLI |
| Android cmdline-tools | 13114758 | `sdkmanager` |
| Android SDK Platform | 35 (`android.jar`) | 컴파일 대상 API |
| Android Build Tools | 36.1.0 (`d8`, `aapt2`) | DEX 변환, Google APK 확인 |
| Android NDK | r27c (27.2.12479018) | 카드 리더 서비스(arm64) |
| e2fsprogs | `e2fsck` | 빌드 결과 검사 (macOS·Linux) |
| C++ 컴파일러 | `c++` (Windows는 llvm-mingw 20261202) | 카드 코덱 테스트 |
| wdi-simple | libwdi 1.5.1 | Windows WinUSB 드라이버 설치 |

ext4는 `app/scripts/ext4img.py`가, .7z는 py7zr가 다뤄서 `debugfs`와 7-Zip은 필요 없어요.

## 1. 의존성 설치

### 원리

도구는 운영체제의 패키지 관리자에 기대지 않고, 고정한 주소에서 받아 SHA-256을 대조한 뒤 OS 임시 폴더(macOS·Linux `$TMPDIR` 또는 `/tmp`, Windows `%TEMP%`)의 `npay-connect/toolchain/<이름>/<버전>/`에 풀어요. 어느 컴퓨터에서나 같은 버전을 쓰고, OS가 임시 폴더를 비우면 다시 받아요. `work/`는 git이 무시해요.

이 `npay-connect/`를 임시 작업 폴더라고 불러요. 도구는 `toolchain/`, 받은 큰 파일은 `downloads/`(`gsi/`에 GSI `.7z`와 푼 이미지, `ime/`에 HeliBoard APK, `toolchain/`에 받은 압축본)에 둬요. 위치는 환경 변수 `NPAY_TEMP` → 시작 화면에서 고른 폴더(`work/temp-root` 둘째 줄이 `chosen`, 비어 있어도 씀) → 기억해 둔 위치(`work/temp-root`, 그 폴더에 파일이 남아 있을 때) → OS 임시 폴더 순서로 정해요. 실행기(`NpayConnect.sh`, `NpayConnect.ps1`)와 `app/toolchain.py`가 같은 규칙을 쓰고, 다시 쓸 때 `chosen` 표시를 지우지 않아요. 고른 폴더는 원라인 설치본의 자동 삭제에서 빠져요. 처음 쓴 위치를 기억해 두므로 OS 임시 폴더 위치가 바뀌어도 받아 둔 파일을 계속 써요.

`app/toolchain.lock`은 한 줄에 `이름 버전 플랫폼 URL SHA256`을 적은 파일이에요. 플랫폼은 `macos-arm64`, `macos-x64`, `linux-x64`, `windows-x64` 네 가지이고, 실행기와 `app/toolchain.py`가 같은 파일을 읽어요. 임시 폴더에 푼 뒤 최상위 폴더 하나를 벗겨 내 이름을 바꾸고, 받은 파일의 SHA-256을 `.sha256`으로 남겨요. 이 표시가 있어야 설치된 것으로 봐요.

운영체제에 붙는 것(macOS·Linux의 libusb, e2fsprogs, C++ 컴파일러, Windows의 WinUSB 드라이버)만 따로 설치해요. Windows의 C++ 컴파일러는 운영체제에 붙지 않는 llvm-mingw라 다른 도구처럼 고정 파일로 받아요.

### 실행기로 준비하기

가장 쉬운 방법은 실행기를 한 번 돌리는 거예요. 준비가 끝나면 설치 도우미 창이 뜨는데, 창은 닫고 이 문서대로 진행해도 돼요.

```sh
curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh | sh       # macOS·Linux
```

```powershell
irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 | iex           # Windows
```

실행기가 하는 일은 이게 전부예요.

0. 원라인으로 실행하면 main 브랜치 압축본을 받아 `~/npay-connect`(Windows는 `C:\npay-connect`, 환경 변수 `NPAY_HOME`로 변경)에 풀고, 표시 파일 `.npay-installed`를 남긴 뒤 그곳의 실행기를 이어서 실행해요. 다시 실행하면 `work/`, `out/`은 두고 코드만 바꿔요. 그 폴더에 `.git`이 있거나 관계없는 파일이 있으면 멈춰요.
1. `app/toolchain.lock`의 `python` 줄에서 이 플랫폼의 Python 3.12.16을 받아 SHA-256을 확인하고 OS 임시 폴더의 `npay-connect/toolchain/python/3.12.16/`에 풀어요(임시 폴더에 설치할지 먼저 물어봐요).
2. 그 Python으로 `work/mtk-venv`를 만들고 `requirements.txt`를 설치해요(약 1.3GB, 먼저 물어봐요).
3. 창(GUI)을 터미널 없이 백그라운드로 띄워요. 기록은 `work/gui.log`(Windows는 `work\gui.err.log`도)에 남아요. 창이 이미 켜져 있으면 새로 띄우지 않아요.

질문은 터미널(`/dev/tty`)에서 받아요. `NPAY_YES=1`이면 모두 예로 답하고, `NPAY_NO_GUI=1`이면 Python 환경까지만 준비하고, `NPAY_LANG=ko|en`으로 언어를 정해요. 저장소를 직접 받았다면 그 폴더에서 `./NpayConnect.sh`(Windows는 `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`)를 실행해요. 이때는 0번을 건너뛰고, 설치를 마쳐도 폴더를 지우지 않아요.

나머지 도구는 1단계(의존성 설치)가 받아요. 창 없이 터미널에서 할 수도 있어요.

```sh
work/mtk-venv/bin/python -m app.cli setup     # Windows: work\mtk-venv\Scripts\python.exe -m app.cli setup
```

`setup`은 빠진 것을 보여 주고 하나씩 물어본 뒤 설치해요. 도구(JDK, Kotlin, platform-tools) → Python 환경 → libusb → e2fsprogs → C++ 컴파일러 → Android SDK → (Windows) WinUSB 드라이버 순서예요.

### 손으로 받기

실행기 없이 하려면 `app/toolchain.lock`의 값으로 직접 받아요. 아래는 macOS·Linux 셸 기준이에요. 받은 뒤 `.sha256` 표시를 남기면 설치 도우미도 같은 도구를 설치된 것으로 알아봐요.

```sh
PLATFORM=macos-arm64          # macos-x64, linux-x64
TC="${TMPDIR:-/tmp}/npay-connect/toolchain"
mkdir -p "$TC/.downloads"
for name in python java kotlin platform-tools; do
  set -- $(awk -v n="$name" -v p="$PLATFORM" '$1 == n && $3 == p { print $2, $4, $5 }' app/toolchain.lock)
  version=$1 url=$2 sha=$3
  file="$TC/.downloads/$(basename "$url")"
  curl -fL -o "$file" "$url"
  [ "$(shasum -a 256 "$file" | cut -d' ' -f1)" = "$sha" ] || { echo "SHA-256 불일치: $name"; break; }  # Linux는 sha256sum
  tmp="$TC/$name/.tmp" && rm -rf "$tmp" && mkdir -p "$tmp"
  case $url in *.zip) unzip -q "$file" -d "$tmp" ;; *) tar -xzf "$file" -C "$tmp" ;; esac
  rm -rf "$TC/$name/$version" && mv "$tmp"/* "$TC/$name/$version" && rmdir "$tmp"   # 최상위 폴더 하나를 벗겨 내요
  echo "$sha" > "$TC/$name/$version/.sha256" && rm "$file"
done
```

macOS arm64에서 받는 파일과 해시예요. 다른 플랫폼의 주소와 해시는 `app/toolchain.lock`에서 같은 이름의 줄을 보세요.

| 이름 | 버전 | 주소 (macOS arm64) | SHA-256 |
| --- | --- | --- | --- |
| python | 3.12.16 | `https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.12.16%2B20261211-aarch64-apple-darwin-install_only.tar.gz` | `d23c2f686408b109ed02e3ad3aa23cbd7dcc2da2cc98b52a7992f1b368a74d97` |
| java | 21.0.13.1+2 | `https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_aarch64_mac_hotspot_21.0.13.1_2.tar.gz` | `48067f2b7c958ed104a9d8a5749be7d25220b0a356b4d2d1bcfaab3e16ad0b14` |
| kotlin | 2.1.21 | `https://github.com/JetBrains/kotlin/releases/download/v2.1.21/kotlin-compiler-2.1.21.zip` | `1ba08a8b45da99339a0601134cc037b54cf85e9bc0edbe76dcbd27c2d684a977` |
| platform-tools | 37.0.3 | `https://dl.google.com/android/repository/platform-tools_r37.0.3-darwin.zip` | `df21339b9371fef9b19264404338dc686f59a88a1dce634b963da344909001d6` |
| cmdline-tools | 13114758 | `https://dl.google.com/android/repository/commandlinetools-mac-13114758_latest.zip` | `5673201e6f3869f418eeed3b5cb6c4be7401502bd0aae1b12a29d164d647a54e` |

Python 환경과 Android SDK는 받은 도구로 만들어요. SDK 구성요소는 `sdkmanager`가 받고, 라이선스 동의를 물어요.

```sh
"$TC/python/3.12.16/bin/python3" -m venv work/mtk-venv
work/mtk-venv/bin/python -m pip install -r requirements.txt
work/mtk-venv/bin/python -c "import mtkclient, serial, py7zr, jinja2, usb.backend.libusb1 as b; assert b.get_backend(); print('ok')"

set -- $(awk -v p="$PLATFORM" '$1 == "cmdline-tools" && $3 == p { print $4, $5 }' app/toolchain.lock)
curl -fL -o "$TC/.downloads/cmdline-tools.zip" "$1"
[ "$(shasum -a 256 "$TC/.downloads/cmdline-tools.zip" | cut -d' ' -f1)" = "$2" ] && echo "SHA-256 확인"
unzip -q "$TC/.downloads/cmdline-tools.zip" -d "$TC/.cmdline-tools"
mkdir -p "$TC/android-sdk/cmdline-tools" && mv "$TC/.cmdline-tools/cmdline-tools" "$TC/android-sdk/cmdline-tools/latest"
rm -r "$TC/.cmdline-tools" "$TC/.downloads/cmdline-tools.zip"
JAVA_HOME="$TC/java/21.0.13.1+2/Contents/Home" \
  "$TC/android-sdk/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$TC/android-sdk" \
  --install "platforms;android-35" "build-tools;36.1.0" "ndk;27.2.12479018"     # Linux의 JAVA_HOME은 .../21.0.13.1+2
```

세 번째 줄이 `ok`를 출력하지 않으면 libusb를 찾지 못한 거예요.

### 운영체제 구성요소 (macOS·Linux)

| 구성요소 | macOS | Linux (apt) | 쓰는 곳 |
| --- | --- | --- | --- |
| libusb | `brew install libusb` | `apt-get install libusb-1.0-0` | 3·4단계의 USB 통신 |
| e2fsprogs | `brew install e2fsprogs` | `apt-get install e2fsprogs` | 6단계의 `e2fsck -fn` 검사 |
| C++ 컴파일러 | `xcode-select --install` | `apt-get install g++` | 2단계의 카드 코덱 테스트 |

Homebrew는 `e2fsck`를 PATH 밖(`$(brew --prefix e2fsprogs)/sbin`)에 둬요. 설치 도우미와 `python -m app.cli`는 그 폴더를 알아서 찾지만, 손으로 할 때는 아래 셸 변수에서 PATH에 넣어요.

### Windows 준비

Windows에서는 WSL 없이 네이티브로 돌도록 만들었어요. 아래 내용은 **코드로만 있고 실제 Windows에서 실행해 보지 못했어요.**

- **실행기**: 원라인 `irm … | iex`, 저장소 안에서는 `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`(또는 파일 탐색기에서 'PowerShell에서 실행'). 하는 일은 macOS와 같고, 창은 `pythonw.exe`로 콘솔 창 없이 띄워요. `NpayConnect.ps1`은 ASCII로만 써서(한국어 문구는 base64) BOM 없이 돌아요. Python 환경은 `work\mtk-venv\Scripts\python.exe`예요.
- **libusb**: 따로 설치하지 않아요. mtkclient 패키지에 든 `libusb-1.0.dll`을 써요.
- **C++ 컴파일러**: 1단계가 `c++`가 없으면 `app/toolchain.lock`의 `llvm-mingw`([mstorsjo/llvm-mingw](https://github.com/mstorsjo/llvm-mingw) 20261202, UCRT, x86_64, SHA-256 `89853ceeae5863c9e69b13576d0da910b586aff5b250a3a4c2951cd71b497158`, 받기 약 190MB, 풀면 약 750MB)를 임시 작업 폴더의 `toolchain/llvm-mingw/20261202/`에 받아요. 관리자 권한이 필요 없어요. 그 `bin\`을 PATH 앞에 두면 `c++.exe`가 잡히고, 테스트 실행 파일이 쓰는 `libclang_rt.asan_dynamic-x86_64.dll`, `libc++.dll`도 같은 폴더에서 찾아요.
- **WinUSB 드라이버**: macOS·Linux와 달리 Windows는 단말의 USB 모드마다 드라이버가 묶여 있어야 libusb와 `fastboot.exe`가 장치를 열 수 있어요. 1단계가 `app/toolchain.lock`의 `wdi-simple`(libwdi 1.5.1, [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool) 고정 커밋 `1e3c4e63`, SHA-256 `b5470ef391c6340999f0f627e907476c336d705f586385487629626277ea932f`, 서명 없음)을 받아 `app/scripts/winusb.ps1`로 설치해요. 관리자 승인(UAC) 창이 떠요.

| USB 모드 | VID:PID | 드라이버 |
| --- | --- | --- |
| Preloader | `0E8D:2000` | WinUSB |
| BROM | `0E8D:0003` | WinUSB |
| Fastboot (bootloader) | `0E8D:201C` | WinUSB, Android 장치 인터페이스 GUID `{F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}` |
| Fastbootd | `18D1:4EE0` | WinUSB, 같은 GUID |

`winusb.ps1`은 모드마다 Windows에 들어 있는 `winusb.inf`를 포함하는 INF를 만들고, wdi-simple이 그 카탈로그를 만들어 로컬 인증서로 서명해요. 이 인증서는 '신뢰할 수 있는 루트 인증 기관'과 '신뢰할 수 있는 게시자'에 들어가요. Fastboot 계열은 Google `fastboot.exe`가 찾을 수 있게 Android 장치 인터페이스 GUID로 등록해요. 이미 드라이버 저장소(`%WINDIR%\INF\oem*.inf`)에 있는 모드는 건너뛰고, 기기를 연결하지 않아도 미리 설치돼요. 쓰기 전에 wdi-simple의 SHA-256을 `toolchain.lock`과 다시 대조하고, 기록은 `work\drivers\winusb.log`에 남겨요. 손으로 하려면 이렇게 불러요.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File app\scripts\winusb.ps1 `
  -Helper "$env:TEMP\npay-connect\toolchain\wdi-simple\1.5.1-connect\wdi-simple.exe" -WorkDir work\drivers
```

macOS·Linux와 Windows는 아래 항목에서 달라요.

| 항목 | macOS·Linux | Windows |
| --- | --- | --- |
| BROM 단계의 권한 | macOS는 `sudo` 필요 | 관리자 권한 없이 WinUSB로 접근 |
| Preloader → fastboot | 직렬 포트(CDC ACM) | WinUSB에 묶인 장치에 libusb로 직접 |
| 빌드 결과 검사 | `ext4img` 자체 검사 + `e2fsck -fn` | `ext4img` 자체 검사만 (`e2fsck` 없음) |
| C++ 컴파일러 | Xcode Command Line Tools, `g++` | 1단계가 받는 llvm-mingw |
| NDK clang, sdkmanager | 그대로 | `.cmd`, `.bat` 래퍼 |

이 문서의 명령은 macOS·Linux 셸 기준이에요. Windows에서는 PowerShell로 옮기고 Python 경로와 위 차이를 바꿔 주세요.

### 셸 변수

새 터미널마다 아래 변수를 다시 설정해요. 이후 명령은 모두 이 변수를 써요.

```sh
TEMP_DIR="${NPAY_TEMP:-${TMPDIR:-/tmp}/npay-connect}"   # 임시 작업 폴더
TC="$TEMP_DIR/toolchain"
DL="$TEMP_DIR/downloads"  # 받은 GSI·HeliBoard
export JAVA_HOME="$TC/java/21.0.13.1+2/Contents/Home"      # Linux: $TC/java/21.0.13.1+2
export ANDROID_HOME="$TC/android-sdk"
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/27.2.12479018"
export PATH="$JAVA_HOME/bin:$TC/kotlin/2.1.21/bin:$TC/platform-tools/37.0.3:$ANDROID_HOME/build-tools/36.1.0:$PATH"
[ -d "$(brew --prefix e2fsprogs 2>/dev/null)/sbin" ] && export PATH="$(brew --prefix e2fsprogs)/sbin:$PATH"   # macOS
JAR="$ANDROID_HOME/platforms/android-35/android.jar"
PY=work/mtk-venv/bin/python
WORK=work                 # 작업 폴더. git이 무시해요.
```

`"$PY" -m app.cli <스크립트> [인자]`로 불러도 돼요. 임시 작업 폴더 `toolchain/`의 도구를 PATH 앞에 두고 `JAVA_HOME`을 맞춘 뒤 `app/scripts/<스크립트>.py`를 실행하고, macOS에서 `brom_unlock.py`의 기기 명령(`probe`, `backup`, `unlock`)에는 `sudo`를 붙여 줘요. 부를 수 있는 스크립트는 `build_rom`, `enter_fastboot`, `brom_unlock`, `stock_backup`, `install_rom`이에요. Android SDK 경로(`--ndk`, `--android-jar`)와 `--confirm`은 채워 주지 않아요.

### 이 문서의 스크립트

| 스크립트 | 하는 일 | 기기 |
| --- | --- | --- |
| `app/scripts/brom_unlock.py` | `probe`, `backup`, `check`, `unlock`. mtkclient를 이 기기에 맞게 고쳐 끼우고 명령 목록을 한 DA 세션에서 실행해요 | Preloader·BROM (`check`는 필요 없음) |
| `app/scripts/enter_fastboot.py` | Preloader에서 bootloader fastboot로 들어가요 | Preloader |
| `app/scripts/stock_backup.py` | USER 사본의 super에서 순정 `system_a`, `lpdump-a.txt`, `device.json`을 만들어요 | 필요 없음 |
| `app/scripts/build_rom.py` | `templates/`를 빌드 옵션으로 렌더링하고, GSI 복사본에 리더 서비스·정책·기본값·키보드를 넣어 ROM을 만들어요 | 필요 없음 |
| `app/scripts/ext4img.py` | `build_rom.py`가 쓰는 ext4 편집기 | 필요 없음 |
| `app/scripts/install_rom.py` | `probe`, `preflight`, `install`, `update`, `restore`, `verify-boot` | bootloader·fastbootd·ADB |
| `app/scripts/build_sdk.py` | 앱에 넣을 Kotlin SDK jar를 만들어요 | 필요 없음 |
| `app/scripts/build_hwtest.py` | 하드웨어 점검 앱 APK만 만들어요(배포용, ROM과 같은 키) | 필요 없음 |

## 2. 호스트 테스트

### 원리

기기를 건드리기 전에 호스트에서 저장소 코드를 시험해요. 모든 카드 데이터는 합성 fixture라 기기가 필요 없어요.

- **Python**: 스크립트와 설치 흐름. 합성 USER 사본으로 GPT·seccfg·LP 메타데이터 확인, 모의 fastboot로 설치 명령 순서와 중단 조건, 합성 ext4 이미지로 `ext4img` 편집, 부팅 뒤 기본값 스크립트의 분기를 시험해요.
- **C++**: 카드 리더 프로토콜 코덱을 주소·정의되지 않은 동작 sanitizer로 돌려요.
- **Kotlin**: SDK의 입력 범위, 응답 해석, 오류 처리를 시험해요.

### 명령

```sh
"$PY" -m unittest discover -s tests
c++ -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined tests/protocol_test.cpp -o work/protocol-test &&
  work/protocol-test && rm work/protocol-test
kotlinc -classpath "$JAR" sdk/src/main/kotlin tests/SdkTest.kt -include-runtime -d work/sdk-test.jar &&
  java -cp "work/sdk-test.jar:$JAR" kr.npay.connect.SdkTestKt && rm work/sdk-test.jar
```

`"$PY" -m app.cli test`도 같은 세 가지를 돌려요.

### 반드시 확인할 것

- 세 가지가 모두 통과해요. 하나라도 실패하면 저장소나 도구가 기대와 다른 상태이니 기기 단계로 넘어가지 마세요.

## 3. 언락 전 백업

### 원리

이 기기는 순정 OS에서 개발자 옵션에 들어갈 수 없고 `fastboot flashing get_unlock_ability`가 0이에요. 표준 언락 경로도, fastboot로 파티션을 읽는 경로도 없으니 Preloader에서 BROM으로 내려가 DA를 올리고 eMMC 전체를 **아무것도 바꾸기 전에** 읽어 둬요.

이 기기에서는 mtkclient의 기본 동작이 통하지 않아요. 실행 직전에 mtkclient의 메서드 몇 개를 바꿔 끼우되 mtkclient 소스는 고치지 않아요.

```
Preloader(0E8D:2000) ─crash(0)─▶ BROM(0E8D:0003) ─kamakiri─▶ 보안 검사 우회
   ─▶ RAM에 남은 Preloader 덤프(DRAM 설정) ─▶ DA 1·2단계 ─▶ eMMC 읽기·쓰기
```

- **Preloader에서 바로 DA를 올리면 거부돼요.** 이 기기의 Preloader는 보안 설정을 모두 꺼진 것으로 보고하면서도 DA 서명을 강제해요(`DAA_SIG_VERIFY_FAILED`). 이 때문에 crash로 BROM까지 내려가요.
- **crash는 mode 0만 써요.** crash 뒤 BROM이 아니라 새 Preloader로 돌아오는 일이 있어요(9번 중 3번). 이때 mtkclient 기본 동작대로 다른 mode로 넘어가면 장치가 끊긴 채 남아요. 그래서 mode 0만 최대 3번 다시 시도해요.
- **RAM Preloader를 직접 덤프해요.** BROM도 보안 설정을 꺼진 것으로 보고해, mtkclient가 RAM Preloader 추출을 건너뛰고 DA 2단계가 DRAM 설정 없이 멈춰요. 그러니 추출을 직접 호출해 같은 기기의 DRAM 설정을 넘겨요.
- **처음부터 BROM으로 잡히면 멈춰요.** RAM에 Preloader가 없는 상태라 DRAM을 설정할 수 없으므로 DA를 올리지 않아요.
- **Preloader 단계에서는 커널 드라이버를 떼지 않아요.** 떼면 장치가 다시 열거되어 짧은 Preloader 창을 놓쳐요. BROM 단계의 kamakiri는 macOS에서 커널 CDC 드라이버를 떼야 해서 root가 필요해요. Windows에서는 WinUSB 드라이버가 묶여 있어 떼어 낼 커널 드라이버가 없어요(미확인).
- **남은 장치가 사라진 뒤 시작해요.** 실패한 시도가 남긴 `0E8D` 장치는 전원을 끊어야 사라져요. 그 장치가 USB에 남아 있으면 handshake가 반복 실패하므로 사라진 다음에 시작해요.
- mtkclient를 그대로 import하면 libfuse를 찾다 실패해서 FUSE 마운트 기능만 꺼요.

### 핵심 코드

`app/scripts/brom_unlock.py`의 `run_mtkclient`를 줄인 거예요. 스크립트는 이 부분을 자식 프로세스로 돌리고, 출력을 화면과 세션 폴더의 로그(`<단계>-<시각>.log`, 줄마다 경과 시간)에 같이 남겨요.

```python
# brom_unlock.py의 run_mtkclient 요약 — mtkclient 명령 목록 하나를 한 DA 세션에서 실행해요.
import sys
import time
from pathlib import Path

sys.modules["mfusepy"] = None  # mtkclient의 선택적 FUSE 기능을 꺼 libfuse 오류를 피해요.
import usb.core
from mtkclient.Library.DA.mtk_da_handler import DaHandler
from mtkclient.mtk import main

commands = sys.argv[1]
expected_seccfg = Path(sys.argv[2]) if len(sys.argv) > 2 else None

# Preloader(0E8D:2000)에서는 커널 드라이버를 떼지 않아요.
_driver_active = usb.core.Device.is_kernel_driver_active
def is_kernel_driver_active(self, interface):
    if (self.idVendor, self.idProduct) == (0x0E8D, 0x2000):
        return False
    return _driver_active(self, interface)
usb.core.Device.is_kernel_driver_active = is_kernel_driver_active

# DA를 올리기 전에 BROM으로 내려가 보안 검사를 우회하고, RAM Preloader로 DRAM을 설정해요.
_configure_da = DaHandler.configure_da
def configure_da(self, mtk):
    if mtk is None or mtk.reinited or mtk.config.preloader is not None:
        return _configure_da(self, mtk)
    if mtk.config.is_brom:
        sys.exit("처음부터 BROM으로 잡혔어요. RAM Preloader가 없으니 전원을 다시 넣으세요.")
    for _ in range(3):
        mtk = mtk.crasher(mode=0)
        if mtk.config.is_brom:
            break
    else:
        sys.exit("BROM에 들어가지 못했어요. DA를 올리지 않아요.")
    mtk = mtk.bypass_security()                     # kamakiri
    self.mtk = mtk
    preloader = self.dump_preloader_ram(write_preloader_to_file=True)
    if not preloader:
        sys.exit("RAM Preloader를 읽지 못했어요. DRAM 설정 없이 DA를 올리지 않아요.")
    mtk.config.preloader = preloader
    return _configure_da(self, mtk)
DaHandler.configure_da = configure_da

# 언락이면, 같은 DA 세션 안에서 쓰기 직전에 기기의 seccfg가 언락 전 사본과 같은지 봐요.
if expected_seccfg:
    _handle = DaHandler.handle_da_cmds
    def handle_da_cmds(self, mtk, cmd, args):
        if cmd == "da" and getattr(args, "subcmd", None) == "seccfg":
            current = bytes(self.da_read_partition(partitionname="seccfg", display=False))
            if current != expected_seccfg.read_bytes():
                sys.exit("기기의 seccfg가 언락 전 사본과 달라요. 쓰지 않아요.")
        return _handle(self, mtk, cmd, args)
    DaHandler.handle_da_cmds = handle_da_cmds

while usb.core.find(idVendor=0x0E8D) is not None:   # 이전 시도의 장치가 사라질 때까지
    time.sleep(0.2)
Path(".state").unlink(missing_ok=True)              # 이전 DA 세션 상태로 재접속하지 않게 해요.
print("전원을 끊었다가 다시 넣으세요 (USB-C 연결 유지).", flush=True)
sys.argv = [sys.argv[0], "script", commands]
main()
```

마지막 seccfg 대조는 언락 단계의 안전 검사예요. 기기에 쓰기 직전 같은 DA 세션 안에서만 할 수 있어서 코드에 넣었어요.

`brom_unlock.py`는 단계마다 아래 명령 목록을 넘겨요. boot1·boot2는 길이를 주지 않으면 mtkclient가 USER 크기로 읽으려 해서 `--length 0x400000`을 줘요.

| 단계 | 명령 목록 |
| --- | --- |
| `probe` | `printgpt` |
| `backup` | `printgpt`, `r seccfg ./seccfg-before.bin`, `r vbmeta_a ./stock-vbmeta_a.bin`, `rf ./emmc_boot1.bin --parttype boot1 --length 0x400000`, `rf ./emmc_boot2.bin --parttype boot2 --length 0x400000`, `rf ./emmc_user_full.bin` |
| `unlock` | `da seccfg unlock`, `r seccfg ./seccfg-after.bin` |

`backup --skip-userdata`는 같은 명령 목록을 쓰되 마지막 `rf ./emmc_user_full.bin`을 가로채요. GPT에서 `userdata`를 찾아 그 앞(`ro 0 <userdata 시작>`)과 뒤(`ro <userdata 끝> <나머지>`)만 읽고, 같은 크기(0x748000000)의 사본에서 userdata 구간만 비워 둬요(0으로 읽혀요). 크기와 GPT가 전체 사본과 같아서 `check`, 순정 백업, 설치 전 확인은 그대로 써요. 뺀 구간은 `userdata-skipped.json`(`partition`, `offset`, `length`, `sparse`)에 적고, `check`가 GPT의 userdata 항목과 맞는지 확인해요. 세션 폴더에 64MiB 시험 파일을 늘려 만들어 실제로 할당된 크기를 보고 희소 파일이 되는지 판단해요(`sparse`). NTFS는 희소 표시(`FSCTL_SET_SPARSE`)를 한 파일만 빈 구간을 디스크에 두지 않아서, Windows에서는 시험 파일과 사본에 이 표시를 하고 Python `truncate` 대신 `SetEndOfFile`로 크기를 늘려요. 할당 크기는 `GetCompressedFileSizeW`로 봐요. 안 되는 파일 시스템(exFAT, FAT)에서는 파일 시스템이 늘어난 구간을 말없이 0으로 채워 멈춘 듯 보이므로, 64MiB씩 직접 0을 쓰고 1GiB마다 진행을 출력해요. 이때 설치 도우미의 진행 막대 끝은 USER 전체 크기예요.

### 실행

세션 폴더에 백업과 로그가 모여요. 로그와 덤프에는 기기 고유값(ME_ID, SOC_ID, eMMC CID)이 들어가므로 공개 저장소에 올리지 마세요.

```sh
SESSION=$WORK/sessions/npay-$(date +%Y%m%d-%H%M%S)
sudo "$PY" app/scripts/brom_unlock.py probe --session "$SESSION"     # 읽기 전용. GPT 파티션 52개가 나오면 통과
sudo "$PY" app/scripts/brom_unlock.py backup --session "$SESSION"    # 읽기 전용. 약 80분, 끝나면 check까지 해요
```

macOS는 BROM 단계의 USB 접근에 root가 필요해서 `sudo`로 실행해요. root가 아니면 스크립트가 멈추고, 끝나면 세션 폴더의 파일 소유자를 `sudo`를 부른 사용자로 되돌려요. Windows에서는 `sudo` 없이 실행해요.

USB-C는 계속 연결해 둬요. "전원을 끊었다가 다시 넣으세요"가 나오면 **12V 어댑터**를 뽑았다 다시 꽂아요. mtkclient가 파일마다 진행 막대와 남은 시간을 보여 줘요. `backup`은 같은 이름의 백업 파일이 하나라도 있으면 시작하지 않아요.

백업 파일의 SHA-256을 **언락 전에** 기록해요. 이후 모든 단계가 이 기록과 대조해요.

```sh
(cd "$SESSION" && shasum -a 256 seccfg-before.bin stock-vbmeta_a.bin emmc_boot1.bin \
  emmc_boot2.bin emmc_user_full.bin > SHA256SUMS)      # Linux는 sha256sum
```

설치 도우미는 이 기록을 직접 계산해 같은 형식(`<해시>  <파일 이름>`)으로 써요.

### 백업 확인 코드

아래 발췌는 `brom_unlock.py`의 `check_backup`으로, 기기 없이 파일만 봐요. `backup`이 끝날 때 자동으로 돌고, 언제든 다시 돌릴 수 있어요.

```python
# brom_unlock.py의 check_backup 요약 — 언락 전 백업 파일을 기기 없이 확인해요.
import struct
import sys
import zlib
from pathlib import Path

USER_SIZE, BOOT_SIZE = 0x748000000, 0x400000
session = Path(sys.argv[1])
user = session / "emmc_user_full.bin"

def region(offset, length):
    with open(user, "rb") as f:
        f.seek(offset)
        return f.read(length)

for name in ("emmc_boot1.bin", "emmc_boot2.bin"):
    data = (session / name).read_bytes()
    assert len(data) == BOOT_SIZE and data[:9] == b"EMMC_BOOT", f"{name} 크기 또는 헤더"
assert user.stat().st_size == USER_SIZE, "USER 사본 크기"

# 기본 GPT(LBA 1): 헤더와 항목의 CRC, 끝의 백업 GPT
head = region(0x200, 0x200)
signature, _, header_size, header_crc = struct.unpack_from("<8sIII", head)
backup_lba, = struct.unpack_from("<Q", head, 32)
entries_lba, count, entry_size, entries_crc = struct.unpack_from("<QIII", head, 72)
assert signature == b"EFI PART", "GPT 헤더가 없어요"
assert zlib.crc32(head[:16] + bytes(4) + head[20:header_size]) == header_crc, "GPT 헤더 CRC"
entries = region(entries_lba * 512, count * entry_size)
assert zlib.crc32(entries) == entries_crc, "GPT 항목 CRC"
assert (backup_lba + 1) * 512 == USER_SIZE and region(USER_SIZE - 512, 8) == b"EFI PART", "끝의 백업 GPT"
partitions = {}
for i in range(0, len(entries), entry_size):
    entry = entries[i:i + entry_size]
    if any(entry[:16]):
        first, last = struct.unpack_from("<QQ", entry, 32)
        partitions[entry[56:].decode("utf-16le").rstrip("\0")] = (first * 512, (last - first + 1) * 512)
print(f"GPT 파티션 {len(partitions)}개")

# seccfg: v4 형식, 언락 전 상태, USER 사본 안의 같은 영역과 바이트 단위로 같은지
before = (session / "seccfg-before.bin").read_bytes()
magic, version, size, lock, verity, _, end = struct.unpack_from("<7I", before)
assert (magic, version, size, end) == (0x4D4D4D4D, 4, 0x3C, 0x45454545), "seccfg v4 형식이 아니에요"
print(f"seccfg lock state {lock} (1 잠김, 3 언락), dm-verity state {verity}")
assert region(*partitions["seccfg"]) == before, "USER 사본 안의 seccfg가 따로 읽은 파일과 달라요"

vbmeta = (session / "stock-vbmeta_a.bin").read_bytes()
assert vbmeta[:4] == b"AVB0", "vbmeta_a가 AVB0으로 시작하지 않아요"
assert region(*partitions["vbmeta_a"]) == vbmeta, "USER 사본 안의 vbmeta_a가 따로 읽은 파일과 달라요"
assert list(session.glob("preloader_*.bin")), "같은 기기의 RAM Preloader 파일이 없어요"
print("확인 통과")
```

```sh
"$PY" app/scripts/brom_unlock.py check --session "$SESSION"
```

### 반드시 확인할 것

- `check`가 모든 항목을 통과하고 seccfg가 **lock state 1**이에요. 이미 3이면 언락된 기기이므로 4단계를 건너뛰어요.
- 백업은 이어 받을 수 없어요. 중간에 끊겼으면 남은 파일을 지우고 처음부터 다시 받아요. 아직 아무것도 쓰지 않았으므로 잃는 것이 없어요.
- 로그에 읽기 오류가 없어요. B 슬롯 파티션과 userdata는 대부분 0으로 채워져 있는 것이 이 기기에서 관측된 정상 상태예요.
- `SHA256SUMS`를 언락 전에 만들었어요. 언락 뒤에 만든 기록은 "보존 시점의 해시"가 아니에요.

## 4. 부트로더 언락

### 원리

seccfg의 lock state를 1(잠김)에서 3(언락)으로 바꿔요. DA의 `seccfg unlock` 명령이 lock state 필드와 그 뒤의 해시 구간(0xc~0x3b)만 다시 써요. Format All, RPMB·efuse 쓰기, 바이트 수동 패치는 하지 않아요.

`brom_unlock.py unlock`은 쓰기 전에 3단계의 백업을 다시 확인하고 언락 전 seccfg가 lock state 1, dm-verity state 0인지 봐요. 그다음 3단계의 `run_mtkclient`에 언락 전 seccfg 파일을 넘겨, 쓰기 직전 같은 DA 세션 안에서 기기의 seccfg가 이 파일과 같은지 봐요. 다르면 쓰지 않아요. `seccfg-after.bin`이 이미 있으면 시작하지 않아요.

### 실행

스크립트는 `--confirm UNLOCK-SECCFG`가 있어야 써요. 설치 도우미는 쓰기 전에 경고 대화상자(예/아니요, 기본 '아니요')로 묻고, '예'를 고르면 이 값을 채워 넘겨요. 쓰기가 시작되면 멈추지 마세요.

```sh
sudo "$PY" app/scripts/brom_unlock.py unlock --session "$SESSION" --confirm UNLOCK-SECCFG
```

끝나면 스크립트가 `check_unlocked`로 언락 결과를 파일에서 확인해요.

```python
# brom_unlock.py의 check_unlocked 요약
before, after = (session / "seccfg-before.bin").read_bytes(), (session / "seccfg-after.bin").read_bytes()
lock, verity = struct.unpack_from("<II", after, 12)
assert (lock, verity) == (3, 0), "언락되지 않았어요"
assert after[:0xC] == before[:0xC] and after[0x3C:] == before[0x3C:], "lock state·해시 구간 밖이 바뀌었어요"
```

언락 뒤에 `brom_unlock.py check --session "$SESSION"`을 돌리면 백업 확인과 이 확인을 같이 해요.

### bootloader에서 확인하기

어댑터를 뽑았다 다시 꽂고 Preloader에서 bootloader fastboot로 들어가요. 전원이 들어온 기기는 USB에 Preloader로 잠깐만 보여요. Preloader가 보내는 `READY`를 실제로 읽은 다음에만 `FASTBOOT`를 보내요. `enter_fastboot.py`는 운영체제에 따라 두 경로 중 하나로 Preloader와 말해요.

| | macOS·Linux | Windows |
| --- | --- | --- |
| Preloader를 찾는 방법 | pyserial의 포트 목록에서 `0E8D:2000` 직렬 포트(CDC ACM) | pyusb(libusb)로 WinUSB에 묶인 `0E8D:2000` 장치 |
| 대화 | 포트를 raw 모드로 열고 `READY`를 읽은 뒤 `FASTBOOT`를 써요 | bulk 인터페이스를 잡고 CDC 직렬 설정을 보낸 뒤 bulk IN에서 `READY`를 읽고 bulk OUT에 `FASTBOOT`를 써요 |
| 확인 | macOS arm64 실기기 | **미확인** |

두 경로 모두 주기적으로 `fastboot devices`를 같이 봐요. 대상이 둘 이상 보이면 멈춰요. bootloader(`is-userspace=no`, product `s1551_public_combo`)에 닿으면 끝나고, fastbootd(`is-userspace=yes`, product `Npay_connect`)에 있으면 `reboot bootloader`를 한 번 보내요. 기본 제한 시간은 90초예요(`--timeout`).

직렬 포트 경로의 핵심이에요. 실제 스크립트는 포트를 열 때마다 별도 프로세스에서 3초 제한을 둬요. macOS에서 사라지는 직렬 포트를 열다 드라이버가 멈추는 일이 있었어요.

```python
# enter_fastboot.py의 직렬 포트 경로 요약 (macOS·Linux)
import os, select, termios, tty
from serial.tools.list_ports import comports

ports = [p.device for p in comports() if (p.vid, p.pid) == (0x0E8D, 0x2000)]
fd = os.open(ports[0], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
tty.setraw(fd, termios.TCSANOW)          # TCSAFLUSH는 이미 도착한 READY를 지워요.
seen = b""
while select.select([fd], [], [], 2)[0]:
    seen = (seen + os.read(fd, 64))[-16:]
    if b"READY" in seen:
        os.write(fd, b"FASTBOOT")        # 이 뒤 USB가 다시 열거되며 bootloader fastboot로 바뀌어요.
        break
os.close(fd)
```

Windows 경로의 핵심이에요. CDC 설정 값은 Windows에서 이 단말을 fastboot로 넘긴 [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool)의 것을 따랐어요.

```python
# enter_fastboot.py의 USB 경로 요약 (Windows, libusb DLL은 mtkclient에 든 것)
import usb.core, usb.util

device = usb.core.find(idVendor=0x0E8D, idProduct=0x2000, backend=backend)
config = device.get_active_configuration()
interface = next(i for i in config if any(e.bmAttributes & 3 == 2 for e in i))   # bulk 끝점이 있는 인터페이스
usb.util.claim_interface(device, interface.bInterfaceNumber)
bulk = [e for e in interface if e.bmAttributes & 3 == 2]
incoming = next(e for e in bulk if e.bEndpointAddress & 0x80)
outgoing = next(e for e in bulk if not e.bEndpointAddress & 0x80)
device.ctrl_transfer(0x21, 0x20, 0, 0, bytes.fromhex("00100e00000008"))   # SET_LINE_CODING 921600 8N1
device.ctrl_transfer(0x21, 0x22, 2, 0, b"")                               # SET_CONTROL_LINE_STATE (RTS)
received = b""
while b"READY" not in received:
    received = received[-4:] + bytes(incoming.read(incoming.wMaxPacketSize, timeout=250))
outgoing.write(b"FASTBOOT")
```

```sh
"$PY" app/scripts/enter_fastboot.py
fastboot devices                              # 한 대만 보여야 해요
SERIAL='fastboot devices에서 읽은 시리얼'
"$PY" app/scripts/install_rom.py probe --serial "$SERIAL"   # product, current-slot, is-userspace, unlocked, secure
```

### 반드시 확인할 것

- `seccfg-after.bin`이 lock state 3, dm-verity state 0이고, 그 밖의 바이트는 언락 전과 같아요.
- bootloader가 `product=s1551_public_combo`, `current-slot=a`, `is-userspace=no`, `unlocked=yes`, `secure=no`로 답해요.
- `fastboot devices`에 **한 대만** 보이고, 그 시리얼을 이후 모든 명령에 넘겨요.
- macOS에서 Preloader 포트를 여는 동안 드라이버가 멈추는 일이 있어요. `enter_fastboot.py`가 오래 반응하지 않으면 Ctrl-C로 끝내고 어댑터를 다시 꽂은 뒤 다시 실행하세요.
- 이미 언락된 기기라서 이 단계를 건너뛰었어도, 5단계에 쓸 시리얼을 얻으려면 여기 "bootloader에서 확인하기"는 해요.

## 5. 순정 백업

### 원리

설치와 복구에는 31GB 사본 중 A 슬롯에 필요한 부분만 써요. 그 부분은 기기에 접근하지 않고 USER 사본에서 꺼내요.

1. GPT에서 `super` 파티션의 위치를 찾아요.
2. super 안의 LP geometry(시작 4KiB 뒤)를 읽어 메타데이터 크기를 알고, geometry의 두 사본이 같은지, 메타데이터 슬롯 0(A 슬롯)의 헤더와 테이블이 체크섬까지 맞는지 확인해요.
3. 파티션·구간·그룹·블록 장치 테이블을 해석해 `system_a`의 구간을 이어 붙여요. zero 구간은 0으로 채워요. 이것이 순정 `stock-system_a.img`예요(이 기기 1,649,479,680바이트).
4. 같은 테이블을 AOSP `lpdump`의 텍스트 형식으로 `lpdump-a.txt`에 적어요. 7단계의 `install_rom.py`가 여기서 `main_a` 그룹의 구성원과 한도, `system_a`의 순정 크기를 읽어요.
5. 시리얼과 product를 `device.json`에 적어요. `install_rom.py`는 이 시리얼이 연결된 기기와 같을 때만 써요.
6. 새 파일 세 개의 SHA-256을 `SHA256SUMS`에 덧붙여요.

그다음 세션 폴더 전체를 zip으로 묶어 산출물 폴더의 `backups/`에 두고, 다시 읽어 해시를 대조해요.

### 핵심 코드

`app/scripts/stock_backup.py`에서 `lp_metadata`와 `copy_partition`만 추렸어요.

```python
# stock_backup.py 요약 — USER 사본의 super에서 순정 system_a를 꺼내요.
import hashlib
import struct
import sys
import zlib
from pathlib import Path

session = Path(sys.argv[1])
user = session / "emmc_user_full.bin"

def region(offset, length):
    with open(user, "rb") as f:
        f.seek(offset)
        return f.read(length)

# GPT에서 super 찾기
head = region(0x200, 0x200)
entries_lba, count, entry_size, entries_crc = struct.unpack_from("<QIII", head, 72)
entries = region(entries_lba * 512, count * entry_size)
assert zlib.crc32(entries) == entries_crc, "GPT 항목 CRC"
for i in range(0, len(entries), entry_size):
    entry = entries[i:i + entry_size]
    if entry[56:].decode("utf-16le").rstrip("\0") == "super":
        first, last = struct.unpack_from("<QQ", entry, 32)
        base = first * 512
        break
else:
    sys.exit("GPT에 super가 없어요")

# LP geometry와 메타데이터 슬롯 0(A 슬롯)
geometry = region(base + 4096, 4096)
magic, geometry_size = struct.unpack_from("<II", geometry)
max_size, _slots, _block = struct.unpack_from("<III", geometry, 40)
assert magic == 0x616C4467, "LP geometry가 없어요"
assert hashlib.sha256(geometry[:8] + bytes(32) + geometry[40:geometry_size]).digest() == geometry[8:40], "geometry 체크섬"
assert region(base + 8192, 4096) == geometry, "geometry 두 사본이 달라요"
raw = region(base + 12288, max_size)
magic, major, _minor, header_size = struct.unpack_from("<IHHI", raw)
tables_size, = struct.unpack_from("<I", raw, 44)
assert magic == 0x414C5030 and major == 10, "LP 메타데이터 헤더가 없어요"
assert hashlib.sha256(raw[:12] + bytes(32) + raw[44:header_size]).digest() == raw[12:44], "헤더 체크섬"
tables = raw[header_size:header_size + tables_size]
assert hashlib.sha256(tables).digest() == raw[48:80], "테이블 체크섬"

def table(index, layout):
    offset, count, entry_size = struct.unpack_from("<III", raw, 80 + 12 * index)
    return [struct.unpack_from(layout, tables, offset + i * entry_size) for i in range(count)]

def name(raw_name):
    return raw_name.split(b"\0", 1)[0].decode()

extents = table(1, "<QIQI")       # (섹터 수, 종류 0=linear 1=zero, super 안의 시작 섹터, 블록 장치 번호)
groups = [(name(n), limit) for n, _flags, limit in table(2, "<36sIQ")]
partitions = {name(n): (groups[g][0], extents[first:first + count])
              for n, _attrs, first, count, g in table(0, "<36sIIII")}

group, system_extents = partitions["system_a"]
with open(user, "rb") as src, open(session / "stock-system_a.img", "xb") as out:  # x: 덮어쓰지 않아요
    for sectors, kind, start, _device in system_extents:
        if kind == 1:                                   # zero 구간
            out.seek(sectors * 512, 1)
            out.truncate()
            continue
        src.seek(base + start * 512)
        remaining = sectors * 512
        while remaining:
            chunk = src.read(min(remaining, 8 << 20))
            out.write(chunk)
            remaining -= len(chunk)

# 실제 스크립트는 같은 테이블로 lpdump-a.txt(AOSP lpdump 텍스트 형식)와 device.json도 쓰고,
# 새 파일 세 개의 해시를 SHA256SUMS에 덧붙여요.
```

### 실행

`--serial`에는 4단계에서 읽은 시리얼을 넘겨요. `stock_backup.py`는 `SHA256SUMS`에 언락 전 백업 다섯 파일이 모두 기록돼 있어야 시작하고, 만들 파일이 이미 있으면 멈춰요.

```sh
"$PY" app/scripts/stock_backup.py --session "$SESSION" --serial "$SERIAL"
```

### 백업 보관

세션 폴더(약 33GB)를 zip으로 묶어 프로그램 폴더 밖에 둬요. 약 4GB로 줄어들어요. 설치 도우미는 `.state`(mtkclient 접속 상태)나 `.DS_Store` 같은 숨은 파일을 빼고 묶은 뒤, zip을 다시 읽어 `SHA256SUMS`와 대조하고 나서야 산출물 폴더의 `backups/npay-connect-<시리얼>.zip`으로 옮겨요. 손으로는 이렇게 해요.

```sh
BACKUP_DIR=~/Documents/npay-connect/backups && mkdir -p "$BACKUP_DIR"
(cd "$(dirname "$SESSION")" && zip -r "$BACKUP_DIR/npay-connect-$SERIAL.zip" "$(basename "$SESSION")" -x '*/.*')
unzip -tq "$BACKUP_DIR/npay-connect-$SERIAL.zip"                               # zip 안의 CRC
unzip -p "$BACKUP_DIR/npay-connect-$SERIAL.zip" "$(basename "$SESSION")/emmc_user_full.bin" | shasum -a 256
grep emmc_user_full.bin "$SESSION/SHA256SUMS"                                   # 두 해시가 같아야 해요
```

zip에서 다시 시작할 때는 설치 도우미가 세션 폴더 대신 zip을 받아 산출물 폴더의 `sessions/` 아래에 풀어요. 손으로 할 때는 직접 풀고 `emmc_user_full.bin`이 있는 폴더를 `SESSION`으로 써요.

### 반드시 확인할 것

- LP geometry, 헤더, 테이블 체크섬이 모두 통과했어요. 하나라도 어긋나면 USER 사본이 손상된 것이므로 이 파일로 복구하지 마세요.
- `system_a`의 모든 linear 구간이 블록 장치 `super`를 가리키고, 시작 섹터 + 섹터 수가 super 크기 안에 있어요(스크립트가 확인해요).
- `stock-system_a.img`의 크기가 `lpdump-a.txt`의 `system_a` 구간 합 × 512와 같고(스크립트가 확인해요), 오프셋 1024에 EROFS 매직 `E2 E1 F5 E0`이 있어요.
- `device.json`의 시리얼이 `fastboot devices`의 시리얼과 같아요.
- 백업 zip을 다시 풀어 본 해시가 `SHA256SUMS`와 같아요. 검증한 zip은 다른 디스크에도 한 부 둬요. 설치가 끝날 때까지 세션 폴더는 지우지 마세요. 원라인 설치본은 설치를 마치면 세션 폴더가 든 프로그램 폴더를 지우므로 이 zip이 남는 사본이에요.

## 6. ROM 빌드

호스트에서만 하는 단계예요. 기기는 필요 없어요.

### 원리

[MisterZtr 배포처](https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/)의 LineageOS 23.2 GSI(Android 16, raw EXT4, 20260524판)를 출발점으로 삼아요. 빌드 옵션으로 같은 배포처의 이전 버전 22.2(Android 15, [20260105판](https://github.com/MisterZtr/LineageOS_gsi/releases/tag/v2026.01.05-lineage22.2))를 고를 수도 있어요. Google 서비스판(GAPPS)과 기본판(VANILLA) 중 하나를 고르고, 커널과 vendor는 순정 것을 써요. system 이미지에 아래를 더해요.

- **카드 리더 서비스(`npay-reader`)**: arm64 네이티브 서비스. UART로 리더 모듈과, sysfs로 LED와 통신해요. init이 시작하고 Android 앱은 LocalSocket으로 불러요.
- **SELinux 규칙**: 서비스 전용 도메인, UART·LED 접근 규칙, LED sysfs 노드의 라벨. system 정책에 덧붙이고 정책 해시를 다시 계산해요. 해시가 바뀌면 init이 부팅 때 vendor 정책과 합쳐 다시 컴파일해요.
- **SDK와 진단기**: Kotlin SDK jar, DEX로 만든 진단 CLI(`npay-diag.jar`)와 셸 진단기 `npay-hw`.
- **부팅 뒤 기본값**: `/system/bin/npay-adb`, `/system/bin/npay-keyboard`, `/system/bin/npay-defaults` 세 셸 스크립트. 빌드 옵션은 스크립트 맨 위에 값으로 들어가요([빌드 옵션이 기기에서 적용되는 방식](#빌드-옵션이-기기에서-적용되는-방식)).
- **홈 화면 기본 배치**: `/system/app/NpayLauncherLayout/NpayLauncherLayout.apk`. `templates/launcher`의 배치 XML만 든 코드 없는 APK예요. 런처(Trebuchet)는 `PARTNER_CUSTOMIZATION`을 받는 시스템 앱의 `partner_default_layout`을 배치가 비어 있을 때(새 설치, 초기화, 런처 데이터 지우기)만 읽어요. 이미 배치가 있는 기기는 `update`해도 그대로예요.
- **키보드(선택)**: 베이스의 AOSP 키보드에는 한국어 배열이 없어 HeliBoard 4.2(GPL-3.0)를 시스템 앱으로 넣고, 고른 언어의 배열을 켜 둔 설정 파일을 같이 넣어요.

이미지는 마운트하지 않고 `app/scripts/ext4img.py`로 직접 고쳐요. 호스트 root나 WSL 없이 macOS·Linux·Windows에서 같은 코드로 빌드해요. 내용을 바꾸면 기존 서명(AVB footer)은 무효가 되므로 떼어 내고 EXT4 크기로 잘라요. 부팅 검증은 설치 때 vbmeta 플래그로 꺼요.

### 빌드 옵션

| 옵션 (`build_rom.py` 인자) | 값 | 기본값 | 하는 일 |
| --- | --- | --- | --- |
| `--lineage` | `22.2`, `23.2` | 베이스를 따름 | LineageOS 버전. 베이스가 그 버전인지 확인만 하고, 다르면 멈춰요. 창은 기본 23.2로 묻고 고른 버전의 배포판만 받아요. 23.2는 Android 16(API 36), 22.2는 Android 15(API 35)예요. 버전마다 다른 값(SELinux mapping `202404`/`202504`, `ro.lineage.version`이 있는 파일 `/system/build.prop`/`/system/product/etc/build.prop`, 부팅 검증의 API·릴리스 35·15/36·16)은 `build_rom.py`의 `REFERENCES`에 있어요. 서명 키가 서로 달라 7단계는 버전이 바뀌는 `update`를 거절해요 |
| `--play` | `include`, `exclude` | 베이스를 따름 | Play 서비스 포함(GAPPS) 또는 빼기(VANILLA). 베이스가 실제로 그 판인지 확인만 하고, 다르면 멈춰요 |
| `--keyboard-languages` | 쉼표 목록 (`app/scripts/keyboard_languages.json`의 107개 코드) | `ko,en-US` | HeliBoard에서 켜 둘 배열. 첫 번째가 처음 쓰는 배열이에요. `--ime-apk`가 있을 때만 키보드를 넣어요 |
| `--screen-timeout` | `default`, `1m`, `10m`, `15m`, `30m`, `1h`, `6h`, `never` | `never` | 화면 꺼짐 시간. `default`는 Android 기본(1분)이고 `never`는 꺼지지 않아요 |
| `--adb` | `off`, `first-boot`, `always` | `off` | ADB 끄기, 설치 뒤 첫 부팅에만, 늘 |
| `--hw-test` | `exclude`, `include` | `exclude` | 하드웨어 점검 앱(오디오, 무선, LTE, 센서, 카메라, 화면, 터치, 카드 리더). 넣으면 `/system/etc/npay-hwtest/NpayHwTest.apk`에 파일로 두고, 부팅 뒤 `npay-defaults`가 빌드마다 한 번 `pm install -r -g`로 일반 앱으로 설치해요. 사용자가 지울 수 있고, 지우면 다음 빌드까지 다시 깔지 않아요 |
| `--system-language` | `ko-KR`, `en-US` | `ko-KR` | 이미지의 기본 언어(`ro.product.locale`). 사용자가 언어를 고른 기기(`update`)에는 영향이 없어요 |
| `--setup` | `normal`, `skip` | `normal` | `skip`이면 설치하거나 초기화한 뒤 처음 켤 때 한 번, 설정 마법사(Google·LineageOS)를 완료 처리하고 꺼서 네트워크·계정 없이 바로 홈 화면이 떠요. 앱 오류 보고, 항상 켜진 Wi-Fi·블루투스 검색, 백업, LineageOS 통계, Play 프로텍트 앱 검사를 끄고, 마법사가 동의를 받던 Google 사용·진단과 위치 정확도는 동의하지 않은 채로 남아요. 시간대 기본값은 Asia/Seoul이에요. 사용자는 나중에 설정에서 다시 켤 수 있어요 |

점검 앱 서명 키는 `--hw-test-keystore`(기본 `work/keys/npay-hwtest.p12`, 암호는 옆의 `.pass`)예요. 없으면 처음 빌드할 때 만들고 다음부터 같은 키를 써요. 따로 배포하는 APK(`app/scripts/build_hwtest.py --out <파일>.apk`)도 같은 키로 서명해야 ROM에 든 앱과 서로 업데이트돼요. 키를 잃으면 같은 패키지로 업데이트할 수 없으니 다른 곳에도 보관해요.

언어 코드는 HeliBoard v4.2 태그의 `app/src/main/res/xml/method.xml`에서 로케일마다 첫 subtype(그 언어의 기본 배열)을 골라 만들었어요. 목록은 한국어(`ko`)와 영어(미국, `en-US`)가 먼저이고 나머지는 영어 이름순이에요.

나머지 인자는 재료와 도구의 위치예요. `--base`(베이스 이미지), `--out`(결과 폴더, 이미 있으면 멈춰요), `--ndk`, `--android-jar`, `--d8`, `--kotlinc`, `--ime-apk`(HeliBoard APK). `aapt2`는 `d8` 옆에서 찾아요.

### 재료 받기

`build_rom.py`가 받는 베이스는 크기와 SHA-256으로 정해 둔 다섯 가지예요(`REFERENCES`).

| 베이스 | 푼 이미지 바이트 | 푼 이미지 SHA-256 | `ro.lineage.version` |
| --- | ---: | --- | --- |
| 23.2 GAPPS 20260524 | 3,446,353,920 | `321ff2fc3a498109bec94a38b515f3c709cc1534320c897cddb587f6aa4303d4` | `23.2-20260524-GAPPS-EXT4-GSI` |
| 23.2 VANILLA 20260524 | 2,733,260,800 | `7b9ba62e8b48b6e40432be949ae0858a8971175c79502550e74691222d3889ff` | `23.2-20260524-VANILLA-EXT4-GSI` |
| 22.2 GAPPS 20260105 | 3,340,144,640 | `cd3599e056ba82bc19379fbca7e81ee572589e0dd81b75092c1fee1691a077b7` | `22.2-20260105-GAPPS-EXT4-GSI` |
| 22.2 VANILLA 20260105 | 2,623,557,632 | `ad4d00d5b865c35964033c7ac8aafe74c67a1921b7fcd3f9491df643ac17fd8f` | `22.2-20260105-VANILLA-EXT4-GSI` |
| 22.2 GAPPS 20261207 ([ods-releases](https://github.com/ods-releases/arm64/releases/tag/lineage-22.2-20261207-UNOFFICIAL-arm64-gsi)) | 3,353,640,960 | `a442bdfd5a8b71bd6cf12b404791d9bf517afaf2228126f8563a3aa0f71bd3b5` | `22.2-20261207-UNOFFICIAL-gsi_arm64` |

실기기에 설치한 것은 23.2 GAPPS 20260524와 22.2 GAPPS 20260105예요. 23.2는 `ro.lineage.version`이 `/system/product/etc/build.prop`에 있고 SELinux mapping이 `202504`예요. 22.2 20261207판은 이미지만 만들어 봤고, 서명 키가 달라 설치하려면 userdata를 지워야 해요([시행착오 기록](trial-and-error.md#더-새-보안-패치-조사)).

```sh
mkdir -p "$DL/gsi" "$DL/ime"
curl -L -o "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.7z" \
  "https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/Android%2016/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.7z/download"
"$PY" -m py7zr x "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.7z" "$DL/gsi"
shasum -a 256 "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.img"
# 321ff2fc3a498109bec94a38b515f3c709cc1534320c897cddb587f6aa4303d4
curl -L -o "$DL/ime/HeliBoard_4.2-release.apk" \
  https://github.com/Helium314/HeliBoard/releases/download/v4.2/HeliBoard_4.2-release.apk
shasum -a 256 "$DL/ime/HeliBoard_4.2-release.apk"
# 69b2b2fb349934371b1ed2d3569541cc0bda987f8aaf5eb5f5b157961f76de86
```

VANILLA판은 주소의 `GAPPS`를 `VANILLA`로 바꿔 받아요. 22.2는 폴더가 `Android%2015`이고 이름이 `LineageOS-22.2-20260105-GAPPS-EXT4-GSI`예요(22.2 GAPPS 아카이브 SHA-256 `cf4992731f0fbb2a3d09fffeb16ed4f16ad8c023b38427cdc12a0818bc55c7c4`). 23.2 아카이브와 VANILLA 아카이브의 해시는 기록해 두지 않았어요. 푼 이미지는 `build_rom.py`가 위 표의 크기와 해시로 확인해요.

### ext4 이미지를 고치는 방법

`ext4img.py`는 빌드에 필요한 동작만 하는 작은 ext4 편집기예요. 파일 읽기, 디렉터리 목록, 파일 내용 교체와 새 파일, 디렉터리 만들기, 권한과 SELinux 라벨 넣기만 해요.

**열 때 기능을 확인해요.** 슈퍼블록(오프셋 1024)의 매직 `0xEF53`과 기능 플래그를 읽고, 아는 기능만 받아요.

| 구분 | 받는 기능 |
| --- | --- |
| compat | `has_journal`, `ext_attr`, `resize_inode`, `dir_index`, `sparse_super2` |
| incompat | `filetype`, `extent`, `64bit`, `flex_bg` |
| ro_compat | `sparse_super`, `large_file`, `huge_file`, `gdt_csum`, `dir_nlink`, `extra_isize` |

이 밖의 기능이 하나라도 있으면 열지 않아요. 예를 들어 `metadata_csum`, 저널 복구 대기(`needs_recovery`), `inline_data`가 있으면 거절해요. 지원 범위는 베이스 GSI에 맞췄어요. 열면서 그룹 디스크립터마다 체크섬도 확인해요.

**경로는 루트 아이노드(2번)에서 따라가요.** 디렉터리의 extent가 가리키는 블록에서 디렉터리 항목(아이노드 번호, 항목 길이, 이름 길이, 파일 종류, 이름)을 차례로 읽어 이름을 찾아요. 파일 내용은 아이노드의 `i_block`에 있는 extent 트리(매직 `0xF30A`)를 따라 읽어요. 초기화되지 않은 extent(길이가 32,768보다 큰 것)는 0으로 읽어요.

**새 파일을 쓸 때 고치는 것:**

1. **아이노드 비트맵**: 부모 디렉터리와 같은 블록 그룹부터 빈 아이노드를 찾아요(`first_ino` 앞의 예약 번호는 건너뛰어요). 비트를 켜고, 그룹 디스크립터의 빈 아이노드 수와 디렉터리 수, 쓰지 않은 아이노드 표 수(`itable_unused`), 슈퍼블록의 빈 아이노드 수를 맞춰요. 초기화되지 않은(UNINIT) 그룹에서는 할당하지 않아요.
2. **블록 비트맵**: 빈 블록 구간을 찾아 가능하면 한 구간으로 잡아요. 비트를 켜고, 그룹 디스크립터와 슈퍼블록의 빈 블록 수를 줄여요. 블록을 풀 때는 반대로 해요. 이미 켜진 비트를 다시 켜려 하면 멈춰요.
3. **아이노드**: 모드(종류와 권한), 소유자 0/0, 링크 수, 크기, `i_blocks`(512바이트 단위)를 적어요. 시각(atime·ctime·mtime, extra 시각과 crtime)은 부모 디렉터리의 값을 물려받으므로 같은 입력이면 같은 이미지가 나와요.
4. **extent**: 잡은 구간을 extent(한 개에 최대 32,768블록)로 적어요. 4개까지는 아이노드 안의 `i_block`에 바로 두고, 넘으면 인덱스 블록 하나를 더 잡아 깊이 1의 트리로 만들어요.
5. **in-inode xattr**: SELinux 라벨은 아이노드 안의 확장 속성 영역(128 + `i_extra_isize` 뒤, 매직 `0xEA020000`)에 `security.selinux`(이름 인덱스 6, 이름 `selinux`)로 적어요. 항목의 해시는 베이스(e2fsdroid)와 debugfs처럼 0으로 두고, e2fsck도 0을 받아요. 바깥 xattr 블록을 쓰는 아이노드는 고치지 않아요.
6. **디렉터리 항목**: 부모 디렉터리 블록에서 기존 항목의 남는 길이를 쪼개 새 항목을 넣어요. 자리가 없으면 블록을 하나 더 붙여요. htree로 색인된 디렉터리에는 쓰지 않아요.

내용 교체(`replace`)는 같은 아이노드를 그대로 쓰고 이전 블록을 풀어 새 블록에 내용을 써요. 디렉터리를 만들 때는 `.`과 `..` 항목이 든 블록을 쓰고 부모의 링크 수를 하나 올려요.

**저장할 때** 고친 아이노드, 비트맵, 그룹 디스크립터, 주 슈퍼블록을 써요. 건드린 그룹은 디스크립터 체크섬을 다시 계산해요(`gdt_csum`의 CRC16: 초기값 `0xFFFF`로 파일시스템 UUID, 그룹 번호(32비트 LE), 체크섬 필드를 뺀 디스크립터 순서). 백업 슈퍼블록과 백업 디스크립터는 커널처럼 고치지 않아요.

**마지막에 자체 검사**를 해요. 그룹마다 비트맵에서 센 빈 블록·아이노드 수가 디스크립터와 같은지, 디스크립터 합이 슈퍼블록과 같은지, 디스크립터 체크섬이 맞는지 봐요. 그 뒤 macOS·Linux에서는 `e2fsck -fn`도 통과해야 결과를 내요. Windows에는 `e2fsck`가 없어 자체 검사만 해요.

2026-12-13에 실제 GAPPS GSI로 예전 debugfs 빌드와 대조했어요. 넣은 파일 15개의 내용·권한·소유자·SELinux 라벨이 모두 같았고 `e2fsck -fn`을 통과했어요. ext4img가 고친 블록은 메타데이터 블록 8개, 그룹 디스크립터 블록 1개, 넣은 파일·디렉터리의 블록뿐이었어요. 이 대조는 빌드 옵션을 스크립트에 렌더링하도록 바꾸기 전의 빌드로 했어요.

### 템플릿

이미지에 넣는 파일 가운데 빌드 옵션이나 반복 값이 들어가는 것은 `templates/`의 Jinja 템플릿(`.j2`)이고, `build_rom.py`가 Jinja2로 렌더링해요. 템플릿에 없는 변수를 쓰면 멈춰요(`StrictUndefined`).

| 템플릿 | 이미지 안 경로 | 채우는 값 |
| --- | --- | --- |
| `reader/npay-reader.rc.j2` | `/system/etc/init/npay-reader.rc` | LED 6개(`build_rom.LEDS`: MSR·IC 영역 × 빨강·초록·파랑)의 `brightness` 권한 줄 |
| `reader/reader.cil.j2` | `plat_sepolicy.cil` 끝에 덧붙임 | 같은 LED 6개의 `brightness`·`max_brightness` sysfs 라벨(`genfscon`) |
| `boot/npay-defaults.j2` | `/system/bin/npay-defaults` | 빌드 옵션(`NPAY_BUILD`, `NPAY_ADB`, `NPAY_SCREEN_TIMEOUT`, `NPAY_KEYBOARD`)과 이 스크립트가 넣을 수 있는 화면 꺼짐 값 목록 |
| `boot/npay-adb.j2` | `/system/bin/npay-adb` | ADB 옵션 |
| `boot/npay-keyboard.j2` | `/system/bin/npay-keyboard` | 같은 빌드 옵션 |
| `keyboard/keyboard-preferences.xml.j2` | `/system/etc/npay-keyboard-preferences.xml` | 처음 쓸 배열(`selected_subtype`)과 켜 둘 배열(`enabled_subtypes`) |

C++ 소스(`reader/`의 `service.cpp`, `reader.cpp`, `reader.hpp`, `protocol.hpp`), `tools/npay-hw`, `reader/file_contexts`, `boot/npay-defaults.rc`는 템플릿을 거치지 않고 그대로 써요. 세 부팅 스크립트는 공통 조각 `boot/_options.j2`(빌드 옵션 머리), `boot/_adb_on.j2`(이번 부팅에 ADB를 켤지), `boot/_signature.j2`(옵션 묶음 적용 표시)를 함께 써요. 이름이 `_`로 시작하는 조각은 이미지에 따로 들어가지 않아요. `launcher/`는 홈 기본 배치 APK의 재료예요.

**build id**는 베이스 이미지 해시, 빌드 옵션, `templates/` 안 모든 파일의 해시, HeliBoard APK 해시(넣을 때), 컴파일 결과(`npay-reader`, `npay-hardware-sdk.jar`, `npay-diag.jar`)의 해시를 묶은 SHA-256의 앞 16자리예요. 기기는 이 값이 바뀐 첫 부팅을 `first-boot` ADB의 첫 부팅으로 봐요.

### 핵심 코드

`app/scripts/build_rom.py`의 `build`를 줄인 거예요. 컴파일(아래 "실행")이 끝난 `stage` 폴더에서 이미지에 파일을 넣어요.

```python
# build_rom.py의 build 요약 — GSI 복사본에 리더 서비스·정책·기본값·키보드를 넣어요.
import hashlib, json, struct, subprocess
from ext4img import Ext4Image

# 1) 베이스를 크기·SHA-256으로 확인한 뒤, AVB footer를 떼고 EXT4 크기로 잘라요.
fs_size = checked_ext4_size(image)          # 슈퍼블록의 블록 수 × 블록 크기
with image.open("r+b") as f:
    f.seek(-64, 2)
    magic, major, _minor, original_size = struct.unpack(">4sIIQ", f.read(20))
    assert (magic, major, original_size) == (b"AVBf", 1, fs_size), "예상한 AVB footer가 아니에요"
    f.truncate(fs_size)

# 2) 컴파일 뒤 build id를 정해요. 같은 입력과 같은 컴파일 결과면 같은 값이에요.
inputs = {"templates": template_digests(), "ime": IME_SHA256 if args.ime_apk else None,
          "compiled": {n: digest(stage / n) for n in ("npay-reader", "npay-hardware-sdk.jar", "npay-diag.jar")}}
build_id = hashlib.sha256(json.dumps([base_sha, options, inputs], sort_keys=True).encode()).hexdigest()[:16]

with Ext4Image(image) as fs:
    def put(path, data, mode=0o644, label="system_file", replace=False):
        context = f"u:object_r:{label}:s0".encode() + b"\0"
        fs.write(path, data, mode, context, replace)
        fs.flush()
        st = fs.stat(path)                  # 다시 읽어 종류·모드·소유자·라벨·내용을 확인해요.
        assert (st["type"], st["mode"], st["uid"], st["gid"], st["context"]) == ("regular", mode, 0, 0, context)
        assert fs.read(path) == data

    # 3) SELinux: platform 정책에 리더 규칙과 LED sysfs 라벨을 덧붙이고 정책 해시를 다시 계산해요.
    SELINUX = "/system/etc/selinux/"
    original, mapping = fs.read(SELINUX + "plat_sepolicy.cil"), fs.read(SELINUX + "mapping/202404.cil")
    assert hashlib.sha256(original + mapping).hexdigest() == \
        fs.read(SELINUX + "plat_sepolicy_and_mapping.sha256").decode().strip(), "정책 해시가 예상과 달라요"
    rc = render("npay-reader.rc.j2", leds=LEDS)        # LED 6개의 chown·chmod 줄
    rules = render("reader.cil.j2", leds=LEDS)         # 리더 도메인 규칙 + LED 6개의 genfscon 줄
    policy = original + b"\n" + rules.encode()
    contexts = SELINUX + "plat_file_contexts"
    put(contexts, fs.read(contexts) + b"\n" + (TEMPLATES / "file_contexts").read_bytes(), replace=True)
    put(SELINUX + "plat_sepolicy.cil", policy, replace=True)
    put(SELINUX + "plat_sepolicy_and_mapping.sha256", (hashlib.sha256(policy + mapping).hexdigest() + "\n").encode(), replace=True)

    # 4) 리더 서비스, SDK, 진단기, 부팅 뒤 기본값(빌드 옵션을 렌더링한 스크립트)
    put("/system/bin/npay-reader", (stage / "npay-reader").read_bytes(), 0o755, "npay_reader_exec")
    put("/system/etc/init/npay-reader.rc", rc.encode())
    put("/system/etc/npay-hardware-sdk.jar", (stage / "npay-hardware-sdk.jar").read_bytes())
    put("/system/framework/npay-diag.jar", (stage / "npay-diag.jar").read_bytes())
    put("/system/bin/npay-hw", (TEMPLATES / "npay-hw").read_bytes(), 0o755)
    values = dict(options, build_id=build_id, screen_timeout_ms=SCREEN_TIMEOUTS[options["screen_timeout"]],
                  ours=sorted(v for v in SCREEN_TIMEOUTS.values() if v != "default"))   # 화면 꺼짐 값(ms)
    put("/system/bin/npay-adb", render("npay-adb.j2", **values).encode(), 0o755)
    put("/system/bin/npay-keyboard", render("npay-keyboard.j2", **values).encode(), 0o755)
    put("/system/bin/npay-defaults", render("npay-defaults.j2", **values).encode(), 0o755)
    put("/system/etc/init/npay-defaults.rc", (TEMPLATES / "npay-defaults.rc").read_bytes())

    # 5) 키보드. 시스템 앱은 설치 과정이 없어 네이티브 라이브러리를 APK 옆 lib/arm64에 직접 둬요.
    #    /system/app/HeliBoard{,/lib,/lib/arm64}를 만들고 APK, 라이브러리, keyboard-preferences.xml.j2를
    #    렌더링한 설정 파일(/system/etc/npay-keyboard-preferences.xml)을 넣어요.

    # 6) 베이스가 빌더의 ADB 공개키를 넣어 두었으면(일반 파일) 비워요.
    if fs.stat("/adb_keys")["type"] == "regular":
        put("/adb_keys", b"", replace=True)

    # 7) GAPPS판이면 세 Google APK를 꺼내 aapt2로 패키지명을 확인하고 privileged 권한 목록과 대조해요.
    fs.check()                              # 비트맵·빈 개수·디스크립터 체크섬 자체 검사

subprocess.run(["e2fsck", "-fn", str(image)], check=True)   # Windows에는 없어 자체 검사만 해요.
```

두 기본값 스크립트의 맨 위에는 빌드 옵션이 값으로 들어가요. 기본 옵션으로 렌더링한 결과예요. `NPAY_SCREEN_TIMEOUT`은 밀리초이고, `--screen-timeout default`면 `default`예요.

```sh
NPAY_BUILD=<build id 16자리>
NPAY_ADB=off
NPAY_SCREEN_TIMEOUT=2147483647
NPAY_KEYBOARD=ko,en-US
```

### 실행

`build_rom.py`가 컴파일부터 이미지 확인까지 해요. 컴파일 단계에서는 아래 명령이 돌아요.

```sh
# build_rom.py의 compile_hardware가 하는 일 (참고)
"$ANDROID_NDK_HOME"/toolchains/llvm/prebuilt/*/bin/aarch64-linux-android35-clang++ \
  -std=c++17 -O2 -fstack-protector-strong -Wall -Wextra -Werror -static-libstdc++ -fPIE -pie \
  -Wl,-z,relro,-z,now,-z,max-page-size=16384 -s templates/reader/service.cpp templates/reader/reader.cpp -o <stage>/npay-reader
kotlinc -jvm-target 1.8 -classpath "$JAR" sdk/src/main/kotlin -d <stage>/npay-hardware-sdk.jar
kotlinc -jvm-target 1.8 -classpath "$JAR:<stage>/npay-hardware-sdk.jar" sdk/src/cli/kotlin \
  -include-runtime -no-reflect -d <임시>/cli-runtime.jar
d8 --release --min-api 35 --lib "$JAR" --output <stage>/npay-diag.jar <stage>/npay-hardware-sdk.jar <임시>/cli-runtime.jar
```

빌드 명령에는 옵션을 기본값으로 적었어요.

```sh
"$PY" app/scripts/build_rom.py \
  --base "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.img" --out out/npay-gapps \
  --ndk "$ANDROID_NDK_HOME" --android-jar "$JAR" --d8 d8 --kotlinc kotlinc \
  --ime-apk "$DL/ime/HeliBoard_4.2-release.apk" \
  --lineage 23.2 --play include --keyboard-languages ko,en-US --screen-timeout never --adb off
rm "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.img"   # 푼 베이스는 지워도 돼요
```

결과 폴더 `out/npay-gapps/`에는 `system.img`, `manifest.json`, `npay-hardware-sdk.jar`, `npay-diag.jar`, `npay-reader`가 생겨요. 스크립트는 결과 폴더 옆 임시 폴더에서 만든 뒤 다 끝나야 이름을 바꿔요. `manifest.json`에는 프로필, 베이스 판과 해시, `system.img`의 크기와 SHA-256, 넣은 파일마다의 SHA-256, 옵션, build id, (있으면) Google 패키지와 키보드 정보가 들어가요. 7단계의 `install_rom.py`가 이 기록으로 이미지를 다시 확인해요. 설치 도우미는 빌드 이름을 물어 산출물 폴더의 `builds/<이름>`에 만들어요. 기본값은 `npay-gapps`(Play를 빼면 `npay-vanilla`, 22.2면 뒤에 `-22.2`)이고 이미 있으면 뒤에 시각을 붙여요. 이름은 영문·숫자·`.`·`_`·`-`만 받아요. 7단계는 빌드가 여럿이면 설치할 빌드를 물어요(기본값은 마지막으로 쓴 빌드).

### 반드시 확인할 것

- 해시를 기록한 베이스 아카이브와 HeliBoard APK의 SHA-256이 위에 적은 값과 같아요. 푼 이미지는 `build_rom.py`가 크기와 해시로 확인하고, 모르는 이미지면 멈춰요. 다른 베이스는 정책 구조와 서명 키가 달라 이 과정을 그대로 쓸 수 없어요.
- 완성된 이미지에 그 베이스의 `ro.lineage.version`이 있어요(23.2는 `/system/product/etc/build.prop`, 22.2는 `/system/build.prop`. 스크립트가 확인해요).
- GAPPS판은 product와 system_ext를 system 안에 둬요. `/system/system_ext/etc/init/config/skip_mount.cfg`에 `/product`, `/system_ext`가 있어야 순정 파티션이 이 디렉터리를 가리지 않아요(스크립트가 확인해요).
- 넣은 파일마다 모드, 소유자 `0`/`0`, `security.selinux` 라벨과 내용을 스크립트가 다시 읽어 확인해요. 특히 `/system/bin/npay-reader`는 `0755`, `npay_reader_exec`예요.
- macOS·Linux에서는 `e2fsck -fn`이 오류 없이 끝나요. `e2fsck`가 없으면 macOS·Linux에서는 빌드가 멈춰요.
- 기본 옵션으로 만든 결과 `system.img`는 23.2 GAPPS 20260524 베이스에서 3,391,889,408바이트, 22.2 GAPPS 20260105 베이스에서 3,287,355,392바이트예요. ext4img는 시각을 부모에서 물려받으므로 같은 입력과 옵션이면 이미지 해시도 같아요. `manifest.json`의 `system_sha256`과 대조해요.
- 이미지의 남은 공간이 넉넉하지 않아요(키보드까지 넣으면 블록 약 2,000개). 더 큰 파일을 넣으려면 이미지를 키우는 단계가 따로 필요해요.

## 7. ROM 설치

### 원리

| 순서 | 하는 일 | 이유 |
| --- | --- | --- |
| 1. 상태 확인 | bootloader에서 product, 슬롯, 언락 상태를 읽어요. | 다른 기기나 잠긴 기기에 쓰지 않아요. |
| 2. 백업·이미지 확인 | 세션의 백업 8개 파일을 `SHA256SUMS`와 대조하고(언락 전 USER 원본은 이 단계에서 쓰지 않아 크기만 봐요. 해시는 3단계와 5단계에서 확인했어요. 나머지는 해시를 대조하되, 통과한 파일의 크기·수정 시각·inode를 세션의 `.verified-sha256.json`에 남겨 바뀌지 않았으면 다시 읽지 않아요. 내용이 바뀌면서 이 셋이 그대로인 디스크 오류는 이 기록으로 잡지 못해요), `device.json`의 시리얼, vbmeta 헤더, `lpdump-a.txt`와 순정 system 크기를 봐요. 이미지는 EXT4 크기와 `manifest.json`의 크기·해시·베이스와 대조해요. | 망가진 백업이나 잘못 고른 이미지를 쓰지 않아요. |
| 3. fastbootd | `reboot fastboot`로 들어가 같은 시리얼, 슬롯 a, snapshot `none`, `system_a`가 논리·raw 파티션인지, super 크기가 맞는지 봐요. | 논리 파티션(system_a)은 fastbootd에서만 크기를 바꾸고 쓸 수 있어요. |
| 4. 공간 계산 | `main_a` 구성원의 현재 크기를 기기에서 읽어 합하고, 새 이미지가 들어갈 만큼 system_a를 키워요. | 새 이미지는 순정보다 약 1.6GB 커요. 그룹 한도를 넘으면 쓰기가 실패해요. |
| 5. 쓰기 | system_a를 쓰고, 처음 설치(`install`)면 userdata를 F2FS로 포맷해요. | 순정 userdata는 새 system과 맞지 않아요. 쓰기가 실패하면 포맷하지 않아요. |
| 6. vbmeta | bootloader로 돌아와 상태를 다시 읽고, **같은 기기의 순정 vbmeta_a**에 검증 해제 플래그를 붙여 써요. | 서명되지 않은 system을 부팅하게 해요. |
| 7. 재부팅 | `fastboot reboot` | |

### 공간 계산 코드

`app/scripts/install_rom.py`의 `flash`에서 공간을 계산하는 부분이에요.

```python
# install_rom.py의 flash 요약 — fastbootd에서 main_a 그룹의 공간을 계산하고 필요하면 system_a를 키워요.
SUPER = 9663676416                                   # 이 기기의 super 크기
members, limit = group_members(lpdump_text)          # lpdump-a.txt의 main_a 구성원과 그룹 한도(0은 한도 없음)
sizes = {name: device.size(name) for name in members}   # getvar partition-size:<이름>, 접두사 없는 16진수
assert sizes["system_a"] >= stock_system_size        # 지금 system_a가 순정보다 작으면 이상한 상태예요
used, growth = sum(sizes.values()), max(0, image_size - sizes["system_a"])
assert used + growth <= SUPER and (limit == 0 or used + growth <= limit), "main_a에 공간이 모자라요"
if growth:
    device.fb("resize-logical-partition", "system_a", str(image_size))
    assert device.size("system_a") >= image_size
```

### 실행

`install_rom.py`의 쓰기 동작은 세 가지이고, 시리얼이 붙은 `--confirm` 값이 있어야 써요. 설치 도우미는 경고 대화상자(예/아니요, 기본 '아니요')에서 '예'를 고르면 이 값을 채워요.

| 동작 | 하는 일 | `--confirm` |
| --- | --- | --- |
| `install` | 처음 설치. system_a, userdata 포맷, vbmeta_a | `ERASE-USERDATA:<시리얼>` |
| `update` | 같은 서명 키의 베이스로 만든 새 빌드로 바꾸기. userdata를 남겨요 | `KEEP-USERDATA:<시리얼>` |
| `restore` | 순정 system_a와 플래그 없는 순정 vbmeta_a로 되돌리기 | `RESTORE-A:<시리얼>` |

기기를 bootloader에 두고(4단계의 `enter_fastboot.py`) 먼저 `preflight`로 쓰지 않고 확인만 해요.

```sh
"$PY" app/scripts/install_rom.py preflight --serial "$SERIAL" --backups "$SESSION" --release out/npay-gapps
"$PY" app/scripts/install_rom.py install --serial "$SERIAL" --backups "$SESSION" --release out/npay-gapps \
  --confirm "ERASE-USERDATA:$SERIAL"
```

쓰기가 시작되면 멈추지 마세요. 오류가 나도 스크립트는 다시 시도하지 않고 멈춰요. 쓰기가 시작된 뒤에는 현재 모드와 마지막 성공 단계에 따라 복구 방법이 달라져요.

### 스크립트가 보내는 명령

`install_rom.py install`이 보내는 명령이에요. 매 명령 전에 그 시리얼 한 대만 연결돼 있는지 보는 일, 값 대조, 실패 판정은 스크립트가 해요.

```sh
fastboot -s "$SERIAL" reboot fastboot                    # fastbootd로
fastboot -s "$SERIAL" getvar is-userspace                 # yes
fastboot -s "$SERIAL" getvar snapshot-update-status       # none
fastboot -s "$SERIAL" getvar is-logical:system_a          # yes
fastboot -s "$SERIAL" getvar partition-size:system_a      # 공간 계산 (main_a 구성원마다)
fastboot -s "$SERIAL" resize-logical-partition system_a <system.img 바이트>   # 필요할 때만

fastboot -s "$SERIAL" -S 128M flash system_a out/npay-gapps/system.img
fastboot -s "$SERIAL" format:f2fs userdata                # install일 때만. 사용자 데이터가 모두 지워져요

fastboot -s "$SERIAL" reboot bootloader
fastboot -s "$SERIAL" getvar unlocked                     # yes, current-slot도 a인지 다시 봐요
fastboot -s "$SERIAL" --disable-verity --disable-verification flash vbmeta_a "$SESSION/stock-vbmeta_a.bin"
fastboot -s "$SERIAL" reboot
```

`update`는 `format:f2fs userdata`만 빼고 같아요.

### 순정으로 되돌리기

`restore`는 백업을 다시 검증한 뒤, fastbootd에서 `stock-system_a.img`를 system_a에 쓰고 bootloader에서 `stock-vbmeta_a.bin`을 **플래그 없이** vbmeta_a에 써요. 이 두 파티션만 되돌리며, 지워진 사용자 데이터나 원본 super 안의 바이트 단위 배치는 돌아오지 않아요. 실기기에서 실행한 적은 없어요.

```sh
"$PY" app/scripts/install_rom.py restore --serial "$SERIAL" --backups "$SESSION" --confirm "RESTORE-A:$SERIAL"
```

### 첫 부팅과 검증

ADB는 USB로 붙어요. 이 보드의 USB-C는 순정 상태로는 Android가 뜬 뒤 호스트 모드라 PC에 보이지 않아요. 그래서 USB 디버깅을 따라 하드웨어 스위치를 바꿔요. 켜지면 장치 모드, 꺼지면 호스트 모드예요(`npay-usb`). 무선 5555는 닫아요. [근거](trial-and-error.md#android가-뜬-뒤)

1. USB-C를 연결해 두고 부팅이 끝나기를 기다려요. 시리얼은 fastboot와 같아요.
2. ADB를 열어요. 기본값(`--adb off`)으로 만든 빌드는 ADB가 닫혀 있어서, 설치 도우미는 부팅 검증을 건너뛰고 아래 명령을 안내해요. 검증하려면 개발자 옵션에서 USB 디버깅을 켜요. 켠 상태는 재부팅해도 유지돼요. `--adb first-boot`면 **설치 직후 이 첫 부팅에서** 검증해요. 다음 부팅에 한 번 닫혀요.

```sh
ADB=<시리얼>                                # fastboot devices와 같은 값
"$PY" app/scripts/install_rom.py verify-boot --serial "$ADB" --release out/npay-gapps
adb -s "$ADB" shell npay-hw identity       # 카드 리더 모듈 신원, 예: NC1-KIS 0010, NC1-KIC 0012
```

`verify-boot`이 확인하는 값과 기대값이에요.

| 값 | 기대값 |
| --- | --- |
| `ro.lineage.version` | 빌드한 베이스의 값 (예: `23.2-20260524-GAPPS-EXT4-GSI`) |
| `sys.boot_completed` | `1` |
| `ro.boot.slot_suffix` | `_a` |
| `ro.build.version.sdk` / `release` | 23.2는 `36` / `16`, 22.2는 `35` / `15` |
| `ro.product.cpu.abi` | `arm64-v8a` |
| `init.svc.npay-reader` | `running` |
| `getenforce` | `Enforcing` |
| Google 패키지 (GAPPS판) | `com.google.android.gms`, `com.android.vending`, `com.google.android.gsf`가 모두 활성 |

### 빌드 옵션이 기기에서 적용되는 방식

init은 부팅이 끝날 때(`sys.boot_completed=1`) 6단계에서 빌드 옵션을 렌더링해 넣은 세 스크립트를 실행해요(`templates/boot/npay-defaults.rc`). `/system/bin/npay-adb`(ADB)와 `/system/bin/npay-keyboard`(키보드)가 root(우리 정책의 `npay_boot` 도메인, `templates/boot/npay-boot.cil`)로 차례로 끝까지 돌고, 그다음 `/system/bin/npay-defaults`가 shell 권한으로 돌아요. 따로 읽는 설정 파일은 없어요.

| 값 | 적용 시점 | 하는 일 |
| --- | --- | --- |
| 배터리 표시 100%, 충전 중 아님 | 매 부팅 | 본체 배터리가 없어 0%로 뜨는 표시를 덮어써요. 재부팅하면 풀려서 매번 다시 해요 |
| ADB `off` (기본) | 매 부팅 | USB 디버깅을 꺼요 |
| ADB `always` | 매 부팅 | 개발자 옵션과 USB 디버깅을 켜요 |
| USB 디버깅 (`--adb`) | 새 빌드의 첫 부팅(`first-boot`는 그다음 부팅도), `always`는 매 부팅 | `NPAY_BUILD`(build id)가 기기에 기록된 `npay_adb_build`와 다르면 `off`는 끄고 `first-boot`는 켜요. `first-boot`는 다음 부팅에 한 번 끄고 `npay_adb_closed`에 남겨요. 그 밖의 부팅은 사용자가 설정에서 바꾼 값을 그대로 둬요. `always`는 매 부팅 켜요 |
| 디버깅 시 루트 권한 사용 | 매 부팅 | ADB와 같은 판단으로 `/data/adbroot/enabled`를 맞춰요(`npay-adb`가 root로 써요) |
| USB-C 스위치 | `sys.usb.config`가 바뀔 때마다 | USB 기능에 `adb`가 있으면 `usbsel_device`를 장치 모드(1), 없으면 호스트 모드(0)로 둬요. 설정에서 USB 디버깅을 켜고 끄면 재부팅 없이 따라가요(`npay-usb`) |
| 무선 ADB | 매 부팅 | `service.adb.tcp.port`는 늘 0이라 5555는 열리지 않아요(`npay-adb`) |
| 화면 꺼짐 시간 | 옵션 묶음이 바뀔 때 한 번 | `screen_off_timeout`을 고른 값(ms, `never`는 `2147483647`)으로 맞춰요. `default`면 지금 값이 이 스크립트가 넣을 수 있는 값일 때만 `60000`으로 되돌려요 |
| 키보드 | 옵션 묶음이 바뀔 때 한 번 | HeliBoard를 기본 키보드로 하고 AOSP 키보드를 꺼요. 고른 배열을 켠 설정 파일을 앱 데이터에 복사해요 |

"옵션 묶음"은 화면·키보드 값과 키보드 설정 파일의 지문(`NPAY_KEYBOARD_PREFS`, 설정 템플릿이 바뀌면 달라져요)을 이은 표시예요. 같은 옵션으로 다시 빌드해 올리면 적용하지 않으니, 사용자가 나중에 바꾼 값이 남아요. build id는 같은 입력과 같은 컴파일 결과면 같으므로, 같은 빌드를 다시 올리면 `first-boot` ADB가 다시 열리지 않아요. userdata를 지우는 `install`은 기록도 지우므로 다시 열려요. `off`와 `first-boot`에서 USB 디버깅을 손으로 켜도 다음 부팅에 다시 꺼져요.

**보안 주의**: ADB가 켜져 있으면 USB-C에 케이블을 꽂은 누구나 **승인 없이** 셸을 얻고, `first-boot`·`always`에서는 디버깅 시 루트 권한 사용까지 켜져 `adb root`로 root 셸도 얻어요. 무선 5555는 열지 않으니 네트워크로는 들어올 수 없어요. 설치 도우미는 `always`를 고르면 경고로 한 번 더 확인하고, 거절하면 `off`로 돌려 다시 물어요. `first-boot`라면 검증 뒤 한 번 재부팅해 닫아 두세요. [연결 기록](trial-and-error.md#android가-뜬-뒤)

### 반드시 확인할 것

- `preflight`가 통과해요. 압축을 풀어 온 세션이면 특히 해시 대조를 건너뛰지 마세요(스크립트는 건너뛰지 않아요).
- 매 명령에 그 시리얼을 넘겨요. 모드를 바꿀 때마다 USB가 잠시 사라졌다 다시 잡히므로, 다음 명령 전에 `fastboot devices`에 그 시리얼 한 대만 있어야 해요.
- fastbootd에서 `current-slot`이 `a`, `snapshot-update-status`가 `none`, `is-logical:system_a`가 `yes`, `partition-size:super`가 `240000000`(16진수)이에요.
- `partition-size` 값은 접두사 없는 16진수예요. 10진수로 읽으면 크기를 잘못 계산해요.
- 쓰는 vbmeta는 **이 기기에서 읽은** `stock-vbmeta_a.bin`이에요. 다른 기기나 다른 버전의 vbmeta를 쓰지 마세요.
- `fastboot`가 vbmeta를 쓰기 전에 `Failed to fetch first … bytes of super partition`을 출력하는 것은 이 bootloader에서 무해해요. 그 뒤 `OKAY`가 나오면 기록된 거예요. 스크립트는 이 줄만 빼고 실패를 판정해요. 다른 `FAILED`가 나오면 다음으로 넘어가지 마세요.
- 쓰기 도중 실패하면 다시 시도하기 전에 지금 모드(bootloader인지 fastbootd인지)와 마지막으로 성공한 명령을 확인해요. fastbootd에 있으면 `reboot bootloader`로 돌아올 수 있어요.
- 첫 부팅에서 `verify-boot`가 통과해요. fastboot의 `OKAY`는 쓰기가 끝났다는 뜻일 뿐이에요.

## 이후

- **새 이미지로 바꾸기**: 6단계로 새 이미지를 만들고, `adb reboot bootloader` 또는 어댑터를 다시 꽂아 bootloader에 들어간 뒤 `install_rom.py update`를 해요. 서명 키가 다른 베이스(예: 20261207판)로 옮길 때는 `install`로 userdata까지 지워요.
- **순정으로 되돌리기**: 백업 zip을 풀고 7단계의 "순정으로 되돌리기"를 따라요.
- **앱에서 카드 리더 쓰기**: `"$PY" app/scripts/build_sdk.py`로 `out/sdk/npay-hardware-sdk-2.0.0.jar`와 `-sources.jar`를 만들어 앱에 넣어요. 버전은 `sdk/VERSION`에서 읽고, 같은 입력이면 같은 jar가 나와요. 사용법은 [README의 Kotlin SDK 절](../README.md#kotlin-sdk)에 있어요.

## 문제 해결

| 증상 | 원인과 조치 |
| --- | --- |
| `Handshake failed` 반복 | 이전 시도의 `0E8D` 장치가 남았어요. 어댑터를 뽑아 두었다가 다시 꽂아요. |
| "처음부터 BROM으로 잡혔어요" | RAM Preloader가 없는 상태예요. 전원을 다시 넣어 Preloader부터 시작해요. |
| BROM 단계에서 `Access denied`, `USBError(5)` | macOS에서 root 없이 실행했어요. `sudo`로 실행하거나 `"$PY" -m app.cli brom_unlock ...`으로 불러요. |
| `import mtkclient`에서 libfuse 오류 | `sys.modules["mfusepy"] = None`이 import보다 먼저 와야 해요. 저장소 스크립트는 그렇게 돼 있어요. |
| crash 뒤 `Device disconnected` | mode 0이 아닌 crash를 보냈어요. `brom_unlock.py`처럼 mode 0만 써요. |
| `enter_fastboot.py` 시간 초과 | 단말이 Android로 켜져 있으면 USB에 보이지 않아요. 어댑터를 뽑았다 꽂고, 화면이 꺼져 있으면 전원 버튼을 3초 이상 눌러요. |
| Windows에서 Preloader나 fastboot 장치를 못 찾음 | WinUSB 드라이버가 그 모드에 묶이지 않았을 수 있어요. `work\drivers\winusb.log`를 보고 1단계의 `winusb.ps1`을 다시 돌려요. |
| `build_rom.py`가 베이스를 모른다고 멈춤 | 크기나 SHA-256이 6단계 표의 세 베이스와 달라요. 아카이브를 다시 받아요. |
| `ext4img`가 이미지 기능을 거절 | 지원하지 않는 ext4 기능(`metadata_csum` 등)이 있는 이미지예요. 이 과정은 표의 베이스만 다뤄요. |
| macOS·Linux에서 `e2fsck`가 없다고 멈춤 | e2fsprogs를 설치하고 PATH에 `e2fsck`를 넣어요(Homebrew는 `$(brew --prefix e2fsprogs)/sbin`). |
| `install_rom.py`의 공간 부족 | 이 기기 기준으로는 생기지 않았어요. 다른 보드인지 확인해요. |
| ADB 연결 실패 | 같은 네트워크인지, IP가 맞는지 봐요. `off`(기본) 빌드는 USB 디버깅을 손으로 켜야 해요(켜면 유지돼요). `first-boot` 빌드는 설치 뒤 한 번 재부팅하면 닫혀요. |

## 확인한 범위 (2026-12-13)

- **실기기**: 2026-12-08~09에 한 대의 단말에서 백업, 언락, 설치, 부팅 검증까지 마쳤어요. 지금의 `app/scripts/`로 옮기기 전의 스크립트로 했고, 지금 실행기와 설치 도우미로 기기 단계(언락 전 백업, 언락, 설치)를 실기기에서 다시 돌려 보지는 않았어요.
- **macOS arm64**: 실행기(Python 받기, Python 환경, 창 백그라운드 실행, CLI 세션 연결)와 호스트 테스트 148개가 통과했어요. 실제 GAPPS GSI로 ext4img 빌드를 예전 debugfs 빌드와 대조했어요(6단계).
- **Windows**: 코드만 있어요. `NpayConnect.ps1`, `winusb.ps1`, WinUSB 드라이버, Preloader USB 경로(libusb로 READY→FASTBOOT), Windows용 `.cmd`·`.bat` 도구 호출은 **한 번도 실행하지 못했어요.**
- **Linux**: 확인하지 않았어요.
- **빌드 옵션의 기기 동작**(ADB `first-boot`가 다음 부팅에 닫히는 것 등)은 호스트에서 셸 스크립트 테스트로만 확인했고, 실기기에서는 확인하지 않았어요.
- 순정 복구(`restore`)는 실기기에서 실행한 적이 없어요.
- 이 문서의 코드 블록은 스크립트를 줄인 발췌라서 따로 실행해 보지 않았어요. 스크립트 자체는 합성 USER·super 이미지, 합성 ext4 이미지, 모의 fastboot로 호스트 테스트를 해요.
- "손으로 받기" 명령을 그대로 따라 도구를 설치하는 과정은 실행해 보지 않았어요.
