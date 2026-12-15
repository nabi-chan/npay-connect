[한국어](README.md) · English

# LineageOS 23.2 and a Kotlin SDK for Npay Connect

## Disclaimer

- **This is not an official tool.** It is an unofficial personal project. It is not made or endorsed by Naver Pay (Naver Financial) or the device manufacturer, and they do not support it. Trademarks are used only to identify the device.
- **Use it only on devices you are authorized to modify.** Use it only on a device you own or have the owner's permission to modify. Terminals that are rented or provided under a contract may forbid modification.
- **You are solely responsible for any consequences.** This tool comes with no warranty ([GPL-3.0](LICENSE) sections 15 and 16). You are responsible for everything that results from using it, including a broken device, lost data, a terminal that can no longer take payments, and contractual or legal problems.

## About

A toolkit for repurposing the **Npay Connect** payment terminal (`s1551_public_combo`, MediaTek MT6768/MT6769) as a regular Android device. It keeps the stock kernel and vendor HAL, puts a LineageOS 23.2 (Android 16) GSI on slot A, and adds a hardware service and Kotlin SDK for the card reader and LEDs.

An installer guides you from backing up the stock state and unlocking the bootloader to building, installing and verifying the ROM, and you can resume where you stopped. It installs with one command and needs nothing else installed by hand.

![Installer](docs/screenshots/main-en-light.png)

> **Read this first.** Unlocking the bootloader and installing the ROM wipe user data and end the device's life as a payment terminal. The whole eMMC is backed up before unlocking, but payment keys, the secure element and server-side registration are not part of that backup. Use it only on a device you own and only after you understand the risks. New to this? Start with the [general guide](docs/general-guides.en.md).

## Features

| Feature | Description |
| --- | --- |
| Installer | A window (PySide6) that runs the seven steps in order. "Next" runs the next step only, the same button becomes "Stop" while it runs, and "Back" returns to the previous step. Shows step status, an overall progress bar, the time left in the running step, what to do on the device, and command output. Korean and English |
| Checkpoints | Saved to `work/run-state.json` after each step and long task. Open the window again and it asks whether to continue |
| Terminal (CLI) | `python -m app.cli`. If the window is open, the CLI attaches to that session to show status and answer questions |
| Stock backup | Reads and verifies the whole eMMC (about 31 GB) and slot A restore files before unlocking, then keeps them as a zip (about 4 GB) in the output folder |
| ROM build | Adds the reader service, SELinux policy, SDK and defaults to the GSI. The ext4 image is edited in pure Python, so it also builds on Windows, and the same inputs give the same image |
| Build options | Google Play services, keyboard languages (any of the 107 languages in HeliBoard 4.2), screen timeout, ADB |
| Safety | Before writing to the device, a warning dialog asks for confirmation (Yes/No, default No). Nothing is written if the serial, backup hashes or bootloader state do not match |
| Kotlin SDK | `npay-hardware-sdk.jar` for LEDs and RF, IC and MSR diagnostics, plus the `npay-hw` shell tool |

## Quick start

You need the terminal, its rated 12 V adapter, a USB-C data cable and about 50 GB of free disk space.

**macOS and Linux**

```sh
curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh | sh
```

**Windows 10/11 x64** (PowerShell)

```powershell
irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 | iex
```

The launcher does the following in order and asks its questions in the terminal:

1. Downloads the code into the program folder (`~/npay-connect` on macOS and Linux, `C:\npay-connect` on Windows, changed with `NPAY_HOME`). Running it again replaces the code and keeps `work/` and `out/`.
2. Downloads a pinned Python 3.12 into `toolchain/` in the temp work folder (`npay-connect/` in the OS temp folder, changed on the start screen or with `NPAY_TEMP`) and checks its SHA-256.
3. Creates `work/mtk-venv` and installs the packages.
4. Opens the installer window without a terminal.

The first time, the start screen asks for the language and the output folder (default `~/Documents/npay-connect`, `NPAY_OUTPUT_DIR`). The stock backup zip goes into its `backups/` and ROM builds into `builds/`. Step 1 in the window checks the remaining tools (JDK 21, Kotlin, adb and fastboot, the Android SDK and, on Windows, the WinUSB drivers) and installs them after asking.

![Start screen](docs/screenshots/start-en-light.png)

When installation is done and you close the window, the program folder and the temp work folder (tools, downloaded GSI and HeliBoard) are deleted. The original pre-unlock backup is inside the program folder, so it is deleted only if the stock backup zip is in the output folder. If you clone the repository and run `./NpayConnect.sh` (Windows: `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`), the folder is never deleted.

## Steps

| Step | What it does | Writes to the device |
| --- | --- | --- |
| 1. Dependencies | Tools, Python environment, OS packages, Android SDK, (Windows) WinUSB drivers | No |
| 2. Host tests | Python, C++ protocol and Kotlin SDK tests | No |
| 3. Pre-unlock backup | Goes from Preloader down to BROM and DA, reads the whole eMMC (about 80 minutes) and records SHA256SUMS | No |
| 4. Bootloader unlock | Writes the unlocked state to seccfg and checks `unlocked=yes` in the bootloader. Skipped if already unlocked | **Yes** |
| 5. Stock backup | Creates the stock slot A restore files, packs the session as `backups/npay-connect-<serial>.zip` and verifies it by reading it back | No |
| 6. ROM build | Choose build options, fetch the base GSI and build `system.img` under `builds/` | No |
| 7. ROM install | Checks backup and image hashes, writes slot A and verifies the boot | **Yes** |

Each step recognizes work that is already done and skips it. You cannot stop while the device is being written. See [How it works](docs/how-it-works.en.md) for the details and for doing everything by hand.

## ROM build options

![Build options](docs/screenshots/options-en-light.png)

| Option | Choices | Default |
| --- | --- | --- |
| LineageOS version | 23.2 (Android 16) / 22.2 (Android 15, previous) | 23.2 |
| Play services | GAPPS (included) / VANILLA (not included) | GAPPS |
| Keyboard languages | Any of the languages HeliBoard 4.2 supports. The first one in the list is active at first | Korean, English (US) |
| Screen timeout | Default (Android default, 1 minute) / 1 minute / 10 minutes / 15 minutes / 30 minutes / 1 hour / 6 hours / Never | Never |
| Allow ADB | First boot after install only / Always / Off | Off |
| System language | Korean / English | Korean |
| First-boot setup | As is / Skip (offline, reporting off) | As is |

> While ADB is on, anyone who plugs a cable into USB-C gets a root shell without authorization. On boots with ADB on, USB-C is switched to PC connection mode so ADB is wired only, and wireless (5555) is not opened. Choosing Always asks again with a warning. With the default, Off, the automatic boot verification after installing is skipped and you are shown how to check by hand.

To build by hand, see `python app/scripts/build_rom.py --help`.

## Using the terminal

You can run the flow from a terminal without the window, or control an open window session from a terminal. This is also the interface for agent automation. Run it in the program folder.

```sh
PY=work/mtk-venv/bin/python        # Windows: work\mtk-venv\Scripts\python.exe
$PY -m app.cli status              # step status and remaining time
$PY -m app.cli attach              # follow the open window's log and answer its questions
$PY -m app.cli from build          # start from a step (setup test dump unlock backup build install)
$PY -m app.cli --lang ko status    # in Korean
$PY -m app.cli install_rom probe --serial "$SERIAL"   # run a script in app/scripts directly
```

When the window is open, flow commands go to that session and the terminal never starts a second flow. When you run a script directly to write to the device, pass the confirmation value yourself, for example `--confirm "RESTORE-A:$SERIAL"`.

## Status

| Item | Status |
| --- | --- |
| Device | On 2026-12-09 one unit was unlocked and the 22.2 Google services build was installed on slot A and booted (`verify-boot` passed: Android 15, enforcing, reader service running, three Google packages). On 2026-12-14~15 the 23.2 Google services build was installed and boot, USB ADB and the boot scripts were checked. The bootloader shows the Orange State warning |
| Card reader | `npay-hw identity` returns `NC1-KIS 0010`, and `NC1-KIC 0012` on the KICC unit. After `rf`, `ic` and `msr` without a card it returned to normal mode every time. **Reading real cards has not been tested yet** |
| LEDs | MSR blue and IC green were confirmed |
| macOS (arm64) | Launcher, installer window, CLI session, 148 host tests and a comparison build with the real GSI were verified. The device steps (unlock, install) have not been rerun on hardware with the new launcher |
| Windows | Code only; **it has not been run on real Windows** (launcher, WinUSB drivers, Preloader USB path) |
| Linux | Not tested |

Still to do: tests with real cards (RF tag, IC card, magnetic stripe), Windows and Linux on real machines, and moving to a base with a newer security patch. The history of attempts and decisions is in the [trial-and-error log](docs/trial-and-error.en.md).

## Kotlin SDK

```sh
python app/scripts/build_sdk.py     # out/sdk/npay-hardware-sdk-<version>.jar, -sources.jar
```

Put the jar in your app's `libs/` and add `implementation(files("libs/npay-hardware-sdk-2.0.0.jar"))`. Any app on the device can open the reader socket (SDK sandboxes and isolated processes excepted). Replies are only summaries such as type and length, never card data, but another app can change the LEDs or hold the reader (`BUSY`) and get in the way of a payment app. From SDK 2.0.0 the identity reply carries the model, so an app with the 1.0.0 jar misreads the identity on a new ROM. From the device shell, the built-in `npay-hw` calls the same SDK.

```kotlin
import kr.npay.connect.LedZone
import kr.npay.connect.NpayHardware

// Call from your app's IO worker
val hw = NpayHardware()
val module = hw.verifyModule()       // e.g. "NC1-KIS 0010", "NC1-KIC 0012"
hw.setLed(LedZone.IC, red = 0, green = 255, blue = 0, brightness = 128)
val type = hw.detectRfType()         // hold a tag over the RF area
val length = hw.readAtrLength()      // insert a test IC card
val tracks = hw.readTrackLengths()   // swipe a test magnetic card within 5 seconds
hw.setLed(LedZone.IC, 0, 0, 0)
```

Calls are synchronous and throw `IOException` on communication or diagnostic failures. `ReaderException.reason` tells identity mismatch, frame errors, timeouts, recovery failures and busy apart.

```sh
adb -s "$SERIAL" shell npay-hw led MSR 255 0 0 128
adb -s "$SERIAL" shell npay-hw rf      # ic, msr, recover, identity
```

## Recovery

If a write fails during installation, check which mode the device is in first. From fastbootd, `fastboot -s "$SERIAL" reboot bootloader` brings it back. The command below restores the stock system and vbmeta on slot A. In the window, `restore` in step 7 does the same.

```sh
$PY -m app.cli install_rom restore --serial "$SERIAL" --backups <session folder> --confirm "RESTORE-A:$SERIAL"
```

See [Troubleshooting](docs/troubleshooting.en.md) for symptoms and fixes.

## Documentation

| Document | Contents |
| --- | --- |
| [General guide](docs/general-guides.en.md) | Concepts, what you need and a walkthrough for first-time users |
| [How it works](docs/how-it-works.en.md) | How each step works and how to do it by hand |
| [Troubleshooting](docs/troubleshooting.en.md) | Symptom → cause → fix |
| [Trial-and-error log](docs/trial-and-error.en.md) | Design and verification notes, failed attempts, open questions |
| [AGENTS.md](AGENTS.md) | Source and documentation layout, rules for contributors and agents (Korean) |

## Development

```sh
QT_QPA_PLATFORM=offscreen work/mtk-venv/bin/python -m unittest discover -s tests
```

Tool versions are pinned in `app/toolchain.lock` (URL and SHA-256) and Python packages in `requirements.txt`. UI strings live in `app/locales/<language>/<screen>.json` with keys of the form `<screen>.<phrase>[.<context>]`. Task guides for coding agents are in `.agents/skills/` (`.claude/skills` points there).

## Third-party software and licenses

Copyright (C) 2026 nabi-chan. The code and documentation in this repository are released under the [GNU GPL version 3 or later](LICENSE) (GPL-3.0-or-later). If you modify and redistribute it, you must publish the source under the same license. The third-party software below is under its own licenses.

- [mtkclient](https://github.com/bkerler/mtkclient) (GPL-3.0): BROM and DA access, pinned by commit in `requirements.txt`.
- [LineageOS GSI](https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/Android%2016/) (MisterZtr): the base image. The default is 23.2 (Android 16); 22.2 (Android 15) can also be picked. Downloaded at build time and not stored in this repository.
- [HeliBoard 4.2](https://github.com/Helium314/HeliBoard) (GPL-3.0): the keyboard, including Korean. The APK is downloaded at build time.
- Windows WinUSB helper `wdi-simple.exe`: a [libwdi](https://github.com/pbatard/libwdi) 1.5.1 (LGPL-3.0) build from [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool), downloaded by pinned commit and SHA-256. It has no Authenticode signature.
- Windows support follows the USB modes and Preloader handling of [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool).
