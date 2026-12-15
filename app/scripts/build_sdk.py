#!/usr/bin/env python3
"""Npay 하드웨어 Kotlin SDK(sdk/src/main/kotlin)를 앱에서 쓰는 jar로 묶는다.

kotlinc(-jvm-target 1.8, android.jar classpath)로 컴파일해 out/sdk/npay-hardware-sdk-<버전>.jar와
-sources.jar를 만든다. 버전은 sdk/VERSION에서 읽고 MANIFEST.MF의 Implementation-Title·Version에 적는다.
jar 안의 시각은 고정해 같은 입력이면 같은 jar가 나온다. Kotlin 표준 라이브러리는 넣지 않는다(앱이 이미 가진다).
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from app.i18n import t  # noqa: E402

TITLE = "npay-hardware-sdk"
SOURCES = ROOT / "sdk" / "src" / "main" / "kotlin"
VERSION_FILE = ROOT / "sdk" / "VERSION"
STAMP = (2009, 1, 1, 0, 0, 0)  # 재현 가능한 jar를 위한 고정 시각 (이미지 안 파일과 같은 날)


def version():
    value = VERSION_FILE.read_text(encoding="utf-8").strip()
    if not value or any(c.isspace() for c in value):
        raise ValueError(t("build_sdk.bad_version", path=VERSION_FILE))
    return value


def manifest(ver):
    return (f"Manifest-Version: 1.0\r\nImplementation-Title: {TITLE}\r\n"
            f"Implementation-Version: {ver}\r\nImplementation-Vendor: npay-connect\r\n\r\n").encode()


def write_jar(path, entries, ver):
    """entries: [(jar 안 경로, 바이트)]. MANIFEST를 맨 앞에 두고 이름순으로 쓴다."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("META-INF/MANIFEST.MF", manifest(ver)), *sorted(entries)]:
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)


def toolchain_dir():
    """1단계가 Android SDK를 받는 곳(app/toolchain.py의 DIR과 같은 규칙)."""
    from app.toolchain import DIR
    return DIR


def default_android_jar():
    for base in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                 toolchain_dir() / "android-sdk"):
        if base and (Path(base) / "platforms/android-35/android.jar").is_file():
            return Path(base) / "platforms/android-35/android.jar"
    return None


def compile_classes(kotlinc, android_jar):
    """kotlinc로 컴파일한 jar의 항목 [(경로, 바이트)]. 폴더와 kotlinc의 MANIFEST는 뺀다."""
    with tempfile.TemporaryDirectory() as tmp:
        compiled = Path(tmp) / "classes.jar"
        subprocess.run([str(kotlinc), "-jvm-target", "1.8", "-classpath", str(android_jar), str(SOURCES),
                        "-d", str(compiled)], check=True)
        with zipfile.ZipFile(compiled) as z:
            classes = [(n, z.read(n)) for n in z.namelist()
                       if not n.endswith("/") and n != "META-INF/MANIFEST.MF"]
    if not any(n.endswith(".class") for n, _ in classes):
        raise ValueError(t("build_sdk.no_classes"))
    return classes


def build(kotlinc, android_jar, out):
    ver = version()
    out.mkdir(parents=True, exist_ok=True)
    jar = out / f"{TITLE}-{ver}.jar"
    sources = out / f"{TITLE}-{ver}-sources.jar"
    write_jar(jar, compile_classes(kotlinc, android_jar), ver)
    write_jar(sources, [(p.relative_to(SOURCES).as_posix(), p.read_bytes())
                        for p in SOURCES.rglob("*.kt")], ver)
    return jar, sources


def main():
    p = argparse.ArgumentParser(description=t("build_sdk.help.description"))
    p.add_argument("--kotlinc", default=os.environ.get("NPAY_KOTLINC") or shutil.which("kotlinc"),
                   help=t("build_sdk.help.kotlinc"))
    p.add_argument("--android-jar", type=Path, default=os.environ.get("ANDROID_JAR") or default_android_jar(),
                   help=t("build_sdk.help.android_jar"))
    p.add_argument("--out", type=Path, default=ROOT / "out" / "sdk", help=t("build_sdk.help.out"))
    args = p.parse_args()
    if not args.kotlinc:
        p.error(t("build_sdk.no_kotlinc"))
    if not args.android_jar or not Path(args.android_jar).is_file():
        p.error(t("build_sdk.no_android_jar"))
    jar, sources = build(args.kotlinc, Path(args.android_jar), args.out)
    print(t("build_sdk.done", jar=jar, sources=sources))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise SystemExit(str(e))
