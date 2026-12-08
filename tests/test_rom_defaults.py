"""templates/boot/의 npay-adb.j2·npay-keyboard.j2·npay-defaults.j2를 빌드 옵션으로 렌더링해 호스트 sh에서 돌려 본다.

settings·cmd·ime·am 등 기기 명령은 가짜 함수로 바꾸고, settings 값은 임시 폴더의 파일로 둔다.
기기 셸(mksh)과 같은 POSIX 문법만 쓰는지도 함께 본다. sh가 없는 Windows에서는 건너뛴다.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "scripts"))
try:
    import jinja2  # noqa: F401
    import build_rom
except ImportError:  # Jinja2가 없는 Python
    build_rom = None
SH = shutil.which("sh")
# 테스트가 넘기지 않은 옵션의 값
DEFAULTS = {"NPAY_BUILD": "", "NPAY_ADB": "always", "NPAY_SCREEN_TIMEOUT": "never", "NPAY_KEYBOARD": "ko"}

FAKES = r'''
settings() {
    f="$STORE/$2.$3"
    case "$1" in
        get) [ -f "$f" ] && cat "$f" || echo null ;;
        put) printf '%s' "$4" > "$f" ;;
        delete) rm -f "$f" ;;
    esac
}
cmd() { :; }
ime() { [ "$1" = list ] && echo helium314.keyboard/.latin.LatinIME; echo "ime $*" >> "$STORE/log"; }
am() { echo "am $*" >> "$STORE/log"; }
pm() { echo "pm $*" >> "$STORE/log"; }
bmgr() { echo "bmgr $*" >> "$STORE/log"; }
content() { echo "content $*" >> "$STORE/log"; }
setprop() { echo "setprop $*" >> "$STORE/log"; }
getprop() {
    case "$1" in
        init.svc.adbd) echo running ;;
        sys.usb.config) cat "$STORE/prop.sys.usb.config" 2>/dev/null ;;
    esac
}
sleep() { :; }
restorecon() { :; }
chown() { :; }
chcon() { :; }
'''


@unittest.skipIf(SH is None or build_rom is None, "sh 또는 Jinja2 없음")
class RomDefaultsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.store = self.dir / "settings"
        self.store.mkdir()
        (self.dir / "adbroot").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def boot(self, **options):
        o = {**DEFAULTS, **options}
        values = {"adb": o["NPAY_ADB"], "screen_timeout": o["NPAY_SCREEN_TIMEOUT"], "setup": o.get("NPAY_SETUP", "normal"),
                  "keyboard_languages": o["NPAY_KEYBOARD"].split(",")}
        self.scripts = build_rom.defaults_scripts(values, o["NPAY_BUILD"])
        for name in ("npay-adb", "npay-keyboard", "npay-defaults"):  # init의 순서
            self.run_script(name)
        self.usb_follows()

    def run_script(self, name):
        script = self.scripts[f"/system/bin/{name}"].decode()
        script = script.replace("/data/adbroot", str(self.dir / "adbroot"))
        script = script.replace("/sys/class/xcusb_class/usbsel_device", str(self.dir / "usbsel"))
        script = script.replace("/data/user_de/0/$PKG", str(self.dir / "nonexistent"))
        subprocess.run([SH, "-c", FAKES + script], check=True, env={"STORE": str(self.store), "PATH": "/usr/bin:/bin"})

    def usb_follows(self):
        """Android가 USB 디버깅에 맞춰 sys.usb.config를 바꾸면 init이 npay-usb를 띄운다."""
        config = "adb" if self.get("global", "adb_enabled") == "1" else "none"
        (self.store / "prop.sys.usb.config").write_text(config)
        self.run_script("npay-usb")

    def toggle_usb_debugging(self, on):
        """사용자가 설정에서 USB 디버깅을 켜거나 끈다."""
        (self.store / "global.adb_enabled").write_text("1" if on else "0")
        self.usb_follows()

    def get(self, ns, key):
        f = self.store / f"{ns}.{key}"
        return f.read_text() if f.exists() else None

    def rooted(self):
        return (self.dir / "adbroot" / "enabled").read_text().strip()

    def usb(self):
        """스위치의 지금 모드. 실제 노드는 "1:usb device 0:host mode,cur:N"을 돌려주고, 쓰면 N만 쓴다."""
        return (self.dir / "usbsel").read_text().strip().rsplit("cur:", 1)[-1]

    def log(self):
        f = self.store / "log"
        return f.read_text() if f.exists() else ""

    def test_skip_setup_once(self):
        """초기 설정 건너뛰기: 설정이 안 끝난 기기에서 한 번만 설정 완료 표시, 두 마법사 끄기, 보고·수집 끄기, 홈 띄우기."""
        self.boot(NPAY_BUILD="b1", NPAY_ADB="off", NPAY_SETUP="skip")
        self.assertEqual((self.get("global", "device_provisioned"), self.get("secure", "user_setup_complete")), ("1", "1"))
        log = self.log()
        self.assertIn("pm disable-user --user 0 com.google.android.setupwizard", log)
        self.assertIn("pm disable-user --user 0 org.lineageos.setupwizard", log)
        self.assertIn("bmgr enable false", log)
        self.assertIn("content insert --uri content://lineagesettings/secure", log)
        self.assertIn("am start -a android.intent.action.MAIN -c android.intent.category.HOME", log)
        for ns, key, value in (("secure", "send_action_app_error", "0"), ("global", "wifi_scan_always_enabled", "0"),
                               ("global", "ble_scan_always_enabled", "0"), ("global", "package_verifier_user_consent", "-1"),
                               ("global", "package_verifier_enable", "0")):
            self.assertEqual(self.get(ns, key), value, key)
        (self.store / "log").unlink()
        (self.store / "global.wifi_scan_always_enabled").write_text("1")  # 사용자가 다시 켰다
        self.boot(NPAY_BUILD="b1", NPAY_ADB="off", NPAY_SETUP="skip")
        self.assertNotIn("pm disable-user", self.log())  # 설정이 끝난 기기에는 다시 하지 않는다
        self.assertEqual(self.get("global", "wifi_scan_always_enabled"), "1")

    def test_normal_setup_untouched(self):
        self.boot(NPAY_BUILD="b1", NPAY_ADB="off")
        self.assertIsNone(self.get("secure", "user_setup_complete"))
        self.assertNotIn("pm disable-user", self.log())

    def test_usb_switch_follows_usb_debugging(self):
        """USB-C 스위치는 USB 디버깅을 따라간다: 켜지면 장치 모드(1), 꺼지면 순정의 호스트 모드(0). 무선 5555는 늘 닫는다."""
        (self.dir / "usbsel").write_text("0")
        self.boot(NPAY_BUILD="b1", NPAY_ADB="first-boot")
        self.assertEqual(self.usb(), "1")
        self.boot(NPAY_BUILD="b1", NPAY_ADB="first-boot")  # 다음 부팅에 한 번 꺼진다
        self.assertEqual(self.usb(), "0")
        self.toggle_usb_debugging(True)  # 설정에서 켜면 재부팅 없이 장치 모드
        self.assertEqual(self.usb(), "1")
        self.toggle_usb_debugging(False)
        self.assertEqual(self.usb(), "0")
        self.boot(NPAY_BUILD="b2", NPAY_ADB="off")
        self.assertEqual(self.usb(), "0")
        self.toggle_usb_debugging(True)
        self.boot(NPAY_BUILD="b2", NPAY_ADB="off")  # off 빌드에서 켠 USB 디버깅은 재부팅해도 유지된다
        self.assertEqual((self.get("global", "adb_enabled"), self.usb()), ("1", "1"))
        self.assertIn("setprop service.adb.tcp.port 0", self.log())
        self.assertIn("setprop ctl.restart adbd", self.log())
        self.assertNotIn("setprop service.adb.tcp.port 5555", self.log())

    def test_usb_switch_reads_the_function_list(self):
        """mtp,adb처럼 여러 기능이어도 adb가 있으면 장치 모드다. 같은 값이면 다시 쓰지 않는다."""
        (self.dir / "usbsel").write_text("1:usb device 0:host mode,cur:0")
        self.scripts = build_rom.defaults_scripts({"adb": "off", "screen_timeout": "never",
                                                   "keyboard_languages": ["ko"]}, "b1")
        for config, expected in (("mtp,adb", "1"), ("mtp", "0"), ("none", "0"), ("adb", "1")):
            (self.store / "prop.sys.usb.config").write_text(config)
            self.run_script("npay-usb")
            self.assertEqual(self.usb(), expected, config)
            (self.dir / "usbsel").write_text(f"1:usb device 0:host mode,cur:{expected}")
        before = (self.dir / "usbsel").stat().st_mtime_ns
        self.run_script("npay-usb")
        self.assertEqual((self.dir / "usbsel").stat().st_mtime_ns, before)

    def test_first_boot_adb_closes_once_then_user_choice(self):
        opts = dict(NPAY_BUILD="b1", NPAY_ADB="first-boot", NPAY_SCREEN_TIMEOUT="never", NPAY_KEYBOARD="ko")
        self.boot(**opts)
        self.assertEqual((self.get("global", "adb_enabled"), self.rooted()), ("1", "1"))
        self.boot(**opts)  # 같은 빌드의 다음 부팅: 한 번 끈다
        self.assertEqual((self.get("global", "adb_enabled"), self.rooted()), ("0", "0"))
        (self.store / "global.adb_enabled").write_text("1")  # 사용자가 설정에서 다시 켰다
        self.boot(**opts)
        self.assertEqual(self.get("global", "adb_enabled"), "1")  # 그 뒤로는 사용자 선택을 따른다
        self.boot(**{**opts, "NPAY_BUILD": "b2"})  # 새 빌드를 update로 설치
        self.assertEqual((self.get("global", "adb_enabled"), self.rooted()), ("1", "1"))

    def test_always_and_off(self):
        self.boot(NPAY_BUILD="b1", NPAY_ADB="always")
        (self.store / "global.adb_enabled").write_text("0")  # always: 사용자가 꺼도 다음 부팅에 다시 켠다
        self.boot(NPAY_BUILD="b1", NPAY_ADB="always")
        self.assertEqual((self.get("global", "adb_enabled"), self.rooted()), ("1", "1"))
        self.boot(NPAY_BUILD="b2", NPAY_ADB="off")  # off 빌드의 첫 부팅: 한 번 끈다
        self.assertEqual((self.get("global", "adb_enabled"), self.rooted()), ("0", "0"))
        (self.store / "global.adb_enabled").write_text("1")  # 사용자가 설정에서 USB 디버깅을 켰다
        self.boot(NPAY_BUILD="b2", NPAY_ADB="off")
        self.boot(NPAY_BUILD="b2", NPAY_ADB="off")
        self.assertEqual(self.get("global", "adb_enabled"), "1")  # 재부팅해도 유지
        self.assertEqual(self.rooted(), "0")  # 루팅된 디버깅은 사용자가 따로 켠다
        self.boot(NPAY_BUILD="b3", NPAY_ADB="off")  # off 빌드를 새로 올리면 다시 한 번 끈다
        self.assertEqual(self.get("global", "adb_enabled"), "0")

    def test_screen_timeout_kept_and_icons_left_alone(self):
        opts = dict(NPAY_BUILD="b1", NPAY_ADB="off", NPAY_SCREEN_TIMEOUT="never", NPAY_KEYBOARD="ko")
        # 배터리 아이콘 옵션은 없앴다(Android 16에서 icon_blacklist가 듣지 않았다). 상태바 아이콘 목록은 건드리지 않는다.
        (self.store / "secure.icon_blacklist").write_text("rotate,battery")
        self.boot(**opts)
        self.assertEqual(self.get("system", "screen_off_timeout"), "2147483647")
        self.assertEqual(self.get("secure", "icon_blacklist"), "rotate,battery")
        # 사용자가 바꾼 값은 같은 옵션의 다음 부팅에서 그대로 둔다.
        (self.store / "system.screen_off_timeout").write_text("300000")
        self.boot(**opts)
        self.assertEqual(self.get("system", "screen_off_timeout"), "300000")
        # 옵션을 바꾼 빌드: 화면 값은 우리 값일 때만 되돌린다.
        (self.store / "system.screen_off_timeout").write_text("2147483647")
        self.boot(**{**opts, "NPAY_SCREEN_TIMEOUT": "default"})
        self.assertEqual(self.get("system", "screen_off_timeout"), "60000")
        self.assertEqual(self.get("secure", "icon_blacklist"), "rotate,battery")

    def test_screen_timeout_choices(self):
        opts = dict(NPAY_BUILD="b1", NPAY_ADB="off", NPAY_KEYBOARD="ko")
        for choice, ms in (("1m", "60000"), ("10m", "600000"), ("6h", "21600000"), ("never", "2147483647")):
            self.boot(**opts, NPAY_SCREEN_TIMEOUT=choice)
            self.assertEqual(self.get("system", "screen_off_timeout"), ms, choice)
        # 기본값: 이 스크립트가 넣었을 수 있는 값이면 Android 기본(1분)으로, 사용자가 고른 값이면 그대로.
        self.boot(**opts, NPAY_SCREEN_TIMEOUT="default")
        self.assertEqual(self.get("system", "screen_off_timeout"), "60000")
        (self.store / "system.screen_off_timeout").write_text("120000")
        self.boot(**opts, NPAY_SCREEN_TIMEOUT="30m")
        self.boot(**{**opts, "NPAY_BUILD": "b2"}, NPAY_SCREEN_TIMEOUT="default")
        self.assertEqual(self.get("system", "screen_off_timeout"), "60000")  # 30분은 우리 값
        (self.store / "system.screen_off_timeout").write_text("120000")
        self.boot(**opts, NPAY_SCREEN_TIMEOUT="1h")
        (self.store / "system.screen_off_timeout").write_text("120000")  # 사용자가 2분으로 바꿈
        self.boot(**{**opts, "NPAY_KEYBOARD": "en-US"}, NPAY_SCREEN_TIMEOUT="default")
        self.assertEqual(self.get("system", "screen_off_timeout"), "120000")

    def test_changed_keyboard_file_applies_again(self):
        """옵션이 같아도 키보드 설정 파일(템플릿)이 바뀌면 지문이 달라져 한 번 다시 적용한다."""
        opts = dict(NPAY_BUILD="b1", NPAY_ADB="off", NPAY_KEYBOARD="ko,en-US")
        self.boot(**opts)
        first = self.get("global", "npay_defaults")
        original = build_rom.keyboard_preferences
        try:
            build_rom.keyboard_preferences = lambda langs: original(langs) + b"<!-- changed -->"
            (self.store / "system.screen_off_timeout").write_text("300000")
            self.boot(**opts)
        finally:
            build_rom.keyboard_preferences = original
        self.assertNotEqual(self.get("global", "npay_defaults"), first)
        self.assertEqual(self.get("system", "screen_off_timeout"), "2147483647")

    def test_keyboard_list_from_build_conf(self):
        """build_rom이 쓰는 쉼표 목록 그대로. 목록이 바뀐 빌드에서만 다시 적용한다."""
        opts = dict(NPAY_BUILD="b1", NPAY_ADB="off", NPAY_SCREEN_TIMEOUT="never", NPAY_KEYBOARD="ko,en-US,de")
        self.boot(**opts)
        self.assertTrue(self.get("global", "npay_defaults").startswith("screen=2147483647 keyboard=ko,en-US,de prefs="))
        (self.store / "system.screen_off_timeout").write_text("300000")
        self.boot(**opts)
        self.assertEqual(self.get("system", "screen_off_timeout"), "300000")
        self.boot(**{**opts, "NPAY_KEYBOARD": "en-US,ko"})
        self.assertTrue(self.get("global", "npay_defaults").startswith("screen=2147483647 keyboard=en-US,ko prefs="))
        self.assertEqual(self.get("system", "screen_off_timeout"), "2147483647")


if __name__ == "__main__":
    unittest.main()
