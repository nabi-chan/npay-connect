import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import archive  # noqa: E402
from app.i18n import set_language  # noqa: E402
import install_rom as rom


DEVICE_SYSTEM_BYTES = 1649479680


def sparse_file(path, size):
    """size 바이트짜리 빈 파일을 디스크를 거의 쓰지 않는 희소 파일로 만든다. 내용은 테스트가 읽지 않는다.
    Windows는 truncate로 늘리면 0을 실제로 써서(1.6GB, 31GB) 디스크를 채우므로 app.archive의 NTFS 희소 표시를 쓴다.
    희소 파일을 만들 수 없는 파일 시스템이면 그 테스트를 건너뛴다."""
    with open(path, "wb") as f:
        if not archive.set_sparse(f):
            raise unittest.SkipTest("희소 파일을 만들 수 없는 파일 시스템이에요")
        archive.set_size(f, size)


class Fake(rom.Device):
    def __init__(self, mode="no", unlocked="yes"):
        super().__init__("fixture")
        self.mode, self.unlocked = mode, unlocked
        self.size_a, self.snapshot = DEVICE_SYSTEM_BYTES, "none"
        self.ops = []
        self.fail = None

    def present(self):
        return True

    def fb(self, *args, timeout=15, stream=False):
        if args[0] == "getvar":
            key = args[1]
            values = {"is-userspace": self.mode, "unlocked": self.unlocked,
                      "secure": "no", "product": "s1551_public_combo", "current-slot": "a",
                      "snapshot-update-status": self.snapshot, "is-logical:system_a": "yes",
                      "partition-type:system_a": "raw", "partition-size:vbmeta_a": "800000",
                      "partition-size:super": "240000000", "partition-size:system_a": hex(self.size_a)}
            return f"(bootloader) {key}: {values[key]}\nFinished. Total time: 0.001s\n"
        self.ops.append(args)
        if args[0] == self.fail:
            raise ValueError("injected transport failure")
        if args == ("reboot", "fastboot"):
            self.mode = "yes"
        elif args == ("reboot", "bootloader"):
            self.mode = "no"
        elif args[0] == "resize-logical-partition":
            self.size_a = int(args[2])
        return "OKAY"


class InstallTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        set_language("en")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        (self.folder / "stock-vbmeta_a.bin").touch()
        self.img = self.folder / "system.img"
        self.img.touch()
        sparse_file(self.folder / "stock-system_a.img", DEVICE_SYSTEM_BYTES)
        self.size = DEVICE_SYSTEM_BYTES + 4096
        sparse_file(self.img, self.size)
        self.device = Fake()
        self.limit = self.size

    def flash(self, action="install", confirm="ERASE-USERDATA:fixture"):
        rom.flash(self.device, action, self.img, self.folder, {"product": "s1551_public_combo"},
                  (["system_a"], self.limit), confirm)

    def test_order(self):
        self.flash()
        self.assertEqual([c[0] for c in self.device.ops],
                         ["reboot", "resize-logical-partition", "-S", "format:f2fs",
                          "reboot", "--disable-verity", "reboot"])
        self.assertIn(("format:f2fs", "userdata"), self.device.ops)
        self.assertIn(("-S", "128M", "flash", "system_a", str(self.img)), self.device.ops)
        self.assertEqual(self.device.ops[-2][1:4], ("--disable-verification", "flash", "vbmeta_a"))

    def test_update_keeps_userdata(self):
        self.flash("update", "KEEP-USERDATA:fixture")
        self.assertEqual([c[0] for c in self.device.ops],
                         ["reboot", "resize-logical-partition", "-S", "reboot", "--disable-verity", "reboot"])
        self.device = Fake()
        with self.assertRaises(ValueError):
            self.flash("update", "ERASE-USERDATA:fixture")
        self.assertEqual(self.device.ops, [])

    def test_restore(self):
        self.device.size_a = self.size
        self.flash("restore", "RESTORE-A:fixture")
        self.assertEqual([c[0] for c in self.device.ops], ["reboot", "-S", "reboot", "flash", "reboot"])

    def test_locked_and_missing_confirmation(self):
        self.device.unlocked = "no"
        with self.assertRaises(ValueError):
            self.flash()
        self.device.unlocked = "yes"
        with self.assertRaises(ValueError):
            self.flash(confirm="")
        self.assertEqual(self.device.ops, [])

    def test_snapshot_and_group(self):
        for snapshot, limit in [("merging", self.size), ("none", DEVICE_SYSTEM_BYTES)]:
            self.device = Fake()
            self.device.snapshot, self.limit = snapshot, limit
            with self.assertRaises(ValueError):
                self.flash()
            self.assertEqual(self.device.ops, [("reboot", "fastboot")])

    def test_failed_flash_precedes_wipe(self):
        self.device.fail = "-S"
        with self.assertRaises(ValueError):
            self.flash()
        self.assertEqual(self.device.ops[-1][0], "-S")

    def test_wrong_device(self):
        d = rom.Device("fixture")
        with patch.object(rom, "run", return_value="fixture\tfastboot\nsecond\tfastboot\n"):
            with self.assertRaises(ValueError):
                d.fb("reboot")

    def test_getvar_and_group_formats(self):
        self.assertEqual(self.device.size("vbmeta_a"), 8388608)
        with patch.object(rom, "run", return_value="fixture fastboot\n"):
            self.assertTrue(self.device.present())
        layout = ("Partition table:\n Name: system_a\n Group: main_a\n Attributes: readonly\n"
                  " Name: vendor_b\n Group: main_b\n Attributes: readonly\nSuper partition layout:\n"
                  "Group table:\n Name: main_a\n Maximum size: 8589934592 bytes\n")
        self.assertEqual(rom.group_members(layout), (["system_a"], 8589934592))
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "FAILED (bad)")):
            with self.assertRaises(ValueError):
                rom.run(["fastboot", "devices"], 1)

    def test_vbmeta_super_probe_is_not_a_failure(self):
        probe = ("Fetching super (offset=0, size=100000)             FAILED (fetch:super:0x00000000:0x00100000 "
                 "request failed: remote: 'unknown command')\n"
                 "Failed to fetch first 1048576 bytes of super partition\n"
                 "Rewriting vbmeta struct at offset: 0\n")
        done = "Sending 'vbmeta_a' (8192 KB)                       OKAY [  0.196s]\nWriting 'vbmeta_a'" \
               "                                 OKAY [  0.114s]\nFinished. Total time: 0.325s\n"
        for output, ok in ((probe + done, True),
                           (probe + "FAILED (remote: 'not allowed')\n", False),
                           ("Failed to boot into userspace fastboot\n", False)):
            with self.subTest(output[-40:]), \
                    patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 0, output)):
                if ok:
                    self.assertEqual(rom.run(["fastboot"], 1), output)
                else:
                    with self.assertRaises(ValueError):
                        rom.run(["fastboot"], 1)
        with patch.object(subprocess, "run", return_value=subprocess.CompletedProcess([], 1, probe + done)):
            with self.assertRaises(ValueError):
                rom.run(["fastboot"], 1)

    def test_custom_manifest_tamper(self):
        (self.folder / "manifest.json").write_text('{"profile":"other","base_sha256":"bad"}')
        with self.assertRaises(ValueError):
            rom.release_image(self.folder)

    def test_stock_system_extents(self):
        for size in (DEVICE_SYSTEM_BYTES, 1679482880):
            layout = ("Partition table:\n------------------------\n  Name: system_a\n"
                      "  Group: main_a\n  Attributes: readonly\n  Extents:\n"
                      f"    0 .. 7 linear super 2048\n    8 .. {size // 512 - 1} linear super 4096\n"
                      "------------------------\nSuper partition layout:\n")
            self.assertEqual(rom.stock_system_size(layout), size)
            with self.assertRaisesRegex(ValueError, "extent"):
                rom.stock_system_size(layout.replace("    8 ..", "    7 .."))


class ReleaseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        set_language("en")

    def test_legacy_manifest_and_crossed_base(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path = folder / "manifest.json"
            manifest = {"profile": rom.PROFILE, "base_sha256": rom.REFERENCES["vanilla"].sha256}
            path.write_text(json.dumps(manifest))
            self.assertEqual(rom.read_manifest(folder)[1], "vanilla")
            manifest["variant"] = "gapps"
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "(?i)wrong release"):
                rom.read_manifest(folder)
            manifest["base_sha256"] = rom.REFERENCES["gapps"].sha256
            path.write_text(json.dumps(manifest))
            self.assertEqual(rom.read_manifest(folder)[1], "gapps")

    def test_update_checks_recorded_lineage(self):
        """22.2와 23.2는 서명 키가 달라 update로 바꾸면 부팅하지 못한다. 기록이 다르면 멈추고, 없으면 경고만 한다."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with patch("builtins.print") as said:
                rom.check_update(folder, "23.2")  # 기록 없음: 경고만
            self.assertIn("no install record", said.call_args[0][0])
            rom.record_install(folder, "install", {"build_id": "abc"}, "gapps-23.2")
            record = json.loads((folder / rom.INSTALLED).read_text())
            self.assertEqual(record, {"lineage": "23.2", "variant": "gapps-23.2", "build_id": "abc"})
            rom.check_update(folder, "23.2")
            with self.assertRaisesRegex(ValueError, "LineageOS 23.2 and this build is 22.2"):
                rom.check_update(folder, "22.2")
            rom.record_install(folder, "restore", None, None)  # 순정으로 돌아가면 기록을 지운다
            self.assertFalse((folder / rom.INSTALLED).exists())

    def test_update_refused_before_any_write(self):
        """main은 기록된 버전이 다르면 기기에 쓰기(flash) 전에 멈추고, 기록도 바꾸지 않는다."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            rom.record_install(folder, "install", {}, "gapps")  # 22.2
            argv = ["install_rom.py", "update", "--serial", "SN", "--backups", str(folder), "--release", str(folder),
                    "--confirm", "KEEP-USERDATA:SN"]
            with patch.object(sys, "argv", argv), patch.object(rom, "Device"), \
                    patch.object(rom, "verify_backups", return_value=({"product": rom.PRODUCT}, ([], 0))), \
                    patch.object(rom, "read_manifest", return_value=({}, "gapps-23.2")), \
                    patch.object(rom, "release_image", return_value=folder / "system.img"), \
                    patch.object(rom, "flash") as flash:
                with self.assertRaisesRegex(ValueError, "signing keys differ"):
                    rom.main()
            flash.assert_not_called()
            self.assertEqual(json.loads((folder / rom.INSTALLED).read_text())["lineage"], "22.2")


class BackupCheck(unittest.TestCase):
    """6단계(ROM 설치) 백업 대조: 쓰기·복구에 쓰는 파일은 해시로, USER 원본은 크기만. 통과한 파일은 바뀌지 않았으면 다시 읽지 않는다."""

    @classmethod
    def setUpClass(cls):
        set_language("ko")

    def setUp(self):
        import hashlib
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        vbmeta = bytearray(256)
        vbmeta[:4] = b"AVB0"
        contents = {"emmc_boot1.bin": b"b1".ljust(4194304, b"\0"), "emmc_boot2.bin": b"b2".ljust(4194304, b"\0"),
                    "seccfg-before.bin": b"seccfg", "stock-system_a.img": b"system", "stock-vbmeta_a.bin": bytes(vbmeta),
                    "lpdump-a.txt": b"layout", "device.json": b'{"serial": "fixture", "product": "p"}'}
        for name, data in contents.items():
            (self.folder / name).write_bytes(data)
        sparse_file(self.folder / "emmc_user_full.bin", rom.BACKUPS["emmc_user_full.bin"])  # 빈 자리만 있는 31GB, 내용은 해시하지 않는다
        lines = [f"{hashlib.sha256(d).hexdigest()}  {n}" for n, d in contents.items()]
        lines.append(f"{'0' * 64}  emmc_user_full.bin")  # 6단계는 원본 해시를 읽지 않는다
        (self.folder / "SHA256SUMS").write_text("\n".join(lines) + "\n")
        for target, value in (("stock_system_size", 6), ("group_members", (["system_a"], 0))):
            patcher = patch.object(rom, target, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def check(self):
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(rom, "sha256_files", wraps=rom.sha256_files) as hashed:
            rom.verify_backups(self.folder, "fixture")
        return out.getvalue(), [p.name for call in hashed.call_args_list for p in call.args[0]]

    def test_hash_once_then_remember(self):
        out, hashed = self.check()
        self.assertNotIn("emmc_user_full.bin", hashed)  # 원본은 크기만
        self.assertEqual(len(hashed), 7)
        self.assertIn("크기만 확인했어요", out)
        self.assertTrue((self.folder / rom.VERIFIED).exists())
        out, hashed = self.check()
        self.assertEqual(hashed, [])  # 바뀐 게 없으면 다시 읽지 않는다
        self.assertIn("다시 읽지 않아요", out)

    def test_changed_file_is_hashed_again_and_rejected(self):
        self.check()
        (self.folder / "stock-vbmeta_a.bin").write_bytes(b"AVB0".ljust(256, b"\1"))
        with self.assertRaisesRegex(ValueError, "stock-vbmeta_a.bin"):
            self.check()

    def test_user_image_size_still_checked(self):
        with (self.folder / "emmc_user_full.bin").open("r+b") as f:
            f.truncate(4096)
        with self.assertRaisesRegex(ValueError, "emmc_user_full.bin"):
            self.check()

    def test_record_for_other_hash_is_ignored(self):
        self.check()
        record = self.folder / rom.VERIFIED
        record.write_text(record.read_text().replace('"sha256": "', '"sha256": "0'))
        _, hashed = self.check()
        self.assertEqual(len(hashed), 7)


class FlashProgress(unittest.TestCase):
    """system_a 기록은 fastboot 출력을 그때그때 보여 주고, sparse 조각 번호를 단계 진행으로 알린다."""

    def stream(self, script, env, timeout=10):
        import contextlib
        import io
        out = io.StringIO()
        with patch.dict(rom.os.environ if hasattr(rom, "os") else __import__("os").environ, env, clear=False), \
                contextlib.redirect_stdout(out):
            result = rom.run_streaming([sys.executable, "-c", script], timeout)
        return result, out.getvalue().splitlines()

    def test_sparse_chunks_become_steps(self):
        script = ("print(\"Sending sparse 'system_a' 1/3 (131068 KB)  OKAY [  3.0s]\"); "
                  "print(\"Writing 'system_a' 1/3  OKAY [  1.0s]\"); "
                  "print(\"Sending sparse 'system_a' 3/3 (1000 KB)  OKAY [  0.1s]\"); print('Finished.')")
        result, lines = self.stream(script, {"NPAY_PROGRESS": "1"})
        self.assertIn("Finished.", result)
        self.assertIn("@@npay-progress 1 3 steps", lines)
        self.assertIn("@@npay-progress 3 3 steps", lines)
        self.assertEqual(lines[-1], "@@npay-progress 0 0")
        _, plain = self.stream(script, {"NPAY_PROGRESS": ""})
        self.assertFalse([line for line in plain if line.startswith("@@")])  # 터미널에서는 진행 줄이 없다

    def test_failure_and_timeout(self):
        with self.assertRaises(ValueError):
            self.stream("print('FAILED (remote: no)')", {})
        with self.assertRaises(subprocess.TimeoutExpired):
            self.stream("import time; time.sleep(5)", {}, timeout=0.5)


if __name__ == "__main__":
    unittest.main()
