[한국어](general-guides.md) · English

# General guide

This guide is for people who are new to this repository. It covers what the project changes, the risks, the concepts you need, and the path from start to finish with the installer. Step-by-step commands and code are in [How it works](how-it-works.en.md), the problems actually hit and the decisions made are in the [Trial and error log](trial-and-error.en.md), and where to look when you get stuck is in [Troubleshooting](troubleshooting.en.md).

## What this project does

It unlocks a locked Npay Connect payment terminal and installs a LineageOS ROM with a card reader service, so the terminal can be used like an ordinary Android device. Apps can drive the card reader and LEDs through a Kotlin SDK.

| Item | Stock | After |
| --- | --- | --- |
| Operating system | Vendor Android with the stock payment apps | A LineageOS 23.2 GSI (Android 16) with this repository's additions. The previous version, 22.2 (Android 15), can also be picked |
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
- **Never relock.** The install disables boot verification and puts an unsigned system on the device, so relocking would very likely leave it unable to boot. For the same reason, an Orange State warning shows briefly on every boot. This is normal.
- **Warranty and contracts.** This is not a method supported by the manufacturer or by Npay. It may breach your warranty or contract terms; check them yourself.
- **A shell can be opened over USB-C.** While USB debugging is on, anyone who plugs a cable into USB-C can get an ADB shell. The build option's default is Off. Details are in [ADB](#adb).
- **The backup is your only way back.** The backup zip made during this process is the only copy you can return to stock from. It also contains logs with the ME_ID, SOC_ID, and eMMC CID, so do not upload it anywhere public.
- **Windows drivers.** The WinUSB installer (wdi-simple from libwdi) is an unsigned program. It signs the driver catalogs with a local certificate and adds that certificate to "Trusted Root" and "Trusted Publishers".

### What has been verified so far

The detailed record is in the [Trial and error log](trial-and-error.en.md).

- **22.2**: on 2026-12-08..09, one terminal was backed up, unlocked, installed, and boot-checked on macOS arm64. That run used the scripts that came before the current installer.
- **23.2**: on 2026-12-14..15, 23.2 GAPPS was put on with `install` and `update` on macOS, and the boot, USB ADB, and boot scripts were checked.
- **Windows**: on 2026-12-14, step 1 (tools, Android SDK, WinUSB drivers), the step 2 host tests, the step 3 probe, and a 23.2 ROM build were checked on real Windows. The pre-unlock backup, unlock, and install have not been tried on Windows.
- **Not checked**: Linux hosts, `restore` (it has never been run on a real device), whether the stock OS boots after unlocking (the custom ROM went on right after the unlock), running the pre-unlock backup and unlock on a real device with the current `brom_unlock.py`, and Google sign-in and Play Protect certification status.

## Concepts you need

### How a MediaTek device starts: BROM, Preloader, DA

```mermaid
flowchart LR
    BROM["BROM<br>read-only code inside the SoC<br>USB 0E8D:0003"] --> PL["Preloader<br>first bootloader on eMMC<br>USB 0E8D:2000"]
    PL --> LK["LK (bootloader)<br>answers fastboot<br>USB 0E8D:201C"]
    LK --> OS["Kernel and Android"]
```

- **BROM** is code burned into the chip; it cannot be erased or changed. It runs first at power-on, and it is where direct read and write access to storage opens up.
- **Preloader** is the first bootloader stored on the eMMC. It brings up DRAM and starts the next stage. On this terminal, the Preloader appears on USB for a moment at power-on and then goes away.
- A **DA (Download Agent)** is a small program loaded on top of BROM or the Preloader that lets a host read and write the eMMC. This project uses the DA that comes with [mtkclient](https://github.com/bkerler/mtkclient).

This terminal's Preloader checks DA signatures, so a DA cannot be loaded from there directly. Instead, the tools deliberately crash the Preloader to drop into BROM, skip the security check with a public technique (kamakiri), set up DRAM from the same device's Preloader left in RAM, and then load the DA. When the installer says "Cut and restore the device's power", it is to start this sequence from the beginning. The failures that led to this sequence are in the [Trial and error log](trial-and-error.en.md#brom-entry-and-unlock).

### seccfg and bootloader unlock

**seccfg** is a small partition that records whether the bootloader is locked. Lock state 1 means locked and 3 means unlocked. Most Android devices unlock with `fastboot flashing unlock`, but that path is closed on this terminal (`get_unlock_ability` is 0, and Developer options cannot be reached in the stock OS), so the DA changes seccfg directly. Right before writing, it checks again that the device's seccfg matches the copy backed up before unlocking, and does not write if it differs.

### A/B slots, super, and logical partitions (LP)

- **A/B slots**: important partitions exist twice, as `_a` and `_b`. This device boots from slot A and slot B is empty. This project changes slot A only.
- **super and logical partitions**: `system_a`, `vendor_a`, and similar are not real partitions. They are regions defined by metadata (LP, logical partition) inside one large partition called `super`, so they can be resized. The new system is larger than stock, so the installer grows `system_a`. Slot A partitions belong to the `main_a` group and can only grow within that group's limit.

### GSI and system.img

A **GSI** (Generic System Image) is a generic system image built to boot on many devices. It keeps the device's own kernel and vendor and replaces only system, so a new Android can be installed without kernel sources for this board.

This project starts from a LineageOS GSI (raw EXT4) from the misterztr-gsi distribution. The default is 23.2 (Android 16, 20260524 release), and the previous version, 22.2 (Android 15, 20260105 release), can also be picked. It adds the reader service, SELinux rules, the SDK, the defaults scripts, and a keyboard to produce a new `system.img`. The sources of the added files are in the repository's `templates/`, and files whose names end in `.j2` get the build option values filled in at build time. It repackages a third-party GSI, so LineageOS does not officially support this device.

The image is edited in pure Python by `app/scripts/ext4img.py`. So it builds on any operating system without mounting or root, and the same inputs produce the same image.

### AVB and vbmeta

**AVB** (Android Verified Boot) checks at boot that each partition is exactly as signed. The reference it checks against lives in the `vbmeta` partition. A changed system no longer matches the signature, so the installer writes the same device's stock `vbmeta_a` with a "disable verification" flag added. This is only possible when the bootloader is unlocked.

### fastboot and fastbootd

| | bootloader fastboot | fastbootd |
| --- | --- | --- |
| Runs in | LK (the bootloader) | Android's recovery environment |
| `getvar is-userspace` | `no` | `yes` |
| `getvar product` | `s1551_public_combo` | `Npay_connect` |
| Used here for | Checking the unlock state, writing `vbmeta_a` | Resizing and writing `system_a`, formatting `userdata` |

Logical partitions can only be handled in fastbootd, so the installer switches between the two modes. Neither mode on this device will read partition contents back, so the backup goes through BROM and the DA. When the installer says to bring the device into "bootloader fastboot", it means the left-hand mode in the table above.

### SELinux

Android's mandatory access control. Rules decide which files and devices each process may access. The build adds rules to the system policy so the reader service can reach the UART (`/dev/ttyS1`) and the LEDs, and the device boots `enforcing` (rules actually enforced).

### ADB

The tool for opening a shell on an Android device or installing apps from a computer. A few things on this board differ from an ordinary device.

- **USB-C switch**: in the stock state, USB-C is in host mode once Android is up, so a PC does not see it. This ROM switches to PC connection mode when USB debugging is turned on, and back to host mode when it is turned off. Turning it on or off in Developer options takes effect without a reboot. While in PC connection mode, peripherals plugged into USB-C cannot be used.
- **Wired only**: wireless ADB (TCP 5555) is always closed.
- **Approval**: on 22.2 anyone can connect without an approval step, and with rooted debugging on, `adb root` gives a root shell. On 23.2 the first connection must be approved on the device's screen, and `adb root` does not work.
- **Starting state**: the 'Allow ADB' build option only sets the state on a new build's first boot. Values changed in Developer options after that are kept across reboots. The exact values are in [Choosing build options](#choosing-build-options).

### What the eMMC backup means

The eMMC is this terminal's storage. It has a USER area (about 31 GB, where every partition lives) and boot1 and boot2 (4 MB each). The pre-unlock backup reads all three whole, and reads seccfg and `vbmeta_a` once more separately.

- Why **before unlocking**: unlocking changes seccfg, and after that an "exactly stock" copy can never be made again.
- It only reads; nothing is written to the device. Reading the whole USER area takes about 80 minutes.
- The SHA-256 of each file goes into `SHA256SUMS`, and later steps check against that record.
- The stock backup step extracts the recovery files (`stock-system_a.img`, `lpdump-a.txt`, `device.json`) from the USER copy and packs the session folder (about 33 GB) into a zip (about 4 GB). Most of the eMMC is zeros, so it shrinks a lot.

### Where the flow writes to the device

```mermaid
flowchart TD
    S1[1. Dependencies] --> S2[2. Host tests]
    S2 --> S3["3. Pre-unlock backup<br>read-only, about 80 min"]
    S3 --> S4["4. Bootloader unlock<br>writes: seccfg"]
    S4 --> S5["5. Stock backup<br>computer only"]
    S5 --> S6["6. Install ROM<br>writes: system_a, vbmeta_a,<br>userdata on first install"]
    B["ROM build<br>computer only, any time, separate from the steps"] -.->|pick one of the builds| S6
```

## What you need

### Hardware

- The target terminal and its rated 12 V adapter. The terminal has no battery and runs only on the adapter. You will unplug and replug the adapter several times during the process.
- A USB-C cable that carries data. Keep the terminal connected to the computer throughout.
- A Wi-Fi network for the terminal. It is used for the initial setup after the first boot.

### Computer

| Operating system | Status |
| --- | --- |
| macOS (Apple silicon) | The environment used for the device work. Asks for the administrator password in the BROM steps. Homebrew is needed to install libusb and e2fsprogs. |
| macOS (Intel) | Listed in the toolchain but not checked. |
| Windows 10/11 x64 | Checked up to tool setup, tests, and probe ([verified range](#what-has-been-verified-so-far)). Step 1 installs the WinUSB drivers with administrator approval (UAC). |
| Linux x64 | Not checked. libusb, e2fsprogs, and a C++ compiler are installed with `apt-get`. |

### Disk

Leave a generous **50 GB** free. The installer checks the space each step needs and, if there is not enough, asks whether to go ahead anyway (the default is to stop).

| Use | Size |
| --- | --- |
| Pre-unlock backup (session folder) | About 33 GB |
| Backup zip (output folder `backups/`) | About 4 GB |
| Python environment (`work/mtk-venv`) | About 1.3 GB |
| Tools and Android SDK (temp work folder) | About 3.4 GB |
| GSI archive and unpacked image | About 1.1 GB (GAPPS) or 0.9 GB (VANILLA), plus about 3.3 GB unpacked |
| Build output (output folder `builds/`) | 8 GB free is checked before building |

### Time

The installer's estimates add up to a little over two hours, about 80 minutes of which is the pre-unlock backup. Downloading the tools and the GSI takes extra time depending on your network.

## From start to finish with the installer

### Opening the installer

Paste one line into a terminal and run it.

| Operating system | Command |
| --- | --- |
| macOS, Linux | `curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh \| sh` |
| Windows (PowerShell) | `irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 \| iex` |

Answer the launcher's questions with Enter (yes). The launcher does the following.

1. Downloads the code into the program folder (`~/npay-connect` on macOS and Linux, `C:\npay-connect` on Windows). `NPAY_HOME` changes the location. Running it again replaces only the code and keeps `work/` and `out/`.
2. Downloads the pinned Python 3.12 (about 30 MB) into `toolchain/python/` in the temp work folder and checks its SHA-256.
3. Uses that Python to create `work/mtk-venv` and install `requirements.txt` (about 1.3 GB).
4. Opens the installer window and exits. You can close this terminal. If the window is already open, it does not open another one.

The **temp work folder** holds the tools and large downloads (GSI, HeliBoard). By default it is `npay-connect/` in the OS temp folder (`$TMPDIR` or `/tmp` on macOS and Linux, `%TEMP%` on Windows). The start screen's 'Tools and downloads folder' or the `NPAY_TEMP` environment variable changes it. Changing it does not move the tools already downloaded; they are downloaded again in the new place.

If you cloned the repository, run `./NpayConnect.sh` (Windows: `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`) in that folder. `NPAY_YES=1` answers yes to all of the launcher's questions.

### Start screen

![Start screen](screenshots/start-en-light.png)

The first time, the start screen opens.

1. Choose the **language** (한국어/English).
2. Set the **folder for builds and backups** (the output folder). The default is `~/Documents/npay-connect`, and `NPAY_OUTPUT_DIR` changes it. The stock backup zip goes into its `backups/`, ROM builds into `builds/`, and session folders into `sessions/`.
3. If needed, change the **tools and downloads folder** (the temp work folder).
4. Under `What would you like to do?`, choose 'Install on the device' (runs the six steps in order) or 'Build the ROM only' (opens the ['ROM builds' page](#rom-builds)).
5. Press 'Start'.

Neither folder may be inside the program folder, because a one-line install deletes the program folder when installation finishes. Once the output folder is set, a checkpoint is created, and from then on the main screen opens directly without the start screen.

### Using the window

![Installer window](screenshots/main-en-light.png)

- **Step list** (left rail): the six steps and their status (Done, Running, Next, Failed, Skipped, Pending). The current step is highlighted in green. It only shows status; you cannot click to select a step.
- **Overall progress** (lower part of the rail): progress through all six steps as a percentage and a bar.
- **ROM builds menu** (bottom of the rail): opens the 'ROM builds' page. The badge on the menu is the number of builds you have. The page shows a card per build (name, tags such as 'Last installed' or '22.2', a summary of the options, and a 'Folder' button), the builds folder path, and a 'New build' button. While idle you can use it at any time, without the device. See [ROM builds](#rom-builds).
- **Header** (top right): a green step badge (`4 / 6`), the step title and description, and a time on the right. While idle it is the step's estimate (`About …`), while running the time left (`About … left`), and when finished the time it finished.
- **Task card**: the name of the current task and a thin bar. During tasks whose progress is known, such as downloading files, computing hashes, making or unpacking a zip, and reading USER, it shows the size, speed, and time left; otherwise the elapsed time.
- **Do this now** (yellow box): things a person has to do on the device, such as replugging the adapter, show up here. They are recorded in the log as `▶ To do`.
- **Log**: command output and messages pile up here.
- **Next / Stop** (bottom right): while idle it shows the next step, such as `Next: 4. Bootloader unlock`. Pressing it runs **only that one step** and then stops. While a step runs, the same button turns into a red 'Stop'. However, **you cannot stop, or close the window, while it is writing to the device.** During that time `You can't stop while writing to the device.` appears next to the button.
- **Reset** (bottom left, red text): shown only while idle. It asks whether to clear your progress, and 'Yes' clears the checkpoint and goes to the start screen. Backups and builds you already have are kept.
- **Back** (bottom, next to Reset): available only while idle. It moves the next step back by one, so pressing 'Next' runs that step again. Nothing is written to the device. Files you already have are kept, so finished parts are only checked when you run it again. When going back to the unlock or the ROM install, it asks once more and reminds you that what was written to the device stays as it is.
- **Questions and warnings**: questions appear as dialogs. Right before writing to the device, it shows what will be written in red text and asks `Write to the device?`. 'No' (the default) is on the left and a red 'Proceed' is on the right.
- **When something stops or fails**: the reason appears in a dialog and in the log. Fix the cause and press 'Next' to run that step again.

Progress is saved to `work/run-state.json` (the checkpoint) whenever a step or a long sub-task finishes. So you can close the window and pick up again after reopening it.

- If you close the window while a step runs, it asks `Close the window?` (default 'No'); 'Yes' stops the work and closes.
- When you reopen it, it asks `Continue where you left off?`. 'Yes' runs the checkpoint's next step right away. 'No' asks once more, `Clear your progress?` (default 'No'), and 'Yes' clears the checkpoint and goes to the start screen. Backups and build files you already have are kept, and each step recognizes and reuses them. Closing the dialog (Esc) does nothing.
- Once all six steps are done, the 'Next' button becomes 'Start over'. Pressing it asks whether to clear your progress, as above.
- To redo from an earlier step, press 'Back' several times or use `from <step>` in the [terminal](#using-the-terminal).

The language can only be changed on the start screen. To change it from the main screen, delete `language` from `work/settings.json` or set `NPAY_LANG=ko` or `en`, and open the window again.

### Bringing the device into bootloader fastboot

The same instructions appear in step 4, step 5 (when the serial is unknown), and step 6. Keep the 12 V adapter and USB-C connected, and **if Android is running, unplug and replug the adapter; if the screen is off, hold the power button for 3 seconds or more.** When the device is detected, it shows the serial listed by `fastboot devices` and asks whether it is the target device. A serial confirmed once is kept in the checkpoint, and from then on it stops if a different device is connected.

### Step 1: Dependencies

- **What it does**: shows a checklist (`[ok]`/`[missing]`) of the tools needed and installs what is missing. JDK 21, Kotlin 2.1.21, platform-tools 37.0.3 (adb, fastboot), and the Android cmdline-tools are downloaded into `toolchain/` in the temp work folder, each from a pinned URL and checked against a pinned SHA-256. Then sdkmanager fetches the Android SDK components (about 3 GB). On macOS and Linux it checks libusb, e2fsprogs, and a C++ compiler. On Windows it downloads a C++ compiler (llvm-mingw) the same way and installs the WinUSB drivers.
- **What you do**:
  - Answer the question for each item about whether to install it.
  - Answer `Accept the Android SDK license?`. The full text is in the log.
  - On macOS without a C++ compiler, an Xcode Command Line Tools installer window opens. Finish the install, then run this step again ('Back', then 'Next').
  - On Windows, choose 'Yes' when the User Account Control prompt appears.
- Anything you decline only matters in the step that uses it. For example, the C++ compiler is used only for tests. If you continue with something still missing, step 1 is marked 'Skipped'. Without the Python environment you cannot continue.

### Step 2: Host tests

- **What it does**: runs the Python, C++, and Kotlin tests. All card data is synthetic. Tests whose tools are missing are skipped.
- **What you do**: nothing. If a test fails, it asks `Tests failed. Continue anyway?` (default 'No').

### Step 3: Pre-unlock backup

- **What it does**: sets the session folder, checks the BROM path with probe (loads the DA and reads only the partition table), then reads the eMMC. Afterwards it checks the files and writes `SHA256SUMS`. Read-only.
- **What you do**:
  1. Choose a **session folder**. For a new device, keep the default (`sessions/npay-<date>-<time>` in the output folder). If you already have a backup, pick that folder or the backup zip. A zip is unpacked first, using about 33 GB.
  2. Keep USB-C and the adapter connected. On macOS, enter the administrator password.
  3. **probe**: when `Cut and restore the device's power (keep USB-C connected).` appears, **unplug the 12 V adapter, then plug it back in.** If `A 0E8D device is still on USB.` appears, keep the adapter unplugged until it says the device is gone. If it fails, it asks whether to try again. Once it passes, it is not run again.
  4. Choose the **backup scope**.
     - **Everything** (default): USER 31 GB, about 80 minutes.
     - **Skip userdata**: about 11 GB, about 30 minutes. It does not read the user data range (about 19 GB) and leaves it zeroed in the backup file. The partitions used to recover from the unlock and the stock system (super) are still backed up, but restoring stock later will not bring the original user data back. If the session folder is on an exFAT or FAT disk, empty ranges cannot be left, so the file takes the full 31 GB and filling in the zeros takes extra time. On such a disk you are told before you choose.
  5. Choose 'Yes' at `Start the backup?`, and when prompted as in the probe, unplug and replug the adapter.
  6. Do not touch the cable or power until the backup finishes.
- An interrupted backup cannot be resumed. Running it again asks whether to delete the leftover files and reads from the start. The device is not unlocked yet, so nothing is lost.

### Step 4: Bootloader unlock

- **What it does**: unlocks seccfg, then power-cycles the device and checks `unlocked=yes`, `secure=no` in the bootloader. seccfg is the only thing written to the device.
- **What you do**:
  1. Choose the **bootloader state**. Choose 'Locked' if it is locked, 'Already unlocked' if you already unlocked it (this step is skipped), or 'Not sure' if you don't know. 'Not sure' brings the device [into bootloader fastboot](#bringing-the-device-into-bootloader-fastboot) and reads the value directly.
  2. Press 'Proceed' in the device-write warning. From then on it cannot be stopped until the unlock finishes.
  3. When prompted, unplug and replug the adapter (the same BROM entry as in step 3).
  4. After the unlock, [bring the device into bootloader fastboot](#bringing-the-device-into-bootloader-fastboot) and confirm the serial. It is done when `Unlock confirmed.` appears.

### Step 5: Stock backup

- **What it does**: makes the stock slot A recovery files (`stock-system_a.img`, `lpdump-a.txt`, `device.json`) from the USER copy and packs the session folder into `backups/npay-connect-<serial>.zip` in the output folder. It reads the packed zip back and compares it with `SHA256SUMS`. No device needed.
- **What you do**: answer whether to pack the zip (default 'Yes'). If the serial is still unknown, [bring the device into bootloader fastboot once](#bringing-the-device-into-bootloader-fastboot).
- **This zip is the only copy that can take you back to stock.** Keep a copy on another disk too.

### ROM builds

This is not an install step but a separate task. Start it with 'New build' in the 'ROM builds' menu at the bottom of the window's left rail, with 'Build the ROM only' on the start screen, or with `app.cli build` in a terminal. While idle you can do it at any time without the device, and the checkpoint's step does not change. Choosing 'Build a new one…' in step 6, or 'Build' when there are no builds, makes a build the same way.

- **What it does**: asks for the build options, picks or downloads and unpacks the base GSI, downloads HeliBoard 4.2, and builds into `builds/<build name>` in the output folder. No device needed.
- **What you do**:
  1. Choose the **build options**. The values you picked last time are the defaults. Each option is described in [Choosing build options](#choosing-build-options).
  2. Choose the **base GSI**. An image or `.7z` you already have appears at the top of the list; otherwise it downloads the release that matches the chosen options, such as 'Download the GAPPS 23.2 release (SourceForge, …)'. The list only shows entries matching the chosen Play services (GAPPS/VANILLA) and LineageOS version. Downloads go into `downloads/gsi/` in the temp work folder.
  3. Answer whether to download the HeliBoard APK (22 MB, GPL-3.0). If you decline, the stock AOSP keyboard, which has no Korean, remains.
  4. Set the **build name**. It is the folder name under `builds/` in the output folder and the title shown in the list. Only letters, digits, `.`, `_`, and `-` are allowed. The default is `npay-gapps` or `npay-vanilla` for 23.2 and `npay-gapps-22.2` or `npay-vanilla-22.2` for 22.2; if that name exists, the date and time are appended.
- The build takes a few minutes (not counting downloads). If the output folder is on a USB external disk, copying and reading the 3 GB image takes several times longer, and there may be no output meanwhile.
- When the build finishes, the unpacked base image is deleted and the `.7z` is kept. If it fails, the unpacked image is kept for the next attempt.

### Step 6: Install ROM

- **What it does**: reads the device state in the bootloader, checks the image and backup with a preflight, writes with the chosen mode, and reboots. The preflight compares the hashes of the backup files used for writing and restoring (about 1.7 GB) with `SHA256SUMS`, and only checks the size of the pre-unlock USER copy (31 GB). Files that passed once are not reread while unchanged.
- **What you do**:
  1. Choose the **build to install**. There is one option per build (name, GAPPS/VANILLA and version, the ADB option, whether the test app is included, and when it was built) and 'Build a new one…' at the end. The default is the build used last. 'Build a new one…' makes a build the same way as [ROM builds](#rom-builds) and then continues the install. If there are no builds at all, it asks `There are no builds. Make one now?`; 'Build' builds one on the spot and continues, and 'No' stops this step.
  2. [Bring the device into bootloader fastboot](#bringing-the-device-into-bootloader-fastboot) and confirm the serial.
  3. Choose the **install mode**.
     - `update`: replaces this ROM on a device that already has it with a new build of the same release. User data is kept.
     - `install`: first install. Formats `userdata`, erasing everything.
     - `restore`: goes back to the stock slot A ([Going back to stock](#going-back-to-stock)).

     22.2 and 23.2 use different signing keys, so `update` cannot be chosen with a build of a different version from the last one installed (it would not boot). In that case choose `install` or `restore`. If the last installed version is unknown, it only warns and continues.
  4. Press 'Proceed' in the device-write warning. It cannot be stopped until writing finishes. Writing takes a few minutes, and meanwhile the device switches between the bootloader and fastbootd.
  5. When `Reboot requested.` appears, wait for the device to finish booting. The first boot can take a few minutes. **Installation is done when the device shows the setup wizard or the home screen.** The installer does not verify the boot separately. Commands to check it yourself are in [Troubleshooting](troubleshooting.en.md).

### Cleaning up afterwards

When all steps are done, it asks one by one whether to delete the leftover files.

- The session folder unpacked from a zip (default 'Yes'; the zip is kept)
- The session folder that has a backup zip (default 'No')
- Older builds other than the one just installed (default 'No')

For a one-line install, closing the window after that deletes the program folder and the tools and downloads in the temp work folder. The output folder (backup zip, builds, sessions) stays. If there is no stock backup zip in the output folder, the program folder is not deleted, so the pre-unlock backup is not lost, and you are told.

## Choosing build options

![Build options](screenshots/options-en-light.png)

They are asked for on one screen when building. When running `build_rom` directly from a terminal, pass them as the arguments in the right-hand column.

| Option | Values | Default | How to choose | `build_rom` argument |
| --- | --- | --- | --- | --- |
| LineageOS version | 23.2 (Android 16) / 22.2 (Android 15, previous) | 23.2 | Normally use 23.2. Pick 22.2 to `update` a device that already runs 22.2 without wiping data. To switch between the two versions, install with `install` (erases data). | `--lineage 23.2\|22.2` |
| Play services | GAPPS (included) / VANILLA (not included) | GAPPS | Include them if you need the Play Store and Google Play services. The base GSI must be the matching release; otherwise the build stops. | `--play include\|exclude` |
| Keyboard languages | Several of the 107 languages HeliBoard 4.2 supports | Korean, English | The first one in list order is the layout active at first. If you pick none, HeliBoard is not added and the AOSP keyboard, which has no Korean, remains. | `--keyboard-languages ko,en` |
| Screen timeout | Default / 1 minute / 10 minutes / 15 minutes / 30 minutes / 1 hour / 6 hours / Never | Never | For an always-on use, pick 'Never'. 'Default' is the Android default (1 minute). | `--screen-timeout default\|1m\|10m\|15m\|30m\|1h\|6h\|never` |
| Allow ADB | First boot after install only / Always / Off | Off | It only sets the starting state of a new build. 'Off' closes it once on a new build's first boot. 'First boot after install only' turns on USB debugging and rooted debugging on the first boot and closes them once on the next boot. 'Always' turns them on at every boot. All other boots keep whatever the user set in Developer options. 'Always' is for development, so choosing it asks once more with a warning, and 'No' sets it back to 'Off' and asks again. [ADB](#adb) | `--adb first-boot\|always\|off` |
| Hardware test app | Exclude / Include | Exclude | With 'Include', an app that checks audio, wireless, LTE, sensors, camera, screen, touch, and the card reader is installed as a normal app on the first boot. You can uninstall it when you are done ([how to use it](#using-the-hardware-test-app)). Its signing key is created once in `work/keys/` in the program folder. | `--hw-test include\|exclude` |
| System language | Korean / English | Korean | The language on first start. A device you `update` keeps the language its user chose. | `--system-language ko-KR\|en-US` |
| Skip first-boot setup (checkbox) | Unchecked (as is) / Checked (skip the setup wizard and go straight to the home screen, offline, reporting off) | Unchecked | When checked, on the first start after an install or reset, the setup wizards (Google, LineageOS) are marked done and turned off once, so the home screen comes up right away without a network or account. App crash reports, always-on Wi-Fi and Bluetooth scanning, backup, LineageOS statistics, and Play Protect app scanning are turned off, and Google usage and diagnostics and location accuracy, which the wizard would ask consent for, stay unconsented. The time zone is set to Asia/Seoul. All of these can be changed later in Settings. | `--setup normal\|skip` |

The option values are not kept in a separate settings file; at build time they are filled into the device's boot scripts (`/system/bin/npay-adb`, `npay-keyboard`, `npay-defaults`). To see the values on an installed device, run `adb shell grep '^NPAY_' /system/bin/npay-defaults`. They are also recorded as `options` in the build folder's `manifest.json`.

The screen timeout and keyboard values are applied only once each time the set of options changes. So values the user changes later on the device stay when you `update` to a build with the same options, and an `update` to a build with changed options applies them once again.

## After you finish

- **Keep the backup zip in two places.** It is the only copy that can take you back to stock. It comes with logs containing device identifiers, so keep it out of public places.
- **Check USB debugging.** While it is on, USB-C is in PC connection mode, so anyone who plugs in a cable can connect (on 22.2 without approval), and USB peripherals cannot be used. Turn it off in Developer options before placing the device in a store. A build made with 'Always' turns it back on at every boot, so rebuild with a different option and `update`.
- **Do not relock.** The device would very likely fail to boot.
- **To switch to a new build**, make a new build from the 'ROM builds' menu (`app.cli build` in a terminal), then use 'Back' to return to step 6 and choose that build and `update`. You can also make it on the spot with 'Build a new one…' in step 6. Data is kept. If the program folder was deleted, reinstall with the one-line command first.
- **To use the card reader from an app**, run `python app/scripts/build_sdk.py` to make `out/sdk/npay-hardware-sdk-<version>.jar` and its sources jar, and add them to your app. Usage is in the [README](../README.en.md).
- **Before running card checks**, warn people nearby. A sound was heard once after running checks several times without a card, and the cause has not been confirmed yet.

### Using the hardware test app

If you included the test app in the build options, open 'Npay 하드웨어 점검' from the app list.

- **The first screen** lists the items: speaker and mic, Bluetooth, Wi-Fi, LTE, accelerometer, magnetic field, compass, light, camera (one item per camera), screen, touch, reader module, IC, MSR, RF and LED. Tap a row to check only that item; 'Start' at the bottom always checks every item in order.
- **Automatic items** are judged by the app. Speaker and mic passes if a 1 kHz tone played for 3 seconds is recorded at least 12 dB above the noise; Bluetooth and Wi-Fi pass if at least one device or network is found; LTE passes when the SIM is ready and registered on the network; the module check passes when the reader module answers normally. IC, MSR and RF pass if a card is read within 25 seconds; only lengths and types are shown, never card data.
- **Items you look at** (sensors, camera, screen, LED) are answered with 'Yes' or 'No' to the question on screen. Touch passes when you fill every cell of the full-screen grid with your finger.
- **There are three verdicts: passed, failed and skipped.** 'Yes' records passed, 'No' failed, and 'Skip' skipped. A sensor the device lacks is skipped automatically. Results stay on the device, so you can see them again on the first screen and in 'Results', and retry only the failed items. Long-press the title on the first screen to clear them.
- When a card reader item fails, 'Recover reader' on the result screen clears an interrupted check and verifies the module again.

### Going back to stock

Choose `restore` in step 6 to go back to the stock slot A. **`restore` has never been run on a real device.**

1. Go back to step 6 with 'Back' in the window, or run `work/mtk-venv/bin/python -m app.cli from install` (Windows: `work\mtk-venv\Scripts\python.exe -m app.cli from install`) in the program folder. If the program folder was deleted, reinstall with the one-line command first.
2. When asked for the session, pick the stock backup zip in the output folder's `backups/`, or the session folder. A zip is unpacked first, using about 33 GB.
3. Choose `restore` as the install mode and press 'Proceed' in the device-write warning.

What `restore` does and does not do:

- It re-checks the same device's backup by hash, then writes the stock `system_a` in fastbootd and writes the original `vbmeta_a` in the bootloader without changing its verification flags.
- It does not format `userdata`. User data that was already erased does not come back.
- The bootloader stays unlocked. These tools have no way to relock it.
- The full eMMC copy in the backup is for safekeeping. The tools never write it back to the device as a whole.
- Whether the stock OS boots after unlocking has not been checked.

## Using the terminal

You can run the same flow from a terminal without the window, or attach to a window that is already open and answer its questions. Run it in the program folder with the Python environment the launcher created.

```sh
work/mtk-venv/bin/python -m app.cli status        # Windows: work\mtk-venv\Scripts\python.exe -m app.cli status
```

| Command | What it does |
| --- | --- |
| (none) | Continues from the checkpoint to the end. Asks before each step whether to run it (otherwise skips it). |
| `restart` | Clears the checkpoint and starts from step 1. |
| `from <step>` | Starts from that step (`setup test dump unlock backup install`). |
| `status` | Shows each step's state and the estimated time left. |
| `setup`, `test` | Only checks and installs dependencies, or only runs the host tests. |
| `build` | Builds one ROM separately from the install steps. The checkpoint's step does not change. |
| `attach` | Follows the open window's log and answers its questions. |
| `answer <value>` | Answers the question the window is waiting on (`y`/`n` for yes/no, a number for a choice). |
| `stop` | Stops the window's work. |
| `<script> [args]` | Runs `app/scripts/<script>.py` as is (`build_rom build_hwtest enter_fastboot brom_unlock stock_backup install_rom`). |

While the window is open, flow commands (no command, `restart`, `from`, `setup`, `build`) are sent to the window, and the terminal does not start a flow of its own. If the window's start screen was not used, the flow first asks for the output folder. The language is set with `--lang ko|en` or `NPAY_LANG`. When running scripts directly, commands that write to the device need the `--confirm` value given explicitly. Details are in [How it works](how-it-works.en.md).

## Further reading

- [How it works](how-it-works.en.md): the principle, key code, commands, and must-check items for each step
- [Trial and error log](trial-and-error.en.md): problems hit on the device, failed attempts, decisions, and what is still unverified
- [Troubleshooting](troubleshooting.en.md): causes and fixes by error message
- [README](../README.en.md): current status and how to use the Kotlin SDK
