[한국어](troubleshooting.md) · English

# Troubleshooting

Use this document to look up the message on screen when the installer stops. Each entry gives the **cause** and the **fix**. A `<...>` in a heading is a placeholder that shows up on screen as an actual value, such as a path, a serial, or an error. The sources are the code and the [Trial and error log](trial-and-error.en.md); causes not in the record are marked "not confirmed".

- **What has been verified**: the device steps were run on macOS. The unlock was done on 2026-12-09 with the scripts that came before the current launcher, and there are install records for 22.2 (2026-12-09) and 23.2 (2026-12-14 to 15, `install` and `update`). On Windows, dependency setup (including the WinUSB drivers), the host tests, probe, and the ROM build were confirmed on 2026-12-14; there is no record of unlock or install ([Windows record](trial-and-error.en.md#windows-c-compiler-2026-12-14)). There is no record of running on Linux. `restore` has never been run on a real device.
- **Continuing after a stop**: wherever it stops, a checkpoint is kept. After fixing the cause, press "Next" in the window (in a terminal, run without a command) to continue from the step that stopped. To redo a finished step, press "Back" in the window or run `from <step>` in a terminal. The commands are in [Window and terminal](#window-and-terminal).
- **Paths**: `work/` is relative to the program folder. For a one-line install that is `~/npay-connect` on macOS and Linux and `C:\npay-connect` on Windows (or wherever `NPAY_HOME` points). The downloaded tools, GSI, and HeliBoard are in `toolchain/` and `downloads/` of the temp work folder (by default `npay-connect/` in the OS temp folder, changed on the start screen or with `NPAY_TEMP`).

## Where to look first

| What | Where | Use |
| --- | --- | --- |
| Window log | The "Log" panel at the bottom of the window, `work/logs/window-<date>-<time>-<pid>.log` | Shows step progress and all command output. Each time the window opens, the same text goes to a new file, and only the latest 20 are kept. Running `attach` in a terminal replays the recent log the window holds from the beginning. |
| Errors in the window itself | `work/gui.log` (on Windows `work\gui.log` and `work\gui.err.log`) | Python errors land here when the window does not open or closes suddenly. |
| BROM step logs | `probe-<date>-<time>.log`, `backup-…`, `unlock-…` in the session folder | mtkclient output with the elapsed time on every line. **They contain the ME_ID, SOC_ID, and eMMC CID, so do not post them publicly.** |
| Checkpoint | `work/run-state.json` | Finished steps, output folder, session folder, serial, build, and backup zip location. The `status` command shows it in readable form. |
| Output folder | The folder chosen on the start screen or when the flow starts (default `~/Documents/npay-connect`) | `sessions/` holds the session folders, `backups/` the stock backup zip, and `builds/` the ROM builds. They stay when the program folder is deleted. |
| Windows driver logs | `work\drivers\winusb.log`, `work\drivers\<mode>\stdout.log` and `stderr.log` | WinUSB install results. |

The quickest way to see the current state is this command. It shows the window's state if the window is open, and the checkpoint otherwise.

```sh
work/mtk-venv/bin/python -m app.cli status        # Windows: work\mtk-venv\Scripts\python.exe -m app.cli status
```

## Launcher and tool setup

### The launcher (`NpayConnect.sh`, `NpayConnect.ps1`) stops

| Message | Cause and fix |
| --- | --- |
| `Could not download the code: <URL>` | The one-line install could not download the main branch archive from GitHub. Check the network, proxy, and firewall, and run the one-line command again. |
| `<folder> has .git, so it will not be overwritten. Run NpayConnect.sh in that folder.` | The install location is a git repository. The one-line install replaces all the code in that folder, so it stops. Run `./NpayConnect.sh` in that folder directly (on Windows, `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1`). |
| `<folder> is not empty. Choose another location with NPAY_HOME.` | The install location has files that are not this program (neither `.npay-installed` nor `app/core.py`). Point `NPAY_HOME` at an empty folder as shown below. |
| `Could not download Python: <URL>` | Python 3.12.16 could not be downloaded from the GitHub release. Opening the same URL in a browser tells you whether it is a network problem. |
| `The Python download's SHA-256 does not match (expected <value>, got <value>).` | The downloaded file does not match the hash pinned in `app/toolchain.lock`. It may have been cut off, or a proxy may have returned something else. The file has already been deleted, so run again. Do not edit the hash to get past it. |
| `Unsupported system: <system>`, `toolchain.lock has no Python for <platform>.`, `Unsupported Windows architecture: <architecture>` | The pinned Python exists only for macOS (arm64, x64), Linux x64, and Windows x64. Windows ARM64 runs the x64 Python under emulation. Run on a supported computer. |
| `Could not unpack Python.`, `The downloaded Python does not run.` | The disk may be full, or the temp work folder may not be writable. Check free space and permissions, delete `toolchain/python/` in the temp work folder, and run again. |
| `Could not install requirements.txt.`, `Could not verify the Python environment.` | Packages could not be installed into `work/mtk-venv`, a package (mtkclient, pyserial, pyusb, py7zr, Jinja2, PySide6) cannot be imported, or mtkclient is not the commit pinned in `requirements.txt`. Find the failing package in the pip output in the terminal. If the environment is broken, delete `work/mtk-venv` and run again (it downloads about 1.3 GB again). |

```sh
curl -fsSL https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.sh | NPAY_HOME=~/tools/npay-connect sh
```

```powershell
$env:NPAY_HOME = 'D:\npay-connect'; irm https://raw.githubusercontent.com/nabi-chan/npay-connect/main/NpayConnect.ps1 | iex
```

### Windows blocks the script from running

- **Cause**: the PowerShell execution policy blocks unsigned scripts.
- **Fix**: the one-line command (`irm … | iex`) starts the installed launcher in a new PowerShell with the policy relaxed. When you open the launcher in a folder yourself, run `powershell -ExecutionPolicy Bypass -File NpayConnect.ps1` instead of `.\NpayConnect.ps1`. This relaxes the policy for that run only and does not change system settings.

### The window does not appear

- **Cause**: the launcher starts the window in the background and exits right away. If the window dies while starting, nothing shows on screen.
- **Fix**: read the error in `work/gui.log` (on Windows, also `work\gui.err.log`). If you need to continue without the window, `app.cli` runs the same flow in a terminal ([General guide](general-guides.en.md)).

### `You can't choose a folder inside the program folder (<path>). It is deleted when installation finishes.`

- **Cause**: the output folder (or the tools and downloads folder) asked for on the start screen or when the flow starts was inside the program folder. A one-line install deletes the program folder when it finishes, so it is refused.
- **Fix**: choose a folder outside the program folder. The output folder defaults to `~/Documents/npay-connect` and can be changed with `NPAY_OUTPUT_DIR`. Once chosen, the folder is kept in the checkpoint and not asked again. To change it, clear the checkpoint (`restart`, or the way described in [Window and terminal](#window-and-terminal)).

### Step 1 (Dependencies) cannot get a tool

| Message | Cause and fix |
| --- | --- |
| `Download failed: <URL>` | A network problem. Retrying resumes from the partial `.part` file. |
| `Deleted <name>: its SHA-256 differs from the pinned value (expected <value>, got <value>).` | The downloaded file is damaged or has different content. Retry; if it repeats, check your network. |
| `<name>: no pinned download for this platform (<platform>).` | That tool is not pinned for this OS. |
| `Couldn't unpack <name>: <error>` | Check free space and write permission on the temp work folder, and try again. |
| `Homebrew is missing, so <item> can't be installed. Install https://brew.sh first.` | macOS installs libusb and e2fsprogs with Homebrew. Install Homebrew and run step 1 again. |
| `No package manager found. Please install <item> (<package>) yourself.` | There is no `apt-get` on this Linux. Install the package with your distribution's package manager. |
| Still `[missing]` after `Install the Xcode Command Line Tools? (an installer window opens)` | Run step 1 again after the installer window finishes for it to take effect. |
| `sdkmanager needs Java. Install the tools first.` | The Android SDK needs the JDK. Accept the tool install and try again. |
| "No" to `Accept the Android SDK license? (the full text is in the log)` | The SDK components are not downloaded. They are needed for the ROM build and the Kotlin tests, so accept if you want to build. |
| `Couldn't unpack the command-line tools.` | The downloaded cmdline-tools zip could not be unpacked. Check the disk and permissions and try again. |
| `Python 3.12 wasn't found. Open the app again with the launcher (NpayConnect.sh / NpayConnect.ps1).` | There is no Python to create `work/mtk-venv`. Reopening with the launcher downloads Python first. |
| `The next steps can't run without the Python environment.` | `work/mtk-venv` is missing or broken. Reopen the launcher to create the environment. |
| `Some tools are still missing. The steps that use them will stop.` | Something was declined or failed. Run step 1 again before reaching the step that uses it. |

### `Skipped: no c++`

- **Cause**: step 2 (host tests) found no C++ compiler. The compiler is only used for this test, so it does not stop with an error. The Kotlin test can likewise show `Skipped: needs kotlinc, java and android.jar`.
- **Fix**: go back to step 1 with "Back", or run `setup` again in a terminal. Windows downloads llvm-mingw (about 190 MB) into the temp work folder, macOS installs the Xcode Command Line Tools, and Linux installs `g++`.

## Windows drivers

Windows needs the WinUSB driver for four USB modes: Preloader, BROM, Fastboot, and Fastbootd. Step 1 installs it with `app/scripts/winusb.ps1`. The install was confirmed to finish for all four modes on real Windows (2026-12-14). The failure cases below were checked in the code only.

### `Administrator approval was not given, so no driver was installed.`

- **Cause**: you chose "No" in the User Account Control prompt. Adding drivers to the Windows driver store needs administrator rights. `Not all WinUSB drivers were installed. Still missing: <modes>` follows.
- **Fix**: run step 1 again and choose "Yes" at the prompt. The drivers are installed in advance; the device does not need to be connected.

### `Not all WinUSB drivers were installed. Still missing: <modes>`

- **Cause**: WinUSB was not bound to some of the four modes (Preloader `0E8D:2000`, BROM `0E8D:0003`, Fastboot `0E8D:201C`, Fastbootd `18D1:4EE0`). The installer's hash may not match (`wdi-simple's SHA-256 does not match (<value>).`), or the PC may not be x64 Windows (`The WinUSB helper only runs on 64-bit (x64) Windows 10/11.`).
- **Fix**: read `work\drivers\winusb.log` and the per-mode `stdout.log` and `stderr.log`. After fixing the cause, run step 1 again; modes that are ready are skipped and only the rest are installed.

### The fastboot list is empty

- **Symptom**: the device is in the bootloader but `fastboot devices` shows nothing, or the step 1 checklist keeps showing `Not ready: Fastboot, Fastbootd`.
- **Cause**: Google's `fastboot.exe` only finds devices registered with the Android device interface GUID (`{F72FE0D4-CBCB-407D-8814-9ED673D0DD6B}`). Drivers installed by other tools may lack this GUID, and the checklist also only counts a mode as ready when the GUID is there.
- **Fix**: install the WinUSB drivers in step 1. The drivers this launcher creates put that GUID on the Fastboot modes.

### `Cannot access the Preloader (<error>). Check the WinUSB driver.`

- **Cause**: on Windows the tools talk to the Preloader through WinUSB and libusb instead of a serial port, and WinUSB is not bound to the Preloader mode.
- **Fix**: install the drivers in step 1 and try again. If `libusb was not found. Install requirements.txt (mtkclient).` appears, recreate the Python environment (mtkclient ships the libusb DLL).

## Cannot get into bootloader fastboot

The unlock check, the serial check in the stock backup, and the install bring the device into bootloader fastboot by sending the fastboot selection while the Preloader is briefly visible. A device in fastbootd is rebooted back into the bootloader. On failure it asks `Couldn't enter fastboot. Try again?`, and answering "No" stops with `Couldn't enter bootloader fastboot.` [Source](trial-and-error.en.md#from-preloader-to-fastboot)

### `Timed out. The target device was not found.`

- **Cause**: neither a Preloader nor fastboot appeared within 90 seconds. On this board, USB is not seen in the stock state or on Android with USB debugging off, and the Preloader is visible only for a moment at power-on.
- **Fix**: keep USB-C plugged in and unplug and replug the 12 V adapter. If the screen is off, hold the power button for 3 seconds or more (a short press does not turn it on). Also check that the cable carries data.

### `Timed out. Detected the Preloader but did not get a bootloader fastboot response.`

- **Cause**: the Preloader appeared, but the bootloader did not respond after fastboot was selected. Opening and reading this port often time out. Depending on the state when time ran out, `Timed out.` may instead be followed by `Checking the fastboot response: <error>` or `Requested a reboot from fastbootd to the bootloader.`
- **Fix**: replug the adapter and retry. The tool waits for a newly connected port instead of hammering the same one.

### `More than one USB target. Connect only the target device.`

- **Cause**: devices other than the target are connected in fastboot or Preloader mode (the same goes for `More than one Preloader. Connect only the target device.`, `More than one Preloader port. Connect only the target device.`, and `Expected exactly one fastboot device: <list>`). It stops to avoid writing to the wrong device.
- **Fix**: connect only the one target terminal.

### `Check the fastboot device list: <row>`

- **Cause**: a line of `fastboot devices` is not in the `<serial> fastboot` form. This can happen when it shows a state such as `no permissions` for lack of access. There is no real-device record of this case.
- **Fix**: look at the state on that line and check USB permissions (udev rules on Linux, the driver on Windows).

### `Unexpected device or mode: product=<value>, is-userspace=<value>`

- **Cause**: the connected device is not this board. This board answers `s1551_public_combo` in the bootloader and `Npay_connect` in fastbootd.
- **Fix**: check the certification number on the label (`R-R-Npay-NPC0108`). Do not continue on another device.

### Serial mismatch

| Message | Cause and fix |
| --- | --- |
| `The checkpoint's device (<serial>) differs from the connected device (<serial>).` | A different device from last time is connected. Connect the original device, or to start over with another device, run `restart` and use a new session folder. |
| `The connected device (<serial>) differs from the one in the session's device.json (<serial>).` | The chosen session (backup) does not belong to this device. Pick this device's session folder or zip. |
| `The reconnected device has a different serial.` | Another device was picked up while going from fastbootd back into the bootloader. Connect only the target. |
| "No" to `fastboot devices: <serial>` / `Is this the device you want to work on?` | It stops with `The target device wasn't confirmed.` Connect only the target and try again. |
| `fastboot is missing. Install the tools in the dependency step.` | platform-tools are missing. Install the tools in step 1. |

## BROM entry (pre-unlock backup, unlock)

Step 3 (pre-unlock backup) and step 4 (unlock) go down Preloader → BROM → DA. On failure, `mtkclient exited with code <number>.` appears, and the same output is in the log in the session folder. The sources are [Attempts in order](trial-and-error.en.md#attempts-in-order) and [When crash does not go to BROM](trial-and-error.en.md#when-crash-does-not-go-to-brom).

- If probe fails, it asks `probe failed. Try again?` and retries right away.
- If the backup or the unlock fails, it stops with `Backup failed. See the log in the session folder.` or `Unlock failed. See the log in the session folder.` Find the cause below and press "Next".

### `A 0E8D device is still on USB. Waiting for it to power off.` / repeated `Handshake failed`

- **Cause**: a BROM (`0E8D:0003`) or Preloader (`0E8D:2000`) device left by an earlier attempt is stuck on USB. Starting in that state made the handshake fail again and again, and holding the power button did not clear it.
- **Fix**: unplug the 12 V adapter, and plug it back in when `The 0E8D device is gone. Waiting for a new Preloader.` appears. Use the same order when retrying after a failure.

### Code 4: `Caught in BROM from the start. DA is not loaded without the RAM Preloader. Power-cycle the device.`

- **Cause**: the device was already in BROM at the start. This path has to set up DRAM from the Preloader left in RAM, so it must start from the Preloader.
- **Fix**: unplug and replug the adapter, then try again.

### Code 2: `Came back in a state other than BROM after the crash.` followed by `Could not confirm the BROM handshake. Not moving on to the DA stage.`

- **Cause**: crashing the Preloader (crash mode 0) usually lands in BROM, but sometimes comes back as a new Preloader. In the record, 3 of 9 attempts came back to the Preloader, and after the unlock only 1 of 3 reached BROM. What decides which way it goes has not been confirmed. The tool retries up to three times in one run and never moves on to another crash mode (sending mode 1 once left the device disconnected).
- **Fix**: unplug and replug the adapter and try again. Read-only steps (probe, backup) are fine to repeat many times.

### Code 3: `Could not read the RAM Preloader. DA is not loaded without the DRAM setup.`

- **Cause**: after entering BROM, the Preloader in RAM could not be read, so DRAM cannot be set up. The tool does not load the DA in that state. There is no real-device record of this failure.
- **Fix**: unplug and replug the adapter, then try again. If it repeats, keep the log from the session folder.

### `USBError(None, 'Other error')` while sending the DA

- **Cause**: not confirmed. The first unlock attempt on 2026-12-09 ended like this while sending DA stage 1, before reaching the seccfg comparison and write.
- **Fix**: power-cycling and running the same step again succeeded. [Unlock record](trial-and-error.en.md#unlock)

### `This step can't continue without the administrator password.` / `sudo authentication failed.`

- **Cause**: on macOS a kernel driver holds the BROM interface, so USB access in the BROM steps needs root. You cancelled when the window asked for the administrator password, or the password was wrong three times (`The password is incorrect.`).
- **Fix**: continue again and enter the administrator password. In a terminal, sudo asks directly. `app.cli brom_unlock probe|backup|unlock` also adds sudo automatically on macOS. Running the script directly without root stops with `Run with sudo on macOS: USB access in the BROM stage needs root.` (running mtkclient on its own ends with `[Errno 13] Access denied`).

## Pre-unlock backup

### `<purpose> needs about <n> GB, but only <m> GB is free.` → `Not enough disk space.`

- **Cause**: free space in the target folder is checked before the work. The pre-unlock backup needs about 32 GB in the session folder. Other work is checked with the same message (zip unpacking 34 GB, backup zip 6 GB, `stock-system_a.img` 2 GB, GSI download 5 GB and unpacking 4 GB, build 8 GB, tools 2 GB, Windows C++ compiler 1 GB).
- **Fix**: free up space or put the session folder on another disk. You can answer "Yes" to "Continue anyway?", but if space runs out midway, you have to start over.

### `No such zip: <path>`

- **Cause**: the zip file chosen when asked for the session does not exist.
- **Fix**: pick the zip in the output folder's `backups/` or a session folder again. Choosing a zip unpacks it into `sessions/<zip name>` in the output folder, using about 33 GB.

### `The last pre-unlock backup stopped midway. Files left: <files>`

- **Cause**: the backup stopped before finishing (cable, power, the Stop button, and so on). An eMMC backup cannot be resumed.
- **Fix**: answer "Yes" to `Delete the leftover files and take the backup again from the start?`. The device is not unlocked yet, so deleting them loses nothing.

### `The session has only part of the backup. Use a new session folder or check the files: <path>`

- **Cause**: the session folder has only some backup files, and the checkpoint does not show that this launcher started that backup.
- **Fix**: choose a new session folder or clean up the files in that folder. The tool never overwrites an existing backup (`Existing backups are not overwritten: <files>`).

### The backup without userdata fails (code 6, 7)

- **Symptom**: you chose "Skip userdata" for the scope, and it ends with `Could not find the userdata partition in the GPT.` (code 6) or `Could not read all <value> bytes of USER from offset <value>.` (code 7).
- **Cause**: code 6 is when the userdata location could not be found in the GPT, and code 7 is when reading USER was cut off. There is no real-device record.
- **Fix**: for code 7, replug the adapter and try again. If code 6 repeats, choose "Everything" for the scope.

### It still takes long even without userdata

- **Cause**: the disk of the session folder cannot leave empty ranges (sparse files) (exFAT, FAT, and so on), so after reading the device it fills the userdata range of about 20 GB with zeros. When asking for the backup scope, it warns in advance with `The disk of the session folder (<path>) cannot leave empty ranges (exFAT, FAT, and so on).`
- **Fix**: put the session folder on an APFS, ext4, or NTFS disk and there is no filling time. Making a sparse file on Windows NTFS has not yet been verified on real hardware.

### `Backup check failed.`

- **Cause**: one of the checks on the downloaded files did not pass. The output has a `FAIL  <item>` line. The checks are: boot1 and boot2 size and header, the USER copy's GPT CRCs and the backup GPT at its end, seccfg in v4 format and in the locked state, seccfg and vbmeta_a inside the USER copy matching the separately read files, and (if userdata was skipped) the skipped-range marker matching the GPT.
- **Fix**: before unlocking, take the backup again in a new session folder. After unlocking, the pre-unlock state cannot be read again, so unpack the zip you kept and use that. The flow does not move on to the unlock unless this check passes.

## Bootloader unlock

### `The pre-unlock backup (five files and SHA256SUMS) is missing. Run the 'Pre-unlock backup' step first.`

- **Cause**: the unlock only runs with a pre-unlock backup.
- **Fix**: run the "Pre-unlock backup" step first. Also check whether you picked a different session folder.

### `Stopped without writing to the device.`

- **Cause**: you chose "No" at the warning before writing to the device (`Write to the device?`, default "No"). The unlock and the install (`install`, `update`, `restore`) work the same way. Nothing was written to the device.
- **Fix**: press "Next", read the warning, and choose "Yes". The flow passes the `--confirm` value to the script automatically.
- If running a script directly shows `--confirm <value> is required.`, the confirmation string is missing or wrong. Pass `UNLOCK-SECCFG` (unlock), `ERASE-USERDATA:<serial>` (`install`), `KEEP-USERDATA:<serial>` (`update`), or `RESTORE-A:<serial>` (`restore`) exactly.

### Code 5: `The device's seccfg differs from the saved pre-unlock copy. Not writing seccfg.`

- **Cause**: the seccfg read from the device right before writing does not match the session's `seccfg-before.bin`. Either a different device is connected or the device state changed after the backup.
- **Fix**: check that the connected device and the session folder belong together. It stopped without writing, so the device is unchanged.

### `Not unlocked=yes, secure=no.`

- **Cause**: the values read in the bootloader after the unlock are not as expected. In the real-device record, sending `reset` right after the unlock did not reconnect; only after unplugging and replugging the adapter and entering fastboot did it read `unlocked: yes`, `secure: no`. There is no record of the values staying wrong.
- **Fix**: unplug and replug the adapter and press "Next". If the session has `seccfg-after.bin`, it does not write the unlock again; it shows `The session has an unlock record (seccfg-after.bin). Checking it again from the files.` and only re-reads the bootloader values. If they are still wrong, keep the `unlock-….log` from the session folder and go no further.

### `Checking the unlock record failed.`

- **Cause**: a check on the session files did not pass. Look at the `FAIL  <item>` line in the output. On top of the pre-unlock backup checks, it checks that `seccfg-after.bin` is in the unlocked state and matches `seccfg-before.bin` outside the lock state and the hash range.
- **Fix**: check that the session folder belongs to this device. If the cause is unclear, go no further and keep the logs from the session folder.

### `Couldn't read the unlocked value.`

- **Cause**: you chose "Not sure" for the bootloader state, and the `unlocked` value read in fastboot was neither `yes` nor `no`.
- **Fix**: press "Next" to retry from entering fastboot. Once you choose the bootloader state, it is kept in the checkpoint (`Checkpoint: the bootloader state was recorded as '<state>'.`) and not asked again. If you chose wrong, clear the checkpoint with `restart`. Each step recognizes and reuses the backup files you already have.

## Stock backup

| Message | Cause and fix |
| --- | --- |
| `The session has no pre-unlock backup. Run the 'Pre-unlock backup' step first.` | Check whether you picked a different session folder; if there is none, run the "Pre-unlock backup" step first. |
| `Only some stock recovery files exist. Check: <path>` | Only some of `lpdump-a.txt`, `stock-system_a.img`, `device.json` exist. The tool does not overwrite them (`Existing files are not overwritten: <files>`), so clean up the leftovers and run again. |
| `SHA256SUMS (the hash record from backup time) is missing.` → `Can you confirm the session's backup files are exactly as taken before unlocking?` | This session has no hash record, so it asks whether it may record the current files now. If you are not sure, answer "No" (`Not continuing without a hash record.`). |
| `SHA256SUMS has no digest recorded at backup time for: <files>` | The pre-unlock backup's hash record is incomplete. Pick the original session or zip again. |
| `No LP geometry in super.` and other messages starting with `LP …` | The super metadata in the USER copy is not as expected. The copy may be damaged; run the backup check again and, if needed, unpack it from the zip again. |
| `The serial number is unknown.` | The serial for `device.json` has to be read in fastboot. Bring the device into the bootloader. |
| `Already exists: <path>. Not making a new one.` | A zip with the same name is already in the output folder's `backups/`. That zip is used as is. |
| `<file> in the zip does not match SHA256SUMS. The zip was deleted.` | Reading the zip back after packing and comparing it with `SHA256SUMS` found a mismatch. A zip left under its final name has passed this comparison. Check the disk and run again. |

## Build ROM

### `Some build tools are missing.` → `Can't build without the build tools.`

- **Cause**: one of kotlinc, d8/aapt2, android.jar, the NDK, or java is missing, or e2fsck is missing on macOS or Linux. Windows does only its own check, without e2fsck.
- **Fix**: the build calls the dependency setup again, so accept the installs. On macOS, install e2fsprogs with Homebrew.

### `The image size does not match any known base image.` / `The image SHA-256 does not match any known base image.`

- **Cause**: the build script only accepts bases it recognizes by size and SHA-256: the LineageOS 23.2 20260524 GAPPS and VANILLA releases, the 22.2 20260105 GAPPS and VANILLA releases, and the 22.2 20261207 GAPPS release from ods-releases. It is either a different GSI or a damaged download. The installer does not check the hash itself when it downloads a GSI, so damage shows up here.
- **Fix**: choose the release download from the list. If the downloaded `.7z` is damaged, delete it and the unpacked `.img` from `downloads/gsi/` in the temp work folder and download again.

### `--play <value>: this base is <variant>. Choose a <variant> base image.` / `--lineage <version>: this base is LineageOS <version>. Choose a base image of the chosen version.`

- **Cause**: the Play services (GAPPS/VANILLA) or LineageOS version in the build options does not match the chosen base. The list only shows releases that match the options, so this usually comes from a file picked by hand with "Pick another image".
- **Fix**: pick a base that matches the options, or change the options.

### `A raw EXT4 image is required.` / `The EXT4 image is truncated.` / `The base image's AVB footer is not as expected.`

- **Cause**: the chosen file is not a raw EXT4 GSI, or it is cut off.
- **Fix**: use the `.img` unpacked from the `.7z`. If the download was interrupted, delete it and download again.

### The image editor (ext4img) refuses

| Message | Meaning |
| --- | --- |
| `Unsupported incompat features: <features>`, `Unsupported ro_compat features: <features> (metadata_csum etc.)`, `Unknown compat features: <features>` | The image has EXT4 features turned on that the editor does not handle. It does not handle metadata_csum. |
| `Writing to htree-indexed directories is not supported.`, `Inode <number>: inline_data is not supported.`, `Inode <number>: block-mapped (non-extent) files are not supported.`, `Inode <number>: extended attributes in a separate block are not supported.` | The editor does not support the format of the directory or file being written. |
| `Group <number> descriptor checksum mismatch.`, `Corrupt directory entry.` | The image itself is damaged. |

- **Cause**: if these messages appear after the base check passed, that image uses a feature the editor does not handle.
- **Fix**: use one of the known bases above. Using a new base means changing the editor to support that feature. Do not quietly turn the feature off to get past it.

### `Not enough free blocks (<n> needed).` / `No free inodes.`

- **Cause**: the build does not resize the base image, so the added files must fit in the space left in the base. There is no step that grows the image.
- **Fix**: use a known base with the current set of files. Adding larger files would need an image-growing step. [Base and space record](trial-and-error.en.md#google-services-build)

### `The keyboard APK's SHA-256 does not match the HeliBoard 4.2 release.`

- **Cause**: `downloads/ime/HeliBoard_4.2-release.apk` in the temp work folder is damaged or a different file.
- **Fix**: delete that file and build again; it will ask whether to download it again.

### Other build messages

| Message | Cause and fix |
| --- | --- |
| `A build name can only use letters, digits, '.', '_' and '-' (…): <name>` / `A build named <name> already exists. Enter another name.` | The build folder name breaks the rules or already exists. Enter it again. The default name is `npay-gapps` or `npay-vanilla` for 23.2, with `-22.2` appended for 22.2. |
| `Unknown keyboard language: <code>` | The code is not in `app/scripts/keyboard_languages.json`. Check the codes when building directly from a terminal. |
| `Expected exactly one NDK host toolchain for arm64/API 35.` | NDK r27c is missing, or several versions are mixed. Fetch the Android SDK components again in step 1. |
| `Readback mismatch in the image: <path>`, `Incorrect metadata in the image: <path>` | Reading an added file back out did not match. Check the disk and build again. |
| `Unexpected platform SELinux policy mapping.`, `Unexpected LineageOS version in the image.` | The base content differs from the record. Download the base again. |
| `Build failed.` + `Keeping the unpacked image <path> for the next attempt.` | Find one of the causes above in the output. The next attempt does not unpack the archive again. |

## ROM install and restore

### `The session needs all eight stock backup files and SHA256SUMS.` / `No build in <folder>.`

- **Cause**: install needs both the stock backup and a build. Builds are looked up in the output folder's `builds/`. If there are no builds and you answer 'No' to step 6's `There are no builds. Make one now?`, it stops like this.
- **Fix**: run the "Stock backup" step first, or make a build from the "ROM builds" menu (`app.cli build` in a terminal). You can also run step 6 again and choose 'Build' to make one on the spot. If you deleted the session folder, pick the zip in the output folder's `backups/` when asked for the session.

### `preflight failed.`

The preflight only reads, so nothing was written to the device. Find the cause from the message in the output.

| Message | Cause and fix |
| --- | --- |
| `Missing backup: <name>`, `Incorrect size: <name>`, `Backup digest differs: <name>` | A backup in the session is missing or damaged. Unpack it again from the zip. |
| `The backups belong to a different device.` | The serial in the session's `device.json` differs from the connected device. Pick this device's backup. |
| `Unexpected getvar unlocked (expected yes).` and other `getvar …` messages | The device is locked or the bootloader state is not as expected. Stopping here on a locked device has been confirmed. Run the unlock step first. |
| `Unsupported bootloader product.` | It is not this board. Do not continue. |
| `Exactly the selected fastboot device must be connected.` | Connect only the target. |
| `The release system.img does not match manifest.json.`, `Wrong release profile or base.` | The build folder is damaged or from another profile. Build again. |

### `The last ROM installed is LineageOS <version> and this build is <version>. …`

- **Cause**: 22.2 and 23.2 have different platform signing keys, so changing versions with `update`, which keeps userdata, cannot boot. The last installed version kept in the checkpoint differs from the chosen build's version, so `update` is blocked and it asks for the mode again.
- **Fix**: choose `install` (formats userdata) or `restore`. To keep your data, build again with the same version as the installed one and `update`.
- If the checkpoint has no record, it only warns with `The version of the last ROM installed is unknown. …` and goes ahead with `update`. If the device had a different version installed, it cannot boot, so install again with `install`.

### `The ROM last written to this device is LineageOS <version> and this build is <version>. …`

- **Cause**: `install_rom.py` compared the build's version with the install record in the session folder (`installed.json`) and stopped the `update`. Nothing has been written to the device yet.
- **Fix**: same as above. Use `install` or `restore`, or build again with the same version as the installed one.
- If the session has no install record, it only warns with `Warning: this session has no install record, …` and continues. Devices installed before this check are in that case.

### `<mode> failed. Check the device mode (docs/troubleshooting.md).`

This is when writing (`install`, `update`) stopped partway. The output shows the fastboot error or `<command> failed (exit code <n>).`. Once writing has begun, what to do depends on the power state, the current mode, and the last step that succeeded, so the tool does not restart automatically. [Install script steps](trial-and-error.en.md#install-script-steps)

1. **Find the last step that succeeded.** The order is: switch to fastbootd → `Resizing system_a.` → `Flashing system_a.` → (for `install`) `Formatting userdata as F2FS.` → `Flashing vbmeta_a.` in the bootloader → `Reboot requested.`. If writing `system_a` fails, the format command is never sent.
2. **Check the current mode.** If it shows in `fastboot devices`, `fastboot getvar is-userspace` returns `yes` for fastbootd and `no` for the bootloader. If nothing shows, unplug and replug the adapter to enter the bootloader. The install writes only `system_a`, `vbmeta_a`, and `userdata` and never touches the Preloader or LK, so this way in remains available.
3. **Press "Next".** The install step starts again from entering the bootloader, the preflight, choosing the mode, and the write warning. Choosing the same mode writes again from the beginning.
4. To go back to stock, choose `restore` in step 3.

`Failed to fetch first 1048576 bytes of super partition` while writing `vbmeta_a` is not a failure. fastboot in platform-tools 37 tries a `fetch super` first, this bootloader says it does not know the command, and the write carries on normally. The tool leaves this line out when judging failure. [Device install record](trial-and-error.en.md#2026-12-09-device-install)

### `USB re-enumeration/mode deadline exceeded.`

- **Cause**: switching between the bootloader and fastbootd makes USB disappear briefly and come back, and it did not come back within about 2 minutes. On Windows, the Fastbootd driver may be missing.
- **Fix**: check the current mode as in the steps above and press "Next". On Windows, see [The fastboot list is empty](#the-fastboot-list-is-empty).

### `Insufficient main_a space.` / `Unexpected super size.`

- **Cause**: the `main_a` group has no room to grow the new `system_a`, or super is not this board's size (9,663,676,416 bytes). This has not happened on this device.
- **Fix**: check whether it is a different board. It stops before writing `system_a`, so the device's system is unchanged.

### `Restore failed. Check the device mode (docs/troubleshooting.md).`

- **Cause**: `restore` failed while writing the stock `system_a` or the original `vbmeta_a`. **`restore` has never been run on a real device.**
- **Fix**: check the current mode in the same order as the "failed" entry above, then choose `restore` again. `restore` only brings back slot A's `system_a` and `vbmeta_a`. It does not undo the bootloader unlock, erased user data, or the original allocation of the whole super partition.

## After boot

The installer only writes and reboots; it does not verify the boot (`Reboot requested. The first boot can take a few minutes. …`). Installation is done when the device screen shows the setup wizard or the home screen. [Why boot verification was dropped](trial-and-error.en.md#why-boot-verification-was-dropped-2026-12-15)

### The screen does not move on to the setup wizard or the home screen

- **Cause**: not confirmed. Every recorded install (22.2 `install`, 23.2 `install` and `update`) booted. An `update` over a ROM of a different version cannot boot.
- **Fix**: wait a few minutes. If it still does not work, unplug and replug the adapter to enter the bootloader (this way in remains after the install) and choose `install` or `restore` in the install step. If it was an `update` that changed versions, choose `install`.

### ADB does not show on the PC

- **Cause**: ADB connects over USB only. The "Allow ADB" build option defaults to "Off" (`off`), so USB debugging is off, and while it is off USB-C stays in host mode as on stock, so the PC does not see the device. Wireless 5555 is always closed. [Source](trial-and-error.en.md#after-android-boots)
- **Fix**: turn on USB debugging in Developer options on the device. USB-C switches to PC connection mode without a reboot, and the device appears with the same serial as in fastboot. On 23.2, you have to approve on the device screen at the first connection.

### ADB closed after a reboot (`first-boot` build)

- **Cause**: with ADB built as "First boot after install only" (`first-boot`), USB debugging and rooted debugging are turned on for the first boot of a new build and turned off once on the next boot.
- **Fix**: turn USB debugging back on in Developer options. From then on, the value you set stays across reboots.
- _Closing it on the next boot has only been checked with host shell tests and is not yet verified on real hardware._

### Peripherals plugged into USB-C do not work

- **Cause**: while USB debugging is on, USB-C is in PC connection (device) mode, so peripherals cannot be used. With ADB built as "Always" (`always`), USB debugging is turned back on at every boot.
- **Fix**: turn off USB debugging in Developer options. For an `always` build, build again with `off` or `first-boot` and `update`.

### Checking the install by hand

Turn on USB debugging, approve on the device at the first connection, then look at these values.

```sh
adb -s <serial> shell getprop ro.lineage.version       # the value of the base you built (e.g. 23.2-20260524-GAPPS-EXT4-GSI)
adb -s <serial> shell getprop ro.boot.slot_suffix      # _a
adb -s <serial> shell getprop init.svc.npay-reader     # running
adb -s <serial> shell getenforce                       # Enforcing
adb -s <serial> shell npay-hw identity                 # card reader module identity, e.g. NC1-KIS 0010
```

If `npay-hw identity` fails, an earlier card test may have been cut off and left the module in factory mode. Query it again. [Card reader record](trial-and-error.en.md#four-fixes-found-on-the-device)

### Checking which build options are on the device

- The option values are rendered into the device's `/system/bin/npay-defaults` script at build time. There is no separate settings file.
- With ADB open, `adb -s <serial> shell grep '^NPAY_' /system/bin/npay-defaults` shows `NPAY_BUILD`, `NPAY_ADB`, `NPAY_SCREEN_TIMEOUT` (milliseconds or `default`), `NPAY_KEYBOARD`, `NPAY_SETUP`, and `NPAY_HW_TEST`. On the computer, the build folder's `manifest.json` has them under `options` and `build_id`.

### Connected over wireless debugging, but it drops after `adb root`

- **Cause**: when connected over wireless debugging from Developer options, the port changes when `adb root` restarts adbd.
- **Fix**: find the new port in the `_adb-tls-connect` entry of `adb mdns services` and connect again.

### Looks wrong but is normal

- An Orange State warning shows briefly on every boot, because the bootloader is unlocked.
- The battery may show 0% for a moment before boot finishes. This device has no battery, so a boot script overwrites it to 100% on every boot. [Battery display](trial-and-error.en.md#battery-display)

## Window and terminal

| Message | Cause and fix |
| --- | --- |
| Launcher: `The setup window is already running. From a terminal, use <python> -m app.cli status.` | This program folder's window is already open, so no new one was started. Use that window, or check with `status` in a terminal. |
| Window: `An installer window for this repository is already open (pid <pid>). Use that window.` | Another window for the same program folder holds the session. Use that window. |
| Window: `Couldn't open the terminal connection: <error>. The window still works.` | The session for the terminal to attach to could not be opened. You can keep going in the window. |
| Window: `Writing to the device. Keep this window open until it finishes.` | The window cannot be closed during an unlock or install write. Wait until it finishes. |
| `The window (GUI) is running, so the request goes to the window.` | Expected. To keep the same checkpoint from being changed from two places, the terminal asks the window to do the work. If it is already working, `The window session is already working. Following it.` appears. To work only in the terminal, close the window. |
| `No window (GUI) session is running. …` | `attach`, `answer`, and `stop` need the window to be open. Open the window, or run without a command to continue in the terminal. |
| `The window session refused the request: not running` | `stop` was sent, but there is nothing to stop. |
| `The window session refused the request: You can't stop while writing to the device.` | An unlock or install write is in progress. Wait until it finishes. |
| `No question is waiting for an answer.` | There is no question to `answer`. Check with `status`. |
| `This question has several fields. Answer it with attach.` | Questions with several fields, such as the build options, cannot be answered with `answer`. Use `attach`. |
| `Lost the connection to the window session.` | The window closed or crashed. Read `work/gui.log` and reopen it with the launcher; it asks whether to continue. |
| `Unknown command: <command> (available: …)` / `Unknown step: <step>` | The command, or the step name after `from`, is wrong. The step names are `setup test dump unlock backup install`. The ROM build is not a step but the `build` command. |

There is no need to delete a leftover `work/gui-session.json` by hand. The terminal only treats it as a window session if that pid's process is alive and it can actually attach, and the window cleans up the leftover file when it starts.

Commands for the checkpoint:

- `status`: show the current state
- `restart`: clear the checkpoint and start from step 1. Backups and builds you already have are not deleted.
- `from <step>`: start from that step (`setup test dump unlock backup install`)

In the window, choosing "No" to "Continue where you left off?" when reopening and then "Yes" to "Clear your progress?" clears the checkpoint like `restart` and goes to the start screen. Pressing "Reset" at the bottom left while idle, or the "Start over" button after finishing every step, does the same.

### Changing the window's language

The language is chosen on the start screen and saved in `work/settings.json`. The screens during the flow have no place to change it. To change it without clearing the checkpoint, set `NPAY_LANG=ko` or `en` and open the window again (this value takes precedence over the saved one). The terminal uses `--lang ko|en`.

### `There is no stock backup zip, so the program folder (<path>) was not deleted. It holds the pre-unlock backup.`

- **Cause**: a one-line install deletes the program folder when the flow finishes, but not when the output folder has no stock backup zip or the zip is inside the program folder. The session folder (the pre-unlock backup) may be inside the program folder, and this keeps that backup from being lost.
- **Fix**: move the session folder to another disk, or run the stock backup step again with `from backup` to make the zip. Delete the program folder yourself when you no longer need it.

### The program folder is gone after closing the window

- **Cause**: expected. When a one-line install (a folder with `.npay-installed` and no `.git`) finishes the flow, it announces `Installation is done. Outputs and backups are in <folder>. …`, and when you close the window (in a terminal, when the process exits) it deletes the program folder and the tools and downloads in the temp work folder. `backups/` and `builds/` in the output folder stay.
- **Fix**: to use it again, install again with the one-line command. A folder where you run a cloned repository is never deleted.

## If it still does not work

- Collect the session folder logs, the window logs in `work/logs/`, `work/gui.log`, and the `status` output. When sharing them, mask the serial, ME_ID, SOC_ID, eMMC CID, and IP address.
- If it stopped in a step that writes to the device, do not repeat the same command without knowing the cause. First check the current mode and the last step that succeeded.
- More background is in the [General guide](general-guides.en.md), [How it works](how-it-works.en.md), and the [Trial and error log](trial-and-error.en.md).
