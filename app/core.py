"""Npay Connect 설치 흐름. 터미널(app.cli)과 창(app.gui)이 같은 흐름을 쓴다.

의존성 설치 → 테스트 → 언락 전 백업 → 부트로더 언락 → 순정 백업 → ROM 빌드 → ROM 설치를 차례로 진행한다.
단계와, 오래 걸리거나 기기에 쓰는 하위 단계가 끝날 때마다 work/run-state.json에 체크포인트를 남긴다.
기기에 쓰는 명령의 확인 문자열은 채워 주지 않는다. 사용자가 직접 입력한 문자열을 스크립트에 넘긴다.
화면 문구는 모두 i18n 키(app/locales)로 쓴다. macOS·Linux·Windows에서 같은 코드가 돈다.

명령 실행은 app/runner.py(Runner), 1단계 의존성 설치는 app/setup_tools.py(SetupTools), 빌드 옵션은
app/build_options.py, 산출물·도구 폴더는 app/folders.py에 있다.
"""
import json
import os
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

from . import archive, env, folders
from .build_options import BUILD_OPTIONS, GSI_RELEASES, GSI_URL, IME_URL, LINEAGE_DEFAULT, LINEAGE_LEGACY, release_lineage
from .folders import check_output_dir, default_output_dir
from .i18n import t
from .runner import IS_WIN, Progress, Runner, fmt_bytes, fmt_dur, quiet_run
from .setup_tools import SetupTools
from .ui import Abort, Cancelled

ROOT = env.ROOT
STATE_PATH = ROOT / "work" / "run-state.json"
SESSIONS = ROOT / "work" / "sessions"  # 산출물 폴더를 아직 정하지 않았을 때만 쓴다(Flow.sessions_root)
OUT = ROOT / "out"  # 산출물 폴더를 정하기 전(테스트 등)에만 쓴다.
# 원라인 설치(NpayConnect.sh/.ps1)가 남기는 표시. 이것이 있고 .git이 없으면 설치를 마친 뒤 프로그램 폴더를 지운다.
INSTALL_MARKER = ROOT / ".npay-installed"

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


def step_title(name):
    return t(f"steps.{name}.title")


def step_detail(name):
    return t(f"steps.{name}.detail")


def has_all(folder, names):
    return folder is not None and all((Path(folder) / n).is_file() for n in names)


def has_any(folder, names):
    return folder is not None and any((Path(folder) / n).exists() for n in names)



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



class Flow(Runner, SetupTools):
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

    # 1. 의존성(step_setup)은 SetupTools(app/setup_tools.py)에 있다.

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
            self.discard_partial_dump(s)

        if has_all(s, BROM_FILES):
            self.ui.say(t("dump.exists"))
            self.must(self.script("brom_unlock", "check", "--session", s), t("dump.check_failed"))
        else:
            if has_any(s, BROM_FILES):
                raise Abort(t("dump.some_files", path=s))
            self.probe_brom(s)
            self.backup_brom(s)
        self.write_sums()
        self.state.set("unlock_backup", "done")

    def discard_partial_dump(self, s):
        """중간에 끊긴 언락 전 백업을 지운다. 백업은 이어 받을 수 없고, 아직 언락 전이므로 지우고 다시 읽어도 잃는 것이 없다."""
        left = [f"{n} ({fmt_bytes((s / n).stat().st_size)})" for n in BROM_FILES if (s / n).exists()]
        self.ui.warn(t("dump.partial.warn", files=", ".join(left)))
        if not self.ui.ask(t("dump.partial.ask"), True):
            raise Abort(t("dump.partial.abort"))
        for n in BROM_FILES + SKIP_PARTS:
            (s / n).unlink(missing_ok=True)

    def probe_brom(self, s):
        """BROM으로 들어가 기기를 확인한다(probe). 한 번 성공하면 체크포인트에 남겨 다시 하지 않는다."""
        if self.state.get("unlock_probe"):
            self.ui.say(t("dump.probe.done_before"))
            return
        self.ui.say(t("dump.probe.explain"))
        self.ui.notice(t("dump.probe.notice"))
        while self.script("brom_unlock", "probe", "--session", s, label=t("dump.probe.label"), expect=90,
                          sudo="mac")[0]:
            self.ui.notice(t("dump.probe.retry_notice"))
            if not self.ui.ask(t("dump.probe.retry"), True):
                raise Abort(t("dump.probe.failed"))
        self.state.set("unlock_probe", True)

    def backup_brom(self, s):
        """백업 범위를 묻고 BROM에서 eMMC를 읽어 언락 전 백업을 만든다."""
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
        이미 있는 이름은 다시 묻는다. 기본 버전(23.2)이 아니면 기본 이름에 버전을 붙인다."""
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
        for f in sorted(folders.GSI_DIR.glob("*.img")):
            if fits(f):
                entries.append(("img", f, self.rel(f)))
        for f in sorted(folders.GSI_DIR.glob("*.7z")):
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
            self.need_space(folders.GSI_DIR, 5, t("build.base_download.purpose"))
            release = GSI_RELEASES[lineage]
            name = release[value]
            value = folders.GSI_DIR / f"{name}.7z"
            self.download(GSI_URL.format(folder=release["folder"], name=name), value)
        self.need_space(folders.GSI_DIR, 4, t("build.base_extract.purpose"))
        image = self.file_task(t("build.base_extract.label"), archive.extract_7z, value, folders.GSI_DIR, cancellable=False)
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

    def build_tools(self):
        """빌드에 쓸 도구(NDK, android.jar, d8, kotlinc, java, e2fsck)를 찾는다. 빠졌으면 1단계 설치를 다시 돌린다."""
        env.refresh()
        tc = env.find_toolchain()
        check_fs = not IS_WIN  # Windows는 e2fsck 없이 ext4img의 자체 검사만 한다.
        if not all(tc) or not env.runs("java", "-version") or (check_fs and not env.runs("e2fsck", "-V")):
            self.ui.warn(t("build.tools_missing"))
            if not self.setup():
                raise Abort(t("build.tools_abort"))
            tc = env.find_toolchain()
        return tc

    def pick_ime(self, langs):
        """이미지에 넣을 HeliBoard APK. 키보드 언어가 없거나 받기를 거절하면 None이다."""
        if not langs:
            self.ui.warn(t("build.ime.no_language"))
            return None
        ime = folders.IME_APK if folders.IME_APK.exists() else None
        if not ime and self.ui.ask(t("build.ime.ask"), True):
            self.download(IME_URL, folders.IME_APK)
            ime = folders.IME_APK
        if not ime:
            self.ui.warn(t("build.ime.skipped"))
        return ime

    def step_build(self):
        rows = archive.releases(self.out_root())
        if rows:
            self.ui.say(t("build.existing", releases="; ".join(self.release_label(*r) for r in rows)))
            if not self.ui.ask(t("build.rebuild.ask"), False):
                self.pick_release(ask=True)
                return
        tc = self.build_tools()
        opts = self.ask_build_options()
        lineage = opts.get("lineage", LINEAGE_LEGACY)  # 옛 체크포인트의 옵션에는 버전이 없다
        base, extracted = self.pick_base(opts["play"], lineage)
        langs = opts["keyboard-languages"]
        ime = self.pick_ime(langs)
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

    def ask_install_action(self, lineage):
        """업데이트(userdata 유지), 새로 설치, 순정 복구 중 하나를 고른다. 설치된 LineageOS 버전과 다르면 업데이트는 다시 고르게 한다."""
        installed = self.state.get("installed_lineage")
        while True:
            choice = self.ui.choose(t("install.action.question"), [
                t("install.action.update"), t("install.action.install"), t("install.action.restore")])
            action = ["update", "install", "restore"][choice]
            if action != "update":
                return action
            # 22.2와 23.2는 플랫폼 서명 키가 달라 userdata를 남긴 채 바꾸면 부팅하지 못한다.
            if installed and installed != lineage:
                self.ui.warn(t("install.update.lineage_changed", installed=installed, lineage=lineage))
                continue
            if not installed:
                self.ui.warn(t("install.update.lineage_unknown", lineage=lineage))
            return action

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
        action = self.ask_install_action(lineage)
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
