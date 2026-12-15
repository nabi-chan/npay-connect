"""창의 테마: 색 토큰(THEMES, TOKENS), 글꼴, 스타일시트·팔레트, 앱 표시와 아이콘 그리기.

모양은 Fusion 스타일 위에 THEMES의 색 토큰으로 만든 스타일시트를 얹는다. 그래서 macOS와 Windows에서 같게
보인다. OS의 색상 모드(다크·라이트)를 따르고, NPAY_THEME=dark|light로 정할 수도 있다.
TOKENS는 apply_theme()이 그 자리에서 내용만 바꾼다. 다른 모듈은 이 dict를 그대로 가져다 쓰고 다시 대입하지 않는다.
"""
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QStyleFactory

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
TOKENS = dict(THEMES["light"])  # apply_theme()가 고른 토큰으로 내용만 바꾼다. 다시 대입하지 않는다.


# ------------------------------------------------------------------ 글꼴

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

# ------------------------------------------------------------------ 상태 아이콘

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
