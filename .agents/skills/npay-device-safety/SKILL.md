---
name: npay-device-safety
description: Npay Connect 실기기(단말)에 접근하는 모든 작업 전에 읽어요. 언락, 백업, fastboot, ROM 설치·복구, adb 셸, 리더·LED 진단(npay-hw)을 돌리거나 그 코드를 고칠 때 써요.
---

# 단말 안전 규칙

## 쓰기 전

- 기기에 쓰는 일은 둘뿐이에요: seccfg 언락(`brom_unlock unlock`), A 슬롯 기록(`install_rom install|update|restore`).
- 설치 흐름은 쓰기 전에 경고(예/아니요, 기본 '아니요')로 묻고, '예'면 스크립트의 `--confirm` 값을 채워요. **이 경고에 에이전트가 스스로 '예'라고 답하지 않아요.** 무엇을 쓰는지 사용자에게 설명하고 사용자의 답을 받아요. 스크립트를 직접 돌릴 때의 `--confirm` 값(`UNLOCK-SECCFG`, `ERASE-USERDATA:<시리얼>`, `KEEP-USERDATA:<시리얼>`, `RESTORE-A:<시리얼>`)도 사용자가 승인한 뒤에만 넣어요.
- 언락 전에는 반드시 언락 전 eMMC 백업(3단계 dump)과 `SHA256SUMS`가 있어야 해요. 범위는 전체(기본) 또는 사용자가 고른 경우 userdata 빼기(`userdata-skipped.json`)예요. 에이전트가 스스로 userdata 빼기를 고르지 않아요. 순정 복구 파일과 zip(5단계 backup)은 설치 전에 있어야 해요.
- `install`은 userdata를 지워요. 같은 배포판의 새 빌드면 `update`를 써요. 베이스(서명 키)가 다르면 `install`이 필요해요. `install_rom.py update`는 세션 폴더의 설치 기록(`installed.json`)과 LineageOS 버전이 다르면 쓰기 전에 멈추고, 기록이 없으면 경고만 해요.
- 연결된 기기의 시리얼이 체크포인트·`device.json`과 다르면 멈춰요.

## 쓰는 동안

- 기록 중에는 멈추지 않고, 케이블과 12V 어댑터를 건드리지 않게 안내해요.
- 실패하면 마지막 성공 단계와 현재 모드(bootloader, fastbootd)를 먼저 확인해요. 복구는 `install_rom restore`(순정 system_a, vbmeta_a).

## 화면과 소리

- 단말 화면을 `input swipe`, `uiautomator` 같은 자동 조작으로 움직이지 않아요. 설정 토글처럼 화면에서 할 일은 위치를 알려 주고 사용자에게 부탁해요. 값 조회·변경은 `settings`, `getprop`, `dumpsys`로 해요.
- LED, RF·IC·MSR 검사처럼 눈에 띄거나 소리가 날 수 있는 동작은 하기 전에 알려요.

## 네트워크

- ADB는 USB로만 붙어요. 이 보드의 USB-C는 하드웨어 스위치(`/sys/class/xcusb_class/usbsel_device`)가 호스트 모드면 PC에 안 보이고, 빌드의 `npay-usb`가 USB 디버깅을 따라 켜지면 장치 모드, 꺼지면 호스트 모드로 바꿔요. 무선 5555는 닫아요. ADB가 켜져 있으면 케이블을 꽂은 누구나 승인 없이 root 셸을 얻으니 단말을 둘 때 알려요. 스위치를 손으로 바꾸는 것도 기기 상태 변경이라 미리 알려요.
- 빌드 옵션 `--adb`의 기본값은 `off`예요. 그 빌드에서 ADB가 필요하면 기기의 개발자 옵션에서 USB 디버깅을 켜 달라고 사용자에게 부탁해요. 빌드 옵션에서 ADB '계속'의 경고에도 스스로 '예'라고 답하지 않아요.

## 개인 정보

- 세션 폴더의 로그에는 ME_ID, SOC_ID, eMMC CID가 들어가요. 시리얼, 백업 해시와 함께 저장소에 넣지 않아요(`work/`는 gitignore).
- 언락 전 원본 백업(세션 폴더)의 기본 위치는 산출물 폴더의 `sessions/`예요(예전 판이나 직접 고른 경우 프로그램 폴더의 `work/sessions/`). 원라인 설치본은 설치를 마치고 창을 닫으면 프로그램 폴더를 지우니(산출물 폴더에 순정 백업 zip이 있을 때만), 그 zip을 다른 곳에도 보관하라고 알려요.
