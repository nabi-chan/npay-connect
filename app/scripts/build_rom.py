#!/usr/bin/env python3
"""Build the Android SDK and repack the documented raw LineageOS GSI.

The image is edited by app/scripts/ext4img.py (no debugfs), so this runs natively on Windows as well.

키보드 언어 목록(keyboard_languages.json)은 HeliBoard v4.2 태그의 app/src/main/res/xml/method.xml에서
로케일마다 첫 subtype(그 언어의 기본 배열)을 골라 만들었다. 설정 문자열은 HeliBoard의 직렬화를 따른다:
latin/settings/SettingsSubtype.kt의 toPref()(languageTag + "§" + extra values)와 InputMethodSubtype.toSettingsSubtype()
(AsciiCapable, EmojiCapable, isAdditionalSubtype, UntranslatableReplacementStringInSubtypeName을 빼고 정렬),
latin/utils/SubtypeSettings.kt의 createPrefSubtypes()(정렬해서 ";"로 잇기). 언어 이름은 CLDR(macOS Foundation)에서 가져왔다.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import secrets
import shutil
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.i18n import t  # noqa: E402
from app.progress import copy_file, sha256_file  # noqa: E402
from ext4img import Ext4Image  # noqa: E402

PROFILE = "npay-nc1-kis-p10006-lineage-22.2"
SELINUX = "/system/etc/selinux/"
TEMPLATES = ROOT / "templates"
# 카드 리더 모듈의 LED sysfs 노드. templates/reader/npay-reader.rc.j2(권한)와 reader.cil.j2(SELinux 라벨)가 쓴다.
# --screen-timeout의 값 → 기기 settings system screen_off_timeout(ms). default는 Android 기본으로 되돌린다.
SCREEN_TIMEOUTS = {"default": "default", "1m": 60000, "10m": 600000, "15m": 900000, "30m": 1800000,
                   "1h": 3600000, "6h": 21600000, "never": 2147483647}
LEDS = [{"zone": zone, "color": color, "path": f"/devices/platform/{bus}/leds/{color}_{zone}/"}
        for zone, bus in [("msr", "11011000.i2c/i2c-4/4-0065"), ("ic", "11016000.i2c/i2c-5/5-0065")]
        for color in ("red", "green", "blue")]
# IR LED의 sysfs 장치 경로(/sys/class/leds/IRled가 가리키는 곳). templates/ir/npay-ir.rc.j2(권한)와 ir.cil.j2(SELinux 라벨)가 쓴다.
# genfscon은 링크가 아니라 실제 경로에 붙어야 한다.
# 2026-12-20 23.2 디버그 롬 실기기에서 /sys/class/leds/IRled가 가리키는 곳(gpio-leds 드라이버)을 확인했다.
# 플랫폼 정책은 /sys/class/leds를 sysfs_leds로 두지만, 이 노드는 더 긴 경로의 genfscon이 이긴다
IR_LED = "/devices/platform/gpio-leds/leds/IRled/"


@dataclass(frozen=True)
class Reference:
    size: int
    sha256: str
    lineage_version: str
    # 22.2(Android 15)와 23.2(Android 16)는 이 값들이 다르다. 기본값은 22.2 베이스의 값이고, 23.2 베이스는 아래에서 덮어쓴다.
    lineage: str = "22.2"  # --lineage 값
    mapping: str = "202404"  # plat_sepolicy_and_mapping.sha256에 들어간 SELinux mapping(/system/etc/selinux/mapping/)
    version_prop: str = "/system/build.prop"  # ro.lineage.version이 있는 파일


REFERENCES = {
    "vanilla": Reference(2623557632, "ad4d00d5b865c35964033c7ac8aafe74c67a1921b7fcd3f9491df643ac17fd8f",
                         "22.2-20260105-VANILLA-EXT4-GSI"),
    "gapps": Reference(3340144640, "cd3599e056ba82bc19379fbca7e81ee572589e0dd81b75092c1fee1691a077b7",
                       "22.2-20260105-GAPPS-EXT4-GSI"),
    # github.com/ods-releases/arm64, lineage_gsi_arm64 with Google apps, security patch 2026-11-01.
    "gapps-20261207": Reference(3353640960, "a442bdfd5a8b71bd6cf12b404791d9bf517afaf2228126f8563a3aa0f71bd3b5",
                                "22.2-20261207-UNOFFICIAL-gsi_arm64"),
    # 같은 배포처(misterztr-gsi, LineageOS/Android 16)의 23.2. 플랫폼 서명 키가 22.2와 달라 데이터 유지 업데이트는 안 된다.
    "gapps-23.2": Reference(3446353920, "321ff2fc3a498109bec94a38b515f3c709cc1534320c897cddb587f6aa4303d4",
                            "23.2-20260524-GAPPS-EXT4-GSI", "23.2", "202504", "/system/product/etc/build.prop"),
    "vanilla-23.2": Reference(2733260800, "7b9ba62e8b48b6e40432be949ae0858a8971175c79502550e74691222d3889ff",
                              "23.2-20260524-VANILLA-EXT4-GSI", "23.2", "202504", "/system/product/etc/build.prop"),
}
LINEAGE_VERSIONS = ("22.2", "23.2")
# HeliBoard 4.2 release APK (github.com/Helium314/HeliBoard, GPL-3.0): the base's AOSP keyboard has
# no Korean layout. The APK is not kept in this repository.
IME_PACKAGE = "helium314.keyboard"
IME_SHA256 = "69b2b2fb349934371b1ed2d3569541cc0bda987f8aaf5eb5f5b157961f76de86"
IME_DIR = "/system/app/HeliBoard"
IME_PREFERENCES = "/system/etc/npay-keyboard-preferences.xml"  # read by templates/boot/npay-keyboard.j2
KEYBOARD_LANGUAGES = json.loads((Path(__file__).with_name("keyboard_languages.json")).read_text(encoding="utf-8"))
KEYBOARD_SUBTYPES = {entry["code"]: entry["subtype"] for entry in KEYBOARD_LANGUAGES}
DEFAULT_KEYBOARD = [entry["code"] for entry in KEYBOARD_LANGUAGES if entry.get("default")]
# 하드웨어 점검 앱(--hw-test include). sdk/src/hwtest의 Kotlin 소스로 만들고, 처음 빌드할 때 만든 키로 서명해
# 다음 빌드부터 같은 키를 쓴다. 키와 암호 파일은 work/keys에 두고 저장소에 넣지 않는다. 따로 배포하는 APK
# (app/scripts/build_hwtest.py)도 같은 키로 서명해야 서로 업데이트된다.
# 사용자가 지울 수 있게 /system/app이 아니라 파일로만 넣고, 부팅 뒤 npay-defaults가 빌드마다 한 번
# "pm install -r -g"로 일반 앱으로 설치한다(실행 권한도 그때 허용한다).
HWTEST_PACKAGE = "kr.npay.connect.hwtest"
HWTEST_APK = "/system/etc/npay-hwtest/NpayHwTest.apk"
HWTEST_ALIAS = "npay-hwtest"
HWTEST_KEYSTORE = ROOT / "work" / "keys" / "npay-hwtest.p12"
HWTEST_MANIFEST = ROOT / "sdk" / "src" / "hwtest" / "AndroidManifest.xml"
# 홈 화면 기본 배치. templates/launcher의 리소스만 든 시스템 APK로 넣고, Launcher3(Trebuchet)가 배치가 비어 있을 때
# (새 설치, 초기화) partner_default_layout을 읽는다. 점검 앱과 같은 키로 서명한다.
LAUNCHER_LAYOUT_DIR = "/system/app/NpayLauncherLayout"
LAUNCHER_LAYOUT_TEMPLATES = TEMPLATES / "launcher"
# --system-language: 이미지의 기본 언어(ro.product.locale). 사용자가 언어를 고른 기기에는 영향이 없다.
SYSTEM_LANGUAGES = ("ko-KR", "en-US")
# --setup skip: 설정 마법사를 건너뛸 때 쓰는 시간대 기본값(persist.sys.timezone).
SETUP_TIMEZONE = "Asia/Seoul"
GOOGLE_PACKAGES = {
    "com.google.android.gms": "/system/product/priv-app/GmsCore/GmsCore.apk",
    "com.android.vending": "/system/product/priv-app/Phonesky/Phonesky.apk",
    "com.google.android.gsf": "/system/system_ext/priv-app/GoogleServicesFramework/GoogleServicesFramework.apk",
}


def digest(path):
    """SHA-256. 큰 파일(이미지)이면 설치 도우미의 작업 막대에 진행을 알린다(app/progress.py)."""
    return sha256_file(path)


def note(name, **values):
    """빌드 단계 안내 한 줄. 이미지 복사·컴파일처럼 출력 없이 오래 걸리는 구간 앞에 찍는다."""
    print(t(f"build_rom.stage.{name}", **values), flush=True)


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def checked_ext4_size(path):
    with path.open("rb") as f:
        f.seek(1024)
        sb = f.read(1024)
    require(sb[56:58] == b"\x53\xef", t("build_rom.base.not_ext4"))
    blocks = int.from_bytes(sb[4:8], "little")
    if int.from_bytes(sb[96:100], "little") & 0x80:
        blocks += int.from_bytes(sb[336:340], "little") << 32
    shift = int.from_bytes(sb[24:28], "little")
    require(shift <= 6 and blocks > 0, t("build_rom.base.bad_geometry"))
    size = blocks * (1024 << shift)
    require(size <= path.stat().st_size, t("build_rom.base.truncated"))
    return size


def ndk_clang(ndk):
    """NDK의 arm64/API 35 clang++. Windows NDK에서는 .cmd 래퍼다."""
    name = "aarch64-linux-android35-clang++" + (".cmd" if os.name == "nt" else "")
    candidates = list(Path(ndk).glob(f"toolchains/llvm/prebuilt/*/bin/{name}"))
    require(len(candidates) == 1, t("build_rom.tools.ndk_toolchain"))
    return candidates[0]


def classpath_arg(tmp, name, *paths):
    """kotlinc의 -classpath를 인자 파일(@파일)로 넘긴다. Windows의 kotlinc.bat은 인자를 %~1로 하나씩 다시 읽어
    따옴표 없는 ;를 구분자로 보므로, 경로 목록이 둘로 쪼개져 뒤 경로가 소스 파일로 넘어갔다(exit status 1).
    kotlinc는 인자 파일을 UTF-8로 읽고, 따옴표 안의 역슬래시는 다음 글자를 그대로 넣는다."""
    value = os.pathsep.join(str(p) for p in paths)
    argfile = tmp / f"{name}.classpath.args"
    argfile.write_text('-classpath "' + value.replace("\\", "\\\\").replace('"', '\\"') + '"\n', encoding="utf-8")
    return f"@{argfile}"


def compile_sdk(kotlinc, android_jar, dest):
    """sdk/src/main/kotlin을 dest/npay-hardware-sdk.jar로 컴파일한다. build_hwtest.py도 쓴다."""
    subprocess.run([kotlinc, "-jvm-target", "1.8", "-classpath", android_jar,
                    ROOT / "sdk/src/main/kotlin", "-d", dest / "npay-hardware-sdk.jar"], check=True)
    return dest / "npay-hardware-sdk.jar"


def compile_with_runtime(args, tmp, name, sources, sdk, out):
    """SDK jar를 classpath에 두고 sources를 Kotlin 런타임과 함께 out jar로 컴파일한다(진단기, 점검 앱)."""
    subprocess.run([args.kotlinc, "-jvm-target", "1.8", classpath_arg(tmp, name, args.android_jar, sdk),
                    sources, "-include-runtime", "-no-reflect", "-d", out], check=True)


def dex(args, output, *jars):
    """d8로 jar들을 dex로 바꾼다. output이 .jar면 jar 하나, 폴더면 classes*.dex가 생긴다."""
    subprocess.run([args.d8, "--release", "--min-api", "35", "--lib", args.android_jar, "--output", output, *jars],
                   check=True)


NDK_FLAGS = ["-std=c++17", "-O2", "-fstack-protector-strong", "-Wall", "-Wextra", "-Werror", "-static-libstdc++",
             "-fPIE", "-pie", "-Wl,-z,relro,-z,now,-z,max-page-size=16384", "-s"]


def compile_hardware(dest, args, tmp):
    note("reader")
    subprocess.run([ndk_clang(args.ndk), *NDK_FLAGS,
                    TEMPLATES / "reader/service.cpp", TEMPLATES / "reader/reader.cpp", "-o", dest / "npay-reader"], check=True)
    note("ir")
    subprocess.run([ndk_clang(args.ndk), *NDK_FLAGS, TEMPLATES / "ir/service.cpp",
                    "-lcamera2ndk", "-llog", "-o", dest / "npay-ir"], check=True)
    note("sdk")
    sdk = compile_sdk(args.kotlinc, args.android_jar, dest)
    note("diag")
    cli = tmp / "cli-runtime.jar"
    compile_with_runtime(args, tmp, "diag", ROOT / "sdk/src/cli/kotlin", sdk, cli)
    dex(args, dest / "npay-diag.jar", sdk, cli)


def build_tool(d8, name):
    """d8 옆의 Build Tools 도구(aapt2, zipalign, apksigner). Windows에서는 .exe·.bat이다."""
    suffix = {"aapt2": ".exe", "zipalign": ".exe", "apksigner": ".bat"}[name] if os.name == "nt" else ""
    return Path(shutil.which(str(d8)) or d8).resolve().with_name(name + suffix)


def ensure_keystore(path):
    """점검 앱 서명 키(PKCS12)와 암호 파일(<키>.pass). 없으면 만들고, 있으면 그대로 쓴다. 암호 파일 경로를 돌려준다."""
    password = path.with_name(path.name + ".pass")
    if path.exists():
        require(password.is_file(), t("build_rom.hwtest.no_password", path=password))
        return password
    path.parent.mkdir(parents=True, exist_ok=True)
    password.write_text(secrets.token_urlsafe(32), encoding="utf-8")
    os.chmod(password, 0o600)
    keytool = shutil.which("keytool") or str(Path(os.environ.get("JAVA_HOME", "")) / "bin" /
                                             ("keytool.exe" if os.name == "nt" else "keytool"))
    subprocess.run([keytool, "-genkeypair", "-noprompt", "-keystore", path, "-storetype", "PKCS12",
                    "-storepass:file", password, "-alias", HWTEST_ALIAS, "-keyalg", "RSA", "-keysize", "3072",
                    "-validity", "36500", "-dname", "CN=Npay Connect hardware test"], check=True)
    os.chmod(path, 0o600)
    print(t("build_rom.hwtest.key_created", path=path))
    return password


def version_code(version):
    major, minor, patch = (int(v) for v in version.split("."))
    return major * 10000 + minor * 100 + patch


def build_hwtest(dest, args, tmp):
    """하드웨어 점검 앱 APK를 만든다: kotlinc(SDK 포함) → d8 → aapt2 link(매니페스트) → classes.dex 넣기 →
    zipalign → apksigner. dest/npay-hwtest.apk를 돌려준다."""
    sdk = dest / "npay-hardware-sdk.jar"
    runtime = tmp / "hwtest-runtime.jar"
    note("hwtest")
    compile_with_runtime(args, tmp, "hwtest", ROOT / "sdk/src/hwtest/kotlin", sdk, runtime)
    dex_dir = tmp / "hwtest-dex"
    dex_dir.mkdir()
    dex(args, dex_dir, sdk, runtime)
    version = (ROOT / "sdk" / "VERSION").read_text(encoding="utf-8").strip()
    note("hwtest_apk")
    base = tmp / "hwtest-base.apk"
    subprocess.run([build_tool(args.d8, "aapt2"), "link", "-o", base, "-I", args.android_jar,
                    "--manifest", HWTEST_MANIFEST, "--min-sdk-version", "35", "--target-sdk-version", "35",
                    "--version-code", str(version_code(version)), "--version-name", version], check=True)
    dexes = sorted(dex_dir.glob("classes*.dex"))
    require(dexes, t("build_rom.hwtest.no_dex"))
    with zipfile.ZipFile(base, "a") as apk:
        for f in dexes:
            info = zipfile.ZipInfo(f.name, (1980, 1, 1, 0, 0, 0))  # 같은 입력이면 같은 APK가 되게 시각을 고정한다
            info.compress_type = zipfile.ZIP_DEFLATED
            apk.writestr(info, f.read_bytes())
    return align_and_sign(args, base, tmp / "hwtest-aligned.apk", dest / "npay-hwtest.apk")


def align_and_sign(args, base, aligned, out):
    """zipalign한 뒤 점검 앱 키(args.hw_test_keystore)로 서명하고 확인한다. 서명한 APK(out)를 돌려준다."""
    subprocess.run([build_tool(args.d8, "zipalign"), "-f", "4", base, aligned], check=True)
    password = ensure_keystore(args.hw_test_keystore)
    signer = build_tool(args.d8, "apksigner")
    subprocess.run([signer, "sign", "--v4-signing-enabled", "false", "--ks", args.hw_test_keystore,
                    "--ks-pass", f"file:{password}", "--ks-key-alias", HWTEST_ALIAS, "--out", out, aligned], check=True)
    subprocess.run([signer, "verify", out], check=True)
    return out


def patch_build_prop(text, language, setup):
    """/system/build.prop의 기본 언어를 바꾸고, 초기 설정을 건너뛰면 시간대 기본값을 더한다."""
    lines = text.splitlines()
    found = [i for i, line in enumerate(lines) if line.startswith("ro.product.locale=")]
    require(len(found) == 1, t("build_rom.image.locale"))
    lines[found[0]] = "ro.product.locale=" + language
    lines = [line for line in lines if not line.startswith("persist.sys.timezone=")]
    if setup == "skip":
        lines += ["# Npay Connect: setup wizard skipped, default time zone", "persist.sys.timezone=" + SETUP_TIMEZONE]
    return "\n".join(lines) + "\n"


def build_launcher_layout(dest, args, tmp):
    """홈 화면 기본 배치 APK: aapt2 compile(res) → aapt2 link(매니페스트, 코드 없음) → zipalign → apksigner."""
    note("launcher")
    flat = tmp / "launcher-res.zip"
    subprocess.run([build_tool(args.d8, "aapt2"), "compile", "--dir", LAUNCHER_LAYOUT_TEMPLATES / "res", "-o", flat],
                   check=True)
    base = tmp / "launcher-base.apk"
    subprocess.run([build_tool(args.d8, "aapt2"), "link", "-o", base, "-I", args.android_jar,
                    "--manifest", LAUNCHER_LAYOUT_TEMPLATES / "AndroidManifest.xml", "--min-sdk-version", "35",
                    "--target-sdk-version", "35", flat], check=True)
    return align_and_sign(args, base, tmp / "launcher-aligned.apk", dest / "npay-launcher-layout.apk")


def keyboard_languages(value):
    """--keyboard-languages의 쉼표 목록. 순서와 중복 없는 코드 목록을 돌려준다."""
    codes = list(dict.fromkeys(c.strip() for c in value.split(",") if c.strip()))
    unknown = [c for c in codes if c not in KEYBOARD_SUBTYPES]
    if not codes or unknown:
        raise argparse.ArgumentTypeError(t("build_rom.keyboard.unknown", codes=", ".join(unknown) or value))
    return codes


def render(name, **values):
    """templates/<name>을 Jinja로 렌더링한다. 없는 변수는 오류로 멈춘다(StrictUndefined)."""
    from jinja2 import Environment, FileSystemLoader, StrictUndefined
    env = Environment(loader=FileSystemLoader(str(TEMPLATES)), trim_blocks=True, lstrip_blocks=True,
                      keep_trailing_newline=True, undefined=StrictUndefined, autoescape=False)
    return env.get_template(name).render(**values)


def template_digests():
    """templates/ 안 모든 파일의 SHA-256. 빌드 id 계산에 쓴다."""
    return {p.relative_to(TEMPLATES).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(TEMPLATES.rglob("*")) if p.is_file()}


def keyboard_preferences(languages):
    """HeliBoard 설정. languages의 배열을 모두 켜고(enabled_subtypes), 첫 번째를 처음 쓸 배열(selected_subtype)로 정한다.
    HeliBoard처럼 켠 배열은 정렬해 ";"로 잇는다."""
    enabled = ";".join(sorted({KEYBOARD_SUBTYPES[c] for c in languages}))
    return render("keyboard/keyboard-preferences.xml.j2", selected_subtype=KEYBOARD_SUBTYPES[languages[0]],
                  enabled_subtypes=enabled).encode("utf-8")


def defaults_scripts(options, build_id):
    """부팅 뒤 기본값 스크립트(npay-adb, npay-keyboard, npay-defaults, npay-usb)를 빌드 옵션으로 렌더링한다. {이미지 경로: 내용}
    keyboard_prefs는 키보드 설정 파일의 지문이다. 설정 템플릿이 바뀌면 옵션이 같아도 기기에 한 번 다시 적용된다."""
    prefs = hashlib.sha256(keyboard_preferences(options["keyboard_languages"])).hexdigest()[:12]
    values = dict(options, build_id=build_id, ours=sorted(v for v in SCREEN_TIMEOUTS.values() if v != "default"),
                  screen_timeout_ms=SCREEN_TIMEOUTS[options["screen_timeout"]], hw_test_apk=HWTEST_APK,
                  keyboard_prefs=prefs)
    return {f"/system/bin/{name}": render(f"boot/{name}.j2", **values).encode()
            for name in ("npay-adb", "npay-keyboard", "npay-defaults", "npay-usb")}


def copy_base(base, image):
    """베이스를 image로 복사하고 크기와 SHA-256으로 알아본다. (REFERENCES의 이름, SHA-256)을 돌려준다."""
    size = base.stat().st_size
    require(any(ref.size == size for ref in REFERENCES.values()), t("build_rom.base.unknown_size"))
    note("copy", size=f"{size / (1 << 30):.1f}")
    copy_file(base, image)
    note("hash_base")
    base_sha = digest(image)
    variant = next((name for name, ref in REFERENCES.items()
                    if (size, base_sha) == (ref.size, ref.sha256)), None)
    require(variant is not None, t("build_rom.base.unknown_hash"))
    return variant, base_sha


def build_options(args, variant):
    """빌드 옵션(manifest의 options). --play와 --lineage는 베이스와 같은지만 확인한다."""
    play = "include" if variant.startswith("gapps") else "exclude"
    require(args.play in (None, play), t("build_rom.options.play_mismatch", play=args.play, variant=variant,
                                         kind="GAPPS" if args.play == "include" else "VANILLA"))
    ref = REFERENCES[variant]
    lineage = getattr(args, "lineage", None)
    require(lineage in (None, ref.lineage), t("build_rom.options.lineage_mismatch", lineage=lineage,
                                                   base=ref.lineage))
    return {"lineage": ref.lineage, "play": play, "keyboard_languages": list(args.keyboard_languages),
            "screen_timeout": args.screen_timeout, "adb": args.adb,
            "hw_test": args.hw_test, "system_language": args.system_language, "setup": args.setup}


def strip_avb_footer(image):
    """AVB 꼬리를 확인하고 이미지를 ext4 크기로 자른다. 파일 시스템 크기를 돌려준다."""
    fs_size = checked_ext4_size(image)
    with image.open("r+b") as f:
        f.seek(-64, 2)
        magic, major, _, original = struct.unpack(">4sIIQ", f.read(20))
        require((magic, major, original) == (b"AVBf", 1, fs_size), t("build_rom.base.avb_footer"))
        f.truncate(fs_size)
    return fs_size


def compute_build_id(base_sha, options, args, stage, hwtest, layout):
    """같은 입력과 옵션이면 같은 값이다. 기기는 이 값이 바뀐 첫 부팅을 'first-boot' ADB의 첫 부팅으로 본다."""
    inputs = {"templates": template_digests(), "ime": IME_SHA256 if args.ime_apk else None,
              "compiled": {n: digest(stage / n) for n in ("npay-reader", "npay-ir", "npay-hardware-sdk.jar", "npay-diag.jar")},
              "hw_test": digest(hwtest) if hwtest else None, "launcher_layout": digest(layout)}
    return hashlib.sha256(json.dumps([base_sha, options, inputs], sort_keys=True).encode()).hexdigest()[:16]


class ImageWriter:
    """이미지에 파일·폴더를 넣고 바로 다시 읽어 내용·권한·소유자·SELinux 라벨을 확인한다.
    embedded는 넣은 파일의 {경로: SHA-256}이고, 넣은 순서대로 manifest에 들어간다."""

    def __init__(self, fs):
        self.fs = fs
        self.embedded = {}

    def _check_metadata(self, path, kind, mode, context):
        st = self.fs.stat(path)
        require((st["type"], st["mode"], st["uid"], st["gid"], st["context"]) ==
                (kind, mode, 0, 0, context), t("build_rom.image.metadata", path=path))

    def put(self, path, data, mode=0o644, label="system_file", replace=False):
        context = f"u:object_r:{label}:s0".encode() + b"\0"
        self.fs.write(path, data, mode, context, replace)
        self.fs.flush()
        self._check_metadata(path, "regular", mode, context)
        require(self.fs.read(path) == data, t("build_rom.image.readback", path=path))
        self.embedded[path] = hashlib.sha256(data).hexdigest()

    def mkdir(self, path):
        context = b"u:object_r:system_file:s0\0"
        self.fs.mkdir(path, 0o755, context)
        self.fs.flush()
        self._check_metadata(path, "directory", 0o755, context)


def add_selinux_policy(w, ref):
    """리더·IR LED 서비스와 부팅 스크립트의 SELinux 규칙과 file_contexts를 더하고 정책 해시를 다시 맞춘다."""
    fs = w.fs
    policy_path = SELINUX + "plat_sepolicy.cil"
    hash_path = SELINUX + "plat_sepolicy_and_mapping.sha256"
    original = fs.read(policy_path)
    mapping = fs.read(SELINUX + f"mapping/{ref.mapping}.cil")
    require(hashlib.sha256(original + mapping).hexdigest() == fs.read(hash_path).decode().strip(),
            t("build_rom.image.policy_mapping"))
    rules = render("reader/reader.cil.j2", leds=LEDS) + "\n" + render("ir/ir.cil.j2", led=IR_LED)
    boot_rules = (TEMPLATES / "boot/npay-boot.cil").read_bytes()  # root 부팅 스크립트 전용 도메인
    policy = original + b"\n" + rules.encode() + b"\n" + boot_rules
    contexts = SELINUX + "plat_file_contexts"
    ours = b"".join((TEMPLATES / name).read_bytes() for name in ("reader/file_contexts", "ir/file_contexts"))
    w.put(contexts, fs.read(contexts) + b"\n" + ours, replace=True)
    w.put(policy_path, policy, replace=True)
    w.put(hash_path, (hashlib.sha256(policy + mapping).hexdigest() + "\n").encode(), replace=True)


def add_reader_and_defaults(w, stage, options, build_id):
    """리더 서비스, IR LED 서비스, SDK, 진단기와 부팅 뒤 기본값 스크립트를 넣는다."""
    w.put("/system/bin/npay-reader", (stage / "npay-reader").read_bytes(), 0o755, "npay_reader_exec")
    w.put("/system/etc/init/npay-reader.rc", render("reader/npay-reader.rc.j2", leds=LEDS).encode())
    w.put("/system/bin/npay-ir", (stage / "npay-ir").read_bytes(), 0o755, "npay_ir_exec")
    w.put("/system/etc/init/npay-ir.rc", render("ir/npay-ir.rc.j2", led=IR_LED).encode())
    w.put("/system/etc/npay-hardware-sdk.jar", (stage / "npay-hardware-sdk.jar").read_bytes())
    w.put("/system/framework/npay-diag.jar", (stage / "npay-diag.jar").read_bytes())
    w.put("/system/bin/npay-hw", (TEMPLATES / "tools/npay-hw").read_bytes(), 0o755)
    for path, data in defaults_scripts(options, build_id).items():
        w.put(path, data, 0o755)
    w.put("/system/etc/init/npay-defaults.rc", (TEMPLATES / "boot/npay-defaults.rc").read_bytes())


def add_keyboard(w, ime_apk, languages):
    """HeliBoard와 키보드 설정을 넣는다. manifest의 keyboard 항목을 돌려준다."""
    apk = ime_apk.read_bytes()
    require(hashlib.sha256(apk).hexdigest() == IME_SHA256, t("build_rom.keyboard.apk_hash"))
    # A system app's native libraries are loaded from lib/<isa> beside the APK, not extracted.
    with zipfile.ZipFile(ime_apk) as z:
        libs = {Path(n).name: z.read(n) for n in z.namelist() if n.startswith("lib/arm64-v8a/")}
    require(libs, t("build_rom.keyboard.apk_no_arm64"))
    for path in (IME_DIR, IME_DIR + "/lib", IME_DIR + "/lib/arm64"):
        w.mkdir(path)
    w.put(IME_DIR + "/HeliBoard.apk", apk)
    for name, data in sorted(libs.items()):
        w.put(f"{IME_DIR}/lib/arm64/{name}", data)
    w.put(IME_PREFERENCES, keyboard_preferences(languages))
    return {"package": IME_PACKAGE, "path": IME_DIR + "/HeliBoard.apk", "sha256": IME_SHA256,
            "preferences": IME_PREFERENCES, "languages": list(languages)}


def add_hwtest(w, hwtest):
    """점검 앱 APK를 파일로 넣는다. manifest의 hw_test 항목을 돌려준다."""
    w.mkdir(str(PurePosixPath(HWTEST_APK).parent))  # 이미지 안 경로다. Path면 Windows에서 \system\etc가 된다
    w.put(HWTEST_APK, hwtest.read_bytes())
    return {"package": HWTEST_PACKAGE, "path": HWTEST_APK, "sha256": digest(hwtest),
            "install": "npay-defaults: pm install -r -g, once per build"}


def patch_system_props(w, ref, args):
    """버전을 확인하고 build.prop(기본 언어, 시간대)을 고치고, 베이스에 든 ADB 키를 비운다."""
    fs = w.fs
    prop = "ro.lineage.version=" + ref.lineage_version
    require(prop.encode() in fs.read(ref.version_prop).splitlines(), t("build_rom.image.lineage_version"))
    build_prop = fs.read("/system/build.prop")
    # 원본과 같게 root 0600, system_file이다.
    w.put("/system/build.prop", patch_build_prop(build_prop.decode(), args.system_language, args.setup).encode(),
          0o600, replace=True)
    # In the 20260105 bases /adb_keys is AOSP's dangling symlink into /product: no keys, nothing to do.
    if fs.stat("/adb_keys")["type"] == "regular":
        # This base pre-authorizes its builder's ADB keys. Ship none.
        w.put("/adb_keys", b"", replace=True)


def google_allowlists(fs):
    """product·system_ext의 Google 권한 목록에 든 패키지. {파티션: 패키지 집합}"""
    allowlists = {}
    for partition in ("/system/product", "/system/system_ext"):
        listing = fs.listdir(f"{partition}/etc/permissions")
        names = [f"privapp-permissions-google-{n}.xml"
                 for n in (Path(partition).name.replace("_", "-"), Path(partition).name)]
        found = [n for n in dict.fromkeys(names) if n in listing]
        require(len(found) == 1, t("build_rom.google.permission_list", partition=partition))
        xml = fs.read(f"{partition}/etc/permissions/{found[0]}")
        allowlists[partition] = {entry.get("package") for entry in
                                 ET.fromstring(xml).findall("privapp-permissions")}
    return allowlists


def check_google_apps(fs, d8, tmp):
    """GAPPS 베이스에 든 Google 앱의 패키지 이름과 권한 목록을 확인한다. manifest의 google_packages 항목을 돌려준다."""
    # These privileged apps are bundled in the GSI's product and system_ext trees.
    skips = fs.read("/system/system_ext/etc/init/config/skip_mount.cfg").decode().splitlines()
    require({"/product", "/system_ext"}.issubset(skips), t("build_rom.google.mount_config"))
    aapt2 = build_tool(d8, "aapt2")
    note("google")
    allowlists = google_allowlists(fs)
    google = {}
    aapt2_warnings = set()
    for package, path in GOOGLE_PACKAGES.items():
        apk = tmp / "package.apk"
        apk.write_bytes(fs.read(path))
        result = subprocess.run([aapt2, "dump", "packagename", apk], text=True, capture_output=True)
        if result.returncode:
            print(result.stderr, file=sys.stderr)
            result.check_returncode()
        # Google 앱의 비공개 리소스 타입(LEMON_… 등)을 aapt2가 모른다는 경고다. 이름 확인에는 영향이 없어 한 줄로 줄인다.
        aapt2_warnings.update(line.split(": ", 1)[-1] for line in result.stderr.splitlines() if line.strip())
        partition = path.split("/priv-app/")[0]
        require(result.stdout.strip() == package and package in allowlists[partition],
                t("build_rom.google.identity", package=package))
        google[package] = {"path": path, "sha256": digest(apk)}
    if aapt2_warnings:
        print(t("build_rom.google.aapt2_warnings", count=len(aapt2_warnings)), flush=True)
    return google


def edit_image(image, args, variant, stage, tmp, options, build_id, hwtest, layout):
    """베이스 이미지에 Npay 파일을 넣고 고친다. (넣은 파일의 해시, manifest에 더할 항목)을 돌려준다."""
    ref = REFERENCES[variant]
    extra = {}
    with Ext4Image(image) as fs:
        w = ImageWriter(fs)
        add_selinux_policy(w, ref)
        add_reader_and_defaults(w, stage, options, build_id)
        if args.ime_apk:
            extra["keyboard"] = add_keyboard(w, args.ime_apk, args.keyboard_languages)
        if hwtest:
            extra["hw_test"] = add_hwtest(w, hwtest)
        w.mkdir(LAUNCHER_LAYOUT_DIR)
        w.put(LAUNCHER_LAYOUT_DIR + "/NpayLauncherLayout.apk", layout.read_bytes())
        patch_system_props(w, ref, args)
        if variant.startswith("gapps"):
            google = check_google_apps(fs, args.d8, tmp)
            if google:
                extra["google_packages"] = google
        note("check")
        fs.check()
    return w.embedded, extra


def check_filesystem(image):
    """e2fsck -fn으로 확인한다. Windows에는 e2fsck가 없어 자체 검사(Ext4Image.check)로 대신한다."""
    e2fsck = shutil.which("e2fsck")
    if e2fsck:
        subprocess.run([e2fsck, "-fn", image], check=True)
    else:
        # Windows에는 e2fsck가 없다. 위의 자체 검사(비트맵과 빈 개수, 디스크립터 체크섬)와 읽기 대조로 대신한다.
        require(os.name == "nt", t("build_rom.check.no_e2fsck"))
        print(t("build_rom.check.self_check_only"), file=sys.stderr)


def build(args, stage, tmp):
    image = stage / "system.img"
    variant, base_sha = copy_base(args.base, image)
    options = build_options(args, variant)
    fs_size = strip_avb_footer(image)
    compile_hardware(stage, args, tmp)
    hwtest = build_hwtest(stage, args, tmp) if args.hw_test == "include" else None
    layout = build_launcher_layout(stage, args, tmp)
    build_id = compute_build_id(base_sha, options, args, stage, hwtest, layout)
    note("image")
    embedded, extra = edit_image(image, args, variant, stage, tmp, options, build_id, hwtest, layout)
    check_filesystem(image)
    note("hash_result")
    manifest = {"profile": PROFILE, "variant": variant, "base_sha256": base_sha, "system_sha256": digest(image),
                "system_bytes": fs_size, "embedded_sha256": embedded, "options": options, "build_id": build_id}
    # 선택 항목은 예전과 같은 순서(google_packages, keyboard, hw_test)로 넣는다.
    for key in ("google_packages", "keyboard", "hw_test"):
        if key in extra:
            manifest[key] = extra[key]
    manifest["launcher_layout"] = {"package": "kr.npay.connect.launcherlayout",
                                   "path": LAUNCHER_LAYOUT_DIR + "/NpayLauncherLayout.apk", "sha256": digest(layout)}
    (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def add_tool_arguments(p):
    """--android-jar, --d8, --kotlinc. build_hwtest.py도 같은 인자를 쓴다."""
    p.add_argument("--android-jar", type=Path, default=Path(os.environ.get("ANDROID_HOME", ".")) /
                   "platforms/android-35/android.jar", help=t("build_rom.help.android_jar"))
    p.add_argument("--d8", default="d8", help=t("build_rom.help.d8"))
    p.add_argument("--kotlinc", default="kotlinc", help=t("build_rom.help.kotlinc"))


def arg_parser():
    p = argparse.ArgumentParser(description=t("build_rom.help.description"))
    p.add_argument("--base", required=True, type=Path, help=t("build_rom.help.base"))
    p.add_argument("--out", required=True, type=Path, help=t("build_rom.help.out"))
    p.add_argument("--ndk", type=Path, default=Path(os.environ.get("ANDROID_NDK_HOME", ".")), help=t("build_rom.help.ndk"))
    add_tool_arguments(p)
    p.add_argument("--ime-apk", type=Path, help=t("build_rom.help.ime_apk"))
    o = p.add_argument_group(t("build_rom.help.options"))
    o.add_argument("--lineage", choices=list(LINEAGE_VERSIONS), help=t("build_rom.help.lineage"))
    o.add_argument("--play", choices=["include", "exclude"], help=t("build_rom.help.play"))
    o.add_argument("--keyboard-languages", type=keyboard_languages, default=list(DEFAULT_KEYBOARD),
                   metavar="CODE,...", help=t("build_rom.help.keyboard_languages", default=",".join(DEFAULT_KEYBOARD)))
    o.add_argument("--screen-timeout", choices=list(SCREEN_TIMEOUTS), default="never", help=t("build_rom.help.screen_timeout"))
    o.add_argument("--adb", choices=["first-boot", "always", "off"], default="off", help=t("build_rom.help.adb"))
    o.add_argument("--hw-test", choices=["include", "exclude"], default="exclude", help=t("build_rom.help.hw_test"))
    o.add_argument("--system-language", choices=list(SYSTEM_LANGUAGES), default="ko-KR", help=t("build_rom.help.system_language"))
    o.add_argument("--setup", choices=["normal", "skip"], default="normal", help=t("build_rom.help.setup"))
    p.add_argument("--hw-test-keystore", type=Path, default=HWTEST_KEYSTORE, metavar="P12",
                   help=t("build_rom.help.hw_test_keystore"))
    return p


def main():
    args = arg_parser().parse_args()
    target = args.out.resolve()
    require(not target.exists(), t("build_rom.out_exists"))
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
        stage = Path(scratch) / "release"
        stage.mkdir()
        build(args, stage, Path(scratch))
        stage.rename(target)
    print(target)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as e:  # Ext4Error is a ValueError
        raise SystemExit(str(e))
