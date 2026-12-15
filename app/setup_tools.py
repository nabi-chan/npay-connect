"""설치 흐름 1단계(의존성). 도구 점검표를 보여 주고, 빠진 도구를 받거나 패키지 관리자로 설치한다.
Flow(app/core.py)가 SetupTools를 상속하고, 명령 실행은 Runner(app/runner.py)의 메서드를 쓴다.
"""
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from . import env
from . import toolchain as _tc
from .i18n import t
from .runner import IS_WIN, ROOT, SCRIPTS, sha256_of
from .ui import Abort


class SetupTools:
    """Flow가 상속하는 1단계 부분."""

    def show_report(self, items):
        group = None
        for item in items:
            if item.group != group:
                group = item.group
                self.ui.say(group)
            mark = t("setup.mark.ok") if item.ok else t("setup.mark.missing")
            self.ui.say(f"  {mark} {item.name:<16} {item.detail}")

    def setup(self):
        items = env.report()
        self.show_report(items)
        fixes = [i.fix for i in items if i.fix]
        if not fixes:
            self.ui.say(t("setup.all_ready"))
            return True
        self.ui.say(t("setup.installing"))
        # 도구가 먼저다. Android SDK(sdkmanager)가 JDK를 쓴다.
        for fix in ["toolchain", "venv", "libusb", "e2fsprogs", "cxx", "android_sdk", "winusb"]:
            if fix in fixes:
                try:
                    if not getattr(self, f"install_{fix}")():
                        self.ui.warn(t("setup.not_installed", name=fix))
                except Abort as exc:
                    self.ui.warn(f"{fix}: {exc}")
                env.refresh()
        items = env.report()
        self.show_report(items)
        missing = [i.name for i in items if not i.ok]
        if not missing:
            self.ui.say(t("setup.all_ready"))
        return not missing

    def pkg_install(self, what, brew_name, apt_name):
        if IS_WIN:
            self.ui.warn(t("setup.pkg.windows", what=what))
            return False
        if env.IS_MAC:
            if not shutil.which("brew"):
                self.ui.warn(t("setup.pkg.no_brew", what=what))
                return False
            if not self.ui.ask(t("setup.pkg.ask_brew", what=what, name=brew_name), True):
                return False
            return self.run(["brew", "install", brew_name], label=t("setup.pkg.label", what=what), expect=120)[0] == 0
        if shutil.which("apt-get"):
            if not self.ui.ask(t("setup.pkg.ask_apt", what=what, name=apt_name), True):
                return False
            return self.run(["apt-get", "install", "-y", apt_name], label=t("setup.pkg.label", what=what), expect=120,
                            sudo="always")[0] == 0
        self.ui.warn(t("setup.pkg.no_manager", what=what, name=apt_name))
        return False

    def install_libusb(self):
        return self.pkg_install("libusb", "libusb", "libusb-1.0-0")

    def install_e2fsprogs(self):
        return self.pkg_install("e2fsprogs", "e2fsprogs", "e2fsprogs")

    def install_cxx(self):
        if IS_WIN:
            return self.install_llvm_mingw()
        if env.IS_MAC:
            if self.ui.ask(t("setup.cxx.ask_xcode"), True):
                subprocess.run(["xcode-select", "--install"])
                self.ui.notice(t("setup.cxx.after_xcode"))
            return False
        return self.pkg_install(t("setup.cxx.name"), "gcc", "g++")

    def install_llvm_mingw(self):
        """Windows: toolchain.lock에 고정한 llvm-mingw를 임시 작업 폴더의 toolchain에 받아 c++로 쓴다."""
        art = _tc.artifact("llvm-mingw")
        if art is None:
            self.ui.warn(t("setup.toolchain.unsupported", name="llvm-mingw", platform=_tc.platform_key()))
            return False
        if not _tc.is_installed("llvm-mingw"):
            if not self.ui.ask(t("setup.cxx.ask_windows", name=f"llvm-mingw {art.version}"), True):
                return False
            self.need_space(_tc.DIR, 1, t("setup.cxx.purpose"))
            archive_path = self.fetch_artifact(art)
            self.ui.say(t("setup.toolchain.extracting", name=art.name, version=art.version))
            try:
                _tc.extract(art.name, archive_path)
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                raise Abort(t("setup.toolchain.extract_failed", name=art.name, error=exc)) from exc
            archive_path.unlink(missing_ok=True)
        env.refresh()
        return env.runs("c++", "--version")

    def fetch_artifact(self, art, dest=None):
        """toolchain.lock에 고정한 파일을 받는다(SHA-256 대조). 받은 파일 경로를 돌려준다."""
        name = Path(urlparse(art.url).path).name or f"{art.name}-{art.version}"
        dest = Path(dest) if dest else _tc.DOWNLOADS / "toolchain" / name
        if dest.is_file() and sha256_of(dest) == art.sha256.lower():
            return dest
        self.download(art.url, dest,
                      sha256=art.sha256)
        return dest

    def install_toolchain(self):
        """JDK, Kotlin, platform-tools 등을 도구 폴더의 toolchain에 받는다. Python 3.12는 보통 실행기가 받지만,
        시작 화면에서 도구 폴더를 바꾸면 새 폴더에는 없으므로 여기서도 받는다."""
        names = _tc.missing() + (["python"] if not env.python312_ok() else [])
        if not names:
            return True
        arts = []
        for name in names:
            art = _tc.artifact(name)
            if art is None:
                self.ui.warn(t("setup.toolchain.unsupported", name=name, platform=_tc.platform_key()))
            else:
                arts.append(art)
        if not arts:
            return False
        listing = ", ".join(f"{a.name} {a.version}" for a in arts)
        if not self.ui.ask(t("setup.toolchain.ask", names=listing), True):
            return False
        self.need_space(_tc.DIR, 2, t("setup.toolchain.purpose"))
        for art in arts:
            archive_path = self.fetch_artifact(art)
            self.ui.say(t("setup.toolchain.extracting", name=art.name, version=art.version))
            try:
                _tc.extract(art.name, archive_path)
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                raise Abort(t("setup.toolchain.extract_failed", name=art.name, error=exc)) from exc
            archive_path.unlink(missing_ok=True)
        env.refresh()
        return not _tc.missing()

    def install_venv(self):
        if not self.ui.ask(t("setup.venv.ask"), True):
            return False
        py = env.venv_python()
        if not py.exists():
            base = env.base_python()
            if not base:
                raise Abort(t("setup.venv.no_python"))
            self.must(self.run([base, "-m", "venv", env.VENV]), t("setup.venv.create_failed"))
        return self.run([py, "-m", "pip", "install", "-r", env.REQ], label=t("setup.venv.label"), expect=180)[0] == 0

    def install_android_sdk(self):
        if not self.ui.ask(t("setup.sdk.ask", packages=", ".join(env.SDK_PACKAGES)), True):
            return False
        if not env.runs("java", "-version"):
            self.ui.warn(t("setup.sdk.need_java"))
            return False
        sdk = env.TC / "android-sdk"
        manager = sdk / "cmdline-tools" / "latest" / "bin" / ("sdkmanager" + (".bat" if IS_WIN else ""))
        if not manager.exists():
            art = _tc.artifact("cmdline-tools")
            if art is None:
                raise Abort(t("setup.sdk.unsupported"))
            zip_path = self.fetch_artifact(art)
            tmp = env.TC / ".cmdline-tools"
            # Windows는 확장 경로로 푼다. 안의 jar 경로가 길어 사용자 폴더에 따라 MAX_PATH(260자)를 넘는다.
            io = _tc.long_path
            shutil.rmtree(io(tmp), ignore_errors=True)
            if IS_WIN:
                try:
                    with zipfile.ZipFile(zip_path) as z:
                        z.extractall(io(tmp))
                except (OSError, zipfile.BadZipFile) as exc:
                    raise Abort(t("setup.sdk.unzip_failed")) from exc
            else:  # unzip은 실행 비트를 살린다.
                self.must(self.run(["unzip", "-q", zip_path, "-d", tmp]), t("setup.sdk.unzip_failed"))
            zip_path.unlink(missing_ok=True)
            manager.parent.parent.parent.mkdir(parents=True, exist_ok=True)
            io(tmp / "cmdline-tools").rename(io(manager.parent.parent))
            shutil.rmtree(io(tmp), ignore_errors=True)

        def licenses(text):
            # sdkmanager는 동의하지 않은 라이선스의 전문을 보여 주고 y/N을 묻는다.
            if re.search(r"Accept\? \(y/N\):\s*$", text):
                agreed = self.ui.ask(t("setup.sdk.license"), True)
                return "y\n" if agreed else "n\n"
            return None
        ok = self.run([manager, f"--sdk_root={sdk}", "--install", *env.SDK_PACKAGES], label=t("setup.sdk.label"),
                      expect=180, responder=licenses)[0] == 0
        for package in env.SDK_PACKAGES:  # exFAT 볼륨에서 한 단계 깊게 풀린 것을 바로잡는다.
            _tc.unnest(sdk / package.replace(";", "/"))
        return ok

    def install_winusb(self):
        """Windows: 단말의 USB 모드 네 가지에 기본 WinUSB 드라이버를 묶는다 (관리자 승인 창이 뜬다)."""
        if not IS_WIN:
            return False
        art = _tc.artifact("wdi-simple")
        if art is None:
            raise Abort(t("setup.winusb.unsupported"))
        if not self.ui.ask(t("setup.winusb.ask"), True):
            return False
        helper = self.fetch_artifact(art, _tc.home("wdi-simple") / "wdi-simple.exe")
        self.ui.notice(t("setup.winusb.uac"))
        rc, _ = self.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", SCRIPTS / "winusb.ps1",
                          "-Helper", helper, "-WorkDir", ROOT / "work" / "drivers"],
                         label=t("setup.winusb.label"), expect=120, cancellable=False)
        missing = getattr(env, "winusb_missing", lambda: [])()
        if rc or missing:
            self.ui.warn(t("setup.winusb.failed", missing=", ".join(missing) or "-"))
            return False
        return True

    def step_setup(self):
        """빠진 것이 있는데 계속하면 "skipped"를 돌려준다. 완료로 남기면 다음에 다시 점검하지 않는다."""
        if self.setup():
            return None
        self.ui.warn(t("setup.missing_left"))
        if not env.venv_ok():
            raise Abort(t("setup.need_venv"))
        if not self.ui.ask(t("setup.continue"), True):
            raise Abort(t("setup.stopped"))
        return "skipped"
