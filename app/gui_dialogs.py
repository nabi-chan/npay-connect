"""창의 대화상자: 알림·예/아니요(MessageDialog), 하나 고르기, 여러 개 고르기, 빌드 옵션, 경로, 한 줄 입력.
세션(app.session)으로 질문을 옮기는 describe_question과 터미널의 답을 확인하는 check_answer도 여기 있다."""
from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QRadioButton, QStyle, QStyledItemDelegate, QVBoxLayout, QWidget,
)

from .gui_theme import TOKENS, message_pixmap
from .gui_widgets import Combo, make_button, shorten_temp_paths, style_buttons, wrap_label
from .i18n import t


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
