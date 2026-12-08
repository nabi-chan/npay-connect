import contextlib
import io
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.i18n import set_language  # noqa: E402
import brom_unlock as brom

USER_SIZE = 64 << 20
PART_SIZE = 1 << 20
SECCFG_LBA, VBMETA_LBA, USERDATA_LBA = 4096, 8192, 16384


def seccfg(lock, verity=0, digest=b"\x11" * 32):
    head = struct.pack("<7I", 0x4D4D4D4D, 4, 0x3C, lock, verity, 0, 0x45454545)
    return (head + digest).ljust(PART_SIZE, b"\0")


def gpt_header(entries, backup_lba):
    head = bytearray(92)
    struct.pack_into("<8sII", head, 0, b"EFI PART", 0x10000, 92)
    struct.pack_into("<QQ", head, 24, 1, backup_lba)
    struct.pack_into("<QIII", head, 72, 2, len(entries) // 128, 128, zlib.crc32(entries))
    struct.pack_into("<I", head, 16, zlib.crc32(bytes(head)))
    return bytes(head)


def entry(name, first_lba):
    last_lba = first_lba + PART_SIZE // 512 - 1
    return b"\x01" * 32 + struct.pack("<QQQ", first_lba, last_lba, 0) + name.encode("utf-16le").ljust(72, b"\0")


class BackupCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        set_language("ko")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.session = Path(tmp.name)
        size = patch.object(brom, "USER_SIZE", USER_SIZE)
        size.start()
        self.addCleanup(size.stop)
        self.vbmeta = b"AVB0".ljust(PART_SIZE, b"\x22")
        self.write(seccfg(1))

    def write(self, device_seccfg, saved_seccfg=None):
        entries = (entry("seccfg", SECCFG_LBA) + entry("vbmeta_a", VBMETA_LBA)
                   + entry("userdata", USERDATA_LBA)).ljust(128 * 8, b"\0")
        backup_lba = USER_SIZE // 512 - 1
        with open(self.session / "emmc_user_full.bin", "wb") as user:
            user.truncate(USER_SIZE)
            for offset, data in ((0x200, gpt_header(entries, backup_lba)), (0x400, entries),
                                 (SECCFG_LBA * 512, device_seccfg), (VBMETA_LBA * 512, self.vbmeta),
                                 (backup_lba * 512, b"EFI PART")):
                user.seek(offset)
                user.write(data)
        (self.session / "seccfg-before.bin").write_bytes(saved_seccfg or device_seccfg)
        (self.session / "stock-vbmeta_a.bin").write_bytes(self.vbmeta)
        (self.session / "preloader_fixture.bin").write_bytes(b"fixture")
        for name in ("emmc_boot1.bin", "emmc_boot2.bin"):
            (self.session / name).write_bytes(b"EMMC_BOOT".ljust(brom.BOOT_SIZE, b"\0"))

    def check(self, call, *args, **kwargs):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                call(*args, **kwargs)
            except SystemExit as stop:
                return stop.code, out.getvalue()
            except ValueError as error:
                return str(error), out.getvalue()
        return 0, out.getvalue()

    def test_locked_backup_passes(self):
        code, out = self.check(brom.check_backup, self.session, expect_lock=(1, 0))
        self.assertEqual(code, 0, out)
        self.assertIn("파티션 3개", out)
        self.assertNotIn("실패", out)
        self.assertNotIn("userdata", out)  # 전체 백업에는 제외 표시가 없다

    def test_skipped_userdata_marker_must_match_gpt(self):
        marker = self.session / brom.SKIP_MARKER
        marker.write_text(json.dumps({"partition": "userdata", "offset": USERDATA_LBA * 512, "length": PART_SIZE}))
        code, out = self.check(brom.check_backup, self.session)
        self.assertEqual(code, 0, out)
        self.assertIn("userdata 제외 표시가 GPT와 맞아요", out)
        marker.write_text(json.dumps({"partition": "userdata", "offset": 0, "length": PART_SIZE}))
        code, out = self.check(brom.check_backup, self.session)
        self.assertEqual(code, 1)
        self.assertIn("실패  userdata 제외 표시", out)


    def test_already_unlocked_backup_is_not_an_unlock_precondition(self):
        self.write(seccfg(3))
        self.assertEqual(self.check(brom.check_backup, self.session)[0], 0)
        code, out = self.check(brom.check_backup, self.session, expect_lock=(1, 0))
        self.assertEqual(code, 1)
        self.assertIn("실패  언락 전 상태", out)

    def test_saved_seccfg_must_match_user_image(self):
        self.write(seccfg(1), saved_seccfg=seccfg(1, digest=b"\x33" * 32))
        code, out = self.check(brom.check_backup, self.session)
        self.assertEqual(code, 1)
        self.assertIn("실패  USER 사본 안의 seccfg", out)

    def test_truncated_user_image(self):
        with open(self.session / "emmc_user_full.bin", "r+b") as user:
            user.truncate(USER_SIZE - 512)
        code, out = self.check(brom.check_backup, self.session)
        self.assertEqual(code, 1)
        self.assertIn("실패  emmc_user_full.bin", out)

    def test_corrupt_gpt_entries(self):
        with open(self.session / "emmc_user_full.bin", "r+b") as user:
            user.seek(0x400 + 56)  # 첫 항목의 이름
            user.write(b"x")
        code, _ = self.check(brom.check_backup, self.session)
        self.assertEqual(code, "GPT 항목 CRC가 맞지 않아요.")

    def test_unlocked_readback(self):
        (self.session / "seccfg-after.bin").write_bytes(seccfg(3, digest=b"\x44" * 32))
        self.assertEqual(self.check(brom.check_unlocked, self.session)[0], 0)

    def test_readback_still_locked(self):
        (self.session / "seccfg-after.bin").write_bytes(seccfg(1))
        self.assertEqual(self.check(brom.check_unlocked, self.session)[0], 1)

    def test_readback_changed_outside_lock_fields(self):
        (self.session / "seccfg-after.bin").write_bytes(seccfg(3)[:-1] + b"\x01")
        code, out = self.check(brom.check_unlocked, self.session)
        self.assertEqual(code, 1)
        self.assertIn("실패  lock state와 해시 구간", out)


class SkipUserdata(unittest.TestCase):
    """userdata를 뺀 USER 사본: 앞뒤만 읽고 같은 크기에 userdata 구간만 0으로 둔다."""

    @classmethod
    def setUpClass(cls):
        set_language("ko")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        cwd = os.getcwd()
        os.chdir(tmp.name)  # mtkclient 자식은 세션 폴더에서 돈다
        self.addCleanup(os.chdir, cwd)
        self.dir = Path(tmp.name)
        self.flash = bytes(range(256)) * (USER_SIZE // 256)
        self.reads = []

    def handler(self, start_lba=USERDATA_LBA, sectors=PART_SIZE // 512, short=None):
        def da_ro(start, length, filename, parttype):
            self.reads.append((start, length, parttype))
            data = self.flash[start:start + length]
            if short == start:
                data = data[:-512]
            Path(filename).write_bytes(data)
            return True
        gpt = SimpleNamespace(partentries=[SimpleNamespace(name="seccfg", sector=SECCFG_LBA, sectors=2048),
                                           SimpleNamespace(name="userdata", sector=start_lba, sectors=sectors)])
        daloader = SimpleNamespace(get_gpt=lambda: (b"", gpt),
                                   daconfig=SimpleNamespace(storage=SimpleNamespace(flashsize=USER_SIZE)))
        return SimpleNamespace(mtk=SimpleNamespace(daloader=daloader), config=SimpleNamespace(pagesize=512),
                               da_ro=da_ro, error=lambda message: print(message))

    def run_dump(self, handler, sparse=True):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(brom, "supports_sparse", return_value=sparse):
            try:
                brom.dump_user_without_userdata(handler, "./emmc_user_full.bin")
            except SystemExit as stop:
                return stop.code, out.getvalue()
        return 0, out.getvalue()

    def test_reads_around_userdata_and_zeroes_it(self):
        code, out = self.run_dump(self.handler())
        self.assertEqual(code, 0, out)
        start, end = USERDATA_LBA * 512, USERDATA_LBA * 512 + PART_SIZE
        self.assertEqual(self.reads, [(0, start, "user"), (end, USER_SIZE - end, "user")])
        image = (self.dir / "emmc_user_full.bin").read_bytes()
        self.assertEqual(len(image), USER_SIZE)
        self.assertEqual(image[:start], self.flash[:start])
        self.assertEqual(image[start:end], bytes(PART_SIZE))
        self.assertEqual(image[end:], self.flash[end:])
        self.assertEqual(json.loads((self.dir / brom.SKIP_MARKER).read_text()),
                         {"partition": "userdata", "offset": start, "length": PART_SIZE, "sparse": True})
        self.assertFalse((self.dir / "emmc_user_full.bin.tail").exists())
        self.assertNotIn("0 채우기", out)  # 희소 파일이 되는 디스크는 따로 채우지 않는다

    def test_fills_zeros_when_sparse_mark_is_refused(self):
        """희소 파일이 된다고 봤어도 사본에 희소 표시(NTFS)를 하지 못하면 직접 0으로 채운다."""
        with patch.object(brom, "set_sparse", return_value=False):
            code, out = self.run_dump(self.handler())
        self.assertEqual(code, 0, out)
        start, end = USERDATA_LBA * 512, USERDATA_LBA * 512 + PART_SIZE
        image = (self.dir / "emmc_user_full.bin").read_bytes()
        self.assertEqual((len(image), image[start:end]), (USER_SIZE, bytes(PART_SIZE)))
        self.assertEqual(image[end:], self.flash[end:])
        self.assertIn("0 채우기", out)

    def test_fills_zeros_with_progress_without_sparse_files(self):
        """exFAT처럼 희소 파일이 안 되는 디스크는 userdata 구간을 직접 0으로 채우며 진행을 알린다."""
        code, out = self.run_dump(self.handler(), sparse=False)
        self.assertEqual(code, 0, out)
        start, end = USERDATA_LBA * 512, USERDATA_LBA * 512 + PART_SIZE
        image = (self.dir / "emmc_user_full.bin").read_bytes()
        self.assertEqual(len(image), USER_SIZE)
        self.assertEqual(image[:start], self.flash[:start])
        self.assertEqual(image[start:end], bytes(PART_SIZE))
        self.assertEqual(image[end:], self.flash[end:])
        self.assertFalse(json.loads((self.dir / brom.SKIP_MARKER).read_text())["sparse"])
        self.assertIn("0으로 채워요", out)
        self.assertIn("0 채우기 0.0/0.0GiB", out)  # 1MiB라 GiB로는 0.0

    def test_fill_zeros_reports_every_gib(self):
        buf = io.BytesIO()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            brom.fill_zeros(buf, 10, 10 + 5 * 1024, chunk=1024, every=2048)
        self.assertEqual(buf.getvalue(), bytes(10 + 5 * 1024))
        self.assertEqual(out.getvalue().count("0 채우기"), 3)  # 2KiB, 4KiB, 마지막

    def test_userdata_at_the_end_needs_no_tail(self):
        sectors = (USER_SIZE - USERDATA_LBA * 512) // 512
        code, _ = self.run_dump(self.handler(sectors=sectors))
        self.assertEqual(code, 0)
        self.assertEqual(len(self.reads), 1)
        self.assertEqual((self.dir / "emmc_user_full.bin").stat().st_size, USER_SIZE)

    def test_short_read_stops(self):
        code, out = self.run_dump(self.handler(short=USERDATA_LBA * 512 + PART_SIZE))
        self.assertEqual(code, 7)
        self.assertIn("다 읽지 못했어요", out)

    def test_missing_userdata_stops_before_reading(self):
        code, _ = self.run_dump(self.handler(sectors=0))
        self.assertEqual(code, 6)
        self.assertEqual(self.reads, [])


class CommandLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        set_language("ko")

    def run_main(self, *argv):
        err = io.StringIO()
        with patch.object(sys, "argv", ["brom_unlock.py", *argv]), contextlib.redirect_stderr(err), \
                patch.object(brom, "device_stage", side_effect=AssertionError("기기 단계에 닿으면 안 된다")):
            with self.assertRaises(SystemExit) as stop:
                brom.main()
        return stop.exception.code

    def test_backup_refuses_to_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "seccfg-before.bin").write_bytes(b"kept")
            self.assertIn("덮어쓰지 않아요", self.run_main("backup", "--session", tmp))
            self.assertEqual((Path(tmp) / "seccfg-before.bin").read_bytes(), b"kept")

    def test_backup_refuses_when_skip_marker_is_left(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / brom.SKIP_MARKER).write_text("{}")
            self.assertIn(brom.SKIP_MARKER, self.run_main("backup", "--session", tmp, "--skip-userdata"))

    def test_unlock_needs_exact_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("--confirm", self.run_main("unlock", "--session", tmp, "--confirm", "yes"))

    def test_unlock_keeps_previous_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "seccfg-after.bin").write_bytes(b"kept")
            code = self.run_main("unlock", "--session", tmp, "--confirm", brom.CONFIRM)
            self.assertIn("seccfg-after.bin이 이미 있어요", code)



class MtkChild(unittest.TestCase):
    def test_waits_for_usb_with_mtkclient_backend(self):
        """남은 0E8D 장치를 기다릴 때도 mtkclient에 든 libusb를 쓴다. Windows에서 NoBackendError로 probe가 끝났다."""
        import enter_fastboot
        # run_mtkclient처럼 FUSE 경로를 끄고 불러온다. 블록이 끝나면 불러온 mtkclient 모듈과 바꾼 클래스가 사라진다.
        with patch.dict(sys.modules, {"mfusepy": None}):
            try:  # mtkclient는 import할 때 sys.stdout을 떼어 다시 감싸므로 그동안 테스트 출력을 비켜 둔다.
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    import usb.core
                    import mtkclient.mtk
                    import mtkclient.Library.DA.mtk_da_handler  # noqa: F401
            except ImportError:
                self.skipTest("mtkclient 없음")
            backend, seen = object(), []
            device = usb.core.Device
            # Windows에서 mtkclient가 감싼 출력처럼 \n을 \r\n으로 바꾸고 쌓아 두는 래퍼
            raw = io.BytesIO()
            wrapped = io.TextIOWrapper(raw, encoding="utf-8", newline="\r\n")
            with patch.object(enter_fastboot, "libusb_backend", return_value=backend), \
                    patch.object(usb.core, "find", side_effect=lambda **kw: seen.append(kw)), \
                    patch.object(device, "is_kernel_driver_active", device.is_kernel_driver_active), \
                    patch.object(mtkclient.mtk, "main") as mtk_main, \
                    patch.object(sys, "argv", ["brom_unlock.py"]), patch.dict(os.environ, {brom.SKIP_ENV: ""}), \
                    patch.object(sys, "stdout", wrapped), patch.object(sys, "stderr", io.StringIO()):
                brom.run_mtkclient("commands.txt")
                print("DA 보내기")
                self.assertTrue(raw.getvalue().endswith("DA 보내기\n".encode()))  # \r\n이 아니고 바로 나간다
        self.assertEqual(seen, [{"idVendor": 0x0E8D, "backend": backend}])
        mtk_main.assert_called_once()

if __name__ == "__main__":
    unittest.main()
