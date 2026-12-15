"""설치 흐름(app.core)과 큰 파일 작업(app.archive)의 호스트 테스트. 기기와 네트워크는 쓰지 않는다."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from unittest import mock  # noqa: E402

from app import archive, build_options, core, folders, i18n, runner, setup_tools, toolchain  # noqa: E402
from app.ui import UI, Abort, Cancelled  # noqa: E402


class FakeUI(UI):
    """미리 넣어 둔 답을 차례로 돌려주고, 나머지 질문에는 기본값으로 답한다."""

    def __init__(self, answers=()):
        self.answers = list(answers)
        self.lines, self.tasks, self.questions = [], [], []
        self.cancel = False

    def say(self, text): self.lines.append(text)
    warn = notice = heading = say

    def output(self, text): self.lines.append(text)

    def _answer(self, question, default):
        self.questions.append(question)
        if self.answers:
            return self.answers.pop(0)
        if default is None:
            raise AssertionError(f"답이 없는 질문: {question}")
        return default

    def ask(self, question, default=True, danger=False, labels=None): return self._answer(question, default)
    def choose(self, question, options, default=None): return self._answer(question, default)
    def ask_value(self, question, default=""): return self._answer(question, default)
    def choose_many(self, question, choices, default): return self._answer(question, default)
    def ask_path(self, question, default="", kind="dir"): return self._answer(question, default)
    def password(self, prompt): return None
    def task_start(self, label, expect, kind): self.tasks.append(("start", label))
    def task(self, label, fraction, elapsed, eta, detail): self.tasks.append(("tick", label, fraction))
    def task_done(self, label, elapsed, ok): self.tasks.append(("done", label, ok))
    def cancel_requested(self): return self.cancel


class FlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.state = self.dir / "run-state.json"

    def tearDown(self):
        self.tmp.cleanup()

    def flow(self, answers=()):
        flow = core.Flow(FakeUI(answers), self.state)
        if not flow.state.get("output_dir"):  # 산출물 폴더는 미리 정해 둔다
            flow.state.set("output_dir", str(self.dir / "output"))
        return flow

    def test_download_tick_shows_speed_only(self):
        flow = self.flow()
        seen = []
        flow.ui.task = lambda label, fraction, elapsed, eta, detail: seen.append((label, fraction, eta, detail))
        part = self.dir / "LineageOS.7z.part"
        part.write_bytes(b"x" * 2048)
        flow._tick("LineageOS.7z", time.monotonic() - 2, 120, part, 4096, None, "download")
        label, fraction, eta, detail = seen[-1]
        self.assertEqual((label, fraction), ("LineageOS.7z", 0.5))
        self.assertTrue(detail.endswith("/s"), detail)  # 속도만, 파일 이름·크기는 없다
        self.assertNotIn("LineageOS", detail)
        self.assertIsNotNone(eta)

    def test_output_dir_outside_program_folder(self):
        flow = core.Flow(FakeUI([str(core.ROOT / "work" / "x"), str(self.dir / "out2")]), self.state)
        flow.state.delete("output_dir")
        self.assertEqual(flow.ask_output_dir(), (self.dir / "out2").resolve())
        self.assertEqual(flow.out_root(), (self.dir / "out2").resolve() / "builds")
        self.assertEqual(len(flow.ui.questions), 2)  # 프로그램 폴더 안을 고르면 다시 묻는다

    def test_uninstall_only_for_installed_copy_with_backup_zip(self):
        root = self.dir / "npay-connect"
        root.mkdir()
        flow = self.flow()
        with mock.patch.object(core, "ROOT", root), mock.patch.object(core, "INSTALL_MARKER", root / ".npay-installed"):
            flow.plan_uninstall()
            self.assertFalse(flow.uninstall_pending)  # 표시 파일 없음: 개발용 사본
            (root / ".npay-installed").write_text("x")
            flow.plan_uninstall()
            self.assertFalse(flow.uninstall_pending)  # 백업 zip 없음: 언락 전 백업이 프로그램 폴더에 있다
            z = self.dir / "output" / "backups" / "npay-connect-X.zip"
            z.parent.mkdir(parents=True)
            z.write_bytes(b"zip")
            flow.state.set("backup_zip", str(z))
            flow.plan_uninstall()
            self.assertTrue(flow.uninstall_pending)
        self.assertFalse(folders.schedule_self_delete(self.dir / "nothing"))
        (root / ".git").mkdir()
        self.assertFalse(folders.schedule_self_delete(root))  # 개발용 체크아웃은 지우지 않는다

    def test_self_delete_keeps_chosen_tools_folder(self):
        root = self.dir / "install"
        root.mkdir()
        (root / ".npay-installed").write_text("x")
        tools = self.dir / "picked" / "npay-connect"  # 이름이 npay-connect여도 고른 폴더는 지우지 않는다
        tc = toolchain
        for chosen, expected in ((True, [root.resolve()]), (False, [root.resolve(), tools.resolve()])):
            with mock.patch.object(tc, "CHOSEN", chosen), mock.patch.object(tc, "TEMP", tools), \
                    mock.patch.dict(os.environ, {"NPAY_TEMP": ""}), mock.patch.object(folders.subprocess, "Popen") as popen:
                self.assertTrue(folders.schedule_self_delete(root))
            args = popen.call_args.args[0]
            targets = [Path(a) for a in (args[5:] if args[0] == "/bin/sh" else [])]
            if args[0] == "/bin/sh":
                self.assertEqual(targets, expected)

    def test_check_tools_dir(self):
        tc = toolchain
        self.assertIsNone(folders.check_tools_dir(""))
        self.assertIsNone(folders.check_tools_dir(str(tc.default_temp_root())))  # 기본값은 고른 것으로 치지 않는다
        picked = self.dir / "tools"
        self.assertEqual(folders.check_tools_dir(str(picked)), picked.resolve())
        self.assertTrue(picked.is_dir())
        with self.assertRaises(core.Abort):
            folders.check_tools_dir(str(core.ROOT / "work" / "tools"))  # 프로그램 폴더 안은 지워질 수 있다

    def test_state_persists_between_runs(self):
        flow = self.flow()
        flow.state.set("serial", "ABC")
        flow.state.set("next", "backup")
        again = self.flow()
        self.assertEqual(again.serial, "ABC")
        self.assertEqual(again.plan_start("resume"), "backup")
        again.state.delete("serial")
        self.assertNotIn("serial", json.loads(self.state.read_text()))

    def test_plan_start(self):
        flow = self.flow()
        self.assertEqual(flow.plan_start("resume"), "setup")
        flow.state.set("next", "finished")
        self.assertIsNone(flow.plan_start("resume"))
        self.assertEqual(flow.plan_start("from", "install"), "install")
        for step in ("nope", "build"):  # 빌드는 이제 단계가 아니다
            with self.assertRaises(Abort):
                flow.plan_start("from", step)
        self.assertEqual(flow.plan_start("restart"), "setup")
        self.assertFalse(self.state.exists())

    def test_estimate_shrinks_with_known_state(self):
        flow = self.flow()
        self.assertEqual(flow.estimate("dump"), 5400)
        self.assertEqual(flow.estimate("unlock"), 300)
        flow.state.set("unlock_mode", "unlocked")
        self.assertEqual(flow.estimate("unlock"), 120)
        flow.state.set("backup_zip", "/x.zip")
        self.assertEqual(flow.estimate("backup"), 60)
        self.assertEqual(flow.estimate("install"), 600)

    def test_next_runs_one_step_without_asking(self):
        """창의 '다음': 단계 하나만 하고 체크포인트의 다음을 그다음 단계로 옮긴다. 진행할지 묻지 않는다."""
        flow = self.flow()
        calls = []
        for step in core.STEP_NAMES:
            setattr(flow, f"step_{step}", lambda step=step: calls.append(step))
        flow.cleanup = lambda: None
        flow.run_flow(flow.plan_start("next"), single=True)
        self.assertEqual(calls, ["setup"])
        self.assertEqual(flow.next_step(), "test")
        self.assertNotIn(core.t("flow.step.ask"), flow.ui.questions)
        for _ in core.STEP_NAMES[1:]:
            flow.run_flow(flow.plan_start("next"), single=True)
        self.assertEqual(calls, core.STEP_NAMES)
        self.assertEqual(flow.next_step(), "finished")
        self.assertIsNone(flow.plan_start("next"))

    def test_resume_after_abort(self):
        calls = []

        def make(answers, fail):
            flow = self.flow(answers)
            for step in core.STEP_NAMES:
                def run(step=step):
                    calls.append(step)
                    if step == fail:
                        raise Abort("멈춤")
                setattr(flow, f"step_{step}", run)
            flow.cleanup = lambda: None
            return flow

        flow = make([True, False, True], "dump")  # setup 진행, test 건너뜀, dump 진행
        with self.assertRaises(Abort):
            flow.run_flow(flow.plan_start("resume"))
        self.assertEqual(calls, ["setup", "dump"])
        self.assertEqual(flow.step_status("setup"), "done")
        self.assertEqual(flow.step_status("test"), "skipped")
        self.assertEqual(flow.next_step(), "dump")

        calls.clear()
        flow = make([], None)
        flow.run_flow(flow.plan_start("resume"))
        self.assertEqual(calls, ["dump", "unlock", "backup", "install"])
        self.assertEqual(flow.next_step(), "finished")

    def test_setup_with_missing_tools_is_skipped(self):
        """의존성이 빠졌는데 계속하면 1단계를 완료가 아닌 건너뜀으로 남긴다."""
        flow = self.flow([True])  # '계속할까요?'에 예
        flow.setup = lambda: False
        flow.cleanup = lambda: None
        with mock.patch.object(core.env, "venv_ok", return_value=True):
            flow.run_flow("setup", single=True)
        self.assertEqual(flow.step_status("setup"), "skipped")
        self.assertEqual(flow.next_step(), "test")
        flow = self.flow()
        flow.setup = lambda: True
        flow.run_flow("setup", single=True)
        self.assertEqual(flow.step_status("setup"), "done")

    def test_toolchain_fetches_python_when_missing(self):
        """도구 폴더를 바꾸면 새 폴더에 Python 3.12가 없다. 1단계가 다른 도구와 함께 받는다."""
        flow = self.flow([True])  # 받을까요?에 예
        tc = toolchain
        fetched = []
        flow.need_space = lambda *a: None
        flow.fetch_artifact = lambda art: fetched.append(art.name) or (self.dir / art.name)
        with mock.patch.object(tc, "missing", return_value=[]), \
                mock.patch.object(core.env, "python312_ok", return_value=False), \
                mock.patch.object(tc, "extract"), mock.patch.object(core.env, "refresh"):
            flow.install_toolchain()
        self.assertEqual(fetched, ["python"])
        with mock.patch.object(tc, "missing", return_value=[]), \
                mock.patch.object(core.env, "python312_ok", return_value=True):
            self.assertTrue(self.flow().install_toolchain())  # 있으면 묻지도 받지도 않는다

    def test_windows_cxx_installs_pinned_llvm_mingw(self):
        """Windows에서 c++가 없으면 toolchain.lock의 llvm-mingw를 받아 풀고, 그 c++가 실행되는지로 판정한다."""
        tc = toolchain
        art = tc.read_lock()[("llvm-mingw", "windows-x64")]
        fetched, extracted = [], []
        archive = self.dir / "llvm-mingw.zip"
        archive.write_bytes(b"zip")
        flow = self.flow([True])  # 받을까요?에 예
        flow.need_space = lambda *a: None
        flow.fetch_artifact = lambda a: fetched.append(a) or archive
        with mock.patch.object(setup_tools, "IS_WIN", True), mock.patch.object(tc, "platform_key", return_value="windows-x64"), \
                mock.patch.object(tc, "is_installed", return_value=False), \
                mock.patch.object(tc, "extract", side_effect=lambda name, path: extracted.append(name)), \
                mock.patch.object(core.env, "refresh"), mock.patch.object(core.env, "runs", return_value=True) as runs:
            self.assertTrue(flow.install_cxx())
        self.assertEqual(fetched, [art])
        self.assertEqual(extracted, ["llvm-mingw"])
        self.assertFalse(archive.exists())  # 푼 압축 파일은 지운다
        runs.assert_called_with("c++", "--version")
        self.assertIn("llvm-mingw 20261202", flow.ui.questions[0])

        flow = self.flow([False])  # 거절하면 받지 않는다
        flow.fetch_artifact = lambda a: self.fail("받으면 안 된다")
        with mock.patch.object(setup_tools, "IS_WIN", True), mock.patch.object(tc, "platform_key", return_value="windows-x64"), \
                mock.patch.object(tc, "is_installed", return_value=False):
            self.assertFalse(flow.install_cxx())

    def test_dump_can_skip_userdata(self):
        """언락 전 백업 범위를 묻고, userdata 빼기면 --skip-userdata로 받으며 진행 막대의 끝은 표시 파일의 오프셋이다."""
        flow = self.flow([1])  # 범위: userdata 빼기, 나머지 질문은 기본값
        session = self.dir / "session"
        session.mkdir()
        flow.pick_session = lambda: setattr(flow, "session", session)
        flow.state.set("unlock_probe", True)
        flow.need_space = lambda *a: None
        flow.write_sums = lambda: None
        calls = []

        def script(name, *args, **kw):
            calls.append((name, args, kw))
            if args[0] == "backup":
                (session / core.SKIP_MARKER).write_text(json.dumps({"offset": 1234}))
                self.assertEqual(kw["total"](), 1234)
            return 0, ""
        flow.script = script
        flow.step_dump()
        name, args, kw = calls[0]
        self.assertEqual((name, args[0]), ("brom_unlock", "backup"))
        self.assertIn("--skip-userdata", args)
        self.assertEqual(kw["expect"], 1800)
        self.assertEqual(flow.state.get("unlock_backup_scope"), "skip_userdata")
        self.assertIn(core.t("dump.skip_backup.notice"), flow.ui.lines)
        self.assertEqual(flow.estimate("dump"), 600 if core.has_all(session, core.BROM_FILES) else 2100)
        # 전체(기본)는 지금처럼 받는다. 지난번 고른 값이 질문의 기본값이 된다.
        flow2 = self.flow([0])
        flow2.pick_session = lambda: setattr(flow2, "session", self.dir / "other")
        (self.dir / "other").mkdir()
        flow2.state.set("unlock_probe", True)
        flow2.need_space = lambda *a: None
        flow2.write_sums = lambda: None
        calls.clear()
        flow2.script = lambda name, *args, **kw: calls.append((name, args, kw)) or (0, "")
        flow2.step_dump()
        self.assertNotIn("--skip-userdata", calls[0][1])
        self.assertEqual(calls[0][2]["total"], core.USER_BYTES)
        self.assertEqual(flow2.state.get("unlock_backup_scope"), "full")

    def test_scope_warns_when_disk_has_no_sparse_files(self):
        """세션 디스크가 희소 파일을 못 두면 고를 때 알리고, 진행 막대의 끝을 USER 전체로 둔다."""
        flow = self.flow([1])
        session = self.dir / "session"
        session.mkdir()
        flow.pick_session = lambda: setattr(flow, "session", session)
        flow.state.set("unlock_probe", True)
        flow.need_space = lambda *a: None
        flow.write_sums = lambda: None
        seen = []

        def script(name, *args, **kw):
            if args[0] == "backup":
                (session / core.SKIP_MARKER).write_text(json.dumps({"offset": 1234, "sparse": False}))
                seen.append(kw["total"]())
            return 0, ""
        flow.script = script
        with mock.patch.object(core.archive, "supports_sparse", return_value=False):
            flow.step_dump()
        self.assertIn(core.t("dump.scope.no_sparse", path=session), flow.ui.lines)
        self.assertEqual(seen, [core.USER_BYTES])
        flow = self.flow([0])
        flow.session = session
        with mock.patch.object(core.archive, "supports_sparse", return_value=True):
            flow.ask_backup_scope()
        self.assertNotIn(core.t("dump.scope.no_sparse", path=session), flow.ui.lines)

    def test_supports_sparse(self):
        self.assertTrue(archive.supports_sparse(self.dir / "아직" / "없는 폴더"))  # 있는 상위 폴더로 본다
        self.assertEqual(list(self.dir.iterdir()), [])  # 시험 파일은 남기지 않는다
        with mock.patch.object(archive, "allocated_size", return_value=64 << 20):  # 늘린 구간을 0으로 채운 디스크
            self.assertFalse(archive.supports_sparse(self.dir))
        with mock.patch.object(archive, "allocated_size", return_value=None):  # 할당 크기를 모르면
            self.assertFalse(archive.supports_sparse(self.dir))
        with mock.patch.object(archive, "set_sparse", return_value=False):  # 희소 표시를 거부하는 exFAT·FAT
            self.assertFalse(archive.supports_sparse(self.dir))
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_windows_sparse_marks_then_moves_end(self):
        """Windows(NTFS)는 희소 표시(FSCTL_SET_SPARSE)를 하고 truncate 대신 SetEndOfFile로 끝만 옮긴다."""
        calls = []

        class Kernel32:
            def DeviceIoControl(self, handle, code, *args):
                calls.append(("sparse", handle, code))
                return 1

            def SetEndOfFile(self, handle):
                calls.append(("end", handle))
                return 1
        path = self.dir / "image.bin"
        with open(path, "wb") as f, mock.patch.object(archive, "IS_WIN", True), \
                mock.patch.object(archive, "_kernel32", return_value=Kernel32()), \
                mock.patch.dict(sys.modules, {"msvcrt": type("M", (), {"get_osfhandle": staticmethod(lambda fd: 7)})}):
            f.write(b"head")
            self.assertTrue(archive.set_sparse(f))
            archive.set_size(f, 4096)
            self.assertEqual(f.tell(), 4096)
        self.assertEqual(calls, [("sparse", 7, 0x000900C4), ("end", 7)])
        self.assertEqual(path.read_bytes(), b"head")  # truncate로 늘리지 않았다(가짜 SetEndOfFile은 아무것도 안 한다)

    def test_sums_include_skip_marker(self):
        flow = self.flow()
        flow.session = self.dir
        for name in core.BROM_FILES + [core.SKIP_MARKER]:
            (self.dir / name).write_bytes(name.encode())
        flow.write_sums()
        names = set(archive.read_sums(self.dir))
        self.assertEqual(names, set(core.BROM_FILES) | {core.SKIP_MARKER})

    def test_session_default_is_under_output_folder(self):
        """세션 폴더 기본값은 산출물 폴더의 sessions/ 아래다. zip을 풀 곳도 같다."""
        flow = self.flow()
        out = Path(flow.state.get("output_dir"))
        self.assertEqual(flow.sessions_root(), out / "sessions")
        flow.ui.ask_path = lambda question, default="", kind="dir": flow.ui.questions.append(default) or default
        with mock.patch.dict(core.os.environ, {"NPAY_SESSION": ""}):
            flow.pick_session()
        self.assertEqual(flow.session.parent, (out / "sessions").resolve())  # pick_session은 경로를 resolve한다
        self.assertTrue(flow.session.name.startswith("npay-"))
        flow.state.delete("output_dir")  # 산출물 폴더를 정하기 전이면 예전처럼 work/sessions
        self.assertEqual(flow.sessions_root(), core.SESSIONS)

    def make_release(self, name, manifest, age=0):
        import os
        d = self.dir / "output" / "builds" / name
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps(manifest))
        (d / "system.img").write_bytes(b"x")
        stamp = time.time() - age
        os.utime(d / "manifest.json", (stamp, stamp))
        return d

    def test_release_label_and_choice_at_install(self):
        """빌드 목록은 이름·판·ADB·점검 앱·시각을 보여 주고, 여럿이면 설치할 빌드를 묻는다(기본값은 마지막으로 쓴 빌드)."""
        i18n.set_language("ko")
        old = self.make_release("kicc-test", {"variant": "gapps", "options": {"adb": "first-boot", "hw_test": "include"},
                                              "hw_test": {"package": "kr.npay.connect.hwtest"}}, age=100)
        new = self.make_release("store", {"variant": "vanilla", "options": {"adb": "off"}})
        flow = self.flow([])
        label = flow.release_label(old, json.loads((old / "manifest.json").read_text()), "2026-12-14 18:00")
        self.assertEqual(label, "kicc-test — GAPPS 22.2, ADB 첫 부팅에만, 점검 앱 포함, 2026-12-14 18:00")
        flow.release = old  # 마지막으로 쓴 빌드
        seen = []
        flow.ui.choose = lambda question, options, default=None: seen.append((options, default)) or 1
        self.assertTrue(flow.pick_release())
        options, default = seen[0]
        self.assertEqual(options[0].split("\n")[0], "store")  # 최신순, 첫 줄은 이름
        self.assertTrue(options[0].split("\n")[1].startswith("VANILLA 22.2 · ADB 끔"))
        self.assertEqual(options[-1], i18n.t("build.release.new"))  # 끝에 '새로 빌드하기'
        self.assertEqual(default, 1)  # 마지막으로 쓴 kicc-test
        self.assertEqual(flow.release, old)
        self.assertNotIn(i18n.t("build.release.installed"), options[1])
        flow.state.set("installed_release", str(old))  # 마지막으로 설치한 빌드는 설명 끝에 적는다
        seen.clear()
        flow.pick_release()
        self.assertTrue(seen[0][0][1].endswith(i18n.t("build.release.installed")))
        self.assertNotIn(i18n.t("build.release.installed"), seen[0][0][0])
        # 하나뿐이어도 묻는다. '새로 빌드하기'를 고르면 그 자리에서 만든다.
        built = []
        flow.build_rom = lambda: built.append(1)
        flow.ui.choose = lambda question, options, default=None: len(options) - 1
        self.assertTrue(flow.pick_release())
        self.assertEqual(built, [1])

    def test_install_without_builds_offers_to_build(self):
        """빌드가 없으면 지금 만들지 묻는다(버튼 '빌드하기'). 예면 만들고, 아니요면 설치를 멈춘다."""
        i18n.set_language("ko")
        flow = self.flow([True])
        asked = []
        ask = flow.ui.ask
        flow.ui.ask = lambda question, default=True, danger=False, labels=None: asked.append(labels) or ask(question, default)
        built = []
        flow.build_rom = lambda: built.append(1)
        self.assertTrue(flow.pick_release())
        self.assertEqual(built, [1])
        self.assertEqual(asked, [(i18n.t("build.none.yes"), i18n.t("common.no"))])
        flow = self.flow([False])
        flow.build_rom = lambda: built.append(2)
        self.assertFalse(flow.pick_release())
        self.assertEqual(built, [1])

    def test_old_checkpoint_waiting_on_build_moves_to_install(self):
        """빌드가 설치 단계였던 때 '다음'이 build로 남은 체크포인트는 install부터 이어 간다."""
        self.state.write_text(json.dumps({"next": "build", "step_backup": "done"}))
        flow = self.flow()
        self.assertEqual(flow.plan_start("next"), "install")

    def test_run_build_is_separate_from_the_steps(self):
        """'ROM 빌드' 메뉴는 체크포인트의 단계를 바꾸지 않고 빌드만 한다."""
        self.state.write_text(json.dumps({"next": "backup", "output_dir": str(self.dir)}))
        flow = self.flow()
        built = []
        flow.build_rom = lambda: built.append(1)
        flow.run_build()
        self.assertEqual(built, [1])
        self.assertEqual(flow.next_step(), "backup")

    def test_build_name(self):
        flow = self.flow(["한글이름", "with space", "store", "store-2"])
        self.make_release("store", {"variant": "gapps"})
        self.assertEqual(flow.ask_build_name("include"), "store-2")
        warnings = [line for line in flow.ui.lines if "빌드 이름" in line or "이미 있어요" in line or "build name" in line.lower()
                    or "already exists" in line]
        self.assertEqual(len(warnings), 3)  # 한글, 공백, 이미 있는 이름
        flow = self.flow([])
        self.assertEqual(flow.ask_build_name("exclude"), "npay-vanilla")  # 기본값
        self.assertEqual(self.flow([]).ask_build_name("include", "23.2"), "npay-gapps")
        self.assertEqual(self.flow([]).ask_build_name("include", "22.2"), "npay-gapps-22.2")  # 기본(23.2)이 아니면 버전을 붙인다

    def test_lineage_option_and_base_list(self):
        """LineageOS 버전은 기본 23.2이고 지난 값을 기억한다. 베이스 목록에는 고른 버전·판의 배포판만 보인다."""
        self.assertEqual({f.key: f for f in build_options.BUILD_OPTIONS()}["lineage"].default, "23.2")
        self.assertEqual({f.key: f for f in build_options.BUILD_OPTIONS({"lineage": "22.2"})}["lineage"].default, "22.2")
        gsi = self.dir / "gsi"
        gsi.mkdir()
        for name in ("LineageOS-22.2-20260105-GAPPS-EXT4-GSI.img", "LineageOS-23.2-20260524-GAPPS-EXT4-GSI.img",
                     "LineageOS-23.2-20260524-VANILLA-EXT4-GSI.7z", "custom.img"):
            (gsi / name).write_bytes(b"x")
        flow = self.flow()
        seen = []
        flow.ui.choose = lambda question, options, default=None: seen.append(options) or len(options) - 2  # 받기
        flow.need_space = lambda *a: None
        urls = []
        flow.download = lambda url, dest: urls.append((url, dest.name))
        flow.file_task = lambda label, fn, src, dst, **kw: dst / "out.img"
        with mock.patch.object(folders, "GSI_DIR", gsi):
            flow.pick_base("include", "23.2")
        listed = " ".join(seen[0])
        self.assertIn("23.2-20260524-GAPPS", listed)
        self.assertIn("custom.img", listed)  # 이름으로 모르는 이미지는 그대로 보인다
        self.assertNotIn("LineageOS-22.2", listed)  # 다른 버전은 빠진다
        self.assertNotIn("VANILLA", listed)  # 다른 판도 빠진다
        self.assertEqual(urls, [("https://sourceforge.net/projects/misterztr-gsi/files/LineageOS/Android%2016/"
                                 "LineageOS-23.2-20260524-GAPPS-EXT4-GSI.7z/download",
                                 "LineageOS-23.2-20260524-GAPPS-EXT4-GSI.7z")])

    def test_update_blocked_when_lineage_changes(self):
        """마지막 설치와 LineageOS 버전이 다르면 update를 거절하고 다시 고르게 한다(서명 키가 달라 부팅하지 못한다)."""
        release = self.make_release("exp", {"variant": "gapps-23.2", "options": {"lineage": "23.2"}})
        session = self.dir / "session"
        session.mkdir()
        for name in core.BROM_FILES + core.STOCK_FILES + ["SHA256SUMS"]:
            (session / name).write_bytes(b"x")
        flow = self.flow()
        flow.session, flow.release, flow.serial = session, release, "SER"
        flow.state.set("installed_lineage", "22.2")
        flow.pick_session = lambda: None
        flow.pick_release = lambda: True
        flow.ensure_bootloader = lambda: None
        flow.probe_device = lambda: {}
        picks = iter([0, 1])  # update → 거절 → install
        flow.ui.choose = lambda question, options, default=None: next(picks)
        flow.confirm_write = lambda expected, detail: expected
        calls = []
        flow.script = lambda name, *args, **kw: calls.append(args[0]) or (0, "")
        flow.step_install()
        self.assertEqual(calls, ["preflight", "install"])
        self.assertTrue(any("23.2" in line and "22.2" in line for line in flow.ui.lines))
        self.assertEqual(flow.state.get("installed_lineage"), "23.2")
        self.assertTrue(flow.installed)  # 부팅 검증 없이 기록이 끝나면 설치로 본다
        self.assertIn(i18n.t("install.done"), flow.ui.lines)

    def test_six_steps_in_order(self):
        self.assertEqual(core.STEP_NAMES, ["setup", "test", "dump", "unlock", "backup", "install"])
        self.assertEqual([name for name, _ in core.STEPS], core.STEP_NAMES)

    def test_old_six_step_checkpoints(self):
        # 6단계 시절 unlock에서 멈춘 체크포인트: 그 안의 백업(dump)부터 이어 간다.
        flow = self.flow()
        flow.state.set("next", "unlock")
        self.assertEqual(self.flow().plan_start("resume"), "dump")
        # unlock이 끝난 체크포인트: 백업도 끝난 것으로 본다.
        flow.state.set("step_unlock", "done")
        flow.state.set("next", "backup")
        again = self.flow()
        self.assertEqual(again.step_status("dump"), "done")
        self.assertEqual(again.plan_start("resume"), "backup")

    def test_unlock_needs_dump_when_locked(self):
        session = self.dir / "session"
        session.mkdir()
        flow = self.flow()
        flow.state.set("session", str(session))
        flow.state.set("unlock_mode", "locked")
        flow = self.flow()
        with self.assertRaises(Abort) as caught:
            flow.step_unlock()
        self.assertEqual(str(caught.exception), i18n.t("unlock.need_dump"))
        flow.state.set("unlock_mode", "unlocked")  # 이미 언락된 기기는 백업 없이 건너뛴다.
        self.flow().step_unlock()

    def test_step_titles_follow_language(self):
        try:
            i18n.set_language("en")
            self.assertEqual(core.step_title("dump"), "Pre-unlock backup")
            i18n.set_language("ko")
            self.assertEqual(core.step_title("dump"), "언락 전 백업")
            self.assertEqual(runner.fmt_dur(3720), "1시간 2분")
        finally:
            i18n._current = None

    def test_build_options_defaults_and_saved(self):
        fields = {f.key: f for f in build_options.BUILD_OPTIONS()}
        self.assertEqual(fields["adb"].default, "off")
        self.assertTrue(fields["keyboard-languages"].multi)
        codes = [v for v, _ in fields["keyboard-languages"].choices]
        self.assertEqual(codes[0], "ko")
        self.assertTrue(codes[1].startswith("en"))
        self.assertEqual(fields["keyboard-languages"].default, codes[:2])  # 한국어 + 영어
        saved = {"play": "exclude", "adb": "nope", "keyboard-languages": [codes[1]], "battery-icon": "hide"}
        fields = {f.key: f for f in build_options.BUILD_OPTIONS(saved)}
        self.assertEqual((fields["play"].default, fields["adb"].default), ("exclude", "off"))  # 모르는 값은 기본값으로
        self.assertEqual(fields["keyboard-languages"].default, [codes[1]])
        self.assertNotIn("battery-icon", fields)  # 없앤 옵션이 예전 설정에 남아 있어도 묻지 않는다

    def test_keyboard_languages_fallback_and_file(self):
        with mock.patch.object(build_options, "KEYBOARD_LANGUAGES", self.dir / "none.json"):
            self.assertEqual([r["code"] for r in build_options.keyboard_languages()], ["ko", "en"])
            self.assertEqual({f.key: f for f in build_options.BUILD_OPTIONS()}["keyboard-languages"].default, ["ko", "en"])
        self.assertEqual(build_options.default_keyboard(["ko", "en-US", "en-GB"]), ["ko", "en-US"])
        listing = self.dir / "langs.json"
        listing.write_text(json.dumps([{"code": "ko", "name": {"ko": "한국어", "en": "Korean"}},
                                       {"code": "en", "name": {"en": "English"}},
                                       {"code": "ja", "name": {"en": "Japanese"}}]), encoding="utf-8")
        with mock.patch.object(build_options, "KEYBOARD_LANGUAGES", listing):
            fields = {f.key: f for f in build_options.BUILD_OPTIONS()}
            self.assertEqual([v for v, _ in fields["keyboard-languages"].choices], ["ko", "en", "ja"])

    def test_ask_build_options_orders_keyboard_and_saves(self):
        flow = self.flow()
        codes = [v for v, _ in {f.key: f for f in build_options.BUILD_OPTIONS()}["keyboard-languages"].choices]
        answers = {"play": "include", "keyboard-languages": [codes[2], codes[1], "ko"], "screen-timeout": "10m",
                   "adb": "always"}
        flow.ui.options = lambda title, fields: dict(answers)
        flow.ui.answers = [True]  # ADB '계속' 경고에 예
        chosen = flow.ask_build_options()
        self.assertEqual(chosen["keyboard-languages"], ["ko", codes[1], codes[2]])  # 목록 순서로
        self.assertEqual(self.flow().state.get("build_options")["adb"], "always")
        self.assertIn(core.t("options.adb.always_warning"), flow.ui.questions)

    def test_declining_adb_always_asks_again_with_first_boot(self):
        flow = self.flow()
        seen = []

        def options(title, fields):
            defaults = {f.key: f.default for f in fields}
            seen.append(defaults["adb"])
            return dict(defaults, adb="always" if len(seen) == 1 else defaults["adb"])
        flow.ui.options = options
        flow.ui.answers = [False]  # 경고에 아니요
        chosen = flow.ask_build_options()
        self.assertEqual(seen, ["off", "off"])  # 다시 물을 때 기본값은 끄기
        self.assertEqual(chosen["adb"], "off")

    def test_hw_test_option_defaults_to_exclude(self):
        fields = {f.key: f for f in build_options.BUILD_OPTIONS()}
        self.assertEqual(fields["hw-test"].default, "exclude")
        self.assertEqual([v for v, _ in fields["hw-test"].choices], ["exclude", "include"])
        self.assertEqual({f.key: f for f in build_options.BUILD_OPTIONS({"hw-test": "include"})}["hw-test"].default, "include")

    def test_build_passes_options_to_build_rom(self):
        flow = self.flow()
        seen = []
        flow.script = lambda name, *args, **kw: seen.append((name, [str(a) for a in args])) or (0, "")
        flow.ask_build_options = lambda: {"play": "exclude", "keyboard-languages": ["ko", "ja"],
                                          "screen-timeout": "10m", "adb": "off"}
        flow.pick_base = lambda play, lineage: (self.dir / f"base-{play}-{lineage}.img", None)
        tc = core.env.Toolchain("kotlinc", "d8", "android.jar", "ndk")
        ime = self.dir / "ime.apk"
        ime.write_bytes(b"apk")
        with mock.patch.object(core.archive, "releases", return_value=[]), \
                mock.patch.object(core.env, "refresh"), \
                mock.patch.object(core.env, "find_toolchain", return_value=tc), \
                mock.patch.object(core.env, "runs", return_value=True), \
                mock.patch.object(core, "OUT", self.dir / "out"), \
                mock.patch.object(folders, "IME_APK", ime):
            flow.build_rom()
        name, args = seen[0]
        self.assertEqual(name, "build_rom")
        pairs = dict(zip(args[::2], args[1::2]))
        self.assertEqual(pairs["--play"], "exclude")
        self.assertEqual(pairs["--keyboard-languages"], "ko,ja")
        self.assertEqual((pairs["--screen-timeout"], pairs["--adb"]), ("10m", "off"))
        self.assertNotIn("--battery-icon", pairs)
        self.assertEqual(pairs["--hw-test"], "exclude")  # 옛 체크포인트의 옵션에 없으면 넣지 않는다
        self.assertEqual(pairs["--ime-apk"], str(ime))
        self.assertTrue(pairs["--out"].endswith("npay-vanilla-22.2"))
        self.assertTrue(pairs["--base"].endswith("base-exclude-22.2.img"))
        self.assertEqual(pairs["--lineage"], "22.2")  # 옛 체크포인트의 옵션에 없으면 그때 유일했던 22.2

    def test_build_without_keyboard_skips_ime(self):
        flow = self.flow([False])  # HeliBoard 받기를 거절
        seen = []
        flow.script = lambda name, *args, **kw: seen.append([str(a) for a in args]) or (0, "")
        flow.ask_build_options = lambda: {"play": "include", "keyboard-languages": ["ko"],
                                          "screen-timeout": "never", "adb": "first-boot"}
        flow.pick_base = lambda play, lineage: (self.dir / "base.img", None)
        tc = core.env.Toolchain("kotlinc", "d8", "android.jar", "ndk")
        with mock.patch.object(core.archive, "releases", return_value=[]), \
                mock.patch.object(core.env, "refresh"), \
                mock.patch.object(core.env, "find_toolchain", return_value=tc), \
                mock.patch.object(core.env, "runs", return_value=True), \
                mock.patch.object(core, "OUT", self.dir / "out"), \
                mock.patch.object(folders, "IME_APK", self.dir / "missing.apk"):
            flow.build_rom()
        self.assertNotIn("--ime-apk", seen[0])
        self.assertNotIn("--keyboard-languages", seen[0])
        self.assertTrue(any(i18n.t("build.ime.skipped") == line for line in flow.ui.lines))

    def test_download_checks_sha256(self):
        source = self.dir / "src.bin"
        source.write_bytes(b"payload")
        url = source.as_uri()
        good = runner.sha256_of(source)
        flow = self.flow()
        flow.download(url, self.dir / "a.bin", sha256=good)
        self.assertEqual((self.dir / "a.bin").read_bytes(), b"payload")
        with self.assertRaises(Abort):
            flow.download(url, self.dir / "b.bin", sha256="0" * 64)
        self.assertFalse((self.dir / "b.bin").exists())
        self.assertFalse((self.dir / "b.bin.part").exists())

    def test_stop_on_windows_terminates_then_kills(self):
        calls = []

        class Proc:
            def poll(self): return None
            def terminate(self): calls.append("terminate")
            def kill(self): calls.append("kill")
            def send_signal(self, sig): calls.append(f"signal {sig}")
            def wait(self, timeout):
                calls.append("wait")
                if calls.count("wait") == 1:
                    raise runner.subprocess.TimeoutExpired("x", timeout)

        with mock.patch.object(runner, "IS_WIN", True):
            core.Flow._stop(Proc())
        self.assertEqual(calls, ["terminate", "wait", "kill", "wait"])

    def test_sudo_is_skipped_on_windows(self):
        with mock.patch.object(runner, "IS_WIN", True):
            self.assertEqual(self.flow().sudo_prefix("always"), ([], None))

    def test_run_streams_output_while_running(self):
        flow = self.flow()
        code = "import sys, time\nfor i in range(3):\n    print(i, flush=True)\n    time.sleep(0.2)\n"
        rc, out = flow.run([sys.executable, "-c", code], capture=True)
        self.assertEqual(rc, 0)
        self.assertEqual(out.split(), ["0", "1", "2"])
        self.assertGreaterEqual(len([l for l in flow.ui.lines if l.strip()]), 2)  # 여러 번에 나눠 넘어온다

    def test_run_captures_output_and_reports_task(self):
        flow = self.flow()
        rc, out = flow.run([sys.executable, "-c", "print('안녕')"], label="출력", capture=True)
        self.assertEqual((rc, out.strip()), (0, "안녕"))
        self.assertEqual(flow.ui.tasks[0], ("start", "출력"))
        self.assertEqual(flow.ui.tasks[-1], ("done", "출력", True))
        self.assertNotEqual(flow.run([sys.executable, "-c", "raise SystemExit(3)"])[0], 0)

    def test_progress_lines_are_taken_out_of_output(self):
        """스크립트의 진행 줄은 기록에 찍지 않고 진행으로 바꾼다. 조각으로 나뉘어 와도 된다."""
        progress = {"rest": "", "done": 0, "total": 0, "unit": "bytes", "seen": None}
        take = core.Flow._take_progress
        self.assertEqual(take(progress, "앞줄\n@@npay-pro"), "앞줄\n")  # 진행 줄일 수 있는 끝은 들고 있는다
        self.assertEqual(take(progress, "gress 10 40\n뒷줄\n"), "뒷줄\n")
        self.assertEqual((progress["done"], progress["total"]), (10, 40))
        self.assertEqual(take(progress, "\rProgress: 50%"), "\rProgress: 50%")  # 줄바꿈 없는 진행 표시는 바로 보낸다
        self.assertEqual(take(progress, "@@npay-progress 0 0\n"), "")
        self.assertEqual(progress["total"], 0)  # 전체 0은 진행 표시를 끝낸다
        self.assertEqual(take(progress, "@@npay-progress x y\n"), "@@npay-progress x y\n")  # 형식이 틀리면 그대로
        self.assertEqual(take(progress, "@@npay-progress 3 13 steps\n"), "")
        self.assertEqual((progress["done"], progress["total"], progress["unit"]), (3, 13, "steps"))
        self.assertEqual(take(progress, "@@npay-progress 1 2 parsecs\n"), "@@npay-progress 1 2 parsecs\n")
        flow = self.flow()
        flow._tick_progress("system_a", time.monotonic(), progress)
        self.assertEqual(flow.ui.tasks[-1][:3], ("tick", "system_a", 3 / 13))

    def test_run_turns_script_progress_into_task(self):
        flow = self.flow()
        code = ("import os, time; assert os.environ['NPAY_PROGRESS'] == '1'; "
                "print('@@npay-progress 512 1024', flush=True); time.sleep(1.3); "
                "print('@@npay-progress 1024 1024', flush=True); time.sleep(1.3); print('끝')")
        rc, out = flow.run([sys.executable, "-c", code], label="해시", capture=True)
        self.assertEqual((rc, out.strip()), (0, "끝"))
        ticks = [task for task in flow.ui.tasks if task[0] == "tick"]
        self.assertTrue(ticks)
        self.assertIn(1.0, [task[2] for task in ticks])
        self.assertNotIn("@@npay-progress", "".join(flow.ui.lines))

    def test_run_can_be_cancelled_only_when_allowed(self):
        flow = self.flow()
        flow.ui.cancel = True
        started = time.monotonic()
        with self.assertRaises(Cancelled):
            flow.run([sys.executable, "-c", "import time; time.sleep(30)"])
        self.assertLess(time.monotonic() - started, 10)
        rc, _ = flow.run([sys.executable, "-c", "pass"], cancellable=False)
        self.assertEqual(rc, 0)

    def test_write_needs_yes_and_fills_confirmation(self):
        with self.assertRaises(Abort):
            self.flow([False]).confirm_write("UNLOCK-SECCFG", "seccfg에 써요.")
        flow = self.flow([True])
        self.assertEqual(flow.confirm_write("UNLOCK-SECCFG", "seccfg에 써요."), "UNLOCK-SECCFG")
        self.assertIn("seccfg에 써요.", flow.ui.questions[-1])


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.session = self.dir / "session"
        self.session.mkdir()
        (self.session / "emmc_user_full.bin").write_bytes(bytes(3 << 20) + b"user")
        (self.session / "seccfg-before.bin").write_bytes(b"seccfg")
        (self.session / ".state").write_text("숨은 파일")

    def tearDown(self):
        self.tmp.cleanup()

    def test_sums_zip_and_unzip_round_trip(self):
        ticks = []
        archive.write_sums(self.session, ["emmc_user_full.bin", "seccfg-before.bin"], lambda d, t: ticks.append(d))
        self.assertEqual(ticks[-1], (3 << 20) + 4 + 6)
        with self.assertRaises(ValueError):
            archive.write_sums(self.session, ["seccfg-before.bin"], lambda d, t: None)
        self.assertEqual(set(archive.read_sums(self.session)), {"emmc_user_full.bin", "seccfg-before.bin"})

        dest = self.dir / "backups" / "npay-connect-SERIAL.zip"
        archive.make_zip(self.session, dest, lambda d, t: None, lambda d, t: None)
        with zipfile_names(dest) as names:
            self.assertIn("npay-connect-SERIAL/emmc_user_full.bin", names)
            self.assertNotIn("npay-connect-SERIAL/.state", names)
        restored = archive.unzip(dest, self.dir / "restored", lambda d, t: None)
        self.assertEqual((restored / "seccfg-before.bin").read_bytes(), b"seccfg")
        self.assertFalse((self.dir / "restored.part").exists())

    def test_zip_rejects_files_that_differ_from_sums(self):
        archive.write_sums(self.session, ["seccfg-before.bin"], lambda d, t: None)
        (self.session / "seccfg-before.bin").write_bytes(b"changed")
        dest = self.dir / "bad.zip"
        with self.assertRaises(ValueError):
            archive.make_zip(self.session, dest, lambda d, t: None, lambda d, t: None)
        self.assertFalse(dest.exists())
        self.assertFalse(dest.with_name("bad.zip.part").exists())

    def test_releases_newest_first(self):
        out = self.dir / "out"
        for name, variant, age in (("old", "gapps", 100), ("new", "vanilla", 0), ("broken", "gapps", 0)):
            d = out / name
            d.mkdir(parents=True)
            (d / "manifest.json").write_text(json.dumps({"variant": variant}))
            if name != "broken":
                (d / "system.img").write_bytes(b"x")
            stamp = time.time() - age
            import os
            os.utime(d / "manifest.json", (stamp, stamp))
        rows = archive.releases(out)
        self.assertEqual([p.name for p, _, _ in rows], ["new", "old"])
        self.assertEqual(rows[0][1]["variant"], "vanilla")

    def test_extract_7z(self):
        try:
            import py7zr
        except ImportError:
            self.skipTest("py7zr 없음")
        image = self.dir / "base.img"
        image.write_bytes(bytes(1 << 20))
        packed = self.dir / "base.7z"
        with py7zr.SevenZipFile(packed, "w") as z:
            z.write(image, "base.img")
        image.unlink()
        out = archive.extract_7z(packed, self.dir, lambda d, t: None)
        self.assertEqual(out, self.dir / "base.img")
        self.assertEqual(out.stat().st_size, 1 << 20)
        self.assertFalse((self.dir / ".extract-tmp").exists())


class zipfile_names:
    def __init__(self, path):
        import zipfile
        self.zf = zipfile.ZipFile(path)

    def __enter__(self):
        return self.zf.namelist()

    def __exit__(self, *exc):
        self.zf.close()


if __name__ == "__main__":
    unittest.main()
