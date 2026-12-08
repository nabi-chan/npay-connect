"""scripts/ext4img.py의 호스트 테스트. 작은 ext4 이미지를 mke2fs로 만들어 고친 뒤 e2fsck와 debugfs로 확인한다.

베이스 GSI와 같은 기능 조합(64bit·flex_bg·metadata_csum·저널 없음, uninit_bg)으로 만든다.
e2fsprogs가 없으면(Windows 등) 건너뛴다. 실제 GSI로 만든 이미지의 대조는 docs/시행착오.md에 기록했다.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "scripts"))
import ext4img  # noqa: E402

SEARCH = os.pathsep.join([os.environ.get("PATH", ""), "/opt/homebrew/opt/e2fsprogs/sbin",
                          "/usr/local/opt/e2fsprogs/sbin", "/sbin", "/usr/sbin"])


def working(name):
    """PATH에 있어도 실행되지 않는 것(버전이 정해지지 않은 shim 등)은 건너뛰고 실제로 도는 것을 고른다."""
    for folder in SEARCH.split(os.pathsep):
        exe = shutil.which(name, path=folder) if folder else None
        if exe and subprocess.run([exe, "-V"], capture_output=True).returncode == 0:
            return exe
    return None


TOOLS = {name: working(name) for name in ("mke2fs", "debugfs", "e2fsck")}
FEATURES = "ext_attr,dir_index,filetype,extent,sparse_super,large_file,huge_file,uninit_bg,dir_nlink,extra_isize"
CTX = b"u:object_r:system_file:s0\0"


class ImagePathTest(unittest.TestCase):
    def test_windows_paths_are_refused(self):
        """Windows에서 Path(...)로 만든 \\system\\etc\\npay-hwtest는 이름 하나로 들어가 라벨 검사에서야 걸렸다."""
        self.assertEqual(str(ext4img.image_path("/system/etc/npay-hwtest")), "/system/etc/npay-hwtest")
        for bad in ("\\system\\etc\\npay-hwtest", "system/etc", Path("/system/etc")):
            with self.assertRaises(ValueError, msg=repr(bad)):
                ext4img.image_path(bad)


@unittest.skipIf(not all(TOOLS.values()), "e2fsprogs 없음")
class Ext4ImageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.img = Path(self.tmp.name) / "fs.img"
        subprocess.run([TOOLS["mke2fs"], "-q", "-F", "-t", "ext2", "-O", "none", "-O", FEATURES, "-b", "4096",
                        "-I", "256", "-N", "2048", self.img, "16M"], check=True)
        self.debug("mkdir /system")

    def tearDown(self):
        self.tmp.cleanup()

    def debug(self, *commands):
        script = Path(self.tmp.name) / "cmds"
        script.write_text("\n".join(commands) + "\n")
        subprocess.run([TOOLS["debugfs"], "-w", "-f", script, self.img], check=True, capture_output=True)

    def cat(self, path):
        return subprocess.run([TOOLS["debugfs"], "-R", f"cat {path}", self.img], check=True,
                              capture_output=True).stdout

    def fsck(self):
        r = subprocess.run([TOOLS["e2fsck"], "-fn", self.img], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_new_files_grow_directory(self):
        names = [f"file-with-a-fairly-long-name-{i:04d}.bin" for i in range(250)]  # 블록 하나를 넘긴다
        with ext4img.Ext4Image(self.img) as fs:
            fs.mkdir("/system/app", 0o755, CTX)
            for i, name in enumerate(names):
                fs.write(f"/system/app/{name}", bytes([i % 256]) * (i * 37), 0o644, CTX)
            fs.flush()
            fs.check()
            self.assertEqual(sorted(fs.listdir("/system/app")), sorted(names))
            st = fs.stat("/system/app")
            self.assertGreater(st["size"], 4096)
        self.fsck()
        self.assertEqual(self.cat(f"/system/app/{names[100]}"), bytes([100]) * 3700)

    def test_fragmented_file_uses_index_block(self):
        # 빈 공간을 잘게 나눈다: 작은 파일을 채운 뒤 하나 건너 하나씩 지운다.
        blob = Path(self.tmp.name) / "blob"
        blob.write_bytes(b"x" * 4096 * 3)
        self.debug(*[f"write {blob} /system/f{i}" for i in range(1250)])
        self.debug(*[f"rm /system/f{i}" for i in range(0, 1250, 2)])
        data = os.urandom(4096 * 600)  # 남은 가장 큰 빈 구간보다 커서 여러 조각이 된다
        with ext4img.Ext4Image(self.img) as fs:
            fs.write("/system/big", data, 0o600, CTX)
            fs.flush()
            node = fs.inode(fs.lookup("/system/big"))
            extents, tree = fs.extents(node)
            self.assertGreater(len(extents), 4)
            self.assertEqual(len(tree), 1)
            self.assertEqual(fs.read("/system/big"), data)
            fs.check()
        self.fsck()
        self.assertEqual(self.cat("/system/big"), data)

    def test_replace_keeps_inode_and_sets_label(self):
        self.debug(f"write {__file__} /system/policy")
        with ext4img.Ext4Image(self.img) as fs:
            ino = fs.stat("/system/policy")["ino"]
            for data in (os.urandom(200_000), b"short", b""):
                fs.write("/system/policy", data, 0o644, b"u:object_r:sepolicy_file:s0\0", replace=True)
                fs.flush()
                st = fs.stat("/system/policy")
                self.assertEqual((st["ino"], st["size"], st["mode"]), (ino, len(data), 0o644))
                self.assertEqual(st["context"], b"u:object_r:sepolicy_file:s0\0")
                self.assertEqual(fs.read("/system/policy"), data)
                fs.check()
        self.fsck()
        out = subprocess.run([TOOLS["debugfs"], "-R", "stat /system/policy", self.img], capture_output=True,
                             text=True).stdout
        self.assertIn('security.selinux (28) = "u:object_r:sepolicy_file:s0\\000"', out)

    def test_refuses_unknown_features(self):
        other = Path(self.tmp.name) / "csum.img"
        subprocess.run([TOOLS["mke2fs"], "-q", "-F", "-t", "ext4", "-O", "metadata_csum", "-b", "4096",
                        other, "16M"], check=True)
        with self.assertRaises(ext4img.Ext4Error):
            ext4img.Ext4Image(other)

    def test_no_space(self):
        with ext4img.Ext4Image(self.img) as fs:
            with self.assertRaises(ext4img.Ext4Error):
                fs.write("/system/huge", b"\0" * (32 << 20), 0o644, CTX)


if __name__ == "__main__":
    unittest.main()
