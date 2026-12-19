한국어 · [English](trial-and-error.en.md)

# 시행착오 기록

2026-12-08~09에 Npay Connect 단말 한 대(`s1551_public_combo`, MT6768)를 macOS 호스트에서 언락하고, LineageOS 22.2 GSI에 리더 서비스를 얹은 ROM을 올리며 겪은 일에서 시작한 기록이에요. 그 뒤 2026-12-15까지의 일(두 번째 기기인 KICC 단말, Windows 호스트, LineageOS 23.2를 기본 버전으로 바꾼 일)도 주제별로 더했어요. 지금도 유효한 사실과 결정, 다시 겪지 않으려는 실패만 남겼어요. 날짜가 붙은 서술은 그 시점의 기록이고, 지금 동작과 다르면 바로 옆에 적어 뒀어요. 사용법은 [README](../README.md)에, 처음 쓰는 사람을 위한 설명은 [입문 안내](general-guides.md)에 있어요. 본문의 "howto N절", "hardware N절"은 참고 기기의 이전 기록이고, 2026-12-13에 저장소에서 지웠어요.

시리얼, ME_ID, SOC_ID, eMMC CID, 기기의 네트워크 주소, 백업 해시는 저장소에 두지 않아요.

## 목차

- [USB 연결](#usb-연결): Preloader에서 fastboot로, bootloader 값, Android가 뜬 뒤의 USB-C와 ADB
- [순정 백업](#순정-백업): fastboot로 읽을 수 없는 이유, 실제로 쓴 경로
- [BROM 진입과 언락](#brom-진입과-언락): 시도 순서, 실행기, 언락 전 백업, 언락, crash가 BROM으로 가지 않는 경우
- [이미지 제작](#이미지-제작): 조립 방법, Google 서비스판, 23.2 기본 버전, 더 새 보안 패치
- [설치와 복구](#설치와-복구): 설치 스크립트의 단계, 부팅 검증을 뺀 이유, 2026-12-09 실기기 설치
- [부팅 뒤 기본값](#부팅-뒤-기본값): USB 디버깅 기본값, 23.2의 root 부팅 스크립트, 배터리 표시, 홈 화면, 한국어 키보드
- [카드 리더와 LED](#카드-리더와-led): 호출 경로, 계약, 실기기에서 고친 것, 순정 앱 대조, VAN별 펌웨어, LED와 부저, IR LED
- [설치 도우미](#설치-도우미): 창 조작과 임시 작업 폴더, Windows, ROM 빌드 분리와 창 디자인 v3
- [검증](#검증): 호스트 테스트, 실기기 관측
- [확인하지 못한 것](#확인하지-못한-것)

### 결정 한눈에 보기

기록에 남은 결정을 날짜순으로 모았어요. 누가 왜 정했는지는 각 절에 있어요.

| 날짜 | 결정 | 절 |
| --- | --- | --- |
| 언락 뒤 | 다시 잠그지 않고, LK(Orange State 경고)를 건드리지 않아요. | [언락 뒤에 정한 것](#언락-뒤에-정한-것) |
| 날짜 기록 없음 | 2026-12 패치의 Android 15 베이스(20261207)는 만들어만 보고 설치하지 않아요. | [더 새 보안 패치 조사](#더-새-보안-패치-조사) |
| 날짜 기록 없음 | 기본 키보드 설정에서 네 항목(`theme_style` 등)을 빼요. | [한국어 키보드](#한국어-키보드) |
| 2026-12-13 | USB 디버깅을 빌드 옵션 `--adb`로 정하고 기본값을 `off`로 해요. | [USB 디버깅 기본값이 바뀐 과정](#usb-디버깅-기본값이-바뀐-과정) |
| 2026-12-13 | 기기에 쓰기 전 경고 대화상자(기본 '아니요')로 확인해요. | [설치 스크립트의 단계](#설치-스크립트의-단계) |
| 2026-12-13 | 창 버튼을 '다음'·'멈춤' 두 개로 줄이고 큰 파일을 OS 임시 폴더에 모아요. | [창 조작과 임시 작업 폴더](#창-조작과-임시-작업-폴더-2026-12-13) |
| 2026-12-13 | 키보드 배열 목록을 빌드 옵션 `--keyboard-languages`로 정해요. | [한국어 키보드](#한국어-키보드) |
| 2026-12-13 | 이미지 편집을 debugfs에서 순수 Python 편집기(`ext4img.py`)로 바꿔요. | [출발점과 조립 방법](#출발점과-조립-방법) |
| 2026-12-14 | 배터리 아이콘 숨김 옵션(`--battery-icon`)을 없애요. | [배터리 표시](#배터리-표시) |
| 2026-12-14 | KICC 기기의 홈 화면 배치와 키보드 설정(숫자 줄, 진동, 키 소리)을 기본값으로 해요. | [홈 화면 기본 배치](#홈-화면-기본-배치-2026-12-14), [한국어 키보드](#한국어-키보드) |
| 2026-12-14 | 리더 소켓을 SDK를 쓰는 모든 앱에 열어요. | [호출 경로](#호출-경로) |
| 2026-12-14 | 창의 기록을 `work/logs/`에도 남겨요. | [Windows에서 고친 것](#windows에서-고친-것-2026-12-14) |
| 2026-12-14~15 | USB-C 스위치가 USB 디버깅을 따라가고, 빌드 옵션은 새 빌드의 처음 상태만 정해요. | [Android가 뜬 뒤](#android가-뜬-뒤) |
| 2026-12-15 | LineageOS 23.2를 기본 버전으로, 22.2는 이전 버전으로 남겨요. | [23.2를 기본 버전으로](#232를-기본-버전으로-2026-12-15) |
| 2026-12-15 | 설치 마지막의 ADB 부팅 검증을 없애요. | [부팅 검증을 뺀 이유](#부팅-검증을-뺀-이유-2026-12-15) |
| 2026-12-15 | ROM 빌드를 설치 흐름에서 빼 'ROM 빌드' 메뉴와 `app.cli build`로 따로 하고, 6단계 ROM 설치는 만든 빌드 중 고르거나 그 자리에서 빌드해요. 창은 v3 디자인(초록 강조색 하나)으로 바꿔요. | [ROM 빌드 분리와 창 디자인 v3](#rom-빌드-분리와-창-디자인-v3-2026-12-15) |
| 2026-12-20 | 흑백 카메라(0번)가 열려 있는 동안 IR LED를 켜는 `npay-ir` 서비스를 넣고, Aperture는 고치지 않아요. | [IR LED와 흑백 카메라](#ir-led와-흑백-카메라-2026-12-20) |

## USB 연결

### Preloader에서 fastboot로

전원이 들어온 기기를 USB-C로 연결하면 Mac에는 `0e8d:2000 MT65xx Preloader`만 잠깐 보여요. 이때 `fastboot devices`와 ADB 목록은 비어 있어요.

- Preloader 포트는 열기·읽기가 시간 초과되거나 macOS가 `Device not configured`를 돌려줘요. 같은 핸들을 계속 두드리지 않고 새로 연결되는 포트를 기다려요.
- 부팅 모드 선택 신호를 실제로 읽은 다음에만 fastboot 선택 요청을 보내요. 이 순서를 `app/scripts/enter_fastboot.py`로 만들었어요.
- USB 식별자는 관측을 시작하는 단서로만 쓰고 성공은 fastboot 명령의 응답으로 판정해요. howto 3·8절
- 화면이 꺼진 기기는 정격 어댑터를 꽂고 좌측 상단 전원 버튼을 3초 이상 눌러야 켜져요. 짧게 누르면 켜지지 않아요. [Npay 전원 켜기 안내](https://guide.naverfincorp.com/27d6e3d1c00b8117bc44eee175159cff)

### bootloader가 답하는 값

| getvar | 실측 |
| --- | --- |
| product | bootloader `s1551_public_combo`, fastbootd `Npay_connect` |
| is-userspace / current-slot | bootloader `no` / `a`, fastbootd `yes` / `a` |
| unlocked / secure | 언락 전 `no` / `yes`, 언락 후 `yes` / `no` |
| partition-size:vbmeta_a | `800000` (16진수, 8,388,608바이트) |
| partition-size:super | `240000000` (16진수, 9,663,676,416바이트) |
| has-slot:system | 미지원 응답 |

`partition-size`는 접두사 없는 16진수로 와요. 자동 진법 변환으로 읽으면 `800000`이 10진수로도 해석되므로, 접두사가 있든 없든 16진수로 처리해요. `has-slot:system`이 미지원이라 설치 조건은 `current-slot`과 fastbootd의 `is-logical:system_a`로 봐요.

### Android가 뜬 뒤

순정 상태로는 LineageOS가 뜬 뒤 USB-C가 Mac에 열거되지 않아요. Preloader(`0e8d:2000`), BROM(`0e8d:0003`), bootloader fastboot(`0e8d:201c`), fastbootd에서는 열거돼요. 그래서 처음에는 부팅된 기기에 네트워크로만 ADB를 붙였어요.

- **원인 (2026-12-14)**: 보드의 USB-C 앞에 하드웨어 스위치 `/sys/class/xcusb_class/usbsel_device`(`1:usb device 0:host mode`)가 있고, 순정 이미지는 이를 호스트 모드(`cur:0`)로 둬요. USB 디버깅을 켜면 소프트웨어는 다 준비돼 있었어요(`sys.usb.config=adb`, 가젯 UDC `musb-hdrc`, `sys.usb.ffs.ready=1`). 다만 컨트롤러가 `not attached`였어요. root로 `1`을 쓰자 바로 `configured`가 되고 Mac에 `0E8D:201C`로 USB ADB가 잡혔어요. 같은 클래스에 `hub_power_on`, `rj9_power_out`도 있고, 순정 `naverInit.sh`에는 부팅 뒤 이 스위치를 바꾸던 코드가 주석으로 남아 있어요.
- **지금 (2026-12-15)**: USB-C 스위치는 USB 디버깅을 따라가요. init이 `sys.usb.config`가 바뀔 때마다 `npay-usb`(root, `npay_boot`)를 띄우고, USB 기능에 `adb`가 있으면 장치 모드(1), 없으면 순정과 같은 호스트 모드(0)로 둬요. 개발자 옵션에서 켜고 끄면 재부팅 없이 바뀌어요. 무선 5555는 늘 닫아요(`service.adb.tcp.port=0`, 이미 떠 있으면 adbd 재시작, `npay-adb`). 장치 모드 동안에는 USB-C에 꽂는 주변기기를 쓸 수 없어요. 이때 7단계 부팅 검증은 fastboot와 같은 시리얼로 USB ADB에 붙었어요(부팅 검증은 같은 날 없앴어요. [부팅 검증을 뺀 이유](#부팅-검증을-뺀-이유-2026-12-15)).
- **실기기 확인 (2026-12-15, 23.2 GAPPS, ADB `always`, update)**: 부팅 뒤 `npay-usb`가 돌아 스위치가 `cur:1`, `sys.usb.config=adb`였고 부팅 스크립트 네 개가 모두 끝났어요. 사용자가 개발자 옵션에서 USB 디버깅을 끄자 약 1초 안에 Mac의 USB 장치 목록에서 단말이 사라졌고(호스트 모드), 다시 켜자 10초 안에 `Npay_connect`로 나타나 ADB가 붙었어요(장치 모드). 23.2는 `ro.adb.secure=1`이라 처음 연결할 때 단말에서 승인했어요.
- **바뀐 과정 (2026-12-14~15)**: 처음에는 `npay-adb`가 ADB를 켜는 부팅에만 장치 모드로 두었어요. 그래서 `off` 빌드에서 USB 디버깅을 손으로 켜도 PC에 보이지 않았고 다음 부팅에 다시 꺼졌어요. 사용자가 '늘 장치 모드'를 검토했다가, USB-C 주변기기를 쓰지 못하게 되는 점 때문에 'USB 디버깅을 따라가기'로 정했어요. 같은 때 빌드 옵션은 새 빌드의 처음 상태만 정하고, 그 뒤 사용자가 바꾼 USB 디버깅은 재부팅해도 유지하기로 했어요([USB 디버깅 기본값이 바뀐 과정](#usb-디버깅-기본값이-바뀐-과정)).

#### 무선 ADB를 쓰던 때의 기록

USB-C 스위치를 찾기 전(2026-12-14 이전)의 기록이에요. 지금은 무선 5555를 늘 닫아요.

- 순정 vendor의 `init.project.rc`가 userdebug 빌드에서 `service.adb.tcp.port`를 5555로 둬요. GSI는 userdebug이고 `ro.adb.secure=0`이라, USB 디버깅이 켜져 있으면 TCP 5555에서 승인 없이 연결돼요.
- **같은 네트워크의 누구나 ADB 셸로 들어올 수 있어요.** 개발자 옵션의 "디버깅 시 루트 권한 사용"까지 켜져 있으면 root도 얻어요. 사용자는 처음에 이 상태를 그대로 두기로 했어요. 그 뒤 기본값이 바뀐 과정은 [USB 디버깅 기본값이 바뀐 과정](#usb-디버깅-기본값이-바뀐-과정)에 있어요. 그때는 신뢰할 수 없는 네트워크에 연결할 때 USB 디버깅을 끄라고 안내했어요.
- USB 디버깅을 끄면 5555가 닫히고 기기는 ping에만 응답해요. 다시 켜면 재부팅 없이 열려요. 한 번은 이것을 `adb root` 직후의 끊김으로 잘못 짐작했어요.
- 무선 디버깅으로 붙은 경우 `adb root`로 adbd가 다시 뜨면 포트가 바뀌어요. `adb mdns services`의 `_adb-tls-connect` 항목에서 새 포트를 찾아요.
- `adb reboot bootloader`로 bootloader에 들어가면 USB fastboot가 잡혀서 전원을 뽑지 않고 다시 플래시할 수 있어요.
- 화면을 `input swipe`나 `uiautomator`로 자동 조작하면 사용자가 보는 화면이 움직여요. 값은 `settings`, `getprop`, `dumpsys`로 읽고 쓰고, 화면에서만 되는 토글은 사용자에게 부탁해요.

## 순정 백업

### fastboot로는 읽을 수 없어요

잠긴 상태에서 두 fastboot 모드를 모두 시험했는데 받은 데이터는 0바이트였어요.

- bootloader: `getvar max-fetch-size`가 미지원이고 `fastboot fetch vbmeta_a`도 지원되지 않는다는 오류로 끝났어요.
- fastbootd: `max-fetch-size`에 `fetch not supported on user builds`로 답했어요. `vendor_boot_a`와 `system_a` 첫 4KiB 읽기도 실패했어요. [AOSP fastbootd의 fetch 조건](https://source.android.com/docs/core/architecture/bootloader/fastbootd)

`partition-size` 같은 용량 조회로는 내용을 읽었는지 알 수 없으니 실제 데이터를 읽고 크기를 확인한 파일에만 백업 이름과 해시를 붙여요.

### 제조사가 공개한 도구는 없어요

2026-12-08에 Npay와 제조사 공개 자료에서 이 단말의 순정 OS를 읽어 내는 도구를 찾았지만 없었어요.

- 국립전파연구원 등록: 모델 `Npay connect 1`, 파생 모델 `Npay connect Face 1`, 인증번호 `R-R-Npay-NPC0108`, 제조사 하나시스. fastboot 제품명은 등록에 없어 실물 대조 기준은 본체 라벨의 인증번호예요. [인증 기록](https://www.rra.go.kr/ko/license/A_b_popup_keyno.do?key_no=R-R-Npay-NPC0108)
- 하나시스 다운로드센터에서 `Npay`, `NPC0108`, `S1551`, `네이버` 검색은 모두 0건이었어요. 같은 검색에서 `백업`은 2건이 나와 검색 기능 자체는 동작했어요. HanaRecovery는 Windows POS·키오스크용이에요. [다운로드센터](https://www.hanasis.com/ko/support/download.aspx) · [HanaRecovery](https://hanassos.com/hanarecovery/)
- 이 모델용 DA의 공식 배포처도 찾지 못했어요. 실제로는 mtkclient에 포함된 `MTK_DA_V5.bin`을 썼어요.

### 실제로 쓴 경로와 보관

언락 전 eMMC 전체는 BROM·DA 경로로 읽었어요(다음 절). 그 USER 사본에서 `app/scripts/stock_backup.py`가 설치 스크립트용 `stock-system_a.img`, `lpdump-a.txt`, `device.json`을 만들어요.

- macOS에 `lpdump`가 없어 스크립트가 super의 LP 메타데이터(10.2, 슬롯 3개)를 체크섬까지 확인한 뒤 lpdump와 같은 형식으로 써요. 다만 AOSP `lpdump`의 실제 출력과는 대조하지 않았어요.
- 이 기기의 순정 `system_a`는 1,649,479,680바이트(`0x62511000`)로, 참고 기기의 1,679,482,880바이트와 달라서 백업 검사기는 고정 크기 대신 같은 기기 `lpdump-a.txt`의 system_a 섹터 범위로 길이를 계산해요. 뽑아낸 이미지는 EROFS 매직으로 시작해요. main_a 구성원은 7개, 그룹 한도는 9,661,579,264바이트예요.
- 세션 폴더는 33GB라 사용자가 `unlock-20261208-183704.zip`(4.0GB)으로 압축하고 폴더를 지웠어요. zip은 저장소 밖에 보관해요. **이 zip이 순정으로 돌아갈 수 있는 유일한 사본이에요.** 지금의 설치 도우미는 순정 백업 단계에서 세션을 산출물 폴더의 `backups/npay-connect-<시리얼>.zip`으로 묶고, 다시 읽어 해시 기록과 대조해요.
- `install_rom.py`는 백업 폴더의 파일을 해시로 검증하므로 설치·복구 전에 zip을 풀어야 하는데 풀 때 33GB가 필요해요. 플래시할 때마다 임시로 풀고 끝나면 푼 폴더를 지웠고, 매번 해시 검증을 통과했어요.

같은 USER 사본에서 순정 소프트웨어도 꺼냈어요. super의 LP 메타데이터로 `system_a`, `system_ext_a`, `vendor_a`, `product_a`를 잘라 EROFS를 풀고 `NaverFactory`, `nPayment`, `Midtest_S1551`, `nPayConnect` APK를 JADX로 디컴파일했어요. 디컴파일 결과와 `NaverFactory`의 MCU 펌웨어 자산은 gitignore된 `archived/stock-analysis/`에 남겼고, 잘라 낸 파티션은 공간 때문에 지웠어요. 대조 결과는 [카드 리더와 LED](#카드-리더와-led)에 있어요.

## BROM 진입과 언락

언락 전 이 기기는 `unlocked=no`, `secure=yes`였고 `flashing get_unlock_ability`가 `0`이었어요. 순정 OS에서 설정이나 개발자 옵션에 들어갈 수 없어 표준 fastboot 언락 경로가 없었어요. 대신 macOS에서 Preloader → BROM → DA로 내려가 언락 전 eMMC 전체를 먼저 읽고 seccfg의 lock state를 1에서 3으로 바꿨어요. 흐름은 howto 5~8절과 같고, 여기에는 macOS에서 달라진 점과 실패한 시도를 적어요.

기기에 쓴 것은 seccfg 파티션뿐이에요. Format All, RPMB·efuse 쓰기, seccfg 수동 바이트 패치, 다른 기기의 Preloader는 쓰지 않았어요.

### 환경

| 항목 | 값 |
| --- | --- |
| 호스트 | macOS arm64, Python 3.12 venv, libusb(pyusb) |
| mtkclient | 2.1.4, 커밋 `f591dcffa90684ea6e6973c373dd06a8a0a5c640`. howto의 Windows 사례(`cd25cf9c…`)와 다른 커밋이에요. |
| DA | mtkclient에 포함된 `MTK_DA_V5.bin` (XFlash) |
| 기기 | MT6768/MT6769, HW code 0x707, eMMC USER 0x748000000, boot1·boot2·RPMB 각 0x400000, GPT 52개 |
| 전원 | 12V 어댑터와 USB-C를 함께 연결. 볼륨 버튼 없음 |

### 시도 순서

| 시도 | 결과 | 조치 |
| --- | --- | --- |
| mtkclient import | `OSError: Unable to find libfuse` | 실행기에서 `sys.modules["mfusepy"] = None`으로 FUSE 마운트 기능만 꺼요. |
| Preloader에서 바로 DA | target config는 0x0(SBC·SLA·DAA 모두 False)인데 DA 1단계가 `DAA_SIG_VERIFY_FAILED (0x7024)`로 거부됐어요. | Preloader가 보고하는 값과 실제 동작이 달라요. BROM으로 내려가야 해요. |
| crash 후 BROM에서 DA | `upload_data failed … 0x1d18` 뒤 `0E8D:0003`으로 재열거되고 BROM handshake가 됐어요(target config 0xe0). DA 1단계와 sync까지 갔지만 `No preloader given`으로 DRAM 설정 없이 2단계에서 멈췄어요. | BROM이 SBC·SLA·DAA를 False로 보고해 mtkclient가 RAM Preloader 추출을 건너뛰어요. 추출을 명시적으로 호출해야 해요. |
| BROM에서 kamakiri (root 아님) | `[Errno 13] Access denied`, `USBError(5)` | macOS 커널 CDC 드라이버가 인터페이스를 잡고 있어요. sudo로 실행해요. |
| Preloader에서 `read32(0x200000)` | `CRYPTO_INIT_FAIL (0x1000)`. 이어진 crash는 BROM에 닿지 못하고 `Device disconnected`로 끝났어요. | 이 경로는 버렸어요. Preloader에서는 crash만 해요. `read32` 없이도 같은 증상이 나온 적이 있어 `read32`가 원인이었다고 단정할 수는 없어요. |
| sudo로 같은 경로 | kamakiri 통과, RAM Preloader 321,628바이트 추출, DRAM 설정, DA 2단계, eMMC 정보와 GPT 조회 | 이후 백업과 언락에 이 경로를 썼어요. |

실패한 시도 뒤에는 멈춘 `0E8D:0003` 또는 `0E8D:2000` 장치가 USB에 남아 다음 실행이 `Handshake failed`를 반복했어요. 전원 버튼을 길게 눌러도 풀리지 않았고 12V 어댑터를 뽑아야 했어요. 그래서 실행기는 `0E8D` 장치가 USB에서 사라진 것을 확인한 다음에 새 Preloader를 기다려요.

### 실행기

mtkclient 소스는 고치지 않고 실행 전에 두 메서드를 바꿔 끼웠어요. DA 명령이 처음 장치를 설정할 때 아래 순서를 강제해요. mtkclient의 `--crash` 옵션은 DA 명령에서 쓰이지 않아 대신할 수 없었어요.

```python
def configure_da(self, mtk):
    if mtk is None or mtk.reinited or mtk.config.preloader is not None:
        return _configure_da(self, mtk)
    if mtk.config.is_brom:
        sys.exit(4)                 # RAM Preloader가 없는 상태. 전원을 다시 넣는다.
    mtk = mtk.crasher()             # Preloader → BROM (0x1d18 오류 뒤 0003 재열거)
    if not mtk.config.is_brom:
        sys.exit(2)
    mtk = mtk.bypass_security()     # kamakiri, mt6768_payload.bin. macOS에서는 root 필요
    self.mtk = mtk
    preloader = self.dump_preloader_ram(write_preloader_to_file=True)
    if not preloader:
        sys.exit(3)
    mtk.config.preloader = preloader  # 같은 기기의 EMI로 DRAM 설정
    return _configure_da(self, mtk)
```

`0E8D:2000`에 한해 `usb.core.Device.is_kernel_driver_active`가 False를 돌려주게 했어요. Preloader 단계는 root 없이도 통신이 됐고, 커널 드라이버를 떼면 장치가 다시 열거되어 짧은 Preloader 창을 놓칠 수 있기 때문이에요. BROM 단계는 원래 동작대로 드라이버를 떼요.

실기기 작업은 `archived/unlock-runner/`(gitignore)에 남긴 실행기와 명령 목록으로 했고, 그 뒤 `app/scripts/brom_unlock.py` 한 파일로 옮겼어요. 옮기면서 하위 명령(`probe`, `backup`, `check`, `unlock`)을 만들고 seccfg·vbmeta_a 위치를 고정 오프셋 대신 USER 사본의 GPT에서 읽게 했어요. 이미 있는 백업과 `seccfg-after.bin`도 덮어쓰지 않게 했어요. 옮긴 스크립트는 `check`를 실제 백업으로, `probe`를 언락된 같은 기기에서 확인했어요. `backup`과 `unlock`은 옮긴 뒤 실기기에서 실행하지 않았어요.

### 언락 전 백업

```
printgpt
r seccfg ./seccfg-before.bin
r vbmeta_a ./stock-vbmeta_a.bin
rf ./emmc_boot1.bin --parttype boot1 --length 0x400000
rf ./emmc_boot2.bin --parttype boot2 --length 0x400000
rf ./emmc_user_full.bin
```

`rf --parttype boot1`은 길이를 주지 않으면 USER 크기를 쓰려 하므로 `--length 0x400000`을 명시했어요. USER 31,272,730,624바이트를 읽는 데 약 80분이 걸렸어요. howto의 사례는 USER·boot1·boot2 사본이 잠금 변경 **후** 시점이었고 이번에는 모두 변경 **전**에 읽었어요.

쓰기 전에 파일만으로 아래를 확인했고 하나라도 어긋나면 언락으로 넘어가지 않게 했어요.

- boot1·boot2는 각 4,194,304바이트, `EMMC_BOOT` 헤더, 두 파일의 내용이 같아요.
- USER 사본의 GPT 헤더 CRC와 항목 CRC가 맞고, 백업 GPT가 사본의 마지막 섹터에 있으며, 파티션 52개가 읽혀요.
- `seccfg-before.bin`은 v4(magic `4d4d4d4d`), lock state 1, dm-verity state 0이에요.
- USER 사본 안의 seccfg(0x18000000)와 vbmeta_a(0x8208000) 구간이 따로 읽은 파일과 바이트 단위로 같아요.
- `boot_a`는 `ANDROID!`, `stock-vbmeta_a.bin`은 `AVB0`, `super`는 LP geometry 매직으로 시작해요.

B 슬롯의 `boot_b`, `vendor_boot_b`, `md1img_b`, `vbmeta_b`는 0으로 채워져 있었고 `userdata`도 대부분 0이었어요. 읽기 오류와 구분할 독립 근거는 없지만 로그에 읽기 오류가 없고 A 슬롯과 보안 파티션에는 데이터가 있어요.

### 언락

```
da seccfg unlock
r seccfg ./seccfg-after.bin
```

`da seccfg` 직전에 기기의 seccfg를 다시 읽어 `seccfg-before.bin`과 대조하고, 다르면 쓰지 않고 끝내도록 했어요. 다른 기기가 연결됐거나 상태가 바뀐 경우를 막기 위해서예요. `--critical`은 주지 않았어요.

| 시각(12-09) | 결과 |
| --- | --- |
| 09:19 | DA 1단계를 보내는 중 `USBError(None, 'Other error')`로 끝났어요. seccfg 대조와 쓰기 단계에 닿지 않았어요. 원인은 확인하지 못했어요. |
| 09:30 | 전원을 다시 넣고 같은 스크립트를 실행했어요. 대조 일치, `Detected V4 Lockstate`, `Successfully wrote seccfg`, 재읽기까지 28초가 걸렸어요. |

`seccfg-after.bin`은 v4, lock state 3, dm-verity state 0이에요. 언락 전 파일과 다른 바이트는 0xc~0x3b 범위의 33개로, lock state 필드와 그 뒤의 해시 구간이에요. DA가 떠 있는 기기에 root 없이 `reset`을 보내 봤지만 연결되지 않아서 12V 어댑터를 뽑았다 꽂고 `app/scripts/enter_fastboot.py`로 들어가 `unlocked: yes`, `secure: no`, `oem lks`의 `lks = 0`을 읽었어요.

### crash가 BROM으로 가지 않는 경우

옮긴 `brom_unlock.py probe`를 언락된 기기에서 두 번 실행했어요.

| 시각 | 결과 |
| --- | --- |
| 09:41 | crash mode 0에서 `0x1d18`까지는 성공 로그와 같았어요. 그 뒤 기기가 BROM(target config 0xe0)이 아니라 새 Preloader(0x0)로 돌아왔고, mtkclient가 기본 동작대로 crash mode 1을 보내자 `Device disconnected`로 끝났어요. |
| 09:45 | 스크립트를 고친 뒤예요. 첫 crash(0)는 다시 Preloader로 돌아왔고, 같은 실행의 두 번째 crash(0)에서 BROM에 들어갔어요. kamakiri, RAM Preloader 추출, DRAM 설정, DA 2단계를 지나 GPT 52개를 조회했어요. 전체 26초. |

이 결과로 스크립트를 고쳤어요. crash는 mode 0만 쓰고 Preloader로 돌아오면 최대 3번까지 다시 시도해요. 끝내 BROM이 아니면 mode 1~3으로 넘어가지 않고 코드 2로 끝내요. 로그에는 줄마다 경과 시간을 붙여요. BROM으로 갈 때는 `0x1d18` 뒤 약 1.0초에 새 장치가 잡혔고 Preloader로 돌아올 때는 약 6.7초가 걸렸어요. 뒤쪽은 일반 재부팅으로 보여요.

crash(0)는 지금까지 9번 보냈고 BROM 6번, Preloader 복귀 3번이에요. 언락 뒤로는 3번 중 1번이 BROM이었어요. 어느 쪽으로 갈지 정하는 조건은 확인하지 못했어요.

### 언락 뒤에 정한 것

- **다시 잠그지 않아요.** 설치 과정에서 vbmeta_a의 검증을 끄고 서명되지 않은 system을 올렸으므로, 이 상태에서 잠그면 부팅 검증에 실패해 기기를 못 쓰게 될 가능성이 높아요. 사용자가 언락 상태를 유지하기로 했어요.
- **LK를 건드리지 않아요.** 언락 상태에서는 부팅할 때 LK가 Orange State 경고를 띄워요. 없애려면 `lk_a`를 수정해야 하는데, `lk_a`는 `lk`, `cert1`, `cert2`로 된 서명 이미지이고 `lk_b`는 전부 0이라 되돌아갈 슬롯이 없어요. 사용자가 그대로 두기로 했고 경고는 남아 있어요.

## 이미지 제작

### 출발점과 조립 방법

사양(Cortex-A75/A55, 4GB RAM, 32GB eMMC, 1280×800 패널)만으로는 커널 설정·DTS·부팅 이미지를 재구성할 수 없어요. 이 보드에서 부팅이 확인된 Android 15 arm64 A/B EXT4 LineageOS 22.2 GSI를 출발점으로 삼고 부팅 체인과 패널·카메라 드라이버는 순정 파티션에 둬요. 제3자 배포본을 다시 묶은 것이며 LineageOS의 공식 기기 지원 범위에는 들지 않아요. 사양 · howto 2·10절 · [고정 릴리스](https://github.com/MisterZtr/LineageOS_gsi/releases/tag/v2026.01.05-lineage22.2)

- **입력 식별**: 빌드 스크립트가 크기와 SHA-256 조합으로 VANILLA판과 GAPPS판을 구분하고(`build_rom.py`의 `REFERENCES`), 완성된 파일시스템의 `ro.lineage.version`도 대조해요.
- **자르기**: 내용을 바꾸면 기존 AVB hashtree가 무효가 되므로, 복사본을 EXT4 경계에서 자르고 출력 크기를 다시 재요. 설치할 때 같은 기기의 vbmeta_a에 검증 해제 플래그를 적용해요. 잠긴 장치용으로 서명한 적은 없어요.
- **파일 넣기**: 순정 system_ext 파티션이 따로 마운트될 수 있어 구성 파일은 GSI의 `/system/bin`, `/system/etc`, `/system/framework`에 둬요. 넣은 파일은 매번 다시 꺼내 원본과 비교하고 모드·소유자·SELinux 라벨을 확인해요. 마지막에 `e2fsck -fn`을 통과해야 출력 디렉터리를 내요(Windows는 e2fsck가 없어 자체 검사만 해요).
- **debugfs를 쓰던 때**: 마운트나 호스트 root가 필요 없도록 `debugfs`를 썼어요. 일부 debugfs 오류는 종료 코드 0을 돌려줘서 stderr도 검사했어요. debugfs에는 디렉터리를 만드는 명령만 있어, 빌드 스크립트의 `mkdir`가 만든 뒤 모드와 `security.selinux`를 넣고 다시 읽어 확인했어요.
- **debugfs → 순수 Python 편집기 (2026-12-13)**: Windows에서 WSL 없이 빌드하려고 이미지 편집을 `app/scripts/ext4img.py`로 바꿨어요. Windows용 최신 debugfs가 없었어요(MSYS2에는 패키지가 없고 Cygwin 것은 2015년 1.42.12). 베이스 GSI의 ext4 기능(uninit_bg, 저널 없음, 선형 디렉터리, 아이노드 안 xattr)에 필요한 쓰기만 구현하고 나머지 기능은 거절해요. 실제 GAPPS 베이스로 debugfs 빌드와 대조해 넣은 파일 15개의 내용·권한·소유자·라벨이 같았고 `e2fsck -fn`이 통과했어요. 베이스 대비 바뀐 블록은 메타데이터·디스크립터와 넣은 파일·디렉터리 블록뿐이었어요. 아이노드 안 xattr 해시는 베이스와 debugfs처럼 0으로 둬요. 시각을 부모 디렉터리에서 물려받아 같은 입력이면 이미지 해시도 같아요(debugfs 때는 시각 때문에 달랐어요).
- **정책 해시**: Android는 platform과 vendor 정책 조합의 해시로 부팅 때 쓸 정책을 정해요. 배포본에서 `plat_sepolicy.cil`과 `mapping/202404.cil`(23.2는 `mapping/202504.cil`)의 연결 해시가 `plat_sepolicy_and_mapping.sha256`과 일치하는지 확인하고, 새 CIL을 넣은 뒤 같은 방식으로 갱신해요. 해시가 바뀌므로 init은 부팅 때 정책을 다시 컴파일해요. [AOSP SELinux 빌드](https://source.android.com/docs/security/features/selinux/build)
- **도구**: SDK JAR는 Kotlin 2.1.21로 API 35의 android.jar를 대상으로 컴파일하고, 서비스는 NDK r27c로 arm64 PIE로 빌드해요. Build Tools 35.0.0의 D8은 Kotlin 2.1 메타데이터와 API 35에 경고를 내서 DEX 변환에 36.1.0을 써요. [Kotlin 도구 호환성](https://developer.android.com/build/kotlin-support)

호스트 secilc(`archived/selinux-check/`에 보관)로 neverallow까지 켠 독립 검사를 하면, 원본 GSI와 커스텀 GSI 양쪽에서 원본의 같은 `network_stack → fs_bpf` allow와 `bpfloader.te:37`의 충돌이 보고돼요. 임시 사본에서 그 한 줄을 빼면 reader 규칙과 LED 경로를 포함한 전체 검사가 통과했어요. 배포 이미지에는 원본 allow가 그대로 들어 있어요. 실기기에서는 순정 vendor 정책과 합쳐 컴파일되어 enforcing으로 부팅했어요.

### Google 서비스판

기기에 설치한 것은 같은 릴리스의 GAPPS판이에요. Google APK, 파티션별 privileged 권한 목록, sysconfig, 초기 설정 구성 요소가 배포본에 들어 있어요.

| 기능 | 패키지 | GSI 안의 파일 |
| --- | --- | --- |
| Google Play 서비스 | `com.google.android.gms` | `/system/product/priv-app/GmsCore/GmsCore.apk` |
| Play 스토어 | `com.android.vending` | `/system/product/priv-app/Phonesky/Phonesky.apk` |
| Google 서비스 프레임워크 | `com.google.android.gsf` | `/system/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk` |

- 이 GSI는 product와 system_ext의 파일을 system.img 하나에 둬요. 순정 파티션이 그 디렉터리를 가리지 않도록 이미지의 `/system/system_ext/etc/init/config/skip_mount.cfg`에 `/product`, `/system_ext`가 있는지 확인했어요. [AOSP libfstab](https://android.googlesource.com/platform/system/core/+/refs/heads/android15-release/fs_mgr/libfstab/fstab.cpp)
- 완성된 이미지에서 세 APK를 꺼내 `aapt2 dump packagename`으로 패키지명을 확인하고, 같은 파티션의 `privapp-permissions-google-*.xml`과 대조한 뒤 해시를 `manifest.json`에 기록해요. aapt2가 일부 `LEMON_*` 리소스 타입 이름에 경고를 내지만 조회는 정상 종료해요.
- 세 파일 모두 `apksigner verify`를 통과했고 서명자 조직은 `Google Inc.`였어요. APK를 고치거나 다시 서명하는 단계는 없어요.

| 파일 | 바이트 | SHA-256 |
| --- | ---: | --- |
| GAPPS 배포 아카이브 | 1,127,244,589 | `cf4992731f0fbb2a3d09fffeb16ed4f16ad8c023b38427cdc12a0818bc55c7c4` |
| 압축 해제한 원본 이미지 | 3,340,144,640 | `cd3599e056ba82bc19379fbca7e81ee572589e0dd81b75092c1fee1691a077b7` |
| `out/npay-gapps/system.img` (기기에 설치된 빌드) | 3,287,355,392 | `c2eb2e122240a3bc3d9e3d16923387691bf39f612865bad50b0320019d2948aa` |

아카이브와 원본 이미지의 해시는 직접 계산했고 릴리스가 연결한 SourceForge 경로에서 다시 받은 아카이브와 일치했어요. 전체 이미지 해시는 빌드할 때마다 달라지므로 함께 나온 manifest와 대조해요.

베이스 원본은 임시 작업 폴더의 `downloads/gsi/`에 `.7z`로 둬요. 빌드할 때 같은 폴더에 풀어(3.3GB) `--base`로 넘기고, 빌드가 끝나면 푼 이미지를 지워요. 베이스 이미지의 크기는 바꾸지 않으므로 넣는 파일은 남은 공간에 들어가야 해요. 22.2 GAPPS 베이스에 키보드까지 넣었을 때 남은 것은 블록 2,176개(약 8.5MB)와 inode 71개였어요. 23.2 베이스의 남은 공간은 이 문서에 기록하지 않았어요. 더 큰 것을 넣으려면 이미지를 키우는 단계가 필요해요.

리더 수정 전에 만든 VANILLA판(`out/npay`)과 그 베이스 `.7z`는 2026-12-09에 지웠어요. 다시 만들려면 릴리스에서 VANILLA 아카이브를 받아야 해요. 기기에 설치된 GAPPS판 빌드(`out/npay-gapps`)와 베이스 `.7z`도 2026-12-13에 지웠어요. 지우기 전에 같은 입력으로 두 번 다시 빌드해, 넣은 파일의 해시와 이미지 크기가 위 표의 빌드와 같은 것을 확인했어요. 표의 `system.img` 해시는 기록으로만 남아요.

### 23.2를 기본 버전으로 (2026-12-15)

- **결정**: 사용자가 LineageOS 23.2(Android 16, 20260524판)를 정식 버전으로 하고 설치 도우미의 기본 버전을 23.2로 정했어요. 22.2(Android 15, 20260105판)는 이전 버전으로 남겨서 고를 수 있어요.
- **근거**: 2026-12-14~15에 23.2 GAPPS를 실기기에 `install`·`update`로 올려 부팅, USB ADB, 부팅 스크립트 네 개를 확인했어요([23.2에서 root 부팅 스크립트가 막힌 일](#232에서-root-부팅-스크립트가-막힌-일-2026-12-14), [Android가 뜬 뒤](#android가-뜬-뒤)).
- **바뀐 것**: 창·CLI의 버전 기본값(`LINEAGE_DEFAULT`)이 23.2예요. 기본 빌드 이름은 23.2면 `npay-gapps`, 22.2면 `npay-gapps-22.2`처럼 버전을 붙여요. `--lineage`가 생기기 전의 빌드 manifest와 체크포인트에는 버전이 없어서, 이런 것은 그때 유일했던 22.2로 읽어요(`LINEAGE_LEGACY`).
- **그대로인 것**: 22.2와 23.2는 플랫폼 서명 키가 달라, 버전을 바꿀 때는 `update`가 아니라 `install`(userdata 포맷)이에요. 빌드 manifest의 `profile` 값(`npay-nc1-kis-p10006-lineage-22.2`)은 `install_rom.py`가 설치 때 대조하는 식별자라, 바꾸면 이미 만든 빌드를 설치할 수 없어서 그대로 뒀어요. 버전은 `options.lineage`와 `variant`로 구분해요.
- **스크립트에서도 막기 (2026-12-15)**: 처음에는 버전이 바뀌는 `update`를 설치 도우미(체크포인트의 `installed_lineage`)만 막았어요. 사용자가 `install_rom.py`에서도 막기로 했어요. bootloader에서는 기기의 버전을 읽을 수 없어서, `install`·`update`가 끝날 때 세션 폴더에 `installed.json`(`lineage`, `variant`, `build_id`)을 남기고 다음 `update`에서 다르면 기기에 쓰기 전에 멈춰요. `restore`는 기록을 지워요. 기록이 없을 때는 사용자가 거절 대신 경고만 하기로 정했어요. 그래서 이 기능 전에 설치한 기기는 여전히 손으로 확인해야 해요.

### 더 새 보안 패치 조사

보안 패치 시험용으로 Android 15의 더 새 빌드를 찾았어요. 설치된 20260105판의 system 보안 패치는 2025-12-01이고 같은 배포처의 그 뒤 릴리스는 모두 LineageOS 23.x(Android 16)예요. 다른 배포처에서 [ods-releases의 `lineage-22.2-20261207-UNOFFICIAL-arm64-gsi`](https://github.com/ods-releases/arm64/releases/tag/lineage-22.2-20261207-UNOFFICIAL-arm64-gsi)를 찾았어요.

| 확인한 것 | 결과 |
| --- | --- |
| 내려받은 파일 | GitHub가 표시한 SHA-256과 일치 |
| 이미지 형식 | raw EXT4, AVB footer 있음. 기존 빌드 절차 그대로 처리돼요. |
| `build.prop` | Android 15, 보안 패치 2026-11-01, userdebug, `ro.adb.secure=0` |
| Google 앱 | 세 APK가 기존 경로에 있어요. system_ext의 권한 목록 파일 이름만 달라요(`system_ext`, 기존은 `system-ext`). |
| 정책 | `plat_sepolicy.cil`과 `mapping/202404.cil`의 해시가 기록값과 일치 |
| 서명 | 플랫폼 인증서의 발급 대상이 Odd Solutions(Nolen Johnson)예요. 20260105판과 다른 키예요. |
| `/adb_keys` | 빌더의 ADB 공개키 세 개가 든 일반 파일이에요. 20260105판은 AOSP 기본인 끊어진 심볼릭 링크예요. |

빌드 스크립트에 이 베이스를 `gapps-20261207`로 추가했고 `/adb_keys`가 일반 파일이면 빈 파일로 바꿔요. 이미지를 한 번 만들어 봤어요. 키가 달라 설치하려면 userdata를 지워야 하고 vendor와 커널의 패치 수준(2025-06-05)은 system을 바꿔도 그대로예요. 사용자가 지금 ROM을 유지하기로 해서 설치하지 않았고 만든 이미지와 내려받은 파일은 지웠어요. 2026-12 패치가 들어간 Android 15 GSI는 찾지 못했어요.

## 설치와 복구

### 설치 스크립트의 단계

| 단계 | 하는 일 | 근거와 실패 처리 |
| --- | --- | --- |
| 1. 대상 확인 | USB에 지정한 시리얼 한 대만 있고 bootloader product가 `s1551_public_combo`인지 봐요. 모드, 슬롯, unlock과 secure 값을 각각 읽어요. | `unlocked=yes`, `secure=no`가 아니면 멈춰요. 잠긴 기기에서 실제로 여기서 멈추는 것을 확인했어요. 언락은 설치 스크립트에 넣지 않고 따로 둬요. |
| 2. 백업 확인 | USER·boot1·boot2, 언락 전 seccfg, logical system_a, stock vbmeta_a, 장치 식별 기록과 lpdump를 보존 시점의 해시 목록과 대조해요. | 이 기기의 백업은 모두 언락 전에 읽었어요. 해시 목록은 세션 폴더에만 둬요. |
| 3. 쓰기 전 확인 | 이미지의 길이·EXT4 geometry·해시·원본 릴리스를 확인해요. `--confirm` 값(`ERASE-USERDATA:<시리얼>` 등)을 대상 시리얼에 묶어요. | 잘못 고른 파일이나 다른 단말에서 포맷이 시작되지 않게 해요. |
| 4. fastbootd 전환 | `reboot fastboot` 뒤 재열거를 기다리고 같은 시리얼, `is-userspace=yes`, 슬롯 A, snapshot `none`, `system_a`의 logical 속성과 super 크기를 확인해요. | 전환 직후 USB가 잠시 사라져요. fastboot 응답이 온 뒤에 모드를 조회해요. |
| 5. system_a 할당 | lpdump에서 main_a 구성원과 그룹 한도를 읽고 기기의 현재 logical 크기를 합산해요. 필요한 만큼만 `resize-logical-partition` 하고 크기를 다시 읽어요. | 이미지가 순정 system_a(1,649,479,680바이트)보다 1,637,875,712바이트 커요. 그룹 한도 0은 liblp의 무제한 표기예요. 할당 가능 여부는 fastbootd가 최종 판정하고 실패하면 멈춰요. |
| 6. 시스템·데이터 | `-S 128M flash system_a`가 성공하면, 최초 설치(`install`)에서만 `format:f2fs userdata`를 실행해요. | 플래시에서 오류가 나면 포맷 명령을 보내지 않아요. |
| 7. 부트 검증 설정 | bootloader로 돌아와 product·슬롯·unlock·secure를 다시 읽고, 같은 기기의 stock vbmeta_a에 disable-verity/disable-verification을 적용해 기록한 뒤 재부팅해요. | 서명된 순정 vbmeta의 검증 설정을 바꾸는 단계예요. |
| 8. 첫 부팅 | 도구는 확인하지 않아요. 사용자가 기기 화면에서 초기 설정이나 홈 화면을 확인해요. | fastboot의 OKAY는 쓰기가 끝났다는 뜻일 뿐이에요. 2026-12-15까지는 ADB로 `verify-boot`를 돌렸어요([부팅 검증을 뺀 이유](#부팅-검증을-뺀-이유-2026-12-15)). |

근거는 howto 4·8~13절, [AOSP fastbootd](https://source.android.com/docs/core/architecture/bootloader/fastbootd), [동적 파티션 그룹](https://source.android.com/docs/core/ota/dynamic_partitions/implement)에 있어요.

- 오류 뒤 자동 재시작은 하지 않아요. 쓰기가 시작된 뒤에는 전원 상태, 현재 모드, 마지막 성공 단계에 따라 복구 방법이 달라지거든요.
- `restore`는 같은 기기의 백업을 다시 검증해 fastbootd에서 순정 logical system_a를 쓰고 bootloader에서 원본 vbmeta_a를 플래그 변경 없이 기록해요. userdata 포맷은 없어요. 원본 super 전체의 바이트 단위 할당이나 이미 지워진 사용자 파일은 이 두 파티션만으로 복원되지 않아요.
- `update`는 같은 릴리스의 새 빌드로 바꿀 때 써요. `install`과 같은 확인을 거쳐 `system_a`를 쓰고 vbmeta_a 플래그를 다시 적용하되 userdata 포맷을 건너뛰어요. `--confirm` 값은 `KEEP-USERDATA:<시리얼>`이에요.
- 2026-12-13부터 설치 도우미는 기기에 쓰기 전에 경고 대화상자(예/아니요, 기본 '아니요')로 묻고, '예'면 `--confirm` 값을 채워 스크립트에 넘겨요. 스크립트를 직접 실행할 때는 `--confirm`을 직접 줘야 해요.

### 부팅 검증을 뺀 이유 (2026-12-15)

- **결정**: 사용자가 설치 마지막의 ADB 부팅 검증(`install_rom.py verify-boot`, 설치 흐름의 부팅 대기·검증·`npay-hw identity` 조회)을 없애기로 했어요. 설치 도우미는 기록과 재부팅까지만 하고, 첫 부팅은 사용자가 기기 화면으로 확인해요.
- **배경**: 기본 빌드는 ADB가 꺼져 있어(`--adb off`) 대부분의 설치에서 검증이 건너뛰어졌고, 23.2는 `ro.adb.secure=1`이라 처음 연결할 때 기기에서 승인해야 해요. 예전 빌드를 위한 무선 ADB 입력도 이제 쓰지 않아요.
- **바뀐 것**: 이전 빌드 정리 질문은 검증 통과 대신 이번 실행에서 기록을 마쳤을 때 해요. 기록 뒤 '검증부터 이어 갈지' 묻던 체크포인트(`install_flashed`)도 없앴어요. 손으로 확인할 값은 [작동 원리](how-it-works.md#첫-부팅과-직접-확인)와 [문제 해결](troubleshooting.md#설치가-잘-됐는지-직접-확인하고-싶어요)에 남겼어요.

### 2026-12-09 실기기 설치

| 단계 | 결과 |
| --- | --- |
| preflight | 이미지, 백업 8개 파일의 해시, `unlocked=yes`, `secure=no`, 슬롯 a 통과 |
| fastbootd 전환, system_a 확장 | 통과 |
| `flash system_a` (3,287,355,392바이트, `-S 128M`) | 통과. 시작부터 vbmeta 단계까지 3분이 안 걸렸어요. |
| `format:f2fs userdata` | 통과 |
| `flash vbmeta_a` (검증 해제 플래그) | 전송과 기록 모두 `OKAY`. 그런데 스크립트가 실패로 끝났어요. |
| 재부팅 | 스크립트가 멈춰 `fastboot reboot`를 직접 실행했어요. 사용자가 부팅 완료를 확인했어요. |

vbmeta 단계의 실패는 오탐이었어요. platform-tools 37.0.3의 fastboot는 vbmeta를 쓰기 전에 `fetch super`를 보내 보고, 이 bootloader는 `unknown command`로 답해요. fastboot는 `Failed to fetch first 1048576 bytes of super partition`을 출력한 뒤 정상적으로 기록을 이어 가는데, 스크립트의 실패 판정이 대소문자를 가리지 않는 `FAILED` 검사라 이 줄에 걸렸어요. 판정 전에 이 줄만 제외하도록 고치고 실제 출력으로 회귀 테스트를 넣었어요.

그 뒤로는 모두 `update`로 올렸어요. 리더 수정, 기본값, 키보드, 배터리 표시 변경을 담은 빌드를 차례로 올렸고 매번 부팅했으며 userdata의 설정이 남아 있었어요. 이때(22.2)는 고친 스크립트로 `install`을 처음부터 다시 돌려 보지 않았어요. 2026-12-14에 23.2 GAPPS를 Mac에서 `install`로 올렸어요([실기기 1차](#232에서-root-부팅-스크립트가-막힌-일-2026-12-14)).

## 부팅 뒤 기본값

`build_rom.py`가 `templates/boot/`의 템플릿(`npay-adb.j2`, `npay-usb.j2`, `npay-keyboard.j2`, `npay-defaults.j2`)에 빌드 옵션 값을 채워 `/system/bin/`에 넣어요. 지금 순서는 `templates/boot/npay-defaults.rc`에 있어요. `sys.boot_completed=1`에서 `npay-adb`(root)가 돌고, 그것이 끝나면 `npay-keyboard`(root), 그다음 `npay-defaults`(shell 도메인)가 `init.svc.<앞 서비스>=stopped` 트리거로 이어져요. `npay-usb`(root)는 `sys.usb.config`가 바뀔 때마다 따로 돌아요. root 스크립트는 전용 `npay_boot` 도메인으로 돌아요. 처음에는 별도 도메인 없이 정책에 있던 init→shell, init→su 전환을 썼고 `npay-keyboard`를 `exec_start`로 끝까지 기다렸는데, 23.2에서 `su`가 막혀 2026-12-14에 지금 구성으로 바꿨어요([23.2에서 root 부팅 스크립트가 막힌 일](#232에서-root-부팅-스크립트가-막힌-일-2026-12-14)). 한 번만 적용하는 값은 적용 뒤 `settings`의 `global npay_defaults`에 옵션 묶음(`screen=… keyboard=…`)을 남겨요. 그래서 같은 옵션의 빌드를 다시 올려도 사용자가 나중에 바꾼 값을 덮어쓰지 않고, 옵션이 다른 빌드를 올리거나 초기화하면 다시 적용해요.

| 값 | 빌드 옵션 (기본값) | 적용 시점 |
| --- | --- | --- |
| 배터리 표시 100%, 충전 중 아님 | 없음 | 매 부팅 |
| 화면 꺼짐 시간 (`screen_off_timeout`) | `--screen-timeout` (`never`, 2147483647ms) | 옵션 묶음이 바뀐 첫 부팅 |
| HeliBoard를 기본 키보드로, AOSP 키보드 끔, 배열 | `--keyboard-languages` (`ko,en-US`) | 옵션 묶음이 바뀐 첫 부팅 |
| USB 디버깅 (`adb_enabled`, 켤 때 `development_settings_enabled`도), 디버깅 시 루트 권한 사용 (`/data/adbroot/enabled`) | `--adb` (`off`) | 빌드 id(`npay_adb_build`)가 바뀐 첫 부팅(`off`는 끄고 `first-boot`는 켜요). `first-boot`는 그다음 부팅에 한 번 꺼요. `always`만 매 부팅 켜요([아래](#usb-디버깅-기본값이-바뀐-과정)) |

`--screen-timeout default`는 지금 값이 이 스크립트가 넣을 수 있는 값일 때만 60000(Android 기본)으로 되돌려요. 빌드 옵션이 생기기 전에는 위 값이 고정이었고 userdata마다 한 번 적용한 뒤 `npay_defaults=1`을 남겼어요. 빌드 옵션의 기기 동작은 2026-12-13 기준으로 가짜 `settings`로 돌린 호스트 테스트로만 확인했어요. 그 뒤 23.2 실기기에서 ADB `always`, 화면 꺼짐 안 함, HeliBoard 기본 키보드를 봤어요([실기기 2차](#232에서-root-부팅-스크립트가-막힌-일-2026-12-14)).

표에 없는 빌드 옵션(`--setup`, `--hw-test`, `--system-language` 등)도 같은 부팅 스크립트가 적용해요. 이 문서에는 그 옵션의 시행착오 기록이 없고, 동작은 [작동 원리](how-it-works.md)에 있어요.

### USB 디버깅 기본값이 바뀐 과정

- **처음**: 무선 5555가 승인 없이 열려 있던 상태를 사용자가 그대로 두기로 했어요([무선 ADB를 쓰던 때의 기록](#무선-adb를-쓰던-때의-기록)).
- **2026-12-13**: 개발자 옵션·USB 디버깅·디버깅 시 루트 권한 사용을 첫 부팅 기본값으로 켜기로 했다가(userdata마다 한 번), 같은 날 빌드 옵션 `--adb`로 바꾸고 기본값을 `first-boot`에서 `off`로 정했어요.
- **2026-12-15부터**: `off`는 새 빌드의 첫 부팅에 한 번 끄고, `first-boot`는 새 빌드의 첫 부팅에 켜고 다음 부팅에 한 번 꺼요. 그 밖의 부팅은 사용자가 설정에서 바꾼 값을 그대로 둬요. `always`는 매 부팅 켜요(`templates/boot/_adb_on.j2`). 디버깅 시 루트 권한 사용은 이 스크립트가 USB 디버깅을 켜거나 끄는 부팅에만 같은 값으로 맞춰요.
- **디버깅 시 루트 권한 사용**: 이 스위치는 LineageOS의 `adb_root` 서비스가 `/data/adbroot/enabled`(root 전용 0700 폴더)에 두고 서비스가 시작할 때 한 번 읽어요. 설정 앱이 부르는 `setEnabled`는 system UID만 부를 수 있어, 부팅 스크립트 `npay-adb`(처음에는 `npay-keyboard`)가 root로 이 파일을 `--adb` 값에 맞춰 쓰고 `adb_root`를 다시 시작해요. `adb root`는 이 값이 켜져 있고 빌드가 debuggable일 때만 adbd를 root로 다시 띄워요. LineageOS 22.2 소스(`packages/modules/adb`의 `root/adbroot_service.cpp`, `daemon/restart_service.cpp`)로 확인했고, 실기기에서는 아직 확인하지 않았어요. 23.2는 `ro.debuggable=0`이라 `adb root`가 안 돼요([23.2에서 root 부팅 스크립트가 막힌 일](#232에서-root-부팅-스크립트가-막힌-일-2026-12-14)).

### 23.2에서 root 부팅 스크립트가 막힌 일 (2026-12-14)

- **증상**: 23.2 GAPPS(ADB 항상 켜기) 설치 뒤 USB 디버깅은 켜져 있었지만 Windows·Mac 모두 USB 장치 목록이 비어 있었어요. HeliBoard는 기본 키보드가 됐지만 한국어 배열만 있었어요. 런처 배치(시스템 APK 리소스)는 적용됐어요.
- **원인**: shell 도메인의 `npay-defaults`는 돌았고, root로 도는 `npay-adb`(USB-C 스위치)와 `npay-keyboard`(HeliBoard 설정)만 실패했어요. 23.2 이미지(`LineageOS-23.2-20260524-GAPPS-EXT4-GSI`)의 정책을 읽어 보니 `su`에는 AOSP userdebug의 `dontaudit su …` 247줄은 남았지만 `typepermissive`가 정책 전체에 하나도 없고, `allow su …`는 29줄(su_exec 실행, dumpstate·perfetto 등으로 전환)뿐이었어요. `su`로 띄운 스크립트는 sysfs 쓰기, 앱 데이터 쓰기, 속성 설정이 모두 거부되고, dontaudit라 거부 기록도 남지 않아요. `/system/bin/sh`(`shell_exec`)로 들어가는 entrypoint도 허용돼 있지 않았어요. 22.2는 `su`가 permissive라 같은 스크립트가 돌았어요.
- **함께 확인한 값**: `ro.build.type=userdebug`, `ro.debuggable=0`, `ro.adb.secure=1`. 23.2에서는 `adb root`가 안 되고 처음 연결할 때 단말에서 USB 디버깅을 승인해야 해요. 배포처 릴리스 노트(2026-04-26 "Device props now match Google GSI")에 맞춘 값으로 보여요.
- **1단계 (2026-12-15에도 이 상태)**: 우리 정책에 전용 `npay_boot` 도메인(`templates/boot/npay-boot.cil`)을 두고 두 root 서비스를 `seclabel u:r:npay_boot:s0`로 띄워요. init→npay_boot 전환과 `shell_exec` entrypoint만 허용하고 도메인은 permissive로 둬서, 22.2·23.2 모두 예전처럼 동작하고 모든 접근이 `permissive=1`로 기록돼요. `su`는 넓히지 않았어요.
- **검증**: SELinux 3.12의 secilc를 macOS에서 빌드해(`temp.local/secilc-build`, 소스 SHA-256은 GitHub 릴리스 값과 대조) 23.2의 `plat_sepolicy.cil` + `mapping/202504.cil`에 리더 규칙과 이 규칙을 붙여 init과 같은 옵션(`-m -M true -G -N`)으로 컴파일했어요. 원본, 리더 규칙만, 둘 다 붙인 정책이 모두 통과했고, 없는 타입을 넣은 정책은 실패하는 것도 확인했어요. vendor 정책은 단말에만 있어 넣지 못했어요. 22.2 이미지는 이 컴퓨터에 없어 컴파일하지 못했어요. 이 검증 시점에는 실기기에서 확인하지 않았어요(아래 실기기 1·2차).
- **실기기 1차 (2026-12-14, Mac에서 install)**: `npay_boot`로 USB-C 스위치는 `cur:1`이 됐지만 USB는 여전히 안 잡혔어요. `npay-keyboard`의 `am force-stop helium314.keyboard`(`cmd activity force-stop`)가 5분 넘게 돌아오지 않았고, init이 `exec_start`로 그 스크립트를 기다리느라 `sys.usb.config`를 적용하지 못했어요(`sys.usb.config=none`, adbd `timed out while waiting for FUNCTIONFS_BIND` 반복). `npay-defaults`도 시작되지 않았어요. 멈춘 호출이 무엇을 기다렸는지는 root가 없어 확인하지 못했어요. 이때 `adb root`를 시도했다가 adbd를 다시 띄울 init이 막혀 있어 ADB를 잃었어요.
- **고친 것**: 세 스크립트를 `exec_start` 대신 `start`로 띄우고 `init.svc.<앞 서비스>=stopped` 트리거로 순서를 지켜요. `am force-stop`은 `timeout 30`으로 감싸요.
- **실기기 2차 (같은 날, update)**: 재부팅 48초 만에 USB ADB가 잡혔어요(`sys.usb.state=adb`, `service.adb.tcp.port=0`). 세 스크립트가 모두 끝났고 HeliBoard 기본 키보드, 화면 꺼짐 안 함, 옵션 묶음 표시, 점검 앱 설치를 확인했어요. `force-stop`은 이번에는 init이 막히지 않은 채 돌았고 30초 안에 스크립트가 끝났어요. 두 부팅의 `npay_boot` 거부 기록 18종류(USB 스위치 쓰기, 속성 설정, `settings`·`activity` 서비스 조회, 앱 데이터 폴더 쓰기, `dac_override` 등)를 모았어요.
- **2단계 (예정)**: ADB가 열리면 logcat의 `avc: … scontext=u:r:npay_boot:s0 … permissive=1` 기록을 모아 허용 규칙을 만들고 `typepermissive`를 빼요.

### 배터리 표시

이 기기에는 본체 배터리가 없고 12V 어댑터로만 동작해요. `dumpsys battery`는 `present: false`, 잔량 0, 상태·건강 `unknown`을 보고해요. 커널에는 MTK 충전기 쪽 power_supply 노드만 있고 health HAL은 GSI의 예제 구현이에요. Android는 배터리가 없는 기기를 저전력으로 끄지 않으므로 동작에는 영향이 없지만 상태바에 물음표 아이콘이 뜨고 설정 앱과 빠른 설정에는 0%가 보여요.

아이콘은 `icon_blacklist`로 숨겼어요. **2026-12-14에 이 옵션(`--battery-icon`)을 없앴어요.** 23.2(Android 16)에서는 `icon_blacklist`에 `battery`가 들어갔는데도 아이콘이 그대로 보였고, 사용자가 옵션을 지우기로 했어요. 이제 부팅 스크립트는 `icon_blacklist`를 건드리지 않아요. 예전 빌드가 넣은 `battery` 항목은 그대로 남아요. 옵션 묶음 표시(`npay_defaults`)에서 `battery=`가 빠져서, 이 변경이 든 빌드로 `update`하면 화면·키보드 값이 한 번 다시 적용돼요. 숫자는 SystemUI가 BatteryService의 값을 그대로 그리는 것이라, `cmd battery set`으로 값을 덮어써요. 이 덮어쓰기는 재부팅하면 사라져서 매 부팅에 실행하는데 부팅 완료 전까지는 잠깐 0%가 보일 수 있어요.

**순서를 틀리면 기기가 꺼져요.** 처음에는 `present 1`을 `level 100`보다 먼저 보냈어요. 그 사이 상태는 "배터리 있음, 0%, 충전 중 아님"이고 BatteryService는 이것을 방전으로 보고 종료를 요청해요. 실기기가 두 번 꺼졌고 그때마다 어댑터를 다시 꽂아야 했어요. 배터리가 없다고 보고되는 동안에는 0%여도 꺼지지 않으므로, 잔량을 먼저 올리고 `present`를 마지막에 바꿔요.

```sh
cmd battery set level 100
cmd battery set ac 0
cmd battery set status 3
cmd battery set -f present 1
```

처음에는 AC 전원 연결(`ac 1`)과 충전 완료(`status 5`)로 넣었는데 화면에 충전 표시가 붙었어요. 사용자가 충전 표시 없이 100%로만 보이기를 원해 전원 연결 없음(`ac 0`), 방전 상태(`status 3`)로 바꿨어요. 잔량이 100이라 종료 조건에 걸리지 않아요. Android가 전원이 연결되지 않았다고 알게 되므로, 백그라운드 작업 가운데 충전 중일 때만 도는 것(JobScheduler의 충전 조건)은 실행되지 않아요.

### 홈 화면 기본 배치 (2026-12-14)

KICC 기기에서 사용자가 맞춘 홈 화면(5×5, 맨 위 시계 위젯 5×2, 독에 전화·메시지·주소록·Play 스토어·카메라)을 기본값으로 정했어요. 런처 DB(`/data/data/com.android.launcher3/databases/launcher.db`의 `favorites`)에서 읽어 `templates/launcher/res/xml/partner_default_layout.xml`로 옮겼어요. Trebuchet APK에 `PARTNER_CUSTOMIZATION`과 `partner_default_layout` 문자열이 있는 것을 확인하고, Launcher3의 파트너 맞춤 설정으로 넣어요. DB 파일을 직접 복사하는 방식은 런처가 첫 실행에 기본 DB를 먼저 만들어 시점이 어긋나기 쉬워서 쓰지 않았어요. 이 절을 쓸 때는 실기기에서 배치가 깔리는지 확인하지 않았어요. 같은 날 23.2 GAPPS 설치 기록에 '런처 배치(시스템 APK 리소스)는 적용됐어요'가 있어요([23.2에서 root 부팅 스크립트가 막힌 일](#232에서-root-부팅-스크립트가-막힌-일-2026-12-14)).

### 한국어 키보드

베이스의 키보드(`com.android.inputmethod.latin`, AOSP LatinIME)에는 한국어 배열이 없어요. 기기에서 `ime list -a`로 본 서브타입에 `ko`가 없었어요. AOSP 키보드를 이어받은 HeliBoard 4.2(`helium314.keyboard`, GPL-3.0)에는 두벌식·세벌식 배열이 있어 이것을 넣었어요. 처음에는 `adb install`로 올려 사용자가 설정을 맞췄고 그 설정을 ROM 기본값으로 옮겼어요.

- **앱**: `build_rom.py --ime-apk`가 APK를 `/system/app/HeliBoard/HeliBoard.apk`에 넣어요. 이 APK는 네이티브 라이브러리를 압축해 담고 `extractNativeLibs`를 켜 둬요. 시스템 앱은 설치 과정이 없어 라이브러리가 풀리지 않으므로, 빌드 스크립트가 `lib/arm64-v8a/*.so`를 꺼내 APK 옆 `lib/arm64/`에 둬요.
- **설정 파일**: HeliBoard는 설정을 기기 보호 저장소의 `/data/user_de/0/helium314.keyboard/shared_prefs/helium314.keyboard_preferences.xml`에 둬요. 사용자가 맞춘 파일에서 키 경계(`theme_key_borders=true`), 도구모음 숨김(`toolbar_mode=SUGGESTION_STRIP`), 영어·한국어 배열(`enabled_subtypes`의 `en-US`와 `ko`)을 지금의 `templates/keyboard/keyboard-preferences.xml.j2`로 가져왔어요. 기기에서 읽은 파일에 있던 `theme_style`, `accent_shifted_icon`, `remove_redundant_popups`, `show_dpad_key`는 사용자가 뺐어요. 파일에 개인 정보는 없어요. 2026-12-13부터 배열 목록은 빌드 옵션 `--keyboard-languages`(HeliBoard 4.2가 지원하는 107개 언어, 첫 번째가 처음 배열)로 정해요. 2026-12-14에 KICC 기기에서 사용자가 켠 숫자 줄과 힌트(`show_number_row`, `show_number_row_hints`), 키 진동(`vibrate_on`, `vibrate_in_dnd_mode`)도 기본값에 넣었어요. 같은 날 사용자 요청으로 키 소리(`sound_on`, HeliBoard 4.2 `Settings.PREF_SOUND_ON`, 기본값 꺼짐)도 켰어요. 소리 크기(`keypress_sound_volume`)는 기본값(시스템 크기)을 그대로 둬요.
- **넣는 방법**: 다른 앱의 데이터 폴더는 root만 쓸 수 있어서 `npay-keyboard`(`templates/boot/npay-keyboard.j2`)를 init이 root로 실행해요. 처음에는 `seclabel u:r:su:s0`로 돌렸어요(22.2 userdebug 정책의 `su`는 permissive). 그래서 `su` 도메인이 없는 user 빌드 베이스에서는 이 단계가 동작하지 않았어요. 지금은 전용 `npay_boot` 도메인이에요([부팅 뒤 기본값](#부팅-뒤-기본값)). 스크립트는 파일을 복사한 뒤 소유자와 SELinux 라벨(앱마다 다른 MLS 범주 포함)을 데이터 폴더에서 읽어 맞춰요.
- **순서**: `npay-keyboard`가 끝난 뒤 `npay-defaults`가 돌아요([부팅 뒤 기본값](#부팅-뒤-기본값)의 순서). 뒤쪽이 `ime enable`·`ime set`으로 HeliBoard를 기본으로 정하고 `ime disable`로 AOSP 키보드를 끈 다음 표시를 남겨요. 두 스크립트 모두 표시가 지금 옵션 묶음과 같으면 키보드 설정을 건드리지 않아요.
- **AOSP 키보드**: 앱을 지우지 않고 켜진 키보드 목록에서만 뺐어요. 설정의 화면 키보드 목록에서 다시 켤 수 있어요.

검증은 초기화 뒤 첫 부팅과 같은 조건을 만들어서 했어요. `adb uninstall`로 올려 둔 앱과 데이터를 지우고 `npay_defaults` 표시를 지운 뒤 `update`로 새 빌드를 올렸어요. 부팅 뒤 패키지 경로, 기본 키보드, 켜진 키보드 목록, 설정 파일의 소유자·라벨·내용을 확인했어요. 이 검증은 네 항목을 빼기 전 파일이 든 빌드로 했어요. 그 뒤 뺀 파일을 담은 빌드에서는 `/system`의 파일이 저장소의 것과 같은지만 확인했고 표시가 이미 있어 기기의 키보드 설정은 다시 쓰이지 않았어요.

## 카드 리더와 LED

### 호출 경로

Kotlin API → Android LocalSocket → init이 시작한 전용 도메인의 arm64 서비스 → UART 또는 LED sysfs 순서예요. API와 셸 진단기는 같은 요청·응답 버전을 써요. 서비스는 고정 길이 5바이트의 버전·동작·RGB 값만 받고 앱이 지정한 장치 경로나 임의 UART payload를 처리하는 명령은 없어요. 이 구조로 termios·배타 점유·cleanup을 한 곳에서 관리해요. hardware 3절 · [Android LocalSocket](https://developer.android.com/reference/android/net/LocalSocket)

hardware 문서의 init oneshot/property 방식은 요청마다 프로세스를 띄우는데 여기서는 동기 호출자에게 그 요청의 결과를 돌려주려고 init 소켓을 상속한 단일 서비스로 구성했어요. 서비스는 요청을 하나씩 처리하고 UART는 카드 요청이 들어왔을 때만 열어요. 처음에는 소켓 DAC를 system:shell 0660, SELinux 연결 권한을 system_app·shell, 수신 peer UID를 1000·2000으로 막았어요. 2026-12-14에 사용자가 SDK를 쓰는 앱은 모두 허용하기로 정해서 지금은 소켓 0666, SELinux는 `appdomain`에서 SDK 샌드박스와 격리 프로세스를 뺀 `npay_reader_client`, peer UID는 1000·2000과 사용자마다의 앱 UID(10000~19999)를 받아요. SDK 샌드박스를 빼지 않으면 플랫폼 neverallow(`sdk_sandbox_all.te:144`)에 걸렸어요(호스트 secilc로 확인). 처음 판은 실기기에서 일반 앱(`untrusted_app:s0:c…`)의 `connectto`가 막혔어요. 플랫폼의 `mlsconstrain unix_stream_socket connectto`가 두 쪽 수준이 같거나 한쪽이 `mlstrustedsubject`이기를 요구하는데, 앱은 카테고리가 붙고 서비스는 `s0`라서예요. 그래서 `npay_reader`를 `mlstrustedsubject`에 넣었어요(이것도 secilc로 새 neverallow 위반이 없는 것을 확인). 응답은 요약뿐이라 카드 내용은 새지 않지만, 아무 앱이나 LED를 바꾸거나 리더를 붙잡을 수 있어요. 인증된 결제 API는 여전히 범위에 없어요.

### 신원·검사·복귀의 계약

| 대상 | 구현한 계약 |
| --- | --- |
| UART | `/dev/ttyS1`을 nofollow로 열고 character device, system 소유, path/FD inode 및 device 일치, SELinux 라벨 `ttyS_device`를 확인해요. flock·TIOCEXCL 후 115200 8N1 raw로 설정하고 종료 시 원래 termios를 복원해요. |
| 신원 | 요청 전 잔여 입력의 상한은 512바이트·500ms이고 100ms quiet를 요구해요. FD33에 대해 선택적 단일 ACK, FD 명령, 두 바이트 BCD 길이 26, `00 33`, ASCII 24자, XOR로 된 31바이트 본체를 검사해요. 모델은 6~12번, 버전은 22~27번 바이트에서 읽고 허용한 펌웨어 빌드(0006, 0010)만 통과시켜요. |
| 공장 프레임 | 신원 확인 후에만 공장 검사 모드로 들어가 300ms 기다려요. payload의 binary big-endian 길이, 헤더·명령·ETX·상태, SEQ부터 payload 끝까지의 CRC16(초기값 0, 0x8005)을 확인해요. 응답 SEQ는 MCU가 부여해요. 수신 길이는 1KiB 버퍼 범위로 제한해요. |
| RF | E6/01의 `00 01 TYPE`에서 A·B·미분류를 구분해요. E6/03의 `00 03`을 확인해요. |
| IC | E9/02의 응답에서 ATR만 분리해요. TS·interface byte chain·historical 길이·필요한 TCK를 검증하고 길이를 돌려줘요. E9/03 OFF ACK를 확인해요. |
| MSR | EA/02를 한 번 보내고 EA/01을 즉시 조회해요. 상태 0인 빈 결과만 150ms 간격으로 재조회해요. 5초·34회 상한, TLV 41~43의 중복·범위·잘림을 검사해요. 응답 원문은 수신 버퍼가 소멸할 때 지우고 SDK에는 세 트랙 길이만 전달해요. |
| 종료 | 공장 모드 진입 전에 `/data/misc/npay-reader/active`를 배타 생성해요. 오류에서도 RF·IC OFF와 모듈 복귀를 시도해요. 복귀 토큰을 보낸 뒤 300ms를 기다렸다가 termios를 되돌리고, UART를 닫았다가 새로 열어 FD33으로 신원을 다시 확인해요. 성공 후 marker를 지워요. 중단된 작업의 marker가 남으면 다음 카드 검사를 막아요. `recover`는 새 신원 확인과 marker 정리만 해요. |

신원 불일치, 잘린 응답, 미분류 RF, 통신 시간 초과를 같은 결과로 취급하면 실기기에서 잘못된 성공을 기록하게 돼요. 그래서 성공 데이터와 실패 코드를 분리하고, ATR·트랙 원문이나 단말 정보를 로그에 담지 않아요. hardware 4~8절

### 실기기에서 고친 네 가지

첫 실기기 부팅에서 `npay-reader` 서비스는 시작 직후 종료했고 `/dev/ttyS1`도 없었어요. 원인은 서로 독립인 네 가지였고 앞의 것을 고쳐야 다음 것이 드러났어요. 호스트 테스트로는 넷 다 잡히지 않아요.

| 증상 | 원인 | 고친 방법 |
| --- | --- | --- |
| 서비스가 시작하자마자 종료 | init은 소켓 FD를 넘길 때 이름의 영숫자가 아닌 문자를 `_`로 바꿔요. 서비스는 `ANDROID_SOCKET_npay-reader`를 읽었는데 실제 이름은 `ANDROID_SOCKET_npay_reader`예요. | `templates/reader/service.cpp`의 환경 변수 이름 |
| `/dev/ttyS1`, `/dev/ttyS0`이 생기지 않음 | vendor `file_contexts`가 이 경로를 `ttyS_device`로 지정하고, 같은 경로의 platform 항목보다 우선해요. 이 타입은 순정 platform 정책이 선언하던 것이라 GSI에서는 vendor가 이름만 선언한 빈 타입이 돼요. `dev_type`이 아니어서 ueventd가 노드를 만들지 못했어요(tmpfs `associate` 거부). | `templates/reader/reader.cil.j2`에서 `ttyS_device`를 선언하고 `dev_type`에 넣었어요. reader 도메인의 권한과 라벨 확인도 이 타입으로 옮겼어요. init이 소유자를 system으로, 모드를 0660으로 맞춰요. |
| `identity`가 신원 불일치 | 응답 배치를 문서만 보고 길이 27, 32바이트, 구분자로 둘러싸인 토큰으로 추정했어요. 실제 응답은 길이 26, 31바이트이고 문자열이 구분자 없이 이어져요. 펌웨어 빌드도 참고 기기와 달라요. | 아래 대조 결과대로 배치를 바꾸고 빌드 0010을 허용했어요. |
| 카드 검사 뒤 복귀 실패, 이후 `identity` 시간 초과 | `@@@2778@@@`를 쓴 직후에 termios를 부팅 기본값(9600)으로 되돌려, 아직 나가지 않은 토큰이 잘렸어요. 모듈은 공장 모드에 남아요. 포트가 이미 115200이면 재현되지 않아요. | 토큰을 보낸 뒤 300ms를 기다리고 되돌려요. |

- 두 번째 원인의 수정은 플래시 전에 확인했어요. 합친 정책을 기기의 `secilc`로 init과 같은 옵션(`-m -M true -G -N`)으로 컴파일해 `load_policy`로 올리고 `/sys/class/tty/ttyS1/uevent`에 `add`를 쓰자 ueventd가 노드를 만들었어요.
- 네 번째 원인은 포트를 `stty sane 9600`으로 둔 상태에서 재현했고 같은 상태에서 고친 바이너리가 RF·IC·MSR 각각 뒤에 정상모드로 돌아오는 것을 확인했어요.
- 공장 모드에 남은 모듈은 `@@@2778@@@`를 다시 보내면 돌아와요.

### 이 기기의 신원 응답과 순정 앱 대조

FD33에 대한 이 기기의 응답은 ACK `06` 뒤에 다음 31바이트예요.

```text
02 FD 00 26 00 33 "NC1-KIS-MP250001P1001002" FE
```

순정 결제 앱은 STX 뒤 5번 바이트가 `33`인지 보고 6~12번에서 모델 7자를, 22~27번에서 버전 6자를 읽고 길이·XOR·버전은 비교하지 않아요. 순정 공장 앱에 든 MCU 펌웨어(빌드 0006)는 이 문자열을 `NC1-KIS-MP25`, `0001`, `P1`, 빌드 4자리, `02`의 상수로 조립해요. 기기별 일련번호는 들어 있지 않아요. 이 기기는 `NC1-KIS` / `P10010`이고 참고 기기의 `P10006`과 같은 배치에서 빌드만 달라요.

| 항목 | 순정 앱 | 구현과 비교 |
| --- | --- | --- |
| UART | `/dev/ttyS1`, 115200 8N1, 흐름 제어 없음 | 같음 |
| 공장 모드 진입 | `@@@2777@@@` | 같음. 순정 공장 앱은 1초를 기다리고 구현은 300ms를 기다려요. |
| 프레임과 CRC16 | `02 SEQ 0B 01 0E 01 CMD LEN PAYLOAD CRC 03`, 초기값 0, 0x8005 | 같음 |
| RF E6/01, IC E9/02, MSR EA/02·EA/01 | 사용함. MSR 조회 간격 150ms | 같음 |
| RF OFF E6/03, IC OFF E9/03, 복귀 `@@@2778@@@` | 네 순정 앱 어디에서도 보내지 않아요. `@@@2778@@@`는 펌웨어 문자열에만 있어요. | 실기기에 직접 보내 확인했어요(아래). |
| IC 상태 E9/01, MSR 정지 EA/00, 트랙 태그 0x44 | 사용함 | 구현에 없음. 참고 기기의 계약을 유지했어요. |

순정 앱에 없는 세 명령은 빌드 0010에 직접 보내 응답을 봤어요. E6/03은 `00 03`으로 답하고 `@@@2778@@@`에는 `NFC_READY`와 줄바꿈이 온 뒤 FD33이 다시 응답해요. E9/03의 응답은 따로 보지 못했어요. 카드 없는 IC 검사는 E9/02에서 이미 프레임 오류가 나서 같은 오류 코드로는 OFF 응답의 통과 여부를 가릴 수 없어요.

카드가 없을 때 E6/01은 상태 `F2`로 답하고 구현은 이것을 프레임 오류로 돌려줘요. 카드 없는 IC도 프레임 오류, 긁지 않은 MSR은 시간 초과예요.

### 카드사(VAN)별 리더 펌웨어 (2026-12-14)

두 번째 기기는 KICC 단말이에요. 백업에서 순정 앱을 꺼내 보니(`archived/stock-analysis/second-device/`) `NaverFactory`, `nPayment` 2.4.4, `nPayConnect` 2.4.4, `Midtest_S1551`이 첫 기기와 같고, 공장 앱의 MCU 펌웨어 다섯 개도 해시가 같았어요. 차이는 공장에서 MCU에 구운 펌웨어예요.

- 공장 앱(`InfoActivity`)은 설치 기사가 NICE, KICC, KIS, AOP, SMT, TFTP 중 하나를 고르게 하고 그 펌웨어(`IFM_UPDATE_<VAN>.bin`)를 구워요. 선택은 eMMC에 남지 않아요.
- 펌웨어마다 신원 응답의 모델이 `NC1-KIS`, `NC1-KIC`, `NC1-NIC`, `NC1-SMT`, `NC1-AOP`로 달라요. 순정 결제 앱(`Utils.java`)은 다섯 모델을 같은 FD33 배치로 읽어요.
- 다섯 펌웨어 모두 공장 모드 문자열(`@@@2777@@@`, `@@@2778@@@`, `NFC_READY`)을 갖고 있고, 공장 점검 앱은 VAN에 따라 갈라지지 않아요.

그래서 리더 서비스는 다섯 모델과 숫자 4자리 빌드를 모두 받아요(전에는 `NC1-KIS`와 P1 빌드 0006·0010만). KICC 기기의 실제 응답은 `NC1-KIC-MP250001XR001204`로, 버전 머리가 `P1`이 아니라 `XR`이었어요. 그래서 머리 두 자는 영문 대문자·숫자면 받고, SDK의 `verifyModule()`은 머리를 빼고 `NC1-KIC 0012`처럼 모델과 빌드만 돌려줘요. 처음 고친 판(P1만 받음)은 이 기기에서 `IDENTITY` 오류가 났어요. 신원 응답 3바이트는 모델 번호(1~5)와 빌드(상위·하위 바이트)이고, SDK 2.0.0의 `verifyModule()`은 실제 모델을 돌려줘요. KIS 말고 다른 VAN에서 공장 모드의 RF·IC·MSR·LED 명령이 같게 동작하는지는 아직 실기기로 확인하지 않았어요.

### LED와 부저

LED는 상단 MSR(i2c-4)과 하단 IC(i2c-5)의 R/G/B 채널을 개별 제어해요. Kotlin에서 색상에 0~255 밝기를 적용하고 커널의 채널별 `max_brightness`에 맞춰 반올림하는데 현재값과 같은 쓰기는 생략해요. 중간에 한 채널이 실패하면 일부 색이 이미 바뀌었을 수 있어, 재호출할 때 모든 채널의 현재값을 다시 읽어요. hardware 9절

정책은 여섯 `brightness`에만 쓰기 타입을, 여섯 `max_brightness`에는 읽기 타입만 부여해요. init이 `brightness`의 소유자·모드를 맞추고 서비스가 쓰기 FD에서 SELinux 라벨을 확인해요. IR·버저·RJ-9 같은 나머지 사양에는 확인된 제어 계약이 없어 임의 주소를 추가하지 않았어요.

MSR 파랑(밝기 96)과 IC 초록(밝기 96)을 켰을 때 실제로 불이 들어온 것을 사용자가 확인했어요.

카드 없이 RF·IC·MSR 검사를 여러 번 이어서 돌린 직후 사용자가 소리를 끌 수 있는지 물었는데 그때 Android에서 재생 중인 오디오는 없었어요. 검사 명령에 MCU가 부저를 울렸을 가능성이 있지만 확인하지 못했어요. 순정 공장 앱은 부저를 MCU 명령(`ControlBuz`)으로 울려요. 커널은 `/sys/devices/platform/sp_pay/` 아래에 `pay_buzzer`, `pay_rst`, `pay_vdd3v3_on`, `pay_wakeup` 같은 노드를 내놓고 `pay_buzzer`는 1로 읽혔어요. 순정 init과 앱이 `pay_buzzer`를 쓰는 곳은 찾지 못했고 의미를 확인하지 않아 쓰지 않았어요. 사람이 옆에 있을 때 카드 검사를 돌리면 소리가 날 수 있다고 미리 알려요.

### IR LED와 흑백 카메라 (2026-12-20)

LineageOS를 설치하고 카메라를 열면 화면이 검게 나왔어요. 처음 열리는 카메라가 흑백(IR) 카메라인데 IR LED가 꺼져 있어서예요. [커뮤니티 글](https://gall.dcinside.com/mgallery/board/view/?id=sff&no=1818820)은 CameraService를 고쳐 LineageOS를 소스부터 빌드했어요. 이 저장소는 완성된 GSI에 파일을 끼워 넣기만 하므로 그 방법을 쓸 수 없어요. 그래서 사용자가 다음처럼 정했어요.

- **카메라 상태를 지켜보는 서비스 `npay-ir`**: NDK 카메라 가용성 콜백으로 흑백 카메라(0번)가 열리면 IR LED를 켜고 닫히면 꺼요. 어느 앱이 열어도 같아요. 시작할 때와 SIGTERM을 받을 때 LED를 꺼요. cameraserver가 죽으면 NDK가 모든 카메라를 '쓸 수 없음'으로 알리는데, 이 경우는 카메라 목록을 다시 읽어 실제로 열린 것과 구별해요. 켤지 말지 정하는 규칙은 `templates/ir/ir.hpp`에 따로 두고 `tests/ir_test.cpp`로 확인해요.
- **Aperture는 고치지 않아요**: 처음에는 흑백 화면에 IR이 켜진 채로 열리고, 전환 버튼을 누르면 컬러로 바뀌어요. 시스템 앱을 바꿔 넣지 않아서 위험이 가장 적어요.

카메라 번호는 실기기 기준으로 1번이 컬러, 0번이 흑백이에요. HAL은 0번을 Back, 1번을 Front로 등록해 두었지만 이 값으로는 판단하지 않아요. `dumpsys media.camera`를 보면 두 카메라 모두 `Conflicting devices: None`이라, 컬러를 열어도 0번이 '쓸 수 없음'으로 바뀌지 않아요. IR LED는 `/sys/class/leds/IRled`이고 실제 경로는 `/sys/devices/platform/gpio-leds/leds/IRled/`(gpio-leds 드라이버)예요. 순정 점검 앱 `Midtest_S1551`도 이 LED에 1/0을 써요. shell 권한으로는 이 노드를 읽을 수 없어서 `find /sys/devices -name IRled`로 경로만 찾았어요. 23.2 기기에서 `adb root`를 쓰면 adb가 멈추고 기기가 목록에서 사라져, 재부팅해야 풀렸어요.

정책은 `npay_ir` 도메인만 LED 노드(`npay_ir_led`)에 쓰게 해요. 앱과 shell에는 이 노드 권한을 주지 않아요. 실기기에서 두 가지를 고쳤어요. 하나, Android 15부터는 카메라 NDK가 카메라 목록을 주기 전에 system_server의 가상 장치 관리자(`virtual_device_native_service`)를 찾아요. 이 조회가 막혀 서비스가 멈춰 있었어서, 그 조회와 system_server와의 binder 호출을 정책에 더했어요. 둘, `on boot`에서 띄우면 가상 장치 관리자가 아직 없어 멈춰서 `sys.boot_completed=1` 뒤에 띄워요.

같은 코드를 다른 작업 저장소에서 23.2 디버그 롬으로 빌드해 확인했어요. 서비스는 `npay_ir` 도메인으로 떠서 카메라 서비스 리스너로 등록됐어요. 흑백을 열면 LED가 켜지고, 컬러로 바꾸거나 홈으로 나가면 꺼졌어요. SELinux 거부는 없었고, LED가 켜지고 꺼지는 것은 사용자가 눈으로 확인했어요. 이 저장소의 `build_rom.py`로 만든 이미지는 아직 실기기에서 확인하지 않았어요.

## 설치 도우미

### 창 조작과 임시 작업 폴더 (2026-12-13)

- **버튼**: 창의 버튼을 '다음'과 '멈춤' 두 개로 줄였어요. '이어 하기', '선택한 단계부터', '처음부터', '의존성 점검' 버튼은 없앴고, 단계 목록은 상태만 보여 줘요. '다음'은 체크포인트의 다음 단계 하나만 진행하고 멈춰요. 단계마다 묻던 "이 단계를 진행할까요?"는 터미널에서 끝까지 이어 갈 때만 물어요. 특정 단계부터 하는 일은 터미널의 `from <단계>`로 해요.
- **다시 열 때**: 진행 중인 체크포인트가 있으면 "계속하시겠습니까?"를 물어요. '아니요'는 체크포인트만 지우고 시작 화면으로 가요. 받아 둔 백업과 빌드 파일은 남아요.
- **진행 표시**: 왼쪽 레일의 7칸 미터와 현재 작업 막대를 전체 진행 막대 하나로 합쳤어요. 오른쪽 위 시간은 끝까지 남은 시간 대신 지금 단계의 남은 시간이에요.
- **대화상자**: 질문·경고·알림을 같은 모양으로 맞췄어요. 기기에 쓰기 전 경고는 빨간 문장이고 기본 버튼은 '아니요'예요.
- **임시 작업 폴더**: 도구와 받은 큰 파일을 OS 임시 폴더의 `npay-connect/` 아래(`toolchain/`, `downloads/`)에 모았어요. 환경 변수 `NPAY_TOOLCHAIN`은 `NPAY_TEMP`로 바꿨고, GSI와 HeliBoard는 프로그램 폴더의 `work/gsi`, `work/ime` 대신 `downloads/gsi`, `downloads/ime`에 둬요. 처음 쓴 위치는 `work/temp-root`에 기억해요. 원라인 설치본의 자동 삭제는 이 폴더도 함께 지워요(이름이 `npay-connect`일 때만).

### Windows C++ 컴파일러 (2026-12-14)

- Windows에서 `c++`가 없으면 2단계의 C++ 테스트를 건너뛰고 1단계는 설치 방법만 안내했어요. 이제 1단계가 [llvm-mingw](https://github.com/mstorsjo/llvm-mingw) 20261202(UCRT, x86_64)를 `app/toolchain.lock`에 고정한 URL·SHA-256으로 임시 작업 폴더의 `toolchain/`에 받아요. 다른 도구와 같은 방식이고 관리자 권한이 필요 없어요.
- Visual Studio Build Tools는 고르지 않았어요. 설치가 수 GB이고 관리자 권한이 필요하며, 고정 파일 하나로 받을 수 없어요. LLVM 공식 Windows 설치본의 clang은 링크할 때 MSVC 헤더·라이브러리가 따로 필요해요.
- llvm-mingw에는 `c++.exe`와 ASan·UBSan 런타임이 들어 있어 macOS·Linux와 같은 명령(`-fsanitize=address,undefined -Werror`)을 그대로 써요. macOS용 llvm-mingw 20261202로 `tests/protocol_test.cpp`를 x86_64 Windows 대상으로 경고 없이 빌드했고, 실행 파일이 `libclang_rt.asan_dynamic-x86_64.dll`, `libc++.dll`, `libunwind.dll`을 쓰는 것을 확인했어요. 세 DLL은 llvm-mingw의 `bin/`에 있고 그 폴더를 PATH 앞에 둬요. 실제 Windows에서 1단계가 llvm-mingw를 받고, 2단계의 C++ 프로토콜 테스트(ASan·UBSan)와 Kotlin SDK 테스트가 통과하는 것을 확인했어요(2026-12-14).

### Windows에서 고친 것 (2026-12-14)

실제 Windows 호스트에서 단계를 진행하며 나온 문제를 순서대로 적었어요. 이 날 실제 Windows에서 확인한 범위는 1~2단계, WinUSB 드라이버 설치, 3단계 probe, 23.2 GAPPS ROM 빌드예요.

- 같은 날 Windows 보고 두 건을 고쳤어요. ① cmdline-tools를 풀다 `listenablefuture-9999.0-empty-to-avoid-conflict-with-guava.jar` 경로가 261자가 되어 MAX_PATH(260자)에 걸렸어요(풀 때만 붙는 `.tmp-<버전>-<PID>\cmdline-tools\`가 34자). 이제 Windows는 zip을 확장 경로(`\\?\`)로 풀고, 경로 탈출 검사는 원래 경로로 해요. ② `winusb.ps1`에서 `Get-FileHash`를 찾지 못했어요. 원인은 확인하지 못했고, 해시를 .NET `SHA256`으로 계산하게 바꿨어요. ①은 실제 Windows에서 cmdline-tools와 Android SDK 설치가 끝나는 것까지 확인했어요(2026-12-14). ②도 실제 Windows에서 WinUSB 드라이버 설치가 끝나는 것까지 확인했어요.
- Windows 호스트 테스트에서 `make_zip`이 SHA256SUMS와 다른 파일을 찾았을 때 zip을 연 채로 지우려다 `PermissionError`로 끝나는 것을 찾았어요(Windows는 열린 파일을 지울 수 없어요). 이제 zip을 닫은 뒤 지우고 `ValueError`로 멈춰요. 같은 테스트에서 3.4GB·31GB 빈 파일을 `truncate`로 만들던 테스트는 Windows에서 실제로 0을 써서 느리거나 디스크를 채울 수 있어, 크기만 있는 가짜 경로와 NTFS 희소 파일로 바꿨어요. 고친 뒤 실제 Windows에서 Python 호스트 테스트가 실패 없이 끝났어요(2026-12-14, e2fsprogs·sh 전용 21개는 건너뜀).
- Windows에서 3단계 probe가 mtkclient에 들어가기 전에 `usb.core.NoBackendError: No backend available`로 끝났어요. 남은 0E8D 장치를 기다리는 `brom_unlock.py`의 `usb.core.find`가 백엔드를 지정하지 않아서예요. Windows에는 시스템 libusb가 없고 mtkclient는 자기 패키지의 `Windows/libusb-1.0.dll`을 직접 지정해요. 이제 `enter_fastboot.libusb_backend()`로 같은 DLL을 써요. 로그 첫 줄의 `fuse library not installed`는 FUSE 경로를 일부러 끈 것이라 문제가 아니에요. 고친 뒤 실제 Windows에서 probe가 통과했어요(2026-12-14).
- probe가 통과한 뒤에도 Windows 창에는 mtkclient 출력이 빈 줄로만 보이다가 몰아서 나왔어요. mtkclient는 import할 때 `sys.stdout`을 UTF-8 `TextIOWrapper`로 다시 감싸는데, 이 래퍼가 Windows에서 `\n`을 `\r\n`으로 바꾸고 출력을 쌓아 둬요. 창은 `\r`을 진행 줄 다시 쓰기로 보고 그 줄을 지웠어요. 이제 mtkclient를 불러온 뒤 출력을 `newline="\n"`, `write_through=True`로 다시 설정하고, 창도 `\r\n`을 줄바꿈으로 봐요.
- userdata를 뺀 언락 전 백업이 Windows에서는 NTFS여도 약 20GB를 0으로 채웠어요. 희소 파일 판정이 `st_blocks`를 봐서 Windows에서는 늘 '안 됨'이었고, NTFS는 희소 표시가 없는 파일을 늘리면 그 구간을 0으로 실제로 써요. 이제 `app/archive.py`의 `set_sparse`(FSCTL_SET_SPARSE), `set_size`(SetEndOfFile), `allocated_size`(GetCompressedFileSizeW)로 판정하고 사본을 만들어요. 희소 표시가 거부되면 지금처럼 직접 0을 채워요. 실제 Windows에서는 아직 확인하지 않았어요.
- Windows ROM 빌드가 진단 CLI(`npay-diag`)를 만드는 `kotlinc.bat`에서 exit status 1로 끝났어요. `kotlinc.bat`은 인자를 `%~1`과 `shift`로 하나씩 다시 읽어서 따옴표 없는 `;`를 구분자로 봐요. Python은 공백이 없는 인자에 따옴표를 붙이지 않으니 `android.jar;npay-hardware-sdk.jar` classpath가 둘로 쪼개졌어요. 2단계 Kotlin 테스트는 classpath가 하나라 통과했어요. 이제 `-classpath`를 인자 파일(`@<tmp>/<이름>.classpath.args`)로 넘기고, kotlinc 2.1.21의 해석 규칙대로 따옴표 안의 `\\`와 `"`를 이스케이프해요. 하드웨어 점검 앱 빌드도 같아요. macOS에서 kotlinc 2.1.21로 공백이 든 경로의 인자 파일 컴파일을 확인했고, 실제 Windows에서 23.2 GAPPS + 점검 앱 포함 빌드가 통과했어요(2026-12-14).
- 창의 기록은 화면에만 있어서 Windows에서 실패하면 화면을 복사해야 원인을 볼 수 있었어요. 이제 창을 열 때마다 `work/logs/window-<날짜>-<시각>-<pid>.log`에도 같은 내용을 남기고 최근 20개만 둬요. 시리얼 같은 단말 정보가 들어갈 수 있어 프로그램 폴더의 `work/`(gitignore)에만 둬요(2026-12-14 사용자 결정).
- Windows에서 23.2 GAPPS + 점검 앱 포함 빌드가 `이미지 안 파일의 권한·소유자·라벨이 맞지 않아요: \system\etc\npay-hwtest`로 멈췄어요. 점검 앱 디렉터리를 `str(Path(HWTEST_APK).parent)`로 만들어서 Windows에서 역슬래시 경로가 됐고, ext4 편집기는 이를 이름 하나로 받아들였어요. 이제 `PurePosixPath`로 만들고, `ext4img`의 `write`·`mkdir`는 `/`로 시작하지 않거나 `\`가 든 경로를 바로 거절해요. 고친 뒤 실제 Windows에서 같은 옵션의 빌드가 통과했어요(2026-12-14).
- 이어서 WinUSB 설치가 `libwdi:error [wdi_tokenize_file] Could not read file to tokenize`와 `Access denied`로 실패했어요. libwdi 1.5.1은 `--external` INF를 `fopen(src, "r")`(텍스트 모드)로 열고 `fread`가 읽은 바이트 수를 `ftell` 크기와 비교해요. Windows 텍스트 모드는 CRLF를 LF로 줄여서, `winusb.ps1`이 CRLF로 쓴 INF는 항상 크기가 맞지 않았어요. 이제 INF를 LF로 써요. 참고한 [naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool)의 `drivers.ps1`도 LF 템플릿을 그대로 써요. 실제 Windows에서 네 모드의 드라이버 설치가 끝나는 것을 확인했어요(2026-12-14).

### ROM 빌드 분리와 창 디자인 v3 (2026-12-15)

- **ROM 빌드를 설치 흐름에서 뺐어요**: 설치 단계는 의존성 설치, 호스트 테스트, 언락 전 백업, 부트로더 언락, 순정 백업, ROM 설치의 6개예요(`core.STEP_NAMES`). ROM 빌드는 창의 'ROM 빌드' 메뉴와 터미널의 `app.cli build`로 따로 해요. 메뉴는 왼쪽 레일 맨 아래에 있고 만든 빌드 개수를 배지로 보여 줘요. 누르면 빌드 목록 페이지(빌드마다 카드, 빌드 폴더 경로, '새로 빌드')가 열려요. 쉬는 중이면 기기 없이 언제든 쓸 수 있고, 체크포인트의 단계는 바뀌지 않아요. 창이 켜져 있으면 `app.cli build`는 창 세션의 `build` 모드로 가요.
- **6단계 ROM 설치가 빌드를 골라요**: 늘 설치할 빌드를 물어요. 만든 빌드마다 하나씩과 맨 끝의 '새로 빌드하기…'(그 자리에서 빌드하고 이어서 설치)가 나와요. 빌드가 하나도 없으면 `빌드가 없어요. 지금 만들까요?`(빌드하기/아니요)를 묻고, '빌드하기'면 기기를 bootloader에 둔 채 그 자리에서 빌드해요. 다음 단계가 빌드였던 옛 체크포인트는 설치로 옮겨요.
- **시작 화면**: `무엇을 할까요?`에서 '단말에 설치'(6단계)와 'ROM만 빌드'('ROM 빌드' 페이지) 중에서 골라요.
- **창 디자인 v3**: 강조색을 초록 하나로 줄였어요. 왼쪽 레일은 6단계(지금 단계는 초록 알약)와 그 아래 전체 진행(%와 막대), 맨 아래 'ROM 빌드' 메뉴예요. 오른쪽 작업 영역은 초록 단계 배지(`N / 6`)·제목·시간, 단계 설명, 작업 카드(작업 이름, 속도·남은 시간이나 경과 시간, 얇은 막대), '지금 할 일', 기록 순이에요. 오른쪽 위 시간은 쉬는 중에는 그 단계의 예상 시간, 진행 중에는 남은 시간, 끝나면 마친 시각을 보여 줘요(2026-12-13에는 진행 중의 남은 시간만 보여 줬어요).
- **버튼**: 아래 왼쪽에 '초기화'(빨간 글씨, 쉬는 중에만)와 '이전', 오른쪽에 '다음: N. …'/'멈춤'을 둬요. '초기화'는 진행 기록을 지울지 물은 뒤 시작 화면으로 가요. 만든 빌드와 백업은 남아요.
- **위험 확인**: 기기 쓰기 경고는 왼쪽에 '아니요'(기본), 오른쪽에 빨간 '진행하기'를 둬요. 빌드 옵션의 '초기 설정 스킵'은 체크 상자예요.

## 검증

### 호스트 테스트

`python -m app.cli test`로 돌려요. 모든 카드 데이터는 합성 fixture예요.

| 대상 | 검사하는 것 |
| --- | --- |
| 설치 스크립트 (Python) | 모의 fastboot에서 설치·업데이트·원복의 명령 순서, 잠금·초기화 동의·복수 장치·snapshot·그룹 여유·쓰기 실패 시 중단, 접두사 없는 16진수, 잘못된 manifest, 판과 릴리스의 불일치, Google 패키지 확인, vbmeta 단계 오탐의 회귀, `update`가 userdata를 포맷하지 않는 것 |
| BROM 언락 스크립트 (Python) | 합성 USER 사본으로 GPT CRC, seccfg·vbmeta_a 대조, 잘린 사본, 언락 전후 lock state, 백업·언락 기록 덮어쓰기 거부, `--confirm` 값. 기기 단계는 테스트에 없어요. |
| 설치 흐름 (Python) | 체크포인트 저장과 이어 가기, '다음'이 묻지 않고 한 단계만 진행하는 것, 건너뛴 단계, 남은 시간 추정, 명령 출력 캡처와 멈춤, 기기 쓰기 경고에 '아니요'면 멈추고 '예'면 `--confirm` 값을 채우는 것, 산출물 폴더(프로그램 폴더 안은 거절), 프로그램 폴더 자동 삭제 조건, 빌드 옵션 기본값과 ADB '계속' 경고, 백업 zip의 해시 대조·숨은 파일 제외·변조 거부, zip·7z 풀기, 빌드 목록 정렬, 6단계가 만든 빌드 중 고르거나 없으면 빌드를 권하는 것, 'ROM 빌드'(`run_build`)가 체크포인트의 단계를 바꾸지 않는 것, 다음 단계가 빌드였던 옛 체크포인트가 설치로 옮겨 가는 것 |
| 설치 도우미 창 (Python, PySide6) | 화면 없이 띄워 명령 출력의 `\r` 진행 줄 다시 쓰기, 기기 쓰기 질문이 경고 대화상자로 뜨는 것, 빌드 옵션 대화상자, 기기에 쓰는 중 멈춤 버튼 비활성화, '다음'·'멈춤' 두 버튼과 '다음'이 체크포인트를 따르는 것, 다시 열 때 계속할지 묻는 것, 진행 막대와 다운로드 표시 |
| 실행기 (sh) | `NpayConnect.sh`의 원라인 설치: 새 설치, 다시 설치할 때 `work/` 유지, `.git`이 있거나 관계없는 파일이 든 폴더 거절, 터미널이 없으면 예로 진행, 받기 실패. `NpayConnect.ps1`은 이 호스트에서 실행할 수 없어 ASCII 전용·한글 문구 디코딩 같은 파일 형식만 봐요 |
| 순정 백업 스크립트 (Python) | 합성 USER 사본에서 만든 파일이 설치 스크립트의 기대와 맞는지, 이미 있는 파일을 덮어쓰지 않는지, 변조된 메타데이터와 해시 기록이 없는 백업을 거부하는지 |
| 카드 코덱 (C++) | 주소·정의되지 않은 동작 sanitizer로 실행해요. CRC 독립 벡터, 프레임 잘림·변조, 실제 신원 응답 배치와 빌드 0006·0010, 모델·펌웨어 불일치, ATR의 길이·TCK, 트랙 TLV 중복·잘림 |
| Kotlin SDK | RF 타입, 트랙 길이, 두 영역 중 IC 선택과 밝기 계산, 입력 범위·복귀 오류·손상된 응답 처리, `verifyModule()`의 반환값 |
| ext4 편집기 (Python) | mke2fs로 만든 이미지에 새 파일·디렉터리 쓰기, 디렉터리 블록 늘리기, 조각난 빈 공간에서 extent 인덱스 블록 만들기, 파일 교체, 지원하지 않는 기능 거절, 공간 부족. 결과를 e2fsck와 debugfs로 확인해요 |
| ROM 빌드 (Python) | 키보드 언어 목록과 HeliBoard 설정 문자열, 기본 옵션이 실기기 템플릿과 같은지, 빌드 옵션 인자 검증, 기기 스크립트에 옵션 값이 채워지는 것, SDK jar 구성과 재현성 |
| 부팅 기본값 (sh) | 가짜 `settings`로 `npay-defaults`·`npay-keyboard`를 돌려 ADB 첫 부팅만·계속·끄기, 화면 꺼짐 시간 선택지, 화면·키보드 옵션이 바뀔 때만 적용되는지 |
| 도구·점검·CLI·창 세션 (Python) | 고정 해시로 받기와 풀기(경로 탈출 거절), 임시 작업 폴더 위치 기억, 도구 점검표, WinUSB 판정, CLI 명령과 세션 연결, 창 세션의 인증과 질문 응답 |
| 다국어 (Python) | 한국어·영어 키와 자리표시자 일치, 코드에서 쓴 키가 있는지 |

PySide6가 있는 macOS arm64 환경에서 `unittest discover`로 Python 테스트 148개가 모두 통과했어요(2026-12-13).

빌드 결과물은 빌드 스크립트가 확인해요. 넣은 파일을 이미지에서 다시 꺼내 해시·모드·라벨을 대조하고 비트맵과 빈 개수를 자체 검사해요. `e2fsck -fn` 통과를 보고(Windows는 e2fsck가 없어 자체 검사만 해요) manifest에 기록해요. 서비스는 Android linker64를 쓰는 AArch64 PIE이고 NEEDED 라이브러리는 libc·libm·libdl이에요.

### 실기기 관측 (2026-12-09)

22.2 GAPPS로 기기에 설치한 마지막 빌드까지의 결과예요. `verify-boot`는 이때의 설치 스크립트에 있던 동작이고 2026-12-15에 없앴어요. 23.2에서 본 것은 [Android가 뜬 뒤](#android가-뜬-뒤)와 [23.2에서 root 부팅 스크립트가 막힌 일](#232에서-root-부팅-스크립트가-막힌-일-2026-12-14)에 있어요.

| 항목 | 결과 |
| --- | --- |
| `verify-boot` | 통과. Android 15, API 35, arm64, 슬롯 A, 릴리스 `22.2-20260105-GAPPS-EXT4-GSI`, 리더 서비스 `running`, enforcing, Google 패키지 세 개 활성 |
| `/dev/ttyS1` | `crw-rw---- system system u:object_r:ttyS_device:s0` |
| `npay-hw identity` (셸 UID, enforcing) | `NC1-KIS P10010` |
| reader 관련 avc 거부 | 서비스 동작에 영향을 주는 것 없음. init 전환의 `noatsecure`만 남아요. |
| 카드 없이 `rf`·`ic`·`msr` | 각각 프레임 오류·프레임 오류·시간 초과를 돌려주고, 매번 정상모드 신원이 다시 확인됐어요. 진행 표시 파일도 남지 않았어요. 리더 소스가 마지막으로 바뀐 빌드에서 확인했어요. |
| LED | MSR 파랑, IC 초록 요청이 성공하고 sysfs 값이 일치했어요. 사용자가 점등을 확인했어요. |
| 배터리 표시 | 부팅 뒤 `AC powered: false`, `status: 3`, `level: 100`, `present: true`. 부팅 1분 뒤에도 켜져 있었어요. AC 전원으로 넣었던 이전 빌드에서는 설정 앱과 빠른 설정의 100% 표시를 사용자가 확인했어요. |
| 화면 | `screen_off_timeout=2147483647` |
| 키보드 | `init.svc.npay-keyboard=stopped`, 패키지 경로 `/system/app/HeliBoard/HeliBoard.apk`, 기본 키보드 `helium314.keyboard/.latin.LatinIME`, 켜진 키보드에 AOSP 키보드 없음. 설정 파일은 앱 UID 소유이고 데이터 폴더와 같은 라벨이에요. |
| 홈 앱 | `com.android.launcher3` 하나뿐이에요. 다른 런처를 설치하면 기본 앱 설정이나 `cmd package set-home-activity`로 바꿀 수 있어요. 바꿔 보지는 않았어요. |

## 확인하지 못한 것

**카드 리더와 주변 장치**

- 실제 카드로 RF 타입, IC ATR 길이, MSR 트랙 길이를 읽는 시험. 사용자가 나중으로 미뤘어요.
- IC OFF(E9/03) 응답의 개별 확인.
- LED의 나머지 색, 밝기 변경, OFF를 눈으로 보는 것.
- 검사 중 난 소리의 원인과 `pay_buzzer`의 의미.
- Wi-Fi 외 주변 장치(Bluetooth, 이더넷, 오디오, 카메라, 조도, USB). 사양서의 부품 기재만으로 vendor HAL 호환성을 판정하지 않아요.

**ROM과 기본값**

- 실제 초기화(userdata 포맷) 뒤 첫 부팅에서 기본값과 키보드 설정이 들어가는지. 표시를 지우고 재설치하는 방식으로만 확인했어요.
- 한글이 실제로 입력되는지, 화면에서 충전 표시가 사라졌는지. 사용자가 화면에서 확인해야 해요.
- 빌드 옵션(화면 꺼짐 시간, 키보드 언어, ADB)의 기기 동작 전체. 23.2에서 ADB `always`, 화면 꺼짐 안 함, HeliBoard 기본 키보드만 봤어요. `first-boot`가 다음 부팅에서 ADB를 닫는 것은 호스트 테스트로만 확인했어요.
- `ext4img.py`로 만든 이미지를 기기에 설치해 부팅하는 것(2026-12-13 기준). 2026-12-13 뒤의 빌드는 이 편집기로만 만들므로, 2026-12-14~15의 23.2 실기기 설치가 이 경로를 거쳤어요.
- 전원이 연결되지 않았다고 보고하는 것이 백그라운드 작업에 주는 실제 영향.
- Google 계정 로그인, 스토어 다운로드, Play Protect 인증 상태.
- 더 새 베이스(20261207)가 이 기기의 vendor 정책과 합쳐 컴파일되는지, 부팅하는지.

**설치·언락 도구**

- `restore`를 실기기에서 실행한 기록이 없어요. 고친 `install_rom.py`의 `install`은 2026-12-14에 23.2로 돌렸어요([2026-12-09 실기기 설치](#2026-12-09-실기기-설치)).
- `brom_unlock.py`의 `backup`과 `unlock`을 옮긴 뒤 실기기에서 실행하는 것.
- 지금의 실행기와 설치 도우미(창·CLI)로 기기 단계(언락·설치)를 실기기에서 돌리는 것.
- Windows 호스트에서 백업·언락·설치처럼 기기에 쓰는 단계. 2026-12-13까지는 Windows에서 아무것도 실행하지 못했고, 2026-12-14에 1~2단계, WinUSB 드라이버, 3단계 probe, ROM 빌드까지 확인했어요([Windows에서 고친 것](#windows에서-고친-것-2026-12-14)). 희소 파일 처리(`app/archive.py`)는 실제 Windows에서 확인하지 않았어요.
- 09:19 USB 오류의 원인과 재현 조건.
- crash(0) 뒤 BROM으로 갈지 Preloader로 돌아올지를 정하는 조건.
- 언락 뒤 순정 OS의 부팅. 언락 직후 바로 커스텀 ROM을 올렸어요.
- `lpdump-a.txt`가 AOSP `lpdump`의 실제 출력과 같은지.
- Linux 호스트. root 요구는 macOS 커널 드라이버 때문에 생긴 거예요.
