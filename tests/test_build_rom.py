"""app/scripts/build_rom.py의 빌드 옵션 처리(키보드 언어, 기본값 파일, --play) 호스트 테스트."""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "scripts"))
sys.path.insert(0, str(ROOT))
import build_rom  # noqa: E402
import build_sdk  # noqa: E402
from app.i18n import set_language  # noqa: E402

KO = "ko§CombiningRules=hangul,KeyboardLayoutSet=MAIN:korean,SupportTouchPositionCorrection"
EN = "en-US§SupportTouchPositionCorrection,TrySuppressingImeSwitcher"


def pref(xml, name):
    return re.search(rf'<string name="{name}">([^<]*)</string>', xml.decode()).group(1)


DEVICE_PREFERENCES = (
    "<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map>\n"
    '    <boolean name="dont_show_missing_dict_dialog" value="true" />\n'
    '    <string name="toolbar_mode">SUGGESTION_STRIP</string>\n'
    '    <boolean name="theme_key_borders" value="true" />\n'
    '    <string name="selected_subtype">ko§CombiningRules=hangul,KeyboardLayoutSet=MAIN:korean,SupportTouchPositionCorrection</string>\n'
    '    <int name="version_code" value="4201" />\n'
    '    <string name="enabled_subtypes">en-US§SupportTouchPositionCorrection,TrySuppressingImeSwitcher;'
    'ko§CombiningRules=hangul,KeyboardLayoutSet=MAIN:korean,SupportTouchPositionCorrection</string>\n'
    '    <int name="emoji_max_sdk" value="35" />\n'
    '    <boolean name="show_language_switch_key" value="true" />\n'
    # 2026-12-14 KICC 기기에서 사용자가 켠 값: 숫자 줄과 힌트, 키 진동(방해 금지 중에도).
    '    <boolean name="show_number_row" value="true" />\n'
    '    <boolean name="show_number_row_hints" value="true" />\n'
    '    <boolean name="vibrate_on" value="true" />\n'
    '    <boolean name="vibrate_in_dnd_mode" value="true" />\n'
    # 2026-12-14 사용자 요청: 키 소리(HeliBoard 4.2 Settings.PREF_SOUND_ON, 기본 false). 크기는 기본값(시스템)을 쓴다.
    '    <boolean name="sound_on" value="true" />\n</map>\n').encode("utf-8")


class KeyboardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        set_language("en")

    def test_languages_file(self):
        langs = build_rom.KEYBOARD_LANGUAGES
        codes = [e["code"] for e in langs]
        self.assertEqual(codes[:2], ["ko", "en-US"])
        self.assertEqual(build_rom.DEFAULT_KEYBOARD, ["ko", "en-US"])
        self.assertEqual(len(codes), len(set(codes)))
        self.assertGreater(len(codes), 100)
        for e in langs:
            self.assertTrue(e["subtype"].startswith(e["code"] + "§"), e)
            self.assertTrue(e["name"]["ko"] and e["name"]["en"], e)
            self.assertNotIn(";", e["subtype"])
            extra = e["subtype"].split("§", 1)[1].split(",")
            self.assertEqual(extra, sorted(extra))  # HeliBoard는 extra value를 정렬해 저장한다.
            self.assertFalse({"AsciiCapable", "EmojiCapable"} & set(extra))
        rest = [e["name"]["en"] for e in langs[2:]]
        self.assertEqual(rest, sorted(rest))

    def test_default_preferences_match_device_template(self):
        """실기기에서 쓰던 설정 파일(한국어 선택, 한국어·영어 켬)과 기본값의 렌더링 결과가 바이트까지 같아야 한다."""
        xml = build_rom.keyboard_preferences(build_rom.DEFAULT_KEYBOARD)
        self.assertEqual(xml, DEVICE_PREFERENCES)
        self.assertEqual(pref(xml, "selected_subtype"), KO)
        self.assertEqual(pref(xml, "enabled_subtypes"), f"{EN};{KO}")

    def test_multiple_languages(self):
        xml = build_rom.keyboard_preferences(["en-US", "de", "ko"])
        self.assertEqual(pref(xml, "selected_subtype"), EN)
        de = build_rom.KEYBOARD_SUBTYPES["de"]
        self.assertEqual(pref(xml, "enabled_subtypes"), ";".join(sorted([EN, KO, de])))
        self.assertIn("<boolean name=\"theme_key_borders\" value=\"true\" />", xml.decode())

    def test_language_argument(self):
        self.assertEqual(build_rom.keyboard_languages("ko, en-US,ko"), ["ko", "en-US"])
        for bad in ("", "xx", "ko,xx"):
            with self.assertRaises(argparse.ArgumentTypeError):
                build_rom.keyboard_languages(bad)

    def test_defaults_scripts_render_options(self):
        options = {"adb": "first-boot", "screen_timeout": "10m",
                   "keyboard_languages": ["ko", "en-US"], "play": "include", "hw_test": "include"}
        scripts = build_rom.defaults_scripts(options, "abc123")
        self.assertEqual(sorted(scripts), ["/system/bin/npay-adb", "/system/bin/npay-defaults", "/system/bin/npay-keyboard",
                                           "/system/bin/npay-usb"])
        for path, data in scripts.items():
            text = data.decode()
            self.assertNotIn("{{", text)
            self.assertNotIn("{%", text)
            values = dict(line.split("=", 1) for line in text.splitlines() if line.startswith("NPAY_"))
            expected = {"NPAY_BUILD": "abc123", "NPAY_ADB": "first-boot", "NPAY_SCREEN_TIMEOUT": "600000",
                        "NPAY_KEYBOARD": "ko,en-US"}
            prefs = hashlib.sha256(build_rom.keyboard_preferences(["ko", "en-US"])).hexdigest()[:12]
            if path != "/system/bin/npay-adb":  # 키보드 설정 지문: 바뀌면 같은 옵션이어도 한 번 다시 적용한다
                expected["NPAY_KEYBOARD_PREFS"] = prefs
            if path == "/system/bin/npay-usb":  # USB 디버깅만 따라가므로 빌드 옵션 값이 없다
                expected = {}
            elif path == "/system/bin/npay-adb":  # ADB 판단에 필요한 값만 둔다
                expected = {k: expected[k] for k in ("NPAY_BUILD", "NPAY_ADB")}
            elif path == "/system/bin/npay-keyboard":  # 키보드만, ADB 값은 없다
                expected.pop("NPAY_BUILD")
                expected.pop("NPAY_ADB")
            if path == "/system/bin/npay-defaults":
                expected["NPAY_HW_TEST"] = "include"
                expected["NPAY_SETUP"] = "normal"  # 옵션에 없으면 설정 마법사를 그대로 둔다
                # 점검 앱은 빌드마다 한 번 일반 앱으로 설치해, 사용자가 지울 수 있다.
                self.assertIn(f"pm install -r -g {build_rom.HWTEST_APK}", text)
                self.assertIn("settings put global npay_hwtest_build", text)
            self.assertEqual(values, expected)
            for value in values.values():
                self.assertRegex(value, r"^[A-Za-z0-9_,.-]+$")  # sh에서 따옴표 없이 읽힌다.

    def test_missing_value_is_an_error(self):
        from jinja2 import UndefinedError
        with self.assertRaises(UndefinedError):
            build_rom.render("boot/npay-defaults.j2", adb="always")

    def test_root_boot_scripts_use_own_domain(self):
        """23.2 베이스의 su는 permissive가 아니어서 npay-adb·npay-keyboard가 말없이 거부됐다. 전용 npay_boot 도메인으로 돈다."""
        rc = (build_rom.TEMPLATES / "boot/npay-defaults.rc").read_text(encoding="utf-8")
        services = {}
        for block in ("\n" + rc).split("\nservice ")[1:]:
            name = block.split()[0]
            services[name] = [line.strip() for line in block.splitlines()[1:] if line.startswith("    ")]
        self.assertIn("seclabel u:r:npay_boot:s0", services["npay-adb"])
        self.assertIn("seclabel u:r:npay_boot:s0", services["npay-keyboard"])
        self.assertIn("seclabel u:r:npay_boot:s0", services["npay-usb"])
        self.assertIn("on property:sys.usb.config=*\n    start npay-usb\n", rc)  # USB-C 스위치가 USB 디버깅을 따라간다
        self.assertIn("seclabel u:r:shell:s0", services["npay-defaults"])
        self.assertNotIn("u:r:su:s0", rc)
        cil = (build_rom.TEMPLATES / "boot/npay-boot.cil").read_text(encoding="utf-8")
        self.assertIn("(type npay_boot)", cil)
        self.assertIn("(typepermissive npay_boot)", cil)  # 1단계. 2단계에서 거부 기록으로 규칙을 만들고 뺀다.
        self.assertIn("(allow init npay_boot (process (transition siginh rlimitinh)))", cil)
        self.assertIn("(allow npay_boot shell_exec (file (getattr open read execute map entrypoint)))", cil)
        self.assertNotIn("(typepermissive su)", cil)  # su를 넓히지 않는다
        # init을 기다리게 하지 않는다. 23.2에서 npay-keyboard의 am force-stop이 돌아오지 않아 init이 멈췄고,
        # 그동안 sys.usb.config가 적용되지 않아 USB가 켜지지 않았다. 앞 스크립트가 끝나면 다음을 시작한다.
        self.assertFalse([line for line in rc.splitlines() if "exec_start" in line and not line.startswith("#")])
        self.assertIn("on property:sys.boot_completed=1\n    start npay-adb\n", rc)
        self.assertIn("on property:sys.boot_completed=1 && property:init.svc.npay-adb=stopped\n    start npay-keyboard\n", rc)
        self.assertIn("on property:sys.boot_completed=1 && property:init.svc.npay-keyboard=stopped\n    start npay-defaults", rc)
        keyboard = build_rom.render("boot/npay-keyboard.j2", screen_timeout_ms="2147483647", keyboard_languages=["ko"],
                                    keyboard_prefs="x")
        self.assertIn('timeout 30 am force-stop "$PKG"', keyboard)

    def test_led_templates(self):
        rc = build_rom.render("reader/npay-reader.rc.j2", leds=build_rom.LEDS)
        cil = build_rom.render("reader/reader.cil.j2", leds=build_rom.LEDS)
        self.assertEqual(len(build_rom.LEDS), 6)
        for led in build_rom.LEDS:
            self.assertIn(f"    chmod 0640 /sys{led['path']}brightness\n", rc)
            self.assertIn(f"(genfscon sysfs {led['path']}max_brightness (u object_r npay_led_limit ((s0) (s0))))", cil)
        # SDK를 쓰는 앱은 모두 리더를 부를 수 있다. SDK 샌드박스와 격리 프로세스는 플랫폼 neverallow 때문에 뺀다.
        self.assertIn("    socket npay-reader stream 0666 system shell\n", rc)
        self.assertIn("(typeattributeset npay_reader_client (and (appdomain) (not (sdk_sandbox_all isolated_app_all))))", cil)
        self.assertIn("(allow npay_reader_client npay_reader (unix_stream_socket (connectto)))", cil)
        self.assertNotIn("(allow appdomain", cil)
        self.assertIn("(typeattributeset mlstrustedsubject (npay_reader))", cil)  # 카테고리가 붙은 앱도 연결
        # 권한 줄은 서비스 시작보다 앞에 온다.
        self.assertLess(rc.index("chmod 0640"), rc.index("    start npay-reader"))
        self.assertNotIn("{%", rc + cil)

    def test_ir_templates(self):
        rc = build_rom.render("ir/npay-ir.rc.j2", led=build_rom.IR_LED)
        cil = build_rom.render("ir/ir.cil.j2", led=build_rom.IR_LED)
        node = f"/sys{build_rom.IR_LED}brightness"
        self.assertIn(f"    chown system system {node}\n", rc)
        self.assertIn(f"    chmod 0600 {node}\n", rc)
        self.assertLess(rc.index("chmod 0600"), rc.index("    start npay-ir"))
        # 부팅이 끝난 뒤에 띄운다(on boot에서는 카메라 NDK가 가상 장치 관리자를 기다리다 멈췄다)
        self.assertIn("on property:sys.boot_completed=1\n    start npay-ir\n", rc)
        self.assertEqual(rc.count("start npay-ir"), 1)
        self.assertIn("service npay-ir /system/bin/npay-ir\n", rc)
        self.assertIn("    user system\n", rc)
        self.assertIn(f"(genfscon sysfs {build_rom.IR_LED}brightness (u object_r npay_ir_led ((s0) (s0))))", cil)
        # LED 노드는 npay_ir만 쓴다. 리더 LED 라벨과 섞지 않는다
        self.assertIn("(allow npay_ir npay_ir_led (file (getattr open read write)))", cil)
        self.assertNotIn("npay_led ", cil)
        self.assertIn("(allow npay_ir cameraserver_service (service_manager (find)))", cil)
        # 카메라 NDK는 목록을 받기 전에 가상 장치 관리자를 찾는다(2026-12-20 실기기에서 막혀 멈췄다)
        self.assertIn("(allow npay_ir virtual_device_native_service (service_manager (find)))", cil)
        self.assertTrue(build_rom.IR_LED.startswith("/devices/") and build_rom.IR_LED.endswith("/IRled/"))
        self.assertNotIn("{%", rc + cil)
        self.assertNotIn("{{", rc + cil)
        contexts = (build_rom.TEMPLATES / "ir/file_contexts").read_text(encoding="utf-8")
        self.assertIn("/system/bin/npay-ir ", contexts)
        self.assertIn("u:object_r:npay_ir_exec:s0", contexts)

    @unittest.skipUnless(shutil.which("c++"), "c++가 없어요")
    def test_ir_rule(self):
        """IR LED를 켤지 정하는 규칙(templates/ir/ir.hpp)을 호스트에서 컴파일해 tests/ir_test.cpp로 확인한다."""
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "ir_test"
            build = subprocess.run([shutil.which("c++"), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-g",
                                    str(Path(__file__).with_name("ir_test.cpp")), "-o", str(binary)],
                                   capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stdout + build.stderr)
            run = subprocess.run([str(binary)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)



def sized_file(size):
    """크기만 있는 base 이미지. build()는 복사·해시를 가짜로 바꾸면 stat()만 부른다. Windows는 truncate로 늘린 구간을
    0으로 채워 수 GB를 실제로 쓰므로 파일을 만들지 않는다."""
    return argparse.Namespace(stat=lambda: argparse.Namespace(st_size=size))


class HwTestTest(unittest.TestCase):
    """하드웨어 점검 앱: 기본은 넣지 않고, 넣으면 같은 키로 서명한 APK를 파일로 둔다."""

    @classmethod
    def setUpClass(cls):
        set_language("ko")

    def test_option_defaults(self):
        with patch.object(sys, "argv", ["build_rom.py", "--base", "b.img", "--out", "out"]):
            import argparse as _a
            original = _a.ArgumentParser.parse_args
            captured = {}

            def grab(self, *a, **k):
                captured["args"] = original(self, *a, **k)
                raise SystemExit(0)
            with patch.object(_a.ArgumentParser, "parse_args", grab), self.assertRaises(SystemExit):
                build_rom.main()
        args = captured["args"]
        self.assertEqual(args.hw_test, "exclude")
        self.assertEqual(args.hw_test_keystore, build_rom.HWTEST_KEYSTORE)
        self.assertTrue(build_rom.HWTEST_KEYSTORE.as_posix().endswith("work/keys/npay-hwtest.p12"))
        self.assertTrue(build_rom.HWTEST_APK.startswith("/system/etc/"))  # /system/app이 아니라 지울 수 있게 설치한다

    def test_keystore_is_created_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp) / "keys" / "k.p12"
            calls = []

            def keytool(argv, check):
                calls.append(argv)
                Path(argv[argv.index("-keystore") + 1]).write_bytes(b"p12")
            with patch.object(build_rom.subprocess, "run", side_effect=keytool), \
                    patch.object(build_rom.shutil, "which", return_value="keytool"):
                password = build_rom.ensure_keystore(key)
                self.assertEqual(build_rom.ensure_keystore(key), password)
            self.assertEqual(len(calls), 1)  # 두 번째는 있는 키를 쓴다
            self.assertEqual(password, Path(str(key) + ".pass"))
            self.assertGreater(len(password.read_text()), 30)
            if os.name != "nt":  # Windows는 권한 비트를 쓰지 않는다
                self.assertEqual(password.stat().st_mode & 0o777, 0o600)
            self.assertIn("-storepass:file", calls[0])
            password.unlink()
            with self.assertRaises(ValueError):  # 키만 있고 암호가 없으면 멈춘다
                build_rom.ensure_keystore(key)

    def test_apk_steps(self):
        """kotlinc → d8 → aapt2 link → dex 넣기 → zipalign → apksigner sign·verify 순서."""
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "stage").mkdir()
            (tmp / "work").mkdir()
            steps = []

            def fake(argv, check=True, **kw):
                tool = Path(str(argv[0])).stem  # Windows에서는 aapt2.exe, apksigner.bat이다
                steps.append(tool if tool != "apksigner" else f"apksigner {argv[1]}")
                if tool == "d8":
                    out = Path(argv[argv.index("--output") + 1])
                    (out / "classes.dex").write_bytes(b"dex")
                elif tool == "aapt2":
                    with zipfile.ZipFile(argv[argv.index("-o") + 1], "w") as z:
                        z.writestr("AndroidManifest.xml", b"axml")
                elif tool == "zipalign":
                    Path(argv[-1]).write_bytes(Path(argv[-2]).read_bytes())
                elif tool == "apksigner" and argv[1] == "sign":
                    Path(argv[argv.index("--out") + 1]).write_bytes(Path(argv[-1]).read_bytes())
            args = argparse.Namespace(kotlinc="kotlinc", android_jar="android.jar", d8=str(tmp / "bt" / "d8"),
                                      hw_test_keystore=tmp / "k.p12")
            with patch.object(build_rom.subprocess, "run", side_effect=fake), \
                    patch.object(build_rom, "ensure_keystore", return_value=tmp / "k.p12.pass"):
                apk = build_rom.build_hwtest(tmp / "stage", args, tmp / "work")
            self.assertEqual(steps, ["kotlinc", "d8", "aapt2", "zipalign", "apksigner sign", "apksigner verify"])
            with zipfile.ZipFile(apk) as z:
                self.assertEqual(z.read("classes.dex"), b"dex")
                self.assertEqual(z.getinfo("classes.dex").date_time, (1980, 1, 1, 0, 0, 0))
            self.assertEqual(build_rom.version_code("1.2.3"), 10203)



def kotlin_argfile(text):
    """kotlinc 2.1.21의 인자 파일 해석(preprocessCommandLineArguments.kt의 parseNextArgument)을 옮긴 것."""
    args, i = [], 0
    while i < len(text):
        while i < len(text) and text[i].isspace():
            i += 1
        if i >= len(text):
            break
        arg = ""
        while i < len(text) and not text[i].isspace():
            if text[i] in "\"'":
                quote, i = text[i], i + 1
                while i < len(text) and text[i] != quote:
                    if text[i] == "\\":
                        i += 1
                    arg += text[i]
                    i += 1
                i += 1
                break
            arg += text[i]
            i += 1
        args.append(arg)
    return args


class ClasspathArgTest(unittest.TestCase):
    def test_windows_classpath_survives_argfile(self):
        """Windows의 kotlinc.bat은 따옴표 없는 ;에서 인자를 쪼갰다. 인자 파일로 넘기면 경로 목록이 그대로 간다."""
        with tempfile.TemporaryDirectory() as tmp:
            jar = r"C:\Users\eunsol lee\AppData\Local\Temp\npay-connect\android.jar"
            sdk = r'C:\builds\tmp "x"\npay-hardware-sdk.jar'
            with patch.object(build_rom.os, "pathsep", ";"):
                arg = build_rom.classpath_arg(Path(tmp), "diag", jar, sdk)
            self.assertTrue(arg.startswith("@"))
            self.assertNotIn(";", arg)  # .bat에 넘기는 인자에는 ;가 없다
            text = Path(arg[1:]).read_text(encoding="utf-8")
            self.assertEqual(kotlin_argfile(text), ["-classpath", f"{jar};{sdk}"])


class BuildPropTest(unittest.TestCase):
    """build.prop: 기본 언어를 바꾸고, 초기 설정을 건너뛰면 시간대 기본값을 더한다."""

    PROP = "ro.build.type=userdebug\nro.product.locale=en-US\nro.lineage.version=22.2\n"

    def test_language_and_timezone(self):
        out = build_rom.patch_build_prop(self.PROP, "ko-KR", "normal")
        self.assertIn("ro.product.locale=ko-KR\n", out)
        self.assertNotIn("en-US", out)
        self.assertNotIn("persist.sys.timezone", out)
        self.assertIn("ro.lineage.version=22.2\n", out)  # 나머지는 그대로
        out = build_rom.patch_build_prop(self.PROP, "en-US", "skip")
        self.assertIn("ro.product.locale=en-US\n", out)
        self.assertEqual(out.count("persist.sys.timezone=Asia/Seoul"), 1)
        self.assertEqual(build_rom.patch_build_prop(out, "en-US", "skip").count("persist.sys.timezone="), 1)  # 두 번 넣지 않는다

    def test_locale_line_required(self):
        set_language("ko")
        with self.assertRaises(ValueError):
            build_rom.patch_build_prop("ro.build.type=user\n", "ko-KR", "normal")

class LauncherLayoutTest(unittest.TestCase):
    """홈 화면 기본 배치: 사용자가 맞춘 배치를 XML로 두고, 리소스만 든 시스템 APK로 만든다."""

    def test_layout_matches_saved_home_screen(self):
        import xml.etree.ElementTree as ET
        root = ET.parse(build_rom.LAUNCHER_LAYOUT_TEMPLATES / "res/xml/partner_default_layout.xml").getroot()
        self.assertEqual(root.tag, "favorites")
        widgets = root.findall("appwidget")
        self.assertEqual([(w.get("packageName"), w.get("spanX"), w.get("spanY")) for w in widgets],
                         [("com.android.deskclock", "5", "2")])
        dock = sorted(root.findall("favorite"), key=lambda f: int(f.get("screen")))
        self.assertTrue(all(f.get("container") == "-101" for f in dock))  # 모두 아래 독
        self.assertEqual([f.get("packageName") for f in dock],
                         ["com.android.dialer", "com.android.messaging", "com.android.contacts",
                          "com.android.vending", "org.lineageos.aperture"])
        self.assertTrue(all(not f.get("className").startswith(".") for f in dock))  # 런처는 전체 클래스 이름이 필요하다
        manifest = (build_rom.LAUNCHER_LAYOUT_TEMPLATES / "AndroidManifest.xml").read_text(encoding="utf-8")
        self.assertIn("com.android.launcher3.action.PARTNER_CUSTOMIZATION", manifest)
        self.assertIn('android:hasCode="false"', manifest)

    def test_apk_steps(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            steps = []

            def fake(argv, check=True, **kw):
                tool = Path(str(argv[0])).stem  # Windows에서는 aapt2.exe, apksigner.bat이다
                steps.append(tool if tool not in ("aapt2", "apksigner") else f"{tool} {argv[1]}")
                if tool == "apksigner" and argv[1] == "sign":
                    Path(argv[argv.index("--out") + 1]).write_bytes(b"apk")
            args = argparse.Namespace(d8=str(tmp / "bt" / "d8"), android_jar="android.jar", hw_test_keystore=tmp / "k.p12")
            with patch.object(build_rom.subprocess, "run", side_effect=fake), \
                    patch.object(build_rom, "ensure_keystore", return_value=tmp / "k.p12.pass"), \
                    patch("builtins.print"):
                apk = build_rom.build_launcher_layout(tmp, args, tmp)
            self.assertEqual(steps, ["aapt2 compile", "aapt2 link", "zipalign", "apksigner sign", "apksigner verify"])
            self.assertEqual(apk.name, "npay-launcher-layout.apk")

class PlayOptionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        set_language("en")

    def test_play_must_match_base(self):
        ref = build_rom.REFERENCES["vanilla"]
        with tempfile.TemporaryDirectory() as tmp:
            base = sized_file(ref.size)
            stage = Path(tmp) / "stage"
            stage.mkdir()
            args = argparse.Namespace(base=base, play="include", keyboard_languages=["ko"], screen_timeout="never",
                                      adb="first-boot")
            with patch.object(build_rom, "digest", return_value=ref.sha256), \
                    patch.object(build_rom, "copy_file"), \
                    self.assertRaisesRegex(ValueError, "this base is vanilla"):
                build_rom.build(args, stage, Path(tmp))

    def test_lineage_must_match_base(self):
        ref = build_rom.REFERENCES["gapps-23.2"]
        self.assertEqual((ref.lineage, ref.mapping), ("23.2", "202504"))
        self.assertEqual(ref.version_prop, "/system/product/etc/build.prop")  # 23.2에서 옮겨 갔다
        with tempfile.TemporaryDirectory() as tmp:
            base = sized_file(ref.size)
            stage = Path(tmp) / "stage"
            stage.mkdir()
            args = argparse.Namespace(base=base, play="include", lineage="22.2", keyboard_languages=["ko"],
                                      screen_timeout="never", adb="first-boot")
            with patch.object(build_rom, "digest", return_value=ref.sha256), \
                    patch.object(build_rom, "copy_file"), \
                    self.assertRaisesRegex(ValueError, "this base is LineageOS 23.2"):
                build_rom.build(args, stage, Path(tmp))

    def test_cli_rejects_unknown_language(self):
        with patch.object(sys, "argv", ["build_rom.py", "--base", "x", "--out", "y", "--keyboard-languages", "zz"]), \
                patch("sys.stderr"), self.assertRaises(SystemExit):
            build_rom.main()

    def test_manifest_options_are_json(self):
        self.assertEqual(json.loads(json.dumps(build_rom.DEFAULT_KEYBOARD)), ["ko", "en-US"])


class BuildSdkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        set_language("en")

    def test_jar_layout_and_reproducible(self):
        """kotlinc 대신 가짜 컴파일 결과로 jar 구성, MANIFEST, 고정 시각을 확인한다."""
        import zipfile

        def fake_kotlinc(argv, check):
            with zipfile.ZipFile(argv[argv.index("-d") + 1], "w") as z:
                z.writestr("META-INF/MANIFEST.MF", "Main-Class: x\n")
                z.writestr("kr/npay/connect/NpayHardware.class", b"\xca\xfe")
                z.writestr("META-INF/main.kotlin_module", b"m")

        with tempfile.TemporaryDirectory() as tmp, patch.object(build_sdk.subprocess, "run", side_effect=fake_kotlinc):
            first = build_sdk.build("kotlinc", Path("android.jar"), Path(tmp) / "a")
            second = build_sdk.build("kotlinc", Path("android.jar"), Path(tmp) / "b")
            ver = (ROOT / "sdk" / "VERSION").read_text().strip()
            self.assertEqual(first[0].name, f"npay-hardware-sdk-{ver}.jar")
            self.assertEqual(first[0].read_bytes(), second[0].read_bytes())
            with zipfile.ZipFile(first[0]) as z:
                names = z.namelist()
                self.assertEqual(names[0], "META-INF/MANIFEST.MF")
                manifest = z.read("META-INF/MANIFEST.MF").decode()
                self.assertIn(f"Implementation-Version: {ver}", manifest)
                self.assertNotIn("Main-Class", manifest)
                self.assertIn("kr/npay/connect/NpayHardware.class", names)
            with zipfile.ZipFile(first[1]) as z:
                self.assertIn("kr/npay/connect/NpayHardware.kt", z.namelist())


if __name__ == "__main__":
    unittest.main()
