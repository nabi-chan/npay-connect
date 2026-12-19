---
name: npay-build-rom
description: Npay Connect용 LineageOS 23.2(또는 22.2) system.img를 빌드하거나 빌드 옵션(Play 서비스, 키보드 언어, 화면 꺼짐, ADB, 하드웨어 점검 앱, 시스템 언어, 초기 설정 건너뛰기)을 바꾸거나, 빌드 결과를 검증할 때 써요. app/scripts/build_rom.py, ext4img.py, build_sdk.py, build_hwtest.py, templates/ 폴더(Jinja 템플릿), sdk/src/hwtest(점검 앱)를 고칠 때도 써요.
---

# ROM 빌드

## 구성

- `app/scripts/build_rom.py`: 베이스 GSI를 SHA-256으로 알아보고 리더 서비스·SELinux 정책·SDK·진단기·기본값 스크립트·키보드를 넣어 `out/<이름>/`에 `system.img`와 `manifest.json`을 만들어요. 설치 흐름은 산출물 폴더의 `builds/<이름>/`에 만들어요.
- `app/scripts/ext4img.py`: ext4 이미지를 외부 도구 없이 고치는 순수 Python 편집기예요. Windows에서도 같은 코드로 빌드해요. 지원하지 않는 이미지 기능(metadata_csum, htree 디렉터리 쓰기 등)은 열 때 거절해요. 범위를 넓히면 `tests/test_ext4img.py`에 mke2fs로 만든 이미지 테스트를 더하고 e2fsck로 확인해요.
- `app/scripts/build_sdk.py`: `sdk/`를 `out/sdk/npay-hardware-sdk-<sdk/VERSION>.jar`와 `-sources.jar`로 패키징해요.
- `templates/`: 이미지에 넣는 파일. `.j2`는 `build_rom.render()`가 Jinja2로 렌더링해요(`trim_blocks`, `lstrip_blocks`, `StrictUndefined`). 경로는 `templates/` 기준이에요(예: `render("boot/npay-adb.j2")`).
  - `boot/`: 부팅 뒤 스크립트 `npay-adb.j2`(root, 유선 ADB·루트 디버깅), `npay-keyboard.j2`(root, 키보드 설정), `npay-defaults.j2`(shell, 나머지 기본값)와 `npay-defaults.rc`. 공통 조각 `_options.j2`(빌드 옵션 머리, `options("build", "adb", …)`로 필요한 값만), `_adb_on.j2`(이번 부팅에 ADB를 켤지), `_signature.j2`(옵션 묶음 적용 표시)를 같이 써요. `_`로 시작하는 조각은 이미지에 따로 넣지 않아요.
  - `reader/`: 리더 서비스 C++(`service.cpp`, `reader.cpp`, `reader.hpp`, `protocol.hpp`), `npay-reader.rc.j2`·`reader.cil.j2`(`build_rom.LEDS`로 LED 권한 줄과 SELinux 라벨을 반복), `file_contexts`.
  - `ir/`: IR LED 서비스 `npay-ir` C++(`service.cpp`, 켤지 정하는 규칙 `ir.hpp`, 호스트 시험 `tests/ir_test.cpp`), `npay-ir.rc.j2`·`ir.cil.j2`(`build_rom.IR_LED`로 LED 권한 줄과 SELinux 라벨), `file_contexts`. 부팅이 끝난 뒤(`sys.boot_completed=1`) 시작해요.
  - `keyboard/keyboard-preferences.xml.j2`: 켤 언어(`enabled_subtypes`)와 처음 배열(`selected_subtype`), 숫자 줄·진동 기본값.
  - `launcher/`: 홈 기본 배치 APK의 매니페스트와 `res/xml/partner_default_layout.xml`.
  - `tools/npay-hw`: 기기 셸 진단기.
- 템플릿에 새 변수를 넣으면 `build_rom`에서 값을 넘기고 `tests/test_build_rom.py`·`tests/test_rom_defaults.py`에 렌더링 결과 확인을 더해요.

## 빌드 옵션

| 인자 | 값 | 기본 |
| --- | --- | --- |
| `--lineage` | 23.2 / 22.2 (23.2는 Android 16, 22.2는 Android 15. 버전별 mapping·버전 속성 파일·API는 `REFERENCES`에) | 베이스와 같은지만 확인 (창 기본 23.2) |
| `--play` | include / exclude | 베이스 종류와 같은지만 확인 (GAPPS / VANILLA) |
| `--keyboard-languages` | `app/scripts/keyboard_languages.json`의 코드, 쉼표 목록. 첫 번째가 처음 배열 | `ko,en-US` (`--ime-apk`가 있을 때만) |
| `--screen-timeout` | default / 1m / 10m / 15m / 30m / 1h / 6h / never (`default`는 Android 기본 1분) | never |
| `--adb` | first-boot / always / off | off |
| `--hw-test` | include / exclude (하드웨어 점검 앱, `/system/etc/npay-hwtest/`에 두고 부팅 뒤 빌드마다 한 번 `pm install -r -g`) | exclude |
| `--system-language` | ko-KR / en-US (`/system/build.prop`의 `ro.product.locale`, 원본과 같은 0600) | ko-KR |
| `--setup` | normal / skip (skip: 시간대 `persist.sys.timezone=Asia/Seoul`, `npay-defaults`가 설정 안 끝난 기기에서 한 번 마법사 완료·끄기와 보고·수집 끄기) | normal |

점검 앱 서명 키는 `--hw-test-keystore`(기본 `work/keys/npay-hwtest.p12`와 `.pass`)예요. 처음 빌드할 때 만들고, 배포용 APK(`app/scripts/build_hwtest.py --out <파일>.apk`)도 같은 키로 서명해요. 키 파일은 저장소에 넣지 않아요.

ADB가 켜져 있으면 같은 네트워크의 누구나 승인 없이 root 셸을 얻어요. `off`는 새 빌드의 첫 부팅에 한 번 닫고, `first-boot`는 새 빌드의 첫 부팅에 열고 다음 부팅에 한 번 닫고, `always`는 매 부팅 열어요. 그 밖의 부팅은 사용자가 설정에서 바꾼 USB 디버깅을 그대로 둬요(설치 흐름은 경고로 한 번 더 확인해요). `--screen-timeout`은 기기 스크립트의 `NPAY_SCREEN_TIMEOUT`(ms 또는 `default`)이 되고, `default`는 지금 값이 이 스크립트가 넣을 수 있는 값일 때만 60000으로 되돌려요. 이 동작을 바꾸면 `tests/test_rom_defaults.py`를 같이 고쳐요.

## 빌드하기

보통은 설치 단계와 따로 `python -m app.cli build`나 창의 'ROM 빌드' 메뉴로 해요. 6단계 ROM 설치는 만든 빌드 중 하나를 고르고, 없으면 그 자리에서 빌드해요. 손으로 할 때는:

```sh
python app/scripts/build_rom.py --base <임시 작업 폴더>/downloads/gsi/<베이스>.img --out out/npay-gapps \
  --ndk <NDK r27c> --android-jar <android.jar> --d8 <build-tools 36.1.0/d8> --kotlinc <kotlinc> \
  --ime-apk <임시 작업 폴더>/downloads/ime/HeliBoard_4.2-release.apk --keyboard-languages ko,en-US --screen-timeout never --adb off
```

도구 경로는 `app/env.py`의 `find_toolchain()`이 찾아요(임시 작업 폴더의 `toolchain/`). 임시 작업 폴더는 `NPAY_TEMP` → 시작 화면에서 고른 폴더(`work/temp-root` 둘째 줄 `chosen`) → `work/temp-root`에 기억한 위치 → OS 임시 폴더의 `npay-connect/` 순서로 정해요.

## 검증

- 빌드는 넣은 파일마다 내용·권한·소유자·SELinux 라벨을 다시 읽어 확인하고 자체 검사(비트맵·빈 개수·디스크립터 체크섬)를 해요. e2fsck가 있으면(macOS·Linux) `e2fsck -fn`도 돌려요.
- 같은 입력과 옵션이면 이미지 해시가 같아야 해요(시각을 부모 디렉터리에서 물려받아요). 바뀌면 원인을 찾아요.
- 베이스 GSI 이미지(약 3.3GB)와 빌드 결과(약 3.1GB)는 다 쓰면 지워요. 디스크가 빠듯해요.
- 실기기 설치는 `npay-device-safety` 스킬을 따라요.
