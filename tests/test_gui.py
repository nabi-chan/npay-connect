"""설치 도우미 창(app.gui)의 호스트 테스트. 화면 없이(offscreen) 띄운다. PySide6가 없으면 건너뛴다."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import (
        QAbstractItemView, QApplication, QComboBox, QDialog, QDialogButtonBox, QLabel, QPushButton, QWidget,
    )
    from app import build_options, gui, gui_dialogs, gui_theme, gui_widgets, i18n, runner, toolchain
    from app.ui import Option
except ImportError:  # PySide6가 없는 Python
    gui = None

FIELDS = [
    Option("screen", "화면", [("on", "켬"), ("off", "끔")], "on", ""),
    Option("keyboard-languages", "키보드", [("ko", "한국어"), ("en-US", "영어"), ("ja", "일본어"), ("de", "독일어")],
           ["ko", "en-US"], "", True),
] if gui else []


def request(kind, **payload):
    return {"kind": kind, "event": threading.Event(), "result": None, **payload}


@unittest.skipIf(gui is None, "PySide6 없음")
class GuiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.saved_lang = i18n.language()

    def setUp(self):
        i18n.set_language("ko")
        # 실제 work/run-state.json(진행 중인 설치)에 기대지 않도록 빈 임시 경로를 쓴다.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        patch = mock.patch.object(gui.core, "STATE_PATH", Path(tmp.name) / "run-state.json")
        patch.start()
        self.addCleanup(patch.stop)
        self.logs = Path(tmp.name) / "logs"
        patch = mock.patch.object(gui, "LOGS_DIR", self.logs)
        patch.start()
        self.addCleanup(patch.stop)
        self.window = gui.MainWindow()

    def tearDown(self):
        self.window.worker = None  # 테스트가 실패해 실행 중 표시가 남아도 닫을 때 '창을 닫을까요?'를 묻지 않게
        self.window.close()
        i18n.set_language(self.saved_lang)

    def test_window_log_keeps_what_the_window_shows(self):
        """창 기록은 work/logs/window-*.log에도 남는다. 안내는 시각과 종류를 붙이고, 명령 출력은 그대로 쓴다."""
        w = self.window
        w.on_log("빌드를 시작해요.", "heading")
        w.on_log("kotlinc 오류\r\n", "output")
        w.on_log("진행 1%\r진행 2%", "output")
        w.on_log("빌드에 실패했어요.", "warn")
        files = list(self.logs.glob("window-*.log"))
        self.assertEqual(len(files), 1)  # 창 하나에 파일 하나
        lines = files[0].read_bytes().decode("utf-8").split("\n")  # \r도 그대로 남았는지 본다
        i = next(n for n, line in enumerate(lines) if line.endswith("heading] 빌드를 시작해요."))
        self.assertRegex(lines[i], r"^\[\d\d:\d\d:\d\d heading\] ")
        self.assertEqual(lines[i + 1:i + 3], ["kotlinc 오류", "진행 1%\r진행 2%"])
        self.assertRegex(lines[i + 3], r"^\[\d\d:\d\d:\d\d warn\] 빌드에 실패했어요\.$")  # 줄 중간에서 시작하지 않는다

    def test_window_log_keeps_recent_files(self):
        self.logs.mkdir(exist_ok=True)
        for i in range(25):
            (self.logs / f"window-20260101-0000{i:02d}-1.log").write_text("old", encoding="utf-8")
        log = gui.WindowLog()
        log.write("say", "새 창")
        self.assertEqual(len(list(self.logs.glob("window-*.log"))), gui.WindowLog.KEEP)
        self.assertFalse((self.logs / "window-20260101-000000-1.log").exists())  # 가장 오래된 것부터 지운다
        log.file.close()
        self.assertIn("새 창", Path(log.file.name).read_text(encoding="utf-8"))

    def test_output_rewrites_progress_line(self):
        w = self.window
        w.log.clear()
        w.on_log("어댑터를 다시 꽂아요.", "notice")
        w.on_log("Progress: 10%\rProgress: 20%", "output")
        w.on_log("\rProgress: 30%\n완료\n", "output")
        lines = w.log.toPlainText().splitlines()
        self.assertIn("Progress: 30%", lines)
        self.assertNotIn("Progress: 20%", lines)
        self.assertEqual(lines[-1], "완료")
        self.assertFalse(w.notice.isHidden())
        # Windows 프로그램의 \r\n은 줄바꿈이다. 진행 줄로 보면 줄이 지워져 빈 줄만 남았다.
        w.on_log("BROM 연결\r\nDA 보내기\r\n", "output")
        self.assertEqual(w.log.toPlainText().splitlines()[-2:], ["BROM 연결", "DA 보내기"])
        # 명령 출력은 앞의 안내 문구 색을 물려받지 않는다.
        block = w.log.document().findBlock(w.log.toPlainText().index("Progress: 30%"))
        notice_color = gui_theme.theme()["amber_ink"].lower()
        self.assertNotEqual(block.begin().fragment().charFormat().foreground().color().name(), notice_color)
        # 세션 이벤트에도 남는다.
        kinds = [e["kind"] for e in w.events.since(0)[0]]
        self.assertIn("notice", kinds)
        self.assertIn("output", kinds)

    def test_options_dialog_defaults_and_multi(self):
        dialog = gui_dialogs.OptionsDialog(self.window, "ROM 빌드 옵션", FIELDS)
        self.assertEqual(dialog.result_values(), {"screen": "on", "keyboard-languages": ["ko", "en-US"]})
        multi = dialog.multis["keyboard-languages"]
        multi.search.setText("일본")  # 검색은 보이는 항목만 거른다
        hidden = [multi.list.item(i).isHidden() for i in range(multi.list.count())]
        self.assertEqual(hidden, [True, True, False, True])
        multi.set_selected(["ja", "ko"])
        self.assertEqual(dialog.result_values()["keyboard-languages"], ["ko", "ja"])  # choices 순서
        multi.search.clear()
        rect = multi.list.visualItemRect(multi.list.item(3))  # 줄을 한 번 누르면 한 번만 바뀐다
        QTest.mouseClick(multi.list.viewport(), Qt.LeftButton, pos=rect.center())
        self.assertEqual(dialog.result_values()["keyboard-languages"], ["ko", "ja", "de"])
        multi.set_selected([])
        self.assertFalse(dialog.ok.isEnabled())  # 하나 이상 골라야 한다
        multi.set_selected(["de"])
        self.assertTrue(dialog.ok.isEnabled())

    def test_options_dialog_has_no_help_text(self):
        """빌드 옵션은 드롭다운과 체크 목록만 두고 설명 줄은 두지 않는다."""
        fields = build_options.BUILD_OPTIONS()
        dialog = gui_dialogs.OptionsDialog(self.window, "ROM", fields)
        self.assertEqual(sorted(dialog.combos), ["adb", "hw-test", "lineage", "play", "screen-timeout",
                                                 "setup", "system-language"])
        self.assertEqual(dialog.combos["lineage"].currentData(), "22.2")  # 검증된 버전이 기본
        self.assertEqual((dialog.combos["setup"].currentData(), dialog.combos["system-language"].currentData()),
                         ("normal", "ko-KR"))  # 기본: 설정 마법사 그대로, 한국어
        self.assertEqual(dialog.combos["hw-test"].currentData(), "exclude")  # 점검 앱은 기본으로 넣지 않는다
        self.assertTrue(all(isinstance(c, QComboBox) for c in dialog.combos.values()))
        self.assertEqual([f.help for f in fields], [""] * len(fields))
        self.assertFalse(dialog.multis["keyboard-languages"].count.isVisibleTo(dialog))
        self.assertEqual([dialog.combos["play"].itemData(i) for i in range(2)], ["include", "exclude"])

    def test_danger_ask_is_warning(self):
        req = request("ask", question="계속 켜 둘까요?", default=False, danger=True)
        box, read = self.window._dialog(req)
        self.assertIsInstance(box, gui_dialogs.MessageDialog)
        self.assertEqual(box.kind, "danger")  # 빨간 삼각형
        self.assertEqual(box.default_button().text(), gui.t("common.no"))
        self.assertEqual(box.text.objectName(), "messageDanger")  # 빨간 문장
        box.show()
        self.app.processEvents()
        self.assertEqual(box.text.palette().color(box.text.foregroundRole()).name(), gui_theme.theme()["red"].lower())
        yes = box.buttons["yes"]
        self.assertEqual(yes.objectName(), "danger")  # 위험한 쪽은 빨간 외곽선, 기본(아니요)은 초록
        self.assertEqual(box.default_button().objectName(), "primary")
        box.reject()  # Esc는 '아니요'
        self.assertEqual(read(), (False, False))
        box.close()

    def test_ask_dialog_yes_and_layout(self):
        """일반 질문은 파란 물음표, 기본 '예'가 초록이다. 버튼 줄은 다른 대화상자처럼 QDialogButtonBox다."""
        req = request("ask", question="진행할까요?", default=True)
        box, read = self.window._dialog(req)
        self.assertEqual(box.kind, "question")
        self.assertEqual(box.text.objectName(), "message")
        self.assertEqual(box.default_button(), box.buttons["yes"])
        self.assertEqual(box.buttons["yes"].objectName(), "primary")
        self.assertEqual(box.buttons["no"].objectName(), "")
        self.assertIsNotNone(box.findChild(QDialogButtonBox))
        self.assertEqual(box.layout_.contentsMargins().left(), 24)  # BaseDialog와 같은 여백
        box.buttons["yes"].click()
        self.assertEqual(read(), (True, False))

    def test_message_icons_are_drawn(self):
        """아이콘은 종류마다 직접 그린다: info 초록, question 파랑, warning 앰버, danger 빨강."""
        tk = gui_theme.theme()
        for kind, color in (("info", "green"), ("question", "blue"), ("warning", "amber"), ("danger", "red")):
            image = gui_theme.message_pixmap(28, kind).toImage()
            self.assertEqual(image.pixelColor(14, 24).name(), tk[color].lower(), kind)

    def test_build_options_from_core(self):
        fields = build_options.BUILD_OPTIONS()
        dialog = gui_dialogs.OptionsDialog(self.window, "ROM", fields)
        values = dialog.result_values()
        self.assertEqual(values, {f.key: f.default for f in fields})
        self.assertIn("ko", values["keyboard-languages"])

    def test_options_request_round_trip(self):
        req = request("options", title="옵션", fields=FIELDS)

        def fake_exec(dialog):
            combo = dialog.combos["screen"]
            combo.setCurrentIndex(combo.findData("off"))
            dialog.accept()
            return QDialog.Accepted
        original = gui_dialogs.OptionsDialog.exec
        gui_dialogs.OptionsDialog.exec = fake_exec
        try:
            self.window.on_request(req)
        finally:
            gui_dialogs.OptionsDialog.exec = original
        self.assertTrue(req["event"].is_set())
        self.assertEqual(req["result"], {"screen": "off", "keyboard-languages": ["ko", "en-US"]})

    def test_remote_answer_closes_dialog(self):
        """터미널(세션)이 답하면 열린 대화상자가 닫히고 그 값으로 이어 간다."""
        w = self.window
        req = request("options", title="옵션", fields=FIELDS)
        replies = []

        def answer():
            status = w.handle_remote("status", {})
            q = status["question"]
            self.assertEqual(q["kind"], "options")
            self.assertTrue(q["fields"][1]["multi"])
            bad = {"op": "answer", "args": {"id": q["id"], "value": {"keyboard-languages": []}},
                   "event": threading.Event(), "reply": None}
            w.on_remote(bad)
            replies.append(bad["reply"])
            good = {"op": "answer", "args": {"id": q["id"], "value": {"screen": "off", "keyboard-languages": ["de"]}},
                    "event": threading.Event(), "reply": None}
            w.on_remote(good)
            replies.append(good["reply"])
        QTimer.singleShot(50, answer)
        w.on_request(req)  # 대화상자가 열리고, 위의 답이 닫는다
        self.assertFalse(replies[0]["ok"])
        self.assertTrue(replies[1]["ok"])
        self.assertEqual(req["result"], {"screen": "off", "keyboard-languages": ["de"]})
        self.assertIsNone(w.pending)

    def test_remote_cancel_and_ask(self):
        w = self.window
        req = request("ask", question="진행할까요?", default=True)
        QTimer.singleShot(50, lambda: w.remote_answer(w.pending["id"], False, False))
        w.on_request(req)
        self.assertIs(req["result"], False)
        req = request("choose", question="고르세요", options=["a", "b"], default=0)
        QTimer.singleShot(50, lambda: w.remote_answer(w.pending["id"], None, True))
        w.on_request(req)
        self.assertTrue(req.get("cancelled"))

    def test_steps_states_and_current(self):
        w = self.window
        self.assertEqual(w.step_list.count(), len(gui.core.STEP_NAMES))
        w.on_steps({"setup": "done", "test": "failed", "unlock": "running"}, "unlock")
        items = {w.step_list.item(i).data(gui_widgets.STEP_ROLE): w.step_list.item(i) for i in range(w.step_list.count())}
        self.assertEqual(items["setup"].data(gui_widgets.STATE_ROLE), "done")
        self.assertEqual(items["test"].data(gui_widgets.STATE_ROLE), "failed")
        self.assertTrue(items["unlock"].data(gui_widgets.CURRENT_ROLE))
        self.assertEqual(items["build"].data(gui_widgets.STATE_ROLE), "pending")
        self.assertEqual(w.pulse_timer.isActive(), gui_theme.motion_allowed())  # 진행 중 LED만 깜빡인다
        w.on_steps({}, "backup", idle=True)
        self.assertEqual(items["backup"].data(gui_widgets.STATE_ROLE), "next")
        self.assertEqual(w.handle_remote("status", {})["steps"]["backup"], "next")
        self.assertFalse(w.pulse_timer.isActive())

    def test_overall_heading_and_progress_bar(self):
        """위에는 지금 단계, 가운데에는 전체 진행 막대 하나와 퍼센트를 둔다. 단계의 남은 시간은 쓰지 않는다."""
        w = self.window
        self.assertFalse(w.task_row.isHidden())  # 막대는 늘 보인다
        self.assertFalse(hasattr(w, "meter") or hasattr(w, "percent_label"))  # 왼쪽 미터와 퍼센트는 없다
        w.worker = object()
        w.last_step = None
        w.on_overall(0.46, 3, 5470, 180, 2900)
        self.assertEqual(w.step_index.text(), "4/7")
        self.assertEqual(w.step_title.text(), gui.core.step_title("unlock"))
        self.assertEqual(w.task_label.text(), gui.core.step_title("unlock"))  # 작업이 없으면 단계 이름
        self.assertEqual(w.eta_label.text(), "")  # 단계의 남은 시간은 보이지 않는다
        self.assertEqual(w.task_bar.value(), 460)
        self.assertEqual(w.task_info.text(), "46%")
        # 이 단계에서 90초 지났으면 단계 몫(180 / 전체 예상 5370초)의 절반만큼 더 찬다.
        w.step_clock = (time.monotonic() - 90, 180)
        w._tick()
        total = 2900 / (1 - 0.46)
        self.assertAlmostEqual(w.task_bar.value() / 1000, 0.46 + 180 / total * 0.5, places=2)
        self.assertEqual(w.eta_label.text(), "")
        # 작업 진행도를 알면 그 값을 쓰고, 막대는 한 단계 안에서 줄어들지 않는다.
        w.on_task_start("seccfg", 90, "command")
        self.assertEqual(w.task_label.text(), "seccfg")
        w.on_task("seccfg", 0.8, 30, 58, "")
        self.assertAlmostEqual(w.task_bar.value() / 1000, 0.46 + 180 / total * 0.8, places=2)
        before = w.task_bar.value()
        w.on_task("seccfg", 0.1, 31, 58, "")
        self.assertEqual(w.task_bar.value(), before)
        self.assertEqual(w.task_info.text(), f"{before / 10:.0f}%")
        self.assertIn("10.0%", w.handle_remote("status", {})["task"]["info"])  # 터미널에는 작업 진행률도 싣는다
        w.on_task_done("seccfg", 40, True)
        self.assertEqual(w.task_label.text(), gui.core.step_title("unlock"))
        w.worker = None

    def test_start_page_language_and_output_folder(self):
        """체크포인트가 없으면 시작 화면에서 언어와 산출물 폴더를 고르고 본 화면으로 간다."""
        import tempfile
        from unittest import mock
        tmp = tempfile.TemporaryDirectory()
        saved = i18n.SETTINGS
        i18n.SETTINGS = Path(tmp.name) / "settings.json"
        state = Path(tmp.name) / "run-state.json"
        try:
            with mock.patch.object(gui.core, "STATE_PATH", state):
                w = gui.MainWindow()
                page = w.start_page
                self.assertIs(w.stack.currentWidget(), page)
                self.assertFalse(hasattr(w, "language_switch"))  # 머리글의 언어 전환은 없다
                page.language_buttons["en"].click()
                self.assertEqual(i18n.language(), "en")
                self.assertEqual(page.start_button.text(), "Start")
                page.folder.setText(str(gui.core.ROOT / "work" / "out"))
                page.start_button.click()
                self.assertFalse(page.error.isHidden())  # 프로그램 폴더 안은 안 된다
                self.assertIs(w.stack.currentWidget(), page)
                page.folder.setText(str(Path(tmp.name) / "out"))
                self.assertEqual(Path(page.tools.text()), toolchain.TEMP)  # 지금 쓰는 도구 폴더
                page.tools.setText(str(gui.core.ROOT / "work" / "tools"))
                page.start_button.click()
                self.assertFalse(page.error.isHidden())  # 도구 폴더도 프로그램 폴더 안은 안 된다
                page.tools.setText(str(Path(tmp.name) / "tools"))
                with mock.patch.object(gui.folders, "set_tools_dir") as set_tools:
                    page.start_button.click()
                set_tools.assert_called_once_with((Path(tmp.name) / "tools").resolve())
                self.assertIs(w.stack.currentWidget(), w.main_page)
                self.assertEqual(gui.core.State(state).get("output_dir"), str((Path(tmp.name) / "out").resolve()))
                self.assertEqual(i18n.saved_language(), "en")
                w.close()
                self.assertIs(gui.MainWindow().stack.currentWidget().__class__, QWidget)  # 다음부터는 본 화면
        finally:
            i18n.SETTINGS = saved
            tmp.cleanup()

    def test_temp_paths_become_links(self):
        """OS 임시 폴더 경로는 <임시 폴더>/…로 줄이고, 누르면 그 폴더를 연다. 조사와 끝 마침표는 경로가 아니다."""
        base = tempfile.gettempdir()
        path = os.path.join(base, "npay-connect", "downloads", "gsi")
        temp = gui.t("main.temp_folder")
        parts = gui_widgets.split_temp_paths(f"{path}에 받았어요.")
        self.assertEqual(parts, [(temp + path[len(base):], path), ("에 받았어요.", None)])
        self.assertEqual(gui_widgets.shorten_temp_paths(f"'{base}'"), f"'{temp}'")
        self.assertEqual(gui_widgets.split_temp_paths(base + "2/x"), [(base + "2/x", None)])  # 이름이 이어지면 다른 폴더
        self.assertEqual(gui_widgets.split_temp_paths("/usr/bin"), [("/usr/bin", None)])

        w = self.window
        w.on_log(f"받는 곳: {path}", "say")
        self.assertIn(f"받는 곳: {temp}", w.log.toPlainText())
        self.assertNotIn(base, w.log.toPlainText())
        w.append_output(f"saved {path}/x.7z\n")
        self.assertIn(f"saved {temp}", w.log.toPlainText())
        block = w.log.document().lastBlock().previous()
        anchors = []
        it = block.begin()
        while not it.atEnd():
            if it.fragment().charFormat().isAnchor():
                anchors.append(it.fragment().charFormat().anchorHref())
            it += 1
        self.assertEqual(anchors, [path + "/x.7z"])

        label = gui_widgets.wrap_label(f"{path}에 있어요")
        self.assertEqual(label.textFormat(), Qt.RichText)
        self.assertIn(f'href="{path}"', label.text())
        self.assertNotIn(base + "<", label.text())
        with mock.patch.object(gui_widgets.QDesktopServices, "openUrl") as opened:
            label.linkActivated.emit(path)
            gui_widgets.open_folder(path + "/없는파일.7z")
        self.assertEqual(opened.call_count, 2)
        self.assertEqual(gui_widgets.wrap_label("그냥 글").textFormat(), Qt.PlainText)

    def test_work_bar_only_while_progress_is_known(self):
        """진행률을 아는 작업 동안만 전체 막대 아래 작업 막대가 보이고, 크기·속도·남은 시간을 쓴다."""
        w = self.window
        self.assertTrue(w.work_bar.isHidden())
        w.on_task_start("해시 계산", 0, "file")
        w.on_task("해시 계산", None, 1, None, "")
        self.assertTrue(w.work_bar.isHidden())
        w.on_task("해시 계산", 0.25, 30, 90, "1.0 GB/4.0 GB · 32.0 MB/s")
        self.assertFalse(w.work_bar.isHidden())
        self.assertEqual(w.work_bar.value(), 250)
        self.assertEqual(w.work_info.text(), "1.0 GB/4.0 GB · 32.0 MB/s · " + gui.t("main.task_remaining", duration=runner.fmt_dur(90)))
        w.on_task_done("해시 계산", 120, True)
        self.assertTrue(w.work_bar.isHidden())
        self.assertEqual(w.work_info.text(), "")
        w.on_task_start("다운로드", 0, "download")  # 다운로드는 지금처럼 윗줄에만 보여 준다
        w.on_task("다운로드", 0.5, 3, 3, "10 MB/s")
        self.assertTrue(w.work_bar.isHidden())

    def test_no_eta_at_top_right(self):
        """오른쪽 위에는 남은 시간을 쓰지 않는다. 쉬는 중에도, 진행 중에도 비어 있다."""
        w = self.window
        w.on_overall(0.2, 1, 0, 120, 600)
        self.assertEqual(w.eta_label.text(), "")
        w.worker = object()
        w.on_overall(0.2, 1, 0, 120, 600)
        w._tick()
        self.assertEqual(w.eta_label.text(), "")
        w.worker = None

    def test_download_task_line(self):
        w = self.window
        w.on_task_start("HeliBoard_4.2-release.apk", 120, "download")
        w.on_task("HeliBoard_4.2-release.apk", 0.5, 3, 80, "1.2MB/s")
        self.assertEqual(w.task_label.text(), "HeliBoard_4.2-release.apk")
        self.assertEqual(w.task_info.text(),
                         "1.2MB/s · " + gui.t("main.task_remaining", duration=runner.fmt_dur(80)))

    def test_stop_disabled_while_writing(self):
        w = self.window
        w.worker = object()  # 실행 중인 것처럼
        w.on_busy(False)
        self.assertFalse(w.action_button.isEnabled())
        self.assertEqual(w.stop_hint.text(), gui.t("main.stop_button.writing"))  # 왜 못 누르는지 옆에 적는다
        w.on_busy(True)
        self.assertTrue(w.action_button.isEnabled())
        self.assertEqual(w.action_button.text(), gui.t("main.stop_button"))
        self.assertEqual(w.stop_hint.text(), "")
        w.worker = None
        w.update_buttons()

    def test_one_action_button(self):
        """버튼은 '이전'과 '다음/멈춤' 둘이고(쉬면 '다음', 진행 중이면 '멈춤'), 단계 목록은 고를 수 없다(툴팁은 남는다)."""
        w = self.window
        buttons = [b for b in w.main_page.findChildren(QPushButton) if b.isVisibleTo(w.main_page)]
        self.assertCountEqual(buttons, [w.back_button, w.action_button])
        self.assertEqual(w.action_button.objectName(), "primary")
        self.assertEqual(w.step_list.selectionMode(), QAbstractItemView.NoSelection)
        w.step_list.setCurrentRow(2)
        self.assertEqual(w.step_list.selectedItems(), [])
        self.assertIn(gui.core.step_detail("dump"), w.step_list.item(2).toolTip())

    def state_window(self, data):
        """체크포인트(data, None이면 없음)를 둔 임시 경로로 창을 만든다."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        state = Path(tmp.name) / "run-state.json"
        if data is not None:
            state.write_text(json.dumps(data), encoding="utf-8")
        patch = mock.patch.object(gui.core, "STATE_PATH", state)
        patch.start()
        self.addCleanup(patch.stop)
        w = gui.MainWindow()
        self.addCleanup(w.close)
        return w, state

    def test_back_button_moves_checkpoint_back(self):
        """'이전'은 왼쪽 아래, '다음'은 오른쪽 아래에 있고, 이전은 체크포인트의 다음 단계를 하나 앞으로 옮긴다."""
        data = {"output_dir": "/tmp/out", "next": "backup", "step_setup": "done", "step_test": "done",
                "step_dump": "done", "step_unlock": "done", "unlock_confirmed": True}
        w, state = self.state_window(data)
        w.continue_pending = False  # 뜰 때 묻는 '계속하시겠습니까?'는 다른 테스트에서 본다
        w.resize(900, 640)
        w.show()
        QApplication.processEvents()
        back, action = w.back_button, w.action_button
        self.assertLess(back.mapTo(w, back.rect().topLeft()).x(), action.mapTo(w, action.rect().topLeft()).x())
        self.assertGreater(action.mapTo(w, action.rect().topRight()).x(), w.width() * 3 // 4)
        self.assertEqual(back.text(), "이전")
        self.assertTrue(back.isEnabled())
        asked = []

        def answer(choice):
            def fake_exec(dialog):
                asked.append(dialog.title.text())
                dialog.choice = choice
                return 0
            return fake_exec
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer("no")):  # 언락은 기기에 쓰는 단계라 묻는다
            w.on_back()
        self.assertEqual(asked, ["기기에 쓰는 단계로 돌아갈까요?"])
        self.assertEqual(json.loads(state.read_text())["next"], "backup")
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer("yes")):
            w.on_back()
        saved = json.loads(state.read_text())
        self.assertEqual(saved["next"], "unlock")
        self.assertNotIn("step_unlock", saved)
        self.assertTrue(saved["unlock_confirmed"])  # 하위 단계 기록은 남겨 다시 할 때 확인만 한다
        self.assertIn(gui.core.step_title("unlock"), action.text())
        asked.clear()
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer("yes")):  # 쓰지 않는 단계는 묻지 않는다
            w.on_back()
            w.on_back()
            w.on_back()
        self.assertEqual(asked, [])
        self.assertEqual(json.loads(state.read_text())["next"], "setup")
        self.assertFalse(back.isEnabled())  # 1단계에서는 더 돌아갈 곳이 없다
        w.on_back()
        self.assertEqual(json.loads(state.read_text())["next"], "setup")
        # 다 끝난 흐름에서는 마지막 단계로 돌아간다.
        w, state = self.state_window({"output_dir": "/tmp/out", "next": "finished", "finished_at": "2026-12-14 13:00",
                                      "step_install": "done"})
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer("yes")):
            w.on_back()
        saved = json.loads(state.read_text())
        self.assertEqual(saved["next"], "install")
        self.assertNotIn("finished_at", saved)
        self.assertNotIn("step_install", saved)
        # 진행 중에는 누를 수 없다.
        w.worker = object()
        w.update_buttons()
        self.assertFalse(w.back_button.isEnabled())
        w.worker = None

    def test_next_button_follows_checkpoint(self):
        w, _ = self.state_window(None)
        self.assertEqual(w.action_button.text(), gui.t("main.next_button", number=1, title=gui.core.step_title("setup")))
        self.assertEqual(w.action_button.text(), "다음: 1. " + gui.core.step_title("setup"))
        w, _ = self.state_window({"output_dir": "/tmp/out", "next": "unlock", "step_dump": "done"})
        self.assertEqual(w.action_button.text(), "다음: 4. " + gui.core.step_title("unlock"))
        self.assertTrue(w.action_button.isEnabled())
        w, _ = self.state_window({"output_dir": "/tmp/out", "next": "finished", "finished_at": "2026-12-13 10:00"})
        self.assertTrue(w.action_button.isEnabled())  # 다 끝났으면 '처음으로'가 된다
        self.assertEqual(w.action_button.text(), "처음으로")
        self.assertEqual(w.step_title.text(), gui.t("main.finished_all"))
        self.assertEqual(w.task_bar.value(), 1000)
        self.assertEqual(w.task_info.text(), "100%")

    def test_restart_after_finishing(self):
        """다 마친 뒤 '처음으로'는 진행 기록을 지울지 묻고(기본 아니요), 예면 체크포인트를 지우고 시작 화면으로 간다."""
        w, state = self.state_window({"output_dir": "/tmp/out", "next": "finished", "finished_at": "2026-12-13 10:00",
                                      "step_install": "done"})
        asked = []

        def answer(choice):
            def fake_exec(dialog):
                asked.append((dialog.kind, dialog.title.text()))
                dialog.choice = choice
                return 0
            return fake_exec
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer("no")), mock.patch.object(w, "start") as start:
            w.on_action()
            start.assert_not_called()  # 다 끝난 흐름에서 '다음'을 시작하지 않는다
        self.assertEqual(asked, [("warning", "진행 기록을 지울까요?")])
        self.assertTrue(state.exists())
        self.assertIs(w.stack.currentWidget(), w.main_page)
        w.events.add("say", "지난 기록")
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer("yes")):
            w.on_action()
        self.assertFalse(state.exists())
        self.assertIs(w.stack.currentWidget(), w.start_page)
        self.assertNotIn("지난 기록", [e["text"] for e in w.events.since(0)[0]])
        self.assertEqual(w.action_button.text(), "다음: 1. " + gui.core.step_title("setup"))

    def test_next_runs_one_step_with_worker(self):
        """'다음'은 Worker(mode="next")를 띄운다. 한 단계를 마치면 기록에 한 줄만 남기고 대화상자는 띄우지 않는다."""
        w, _ = self.state_window({"output_dir": "/tmp/out", "next": "test", "step_setup": "done"})
        with mock.patch.object(gui, "Worker") as worker, \
                mock.patch.object(gui_dialogs.MessageDialog, "exec", return_value=0) as shown:
            w.action_button.click()
            self.assertEqual(worker.call_args.args[2], "next")
            self.assertTrue(w.tick_timer.isActive())
            self.assertEqual(w.action_button.text(), gui.t("main.stop_button"))  # 진행 중에는 같은 버튼이 멈춤
            self.assertEqual(w.action_button.objectName(), "danger")
            self.assertTrue(w.action_button.isEnabled())
            w.action_button.click()
            self.assertTrue(w.cancel_event.is_set())
            self.assertFalse(w.action_button.isEnabled())  # 멈추는 중에는 다시 못 누른다
            message = gui.t("main.finished_step", number=2, title=gui.core.step_title("test"))
            w.on_finished("step", message)
            self.assertEqual(shown.call_count, 0)
            self.assertIn(message, w.log.toPlainText())
            self.assertFalse(w.tick_timer.isActive())
            for status in ("done", "stopped", "error"):  # 전부 완료, 멈춤, 오류는 대화상자로 알린다
                w.start("next")
                w.on_finished(status, "x")
            self.assertEqual(shown.call_count, 3)

    def test_worker_next_mode_runs_single_step(self):
        flow = mock.Mock(uninstall_pending=False)
        flow.plan_start.return_value = "dump"
        flow.next_step.return_value = "unlock"
        got = []
        with mock.patch.object(gui.core, "Flow", return_value=flow), mock.patch.object(gui.env, "refresh"):
            worker = gui.Worker(gui.Bridge(), threading.Event(), "next")
            worker.finished_with.connect(lambda *a: got.append(a))
            worker.run()
            flow.plan_start.assert_called_with("next", None)
            flow.run_flow.assert_called_with("dump", single=True)
            self.assertEqual(got[-1], ("step", gui.t("main.finished_step", number=3, title=gui.core.step_title("dump"))))
            flow.next_step.return_value = "finished"  # 마지막 단계까지 마쳤다
            worker.run()
            self.assertEqual(got[-1], ("done", gui.t("main.finished_all")))
            worker = gui.Worker(gui.Bridge(), threading.Event(), "resume")  # 세션의 resume은 끝까지 간다
            worker.finished_with.connect(lambda *a: got.append(a))
            worker.run()
            flow.run_flow.assert_called_with("dump", single=False)

    def test_continue_question_on_open(self):
        """진행 중인 체크포인트가 있으면 창이 뜬 직후 '계속하시겠습니까?'를 묻는다."""
        data = {"output_dir": "/tmp/out", "next": "unlock", "step_dump": "done"}
        w, state = self.state_window(data)
        asked = []

        def answer(choice):
            def fake_exec(dialog):
                asked.append((dialog.kind, dialog.title.text()))
                dialog.choice = choice
                return 0
            return fake_exec
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer("yes")), mock.patch.object(w, "start") as start:
            w.ask_continue()
            start.assert_called_once_with("next")
        self.assertEqual(asked[-1], ("question", "계속하시겠습니까?"))
        self.assertTrue(state.exists())
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer(None)):  # Esc는 아무것도 하지 않는다
            w.ask_continue()
        self.assertTrue(state.exists())
        self.assertIs(w.stack.currentWidget(), w.main_page)
        w.events.add("say", "지난 기록")
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer("no")):  # 확인에서도 아니요면 그대로 둔다
            w.ask_continue()
        self.assertEqual(asked[-1], ("warning", "진행 기록을 지울까요?"))
        self.assertTrue(state.exists())
        self.assertIs(w.stack.currentWidget(), w.main_page)
        choices = iter(["no", "yes"])

        def no_then_yes(dialog):
            dialog.choice = next(choices)
            return 0
        with mock.patch.object(gui_dialogs.MessageDialog, "exec", no_then_yes):
            w.ask_continue()
        self.assertFalse(state.exists())  # 체크포인트만 지우고 시작 화면으로
        # 터미널 attach에 지운 기록이 다시 나오지 않는다(새로 보여 준 사용법만 남는다)
        self.assertEqual([e["text"] for e in w.events.since(0)[0]], [gui.t("guide.usage")])
        self.assertIs(w.stack.currentWidget(), w.start_page)
        # 다 끝났거나 체크포인트가 없으면 묻지 않는다.
        asked.clear()
        for data in ({"output_dir": "/tmp/out", "next": "finished"}, None):
            w, _ = self.state_window(data)
            with mock.patch.object(gui_dialogs.MessageDialog, "exec", answer("yes")):
                w.ask_continue()
        self.assertEqual(asked, [])
        i18n.set_language("en")
        self.assertEqual(gui.t("main.continue_title"), "Continue where you left off?")

    def test_remote_start_closes_continue_question(self):
        w, _ = self.state_window({"output_dir": "/tmp/out", "next": "unlock", "step_dump": "done"})
        with mock.patch.object(gui, "Worker"):
            QTimer.singleShot(50, lambda: w.start("resume"))
            w.ask_continue()  # 대화상자가 열리고, 터미널의 시작이 닫는다
            self.assertIsNone(w.continue_dialog)
            self.assertIsNotNone(w.worker)
            w.worker = None

    def test_options_labels_line_up_with_dropdowns(self):
        """드롭다운은 같은 폭이고, 라벨은 드롭다운의 세로 가운데에 있다."""
        dialog = gui_dialogs.OptionsDialog(self.window, "ROM", build_options.BUILD_OPTIONS())
        dialog.show()
        self.app.processEvents()
        combos = list(dialog.combos.values())
        self.assertTrue(all(isinstance(c, gui_widgets.Combo) for c in combos))
        self.assertEqual(len({c.width() for c in combos}), 1)
        self.assertGreaterEqual(min(c.height() for c in combos), 40)
        for combo in combos:
            label = next(lb for lb in dialog.findChildren(QLabel) if lb.buddy() is combo)
            self.assertLessEqual(abs(label.geometry().center().y() - combo.geometry().center().y()), 1)
        dialog.close()

    def test_app_icon_is_drawn(self):
        icon = gui_theme.app_icon()
        self.assertFalse(icon.isNull())
        image = gui_theme.app_pixmap(32).toImage()
        self.assertEqual(image.pixelColor(16, 2).name(), gui_theme.MARK_COLORS["body"].lower())  # 초록 바탕
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)  # 둥근 모서리 밖은 투명


if __name__ == "__main__":
    unittest.main()
