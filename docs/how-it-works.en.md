[한국어](how-it-works.md) · English

# Putting LineageOS 23.2 on the Npay Connect: how it works and how to do it by hand

This explains how the installer's six steps (dependencies → host tests → pre-unlock backup → bootloader unlock → stock backup → ROM install) and the separate ROM build work, and how to do them by hand without the launcher. If you use the installer, the quick start in the [README](../README.en.md) is all you need.

Each step has four parts: the **principle**, the **core code** from the scripts, the **commands** to run yourself, and a **must check** list of things a person has to look at. The code blocks are trimmed excerpts of the scripts in `app/scripts/` for reading; the actual work is done by the scripts (`python app/scripts/<name>.py`). **Pass every item in a step's "must check" list before moving on to the next step.** The reasoning behind decisions and the failed attempts are in the [trial-and-error log](trial-and-error.en.md).

The build inputs are in two folders. `templates/` holds the card reader service C++ sources, SELinux policy, init configuration, post-boot default scripts and the home screen layout; some of them are Jinja templates. `sdk/` holds the Kotlin SDK, the diagnostics CLI and the hardware test app. Run every command from the program folder: `~/npay-connect` for the one-line install, or your clone of the repository.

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

Check the model on the label before you start. In later steps the scripts also stop if `fastboot getvar product` is not `s1551_public_combo`.

### Risks and responsibility

- This is a payment terminal. Do not do this to a terminal you do not own (rented, leased, or tied to a merchant contract). Afterwards the stock payment apps and services no longer work.
- Unlocking changes the device's security configuration (seccfg). The stock user data may be unreadable after unlocking.
- **Do not relock after installing.** Boot verification is off and an unsigned system is installed, so relocking will very likely leave the device unable to boot.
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
| **LK, bootloader fastboot** | The bootloader after the Preloader. It answers `fastboot` commands and reports its state through commands such as `getvar unlocked` (`is-userspace=no`). |
| **fastbootd** | fastboot running on the Android side (`is-userspace=yes`). Dynamic partitions (`system_a` and so on) can only be resized and written here. |
| **A/B slots** | Partitions come in `_a` and `_b` pairs. This device boots slot A and slot B is empty. This process only changes slot A. |
| **super, LP metadata** | Partitions such as `system_a` and `vendor_a` are not real partitions. They are logical partitions defined by LP metadata inside `super`. The metadata lists each partition as extents inside super, and this device groups the slot A partitions in the `main_a` group. |
| **GSI** | A generic system image built to boot on many devices. The kernel and vendor (hardware drivers) stay stock and only `system_a` changes. |
| **AVB, vbmeta** | The mechanism that checks at boot that each partition is exactly as signed. Booting a modified system needs the verification-disable flags in vbmeta. |
| **SELinux policy** | Android's mandatory access control. Rules (CIL) are appended to the system policy so the card reader service can reach the UART and LEDs and the boot scripts can run as root. |
| **ext4** | The format of the GSI system image. Each block group has block and inode bitmaps and an inode table. File contents are recorded as extents, names as directory entries, and SELinux labels as extended attributes (xattrs). The ROM build edits this structure directly. |

### Overall flow

```mermaid
flowchart TD
    S1[1. Dependencies<br>host only] --> S2[2. Host tests<br>host only]
    S2 --> S3[3. Pre-unlock backup<br>read only, about 80 min]
    S3 --> S4[4. Bootloader unlock<br>writes seccfg]
    S4 --> S5[5. Stock backup<br>recovery files and zip]
    S5 --> S6[6. ROM install<br>system_a, vbmeta_a, userdata<br>reboot]
    B[ROM build<br>host only, any time, separate from the steps] -.->|pick one of the builds| S6
```

| Step | Device state | Written to the device | Time |
| --- | --- | --- | --- |
| 1. Dependencies | Not needed | Nothing | 30 min to 1 h (about 5 GB of downloads) |
| 2. Host tests | Not needed | Nothing | A few minutes |
| 3. Pre-unlock backup | Preloader → BROM | Nothing | About 80 min (shorter without userdata) |
| 4. Bootloader unlock | Preloader → BROM, checked in the bootloader | seccfg | 1 min + checks |
| 5. Stock backup | Bootloader only if the serial is unknown | Nothing | 10 to 20 min |
| 6. ROM install | bootloader ↔ fastbootd | system_a, vbmeta_a, userdata (for `install`) | About 10 min + first boot |
| ROM build (separate from the steps) | Not needed | Nothing | About 5 min |

The installer runs the same order. It leaves a checkpoint in `work/run-state.json` whenever a step or a long task finishes, and the window's "Next" runs only the one step after the checkpoint. The ROM build is not an install step. Make builds at any time without the device from the window's 'ROM builds' menu or with `app.cli build`, and step 6 picks one of them (or builds one on the spot if there is none). By hand, make the image with the [ROM build](#rom-build) before step 6, and keep your own notes on how far you got.

The first time the installer opens, its start screen asks for the language and the output folder. The output folder defaults to `~/Documents/npay-connect` (environment variable `NPAY_OUTPUT_DIR`), and a folder inside the program folder cannot be chosen. Session folders (`sessions/`), stock backup zips (`backups/`) and ROM builds (`builds/`) go under it. The commands in this document use the same layout.

For a one-line install (a folder with `.npay-installed` and no `.git`), the program folder and the temp work folder are deleted when the flow is finished and the window closes (for the CLI, when the process exits). The program folder is deleted only if the stock backup zip is outside it; otherwise it is kept and you are told. The temp work folder is deleted only if it is named `npay-connect` and is not a location you picked yourself (`NPAY_TEMP` or the start screen).

## What you need

### Hardware

- The target terminal and its rated 12 V adapter. You will unplug and replug the adapter several times.
- A USB-C cable that carries data. Keep the terminal connected to the host throughout.
- A host computer. The device steps were only done on macOS arm64. Windows 10/11 x64 (native, no WSL) is partly verified and Linux is not verified ([verified scope](#verified-scope-2026-12-15)).

### Disk space

| Use | Size |
| --- | --- |
| Pre-unlock eMMC backup (session folder, `sessions/` in the output folder) | About 33 GB (smaller on disk without userdata on a disk that supports sparse files) |
| Backup zip (output folder `backups/`) | About 4 GB (most of the eMMC is zeros, so it compresses well) |
| GSI archive and extracted image (temp work folder `downloads/gsi/`) | 1 GB + 3.4 GB |
| Image workspace and result (output folder `builds/`) | About 7 GB |
| Python environment (`work/mtk-venv`) | About 1.3 GB |
| Tools and Android SDK/NDK (temp work folder `toolchain/`) | About 3 GB |

Leave **50 GB** free to be safe.

### Software versions

Tool download URLs and SHA-256 values are pinned in [`app/toolchain.lock`](../app/toolchain.lock), and Python packages in [`requirements.txt`](../requirements.txt).

| Tool | Version | Used for |
| --- | --- | --- |
| Python | 3.12.16 ([python-build-standalone](https://github.com/astral-sh/python-build-standalone) 20261211) | Launcher, all scripts |
| mtkclient | commit `f591dcffa90684ea6e6973c373dd06a8a0a5c640` | Pre-unlock backup and unlock |
| pyusb | 1.3.1 | mtkclient, the Preloader USB path on Windows |
| pyserial | 3.5 | The Preloader serial port on macOS and Linux |
| py7zr | 1.1.4 | Extracting the GSI archive (.7z) |
| Jinja2 | 3.1.6 (MarkupSafe 3.0.4) | Rendering the image files in `templates/` with the build options |
| PySide6 | 6.12.1 | Installer window |
| libusb | 1.0 | mtkclient's USB access (on Windows, the DLL shipped with mtkclient) |
| Android platform-tools | 37.0.3 | `adb`, `fastboot` |
| Eclipse Temurin JDK | 21.0.13.1+2 | kotlinc, d8, sdkmanager, keytool |
| Kotlin compiler | 2.1.21 | SDK, diagnostics CLI, test app |
| Android cmdline-tools | 13114758 | `sdkmanager` |
| Android SDK Platform | 35 (`android.jar`) | Target API |
| Android Build Tools | 36.1.0 (`d8`, `aapt2`, `zipalign`, `apksigner`) | DEX conversion, building and signing APKs, Google APK checks |
| Android NDK | r27c (27.2.12479018) | Card reader service (arm64) |
| e2fsprogs | `e2fsck` | Checking the build result (macOS, Linux) |
| C++ compiler | `c++` (llvm-mingw 20261202 on Windows) | Card codec tests |
| wdi-simple | libwdi 1.5.1 | Installing WinUSB drivers on Windows |

`app/scripts/ext4img.py` handles ext4 and py7zr handles .7z, so `debugfs` and 7-Zip are not needed.

## 1. Dependencies

### Principle

Tools do not come from the OS package manager. They are downloaded from pinned URLs, checked against their SHA-256, and unpacked in `npay-connect/toolchain/<name>/<version>/` inside the OS temp folder (`$TMPDIR` or `/tmp` on macOS and Linux, `%TEMP%` on Windows). Every computer gets the same versions, and if the OS clears the temp folder they are downloaded again.

This `npay-connect/` is called the temp work folder. Tools go in `toolchain/` and large downloads in `downloads/` (the GSI `.7z` and extracted image in `gsi/`, the HeliBoard APK in `ime/`). The location is chosen in this order:

1. The `NPAY_TEMP` environment variable
2. The folder picked on the start screen (if line 2 of `work/temp-root` is `chosen`, it is used even if empty)
3. The remembered location (`work/temp-root`, if that folder still has files)
4. The OS temp folder

The launchers (`NpayConnect.sh`, `NpayConnect.ps1`) and `app/toolchain.py` follow the same rule. Because the first location used is remembered, downloaded files keep being used even if the OS temp folder moves.

`app/toolchain.lock` has one `name version platform URL SHA256` line per entry. The platforms are `macos-arm64`, `macos-x64`, `linux-x64` and `windows-x64`. Each downloaded archive is unpacked into a temporary folder, a single top-level folder is stripped, the result is renamed into place, and the download's SHA-256 is left in `.sha256`. A tool counts as installed only with that marker.

Only things that attach to the operating system are installed separately (libusb, e2fsprogs and a C++ compiler on macOS and Linux, the WinUSB drivers on Windows). The C++ compiler on Windows (llvm-mingw) does not attach to the OS, so it is downloaded as a pinned file like the other tools.

### Preparing with the launcher

The easiest way is to run the launcher once. When it is done the installer window opens; you can close it and follow this document instead.

```sh
curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh | sh       # macOS·Linux
```

```powershell
irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 | iex           # Windows
```

This is all the launcher does.

0. When run as a one-liner, it downloads the main branch archive, unpacks it into `~/npay-connect` (`C:\npay-connect` on Windows; change it with the `NPAY_HOME` environment variable), leaves the marker file `.npay-installed`, and runs the launcher there. Running it again replaces only the code and keeps `work/` and `out/`. It stops if that folder has `.git` or unrelated files.
1. From the `python` line in `app/toolchain.lock` it downloads Python 3.12.16 for this platform, checks its SHA-256, and unpacks it into `toolchain/python/3.12.16/` in the temp work folder (it asks first).
2. With that Python it creates `work/mtk-venv` and installs `requirements.txt` (about 1.3 GB; it asks first).
3. It starts the window (GUI) in the background without a terminal. The log goes to `work/gui.log` (on Windows also `work\gui.err.log`). If the window is already open, it does not start another.

Questions are asked in the terminal (`/dev/tty`). `NPAY_YES=1` answers yes to everything, `NPAY_NO_GUI=1` stops after the Python environment, and `NPAY_LANG=ko|en` sets the language. If you cloned the repository yourself, run `./NpayConnect.sh` in that folder (on Windows, `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`). In that case step 0 is skipped and the folder is not deleted after installation.

The remaining tools are downloaded by step 1 (dependencies). You can also do this from a terminal without the window.

```sh
work/mtk-venv/bin/python -m app.cli setup     # Windows: work\mtk-venv\Scripts\python.exe -m app.cli setup
```

`setup` shows what is missing, asks about each item, and installs it. The order is tools (JDK, Kotlin, platform-tools) → Python environment → libusb → e2fsprogs → C++ compiler (llvm-mingw on Windows) → Android SDK → (Windows) WinUSB drivers.

### Downloading by hand

Without the launcher, download with the values in `app/toolchain.lock` yourself. The following is for a macOS or Linux shell. If you leave the `.sha256` marker after downloading, the installer also recognizes the tools as installed.

```sh
PLATFORM=macos-arm64          # macos-x64, linux-x64
TC="${TMPDIR:-/tmp}/npay-connect/toolchain"
mkdir -p "$TC/.downloads"
for name in python java kotlin platform-tools; do
  set -- $(awk -v n="$name" -v p="$PLATFORM" '$1 == n && $3 == p { print $2, $4, $5 }' app/toolchain.lock)
  version=$1 url=$2 sha=$3
  file="$TC/.downloads/$(basename "$url")"
  curl -fL -o "$file" "$url"
  [ "$(shasum -a 256 "$file" | cut -d' ' -f1)" = "$sha" ] || { echo "SHA-256 mismatch: $name"; break; }  # sha256sum on Linux
  tmp="$TC/$name/.tmp" && rm -rf "$tmp" && mkdir -p "$tmp"
  case $url in *.zip) unzip -q "$file" -d "$tmp" ;; *) tar -xzf "$file" -C "$tmp" ;; esac
  rm -rf "$TC/$name/$version" && mv "$tmp"/* "$TC/$name/$version" && rmdir "$tmp"   # strips one top-level folder
  echo "$sha" > "$TC/$name/$version/.sha256" && rm "$file"
done
```

These are the files and hashes downloaded on macOS arm64. For other platforms, see the line with the same name in `app/toolchain.lock`.

| Name | Version | URL (macOS arm64) | SHA-256 |
| --- | --- | --- | --- |
| python | 3.12.16 | `https://github.com/astral-sh/python-build-standalone/releases/download/20261211/cpython-3.12.16%2B20261211-aarch64-apple-darwin-install_only.tar.gz` | `d23c2f686408b109ed02e3ad3aa23cbd7dcc2da2cc98b52a7992f1b368a74d97` |
| java | 21.0.13.1+2 | `https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_aarch64_mac_hotspot_21.0.13.1_2.tar.gz` | `48067f2b7c958ed104a9d8a5749be7d25220b0a356b4d2d1bcfaab3e16ad0b14` |
| kotlin | 2.1.21 | `https://github.com/JetBrains/kotlin/releases/download/v2.1.21/kotlin-compiler-2.1.21.zip` | `1ba08a8b45da99339a0601134cc037b54cf85e9bc0edbe76dcbd27c2d684a977` |
| platform-tools | 37.0.3 | `https://dl.google.com/android/repository/platform-tools_r37.0.3-darwin.zip` | `df21339b9371fef9b19264404338dc686f59a88a1dce634b963da344909001d6` |
| cmdline-tools | 13114758 | `https://dl.google.com/android/repository/commandlinetools-mac-13114758_latest.zip` | `5673201e6f3869f418eeed3b5cb6c4be7401502bd0aae1b12a29d164d647a54e` |

The Python environment and the Android SDK are built with the downloaded tools. `sdkmanager` downloads the SDK components and asks you to accept the licenses.

```sh
"$TC/python/3.12.16/bin/python3" -m venv work/mtk-venv
work/mtk-venv/bin/python -m pip install -r requirements.txt
work/mtk-venv/bin/python -c "import mtkclient, serial, py7zr, jinja2, usb.backend.libusb1 as b; assert b.get_backend(); print('ok')"

set -- $(awk -v p="$PLATFORM" '$1 == "cmdline-tools" && $3 == p { print $4, $5 }' app/toolchain.lock)
curl -fL -o "$TC/.downloads/cmdline-tools.zip" "$1"
[ "$(shasum -a 256 "$TC/.downloads/cmdline-tools.zip" | cut -d' ' -f1)" = "$2" ] && echo "SHA-256 OK"
unzip -q "$TC/.downloads/cmdline-tools.zip" -d "$TC/.cmdline-tools"
mkdir -p "$TC/android-sdk/cmdline-tools" && mv "$TC/.cmdline-tools/cmdline-tools" "$TC/android-sdk/cmdline-tools/latest"
rm -r "$TC/.cmdline-tools" "$TC/.downloads/cmdline-tools.zip"
JAVA_HOME="$TC/java/21.0.13.1+2/Contents/Home" \
  "$TC/android-sdk/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$TC/android-sdk" \
  --install "platforms;android-35" "build-tools;36.1.0" "ndk;27.2.12479018"     # On Linux JAVA_HOME is .../21.0.13.1+2
```

If the third line does not print `ok`, libusb was not found.

### OS components (macOS, Linux)

| Component | macOS | Linux (apt) | Used for |
| --- | --- | --- | --- |
| libusb | `brew install libusb` | `apt-get install libusb-1.0-0` | USB access in steps 3 and 4 |
| e2fsprogs | `brew install e2fsprogs` | `apt-get install e2fsprogs` | The `e2fsck -fn` check in the ROM build |
| C++ compiler | `xcode-select --install` | `apt-get install g++` | The card codec tests in step 2 |

Homebrew puts `e2fsck` outside the PATH (`$(brew --prefix e2fsprogs)/sbin`). The installer and `python -m app.cli` find that folder on their own; by hand, add it to the PATH in [shell variables](#shell-variables) below.

### Windows preparation

Windows was made to run natively, without WSL. What has and has not been verified on real Windows is in [verified scope](#verified-scope-2026-12-15).

- **Launcher**: the one-line `irm … | iex`, or inside the repository `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1` (or "Run with PowerShell" in File Explorer). It does the same as on macOS and starts the window with `pythonw.exe`, without a console window. `NpayConnect.ps1` is ASCII only (Korean messages are base64), so it runs without a BOM. The Python environment is `work\mtk-venv\Scripts\python.exe`.
- **libusb**: not installed separately. The `libusb-1.0.dll` shipped in the mtkclient package is used. `brom_unlock.py` and `enter_fastboot.py` point to that DLL directly (`enter_fastboot.libusb_backend()`).
- **C++ compiler**: if there is no `c++`, step 1 downloads `llvm-mingw` from `app/toolchain.lock` ([mstorsjo/llvm-mingw](https://github.com/mstorsjo/llvm-mingw) 20261202, UCRT, x86_64, SHA-256 `89853ceeae5863c9e69b13576d0da910b586aff5b250a3a4c2951cd71b497158`, about 190 MB to download, about 750 MB unpacked) into `toolchain/llvm-mingw/20261202/` in the temp work folder. No administrator rights are needed. With its `bin\` at the front of the PATH, `c++.exe` is found, and the `libclang_rt.asan_dynamic-x86_64.dll` and `libc++.dll` that the test executables use are found in the same folder.
- **WinUSB drivers**: unlike macOS and Linux, Windows needs a driver bound to each of the terminal's USB modes before libusb and `fastboot.exe` can open the device. Step 1 downloads `wdi-simple` from `app/toolchain.lock` (libwdi 1.5.1, from [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool) at pinned commit `1e3c4e63`, SHA-256 `b5470ef391c6340999f0f627e907476c336d705f586385487629626277ea932f`, unsigned) and installs the drivers with `app/scripts/winusb.ps1`. An administrator approval (UAC) prompt appears.

| USB mode | VID:PID | Driver |
| --- | --- | --- |
| Preloader | `0E8D:2000` | WinUSB |
| BROM | `0E8D:0003` | WinUSB |
| Fastboot (bootloader) | `0E8D:201C` | WinUSB, Android device interface GUID `{F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}` |
| Fastbootd | `18D1:4EE0` | WinUSB, same GUID |

For each mode `winusb.ps1` writes an INF that includes Windows' own `winusb.inf` (with LF line endings, because libwdi cannot read CRLF). wdi-simple creates the catalog and signs it with a local certificate, which is added to "Trusted Root Certification Authorities" and "Trusted Publishers". The fastboot modes are registered with the Android device interface GUID so that Google's `fastboot.exe` can find them. Modes already in the driver store (`%WINDIR%\INF\oem*.inf`) are skipped, and the drivers can be installed in advance without the device connected. Before installing, the script checks wdi-simple's SHA-256 against `toolchain.lock` again, and it logs to `work\drivers\winusb.log`. To run it by hand:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File app\scripts\winusb.ps1 `
  -Helper "$env:TEMP\npay-connect\toolchain\wdi-simple\1.5.1-connect\wdi-simple.exe" -WorkDir work\drivers
```

macOS/Linux and Windows differ in the following.

| Item | macOS, Linux | Windows |
| --- | --- | --- |
| Privileges in the BROM step | `sudo` required on macOS | Accessed through WinUSB without administrator rights |
| Preloader → fastboot | Serial port (CDC ACM) | libusb directly on the device bound to WinUSB |
| Checking the build result | `ext4img` self-check + `e2fsck -fn` | `ext4img` self-check only (no `e2fsck`) |
| C++ compiler | Xcode Command Line Tools, `g++` | llvm-mingw downloaded by step 1 |
| NDK clang, sdkmanager, apksigner | As is | `.cmd` and `.bat` wrappers |

The commands in this document are for a macOS or Linux shell. On Windows, translate them to PowerShell and adjust the Python path and the differences above.

### Shell variables

Set these variables again every time you open a new terminal. All later commands use them.

```sh
TEMP_DIR="${NPAY_TEMP:-${TMPDIR:-/tmp}/npay-connect}"   # temp work folder
TC="$TEMP_DIR/toolchain"
DL="$TEMP_DIR/downloads"                                  # downloaded GSI and HeliBoard
OUT="${NPAY_OUTPUT_DIR:-$HOME/Documents/npay-connect}"   # output folder (sessions/, backups/, builds/)
export JAVA_HOME="$TC/java/21.0.13.1+2/Contents/Home"      # Linux: $TC/java/21.0.13.1+2
export ANDROID_HOME="$TC/android-sdk"
export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/27.2.12479018"
export PATH="$JAVA_HOME/bin:$TC/kotlin/2.1.21/bin:$TC/platform-tools/37.0.3:$ANDROID_HOME/build-tools/36.1.0:$PATH"
[ -d "$(brew --prefix e2fsprogs 2>/dev/null)/sbin" ] && export PATH="$(brew --prefix e2fsprogs)/sbin:$PATH"   # macOS
JAR="$ANDROID_HOME/platforms/android-35/android.jar"
PY=work/mtk-venv/bin/python
```

You can also call `"$PY" -m app.cli <script> [args]`. This puts the tools in the temp work folder at the front of the PATH, sets `JAVA_HOME`, and runs `app/scripts/<script>.py`. On macOS it also adds `sudo` to the device commands of `brom_unlock` (`probe`, `backup`, `unlock`). The scripts it can call are `build_rom`, `build_hwtest`, `enter_fastboot`, `brom_unlock`, `stock_backup` and `install_rom`. It does not fill in `--confirm` values or the Android SDK paths. The defaults of `build_rom.py`'s `--ndk` and `--android-jar` come from the `ANDROID_NDK_HOME` and `ANDROID_HOME` environment variables, so setting the variables above is enough.

### Scripts used in this document

| Script | What it does | Device |
| --- | --- | --- |
| `app/scripts/brom_unlock.py` | `probe`, `backup`, `check`, `unlock`. Patches mtkclient for this device and runs a command list in one DA session | Preloader, BROM (`check` needs none) |
| `app/scripts/enter_fastboot.py` | Goes from the Preloader into bootloader fastboot | Preloader |
| `app/scripts/stock_backup.py` | Makes the stock `system_a`, `lpdump-a.txt` and `device.json` from super in the USER copy | Not needed |
| `app/scripts/build_rom.py` | Renders `templates/` with the build options and builds the ROM by putting the reader service, policy, defaults, keyboard and home layout into a GSI copy | Not needed |
| `app/scripts/ext4img.py` | The ext4 editor used by `build_rom.py` | Not needed |
| `app/scripts/install_rom.py` | `plan`, `probe`, `preflight`, `install`, `update`, `restore` | bootloader, fastbootd |
| `app/scripts/build_sdk.py` | Builds the Kotlin SDK jar for apps | Not needed |
| `app/scripts/build_hwtest.py` | Builds only the hardware test app APK (for separate distribution, same key as the ROM) | Not needed |

## 2. Host tests

### Principle

Before touching the device, the repository code is tested on the host. All card data is synthetic fixtures, so no device is needed.

- **Python**: the scripts and the install flow. GPT, seccfg and LP metadata checks are tested with a synthetic USER copy, the install command order and stop conditions with a mock fastboot, `ext4img` edits with a synthetic ext4 image, and the branches of the post-boot default scripts with a fake `settings`.
- **C++**: the card reader protocol codec runs under the address and undefined behavior sanitizers.
- **Kotlin**: tests the SDK's input ranges, response parsing and error handling.

### Commands

```sh
"$PY" -m unittest discover -s tests
c++ -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined tests/protocol_test.cpp -o work/protocol-test &&
  work/protocol-test && rm work/protocol-test
kotlinc -classpath "$JAR" sdk/src/main/kotlin tests/SdkTest.kt -include-runtime -d work/sdk-test.jar &&
  java -cp "work/sdk-test.jar:$JAR" kr.npay.connect.SdkTestKt && rm work/sdk-test.jar
```

`"$PY" -m app.cli test` runs the same three. If `c++` or Kotlin is missing, it says that part was skipped.

### Must check

- All three pass. If any one fails, the repository or tools are not in the expected state; do not move on to the device steps.
- If `app.cli test` skipped C++ or Kotlin, that is not a pass. Go back to step 1 and fill in the tools.

## 3. Pre-unlock backup

### Principle

On this device, Developer options cannot be opened in the stock OS and `fastboot flashing get_unlock_ability` is 0. There is no standard unlock path and no way to read partitions over fastboot. So we drop from the Preloader to BROM, load the DA, and read the whole eMMC **before changing anything**.

mtkclient's default behavior does not work on this device. Right before running, a few mtkclient methods are swapped out; the mtkclient sources are not modified.

```
Preloader(0E8D:2000) ─crash(0)─▶ BROM(0E8D:0003) ─kamakiri─▶ security check bypass
   ─▶ dump of the Preloader left in RAM (DRAM settings) ─▶ DA stages 1 and 2 ─▶ eMMC read/write
```

- **Loading the DA directly from the Preloader is refused.** This device's Preloader reports every security setting as off but still enforces DA signatures (`DAA_SIG_VERIFY_FAILED`). So we crash down to BROM.
- **crash uses mode 0 only.** After a crash it sometimes comes back to a fresh Preloader instead of BROM (3 out of 9 times). mtkclient's default then moves on to another mode, which leaves the device disconnected. So only mode 0 is tried, up to 3 times.
- **The RAM Preloader is dumped explicitly.** BROM also reports the security settings as off, so mtkclient skips extracting the RAM Preloader and DA stage 2 hangs without DRAM settings. So the extraction is called directly and the same device's DRAM settings are passed on.
- **Being caught in BROM from the start stops it.** There is no Preloader in RAM in that state, so DRAM cannot be set up and the DA is not loaded.
- **The kernel driver is not detached in the Preloader stage.** Detaching it re-enumerates the device and the short Preloader window is missed. kamakiri in the BROM stage has to detach the kernel CDC driver on macOS, so it needs root. On Windows the WinUSB driver is bound, so there is no kernel driver to detach.
- **It starts after leftover devices are gone.** A `0E8D` device left by a failed attempt disappears only when the power is cut. While it remains, the handshake keeps failing, so the script starts only after it is gone.
- Importing mtkclient as is fails while looking for libfuse. So only the FUSE mount feature is turned off.

**Skipping userdata (`--skip-userdata`)**: most of the 31 GB USER area is userdata. With this option the last `rf ./emmc_user_full.bin` is intercepted, and only what comes before (`0 ~ userdata start`) and after (`userdata end ~ USER end`) the `userdata` found in the GPT is read. The copy is made the same size as a full copy (0x748000000), with only the userdata range left empty (it reads as zeros). Because the size and GPT match a full copy, `check`, the stock backup and the pre-install checks work unchanged. In exchange, **the stock userdata is not preserved.**

- The skipped range is written to `userdata-skipped.json` (`partition`, `offset`, `length`, `sparse`), and `check` confirms it matches the GPT's userdata entry.
- Whether sparse files work is decided by growing a 64 MiB probe file in the session folder and checking how much is actually allocated (`sparse`). APFS, ext4 and NTFS work; exFAT and FAT do not. NTFS keeps empty ranges off the disk only for files marked sparse (`FSCTL_SET_SPARSE`), so on Windows the probe file and the copy get that mark and are grown with `SetEndOfFile`. The allocated size comes from `GetCompressedFileSizeW`.
- On a disk without sparse files, the file system silently fills the grown range with zeros and looks stuck. So the tool writes zeros itself in 64 MiB chunks and prints progress every GiB. The installer's progress bar then ends at the full USER size.

### Core code

This is a trimmed `run_mtkclient` from `app/scripts/brom_unlock.py`. The parent process (`device_stage`) runs this function as a child process and writes its output both to the screen and to a log in the session folder (`<stage>-<time>.log`, with elapsed time on each line). Before starting, the parent removes the previous DA session state (`.state`) and prints "Cut and restore the device's power".

```python
# Summary of brom_unlock.py run_mtkclient — runs one mtkclient command list in one DA session.
sys.modules["mfusepy"] = None  # Turn off mtkclient's optional FUSE feature to avoid the libfuse error.
import usb.core
from mtkclient.Library.DA.mtk_da_handler import DaHandler
from mtkclient.mtk import main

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
        sys.exit(4)                                  # In BROM from the start. There is no RAM Preloader.
    for attempt in range(1, CRASH_ATTEMPTS + 1):     # CRASH_ATTEMPTS = 3
        mtk = mtk.crasher(mode=0)
        if mtk.config.is_brom:
            break
    else:
        sys.exit(2)                                  # Could not get into BROM. Do not load the DA.
    mtk = mtk.bypass_security()                      # kamakiri
    self.mtk = mtk
    preloader = self.dump_preloader_ram(write_preloader_to_file=True)
    if not preloader:
        sys.exit(3)                                  # Do not load the DA without DRAM settings.
    mtk.config.preloader = preloader
    return _configure_da(self, mtk)
DaHandler.configure_da = configure_da

# For unlock: right before writing, in the same DA session, check that the device's seccfg matches the pre-unlock copy.
if expect_seccfg:
    _handle = DaHandler.handle_da_cmds
    def handle_da_cmds(self, mtk, cmd, args):
        if cmd == "da" and getattr(args, "subcmd", None) == "seccfg":
            expected = Path(expect_seccfg).read_bytes()
            current = bytes(self.da_read_partition(partitionname="seccfg", display=False))
            if not expected or current != expected:
                sys.exit(5)                          # A different device, or the state changed. Do not write.
        return _handle(self, mtk, cmd, args)
    DaHandler.handle_da_cmds = handle_da_cmds

# For backup --skip-userdata, rf ./emmc_user_full.bin is replaced by dump_user_without_userdata (see above).

# Wait until the 0E8D device from a previous attempt is gone. On Windows, point to the libusb DLL shipped with mtkclient.
backend = libusb_backend()
while usb.core.find(idVendor=0x0E8D, backend=backend) is not None:
    time.sleep(0.2)
sys.argv = [sys.argv[0], "script", command_list]
main()
```

The final seccfg comparison is the safety check for step 4 (unlock). It can only be done right before writing, inside the same DA session, so it lives in this code. Exit codes 2 to 5 are the cases in the comments above; 6 and 7 mean that with `--skip-userdata` the GPT's userdata could not be found or the ranges before and after it could not be read.

`brom_unlock.py` passes the following command lists (`COMMANDS`) for each stage. Without a length, mtkclient tries to read boot1 and boot2 at the USER size, so `--length 0x400000` is given.

| Stage | Command list |
| --- | --- |
| `probe` | `printgpt` |
| `backup` | `printgpt`, `r seccfg ./seccfg-before.bin`, `r vbmeta_a ./stock-vbmeta_a.bin`, `rf ./emmc_boot1.bin --parttype boot1 --length 0x400000`, `rf ./emmc_boot2.bin --parttype boot2 --length 0x400000`, `rf ./emmc_user_full.bin` |
| `unlock` | `da seccfg unlock`, `r seccfg ./seccfg-after.bin` |

The backup files are checked without the device by `check_backup` below. It runs automatically when `backup` finishes, and you can run it again any time with `check`.

```python
# Summary of brom_unlock.py check_backup — checks only the backup files in the session folder, without accessing the device.
USER_SIZE, BOOT_SIZE = 0x748000000, 0x400000

def gpt_partitions(image):
    """Checks the primary GPT including CRCs and returns {name: (offset, length)} and the backup header LBA."""
    head = region(image, 0x200, 0x200)
    signature, _revision, size, crc = struct.unpack_from("<8sIII", head)
    backup_lba, = struct.unpack_from("<Q", head, 32)
    entries_lba, count, entry_size, entries_crc = struct.unpack_from("<QIII", head, 72)
    assert signature == b"EFI PART" and 92 <= size <= 0x200
    assert zlib.crc32(head[:16] + bytes(4) + head[20:size]) == crc          # header CRC
    assert entry_size == 128 and 0 < count <= 256
    entries = region(image, entries_lba * 512, count * entry_size)
    assert zlib.crc32(entries) == entries_crc                                 # entry CRC
    partitions = {}
    for i in range(0, len(entries), entry_size):
        entry = entries[i:i + entry_size]
        if any(entry[:16]):
            first, last = struct.unpack_from("<QQ", entry, 32)
            partitions[entry[56:].decode("utf-16le").rstrip("\0")] = (first * 512, (last - first + 1) * 512)
    return partitions, backup_lba

def seccfg_state(data):
    magic, version, size, lock, verity, _runtime, end = struct.unpack_from("<7I", data)
    assert (magic, version, size, end) == (0x4D4D4D4D, 4, 0x3C, 0x45454545)  # seccfg v4
    return lock, verity

def check_backup(session, expect_lock=None):
    user = session / "emmc_user_full.bin"
    for name in ("emmc_boot1.bin", "emmc_boot2.bin"):
        assert (session / name).stat().st_size == BOOT_SIZE and region(session / name, 0, 9) == b"EMMC_BOOT"
    assert user.stat().st_size == USER_SIZE
    partitions, backup_lba = gpt_partitions(user)
    assert (backup_lba + 1) * 512 == USER_SIZE and region(user, USER_SIZE - 0x200, 8) == b"EFI PART"  # backup GPT at the end
    before = (session / "seccfg-before.bin").read_bytes()
    lock, verity = seccfg_state(before)
    assert region(user, *partitions["seccfg"]) == before                      # seccfg in the copy vs. the separately read file
    vbmeta = (session / "stock-vbmeta_a.bin").read_bytes()
    assert vbmeta[:4] == b"AVB0" and region(user, *partitions["vbmeta_a"]) == vbmeta
    assert any(session.glob("preloader_*.bin"))                                # RAM Preloader from the same device
    if (session / "userdata-skipped.json").exists():                           # skipped range matches the GPT's userdata
        skipped = json.loads((session / "userdata-skipped.json").read_text())
        assert skipped["partition"] == "userdata"
        assert (skipped["offset"], skipped["length"]) == partitions["userdata"]
    if expect_lock is not None:                                                # (1, 0) right before unlock
        assert (lock, verity) == expect_lock
```

### Commands

Backups and logs collect in the session folder. Logs and dumps contain device-unique values (ME_ID, SOC_ID, eMMC CID), so do not upload them to a public repository.

```sh
SESSION="$OUT/sessions/npay-$(date +%Y%m%d-%H%M%S)"
sudo "$PY" app/scripts/brom_unlock.py probe --session "$SESSION"     # read only. Passes if 52 GPT partitions show up
sudo "$PY" app/scripts/brom_unlock.py backup --session "$SESSION"    # read only. About 80 min, runs check at the end
# to skip userdata: backup --session "$SESSION" --skip-userdata
```

macOS needs root for USB access in the BROM stage, so run with `sudo`. Without root the script stops immediately. When it finishes, it gives the files in the session folder back to the user who called `sudo`. On Windows, run without `sudo`.

Keep USB-C connected. When "Cut and restore the device's power" appears, unplug the **12 V adapter** and plug it back in. If a device from a previous attempt is still on USB, it tells you it is waiting for it to go away. mtkclient shows a progress bar and remaining time for each file. `backup` does not start if any backup file with the same name, or `userdata-skipped.json`, already exists.

Record the SHA-256 of the backup files **before unlocking**. Every later step checks against this record.

```sh
(cd "$SESSION" && shasum -a 256 seccfg-before.bin stock-vbmeta_a.bin emmc_boot1.bin \
  emmc_boot2.bin emmc_user_full.bin $( [ -f userdata-skipped.json ] && echo userdata-skipped.json ) > SHA256SUMS)   # sha256sum on Linux
"$PY" app/scripts/brom_unlock.py check --session "$SESSION"           # can be rerun any time
```

The installer computes and writes it itself in the same format (`<hash>  <file name>`). If `userdata-skipped.json` exists, it is included too.

### Must check

- `check` passes every item and seccfg is **lock state 1**. If it is already 3, the device is unlocked; skip step 4.
- A backup cannot be resumed. If it was interrupted, delete the leftover files and start over. Nothing has been written yet, so nothing is lost. The installer also offers to delete and redo an interrupted backup when it finds one.
- The log has no read errors. Slot B partitions and userdata being mostly zeros is the normal state observed on this device.
- `SHA256SUMS` was made before unlocking. A record made after unlocking is not a "hash at preservation time".
- If you used `--skip-userdata`, you accept that the stock userdata is not in this backup.

## 4. Bootloader unlock

### Principle

seccfg's lock state goes from 1 (locked) to 3 (unlocked). The DA's `seccfg unlock` command rewrites only the lock state field and the hash range after it (0xc to 0x3b). No Format All, no RPMB or efuse writes, no manual byte patching.

Before writing, `brom_unlock.py unlock` checks the following.

1. That the `--confirm` value is `UNLOCK-SECCFG` and that `seccfg-after.bin` does not exist yet.
2. It checks the step 3 backup again with `check_backup(expect_lock=(1, 0))`. The pre-unlock seccfg must be lock state 1, dm-verity state 0.
3. It passes the pre-unlock seccfg file to step 3's `run_mtkclient`, which checks right before writing, inside the same DA session, that the device's seccfg matches this file. If it differs, nothing is written.
4. After writing, it checks the re-read `seccfg-after.bin` with `check_unlocked`.

### Core code

```python
# Summary of brom_unlock.py check_unlocked
before = (session / "seccfg-before.bin").read_bytes()
after = (session / "seccfg-after.bin").read_bytes()
lock, verity = seccfg_state(after)
assert (lock, verity) == (3, 0), "Not unlocked"
assert len(after) == len(before) and after[:0xC] == before[:0xC] and after[0x3C:] == before[0x3C:], \
    "Bytes outside the lock state and hash range changed"
```

After unlocking, running `brom_unlock.py check --session "$SESSION"` does both the backup check and this check when `seccfg-after.bin` exists.

The unlock also has to be checked in the bootloader. A powered-on device shows up on USB as the Preloader only briefly, so `enter_fastboot.py` switches it to bootloader fastboot in that window. It sends `FASTBOOT` only after actually reading the `READY` the Preloader sends. It talks to the Preloader through one of two paths, depending on the OS.

| | macOS, Linux | Windows |
| --- | --- | --- |
| Finding the Preloader | The `0E8D:2000` serial port (CDC ACM) in pyserial's port list | The `0E8D:2000` device bound to WinUSB, through pyusb (libusb) |
| Exchange | Opens the port in raw mode, reads `READY`, then writes `FASTBOOT` | Claims the bulk interface, sends the CDC serial settings, reads `READY` from bulk IN, and writes `FASTBOOT` to bulk OUT |
| Verified on a device | macOS arm64 | **Not verified** |

Both paths also watch `fastboot devices` every 0.1 s. If there is more than one target, or a Preloader port and a fastboot device show up together, it stops. It is done when it reaches the bootloader (`is-userspace=no`, product `s1551_public_combo`). If it is in fastbootd (`is-userspace=yes`, product `Npay_connect`), it sends `reboot bootloader` once, and stops if the serial changes after that. Any other product stops it. The default time limit is 90 seconds (`--timeout`).

This is the core of the serial port path. The real script opens the port in a separate process with a 3-second limit each time, because on macOS the driver once hung while opening a serial port that was disappearing.

```python
# Summary of enter_fastboot.py select_fastboot (macOS, Linux)
fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
tty.setraw(fd, termios.TCSANOW)          # TCSAFLUSH would discard a READY that has already arrived.
received = b""
while select.select([fd], [], [], 2)[0]:
    chunk = os.read(fd, 64)
    if not chunk:
        break
    received = received[-4:] + chunk
    if b"READY" in received:
        os.write(fd, b"FASTBOOT")        # After this, USB re-enumerates and it becomes bootloader fastboot.
        break
os.close(fd)
```

This is the core of the Windows path. The CDC setting values follow [pigeon-brain/naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool), which switched this terminal to fastboot on Windows.

```python
# Summary of enter_fastboot.py select_fastboot_usb (Windows; the libusb DLL comes with mtkclient)
config = device.get_active_configuration()
interface = next(i for i in config if any(e.bmAttributes & 3 == 2 for e in i))   # interface with bulk endpoints
usb.util.claim_interface(device, interface.bInterfaceNumber)
bulk = [e for e in interface if e.bmAttributes & 3 == 2]
incoming = next(e for e in bulk if e.bEndpointAddress & 0x80)
outgoing = next(e for e in bulk if not e.bEndpointAddress & 0x80)
device.ctrl_transfer(0x21, 0x20, 0, 0, bytes.fromhex("00100e00000008"), timeout=1000)   # SET_LINE_CODING 921600 8N1
device.ctrl_transfer(0x21, 0x22, 2, 0, b"", timeout=1000)                               # SET_CONTROL_LINE_STATE (RTS)
received = b""
while b"READY" not in received:          # in reality it reads only within the time limit
    received = received[-4:] + bytes(incoming.read(incoming.wMaxPacketSize, timeout=250))
outgoing.write(b"FASTBOOT", timeout=1000)
```

### Commands

The script writes only with `--confirm UNLOCK-SECCFG`. The installer asks with a warning dialog (Yes/No, default No) before writing and fills in this value when you choose Yes. Once the write starts, do not interrupt it.

```sh
sudo "$PY" app/scripts/brom_unlock.py unlock --session "$SESSION" --confirm UNLOCK-SECCFG
```

When it finishes, unplug and replug the adapter and check in the bootloader.

```sh
"$PY" app/scripts/enter_fastboot.py
fastboot devices                              # only one device should show
SERIAL='serial read from fastboot devices'
"$PY" app/scripts/install_rom.py probe --serial "$SERIAL"   # product, current-slot, is-userspace, unlocked, secure
```

### Must check

- `seccfg-after.bin` is lock state 3, dm-verity state 0, and every other byte is the same as before the unlock (`check_unlocked`).
- The bootloader answers `product=s1551_public_combo`, `current-slot=a`, `is-userspace=no`, `unlocked=yes`, `secure=no`.
- **Only one device** shows in `fastboot devices`, and you pass that serial to every later command.
- On macOS the driver sometimes hangs while the Preloader port is being opened. If `enter_fastboot.py` does not respond for a long time, end it with Ctrl-C, replug the adapter, and run it again.
- Even if you skipped this step because the device was already unlocked, do `enter_fastboot.py` through `probe` to get the serial for step 5.

## 5. Stock backup

### Principle

Install and recovery use only the parts of the 31 GB copy that slot A needs. Those parts are taken from the USER copy without accessing the device.

1. Find the position of the `super` partition in the GPT (`brom_unlock.gpt_partitions`).
2. Read the LP geometry inside super (4 KiB after the start) to get the metadata size. Check the geometry checksum, that the two copies (at 4 KiB and 8 KiB) match, and that the header and tables of metadata slot 0 (slot A) are correct including checksums.
3. Parse the partition, extent, group and block device tables and concatenate the extents of `system_a`. Zero extents are filled with zeros. This is the stock `stock-system_a.img` (1,649,479,680 bytes on this device).
4. Write the same tables to `lpdump-a.txt` in AOSP `lpdump` text format. In step 6, `install_rom.py` reads the members and limit of the `main_a` group and the stock size of `system_a` from it.
5. Write the serial and product to `device.json`. `install_rom.py` writes only when this serial matches the connected device.
6. Append the SHA-256 of the three new files to `SHA256SUMS`.

Then the whole session folder is zipped into `backups/` in the output folder, read back, and checked against the hashes.

### Core code

This is a trimmed `lp_metadata` and `copy_partition` from `app/scripts/stock_backup.py`.

```python
# Summary of stock_backup.py lp_metadata — reads one LP metadata slot from super (base offset inside the USER copy).
def lp_metadata(image, base, slot):
    geometry = region(image, base + 4096, 4096)
    magic, size = struct.unpack_from("<II", geometry)
    max_size, slots, _block = struct.unpack_from("<III", geometry, 40)
    assert magic == 0x616C4467 and 52 <= size <= 4096                                       # LP geometry
    assert hashlib.sha256(geometry[:8] + bytes(32) + geometry[40:size]).digest() == geometry[8:40]
    assert region(image, base + 8192, 4096) == geometry                                     # the two copies match
    assert 0 <= slot < slots
    raw = region(image, base + 12288 + max_size * slot, max_size)
    magic, major, minor, header_size = struct.unpack_from("<IHHI", raw)
    assert magic == 0x414C5030 and major == 10 and 128 <= header_size <= 256                # LP metadata header
    tables_size, = struct.unpack_from("<I", raw, 44)
    assert hashlib.sha256(raw[:12] + bytes(32) + raw[44:header_size]).digest() == raw[12:44]  # header checksum
    tables = raw[header_size:header_size + tables_size]
    assert hashlib.sha256(tables).digest() == raw[48:80]                                     # table checksum

    def table(index, layout):
        offset, count, entry = struct.unpack_from("<III", raw, 80 + 12 * index)
        return [struct.unpack_from(layout, tables, offset + i * entry) for i in range(count)]

    extents = table(1, "<QIQI")    # (sector count, kind 0=linear 1=zero, start sector in super, block device index)
    groups = [(name(n), f, limit) for n, f, limit in table(2, "<36sIQ")]
    devices = [(first, size, name(n), f) for first, _a, _o, size, n, f in table(3, "<QIIQ36sI")]
    partitions = [(name(n), attrs, groups[g][0], extents[first:first + count])
                  for n, attrs, first, count, g in table(0, "<36sIIII")]
    return {"partitions": partitions, "groups": groups, "devices": devices, ...}

# Summary of stock_backup.py copy_partition — concatenates a logical partition's extents in order.
def copy_partition(image, base, super_size, meta, partition, target):
    extents = next(e for found, _a, _g, e in meta["partitions"] if found == partition)
    with open(image, "rb") as source, open(target, "xb") as out:     # x: never overwrite
        for sectors, kind, start, device in extents:
            remaining = sectors * 512
            if kind:                                                  # zero extent
                out.seek(remaining, 1)
                out.truncate()
                continue
            assert meta["devices"][device][2] == "super" and (start + sectors) * 512 <= super_size
            source.seek(base + start * 512)
            while remaining:
                chunk = source.read(min(remaining, 8 << 20))
                out.write(chunk)
                remaining -= len(chunk)
```

Before starting, `main` stops if any of the files it will create (`lpdump-a.txt`, `stock-system_a.img`, `device.json`) already exists, or if `SHA256SUMS` does not list all five pre-unlock backup files (`emmc_user_full.bin`, `emmc_boot1.bin`, `emmc_boot2.bin`, `seccfg-before.bin`, `stock-vbmeta_a.bin`). After creating them, it checks that the size of `stock-system_a.img` equals the stock size computed from `lpdump-a.txt`, and at the end prints the super position, the system size, and the `main_a` members and limit.

### Commands

Pass the serial read in step 4 to `--serial`.

```sh
"$PY" app/scripts/stock_backup.py --session "$SESSION" --serial "$SERIAL"
```

Zip the session folder (about 33 GB) and keep it outside the program folder. It shrinks to about 4 GB. The installer leaves out files starting with a dot, such as `.state` (mtkclient connection state) and `.DS_Store`, and packs the rest under `npay-connect-<serial>/`. It then reads the zip back, checks it against `SHA256SUMS`, and only if it matches renames it from `.part` to `backups/npay-connect-<serial>.zip`. By hand:

```sh
BACKUP_DIR="$OUT/backups" && mkdir -p "$BACKUP_DIR"
(cd "$(dirname "$SESSION")" && zip -r "$BACKUP_DIR/npay-connect-$SERIAL.zip" "$(basename "$SESSION")" -x '*/.*')
unzip -tq "$BACKUP_DIR/npay-connect-$SERIAL.zip"                               # CRCs inside the zip
unzip -p "$BACKUP_DIR/npay-connect-$SERIAL.zip" "$(basename "$SESSION")/emmc_user_full.bin" | shasum -a 256
grep emmc_user_full.bin "$SESSION/SHA256SUMS"                                   # the two hashes must match
```

When resuming from a zip, the installer takes the zip instead of a session folder and unpacks it under `sessions/` in the output folder. By hand, unpack it yourself and use the folder that contains `emmc_user_full.bin` as `SESSION`.

### Must check

- The LP geometry, header and table checksums all passed. If any one is off, the USER copy is damaged; do not recover from it.
- Every linear extent of `system_a` points to the block device `super`, and start sector + sector count is within the super size (the script checks this).
- The size of `stock-system_a.img` equals the sum of the `system_a` extents in `lpdump-a.txt` × 512 (the script checks this), and the EROFS magic `E2 E1 F5 E0` is at offset 1024.
- The serial in `device.json` matches the serial in `fastboot devices`.
- The hash of the backup zip read back matches `SHA256SUMS`. Keep another copy of the verified zip on a different disk. Do not delete the session folder until installation is finished.

## ROM build

This is not an install step but a separate task. In the installer, make builds at any time from the 'ROM builds' menu at the bottom of the window's left rail or with `app.cli build` in a terminal, and [step 6](#6-rom-install) picks one of them. If there are no builds at all, step 6 builds one on the spot and then continues the install. It runs on the host only; no device is needed.

### Principle

The starting point is the LineageOS 23.2 GSI (Android 16, raw EXT4, 20260524 release) from [MisterZtr's downloads](https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/). As a build option you can also choose the previous version 22.2 from the same source (Android 15, [20260105 release](https://github.com/MisterZtr/LineageOS_gsi/releases/tag/v2026.01.05-lineage22.2)). You choose either the Google services build (GAPPS) or the plain build (VANILLA), and the kernel and vendor stay stock. The following is added to the system image.

- **Card reader service (`npay-reader`)**: a native arm64 service. It talks to the reader module over UART and to the LEDs through sysfs. init starts it and Android apps call it over a LocalSocket.
- **SELinux rules**: a dedicated domain for the reader service with UART and LED access rules, labels for the LED sysfs nodes, and the `npay_boot` domain for the root boot scripts. They are appended to the system policy and the policy hash is recomputed. When the hash changes, init merges it with the vendor policy and recompiles at boot.
- **SDK and diagnostics**: the Kotlin SDK jar, the DEX diagnostics CLI (`npay-diag.jar`) and the shell diagnostics tool `npay-hw`.
- **Post-boot defaults**: four shell scripts in `/system/bin/` (`npay-adb`, `npay-keyboard`, `npay-defaults`, `npay-usb`). The build options go in as values at the top of the scripts ([how the build options apply on the device](#how-the-build-options-apply-on-the-device)).
- **Default home screen layout**: `/system/app/NpayLauncherLayout/NpayLauncherLayout.apk`, a code-free APK that holds only the layout XML from `templates/launcher`. The launcher (Trebuchet) reads `partner_default_layout` from a system app that receives `PARTNER_CUSTOMIZATION`, but only when there is no layout yet (new install, factory reset, cleared launcher data). A device that already has a layout keeps it even after `update`.
- **Keyboard (optional)**: the base's AOSP keyboard has no Korean layout. So HeliBoard 4.2 (GPL-3.0) is added as a system app, together with a settings file that enables the layouts for the chosen languages.
- **Hardware test app (optional)**: if included, the APK is only placed as a file, and after boot `npay-defaults` installs it as a regular app. Its source is three Kotlin files in `sdk/src/hwtest`: `Ui.kt` holds the color tokens and line icons, `MainActivity.kt` the first screen, item check, finished and results screens and the stored verdicts (passed/failed/skipped, SharedPreferences), and `Checks.kt` how each item is judged. The flow inside the app is in the [general guide](general-guides.en.md#using-the-hardware-test-app).
- **build.prop**: changes the default language (`ro.product.locale`) and, if initial setup is skipped, adds a default time zone (`persist.sys.timezone=Asia/Seoul`). If the base put the builder's ADB public key in `/adb_keys`, it is emptied.

The image is not mounted; it is edited directly with `app/scripts/ext4img.py`. So the same code builds on macOS, Linux and Windows without host root or WSL. Changing the contents invalidates the existing signature (AVB footer), so it is removed and the image is cut to the EXT4 size. Boot verification is turned off at install time with the vbmeta flags.

### Build options

| Option (`build_rom.py` argument) | Values | Default | What it does |
| --- | --- | --- | --- |
| `--lineage` | `23.2`, `22.2` | Follows the base | LineageOS version. 23.2 is Android 16 (API 36) and 22.2 is Android 15 (API 35). It only checks that the base is that version and stops if not. The installer asks with 23.2 as the default and downloads only the release for the chosen version |
| `--play` | `include`, `exclude` | Follows the base | Include Play services (GAPPS) or leave them out (VANILLA). It only checks that the base really is that build and stops if not |
| `--keyboard-languages` | Comma-separated list (107 codes in `app/scripts/keyboard_languages.json`) | `ko,en-US` | Layouts to enable in HeliBoard. The first is the one used first. The keyboard is added only with `--ime-apk` |
| `--screen-timeout` | `default`, `1m`, `10m`, `15m`, `30m`, `1h`, `6h`, `never` | `never` | Screen timeout. `default` is the Android default (1 minute) and `never` never turns the screen off |
| `--adb` | `off`, `first-boot`, `always` | `off` | On the first boot of a new build, turn USB debugging off, on for the first boot only, or always on |
| `--hw-test` | `exclude`, `include` | `exclude` | Hardware test app (audio, wireless, LTE, sensors, camera, screen, touch, card reader). If included, it is placed as a file at `/system/etc/npay-hwtest/NpayHwTest.apk`, and after boot `npay-defaults` installs it as a regular app with `pm install -r -g` once per build. The user can uninstall it, and once uninstalled it is not reinstalled until the next build |
| `--system-language` | `ko-KR`, `en-US` | `ko-KR` | The image's default language (`ro.product.locale`). No effect on a device where the user has already chosen a language (`update`) |
| `--setup` | `normal`, `skip` | `normal` | With `skip`, on the first start after install or reset, the setup wizards (Google, LineageOS) are marked complete and disabled once, so the home screen comes up without a network or account. App error reporting, always-on Wi-Fi and Bluetooth scanning, backup, LineageOS statistics and Play Protect app scanning are turned off, and Google usage and diagnostics and location accuracy, which the wizard would have asked consent for, stay unconsented. The default time zone is Asia/Seoul. The user can turn these back on in Settings later |

Values that differ by version are in `Reference` (`REFERENCES`) in `build_rom.py`.

| Value | 23.2 | 22.2 |
| --- | --- | --- |
| SELinux mapping (`/system/etc/selinux/mapping/`) | `202504.cil` | `202404.cil` |
| File with `ro.lineage.version` | `/system/product/etc/build.prop` | `/system/build.prop` |
| `ro.build.version.sdk` / `release` | `36` / `16` | `35` / `15` |
| `ro.adb.secure` | `1` (approve on the device at first connection) | `0` |

22.2 and 23.2 have different platform signing keys. When changing versions, use `install` (formats userdata), not `update`, which keeps userdata. `install_rom.py` stops an `update` whose version differs from the install record in the session folder (`installed.json`), and the installer asks for the mode again before that. Without a record it only warns ([step 6](#6-rom-install)).

The test app and home layout APK are signed with `--hw-test-keystore` (default `work/keys/npay-hwtest.p12`, password in the `.pass` file next to it). If it does not exist, the first build creates it with `keytool` and later builds reuse it. A separately distributed test app (`app/scripts/build_hwtest.py --out <file>.apk`, key with `--keystore`) must be signed with the same key so it and the app in the ROM can update each other. If you lose the key, you cannot update the same package, so keep a copy elsewhere.

The keyboard language codes were made by taking, for each locale, the first subtype (that language's default layout) in `app/src/main/res/xml/method.xml` at the HeliBoard v4.2 tag. The list starts with Korean (`ko`) and English (US, `en-US`), and the rest are sorted by English name.

The remaining arguments are the locations of inputs and tools: `--base` (base image), `--out` (result folder; stops if it already exists), `--ndk` (default `$ANDROID_NDK_HOME`), `--android-jar` (default `$ANDROID_HOME/platforms/android-35/android.jar`), `--d8`, `--kotlinc` and `--ime-apk` (HeliBoard APK). `aapt2`, `zipalign` and `apksigner` are looked up next to `d8`.

### Getting the inputs

`build_rom.py` accepts five bases, pinned by size and SHA-256 (`REFERENCES`).

| Base (`variant`) | Extracted image bytes | Extracted image SHA-256 | `ro.lineage.version` |
| --- | ---: | --- | --- |
| 23.2 GAPPS 20260524 (`gapps-23.2`) | 3,446,353,920 | `321ff2fc3a498109bec94a38b515f3c709cc1534320c897cddb587f6aa4303d4` | `23.2-20260524-GAPPS-EXT4-GSI` |
| 23.2 VANILLA 20260524 (`vanilla-23.2`) | 2,733,260,800 | `7b9ba62e8b48b6e40432be949ae0858a8971175c79502550e74691222d3889ff` | `23.2-20260524-VANILLA-EXT4-GSI` |
| 22.2 GAPPS 20260105 (`gapps`, previous version) | 3,340,144,640 | `cd3599e056ba82bc19379fbca7e81ee572589e0dd81b75092c1fee1691a077b7` | `22.2-20260105-GAPPS-EXT4-GSI` |
| 22.2 VANILLA 20260105 (`vanilla`, previous version) | 2,623,557,632 | `ad4d00d5b865c35964033c7ac8aafe74c67a1921b7fcd3f9491df643ac17fd8f` | `22.2-20260105-VANILLA-EXT4-GSI` |
| 22.2 GAPPS 20261207 (`gapps-20261207`, [ods-releases](https://github.com/ods-releases/arm64/releases/tag/lineage-22.2-20261207-UNOFFICIAL-arm64-gsi)) | 3,353,640,960 | `a442bdfd5a8b71bd6cf12b404791d9bf517afaf2228126f8563a3aa0f71bd3b5` | `22.2-20261207-UNOFFICIAL-gsi_arm64` |

The bases installed on a real device are 23.2 GAPPS 20260524 and 22.2 GAPPS 20260105. The 22.2 20261207 release was only built into an image. It has a different signing key, so installing it requires wiping userdata ([trial-and-error log](trial-and-error.en.md#looking-for-a-newer-security-patch)). The installer only downloads the 20260524 and 20260105 releases of 23.2 and 22.2.

```sh
mkdir -p "$DL/gsi" "$DL/ime"
curl -fL -o "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.7z" \
  "https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/Android%2016/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.7z/download"
"$PY" -m py7zr x "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.7z" "$DL/gsi"
shasum -a 256 "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.img"
# 321ff2fc3a498109bec94a38b515f3c709cc1534320c897cddb587f6aa4303d4
curl -fL -o "$DL/ime/HeliBoard_4.2-release.apk" \
  https://github.com/Helium314/HeliBoard/releases/download/v4.2/HeliBoard_4.2-release.apk
shasum -a 256 "$DL/ime/HeliBoard_4.2-release.apk"
# 69b2b2fb349934371b1ed2d3569541cc0bda987f8aaf5eb5f5b157961f76de86
```

For the VANILLA build, replace `GAPPS` with `VANILLA` in the URL and file name. For 22.2 the folder is `Android%2015` and the name is `LineageOS-22.2-20260105-GAPPS-EXT4-GSI` (22.2 GAPPS archive SHA-256 `cf4992731f0fbb2a3d09fffeb16ed4f16ad8c023b38427cdc12a0818bc55c7c4`). The hashes of the 23.2 archive and the VANILLA archives were not recorded. `build_rom.py` checks the extracted image against the size and hash in the table above.

### How the ext4 image is edited

`ext4img.py` is a small ext4 editor that does only what the build needs: reading files, listing directories, replacing file contents and creating files, creating directories, and setting permissions and SELinux labels.

**Features are checked on open.** It reads the magic `0xEF53` and the feature flags from the superblock (offset 1024) and accepts only known features.

| Kind | Accepted features |
| --- | --- |
| compat | `has_journal`, `ext_attr`, `resize_inode`, `dir_index`, `sparse_super2` |
| incompat | `filetype`, `extent`, `64bit`, `flex_bg` |
| ro_compat | `sparse_super`, `large_file`, `huge_file`, `gdt_csum`, `dir_nlink`, `extra_isize` |

If any other feature is present, it does not open the image. For example, `metadata_csum`, a pending journal recovery (`needs_recovery`) or `inline_data` is refused. The supported range matches the base GSIs (22.2 and 23.2 EXT4). On open it also verifies each group descriptor's checksum.

**Paths are followed from the root inode (2).** In the blocks a directory's extents point to, it reads directory entries (inode number, record length, name length, file type, name) one by one to find a name. File contents are read by following the extent tree (magic `0xF30A`) in the inode's `i_block`. Uninitialized extents (length above 32,768) read as zeros. Paths inside the image must start with `/`, and a path containing `\` is refused (this keeps a Windows path from going in as a single name).

**What changes when a new file is written:**

1. **Inode bitmap**: it looks for a free inode starting in the parent directory's block group (skipping the reserved numbers before `first_ino`). It sets the bit and updates the group descriptor's free inode count, directory count and unused inode table count (`itable_unused`), and the superblock's free inode count. It never allocates in uninitialized (UNINIT) groups.
2. **Block bitmap**: it finds free block runs and takes a single run if it can. It sets the bits and lowers the free block counts in the group descriptor and superblock. Freeing does the opposite. Setting a bit that is already set stops it.
3. **Inode**: it writes the mode (type and permissions), owner 0/0, link count, size and `i_blocks` (in 512-byte units). Timestamps (atime, ctime, mtime, the extra timestamps and crtime) are inherited from the parent directory, so the same input produces the same image.
4. **Extents**: the allocated runs are written as extents (up to 32,768 blocks each). Up to 4 go straight into the inode's `i_block`; beyond that, one more index block is allocated and a depth-1 tree is built.
5. **In-inode xattr**: the SELinux label goes into the extended attribute area inside the inode (after 128 + `i_extra_isize`, magic `0xEA020000`) as `security.selinux` (name index 6, name `selinux`). The entry hash is left at 0, like the base (e2fsdroid) and debugfs, and e2fsck accepts 0. Inodes that use an external xattr block are not edited.
6. **Directory entry**: it splits the slack of an existing entry in the parent directory's blocks to fit the new entry. If there is no room, it appends another block. It does not write to htree-indexed directories.

Replacing contents (`replace`) is done only for regular files with a single link. It keeps the same inode, frees the old blocks and writes the contents into new ones. Creating a directory writes a block with the `.` and `..` entries and raises the parent's link count by one.

**On save** it writes the changed inodes, bitmaps, group descriptors and the primary superblock. For the groups it touched it recomputes the descriptor checksum (`gdt_csum` CRC16: initial value `0xFFFF`, over the filesystem UUID, the group number (32-bit LE), and the descriptor without its checksum field, in that order). Like the kernel, it does not update the backup superblocks and backup descriptors.

**Finally it runs a self-check** (`check`): for every group, the free block and inode counts counted from the bitmaps must match the descriptor, the descriptor totals must match the superblock, and the descriptor checksums must be correct. After that, on macOS and Linux the result is only produced if `e2fsck -fn` also passes. Windows has no `e2fsck`, so only the self-check runs.

### Templates

Files put into the image that carry build options or repeated values are Jinja templates (`.j2`) in `templates/`. `build_rom.py`'s `render` renders them with Jinja2, and using a variable the template does not get stops the build (`StrictUndefined`).

| Template | Path in the image | Values filled in |
| --- | --- | --- |
| `reader/npay-reader.rc.j2` | `/system/etc/init/npay-reader.rc` | `brightness` permission lines for the 6 LEDs (`build_rom.LEDS`: MSR and IC zones × red, green, blue) |
| `reader/reader.cil.j2` | Appended to the end of `plat_sepolicy.cil` | `brightness` and `max_brightness` sysfs labels (`genfscon`) for the same 6 LEDs |
| `ir/npay-ir.rc.j2` | `/system/etc/init/npay-ir.rc` | `brightness` permission lines for the IR LED (`build_rom.IR_LED`) |
| `ir/ir.cil.j2` | Appended to the end of `plat_sepolicy.cil` | `brightness` sysfs label (`genfscon`) for the same IR LED |
| `boot/npay-adb.j2` | `/system/bin/npay-adb` | `NPAY_BUILD`, `NPAY_ADB` |
| `boot/npay-keyboard.j2` | `/system/bin/npay-keyboard` | `NPAY_SCREEN_TIMEOUT`, `NPAY_KEYBOARD`, `NPAY_KEYBOARD_PREFS` |
| `boot/npay-defaults.j2` | `/system/bin/npay-defaults` | All of the above plus `NPAY_SETUP`, the test app option and path, and the list of screen timeout values this script can set |
| `boot/npay-usb.j2` | `/system/bin/npay-usb` | None (USB-C switch) |
| `keyboard/keyboard-preferences.xml.j2` | `/system/etc/npay-keyboard-preferences.xml` | The layout used first (`selected_subtype`) and the layouts to enable (`enabled_subtypes`) |

Some files are used as is, without templating: the C++ sources (`service.cpp`, `reader.cpp`, `reader.hpp`, `protocol.hpp` in `reader/`, and `service.cpp`, `ir.hpp` in `ir/`), `tools/npay-hw`, `boot/npay-defaults.rc` (init services), `reader/file_contexts` and `ir/file_contexts` (appended to the end of `plat_file_contexts`) and `boot/npay-boot.cil` (appended to the end of `plat_sepolicy.cil`). The boot scripts share the partials `boot/_options.j2` (build option header), `boot/_adb_on.j2` (what to do with USB debugging on this boot) and `boot/_signature.j2` (the mark that a set of options was applied). Partials whose names start with `_` are not put into the image on their own. `launcher/` holds the inputs for the default home layout APK (`AndroidManifest.xml`, `res/xml/partner_default_layout.xml`).

The **build id** is the first 16 characters of a SHA-256 over the following (`compute_build_id`). The same inputs and options give the same value. The device treats the first boot on which this value changes as the first boot of a new build.

- The base image hash and the build options
- The hash of every file in `templates/`
- The HeliBoard APK hash (if included)
- The hashes of the compiled outputs (`npay-reader`, `npay-hardware-sdk.jar`, `npay-diag.jar`)
- The test app APK hash (if included) and the home layout APK hash

### Core code

This is a trimmed `build` from `app/scripts/build_rom.py` and the functions it calls.

```python
# Summary of build_rom.py build
def build(args, stage, tmp):
    image = stage / "system.img"
    variant, base_sha = copy_base(args.base, image)   # after copying, identify the REFERENCES base by size and SHA-256
    options = build_options(args, variant)            # stops if --play or --lineage differs from the base
    fs_size = strip_avb_footer(image)                 # strip_avb_footer below
    compile_hardware(stage, args, tmp)                # npay-reader, npay-ir, npay-hardware-sdk.jar, npay-diag.jar
    hwtest = build_hwtest(stage, args, tmp) if args.hw_test == "include" else None
    layout = build_launcher_layout(stage, args, tmp)  # npay-launcher-layout.apk
    build_id = compute_build_id(base_sha, options, args, stage, hwtest, layout)
    embedded, extra = edit_image(image, args, variant, stage, tmp, options, build_id, hwtest, layout)
    check_filesystem(image)                           # e2fsck -fn (self-check only on Windows)
    # manifest.json: profile, variant, base_sha256, system_sha256, system_bytes(=fs_size),
    # embedded_sha256 (per inserted file), options, build_id, (if present) google_packages, keyboard, hw_test, launcher_layout

def strip_avb_footer(image):
    fs_size = checked_ext4_size(image)                # block count × block size from the superblock
    with image.open("r+b") as f:
        f.seek(-64, 2)
        magic, major, _, original = struct.unpack(">4sIIQ", f.read(20))
        assert (magic, major, original) == (b"AVBf", 1, fs_size), "Not the expected AVB footer"
        f.truncate(fs_size)
    return fs_size

class ImageWriter:
    def put(self, path, data, mode=0o644, label="system_file", replace=False):
        context = f"u:object_r:{label}:s0".encode() + b"\0"
        self.fs.write(path, data, mode, context, replace)
        self.fs.flush()
        st = self.fs.stat(path)                       # read back and check type, mode, owner, label and contents.
        assert (st["type"], st["mode"], st["uid"], st["gid"], st["context"]) == ("regular", mode, 0, 0, context)
        assert self.fs.read(path) == data
        self.embedded[path] = hashlib.sha256(data).hexdigest()

def add_selinux_policy(w, ref):
    original = fs.read(SELINUX + "plat_sepolicy.cil")
    mapping = fs.read(SELINUX + f"mapping/{ref.mapping}.cil")          # 202504 for 23.2, 202404 for 22.2
    hash_path = SELINUX + "plat_sepolicy_and_mapping.sha256"
    assert hashlib.sha256(original + mapping).hexdigest() == fs.read(hash_path).decode().strip()
    rules = render("reader/reader.cil.j2", leds=LEDS) + "\n" + render("ir/ir.cil.j2", led=IR_LED)
    policy = original + b"\n" + rules.encode() + b"\n" + (TEMPLATES / "boot/npay-boot.cil").read_bytes()
    w.put(SELINUX + "plat_file_contexts", fs.read(SELINUX + "plat_file_contexts") + b"\n"
          + (TEMPLATES / "reader/file_contexts").read_bytes() + (TEMPLATES / "ir/file_contexts").read_bytes(),
          replace=True)
    w.put(SELINUX + "plat_sepolicy.cil", policy, replace=True)
    w.put(hash_path, (hashlib.sha256(policy + mapping).hexdigest() + "\n").encode(), replace=True)

def add_reader_and_defaults(w, stage, options, build_id):
    w.put("/system/bin/npay-reader", (stage / "npay-reader").read_bytes(), 0o755, "npay_reader_exec")
    w.put("/system/etc/init/npay-reader.rc", render("reader/npay-reader.rc.j2", leds=LEDS).encode())
    w.put("/system/bin/npay-ir", (stage / "npay-ir").read_bytes(), 0o755, "npay_ir_exec")
    w.put("/system/etc/init/npay-ir.rc", render("ir/npay-ir.rc.j2", led=IR_LED).encode())
    w.put("/system/etc/npay-hardware-sdk.jar", (stage / "npay-hardware-sdk.jar").read_bytes())
    w.put("/system/framework/npay-diag.jar", (stage / "npay-diag.jar").read_bytes())
    w.put("/system/bin/npay-hw", (TEMPLATES / "tools/npay-hw").read_bytes(), 0o755)
    for path, data in defaults_scripts(options, build_id).items():     # npay-adb, npay-keyboard, npay-defaults, npay-usb
        w.put(path, data, 0o755)
    w.put("/system/etc/init/npay-defaults.rc", (TEMPLATES / "boot/npay-defaults.rc").read_bytes())

# After this, edit_image does the following in order.
# - add_keyboard: check the HeliBoard APK hash, create /system/app/HeliBoard{,/lib,/lib/arm64}, the APK and
#   lib/arm64-v8a/*.so (system apps have no install step, so they go right next to the APK), the rendered keyboard settings file
# - add_hwtest: /system/etc/npay-hwtest/NpayHwTest.apk
# - /system/app/NpayLauncherLayout/NpayLauncherLayout.apk
# - patch_system_props: check ro.lineage.version in ref.version_prop, edit /system/build.prop (0600),
#   empty /adb_keys if it is a regular file
# - for the GAPPS build, check_google_apps: check skip_mount.cfg, extract the three Google APKs, read their package names with aapt2
#   and compare them with the privapp-permissions-google-*.xml list
# - fs.check(): self-check of bitmaps, free counts and descriptor checksums
```

The build options go in as values at the top of the boot scripts. Below is the header of `npay-defaults` rendered with the default options (comment lines removed). `NPAY_SCREEN_TIMEOUT` is in milliseconds, and with `--screen-timeout default` it is `default`.

```sh
NPAY_BUILD=<16-character build id>
NPAY_ADB=off
NPAY_SCREEN_TIMEOUT=2147483647
NPAY_KEYBOARD=ko,en-US
NPAY_KEYBOARD_PREFS=<first 12 characters of the keyboard settings file SHA-256>
NPAY_SETUP=normal
```

### Commands

`build_rom.py` does everything from compiling to checking the image. The compile stage runs the following commands (for reference).

```sh
# compile_hardware
"$ANDROID_NDK_HOME"/toolchains/llvm/prebuilt/*/bin/aarch64-linux-android35-clang++ \
  -std=c++17 -O2 -fstack-protector-strong -Wall -Wextra -Werror -static-libstdc++ -fPIE -pie \
  -Wl,-z,relro,-z,now,-z,max-page-size=16384 -s templates/reader/service.cpp templates/reader/reader.cpp -o <stage>/npay-reader
"$ANDROID_NDK_HOME"/toolchains/llvm/prebuilt/*/bin/aarch64-linux-android35-clang++ <same flags as above> \
  templates/ir/service.cpp -lcamera2ndk -llog -o <stage>/npay-ir
kotlinc -jvm-target 1.8 -classpath "$JAR" sdk/src/main/kotlin -d <stage>/npay-hardware-sdk.jar
kotlinc -jvm-target 1.8 @<tmp>/diag.classpath.args sdk/src/cli/kotlin \
  -include-runtime -no-reflect -d <tmp>/cli-runtime.jar          # classpath: android.jar + SDK jar
d8 --release --min-api 35 --lib "$JAR" --output <stage>/npay-diag.jar <stage>/npay-hardware-sdk.jar <tmp>/cli-runtime.jar

# build_launcher_layout (build_hwtest works the same way: kotlinc → d8 → aapt2 link → add classes.dex → zipalign → apksigner)
aapt2 compile --dir templates/launcher/res -o <tmp>/launcher-res.zip
aapt2 link -o <tmp>/launcher-base.apk -I "$JAR" --manifest templates/launcher/AndroidManifest.xml \
  --min-sdk-version 35 --target-sdk-version 35 <tmp>/launcher-res.zip
zipalign -f 4 <tmp>/launcher-base.apk <tmp>/launcher-aligned.apk
apksigner sign --v4-signing-enabled false --ks work/keys/npay-hwtest.p12 --ks-pass file:work/keys/npay-hwtest.p12.pass \
  --ks-key-alias npay-hwtest --out <stage>/npay-launcher-layout.apk <tmp>/launcher-aligned.apk
apksigner verify <stage>/npay-launcher-layout.apk
```

The kotlinc classpath is passed in an argument file because Windows' `kotlinc.bat` splits the classpath at `;`.

The build command below spells out the options with their default values. The result goes to the same place as with the installer (`builds/` in the output folder).

```sh
"$PY" app/scripts/build_rom.py \
  --base "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.img" --out "$OUT/builds/npay-gapps" \
  --ndk "$ANDROID_NDK_HOME" --android-jar "$JAR" --d8 d8 --kotlinc kotlinc \
  --ime-apk "$DL/ime/HeliBoard_4.2-release.apk" \
  --lineage 23.2 --play include --keyboard-languages ko,en-US --screen-timeout never --adb off \
  --hw-test exclude --system-language ko-KR --setup normal
RELEASE="$OUT/builds/npay-gapps"
rm "$DL/gsi/LineageOS-23.2-20260524-GAPPS-EXT4-GSI.img"   # the extracted base can be deleted
```

The script builds in a temporary folder next to the result folder and renames it only when everything is done. The result folder contains these files.

- `system.img`, `manifest.json`
- `npay-reader`, `npay-hardware-sdk.jar`, `npay-diag.jar`, `npay-launcher-layout.apk`
- `npay-hwtest.apk` (with `--hw-test include`)

In step 6, `install_rom.py` checks the image again with `manifest.json`. The installer asks for a build name and creates it in `builds/<name>`. The default is `npay-gapps` for 23.2 (`npay-vanilla` without Play), and for 22.2 the same with `-22.2` appended: `npay-gapps-22.2` or `npay-vanilla-22.2`. If the name already exists, a timestamp is appended. Step 6 asks which build to install, offering one option per existing build plus 'Build a new one…' at the end (the default is the build used last). If there are no builds at all, it asks `There are no builds. Make one now?`, and choosing 'Build' builds one on the spot and continues the install.

### Must check

- The SHA-256 of the base archive whose hash is recorded and of the HeliBoard APK match the values above. `build_rom.py` checks the extracted image by size and hash and stops on an unknown image. Other bases have a different policy structure and signing key, so this process cannot be used as is.
- The finished image has that base's `ro.lineage.version` (`/system/product/etc/build.prop` for 23.2, `/system/build.prop` for 22.2; the script checks this).
- The GAPPS build keeps product and system_ext inside system. `/system/system_ext/etc/init/config/skip_mount.cfg` must list `/product` and `/system_ext` so the stock partitions do not hide these directories (the script checks this).
- For each inserted file, the script reads back and checks the mode, owner `0`/`0`, the `security.selinux` label and the contents. In particular `/system/bin/npay-reader` is `0755`, `npay_reader_exec`, and `/system/build.prop` is `0600` like the original.
- On macOS and Linux, `e2fsck -fn` finishes without errors. If `e2fsck` is missing, the build stops on macOS and Linux.
- The resulting `system.img` is exactly the base's EXT4 size (regardless of options): 3,391,889,408 bytes from the 23.2 GAPPS 20260524 base and 3,287,355,392 bytes from the 22.2 GAPPS 20260105 base. ext4img inherits timestamps from the parent, so the same inputs, options and signing key give the same image hash. Compare with `system_sha256` in `manifest.json`.
- There is not much free space left in the image. With the keyboard added to the 22.2 GAPPS base, 2,176 blocks (about 8.5 MB) and 71 inodes were left. The free space of the 23.2 base was not recorded. Adding larger files would need a separate step that grows the image.

## 6. ROM install

### Principle

`install_rom.py` has six actions: `plan` (prints the order), `probe` (reads bootloader values), `preflight` (checks without writing), and `install`, `update` and `restore`, which write to the device.

| Order | What happens | Why |
| --- | --- | --- |
| 1. Check state | Read the product, slot and unlock state in the bootloader (`Device.bootloader`). | Never write to a different or locked device. |
| 2. Check backups | Compare the 8 backup files in the session with `SHA256SUMS`, and check the serial in `device.json`, the vbmeta header, `lpdump-a.txt` and the stock system size (`verify_backups`). | Never use a broken backup or another device's backup. |
| 3. Check image | For `install` and `update`, compare the image's EXT4 size with the size, hash, base and profile in `manifest.json` (`release_image`). `restore` uses the stock `stock-system_a.img`. | Never write the wrong image. |
| 4. Pre-write checks | Check that the stock vbmeta fits in the bootloader's `vbmeta_a` size, and that the `--confirm` value matches the action and serial. `preflight` ends here. | Never write without consent or to a different terminal. |
| 5. fastbootd | Enter with `reboot fastboot` and check the same serial, slot a, snapshot `none`, that `system_a` is a logical raw partition, and the super size (`Device.logical`). | Logical partitions (system_a) can only be resized and written in fastbootd. |
| 6. Space | Read the current sizes of the `main_a` members from the device, add them up, and grow system_a enough for the new image. | The new image is about 1.6 GB larger than stock. Going past the group limit makes the write fail. |
| 7. Write | Write system_a and, for `install`, format userdata as F2FS. | The stock userdata does not fit the new system. If the write fails, nothing is formatted. |
| 8. vbmeta | Go back to the bootloader, read the state again, and write **this device's stock vbmeta_a** with the verification-disable flags. `restore` writes it without the flags. | Lets the unsigned system boot. |
| 9. Reboot | `fastboot reboot` | A person checks the first boot on the screen. |

**Backup check details**: the pre-unlock USER original (`emmc_user_full.bin`, 31 GB) is not used in step 6, so only its size is checked. Its hash was checked in step 3 (when `SHA256SUMS` was written) and step 5 (when the zip was read back and compared). The other 7 files are hash-checked. For files that pass, the size, modification time and inode are kept in the session's `.verified-sha256.json`, and if all three are unchanged the file is not read again next time. A disk error that changes the contents while keeping these three is not caught by this record.

### Core code

This is a trimmed `flash` from `app/scripts/install_rom.py`. `main` calls it after `Device.bootloader`, `verify_backups` and `release_image`.

```python
# Summary of install_rom.py flash
PRODUCT, SUPER = "s1551_public_combo", 9663676416

def flash(device, action, image, folder, identity, group, confirm):
    device.bootloader(identity["product"])       # is-userspace=no, current-slot=a, unlocked=yes, secure=no, product
    vbmeta = folder / "stock-vbmeta_a.bin"
    assert vbmeta.stat().st_size <= device.size("vbmeta_a")
    if action == "preflight":
        return
    expected = {"install": "ERASE-USERDATA:", "restore": "RESTORE-A:", "update": "KEEP-USERDATA:"}[action] + device.serial
    assert confirm == expected
    device.switch("fastboot")                    # reboot fastboot, is-userspace=yes and current-slot=a within 45 s
    device.logical()                             # snapshot-update-status=none, is-logical:system_a=yes,
                                                 # partition-type:system_a=raw, partition-size:super == SUPER
    members, limit = group                       # main_a members and group limit from lpdump-a.txt (0 = no limit)
    sizes = {name: device.size(name) for name in members}   # getvar partition-size:<name>, hex without a prefix
    size = image.stat().st_size
    assert sizes["system_a"] >= (folder / "stock-system_a.img").stat().st_size   # smaller than stock means something is off
    used, growth = sum(sizes.values()), max(0, size - sizes["system_a"])
    assert used + growth <= SUPER and (limit == 0 or used + growth <= limit), "Insufficient main_a space"
    if growth:
        device.fb("resize-logical-partition", "system_a", str(size), timeout=90)
        assert device.size("system_a") >= size
    device.fb("-S", "128M", "flash", "system_a", str(image), timeout=900, stream=True)
    if action == "install":
        device.fb("format:f2fs", "userdata", timeout=300)
    device.switch("bootloader")
    device.bootloader(identity["product"])
    flags = [] if action == "restore" else ["--disable-verity", "--disable-verification"]
    device.fb(*flags, "flash", "vbmeta_a", str(vbmeta), timeout=90)
    device.fb("reboot", timeout=60)
```

Before every command, `Device.fb` checks that `fastboot devices` shows exactly that one serial. It stops if the output contains `FAILED`, `fastboot: error:` or `Formatting is not supported`, or if the exit code is not 0. The `Failed to fetch first … bytes of super partition` line is excluded from this judgment (see "Must check" below). It does not retry on errors.

### Commands

There are three writing actions, and each writes only with a serial-bound `--confirm` value. The installer fills it in when you choose Yes in the warning dialog (Yes/No, default No).

| Action | What it does | `--confirm` |
| --- | --- | --- |
| `install` | First install, or switching to a base with a different version (22.2↔23.2) or signing key. system_a, userdata format, vbmeta_a | `ERASE-USERDATA:<serial>` |
| `update` | Switching to a new build made from a base with the same signing key as what is installed now. Keeps userdata | `KEEP-USERDATA:<serial>` |
| `restore` | Back to the stock system_a and the stock vbmeta_a without flags | `RESTORE-A:<serial>` |

Put the device in the bootloader (`enter_fastboot.py` from step 4) and first check only, with `preflight`. Without `--release` it looks for `out/npay`, so always give it.

```sh
"$PY" app/scripts/install_rom.py preflight --serial "$SERIAL" --backups "$SESSION" --release "$RELEASE"
"$PY" app/scripts/install_rom.py install --serial "$SERIAL" --backups "$SESSION" --release "$RELEASE" \
  --confirm "ERASE-USERDATA:$SERIAL"
```

To replace this project's ROM on a device that already has it with a new build, use `update`. 22.2 and 23.2 have different signing keys, so switching between them while keeping userdata leaves the device unable to boot. When `install` or `update` finishes, `install_rom.py` leaves an install record `installed.json` (`lineage`, `variant`, `build_id`) in the session folder, and on the next `update` it stops before writing anything if the build's version differs from that record. `restore` deletes the record. **Without a record (a device installed before this check or from another session) it only warns and continues**, so in that case check yourself before `update` that the build's version matches the version installed on the device.

```sh
grep '"lineage"' "$RELEASE/manifest.json"                  # e.g. "lineage": "23.2"
adb -s "$SERIAL" shell getprop ro.lineage.version          # if the device is on and ADB is open. e.g. 23.2-20260524-GAPPS-EXT4-GSI
adb -s "$SERIAL" reboot bootloader                         # or replug the adapter and run enter_fastboot.py
"$PY" app/scripts/install_rom.py update --serial "$SERIAL" --backups "$SESSION" --release "$RELEASE" \
  --confirm "KEEP-USERDATA:$SERIAL"
```

If ADB is closed, check the LineageOS version on the device under Settings > About phone. The installer also remembers the last installed version in the checkpoint (`installed_lineage`) and makes you choose again before calling the script if `update` targets a different one.

Once the write starts, do not interrupt it. The installer also disables the stop button while it is writing to the device.

### Commands the script sends

These are the commands `install_rom.py install` sends. The script itself checks before each command that only that one serial is connected, compares the values, and decides failure.

```sh
fastboot -s "$SERIAL" getvar is-userspace                 # no      (bootloader check: also current-slot, unlocked, secure, product)
fastboot -s "$SERIAL" getvar partition-size:vbmeta_a      # 800000  (hex)
fastboot -s "$SERIAL" reboot fastboot                     # to fastbootd
fastboot -s "$SERIAL" getvar is-userspace                 # yes, and checks that current-slot is a
fastboot -s "$SERIAL" getvar snapshot-update-status       # none
fastboot -s "$SERIAL" getvar is-logical:system_a          # yes
fastboot -s "$SERIAL" getvar partition-type:system_a      # raw
fastboot -s "$SERIAL" getvar partition-size:super         # 240000000 (hex)
fastboot -s "$SERIAL" getvar partition-size:system_a      # space calculation (for each main_a member)
fastboot -s "$SERIAL" resize-logical-partition system_a <system.img bytes>   # only when needed

fastboot -s "$SERIAL" -S 128M flash system_a "$RELEASE/system.img"
fastboot -s "$SERIAL" format:f2fs userdata                # install only. Erases all user data

fastboot -s "$SERIAL" reboot bootloader                   # checks is-userspace, current-slot, unlocked, secure, product again
fastboot -s "$SERIAL" --disable-verity --disable-verification flash vbmeta_a "$SESSION/stock-vbmeta_a.bin"
fastboot -s "$SERIAL" reboot
```

`update` is the same except for `format:f2fs userdata`.

### Going back to stock

`restore` verifies the backups again, writes `stock-system_a.img` to system_a in fastbootd, and writes `stock-vbmeta_a.bin` to vbmeta_a in the bootloader **without flags**. It does not format userdata. Only these two partitions are restored, so erased user data and the original byte-level layout inside super do not come back. **It has never been run on a real device.**

```sh
"$PY" app/scripts/install_rom.py restore --serial "$SERIAL" --backups "$SESSION" --confirm "RESTORE-A:$SERIAL"
```

### If a write fails midway

On an error the script stops where it is and does not retry. It writes only system_a, userdata (for `install`) and vbmeta_a, and never touches the Preloader, LK or seccfg. So you can always get back into bootloader fastboot. Depending on where it stopped:

| Where it stopped | Device state | What to do |
| --- | --- | --- |
| Before `reboot fastboot` (bootloader check, backup and image checks, `--confirm`) | Nothing was written | Fix the cause in the message and run it again |
| fastbootd checks, space calculation, `resize-logical-partition` | Only the system_a size may have changed | Go back with `fastboot -s "$SERIAL" reboot bootloader` and check the cause |
| `flash system_a` | system_a may be partly written. Nothing was formatted | Go back to the bootloader and redo the same action starting from `preflight`, or run `restore` |
| `format:f2fs userdata` | system_a is new and the userdata state is unknown | Go back to the bootloader and run `install` again |
| `flash vbmeta_a` | system_a is new and vbmeta_a is either the previous state or newly written | Check whether the output had `OKAY`. If not, redo the same action from the bootloader |

Before retrying, check the current mode (`fastboot getvar is-userspace`: `no` for the bootloader, `yes` for fastbootd) and the last command that succeeded. From fastbootd you can go back with `reboot bootloader`. Running it again from the start makes the script redo all the same checks. The midway failures in this table were worked out from the code; the only one actually hit on a device was the false failure in the vbmeta step (now fixed).

### First boot and checking by hand

The installer finishes when it requests the reboot, and it does not verify the boot over ADB. Installation is done when initial setup or the home screen appears on the device. The first boot can take a few minutes. fastboot's `OKAY` only means the write finished, so be sure to check the screen.

For a closer look, connect ADB over USB. This board has a hardware switch in front of its USB-C port, and in the stock state it is in host mode after Android boots, so the PC cannot see it. So `npay-usb` flips the switch to follow USB debugging: device mode when USB debugging is on, host mode when it is off ([background](trial-and-error.en.md#after-android-boots)). Wireless 5555 is always closed.

- A build made with the default (`--adb off`) has ADB closed. Turning on USB debugging in Developer options makes the PC see it without a reboot, and it stays on across reboots.
- On 23.2 you must approve on the device screen at first connection (`ro.adb.secure=1`).
- The ADB serial is the same as the serial in `fastboot devices`.

```sh
adb -s "$SERIAL" shell getprop ro.lineage.version
adb -s "$SERIAL" shell npay-hw identity       # card reader module identity, e.g. NC1-KIS 0010, NC1-KIC 0012
```

Values worth checking and what to expect:

| Value | Expected |
| --- | --- |
| `ro.lineage.version` | The value of the base you built from (e.g. `23.2-20260524-GAPPS-EXT4-GSI`) |
| `sys.boot_completed` | `1` |
| `ro.boot.slot_suffix` | `_a` |
| `ro.build.version.sdk` / `release` | `36` / `16` for 23.2, `35` / `15` for 22.2 |
| `ro.product.cpu.abi` | `arm64-v8a` |
| `init.svc.npay-reader` | `running` |
| `init.svc.npay-adb`, `init.svc.npay-keyboard`, `init.svc.npay-defaults` | `stopped` (the boot scripts ran to the end) |
| `getenforce` | `Enforcing` |
| Google packages (GAPPS build) | `pm list packages -s -e` lists all of `com.google.android.gms`, `com.android.vending` and `com.google.android.gsf` |

### How the build options apply on the device

init starts the boot scripts according to `templates/boot/npay-defaults.rc`. There is no separate settings file to read; the scripts use the values rendered into them during the ROM build.

- When boot completes (`sys.boot_completed=1`), init starts `npay-adb`. Then `init.svc.<previous service>=stopped` triggers start `npay-keyboard` and `npay-defaults` in turn. `start` is used instead of `exec_start` so init does not wait for the scripts. That is because on 23.2, `am force-stop` in `npay-keyboard` once never returned and init could not apply the USB configuration. That call is now wrapped in `timeout 30`.
- `npay-usb` starts whenever `sys.usb.config` changes.
- `npay-adb`, `npay-keyboard` and `npay-usb` run as root in our policy's `npay_boot` domain (`templates/boot/npay-boot.cil`). `npay-defaults` runs with shell privileges.

| Value | When | What happens |
| --- | --- | --- |
| Battery shown at 100%, not charging | Every boot (`npay-defaults`) | Overrides the 0% shown because there is no internal battery. The override ends at reboot, so it is reapplied each time. The level is raised first and `present` is changed last (in the wrong order the device shuts down) |
| USB debugging (`--adb`) | First boot of a new build. For `first-boot` also once on the next boot, for `always` every boot | If the build id (`NPAY_BUILD`) differs from `npay_adb_build` recorded on the device, `off` turns it off and `first-boot` turns it on. `first-boot` turns it off once on the next boot and records `npay_adb_closed`. `always` turns it on at every boot (turning on Developer options too). Other boots keep what the user set in Settings |
| Rooted debugging | Boots that turn USB debugging on or off | Sets `/data/adbroot/enabled` to the same value and restarts `adb_root` (`npay-adb`) |
| USB-C switch | Whenever `sys.usb.config` changes | With `adb` among the USB functions, `usbsel_device` goes to device mode (1); otherwise host mode (0). Turning USB debugging on or off in Settings takes effect without a reboot (`npay-usb`) |
| Wireless ADB | Every boot | Sets `service.adb.tcp.port` to 0 and restarts adbd if it is already running. 5555 never opens (`npay-adb`) |
| Hardware test app (`--hw-test include`) | Once per build | Installs it as a regular app with `pm install -r -g` and records `npay_hwtest_build`. If the user installed a newer version, the downgrade is refused and that version stays |
| Skipping the setup wizard (`--setup skip`) | Once, on a device that has not finished initial setup | Marks the wizards complete, disables them, and turns off the items listed for `--setup` in the [build options](#build-options) table above |
| Screen timeout | Once whenever the set of options changes | Sets `screen_off_timeout` to the chosen value (ms; `never` is `2147483647`). With `default`, it returns it to `60000` only if the current value is one this script can set |
| Keyboard | Once whenever the set of options changes | `npay-keyboard` copies the settings file with the chosen layouts enabled into HeliBoard's data folder and fixes its owner and label. `npay-defaults` makes HeliBoard the default keyboard and disables the AOSP keyboard |

The "set of options" is a marker joining the screen timeout value, the keyboard layouts and a fingerprint of the keyboard settings file (`NPAY_KEYBOARD_PREFS`). After applying it, the script records it in `global npay_defaults` in `settings`. Installing a rebuild with the same options does not reapply them, so values the user changed later stay. The build id is the same for the same inputs and compiled outputs, so reinstalling the same build does not reopen `first-boot` ADB. `install` wipes userdata, which also wipes the record, so ADB opens again.

**Security note**: while USB debugging is on, anyone who plugs a cable into USB-C can get a shell.

- 22.2 (`ro.adb.secure=0`) connects **without approval**, and with rooted debugging on, `adb root` gives a root shell too.
- 23.2 needs approval on the device at first connection, and `ro.debuggable=0`, so `adb root` does not work.
- Wireless 5555 is not opened, so there is no way in over the network.
- While USB debugging is on, USB-C is in device mode, so USB peripherals cannot be used.

When you choose `always`, the installer asks again with a warning, and if you decline it sets the ADB value back to `off` and asks for the options again. With `first-boot`, reboot once after you finish checking so it closes. [Connection notes](trial-and-error.en.md#after-android-boots)

### Must check

- `preflight` passes. Especially for a session unpacked from a zip, do not skip the hash comparison (the script does not skip it).
- For `update`, the build's `options.lineage` matches the LineageOS version installed on the device. If not, it is `install`.
- Pass that serial to every command. Every mode switch makes USB disappear briefly and reconnect, so before the next command `fastboot devices` must show only that one serial.
- In fastbootd, `current-slot` is `a`, `snapshot-update-status` is `none`, `is-logical:system_a` is `yes`, `partition-type:system_a` is `raw`, and `partition-size:super` is `240000000` (hex).
- `partition-size` values are hex without a prefix. Reading them as decimal gets the sizes wrong.
- The vbmeta you write is the `stock-vbmeta_a.bin` **read from this device**. Do not write a vbmeta from another device or another version.
- `fastboot` printing `Failed to fetch first … bytes of super partition` before writing vbmeta is harmless on this bootloader. platform-tools 37 tries `fetch super` first and the bootloader answers that it does not know the command. If `OKAY` follows, it was written. If any other `FAILED` appears, do not move on.
- On the first boot, initial setup or the home screen appears. fastboot's `OKAY` only means the write finished.

## Afterwards

- **Switching to a new build**: make a new image with the [ROM build](#rom-build) (in the installer, the 'ROM builds' menu or `app.cli build`), get into the bootloader with `adb reboot bootloader` (if ADB is open) or by replugging the adapter and running `enter_fastboot.py`, then run `install_rom.py update`. When moving to a different LineageOS version (22.2↔23.2) or a base with a different signing key (e.g. the 20261207 release), use `install` and wipe userdata too.
- **Going back to stock**: unpack the backup zip and follow [going back to stock](#going-back-to-stock) in step 6.
- **Using the card reader from an app**: `"$PY" app/scripts/build_sdk.py` builds `out/sdk/npay-hardware-sdk-1.0.0.jar` and `-sources.jar` for your app. The version comes from `sdk/VERSION`, and the same input gives the same jar. Usage is in the Kotlin SDK section of the [README](../README.en.md).

## Troubleshooting

This lists only what you commonly hit when working by hand. Fixes for each message shown in the installer are in [troubleshooting](troubleshooting.en.md).

| Symptom | Cause and fix |
| --- | --- |
| Repeated `Handshake failed`, or the notice "A 0E8D device is still on USB. Waiting for it to power off." keeps showing | A `0E8D` device from a previous attempt is left. Unplug the adapter for a while and plug it back in. |
| Stops because it was caught in BROM from the start (exit code 4) | There is no RAM Preloader. Power it on again and start from the Preloader. |
| Could not get into BROM (exit code 2) | crash(0) came back to the Preloader all three times. Power it on again and rerun. |
| `Access denied`, `USBError(5)`, or a stop saying root is required in the BROM stage | It was run without root on macOS. Run with `sudo` or call `"$PY" -m app.cli brom_unlock ...`. |
| `NoBackendError: No backend available` on Windows | The `libusb-1.0.dll` shipped with mtkclient was not found. Check that mtkclient from `requirements.txt` is installed. |
| libfuse error on `import mtkclient` | `sys.modules["mfusepy"] = None` must come before the import. The repository scripts do this. `fuse library not installed` on the first log line is intentional and fine. |
| `Device disconnected` after a crash | A crash with a mode other than 0 was sent. Use mode 0 only, as `brom_unlock.py` does. |
| `enter_fastboot.py` times out | If the terminal is booted into Android, the Preloader has already passed. Unplug and replug the adapter, and if the screen is off, hold the power button for 3 seconds or more. |
| The Preloader or fastboot device is not found on Windows | The WinUSB driver may not be bound to that mode. Look at `work\drivers\winusb.log` and rerun `winusb.ps1` from step 1. |
| `build_rom.py` stops saying it does not know the base | Its size or SHA-256 differs from the five bases in the [getting the inputs](#getting-the-inputs) table. Download the archive again. |
| `build_rom.py` stops saying `--play` or `--lineage` differs from the base | The chosen option and the downloaded base differ. Drop the option or download the matching base. |
| `ext4img` refuses an image feature | The image has an unsupported ext4 feature (`metadata_csum` and so on). This process handles only the bases in the table. |
| Stops on macOS or Linux saying `e2fsck` is missing | Install e2fsprogs and put `e2fsck` on the PATH (for Homebrew, `$(brew --prefix e2fsprogs)/sbin`). |
| Not enough space in `install_rom.py` | This has not happened on this device. Check whether it is a different board. |
| Does not boot after `update` | A build with a different version (22.2↔23.2) or signing key may have been installed with `update`. Install again with `install` (userdata is wiped). |
| ADB is not detected | With an `off` (default) build, turn on USB debugging in Developer options. That switches USB-C to device mode and the PC sees it. On 23.2, check the approval prompt on the device screen. Wireless ADB is not used. |

## Verified scope (2026-12-15)

The evidence is in the [trial-and-error log](trial-and-error.en.md).

- **Real devices (device steps from a macOS arm64 host)**
  - 2026-12-08 to 09, first device (KIS reader): the pre-unlock backup and unlock were done with the runner from before the move to `app/scripts/` (same mtkclient sequence). Of the moved `brom_unlock.py`, `check` was run on the real backup and `probe` on the unlocked device. `backup`, `backup --skip-userdata` and `unlock` have not been run on a real device since the move.
  - 2026-12-09: 22.2 GAPPS was installed with `install_rom.py install`. The false failure in the vbmeta step was fixed then. Several builds were installed with `update` afterwards and userdata was kept. At that time the ADB boot verification (`verify-boot`), which no longer exists, also passed.
  - 2026-12-14 to 15: 23.2 GAPPS was installed with `install` and `update` and verified: boot, USB ADB (the USB-C switch following USB debugging), the four boot scripts, test app installation, home screen layout, screen never turning off, and HeliBoard as the default keyboard. On an ADB `always` build, turning USB debugging off and on made the device disappear from and reappear in the PC's list without a reboot. Every build since 2026-12-13 is made with `ext4img.py`, so this install is the record of booting an ext4img image.
  - On the second device (KICC reader), the reader identity response (`NC1-KIC …`) was confirmed. The step-by-step work on this device is in the [trial-and-error log](trial-and-error.en.md).
  - Not run: `restore`, the `backup` and `unlock` of the unlock steps (steps 3 and 4) with the current scripts, an end-to-end unlock and install with the current installer (window or CLI), default application on the first boot after a real factory reset, `--setup skip`, and `first-boot` closing ADB on the next boot (verified by host tests only).
- **macOS arm64**: the launcher (Python download, Python environment, background window, CLI session attach) and the host tests passed. On 2026-12-13 an ext4img build with the real GAPPS GSI was compared with the earlier debugfs build. The contents, permissions, owners and SELinux labels of the 15 inserted files matched, and `e2fsck -fn` passed (that comparison was made with a build from before the build options were rendered into the scripts).
- **Windows (2026-12-14, real Windows)**: verified that step 1 downloads llvm-mingw, cmdline-tools and the Android SDK, that the WinUSB drivers install for all four modes, the Python host tests (tests needing e2fsprogs or sh skipped), the C++ and Kotlin tests, step 3 `probe`, and that a 23.2 GAPPS + test app build completes. Not verified: the Preloader USB path (`enter_fastboot.py`), a userdata-skipping backup with NTFS sparse files, and backup, unlock and install.
- **Linux**: not verified.
- The code blocks in this document are trimmed excerpts of the scripts, so they were not run on their own. The scripts themselves are host-tested with synthetic USER and super images, synthetic ext4 images and a mock fastboot.
- The sequences in "Downloading by hand" and "If a write fails midway" have not been followed exactly as written.
