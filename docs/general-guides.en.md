[한국어](general-guides.md) · English

# General guide

This guide is for people who are new to this repository. It covers what the project changes, the risks, the concepts you need, and the path from start to finish with the launcher. Step-by-step commands and code are in [How it works](how-it-works.en.md), the problems actually hit and the decisions made are in the [Trial and error log](trial-and-error.en.md), and what to do when you get stuck is in [Troubleshooting](troubleshooting.en.md).

## What this project does

It unlocks a locked Npay Connect payment terminal and installs a LineageOS 23.2 (Android 16) ROM with a card reader service, so the terminal can be used like an ordinary Android device. Apps can drive the card reader and LEDs through a Kotlin SDK.

| Item | Stock | After |
| --- | --- | --- |
| Operating system | Vendor Android with the stock payment apps | A LineageOS 23.2 GSI (Android 16) with this repository's additions |
| Card reader and LEDs | Used only by the stock payment apps | A reader service, the Kotlin SDK (`npay-hardware-sdk.jar`), and the `npay-hw` shell diagnostic |
| Bootloader | Locked (`unlocked=no`, `secure=yes`) | Unlocked (`unlocked=yes`, `secure=no`), and it stays that way |
| Google apps | None | Play Store and Google Play services, depending on the build option |
| Defaults | Stock settings | Battery shown at 100%, no screen timeout, Korean keyboard (HeliBoard), and so on. Chosen with the [build options](#choosing-build-options) |

The device is written in only three places: the `seccfg` partition during unlock, `system_a` and `vbmeta_a` during install, and a `userdata` format on the first install. The kernel, vendor (hardware drivers), Preloader, and LK stay stock.

It targets **one board**: certification number `R-R-Npay-NPC0108` on the label (model Npay connect 1, made by Hanasis), a MediaTek MT6768 SoC, and a bootloader that answers `product=s1551_public_combo`. On any other device the tools stop partway, and forcing them could leave the device unable to boot.

## Who it is for

- People who own an Npay Connect terminal and want to use it as a general Android device (in-house apps, kiosks, experiments) instead of a payment terminal
- Developers who want to drive this terminal's card reader and LEDs from their own app
- People who want to learn MediaTek unlocking, A/B partitions, and GSIs on a real example

Do not use it on:

- A device that still has to work as a payment terminal
- A device tied to a rental, lease, or merchant contract that you are not free to modify
- A different model

## Risks

- **Payments stop working.** The stock payment apps and services can no longer be used. This ROM's reader service is a way to exercise the hardware, not a certified payment API. Reading real cards has not been tested yet.
- **Data can be erased.** After unlocking, the stock user data may be unreadable and need a reset. The first install (`install`) formats `userdata`.
- **Never relock.** The install disables boot verification and puts an unsigned system on the device, so relocking would very likely leave it unable to boot. That is also why an Orange State warning shows briefly on every boot. This is normal.
- **Warranty and contracts.** This is not a method supported by the manufacturer or by Npay. It may breach your warranty or contract terms; check them yourself.
- **A root shell is open over USB-C.** While ADB is on, anyone who plugs a cable into USB-C gets a shell without approval, and with rooted debugging on, that means root. Wireless (5555) is not opened. The default is Off. [ADB option](#choosing-build-options)
- **The backup is your only way back.** The backup zip made during this process is the only copy you can return to stock from. It also contains logs with the ME_ID, SOC_ID, and eMMC CID, so do not upload it anywhere public.
- **Windows drivers.** The WinUSB installer (wdi-simple from libwdi) is an unsigned program. It signs the driver catalogs with a local certificate and adds that certificate to "Trusted Root" and "Trusted Publishers".

### What has been verified so far

- On 2026-12-08..09, one terminal was backed up, unlocked, installed, and boot-verified on macOS arm64. That run used the scripts that came before the current launcher.
- The current launcher has been checked on macOS arm64 for downloading Python, the Python environment, opening the window, terminal attach, the host tests, and a build from the real GSI. **The device-writing steps (unlock, install) have not been run on a real device through this launcher.**
- Windows has code only and has never been run. Linux has not been checked either.
- How the build options behave on the device (opening and closing ADB, screen timeout, and so on) has been checked only with host shell tests. The one-line install, the output folder, and the automatic deletion of the program folder have not been checked with a real install either.

## Going back

Choose `restore` in step 7, "Install ROM", to go back to the stock slot A.

1. In the program folder, run `work/mtk-venv/bin/python -m app.cli from install` (Windows: `work\mtk-venv\Scripts\python.exe -m app.cli from install`). If the window is open, it runs in the window. If the program folder was deleted, reinstall with the one-line command first.
2. When asked for the session, pick the stock backup zip (`npay-connect-<serial>.zip`) in the output folder's `backups/`, or the session folder. A zip is unpacked first, using about 33 GB.
3. Choose `restore` as the install mode and choose Yes in the device-write warning.

What `restore` does and does not do:

- It re-checks the same device's backup by hash, writes the stock `system_a` in fastbootd, and writes the original `vbmeta_a` in the bootloader without changing its verification flags.
- It does not format `userdata`. User data that was already erased does not come back.
- The bootloader stays unlocked. These tools have no way to relock it.
- The full eMMC copy in the backup is for safekeeping. The tools never write it back to the device as a whole.
- **`restore` has never been run on a real device.** The custom ROM went on right after the unlock, so whether the stock OS boots after unlocking has not been checked either.

To switch to a different build only, use `update`. User data is kept.

## Concepts you need

### How a MediaTek device starts: BROM, Preloader, DA

```mermaid
flowchart LR
    BROM["BROM<br>read-only code inside the SoC<br>USB 0E8D:0003"] --> PL["Preloader<br>first bootloader on eMMC<br>USB 0E8D:2000"]
    PL --> LK["LK (bootloader)<br>answers fastboot<br>USB 0E8D:201C"]
    LK --> OS["Kernel and Android"]
```

- **BROM** is code burned into the chip; it cannot be erased or changed. It runs first at power-on, and it is where direct access to storage becomes possible.
- **Preloader** is the first bootloader stored on the eMMC. It brings up DRAM and starts the next stage. On this terminal, the Preloader appears on USB for a moment at power-on and then goes away.
- A **DA (Download Agent)** is a small program loaded on top of BROM or the Preloader that lets a host read and write the eMMC. This project uses the DA that comes with [mtkclient](https://github.com/bkerler/mtkclient).

This terminal's Preloader enforces a DA signature check, so a DA cannot be loaded from there directly. Instead, the tools deliberately crash the Preloader to drop into BROM, skip the security check with a public technique (kamakiri), set up DRAM from the Preloader left in the same device's RAM, and then load the DA. The failures that led to this order are in the [Trial and error log](trial-and-error.en.md#brom-entry-and-unlock).

### seccfg and bootloader unlock

**seccfg** is a small partition that records whether the bootloader is locked. Lock state 1 means locked and 3 means unlocked. Most Android devices unlock with `fastboot flashing unlock`, but that path is closed on this terminal (`get_unlock_ability` is 0, and Developer options cannot be reached in the stock OS), so the DA changes seccfg directly. seccfg is the only thing the unlock step writes. Right before writing, it checks again that the device's seccfg matches the saved pre-unlock copy, and does not write if it differs.

### A/B slots, super, and logical partitions

- **A/B slots**: important partitions exist twice, as `_a` and `_b`. This device boots from slot A and slot B is empty. This project changes slot A only.
- **super and logical partitions**: `system_a`, `vendor_a`, and similar are not real partitions but regions defined by metadata (LP) inside one large partition called `super`. That is why they can be resized: if the new system is larger than stock, the installer grows `system_a`. Slot A partitions belong to the `main_a` group and can only grow within that group's limit.

### GSI and system.img

A **GSI** (Generic System Image) is a generic system image built to boot on many devices. It keeps the device's own kernel and vendor and replaces only system, so a new Android can be installed without kernel sources for this board. This project starts from a LineageOS 23.2 GSI (raw EXT4, 20260524 release); the previous 22.2 (20260105 release) can also be picked. Both are known to boot on this board. It adds the reader service, SELinux rules, the SDK, the defaults scripts, and a keyboard to produce a new `system.img`. The sources of the added files are in the repository's `templates/` folder. Files ending in `.j2` (the defaults scripts, keyboard settings, init config, and SELinux rules) are rendered with Jinja2 at build time to fill in the build option values. It repackages a third-party GSI; LineageOS does not officially support this device.

The image is edited in pure Python by `app/scripts/ext4img.py`, so both macOS and Windows can build without mounting or root. The same inputs produce the same image.

### AVB and vbmeta

**AVB** (Android Verified Boot) checks at boot that each partition is exactly as signed. The reference it checks against lives in the `vbmeta` partition. A changed system no longer matches the signature, so the installer writes the same device's stock `vbmeta_a` with a "disable verification" flag. This is only possible because the bootloader is unlocked.

### fastboot and fastbootd

| | bootloader fastboot | fastbootd |
| --- | --- | --- |
| Runs in | LK (the bootloader) | Android's recovery environment |
| `getvar is-userspace` | `no` | `yes` |
| `getvar product` | `s1551_public_combo` | `Npay_connect` |
| Used here for | Checking the unlock state, writing `vbmeta_a` | Resizing and writing `system_a`, formatting `userdata` |

Logical partitions can only be handled in fastbootd, so the installer switches between the two modes. Neither fastboot mode on this device will read partition contents back, which is why the backup goes through BROM and the DA.

### SELinux

Android's mandatory access control. Rules decide which files and devices each process may touch. The build adds rules to the system policy so the reader service can reach the UART (`/dev/ttyS1`) and the LEDs, and the device boots `enforcing` (rules actually enforced). Boot verification checks that it is `enforcing`.

### ADB

The tool for opening a shell on an Android device or installing apps from a computer. In the stock state this board's USB-C is not seen by a computer once Android is up (a hardware switch is in host mode). So while USB debugging is on, the switch is in PC connection mode, and it goes back to host mode when debugging is turned off. Turning it on or off in Developer options takes effect without a reboot. Wireless (TCP 5555) is not opened. This GSI has no approval step, so anyone who plugs in a cable can connect.

### What the eMMC backup means

The eMMC is this terminal's storage. It has a USER area (about 31 GB, where every partition lives) and boot1 and boot2 (4 MB each). The pre-unlock backup reads all three whole, and reads seccfg and `vbmeta_a` once more separately.

- Why **before unlocking**: unlocking changes seccfg, and after that an "exactly stock" copy can never be made again.
- Reading the 31 GB USER area takes about 80 minutes. It only reads; nothing is written to the device.
- The SHA-256 of each file goes into `SHA256SUMS`, and every later step checks against that record.
- The stock backup step extracts the recovery files (`stock-system_a.img`, `lpdump-a.txt`, `device.json`) from the USER copy and packs the session folder (about 33 GB) into a zip (about 4 GB). Most of the eMMC is zeros, so it shrinks a lot.

### Where the flow writes to the device

```mermaid
flowchart TD
    S1[1. Dependencies] --> S2[2. Host tests]
    S2 --> S3["3. Pre-unlock backup<br>read-only, about 80 min"]
    S3 --> S4["4. Bootloader unlock<br>writes: seccfg"]
    S4 --> S5["5. Stock backup<br>computer only"]
    S5 --> S6["6. Build ROM<br>computer only"]
    S6 --> S7["7. Install ROM<br>writes: system_a, vbmeta_a,<br>userdata on first install"]
```

## What you need

### Hardware

- The target terminal and its rated 12 V adapter. The terminal has no battery and runs only on the adapter. You will unplug and replug the adapter several times.
- A USB-C cable that carries data. Keep the terminal connected to the computer throughout.
- A Wi-Fi network that both the terminal and the computer can join. It is used for boot verification after install.

### Computer

| Operating system | Status |
| --- | --- |
| macOS (Apple silicon) | Verified. Asks for the administrator password in the BROM steps. Homebrew is needed to install libusb and e2fsprogs. |
| macOS (Intel) | Listed in the toolchain but not checked. |
| Windows 10/11 x64 | Code only, never run. Step 1 installs WinUSB drivers with administrator approval (UAC). The WinUSB installer only runs on x64 Windows. |
| Linux x64 | Not checked. |

### Disk

Leave about **50 GB** free. The launcher checks before each step that there is enough space and asks whether to stop if there is not.

| Use | Size |
| --- | --- |
| Pre-unlock backup (session folder) | About 33 GB |
| Backup zip (output folder `backups/`) | About 4 GB |
| Python environment (`work/mtk-venv`) | About 1.3 GB |
| Android SDK components | About 3 GB |
| GSI archive and unpacked image | 1.0 GB (GAPPS) or 0.8 GB (VANILLA), plus about 3.3 GB unpacked |
| Build workspace and output (output folder `builds/`) | The launcher checks for 8 GB free |

### Time

The launcher's per-step estimates add up to a little over two hours, about 80 minutes of which is the pre-unlock backup. Downloading the tools and the GSI takes extra time depending on your network. The window shows an overall progress bar and the time left in the current step.

## From start to finish with the launcher

### Opening the launcher

Paste one line into a terminal.

| Operating system | Command |
| --- | --- |
| macOS, Linux | `curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh \| sh` |
| Windows (PowerShell) | `irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 \| iex` |

On first run the launcher does the following. Press Enter (yes) at the questions.

1. Downloads the code into the program folder (`~/npay-connect` on macOS and Linux, `C:\npay-connect` on Windows). `NPAY_HOME` changes the location. Running it again replaces the code and keeps `work/` and `out/`.
2. Asks whether to install the pinned Python 3.12.16 (about 30 MB) in the temp folder, downloads it into `toolchain/python/` in the temp work folder, and checks its SHA-256.
3. Uses that Python to create `work/mtk-venv` and install `requirements.txt` (mtkclient, pyusb, pyserial, py7zr, Jinja2, PySide6; about 1.3 GB).
4. Opens the installer window without a terminal and exits. You can close the terminal. If the window is already open, it does not open another one.

The temp work folder holds the tools and large downloads (GSI, HeliBoard). By default it is `npay-connect/` in the OS temp folder (`$TMPDIR` or `/tmp` on macOS and Linux, `%TEMP%` on Windows), and the start screen's "Tools and downloads folder" or `NPAY_TEMP` changes it. A folder picked on the start screen is remembered in `work/temp-root`, and the launchers and the CLI use it too. Changing it does not move the tools already downloaded, so step 1 downloads them again in the new place (about 3.4 GB). A picked folder is left out of the one-line install's automatic deletion. Without a pick, the location used first is remembered and kept as long as that folder still has files.

`NPAY_YES=1` answers yes to all of the launcher's questions. If you cloned the repository, run `./NpayConnect.sh` (Windows: `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`) in it.

### Start screen

![Start screen](screenshots/start-en-light.png)

The first time, the window opens on a start screen. Choose the language (한국어/English) and the output folder for builds and backups (default `~/Documents/npay-connect`, `NPAY_OUTPUT_DIR`), change the tools and downloads folder if you like (default: the OS temp folder, see the temp work folder note in [Opening the launcher](#opening-the-launcher) above), then press Start. Neither folder may be inside the program folder. The stock backup zip goes into the output folder's `backups/` and ROM builds into `builds/`.

The language is saved in `work/settings.json`, and the window has no place to change it later. To change it, delete `language` from `work/settings.json` or set `NPAY_LANG=ko` or `en`, and open the window again.

![Installer window](screenshots/main-en-light.png)

### Using the window

- **Step list** (left): each step has a status icon: a green check when done, a blue ring with a dot while running, a red X when failed, a gray dash when skipped, and an empty circle while waiting. It only shows status; you cannot select a step.
- **Progress bar**: progress through all seven steps. The left side shows the current task (or the step if there is none) and the right side shows a percentage. While downloading, the left side shows the file name and the right side the speed and time left. During tasks whose progress is known, such as computing or checking hashes, making or unpacking a zip, and reading USER, a thin task bar appears below it with the size, speed and time left underneath. The backup hash check (31 GB) before installing in step 7 shows up there too.
- **Next / Stop** (bottom-right button): while idle it shows the next step, such as "Next: 4. Bootloader unlock". Pressing it runs that one step without asking, then stops. While a step runs, the same button turns into a red "Stop". The checkpoint is kept in `work/run-state.json`, and pressing "Next" again continues from that step. However, **you cannot stop, or close the window, while it is writing to the device.** During that time the button is off and the reason appears next to it. Once all seven steps are done, this button becomes "Start over". It asks once more whether to clear your progress (default: No), and Yes clears the checkpoint and goes to the start screen. Backups and builds you already have are kept.
- **Back** (bottom-left button): available only while idle. It moves the checkpoint's next step back by one, so pressing Next runs that step again. Nothing is written to the device. When going back to a step that writes to the device, such as the unlock or ROM install, it asks once more and reminds you that what's already on the device stays as it is. Files you already have are kept, so finished parts are only checked when you run the step again.
- **Do this now** (yellow box): things a person has to do on the device, such as replugging the adapter, show up here.
- **Log**: command output and messages pile up here. Paths under the OS temp folder are shortened to `<Temp folder>/npay-connect/…`, and clicking one opens that folder.
- **When you reopen**: if a checkpoint is in progress, it asks "Continue where you left off?". Yes runs the next step right away; No asks once more whether to clear your progress (default: No), and Yes then clears the checkpoint and goes to the start screen. Backups and builds you already have are kept, and each step recognizes and reuses them. Closing the dialog (Esc) does nothing.
- **Write warning**: before writing to the device, it shows what will be written in red and asks Yes or No. The default is No. Other questions and notices use the same kind of dialog.
- To redo the previous step, press Back. For an earlier step, press Back several times or use `from <step>` in the [terminal](#using-the-terminal).

### Step 1: Dependencies

- **What it does**: downloads JDK 21, Kotlin 2.1.21, platform-tools 37.0.3 (adb, fastboot), and the Android cmdline-tools into `toolchain/` in the temp work folder, each checked against a pinned URL and SHA-256. Then sdkmanager fetches SDK Platform 35, Build Tools 36.1.0, and NDK r27c (about 3 GB). On macOS and Linux it also checks libusb, e2fsprogs, and a C++ compiler. On Windows it downloads a C++ compiler (llvm-mingw, about 190 MB) the same way and installs the WinUSB drivers.
- **What you do**: answer the install questions and accept the Android SDK licenses. On macOS without a C++ compiler, an Xcode Command Line Tools installer opens; finish it and run this step again. On Windows, choose Yes in the User Account Control prompt.
- Anything you decline only matters in the step that uses it. For example, the C++ compiler is used only for tests. If you continue with something still missing, step 1 is marked skipped rather than done. Go back to it with Back, or run `setup` in the terminal to check again.

### Step 2: Host tests

- **What it does**: runs the Python, C++, and Kotlin tests. All card data is synthetic.
- **What you do**: nothing. If a test fails, it asks whether to continue (default: stop).

### Step 3: Pre-unlock backup

- **What it does**: picks a session folder, checks the path first with `probe` (loads the DA and reads only the partition table), then reads the whole eMMC. Afterwards it checks the files and writes `SHA256SUMS`. Read-only.
- **What you do**:
  1. Choose a session folder. For a new device, keep the default (`sessions/npay-<date>-<time>` in the output folder). If you already have a backup, pick that folder or zip.
  2. Choose the backup scope. The default is **Everything** (USER 31 GB, about 80 minutes). **Skip userdata** (about 11 GB, about 30 minutes) does not read the user data range (about 19 GB) and leaves it zeroed in the backup file. The partitions used to recover from the unlock and the stock system (super) are still backed up, but restoring stock later won't bring the original user data back. The skipped range is recorded in `userdata-skipped.json` in the session folder and included in `SHA256SUMS`. On a disk such as APFS that range takes no space, but an exFAT or FAT external disk cannot leave empty ranges: the backup file takes the full 31 GB, and filling about 20 GB with zeros adds time after reading the device (progress is shown every GiB). On a slow USB disk this can take about as long as a full backup, so the tool warns you about such a disk when you choose the scope.
  3. Keep USB-C and the adapter connected. On macOS, enter the administrator password.
  4. When "Cut and restore the device's power (keep USB-C connected)" appears, leave USB-C plugged in and **unplug the 12 V adapter, then plug it back in.** If "A 0E8D device is still on USB" appears, keep the adapter unplugged until it says the device is gone.
  5. Once the backup starts, do not touch the cable or power until it finishes (about 80 minutes for everything, about 30 minutes without userdata).
- An interrupted backup cannot be resumed. Running again deletes the leftover files and reads from the start.

### Step 4: Bootloader unlock

- **What it does**: unlocks seccfg, then power-cycles the device and checks `unlocked=yes`, `secure=no` in the bootloader. Already-unlocked devices skip this step.
- **What you do**:
  1. Choose the bootloader state. If unsure, choose "Not sure" and it enters fastboot to read it.
  2. Choose Yes in the device-write warning. Once the unlock starts, it cannot be stopped.
  3. When prompted, unplug and replug the adapter.
  4. For the check, bring the device into bootloader fastboot: if Android is running, unplug and replug the adapter; if the screen is off, hold the power button for 3 seconds or more. Confirm that the serial shown is your target device.

### Step 5: Stock backup

- **What it does**: makes the stock slot A recovery files from the USER copy and packs the session folder into `backups/npay-connect-<serial>.zip` in the output folder. After packing, it reads the zip back and compares it with `SHA256SUMS`, and keeps it under its final name only if that passes.
- **What you do**: answer whether to pack the zip. If the serial is unknown, the device goes into fastboot once.
- **This zip is the only copy that can take you back to stock.** A one-line install deletes the program folder, which holds the original pre-unlock backup, when installation finishes, so keep the zip on another disk too.

### Step 6: Build ROM

- **What it does**: asks for the build options, picks or downloads (from SourceForge, into `downloads/gsi/` in the temp work folder) and unpacks the base GSI, downloads HeliBoard 4.2 into `downloads/ime/`, and builds into `builds/npay-gapps` or `builds/npay-vanilla` in the output folder. Afterwards the unpacked base image is deleted and the `.7z` is kept.
- **What you do**: choose the options (see [Choosing build options](#choosing-build-options)), choose the base, and answer whether to download HeliBoard (22 MB, GPL-3.0). Set a build name (the folder name under `builds/` in the output folder and the title shown in the list; letters, digits, `.`, `_` and `-`). If builds already exist, it asks whether to build a new one; otherwise you pick from the list.
- No device needed. The launcher estimates about 4 minutes for this step, not counting downloads. If the output folder is on a USB external disk, copying and reading the 3 GB image takes several times longer, with no output meanwhile.
- Choosing Include for the 'Hardware test app' option adds an app for checking audio, wireless, LTE, sensors, camera, screen, touch and the card reader. It is installed as a normal app on the first boot after install, so you can uninstall it when you are done. Its signing key is created once in `work/keys/` in the program folder.

### Step 7: Install ROM

- **What it does**: reads the state in the bootloader, runs a preflight that compares the hashes of the backup files used for writing and restoring (about 1.7 GB) and of the image (the 31 GB pre-unlock original is only size-checked, and files that passed once are not reread while unchanged), writes with the chosen mode, and reboots. If the build turns ADB on, it verifies the boot over USB ADB.
- **What you do**:
  1. If you have several builds, choose the one to install. The list shows the name, GAPPS/VANILLA, the ADB option, whether the test app is included, and when it was built.
  1. Bring the device into bootloader fastboot (same as step 4) and confirm the serial.
  2. Choose the install mode: `install` for the first time (formats userdata), `update` if this ROM is already installed (keeps data), or `restore` to go back to stock. If the LineageOS version (22.2/23.2) differs from the last build installed, `update` is refused (the signing keys differ, so it cannot boot). If the last install is unknown, it only warns.
  3. Choose Yes in the device-write warning. It cannot be stopped until writing finishes.
  4. Keep USB-C connected and wait for the device to finish booting.
  5. If the build turns ADB on, verification runs over USB by itself after boot. If the build predates wired ADB and does not show up over USB, you are asked for the device IP (leave it empty to skip and get the command to run later). With the ADB option "First boot after install only", verify **before restarting the device**.
- A build with ADB off (the default) skips the automatic verification and shows the command to run after you turn on USB debugging in the device's Developer options.
- Verification checks boot completion, slot A, the Android version and API (16 / 36 for 23.2, 15 / 35 for 22.2), arm64, the LineageOS release, the reader service, SELinux enforcing, and (for GAPPS) the Google packages, and queries the card reader module's identity (`npay-hw identity`).

When all steps are done, it asks one by one whether to delete the session folder unpacked from a zip, the session folder when a zip exists, and older builds other than the one installed.

For a one-line install, closing the window afterwards deletes the whole program folder and the temp work folder. If there is no stock backup zip in the output folder, it is kept and you are told. The output folder stays.

## Choosing build options

![Build options](screenshots/options-en-light.png)

| Option | Values | Default | How to choose |
| --- | --- | --- | --- |
| LineageOS version | 23.2 (Android 16) / 22.2 (Android 15, previous) | 23.2 | 23.2 is the default version. 22.2 is the previous Android 15 GSI from the same source; pick it to update a device that already runs 22.2 without wiping data. The base list only shows releases of the chosen version, and a base of another version stops the build. 22.2 and 23.2 are signed with different keys, so switching between them cannot use `update`; install with `install` (erases data). |
| Play services | GAPPS (included) / VANILLA (not included) | GAPPS | Include if you need the Play Store and Google Play services. The base GSI must be the matching release (GAPPS/VANILLA); otherwise the build stops. Google sign-in and Play Protect certification status have not been checked yet. |
| Keyboard languages | Any of the 107 languages HeliBoard 4.2 supports | Korean, English (US) | The first one in list order is the layout active at first. If you pick none, HeliBoard is not added and the AOSP keyboard, which has no Korean, remains. |
| Screen timeout | Default / 1 minute / 10 minutes / 15 minutes / 30 minutes / 1 hour / 6 hours / Never | Never | Never keeps an always-on terminal's screen on. Default is the Android default (1 minute). |
| Allow ADB | First boot after install only / Always / Off | Off | Off skips the automatic verification after install. The build option only sets the starting state of a new build. "Off" closes ADB once on the first boot of a new build; USB debugging turned on later in Developer options stays on across reboots. "First boot after install only" opens ADB and rooted debugging on the first boot of a new build, closes them once on the next boot, and then leaves them as the user sets them. "Always" opens them on every boot. Use "Always" for development and only on networks you trust. Choosing it asks once more with a warning. |
| System language | Korean / English | Korean | The language on first start. A device you `update` keeps the language its user chose. |
| First-boot setup | As is / Skip | As is | With Skip: on the first start after install or reset, the setup wizards (Google, LineageOS) are marked done and turned off, so the home screen comes up without a network or account. App crash reports, always-on Wi-Fi and Bluetooth scanning, backup, LineageOS statistics and Play Protect app scanning are turned off, and Google usage and diagnostics and location accuracy, which the wizard would ask consent for, stay unconsented. The default time zone is Asia/Seoul. The user can turn them back on in Settings later. |

The option values are not kept in a separate settings file; they are rendered into the device's `/system/bin/npay-adb`, `/system/bin/npay-keyboard` and `/system/bin/npay-defaults` scripts at build time. To see which values an installed device has, run `adb shell grep '^NPAY_' /system/bin/npay-defaults`. They are also recorded as `options` in the build folder's `manifest.json`.

The screen timeout and keyboard values are applied once whenever the set of options changes. Values you change later on the device stay when you `update` to a build with the same options. An `update` to a build with different options applies them once again.

## After you finish

- **Keep the backup zip in two places.** It is the only copy that can take you back to stock. It includes logs with device identifiers, so keep it out of public places.
- **Be careful with USB-C.** While USB debugging is on (always, in an `always` build), USB-C is in PC connection mode, so anyone who plugs in a cable gets a shell, and USB peripherals cannot be used. Before placing the device in a store, rebuild with `first-boot` or `off` and `update`.
- **Do not relock.** The device would very likely fail to boot.
- **To switch to a new build**, build in step 6 and choose `update` in step 7. Data is kept.
- **To use the card reader from an app**, run `python app/scripts/build_sdk.py` to make `out/sdk/npay-hardware-sdk-2.0.0.jar` and its sources jar, and add it to your app. Usage is in the [README](../README.en.md).
- **Before running card checks**, warn people nearby. A sound was heard once after several card checks without a card, and the cause has not been confirmed.

## Using the terminal

You can run the same flow from a terminal without the window, or attach to a window that is already open. Run it in the program folder with the Python environment the launcher created.

```sh
work/mtk-venv/bin/python -m app.cli status        # Windows: work\mtk-venv\Scripts\python.exe -m app.cli status
```

| Command | What it does |
| --- | --- |
| (none) | Continues to the end, asking before each step. Starts at step 1 the first time. |
| `restart` | Clears the checkpoint and starts from step 1. |
| `from <step>` | Starts from that step (`setup test dump unlock backup build install`). |
| `status` | Shows each step's state and the estimated time left. |
| `setup`, `test` | Runs only step 1 (dependencies) or only step 2 (tests). |
| `attach` | Follows the open window's log and answers its questions. |
| `answer <value>` | Answers the question the window is waiting on (`y`/`n` for yes/no, a number for a choice). |
| `stop` | Stops the window's work. |
| `<script> [args]` | Runs `app/scripts/<script>.py` as is (`build_rom enter_fastboot brom_unlock stock_backup install_rom`). |

While the window is open, flow commands (no command, `restart`, `from`, `setup`) go to the window's session and the terminal does not start its own flow. If the window's start screen was not used, the flow first asks for the output folder. The language is set with `--lang ko|en` or `NPAY_LANG`.

## Further reading

- [How it works](how-it-works.en.md): the principle, key code, and must-check items for each step
- [Trial and error log](trial-and-error.en.md): problems hit on the device, failed attempts, decisions, and what is still unverified
- [Troubleshooting](troubleshooting.en.md): causes and fixes by error message
- [README](../README.en.md): current status and how to use the Kotlin SDK
