"""창 화면 (PySide6). NpayConnect.sh(macOS)와 NpayConnect.ps1(Windows)이 터미널 없이 `python -m app.gui`로 띄운다.

흐름(core.Flow)은 작업 스레드에서 돈다. 질문은 신호로 메인 스레드에 넘겨 대화상자로 묻고, 답이 올 때까지
작업 스레드가 기다린다. 화면 갱신도 모두 신호로 넘긴다.

모양은 Fusion 스타일 위에 THEMES의 색 토큰으로 만든 스타일시트를 얹는다. 그래서 macOS와 Windows에서 같게
보인다. OS의 색상 모드(다크·라이트)를 따르고, NPAY_THEME=dark|light로 정할 수도 있다.

창이 켜져 있는 동안 app.session의 세션 서버를 열어 터미널(app.cli)이 상태를 보고, 질문에 답하고,
시작·멈춤을 할 수 있게 한다. 터미널이 답하면 열려 있던 대화상자는 닫힌다.
문구는 app/locales의 main·dialog·guide 화면에 있다. 창에서 언어를 바꾸면 work/settings.json에 남긴다.
"""
import html
import json
import math
import os
import re
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, QSizeF, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QFontDatabase, QGuiApplication, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap,
    QTextBlockFormat, QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QSizePolicy, QStackedWidget, QStyle, QStyleFactory, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from . import core, env, folders, runner, session, toolchain
from .i18n import LANGUAGES, language, set_language, t
from .ui import UI, Abort, Cancelled

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
LOG_FILE = core.ROOT / "work" / "gui.log"
LOGS_DIR = core.ROOT / "work" / "logs"  # 창 기록. 시리얼 같은 단말 정보가 들어갈 수 있어 저장소 밖(gitignore)에 둔다.

# 색 토큰. 컴포넌트는 hex를 직접 쓰지 않고 이 이름만 쓴다.
# 재료는 단말의 카드 리더 LED(MSR 파랑, IC 초록)와 어댑터를 다시 꽂는 손작업(앰버)이다.
# 글자 대비는 바탕(bench·panel) 위에서 4.5:1 이상이다. 라이트의 초록 바탕 버튼 글자는 흰색이면 3.5:1이라 ink를 쓴다.
# edge는 입력 칸 테두리(3:1), amber_ink는 앰버를 글자로 쓸 때의 색이다.
THEMES = {
    "light": {
        "bench": "#EEF0F3", "panel": "#FFFFFF", "well": "#F6F7F9",
        "ink": "#1B1F27", "muted": "#5E6673", "faint": "#A3AAB5",
        "rule": "#D5DAE1", "edge": "#8A929F", "hover": "#E4E7EC",
        "blue": "#2C5BFF", "blue_soft": "#E8EEFF", "selection": "#CCD8FF",
        "green": "#149E5B", "green_hover": "#1DB06A", "green_pressed": "#118A4F", "on_green": "#1B1F27",
        "amber": "#C98200", "amber_soft": "#FFF3D6", "amber_ink": "#8A5A00",
        "red": "#D23B3B", "red_soft": "#FDECEC", "on_red": "#FFFFFF",
    },
    "dark": {
        "bench": "#16191F", "panel": "#1E2229", "well": "#191C22",
        "ink": "#E6E9EE", "muted": "#9AA3B0", "faint": "#5C6470",
        "rule": "#2D333C", "edge": "#646D7B", "hover": "#272C35",
        "blue": "#6E8CFF", "blue_soft": "#252E4A", "selection": "#2F3D6B",
        "green": "#2FC07A", "green_hover": "#4ACD8C", "green_pressed": "#27A468", "on_green": "#16191F",
        "amber": "#F0B43C", "amber_soft": "#2E2512", "amber_ink": "#F0B43C",
        "red": "#F0645A", "red_soft": "#3A2224", "on_red": "#16191F",
    },
}
TOKENS = dict(THEMES["light"])  # apply_theme()가 고른 토큰으로 바꾼다.

STEP_ROLE, STATE_ROLE, CURRENT_ROLE, NUMBER_ROLE = Qt.UserRole, Qt.UserRole + 1, Qt.UserRole + 2, Qt.UserRole + 3



# ------------------------------------------------------------------ 테마

_FAMILIES = {}


def families(*candidates):
    """설치된 글꼴만 남긴다. 없는 이름을 넘기면 Qt가 글꼴 목록 전체를 다시 훑느라 느려진다."""
    if candidates not in _FAMILIES:
        installed = set(QFontDatabase.families())
        _FAMILIES[candidates] = [f for f in candidates if f in installed]
    return _FAMILIES[candidates]


# 글자 크기 배율. 이 다섯 값만 쓴다.
SIZE_SMALL, SIZE_BODY, SIZE_LEAD, SIZE_HEAD, SIZE_HERO = 12, 14, 17, 21, 26


def ui_font(pixel=SIZE_BODY, weight=QFont.Normal):
    """시스템 산세리프. 라틴은 SF(macOS)·Segoe UI(Windows), 한글은 Apple SD Gothic Neo·맑은 고딕으로 채운다."""
    font = QFont()
    found = families(".AppleSystemUIFont", "Segoe UI", "Apple SD Gothic Neo", "Malgun Gothic",
                     "Noto Sans CJK KR", "Noto Sans KR")
    if found:
        font.setFamilies(found)
    font.setPixelSize(pixel)
    font.setWeight(weight)
    return font


def mono_font(pixel=13, weight=QFont.Normal):
    """기록(로그) 전용 고정폭."""
    font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    font.setFamilies(families("Menlo", "Consolas", font.family())
                     + families("Apple SD Gothic Neo", "Malgun Gothic"))
    font.setStyleHint(QFont.Monospace)
    font.setPixelSize(pixel)
    font.setWeight(weight)
    return font


def detect_scheme():
    """OS의 색상 모드를 따른다. 라이트가 기본이고, OS가 다크라고 할 때만 다크를 쓴다."""
    forced = os.environ.get("NPAY_THEME", "").lower()
    if forced in THEMES:
        return forced
    try:
        if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Dark:
            return "dark"
    except AttributeError:  # Qt 6.5 이전
        pass
    return "light"


def motion_allowed():
    """진행 중 LED의 깜빡임. OS의 '동작 줄이기'나 NPAY_MOTION=off면 끈다."""
    if os.environ.get("NPAY_MOTION", "").lower() in ("off", "0", "no"):
        return False
    try:
        hints = QGuiApplication.styleHints()  # 이름에 묶어 두어야 accessibility()가 먼저 지워지지 않는다
        return hints.accessibility().motionPreference() != Qt.MotionPreference.ReducedMotion
    except (AttributeError, RuntimeError):  # Qt 6.10 이전
        return True


def stylesheet(tk):
    # 간격은 4의 배수. 둥근 모서리는 조작 요소(6px)에만 두고, 할 일 패널(10px)은 NoticePanel이 직접 그린다.
    # 패널과 막대, 단계 LED는 각지게 둔다.
    return f"""
QMainWindow {{ background: {tk['bench']}; }}
QDialog {{ background: {tk['panel']}; }}
QWidget {{ color: {tk['ink']}; }}
QToolTip {{ background: {tk['panel']}; color: {tk['ink']}; border: 1px solid {tk['edge']}; padding: 6px 8px; }}
QLabel#title {{ font-size: {SIZE_LEAD}px; font-weight: 700; }}
QLabel#startTitle {{ font-size: {SIZE_HERO}px; font-weight: 700; }}
QLabel#fieldLabel {{ font-weight: 700; color: {tk['ink']}; }}
QLabel#stepIndex {{ color: {tk['muted']}; font-size: {SIZE_HEAD}px; }}
QLabel#stepTitle {{ font-size: {SIZE_HEAD}px; font-weight: 700; }}
QLabel#eta {{ font-size: {SIZE_BODY}px; font-weight: 600; }}
QLabel#muted, QLabel#help, QLabel#hint {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; }}
QLabel#question {{ font-size: {SIZE_LEAD}px; font-weight: 700; }}
QLabel#field {{ font-weight: 600; }}
QLabel#taskLabel {{ font-weight: 600; }}
QLabel#noticeTitle {{ color: {tk['amber_ink']}; font-size: {SIZE_SMALL}px; font-weight: 700; }}
QLabel#taskInfo {{ color: {tk['muted']}; }}
QLabel#message {{ font-size: {SIZE_BODY}px; }}
QLabel#messageDanger {{ font-size: {SIZE_BODY}px; color: {tk['red']}; font-weight: 600; }}

QFrame#panel {{ background: {tk['panel']}; border: 1px solid {tk['rule']}; }}
QFrame#rule {{ background: {tk['rule']}; border: none; }}

QProgressBar {{ background: {tk['rule']}; border: none; }}
QProgressBar::chunk {{ background: {tk['blue']}; }}
QLabel#workInfo {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; }}

QPlainTextEdit#log {{ background: {tk['well']}; color: {tk['ink']}; border: 1px solid {tk['rule']};
    border-radius: 6px; padding: 8px; selection-background-color: {tk['selection']}; selection-color: {tk['ink']}; }}

QListWidget#steps {{ background: transparent; border: none; outline: none; }}
QListWidget#multi {{ background: {tk['panel']}; border: 1px solid {tk['edge']}; border-radius: 6px;
    padding: 4px; outline: none; }}
QListWidget#multi:focus {{ border: 2px solid {tk['blue']}; padding: 3px; }}

QPushButton {{ background: {tk['panel']}; color: {tk['ink']}; border: 1px solid {tk['rule']};
    border-radius: 6px; padding: 0 16px; min-height: 34px; font-weight: 600; }}
QPushButton:hover {{ background: {tk['hover']}; }}
QPushButton:pressed {{ background: {tk['rule']}; }}
QPushButton:focus {{ border: 2px solid {tk['blue']}; padding: 0 15px; }}
QPushButton:disabled {{ color: {tk['faint']}; background: transparent; border: 1px solid {tk['rule']}; }}
QPushButton#primary {{ background: {tk['green']}; color: {tk['on_green']}; border: 1px solid {tk['green']};
    font-weight: 700; }}
QPushButton#primary:hover {{ background: {tk['green_hover']}; border-color: {tk['green_hover']}; }}
QPushButton#primary:pressed {{ background: {tk['green_pressed']}; }}
QPushButton#primary:focus {{ border: 2px solid {tk['blue']}; padding: 0 15px; }}
QPushButton#primary:disabled {{ background: transparent; color: {tk['faint']}; border: 1px solid {tk['rule']}; }}
QPushButton#danger {{ color: {tk['red']}; border: 1px solid {tk['red']}; }}
QPushButton#danger:hover {{ background: {tk['red_soft']}; }}
QPushButton#danger:focus {{ border: 2px solid {tk['blue']}; padding: 0 15px; }}
QPushButton#danger:disabled {{ color: {tk['faint']}; border: 1px solid {tk['rule']}; background: transparent; }}
QFrame#segmented {{ background: {tk['panel']}; border: 1px solid {tk['rule']}; border-radius: 6px; }}
QPushButton#segment {{ background: transparent; min-height: 26px; padding: 0 12px; border: 1px solid transparent;
    border-radius: 4px; font-weight: 600; color: {tk['muted']}; }}
QPushButton#segment:hover {{ color: {tk['ink']}; }}
QPushButton#segment:checked {{ background: {tk['hover']}; color: {tk['ink']}; font-weight: 700; }}
QPushButton#segment:focus {{ border: 2px solid {tk['blue']}; padding: 0 11px; }}

QLineEdit {{ background: {tk['panel']}; color: {tk['ink']}; border: 1px solid {tk['edge']};
    border-radius: 6px; padding: 0 10px; min-height: 36px; selection-background-color: {tk['selection']};
    selection-color: {tk['ink']}; }}
QLineEdit:focus {{ border: 2px solid {tk['blue']}; padding: 0 9px; }}

QComboBox {{ background: {tk['panel']}; color: {tk['ink']}; border: 1px solid {tk['edge']};
    border-radius: 6px; padding: 0 36px 0 10px; min-height: 38px; }}
QComboBox:focus, QComboBox:on {{ border: 2px solid {tk['blue']}; padding: 0 35px 0 9px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 36px; border: none; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; border: none; }}
QComboBox QAbstractItemView {{ background: {tk['panel']}; color: {tk['ink']}; border: 1px solid {tk['edge']};
    padding: 4px; selection-background-color: {tk['selection']}; selection-color: {tk['ink']}; outline: 0; }}
QComboBox QAbstractItemView::item {{ min-height: 32px; padding: 0 8px; }}
QComboBox QAbstractItemView::item:hover {{ background: {tk['hover']}; }}

QFrame#choice {{ background: {tk['panel']}; border: 1px solid {tk['rule']}; border-radius: 6px; }}
QFrame#choice:hover {{ border-color: {tk['edge']}; }}
QFrame#choice[checked="true"] {{ background: {tk['blue_soft']}; border: 1px solid {tk['blue']}; }}
QFrame#choice[focused="true"] {{ border: 2px solid {tk['blue']}; }}
QFrame#choice QLabel {{ background: transparent; border: none; }}
QRadioButton {{ background: transparent; spacing: 0; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 9px; border: 2px solid {tk['edge']};
    background: {tk['panel']}; }}
QRadioButton::indicator:checked {{ width: 8px; height: 8px; border: 5px solid {tk['blue']}; background: {tk['panel']}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {tk['edge']}; border-radius: 3px; min-height: 32px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {tk['edge']}; border-radius: 3px; min-width: 32px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
"""


def palette(tk):
    p = QPalette()
    for role, key in [(QPalette.Window, "bench"), (QPalette.WindowText, "ink"), (QPalette.Base, "panel"),
                      (QPalette.AlternateBase, "well"), (QPalette.Text, "ink"), (QPalette.Button, "panel"),
                      (QPalette.ButtonText, "ink"), (QPalette.ToolTipBase, "panel"), (QPalette.ToolTipText, "ink"),
                      (QPalette.Highlight, "selection"), (QPalette.HighlightedText, "ink"),
                      (QPalette.PlaceholderText, "muted"), (QPalette.Link, "blue"), (QPalette.Mid, "rule"),
                      (QPalette.Dark, "edge")]:
        p.setColor(role, QColor(tk[key]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(tk["faint"]))
    return p


def apply_theme(app, scheme=None):
    scheme = scheme or detect_scheme()
    TOKENS.clear()
    TOKENS.update(THEMES[scheme])
    app.setStyle(QStyleFactory.create("Fusion"))
    app.setFont(ui_font())
    app.setPalette(palette(TOKENS))
    app.setStyleSheet(stylesheet(TOKENS))
    app.setProperty("npay_theme", scheme)
    return scheme


def theme():
    return TOKENS


# 앱 표시: Npay Connect 단말을 줄인 모양. 세로 몸체, 왼쪽 큰 화면과 위쪽 카메라 두 개, 오른쪽 레일의
# 긴 MSR 홈(파랑)과 그 아래 IC 카드 슬롯(초록), 아래쪽 가운데 홈. 홈 색은 카드 리더 LED(MSR 파랑, IC 초록)를 따른다.
MARK_COLORS = {"body": THEMES["light"]["green"], "device": "#4A4F57", "screen": "#15171B",
               "camera": "#3A3F47", "msr": "#6E8CFF", "ic": "#2FC07A", "groove": "#2A2E34"}


def paint_app_mark(painter, size):
    """앱 표시. 외부 그림 파일 없이 그리고, 테마와 상관없이 같은 색이다. 작은 크기에서는 디테일을 뺀다."""
    s = float(size)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(MARK_COLORS["body"]))
    painter.drawRoundedRect(QRectF(0, 0, s, s), s * 0.22, s * 0.22)
    # 단말 몸체: 세로로 긴 둥근 사각형
    body = QRectF(s * 0.22, s * 0.12, s * 0.56, s * 0.76)
    painter.setBrush(QColor(MARK_COLORS["device"]))
    painter.drawRoundedRect(body, s * 0.07, s * 0.07)
    # 화면: 몸체 왼쪽의 대부분
    screen = QRectF(body.left() + s * 0.035, body.top() + s * 0.035, body.width() * 0.70, body.height() - s * 0.10)
    painter.setBrush(QColor(MARK_COLORS["screen"]))
    painter.drawRoundedRect(screen, s * 0.035, s * 0.035)
    # 오른쪽 레일: 위에서 내려오는 긴 MSR 홈과 그 아래 IC 슬롯
    rail_x = (screen.right() + body.right()) / 2
    groove = max(1.0, s * 0.035)
    painter.setPen(QPen(QColor(MARK_COLORS["msr"]), groove, Qt.SolidLine, Qt.FlatCap))
    painter.drawLine(QPointF(rail_x, body.top()), QPointF(rail_x, body.top() + body.height() * 0.48))
    if size >= 24:
        painter.setPen(QPen(QColor(MARK_COLORS["ic"]), groove, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(rail_x, body.top() + body.height() * 0.62),
                         QPointF(rail_x, body.top() + body.height() * 0.82))
    if size >= 32:  # 화면 위쪽 카메라 두 개
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(MARK_COLORS["camera"]))
        r = s * 0.018
        y = screen.top() + s * 0.045
        for fx in (0.38, 0.62):
            painter.drawEllipse(QPointF(screen.left() + screen.width() * fx, y), r, r)
    if size >= 48:  # 아래쪽 가운데 홈
        painter.setPen(QPen(QColor(MARK_COLORS["groove"]), s * 0.012, Qt.SolidLine, Qt.RoundCap))
        y = body.bottom() - s * 0.03
        painter.drawLine(QPointF(screen.center().x() - s * 0.04, y), QPointF(screen.center().x() + s * 0.04, y))


def app_pixmap(size, ratio=1.0):
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.scale(ratio, ratio)
    paint_app_mark(painter, size)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def app_icon():
    """창·작업 표시줄 아이콘."""
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(app_pixmap(size))
    return icon


def paint_warning(painter, s, color):
    """경고 삼각형. 색 토큰 이름(color)으로 칠하고 느낌표는 패널색으로 뚫는다."""
    painter.setRenderHint(QPainter.Antialiasing)
    tri = QPainterPath(QPointF(s / 2, s * 0.08))
    tri.lineTo(s * 0.96, s * 0.90)
    tri.lineTo(s * 0.04, s * 0.90)
    tri.closeSubpath()
    painter.setPen(QPen(QColor(TOKENS[color]), s * 0.08, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.setBrush(QColor(TOKENS[color]))
    painter.drawPath(tri)
    painter.setPen(QPen(QColor(TOKENS["panel"]), s * 0.11, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(QPointF(s / 2, s * 0.38), QPointF(s / 2, s * 0.60))
    painter.drawPoint(QPointF(s / 2, s * 0.76))


def paint_message_icon(painter, s, kind):
    """알림 대화상자의 아이콘. info 초록 체크 원, question 파랑 물음표 원, warning 앰버 삼각형, danger 빨강 삼각형."""
    if kind in ("warning", "danger"):
        paint_warning(painter, s, "amber" if kind == "warning" else "red")
        return
    if kind == "info":
        paint_step_icon(painter, QRectF(0, 0, s, s), "done")
        return
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(TOKENS["blue"]))
    painter.drawEllipse(QRectF(0, 0, s, s))
    painter.setPen(QColor(TOKENS["panel"]))
    painter.setFont(ui_font(int(s * 0.68), QFont.Bold))
    painter.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, "?")
    painter.restore()


def message_pixmap(size, kind, ratio=1.0):
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.scale(ratio, ratio)
    paint_message_icon(painter, float(size), kind)
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


# ------------------------------------------------------------------ 작업 스레드

class Bridge(QObject):
    """작업 스레드 → 메인 스레드 신호."""
    log = Signal(str, str)
    steps = Signal(object, object)
    overall = Signal(float, int, float, float, float)
    task_start = Signal(str, float, str)
    task = Signal(str, object, float, object, str)
    task_done = Signal(str, float, bool)
    busy = Signal(bool)
    request = Signal(object)


class RemoteBridge(QObject):
    """세션 서버 스레드 → 메인 스레드. call은 {"op", "args", "event", "reply"}를 넘긴다."""
    call = Signal(object)


class GuiUI(UI):
    is_tty = False

    def __init__(self, bridge, cancel_event):
        self.bridge = bridge
        self.cancel_event = cancel_event

    def say(self, text): self.bridge.log.emit(text, "say")
    def warn(self, text): self.bridge.log.emit(text, "warn")
    def notice(self, text): self.bridge.log.emit(text, "notice")
    def heading(self, text): self.bridge.log.emit(text, "heading")
    def output(self, text): self.bridge.log.emit(text, "output")

    def _ask(self, kind, **payload):
        req = {"kind": kind, "event": threading.Event(), "result": None, **payload}
        self.bridge.request.emit(req)
        req["event"].wait()
        if req.get("cancelled"):
            raise Cancelled()
        return req["result"]

    def ask(self, question, default=True, danger=False):
        return self._ask("ask", question=question, default=default, danger=danger)
    def choose(self, question, options, default=None):
        return self._ask("choose", question=question, options=options, default=default)
    def choose_many(self, question, choices, default):
        return self._ask("choose_many", question=question, choices=list(choices), default=list(default))
    def ask_value(self, question, default=""): return self._ask("value", question=question, default=default)
    def ask_path(self, question, default="", kind="dir"):
        return self._ask("path", question=question, default=default, path_kind=kind)
    def options(self, title, fields): return self._ask("options", title=title, fields=list(fields))

    def password(self, prompt):
        try:
            return self._ask("password", question=prompt)
        except Cancelled:
            return None

    def steps(self, states, current): self.bridge.steps.emit(states, current)
    def overall(self, fraction, step_index, elapsed, step_eta, total_eta):
        self.bridge.overall.emit(fraction, step_index, elapsed, step_eta, total_eta)
    def task_start(self, label, expect, kind): self.bridge.task_start.emit(label, float(expect), kind)
    def task(self, label, fraction, elapsed, eta, detail): self.bridge.task.emit(label, fraction, elapsed, eta, detail)
    def task_done(self, label, elapsed, ok): self.bridge.task_done.emit(label, elapsed, ok)
    def busy(self, cancellable): self.bridge.busy.emit(cancellable)
    def cancel_requested(self): return self.cancel_event.is_set()


class Worker(QThread):
    """mode: next(창의 '다음', 체크포인트의 다음 단계 하나만), resume·restart·from(끝까지), setup(의존성 점검).
    next는 그 단계 하나를 마치면 상태 step으로, 마지막 단계까지 마치면 done으로 끝난다."""
    finished_with = Signal(str, str)  # 상태(step, done, stopped, error), 메시지

    def __init__(self, bridge, cancel_event, mode, start=None):
        super().__init__()
        self.bridge, self.cancel_event, self.mode, self.start_step = bridge, cancel_event, mode, start

    def run(self):
        ui = GuiUI(self.bridge, self.cancel_event)
        flow = core.Flow(ui, core.STATE_PATH)
        try:
            env.refresh()
            if self.mode == "setup":
                flow.setup()
                self.finished_with.emit("done", t("main.finished_setup"))
                return
            start = flow.plan_start(self.mode, self.start_step)
            if start is None:
                self.finished_with.emit("done", t("main.finished_already"))
                return
            single = self.mode == "next"
            flow.run_flow(start, single=single)
            self.uninstall = flow.uninstall_pending
            if single and flow.next_step() != "finished":
                self.finished_with.emit("step", t("main.finished_step", number=core.STEP_NAMES.index(start) + 1,
                                                  title=core.step_title(start)))
                return
            self.finished_with.emit("done", t("main.finished_all"))
        except Cancelled:
            self.finished_with.emit("stopped", t("main.finished_stopped"))
        except Abort as exc:
            self.finished_with.emit("stopped", t("main.finished_aborted", reason=exc))
        except Exception as exc:  # 예상하지 못한 오류도 창에 보여 주고 체크포인트는 남긴다.
            log_failure("worker")
            self.finished_with.emit("error", f"{type(exc).__name__}: {exc}")


# ------------------------------------------------------------------ 작은 부품

# OS 임시 폴더 아래 경로는 길고 읽기 어렵다. 화면에는 <임시 폴더>/…로 줄이고 누르면 그 폴더를 연다.
# 경로는 공백, 따옴표, 괄호, 한글(조사)에서 끝난다. 끝의 마침표와 쌍점은 문장 부호로 본다.
PATH_TAIL = r"(?P<rest>[/\\][^\s'\"<>()\[\]{},;\u3131-\u318e\uac00-\ud7a3]*)?(?![A-Za-z0-9_-])"


def temp_path_pattern():
    base = tempfile.gettempdir()
    prefixes = sorted({base.rstrip("/\\"), os.path.realpath(base).rstrip("/\\")}, key=len, reverse=True)
    flags = re.IGNORECASE if os.name == "nt" else 0
    return re.compile("(?:" + "|".join(map(re.escape, prefixes)) + ")" + PATH_TAIL, flags)


def split_temp_paths(text):
    """text를 (보일 글자, 열 경로 또는 None) 조각으로 나눈다. 임시 폴더 경로는 <임시 폴더>/…로 줄인다."""
    parts, last = [], 0
    for m in temp_path_pattern().finditer(text):
        rest = (m.group("rest") or "").rstrip(".:")
        end = m.end("rest") - (len(m.group("rest")) - len(rest)) if m.group("rest") else m.end()
        if m.start() > last:
            parts.append((text[last:m.start()], None))
        parts.append((t("main.temp_folder") + rest, text[m.start():end]))
        last = end
    if last < len(text):
        parts.append((text[last:], None))
    return parts


def shorten_temp_paths(text):
    return "".join(shown for shown, _ in split_temp_paths(text))


def open_folder(path):
    """경로가 파일이면 그 폴더를, 아직 없으면 있는 데까지 올라간 폴더를 연다."""
    folder = Path(path)
    while not folder.is_dir() and folder.parent != folder:
        folder = folder.parent
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


def linked_html(text):
    """QLabel용 HTML. 임시 폴더 경로만 링크로 바꾸고 나머지는 그대로 이스케이프한다."""
    out = []
    for shown, path in split_temp_paths(text):
        shown = html.escape(shown).replace("\n", "<br>")
        out.append(f'<a href="{html.escape(path)}" style="color:{TOKENS["blue"]}">{shown}</a>' if path else shown)
    return "".join(out)


def set_linked_text(label, text):
    """라벨에 글자를 쓴다. 임시 폴더 경로가 있으면 <임시 폴더> 링크로 바꾸고, 누르면 그 폴더를 연다."""
    if any(path for _, path in split_temp_paths(text)):
        label.setTextFormat(Qt.RichText)
        label.setText(linked_html(text))
    else:
        label.setTextFormat(Qt.PlainText)
        label.setText(text)


def wrap_label(text, name=""):
    label = QLabel()
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
    label.linkActivated.connect(open_folder)
    set_linked_text(label, text)
    if name:
        label.setObjectName(name)
    return label


class LogView(QPlainTextEdit):
    """설치 기록. <임시 폴더> 링크 위에서는 손가락 커서가 되고, 누르면(끌어 고르지 않았을 때) 그 폴더를 연다."""

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        link = self.anchorAt(event.position().toPoint())
        self.viewport().setCursor(Qt.PointingHandCursor if link else Qt.IBeamCursor)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        link = self.anchorAt(event.position().toPoint())
        if link and event.button() == Qt.LeftButton and not self.textCursor().hasSelection():
            open_folder(link)


def insert_linked(cursor, text, fmt):
    """기록에 text를 쓴다. 임시 폴더 경로는 <임시 폴더> 링크(파랑 밑줄)로 쓴다."""
    for shown, path in split_temp_paths(text):
        if path:
            link = QTextCharFormat(fmt)
            link.setAnchor(True)
            link.setAnchorHref(path)
            link.setForeground(QColor(TOKENS["blue"]))
            link.setFontUnderline(True)
            cursor.insertText(shown, link)
        else:
            cursor.insertText(shown, fmt)


class HintLabel(QLabel):
    """버튼 줄의 한 줄 안내. 창 폭을 밀어내지 않고, 좁으면 말줄임하고 전체 문장은 툴팁으로 보인다. 비면 숨긴다."""

    def __init__(self, align=Qt.AlignLeft):
        super().__init__()
        self.setObjectName("hint")
        self.setAlignment(align | Qt.AlignVCenter)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.full = ""
        self.hide()

    def text(self):
        return self.full

    def setText(self, text):
        self.full = text
        self.setToolTip(text)
        self.setVisible(bool(text))
        self._elide()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        self.ensurePolished()
        super().setText(self.fontMetrics().elidedText(self.full, Qt.ElideRight, max(self.width(), 0)))


def make_button(text, kind=""):
    button = QPushButton(text)
    if kind:
        button.setObjectName(kind)
    button.setCursor(Qt.PointingHandCursor)
    return button


def card(name="card"):
    frame = QFrame()
    frame.setObjectName(name)
    return frame


def style_buttons(box, ok_text, ok_kind="primary", cancel_text=None):
    ok = box.button(QDialogButtonBox.Ok)
    ok.setText(ok_text)
    ok.setObjectName(ok_kind)
    cancel = box.button(QDialogButtonBox.Cancel)
    if cancel:
        cancel.setText(cancel_text or t("common.stop"))
    for b in box.buttons():
        b.setCursor(Qt.PointingHandCursor)
        b.setMinimumWidth(104)
    return ok


class Combo(QComboBox):
    """드롭다운. QSS의 기본 화살표는 어두운 바탕에서 묻혀 chevron을 직접 그린다."""

    def __init__(self):
        super().__init__()
        self.setItemDelegate(QStyledItemDelegate(self))  # 펼친 목록에 QSS의 항목 높이·여백이 먹게
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(40)

    def paintEvent(self, event):
        super().paintEvent(event)
        tk = TOKENS
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        active = self.hasFocus() or self.underMouse()
        color = tk["faint"] if not self.isEnabled() else tk["ink"] if active else tk["muted"]
        p.setPen(QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        cx, cy = self.width() - 19.0, self.height() / 2.0
        chevron = QPainterPath(QPointF(cx - 5, cy - 2.5))
        chevron.lineTo(cx, cy + 2.5)
        chevron.lineTo(cx + 5, cy - 2.5)
        p.drawPath(chevron)
        p.end()


def state_label(state):
    return t(f"main.state_{state}") if state in ("done", "running", "failed", "skipped", "next") else ""


class StepDelegate(QStyledItemDelegate):
    """단계 한 줄: 상태 아이콘, 번호, 제목. 설명은 툴팁으로만 보인다. 고르는 목록이 아니라 선택·호버 표시가 없다.
    색만으로 상태를 알리지 않도록 아이콘 모양과 제목 굵기를 다르게 하고, 실패·건너뜀은 글자도 쓴다."""

    HEIGHT = 40
    ICON = 18  # 상태 아이콘 지름

    def __init__(self, parent=None):
        super().__init__(parent)
        self.level = 1.0  # 진행 중 LED의 밝기(0~1). 창의 타이머가 바꾼다.

    def sizeHint(self, option, index):
        return QSize(max(option.rect.width(), 160), self.HEIGHT)

    def paint(self, painter, option, index):
        tk = TOKENS
        state = index.data(STATE_ROLE) or "pending"
        current = bool(index.data(CURRENT_ROLE))
        step = index.data(STEP_ROLE)
        number = index.data(NUMBER_ROLE) or 0

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(0, 2, 0, -2)
        icon = QRectF(r.left() + 10, r.center().y() - self.ICON / 2, self.ICON, self.ICON)
        paint_step_icon(painter, icon, state, self.level if state == "running" else 1.0)

        painter.setFont(ui_font(SIZE_BODY))
        painter.setPen(QColor(tk["muted"]))
        num = QRectF(icon.right() + 12, r.top(), 16, r.height())
        painter.drawText(num, Qt.AlignLeft | Qt.AlignVCenter, str(number))

        # 진행·다음 단계는 굵은 제목과 파란 LED로 알리므로, 상태 글자는 실패와 건너뜀에만 쓴다.
        right = r.right() - 12
        word = state_label(state) if state in ("failed", "skipped") else ""
        if word:
            painter.setFont(ui_font(SIZE_SMALL))
            w = painter.fontMetrics().horizontalAdvance(word)
            painter.drawText(QRectF(right - w, r.top(), w, r.height()), Qt.AlignRight | Qt.AlignVCenter, word)
            right -= w + 8

        left = num.right() + 4
        width = max(right - left, 10)
        painter.setFont(ui_font(SIZE_BODY, QFont.Bold if current else QFont.Normal))
        painter.setPen(QColor(tk["muted"] if state == "skipped" else tk["ink"]))
        title = painter.fontMetrics().elidedText(core.step_title(step), Qt.ElideRight, int(width))
        painter.drawText(QRectF(left, r.top(), width, r.height()), Qt.AlignLeft | Qt.AlignVCenter, title)
        painter.restore()


def paint_step_icon(painter, rect, state, level=1.0):
    """단계 상태 아이콘(원). 완료 초록 체크, 진행 파란 테두리와 깜빡이는 점, 다음 파란 테두리,
    실패 빨간 X, 건너뜀 회색 대시, 대기 회색 테두리. 색만이 아니라 모양으로도 상태가 갈린다."""
    tk = TOKENS
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    c = rect.center()
    radius = rect.width() / 2
    ring = rect.adjusted(1, 1, -1, -1)
    mark = QPen(QColor(tk["panel"]), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    if state in ("done", "failed"):
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(tk["green" if state == "done" else "red"]))
        painter.drawEllipse(rect)
        painter.setPen(mark)
        if state == "done":
            path = QPainterPath(QPointF(c.x() - radius * 0.42, c.y() + radius * 0.02))
            path.lineTo(QPointF(c.x() - radius * 0.1, c.y() + radius * 0.34))
            path.lineTo(QPointF(c.x() + radius * 0.45, c.y() - radius * 0.32))
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
        else:
            d = radius * 0.36
            painter.drawLine(QPointF(c.x() - d, c.y() - d), QPointF(c.x() + d, c.y() + d))
            painter.drawLine(QPointF(c.x() - d, c.y() + d), QPointF(c.x() + d, c.y() - d))
    elif state in ("running", "next"):
        painter.setPen(QPen(QColor(tk["blue"]), 2.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(ring)
        if state == "running":
            dot = QColor(tk["blue"])
            dot.setAlphaF(0.35 + 0.65 * level)
            painter.setPen(Qt.NoPen)
            painter.setBrush(dot)
            painter.drawEllipse(c, radius * 0.42, radius * 0.42)
    elif state == "skipped":
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(tk["rule"]))
        painter.drawEllipse(rect)
        painter.setPen(QPen(QColor(tk["muted"]), 2.0, Qt.SolidLine, Qt.RoundCap))
        painter.drawLine(QPointF(c.x() - radius * 0.4, c.y()), QPointF(c.x() + radius * 0.4, c.y()))
    else:  # 대기
        painter.setPen(QPen(QColor(tk["edge"]), 1.5))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(ring)
    painter.restore()


class NoticePanel(QFrame):
    """'지금 할 일' 패널. 연한 앰버 바탕(10px 모서리)에 왼쪽 위 경고 아이콘, 작은 제목, 본문을 둔다.
    아이콘은 테마가 바뀌어도 맞도록 직접 그리고, 제목 줄의 세로 가운데에 맞춘다."""

    ICON, PAD, GAP = 18, 18, 10

    def __init__(self):
        super().__init__()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(self.PAD + self.ICON + self.GAP, 14, 22, 16)
        lay.setSpacing(4)
        self.title = QLabel()
        self.title.setObjectName("noticeTitle")
        lay.addWidget(self.title)
        self.text = wrap_label("", "noticeText")
        self.text.setFont(ui_font(SIZE_LEAD))
        lay.addWidget(self.text)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 10, 10)
        p.fillPath(shape, QColor(TOKENS["amber_soft"]))
        y = self.title.geometry().center().y() - self.ICON / 2
        p.translate(self.PAD, y)
        paint_warning(p, self.ICON, "amber")
        p.end()


# ------------------------------------------------------------------ 대화상자

class BaseDialog(QDialog):
    def __init__(self, parent, title, width):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(24, 24, 24, 20)
        self.layout_.setSpacing(12)

    def add_buttons(self, box):
        """아래 버튼 줄. 내용과 8px 더 띄우고 오른쪽에 모은다."""
        self.layout_.addSpacing(8)
        self.layout_.addWidget(box)


class MessageDialog(BaseDialog):
    """알림과 예/아니요 질문. 제목 줄(아이콘 + 제목), 본문, 버튼 줄. kind는 info, question, warning, danger.
    buttons는 [(이름, 문구)]이고, 누른 버튼의 이름이 choice에 남는다(Esc나 닫기는 escape 이름, 없으면 None).
    danger는 본문이 빨강이고 기본이 아닌 '예'를 빨간 외곽선으로 둔다. 기본 버튼은 초록(primary)이다."""

    ICON = 28

    def __init__(self, parent, kind, title, text, buttons, default=None, escape=None, width=480):
        super().__init__(parent, title, width)
        self.kind, self.choice, self.escape = kind, None, escape
        head = QHBoxLayout()
        head.setSpacing(12)
        self.icon = QLabel()
        ratio = parent.devicePixelRatioF() if parent is not None else 1.0
        self.icon.setPixmap(message_pixmap(self.ICON, kind, ratio or 1.0))
        self.icon.setFixedSize(self.ICON, self.ICON)
        head.addWidget(self.icon, 0, Qt.AlignVCenter)
        self.title = wrap_label(title, "question")
        head.addWidget(self.title, 1, Qt.AlignVCenter)
        self.layout_.addLayout(head)
        self.text = wrap_label(text, "messageDanger" if kind == "danger" else "message")
        self.text.setContentsMargins(self.ICON + 12, 0, 0, 0)  # 본문은 제목 글자와 줄을 맞춘다
        self.text.setVisible(bool(text))
        self.layout_.addWidget(self.text)
        self.setAccessibleName(title)
        self.setAccessibleDescription(shorten_temp_paths(text))

        box = QDialogButtonBox()
        roles = {"yes": QDialogButtonBox.YesRole, "no": QDialogButtonBox.NoRole}
        self.buttons = {}
        for name, label in buttons:
            button = box.addButton(label, roles.get(name, QDialogButtonBox.AcceptRole))
            button.setCursor(Qt.PointingHandCursor)
            button.setMinimumWidth(104)
            button.clicked.connect(lambda _=False, n=name: self._pick(n))
            self.buttons[name] = button
        default = default or buttons[0][0]
        for name, button in self.buttons.items():
            button.setAutoDefault(False)
            if name == default:
                button.setObjectName("primary")
            elif kind == "danger" and name == "yes":
                button.setObjectName("danger")  # 위험한 쪽은 빨간 외곽선, 기본(아니요)은 초록
        self.buttons[default].setDefault(True)
        self.buttons[default].setFocus()
        self.add_buttons(box)
        # 폭을 고정하고 줄바꿈 라벨의 높이를 그 폭으로 미리 잰다. 재지 않으면 Qt가 좁은 폭으로 재서 위아래가 뜬다.
        self.setFixedWidth(width)
        inner = width - self.layout_.contentsMargins().left() - self.layout_.contentsMargins().right()
        for label, room in ((self.title, inner - self.ICON - head.spacing()), (self.text, inner)):
            label.ensurePolished()
            label.setFixedHeight(label.heightForWidth(room))

    def default_button(self):
        return next(b for b in self.buttons.values() if b.isDefault())

    def _pick(self, name):
        self.choice = name
        self.accept()

    def reject(self):
        """Esc와 닫기 단추. escape로 정한 버튼을 누른 것으로 본다."""
        self.choice = self.escape
        super().reject()


class ChoiceRow(QFrame):
    """줄바꿈되는 선택지 한 줄. 줄 어디를 눌러도 라디오가 눌린다. 라디오가 키보드 포커스를 받는다."""

    def __init__(self, text):
        super().__init__()
        self.setObjectName("choice")
        self.setCursor(Qt.PointingHandCursor)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(10)
        self.radio = QRadioButton()
        self.radio.setAccessibleName(text)
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        row.addWidget(self.radio, 0, Qt.AlignTop)
        row.addWidget(self.label, 1)
        self.radio.toggled.connect(lambda on: self._mark("checked", on))
        self.radio.installEventFilter(self)

    def _mark(self, name, on):
        self.setProperty(name, "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self._mark("focused", event.type() == QEvent.FocusIn)
        return False

    def mousePressEvent(self, event):
        self.radio.click()
        self.radio.setFocus()


class ChooseDialog(BaseDialog):
    def __init__(self, parent, question, options, default):
        super().__init__(parent, t("dialog.choose_title"), 560)
        layout = self.layout_
        layout.addWidget(wrap_label(question, "question"))
        self.group = QButtonGroup(self)
        for i, option in enumerate(options):
            row = ChoiceRow(option)
            self.group.addButton(row.radio, i)
            layout.addWidget(row)
            if default == i:
                row.radio.setChecked(True)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = style_buttons(buttons, t("common.ok"))
        self.ok.setEnabled(default is not None)
        self.group.idClicked.connect(lambda _: self.ok.setEnabled(True))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.add_buttons(buttons)


class CheckDelegate(QStyledItemDelegate):
    """체크 목록 한 줄. Fusion의 체크 상자는 다크 테마에서 테두리가 묻혀 직접 그린다.
    줄 어디를 눌러도, 스페이스를 눌러도 체크가 바뀐다."""

    def paint(self, painter, option, index):
        tk = TOKENS
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(1, 1, -1, -1)
        selected = bool(option.state & QStyle.State_Selected)
        hovered = bool(option.state & QStyle.State_MouseOver)
        if selected or hovered:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(tk["blue_soft"] if selected else tk["hover"]))
            painter.drawRoundedRect(r, 4, 4)
        checked = index.data(Qt.CheckStateRole) in (Qt.Checked, Qt.Checked.value)
        box = QRectF(r.left() + 8, r.center().y() - 9, 18, 18)
        if checked:
            painter.setPen(QPen(QColor(tk["blue"]), 1.5))
            painter.setBrush(QColor(tk["blue"]))
            painter.drawRoundedRect(box, 3, 3)
            painter.setPen(QPen(QColor(tk["panel"]), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            path = QPainterPath(QPointF(box.left() + 4.5, box.top() + 9.5))
            path.lineTo(box.left() + 7.8, box.top() + 12.8)
            path.lineTo(box.left() + 13.5, box.top() + 5.8)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
        else:
            painter.setPen(QPen(QColor(tk["edge"]), 1.5))
            painter.setBrush(QColor(tk["panel"]))
            painter.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
        if option.state & QStyle.State_HasFocus and option.widget is not None and option.widget.hasFocus():
            painter.setPen(QPen(QColor(tk["blue"]), 1.5))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(r, 4, 4)
        painter.setPen(QColor(tk["ink"]))
        painter.setFont(option.font)
        text = QRectF(box.right() + 10, r.top(), r.right() - box.right() - 14, r.height())
        painter.drawText(text, Qt.AlignVCenter | Qt.AlignLeft,
                         painter.fontMetrics().elidedText(index.data(Qt.DisplayRole) or "", Qt.ElideRight,
                                                          int(text.width())))
        painter.restore()

    def editorEvent(self, event, model, option, index):
        toggle = (event.type() == QEvent.MouseButtonRelease and event.button() == Qt.LeftButton
                  and option.rect.contains(event.position().toPoint())) or \
            (event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Space, Qt.Key_Select))
        if toggle:
            checked = index.data(Qt.CheckStateRole) in (Qt.Checked, Qt.Checked.value)
            model.setData(index, Qt.Unchecked if checked else Qt.Checked, Qt.CheckStateRole)
            return True
        return event.type() == QEvent.MouseButtonPress  # 누를 때 기본 체크 처리가 한 번 더 뒤집지 않게


class MultiSelect(QWidget):
    """여러 개 고르기: 검색 칸, 체크 목록, 고른 개수. 하나 이상 골라야 한다. 값은 choices 순서로 돌려준다."""

    changed = Signal()
    ROW = 32

    def __init__(self, choices, default, label="", summary=True):
        super().__init__()
        self.values = [v for v, _ in choices]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("dialog.multi_search"))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(f"{label} {t('dialog.multi_search')}".strip())
        lay.addWidget(self.search)
        self.list = QListWidget()
        self.list.setObjectName("multi")
        self.list.setItemDelegate(CheckDelegate(self.list))
        self.list.setMouseTracking(True)
        self.list.setCursor(Qt.PointingHandCursor)
        self.list.setAccessibleName(label)
        self.list.setUniformItemSizes(True)
        # 줄이 잘려 보이지 않게 6줄(32px) + 안쪽 여백 4px·테두리 1px 높이로 둔다.
        self.list.setFixedHeight(self.ROW * 6 + 10)
        for value, text in choices:
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, value)
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
            item.setCheckState(Qt.Checked if value in default else Qt.Unchecked)
            item.setSizeHint(QSize(0, self.ROW))
            self.list.addItem(item)
        lay.addWidget(self.list)
        self.count = QLabel()
        self.count.setObjectName("help")
        self.count.setVisible(summary)
        lay.addWidget(self.count)
        self.search.textChanged.connect(self._filter)
        self.list.itemChanged.connect(lambda _: self._update())
        self.list.itemActivated.connect(self._toggle)
        self._update()

    def _toggle(self, item):
        item.setCheckState(Qt.Unchecked if item.checkState() == Qt.Checked else Qt.Checked)

    def _filter(self, text):
        needle = text.strip().casefold()
        for i in range(self.list.count()):
            item = self.list.item(i)
            hay = f"{item.text()} {item.data(Qt.UserRole)}".casefold()
            item.setHidden(bool(needle) and needle not in hay)

    def selected(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]

    def set_selected(self, values):
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setCheckState(Qt.Checked if item.data(Qt.UserRole) in values else Qt.Unchecked)

    def _update(self):
        chosen = self.selected()
        if chosen:
            first = next(self.list.item(i).text() for i in range(self.list.count())
                         if self.list.item(i).data(Qt.UserRole) == chosen[0])
            self.count.setText(t("dialog.multi_count", count=len(chosen)) + ", " + t("dialog.multi_first", name=first))
        else:
            self.count.setText(t("dialog.multi_count.none"))
        self.changed.emit()


class ChooseManyDialog(BaseDialog):
    def __init__(self, parent, question, choices, default):
        super().__init__(parent, t("dialog.choose_many_title"), 560)
        self.layout_.addWidget(wrap_label(question, "question"))
        self.multi = MultiSelect(choices, default, question)
        self.layout_.addWidget(self.multi)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        ok = style_buttons(buttons, t("common.ok"))
        self.multi.changed.connect(lambda: ok.setEnabled(bool(self.multi.selected())))
        ok.setEnabled(bool(self.multi.selected()))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.add_buttons(buttons)


class OptionsDialog(BaseDialog):
    """여러 선택(UI.options)을 한 화면에서 묻는다. 하나 고르기는 드롭다운, 여러 개 고르기(multi)는 체크 목록."""

    def __init__(self, parent, title, fields):
        super().__init__(parent, title, 560)
        layout = self.layout_
        layout.setSpacing(0)
        layout.addWidget(wrap_label(title, "question"))
        layout.addSpacing(16)
        self.combos = {}
        self.multis = {}
        # 라벨과 드롭다운을 한 표에 두어 라벨 폭을 맞추고, 라벨을 드롭다운 가운데 높이에 둔다.
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(8)
        grid.setColumnStretch(1, 1)
        multi_fields = []
        for f in fields:
            if getattr(f, "multi", False):
                multi_fields.append(f)
                continue
            combo = Combo()
            combo.setAccessibleName(f.label)
            for value, text in f.choices:
                combo.addItem(text, value)
            combo.setCurrentIndex(max(0, [v for v, _ in f.choices].index(f.default)))
            label = QLabel(f.label)
            label.setObjectName("field")
            label.setBuddy(combo)
            row = grid.rowCount()
            grid.addWidget(label, row, 0, Qt.AlignLeft | Qt.AlignVCenter)
            grid.addWidget(combo, row, 1)
            self.combos[f.key] = combo
        layout.addLayout(grid)
        for f in multi_fields:
            layout.addSpacing(20)
            label = QLabel(f.label)
            label.setObjectName("field")
            layout.addWidget(label)
            multi = MultiSelect(f.choices, f.default, f.label, summary=False)
            multi.changed.connect(self._validate)
            layout.addWidget(multi)
            self.multis[f.key] = multi
        layout.addSpacing(12)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.ok = style_buttons(buttons, t("common.ok"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.add_buttons(buttons)
        self._validate()

    def _validate(self):
        if hasattr(self, "ok"):
            self.ok.setEnabled(all(m.selected() for m in self.multis.values()))

    def result_values(self):
        result = {key: combo.currentData() for key, combo in self.combos.items()}
        result.update({key: multi.selected() for key, multi in self.multis.items()})
        return result


class PathDialog(BaseDialog):
    def __init__(self, parent, question, default, kind):
        super().__init__(parent, t("dialog.path_title"), 680)
        layout = self.layout_
        layout.addWidget(wrap_label(question, "question"))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.edit = QLineEdit(default)
        row.addWidget(self.edit, 1)
        if kind in ("dir", "dir_or_zip"):
            row.addWidget(self._button(t("dialog.path_folder"),
                                       lambda: QFileDialog.getExistingDirectory(self, question, self.edit.text())))
        if kind == "dir_or_zip":
            row.addWidget(self._button(t("dialog.path_zip"), lambda: QFileDialog.getOpenFileName(
                self, question, self.edit.text(), t("dialog.path_zip_filter"))[0]))
        if kind == "file":
            row.addWidget(self._button(t("dialog.path_file"),
                                       lambda: QFileDialog.getOpenFileName(self, question, self.edit.text())[0]))
        layout.addLayout(row)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        style_buttons(buttons, t("common.ok"))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.add_buttons(buttons)

    def _button(self, text, pick):
        button = make_button(text)

        def clicked():
            chosen = pick()
            if chosen:
                self.edit.setText(chosen)
        button.clicked.connect(clicked)
        return button


class TextDialog(BaseDialog):
    """한 줄 입력(값, 관리자 암호). QInputDialog 대신 써서 터미널에서 답하면 닫을 수 있게 한다."""

    def __init__(self, parent, title, question, default="", password=False):
        super().__init__(parent, title, 520)
        self.layout_.addWidget(wrap_label(question, "question"))
        self.edit = QLineEdit(default)
        if password:
            self.edit.setEchoMode(QLineEdit.Password)
        self.layout_.addWidget(self.edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        style_buttons(buttons, t("common.ok"), cancel_text=t("common.cancel") if password else None)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.add_buttons(buttons)


def describe_question(qid, req):
    """세션 status에 실을 질문. 대화상자에 보이는 정보를 JSON으로 옮길 수 있게 바꾼다."""
    kind = req["kind"]
    q = {"id": qid, "kind": kind, "text": req.get("question") or req.get("title") or req.get("detail") or "",
         "default": None, "options": None, "fields": None, "expected": None, "path_kind": None}
    if kind == "ask":
        q["default"] = bool(req["default"])
        q["danger"] = bool(req.get("danger"))
    elif kind == "choose":
        q["options"], q["default"] = list(req["options"]), req["default"]
    elif kind == "choose_many":
        q["fields"] = [{"key": "value", "label": req["question"], "choices": [list(c) for c in req["choices"]],
                        "default": list(req["default"]), "help": "", "multi": True}]
        q["default"] = list(req["default"])
    elif kind == "options":
        q["fields"] = [{"key": f.key, "label": f.label, "choices": [list(c) for c in f.choices],
                        "default": list(f.default) if getattr(f, "multi", False) else f.default, "help": f.help,
                        "multi": bool(getattr(f, "multi", False))} for f in req["fields"]]
    elif kind in ("value", "path"):
        q["default"] = req.get("default", "")
        q["path_kind"] = req.get("path_kind")
    return q


def check_answer(req, value):
    """터미널의 답을 질문 종류에 맞게 확인해 흐름에 넘길 값으로 바꾼다. 맞지 않으면 ValueError."""
    kind = req["kind"]
    if kind == "ask":
        if not isinstance(value, bool):
            raise ValueError("ask: true 또는 false")
        return value
    if kind == "choose":
        if not isinstance(value, int) or not 0 <= value < len(req["options"]):
            raise ValueError(f"choose: 0~{len(req['options']) - 1}")
        return value
    if kind == "choose_many":
        allowed = [v for v, _ in req["choices"]]
        if not isinstance(value, list) or not value or any(v not in allowed for v in value):
            raise ValueError("choose_many: 하나 이상의 value 목록")
        return [v for v in allowed if v in value]
    if kind == "options":
        if not isinstance(value, dict):
            raise ValueError("options: {key: value}")
        result = {}
        for f in req["fields"]:
            allowed = [v for v, _ in f.choices]
            got = value.get(f.key, f.default)
            if getattr(f, "multi", False):
                if not isinstance(got, list) or not got or any(v not in allowed for v in got):
                    raise ValueError(f"{f.key}: 하나 이상의 value 목록")
                result[f.key] = [v for v in allowed if v in got]
            else:
                if got not in allowed:
                    raise ValueError(f"{f.key}: {allowed}")
                result[f.key] = got
        return result
    if not isinstance(value, str):
        raise ValueError(f"{kind}: 문자열")
    return value.strip() if kind == "path" else value


# ------------------------------------------------------------------ 창

class StartPage(QWidget):
    """처음 여는 화면. 언어와 산출물·백업 폴더를 고르고 '시작'을 누르면 본 화면으로 간다."""

    def __init__(self, window):
        super().__init__()
        self.window = window
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        outer.addStretch(2)
        column = QWidget()
        column.setMaximumWidth(520)
        lay = QVBoxLayout(column)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        mark = QLabel()
        mark.setPixmap(app_pixmap(56, window.devicePixelRatioF() or 1.0))
        mark.setFixedSize(56, 56)
        lay.addWidget(mark)
        lay.addSpacing(6)
        self.title = QLabel()
        self.title.setObjectName("startTitle")
        lay.addWidget(self.title)
        lay.addSpacing(18)
        self.language_label = QLabel()
        self.language_label.setObjectName("fieldLabel")
        lay.addWidget(self.language_label)
        self.language_switch = card("segmented")
        seg = QHBoxLayout(self.language_switch)
        seg.setContentsMargins(2, 2, 2, 2)
        seg.setSpacing(2)
        self.language_group = QButtonGroup(self)
        self.language_buttons = {}
        for code in LANGUAGES:
            button = make_button(t(f"common.language.{code}"), "segment")
            button.setCheckable(True)
            button.setMinimumHeight(40)
            self.language_group.addButton(button)
            self.language_buttons[code] = button
            button.clicked.connect(lambda _=False, c=code: self.window.set_language(c))
            seg.addWidget(button, 1)
        lay.addWidget(self.language_switch)
        lay.addSpacing(14)
        self.folder_label = QLabel()
        self.folder_label.setObjectName("fieldLabel")
        lay.addWidget(self.folder_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.folder = QLineEdit(core.State(core.STATE_PATH).get("output_dir") or folders.default_output_dir())
        self.folder.setMinimumHeight(40)
        row.addWidget(self.folder, 1)
        self.browse = make_button("")
        self.browse.clicked.connect(self._browse)
        row.addWidget(self.browse)
        lay.addLayout(row)
        # 도구(JDK, Android SDK 등 약 3.4GB)와 받은 큰 파일(GSI 등)을 둘 폴더. 기본은 OS 임시 폴더다.
        # NPAY_TEMP로 정했으면 그 값을 보여 주기만 한다.
        lay.addSpacing(10)
        self.tools_label = QLabel()
        self.tools_label.setObjectName("fieldLabel")
        lay.addWidget(self.tools_label)
        tools_row = QHBoxLayout()
        tools_row.setSpacing(8)
        self.tools = QLineEdit(str(toolchain.TEMP))
        self.tools.setMinimumHeight(40)
        self.tools.setEnabled(not os.environ.get("NPAY_TEMP"))
        tools_row.addWidget(self.tools, 1)
        self.tools_browse = make_button("")
        self.tools_browse.setEnabled(self.tools.isEnabled())
        self.tools_browse.clicked.connect(self._browse_tools)
        tools_row.addWidget(self.tools_browse)
        lay.addLayout(tools_row)
        self.tools_help = wrap_label("", "help")
        lay.addWidget(self.tools_help)
        self.error = wrap_label("", "danger")
        self.error.hide()
        lay.addWidget(self.error)
        lay.addSpacing(18)
        self.start_button = make_button("", "primary")
        self.start_button.setMinimumHeight(44)
        self.start_button.setDefault(True)
        self.start_button.clicked.connect(self.accept)
        self.folder.returnPressed.connect(self.accept)
        lay.addWidget(self.start_button)
        holder = QHBoxLayout()
        holder.addStretch(1)
        holder.addWidget(column, 4)
        holder.addStretch(1)
        outer.addLayout(holder)
        outer.addStretch(3)
        self.retranslate()

    def showEvent(self, event):
        # 첫 포커스를 '시작'에 둔다. 언어 칸에 두면 포커스 테두리 때문에 고른 언어가 헷갈린다.
        super().showEvent(event)
        self.start_button.setFocus()

    def retranslate(self):
        self.title.setText(t("main.title"))
        self.language_label.setText(t("start.language"))
        self.language_switch.setAccessibleName(t("start.language"))
        for code, button in self.language_buttons.items():
            button.setChecked(code == language())
        self.folder_label.setText(t("start.folder"))
        self.folder.setAccessibleName(t("start.folder"))
        self.browse.setText(t("dialog.path_folder"))
        self.tools_label.setText(t("start.tools"))
        self.tools.setAccessibleName(t("start.tools"))
        self.tools_browse.setText(t("dialog.path_folder"))
        self.tools_help.setText(t("start.tools_env") if os.environ.get("NPAY_TEMP") else t("start.tools_help"))
        self.start_button.setText(t("start.start_button"))

    def _browse(self):
        chosen = QFileDialog.getExistingDirectory(self, t("start.folder"), self.folder.text())
        if chosen:
            self.folder.setText(chosen)

    def _browse_tools(self):
        chosen = QFileDialog.getExistingDirectory(self, t("start.tools"), self.tools.text())
        if chosen:
            self.tools.setText(chosen)

    def accept(self):
        try:
            picked = folders.check_output_dir(self.folder.text())
            tools = None if os.environ.get("NPAY_TEMP") else folders.check_tools_dir(self.tools.text())
        except core.Abort as exc:
            self.error.setText(str(exc))
            self.error.show()
            return
        self.error.hide()
        # 지금 쓰는 폴더 그대로면 건드리지 않는다(기억만 해 둔 위치를 '고른 폴더'로 바꾸지 않게).
        current = toolchain
        if not os.environ.get("NPAY_TEMP"):
            target = (tools or current.default_temp_root()).resolve()
            if target != current.TEMP.resolve() or (tools is None and current.CHOSEN):
                folders.set_tools_dir(tools)
        set_language(language(), persist=True)
        core.State(core.STATE_PATH).set("output_dir", str(picked))  # 체크포인트 파일이 생겨 다음부터는 바로 본 화면이다
        self.window.show_main()
        self.window.refresh_idle()


class MainWindow(QMainWindow):
    def __init__(self, serve=False):
        super().__init__()
        app = QApplication.instance()
        if app is not None and not app.property("npay_theme"):
            apply_theme(app)
        self.setWindowIcon(app_icon())
        self.resize(1180, 820)
        self.setMinimumSize(920, 640)
        self.bridge = Bridge()
        self.remote = RemoteBridge()
        self.cancel_event = threading.Event()
        self.worker = None
        self.uninstall_on_exit = False
        self.cancellable = True
        self.current_task = None
        self.events = session.EventLog()
        self.window_log = WindowLog()
        self.pending = None  # 열려 있는 질문 {id, req, dialog, remote}
        self.question_seq = 0
        self.server = None
        self._snapshot_lock = threading.Lock()
        self.snapshot = {"steps": {}, "current": None, "overall": None, "task": None, "notice": ""}
        self.last_idle = None
        self.guide_shown = False
        self.flow_finished = False
        self.progress_value = 0.0  # 막대 값(0~1). 한 단계 안에서는 줄어들지 않는다.
        self.task_fraction = None
        self.download_info = ""  # 다운로드 중이면 막대 오른쪽에 쓸 "속도 · 남은 시간"
        self.continue_pending = True  # 창이 처음 뜰 때 한 번 '계속하시겠습니까?'를 묻는다
        self.continue_dialog = None
        self._build()
        self._connect()
        self.retranslate()
        self.refresh_idle()
        self.action_button.setFocus()
        if serve:
            self.start_server()

    # 세션 서버
    def start_server(self):
        """터미널(app.cli)이 붙을 세션을 연다. 다른 창이 이미 열려 있으면 SessionBusy."""
        self.server = session.Server(self.handle_remote).start()

    def handle_remote(self, op, args):
        """세션 서버 스레드에서 불린다. 읽기는 스냅숏으로, 바꾸는 일은 메인 스레드로 넘겨 답을 기다린다."""
        if op == "status":
            with self._snapshot_lock:
                snap = json.loads(json.dumps(self.snapshot))
            pending = self.pending
            snap.update({"ok": True, "running": self.worker is not None, "cancellable": self.cancellable,
                         "question": pending["question"] if pending else None,
                         "next_seq": self.events.next_seq, "language": language()})
            return snap
        if op == "events":
            events, nxt = self.events.since(int(args.get("since", 0)))
            return {"ok": True, "events": events, "next": nxt}
        if op not in ("answer", "start", "stop"):
            return {"ok": False, "error": f"unknown op: {op}"}
        call = {"op": op, "args": args, "event": threading.Event(), "reply": None}
        self.remote.call.emit(call)
        if not call["event"].wait(30):
            return {"ok": False, "error": "timeout"}
        return call["reply"]

    def on_remote(self, call):
        op, args = call["op"], call["args"]
        try:
            if op == "answer":
                call["reply"] = self.remote_answer(args.get("id"), args.get("value"), bool(args.get("cancel")))
            elif op == "start":
                mode, step = args.get("mode", "resume"), args.get("step")
                if self.worker:
                    call["reply"] = {"ok": False, "error": "already running"}
                elif mode not in ("resume", "restart", "from", "setup") or (
                        mode == "from" and step not in core.STEP_NAMES):
                    call["reply"] = {"ok": False, "error": f"bad mode/step: {mode} {step}"}
                else:
                    self.on_log(t("main.remote_start", mode=mode + (f" {step}" if step else "")), "warn")
                    self.start(mode, step)
                    call["reply"] = {"ok": True}
            elif op == "stop":
                if not self.worker:
                    call["reply"] = {"ok": False, "error": "not running"}
                elif not self.cancellable:
                    call["reply"] = {"ok": False, "error": t("main.stop_button.writing")}
                else:
                    self.on_log(t("main.remote_stop"), "warn")
                    if self.pending:  # 질문을 기다리는 중이면 그 질문을 멈춤으로 닫는다.
                        self.remote_answer(self.pending["id"], None, True)
                    self.on_stop()
                    call["reply"] = {"ok": True}
        except Exception as exc:
            call["reply"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            call["event"].set()

    def remote_answer(self, qid, value, cancel):
        pending = self.pending
        if not pending or pending["id"] != qid:
            return {"ok": False, "error": "no such question"}
        req = pending["req"]
        if cancel:
            req["cancelled"] = True
            self.on_log(t("main.remote_cancel"), "warn")
        else:
            try:
                req["result"] = check_answer(req, value)
            except ValueError as exc:
                return {"ok": False, "error": str(exc)}
            shown = "***" if req["kind"] == "password" else value
            self.on_log(t("main.remote_answer", answer=shown), "say")
        pending["remote"] = True
        dialog = pending.get("dialog")
        if dialog is not None:
            dialog.done(0)
        return {"ok": True}

    def _update_snapshot(self, **changes):
        with self._snapshot_lock:
            self.snapshot.update(changes)

    # 화면 구성
    def _build(self):
        # 바탕(bench) 위에 왼쪽 단계 레일, 오른쪽 작업 패널(panel), 아래 버튼 줄. 카드 대신 평면 패널로 나눈다.
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(20, 14, 20, 16)
        root.setSpacing(14)

        # 머리: 제목 (언어는 시작 화면에서 고른다)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.title_label = QLabel()
        self.title_label.setObjectName("title")
        top.addWidget(self.title_label)
        top.addStretch(1)
        root.addLayout(top)

        body = QHBoxLayout()
        body.setSpacing(16)

        # 왼쪽 레일: 단계 목록. 고르는 목록이 아니라 상태와 툴팁(설명)만 보여 준다.
        rail = QVBoxLayout()
        rail.setContentsMargins(0, 0, 0, 0)
        rail.setSpacing(12)
        self.step_list = QListWidget()
        self.step_list.setObjectName("steps")
        self.step_list.setItemDelegate(StepDelegate(self.step_list))
        self.step_list.setSelectionMode(QAbstractItemView.NoSelection)
        self.step_list.setFocusPolicy(Qt.NoFocus)
        self.step_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.step_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.step_list.setFixedWidth(248)
        self.step_list.setFixedHeight(StepDelegate.HEIGHT * len(core.STEP_NAMES) + 4)
        self.step_list.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for i, step in enumerate(core.STEP_NAMES, 1):
            item = QListWidgetItem()
            item.setData(STEP_ROLE, step)
            item.setData(NUMBER_ROLE, i)
            item.setSizeHint(QSize(220, StepDelegate.HEIGHT))
            self.step_list.addItem(item)
        rail.addWidget(self.step_list)
        rail.addStretch(1)
        body.addLayout(rail)

        # 오른쪽 작업 패널: 현재 단계와 이 단계의 남은 시간, 지금 할 일, 전체 진행 막대, 기록
        work = card("panel")
        wlay = QVBoxLayout(work)
        wlay.setContentsMargins(24, 20, 24, 24)
        wlay.setSpacing(16)
        head = QHBoxLayout()
        head.setSpacing(10)
        self.step_index = QLabel()
        self.step_index.setObjectName("stepIndex")
        head.addWidget(self.step_index, 0, Qt.AlignTop)
        self.step_title = QLabel()
        self.step_title.setObjectName("stepTitle")
        head.addWidget(self.step_title, 1, Qt.AlignTop)
        eta = QVBoxLayout()
        eta.setSpacing(2)
        self.eta_label = QLabel()
        self.eta_label.setObjectName("eta")
        self.eta_label.setAlignment(Qt.AlignRight)
        eta.addWidget(self.eta_label)
        head.addLayout(eta)
        wlay.addLayout(head)

        self.notice = NoticePanel()
        self.notice_text = self.notice.text
        self.notice.hide()
        wlay.addWidget(self.notice)

        # 전체 진행 막대 하나. 왼쪽은 지금 작업(없으면 단계) 이름, 오른쪽은 다운로드면 속도·남은 시간, 아니면 퍼센트.
        # 윗줄은 전체 진행 막대, 아랫줄은 진행률을 아는 작업(해시, zip, 풀기, USER 읽기 등) 동안만 보이는 작업 막대다.
        self.task_row = QWidget()
        task = QGridLayout(self.task_row)
        task.setContentsMargins(0, 0, 0, 0)
        task.setHorizontalSpacing(16)
        task.setVerticalSpacing(6)
        task.setColumnStretch(1, 1)
        self.task_label = QLabel()
        self.task_label.setObjectName("taskLabel")
        task.addWidget(self.task_label, 0, 0)
        self.task_bar = QProgressBar()
        self.task_bar.setRange(0, 1000)
        self.task_bar.setTextVisible(False)
        self.task_bar.setFixedHeight(6)
        task.addWidget(self.task_bar, 0, 1, Qt.AlignVCenter)
        self.task_info = QLabel("")
        self.task_info.setObjectName("taskInfo")
        self.task_info.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        task.addWidget(self.task_info, 0, 2)
        self.work_bar = QProgressBar()
        self.work_bar.setObjectName("workBar")
        self.work_bar.setRange(0, 1000)
        self.work_bar.setTextVisible(False)
        self.work_bar.setFixedHeight(4)
        task.addWidget(self.work_bar, 1, 1, 1, 2, Qt.AlignVCenter)  # 퍼센트 칸까지 걸쳐 윗줄 막대 폭을 줄이지 않는다
        self.work_info = QLabel("")
        self.work_info.setObjectName("workInfo")
        self.work_info.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        task.addWidget(self.work_info, 2, 1, 1, 2)
        self.hide_work()
        wlay.addWidget(self.task_row)

        self.log = LogView()
        self.log.setObjectName("log")
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(20000)
        self.log.setFont(mono_font(13))
        wlay.addWidget(self.log, 1)
        body.addWidget(work, 1)
        root.addLayout(body, 1)

        # 아래: 왼쪽에 '이전', 오른쪽에 '다음'. '다음'(초록)은 쉬는 중에 체크포인트의 다음 단계 하나를 하고 멈춘다.
        # 진행 중에는 같은 버튼이 '멈춤'(빨간 외곽선)이 된다. 기기에 쓰는 중이라 못 누르면 왼쪽에 이유를 적는다.
        # '이전'은 쉬는 중에만 눌리고, 체크포인트의 다음 단계를 하나 앞으로 옮긴다(기기에는 쓰지 않는다).
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        self.back_button = make_button("")
        buttons.addWidget(self.back_button)
        buttons.addStretch(1)  # 안내가 비어 숨어도 버튼이 늘어나지 않고 양 끝에 붙는다
        self.stop_hint = HintLabel(Qt.AlignRight)
        buttons.addWidget(self.stop_hint)
        self.action_button = make_button("", "primary")
        self.next_text = ""  # 쉬는 중에 버튼에 쓸 '다음: N. 제목'
        buttons.addWidget(self.action_button)
        root.addLayout(buttons)
        # 체크포인트가 없으면 시작 화면(언어, 산출물 폴더)을 먼저 보여 준다.
        self.start_page = StartPage(self)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.start_page)
        self.stack.addWidget(central)
        self.stack.setCurrentWidget(central if core.STATE_PATH.exists() else self.start_page)
        self.main_page = central
        self.setCentralWidget(self.stack)

        # 움직임은 진행 중 LED의 은은한 깜빡임 하나뿐이다.
        self.pulse_timer = QTimer(self)
        self.pulse_timer.setInterval(50)
        self.pulse_timer.timeout.connect(self._pulse)
        # 실행 중에는 1초마다 이 단계의 남은 시간과 막대를 다시 계산한다.
        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(1000)
        self.tick_timer.timeout.connect(self._tick)
        self.step_clock = None  # (이 단계를 시작한 시각, 이 단계 예상 초)
        self.last_step = None

    def retranslate(self):
        """지금 언어로 고정 문구를 다시 쓴다. 기록에 이미 쓴 줄은 그대로 둔다."""
        self.setWindowTitle(t("main.window_title"))
        self.title_label.setText(t("main.title"))
        self.notice.setAccessibleName(t("main.section_notice"))
        self.notice.title.setText(t("main.section_notice"))
        self.task_bar.setAccessibleName(t("main.section_progress"))
        self.log.setAccessibleName(t("main.section_log"))
        self.start_page.retranslate()
        self.update_buttons()

    def _connect(self):
        b = self.bridge
        b.log.connect(self.on_log)
        b.steps.connect(self.on_steps)
        b.overall.connect(self.on_overall)
        b.task_start.connect(self.on_task_start)
        b.task.connect(self.on_task)
        b.task_done.connect(self.on_task_done)
        b.busy.connect(self.on_busy)
        b.request.connect(self.on_request)
        self.remote.call.connect(self.on_remote)
        self.action_button.clicked.connect(self.on_action)
        self.back_button.clicked.connect(self.on_back)
        try:  # OS의 다크·라이트 전환을 따른다.
            QGuiApplication.styleHints().colorSchemeChanged.connect(self.on_scheme_changed)
        except AttributeError:
            pass

    def set_language(self, code):
        if code == language():
            return
        set_language(code, persist=True)
        guide_only = self.guide_shown and self.log.document().blockCount() <= len(t("guide.usage").splitlines()) + 2
        self.retranslate()
        self.refresh_idle() if not self.worker else self.step_list.viewport().update()
        if self.last_overall:
            self.on_overall(*self.last_overall)
        if guide_only:
            self.log.clear()
            self.on_log(t("guide.usage"), "say")

    def on_scheme_changed(self, *_):
        if os.environ.get("NPAY_THEME", "").lower() in THEMES:
            return
        apply_theme(QApplication.instance())
        self.step_list.viewport().update()
        self.notice.update()

    # 대기 화면
    last_overall = None

    def refresh_idle(self):
        flow = core.Flow(GuiUI(self.bridge, self.cancel_event), core.STATE_PATH)
        target = flow.plan_start("next")  # '다음'이 할 단계. 체크포인트가 없으면 1단계, 다 끝났으면 None
        self.flow_finished = target is None
        states = {s: {"done": "done", "skipped": "skipped"}.get(flow.step_status(s), "pending") for s in core.STEP_NAMES}
        self.on_steps(states, target, idle=True)
        if self.flow_finished:
            self.last_overall = None
            self.progress_value = 1.0
            self.step_index.hide()
            self.step_title.setText(t("main.finished_all"))
            self.eta_label.setText(t("main.finished_at", when=flow.state.get("finished_at")))
            self._update_progress()
            self.task_label.setText(t("main.section_progress"))
            self.next_text = t("main.restart_button")  # 다 마치면 '처음으로'가 된다
        else:
            self.eta_label.setText("")  # '이전'으로 다 끝난 흐름에서 돌아오면 마친 시각을 지운다
            flow.report_overall(target)
            self.next_text = t("main.next_button", number=core.STEP_NAMES.index(target) + 1,
                               title=core.step_title(target))
        if not self.log.toPlainText().strip():
            self.on_log(t("guide.usage"), "say")
            self.guide_shown = True
        self.update_buttons()

    def update_buttons(self):
        """쉬는 중이면 '다음', 진행 중이면 '멈춤'으로 버튼 하나의 글자, 색, 활성 여부를 바꾼다."""
        button = self.action_button
        running = self.worker is not None
        if running:
            enabled = self.cancellable and not self.cancel_event.is_set()
            text, kind = t("main.stop_button"), "danger"
        else:
            enabled, text, kind = True, self.next_text, "primary"
        # 포커스가 있던 버튼을 끄면 Qt가 포커스를 엉뚱한 곳으로 넘긴다. 기록으로 옮겨 둔다.
        if not enabled and QApplication.focusWidget() is button:
            self.log.setFocus()
        button.setText(text)
        button.setEnabled(enabled)
        if button.objectName() != kind:
            button.setObjectName(kind)
            button.style().unpolish(button)
            button.style().polish(button)
        self.back_button.setText(t("main.back_button"))
        self.back_button.setEnabled(not running and self.back_target() is not None)
        writing = running and not self.cancellable
        button.setToolTip(t("main.stop_button.writing") if writing else "")
        self.stop_hint.setText(t("main.stop_button.writing") if writing else "")

    def on_action(self):
        if self.worker:
            self.on_stop()
        elif self.flow_finished:
            self.reset_to_start()
        else:
            self.start("next")

    def back_target(self):
        """'이전'이 체크포인트의 다음으로 둘 단계. 1단계거나 시작 전이면 None."""
        state = core.State(core.STATE_PATH)
        nxt = state.get("next")
        if nxt == "finished":
            return core.STEP_NAMES[-1]
        if nxt not in core.STEP_NAMES:
            return None
        current = core.Flow(GuiUI(self.bridge, self.cancel_event), core.STATE_PATH).plan_start("next")
        index = core.STEP_NAMES.index(current)
        return core.STEP_NAMES[index - 1] if index > 0 else None

    def on_back(self):
        """체크포인트의 다음 단계를 하나 앞으로 옮긴다. 그 단계의 완료 표시만 지우고, 받아 둔 파일과
        하위 단계 기록은 남겨서 다시 하면 끝난 부분은 확인만 하고 넘어간다. 기기에 쓰는 단계면 한 번 더 묻는다."""
        target = self.back_target()
        if self.worker or target is None:
            return
        number, title = core.STEP_NAMES.index(target) + 1, core.step_title(target)
        if target in core.WRITE_STEPS and not self.message(
                "warning", t("main.back_write_title"), t("main.back_write_text", number=number, title=title),
                ask=True, default_yes=False):
            return
        if self.worker:  # 묻는 사이 터미널에서 시작했으면 그대로 둔다
            return
        state = core.State(core.STATE_PATH)
        state.delete(f"step_{target}", "finished_at")
        state.set("next", target)
        self.on_log(t("main.back_done", number=number, title=title), "say")
        self.refresh_idle()

    # 실행
    def show_main(self):
        self.stack.setCurrentWidget(self.main_page)
        self.focus_default()

    def focus_default(self):
        """첫 포커스는 '다음'(못 누르면 기록)에 둔다."""
        (self.action_button if self.action_button.isEnabled() else self.log).setFocus()

    def showEvent(self, event):
        super().showEvent(event)
        if self.stack.currentWidget() is self.main_page:
            self.focus_default()
        if self.continue_pending:  # 창이 그려진 뒤에 묻는다
            self.continue_pending = False
            QTimer.singleShot(0, self.ask_continue)

    def ask_continue(self):
        """진행 중인 체크포인트가 있으면 '계속하시겠습니까?'를 묻는다. 예는 다음 단계를 바로 시작하고,
        아니요는 한 번 더 확인한 뒤 체크포인트와 세션 기록을 지우고 시작 화면으로 간다(받아 둔 백업·빌드 파일은 그대로).
        Esc나 닫기, 확인에서 아니요는 아무것도 하지 않는다."""
        if self.worker or core.State(core.STATE_PATH).get("next") not in core.STEP_NAMES:
            return
        target = core.Flow(GuiUI(self.bridge, self.cancel_event), core.STATE_PATH).plan_start("next")
        dialog = MessageDialog(self, "question", t("main.continue_title"),
                               t("main.continue_text", number=core.STEP_NAMES.index(target) + 1,
                                 title=core.step_title(target)),
                               [("yes", t("common.yes")), ("no", t("common.no"))], default="yes")
        self.continue_dialog = dialog
        try:
            dialog.exec()
        finally:
            self.continue_dialog = None
        if dialog.choice == "yes":
            self.start("next")
        elif dialog.choice == "no" and not self.worker:
            self.reset_to_start()

    def reset_to_start(self):
        """진행 기록을 지울지 한 번 더 묻고(기본 '아니요'), 예면 체크포인트와 세션 기록을 지우고 시작 화면으로 간다.
        받아 둔 백업·빌드 파일은 그대로다. '계속하시겠습니까?'의 아니요와 다 마친 뒤의 '처음으로'가 쓴다."""
        # 완료한 단계 기록이 한 번에 사라지므로 기본을 '아니요'로 두고 묻는다.
        if not self.message("warning", t("main.discard_title"), t("main.discard_text"), ask=True,
                            default_yes=False) or self.worker:
            return
        core.State(core.STATE_PATH).clear()
        self.log.clear()
        self.events.clear()  # 터미널 attach에 지운 기록이 다시 나오지 않게
        self.notice.hide()
        self._update_snapshot(notice="")
        self.refresh_idle()
        self.stack.setCurrentWidget(self.start_page)

    def message(self, kind, title, text, ask=False, default_yes=True):
        """알림(확인 하나) 또는 예/아니요 질문. 질문이면 '예'를 눌렀는지 돌려준다."""
        if ask:
            buttons, default, escape = [("yes", t("common.yes")), ("no", t("common.no"))], \
                "yes" if default_yes else "no", "no"
        else:
            buttons, default, escape = [("ok", t("common.ok"))], "ok", "ok"
        dialog = MessageDialog(self, kind, title, text, buttons, default=default, escape=escape)
        dialog.exec()
        return dialog.choice == "yes"

    def start(self, mode, step=None):
        if self.continue_dialog is not None:  # 터미널에서 시작하면 열려 있던 '계속' 질문은 닫는다
            self.continue_dialog.done(0)
        self.show_main()
        if self.worker:
            return
        self.cancel_event.clear()
        self.cancellable = True
        self.step_clock = None
        self.task_fraction = None
        self.download_info = ""
        self.notice.hide()
        self._update_snapshot(notice="")
        self.worker = Worker(self.bridge, self.cancel_event, mode, step)
        self.worker.finished_with.connect(self.on_finished)
        self.worker.start()
        self.tick_timer.start()
        self.eta_label.setText("")  # 오른쪽 위에는 다 마친 시각만 쓴다
        self.update_buttons()

    def on_stop(self):
        if self.worker and self.cancellable:
            self.cancel_event.set()
            self.update_buttons()
            self.on_log(t("main.stopping"), "warn")

    def on_finished(self, status, message):
        """한 단계를 마치면(step) 기록에 한 줄만 남긴다. 전부 완료, 멈춤, 오류일 때만 대화상자를 띄운다."""
        self.worker.wait()
        # 원라인 설치본이면 창을 닫을 때 프로그램 폴더를 지운다(흐름이 안내를 띄웠다).
        self.uninstall_on_exit = self.uninstall_on_exit or getattr(self.worker, "uninstall", False)
        self.worker = None
        self.tick_timer.stop()
        self.hide_work()
        self.current_task = None
        self.step_clock = None
        self.task_fraction = None
        self.download_info = ""
        self.task_info.setToolTip("")
        self._update_snapshot(task=None)
        self.on_log(message, "heading" if status in ("step", "done") else "warn")
        self.events.add("finished", f"{status}: {message}")
        self.refresh_idle()
        if status == "step" or not (self.server is None or self.isVisible()):
            return
        kind, title = {"done": ("info", "main.finished_title"), "stopped": ("warning", "main.finished_title.stopped"),
                       "error": ("danger", "main.finished_title.error")}[status]
        self.message(kind, t(title), message)

    def closeEvent(self, event):
        if self.worker:
            if not self.cancellable:
                self.message("warning", t("main.close_busy_title"), t("main.close_busy_text"))
                event.ignore()
                return
            if not self.message("question", t("main.close_title"), t("main.close_question"), ask=True,
                                default_yes=False):
                event.ignore()
                return
            self.cancel_event.set()
            if self.pending:
                self.remote_answer(self.pending["id"], None, True)
            self.worker.wait(15000)
        self.stop_server()
        event.accept()

    def stop_server(self):
        if self.server:
            self.server.close()
            self.server = None

    # 신호 처리
    def on_log(self, text, kind):
        self.events.add(kind, text)
        self.window_log.write(kind, text)
        if kind == "output":
            self.append_output(text)
            return
        if kind == "notice":
            set_linked_text(self.notice_text, text)
            self.notice.show()
            self._update_snapshot(notice=text)
        fmt = QTextCharFormat()
        color = {"warn": "red", "notice": "amber_ink", "heading": "blue"}.get(kind)
        if color:
            fmt.setForeground(QColor(TOKENS[color]))
        if kind == "heading":
            fmt.setFontWeight(QFont.Bold)
        cursor = self.log.textCursor()
        cursor.movePosition(QTextCursor.End)
        if self.log.document().lastBlock().text():
            cursor.insertBlock(QTextBlockFormat(), QTextCharFormat())
        prefix = t(f"main.log_prefix.{kind}") if kind in ("warn", "notice", "heading") else ""
        insert_linked(cursor, prefix + text, fmt)
        cursor.insertBlock(QTextBlockFormat(), QTextCharFormat())
        self.log.setTextCursor(cursor)
        self.log.ensureCursorVisible()
        if kind != "say" or text != t("guide.usage"):
            self.guide_shown = False

    def append_output(self, text):
        """명령 출력을 붙인다. \\r은 같은 줄을 다시 쓰는 진행 막대라 마지막 줄을 바꾼다.
        Windows 프로그램의 줄 끝 \\r\\n은 줄바꿈이다(진행 줄로 보면 그 줄이 지워진다)."""
        text = ANSI.sub("", text).replace("\r\n", "\n")
        cursor = self.log.textCursor()
        cursor.movePosition(QTextCursor.End)
        plain = QTextCharFormat()
        lines = text.split("\n")
        for i, line in enumerate(lines):
            if i:
                cursor.insertBlock(QTextBlockFormat(), plain)
            if "\r" in line:
                line = line.rsplit("\r", 1)[1]
                cursor.movePosition(QTextCursor.StartOfBlock, QTextCursor.KeepAnchor)
                cursor.removeSelectedText()
            insert_linked(cursor, line, plain)
        self.log.setTextCursor(cursor)
        self.log.ensureCursorVisible()

    def on_steps(self, states, current, idle=False):
        shown = {}
        for i in range(self.step_list.count()):
            item = self.step_list.item(i)
            step = item.data(STEP_ROLE)
            state = states.get(step, "pending")
            if idle and step == current:
                state = "next"
            shown[step] = state
            item.setData(STATE_ROLE, state)
            item.setData(CURRENT_ROLE, step == current)
            title = core.step_title(step)
            # 그리기는 StepDelegate가 한다. 글자는 화면 읽기 프로그램과 도움말용이다.
            item.setText(f"{i + 1}. {title}")
            item.setToolTip(f"{title} — {core.step_detail(step)}")
            item.setData(Qt.AccessibleTextRole, f"{i + 1}. {title}, {state_label(state) or t('main.state_pending')}")
        self._update_snapshot(steps=shown, current=current)
        self.step_list.viewport().update()
        running = "running" in shown.values()
        if running and motion_allowed():
            self.pulse_timer.start()
        else:
            self.pulse_timer.stop()
            self.step_list.itemDelegate().level = 1.0

    def _pulse(self):
        """진행 중 LED를 1.6초 주기로 은은하게 밝혔다 줄인다. 그 칸만 다시 그린다."""
        delegate = self.step_list.itemDelegate()
        delegate.level = 0.5 + 0.5 * math.cos(time.monotonic() * 2 * math.pi / 1.6)
        for i in range(self.step_list.count()):
            item = self.step_list.item(i)
            if item.data(STATE_ROLE) == "running":
                self.step_list.viewport().update(self.step_list.visualItemRect(item))

    def _tick(self):
        """실행 중 1초마다: 막대를 다시 계산한다."""
        self._update_progress()

    def _update_progress(self):
        """전체 진행 막대. 단계를 시작할 때의 전체 비율에 이 단계 몫(단계 예상 / 전체 예상)만큼 더한다.
        단계 안의 진행은 작업 진행도, 모르면 지난 시간 / 예상(최대 0.9)이다. 한 단계 안에서는 줄어들지 않는다."""
        value = self.progress_value
        if self.last_overall:
            fraction, _, _, step_eta, total_eta = self.last_overall
            value = fraction
            if self.worker and self.step_clock:
                total = total_eta / (1 - fraction) if fraction < 1 else 0
                share = step_eta / total if total else 0
                if self.task_fraction is not None:
                    inner = self.task_fraction
                elif self.step_clock[1]:
                    inner = min(0.9, (time.monotonic() - self.step_clock[0]) / self.step_clock[1])
                else:
                    inner = 0.0
                value = max(self.progress_value, min(1.0, fraction + share * max(0.0, min(inner, 1.0))))
        self.progress_value = value
        self.task_bar.setValue(round(value * 1000))
        self.task_info.setText(self.download_info or f"{value * 100:.0f}%")
        if not self.current_task and self.last_overall:
            self.task_label.setText(core.step_title(core.STEP_NAMES[self.last_overall[1]]))

    def on_overall(self, fraction, index, elapsed, step_eta, total_eta):
        new_step = self.last_step != index
        self.last_overall = (fraction, index, elapsed, step_eta, total_eta)
        count = len(core.STEP_NAMES)
        self.step_index.setText(f"{index + 1}/{count}")
        self.step_index.show()
        self.step_title.setText(core.step_title(core.STEP_NAMES[index]))
        if self.worker and (self.step_clock is None or new_step):
            self.step_clock = (time.monotonic(), step_eta)
        if new_step or not self.worker:
            self.progress_value = fraction
        self.last_step = index
        self._update_progress()
        self._update_snapshot(overall={"fraction": fraction, "step_index": index, "step_count": count,
                                       "elapsed": elapsed, "step_eta": step_eta, "total_eta": total_eta})

    def show_work(self, fraction, info):
        self.work_bar.setValue(round(max(0.0, min(fraction, 1.0)) * 1000))
        self.work_info.setText(info)
        self.work_bar.show()
        self.work_info.show()

    def hide_work(self):
        self.work_bar.hide()
        self.work_info.hide()
        self.work_info.setText("")

    def on_task_start(self, label, expect, kind):
        self.hide_work()
        self.current_task = label
        self.current_kind = kind
        self.task_fraction = None
        self.download_info = ""
        self.task_label.setText(label)
        self.task_info.setToolTip("")
        info = t("main.task_expect", duration=runner.fmt_dur(expect)) if expect else ""
        self._update_snapshot(task={"label": label, "fraction": None, "info": info})
        self._update_progress()

    def on_task(self, label, fraction, elapsed, eta, detail):
        if label != self.current_task:
            self.on_task_start(label, 0, "")
        self.task_fraction = fraction
        remaining = eta is not None and t("main.task_remaining", duration=runner.fmt_dur(eta))
        if getattr(self, "current_kind", "") == "download":
            # 다운로드: 파일 이름은 왼쪽 라벨, 오른쪽에는 속도와 남은 시간만.
            self.download_info = " · ".join(p for p in (detail, remaining) if p)
            self._update_snapshot(task={"label": label, "fraction": fraction, "info": self.download_info})
        else:
            # 창에는 퍼센트만 둔다. 작업의 진행률·경과·남은 시간은 툴팁과 세션 status에 싣는다.
            parts = [t("main.task_elapsed", duration=runner.fmt_dur(elapsed))]
            if fraction is not None:
                parts.insert(0, f"{fraction * 100:.1f}%")
            if detail:
                parts.append(detail)
            if remaining:
                parts.append(remaining)
            self.task_info.setToolTip(", ".join(parts))
            self._update_snapshot(task={"label": label, "fraction": fraction, "info": " · ".join(parts)})
            # 진행률을 아는 작업이면 아랫줄 작업 막대에 크기·속도·남은 시간을 보여 준다.
            if fraction is not None:
                self.show_work(fraction, " · ".join(p for p in (detail, remaining) if p))
            else:
                self.hide_work()
        self._update_progress()

    def on_task_done(self, label, elapsed, ok):
        self.hide_work()
        info = t("main.task_finished" if ok else "main.task_finished.failed", duration=runner.fmt_dur(elapsed))
        self.current_task = None
        self.task_fraction = None
        self.download_info = ""
        self.task_info.setToolTip(info)
        self._update_snapshot(task={"label": label, "fraction": 1.0 if ok else None, "info": info})
        self._update_progress()

    def on_busy(self, cancellable):
        self.cancellable = cancellable
        self.update_buttons()

    def _dialog(self, req):
        """질문 종류에 맞는 대화상자와, 확인했을 때 값을 읽는 함수를 돌려준다."""
        kind = req["kind"]
        if kind == "ask":
            # 위험 질문(기기에 쓰기 등)은 빨간 삼각형과 빨간 문장. Esc는 '아니요'다.
            danger = bool(req.get("danger"))
            d = MessageDialog(self, "danger" if danger else "question",
                              t("dialog.warning_title" if danger else "dialog.ask_title"), req["question"],
                              [("yes", t("common.yes")), ("no", t("common.no"))],
                              default="yes" if req["default"] else "no", escape="no")
            return d, lambda: (d.choice == "yes", False)
        if kind == "choose":
            d = ChooseDialog(self, req["question"], req["options"], req["default"])
            return d, lambda: (d.group.checkedId(), d.result() != QDialog.Accepted)
        if kind == "choose_many":
            d = ChooseManyDialog(self, req["question"], req["choices"], req["default"])
            return d, lambda: (d.multi.selected(), d.result() != QDialog.Accepted)
        if kind == "options":
            d = OptionsDialog(self, req["title"], req["fields"])
            return d, lambda: (d.result_values(), d.result() != QDialog.Accepted)
        if kind == "value":
            d = TextDialog(self, t("dialog.value_title"), req["question"], req["default"])
            return d, lambda: (d.edit.text(), d.result() != QDialog.Accepted)
        if kind == "path":
            d = PathDialog(self, req["question"], req["default"], req["path_kind"])
            return d, lambda: (d.edit.text().strip(), d.result() != QDialog.Accepted)
        if kind == "password":
            d = TextDialog(self, t("dialog.password_title"), req["question"], password=True)
            return d, lambda: (d.edit.text(), d.result() != QDialog.Accepted)
        raise ValueError(kind)

    def on_request(self, req):
        self.question_seq += 1
        pending = {"id": self.question_seq, "req": req, "dialog": None, "remote": False,
                   "question": describe_question(self.question_seq, req)}
        try:
            dialog, read = self._dialog(req)
            pending["dialog"] = dialog
            self.pending = pending
            self.events.add("question", json.dumps(pending["question"], ensure_ascii=False))
            dialog.exec()
            if not pending["remote"]:
                result, cancelled = read()
                if cancelled:
                    req["cancelled"] = True
                else:
                    req["result"] = result
        finally:
            self.pending = None
            req["event"].set()


class WindowLog:
    """창에 붙는 기록을 work/logs/window-<날짜-시각>.log에도 남긴다. 창은 터미널 없이 떠서 화면이 유일한 기록이었다.
    첫 기록 때 파일을 열고, 최근 KEEP개만 둔다. 파일에 쓰지 못해도 창은 그대로 동작한다."""
    KEEP = 20

    def __init__(self):
        self.file = None
        self.failed = False
        self.at_line_start = True

    def _open(self):
        try:
            LOGS_DIR.mkdir(parents=True, exist_ok=True)
            path = LOGS_DIR / f"window-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.log"
            self.file = open(path, "a", encoding="utf-8", newline="\n")
            for old in sorted(LOGS_DIR.glob("window-*.log"))[:-self.KEEP]:
                old.unlink(missing_ok=True)
        except OSError:
            self.failed = True

    def write(self, kind, text):
        if self.failed:
            return
        if self.file is None:
            self._open()
            if self.failed:
                return
        text = ANSI.sub("", text).replace("\r\n", "\n")
        if kind != "output":  # 안내·경고는 시각과 종류를 붙여 한 줄로 쓴다
            lead = "" if self.at_line_start else "\n"
            text = f"{lead}[{time.strftime('%H:%M:%S')} {kind}] {text}\n"
        if not text:
            return
        try:
            self.file.write(text)
            self.file.flush()
            self.at_line_start = text.endswith("\n")
        except OSError:
            self.failed = True


def log_failure(where):
    """창 밖으로 보이지 않는 오류를 work/gui.log에 남긴다(실행기가 터미널 없이 띄우므로)."""
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {where}\n{traceback.format_exc()}\n")
    except OSError:
        pass


def main():
    try:
        app = QApplication(sys.argv)
        app.setApplicationName(t("main.window_title"))
        app.setWindowIcon(app_icon())
        apply_theme(app)
        window = MainWindow()
        try:
            window.start_server()
        except session.SessionBusy as busy:
            window.message("warning", t("main.session_busy_title"), t("main.session_busy_text", pid=busy.args[0]))
            return 1
        except OSError as exc:
            log_failure("session")
            window.on_log(t("main.session_unavailable", error=exc), "warn")
        app.aboutToQuit.connect(window.stop_server)
        app.aboutToQuit.connect(lambda: window.uninstall_on_exit and folders.schedule_self_delete())
        # kill(SIGTERM)이나 Ctrl-C로 끝나도 세션 파일을 지우도록 Qt 이벤트 루프를 빠져나가게 한다.
        # Python 신호 처리기는 이벤트 루프가 Python 코드로 돌아올 때만 불리므로 타이머로 깨운다.
        import signal
        from PySide6.QtCore import QTimer
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, lambda *_: app.quit())
        wake = QTimer()
        wake.start(500)
        wake.timeout.connect(lambda: None)
        window.show()
        return app.exec()
    except Exception:
        log_failure("main")
        raise


if __name__ == "__main__":
    sys.exit(main())
