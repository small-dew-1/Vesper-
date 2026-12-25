from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QStackedLayout,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from vesper.core.repository import Transcript

from .landscape import Dusk
from .style import button, icon, label

STATUS = {
    "cancelled": "已停止",
    "failed": "生成失败",
    "interrupted": "已中断",
    "running": "正在回复…",
}


class Input(QPlainTextEdit):
    submit = Signal()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and not event.modifiers():
            self.submit.emit()
            event.accept()
        else:
            super().keyPressEvent(event)


class Composer(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("composer")
        shade = QGraphicsDropShadowEffect(self)
        shade.setBlurRadius(24)
        shade.setColor(QColor(47, 32, 105, 24))
        shade.setOffset(0, 4)
        self.setGraphicsEffect(shade)
        form = QVBoxLayout(self)
        form.setContentsMargins(15, 12, 12, 10)
        self.edit = Input()
        self.edit.setPlaceholderText("给晚星发消息…")
        self.edit.setAccessibleName("消息内容")
        self.edit.setFixedHeight(54)
        self.edit.installEventFilter(self)
        self.edit.document().documentLayout().documentSizeChanged.connect(
            lambda size: self.edit.setFixedHeight(
                max(54, min(150, int(size.height() * self.edit.fontMetrics().lineSpacing()) + 12))
            )
        )
        form.addWidget(self.edit)
        self.actions = QHBoxLayout()
        self.actions.addStretch()
        self.hint = label("Enter 发送   ·   Shift + Enter 换行", "muted")
        self.actions.addWidget(self.hint)
        self.actions.addSpacing(6)
        self.send = button(glyph="send", kind="send", tip="发送消息", color="white")
        self.send.setFixedSize(36, 36)
        self.actions.addWidget(self.send)
        form.addLayout(self.actions)

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self.setProperty("active", event.type() == QEvent.FocusIn)
            self.style().polish(self)
        return super().eventFilter(obj, event)


class MessageText(QTextEdit):
    """Measure wrapped plain text at the actual viewport width, including long URLs."""

    def __init__(self, user, text):
        super().__init__()
        self.setObjectName("user" if user else "answer")
        self.setReadOnly(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.limit = 350
        self.update_text(text)

    def update_text(self, text):
        self.setPlainText(text)
        self.fit(self.limit)

    def fit(self, width):
        self.limit = width
        doc = self.document()
        doc.setTextWidth(width - 34)
        self.setFixedWidth(min(width, int(doc.idealWidth()) + 35))
        doc.setTextWidth(self.width() - 32)
        self.setFixedHeight(int(doc.size().height()) + 27)

    def wheelEvent(self, event):
        event.ignore()


class Bubble(QWidget):
    def __init__(self, user, text):
        super().__init__()
        self.user = user
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(10)
        if user:
            layout.addStretch()
        else:
            avatar = label()
            avatar.setPixmap(icon("logo", size=30).pixmap(30, 30))
            layout.addWidget(avatar, 0, Qt.AlignTop)
        box = QVBoxLayout()
        self.body = MessageText(user, text)
        box.addWidget(self.body, 0, Qt.AlignRight if user else Qt.AlignLeft)
        foot = QHBoxLayout()
        self.status = label("", "muted")
        self.copy = button(glyph="copy", kind="small", tip="复制内容")
        self.copy.clicked.connect(self.copy_text)
        self.copy.setFixedSize(26, 26)
        if user:
            foot.addStretch()
        foot.addWidget(self.copy)
        foot.addWidget(self.status)
        if not user:
            foot.addStretch()
        box.addLayout(foot)
        layout.addLayout(box)
        if not user:
            layout.addStretch()

    def copy_text(self):
        QGuiApplication.clipboard().setText(self.body.toPlainText())
        self.copy.setIcon(icon("check", "#6554ce"))
        QTimer.singleShot(1300, self, self.restore_icon)

    def restore_icon(self):
        self.copy.setIcon(icon("copy"))

    def resizeEvent(self, event):
        self.body.fit(max(80, int(event.size().width() * 0.82)))
        super().resizeEvent(event)


class Conversation(QWidget):
    def __init__(self):
        super().__init__()
        self.stack = QStackedLayout(self)
        cover = QWidget()
        layout = QVBoxLayout(cover)
        layout.setSpacing(10)
        layout.addStretch(5)
        self.art = Dusk()
        layout.addWidget(self.art)
        layout.addWidget(label("你好，我是晚星", "headline"), 0, Qt.AlignCenter)
        self.subtitle = label("当前为离线回声模式，连接模型后即可开始智能对话。", "sub")
        self.subtitle.setWordWrap(True)
        self.subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.subtitle)
        layout.addSpacing(12)
        self.suggestions = QHBoxLayout()
        self.suggestions.setSpacing(12)
        self.suggestions.addStretch()
        layout.addLayout(self.suggestions)
        layout.addStretch(6)
        self.stack.addWidget(cover)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        pane = QWidget()
        self.rows = QVBoxLayout(pane)
        self.rows.setContentsMargins(0, 16, 8, 16)
        self.rows.setSpacing(4)
        self.rows.addStretch()
        self.scroll.setWidget(pane)
        self.stack.addWidget(self.scroll)
        self.earlier = []
        self.follow = True
        bar = self.scroll.verticalScrollBar()
        bar.valueChanged.connect(self._track)
        bar.rangeChanged.connect(self._scroll)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.art.setVisible(event.size().height() >= 335)

    def _track(self, value):
        self.follow = value >= self.scroll.verticalScrollBar().maximum() - 32

    def _scroll(self, minimum, maximum):
        if self.follow:
            self.scroll.verticalScrollBar().setValue(maximum)

    def append(self, text, user=False):
        self.stack.setCurrentIndex(1)
        row = Bubble(user, text)
        self.rows.insertWidget(self.rows.count() - 1, row)
        return row

    def show_history(self, history: list[Transcript]):
        # Limit initial widget creation for long conversations. The runtime
        # selects its own context independently of the visible history.
        while self.rows.count() > 1:
            self.rows.takeAt(0).widget().deleteLater()
        self.stack.setCurrentIndex(0)
        self.follow = True
        self.earlier = history[:-20]
        if self.earlier:
            more = button("加载更早的对话")
            more.clicked.connect(self.load_earlier)
            self.rows.insertWidget(0, more)
        for row in history[-20:]:
            self.append(row.text, True)
            self.append(row.reply or "…").status.setText(STATUS.get(row.status, ""))

    def load_earlier(self):
        bar = self.scroll.verticalScrollBar()
        old = bar.maximum()
        self.follow = False
        for row in reversed(self.earlier[-20:]):
            answer = Bubble(False, row.reply or "…")
            answer.status.setText(STATUS.get(row.status, ""))
            self.rows.insertWidget(1, answer)
            self.rows.insertWidget(1, Bubble(True, row.text))
        self.earlier = self.earlier[:-20]
        if not self.earlier:
            self.rows.takeAt(0).widget().deleteLater()
        QTimer.singleShot(0, self, lambda: bar.setValue(max(0, bar.maximum() - old)))
