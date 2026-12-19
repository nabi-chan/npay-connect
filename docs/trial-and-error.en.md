[한국어](trial-and-error.md) · English

# Trial and error log

This record started from what happened on 2026-12-08~09 while unlocking one Npay Connect terminal (`s1551_public_combo`, MT6768) from a macOS host and installing a ROM that adds a reader service on top of a LineageOS 22.2 GSI. What happened after that, up to 2026-12-15 (a second device, the KICC terminal; Windows hosts; making LineageOS 23.2 the default version), has been added by topic as well. Only facts and decisions that still hold, and failures worth not repeating, are kept. Dated statements are records of that point in time; where the current behavior differs, it is noted right next to them. Usage is in the [README](../README.en.md); an explanation for first-time users is in the [general guide](general-guides.en.md). References such as "howto §N" and "hardware §N" point to earlier notes from the reference device, removed from the repository on 2026-12-13.

Serial numbers, ME_ID, SOC_ID, eMMC CID, the device's network address, and backup hashes are not kept in the repository.

## Contents

- [USB connection](#usb-connection): from Preloader to fastboot, bootloader values, USB-C and ADB after Android boots
- [Stock backup](#stock-backup): why fastboot cannot read it, the path actually used
- [BROM entry and unlock](#brom-entry-and-unlock): attempts in order, runner, pre-unlock backup, unlock, when crash does not go to BROM
- [Building the image](#building-the-image): assembly, Google services build, 23.2 as the default version, newer security patch
- [Install and recovery](#install-and-recovery): install script steps, why boot verification was dropped, the 2026-12-09 device install
- [Defaults after boot](#defaults-after-boot): USB debugging default, root boot scripts on 23.2, battery display, home screen, Korean keyboard
- [Card reader and LEDs](#card-reader-and-leds): call path, contract, fixes found on the device, stock app comparison, per-VAN firmware, LEDs and buzzer, IR LED
- [Installer](#installer): window controls and the temp work folder, Windows, splitting out the ROM build and window design v3
- [Verification](#verification): host tests, device observations
- [Not yet verified](#not-yet-verified)

### Decisions at a glance

The decisions in this record, in date order. Who made each one and why is in its section.

| Date | Decision | Section |
| --- | --- | --- |
| After unlock | Do not relock, and do not touch LK (Orange State warning). | [Decisions after unlock](#decisions-after-unlock) |
| No date recorded | The Android 15 base with the 2026-12 patch (20261207) is only built as a trial, not installed. | [Looking for a newer security patch](#looking-for-a-newer-security-patch) |
| No date recorded | Remove four entries (`theme_style` and others) from the default keyboard settings. | [Korean keyboard](#korean-keyboard) |
| 2026-12-13 | USB debugging is set by the build option `--adb`, with `off` as the default. | [How the USB debugging default changed](#how-the-usb-debugging-default-changed) |
| 2026-12-13 | Confirm with a warning dialog (default No) before writing to the device. | [Install script steps](#install-script-steps) |
| 2026-12-13 | Cut the window buttons down to "Next" and "Stop", and gather large files in the OS temp folder. | [Window controls and the temp work folder](#window-controls-and-the-temp-work-folder-2026-12-13) |
| 2026-12-13 | The keyboard layout list is set by the build option `--keyboard-languages`. | [Korean keyboard](#korean-keyboard) |
| 2026-12-13 | Image editing moves from debugfs to a pure Python editor (`ext4img.py`). | [Starting point and assembly](#starting-point-and-assembly) |
| 2026-12-14 | Remove the battery icon hiding option (`--battery-icon`). | [Battery display](#battery-display) |
| 2026-12-14 | The KICC unit's home screen layout and keyboard settings (number row, vibration, key sound) become defaults. | [Default home screen layout](#default-home-screen-layout-2026-12-14), [Korean keyboard](#korean-keyboard) |
| 2026-12-14 | Open the reader socket to every app that uses the SDK. | [Call path](#call-path) |
| 2026-12-14 | Also keep the window log in `work/logs/`. | [Windows fixes](#windows-fixes-2026-12-14) |
| 2026-12-14~15 | The USB-C switch follows USB debugging, and the build option sets only the starting state of a new build. | [After Android boots](#after-android-boots) |
| 2026-12-15 | LineageOS 23.2 becomes the default version; 22.2 stays as the previous version. | [23.2 as the default version](#232-as-the-default-version-2026-12-15) |
| 2026-12-15 | Remove the ADB boot verification at the end of the install. | [Why boot verification was dropped](#why-boot-verification-was-dropped-2026-12-15) |
| 2026-12-15 | Take the ROM build out of the install flow into the 'ROM builds' menu and `app.cli build`; step 6 ROM install picks one of the builds or builds on the spot. The window moves to the v3 design (a single green accent). | [Splitting out the ROM build and window design v3](#splitting-out-the-rom-build-and-window-design-v3-2026-12-15) |
| 2026-12-20 | Add the `npay-ir` service, which keeps the IR LED on while the mono camera (ID 0) is open, and leave Aperture unchanged. | [IR LED and the mono camera](#ir-led-and-the-mono-camera-2026-12-20) |

## USB connection

### From Preloader to fastboot

When a powered device is connected over USB-C, the Mac only briefly sees `0e8d:2000 MT65xx Preloader`. At that point `fastboot devices` and the ADB list are empty.

- Opening or reading the Preloader port times out, or macOS returns `Device not configured`. Instead of retrying the same handle, wait for the next newly connected port.
- Send the fastboot selection request only after actually reading the boot mode selection signal. This sequence became `app/scripts/enter_fastboot.py`.
- The USB identifier is only a cue to start watching. Success is judged by the response to a fastboot command. howto §3 and §8
- A device with the screen off only turns on if the rated adapter is plugged in and the power button at the top left is held for 3 seconds or more. A short press does not turn it on. [Npay power-on guide](https://guide.naverfincorp.com/27d6e3d1c00b8117bc44eee175159cff)

### Values the bootloader reports

| getvar | Measured |
| --- | --- |
| product | bootloader `s1551_public_combo`, fastbootd `Npay_connect` |
| is-userspace / current-slot | bootloader `no` / `a`, fastbootd `yes` / `a` |
| unlocked / secure | before unlock `no` / `yes`, after unlock `yes` / `no` |
| partition-size:vbmeta_a | `800000` (hex, 8,388,608 bytes) |
| partition-size:super | `240000000` (hex, 9,663,676,416 bytes) |
| has-slot:system | unsupported response |

`partition-size` comes back as hex with no prefix. Automatic base detection can read `800000` as decimal, so it is always treated as hex, prefix or not. Because `has-slot:system` is unsupported, install preconditions are checked with `current-slot` and fastbootd's `is-logical:system_a`.

### After Android boots

In the stock state, USB-C no longer enumerates on the Mac once LineageOS is up. It does enumerate in Preloader (`0e8d:2000`), BROM (`0e8d:0003`), bootloader fastboot (`0e8d:201c`), and fastbootd. So at first ADB reached a booted device only over the network.

- **Cause (2026-12-14)**: a hardware switch, `/sys/class/xcusb_class/usbsel_device` (`1:usb device 0:host mode`), sits in front of the board's USB-C, and the stock image leaves it in host mode (`cur:0`). With USB debugging on, the software side was all ready (`sys.usb.config=adb`, gadget UDC `musb-hdrc`, `sys.usb.ffs.ready=1`), but the controller was `not attached`. Writing `1` as root made it `configured` at once, and USB ADB showed up on the Mac as `0E8D:201C`. The same class also has `hub_power_on` and `rj9_power_out`, and the stock `naverInit.sh` still has commented-out code that flipped this switch after boot.
- **Now (2026-12-15)**: the USB-C switch follows USB debugging. init starts `npay-usb` (root, `npay_boot`) whenever `sys.usb.config` changes; with `adb` among the USB functions it puts the switch in device mode (1), otherwise in the stock host mode (0). Turning it on or off in Developer options takes effect without a reboot. Wireless 5555 is always closed (`service.adb.tcp.port=0`, restarting adbd if it already runs, `npay-adb`). While in device mode, USB peripherals on USB-C cannot be used. At this point step 7 boot verification connected over USB ADB with the same serial as fastboot (boot verification was removed the same day; see [Why boot verification was dropped](#why-boot-verification-was-dropped-2026-12-15)).
- **Checked on the device (2026-12-15, 23.2 GAPPS, ADB `always`, update)**: after boot `npay-usb` had run, the switch was `cur:1` with `sys.usb.config=adb`, and all four boot scripts had finished. When the user turned USB debugging off in Developer options, the device left the Mac's USB device list within about a second (host mode); turned back on, it reappeared as `Npay_connect` within 10 seconds and ADB connected (device mode). 23.2 has `ro.adb.secure=1`, so the first connection was approved on the device.
- **How it changed (2026-12-14 to 15)**: at first `npay-adb` used device mode only on boots with ADB on, so in an `off` build turning on USB debugging by hand did not make the device visible to a computer, and it turned off again on the next boot. The user considered "always device mode", then chose "follow USB debugging" because the former makes USB-C peripherals unusable. At the same time the build option became the starting state of a new build only, and USB debugging changed by the user afterwards stays across reboots ([How the USB debugging default changed](#how-the-usb-debugging-default-changed)).

#### Records from the wireless ADB days

These are records from before the USB-C switch was found (before 2026-12-14). Wireless 5555 is now always closed.

- The stock vendor `init.project.rc` sets `service.adb.tcp.port` to 5555 on userdebug builds. The GSI is userdebug with `ro.adb.secure=0`, so with USB debugging on, TCP 5555 accepts connections without authorization.
- **Anyone on the same network can get an ADB shell.** With "Rooted debugging" in developer options also on, they get root too. The user first decided to leave this as is. How the default changed after that is in [How the USB debugging default changed](#how-the-usb-debugging-default-changed). At the time, the advice was to turn USB debugging off before connecting to an untrusted network.
- Turning USB debugging off closes 5555, and the device then only answers ping. Turning it back on reopens it without a reboot. Once, this was mistaken for a disconnect caused by `adb root`.
- When connected through wireless debugging, the port changes when `adb root` restarts adbd. Find the new port in the `_adb-tls-connect` entry of `adb mdns services`.
- Entering the bootloader with `adb reboot bootloader` brings up USB fastboot. You can reflash without pulling power.
- Driving the screen with `input swipe` or `uiautomator` moves what the user is looking at. Read and write values with `settings`, `getprop`, and `dumpsys`, and ask the user for toggles that only exist on screen.

## Stock backup

### fastboot cannot read it

Both fastboot modes were tried while locked. Zero bytes came back.

- bootloader: `getvar max-fetch-size` is unsupported, and `fastboot fetch vbmeta_a` also ended with an unsupported error.
- fastbootd: answered `max-fetch-size` with `fetch not supported on user builds`. Reading the first 4KiB of `vendor_boot_a` and `system_a` also failed. [AOSP fastbootd fetch conditions](https://source.android.com/docs/core/architecture/bootloader/fastbootd)

A size query such as `partition-size` is not evidence that the contents were read. Backup names and hashes are given only to files whose data was actually read and whose size was checked.

### No vendor-published tool

On 2026-12-08, Npay and manufacturer public materials were searched for a tool that reads out this terminal's stock OS. There was none.

- National Radio Research Agency registration: model `Npay connect 1`, derived model `Npay connect Face 1`, certification number `R-R-Npay-NPC0108`, manufacturer Hanasis. The fastboot product name is not in the registration, so the physical cross-check is the certification number on the body label. [Certification record](https://www.rra.go.kr/ko/license/A_b_popup_keyno.do?key_no=R-R-Npay-NPC0108)
- Searching the Hanasis download center for `Npay`, `NPC0108`, `S1551`, and `네이버` returned 0 results each. In the same search, `백업` returned 2, so search itself worked. HanaRecovery is for Windows POS and kiosks. [Download center](https://www.hanasis.com/ko/support/download.aspx) · [HanaRecovery](https://hanassos.com/hanarecovery/)
- No official source for a DA for this model was found either. In practice `MTK_DA_V5.bin`, bundled with mtkclient, was used.

### The path actually used, and storage

The whole eMMC was read before unlock through the BROM/DA path (next section). From that USER copy, `app/scripts/stock_backup.py` produces `stock-system_a.img`, `lpdump-a.txt`, and `device.json` for the install script.

- macOS has no `lpdump`, so the script verifies super's LP metadata (10.2, 3 slots) down to the checksums and writes it in the same format as lpdump. It has not been compared with real output from AOSP `lpdump`.
- This device's stock `system_a` is 1,649,479,680 bytes (`0x62511000`), different from the reference device's 1,679,482,880 bytes. So the backup checker computes the length from the system_a sector range in the same device's `lpdump-a.txt` rather than a fixed size. The extracted image starts with the EROFS magic. main_a has 7 members and a group limit of 9,661,579,264 bytes.
- The session folder was 33GB, so the user compressed it into `unlock-20261208-183704.zip` (4.0GB) and deleted the folder. The zip is kept outside the repository. **This zip is the only copy that can take the device back to stock.** The current setup helper packs the session in the stock backup step into `backups/npay-connect-<serial>.zip` in the output folder, then reads it back and checks it against the hash record.
- `install_rom.py` verifies the backup folder's files by hash, so the zip must be extracted before install or restore. Extraction needs 33GB. It was extracted temporarily for each flash and the extracted folder deleted afterwards; hash verification passed every time.

The stock software was also pulled from the same USER copy. `system_a`, `system_ext_a`, `vendor_a`, and `product_a` were cut out using super's LP metadata, the EROFS images unpacked, and the `NaverFactory`, `nPayment`, `Midtest_S1551`, and `nPayConnect` APKs decompiled with JADX. The decompiled output and `NaverFactory`'s MCU firmware assets are kept in the gitignored `archived/stock-analysis/`; the cut partitions were deleted for space. The comparison results are in [Card reader and LEDs](#card-reader-and-leds).

## BROM entry and unlock

Before unlock this device reported `unlocked=no`, `secure=yes`, and `flashing get_unlock_ability` was `0`. The stock OS gave no access to Settings or developer options, so there was no standard fastboot unlock path. So on macOS the path went down Preloader → BROM → DA, first read the whole pre-unlock eMMC, and changed seccfg's lock state from 1 to 3. The flow matches howto §5–8; this section records what differed on macOS and the attempts that failed.

The only thing written to the device was the seccfg partition. Format All, RPMB/efuse writes, manual byte patches to seccfg, and another device's Preloader were not used.

### Environment

| Item | Value |
| --- | --- |
| Host | macOS arm64, Python 3.12 venv, libusb (pyusb) |
| mtkclient | 2.1.4, commit `f591dcffa90684ea6e6973c373dd06a8a0a5c640`. A different commit from the Windows case in howto (`cd25cf9c…`). |
| DA | `MTK_DA_V5.bin` bundled with mtkclient (XFlash) |
| Device | MT6768/MT6769, HW code 0x707, eMMC USER 0x748000000, boot1/boot2/RPMB 0x400000 each, 52 GPT entries |
| Power | 12V adapter and USB-C connected together. No volume buttons |

### Attempts in order

| Attempt | Result | Action |
| --- | --- | --- |
| mtkclient import | `OSError: Unable to find libfuse` | The runner disables only the FUSE mount feature with `sys.modules["mfusepy"] = None`. |
| DA directly from Preloader | target config was 0x0 (SBC, SLA, DAA all False), yet DA stage 1 was rejected with `DAA_SIG_VERIFY_FAILED (0x7024)`. | What Preloader reports differs from how it behaves. You have to go down to BROM. |
| DA from BROM after crash | After `upload_data failed … 0x1d18`, it re-enumerated as `0E8D:0003` and the BROM handshake succeeded (target config 0xe0). It got through DA stage 1 and sync, but stopped at stage 2 with `No preloader given` and no DRAM setup. | BROM reports SBC/SLA/DAA as False, so mtkclient skips RAM Preloader extraction. Extraction has to be called explicitly. |
| kamakiri from BROM (not root) | `[Errno 13] Access denied`, `USBError(5)` | The macOS kernel CDC driver holds the interface. Run with sudo. |
| `read32(0x200000)` from Preloader | `CRYPTO_INIT_FAIL (0x1000)`. The crash that followed never reached BROM and ended with `Device disconnected`. | This path was abandoned. From Preloader, only crash. The same symptom has also appeared without `read32`, so `read32` cannot be singled out as the cause. |
| Same path with sudo | kamakiri passed, 321,628-byte RAM Preloader extracted, DRAM set up, DA stage 2, eMMC info and GPT read | This path was used for the backup and unlock afterwards. |

After a failed attempt, a stuck `0E8D:0003` or `0E8D:2000` device stayed on USB, and the next run kept hitting `Handshake failed`. Holding the power button did not clear it; the 12V adapter had to be unplugged. So the runner waits for a new Preloader only after confirming that the `0E8D` device has disappeared from USB.

### Runner

The mtkclient source was left untouched; two methods were swapped in before running. This forces the sequence below the first time a DA command sets up the device. mtkclient's `--crash` option is not used by DA commands, so it could not do the job.

```python
def configure_da(self, mtk):
    if mtk is None or mtk.reinited or mtk.config.preloader is not None:
        return _configure_da(self, mtk)
    if mtk.config.is_brom:
        sys.exit(4)                 # RAM Preloader가 없는 상태. 전원을 다시 넣는다.
    mtk = mtk.crasher()             # Preloader → BROM (0x1d18 오류 뒤 0003 재열거)
    if not mtk.config.is_brom:
        sys.exit(2)
    mtk = mtk.bypass_security()     # kamakiri, mt6768_payload.bin. macOS에서는 root 필요
    self.mtk = mtk
    preloader = self.dump_preloader_ram(write_preloader_to_file=True)
    if not preloader:
        sys.exit(3)
    mtk.config.preloader = preloader  # 같은 기기의 EMI로 DRAM 설정
    return _configure_da(self, mtk)
```

For `0E8D:2000` only, `usb.core.Device.is_kernel_driver_active` was made to return False. The Preloader stage communicated without root, and detaching the kernel driver makes the device re-enumerate, which can miss the short Preloader window. The BROM stage detaches the driver as usual.

The device work was done with a runner and command lists kept in `archived/unlock-runner/` (gitignored), then moved into a single file, `app/scripts/brom_unlock.py`. In the move it gained subcommands (`probe`, `backup`, `check`, `unlock`), reads the seccfg and vbmeta_a locations from the USER copy's GPT instead of fixed offsets, and refuses to overwrite existing backups and `seccfg-after.bin`. In the moved script, `check` was verified against the real backup and `probe` on the same, now unlocked, device. `backup` and `unlock` have not been run on the device since the move.

### Pre-unlock backup

```
printgpt
r seccfg ./seccfg-before.bin
r vbmeta_a ./stock-vbmeta_a.bin
rf ./emmc_boot1.bin --parttype boot1 --length 0x400000
rf ./emmc_boot2.bin --parttype boot2 --length 0x400000
rf ./emmc_user_full.bin
```

Without a length, `rf --parttype boot1` tries to use the USER size, so `--length 0x400000` was given explicitly. Reading 31,272,730,624 bytes of USER took about 80 minutes. In the howto case the USER/boot1/boot2 copies were taken **after** the lock change; this time all of them were read **before** it.

Before writing, the following was checked from the files alone, and the unlock would not proceed if any check failed.

- boot1 and boot2 are 4,194,304 bytes each, have the `EMMC_BOOT` header, and are identical.
- The USER copy's GPT header CRC and entry CRC match, the backup GPT is in the copy's last sector, and 52 partitions are read.
- `seccfg-before.bin` is v4 (magic `4d4d4d4d`), lock state 1, dm-verity state 0.
- The seccfg (0x18000000) and vbmeta_a (0x8208000) ranges inside the USER copy are byte-identical to the separately read files.
- `boot_a` starts with `ANDROID!`, `stock-vbmeta_a.bin` with `AVB0`, and `super` with the LP geometry magic.

On slot B, `boot_b`, `vendor_boot_b`, `md1img_b`, and `vbmeta_b` were zero-filled, and `userdata` was mostly zeros. There is no independent evidence to distinguish this from read errors, but the log shows no read errors, and slot A and the security partitions contain data.

### Unlock

```
da seccfg unlock
r seccfg ./seccfg-after.bin
```

Right before `da seccfg`, the device's seccfg was read again and compared with `seccfg-before.bin`; if they differed, the script would stop without writing. This guards against a different device being connected or the state having changed. `--critical` was not passed.

| Time (12-09) | Result |
| --- | --- |
| 09:19 | Ended with `USBError(None, 'Other error')` while sending DA stage 1. It never reached the seccfg comparison or write. The cause was not identified. |
| 09:30 | Power was cycled and the same script run again. Comparison match, `Detected V4 Lockstate`, `Successfully wrote seccfg`, and the re-read took 28 seconds in total. |

`seccfg-after.bin` is v4, lock state 3, dm-verity state 0. It differs from the pre-unlock file in 33 bytes within 0xc~0x3b: the lock state field and the hash range after it. Sending `reset` without root to the device running DA did not connect, so the 12V adapter was unplugged and replugged, the device entered via `app/scripts/enter_fastboot.py`, and it read `unlocked: yes`, `secure: no`, and `lks = 0` from `oem lks`.

### When crash does not go to BROM

The moved `brom_unlock.py probe` was run twice on the unlocked device.

| Time | Result |
| --- | --- |
| 09:41 | With crash mode 0, everything up to `0x1d18` matched the successful log. Then the device came back as a new Preloader (0x0) instead of BROM (target config 0xe0), and when mtkclient sent crash mode 1 by default it ended with `Device disconnected`. |
| 09:45 | After fixing the script. The first crash(0) came back to Preloader again, and the second crash(0) in the same run entered BROM. It went through kamakiri, RAM Preloader extraction, DRAM setup, and DA stage 2, and read 52 GPT entries. 26 seconds total. |

The script was fixed based on this. It uses crash mode 0 only, retries up to 3 times when the device comes back as Preloader, and if it still is not BROM it exits with code 2 instead of moving on to modes 1~3. Every log line gets an elapsed time. When going to BROM, the new device appeared about 1.0 seconds after `0x1d18`; coming back to Preloader took about 6.7 seconds. The latter looks like a normal reboot.

crash(0) has been sent 9 times so far: 6 went to BROM and 3 came back to Preloader. Since the unlock, 1 of 3 went to BROM. What decides which way it goes has not been identified.

### Decisions after unlock

- **Do not relock.** The install disabled verification in vbmeta_a and flashed an unsigned system, so locking in this state would very likely fail boot verification and leave the device unusable. The user decided to stay unlocked.
- **Do not touch LK.** While unlocked, LK shows an Orange State warning at boot. Removing it would mean modifying `lk_a`, but `lk_a` is a signed image made of `lk`, `cert1`, and `cert2`, and `lk_b` is all zeros, so there is no slot to fall back to. The user decided to leave it, and the warning remains.

## Building the image

### Starting point and assembly

The specs alone (Cortex-A75/A55, 4GB RAM, 32GB eMMC, 1280×800 panel) are not enough to reconstruct the kernel config, DTS, or boot images. So the starting point is an Android 15 arm64 A/B EXT4 LineageOS 22.2 GSI already known to boot on this board, while the boot chain and panel/camera drivers stay in the stock partitions. This is a repackaged third-party build, not official LineageOS device support. specs · howto §2 and §10 · [Pinned release](https://github.com/MisterZtr/LineageOS_gsi/releases/tag/v2026.01.05-lineage22.2)

- **Input identification**: The build script distinguishes the VANILLA and GAPPS builds by their size and SHA-256 pair (`REFERENCES` in `build_rom.py`), and also checks `ro.lineage.version` in the finished filesystem.
- **Trimming**: Changing the contents invalidates the existing AVB hashtree, so the copy is truncated at the EXT4 boundary and the output size measured again. At install time the verification-disable flags are applied to the same device's vbmeta_a. Nothing has been signed for locked devices.
- **Adding files**: The stock system_ext partition may be mounted separately, so component files go into the GSI's `/system/bin`, `/system/etc`, and `/system/framework`. Every added file is extracted again and compared with the source, and its mode, owner, and SELinux label are checked. The output directory is only produced after `e2fsck -fn` passes at the end (Windows has no e2fsck, so only the self-check runs).
- **The debugfs era**: `debugfs` was used so that no mounting or host root was needed. Some debugfs errors return exit code 0, so stderr was checked too. debugfs only has a command to create a directory, so after the build script's `mkdir` created one, the mode and `security.selinux` were set and read back to confirm.
- **debugfs → pure Python editor (2026-12-13)**: To build on Windows without WSL, image editing moved to `app/scripts/ext4img.py`. There was no current debugfs for Windows (MSYS2 has no package and Cygwin's is 1.42.12 from 2015). It implements only the writes needed for the base GSI's ext4 features (uninit_bg, no journal, linear directories, in-inode xattrs) and refuses everything else. Compared with a debugfs build on the real GAPPS base, all 15 added files matched in content, mode, owner and label, `e2fsck -fn` passed, and the only blocks changed from the base were metadata, descriptors and the added files and directories. In-inode xattr hashes are left at 0 like the base and debugfs. Timestamps are inherited from the parent directory, so the same inputs give the same image hash (with debugfs they differed because of timestamps).
- **Policy hash**: Android picks the policy to use at boot from a hash of the platform and vendor policy combination. In the release, the script checks that the hash of `plat_sepolicy.cil` concatenated with `mapping/202404.cil` (`mapping/202504.cil` on 23.2) matches `plat_sepolicy_and_mapping.sha256`, and updates it the same way after adding the new CIL. Since the hash changes, init recompiles the policy at boot. [AOSP SELinux build](https://source.android.com/docs/security/features/selinux/build)
- **Tooling**: The SDK JAR is compiled with Kotlin 2.1.21 against API 35's android.jar, and the service is built as arm64 PIE with NDK r27c. D8 from Build Tools 35.0.0 warns about Kotlin 2.1 metadata and API 35, so 36.1.0 is used for DEX conversion. [Kotlin tooling compatibility](https://developer.android.com/build/kotlin-support)

An independent check with host secilc (kept in `archived/selinux-check/`) with neverallow enabled reports, for both the original and the custom GSI, the same conflict between the original's `network_stack → fs_bpf` allow and `bpfloader.te:37`. Removing that one line in a temporary copy, the full check passed, including the reader rules and LED paths. The shipped image keeps the original allow as is. On the device it compiled together with the stock vendor policy and booted enforcing.

### Google services build

What is installed on the device is the GAPPS build of the same release. The release already includes the Google APKs, per-partition privileged permission lists, sysconfig, and setup wizard components.

| Feature | Package | File in the GSI |
| --- | --- | --- |
| Google Play services | `com.google.android.gms` | `/system/product/priv-app/GmsCore/GmsCore.apk` |
| Play Store | `com.android.vending` | `/system/product/priv-app/Phonesky/Phonesky.apk` |
| Google Services Framework | `com.google.android.gsf` | `/system/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk` |

- This GSI keeps the product and system_ext files inside the single system.img. To make sure the stock partitions do not shadow those directories, the image's `/system/system_ext/etc/init/config/skip_mount.cfg` was checked for `/product` and `/system_ext`. [AOSP libfstab](https://android.googlesource.com/platform/system/core/+/refs/heads/android15-release/fs_mgr/libfstab/fstab.cpp)
- The three APKs are extracted from the finished image, their package names checked with `aapt2 dump packagename` and cross-checked with `privapp-permissions-google-*.xml` in the same partition, and their hashes recorded in `manifest.json`. aapt2 warns about some `LEMON_*` resource type names, but the lookup exits normally.
- All three files passed `apksigner verify`, and the signer organization was `Google Inc.`. No step modifies or re-signs the APKs.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| GAPPS release archive | 1,127,244,589 | `cf4992731f0fbb2a3d09fffeb16ed4f16ad8c023b38427cdc12a0818bc55c7c4` |
| Extracted original image | 3,340,144,640 | `cd3599e056ba82bc19379fbca7e81ee572589e0dd81b75092c1fee1691a077b7` |
| `out/npay-gapps/system.img` (build installed on the device) | 3,287,355,392 | `c2eb2e122240a3bc3d9e3d16923387691bf39f612865bad50b0320019d2948aa` |

The archive and original image hashes were computed directly and matched an archive downloaded again from the SourceForge path linked by the release. The full image hash changes on every build, so it is checked against the manifest produced alongside it.

The base original is kept as a `.7z` in `downloads/gsi/` of the temp work folder. At build time it is extracted into the same folder (3.3GB) and passed with `--base`, and the extracted image is deleted after the build. The base image size is not changed, so added files have to fit in the free space. With the keyboard added to the 22.2 GAPPS base, what remained was 2,176 blocks (about 8.5MB) and 71 inodes. The free space of the 23.2 base is not recorded in this document. Adding anything larger would need a step that grows the image.

The VANILLA build made before the reader fixes (`out/npay`) and its base `.7z` were deleted on 2026-12-09. Rebuilding it requires downloading the VANILLA archive from the release. The GAPPS build installed on the device (`out/npay-gapps`) and its base `.7z` were also deleted on 2026-12-13. Before deleting, it was rebuilt twice from the same inputs, and the added files' hashes and the image size were confirmed to match the build in the table above. The `system.img` hash in the table remains only as a record.

### 23.2 as the default version (2026-12-15)

- **Decision**: the user made LineageOS 23.2 (Android 16, 20260524 release) the official version and the installer's default. 22.2 (Android 15, 20260105 release) stays as the previous version and can still be picked.
- **Basis**: on 2026-12-14~15, 23.2 GAPPS was put on the real device with `install` and `update`, and boot, USB ADB and all four boot scripts were checked ([Root boot scripts blocked on 23.2](#root-boot-scripts-blocked-on-232-2026-12-14), [After Android boots](#after-android-boots)).
- **What changed**: the version default in the window and CLI (`LINEAGE_DEFAULT`) is 23.2. The default build name is `npay-gapps` for 23.2 and gets the version appended for 22.2, like `npay-gapps-22.2`. Build manifests and checkpoints from before `--lineage` existed have no version, so they are read as 22.2, the only version at the time (`LINEAGE_LEGACY`).
- **What stayed**: 22.2 and 23.2 are signed with different platform keys, so switching versions uses `install` (formats userdata), not `update`. The `profile` value in build manifests (`npay-nc1-kis-p10006-lineage-22.2`) is an identifier `install_rom.py` checks at install time; changing it would make existing builds uninstallable, so it stays. Versions are told apart by `options.lineage` and `variant`.
- **Blocking it in the script too (2026-12-15)**: at first only the installer (the checkpoint's `installed_lineage`) blocked an `update` that changes the version. The user decided to block it in `install_rom.py` as well. The bootloader cannot report the device's version, so when `install` or `update` finishes the script leaves `installed.json` (`lineage`, `variant`, `build_id`) in the session folder, and the next `update` stops before writing anything if it differs. `restore` deletes the record. When there is no record, the user chose a warning instead of a refusal, so devices installed before this check still need a manual check.

### Looking for a newer security patch

A newer Android 15 build was sought for testing security patches. The installed 20260105 build's system security patch is 2025-12-01, and every later release from the same source is LineageOS 23.x (Android 16). From another source, [ods-releases' `lineage-22.2-20261207-UNOFFICIAL-arm64-gsi`](https://github.com/ods-releases/arm64/releases/tag/lineage-22.2-20261207-UNOFFICIAL-arm64-gsi) turned up.

| Checked | Result |
| --- | --- |
| Downloaded file | Matches the SHA-256 shown by GitHub |
| Image format | raw EXT4 with an AVB footer. The existing build procedure handles it as is. |
| `build.prop` | Android 15, security patch 2026-11-01, userdebug, `ro.adb.secure=0` |
| Google apps | The three APKs are at the existing paths. Only the system_ext permission list file name differs (`system_ext`; previously `system-ext`). |
| Policy | Hashes of `plat_sepolicy.cil` and `mapping/202404.cil` match the recorded values |
| Signing | The platform certificate is issued to Odd Solutions (Nolen Johnson). A different key from the 20260105 build. |
| `/adb_keys` | A regular file holding three of the builder's ADB public keys. In the 20260105 build it is the AOSP default dangling symlink. |

This base was added to the build script as `gapps-20261207`, and if `/adb_keys` is a regular file it is replaced with an empty one. An image was built once. Because the key differs, installing it would require wiping userdata, and the vendor and kernel patch level (2025-06-05) stays the same even if system changes. The user decided to keep the current ROM, so it was not installed, and the built image and downloaded files were deleted. No Android 15 GSI with the 2026-12 patch was found.

## Install and recovery

### Install script steps

| Step | What it does | Rationale and failure handling |
| --- | --- | --- |
| 1. Target check | Checks that exactly one device with the given serial is on USB and that the bootloader product is `s1551_public_combo`. Reads mode, slot, unlock, and secure values individually. | Stops unless `unlocked=yes` and `secure=no`. It was confirmed to actually stop here on a locked device. Unlocking is kept separate, not in the install script. |
| 2. Backup check | Compares USER/boot1/boot2, pre-unlock seccfg, logical system_a, stock vbmeta_a, device identity record, and lpdump against the hash list taken when they were preserved. | All of this device's backups were read before unlock. The hash list lives only in the session folder. |
| 3. Pre-write check | Checks the image's length, EXT4 geometry, hash, and source release. Binds the `--confirm` value (`ERASE-USERDATA:<serial>` and so on) to the target serial. | Prevents a format from starting with the wrong file or on a different terminal. |
| 4. Switch to fastbootd | After `reboot fastboot`, waits for re-enumeration and checks the same serial, `is-userspace=yes`, slot A, snapshot `none`, the logical attribute of `system_a`, and the super size. | USB disappears briefly right after the switch. Mode is queried only after a fastboot response arrives. |
| 5. Allocate system_a | Reads main_a's members and group limit from lpdump and sums the device's current logical sizes. Runs `resize-logical-partition` only as far as needed and reads the size back. | The image is 1,637,875,712 bytes larger than stock system_a (1,649,479,680 bytes). A group limit of 0 is liblp's notation for unlimited. fastbootd has the final say on whether allocation fits, and the script stops if it fails. |
| 6. System and data | If `-S 128M flash system_a` succeeds, runs `format:f2fs userdata` only for a fresh install (`install`). | If flashing errors out, the format command is not sent. |
| 7. Boot verification setup | Returns to the bootloader, re-reads product/slot/unlock/secure, applies disable-verity/disable-verification to the same device's stock vbmeta_a, writes it, and reboots. | This is the step that changes the verification settings of the signed stock vbmeta. |
| 8. First boot | The tool does not check it. The user looks for the setup wizard or the home screen on the device. | A fastboot OKAY only means the write finished. Until 2026-12-15 `verify-boot` ran over ADB ([Why boot verification was dropped](#why-boot-verification-was-dropped-2026-12-15)). |

Sources: howto §4 and §8–13, [AOSP fastbootd](https://source.android.com/docs/core/architecture/bootloader/fastbootd), [Dynamic partition groups](https://source.android.com/docs/core/ota/dynamic_partitions/implement).

- There is no automatic restart after an error. Once writing has started, the recovery method depends on the power state, the current mode, and the last successful step.
- `restore` re-verifies the same device's backup, writes the stock logical system_a in fastbootd, and writes the original vbmeta_a in the bootloader with no flag changes. There is no userdata format. The byte-level allocation of the entire original super and user files already wiped cannot be restored from these two partitions alone.
- `update` is for switching to a newer build of the same release. It goes through the same checks as `install`, writes `system_a`, and reapplies the vbmeta_a flags, but skips the userdata format. The `--confirm` value is `KEEP-USERDATA:<serial>`.
- Since 2026-12-13 the setup helper asks with a warning dialog (Yes/No, default No) before writing to the device, and on Yes fills in the `--confirm` value for the script. When running the scripts directly, you pass `--confirm` yourself.

### Why boot verification was dropped (2026-12-15)

- **Decision**: the user removed the ADB boot verification at the end of the install (`install_rom.py verify-boot`, and the flow's boot wait, verification and `npay-hw identity` query). The installer only writes and reboots; the user checks the first boot on the device screen.
- **Background**: the default build has ADB off (`--adb off`), so verification was skipped in most installs, and 23.2 has `ro.adb.secure=1`, so the first connection must be approved on the device. The wireless ADB prompt for older builds is no longer used either.
- **What changed**: the prompt to clean up older builds now comes when this run finished writing, instead of after verification passed. The checkpoint that asked whether to continue from verification after writing (`install_flashed`) is gone too. Values to check by hand are kept in [How it works](how-it-works.en.md#first-boot-and-checking-by-hand) and [Troubleshooting](troubleshooting.en.md#checking-the-install-by-hand).

### 2026-12-09 device install

| Step | Result |
| --- | --- |
| preflight | Image, hashes of 8 backup files, `unlocked=yes`, `secure=no`, slot a passed |
| Switch to fastbootd, extend system_a | Passed |
| `flash system_a` (3,287,355,392 bytes, `-S 128M`) | Passed. Less than 3 minutes from start to the vbmeta step. |
| `format:f2fs userdata` | Passed |
| `flash vbmeta_a` (verification-disable flags) | Both transfer and write returned `OKAY`. But the script ended in failure. |
| Reboot | With the script stopped, `fastboot reboot` was run by hand. The user confirmed the boot completed. |

The vbmeta step failure was a false positive. Before writing vbmeta, fastboot from platform-tools 37.0.3 tries sending `fetch super`, and this bootloader answers `unknown command`. fastboot prints `Failed to fetch first 1048576 bytes of super partition` and then carries on writing normally, but the script's failure check was a case-insensitive search for `FAILED`, so this line tripped it. The check now excludes just this line, and a regression test using the real output was added.

Everything after that went in through `update`. Builds with the reader fixes, defaults, keyboard, and battery display changes were installed one after another; each booted, and the settings in userdata survived. At that time (22.2), a full `install` from scratch was not rerun with the fixed script. On 2026-12-14, 23.2 GAPPS was put on from the Mac with `install` ([device run 1](#root-boot-scripts-blocked-on-232-2026-12-14)).

## Defaults after boot

`build_rom.py` fills the templates in `templates/boot/` (`npay-adb.j2`, `npay-usb.j2`, `npay-keyboard.j2`, `npay-defaults.j2`) with the build option values and puts them in `/system/bin/`. The current order is in `templates/boot/npay-defaults.rc`. At `sys.boot_completed=1`, `npay-adb` (root) runs; when it finishes, `npay-keyboard` (root) and then `npay-defaults` (shell domain) follow through `init.svc.<previous service>=stopped` triggers. `npay-usb` (root) runs separately whenever `sys.usb.config` changes. The root scripts run in a dedicated `npay_boot` domain. At first no domain of our own was added, the init→shell and init→su transitions already in the policy were used, and `npay-keyboard` was waited on to completion with `exec_start`; because `su` is blocked on 23.2, this changed to the current setup on 2026-12-14 ([Root boot scripts blocked on 23.2](#root-boot-scripts-blocked-on-232-2026-12-14)). For values applied only once, the option set (`screen=… keyboard=…`) is left in `settings` as `global npay_defaults` afterwards. So reinstalling a build with the same options does not overwrite values the user changed later, while installing a build with different options, or a factory reset, applies them again.

| Value | Build option (default) | When applied |
| --- | --- | --- |
| Battery display 100%, not charging | None | Every boot |
| Screen timeout (`screen_off_timeout`) | `--screen-timeout` (`never`, 2147483647ms) | First boot with a changed option set |
| HeliBoard as default keyboard, AOSP keyboard disabled, layouts | `--keyboard-languages` (`ko,en-US`) | First boot with a changed option set |
| USB debugging (`adb_enabled`, plus `development_settings_enabled` when turning on), rooted debugging (`/data/adbroot/enabled`) | `--adb` (`off`) | First boot after the build id (`npay_adb_build`) changes (`off` turns them off, `first-boot` turns them on). `first-boot` turns them off once on the boot after that. Only `always` turns them on at every boot ([below](#how-the-usb-debugging-default-changed)) |

`--screen-timeout default` goes back to 60000 (the Android default) only when the current value is one this script can have set. Before build options existed, these values were fixed, applied once per userdata, and followed by `npay_defaults=1`. As of 2026-12-13, how the build options behave on the device had only been checked by host tests with a fake `settings`. Later, on a 23.2 device, ADB `always`, the screen timeout set to never, and HeliBoard as the default keyboard were seen ([device run 2](#root-boot-scripts-blocked-on-232-2026-12-14)).

Build options not in the table (`--setup`, `--hw-test`, `--system-language` and others) are applied by the same boot scripts. This document has no trial-and-error record for those options; how they behave is in [How it works](how-it-works.en.md).

### How the USB debugging default changed

- **At first**: the user decided to leave wireless 5555 open without authorization as it was ([Records from the wireless ADB days](#records-from-the-wireless-adb-days)).
- **2026-12-13**: developer options, USB debugging, and rooted debugging were first made first-boot defaults (once per userdata); the same day this became the build option `--adb`, with the default changed from `first-boot` to `off`.
- **Since 2026-12-15**: `off` turns USB debugging off once on the first boot of a new build, and `first-boot` turns it on for the first boot of a new build and off once on the next boot. Other boots keep what the user set in Settings. `always` turns it on at every boot (`templates/boot/_adb_on.j2`). Rooted debugging is set to the same value only on boots where this script turns USB debugging on or off.
- **Rooted debugging**: this switch is kept by LineageOS's `adb_root` service in `/data/adbroot/enabled` (a root-only 0700 folder) and read once when the service starts. The `setEnabled` call the Settings app uses is restricted to the system UID, so the boot script `npay-adb` (at first `npay-keyboard`) writes this file as root according to `--adb` and restarts `adb_root`. `adb root` restarts adbd as root only when this value is on and the build is debuggable. This was confirmed from the LineageOS 22.2 source (`root/adbroot_service.cpp` and `daemon/restart_service.cpp` in `packages/modules/adb`), not yet on the device. 23.2 has `ro.debuggable=0`, so `adb root` does not work there ([Root boot scripts blocked on 23.2](#root-boot-scripts-blocked-on-232-2026-12-14)).

### Root boot scripts blocked on 23.2 (2026-12-14)

- **Symptom**: after installing 23.2 GAPPS (ADB always on), USB debugging was on but neither Windows nor the Mac listed any USB device. HeliBoard became the default keyboard but only had the Korean layout. The launcher layout (a system APK's resources) was applied.
- **Cause**: `npay-defaults` in the shell domain ran; only `npay-adb` (USB-C switch) and `npay-keyboard` (HeliBoard settings), which run as root, failed. The policy of the 23.2 image (`LineageOS-23.2-20260524-GAPPS-EXT4-GSI`) keeps AOSP userdebug's 247 `dontaudit su …` lines, but there is no `typepermissive` anywhere in it and only 29 `allow su …` lines (running su_exec, transitions to dumpstate, perfetto and so on). A script started as `su` is denied sysfs writes, app data writes and property sets, and dontaudit leaves no log line. The entrypoint into `/system/bin/sh` (`shell_exec`) is not allowed either. On 22.2 `su` is permissive, so the same scripts ran.
- **Values checked as well**: `ro.build.type=userdebug`, `ro.debuggable=0`, `ro.adb.secure=1`. On 23.2 `adb root` does not work and USB debugging must be approved on the device at the first connection. They look like the values from the release note of 2026-04-26 ("Device props now match Google GSI").
- **Stage 1 (still the state on 2026-12-15)**: our policy has a dedicated `npay_boot` domain (`templates/boot/npay-boot.cil`) and both root services start with `seclabel u:r:npay_boot:s0`. Only the init→npay_boot transition and the `shell_exec` entrypoint are allowed, and the domain is permissive, so both 22.2 and 23.2 behave as before and every access is logged with `permissive=1`. `su` was not widened.
- **Verification**: secilc from SELinux 3.12 was built on macOS (`temp.local/secilc-build`, source SHA-256 checked against the GitHub release) and compiled 23.2's `plat_sepolicy.cil` + `mapping/202504.cil` with the reader rules and these rules appended, using init's options (`-m -M true -G -N`). The original, reader-only and combined policies all compiled, and a policy with an unknown type failed as expected. The vendor policy is only on the device and was not included. The 22.2 image is not on this computer, so it was not compiled. At the time of this verification it had not been checked on the device (device runs 1 and 2 below).
- **Device run 1 (2026-12-14, install from the Mac)**: with `npay_boot` the USB-C switch became `cur:1`, but USB still did not come up. `am force-stop helium314.keyboard` (`cmd activity force-stop`) in `npay-keyboard` did not return for over five minutes, and init, waiting for that script through `exec_start`, could not apply `sys.usb.config` (`sys.usb.config=none`, adbd repeating `timed out while waiting for FUNCTIONFS_BIND`). `npay-defaults` never started. What the stuck call waited for could not be checked without root. Trying `adb root` at that point lost ADB, because init, which restarts adbd, was blocked.
- **Fix**: the three scripts start with `start` instead of `exec_start`, and `init.svc.<previous service>=stopped` triggers keep the order. `am force-stop` is wrapped in `timeout 30`.
- **Device run 2 (same day, update)**: USB ADB came up 48 seconds after the reboot (`sys.usb.state=adb`, `service.adb.tcp.port=0`). All three scripts finished; HeliBoard as the default keyboard, the screen timeout set to never, the option-set marker, and the installed hardware test app were confirmed. This time `force-stop` ran without init blocked and the script ended within 30 seconds. 18 kinds of `npay_boot` denials from the two boots were collected (USB switch write, property sets, looking up the `settings` and `activity` services, writing the app data folder, `dac_override`, and more).
- **Stage 2 (planned)**: once ADB is open, collect the `avc: … scontext=u:r:npay_boot:s0 … permissive=1` lines from logcat, write allow rules from them, and remove `typepermissive`.

### Battery display

This device has no internal battery and runs only from the 12V adapter. `dumpsys battery` reports `present: false`, level 0, and status/health `unknown`. The kernel only has power_supply nodes on the MTK charger side, and the health HAL is the GSI's example implementation. Android does not shut down a battery-less device for low power, so operation is unaffected, but the status bar shows a question-mark icon and Settings and Quick Settings show 0%.

The icon was hidden with `icon_blacklist`. **This option (`--battery-icon`) was removed on 2026-12-14.** On 23.2 (Android 16) the icon stayed visible even with `battery` in `icon_blacklist`, and the user decided to drop the option. The boot scripts no longer touch `icon_blacklist`; a `battery` entry left by an older build stays. Because `battery=` left the option-set marker (`npay_defaults`), updating to a build with this change applies the screen and keyboard values once more. The number is SystemUI drawing BatteryService's values directly, so the values are overridden with `cmd battery set`. The override is lost on reboot, so it runs every boot. Until boot completes, 0% may show briefly.

**Get the order wrong and the device shuts down.** At first `present 1` was sent before `level 100`. In between, the state is "battery present, 0%, not charging", which BatteryService treats as a drained battery and requests shutdown. The device shut down twice, and each time the adapter had to be replugged. While the battery is reported as absent, 0% does not shut it down, so the level is raised first and `present` is changed last.

```sh
cmd battery set level 100
cmd battery set ac 0
cmd battery set status 3
cmd battery set -f present 1
```

At first it was set to AC power connected (`ac 1`) and charge complete (`status 5`), which added a charging indicator on screen. The user wanted just 100% without a charging indicator, so it was changed to no power connected (`ac 0`) and discharging (`status 3`). With the level at 100, it does not meet the shutdown condition. Because Android now believes no power is connected, background work that only runs while charging (JobScheduler's charging constraint) does not run.

### Default home screen layout (2026-12-14)

The home screen the user set up on the KICC unit (5×5, a 5×2 clock widget at the top, and Phone, Messages, Contacts, Play Store and Camera in the dock) became the default. It was read from the launcher DB (`favorites` in `/data/data/com.android.launcher3/databases/launcher.db`) into `templates/launcher/res/xml/partner_default_layout.xml`. After confirming the Trebuchet APK contains the `PARTNER_CUSTOMIZATION` and `partner_default_layout` strings, it goes in through Launcher3's partner customization. Copying the DB file directly was not used, because the launcher creates its own default DB on first run and the timing easily goes wrong. When this section was written, whether the layout is actually laid down on a device had not been checked. The 23.2 GAPPS install record from the same day says "The launcher layout (a system APK's resources) was applied" ([Root boot scripts blocked on 23.2](#root-boot-scripts-blocked-on-232-2026-12-14)).

### Korean keyboard

The base keyboard (`com.android.inputmethod.latin`, AOSP LatinIME) has no Korean layout. The subtypes shown by `ime list -a` on the device did not include `ko`. HeliBoard 4.2 (`helium314.keyboard`, GPL-3.0), a successor to the AOSP keyboard, has Dubeolsik and Sebeolsik layouts, so it was added. At first it was installed with `adb install` and the user adjusted its settings; those settings were then moved into the ROM defaults.

- **App**: `build_rom.py --ime-apk` puts the APK at `/system/app/HeliBoard/HeliBoard.apk`. This APK stores its native libraries compressed and has `extractNativeLibs` on. System apps have no install step, so the libraries are never extracted; the build script pulls out `lib/arm64-v8a/*.so` and places them in `lib/arm64/` next to the APK.
- **Settings file**: HeliBoard keeps its settings in device-protected storage at `/data/user_de/0/helium314.keyboard/shared_prefs/helium314.keyboard_preferences.xml`. From the file the user set up, key borders (`theme_key_borders=true`), hidden toolbar (`toolbar_mode=SUGGESTION_STRIP`), and English and Korean layouts (`en-US` and `ko` in `enabled_subtypes`) were taken into what is now `templates/keyboard/keyboard-preferences.xml.j2`. `theme_style`, `accent_shifted_icon`, `remove_redundant_popups`, and `show_dpad_key`, which were in the file read from the device, were removed by the user. The file contains no personal information. Since 2026-12-13 the layout list is set by the build option `--keyboard-languages` (107 languages supported by HeliBoard 4.2; the first is the initial layout). On 2026-12-14 the number row and its hints (`show_number_row`, `show_number_row_hints`) and key vibration (`vibrate_on`, `vibrate_in_dnd_mode`), which the user turned on on the KICC unit, became defaults too. The same day, at the user's request, key sound (`sound_on`, HeliBoard 4.2 `Settings.PREF_SOUND_ON`, off by default) was turned on as well; the volume (`keypress_sound_volume`) keeps its default (the system volume).
- **How it gets in**: Only root can write to another app's data folder, so init runs `npay-keyboard` (`templates/boot/npay-keyboard.j2`) as root. It first ran with `seclabel u:r:su:s0` (`su` is permissive in the 22.2 userdebug policy), so this step did not work on a user-build base, which has no `su` domain. It now runs in the dedicated `npay_boot` domain ([Defaults after boot](#defaults-after-boot)). After copying the file, the script reads the owner and SELinux label (including the per-app MLS categories) from the data folder and applies them.
- **Order**: `npay-defaults` runs after `npay-keyboard` finishes (the order in [Defaults after boot](#defaults-after-boot)). The latter-running one sets HeliBoard as default with `ime enable` and `ime set`, disables the AOSP keyboard with `ime disable`, and then leaves the marker. Both scripts leave keyboard settings alone if the marker matches the current option set.
- **AOSP keyboard**: The app was not removed, only taken off the list of enabled keyboards. It can be re-enabled from the on-screen keyboard list in Settings.

Verification recreated the conditions of a first boot after a factory reset. The sideloaded app and its data were removed with `adb uninstall`, the `npay_defaults` marker cleared, and the new build installed with `update`. After boot, the package path, default keyboard, enabled keyboard list, and the settings file's owner, label, and contents were checked. This verification used a build containing the file from before the four entries were removed. For the build with the trimmed file, only the match between the file in `/system` and the one in the repository was checked; since the marker already existed, the device's keyboard settings were not rewritten.

## Card reader and LEDs

### Call path

Kotlin API → Android LocalSocket → arm64 service in a dedicated domain started by init → UART or LED sysfs. The API and the shell diagnostic tool use the same request/response version. The service accepts only a fixed 5-byte value of version, action, and RGB. There is no command that takes an app-supplied device path or an arbitrary UART payload. This structure keeps termios, exclusive access, and cleanup in one place. hardware §3 · [Android LocalSocket](https://developer.android.com/reference/android/net/LocalSocket)

The init oneshot/property approach in the hardware document starts a process per request. Here, to return each request's result to a synchronous caller, it is built as a single service that inherits an init socket. The service handles requests one at a time and opens the UART only when a card request comes in. At first the socket DAC was system:shell 0660, SELinux connect permission was system_app and shell, and only peer UIDs 1000 and 2000 were accepted. On 2026-12-14 the user decided to allow every app that uses the SDK, so now the socket is 0666, SELinux allows `npay_reader_client` (`appdomain` minus SDK sandboxes and isolated processes), and peer UIDs 1000, 2000 and each user's app UIDs (10000-19999) are accepted. Without excluding SDK sandboxes the platform neverallow (`sdk_sandbox_all.te:144`) fired (checked with host secilc). On the device, the first version still denied `connectto` from a regular app (`untrusted_app:s0:c…`): the platform's `mlsconstrain unix_stream_socket connectto` needs equal levels or an `mlstrustedsubject` end, and apps carry categories while the service is at `s0`. So `npay_reader` joined `mlstrustedsubject` (also checked with secilc for new neverallow violations). Replies are summaries, so no card data leaks, but any app can change the LEDs or hold the reader. An authenticated payment API is still out of scope.

### Identity, check, and return contract

| Target | Implemented contract |
| --- | --- |
| UART | Opens `/dev/ttyS1` with nofollow and checks character device, system ownership, matching path/FD inode and device, and SELinux label `ttyS_device`. After flock and TIOCEXCL, configures 115200 8N1 raw, and restores the original termios on exit. |
| Identity | Before a request, leftover input is capped at 512 bytes / 500ms and 100ms of quiet is required. For FD33, checks an optional single ACK, the FD command, a two-byte BCD length of 26, `00 33`, 24 ASCII characters, and a 31-byte body with XOR. Reads the model from bytes 6~12 and the version from bytes 22~27, and passes only allowed firmware builds (0006, 0010). |
| Factory frame | Enters factory test mode only after identity is confirmed, then waits 300ms. Checks the payload's binary big-endian length, header/command/ETX/status, and CRC16 (initial value 0, 0x8005) from SEQ to the end of the payload. The response SEQ is assigned by the MCU. Received length is limited to a 1KiB buffer. |
| RF | Distinguishes A, B, and unclassified from `00 01 TYPE` in E6/01. Checks `00 03` from E6/03. |
| IC | Separates only the ATR from the E9/02 response. Validates TS, the interface byte chain, the historical length, and TCK where required, and returns the length. Checks the E9/03 OFF ACK. |
| MSR | Sends EA/02 once and immediately queries EA/01. Re-queries at 150ms intervals only for empty results with status 0. Limits are 5 seconds / 34 attempts; checks TLV 41~43 for duplicates, range, and truncation. The raw response is wiped when the receive buffer is destroyed, and only the three track lengths are passed to the SDK. |
| Exit | Exclusively creates `/data/misc/npay-reader/active` before entering factory mode. Attempts RF/IC OFF and module return even on error. After sending the return token, waits 300ms before restoring termios, then closes and reopens the UART and confirms identity again with FD33. Removes the marker on success. A marker left by an interrupted run blocks the next card check. `recover` only performs a fresh identity check and marker cleanup. |

Treating identity mismatch, truncated responses, unclassified RF, and communication timeouts as the same result would record false successes on the device. So success data and failure codes are kept separate, and raw ATR/track data and terminal information are never logged. hardware §4–8

### Four fixes found on the device

On the first device boot, the `npay-reader` service exited right after starting, and `/dev/ttyS1` did not exist. There were four independent causes, and each only surfaced after the previous one was fixed. Host tests catch none of them.

| Symptom | Cause | Fix |
| --- | --- | --- |
| Service exits immediately on start | When init passes a socket FD, it replaces non-alphanumeric characters in the name with `_`. The service read `ANDROID_SOCKET_npay-reader`, but the actual name is `ANDROID_SOCKET_npay_reader`. | Environment variable name in `templates/reader/service.cpp` |
| `/dev/ttyS1` and `/dev/ttyS0` never appear | The vendor `file_contexts` assigns this path `ttyS_device`, which takes precedence over the platform entry for the same path. This type used to be declared by the stock platform policy, so on the GSI it becomes an empty type that vendor only names. Because it is not a `dev_type`, ueventd could not create the node (tmpfs `associate` denied). | `templates/reader/reader.cil.j2` declares `ttyS_device` and adds it to `dev_type`. The reader domain's permissions and label check were moved to this type as well. init sets the owner to system and the mode to 0660. |
| `identity` reports identity mismatch | The response layout was guessed from the documents alone as length 27, 32 bytes, with tokens wrapped in delimiters. The real response is length 26, 31 bytes, with the strings running together without delimiters. The firmware build also differs from the reference device. | Changed the layout according to the comparison below and allowed build 0010. |
| Return fails after a card check, then `identity` times out | Right after writing `@@@2778@@@`, termios was restored to the boot default (9600), truncating the token before it went out. The module stays in factory mode. Does not reproduce if the port is already at 115200. | Wait 300ms after sending the token before restoring. |

- The fix for the second cause was verified before flashing. The merged policy was compiled with the device's `secilc` using the same options as init (`-m -M true -G -N`), loaded with `load_policy`, and writing `add` to `/sys/class/tty/ttyS1/uevent` made ueventd create the node.
- The fourth cause was reproduced with the port left at `stty sane 9600`, and in the same state the fixed binary was confirmed to return to normal mode after each of RF, IC, and MSR.
- A module left in factory mode comes back when `@@@2778@@@` is sent again.

### This device's identity response vs. the stock apps

This device's response to FD33 is ACK `06` followed by these 31 bytes.

```text
02 FD 00 26 00 33 "NC1-KIS-MP250001P1001002" FE
```

The stock payment app checks that byte 5 after STX is `33`, then reads a 7-character model from bytes 6~12 and a 6-character version from bytes 22~27. It does not check length, XOR, or version. The MCU firmware bundled in the stock factory app (build 0006) assembles this string from the constants `NC1-KIS-MP25`, `0001`, `P1`, a 4-digit build, and `02`. There is no per-device serial in it. So this device is `NC1-KIS` / `P10010`, the same layout as the reference device's `P10006` with only the build differing.

| Item | Stock apps | Compared with the implementation |
| --- | --- | --- |
| UART | `/dev/ttyS1`, 115200 8N1, no flow control | Same |
| Enter factory mode | `@@@2777@@@` | Same. The stock factory app waits 1 second; the implementation waits 300ms. |
| Frame and CRC16 | `02 SEQ 0B 01 0E 01 CMD LEN PAYLOAD CRC 03`, initial value 0, 0x8005 | Same |
| RF E6/01, IC E9/02, MSR EA/02·EA/01 | Used. MSR poll interval 150ms | Same |
| RF OFF E6/03, IC OFF E9/03, return `@@@2778@@@` | None of the four stock apps send them. `@@@2778@@@` appears only in the firmware strings. | Sent directly to the device to confirm (below). |
| IC status E9/01, MSR stop EA/00, track tag 0x44 | Used | Not in the implementation. The reference device's contract was kept. |

The three commands missing from the stock apps were sent directly to build 0010 to see the responses. E6/03 answers `00 03`, and `@@@2778@@@` yields `NFC_READY` and a newline, after which FD33 responds again. The E9/03 response was not observed separately. An IC check without a card already gets a frame error at E9/02, so the same error code cannot tell whether the OFF response passed.

Without a card, E6/01 answers with status `F2`, and the implementation returns that as a frame error. IC without a card is also a frame error, and MSR without a swipe is a timeout.

### Reader firmware per card network (VAN) (2026-12-14)

The second unit is a KICC terminal. The stock apps taken from its backup (`archived/stock-analysis/second-device/`) — `NaverFactory`, `nPayment` 2.4.4, `nPayConnect` 2.4.4 and `Midtest_S1551` — match the first unit, and so do the hashes of the five MCU firmware files in the factory app. The difference is the firmware flashed to the MCU at the factory.

- The factory app (`InfoActivity`) lets the installer choose NICE, KICC, KIS, AOP, SMT or TFTP and flashes that firmware (`IFM_UPDATE_<VAN>.bin`). The choice is not stored on the eMMC.
- Each firmware reports a different model in the identity reply: `NC1-KIS`, `NC1-KIC`, `NC1-NIC`, `NC1-SMT`, `NC1-AOP`. The stock payment app (`Utils.java`) reads all five with the same FD33 layout.
- All five firmwares contain the factory-mode strings (`@@@2777@@@`, `@@@2778@@@`, `NFC_READY`), and the factory test app does not branch by VAN.

So the reader service now accepts all five models and any four-digit build (before: only `NC1-KIS` with P1 builds 0006 and 0010). The KICC unit's actual reply was `NC1-KIC-MP250001XR001204`: the version prefix was `XR`, not `P1`. So any two uppercase letters or digits are accepted as the prefix, and SDK `verifyModule()` drops it and returns only the model and build, such as `NC1-KIC 0012`. The first fix (P1 only) failed with `IDENTITY` on this unit. The three identity reply bytes are the model code (1-5) and the build (high and low byte), and `verifyModule()` in SDK 2.0.0 returns the actual model. Whether the factory-mode RF, IC, MSR and LED commands behave the same on networks other than KIS has not yet been checked on a device.

### LEDs and buzzer

The LEDs control the R/G/B channels of the upper MSR (i2c-4) and lower IC (i2c-5) individually. Kotlin applies a 0~255 brightness to the color and rounds to each channel's `max_brightness` from the kernel. Writes equal to the current value are skipped. If one channel fails partway, some colors may already have changed, so the next call re-reads every channel's current value. hardware §9

The policy grants a write type only to the six `brightness` files and only a read type to the six `max_brightness` files. init sets the owner and mode of `brightness`, and the service checks the SELinux label on the write FD. The remaining specs such as IR, buzzer, and RJ-9 have no confirmed control contract, so no arbitrary addresses were added.

The user confirmed that MSR blue (brightness 96) and IC green (brightness 96) actually lit up.

Right after running card-less RF, IC, and MSR checks several times in a row, the user asked whether the sound could be turned off. No audio was playing in Android at the time. The MCU may have sounded the buzzer in response to the check commands, but this was not confirmed. The stock factory app sounds the buzzer through an MCU command (`ControlBuz`). The kernel exposes nodes such as `pay_buzzer`, `pay_rst`, `pay_vdd3v3_on`, and `pay_wakeup` under `/sys/devices/platform/sp_pay/`, and `pay_buzzer` read as 1. No place where the stock init or apps use `pay_buzzer` was found, and its meaning was not confirmed, so it is not used. When running card checks with people nearby, warn them in advance that it may make a sound.

### IR LED and the mono camera (2026-12-20)

After installing LineageOS, opening the camera showed a black screen. The camera that opens first is the mono (IR) camera, and the IR LED was off. A [community post](https://gall.dcinside.com/mgallery/board/view/?id=sff&no=1818820) patched CameraService and built LineageOS from source. This repository only adds files to a finished GSI, so that approach is not available. The user decided:

- **A service that watches camera state, `npay-ir`**: through the NDK camera availability callbacks it turns the IR LED on when the mono camera (ID 0) is opened and off when it closes, whichever app opens it. It turns the LED off when it starts and on SIGTERM. When cameraserver dies, the NDK reports every camera as unavailable; those cases are told apart from a real open by reading the camera list again. The on/off rule lives in `templates/ir/ir.hpp` and is checked by `tests/ir_test.cpp`.
- **Aperture is left unchanged**: it opens on the mono camera with the IR LED on, and the switch button goes to color. Nothing replaces a system app, which keeps the risk lowest.

On the device, camera ID 1 is color and ID 0 is mono. The HAL registers 0 as Back and 1 as Front, but those values are not used to decide. `dumpsys media.camera` shows `Conflicting devices: None` for both, so opening color does not make camera 0 unavailable. The IR LED is `/sys/class/leds/IRled`, and its real path is `/sys/devices/platform/gpio-leds/leds/IRled/` (gpio-leds driver). The stock test app `Midtest_S1551` writes 1/0 to the same LED. The shell cannot read the node, so only the path was found, with `find /sys/devices -name IRled`. Using `adb root` on a 23.2 device made adb hang and the device drop off the list until a reboot.

The policy lets only the `npay_ir` domain write the LED node (`npay_ir_led`). Apps and shell get no access to it. Two fixes came from the device. First, since Android 15 the camera NDK looks up the virtual device manager in system_server (`virtual_device_native_service`) before it lists cameras. With that lookup denied the service stalled, so the lookup and binder calls with system_server were added to the policy. Second, starting it `on boot` stalled because the virtual device manager was not up yet, so it starts after `sys.boot_completed=1`.

The same code was built into a 23.2 debug ROM from another working repository and checked there. The service ran in the `npay_ir` domain and registered as a camera service listener. Opening mono turned the LED on, and switching to color or going home turned it off. There were no SELinux denials, and the user saw the LED turn on and off. An image built with this repository's `build_rom.py` has not been checked on a device yet.

## Installer

### Window controls and the temp work folder (2026-12-13)

- **Buttons**: the window now has only two buttons, "Next" and "Stop". The "Resume", "From selected step", "Start over", and "Check dependencies" buttons were removed, and the step list only shows status. "Next" runs only the next step in the checkpoint and stops. The per-step "Run this step?" question is asked only when running to the end from a terminal. Starting from a particular step is done with `from <step>` in a terminal.
- **On reopen**: if a checkpoint is in progress, it asks "Continue where you left off?". No only clears the checkpoint and goes to the start screen; backups and build files you already have are kept.
- **Progress**: the seven-segment meter in the left rail and the current task bar were merged into one overall progress bar. The time at the top right is the time left in the current step instead of the time to the end.
- **Dialogs**: questions, warnings, and notices now share one look. The warning before writing to the device is in red and its default button is No.
- **Temp work folder**: tools and large downloads were gathered under `npay-connect/` in the OS temp folder (`toolchain/`, `downloads/`). The `NPAY_TOOLCHAIN` environment variable became `NPAY_TEMP`, and the GSI and HeliBoard are kept in `downloads/gsi` and `downloads/ime` instead of the program folder's `work/gsi` and `work/ime`. The location used first is remembered in `work/temp-root`. The automatic deletion of a one-line install removes this folder too (only if it is named `npay-connect`).

### Windows C++ compiler (2026-12-14)

- On Windows without `c++`, step 2 skipped the C++ tests and step 1 only explained how to install one. Step 1 now downloads [llvm-mingw](https://github.com/mstorsjo/llvm-mingw) 20261202 (UCRT, x86_64) into `toolchain/` in the temp work folder, from the URL and SHA-256 pinned in `app/toolchain.lock`. It works like the other tools and needs no administrator rights.
- Visual Studio Build Tools was not chosen. It is several GB, needs administrator rights, and cannot be fetched as one pinned file. The clang in the official LLVM Windows installer needs the MSVC headers and libraries separately to link.
- llvm-mingw ships `c++.exe` and the ASan and UBSan runtimes, so the same command as on macOS and Linux (`-fsanitize=address,undefined -Werror`) is used as is. With llvm-mingw 20261202 for macOS, `tests/protocol_test.cpp` built for x86_64 Windows without warnings, and the executable was confirmed to use `libclang_rt.asan_dynamic-x86_64.dll`, `libc++.dll` and `libunwind.dll`. Those three DLLs are in llvm-mingw's `bin/`, which is put at the front of PATH. On real Windows, step 1 downloaded llvm-mingw and step 2's C++ protocol tests (ASan, UBSan) and Kotlin SDK tests passed (2026-12-14).

### Windows fixes (2026-12-14)

Problems that came up while going through the steps on a real Windows host, in order. What was checked on real Windows that day: steps 1–2, the WinUSB driver install, the step 3 probe, and a 23.2 GAPPS ROM build.

- Two Windows reports were fixed the same day. (1) Unpacking cmdline-tools hit MAX_PATH (260 characters): the path of `listenablefuture-9999.0-empty-to-avoid-conflict-with-guava.jar` was 261 characters (the `.tmp-<version>-<PID>\cmdline-tools\` used only while unpacking adds 34). Windows now unpacks zips with extended-length paths (`\\?\`), while the path escape check still uses the plain path. (2) `winusb.ps1` could not find `Get-FileHash`. The cause was not confirmed; the hash is now computed with .NET `SHA256`. (1) was confirmed on real Windows: the cmdline-tools and Android SDK installs finished (2026-12-14). (2) was also confirmed on real Windows: the WinUSB driver install finished.
- The Windows host tests showed that `make_zip`, on finding a file that differs from SHA256SUMS, tried to delete the zip while it was still open and ended with `PermissionError` (Windows cannot delete an open file). It now deletes the zip after closing it and stops with `ValueError`. Tests that made 3.4 GB and 31 GB empty files with `truncate` could actually write zeros on Windows, which is slow or fills the disk, so they now use a size-only fake path and NTFS sparse files. After the fixes the Python host tests finished without failures on real Windows (2026-12-14, with the 21 e2fsprogs- and sh-only tests skipped).
- On Windows, the step 3 probe ended with `usb.core.NoBackendError: No backend available` before reaching mtkclient. The `usb.core.find` in `brom_unlock.py` that waits for a leftover 0E8D device did not name a backend. Windows has no system libusb, and mtkclient points at `Windows/libusb-1.0.dll` in its own package. It now uses the same DLL through `enter_fastboot.libusb_backend()`. The `fuse library not installed` on the first log line is the FUSE path being turned off on purpose and is not a problem. After the fix the probe passed on real Windows (2026-12-14).
- After the probe passed, the Windows window still showed mtkclient output as empty lines and then in bursts. On import, mtkclient rewraps `sys.stdout` in a UTF-8 `TextIOWrapper`, which on Windows turns `\n` into `\r\n` and buffers the output. The window treats `\r` as a progress-line rewrite and erased those lines. The output is now reconfigured with `newline="\n"` and `write_through=True` after mtkclient is imported, and the window treats `\r\n` as a line break.
- On Windows, the pre-unlock backup without userdata wrote about 20 GB of zeros even on NTFS. The sparse check looked at `st_blocks`, so it always said no on Windows, and NTFS really writes zeros when a file without the sparse mark is grown. Checking and building the copy now use `set_sparse` (FSCTL_SET_SPARSE), `set_size` (SetEndOfFile) and `allocated_size` (GetCompressedFileSizeW) in `app/archive.py`. If the sparse mark is refused, it still writes the zeros itself. Not yet checked on real Windows.
- The Windows ROM build ended with exit status 1 in `kotlinc.bat` while building the diagnostics CLI (`npay-diag`). `kotlinc.bat` re-reads arguments one by one with `%~1` and `shift`, so an unquoted `;` splits them. Python does not quote arguments without spaces, so the `android.jar;npay-hardware-sdk.jar` classpath was split in two. The step 2 Kotlin test passed because its classpath has one entry. `-classpath` now goes through an argument file (`@<tmp>/<name>.classpath.args`), with `\\` and `"` escaped inside quotes as kotlinc 2.1.21 parses them. The hardware test app build is the same. Compiling with such an argument file through a path containing a space was confirmed with kotlinc 2.1.21 on macOS, and a 23.2 GAPPS build with the hardware test app passed on real Windows (2026-12-14).
- The window log existed only on screen, so a failure on Windows could only be read by copying the screen. Each time the window opens, the same text now also goes to `work/logs/window-<date>-<time>-<pid>.log`, and only the latest 20 are kept. They can contain device details such as the serial, so they stay only in the program folder's `work/` (gitignored) (decided by the user on 2026-12-14).
- On Windows, a 23.2 GAPPS build with the hardware test app stopped with `Incorrect metadata in the image: \system\etc\npay-hwtest`. The test app's folder was made with `str(Path(HWTEST_APK).parent)`, which became a backslash path on Windows, and the ext4 editor took it as a single name. It is now built with `PurePosixPath`, and `write` and `mkdir` in `ext4img` refuse paths that do not start with `/` or contain `\`. After the fix, a build with the same options passed on real Windows (2026-12-14).
- WinUSB installation then failed with `libwdi:error [wdi_tokenize_file] Could not read file to tokenize` and `Access denied`. libwdi 1.5.1 opens the `--external` INF with `fopen(src, "r")` (text mode) and compares the byte count from `fread` with the `ftell` size. Windows text mode shrinks CRLF to LF, so the CRLF INF written by `winusb.ps1` never matched. The INF is now written with LF. The `drivers.ps1` of [naver-connect-tool](https://github.com/pigeon-brain/naver-connect-tool), which this was based on, also writes its LF template as is. The driver install for all four modes was confirmed to finish on real Windows (2026-12-14).

### Splitting out the ROM build and window design v3 (2026-12-15)

- **The ROM build left the install flow**: the install steps are now six: dependencies, host tests, pre-unlock backup, bootloader unlock, stock backup and ROM install (`core.STEP_NAMES`). The ROM build is done separately from the window's 'ROM builds' menu and with `app.cli build` in a terminal. The menu sits at the bottom of the left rail and shows the number of builds as a badge. It opens a page listing the builds (a card per build, the builds folder path and 'New build'). While idle it can be used at any time without the device, and the checkpoint's step does not change. When the window is open, `app.cli build` goes to the window session as the `build` mode.
- **Step 6 ROM install picks the build**: it always asks which build to install, offering one option per existing build plus 'Build a new one…' at the end (builds on the spot and continues the install). If there are no builds at all, it asks `There are no builds. Make one now?` (Build / No), and 'Build' builds on the spot while the device stays in the bootloader. Old checkpoints whose next step was the build move to the install.
- **Start screen**: `What would you like to do?` offers 'Install on the device' (the six steps) or 'Build the ROM only' (the 'ROM builds' page).
- **Window design v3**: a single green accent color. The left rail holds the six steps (the current one as a green pill), the overall progress below them (percentage and bar), and the 'ROM builds' menu at the very bottom. The right work area shows, in order, a green step badge (`N / 6`), the title and the time, the step description, a task card (task name, speed and time left or elapsed time, a thin bar), the 'Do this now' panel and the log. The time at the top right shows the step's estimate while idle, the time left while running, and the time it finished when done (on 2026-12-13 it showed only the time left while running).
- **Buttons**: 'Reset' (red text, only while idle) and 'Back' at the bottom left, and 'Next: N. …' / 'Stop' at the right. 'Reset' asks whether to clear your progress and then goes to the start screen. Builds and backups are kept.
- **Danger confirmations**: device-write warnings put 'No' (the default) on the left and a red 'Proceed' on the right. The build option 'Skip first-boot setup' is a checkbox.

## Verification

### Host tests

Run them with `python -m app.cli test`. All card data is synthetic fixtures.

| Target | What it checks |
| --- | --- |
| Install script (Python) | Command order for install, update, and restore against a mock fastboot; stopping on lock, reset consent, multiple devices, snapshot, group headroom, and write failures; unprefixed hex; bad manifests; build/release mismatches; Google package checks; regression for the vbmeta step false positive; `update` not formatting userdata |
| BROM unlock script (Python) | With a synthetic USER copy: GPT CRC, seccfg/vbmeta_a comparison, truncated copies, lock state before and after unlock, refusing to overwrite backup and unlock records, `--confirm` values. Device steps are not tested. |
| Install flow (Python) | Checkpoint save and resume, "Next" running one step without asking, skipped steps, remaining time estimate, command output capture and stop, stopping on No to the device-write warning and filling the `--confirm` value on Yes, the output folder (refusing one inside the program folder), when the program folder is deleted automatically, build option defaults and the ADB "Always" warning, backup zip hash check / hidden file exclusion / tamper rejection, zip and 7z extraction, build list sorting, step 6 picking among the builds or offering to build when there are none, the separate ROM build (`run_build`) leaving the checkpoint's step unchanged, old checkpoints whose next step was the build moving to the install |
| Install helper window (Python, PySide6) | Launched headless: rewriting `\r` progress lines in command output, device-write questions shown as a warning dialog, the build options dialog, disabling the stop button while writing to the device, the two buttons "Next" and "Stop" and "Next" following the checkpoint, asking whether to continue on reopen, the progress bar and download display |
| Launcher (sh) | One-line install with `NpayConnect.sh`: fresh install, keeping `work/` on reinstall, refusing a folder with `.git` or unrelated files, answering yes without a terminal, download failure. `NpayConnect.ps1` cannot run on this host, so only its file format is checked (ASCII only, Korean messages decode) |
| Stock backup script (Python) | Whether files made from a synthetic USER copy match what the install script expects, whether existing files are left untouched, and whether tampered metadata and backups without a hash record are rejected |
| Card codec (C++) | Run with address and undefined behavior sanitizers. Independent CRC vectors, frame truncation and tampering, real identity response layout and builds 0006/0010, model/firmware mismatch, ATR length and TCK, track TLV duplicates and truncation |
| Kotlin SDK | RF type, track lengths, IC choice between the two zones and brightness math, input range / return errors / corrupted response handling, return value of `verifyModule()` |
| ext4 editor (Python) | Writing new files and directories into mke2fs-made images, growing a directory by a block, building an extent index block from fragmented free space, replacing files, refusing unsupported features, running out of space. Results are checked with e2fsck and debugfs |
| ROM build (Python) | Keyboard language list and HeliBoard preference strings, default options matching the on-device template, build option argument checks, option values filled into the device scripts, SDK jar layout and reproducibility |
| Boot defaults (sh) | Runs `npay-defaults` and `npay-keyboard` against a fake `settings`: ADB first-boot/always/off, the screen timeout choices, and screen and keyboard options applied only when they change |
| Tools, checks, CLI, window session (Python) | Pinned-hash download and extraction (path escapes refused), remembering the temp work folder location, the tool checklist, WinUSB detection, CLI commands and session attach, session authentication and question answering |
| i18n (Python) | Korean and English keys and placeholders match, every key used in code exists |

On macOS arm64 with PySide6, all 148 Python tests found by `unittest discover` pass (2026-12-13).

Build outputs are checked by the build script: added files extracted from the image again and compared by hash, mode, and label, a self-check of bitmaps and free counts, `e2fsck -fn` passing (Windows has no e2fsck, so only the self-check), and the manifest record. The service is an AArch64 PIE using Android linker64, and its NEEDED libraries are libc, libm, and libdl.

### Device observations (2026-12-09)

Results up to the last build installed on the device with 22.2 GAPPS. `verify-boot` was part of the install script at that time and was removed on 2026-12-15. What was seen on 23.2 is in [After Android boots](#after-android-boots) and [Root boot scripts blocked on 23.2](#root-boot-scripts-blocked-on-232-2026-12-14).

| Item | Result |
| --- | --- |
| `verify-boot` | Passed. Android 15, API 35, arm64, slot A, release `22.2-20260105-GAPPS-EXT4-GSI`, reader service `running`, enforcing, three Google packages enabled |
| `/dev/ttyS1` | `crw-rw---- system system u:object_r:ttyS_device:s0` |
| `npay-hw identity` (shell UID, enforcing) | `NC1-KIS P10010` |
| reader-related avc denials | Nothing that affects the service. Only `noatsecure` from the init transition remains. |
| `rf`, `ic`, `msr` without a card | Returned frame error, frame error, and timeout respectively, and normal-mode identity was re-confirmed each time. No progress marker file was left behind. Confirmed on the build where the reader source last changed. |
| LED | MSR blue and IC green requests succeeded and the sysfs values matched. The user confirmed they lit up. |
| Battery display | After boot: `AC powered: false`, `status: 3`, `level: 100`, `present: true`. Still on one minute after boot. On the earlier build that used AC power, the user confirmed 100% in Settings and Quick Settings. |
| Screen | `screen_off_timeout=2147483647` |
| Keyboard | `init.svc.npay-keyboard=stopped`, package path `/system/app/HeliBoard/HeliBoard.apk`, default keyboard `helium314.keyboard/.latin.LatinIME`, AOSP keyboard not among enabled keyboards. The settings file is owned by the app UID and has the same label as the data folder. |
| Home app | Only `com.android.launcher3`. If another launcher is installed, it can be switched in default app settings or with `cmd package set-home-activity`. Switching has not been tried. |

## Not yet verified

**Card reader and peripherals**

- Reading RF type, IC ATR length, and MSR track lengths with real cards. The user postponed this.
- Confirming the IC OFF (E9/03) response on its own.
- Seeing the remaining LED colors, brightness changes, and OFF with your own eyes.
- The cause of the sound during checks and the meaning of `pay_buzzer`.
- Peripherals other than Wi-Fi (Bluetooth, Ethernet, audio, camera, light sensor, USB). Vendor HAL compatibility is not judged from the part listings in the spec sheet alone.

**ROM and defaults**

- Whether the defaults and keyboard settings go in on the first boot after a real factory reset (userdata format). Only verified by clearing the marker and reinstalling.
- Whether Korean actually types, and whether the charging indicator is gone on screen. The user has to check on screen.
- How the build options (screen timeout, keyboard languages, ADB) behave on the device, in full. On 23.2 only ADB `always`, the screen timeout set to never, and HeliBoard as the default keyboard were seen. That `first-boot` closes ADB on the next boot has only been checked by host tests.
- Installing and booting an image made with `ext4img.py` on the device (as of 2026-12-13). Builds after 2026-12-13 are made only with this editor, so the 23.2 device installs on 2026-12-14~15 went through this path.
- The actual effect on background work of reporting that no power is connected.
- Google account sign-in, Store downloads, Play Protect certification status.
- Whether the newer base (20261207) compiles together with this device's vendor policy, and whether it boots.

**Install and unlock tools**

- There is no record of running `restore` on the device. `install` with the fixed `install_rom.py` was run with 23.2 on 2026-12-14 ([2026-12-09 device install](#2026-12-09-device-install)).
- Running `backup` and `unlock` of `brom_unlock.py` on the device after the move.
- Running the device steps (unlock, install) on the device with the current launcher and setup helper (window, CLI).
- Steps that write to the device on a Windows host, such as backup, unlock and install. Until 2026-12-13 nothing had been run on Windows; on 2026-12-14 steps 1–2, the WinUSB driver, the step 3 probe and the ROM build were checked ([Windows fixes](#windows-fixes-2026-12-14)). Sparse file handling (`app/archive.py`) has not been checked on real Windows.
- The cause and reproduction conditions of the 09:19 USB error.
- What decides whether the device goes to BROM or back to Preloader after crash(0).
- Booting the stock OS after unlock. A custom ROM was flashed right after unlocking.
- Whether `lpdump-a.txt` matches real AOSP `lpdump` output.
- Linux hosts. The root requirement comes from the macOS kernel driver.
