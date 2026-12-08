---
name: npay-ui-copy
description: Npay Connect 설치 도우미의 화면 문구(창, CLI, 설치 흐름, app/scripts 출력)를 더하거나 고칠 때, 한국어·영어 번역 키를 다룰 때 써요. app/locales, app/i18n.py, t("...") 호출을 건드리는 작업에 써요.
---

# 화면 문구와 다국어

## 규칙

- 사용자에게 보이는 문구는 코드에 직접 쓰지 않고 `from app.i18n import t`로 불러요. `app/scripts/*.py`도 맨 위에서 저장소 루트를 `sys.path`에 넣고 같은 함수를 써요.
- 키 형식: `<화면명>.<문구>[.<추가상황>]`, 소문자 snake_case. 예: `main.next_button`, `main.next_button.finished`, `install.verify.adb_off`.
- 파일: `app/locales/<언어>/<화면명>.json`. 파일 이름이 키의 화면명과 같아야 해요. 지금 언어는 `ko`, `en`.
- 한국어는 해요체로 써요("진행할까요?", "설치했어요", "연결해 두세요"). 영어는 자연스러운 UI 영어로.
- 자리표시자는 `{name}` 형식이고 두 언어에서 같아야 해요. `key`라는 이름은 `t()`의 인자와 겹치니 쓰지 않아요.
- 동적 키는 `t(f"cli.state.{state}")`처럼 써요. 문자열 그대로 쓴 키는 테스트가 실제로 있는지 확인해요.

## 화면명 소유

| 화면명 | 쓰는 곳 |
| --- | --- |
| common | 공통 (시간 단위, 예/아니요 등) |
| flow, steps, setup, test, dump, unlock, backup, build, install, session_pick, options | `app/core.py` |
| main, start, dialog, guide | `app/gui.py` |
| cli, env, toolchain | `app/cli.py`, `app/env.py`, `app/toolchain.py` |
| build_rom, build_hwtest, install_rom, brom_unlock, enter_fastboot, stock_backup, ext4img, build_sdk | `app/scripts/` |

## 확인

```sh
python -m unittest tests.test_i18n     # 두 언어의 키·자리표시자 일치, 코드에서 쓴 키 존재
QT_QPA_PLATFORM=offscreen python -m unittest tests.test_gui
```

언어는 `NPAY_LANG` → `work/settings.json` → 운영체제 언어 순서로 정해져요. 창의 시작 화면에서 고른 언어가 `work/settings.json`에 남아요. 창에는 나중에 바꾸는 곳이 없어요.
