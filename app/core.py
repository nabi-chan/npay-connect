"""Npay Connect 설치 흐름. 터미널(app.cli)과 창(app.gui)이 같은 흐름을 쓴다.

의존성 설치 → 테스트 → 언락 전 백업 → 부트로더 언락 → 순정 백업 → ROM 빌드 → ROM 설치를 차례로 진행한다.
단계와, 오래 걸리거나 기기에 쓰는 하위 단계가 끝날 때마다 work/run-state.json에 체크포인트를 남긴다.
기기에 쓰는 명령의 확인 문자열은 채워 주지 않는다. 사용자가 직접 입력한 문자열을 스크립트에 넘긴다.
화면 문구는 모두 i18n 키(app/locales)로 쓴다. macOS·Linux·Windows에서 같은 코드가 돈다.
"""
import codecs
import hashlib
import json
import os
import queue
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import urlparse

from . import archive, env
from .i18n import language, t
from .ui import Abort, Cancelled, Option

ROOT = env.ROOT
STATE_PATH = ROOT / "work" / "run-state.json"
# 스크립트가 진행을 알리는 줄(app/progress.py). NPAY_PROGRESS=1일 때만 "@@npay-progress <완료> <전체> [bytes|steps]"를
# 한 줄씩 쓰고, 설치 도우미는 이 줄을 기록에 찍지 않고 작업 진행으로 바꾼다. 전체가 0이면 진행 표시를 끝낸다.
PROGRESS_MARK = "@@npay-progress "
SESSIONS = ROOT / "work" / "sessions"  # 산출물 폴더를 아직 정하지 않았을 때만 쓴다(Flow.sessions_root)
from . import toolchain as _tc  # noqa: E402  받은 큰 파일은 임시 작업 폴더의 downloads/
GSI_DIR = _tc.DOWNLOADS / "gsi"
OUT = ROOT / "out"  # 산출물 폴더를 정하기 전(테스트 등)에만 쓴다.
# 원라인 설치(NpayConnect.sh/.ps1)가 남기는 표시. 이것이 있고 .git이 없으면 설치를 마친 뒤 프로그램 폴더를 지운다.
INSTALL_MARKER = ROOT / ".npay-installed"
SCRIPTS = ROOT / "app" / "scripts"
IME_APK = _tc.DOWNLOADS / "ime" / "HeliBoard_4.2-release.apk"
IME_URL = "https://github.com/Helium314/HeliBoard/releases/download/v4.2/HeliBoard_4.2-release.apk"
KEYBOARD_LANGUAGES = SCRIPTS / "keyboard_languages.json"
# 베이스 GSI 배포판(misterztr-gsi). 버전은 빌드 옵션 --lineage로 고른다. 23.2(Android 16)는 기기 검증 전 실험판이다.
GSI_URL = "https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/{folder}/{name}.7z/download"
GSI_RELEASES = {
    "22.2": {"folder": "Android%2015", "GAPPS": "LineageOS-22.2-20260105-GAPPS-EXT4-GSI",
             "VANILLA": "LineageOS-22.2-20260105-VANILLA-EXT4-GSI"},
    "23.2": {"folder": "Android%2016", "GAPPS": "LineageOS-23.2-20260524-GAPPS-EXT4-GSI",
             "VANILLA": "LineageOS-23.2-20260524-VANILLA-EXT4-GSI"},
}
LINEAGE_DEFAULT = "22.2"
IS_WIN = os.name == "nt"
# GUI(pythonw)에서 콘솔 프로그램을 띄울 때 콘솔 창이 뜨지 않게 한다.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if IS_WIN else 0

STEP_NAMES = ["setup", "test", "dump", "unlock", "backup", "build", "install"]
# 제목은 언어가 바뀔 수 있어 키로 둔다. 화면은 step_title()·step_detail()로 읽는다.
STEPS = [(name, f"steps.{name}.title") for name in STEP_NAMES]
BROM_FILES = ["seccfg-before.bin", "stock-vbmeta_a.bin", "emmc_boot1.bin", "emmc_boot2.bin", "emmc_user_full.bin"]
STOCK_FILES = ["lpdump-a.txt", "stock-system_a.img", "device.json"]
# userdata를 뺀 언락 전 백업의 표시 파일(app/scripts/brom_unlock.py의 SKIP_MARKER)과 뒷부분 임시 파일.
SKIP_MARKER = "userdata-skipped.json"
SKIP_PARTS = [SKIP_MARKER, "emmc_user_full.bin.tail"]
WRITE_STEPS = ("unlock", "install")  # 기기에 쓰는 단계(seccfg 언락, A 슬롯 기록)
USER_BYTES = 31272730624
STOCK_SYSTEM_BYTES = 1649479680
DEFAULT_KEYBOARD = ["ko", "en"]
FALLBACK_LANGUAGES = [{"code": "ko", "name": {"ko": "한국어", "en": "Korean"}},
                      {"code": "en", "name": {"ko": "영어", "en": "English"}}]


def step_title(name):
    return t(f"steps.{name}.title")


def step_detail(name):
    return t(f"steps.{name}.detail")


def keyboard_languages():
    """HeliBoard 4.2가 지원하는 언어. app/scripts/keyboard_languages.json이 없으면 한국어·영어만."""
    try:
        rows = json.loads(KEYBOARD_LANGUAGES.read_text(encoding="utf-8"))
        rows = [r for r in rows if r.get("code")]
    except (OSError, ValueError):
        rows = []
    return rows or FALLBACK_LANGUAGES


def default_keyboard(codes):
    """기본 키보드 언어(한국어, 영어)를 목록의 코드로. 'en'이 없으면 'en-US'처럼 같은 언어의 첫 코드를 쓴다."""
    picked = []
    for want in DEFAULT_KEYBOARD:
        found = want if want in codes else next((c for c in codes if c.split("-")[0] == want), None)
        if found and found not in picked:
            picked.append(found)
    return picked


# 화면 꺼짐 시간 선택지 (build_rom --screen-timeout의 값, 화면 순서).
# 값 → 문구 키(options.screen.<키>). 키 조각은 영문자로 시작해야 해서 따로 둔다.
SCREEN_TIMEOUTS = {"default": "default", "1m": "min_1", "10m": "min_10", "15m": "min_15", "30m": "min_30",
                   "1h": "hour_1", "6h": "hour_6", "never": "never"}


def release_lineage(manifest):
    """빌드 manifest의 LineageOS 버전. --lineage가 생기기 전 빌드는 모두 22.2다."""
    return str((manifest.get("options") or {}).get("lineage") or LINEAGE_DEFAULT)


def BUILD_OPTIONS(saved=None):
    """ROM 빌드 옵션. key는 app/scripts/build_rom.py의 인자 이름(--play 등)과 같다.
    saved(지난번에 고른 값)가 있으면 그것을 기본값으로 쓴다."""
    saved = saved or {}
    lang = language()
    rows = keyboard_languages()
    codes = [r["code"] for r in rows]
    keyboard = [(r["code"], r.get("name", {}).get(lang) or r.get("name", {}).get("en") or r["code"]) for r in rows]
    keyboard_default = [c for c in saved.get("keyboard-languages", []) if c in codes] or default_keyboard(codes)

    def pick(key, values, default):
        return saved.get(key) if saved.get(key) in values else default

    return [
        Option("lineage", t("options.lineage.label"), [(v, t(f"options.lineage.v{v.replace('.', '_')}")) for v in GSI_RELEASES],
               pick("lineage", GSI_RELEASES, LINEAGE_DEFAULT), ""),
        Option("play", t("options.play.label"), [("include", t("options.play.include")),
                                                 ("exclude", t("options.play.exclude"))],
               pick("play", ("include", "exclude"), "include"), ""),
        Option("keyboard-languages", t("options.keyboard.label"), keyboard, keyboard_default, "", True),
        Option("screen-timeout", t("options.screen.label"), [(v, t(f"options.screen.{k}")) for v, k in SCREEN_TIMEOUTS.items()],
               pick("screen-timeout", SCREEN_TIMEOUTS, "never"), ""),
        Option("adb", t("options.adb.label"), [("first-boot", t("options.adb.first_boot")),
                                               ("always", t("options.adb.always")), ("off", t("options.adb.off"))],
               pick("adb", ("first-boot", "always", "off"), "off"), ""),
        Option("hw-test", t("options.hw_test.label"), [("exclude", t("options.hw_test.exclude")),
                                                       ("include", t("options.hw_test.include"))],
               pick("hw-test", ("include", "exclude"), "exclude"), ""),
        Option("system-language", t("options.system_language.label"), [("ko-KR", t("options.system_language.ko")),
                                                                       ("en-US", t("options.system_language.en"))],
               pick("system-language", ("ko-KR", "en-US"), "ko-KR"), ""),
        Option("setup", t("options.setup.label"), [("normal", t("options.setup.normal")),
                                                   ("skip", t("options.setup.skip"))],
               pick("setup", ("normal", "skip"), "normal"), ""),
    ]


def fmt_dur(seconds):
    s = max(int(seconds), 0)
    if s >= 3600:
        return t("common.duration.hours", h=s // 3600, m=s % 3600 // 60)
    if s >= 60:
        return t("common.duration.minutes", m=s // 60, s=s % 60)
    return t("common.duration.seconds", s=s)


def fmt_bytes(n):
    for unit, size in (("GB", 1 << 30), ("MB", 1 << 20), ("KB", 1 << 10)):
        if n >= size:
            return f"{n / size:.1f}{unit}"
    return f"{n}B"


def has_all(folder, names):
    return folder is not None and all((Path(folder) / n).is_file() for n in names)


def has_any(folder, names):
    return folder is not None and any((Path(folder) / n).exists() for n in names)


def quiet_run(argv, **kw):
    """짧은 조회 명령. Windows GUI에서는 콘솔 창을 띄우지 않는다."""
    return subprocess.run(argv, creationflags=NO_WINDOW, **kw)


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(4 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _toolchain():
    from . import toolchain  # env와 함께 W3이 관리한다. 늦게 불러 순환을 피한다.
    return toolchain


def default_output_dir():
    """산출물·백업 폴더의 기본값. NPAY_OUTPUT_DIR이 있으면 그것."""
    if os.environ.get("NPAY_OUTPUT_DIR"):
        return os.environ["NPAY_OUTPUT_DIR"]
    documents = Path.home() / "Documents"
    # 문서 폴더가 없으면 홈 아래에 두되, 원라인 설치 위치(~/npay-connect)와 겹치지 않는 이름을 쓴다.
    return str(documents / "npay-connect" if documents.is_dir() else Path.home() / "npay-connect-output")


def check_output_dir(path):
    """산출물·백업 폴더로 쓸 수 있는지 보고 만든다. 프로그램 폴더는 설치가 끝나면 지워지므로 그 안은 안 된다."""
    text = str(path or "").strip()
    if not text:
        raise Abort(t("flow.output.empty"))
    picked = Path(os.path.expanduser(text)).resolve()
    if picked == ROOT or ROOT in picked.parents:
        raise Abort(t("flow.output.inside_program", path=ROOT))
    try:
        picked.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise Abort(t("flow.output.cannot_create", path=picked, error=exc)) from exc
    return picked


def check_tools_dir(path):
    """도구·다운로드 폴더로 쓸 수 있는지 보고 만든다. 비우면 기본(OS 임시 폴더)이라 None을 돌려준다.
    프로그램 폴더는 설치가 끝나면 지워지므로 그 안은 안 된다."""
    text = str(path or "").strip()
    if not text or Path(os.path.expanduser(text)).resolve() == _toolchain().default_temp_root().resolve():
        return None
    picked = Path(os.path.expanduser(text)).resolve()
    if picked == ROOT or ROOT in picked.parents:
        raise Abort(t("flow.tools.inside_program", path=ROOT))
    try:
        picked.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise Abort(t("flow.output.cannot_create", path=picked, error=exc)) from exc
    return picked


def set_tools_dir(path):
    """도구·다운로드 폴더를 바꾼다(None이면 기본). 이 프로세스에서 그 폴더를 쓰는 값(도구, GSI, HeliBoard 위치)도
    함께 바꾼다. 이미 받은 도구는 옮기지 않고 1단계가 새 위치에 다시 받는다."""
    global GSI_DIR, IME_APK
    tc = _toolchain()
    tc.choose_temp_root(path)
    env.TC = tc.DIR
    GSI_DIR = tc.DOWNLOADS / "gsi"
    IME_APK = tc.DOWNLOADS / "ime" / "HeliBoard_4.2-release.apk"
    return tc.TEMP


def schedule_self_delete(root=ROOT, tools=None):
    """이 프로세스가 끝난 뒤 프로그램 폴더와 임시 작업 폴더(npay-connect/: 도구와 받은 큰 파일)를 지우는
    분리된 프로세스를 띄운다 (원라인 설치본만). 실행 중인 Python과 venv를 지우려면 프로세스가 먼저 끝나야 해서
    기다렸다가 지운다. 임시 작업 폴더는 이름이 npay-connect일 때만 지운다(NPAY_TEMP를 엉뚱한 곳으로 잡은 경우 보호).
    사용자가 시작 화면에서 고른 도구 폴더는 지우지 않는다(산출물 폴더와 같은 이름이거나 같은 곳일 수 있다)."""
    root = Path(root).resolve()
    if not (root / ".npay-installed").is_file() or (root / ".git").exists():
        return False
    if tools is None:
        tc = _toolchain()
        tools = None if (tc.CHOSEN or os.environ.get("NPAY_TEMP")) else tc.TEMP
    if tools is None:
        tools = root  # 프로그램 폴더만 지운다
    tools = Path(tools).resolve()
    targets = [root] + ([tools] if tools.name == "npay-connect" and tools != root else [])
    pid = os.getpid()
    if IS_WIN:
        removes = "; ".join(f"Remove-Item -LiteralPath '{str(p).replace(chr(39), chr(39) * 2)}' -Recurse -Force "
                            "-ErrorAction SilentlyContinue" for p in targets)
        script = f"Wait-Process -Id {pid} -ErrorAction SilentlyContinue; Start-Sleep -Seconds 1; {removes}"
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | NO_WINDOW
        subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                         cwd=os.environ.get("SystemRoot", "C:\\"), creationflags=flags,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen(["/bin/sh", "-c", 'pid=$1; shift; while kill -0 "$pid" 2>/dev/null; do sleep 1; done; rm -rf "$@"',
                          "sh", str(pid), *map(str, targets)], cwd="/", start_new_session=True,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


class State:
    """체크포인트. 값을 바꿀 때마다 파일에 바로 쓴다."""

    def __init__(self, path=STATE_PATH):
        self.path = Path(path)
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self._save()

    def delete(self, *keys):
        for key in keys:
            self.data.pop(key, None)
        self._save()

    def clear(self):
        self.data = {}
        self.path.unlink(missing_ok=True)

    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)


class Progress:
    """파일 작업의 tick(done, total) 콜백. 처음 불릴 때 진행 표시를 시작한다."""

    def __init__(self, ui, label, cancellable, after=None):
        self.ui, self.label, self.cancellable, self.after = ui, label, cancellable, after
        self.t0 = None

    def __call__(self, done, total):
        if self.t0 is None:
            if self.after:
                self.after.finish(True)
            self.t0 = time.monotonic()
            self.ui.task_start(self.label, 0, "file")
            self.ui.busy(self.cancellable)
        if self.cancellable and self.ui.cancel_requested():
            raise Cancelled()
        elapsed = time.monotonic() - self.t0
        rate = done / elapsed if elapsed > 0 else 0
        eta = (total - done) / rate if rate and elapsed >= 3 else None
        speed = f" · {fmt_bytes(rate)}/s" if elapsed >= 1 else ""  # 시작 직후의 속도는 의미가 없다.
        self.ui.task(self.label, done / total if total else None, elapsed, eta,
                     f"{fmt_bytes(done)}/{fmt_bytes(total)}{speed}")

    def finish(self, ok):
        if self.t0 is not None:
            self.ui.busy(True)
            self.ui.task_done(self.label, time.monotonic() - self.t0, ok)
            self.t0 = None
            self.after = None


class Flow:
    def __init__(self, ui, state_path=STATE_PATH):
        self.ui = ui
        self.state = State(state_path)
        self.session = self.session_unzipped = self.serial = self.release = None
        self.verified = False
        self.uninstall_pending = False
        self.password = None
        self.run_start = time.monotonic()
        os.environ["PYTHONUNBUFFERED"] = "1"  # 자식 스크립트의 출력을 바로 보여 준다.
        self.load_state()

    # ------------------------------------------------------------ 상태

    def load_state(self):
        st = self.state
        p = st.get("session")
        self.session = Path(p) if p and Path(p).is_dir() else None
        p = st.get("session_unzipped")
        self.session_unzipped = Path(p) if p and Path(p).is_dir() else None
        self.serial = st.get("serial")
        p = st.get("release")
        self.release = Path(p) if p and (Path(p) / "manifest.json").is_file() else None
        # 6단계 시절의 체크포인트: unlock 단계가 언락 전 백업까지 했다.
        if st.get("step_unlock") == "done" and st.get("step_dump") is None and st.data:
            st.data["step_dump"] = "done"

    def step_status(self, step):
        return self.state.get(f"step_{step}")

    def next_step(self):
        return self.state.get("next")

    def estimate(self, step):
        """단계의 예상 소요 시간(초). 이미 끝난 하위 단계는 빼고 계산한다."""
        st, s = self.state, self.session
        if step == "setup":
            return 120
        if step == "test":
            return 90
        if step == "dump":
            if has_all(s, BROM_FILES + ["SHA256SUMS"]):
                return 60
            if has_all(s, BROM_FILES):
                return 600
            # USER 31GB 읽기 약 80분 + probe. userdata를 빼면 약 11GB라 3분의 1쯤이다.
            return 2100 if st.get("unlock_backup_scope") == "skip_userdata" else 5400
        if step == "unlock":
            if st.get("unlock_mode") == "unlocked" or (s and (s / "seccfg-after.bin").exists()):
                return 120
            return 300
        if step == "backup":
            if st.get("backup_zip"):
                return 60
            return 900 if has_all(s, STOCK_FILES) else 1200
        if step == "build":
            return 240
        if step == "install":
            return 300 if st.get("install_flashed") else 900
        return 0

    def report_overall(self, current):
        total = left = 0
        hit = False
        index = cur = 0
        for i, step in enumerate(STEP_NAMES):
            e = self.estimate(step)
            total += e
            if step == current:
                hit, index, cur = True, i, e
            if hit:
                left += e
        fraction = (total - left) / total if total else 0
        self.ui.overall(fraction, index, time.monotonic() - self.run_start, cur, left)

    def report_steps(self, current=None, current_state="running"):
        states = {}
        for step in STEP_NAMES:
            s = self.step_status(step)
            states[step] = current_state if step == current else {"done": "done", "skipped": "skipped"}.get(s, "pending")
        self.ui.steps(states, current)

    # ------------------------------------------------------------ 명령 실행

    def sudo_prefix(self, when):
        """when="mac": macOS에서만 root로(BROM 단계의 USB 접근). when="always": 늘 root로(apt).
        터미널은 sudo가 직접 암호를 묻고, 창은 암호를 받아 sudo -S로 넘긴다. Windows는 sudo가 없다."""
        if IS_WIN or os.geteuid() == 0 or (when == "mac" and not env.IS_MAC):
            return [], None
        if self.ui.is_tty:
            if subprocess.run(["sudo", "-v"]).returncode:
                raise Abort(t("flow.sudo.failed"))
            return ["sudo"], None
        for _ in range(3):
            if self.password is None:
                self.password = self.ui.password(t("flow.sudo.prompt"))
                if self.password is None:
                    raise Abort(t("flow.sudo.required"))
            check = subprocess.run(["sudo", "-S", "-k", "-p", "", "-v"], input=self.password + "\n",
                                   text=True, capture_output=True)
            if check.returncode == 0:
                return ["sudo", "-S", "-p", ""], self.password
            self.password = None
            self.ui.warn(t("flow.sudo.wrong"))
        raise Abort(t("flow.sudo.failed"))

    def run(self, argv, label=None, expect=0, watch=None, total=0, sudo=None, cancellable=True,
            responder=None, capture=False, cwd=None, kind="command"):
        """명령을 실행하며 출력을 화면에 넘긴다. label이 있으면 진행도와 남은 시간을 계산해 알린다.
        출력은 리더 스레드가 큐로 넘긴다(Windows 파이프에는 select를 쓸 수 없다)."""
        argv = [str(a) for a in argv]
        password = None
        if sudo:
            prefix, password = self.sudo_prefix(sudo)
            argv = prefix + argv
        use_stdin = password is not None or responder is not None
        proc = subprocess.Popen(
            argv, cwd=cwd or ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            # 하위 Python 스크립트의 출력과 파일 기본 인코딩을 UTF-8로 맞춘다(한국어 Windows 기본은 cp949라
            # 출력이 깨지고, 인코딩을 안 적은 파일 읽기는 죽는다). 출력은 아래에서 UTF-8로 읽는다.
            env=dict(os.environ, NPAY_PROGRESS="1", PYTHONUTF8="1"),
            stdin=subprocess.PIPE if use_stdin else (None if self.ui.is_tty else subprocess.DEVNULL),
            start_new_session=not self.ui.is_tty and not IS_WIN,
            creationflags=0 if self.ui.is_tty else NO_WINDOW)
        if password is not None:
            proc.stdin.write((password + "\n").encode())
            proc.stdin.flush()
        if use_stdin and responder is None:
            proc.stdin.close()
        chunks = queue.Queue()

        def reader():
            try:
                while True:
                    data = proc.stdout.read1(65536)
                    if not data:
                        break
                    chunks.put(data)
            except (OSError, ValueError):  # 멈출 때 파이프가 먼저 닫힌다.
                pass
            finally:
                chunks.put(None)

        threading.Thread(target=reader, daemon=True).start()
        self.ui.busy(cancellable)
        if label:
            self.ui.task_start(label, expect, kind)
        t0 = time.monotonic()
        last = 0.0
        seen = None
        captured, pending = [], ""
        progress = {"rest": "", "done": 0, "total": 0, "unit": "bytes", "seen": None}
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        ok = False
        rc = None
        try:
            while True:
                try:
                    data = chunks.get(timeout=0.5)
                except queue.Empty:
                    data = b""
                if data is None:
                    break
                if data:
                    text = self._take_progress(progress, decoder.decode(data))
                    if text:
                        self.ui.output(text)
                    if capture:
                        captured.append(text)
                    if responder:
                        pending += text
                        reply = responder(pending)
                        if reply is not None:
                            proc.stdin.write(reply.encode())
                            proc.stdin.flush()
                            pending = ""
                now = time.monotonic()
                if label and now - last >= 1:
                    last = now
                    if progress["total"]:
                        self._tick_progress(label, t0, progress)
                    else:
                        seen = self._tick(label, t0, expect, watch, total, seen, kind)
                if cancellable and self.ui.cancel_requested():
                    self._stop(proc)
                    raise Cancelled()
            rc = proc.wait()
            ok = rc == 0
        except BaseException:
            self._stop(proc)
            raise
        finally:
            for stream in (proc.stdout, proc.stdin):
                if stream and not stream.closed:
                    try:
                        stream.close()
                    except OSError:  # 이미 끝난 자식의 stdin
                        pass
            self.ui.busy(True)
            if label:
                self.ui.task_done(label, time.monotonic() - t0, ok)
        return rc, "".join(captured)

    @staticmethod
    def _take_progress(progress, text):
        """명령 출력에서 진행 줄을 걸러 progress에 담고, 나머지 글자를 돌려준다. 줄이 덜 왔으면 진행 줄일 수 있는
        끝부분만 다음 조각까지 들고 있는다(mtkclient의 \r 진행 표시처럼 줄바꿈 없는 출력은 바로 보낸다)."""
        lines = (progress["rest"] + text).split("\n")
        last = lines.pop()
        shown = []
        for line in lines:
            if line.startswith(PROGRESS_MARK):
                fields = line[len(PROGRESS_MARK):].split()
                try:
                    done, total = int(fields[0]), int(fields[1])
                    unit = fields[2] if len(fields) > 2 else "bytes"
                    if len(fields) > 3 or unit not in ("bytes", "steps"):
                        raise ValueError(unit)
                except (ValueError, IndexError):
                    shown.append(line + "\n")
                    continue
                if unit != progress["unit"] or not total:
                    progress["seen"] = None  # 새 진행이면 속도를 처음부터 잰다
                progress["done"], progress["total"], progress["unit"] = done, total, unit
            else:
                shown.append(line + "\n")
        if last and PROGRESS_MARK.startswith(last[:len(PROGRESS_MARK)]):
            progress["rest"] = last
        else:
            progress["rest"] = ""
            shown.append(last)
        return "".join(shown)

    def _tick_progress(self, label, t0, progress):
        """스크립트가 알린 진행(완료/전체 바이트)으로 작업 진행률, 속도, 남은 시간을 알린다."""
        now = time.monotonic()
        done, total = progress["done"], progress["total"]
        if progress["seen"] is None:
            progress["seen"] = (now - 1, done)
        since, start = progress["seen"]
        rate = (done - start) / max(now - since, 1)
        eta = (total - done) / rate if rate > 0 else None
        if progress["unit"] == "steps":
            detail = f"{done}/{total}"
        else:
            speed = f" · {fmt_bytes(rate)}/s" if rate > 0 else ""
            detail = f"{fmt_bytes(done)}/{fmt_bytes(total)}{speed}"
        self.ui.task(label, min(done / total, 1.0), now - t0, eta, detail)

    def _tick(self, label, t0, expect, watch, total, seen, kind="command"):
        now = time.monotonic()
        elapsed = now - t0
        if callable(total):  # 읽을 양을 명령이 시작한 뒤에야 알 때
            total = total()
        size = Path(watch).stat().st_size if watch and Path(watch).exists() else 0
        if kind == "download":
            # 다운로드는 속도와 남은 시간만 보여 준다(파일 이름은 라벨). 크기를 모르면 속도만.
            seen = seen or (now - 1 if size else None)
            rate = size / max(now - seen, 1) if seen else 0
            eta = (total - size) / rate if rate and total else None
            fraction = min(size / total, 1.0) if total else None
            self.ui.task(label, fraction, elapsed, eta, f"{fmt_bytes(rate)}/s" if rate else "")
            return seen
        if size and total:
            seen = seen or now - 1
            rate = size / max(now - seen, 1)
            eta = (total - size) / rate if rate else None
            detail = f"{Path(watch).name} {fmt_bytes(size)}/{fmt_bytes(total)}"
            self.ui.task(label, min(size / total, 1.0), elapsed, eta, detail)
        else:
            eta = expect - elapsed if expect else None
            detail = "" if eta is None or eta > 0 else t("flow.task.overdue", expect=fmt_dur(expect))
            self.ui.task(label, None, elapsed, eta if eta and eta > 0 else None, detail)
        return seen

    @staticmethod
    def _stop(proc):
        """자식을 멈춘다. posix는 SIGINT → SIGTERM → SIGKILL, Windows는 terminate → kill."""
        if proc.poll() is not None:
            return
        if IS_WIN:
            steps = [proc.terminate, proc.kill]
        else:
            steps = [lambda: proc.send_signal(signal.SIGINT), lambda: proc.send_signal(signal.SIGTERM), proc.kill]
        for stop in steps:
            try:
                stop()
                proc.wait(5)
                return
            except subprocess.TimeoutExpired:
                continue
            except OSError:
                return

    def script(self, name, *args, **kw):
        return self.run([sys.executable, SCRIPTS / f"{name}.py", *args], **kw)

    def must(self, result, message):
        rc = result[0] if isinstance(result, tuple) else result
        if rc:
            raise Abort(message)
        return result

    def file_task(self, label, func, *args, cancellable=True):
        """archive의 파일 작업을 진행도와 함께 실행한다."""
        progress = Progress(self.ui, label, cancellable)
        ok = False
        try:
            result = func(*args, progress)
            ok = True
            return result
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            raise Abort(str(exc)) from exc
        finally:
            progress.finish(ok)

    def need_space(self, path, gb, purpose):
        p = Path(path)
        while not p.exists():
            p = p.parent
        free = shutil.disk_usage(p).free // (1 << 30)
        if free >= gb:
            return
        self.ui.warn(t("flow.space.low", purpose=purpose, need=gb, free=free))
        if not self.ui.ask(t("flow.space.ask"), False):
            raise Abort(t("flow.space.abort"))

    def download(self, url, dest, sha256=None):
        """curl로 받는다. 끊기면 .part에서 이어 받고, 받은 크기로 진행도·속도·남은 시간을 계산한다.
        진행 표시의 라벨은 받는 파일 이름이다. sha256이 있으면 받은 뒤 대조하고, 다르면 지우고 멈춘다."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        _tc.remember_temp_root()
        head = quiet_run(["curl", "-sIL", url], capture_output=True, text=True).stdout
        sizes = re.findall(r"(?im)^content-length:\s*(\d+)", head)
        total = int(sizes[-1]) if sizes else 0
        part = dest.with_name(dest.name + ".part")
        self.must(self.run(["curl", "-fL", "--retry", "3", "-C", "-", "-sS", "-o", part, url], label=dest.name,
                           expect=120, watch=part, total=total, kind="download"), t("flow.download.failed", url=url))
        if sha256:
            actual = sha256_of(part)
            if actual != sha256.lower():
                part.unlink(missing_ok=True)
                raise Abort(t("flow.download.hash_mismatch", name=dest.name, expected=sha256, actual=actual))
        part.replace(dest)

    def confirm_write(self, expected, detail):
        """기기에 쓰기 전 경고 확인(예/아니요). 예면 스크립트의 --confirm에 넘길 문자열을 돌려준다."""
        if not self.ui.ask(t("flow.write.confirm", detail=detail), False, danger=True):
            raise Abort(t("flow.write.declined"))
        return expected

    # ------------------------------------------------------------ 흐름

    def plan_start(self, mode, start=None):
        """mode: resume·next(체크포인트의 다음 단계), restart, from. 시작할 단계를 돌려준다. 다 끝난 흐름이면 None."""
        if mode == "restart":
            self.state.clear()
            self.load_state()
            return "setup"
        if mode == "from":
            if start not in STEP_NAMES:
                raise Abort(t("flow.unknown_step", step=start))
            return start
        nxt = self.next_step()
        if nxt == "finished":
            return None
        # 6단계 시절에 unlock에서 멈췄다면 그 안의 백업부터다. dump가 끝난 파일을 알아보고 넘어간다.
        if nxt == "unlock" and self.step_status("dump") is None:
            return "dump"
        return nxt if nxt in STEP_NAMES else "setup"

    @staticmethod
    def default_output_dir():
        return default_output_dir()

    def ask_output_dir(self):
        """산출물(빌드)과 백업 zip을 둘 폴더. 프로그램 폴더는 설치가 끝나면 지워지므로 그 밖이어야 한다."""
        current = self.state.get("output_dir")
        if current:
            return Path(current)
        while True:
            default = os.environ.get("NPAY_OUTPUT_DIR") or self.default_output_dir()
            try:
                picked = check_output_dir(self.ui.ask_path(t("flow.output.ask"), default, "dir"))
            except Abort as exc:
                self.ui.warn(str(exc))
                continue
            self.state.set("output_dir", str(picked))
            return picked

    def out_root(self):
        """ROM 빌드를 두는 폴더."""
        out = self.state.get("output_dir")
        return Path(out) / "builds" if out else OUT

    def run_flow(self, start, single=False):
        """start 단계부터 진행한다. single이면 그 단계 하나만 하고 체크포인트의 다음을 그다음 단계로 옮긴다
        (창의 '다음' 버튼). 단계마다 진행할지 묻는 질문은 끝까지 이어 갈 때(터미널)만 한다."""
        self.run_start = time.monotonic()
        self.ask_output_dir()
        started = False
        for index, step in enumerate(STEP_NAMES):
            if step == start:
                started = True
            if not started:
                continue
            self.state.set("next", step)
            self.report_steps(step)
            self.ui.heading(t("flow.heading", index=index + 1, total=len(STEP_NAMES), title=step_title(step),
                              detail=step_detail(step)))
            self.report_overall(step)
            if not single and not self.ui.ask(t("flow.step.ask"), True):
                self.state.set(f"step_{step}", "skipped")
                continue
            try:
                result = getattr(self, f"step_{step}")()
            except (Abort, Cancelled):
                self.report_steps(step, "failed")
                raise
            self.state.set(f"step_{step}", "skipped" if result == "skipped" else "done")
            if single and index + 1 < len(STEP_NAMES):
                following = STEP_NAMES[index + 1]
                self.state.set("next", following)
                self.report_steps()
                self.report_overall(following)
                return
        self.state.set("next", "finished")
        self.state.set("finished_at", time.strftime("%Y-%m-%d %H:%M"))
        self.report_steps()
        self.ui.overall(1.0, len(STEP_NAMES) - 1, time.monotonic() - self.run_start, 0, 0)
        self.cleanup()
        parts = [t("flow.finished", elapsed=fmt_dur(time.monotonic() - self.run_start))]
        if self.release:
            parts.append(t("flow.finished.release", release=self.rel(self.release)))
        if self.serial:
            parts.append(t("flow.finished.device", serial=self.serial))
        self.ui.say(" · ".join(parts))
        self.plan_uninstall()

    def plan_uninstall(self):
        """원라인 설치본이면 창이나 터미널이 끝난 뒤 프로그램 폴더를 지우도록 표시한다.
        세션 폴더의 기본값은 산출물 폴더 아래지만 사용자가 프로그램 폴더 안을 고를 수도 있으므로,
        산출물 폴더에 백업 zip이 있을 때만 지운다."""
        if not INSTALL_MARKER.is_file() or (ROOT / ".git").exists():
            return
        z = self.state.get("backup_zip")
        if not (z and Path(z).is_file() and ROOT not in Path(z).resolve().parents):
            self.ui.warn(t("flow.uninstall.no_zip", path=ROOT))
            return
        self.uninstall_pending = True
        self.ui.notice(t("flow.uninstall.notice", path=ROOT, output=self.state.get("output_dir")))

    @staticmethod
    def rel(path):
        try:
            return str(Path(path).relative_to(ROOT))
        except ValueError:
            return str(path)

    # ------------------------------------------------------------ 1. 의존성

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
        tc = _toolchain()
        art = tc.artifact("llvm-mingw")
        if art is None:
            self.ui.warn(t("setup.toolchain.unsupported", name="llvm-mingw", platform=tc.platform_key()))
            return False
        if not tc.is_installed("llvm-mingw"):
            if not self.ui.ask(t("setup.cxx.ask_windows", name=f"llvm-mingw {art.version}"), True):
                return False
            self.need_space(tc.DIR, 1, t("setup.cxx.purpose"))
            archive_path = self.fetch_artifact(art)
            self.ui.say(t("setup.toolchain.extracting", name=art.name, version=art.version))
            try:
                tc.extract(art.name, archive_path)
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                raise Abort(t("setup.toolchain.extract_failed", name=art.name, error=exc)) from exc
            archive_path.unlink(missing_ok=True)
        env.refresh()
        return env.runs("c++", "--version")

    def fetch_artifact(self, art, dest=None):
        """toolchain.lock에 고정한 파일을 받는다(SHA-256 대조). 받은 파일 경로를 돌려준다."""
        tc = _toolchain()
        name = Path(urlparse(art.url).path).name or f"{art.name}-{art.version}"
        dest = Path(dest) if dest else tc.DOWNLOADS / "toolchain" / name
        if dest.is_file() and sha256_of(dest) == art.sha256.lower():
            return dest
        self.download(art.url, dest,
                      sha256=art.sha256)
        return dest

    def install_toolchain(self):
        """JDK, Kotlin, platform-tools 등을 도구 폴더의 toolchain에 받는다. Python 3.12는 보통 실행기가 받지만,
        시작 화면에서 도구 폴더를 바꾸면 새 폴더에는 없으므로 여기서도 받는다."""
        tc = _toolchain()
        names = tc.missing() + (["python"] if not env.python312_ok() else [])
        if not names:
            return True
        arts = []
        for name in names:
            art = tc.artifact(name)
            if art is None:
                self.ui.warn(t("setup.toolchain.unsupported", name=name, platform=tc.platform_key()))
            else:
                arts.append(art)
        if not arts:
            return False
        listing = ", ".join(f"{a.name} {a.version}" for a in arts)
        if not self.ui.ask(t("setup.toolchain.ask", names=listing), True):
            return False
        self.need_space(tc.DIR, 2, t("setup.toolchain.purpose"))
        for art in arts:
            archive_path = self.fetch_artifact(art)
            self.ui.say(t("setup.toolchain.extracting", name=art.name, version=art.version))
            try:
                tc.extract(art.name, archive_path)
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                raise Abort(t("setup.toolchain.extract_failed", name=art.name, error=exc)) from exc
            archive_path.unlink(missing_ok=True)
        env.refresh()
        return not tc.missing()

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
            art = _toolchain().artifact("cmdline-tools")
            if art is None:
                raise Abort(t("setup.sdk.unsupported"))
            zip_path = self.fetch_artifact(art)
            tmp = env.TC / ".cmdline-tools"
            # Windows는 확장 경로로 푼다. 안의 jar 경로가 길어 사용자 폴더에 따라 MAX_PATH(260자)를 넘는다.
            io = _toolchain().long_path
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
            _toolchain().unnest(sdk / package.replace(";", "/"))
        return ok

    def install_winusb(self):
        """Windows: 단말의 USB 모드 네 가지에 기본 WinUSB 드라이버를 묶는다 (관리자 승인 창이 뜬다)."""
        if not IS_WIN:
            return False
        tc = _toolchain()
        art = tc.artifact("wdi-simple")
        if art is None:
            raise Abort(t("setup.winusb.unsupported"))
        if not self.ui.ask(t("setup.winusb.ask"), True):
            return False
        helper = self.fetch_artifact(art, tc.home("wdi-simple") / "wdi-simple.exe")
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

    # ------------------------------------------------------------ 2. 테스트

    def tests(self):
        env.refresh()
        tc = env.find_toolchain()
        failed = False
        self.ui.say(t("test.section.python"))
        failed |= self.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                           label=t("test.label.python"), expect=10)[0] != 0
        self.ui.say(t("test.section.cxx"))
        if env.runs("c++", "--version"):
            exe = ROOT / "work" / ("protocol-test" + (".exe" if IS_WIN else ""))
            exe.parent.mkdir(parents=True, exist_ok=True)
            rc = self.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                           "tests/protocol_test.cpp", "-o", exe], label=t("test.label.cxx"), expect=20)[0]
            failed |= rc != 0 or self.run([exe])[0] != 0
            exe.unlink(missing_ok=True)
        else:
            self.ui.say(t("test.skip.cxx"))
        self.ui.say(t("test.section.kotlin"))
        if tc.kotlinc and tc.jar and env.runs("java", "-version"):
            jar = ROOT / "work" / "sdk-test.jar"
            rc, out = self.run([tc.kotlinc, "-classpath", tc.jar, "sdk/src/main/kotlin", "tests/SdkTest.kt",
                                "-include-runtime", "-d", jar], label=t("test.label.kotlin"), expect=40)
            failed |= rc != 0 or self.run(["java", "-cp", f"{jar}{os.pathsep}{tc.jar}", "kr.npay.connect.SdkTestKt"])[0] != 0
            jar.unlink(missing_ok=True)
        else:
            self.ui.say(t("test.skip.kotlin"))
        self.ui.say(t("test.result.ok") if not failed else t("test.result.failed"))
        return not failed

    def step_test(self):
        if not self.tests() and not self.ui.ask(t("test.failed.ask"), False):
            raise Abort(t("test.failed.abort"))

    # ------------------------------------------------------------ 세션과 기기

    def sessions_root(self):
        """세션 폴더(언락 전 백업, 로그, 순정 복구 파일)를 두는 곳. 산출물 폴더의 sessions/이고, 정하기 전이면 work/sessions다.
        프로그램 폴더 밖이라 원라인 설치본이 끝나고 프로그램 폴더를 지워도 남는다."""
        out = self.state.get("output_dir")
        return Path(out) / "sessions" if out else SESSIONS

    def pick_session(self):
        if self.session:
            return
        default = os.environ.get("NPAY_SESSION") or ""
        z = self.state.get("backup_zip")
        if not default and z and Path(z).is_file():
            default = z
        default = default or str(self.sessions_root() / time.strftime("npay-%Y%m%d-%H%M%S"))
        self.ui.say(t("session_pick.explain"))
        picked = Path(os.path.expanduser(self.ui.ask_path(t("session_pick.question"), default, "dir_or_zip"))).resolve()
        if picked.suffix == ".zip":
            if not picked.is_file():
                raise Abort(t("session_pick.no_zip", path=picked))
            self.unzip_session(picked)
        else:
            picked.mkdir(parents=True, exist_ok=True)
            self.session = picked
        self.state.set("session", str(self.session))
        self.ui.say(t("session_pick.chosen", path=self.session))

    def unzip_session(self, zip_path):
        root = self.sessions_root()
        dest = root / zip_path.stem
        if dest.is_dir():
            self.session = archive.find_session(dest)
        else:
            self.ui.say(t("session_pick.unzip.explain", dest=dest))
            self.need_space(root, 34, t("session_pick.unzip.purpose"))
            if not self.ui.ask(t("session_pick.unzip.ask"), True):
                raise Abort(t("session_pick.unzip.abort"))
            root.mkdir(parents=True, exist_ok=True)
            self.session = self.file_task(t("session_pick.unzip.label"), archive.unzip, zip_path, dest)
        self.session_unzipped = dest
        self.state.set("session_unzipped", str(dest))
        self.state.set("session_zip", str(zip_path))

    def device_serial(self):
        p = self.session / "device.json" if self.session else None
        return json.loads(p.read_text(encoding="utf-8"))["serial"] if p and p.is_file() else None

    def ensure_bootloader(self):
        """기기를 bootloader fastboot로 들이고 시리얼을 정한다."""
        if not env.runs("fastboot", "--version"):
            raise Abort(t("session_pick.no_fastboot"))
        self.ui.notice(t("session_pick.fastboot.notice"))
        while self.script("enter_fastboot", label=t("session_pick.fastboot.label"), expect=90)[0]:
            if not self.ui.ask(t("session_pick.fastboot.retry"), True):
                raise Abort(t("session_pick.fastboot.failed"))
        rows = [r.split() for r in quiet_run(["fastboot", "devices"], capture_output=True, text=True)
                .stdout.splitlines() if r.strip()]
        if len(rows) != 1:
            raise Abort(t("session_pick.fastboot.not_one", rows=rows))
        found = rows[0][0]
        recorded = self.device_serial()
        if recorded and recorded != found:
            raise Abort(t("session_pick.serial.session_mismatch", found=found, recorded=recorded))
        if not self.serial:
            if not self.ui.ask(t("session_pick.serial.confirm", serial=found), True):
                raise Abort(t("session_pick.serial.unconfirmed"))
            self.serial = found
            self.state.set("serial", found)
        elif self.serial != found:
            raise Abort(t("session_pick.serial.checkpoint_mismatch", saved=self.serial, found=found))

    def probe_device(self):
        _, out = self.must(self.script("install_rom", "probe", "--serial", self.serial, capture=True),
                           t("session_pick.probe_failed"))
        return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)

    def write_sums(self):
        if (self.session / "SHA256SUMS").exists():
            return
        self.ui.say(t("dump.sums.explain"))
        names = BROM_FILES + ([SKIP_MARKER] if (self.session / SKIP_MARKER).is_file() else [])
        self.file_task(t("dump.sums.label"), archive.write_sums, self.session, names)

    # ------------------------------------------------------------ 3. 언락 전 백업

    def ask_backup_scope(self):
        """언락 전 백업 범위. 전체(기본) 또는 userdata 제외. 고른 값은 체크포인트에 남겨 다음 질문의 기본값으로 쓴다."""
        scopes = ["full", "skip_userdata"]
        saved = self.state.get("unlock_backup_scope")
        self.ui.say(t("dump.scope.explain"))
        if not archive.supports_sparse(self.session):
            self.ui.warn(t("dump.scope.no_sparse", path=self.session))
        choice = self.ui.choose(t("dump.scope.question"), [t("dump.scope.full"), t("dump.scope.skip_userdata")],
                                scopes.index(saved) if saved in scopes else 0)
        self.state.set("unlock_backup_scope", scopes[choice])
        return scopes[choice] == "skip_userdata"

    def step_dump(self):
        self.pick_session()
        s = self.session
        if self.state.get("unlock_backup") == "started" and not has_all(s, BROM_FILES + ["SHA256SUMS"]):
            # 백업은 이어 받을 수 없다. 아직 언락 전이므로 지우고 다시 읽어도 잃는 것이 없다.
            left = [f"{n} ({fmt_bytes((s / n).stat().st_size)})" for n in BROM_FILES if (s / n).exists()]
            self.ui.warn(t("dump.partial.warn", files=", ".join(left)))
            if not self.ui.ask(t("dump.partial.ask"), True):
                raise Abort(t("dump.partial.abort"))
            for n in BROM_FILES + SKIP_PARTS:
                (s / n).unlink(missing_ok=True)

        if has_all(s, BROM_FILES):
            self.ui.say(t("dump.exists"))
            self.must(self.script("brom_unlock", "check", "--session", s), t("dump.check_failed"))
        else:
            if has_any(s, BROM_FILES):
                raise Abort(t("dump.some_files", path=s))
            if self.state.get("unlock_probe"):
                self.ui.say(t("dump.probe.done_before"))
            else:
                self.ui.say(t("dump.probe.explain"))
                self.ui.notice(t("dump.probe.notice"))
                while self.script("brom_unlock", "probe", "--session", s, label=t("dump.probe.label"), expect=90,
                                  sudo="mac")[0]:
                    self.ui.notice(t("dump.probe.retry_notice"))
                    if not self.ui.ask(t("dump.probe.retry"), True):
                        raise Abort(t("dump.probe.failed"))
                self.state.set("unlock_probe", True)
            skip = self.ask_backup_scope()
            self.ui.say(t("dump.skip_backup.explain" if skip else "dump.backup.explain"))
            self.ui.notice(t("dump.skip_backup.notice" if skip else "dump.backup.notice"))
            self.need_space(s, 32, t("dump.backup.purpose"))
            if not self.ui.ask(t("dump.backup.ask"), True):
                raise Abort(t("dump.backup.declined"))
            self.state.set("unlock_backup", "started")
            marker = s / SKIP_MARKER

            def total():
                # userdata를 빼면 brom_unlock이 GPT를 읽고 쓴 표시 파일의 오프셋까지가 앞부분이다.
                # 희소 파일이 안 되는 디스크는 그 뒤 0 채우기까지 파일이 USER 전체 크기로 자라므로 끝을 USER 전체로 둔다.
                try:
                    skipped = json.loads(marker.read_text(encoding="utf-8"))
                    return skipped["offset"] if skipped.get("sparse", True) else USER_BYTES
                except (OSError, ValueError, KeyError):
                    return USER_BYTES
            self.must(self.script("brom_unlock", "backup", "--session", s, *(["--skip-userdata"] if skip else []),
                                  label=t("dump.backup.label"), expect=1800 if skip else 5100,
                                  watch=s / "emmc_user_full.bin", total=total if skip else USER_BYTES, sudo="mac"),
                      t("dump.backup.failed"))
        self.write_sums()
        self.state.set("unlock_backup", "done")

    # ------------------------------------------------------------ 4. 언락

    def confirm_unlocked(self):
        self.ui.say(t("unlock.confirm.explain"))
        self.ensure_bootloader()
        values = self.probe_device()
        if values.get("unlocked") != "yes" or values.get("secure") != "no":
            raise Abort(t("unlock.confirm.failed"))
        self.ui.say(t("unlock.confirm.ok"))
        self.state.set("unlock_confirmed", True)

    def step_unlock(self):
        self.pick_session()
        s = self.session
        if (s / "seccfg-after.bin").exists():
            self.ui.say(t("unlock.recorded"))
            self.must(self.script("brom_unlock", "check", "--session", s), t("unlock.recorded.check_failed"))
            if not self.state.get("unlock_confirmed"):
                self.confirm_unlocked()
            return
        mode = self.state.get("unlock_mode")
        if mode:
            self.ui.say(t("unlock.mode.saved", mode=t(f"unlock.mode.{mode}")))
        else:
            choice = self.ui.choose(t("unlock.mode.question"), [
                t("unlock.choice.locked"), t("unlock.choice.unlocked"), t("unlock.choice.unknown")])
            if choice == 2:
                self.ensure_bootloader()
                value = self.probe_device().get("unlocked")
                if value not in ("yes", "no"):
                    raise Abort(t("unlock.mode.read_failed"))
                mode = "unlocked" if value == "yes" else "locked"
            else:
                mode = "locked" if choice == 0 else "unlocked"
            self.state.set("unlock_mode", mode)
        if mode == "unlocked":
            self.ui.say(t("unlock.already"))
            return
        if not has_all(s, BROM_FILES + ["SHA256SUMS"]):
            raise Abort(t("unlock.need_dump"))
        self.ui.say(t("unlock.write.explain"))
        typed = self.confirm_write("UNLOCK-SECCFG", t("unlock.write.detail"))
        self.ui.notice(t("unlock.write.notice"))
        self.must(self.script("brom_unlock", "unlock", "--session", s, "--confirm", typed, label=t("unlock.write.label"),
                              expect=90, sudo="mac", cancellable=False), t("unlock.write.failed"))
        self.confirm_unlocked()

    # ------------------------------------------------------------ 5. 순정 백업

    def archive_backup(self, fresh):
        z = self.state.get("backup_zip")
        if z and Path(z).is_file():
            self.ui.say(t("backup.zip.existing", path=z))
            return
        self.serial = self.serial or self.device_serial()
        if not self.serial:
            raise Abort(t("backup.no_serial"))
        default = True
        if self.session_unzipped and not fresh:
            self.ui.say(t("backup.zip.from_zip", zip=self.state.get("session_zip")))
            default = False
        if not self.ui.ask(t("backup.zip.ask", serial=self.serial), default):
            return
        folder = self.ask_output_dir() / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"npay-connect-{self.serial}.zip"
        if dest.exists():
            self.ui.say(t("backup.zip.already", path=dest))
        else:
            self.need_space(folder, 6, t("backup.zip.purpose"))
            self.ui.say(t("backup.zip.verify_explain"))
            packing = Progress(self.ui, t("backup.zip.packing"), True)
            checking = Progress(self.ui, t("backup.zip.checking"), True, after=packing)
            ok = False
            try:
                archive.make_zip(self.session, dest, packing, checking)
                ok = True
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                raise Abort(str(exc)) from exc
            finally:
                packing.finish(ok)
                checking.finish(ok)
        self.state.set("backup_zip", str(dest))
        self.ui.say(t("backup.zip.done", path=dest))

    def step_backup(self):
        self.pick_session()
        s = self.session
        if not has_all(s, BROM_FILES):
            raise Abort(t("backup.need_dump"))
        self.serial = self.serial or self.device_serial()
        if has_all(s, STOCK_FILES):
            self.ui.say(t("backup.stock.exists"))
            self.archive_backup(fresh=False)
            return
        if has_any(s, STOCK_FILES):
            raise Abort(t("backup.stock.some", path=s))
        if not (s / "SHA256SUMS").exists():
            self.ui.say(t("backup.sums.missing"))
            if not self.ui.ask(t("backup.sums.ask"), False):
                raise Abort(t("backup.sums.abort"))
            self.write_sums()
        if not self.serial:
            self.ui.say(t("backup.serial.read"))
            self.ensure_bootloader()
        self.need_space(s, 2, "stock-system_a.img")
        self.must(self.script("stock_backup", "--session", s, "--serial", self.serial, label=t("backup.stock.label"),
                              expect=240, watch=s / "stock-system_a.img", total=STOCK_SYSTEM_BYTES),
                  t("backup.stock.failed"))
        self.archive_backup(fresh=True)

    # ------------------------------------------------------------ 6. 빌드

    @staticmethod
    def release_label(path, manifest, when):
        """빌드 목록의 한 줄: 이름(폴더), 판, ADB, 점검 앱, 만든 시각."""
        options = manifest.get("options") or {}
        variant = ("GAPPS" if str(manifest.get("variant", "vanilla")).startswith("gapps") else "VANILLA") + \
            " " + release_lineage(manifest)
        adb = options.get("adb", "always")  # 옵션이 생기기 전 빌드는 ADB를 늘 켰다
        extras = [t(f"build.release_adb.{adb.replace('-', '_')}")] if adb in ("off", "first-boot", "always") else []
        if manifest.get("hw_test") or options.get("hw_test") == "include":
            extras.append(t("build.release.hw_test"))
        return t("build.release.row", name=Path(path).name, variant=variant, extras=", ".join(extras), when=when)

    def pick_release(self, ask=False):
        """설치에 쓸 빌드를 고른다. 하나뿐이면 그것을 쓰고, 여럿이면 묻는다(기본값은 마지막으로 쓴 빌드).
        ask가 아니고 이미 정한 빌드가 있으면 묻지 않는다."""
        rows = archive.releases(self.out_root())
        if not rows:
            return False
        paths = [p for p, _, _ in rows]
        current = next((p for p in paths if self.release and p.resolve() == Path(self.release).resolve()), None)
        if current and not ask:
            return True
        if len(rows) == 1:
            self.release = paths[0]
            self.ui.say(t("build.release.only", release=self.release_label(*rows[0])))
        else:
            default = paths.index(current) if current else 0
            choice = self.ui.choose(t("build.release.choose"), [self.release_label(*r) for r in rows], default)
            self.release = paths[choice]
        self.state.set("release", str(self.release))
        return True

    def ask_build_name(self, play, lineage=LINEAGE_DEFAULT):
        """빌드 폴더 이름(목록에 보이는 제목). 영문·숫자·. _ -만 받는다(경로에 한글이 있으면 일부 도구가 파일을 못 찾는다).
        이미 있는 이름은 다시 묻는다. 기본 버전(22.2)이 아니면 기본 이름에 버전을 붙인다."""
        base = ("npay-gapps" if play == "include" else "npay-vanilla") + ("" if lineage == LINEAGE_DEFAULT else f"-{lineage}")
        default = base if not (self.out_root() / base).exists() else base + time.strftime("-%Y%m%d-%H%M")
        while True:
            name = self.ui.ask_value(t("build.name.ask"), default).strip()
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", name):
                self.ui.warn(t("build.name.invalid", name=name))
                continue
            if (self.out_root() / name).exists():
                self.ui.warn(t("build.name.exists", name=name))
                default = base + time.strftime("-%Y%m%d-%H%M")
                continue
            return name

    def pick_base(self, play="include", lineage=LINEAGE_DEFAULT):
        """빌드에 넣을 베이스 GSI 이미지와, 7z에서 꺼냈다면 지울 파일을 돌려준다.
        Play 선택(GAPPS/VANILLA)이나 LineageOS 버전과 맞지 않는 배포판은 목록에서 뺀다. 이름으로 모르는 이미지는 그대로 보여 준다."""
        wanted, other = ("GAPPS", "VANILLA") if play == "include" else ("VANILLA", "GAPPS")
        others = [v for v in GSI_RELEASES if v != lineage]

        def fits(path):
            name = path.name.upper()
            return other not in name and not any(name.startswith(f"LINEAGEOS-{v}-") for v in others)

        entries = []
        for f in sorted(GSI_DIR.glob("*.img")):
            if fits(f):
                entries.append(("img", f, self.rel(f)))
        for f in sorted(GSI_DIR.glob("*.7z")):
            if fits(f) and not f.with_suffix(".img").exists():
                entries.append(("7z", f, t("build.base.archive", path=self.rel(f))))
        entries += [("dl", wanted, t(f"build.base_download.{wanted.lower()}", version=lineage)),
                    ("path", None, t("build.base.other"))]
        kind, value, _ = entries[self.ui.choose(t("build.base.question"), [e[2] for e in entries], 0)]
        if kind == "img":
            return value, None
        if kind == "path":
            base = Path(os.path.expanduser(self.ui.ask_path(t("build.base.file"), "", "file"))).resolve()
            if not base.is_file():
                raise Abort(t("build.base.missing", path=base))
            return base, None
        if kind == "dl":
            self.need_space(GSI_DIR, 5, t("build.base_download.purpose"))
            release = GSI_RELEASES[lineage]
            name = release[value]
            value = GSI_DIR / f"{name}.7z"
            self.download(GSI_URL.format(folder=release["folder"], name=name), value)
        self.need_space(GSI_DIR, 4, t("build.base_extract.purpose"))
        image = self.file_task(t("build.base_extract.label"), archive.extract_7z, value, GSI_DIR, cancellable=False)
        return image, image

    def ask_build_options(self):
        """빌드 옵션을 한 번에 묻고 체크포인트에 남긴다. 키보드 언어는 목록 순서(한국어 먼저)로 정리한다."""
        saved = self.state.get("build_options") or {}
        while True:
            fields = BUILD_OPTIONS(saved)
            chosen = self.ui.options(t("options.title"), fields)
            # ADB를 계속 켜 두면 같은 네트워크의 누구나 root 셸을 얻는다. 한 번 더 확인하고, 거절하면 다시 고르게 한다.
            if chosen.get("adb") != "always" or self.ui.ask(t("options.adb.always_warning"), False, danger=True):
                break
            saved = dict(chosen, adb="off")
        order = [v for v, _ in next(f for f in fields if f.key == "keyboard-languages").choices]
        langs = chosen.get("keyboard-languages") or []
        chosen["keyboard-languages"] = [c for c in order if c in langs]
        self.state.set("build_options", chosen)
        return chosen

    def step_build(self):
        rows = archive.releases(self.out_root())
        if rows:
            self.ui.say(t("build.existing", releases="; ".join(self.release_label(*r) for r in rows)))
            if not self.ui.ask(t("build.rebuild.ask"), False):
                self.pick_release(ask=True)
                return
        env.refresh()
        tc = env.find_toolchain()
        check_fs = not IS_WIN  # Windows는 e2fsck 없이 ext4img의 자체 검사만 한다.
        if not all(tc) or not env.runs("java", "-version") or (check_fs and not env.runs("e2fsck", "-V")):
            self.ui.warn(t("build.tools_missing"))
            if not self.setup():
                raise Abort(t("build.tools_abort"))
            tc = env.find_toolchain()
        opts = self.ask_build_options()
        lineage = opts.get("lineage", LINEAGE_DEFAULT)
        base, extracted = self.pick_base(opts["play"], lineage)
        langs = opts["keyboard-languages"]
        ime = None
        if langs:
            ime = IME_APK if IME_APK.exists() else None
            if not ime and self.ui.ask(t("build.ime.ask"), True):
                self.download(IME_URL, IME_APK)
                ime = IME_APK
            if not ime:
                self.ui.warn(t("build.ime.skipped"))
        else:
            self.ui.warn(t("build.ime.no_language"))
        out = self.out_root() / self.ask_build_name(opts["play"], lineage)
        self.out_root().mkdir(parents=True, exist_ok=True)
        self.need_space(self.out_root(), 8, t("build.space.purpose"))
        self.ui.say(t("build.summary", base=self.rel(base), out=self.rel(out))
                    + (t("build.summary.keyboard", languages=", ".join(langs)) if ime else ""))
        args = ["--base", base, "--out", out, "--ndk", tc.ndk, "--android-jar", tc.jar, "--d8", tc.d8,
                "--kotlinc", tc.kotlinc, "--lineage", lineage, "--play", opts["play"], "--screen-timeout", opts["screen-timeout"],
                "--adb", opts["adb"], "--hw-test", opts.get("hw-test", "exclude"),
                "--system-language", opts.get("system-language", "ko-KR"), "--setup", opts.get("setup", "normal")]
        if ime:
            args += ["--ime-apk", ime, "--keyboard-languages", ",".join(langs)]
        if self.script("build_rom", *args, label=t("build.label"), expect=120)[0]:
            if extracted:
                self.ui.say(t("build.failed.keep_image", path=self.rel(extracted)))
            raise Abort(t("build.failed"))
        self.release = out
        self.state.set("release", str(out))
        if extracted:
            extracted.unlink()
            self.ui.say(t("build.cleanup.image", path=self.rel(extracted)))
        self.ui.say(t("build.done", path=self.rel(out)))

    # ------------------------------------------------------------ 7. 설치

    def release_manifest(self):
        try:
            return json.loads((Path(self.release) / "manifest.json").read_text(encoding="utf-8")) or {}
        except (OSError, ValueError, TypeError):
            return {}

    def release_options(self):
        return self.release_manifest().get("options") or {}

    def wait_adb(self, serial, network=False, limit=300):
        """기기가 ADB에 나타나고 부팅을 마칠 때까지 기다린다. network면 adb connect로 붙는다(예전 빌드).
        USB는 부팅이 끝나고 부팅 스크립트가 USB-C를 장치 모드로 바꾼 뒤에 나타난다."""
        if network:
            while True:
                out = quiet_run(["adb", "connect", serial], capture_output=True, text=True).stdout
                state = quiet_run(["adb", "-s", serial, "get-state"], capture_output=True, text=True).stdout.strip()
                if "connected to" in out and state == "device":
                    break
                if not self.ui.ask(t("install.adb.retry", serial=serial), True):
                    return False
        label = t("install.boot.label")
        t0 = time.monotonic()
        self.ui.task_start(label, 300, "command")
        while True:
            value = quiet_run(["adb", "-s", serial, "shell", "getprop", "sys.boot_completed"],
                              capture_output=True, text=True).stdout.strip()
            elapsed = time.monotonic() - t0
            if value == "1":
                self.ui.task_done(label, elapsed, True)
                return True
            if elapsed > limit or self.ui.cancel_requested():
                self.ui.task_done(label, elapsed, False)
                return False
            self.ui.task(label, None, elapsed, limit - elapsed, "")
            time.sleep(5)

    def later_command(self):
        # 이 흐름을 돌리는 venv의 Python으로 안내한다 (시스템 python에는 의존성이 없다).
        return (f"{self.rel(sys.executable)} -m app.cli install_rom verify-boot --serial {self.serial or '<시리얼>'} "
                f"--release {self.rel(self.release)}")

    def verify_install(self):
        adb = self.release_options().get("adb", "always")  # 옵션이 생기기 전 빌드는 ADB를 늘 켰다.
        if adb == "off":
            self.ui.say(t("install.verify.adb_off", command=self.later_command()))
            return
        text = t("install.verify.notice")
        if adb == "first-boot":
            text += "\n" + t("install.verify.first_boot")
        self.ui.notice(text)
        # 부팅 스크립트가 USB-C를 장치 모드로 두면 fastboot와 같은 시리얼로 USB ADB에 나타난다.
        serial = self.serial
        if not (serial and self.wait_adb(serial)):
            # 유선 ADB를 넣기 전 빌드(무선 5555만 열림)이거나 USB로 나타나지 않았다.
            self.ui.warn(t("install.verify.no_usb"))
            answer = self.ui.ask_value(t("install.verify.ip"), self.state.get("adb_serial", "")).strip()
            if not answer:
                self.ui.say(t("install.verify.later", command=self.later_command()))
                return
            serial = answer if ":" in answer else f"{answer}:5555"
            self.state.set("adb_serial", serial)
            if not self.wait_adb(serial, network=True):
                raise Abort(t("install.verify.no_boot"))
        self.must(self.script("install_rom", "verify-boot", "--serial", serial, "--release", self.release),
                  t("install.verify.failed"))
        self.ui.say(t("install.identity.explain"))
        if self.run(["adb", "-s", serial, "shell", "npay-hw", "identity"])[0]:
            self.ui.warn(t("install.identity.failed"))
        self.state.set("install_verified", True)
        self.verified = True

    def step_install(self):
        self.pick_session()
        s = self.session
        if not has_all(s, BROM_FILES + STOCK_FILES + ["SHA256SUMS"]):
            raise Abort(t("install.need_backup"))
        if not self.pick_release(ask=True):  # 빌드가 여럿이면 설치할 빌드를 고른다(기본값은 마지막으로 쓴 빌드)
            raise Abort(t("install.need_build", path=self.out_root()))
        if self.state.get("install_flashed") == str(self.release):
            self.ui.say(t("install.flashed.saved", release=self.rel(self.release),
                          action=self.state.get("install_action")))
            if self.ui.ask(t("install.flashed.ask"), True):
                self.verify_install()
                return
            self.state.delete("install_flashed")
        self.ensure_bootloader()
        values = self.probe_device()
        self.ui.say(" · ".join(f"{k}={v}" for k, v in values.items()))
        self.ui.say(t("install.preflight.explain"))
        self.must(self.script("install_rom", "preflight", "--serial", self.serial, "--backups", s, "--release",
                              self.release, label=t("install.preflight.label"), expect=240), t("install.preflight.failed"))
        lineage = release_lineage(self.release_manifest())
        installed = self.state.get("installed_lineage")
        while True:
            choice = self.ui.choose(t("install.action.question"), [
                t("install.action.update"), t("install.action.install"), t("install.action.restore")])
            action = ["update", "install", "restore"][choice]
            if action != "update":
                break
            # 22.2와 23.2는 플랫폼 서명 키가 달라 userdata를 남긴 채 바꾸면 부팅하지 못한다.
            if installed and installed != lineage:
                self.ui.warn(t("install.update.lineage_changed", installed=installed, lineage=lineage))
                continue
            if not installed:
                self.ui.warn(t("install.update.lineage_unknown", lineage=lineage))
            break
        expected = {"update": "KEEP-USERDATA:", "install": "ERASE-USERDATA:", "restore": "RESTORE-A:"}[action] + self.serial
        typed = self.confirm_write(expected, t(f"install.detail.{action}"))
        self.state.set("install_action", action)
        if action == "restore":
            self.must(self.script("install_rom", "restore", "--serial", self.serial, "--backups", s, "--confirm", typed,
                                  label=t("install.restore.label"), expect=600, cancellable=False),
                      t("install.restore.failed"))
            self.state.delete("installed_lineage")  # 순정으로 돌아갔다
            self.ui.say(t("install.restore.done"))
            return
        # 백업 해시 대조(쓰기·복구용 약 1.7GB, 통과한 파일은 기억) 뒤 system 기록(약 3분), vbmeta 기록, 재부팅.
        self.must(self.script("install_rom", action, "--serial", self.serial, "--backups", s, "--release",
                              self.release, "--confirm", typed, label=action, expect=600, cancellable=False),
                  t("install.write.failed", action=action))
        self.state.set("install_flashed", str(self.release))
        self.state.set("installed_lineage", lineage)
        self.verify_install()

    # ------------------------------------------------------------ 정리

    def cleanup(self):
        if self.session_unzipped and self.session_unzipped.is_dir():
            if self.ui.ask(t("flow.cleanup.unzipped", path=self.session_unzipped), True):
                shutil.rmtree(self.session_unzipped)
                self.state.delete("session", "session_unzipped")
                self.ui.say(t("flow.cleanup.deleted"))
        elif self.session and self.session.is_dir() and self.state.get("backup_zip") \
                and Path(self.state.get("backup_zip")).is_file():
            if self.ui.ask(t("flow.cleanup.session", path=self.session, zip=self.state.get("backup_zip")), False):
                shutil.rmtree(self.session)
                self.state.delete("session")
                self.ui.say(t("flow.cleanup.session_deleted"))
        if not (self.verified and self.release):
            return
        for d in sorted(self.out_root().glob("*")):
            if d.is_dir() and d != self.release and \
                    self.ui.ask(t("flow.cleanup.build", release=self.rel(self.release), path=self.rel(d)), False):
                shutil.rmtree(d)
                self.ui.say(t("flow.cleanup.deleted"))
