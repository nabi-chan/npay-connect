#!/usr/bin/env python3
"""하드웨어 점검 앱 APK만 따로 만든다(배포용).

ROM 빌드(build_rom.py --hw-test include)와 같은 소스, 같은 순서(kotlinc → d8 → aapt2 → zipalign → apksigner),
같은 서명 키(기본 work/keys/npay-hwtest.p12)를 쓴다. 키가 같아야 ROM에 든 앱과 배포한 APK가 서로 업데이트된다.
"""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from app.i18n import t  # noqa: E402
from build_rom import HWTEST_KEYSTORE, ROOT, build_hwtest, require  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=t("build_hwtest.help.description"))
    p.add_argument("--out", required=True, type=Path, metavar="APK", help=t("build_hwtest.help.out"))
    p.add_argument("--android-jar", type=Path, default=Path(os.environ.get("ANDROID_HOME", ".")) /
                   "platforms/android-35/android.jar", help=t("build_rom.help.android_jar"))
    p.add_argument("--d8", default="d8", help=t("build_rom.help.d8"))
    p.add_argument("--kotlinc", default="kotlinc", help=t("build_rom.help.kotlinc"))
    p.add_argument("--keystore", type=Path, default=HWTEST_KEYSTORE, metavar="P12", help=t("build_rom.help.hw_test_keystore"))
    args = p.parse_args()
    out = args.out.resolve()
    require(out.suffix == ".apk", t("build_hwtest.out_suffix"))
    require(not out.exists(), t("build_hwtest.out_exists", path=out))
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as scratch:
        stage, tmp = Path(scratch) / "stage", Path(scratch) / "tmp"
        stage.mkdir()
        tmp.mkdir()
        subprocess.run([args.kotlinc, "-jvm-target", "1.8", "-classpath", args.android_jar,
                        ROOT / "sdk/src/main/kotlin", "-d", stage / "npay-hardware-sdk.jar"], check=True)
        apk = build_hwtest(stage, SimpleNamespace(kotlinc=args.kotlinc, android_jar=args.android_jar, d8=args.d8,
                                                  hw_test_keystore=args.keystore), tmp)
        shutil.copyfile(apk, out)
    print(out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise SystemExit(str(e))
