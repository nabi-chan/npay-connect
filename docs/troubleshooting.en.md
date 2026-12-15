[한국어](troubleshooting.md) · English

# Troubleshooting

Use this when the launcher or the install flow stops, and search for the message on screen. Each entry goes **symptom** (message) → **cause** → **fix**. The sources are the code and the [Trial and error log](trial-and-error.en.md); causes not in the record are marked as not confirmed.

- _Not yet verified on real hardware_ marks entries that exist only in the code and have not been run on a real device or OS. Every Windows entry falls under this.
- The real-device records for the device steps (unlock, install) were made on macOS with the scripts that came before the current launcher.
- Wherever it stops, a checkpoint is kept. After fixing the cause, press "Next" in the window (in a terminal, run without a command) to continue from the step that stopped. If you close and reopen the window, it asks whether to continue. To redo a finished step, press Back in the window or run `from <step>` in a terminal (`setup` for step 1 only); if the window is open, it runs there.
- The `work/` path is relative to the program folder: `~/npay-connect` on macOS and Linux and `C:\npay-connect` on Windows for a one-line install (or wherever `NPAY_HOME` points). The tools and the downloaded GSI and HeliBoard are in `toolchain/` and `downloads/` of the temp work folder (by default `npay-connect/` in the OS temp folder, changed on the start screen or with `NPAY_TEMP`).

## Where to look first

| What | Where | Use |
| --- | --- | --- |
| Window log | The "Log" panel at the bottom of the window, `work/logs/window-<date>-<time>-<pid>.log` | Shows step progress and all command output. Each time the window opens, the same text also goes to a new file, and only the latest 20 are kept (notice and warning lines carry the time). A one-line install deletes them with the program folder after installing. Running `attach` in a terminal replays the recent log the window holds from the beginning. |
| Errors in the window itself | `work/gui.log` (on Windows `work\gui.log` and `work\gui.err.log`) | Python errors land here when the window does not open or closes suddenly. |
| BROM step logs | `probe-<date>-<time>.log`, `backup-….log`, `unlock-….log` in the session folder | mtkclient output with elapsed time on every line. **They contain the ME_ID, SOC_ID, and eMMC CID, so do not post them publicly.** |
| Checkpoint | `work/run-state.json` | Finished steps, output folder, session folder, serial, build, and backup zip location. The `status` command shows it in readable form. |
| Output folder | The folder chosen on the start screen or when the flow starts (default `~/Documents/npay-connect`) | `backups/` holds the stock backup zip and `builds/` the ROM builds. They stay when the program folder is deleted. |
| Window session info | `work/gui-session.json` | Address, pid, and auth key the terminal uses to attach to the window. |
| Windows driver logs | `work\drivers\winusb.log`, `work\drivers\<mode>\stdout.log` and `stderr.log` | WinUSB install results. |

The quickest way to see the current state is this command. It shows the window's state if the window is open, and the checkpoint otherwise.

```sh
work/mtk-venv/bin/python -m app.cli status        # Windows: work\mtk-venv\Scripts\python.exe -m app.cli status
```

## Launcher and tools

### `Could not download the code: <URL>`

- **Cause**: the one-line install could not download the main branch archive from GitHub. The network may be down, or a proxy or firewall may block it.
- **Fix**: check the network and run the one-line command again.

### `<folder> has .git, so it will not be overwritten.` / `<folder> is not empty. Choose another location with NPAY_HOME.`

- **Cause**: the one-line install replaces all the code in the install location (`~/npay-connect`, `C:\npay-connect`). It stops rather than delete anything if that folder is a git repository, or if it has no `.npay-installed` marker and holds unrelated files.
- **Fix**: for a git repository, run `./NpayConnect.sh` in that folder directly (on Windows, `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`). For a folder with other files, point `NPAY_HOME` at an empty folder.

  ```sh
  curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh | NPAY_HOME=~/tools/npay-connect sh
  ```

  ```powershell
  $env:NPAY_HOME = 'D:\npay-connect'; irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 | iex
  ```

### `Could not download Python: <URL>`

- **Cause**: the launcher could not download Python 3.12.16 from GitHub. The network may be down, or a proxy or firewall may block GitHub release URLs.
- **Fix**: check the network and run the launcher again. Opening the same URL in a browser helps tell which it is.

### `The Python download's SHA-256 does not match (expected …, got …)`

- **Cause**: the downloaded file does not match the hash pinned in `app/toolchain.lock`. It may have been cut off, or a proxy may have returned something else (such as a sign-in page).
- **Fix**: the launcher has already deleted the file, so run it again. If it keeps happening, try a different network. Do not edit the hash to get past it.

### `Unsupported system` / `toolchain.lock has no Python for <platform>`

- **Cause**: the pinned Python exists only for macOS (arm64, x64), Linux x64, and Windows x64.
- **Fix**: run on a supported computer.

### `Could not unpack Python.` / `The downloaded Python does not run.`

- **Cause**: unpacking or running it failed. This can happen when the disk is full or the program folder is not writable.
- **Fix**: check free space and permissions, delete `npay-connect/toolchain/python/` in the OS temp folder, and run again.

### `Could not install requirements.txt.` / `Could not verify the Python environment.`

- **Cause**: packages could not be installed into `work/mtk-venv`, or the installed mtkclient is not the commit pinned in `requirements.txt`. The launcher only accepts the environment if every package imports and the mtkclient commit matches.
- **Fix**: find the failing package in the pip output left in the terminal. If the environment is broken, delete `work/mtk-venv` and run the launcher again (it downloads about 1.3 GB again).

### Windows blocks the script from running

- **Cause**: the PowerShell execution policy blocks unsigned scripts.
- **Fix**: the one-line command (`irm … | iex`) starts the installed launcher in a new PowerShell with the policy relaxed. When you open the launcher in a folder yourself, run `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1` instead of `.\NpayConnect.ps1`. This relaxes the policy for that run only and does not change system settings.
- _Not yet verified on real hardware._

### The window does not appear

- **Cause**: the launcher starts the window in the background and exits right away. If the window dies while starting, nothing shows on screen.
- **Fix**: read the error in `work/gui.log` (on Windows, also `work\gui.err.log`). To continue without the window, run the same flow with `app.cli` as described in [Using the terminal](general-guides.en.md#using-the-terminal).

### Step 1 cannot get a tool

| Message | Cause and fix |
| --- | --- |
| `Download failed: <URL>` | A network problem. Retrying resumes from the partial `.part` file. |
| `Deleted <name>: its SHA-256 differs from the pinned value (expected …, got …).` | Retry; if it repeats, check your network. |
| `<name>: no pinned download for this platform (<platform>).` | That tool is not pinned for this OS. |
| `Homebrew is missing, so <item> can't be installed.` | macOS installs libusb and e2fsprogs with Homebrew. Install https://brew.sh first and run step 1 again. |
| Still "missing" after `Install the Xcode Command Line Tools?` | Run step 1 again after the installer window finishes. The C++ compiler is only used for tests. |
| `sdkmanager needs Java. Install the tools first.` | The Android SDK needs the JDK. Accept the tool install and try again. |
| Declined the Android SDK licenses | The SDK components are not downloaded. They are needed for the build and the Kotlin tests. |
| `Some tools are still missing. The steps that use them will stop.` | Something was declined or failed. Run step 1 again before reaching the step that uses it. |
| `The next steps can't run without the Python environment.` | `work/mtk-venv` is broken. Recreate it as in the venv entry above. |

## Output folder and program folder deletion

### `You can't choose a folder inside the program folder (<path>). It is deleted when installation finishes.`

- **Cause**: the output folder chosen on the start screen or when the flow starts was inside the program folder. A one-line install deletes the program folder when installation finishes, so it is refused.
- **Fix**: choose a folder outside the program folder. The default is `~/Documents/npay-connect`, and the `NPAY_OUTPUT_DIR` environment variable changes it. Once chosen, the folder is kept in the checkpoint and not asked again; to change it, answer No to "Continue where you left off?" when reopening the window, or clear the checkpoint with `restart`.

### `There is no stock backup zip, so the program folder (<path>) was not deleted. It holds the pre-unlock backup.`

- **Cause**: without a stock backup zip in the output folder, the program folder is not deleted. Session folders default to the output folder, but with an older version or a folder you picked, the pre-unlock backup may be in the program folder's `work/sessions/`, and this keeps it from being lost.
- **Fix**: move the session folder to another disk yourself, or run the stock backup step again with `from backup` to make the zip. Delete the program folder yourself when you no longer need it.

### The program folder is gone after closing the window

- **Cause**: expected. A one-line install (a folder with `.npay-installed` and no `.git`) deletes the program folder and the temp work folder when you close the window after the flow finishes (in a terminal, when the process exits after the flow). `backups/` and `builds/` in the output folder stay.
- **Fix**: to use it again, install again with the one-line command. A folder where you run a cloned repository is never deleted.

## Windows drivers

Every entry in this section is _not yet verified on real hardware._ They are based on the code and the driver install script (`app/scripts/winusb.ps1`).

### I chose "No" in the User Account Control prompt

- **Symptom**: `Administrator approval was not given, so no driver was installed.`, followed by `Not all WinUSB drivers were installed. Still missing: …`
- **Cause**: adding drivers to the Windows driver store needs administrator rights.
- **Fix**: run step 1 (Dependencies) again and choose Yes at the prompt. The drivers are installed in advance; the device does not need to be connected.

### `Not all WinUSB drivers were installed. Still missing: …`

- **Cause**: WinUSB was not bound to some of the four USB modes (Preloader `0E8D:2000`, BROM `0E8D:0003`, Fastboot `0E8D:201C`, Fastbootd `18D1:4EE0`). The installer's hash may not match, or the PC may not be x64 Windows (`The WinUSB helper only runs on 64-bit (x64) Windows 10/11.`).
- **Fix**: read `work\drivers\winusb.log` and the per-mode `stdout.log` and `stderr.log`. After fixing the cause, run step 1 again; modes that are ready are skipped and only the rest are installed.

### The fastboot list is empty

- **Symptom**: the device is in the bootloader but `fastboot devices` shows nothing, or the step 1 check keeps Fastboot or Fastbootd as not ready.
- **Cause**: Google's `fastboot.exe` only finds devices registered with the Android device interface GUID (`{F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}`). Drivers installed by other tools may lack this GUID. The check also only counts drivers that carry it.
- **Fix**: install the WinUSB drivers in step 1. The drivers this launcher creates put that GUID on the Fastboot modes.

### `Cannot access the Preloader (…). Check the WinUSB driver.`

- **Cause**: on Windows the tools talk to the Preloader through WinUSB and libusb instead of a serial port, and WinUSB is not bound to the Preloader mode.
- **Fix**: install the drivers in step 1 and try again. If `libusb was not found` appears, reinstall the Python environment (mtkclient ships the libusb DLL).

### The C++ tests are skipped

- **Cause**: there is no `c++` because the C++ compiler was declined or failed to install in step 1. The compiler is only used for tests, so this does not stop with an error.
- **Fix**: go back to step 1 with Back, or run `setup` in the terminal again, and install the compiler. Windows downloads llvm-mingw (about 190 MB), macOS installs the Xcode Command Line Tools, and Linux installs `g++`.

## Cannot get into bootloader fastboot

The unlock check, the serial check in the stock backup, and the install step bring the device into bootloader fastboot by sending the fastboot selection while the Preloader is briefly visible. [Source](trial-and-error.en.md#from-preloader-to-fastboot)

### `Timed out. The target device was not found.`

- **Cause**: neither a Preloader nor fastboot appeared within 90 seconds. On this board, USB is not seen while Android is running, and the Preloader is visible only for a moment at power-on.
- **Fix**: keep USB-C plugged in and unplug and replug the 12 V adapter. If the screen is off, hold the power button for 3 seconds or more (a short press does not turn it on). Also check that the cable carries data.

### `Detected the Preloader but did not get a bootloader fastboot response.`

- **Cause**: the Preloader appeared but no response came after selecting fastboot. Opening and reading this port often time out.
- **Fix**: replug the adapter and retry. The tool waits for a newly connected port instead of hammering the same one.

### `More than one USB target` / `More than one Preloader port` / `Expected exactly one fastboot device`

- **Cause**: devices other than the target are connected in fastboot or Preloader mode, so it stopped to avoid writing to the wrong device.
- **Fix**: connect only the one target terminal.

### `Unexpected device or mode: product=…, is-userspace=…`

- **Cause**: the connected device is not this board. This board answers `s1551_public_combo` in the bootloader and `Npay_connect` in fastbootd.
- **Fix**: check the certification number on the label (`R-R-Npay-NPC0108`). Do not continue on another device.

### Serial mismatch

| Message | Cause and fix |
| --- | --- |
| `The checkpoint's device (…) differs from the connected device (…).` | A different device from last time is connected. Connect the original device, or to start over with another device, run `restart` and use a new session folder. |
| `The connected device (…) differs from the one in the session's device.json (…).` | The chosen session (backup) does not belong to this device. Pick this device's session folder or zip. |
| `The reconnected device has a different serial.` | Another device was picked up while switching from fastbootd back to the bootloader. Connect only the target. |
| `fastboot is missing.` | platform-tools are missing. Install the tools in step 1. |

## BROM entry (pre-unlock backup, unlock)

Steps 3 and 4 go down Preloader → BROM → DA. The sources are [Attempts in order](trial-and-error.en.md#attempts-in-order) and [When crash does not go to BROM](trial-and-error.en.md#when-crash-does-not-go-to-brom). On failure, `mtkclient exited with code <n>.` appears, and the same output is in the log in the session folder.

### `A 0E8D device is still on USB. Waiting for it to power off.` / repeated `Handshake failed`

- **Cause**: a `0E8D:0003` (BROM) or `0E8D:2000` (Preloader) device left by an earlier attempt is stuck on USB. Starting in that state made the handshake fail again and again, and holding the power button did not clear it.
- **Fix**: unplug the 12 V adapter, and plug it back in when `The 0E8D device is gone. Waiting for a new Preloader.` appears. Use the same order when retrying after a failure.

### Code 4: `Caught in BROM from the start.`

- **Cause**: the device was already in BROM at the start. This path has to set up DRAM from the Preloader left in RAM, so it must start from the Preloader.
- **Fix**: unplug and replug the adapter and retry.

### Code 2: `Came back in a state other than BROM after the crash.` followed by `Could not confirm the BROM handshake.`

- **Cause**: crashing the Preloader (crash mode 0) usually lands in BROM, but sometimes comes back as a new Preloader. In the record, 3 of 9 crashes came back to the Preloader, and after the unlock only 1 of 3 reached BROM. What decides which way it goes has not been confirmed. The tool retries up to three times in one run and never moves on to another crash mode (sending mode 1 once left the device disconnected).
- **Fix**: answer yes when asked to retry, and unplug and replug the adapter as instructed. This step only reads, so repeating it is fine.

### Code 3: `Could not read the RAM Preloader.`

- **Cause**: after entering BROM, the Preloader in RAM could not be read, so DRAM cannot be set up. The tool does not load the DA in that state. There is no real-device record of this failure.
- **Fix**: unplug and replug the adapter and retry. If it repeats, keep the log from the session folder.

### `USBError(None, 'Other error')` while sending the DA

- **Cause**: not confirmed. The first unlock attempt on 2026-12-09 ended like this while sending DA stage 1, before reaching the seccfg comparison and write.
- **Fix**: power-cycling and running the same step again succeeded. [Unlock record](trial-and-error.en.md#unlock)

### `Run with sudo on macOS.` / `This step can't continue without the administrator password.` / `Access denied`, `USBError(5)`

- **Cause**: on macOS a kernel driver holds the BROM interface, so USB access in the BROM steps needs root.
- **Fix**: in the window, enter the administrator password when asked (three `The password is incorrect.` in a row stops it). In a terminal, sudo asks directly. `app.cli brom_unlock probe|backup|unlock` also adds sudo automatically on macOS.

### `OSError: Unable to find libfuse`

- **Cause**: mtkclient failed while loading its optional FUSE mount feature. `brom_unlock.py` runs with that feature turned off, so this error does not appear through it.
- **Fix**: if you ran mtkclient directly, run it through `app/scripts/brom_unlock.py` (or the launcher).

## Pre-unlock backup

### `… needs about <n> GB, but only <m> GB is free.` → `Not enough disk space.`

- **Cause**: the backup session folder needs about 32 GB. Other steps check the same way (zip unpacking 34 GB, backup zip 6 GB, GSI download 5 GB and unpacking 4 GB, build 8 GB, tools 2 GB).
- **Fix**: free up space or put the session folder on another disk. You can answer yes to "Continue anyway?", but if space runs out midway, the backup has to be read again from the start.

### `The last pre-unlock backup stopped midway. Files left: …`

- **Cause**: the backup stopped before finishing (cable, power, the Stop button, and so on). An eMMC backup cannot be resumed.
- **Fix**: answer yes to "Delete the leftover files and take the backup again from the start?". The device is still locked, so nothing is lost.

### `The session has only part of the backup. Use a new session folder or check the files`

- **Cause**: the session folder has only some backup files, and the checkpoint does not show that this launcher started that backup.
- **Fix**: choose a new session folder, or check the files in that folder and clean them up. The tool never overwrites existing backup files (`Existing backups are not overwritten`).

### `Backup check failed.`

- **Cause**: one of the checks on the downloaded files did not pass. The output has a `FAIL <item>`-style line naming it. The checks are: boot1 and boot2 size and header, the USER copy's GPT CRCs and the backup GPT at its end, seccfg in v4 format and in the locked state, and seccfg and vbmeta_a inside the USER copy matching the separately read files.
- **Fix**: before unlocking, take the backup again in a new session folder. After unlocking, the pre-unlock state cannot be read again, so unpack the zip you kept and use that. The flow does not move on to the unlock unless this check passes.

## Bootloader unlock

### `The pre-unlock backup (five files and SHA256SUMS) is missing.`

- **Cause**: the unlock only runs with a pre-unlock backup.
- **Fix**: run the "Pre-unlock backup" step first.

### `Stopped without writing to the device.` / `--confirm … is required.`

- **Cause**: you chose No at the warning before writing to the device (Yes/No, default No). The unlock and the install (`install`, `update`, `restore`) work the same way. If you ran a script directly, its `--confirm` value was missing or wrong. Either way, nothing was written to the device.
- **Fix**: press "Next", read the warning, and choose Yes. The flow passes the `--confirm` value to the script automatically. When running a script directly, pass `--confirm UNLOCK-SECCFG` (unlock), `ERASE-USERDATA:<serial>` (`install`), `KEEP-USERDATA:<serial>` (`update`), or `RESTORE-A:<serial>` (`restore`) exactly.

### Code 5: `The device's seccfg differs from the saved pre-unlock copy. Not writing seccfg.`

- **Cause**: the device's seccfg read right before writing does not match the session's `seccfg-before.bin`. Either a different device is connected or the device state changed after the backup.
- **Fix**: check that the connected device and the session folder belong together. It stopped without writing, so the device is unchanged.

### `Not unlocked=yes, secure=no.`

- **Cause**: the values read in the bootloader after the unlock are not as expected. In the real-device record, sending `reset` right after the unlock did not reconnect; only after unplugging and replugging the adapter and entering fastboot did it read `unlocked: yes`, `secure: no`. There is no record of the values staying wrong.
- **Fix**: unplug and replug the adapter and press "Next". If the session has `seccfg-after.bin`, it does not write the unlock again (`seccfg-after.bin already exists`); it checks the file and only re-reads the bootloader values. If they are still wrong, keep the `unlock-….log` from the session folder and stop there.

### `Couldn't read the unlocked value.`

- **Cause**: you chose "Not sure", and the `unlocked` value read in fastboot was neither `yes` nor `no`.
- **Fix**: retry from entering fastboot. If you picked the wrong bootloader state and it is saved in the checkpoint, clear the checkpoint with `restart`. Each step recognizes and reuses the backup files you already have.

## Stock backup

| Message | Cause and fix |
| --- | --- |
| `The session has no pre-unlock backup.` | Run the "Pre-unlock backup" step first. Also check that you picked the right session folder. |
| `Only some stock recovery files exist. Check: …` | Only some of `lpdump-a.txt`, `stock-system_a.img`, `device.json` exist. The tool does not overwrite them, so clean up the leftovers and run again. |
| `SHA256SUMS is missing.` → `Can you confirm the session's backup files are exactly as taken before unlocking?` | This session has no hash record, so it asks whether it may record the current files now. If you are not sure, answer no (`Not continuing without a hash record.`). |
| `SHA256SUMS has no digest recorded at backup time for: …` | The pre-unlock backup's hash record is incomplete. Pick the original session or zip again. |
| `No LP geometry in super.` and other `LP …` messages | The super metadata in the USER copy is not as expected. The copy may be damaged; run the backup check again and, if needed, unpack it from the zip again. |
| `The serial number is unknown.` | The serial for `device.json` has to be read in fastboot. Bring the device into the bootloader. |
| `Already exists: …. Not making a new one.` | A zip with the same name is already in the output folder's `backups/`. That zip is used as is. |
| zip verification fails | If the zip read back after packing does not match `SHA256SUMS`, the zip is deleted and the step stops. A zip left under its final name has passed verification. Check the disk and run again. |

To use a zip, pick it when asked for the session. It is unpacked into `sessions/<zip name>` in the output folder, using about 33 GB.

## Build ROM

### `Some build tools are missing.` → `Can't build without the build tools.`

- **Cause**: one of kotlinc, d8/aapt2, android.jar, the NDK, or java is missing, or e2fsck is missing on macOS or Linux.
- **Fix**: this step calls the dependency setup again; accept the installs. On macOS, install e2fsprogs with Homebrew (`e2fsck not found (e2fsprogs).`).

### `ModuleNotFoundError: No module named 'jinja2'`

- **Cause**: the build script renders the `.j2` files in `templates/` with Jinja2. A Python environment created before Jinja2 was added to `requirements.txt` does not have the package.
- **Fix**: reopen the launcher or run step 1 (Dependencies). Both try to import Jinja2 and, if it is missing, ask to reinstall `requirements.txt`.

### `The image size does not match any known base image.` / `The image SHA-256 does not match any known base image.`

- **Cause**: the build script only accepts bases it has checked by size and SHA-256: the LineageOS 23.2 20260524 GAPPS and VANILLA releases, the 22.2 20260105 GAPPS and VANILLA releases, and the 22.2 20261207 GAPPS release from ods-releases. It is either a different GSI or a damaged download. The launcher's GSI download does not check the hash itself.
- **Fix**: choose the release download from the list. If an already downloaded `.7z` is damaged, delete it and the unpacked `.img` from `downloads/gsi/` in the temp work folder and download again.

### `--play include: this base is …. Choose a GAPPS base image.`

- **Cause**: the Play services build option and the base release (GAPPS/VANILLA) do not match.
- **Fix**: pick a base that matches the option, or change the option.

### `A raw EXT4 image is required.` / `The EXT4 image is truncated.` / `The base image's AVB footer is not as expected.`

- **Cause**: the chosen file is not a raw EXT4 GSI, or it is cut off.
- **Fix**: use the `.img` unpacked from the `.7z`. If the download was interrupted, delete it and download again.

### The image editor (ext4img) refuses

| Message | Meaning |
| --- | --- |
| `Unsupported incompat features`, `Unsupported ro_compat features: … (metadata_csum etc.)`, `Unknown compat features` | The image has EXT4 features the editor does not handle. It supports filetype, extent, 64bit, flex_bg, and similar, but not metadata_csum. |
| `Writing to htree-indexed directories is not supported.`, `inline_data is not supported.`, `block-mapped (non-extent) files are not supported.`, `extended attributes in a separate block are not supported.` | The directory or file being written uses a format the editor does not support. |
| `descriptor checksum mismatch`, `Corrupt directory entry.` | The image itself is damaged. |

- **Cause**: the 20260105 GAPPS release installed on the device was built with this editor and compared against the earlier build (2026-12-13: all 15 added files identical, `e2fsck -fn` passed). There is no record of building the other two bases with this editor. If an image that passed the base check hits these messages, it uses a feature the editor does not handle.
- **Fix**: use a verified base. Using a new base means extending the editor to support that feature. Do not quietly turn the feature off to get past it.

### `Not enough free blocks (<n> needed).` / `No free inodes.`

- **Cause**: the build does not resize the base image, so the added files must fit in the space left. In the record, with the keyboard added, 2,176 blocks (about 8.5 MB) and 71 inodes were left.
- **Fix**: this does not happen with the current set of files. Adding larger files would need an image-growing step, which does not exist yet. [Base and space record](trial-and-error.en.md#google-services-build)

### `The keyboard APK's SHA-256 does not match the HeliBoard 4.2 release.`

- **Cause**: `downloads/ime/HeliBoard_4.2-release.apk` in the temp work folder is damaged or a different file.
- **Fix**: delete that file and run the build step again; it will ask to download it again.

### Other build messages

| Message | Cause and fix |
| --- | --- |
| `Unknown keyboard language: …` | The code is not in `app/scripts/keyboard_languages.json`. Check the codes when building directly from a terminal. |
| `Expected exactly one NDK host toolchain for arm64/API 35.` | NDK r27c is missing or several are mixed. Fetch the Android SDK components again in step 1. |
| `Readback mismatch in the image`, `Incorrect metadata in the image` | Reading an added file back out did not match. Check the disk and build again. |
| `Unexpected platform SELinux policy mapping.`, `Unexpected LineageOS version in the image.` | The base content differs from the record. Download the base again. |
| `Build failed.` + `Keeping the unpacked image … for the next attempt.` | Find one of the causes above in the output. The next attempt does not unpack the archive again. |

## Install and restore

### `The session needs all eight stock backup files and SHA256SUMS.` / `No build in <folder>.`

- **Cause**: install needs both the stock backup and a build. Builds are looked up in the output folder's `builds/`.
- **Fix**: run the "Stock backup" or "Build ROM" step first. If you deleted the session folder, pick the zip in the output folder's `backups/` when asked for the session.

### `preflight failed.`

The preflight only reads, so nothing was written to the device. Find the cause from the message in the output.

| Message | Cause and fix |
| --- | --- |
| `Missing backup`, `Incorrect size`, `Backup digest differs` | A backup file in the session is missing or damaged. Unpack it again from the zip. |
| `The backups belong to a different device.` | The serial in the session's `device.json` differs from the connected device. Pick this device's backup. |
| `Unexpected getvar unlocked (expected yes).` and similar | The device is locked or the bootloader state is not as expected. Stopping here on a locked device has been confirmed. Run the unlock step first. |
| `Unsupported bootloader product.` | It is not this board. Do not continue. |
| `Exactly the selected fastboot device must be connected.` | Connect only the target. |
| `The release system.img does not match manifest.json.`, `Wrong release profile or base.` | The build folder is damaged or from another profile. Build again. |

### `<mode> failed. Check the device mode`

This is when writing (`install`, `update`) stopped partway. Once writing has begun, what to do depends on the power state, the current mode, and the last step that succeeded, so the tool does not restart automatically. [Install script steps](trial-and-error.en.md#install-script-steps)

1. **Find the last step that succeeded in the log output.** The order is: switch to fastbootd → grow `system_a` → write `system_a` → (for `install`) format `userdata` → write `vbmeta_a` in the bootloader → reboot. If writing `system_a` fails, the format command is never sent.
2. **Check the current mode.** If it shows in `fastboot devices`, `fastboot getvar is-userspace` returns `yes` for fastbootd and `no` for the bootloader. If nothing shows, unplug and replug the adapter to enter the bootloader. The install writes only `system_a`, `vbmeta_a`, and `userdata` and never touches the Preloader or LK, so this way in remains available.
3. **Press "Next".** The install step starts again from entering the bootloader, the preflight, choosing the mode, and the write warning. Choosing the same mode writes again from the beginning.
4. To go back to stock instead, choose `restore` in step 3.

`Failed to fetch first 1048576 bytes of super partition` while writing `vbmeta_a` is not a failure. fastboot in platform-tools 37.0.3 tries a `fetch super` first, this bootloader says it does not know the command, and the write carries on normally. An earlier script once misjudged this line as a failure; it is filtered out now. [Device install record](trial-and-error.en.md#2026-12-09-device-install)

### `USB re-enumeration/mode deadline exceeded.`

- **Cause**: switching between the bootloader and fastbootd makes USB disappear briefly and come back, and it did not come back in time. On Windows, the Fastbootd driver may be missing.
- **Fix**: check the current mode as above and press "Next". On Windows, see [The fastboot list is empty](#the-fastboot-list-is-empty).

### `Insufficient main_a space.` / `Unexpected super size.`

- **Cause**: the `main_a` group has no room to grow the new `system_a`, or super is not this board's size (9,663,676,416 bytes). This has not happened on this device.
- **Fix**: check whether it is a different board. It stops before writing, so the device is unchanged.

### `Restore failed. Check the device mode`

- **Cause**: `restore` failed while writing the stock `system_a` or the original `vbmeta_a`. **`restore` has never been run on a real device.**
- **Fix**: check the current mode in the same order as the "failed" entry above, then choose `restore` again. `restore` only brings back slot A's `system_a` and `vbmeta_a`. It does not undo the bootloader unlock, erased user data, or the original allocation of the whole super partition.

## ADB after boot

Boot verification connects over USB ADB. On boots with ADB on, the boot script switches USB-C to PC connection mode and the device appears with the same serial as in fastboot. Wireless 5555 is not opened. [Source](trial-and-error.en.md#after-android-boots) The "Allow ADB" build option defaults to Off (`off`), so for a build with the default the flow skips boot verification.

Run the verification command in the program folder. Pass the build folder under the output folder's `builds/` as `--release`.

```sh
work/mtk-venv/bin/python -m app.cli install_rom verify-boot --serial <serial> --release <output folder>/builds/<build folder>
```

### `This build turns ADB off, so boot verification is skipped.`

- **Cause**: the build has ADB Off (`off`, the default). ADB is turned off on every boot.
- **Fix**: to verify, turn on USB debugging in Developer options on the device and run the command above. It turns off again at the next reboot. If closing the window deleted the program folder, install again with the one-line command first.

### `Could not find the device over USB ADB.`

- **Cause**: boot has not finished, USB-C is unplugged, or the build predates wired ADB (only wireless 5555 opens). Turning USB debugging off and on after boot does not put USB-C back in device mode (that only happens at boot).
- **Fix**: check the cable and reboot. For an older build, enter the device IP in the next prompt to verify wirelessly. If you need wired ADB, `update` to a current build.

### `Could not connect to <IP>:5555.` (wireless verification of an older build)

- **Cause**: the device and the computer are on different networks, the IP is wrong, or USB debugging is off.
- **Fix**: connect the device to Wi-Fi and recheck the IP in Settings > About phone.

### ADB closed after a reboot (`first-boot` build)

- **Cause**: with ADB set to "First boot after install only" (`first-boot`), ADB and rooted debugging are on for the first boot of a new build and turned off once on the next boot. That is why verification must happen on the first boot after install.
- **Fix**: turn on USB debugging in Developer options; USB-C switches to PC connection mode too, and it stays on across reboots from then on. Then verify with the command above.
- _This option's on-device behavior has only been checked with host shell tests and is not yet verified on real hardware._

### Checking which build options are on the device

- The option values are rendered into the device's `/system/bin/npay-defaults` script at build time. There is no separate settings file.
- With ADB open, `adb -s <serial> shell grep '^NPAY_' /system/bin/npay-defaults` shows `NPAY_BUILD`, `NPAY_ADB`, `NPAY_SCREEN_TIMEOUT` (milliseconds or `default`), and `NPAY_KEYBOARD`. On the computer, the build folder's `manifest.json` has them under `options` and `build_id`.

### `Couldn't confirm boot completion over ADB.`

- **Cause**: it connected, but `sys.boot_completed=1` did not appear within 5 minutes.
- **Fix**: check the device screen. Once it has booted, press "Next"; it asks whether to skip the write and continue from boot verification.

### `verify-boot failed.`

| Message | Meaning |
| --- | --- |
| `SELinux is not enforcing.` | It booted with the policy not enforced. |
| `Missing or disabled Google system packages: …` | A GAPPS build is missing, or has disabled, some of the Play Store, Google Play services, and Google Services Framework. |
| `Unexpected LineageOS release: …` | A different build is on the device. |
| `<prop>=<value>, expected <value>` | The slot, Android version, ABI, or similar is not as expected. |

What is checked and the values seen on the real device are in [Device observations](trial-and-error.en.md#device-observations-2026-12-09).

### `npay-hw identity failed.`

- **Cause**: the card reader module's identity query failed. It is only a warning; the install itself finished. An earlier card check may have been cut off, leaving the module in factory mode.
- **Fix**: query again with `adb -s <serial> shell npay-hw identity`. The record shows `NC1-KIS 0010` (`NC1-KIC 0012` on the KICC unit). [Card reader record](trial-and-error.en.md#four-fixes-found-on-the-device)

### Connected over wireless debugging, but it drops after `adb root`

- **Cause**: with wireless debugging, the port changes when `adb root` restarts adbd.
- **Fix**: find the new port in the `_adb-tls-connect` entry of `adb mdns services` and connect again.

### Looks wrong but is normal

- An Orange State warning shows briefly on every boot, because the bootloader is unlocked.
- The battery may show 0% for a moment before boot finishes. It is overwritten to 100% once boot completes.

## Window session and terminal

| Message | Cause and fix |
| --- | --- |
| Launcher: `The setup window is already running.` | This program folder's window is already open, so no new one was started. Use that window, or check with `status` in a terminal. |
| Window: `Already open` (pid) | Another window for the same program folder holds the session. Use that window. |
| Window: `Couldn't open the terminal connection: …. The window still works.` | The session for the terminal could not be opened. You can keep going in the window. |
| `A window (GUI) session is running, so the terminal does not start its own flow and sends the request to the window.` | Expected. It keeps the same checkpoint from being changed from two places. To work only in the terminal, close the window. |
| `No window (GUI) session is running.` | `attach`, `answer`, and `stop` need the window to be open. Open the window, or run without a command to continue in the terminal. |
| `The window session refused the request: already running` | The window is already working. Follow it with `attach`. |
| `The window session refused the request: not running` | There is nothing to stop. |
| `The window session refused the request: You can't stop while writing to the device.` | An unlock or install write is in progress. Wait until it finishes. The window cannot be closed then either. |
| `No question is waiting for an answer.` | There is no question to `answer`. Check with `status`. |
| `This question has several fields. Answer it with attach.` | Questions with several fields, such as the build options, cannot be answered with `answer`. Use `attach`. |
| `Lost the connection to the window session.` | The window closed or crashed. Read `work/gui.log` and reopen it with the launcher; it asks whether to continue. |
| I want to change the window's language | The language chosen on the start screen is saved in `work/settings.json`, and the window has no place to change it later. Delete `language` from `work/settings.json` or set `NPAY_LANG=ko` or `en`, and open the window again. The terminal uses `--lang`. |

There is no need to delete a leftover `work/gui-session.json` by hand. The terminal only treats it as a window session if that pid is alive and it can actually connect, and the window cleans up the leftover file when it starts.

Commands for the checkpoint:

- `status`: show the current state
- `restart`: clear the checkpoint and start from step 1. Backups and builds you already have are not deleted.
- `from <step>`: start from that step (`setup test dump unlock backup build install`)

In the window, answering No to "Continue where you left off?" when reopening, and then Yes when asked again, clears the checkpoint like `restart` and goes to the start screen.

## If it still does not work

- Collect the session folder logs, the window logs in `work/logs/`, `work/gui.log`, and the `status` output. When sharing them, mask the serial, ME_ID, SOC_ID, eMMC CID, and IP address.
- If it stopped in a device-writing step, do not repeat the same command without knowing the cause. First check the current mode and the last step that succeeded.
- More background is in the [General guide](general-guides.en.md), [How it works](how-it-works.en.md), and the [Trial and error log](trial-and-error.en.md).
