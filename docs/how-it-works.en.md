[한국어](how-it-works.md) · English

# Putting LineageOS 23.2 on the Npay Connect: how it works and how to do it by hand

How the installer's seven steps work (dependencies → host tests → pre-unlock backup → bootloader unlock → stock backup → ROM build → ROM install), and how to do them by hand without the launcher. If you use the installer, the quick start in the [README](../README.en.md) is all you need.

Each step has the **principle**, the **core code** from the scripts, the **commands** to run, and a **must check** list for checks that are not in the code. The code blocks are trimmed excerpts of the scripts in `app/scripts/` for reading; run the scripts themselves (`python app/scripts/<name>.py`). **Pass every item in a step's "must check" list before moving on.** The reasoning behind decisions and the failed attempts are in the [trial-and-error log](trial-and-error.en.md).

The build inputs are `templates/` (card reader service C++ sources, SELinux policy, init configuration, post-boot default scripts; some of them Jinja templates) and `sdk/` (Kotlin SDK and diagnostics CLI). Run every command from the program folder (`~/npay-connect` for the one-line install, or your clone of the repository).

## Read first

### Target device

This process was made for **one board**. Using it on another device can leave it unable to boot.

| Item | Value |
| --- | --- |
| Model | Npay connect 1 (label certification number `R-R-Npay-NPC0108`, made by Hanasys) |
| SoC | MediaTek MT6768/MT6769 |
| fastboot product | bootloader `s1551_public_combo`, fastbootd `Npay_connect` |
| Storage | 32 GB eMMC (USER 31,272,730,624 bytes, boot1 and boot2 4,194,304 bytes each) |
| Power | No internal battery. Runs only on a rated 12 V adapter. No volume buttons |

Check the model on the label before you start. Later steps also stop if `fastboot getvar product` is not `s1551_public_combo`.

### Risks and responsibility

- This is a payment terminal. Do not do this to a terminal you do not own (rented, leased, or tied to a merchant contract). Afterwards the stock payment apps and services no longer work.
- Unlocking changes the device's security configuration (seccfg). The stock user data may be unreadable after unlocking.
- **Do not relock after installing.** The system is unsigned and boot verification is off, so relocking will very likely leave the device unable to boot.
- While unlocked, an Orange State warning appears briefly on every boot. That is normal.
- The backup made in this process is the only copy that can take you back to stock. If you lose it, there is no way back.

### Useful concepts

| Concept | Meaning here |
| --- | --- |
| **BROM** | Read-only boot code inside the SoC. It runs first at power-on and shows up on USB as `0E8D:0003`. It is where direct read/write access to storage opens up. |
| **Preloader** | The first bootloader, stored on the eMMC. It initializes DRAM and starts the next stage. At power-on it briefly appears on USB as a `0E8D:2000` serial port. |
| **DA (Download Agent)** | A small program loaded through BROM or the Preloader that reads and writes the eMMC. We use `MTK_DA_V5.bin` from [mtkclient](https://github.com/bkerler/mtkclient). |
| **kamakiri** | A public technique that bypasses BROM's security checks. mtkclient implements it. |
| **seccfg** | A small partition that holds the bootloader lock state. Lock state 1 is locked and 3 is unlocked. It is the only thing written to the device in the unlock step. |
| **GPT** | The partition table of the eMMC USER area. There is one copy at the front (LBA 1) and one at the end, each protected by CRCs. |
| **LK, bootloader fastboot** | The bootloader after the Preloader. It answers `fastboot` commands and reports its state through `getvar unlocked` and friends (`is-userspace=no`). |
| **fastbootd** | fastboot running on the Android side (`is-userspace=yes`). Dynamic partitions (`system_a` and so on) can only be resized and written here. |
| **A/B slots** | Partitions come in `_a` and `_b` pairs. This device boots slot A and slot B is empty. This process only changes slot A. |
| **super, LP metadata** | Partitions such as `system_a` and `vendor_a` are not real partitions but logical partitions defined by LP metadata inside `super`. The metadata lists each partition as extents inside super, and this device groups the slot A partitions in the `main_a` group. |
| **GSI** | A generic system image built to boot on many devices. The kernel and vendor (hardware drivers) stay stock and only `system_a` changes. |
| **AVB, vbmeta** | The mechanism that checks at boot that each partition is exactly as signed. Booting a modified system needs the verification-disable flags in vbmeta. |
| **SELinux policy** | Android's mandatory access control. Rules (CIL) are appended to the system policy so the card reader service can reach the UART and LEDs. |
| **ext4** | The format of the GSI system image. Each block group has block and inode bitmaps and an inode table; file contents are recorded as extents, names as directory entries, and SELinux labels as extended attributes (xattrs). Step 6 edits this structure directly. |

### Overall flow

```mermaid
flowchart TD
    S1[1. Dependencies<br>host only] --> S2[2. Host tests<br>host only]
    S2 --> S3[3. Pre-unlock backup<br>read only, about 80 min]
    S3 --> S4[4. Bootloader unlock<br>writes seccfg]
    S4 --> S5[5. Stock backup<br>recovery files and zip]
    S5 --> S6[6. ROM build<br>host only]
    S6 --> S7[7. ROM install<br>system_a, vbmeta_a, userdata<br>reboot]
```

| Step | Device state | Written to the device | Time |
| --- | --- | --- | --- |
| 1. Dependencies | Not needed | Nothing | 30 min to 1 h (about 5 GB of downloads) |
| 2. Host tests | Not needed | Nothing | A few minutes |
| 3. Pre-unlock backup | Preloader → BROM | Nothing | About 80 min |
| 4. Bootloader unlock | Preloader → BROM, checked in the bootloader | seccfg | 1 min + checks |
| 5. Stock backup | Bootloader only if the serial is unknown | Nothing | 10 to 20 min |
| 6. ROM build | Not needed | Nothing | About 5 min |
| 7. ROM install | bootloader ↔ fastbootd | system_a, vbmeta_a, userdata (first install) | About 10 min + initial setup |

The installer runs the same order and leaves a checkpoint in `work/run-state.json` whenever a step or a long task finishes. The window's "Next" runs only the next step in the checkpoint. By hand, keep your own notes on how far you got.

The first time the installer opens, its start screen asks for the language and the output folder (default `~/Documents/npay-connect`, environment variable `NPAY_OUTPUT_DIR`). Without the start screen (for example from the CLI), the flow asks once for the output folder when it starts. The stock backup zip goes into its `backups/` and ROM builds into `builds/`. A folder inside the program folder is refused. For a one-line install (a folder with `.npay-installed` and no `.git`), the program folder and the temp work folder are deleted after the flow finishes, when the window closes (for the CLI, when the process exits). The temp work folder is deleted only if it is named `npay-connect`. Session folders (the original pre-unlock backup) default to `sessions/` in the output folder but can be placed inside the program folder, so the folder is deleted only if the stock backup zip is in the output folder; otherwise it is kept and you are told.

## What you need

### Hardware

- The target terminal and its rated 12 V adapter. You will unplug and replug the adapter several times.
- A USB-C cable that carries data. Keep the terminal connected to the host throughout.
- A host computer. Verified on macOS arm64; Windows 10/11 x64 (native, no WSL) and Linux are not verified ([verified scope](#verified-scope-2026-12-13)).
- Wi-Fi that both the terminal and the host can join after the first boot.

### Disk space

| Use | Size |
| --- | --- |
| Pre-unlock eMMC backup (session folder, `sessions/` in the output folder) | About 33 GB |
| Backup zip (output folder `backups/`) | About 4 GB (most of the eMMC is zeros, so it compresses well) |
| GSI archive and extracted image (`npay-connect/downloads/gsi/` in the OS temp folder) | 1 GB + 3.3 GB |
| Image workspace and result (output folder `builds/`) | About 7 GB |
| Python environment (`work/mtk-venv`) | About 1.3 GB |
| Tools and Android SDK/NDK (`npay-connect/toolchain` in the OS temp folder) | About 3 GB |

Leave **50 GB** free to be safe.

### Software versions

Tool download URLs and SHA-256 values are pinned in [`app/toolchain.lock`](../app/toolchain.lock), and Python packages in [`requirements.txt`](../requirements.txt).

| Tool | Version | Used for |
| --- | --- | --- |
| Python | 3.12.16 ([python-build-standalone](https://github.com/astral-sh/python-build-standalone) 20261211) | Launcher, all scripts |
| mtkclient | commit `f591dcffa90684ea6e6973c373dd06a8a0a5c640` (2.1.4) | Pre-unlock backup and unlock |
| pyusb | 1.3.1 | mtkclient, the Preloader USB path on Windows |
| pyserial | 3.5 | The Preloader serial port on macOS and Linux |
| py7zr | 1.1.4 | Extracting the GSI archive (.7z) |
| Jinja2 | 3.1.6 (MarkupSafe 3.0.4) | Rendering the image files in `templates/` with the build options |
| PySide6 | 6.12.1 | Installer window |
| libusb | 1.0 | mtkclient's USB access (on Windows, the DLL shipped with mtkclient) |
| Android platform-tools | 37.0.3 | `adb`, `fastboot` |
| Eclipse Temurin JDK | 21.0.13.1+2 | kotlinc, d8, sdkmanager |
| Kotlin compiler | 2.1.21 | SDK and diagnostics CLI |
| Android cmdline-tools | 13114758 | `sdkmanager` |
| Android SDK Platform | 35 (`android.jar`) | Target API |
| Android Build Tools | 36.1.0 (`d8`, `aapt2`) | DEX conversion, Google APK checks |
| Android NDK | r27c (27.2.12479018) | Card reader service (arm64) |
| e2fsprogs | `e2fsck` | Checking the build result (macOS, Linux) |
| C++ compiler | `c++` (llvm-mingw 20261202 on Windows) | Card codec tests |
| wdi-simple | libwdi 1.5.1 | Installing WinUSB drivers on Windows |

`app/scripts/ext4img.py` handles ext4 and py7zr handles .7z, so `debugfs` and 7-Zip are not needed.

## 1. Dependencies

### Principle

Tools do not come from the OS package manager. They are downloaded from pinned URLs, checked against their SHA-256, and unpacked in `npay-connect/toolchain/<name>/<version>/` inside the OS temp folder (`$TMPDIR` or `/tmp` on macOS and Linux, `%TEMP%` on Windows). Every computer gets the same versions, and if the OS clears the temp folder they are downloaded again. git ignores `work/`.

This `npay-connect/` is called the temp work folder. Tools go in `toolchain/` and large downloads in `downloads/` (the GSI `.7z` and extracted image in `gsi/`, the HeliBoard APK in `ime/`, downloaded archives in `toolchain/`). The location is chosen in this order: the `NPAY_TEMP` environment variable, the folder picked on the start screen (`work/temp-root` with `chosen` on line 2, used even if empty), the remembered location (`work/temp-root`, if that folder still has files), then the OS temp folder. The launchers (`NpayConnect.sh`, `NpayConnect.ps1`) and `app/toolchain.py` follow the same rule and keep the `chosen` mark when they rewrite the file. A picked folder is left out of the one-line install's automatic deletion. Because the first location is remembered, downloaded files keep being used even if the OS temp folder moves.

`app/toolchain.lock` has one `name version platform URL SHA256` line per artifact. The platforms are `macos-arm64`, `macos-x64`, `linux-x64` and `windows-x64`, and the launchers and `app/toolchain.py` read the same file. Each archive is unpacked into a temporary folder, a single top-level folder is stripped, the result is renamed into place, and the download's SHA-256 is left in `.sha256`. A tool counts as installed only with that marker.

Only things that attach to the operating system are installed separately: libusb, e2fsprogs and a C++ compiler on macOS and Linux, and the WinUSB drivers on Windows. The C++ compiler on Windows is llvm-mingw, which does not attach to the OS, so it is downloaded as a pinned file like the other tools.

### Preparing with the launcher

The easiest way is to run the launcher once. When it is done the installer window opens; you can close it and follow this document instead.

```sh
curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh | sh       # macOS, Linux
```

```powershell
irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 | iex           # Windows
```

This is all the launcher does:

0. Run as a one-liner, it downloads the main branch archive, unpacks it into `~/npay-connect` (`C:\npay-connect` on Windows; change it with the environment variable `NPAY_HOME`), leaves the marker file `.npay-installed`, and continues with the launcher there. Running it again keeps `work/` and `out/` and replaces only the code. It stops if that folder has `.git` or unrelated files.
1. Reads the `python` line for this platform from `app/toolchain.lock`, downloads Python 3.12.16, checks its SHA-256, and unpacks it into `npay-connect/toolchain/python/3.12.16/` in the OS temp folder (it asks first whether to install it in the temp folder).
2. Uses that Python to create `work/mtk-venv` and install `requirements.txt` (about 1.3 GB; it asks first).
3. Starts the window (GUI) in the background without a terminal. The log goes to `work/gui.log` (plus `work\gui.err.log` on Windows). If the window is already running, it does not start another.

Questions are read from the terminal (`/dev/tty`). `NPAY_YES=1` answers yes to every question, `NPAY_NO_GUI=1` stops after the Python environment, and `NPAY_LANG=ko|en` picks the language. If you cloned the repository, run `./NpayConnect.sh` (on Windows, `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`) in it. That skips item 0, and the folder is not deleted after installing.

Step 1 (dependencies) downloads the remaining tools. You can also run it from a terminal without the window:

```sh
work/mtk-venv/bin/python -m app.cli setup     # Windows: work\mtk-venv\Scripts\python.exe -m app.cli setup
```

`setup` shows what is missing, asks about each item, and installs it, in this order: tools (JDK, Kotlin, platform-tools) → Python environment → libusb → e2fsprogs → C++ compiler → Android SDK → (Windows) WinUSB drivers.

### Downloading by hand

Without the launcher, download with the values in `app/toolchain.lock`. The commands below are for a macOS or Linux shell. If you leave the `.sha256` marker, the installer also recognizes the tools as installed.

```sh
PLATFORM=macos-arm64          # macos-x64, linux-x64
TC="${TMPDIR:-/tmp}/npay-connect/toolchain"
mkdir -p "$TC/.downloads"
for name in python java kotlin platform-tools; do
  set -- $(awk -v n="$name" -v p="$PLATFORM" '$1 == n && $3 == p { print $2, $4, $5 }' app/toolchain.lock)
  version=$1 url=$2 sha=$3
  file="$TC/.downloads/$(basename "$url")"
  curl -fL -o "$file" "$url"
  [ "$(shasum -a 256 "$file" | cut -d' ' -f1)" = "$sha" ] || { echo "SHA-256 mismatch: $name"; break; }  # Linux: sha256sum
  tmp="$TC/$name/.tmp" && rm -rf "$tmp" && mkdir -p "$tmp"
  case $url in *.zip) unzip -q "$file" -d "$tmp" ;; *) tar -xzf "$file" -C "$tmp" ;; esac
  rm -rf "$TC/$name/$version" && mv "$tmp"/* "$TC/$name/$version" && rmdir "$tmp"   # strips the single top-level folder
  echo "$sha" > "$TC/$name/$version/.sha256" && rm "$file"
done
```

These are the files for macOS arm64. For other platforms, use the line with the same name in `app/toolchain.lock`.

| Name | Version | URL (macOS arm64) | SHA-256 |
| --- | --- | --- | --- |
| python | 3.12.16 | `https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.12.16%2B20261211-aarch64-apple-darwin-install_only.tar.gz` | `d23c2f686408b109ed02e3ad3aa23cbd7dcc2da2cc98b52a7992f1b368a74d97` |
| java | 21.0.13.1+2 | `https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_aarch64_mac_hotspot_21.0.13.1_2.tar.gz` | `48067f2b7c958ed104a9d8a5749be7d25220b0a356b4d2d1bcfaab3e16ad0b14` |
| kotlin | 2.1.21 | `https://github.com/JetBrains/kotlin/releases/download/v2.1.21/kotlin-compiler-2.1.21.zip` | `1ba08a8b45da99339a0601134cc037b54cf85e9bc0edbe76dcbd27c2d684a977` |
| platform-tools | 37.0.3 | `https://dl.google.com/android/repository/platform-tools_r37.0.3-darwin.zip` | `df21339b9371fef9b19264404338dc686f59a88a1dce634b963da344909001d6` |
| cmdline-tools | 13114758 | `https://dl.google.com/android/repository/commandlinetools-mac-13114758_latest.zip` | `5673201e6f3869f418eeed3b5cb6c4be7401502bd0aae1b12a29d164d647a54e` |

Build the Python environment and the Android SDK with the downloaded tools. `sdkmanager` downloads the SDK components and asks you to accept the licenses.

```sh
"$TC/python/3.12.16/bin/python3" -m venv work/mtk-venv
work/mtk-venv/bin/python -m pip install -r requirements.txt
work/mtk-venv/bin/python -c "import mtkclient, serial, py7zr, jinja2, usb.backend.libusb1 as b; assert b.get_backend(); print('ok')"

set -- $(awk -v p="$PLATFORM" '$1 == "cmdline-tools" && $3 == p { print $4, $5 }' app/toolchain.lock)
curl -fL -o "$TC/.downloads/cmdline-tools.zip" "$1"
[ "$(shasum -a 256 "$TC/.downloads/cmdline-tools.zip" | cut -d' ' -f1)" = "$2" ] && echo "SHA-256 ok"
unzip -q "$TC/.downloads/cmdline-tools.zip" -d "$TC/.cmdline-tools"
mkdir -p "$TC/android-sdk/cmdline-tools" && mv "$TC/.cmdline-tools/cmdline-tools" "$TC/android-sdk/cmdline-tools/latest"
rm -r "$TC/.cmdline-tools" "$TC/.downloads/cmdline-tools.zip"
JAVA_HOME="$TC/java/21.0.13.1+2/Contents/Home" \
  "$TC/android-sdk/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$TC/android-sdk" \
  --install "platforms;android-35" "build-tools;36.1.0" "ndk;27.2.12479018"     # on Linux JAVA_HOME is .../21.0.13.1+2
```

If the third line does not print `ok`, libusb was not found.

### OS components (macOS, Linux)

| Component | macOS | Linux (apt) | Used for |
| --- | --- | --- | --- |
| libusb | `brew install libusb` | `apt-get install libusb-1.0-0` | USB access in steps 3 and 4 |
| e2fsprogs | `brew install e2fsprogs` | `apt-get install e2fsprogs` | The `e2fsck -fn` check in step 6 |
| C++ compiler | `xcode-select --install` | `apt-get install g++` | Card codec tests in step 2 |

Homebrew keeps `e2fsck` outside PATH (`$(brew --prefix e2fsprogs)/sbin`). The installer and `python -m app.cli` find that folder on their own; by hand, add it to PATH with the shell variables below.

### Windows preparation

Windows is meant to run natively, without WSL. Everything below **exists only as code and has not been run on real Windows.**

- **Launcher**: the one-line `irm … | iex`, or inside the repository `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1` (or "Run with PowerShell" in File Explorer). It does the same as on macOS and starts the window with `pythonw.exe`, without a console window. `NpayConnect.ps1` is ASCII only (Korean messages are base64), so it runs without a BOM. The Python environment is `work\mtk-venv\Scripts\python.exe`.
- **libusb**: nothing to install. It uses the `libusb-1.0.dll` inside the mtkclient package.
- **C++ compiler**: if there is no `c++`, step 1 downloads `llvm-mingw` from `app/toolchain.lock` ([mstorsjo/llvm-mingw](https://github.com/mstorsjo/llvm-mingw) 20261202, UCRT, x86_64, SHA-256 `89853ceeae5863c9e69b13576d0da910b586aff5b250a3a4c2951cd71b497158`, about 190 MB to download and 750 MB unpacked) into `toolchain/llvm-mingw/20261202/` in the temp work folder. No administrator rights are needed. With its `bin\` at the front of PATH, `c++.exe` is found, and the test executable finds `libclang_rt.asan_dynamic-x86_64.dll` and `libc++.dll` in the same folder.
- **WinUSB drivers**: unlike macOS and Linux, Windows needs a driver bound to each USB mode of the terminal before libusb and `fastboot.exe` can open the device. Step 1 downloads `wdi-simple` from `app/toolchain.lock` (libwdi 1.5.1, from a pinned commit `1e3c4e63` of [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool), SHA-256 `b5470ef391c6340999f0f627e907476c336d705f586385487629626277ea932f`, unsigned) and installs the drivers with `app/scripts/winusb.ps1`. A UAC prompt appears.

| USB mode | VID:PID | Driver |
| --- | --- | --- |
| Preloader | `0E8D:2000` | WinUSB |
| BROM | `0E8D:0003` | WinUSB |
| Fastboot (bootloader) | `0E8D:201C` | WinUSB, Android device interface GUID `{F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}` |
| Fastbootd | `18D1:4EE0` | WinUSB, same GUID |

For each mode `winusb.ps1` writes an INF that includes Windows' own `winusb.inf`, and wdi-simple creates its catalog and signs it with a local certificate. That certificate is added to "Trusted Root Certification Authorities" and "Trusted Publishers". The fastboot modes are registered with the Android device interface GUID so that Google's `fastboot.exe` can find them. Modes already in the driver store (`%WINDIR%\INF\oem*.inf`) are skipped, and the drivers can be installed without the device connected. Before installing, the script checks wdi-simple's SHA-256 against `toolchain.lock` again, and it logs to `work\drivers\winusb.log`. To run it by hand:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File app\scripts\winusb.ps1 `
  -Helper "$env:TEMP\npay-connect\toolchain\wdi-simple\1.5.1-connect\wdi-simple.exe" -WorkDir work\drivers
```

Differences on Windows:

| Item | macOS, Linux | Windows |
| --- | --- | --- |
| Privileges for the BROM stage | `sudo` needed on macOS | WinUSB access without administrator rights |
| Preloader → fastboot | Serial port (CDC ACM) | libusb directly on the device bound to WinUSB |
| Checking the build result | `ext4img` self-check + `e2fsck -fn` | `ext4img` self-check only (no `e2fsck`) |
| C++ compiler | Xcode Command Line Tools, `g++` | llvm-mingw downloaded by step 1 |
| NDK clang, sdkmanager | As is | `.cmd` and `.bat` wrappers |

The commands in this document are for a macOS or Linux shell. On Windows, translate them to PowerShell and adjust the Python path and the differences above.

### Shell variables

Set these again in every new terminal. All later commands use them.

```sh
TEMP_DIR="${NPAY_TEMP:-${TMPDIR:-/tmp}/npay-connect}"   # temp work folder
TC="$TEMP_DIR/toolchain"
DL="$TEMP_DIR/downloads"  # downloaded GSI and HeliBoard
export JAVA_HOME="$TC/java/21.0.13.1+2/Contents/Home"      # Linux: $TC/java/21.0.13.1+2
export ANDROID_HOME="$TC/android-sdk"
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/27.2.12479018"
export PATH="$JAVA_HOME/bin:$TC/kotlin/2.1.21/bin:$TC/platform-tools/37.0.3:$ANDROID_HOME/build-tools/36.1.0:$PATH"
[ -d "$(brew --prefix e2fsprogs 2>/dev/null)/sbin" ] && export PATH="$(brew --prefix e2fsprogs)/sbin:$PATH"   # macOS
JAR="$ANDROID_HOME/platforms/android-35/android.jar"
PY=work/mtk-venv/bin/python
WORK=work                 # Work folder. git ignores it.
```

You can also call `"$PY" -m app.cli <script> [args]`. It puts the tools in `toolchain/` of the temp work folder first on PATH, sets `JAVA_HOME`, runs `app/scripts/<script>.py`, and on macOS adds `sudo` to the device commands of `brom_unlock.py` (`probe`, `backup`, `unlock`). The scripts it accepts are `build_rom`, `enter_fastboot`, `brom_unlock`, `stock_backup` and `install_rom`. It does not fill in the Android SDK paths (`--ndk`, `--android-jar`) or `--confirm`.

### Scripts used in this document

| Script | What it does | Device |
| --- | --- | --- |
| `app/scripts/brom_unlock.py` | `probe`, `backup`, `check`, `unlock`. Patches mtkclient for this device and runs a command list in one DA session | Preloader, BROM (`check` needs none) |
| `app/scripts/enter_fastboot.py` | Goes from the Preloader into bootloader fastboot | Preloader |
| `app/scripts/stock_backup.py` | Makes the stock `system_a`, `lpdump-a.txt` and `device.json` from super in the USER copy | Not needed |
| `app/scripts/build_rom.py` | Renders `templates/` with the build options and puts the reader service, policy, defaults and keyboard into a GSI copy | Not needed |
| `app/scripts/ext4img.py` | The ext4 editor used by `build_rom.py` | Not needed |
| `app/scripts/install_rom.py` | `probe`, `preflight`, `install`, `update`, `restore` | bootloader, fastbootd |
| `app/scripts/build_sdk.py` | Builds the Kotlin SDK jar for apps | Not needed |
| `app/scripts/build_hwtest.py` | Builds only the hardware test app APK (for release, same key as the ROM) | Not needed |

## 2. Host tests

### Principle

Before touching the device, test the repository code on the host. All card data is synthetic fixtures, so no device is needed.

- **Python**: scripts and the install flow. GPT, seccfg and LP metadata checks on synthetic USER copies, install command order and stop conditions against a mock fastboot, `ext4img` edits on synthetic ext4 images, and the branches of the post-boot default scripts.
- **C++**: the card reader protocol codec, run under the address and undefined-behavior sanitizers.
- **Kotlin**: the SDK's input ranges, response parsing and error handling.

### Commands

```sh
"$PY" -m unittest discover -s tests
c++ -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined tests/protocol_test.cpp -o work/protocol-test &&
  work/protocol-test && rm work/protocol-test
kotlinc -classpath "$JAR" sdk/src/main/kotlin tests/SdkTest.kt -include-runtime -d work/sdk-test.jar &&
  java -cp "work/sdk-test.jar:$JAR" kr.npay.connect.SdkTestKt && rm work/sdk-test.jar
```

`"$PY" -m app.cli test` runs the same three.

### Must check

- All three pass. If any fails, the repository or the tools are not in the expected state; do not move on to the device steps.

## 3. Pre-unlock backup

### Principle

On this device the stock OS does not let you into Developer options, and `fastboot flashing get_unlock_ability` is 0. There is no standard unlock path and no way to read partitions over fastboot. So we drop from the Preloader to BROM, load the DA, and read the entire eMMC **before changing anything**.

mtkclient's default behavior does not work on this device, so a few mtkclient methods are swapped out right before running. mtkclient's source is not modified.

```
Preloader(0E8D:2000) ─crash(0)─▶ BROM(0E8D:0003) ─kamakiri─▶ security bypass
   ─▶ dump of the Preloader left in RAM (DRAM settings) ─▶ DA stages 1 and 2 ─▶ eMMC read/write
```

- **Loading the DA straight from the Preloader is refused.** This device's Preloader reports every security setting as off yet enforces DA signatures (`DAA_SIG_VERIFY_FAILED`). So we crash it down to BROM.
- **Only crash mode 0 is used.** After a crash the device sometimes comes back as a new Preloader instead of BROM (3 times out of 9). If mtkclient then moves on to another mode as it does by default, the device is left disconnected. So we retry mode 0 only, up to 3 times.
- **The RAM Preloader is dumped explicitly.** BROM also reports the security settings as off, so mtkclient skips extracting the RAM Preloader and DA stage 2 stalls without DRAM settings. We call the extraction ourselves and pass on this device's own DRAM settings.
- **If BROM is caught from the start, stop.** There is no Preloader in RAM then, so DRAM cannot be set up and the DA is not loaded.
- **The kernel driver is not detached in the Preloader stage.** Detaching it makes the device re-enumerate and the short Preloader window is missed. The BROM-stage kamakiri on macOS has to detach the kernel CDC driver, which needs root. On Windows the WinUSB driver is bound, so there is no kernel driver to detach (not verified).
- **Wait until leftover devices disappear.** A `0E8D` device left by a failed attempt only goes away when power is cut. While it is still on USB the handshake keeps failing, so start only after it is gone.
- Importing mtkclient as is fails while looking for libfuse. Only the FUSE mount feature is turned off.

### Core code

A trimmed version of `run_mtkclient` in `app/scripts/brom_unlock.py`. The script runs this part in a child process and writes the output both to the screen and to a log in the session folder (`<stage>-<time>.log`, with elapsed time on every line).

```python
# Summary of brom_unlock.py run_mtkclient — runs one mtkclient command list in one DA session.
import sys
import time
from pathlib import Path

sys.modules["mfusepy"] = None  # Turn off mtkclient's optional FUSE feature to avoid the libfuse error.
import usb.core
from mtkclient.Library.DA.mtk_da_handler import DaHandler
from mtkclient.mtk import main

commands = sys.argv[1]
expected_seccfg = Path(sys.argv[2]) if len(sys.argv) > 2 else None

# Do not detach the kernel driver from the Preloader (0E8D:2000).
_driver_active = usb.core.Device.is_kernel_driver_active
def is_kernel_driver_active(self, interface):
    if (self.idVendor, self.idProduct) == (0x0E8D, 0x2000):
        return False
    return _driver_active(self, interface)
usb.core.Device.is_kernel_driver_active = is_kernel_driver_active

# Before loading the DA, drop to BROM, bypass the security checks, and set up DRAM from the RAM Preloader.
_configure_da = DaHandler.configure_da
def configure_da(self, mtk):
    if mtk is None or mtk.reinited or mtk.config.preloader is not None:
        return _configure_da(self, mtk)
    if mtk.config.is_brom:
        sys.exit("Caught in BROM from the start. There is no RAM Preloader; power-cycle the device.")
    for _ in range(3):
        mtk = mtk.crasher(mode=0)
        if mtk.config.is_brom:
            break
    else:
        sys.exit("Could not reach BROM. Not loading the DA.")
    mtk = mtk.bypass_security()                     # kamakiri
    self.mtk = mtk
    preloader = self.dump_preloader_ram(write_preloader_to_file=True)
    if not preloader:
        sys.exit("Could not read the RAM Preloader. Not loading the DA without DRAM settings.")
    mtk.config.preloader = preloader
    return _configure_da(self, mtk)
DaHandler.configure_da = configure_da

# For unlock: right before writing, in the same DA session, check that the device's seccfg matches the pre-unlock copy.
if expected_seccfg:
    _handle = DaHandler.handle_da_cmds
    def handle_da_cmds(self, mtk, cmd, args):
        if cmd == "da" and getattr(args, "subcmd", None) == "seccfg":
            current = bytes(self.da_read_partition(partitionname="seccfg", display=False))
            if current != expected_seccfg.read_bytes():
                sys.exit("The device's seccfg differs from the pre-unlock copy. Not writing.")
        return _handle(self, mtk, cmd, args)
    DaHandler.handle_da_cmds = handle_da_cmds

while usb.core.find(idVendor=0x0E8D) is not None:   # until devices from earlier attempts are gone
    time.sleep(0.2)
Path(".state").unlink(missing_ok=True)              # do not reconnect with an earlier DA session's state
print("Unplug the power and plug it back in (keep USB-C connected).", flush=True)
sys.argv = [sys.argv[0], "script", commands]
main()
```

The final seccfg comparison is a safety check of the unlock step. It can only be done right before the write, inside the same DA session, so it lives in the code.

The command lists `brom_unlock.py` passes for each stage are below. Without a length, mtkclient tries to read boot1 and boot2 at the USER size, hence `--length 0x400000`.

| Stage | Command list |
| --- | --- |
| `probe` | `printgpt` |
| `backup` | `printgpt`, `r seccfg ./seccfg-before.bin`, `r vbmeta_a ./stock-vbmeta_a.bin`, `rf ./emmc_boot1.bin --parttype boot1 --length 0x400000`, `rf ./emmc_boot2.bin --parttype boot2 --length 0x400000`, `rf ./emmc_user_full.bin` |
| `unlock` | `da seccfg unlock`, `r seccfg ./seccfg-after.bin` |

`backup --skip-userdata` uses the same command list but intercepts the last `rf ./emmc_user_full.bin`. It finds `userdata` in the GPT, reads only what comes before it (`ro 0 <userdata start>`) and after it (`ro <userdata end> <rest>`), and leaves only the userdata range empty (it reads as zeros) in a copy of the same size (0x748000000). Because the size and GPT match a full copy, `check`, the stock backup and the pre-install checks work unchanged. The skipped range is written to `userdata-skipped.json` (`partition`, `offset`, `length`, `sparse`), and `check` confirms it matches the GPT's userdata entry. Whether sparse files work is decided by growing a 64 MiB probe file in the session folder and checking how much is actually allocated (`sparse`). NTFS keeps empty ranges off the disk only for files marked sparse (`FSCTL_SET_SPARSE`), so on Windows the probe file and the copy get that mark and are grown with `SetEndOfFile` instead of Python's `truncate`. The allocated size comes from `GetCompressedFileSizeW`. On file systems without sparse files (exFAT, FAT), the file system silently fills the grown range with zeros and looks stuck, so the tool writes zeros itself in 64 MiB chunks and prints progress every GiB. The installer's progress bar then ends at the full USER size.

### Running it

The backup and logs collect in the session folder. Logs and dumps contain device-unique values (ME_ID, SOC_ID, eMMC CID), so do not upload them to a public repository.

```sh
SESSION=$WORK/sessions/npay-$(date +%Y%m%d-%H%M%S)
sudo "$PY" app/scripts/brom_unlock.py probe --session "$SESSION"     # read only; passes if 52 GPT partitions show up
sudo "$PY" app/scripts/brom_unlock.py backup --session "$SESSION"    # read only; about 80 min, then runs check
```

On macOS the BROM stage needs root for USB access, so run with `sudo`. Without root the script stops, and when it finishes it gives the session files back to the user who ran `sudo`. On Windows run without `sudo`.

Keep USB-C connected. When "Unplug the power and plug it back in" appears, unplug the **12 V adapter** and plug it back in. mtkclient shows a progress bar and remaining time for each file. `backup` does not start if any backup file of the same name already exists.

Record the SHA-256 of the backup files **before unlocking**. Every later step compares against this record.

```sh
(cd "$SESSION" && shasum -a 256 seccfg-before.bin stock-vbmeta_a.bin emmc_boot1.bin \
  emmc_boot2.bin emmc_user_full.bin > SHA256SUMS)      # Linux: sha256sum
```

The installer computes this record itself and writes it in the same format (`<hash>  <file name>`).

### Backup check code

A trimmed version of `check_backup` in `brom_unlock.py`. It looks only at the files, without the device. It runs automatically at the end of `backup`, and you can run it again at any time.

```python
# Summary of brom_unlock.py check_backup — checks the pre-unlock backup files without the device.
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
    assert len(data) == BOOT_SIZE and data[:9] == b"EMMC_BOOT", f"{name} size or header"
assert user.stat().st_size == USER_SIZE, "USER copy size"

# Primary GPT (LBA 1): header and entry CRCs, backup GPT at the end
head = region(0x200, 0x200)
signature, _, header_size, header_crc = struct.unpack_from("<8sIII", head)
backup_lba, = struct.unpack_from("<Q", head, 32)
entries_lba, count, entry_size, entries_crc = struct.unpack_from("<QIII", head, 72)
assert signature == b"EFI PART", "no GPT header"
assert zlib.crc32(head[:16] + bytes(4) + head[20:header_size]) == header_crc, "GPT header CRC"
entries = region(entries_lba * 512, count * entry_size)
assert zlib.crc32(entries) == entries_crc, "GPT entry CRC"
assert (backup_lba + 1) * 512 == USER_SIZE and region(USER_SIZE - 512, 8) == b"EFI PART", "backup GPT at the end"
partitions = {}
for i in range(0, len(entries), entry_size):
    entry = entries[i:i + entry_size]
    if any(entry[:16]):
        first, last = struct.unpack_from("<QQ", entry, 32)
        partitions[entry[56:].decode("utf-16le").rstrip("\0")] = (first * 512, (last - first + 1) * 512)
print(f"{len(partitions)} GPT partitions")

# seccfg: v4 format, pre-unlock state, byte-identical to the same region in the USER copy
before = (session / "seccfg-before.bin").read_bytes()
magic, version, size, lock, verity, _, end = struct.unpack_from("<7I", before)
assert (magic, version, size, end) == (0x4D4D4D4D, 4, 0x3C, 0x45454545), "not seccfg v4"
print(f"seccfg lock state {lock} (1 locked, 3 unlocked), dm-verity state {verity}")
assert region(*partitions["seccfg"]) == before, "seccfg in the USER copy differs from the separate read"

vbmeta = (session / "stock-vbmeta_a.bin").read_bytes()
assert vbmeta[:4] == b"AVB0", "vbmeta_a does not start with AVB0"
assert region(*partitions["vbmeta_a"]) == vbmeta, "vbmeta_a in the USER copy differs from the separate read"
assert list(session.glob("preloader_*.bin")), "no RAM Preloader file from this device"
print("check passed")
```

```sh
"$PY" app/scripts/brom_unlock.py check --session "$SESSION"
```

### Must check

- `check` passes every item and seccfg is at **lock state 1**. If it is already 3, the device is unlocked; skip step 4.
- The backup cannot be resumed. If it was interrupted, delete the leftover files and read everything again. Nothing has been written yet, so nothing is lost.
- The log has no read errors. Slot B partitions and userdata being mostly zeros is the normal state observed on this device.
- `SHA256SUMS` was made before unlocking. A record made after unlocking is not "the hash at preservation time".

## 4. Bootloader unlock

### Principle

Change seccfg's lock state from 1 (locked) to 3 (unlocked). The DA's `seccfg unlock` command rewrites only the lock state field and the hash range after it (0xc to 0x3b). No Format All, no RPMB or efuse writes, no manual byte patches.

`brom_unlock.py unlock` re-checks the step 3 backup before writing and checks that the pre-unlock seccfg is at lock state 1, dm-verity state 0. It then passes the pre-unlock seccfg file to the step 3 `run_mtkclient`, which checks, right before writing and inside the same DA session, that the device's seccfg matches this file. If it differs, nothing is written. It does not start if `seccfg-after.bin` already exists.

### Running it

The script writes only with `--confirm UNLOCK-SECCFG`. The installer asks with a warning dialog (Yes/No, default No) before writing and fills in this value when you choose Yes. Once the write starts, do not interrupt it.

```sh
sudo "$PY" app/scripts/brom_unlock.py unlock --session "$SESSION" --confirm UNLOCK-SECCFG
```

When it finishes, the script checks the result on file. The core of `check_unlocked`:

```python
# Summary of brom_unlock.py check_unlocked
before, after = (session / "seccfg-before.bin").read_bytes(), (session / "seccfg-after.bin").read_bytes()
lock, verity = struct.unpack_from("<II", after, 12)
assert (lock, verity) == (3, 0), "not unlocked"
assert after[:0xC] == before[:0xC] and after[0x3C:] == before[0x3C:], "bytes outside the lock state and hash range changed"
```

After unlocking, `brom_unlock.py check --session "$SESSION"` runs both the backup check and this check.

### Checking in the bootloader

Unplug and replug the adapter, then go from the Preloader into bootloader fastboot. A powered device shows up on USB as the Preloader only briefly. `FASTBOOT` is sent only after the Preloader's `READY` has actually been read. `enter_fastboot.py` talks to the Preloader along one of two paths, depending on the OS.

| | macOS, Linux | Windows |
| --- | --- | --- |
| Finding the Preloader | The `0E8D:2000` serial port (CDC ACM) in pyserial's port list | The `0E8D:2000` device bound to WinUSB, through pyusb (libusb) |
| Conversation | Open the port in raw mode, read `READY`, write `FASTBOOT` | Claim the bulk interface, send the CDC serial settings, read `READY` from bulk IN and write `FASTBOOT` to bulk OUT |
| Verified | macOS arm64 on the real device | **Not verified** |

Both paths also poll `fastboot devices`. If more than one target appears, it stops. Reaching the bootloader (`is-userspace=no`, product `s1551_public_combo`) ends it; if the device is in fastbootd (`is-userspace=yes`, product `Npay_connect`), it sends `reboot bootloader` once. The default time limit is 90 seconds (`--timeout`).

The core of the serial port path. The real script opens each port in a separate process with a 3-second limit; on macOS the driver sometimes hung while opening a serial port that was disappearing.

```python
# Summary of the enter_fastboot.py serial port path (macOS, Linux)
import os, select, termios, tty
from serial.tools.list_ports import comports

ports = [p.device for p in comports() if (p.vid, p.pid) == (0x0E8D, 0x2000)]
fd = os.open(ports[0], os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
tty.setraw(fd, termios.TCSANOW)          # TCSAFLUSH would discard a READY that already arrived.
seen = b""
while select.select([fd], [], [], 2)[0]:
    seen = (seen + os.read(fd, 64))[-16:]
    if b"READY" in seen:
        os.write(fd, b"FASTBOOT")        # USB then re-enumerates as bootloader fastboot.
        break
os.close(fd)
```

The core of the Windows path. The CDC setting values follow [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool), which moved this terminal into fastboot on Windows.

```python
# Summary of the enter_fastboot.py USB path (Windows; the libusb DLL comes with mtkclient)
import usb.core, usb.util

device = usb.core.find(idVendor=0x0E8D, idProduct=0x2000, backend=backend)
config = device.get_active_configuration()
interface = next(i for i in config if any(e.bmAttributes & 3 == 2 for e in i))   # interface with bulk endpoints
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
fastboot devices                              # exactly one device
SERIAL='serial from fastboot devices'
"$PY" app/scripts/install_rom.py probe --serial "$SERIAL"   # product, current-slot, is-userspace, unlocked, secure
```

### Must check

- `seccfg-after.bin` is at lock state 3, dm-verity state 0, and every other byte matches the pre-unlock copy.
- The bootloader answers `product=s1551_public_combo`, `current-slot=a`, `is-userspace=no`, `unlocked=yes`, `secure=no`.
- `fastboot devices` shows **exactly one** device, and you pass its serial to every later command.
- On macOS the driver sometimes hangs while the Preloader port is being opened. If `enter_fastboot.py` stops responding for a long time, end it with Ctrl-C, replug the adapter, and run it again.
- Even if the device was already unlocked and you skipped this step, do "Checking in the bootloader" to get the serial for step 5.

## 5. Stock backup

### Principle

Install and restore use only the parts needed for slot A, not the whole 31 GB copy. Those parts come out of the USER copy. The device is not accessed.

1. Find the `super` partition in the GPT.
2. Read the LP geometry inside super (4 KiB from the start) to learn the metadata size, check that its two copies match, and check the header and tables of metadata slot 0 (slot A) down to their checksums.
3. Parse the partition, extent, group and block device tables and concatenate the extents of `system_a`. Zero extents are filled with zeros. The result is the stock `stock-system_a.img` (1,649,479,680 bytes on this device).
4. Write the same tables to `lpdump-a.txt` in AOSP `lpdump` text format. In step 7, `install_rom.py` reads the members and limit of the `main_a` group and the stock size of `system_a` from it.
5. Write the serial and product to `device.json`. `install_rom.py` only writes when this serial matches the connected device.
6. Append the SHA-256 of the three new files to `SHA256SUMS`.

Then zip the whole session folder into the output folder's `backups/` and read it back to compare the hashes.

### Core code

A trimmed version of `lp_metadata` and `copy_partition` in `app/scripts/stock_backup.py`.

```python
# Summary of stock_backup.py — extracts the stock system_a from super in the USER copy.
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

# Find super in the GPT
head = region(0x200, 0x200)
entries_lba, count, entry_size, entries_crc = struct.unpack_from("<QIII", head, 72)
entries = region(entries_lba * 512, count * entry_size)
assert zlib.crc32(entries) == entries_crc, "GPT entry CRC"
for i in range(0, len(entries), entry_size):
    entry = entries[i:i + entry_size]
    if entry[56:].decode("utf-16le").rstrip("\0") == "super":
        first, last = struct.unpack_from("<QQ", entry, 32)
        base = first * 512
        break
else:
    sys.exit("no super in the GPT")

# LP geometry and metadata slot 0 (slot A)
geometry = region(base + 4096, 4096)
magic, geometry_size = struct.unpack_from("<II", geometry)
max_size, _slots, _block = struct.unpack_from("<III", geometry, 40)
assert magic == 0x616C4467, "no LP geometry"
assert hashlib.sha256(geometry[:8] + bytes(32) + geometry[40:geometry_size]).digest() == geometry[8:40], "geometry checksum"
assert region(base + 8192, 4096) == geometry, "the two geometry copies differ"
raw = region(base + 12288, max_size)
magic, major, _minor, header_size = struct.unpack_from("<IHHI", raw)
tables_size, = struct.unpack_from("<I", raw, 44)
assert magic == 0x414C5030 and major == 10, "no LP metadata header"
assert hashlib.sha256(raw[:12] + bytes(32) + raw[44:header_size]).digest() == raw[12:44], "header checksum"
tables = raw[header_size:header_size + tables_size]
assert hashlib.sha256(tables).digest() == raw[48:80], "table checksum"

def table(index, layout):
    offset, count, entry_size = struct.unpack_from("<III", raw, 80 + 12 * index)
    return [struct.unpack_from(layout, tables, offset + i * entry_size) for i in range(count)]

def name(raw_name):
    return raw_name.split(b"\0", 1)[0].decode()

extents = table(1, "<QIQI")       # (sectors, type 0=linear 1=zero, start sector in super, block device index)
groups = [(name(n), limit) for n, _flags, limit in table(2, "<36sIQ")]
partitions = {name(n): (groups[g][0], extents[first:first + count])
              for n, _attrs, first, count, g in table(0, "<36sIIII")}

group, system_extents = partitions["system_a"]
with open(user, "rb") as src, open(session / "stock-system_a.img", "xb") as out:  # x: never overwrite
    for sectors, kind, start, _device in system_extents:
        if kind == 1:                                   # zero extent
            out.seek(sectors * 512, 1)
            out.truncate()
            continue
        src.seek(base + start * 512)
        remaining = sectors * 512
        while remaining:
            chunk = src.read(min(remaining, 8 << 20))
            out.write(chunk)
            remaining -= len(chunk)

# The real script also writes lpdump-a.txt (AOSP lpdump text format) and device.json from the same tables,
# and appends the hashes of the three new files to SHA256SUMS.
```

### Running it

Pass the serial read in step 4 as `--serial`. `stock_backup.py` only starts if `SHA256SUMS` records all five pre-unlock backup files, and it stops if any of the files it would create already exists.

```sh
"$PY" app/scripts/stock_backup.py --session "$SESSION" --serial "$SERIAL"
```

### Keeping the backup

Zip the session folder (about 33 GB) and keep it outside the program folder. It shrinks to about 4 GB. The installer leaves out hidden files such as `.state` (mtkclient connection state) and `.DS_Store`, reads the zip back to compare against `SHA256SUMS`, and only then moves it to `backups/npay-connect-<serial>.zip` in the output folder. By hand:

```sh
BACKUP_DIR=~/Documents/npay-connect/backups && mkdir -p "$BACKUP_DIR"
(cd "$(dirname "$SESSION")" && zip -r "$BACKUP_DIR/npay-connect-$SERIAL.zip" "$(basename "$SESSION")" -x '*/.*')
unzip -tq "$BACKUP_DIR/npay-connect-$SERIAL.zip"                               # CRCs inside the zip
unzip -p "$BACKUP_DIR/npay-connect-$SERIAL.zip" "$(basename "$SESSION")/emmc_user_full.bin" | shasum -a 256
grep emmc_user_full.bin "$SESSION/SHA256SUMS"                                   # the two hashes must match
```

To start again from the zip, the installer accepts the zip instead of a session folder and unpacks it under `sessions/` in the output folder. By hand, unpack it yourself and use the folder containing `emmc_user_full.bin` as `SESSION`.

### Must check

- The LP geometry, header and table checksums all passed. If any of them fails, the USER copy is damaged; do not restore from these files.
- Every linear extent of `system_a` points at block device `super`, and start sector + sector count stays within super (the script checks this).
- The size of `stock-system_a.img` equals the sum of the `system_a` extents in `lpdump-a.txt` × 512 (the script checks this), and offset 1024 holds the EROFS magic `E2 E1 F5 E0`.
- The serial in `device.json` matches the one in `fastboot devices`.
- The hash read back from the backup zip matches `SHA256SUMS`. Keep another copy of the verified zip on a different disk. Do not delete the session folder until the install is finished. A one-line install deletes the program folder, session folder included, after installing, so this zip is the copy that remains.

## 6. ROM build

This step runs only on the host. No device is needed.

### Principle

The starting point is the LineageOS 23.2 GSI (Android 16, raw EXT4, 20260524 release) from the [MisterZtr source](https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/). The build option can pick the previous 22.2 (Android 15, [20260105 release](https://github.com/MisterZtr/LineageOS_gsi/releases/tag/v2026.01.05-lineage22.2)) from the same source instead. Pick either the Google services build (GAPPS) or the plain build (VANILLA); the kernel and vendor stay stock. The system image gets the following:

- **Card reader service (`npay-reader`)**: an arm64 native service. It talks to the reader module over UART and to the LEDs through sysfs. init starts it and Android apps call it over a LocalSocket.
- **SELinux rules**: a dedicated domain for the service, UART and LED access rules, and labels for the LED sysfs nodes. They are appended to the system policy and the policy hash is recomputed. Because the hash changes, init recompiles the policy together with the vendor policy at boot.
- **SDK and diagnostics**: the Kotlin SDK jar, the DEX diagnostics CLI (`npay-diag.jar`) and the shell diagnostics tool `npay-hw`.
- **Post-boot defaults**: three shell scripts, `/system/bin/npay-adb`, `/system/bin/npay-keyboard` and `/system/bin/npay-defaults`. The build options are written as values at the top of the scripts ([How the build options apply on the device](#how-the-build-options-apply-on-the-device)).
- **Default home screen layout**: `/system/app/NpayLauncherLayout/NpayLauncherLayout.apk`, a code-less APK holding only the layout XML from `templates/launcher`. The launcher (Trebuchet) reads `partner_default_layout` from a system app that handles `PARTNER_CUSTOMIZATION`, and only when its layout is empty (new install, reset, cleared launcher data). A device that already has a layout keeps it after `update`.
- **Keyboard (optional)**: the base's AOSP keyboard has no Korean layout, so HeliBoard 4.2 (GPL-3.0) goes in as a system app, together with a settings file that enables the chosen layouts.

The image is not mounted; `app/scripts/ext4img.py` edits it directly. Without host root or WSL, the same code builds on macOS, Linux and Windows. Changing the contents invalidates the existing signature (AVB footer), so it is removed and the image is cut to the EXT4 size. Boot verification is turned off at install time with vbmeta flags.

### Build options

| Option (`build_rom.py` argument) | Values | Default | What it does |
| --- | --- | --- | --- |
| `--lineage` | `22.2`, `23.2` | Follows the base | LineageOS version. It only checks that the base is that version, and stops if not. The window asks with 23.2 as the default and downloads only releases of the chosen version. 23.2 is Android 16 (API 36) and 22.2 is Android 15 (API 35). The values that differ per version (SELinux mapping `202404`/`202504`, the file holding `ro.lineage.version` `/system/build.prop`/`/system/product/etc/build.prop`, the API and release checked after boot 35·15/36·16) are in `REFERENCES` in `build_rom.py`. The signing keys differ, so step 7 refuses an `update` that changes the version |
| `--play` | `include`, `exclude` | Follows the base | Include Play services (GAPPS) or leave them out (VANILLA). It only checks that the base really is that build, and stops if not |
| `--keyboard-languages` | Comma list (107 codes in `app/scripts/keyboard_languages.json`) | `ko,en-US` | Layouts enabled in HeliBoard. The first is the one in use at first. The keyboard is only added with `--ime-apk` |
| `--screen-timeout` | `default`, `1m`, `10m`, `15m`, `30m`, `1h`, `6h`, `never` | `never` | Screen timeout. `default` is the Android default (1 min) and `never` keeps the screen on |
| `--adb` | `off`, `first-boot`, `always` | `off` | ADB off, on the first boot after install only, or always |
| `--hw-test` | `exclude`, `include` | `exclude` | Hardware test app (audio, wireless, LTE, sensors, camera, screen, touch, card reader). When included it is stored as a file at `/system/etc/npay-hwtest/NpayHwTest.apk`, and after boot `npay-defaults` installs it once per build as a normal app with `pm install -r -g`. The user can uninstall it, and it is not reinstalled until a new build |
| `--system-language` | `ko-KR`, `en-US` | `ko-KR` | Default language of the image (`ro.product.locale`). A device where the user already chose a language (`update`) is not affected |
| `--setup` | `normal`, `skip` | `normal` | With `skip`: on the first start after install or reset, the setup wizards (Google, LineageOS) are marked done and turned off, so the home screen comes up without a network or account. App crash reports, always-on Wi-Fi and Bluetooth scanning, backup, LineageOS statistics and Play Protect app scanning are turned off, and Google usage and diagnostics and location accuracy, which the wizard would ask consent for, stay unconsented. The default time zone is Asia/Seoul. The user can turn them back on in Settings later |

The test app's signing key is `--hw-test-keystore` (default `work/keys/npay-hwtest.p12`, with the password in `.pass` beside it). It is created on the first build and reused after that. An APK released separately (`app/scripts/build_hwtest.py --out <file>.apk`) must be signed with the same key so it and the app in the ROM can update each other. Without the key you cannot update the same package, so keep a copy elsewhere.

The language codes were made from HeliBoard's v4.2 tag, `app/src/main/res/xml/method.xml`, taking the first subtype of each locale (that language's default layout). The list puts Korean (`ko`) and English (United States, `en-US`) first, then the rest sorted by English name.

The other arguments give the locations of inputs and tools: `--base` (base image), `--out` (result folder; stops if it already exists), `--ndk`, `--android-jar`, `--d8`, `--kotlinc`, `--ime-apk` (HeliBoard APK). `aapt2` is looked up next to `d8`.

### Getting the inputs

`build_rom.py` accepts five bases, identified by size and SHA-256 (`REFERENCES`).

| Base | Extracted image bytes | Extracted image SHA-256 | `ro.lineage.version` |
| --- | ---: | --- | --- |
| 23.2 GAPPS 20260524 | 3,446,353,920 | `321ff2fc3a498109bec94a38b515f3c709cc1534320c897cddb587f6aa4303d4` | `23.2-20260524-GAPPS-EXT4-GSI` |
| 23.2 VANILLA 20260524 | 2,733,260,800 | `7b9ba62e8b48b6e40432be949ae0858a8971175c79502550e74691222d3889ff` | `23.2-20260524-VANILLA-EXT4-GSI` |
| 22.2 GAPPS 20260105 | 3,340,144,640 | `cd3599e056ba82bc19379fbca7e81ee572589e0dd81b75092c1fee1691a077b7` | `22.2-20260105-GAPPS-EXT4-GSI` |
| 22.2 VANILLA 20260105 | 2,623,557,632 | `ad4d00d5b865c35964033c7ac8aafe74c67a1921b7fcd3f9491df643ac17fd8f` | `22.2-20260105-VANILLA-EXT4-GSI` |
| 22.2 GAPPS 20261207 ([ods-releases](https://github.com/ods-releases/arm64/releases/tag/lineage-22.2-20261207-UNOFFICIAL-arm64-gsi)) | 3,353,640,960 | `a442bdfd5a8b71bd6cf12b404791d9bf517afaf2228126f8563a3aa0f71bd3b5` | `22.2-20261207-UNOFFICIAL-gsi_arm64` |

The builds installed on the real device are 23.2 GAPPS 20260524 and 22.2 GAPPS 20260105. On 23.2, `ro.lineage.version` lives in `/system/product/etc/build.prop` and the SELinux mapping is `202504`. The 22.2 20261207 image was only built, and since its signing key is different, installing it requires wiping userdata ([trial-and-error log](trial-and-error.en.md#looking-for-a-newer-security-patch)).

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

For VANILLA, replace `GAPPS` with `VANILLA` in the URL. For 22.2 the folder is `Android%2015` and the name is `LineageOS-22.2-20260105-GAPPS-EXT4-GSI` (22.2 GAPPS archive SHA-256 `cf4992731f0fbb2a3d09fffeb16ed4f16ad8c023b38427cdc12a0818bc55c7c4`). The 23.2 and VANILLA archive hashes were not recorded; `build_rom.py` checks the extracted image against the size and hash in the table above.

### How the ext4 image is edited

`ext4img.py` is a small ext4 editor that does only what the build needs: reading files, listing directories, replacing file contents and creating files, creating directories, and setting permissions and SELinux labels. The principles:

**Features are checked on open.** It reads the magic `0xEF53` and the feature flags from the superblock (offset 1024) and accepts only known features.

| Kind | Accepted features |
| --- | --- |
| compat | `has_journal`, `ext_attr`, `resize_inode`, `dir_index`, `sparse_super2` |
| incompat | `filetype`, `extent`, `64bit`, `flex_bg` |
| ro_compat | `sparse_super`, `large_file`, `huge_file`, `gdt_csum`, `dir_nlink`, `extra_isize` |

Any other feature makes it refuse to open the image, for example `metadata_csum`, a pending journal recovery (`needs_recovery`) or `inline_data`. The supported range matches the base GSI. On open it also verifies each group descriptor's checksum.

**Paths are followed from the root inode (2).** In the blocks a directory's extents point to, it reads directory entries (inode number, record length, name length, file type, name) one by one to find a name. File contents are read by following the extent tree (magic `0xF30A`) in the inode's `i_block`. Uninitialized extents (length above 32,768) read as zeros.

**What changes when a new file is written:**

1. **Inode bitmap**: it looks for a free inode starting in the parent directory's block group (skipping the reserved numbers before `first_ino`). It sets the bit and updates the group descriptor's free inode count, directory count and unused inode table count (`itable_unused`), and the superblock's free inode count. It never allocates in uninitialized (UNINIT) groups.
2. **Block bitmap**: it finds free block runs and takes a single run if it can. It sets the bits and lowers the free block counts in the group descriptor and superblock. Freeing does the opposite. Setting a bit that is already set stops it.
3. **Inode**: mode (type and permissions), owner 0/0, link count, size, `i_blocks` (in 512-byte units). Timestamps (atime, ctime, mtime, the extra timestamps and crtime) are inherited from the parent directory, so the same input produces the same image.
4. **Extents**: the allocated runs are written as extents (up to 32,768 blocks each). Up to 4 extents go straight into the inode's `i_block`; beyond that, one more index block is allocated and a depth-1 tree is built.
5. **In-inode xattr**: the SELinux label goes into the extended attribute area inside the inode (after 128 + `i_extra_isize`, magic `0xEA020000`) as `security.selinux` (name index 6, name `selinux`). The entry hash is left at 0, like the base (e2fsdroid) and debugfs; e2fsck accepts 0. Inodes that use an external xattr block are not edited.
6. **Directory entry**: it splits the slack of an existing entry in the parent directory's blocks to fit the new entry. If there is no room, it appends another block. It does not write to htree-indexed directories.

Replacing contents (`replace`) keeps the same inode, frees the old blocks and writes the contents into new ones. Creating a directory writes a block with the `.` and `..` entries and raises the parent's link count by one.

**On save** it writes the changed inodes, bitmaps, group descriptors and the primary superblock. For the groups it touched it recomputes the descriptor checksum (`gdt_csum` CRC16: initial value `0xFFFF`, over the filesystem UUID, the group number (32-bit LE), and the descriptor without its checksum field, in that order). Like the kernel, it does not update the backup superblocks and backup descriptors.

**Finally it runs a self-check**: for every group, the free block and inode counts counted from the bitmaps must match the descriptor, the descriptor totals must match the superblock, and the descriptor checksums must be correct. After that, on macOS and Linux the result is only produced if `e2fsck -fn` also passes. Windows has no `e2fsck`, so only the self-check runs.

On 2026-12-13 the build was compared with the earlier debugfs build using the real GAPPS GSI. The contents, permissions, owners and SELinux labels of all 15 inserted files matched, and `e2fsck -fn` passed. The only blocks ext4img changed were 8 metadata blocks, 1 group descriptor block, and the blocks of the inserted files and directories. That comparison was made with the build from before the build options were rendered into the scripts.

### Templates

Files that carry build options or repeated values are Jinja templates (`.j2`) in `templates/`, and `build_rom.py` renders them with Jinja2. Using a variable the template does not get stops the build (`StrictUndefined`).

| Template | Path in the image | Values filled in |
| --- | --- | --- |
| `reader/npay-reader.rc.j2` | `/system/etc/init/npay-reader.rc` | `brightness` permission lines for the 6 LEDs (`build_rom.LEDS`: MSR and IC zones × red, green, blue) |
| `reader/reader.cil.j2` | Appended to `plat_sepolicy.cil` | sysfs labels (`genfscon`) for `brightness` and `max_brightness` of the same 6 LEDs |
| `boot/npay-defaults.j2` | `/system/bin/npay-defaults` | Build options (`NPAY_BUILD`, `NPAY_ADB`, `NPAY_SCREEN_TIMEOUT`, `NPAY_KEYBOARD`) and the list of screen timeout values this script can set |
| `boot/npay-adb.j2` | `/system/bin/npay-adb` | The ADB option |
| `boot/npay-keyboard.j2` | `/system/bin/npay-keyboard` | The same build options |
| `keyboard/keyboard-preferences.xml.j2` | `/system/etc/npay-keyboard-preferences.xml` | The layout used first (`selected_subtype`) and the enabled layouts (`enabled_subtypes`) |

The C++ sources (`service.cpp`, `reader.cpp`, `reader.hpp`, `protocol.hpp` in `reader/`), `tools/npay-hw`, `reader/file_contexts` and `boot/npay-defaults.rc` are not templates and are used as is. The three boot scripts share the fragments `boot/_options.j2` (build option header), `boot/_adb_on.j2` (whether ADB is on for this boot) and `boot/_signature.j2` (the option set marker). Fragments whose names start with `_` are not placed in the image by themselves. `launcher/` holds the inputs of the default home layout APK.

The **build id** is the first 16 hex digits of a SHA-256 over the base image hash, the build options, the hashes of every file in `templates/`, the HeliBoard APK hash (when it is added), and the hashes of the compiled outputs (`npay-reader`, `npay-hardware-sdk.jar`, `npay-diag.jar`). The device treats the first boot after this value changes as the first boot for `first-boot` ADB.

### Core code

A trimmed version of `build` in `app/scripts/build_rom.py`. After compiling (see "Running it" below), it puts files from the `stage` folder into the image.

```python
# Summary of build_rom.py build — puts the reader service, policy, defaults and keyboard into a GSI copy.
import hashlib, json, struct, subprocess
from ext4img import Ext4Image

# 1) Check the base by size and SHA-256, then remove the AVB footer and cut to the EXT4 size.
fs_size = checked_ext4_size(image)          # superblock block count × block size
with image.open("r+b") as f:
    f.seek(-64, 2)
    magic, major, _minor, original_size = struct.unpack(">4sIIQ", f.read(20))
    assert (magic, major, original_size) == (b"AVBf", 1, fs_size), "unexpected AVB footer"
    f.truncate(fs_size)

# 2) After compiling, fix the build id. Same inputs and same compiled outputs give the same value.
inputs = {"templates": template_digests(), "ime": IME_SHA256 if args.ime_apk else None,
          "compiled": {n: digest(stage / n) for n in ("npay-reader", "npay-hardware-sdk.jar", "npay-diag.jar")}}
build_id = hashlib.sha256(json.dumps([base_sha, options, inputs], sort_keys=True).encode()).hexdigest()[:16]

with Ext4Image(image) as fs:
    def put(path, data, mode=0o644, label="system_file", replace=False):
        context = f"u:object_r:{label}:s0".encode() + b"\0"
        fs.write(path, data, mode, context, replace)
        fs.flush()
        st = fs.stat(path)                  # read back and check type, mode, owner, label and contents
        assert (st["type"], st["mode"], st["uid"], st["gid"], st["context"]) == ("regular", mode, 0, 0, context)
        assert fs.read(path) == data

    # 3) SELinux: append the reader rules and LED sysfs labels to the platform policy and recompute the policy hash.
    SELINUX = "/system/etc/selinux/"
    original, mapping = fs.read(SELINUX + "plat_sepolicy.cil"), fs.read(SELINUX + "mapping/202404.cil")
    assert hashlib.sha256(original + mapping).hexdigest() == \
        fs.read(SELINUX + "plat_sepolicy_and_mapping.sha256").decode().strip(), "unexpected policy hash"
    rc = render("npay-reader.rc.j2", leds=LEDS)        # chown and chmod lines for the 6 LEDs
    rules = render("reader.cil.j2", leds=LEDS)         # reader domain rules + genfscon lines for the 6 LEDs
    policy = original + b"\n" + rules.encode()
    contexts = SELINUX + "plat_file_contexts"
    put(contexts, fs.read(contexts) + b"\n" + (TEMPLATES / "file_contexts").read_bytes(), replace=True)
    put(SELINUX + "plat_sepolicy.cil", policy, replace=True)
    put(SELINUX + "plat_sepolicy_and_mapping.sha256", (hashlib.sha256(policy + mapping).hexdigest() + "\n").encode(), replace=True)

    # 4) Reader service, SDK, diagnostics, post-boot defaults (scripts rendered with the build options)
    put("/system/bin/npay-reader", (stage / "npay-reader").read_bytes(), 0o755, "npay_reader_exec")
    put("/system/etc/init/npay-reader.rc", rc.encode())
    put("/system/etc/npay-hardware-sdk.jar", (stage / "npay-hardware-sdk.jar").read_bytes())
    put("/system/framework/npay-diag.jar", (stage / "npay-diag.jar").read_bytes())
    put("/system/bin/npay-hw", (TEMPLATES / "npay-hw").read_bytes(), 0o755)
    values = dict(options, build_id=build_id, screen_timeout_ms=SCREEN_TIMEOUTS[options["screen_timeout"]],
                  ours=sorted(v for v in SCREEN_TIMEOUTS.values() if v != "default"))   # screen timeouts (ms)
    put("/system/bin/npay-adb", render("npay-adb.j2", **values).encode(), 0o755)
    put("/system/bin/npay-keyboard", render("npay-keyboard.j2", **values).encode(), 0o755)
    put("/system/bin/npay-defaults", render("npay-defaults.j2", **values).encode(), 0o755)
    put("/system/etc/init/npay-defaults.rc", (TEMPLATES / "npay-defaults.rc").read_bytes())

    # 5) Keyboard. System apps have no install step, so native libraries go straight into lib/arm64 next to the APK.
    #    Create /system/app/HeliBoard{,/lib,/lib/arm64} and add the APK, the libraries, and the settings file
    #    rendered from keyboard-preferences.xml.j2 (/system/etc/npay-keyboard-preferences.xml).

    # 6) If the base ships its builder's ADB public keys (a regular file), empty it.
    if fs.stat("/adb_keys")["type"] == "regular":
        put("/adb_keys", b"", replace=True)

    # 7) For GAPPS, extract the three Google APKs, check their package names with aapt2, and match them against the privileged permission lists.
    fs.check()                              # self-check of bitmaps, free counts and descriptor checksums

subprocess.run(["e2fsck", "-fn", str(image)], check=True)   # Windows has none, so only the self-check runs.
```

The top of both default scripts gets the build options as values. Rendered with the default options it looks like this. `NPAY_SCREEN_TIMEOUT` is in milliseconds, or `default` with `--screen-timeout default`.

```sh
NPAY_BUILD=<16-digit build id>
NPAY_ADB=off
NPAY_SCREEN_TIMEOUT=2147483647
NPAY_KEYBOARD=ko,en-US
```

### Running it

`build_rom.py` does everything from compiling to checking the image. It compiles like this:

```sh
# What build_rom.py compile_hardware does (for reference)
"$ANDROID_NDK_HOME"/toolchains/llvm/prebuilt/*/bin/aarch64-linux-android35-clang++ \
  -std=c++17 -O2 -fstack-protector-strong -Wall -Wextra -Werror -static-libstdc++ -fPIE -pie \
  -Wl,-z,relro,-z,now,-z,max-page-size=16384 -s templates/reader/service.cpp templates/reader/reader.cpp -o <stage>/npay-reader
kotlinc -jvm-target 1.8 -classpath "$JAR" sdk/src/main/kotlin -d <stage>/npay-hardware-sdk.jar
kotlinc -jvm-target 1.8 -classpath "$JAR:<stage>/npay-hardware-sdk.jar" sdk/src/cli/kotlin \
  -include-runtime -no-reflect -d <temp>/cli-runtime.jar
d8 --release --min-api 35 --lib "$JAR" --output <stage>/npay-diag.jar <stage>/npay-hardware-sdk.jar <temp>/cli-runtime.jar
```

The build command writes the options out with their defaults.

```sh
"$PY" app/scripts/build_rom.py \
  --base "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.img" --out out/npay-gapps \
  --ndk "$ANDROID_NDK_HOME" --android-jar "$JAR" --d8 d8 --kotlinc kotlinc \
  --ime-apk "$DL/ime/HeliBoard_4.2-release.apk" \
  --lineage 23.2 --play include --keyboard-languages ko,en-US --screen-timeout never --adb off
rm "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.img"   # the extracted base can go
```

The result folder `out/npay-gapps/` gets `system.img`, `manifest.json`, `npay-hardware-sdk.jar`, `npay-diag.jar` and `npay-reader`. The script builds in a temporary folder next to the result folder and renames it only when everything is done. `manifest.json` holds the profile, the base build and its hash, the size and SHA-256 of `system.img`, the SHA-256 of every inserted file, the options, the build id, and (if present) the Google package and keyboard details. In step 7, `install_rom.py` checks the image again against this record. The installer asks for a build name and builds into the output folder's `builds/<name>`. The default is `npay-gapps` (`npay-vanilla` without Play, with `-22.2` appended for 22.2), with a timestamp added if it already exists. Names accept letters, digits, `.`, `_` and `-` only. Step 7 asks which build to install when there are several (the default is the build used last).

### Must check

- The base archives with recorded hashes and the HeliBoard APK match the SHA-256 values above. `build_rom.py` checks the extracted image by size and hash and stops on an unknown image. Other bases differ in policy structure and signing key, so this process does not apply to them as is.
- The finished image has that base's `ro.lineage.version` (in `/system/product/etc/build.prop` on 23.2, `/system/build.prop` on 22.2; the script checks this).
- GAPPS builds keep product and system_ext inside system. `/system/system_ext/etc/init/config/skip_mount.cfg` must list `/product` and `/system_ext` so the stock partitions do not hide those directories (the script checks this).
- For every inserted file the script reads back the mode, owner `0`/`0`, `security.selinux` label and contents. In particular `/system/bin/npay-reader` is `0755`, `npay_reader_exec`.
- On macOS and Linux `e2fsck -fn` finishes without errors. Without `e2fsck`, the build stops on macOS and Linux.
- With the default options, the resulting `system.img` is 3,391,889,408 bytes from the 23.2 GAPPS 20260524 base and 3,287,355,392 bytes from the 22.2 GAPPS 20260105 base. ext4img inherits timestamps from the parent, so the same inputs and options also give the same image hash. Compare it with `system_sha256` in `manifest.json`.
- There is not much free space left in the image (about 2,000 blocks with the keyboard). Adding larger files needs a separate step that grows the image.

## 7. ROM install

### Principle

| Order | What happens | Why |
| --- | --- | --- |
| 1. Check state | Read the product, slot and unlock state in the bootloader. | Never write to a different or locked device. |
| 2. Check backup and image | Compare the 8 backup files in the session with `SHA256SUMS` (the pre-unlock USER original is not used in this step, so only its size is checked; its hash was checked in steps 3 and 5. The rest are hashed, and the size, modification time and inode of files that pass are kept in the session's `.verified-sha256.json` so unchanged files are not reread. A disk error that changes content while keeping those three is not caught by this record), and check the serial in `device.json`, the vbmeta header, `lpdump-a.txt` and the stock system size. Check the image against its EXT4 size and the size, hash and base in `manifest.json`. | Never write from a broken backup or the wrong image. |
| 3. fastbootd | Enter with `reboot fastboot` and check the same serial, slot a, snapshot `none`, that `system_a` is a logical raw partition, and the super size. | Logical partitions (system_a) can only be resized and written in fastbootd. |
| 4. Space | Read the current sizes of the `main_a` members from the device, add them up, and grow system_a enough for the new image. | The new image is about 1.6 GB larger than stock. Going past the group limit makes the write fail. |
| 5. Write | Write system_a and, on a first install (`install`), format userdata as F2FS. | The stock userdata does not fit the new system. If the write fails, nothing is formatted. |
| 6. vbmeta | Go back to the bootloader, read the state again, and write **this device's stock vbmeta_a** with the verification-disable flags. | Lets the unsigned system boot. |
| 7. Reboot | `fastboot reboot` | |

### Space calculation code

The part of `flash` in `app/scripts/install_rom.py` that calculates space:

```python
# Summary of install_rom.py flash — computes main_a space in fastbootd and grows system_a if needed.
SUPER = 9663676416                                   # size of super on this device
members, limit = group_members(lpdump_text)          # main_a members and group limit from lpdump-a.txt (0 = no limit)
sizes = {name: device.size(name) for name in members}   # getvar partition-size:<name>, hex without a prefix
assert sizes["system_a"] >= stock_system_size        # system_a smaller than stock means something is off
used, growth = sum(sizes.values()), max(0, image_size - sizes["system_a"])
assert used + growth <= SUPER and (limit == 0 or used + growth <= limit), "not enough space in main_a"
if growth:
    device.fb("resize-logical-partition", "system_a", str(image_size))
    assert device.size("system_a") >= image_size
```

### Running it

`install_rom.py` has three writing actions, and each writes only with a serial-bound `--confirm` value. The installer fills it in when you choose Yes in the warning dialog (Yes/No, default No).

| Action | What it does | `--confirm` |
| --- | --- | --- |
| `install` | First install. system_a, userdata format, vbmeta_a | `ERASE-USERDATA:<serial>` |
| `update` | Switch to a new build made from a base with the same signing key. Keeps userdata | `KEEP-USERDATA:<serial>` |
| `restore` | Go back to the stock system_a and the stock vbmeta_a without flags | `RESTORE-A:<serial>` |

With the device in the bootloader (step 4's `enter_fastboot.py`), run `preflight` first; it only checks and does not write.

```sh
"$PY" app/scripts/install_rom.py preflight --serial "$SERIAL" --backups "$SESSION" --release out/npay-gapps
"$PY" app/scripts/install_rom.py install --serial "$SERIAL" --backups "$SESSION" --release out/npay-gapps \
  --confirm "ERASE-USERDATA:$SERIAL"
```

Once writing starts, do not interrupt it. On an error the script stops instead of retrying. Once writing has started, the right recovery depends on the current mode and the last successful step.

### Commands the script sends

These are the commands `install_rom.py install` sends. Checking before every command that only that serial is connected, comparing values, and judging failures are done by the script.

```sh
fastboot -s "$SERIAL" reboot fastboot                    # into fastbootd
fastboot -s "$SERIAL" getvar is-userspace                 # yes
fastboot -s "$SERIAL" getvar snapshot-update-status       # none
fastboot -s "$SERIAL" getvar is-logical:system_a          # yes
fastboot -s "$SERIAL" getvar partition-size:system_a      # space calculation (for each main_a member)
fastboot -s "$SERIAL" resize-logical-partition system_a <system.img bytes>   # only when needed

fastboot -s "$SERIAL" -S 128M flash system_a out/npay-gapps/system.img
fastboot -s "$SERIAL" format:f2fs userdata                # install only. Erases all user data

fastboot -s "$SERIAL" reboot bootloader
fastboot -s "$SERIAL" getvar unlocked                     # yes; also check current-slot is a again
fastboot -s "$SERIAL" --disable-verity --disable-verification flash vbmeta_a "$SESSION/stock-vbmeta_a.bin"
fastboot -s "$SERIAL" reboot
```

`update` is the same without `format:f2fs userdata`.

### Going back to stock

`restore` re-verifies the backup, writes `stock-system_a.img` to system_a in fastbootd, and writes `stock-vbmeta_a.bin` to vbmeta_a in the bootloader **without flags**. Only these two partitions are restored; erased user data and the byte-level layout of the original super do not come back. It has never been run on the real device.

```sh
"$PY" app/scripts/install_rom.py restore --serial "$SERIAL" --backups "$SESSION" --confirm "RESTORE-A:$SERIAL"
```

### First boot and checking by hand

The installer ends once the reboot is requested; it does not verify the boot over ADB. Installation is done when the device shows the setup wizard or the home screen. The first boot can take a few minutes. fastboot's `OKAY` only means the write finished, so do look at the screen.

To check by hand, connect ADB over USB. In the stock state this board's USB-C is in host mode once Android is up, so a computer cannot see it. So the hardware switch follows USB debugging: device mode while it is on, host mode while it is off (`npay-usb`). Wireless 5555 is closed. [Source](trial-and-error.en.md#after-android-boots) A build with the default (`--adb off`) has ADB closed, so turn on USB debugging in Developer options; it stays on across reboots. On 23.2 the first connection must be approved on the device.

```sh
ADB=<serial>                               # the same value as fastboot devices
adb -s "$ADB" shell getprop ro.lineage.version
adb -s "$ADB" shell npay-hw identity       # card reader module identity, e.g. NC1-KIS 0010, NC1-KIC 0012
```

Values worth checking and what to expect:

| Value | Expected |
| --- | --- |
| `ro.lineage.version` | The value of the base you built from (e.g. `23.2-20260524-GAPPS-EXT4-GSI`) |
| `sys.boot_completed` | `1` |
| `ro.boot.slot_suffix` | `_a` |
| `ro.build.version.sdk` / `release` | `36` / `16` on 23.2, `35` / `15` on 22.2 |
| `ro.product.cpu.abi` | `arm64-v8a` |
| `init.svc.npay-reader` | `running` |
| `getenforce` | `Enforcing` |
| Google packages (GAPPS) | `pm list packages -s -e` lists `com.google.android.gms`, `com.android.vending` and `com.google.android.gsf` |

### How the build options apply on the device

init runs the three scripts rendered with the build options in step 6 when boot completes (`sys.boot_completed=1`, from `templates/boot/npay-defaults.rc`). `/system/bin/npay-adb` (ADB) and `/system/bin/npay-keyboard` (keyboard) run in turn as root (our `npay_boot` domain, `templates/boot/npay-boot.cil`) and finish, then `/system/bin/npay-defaults` runs with shell privileges. There is no separate settings file.

| Value | When | What happens |
| --- | --- | --- |
| Battery shown at 100%, not charging | Every boot | Overrides the 0% shown because there is no internal battery. The override ends at reboot, so it is reapplied each time |
| ADB `off` (default) | Every boot | Turns off USB debugging |
| ADB `always` | Every boot | Turns on Developer options and USB debugging |
| USB debugging (`--adb`) | First boot of a new build (for `first-boot` also the next one); every boot for `always` | If `NPAY_BUILD` (the build id) differs from `npay_adb_build` recorded on the device, `off` turns it off and `first-boot` turns it on. `first-boot` turns it off once on the next boot and records `npay_adb_closed`. Other boots keep what the user set in Settings. `always` turns it on at every boot |
| Rooted debugging | Every boot | Sets `/data/adbroot/enabled` by the same decision as ADB (`npay-adb` writes it as root) |
| USB-C switch | Whenever `sys.usb.config` changes | With `adb` among the USB functions, `usbsel_device` goes to device mode (1); otherwise host mode (0). Turning USB debugging on or off in Settings takes effect without a reboot (`npay-usb`) |
| Wireless ADB | Every boot | `service.adb.tcp.port` is always 0, so 5555 never opens (`npay-adb`) |
| Screen timeout | Once per set of options | Sets `screen_off_timeout` to the chosen value in ms (`never` is `2147483647`). `default` returns it to `60000` only if the current value is one this script can set |
| Keyboard | Once per set of options | Makes HeliBoard the default keyboard and disables the AOSP keyboard. Copies the settings file with the chosen layouts into the app's data |

The "set of options" is a marker joining the screen and keyboard values and a fingerprint of the keyboard settings file (`NPAY_KEYBOARD_PREFS`, which changes when the settings template does). Installing a rebuild with the same options does not reapply them, so values the user changed later stay. The build id is the same for the same inputs and compiled outputs, so reinstalling the same build does not reopen `first-boot` ADB. `install` wipes userdata, which also wipes the record, so ADB opens again. With `off` and `first-boot`, turning USB debugging on by hand lasts only until the next boot.

**Security note**: while ADB is on, anyone who plugs a cable into USB-C gets a shell **without authorization**, and with `first-boot` and `always` rooted debugging is on too, so `adb root` gives a root shell. Wireless 5555 is not opened, so there is no way in over the network. The installer asks again with a warning when you choose `always`, and if you decline it goes back to `off` and asks again. With `first-boot`, reboot once after verifying so it closes. [Connection notes](trial-and-error.en.md#after-android-boots)

### Must check

- `preflight` passes. Do not skip the hash comparison, especially for a session unpacked from a zip (the script never skips it).
- Pass the serial to every command. USB disappears and comes back every time the mode changes, so before the next command `fastboot devices` must show only that serial.
- In fastbootd, `current-slot` is `a`, `snapshot-update-status` is `none`, `is-logical:system_a` is `yes`, and `partition-size:super` is `240000000` (hex).
- `partition-size` values are hex without a prefix. Reading them as decimal gives the wrong sizes.
- The vbmeta you write is the `stock-vbmeta_a.bin` **read from this device**. Never use vbmeta from another device or another version.
- `fastboot` printing `Failed to fetch first … bytes of super partition` before writing vbmeta is harmless with this bootloader. If `OKAY` follows, it was written. The script ignores only that line when judging failure. If any other `FAILED` appears, do not go on.
- If a write fails, check the current mode (bootloader or fastbootd) and the last successful command before retrying. From fastbootd, `reboot bootloader` gets you back.
- The first boot shows the setup wizard or the home screen. fastboot's `OKAY` only means the write finished.

## Afterwards

- **Switching to a new image**: build a new image with step 6, enter the bootloader with `adb reboot bootloader` or by replugging the adapter, and run `install_rom.py update`. When moving to a base with a different signing key (for example the 20261207 build), use `install` and wipe userdata.
- **Going back to stock**: unpack the backup zip and follow "Going back to stock" in step 7.
- **Using the card reader from an app**: `"$PY" app/scripts/build_sdk.py` builds `out/sdk/npay-hardware-sdk-2.0.0.jar` and `-sources.jar` for your app. The version comes from `sdk/VERSION`, and the same input gives the same jar. Usage is in the [README's Kotlin SDK section](../README.en.md#kotlin-sdk).

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `Handshake failed` repeatedly | A `0E8D` device from an earlier attempt is still there. Leave the adapter unplugged for a moment, then plug it back in. |
| "Caught in BROM from the start" | There is no RAM Preloader. Power-cycle and start from the Preloader. |
| `Access denied`, `USBError(5)` in the BROM stage | It ran without root on macOS. Run with `sudo` or call `"$PY" -m app.cli brom_unlock ...`. |
| libfuse error on `import mtkclient` | `sys.modules["mfusepy"] = None` must come before the import. The repository scripts do this. |
| `Device disconnected` after the crash | A crash other than mode 0 was sent. Use mode 0 only, like `brom_unlock.py`. |
| `enter_fastboot.py` times out | If the terminal has booted into Android, it is not visible on USB. Replug the adapter; if the screen is off, hold the power button for 3 seconds or more. |
| Windows cannot find the Preloader or fastboot device | The WinUSB driver may not be bound to that mode. Check `work\drivers\winusb.log` and run step 1's `winusb.ps1` again. |
| `build_rom.py` stops on an unknown base | Its size or SHA-256 differs from the three bases in the step 6 table. Download the archive again. |
| `ext4img` refuses an image feature | The image uses an unsupported ext4 feature (`metadata_csum` and so on). This process only handles the bases in the table. |
| `e2fsck` missing on macOS or Linux | Install e2fsprogs and put `e2fsck` on PATH (with Homebrew, `$(brew --prefix e2fsprogs)/sbin`). |
| Not enough space in `install_rom.py` | Never happened on this device. Check that it is the same board. |
| ADB connection fails | Check that both are on the same network and the IP is right. An `off` (default) build needs USB debugging turned on by hand (it then stays on). A `first-boot` build closes ADB after one reboot. |

## Verified scope (2026-12-13)

- **Real device**: on 2026-12-08 and 09, backup, unlock, install and boot verification were completed on one terminal. It was done with the scripts from before they moved into the current `app/scripts/`, and the device steps (pre-unlock backup, unlock, install) have not been run again on the real device with the current launcher and installer.
- **macOS arm64**: the launcher (downloading Python, the Python environment, starting the window in the background, attaching the CLI to the session) works and all 148 host tests pass. The ext4img build was compared with the earlier debugfs build using the real GAPPS GSI (step 6).
- **Windows**: code only. `NpayConnect.ps1`, `winusb.ps1`, the WinUSB drivers, the Preloader USB path (READY→FASTBOOT over libusb), and calls to the Windows `.cmd` and `.bat` tools have **never been run.**
- **Linux**: not verified.
- **Build options on the device** (such as `first-boot` ADB closing on the next boot) were checked only by shell script tests on the host, not on the real device.
- Going back to stock (`restore`) has never been run on the real device.
- The code blocks in this document are trimmed excerpts of the scripts and were not run on their own. The scripts themselves are tested on the host with synthetic USER and super images, synthetic ext4 images, and a mock fastboot.
- Installing the tools by following the "Downloading by hand" commands has not been tried.
