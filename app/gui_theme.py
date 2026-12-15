"""창의 테마: 색 토큰(THEMES, TOKENS), 글꼴, 스타일시트·팔레트, 앱 표시와 아이콘 그리기.

모양은 Fusion 스타일 위에 THEMES의 색 토큰으로 만든 스타일시트를 얹는다. 그래서 macOS와 Windows에서 같게
보인다. OS의 색상 모드(다크·라이트)를 따르고, NPAY_THEME=dark|light로 정할 수도 있다.
TOKENS는 apply_theme()이 그 자리에서 내용만 바꾼다. 다른 모듈은 이 dict를 그대로 가져다 쓰고 다시 대입하지 않는다.
"""
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QStyleFactory

# 색 토큰. 컴포넌트는 hex를 직접 쓰지 않고 이 이름만 쓴다. 디자인 원본: temp.local/design의 v3 시안(승인 2026-12-15).
# 강조는 녹색 하나(포커스, 진행 막대, 진행 중 단계, 선택, 기본 버튼). 앰버는 '지금 할 일', 빨강은 멈춤·위험·실패에만 쓴다.
# 그림자·그라데이션 없이 면과 1px 선으로 나눈다. 글자 대비는 바탕 위 4.5:1 이상, 입력 테두리(edge)는 3:1 이상이다.
THEMES = {
    "light": {
        "bench": "#F3F5F4", "panel": "#FFFFFF", "well": "#F7F8F8", "sunken": "#EDF0EE",
        "ink": "#111814", "muted": "#5A6660", "faint": "#A7B0AB",
        "rule": "#E2E6E4", "edge": "#8B948F", "hover": "#E4E9E6",
        "green": "#0B7D43", "green_hover": "#0A8F4C", "green_pressed": "#086A38", "on_green": "#FFFFFF",
        "green_soft": "#E7F4EC", "green_line": "#BFE3CD", "selection": "#CDEBD9",
        "amber": "#C98200", "amber_soft": "#FFF4D9", "amber_ink": "#845400",
        "red": "#C2352A", "red_soft": "#FCEBEA", "on_red": "#FFFFFF",
    },
    "dark": {
        "bench": "#111513", "panel": "#191E1B", "well": "#151917", "sunken": "#202622",
        "ink": "#E7ECE9", "muted": "#98A39D", "faint": "#56605A",
        "rule": "#29302C", "edge": "#66726B", "hover": "#2A322D",
        "green": "#3DD68C", "green_hover": "#5BE09F", "green_pressed": "#2FBE79", "on_green": "#0C130F",
        "green_soft": "#16301F", "green_line": "#235A3A", "selection": "#1F4A31",
        "amber": "#F2B84B", "amber_soft": "#2D2412", "amber_ink": "#F2B84B",
        "red": "#F26B60", "red_soft": "#3A2220", "on_red": "#120C0B",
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
    # 간격은 4의 배수. 모서리: 조작 요소 8px, 카드·기록 10px, 대화상자 내부는 바탕 그대로.
    # 포커스 테두리가 생겨도 크기가 바뀌지 않게 버튼과 입력 칸은 늘 2px 테두리(평소에는 투명)를 둔다.
    return f"""
QMainWindow {{ background: {tk['bench']}; }}
QDialog {{ background: {tk['panel']}; }}
QWidget {{ color: {tk['ink']}; }}
QToolTip {{ background: {tk['panel']}; color: {tk['ink']}; border: 1px solid {tk['edge']}; padding: 6px 8px; }}
QLabel#brand {{ font-size: {SIZE_BODY + 1}px; font-weight: 700; }}
QLabel#brandSub {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; }}
QLabel#startTitle {{ font-size: {SIZE_HERO + 2}px; font-weight: 700; }}
QLabel#startLead {{ color: {tk['muted']}; }}
QLabel#fieldLabel {{ font-weight: 700; color: {tk['ink']}; }}
QLabel#stepIndex {{ background: {tk['green_soft']}; color: {tk['green']}; font-size: {SIZE_SMALL + 1}px; font-weight: 700;
    border-radius: 6px; padding: 3px 8px; }}
QLabel#stepTitle {{ font-size: {SIZE_HEAD + 3}px; font-weight: 700; }}
QLabel#stepSub {{ color: {tk['muted']}; }}
QLabel#eta {{ color: {tk['muted']}; font-size: {SIZE_SMALL + 1}px; font-weight: 600; }}
QLabel#sectionLabel {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; font-weight: 700; }}
QLabel#muted, QLabel#help, QLabel#hint {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; }}
QLabel#question {{ font-size: {SIZE_LEAD}px; font-weight: 700; }}
QLabel#field {{ font-weight: 600; }}
QLabel#taskLabel {{ font-weight: 600; }}
QLabel#noticeTitle {{ color: {tk['amber_ink']}; font-size: {SIZE_SMALL}px; font-weight: 700; }}
QLabel#taskInfo, QLabel#overallInfo {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; }}
QLabel#message {{ font-size: {SIZE_BODY}px; }}
QLabel#messageDanger {{ font-size: {SIZE_BODY}px; color: {tk['red']}; font-weight: 600; }}
QLabel#danger {{ color: {tk['red']}; }}
QLabel#badge {{ background: {tk['sunken']}; color: {tk['muted']}; font-size: {SIZE_SMALL}px; font-weight: 700;
    border-radius: 9px; padding: 1px 8px; }}
QLabel#tag {{ background: {tk['green_soft']}; color: {tk['green']}; font-size: 11px; font-weight: 700; border-radius: 6px;
    padding: 2px 7px; }}
QLabel#tagGray {{ background: {tk['sunken']}; color: {tk['muted']}; font-size: 11px; font-weight: 700; border-radius: 6px;
    padding: 2px 7px; }}
QLabel#buildName {{ font-weight: 700; }}
QLabel#buildMeta {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; }}

QFrame#rail {{ background: {tk['bench']}; border: none; border-right: 1px solid {tk['rule']}; }}
QLabel#railLabel {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; }}
QFrame#panel {{ background: {tk['panel']}; border: 1px solid {tk['rule']}; }}
QFrame#taskCard, QFrame#buildCard {{ background: {tk['panel']}; border: 1px solid {tk['rule']}; border-radius: 10px; }}
QFrame#taskCard QLabel, QFrame#buildCard QLabel#buildName, QFrame#buildCard QLabel#buildMeta {{ background: transparent; }}
QFrame#rule {{ background: {tk['rule']}; border: none; }}
QScrollArea#builds {{ background: transparent; border: none; }}
QWidget#buildsInner {{ background: transparent; }}

QProgressBar {{ background: {tk['sunken']}; border: none; border-radius: 3px; }}
QProgressBar::chunk {{ background: {tk['green']}; border-radius: 3px; }}
QLabel#workInfo {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; }}

QPlainTextEdit#log {{ background: {tk['well']}; color: {tk['ink']}; border: 1px solid {tk['rule']};
    border-radius: 10px; padding: 10px 12px; selection-background-color: {tk['selection']}; selection-color: {tk['ink']}; }}

QListWidget#steps {{ background: transparent; border: none; outline: none; }}
QListWidget#multi {{ background: {tk['panel']}; border: 1px solid {tk['edge']}; border-radius: 8px;
    padding: 4px; outline: none; }}
QListWidget#multi:focus {{ border: 2px solid {tk['green']}; padding: 3px; }}

QPushButton {{ background: {tk['sunken']}; color: {tk['ink']}; border: 2px solid transparent;
    border-radius: 8px; padding: 0 16px; min-height: 34px; font-weight: 600; }}
QPushButton:hover {{ background: {tk['hover']}; }}
QPushButton:pressed {{ background: {tk['rule']}; }}
QPushButton:focus {{ border-color: {tk['green']}; }}
QPushButton:disabled {{ color: {tk['faint']}; background: transparent; }}
QPushButton#primary {{ background: {tk['green']}; color: {tk['on_green']}; font-weight: 700; }}
QPushButton#primary:hover {{ background: {tk['green_hover']}; }}
QPushButton#primary:pressed {{ background: {tk['green_pressed']}; }}
QPushButton#primary:focus {{ border-color: {tk['ink']}; }}
QPushButton#primary:disabled {{ background: transparent; color: {tk['faint']}; }}
QPushButton#danger {{ background: {tk['red_soft']}; color: {tk['red']}; font-weight: 700; }}
QPushButton#danger:hover {{ background: {tk['red_soft']}; border-color: {tk['red_soft']}; }}
QPushButton#danger:focus {{ border-color: {tk['red']}; }}
QPushButton#danger:disabled {{ color: {tk['faint']}; background: transparent; }}
QPushButton#dangerSolid {{ background: {tk['red']}; color: {tk['on_red']}; font-weight: 700; }}
QPushButton#dangerSolid:focus {{ border-color: {tk['ink']}; }}
QPushButton#ghostDanger {{ background: transparent; color: {tk['red']}; }}
QPushButton#ghostDanger:hover {{ background: {tk['red_soft']}; }}
QPushButton#ghostDanger:disabled {{ color: {tk['faint']}; background: transparent; }}
QPushButton#railMenu {{ background: transparent; color: {tk['muted']}; text-align: left; padding: 0 10px; min-height: 40px;
    font-weight: 500; }}
QPushButton#railMenu:hover {{ background: {tk['hover']}; }}
QPushButton#railMenu:checked {{ background: {tk['green_soft']}; color: {tk['green']}; font-weight: 700; }}
QFrame#segmented {{ background: {tk['sunken']}; border: none; border-radius: 9px; }}
QPushButton#segment {{ background: transparent; min-height: 30px; padding: 0 12px; border-radius: 7px; font-weight: 600;
    color: {tk['muted']}; }}
QPushButton#segment:hover {{ color: {tk['ink']}; }}
QPushButton#segment:checked {{ background: {tk['panel']}; color: {tk['green']}; font-weight: 700; border: 1px solid {tk['green_line']}; }}
QPushButton#segment:focus {{ border: 2px solid {tk['green']}; }}

QLineEdit {{ background: {tk['panel']}; color: {tk['ink']}; border: 1px solid {tk['edge']};
    border-radius: 8px; padding: 0 11px; min-height: 36px; selection-background-color: {tk['selection']};
    selection-color: {tk['ink']}; }}
QLineEdit:focus {{ border: 2px solid {tk['green']}; padding: 0 10px; }}

QComboBox {{ background: {tk['panel']}; color: {tk['ink']}; border: 1px solid {tk['edge']};
    border-radius: 8px; padding: 0 36px 0 11px; min-height: 38px; }}
QComboBox:focus, QComboBox:on {{ border: 2px solid {tk['green']}; padding: 0 35px 0 10px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 36px; border: none; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; border: none; }}
QComboBox QAbstractItemView {{ background: {tk['panel']}; color: {tk['ink']}; border: 1px solid {tk['edge']};
    padding: 4px; selection-background-color: {tk['selection']}; selection-color: {tk['ink']}; outline: 0; }}
QComboBox QAbstractItemView::item {{ min-height: 32px; padding: 0 8px; }}
QComboBox QAbstractItemView::item:hover {{ background: {tk['hover']}; }}

QFrame#choice, QFrame#mode {{ background: {tk['panel']}; border: 1px solid {tk['rule']}; border-radius: 10px; }}
QFrame#choice:hover, QFrame#mode:hover {{ border-color: {tk['edge']}; }}
QFrame#choice[checked="true"], QFrame#mode[checked="true"] {{ background: {tk['green_soft']}; border: 1px solid {tk['green_line']}; }}
QFrame#choice[focused="true"], QFrame#mode[focused="true"] {{ border: 2px solid {tk['green']}; }}
QFrame#choice QLabel, QFrame#mode QLabel {{ background: transparent; border: none; }}
QLabel#choiceMeta {{ color: {tk['muted']}; font-size: {SIZE_SMALL}px; }}
QLabel#choiceTitle {{ font-weight: 700; }}
QRadioButton {{ background: transparent; spacing: 0; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 9px; border: 2px solid {tk['edge']};
    background: {tk['panel']}; }}
QRadioButton::indicator:checked {{ width: 8px; height: 8px; border: 5px solid {tk['green']}; background: {tk['panel']}; }}
QCheckBox {{ spacing: 10px; min-height: 38px; }}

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
                      (QPalette.PlaceholderText, "muted"), (QPalette.Link, "green"), (QPalette.Mid, "rule"),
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


def paint_alert(painter, s, fill, mark):
    """둥근 경고 표시(!). fill은 원, mark는 느낌표의 색 토큰 이름이다. '지금 할 일'과 경고 대화상자가 쓴다."""
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(TOKENS[fill]))
    painter.drawEllipse(QRectF(0, 0, s, s))
    painter.setPen(QPen(QColor(TOKENS[mark]), s * 0.11, Qt.SolidLine, Qt.RoundCap))
    painter.drawLine(QPointF(s / 2, s * 0.27), QPointF(s / 2, s * 0.54))
    painter.drawPoint(QPointF(s / 2, s * 0.73))
    painter.restore()


def paint_message_icon(painter, s, kind):
    """알림 대화상자의 아이콘. info 초록 체크 원, question 초록 물음표 원, warning 앰버 원,
    danger 연빨강 원에 빨간 느낌표."""
    if kind in ("warning", "danger"):
        paint_alert(painter, s, *(("amber", "panel") if kind == "warning" else ("red_soft", "red")))
        return
    if kind == "info":
        paint_step_icon(painter, QRectF(0, 0, s, s), "done")
        return
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(TOKENS["green"]))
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
    """단계 상태 아이콘(원). 완료 초록 체크, 진행 초록 테두리와 깜빡이는 점, 다음 초록 테두리,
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
        painter.setPen(QPen(QColor(tk["green"]), 2.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(ring)
        if state == "running":
            dot = QColor(tk["green"])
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
