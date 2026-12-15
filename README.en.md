[한국어](README.md) · English

# LineageOS 23.2 and a Kotlin SDK for Npay Connect

## Disclaimer

- **This is not an official tool.** It is an unofficial personal project. It is not made or endorsed by Naver Pay (Naver Financial) or the device manufacturer, and you cannot get support from them. Trademarks are used only to identify the device.
- **Use it only on devices you are authorized to modify.** Use it only on a device you own or have the owner's permission to modify. Terminals that are rented or provided under a contract may forbid modification.
- **You are solely responsible for any consequences.** This tool comes with no warranty ([GPL-3.0](LICENSE) sections 15 and 16). You are responsible for everything that results from using it, including a broken device, lost data, a terminal that can no longer take payments, and contractual or legal problems.

## About

A tool for repurposing the Naver Pay payment terminal **Npay Connect** (`s1551_public_combo`, MediaTek MT6768/MT6769) as a regular Android device. It keeps the stock kernel and vendor HAL, puts a LineageOS GSI on slot A, and adds a hardware service and Kotlin SDK for the card reader and LEDs. The default version is LineageOS 23.2 (Android 16); the previous version, 22.2 (Android 15), can also be picked.

The installer window guides you step by step through the stock backup, bootloader unlock and ROM installation, and you can resume where you stopped. The ROM build is separate from the install steps and can be done at any time. It starts with one command and needs nothing else installed.

![Installer](docs/screenshots/main-en-light.png)

> **Read this first.** Unlocking the bootloader and installing the ROM wipe the device's user data and end its use as a payment terminal. The eMMC is backed up before unlocking, but payment keys, the secure element and server-side registration are not backed up. Use it only on a device you own and only after you understand the risks. New to this? Start with the [general guide](docs/general-guides.en.md).

## Quick start

You need the target terminal, its rated 12 V adapter, a USB-C data cable and about 50 GB of free disk space.

**macOS and Linux**

```sh
curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh | sh
```

**Windows 10/11 x64** (PowerShell)

```powershell
irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 | iex
```

The launcher downloads the code into the program folder (`~/npay-connect` on macOS and Linux, `C:\npay-connect` on Windows, changed with `NPAY_HOME`), sets up a pinned Python 3.12 and `work/mtk-venv`, then opens the installer window. Running it again replaces only the code and keeps `work/`.

The first time, the start screen asks for the language and the output folder (default `~/Documents/npay-connect`, `NPAY_OUTPUT_DIR`). The stock backup zip goes into its `backups/` and ROM builds into `builds/`. Tools and large downloads (GSI, HeliBoard) are kept in `npay-connect/` in the OS temp folder (`NPAY_TEMP`).

![Start screen](docs/screenshots/start-en-light.png)

If you installed with the one-line command, closing the window after installation deletes the program folder and the temp work folder. They are deleted only if the stock backup zip is in the output folder. If you clone the repository and run `./NpayConnect.sh` (Windows: `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`), nothing is deleted.

The launcher's steps and how to use the window are described in the [general guide](docs/general-guides.en.md).

## Steps

Each press of "Next" runs one step, and a checkpoint is saved to `work/run-state.json` after every step.

| Step | What it does | Writes to the device |
| --- | --- | --- |
| 1. Dependencies | Checks JDK 21, Kotlin, adb and fastboot, the Android SDK, (Windows) the WinUSB drivers and more, and installs them after asking | No |
| 2. Host tests | Python, C++ protocol and Kotlin SDK tests | No |
| 3. Pre-unlock backup | Goes from Preloader down to BROM and DA, reads the eMMC and records SHA256SUMS. You choose the whole device (USER 31 GB, about 80 minutes) or a range without userdata | No |
| 4. Bootloader unlock | Writes the unlocked state to seccfg and checks `unlocked=yes` in the bootloader. Skipped if the device is already unlocked | **Yes** |
| 5. Stock backup | Creates the slot A restore files, packs the session as `backups/npay-connect-<serial>.zip` and verifies it by reading it back | No |
| 6. Install ROM | Picks the build to install (builds one on the spot if there is none), checks backup and image hashes, writes slot A and reboots | **Yes** |

The ROM build is not an install step. Make builds at any time without the device from the 'ROM builds' menu at the bottom of the window's left rail or with `app.cli build` in a terminal (choose build options, fetch the base GSI and build `system.img` under `builds/`), and step 6 picks one of them. You can also choose 'Build the ROM only' on the start screen.

![ROM builds menu](docs/screenshots/builds-en-light.png)

Before writing to the device, a warning dialog (default "No") asks for confirmation, and nothing is written if the serial, backup hashes or bootloader state do not match. You cannot stop while the device is being written. The installer goes only as far as the reboot; installation is done when the first-boot setup or the home screen appears on the device. See [How it works](docs/how-it-works.en.md) for how each step works and how to do it by hand.

## Features

| Feature | Description |
| --- | --- |
| Installer | A PySide6 window. Shows step status, an overall progress bar, the time left in the current step, what to do on the device, and command output. Korean and English |
| Resume | Open the window again and it asks whether to continue from the checkpoint. Each step recognizes work that is already done and skips it |
| Terminal (CLI) | `python -m app.cli`. If the window is open, the CLI attaches to that session to show status and answer questions |
| ROM build | Adds the reader service, SELinux policy, SDK, post-boot defaults and the keyboard to the GSI. The ext4 image is edited in pure Python, so it also builds on Windows, and the same inputs give the same image |
| Kotlin SDK | `npay-hardware-sdk.jar` for LEDs and RF, IC and MSR diagnostics, plus the `npay-hw` shell tool |

## ROM build options

![Build options](docs/screenshots/options-en-light.png)

| Option | Choices | Default |
| --- | --- | --- |
| LineageOS version | 23.2 (Android 16) / 22.2 (Android 15, previous) | 23.2 |
| Play services | GAPPS (included) / VANILLA (not included) | GAPPS |
| Keyboard languages | Any number of the languages HeliBoard 4.2 supports. The first one is active at first | Korean, English (US) |
| Screen timeout | Default (Android default, 1 minute) / 1 minute / 10 minutes / 15 minutes / 30 minutes / 1 hour / 6 hours / Never | Never |
| Allow ADB | First boot after install only / Always / Off | Off |
| Hardware test app | Exclude / Include | Exclude |
| System language | Korean / English | Korean |
| First-boot setup | As is / Skip (offline, reporting off) | As is |

The default build names are `npay-gapps` and `npay-vanilla` for 23.2, with `-22.2` appended for 22.2. 22.2 and 23.2 use different signing keys, so switching versions requires a fresh install that wipes user data.

> While ADB is on, anyone who plugs a cable into USB-C can get a shell on the device. On 22.2 that is a root shell without authorization; on 23.2 the first connection must be approved on the terminal, and `adb root` does not work. Wireless ADB (5555) is not opened. While USB debugging is on, USB-C is in PC connection mode and USB-C peripherals cannot be used. Choosing "Always" asks again with a warning.

For how to choose options, see the [general guide](docs/general-guides.en.md); to build by hand, see `python app/scripts/build_rom.py --help`.

## Using the terminal

You can run the flow without the window, or control an open window session from a terminal. Run it in the program folder.

```sh
PY=work/mtk-venv/bin/python        # Windows: work\mtk-venv\Scripts\python.exe
$PY -m app.cli status              # step status and estimated time left
$PY -m app.cli attach              # follow the open window's log and answer its questions
$PY -m app.cli from install        # start from a step (setup test dump unlock backup install)
$PY -m app.cli build              # build a ROM separately from the install steps
$PY -m app.cli --lang en status    # in English
$PY -m app.cli install_rom probe --serial "$SERIAL"   # run a script in app/scripts directly
```

When the window is open, flow commands go to that session. When you run a script directly to write to the device, pass the confirmation value yourself, for example `--confirm "RESTORE-A:$SERIAL"`.

## Status

| Item | Status |
| --- | --- |
| Device install | The 22.2 Google services build was installed and boot was confirmed (2026-12-09). The 23.2 Google services build was put on with `install` and `update`, and boot, USB ADB and the boot scripts were confirmed (2026-12-14~15). Because the device is unlocked, the Orange State warning appears at boot |
| Not done yet | The current launcher and installer have not been run from unlock to install on a real device from the start. Stock restore (`restore`) has not been run on a real device either |
| Card reader | On the KIS unit, `npay-hw identity` returns `NC1-KIS 0010`. It was fixed to also accept the KICC unit's reply (`NC1-KIC 0012`). After `rf`, `ic` and `msr` without a card it returned to normal mode every time. **Reading real cards has not been tested yet** |
| LEDs | MSR blue and IC green were confirmed |
| macOS (arm64) | Launcher, installer, CLI session, host tests and ROM build were confirmed |
| Windows | Step 1 (tools, Android SDK, WinUSB drivers), host tests, the step 3 probe and a 23.2 build were confirmed on real Windows (2026-12-14). There is no record of continuing through unlock and install |
| Linux | Not tested |

Still to do: tests with real cards (RF tag, IC card, magnetic stripe), running end to end on Windows and Linux, and moving to a base with a newer security patch. The evidence and decisions are in the [trial-and-error log](docs/trial-and-error.en.md).

## Kotlin SDK

```sh
python app/scripts/build_sdk.py     # out/sdk/npay-hardware-sdk-<version>.jar, -sources.jar
```

Put the jar in your app's `libs/` and add `implementation(files("libs/npay-hardware-sdk-1.0.0.jar"))`. Any app on the device can open the reader socket (SDK sandboxes and isolated processes excepted). Replies are only summaries such as type and length, never card data, but another app can change the LEDs or hold the reader (`BUSY`) and get in the way of a payment app. From SDK 2.0.0 the identity reply carries the model, so an app with the 1.0.0 jar misreads the identity on a new ROM.

```kotlin
import kr.npay.connect.LedZone
import kr.npay.connect.NpayHardware

// Call from your app's IO worker
val hw = NpayHardware()
val module = hw.verifyModule()       // e.g. "NC1-KIS 0010", "NC1-KIC 0012"
hw.setLed(LedZone.IC, red = 0, green = 255, blue = 0, brightness = 128)
val type = hw.detectRfType()         // hold a tag over the RF area
val length = hw.readAtrLength()      // insert a test IC card
val tracks = hw.readTrackLengths()   // swipe a test magnetic card within 5 seconds of the call
hw.setLed(LedZone.IC, 0, 0, 0)
```

The SDK is synchronous and throws `IOException` on communication or diagnostic failures. `ReaderException.reason` tells identity mismatch, frame errors, timeouts, recovery failures and busy apart. From the device shell, the built-in `npay-hw` calls the same SDK.

```sh
adb -s "$SERIAL" shell npay-hw led MSR 255 0 0 128
adb -s "$SERIAL" shell npay-hw rf      # ic, msr, recover, identity
```

## Recovery

If a write fails during installation, check which mode the device is in first. From fastbootd, `fastboot -s "$SERIAL" reboot bootloader` brings it back. The command below restores the stock system and vbmeta on slot A. In the window, choosing `restore` in step 6 does the same.

```sh
$PY -m app.cli install_rom restore --serial "$SERIAL" --backups <session folder> --confirm "RESTORE-A:$SERIAL"
```

User data does not come back. See [Troubleshooting](docs/troubleshooting.en.md) for fixes by symptom.

## Documentation

| Document | Contents |
| --- | --- |
| [General guide](docs/general-guides.en.md) | What it changes, risks, concepts, what you need, and the installer from start to finish |
| [How it works](docs/how-it-works.en.md) | How each step works and how to do it by hand without the launcher |
| [Troubleshooting](docs/troubleshooting.en.md) | Symptom → cause → fix |
| [Trial-and-error log](docs/trial-and-error.en.md) | Design and verification evidence, failed attempts, decision records |
| [AGENTS.md](AGENTS.md) | Source and documentation layout, rules for contributors and agents |

## Development

```sh
QT_QPA_PLATFORM=offscreen work/mtk-venv/bin/python -m unittest discover -s tests
```

Tool versions are pinned exactly in `app/toolchain.lock` (URL and SHA-256) and Python packages in `requirements.txt`. UI strings live in `app/locales/<language>/<screen>.json` with keys of the form `<screen>.<phrase>[.<context>]`. Code layout and working rules are in [AGENTS.md](AGENTS.md), and task guides for agents are in `.agents/skills/` (`.claude/skills` points to this folder).

## Third-party software and licenses

Copyright (C) 2026 nabi-chan. The code and documentation in this repository are released under the [GNU GPL version 3 or later](LICENSE) (GPL-3.0-or-later). If you modify and redistribute it, you must publish the source under the same license. The third-party software below is under its own licenses.

- [mtkclient](https://github.com/bkerler/mtkclient) (GPL-3.0): BROM and DA access, pinned by commit in `requirements.txt`.
- [LineageOS GSI](https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/) (MisterZtr): the base image. 23.2 (Android 16, 20260524 build) and 22.2 (Android 15, 20260105 build) are used. Downloaded at build time and not stored in this repository.
- [HeliBoard 4.2](https://github.com/Helium314/HeliBoard) (GPL-3.0): the keyboard, including Korean. The APK is downloaded at build time.
- Windows WinUSB helper `wdi-simple.exe`: a [libwdi](https://github.com/pbatard/libwdi) 1.5.1 (LGPL-3.0) build from [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool), downloaded by pinned commit and SHA-256. It has no Authenticode signature.
- Windows support follows the USB modes and Preloader handling of [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool).
