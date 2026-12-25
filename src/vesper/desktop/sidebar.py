from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from vesper.core.repository import Session

from .style import button, icon, label


class Sidebar(QFrame):
    selected = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFixedWidth(248)
        self.setObjectName("rail")
        col = QVBoxLayout(self)
        col.setContentsMargins(16, 22, 16, 18)
        col.setSpacing(14)
        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        mark = label()
        mark.setPixmap(icon("logo", size=36).pixmap(36, 36))
        brand.addWidget(mark)
        brand.addSpacing(5)
        brand.addWidget(label("Vesper", "brand"))
        brand.addStretch()
        col.addLayout(brand)
        col.addSpacing(4)
        self.new = button("  新对话", "new", "primary", "新对话  Ctrl+N", "white")
        self.new.setFixedHeight(42)
        col.addWidget(self.new)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索对话")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(icon("search"), QLineEdit.LeadingPosition)
        self.search.setAccessibleName("按标题搜索对话")
        self.search.textChanged.connect(self.filter)
        col.addWidget(self.search)
        caption = QHBoxLayout()
        caption.addWidget(label("  最近对话", "muted"))
        caption.addStretch()
        self.reload = button(glyph="refresh", kind="small", tip="刷新会话")
        caption.addWidget(self.reload)
        col.addLayout(caption)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentItemChanged.connect(self.choose)
        self.list.setSpacing(2)
        col.addWidget(self.list, 1)
        self.empty = label("还没有对话", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        col.addWidget(self.empty)
        self.space = QFrame()
        col.addWidget(self.space, 1)
        self.settings = button("  模型与连接", "settings", tip="管理模型连接")
        self.settings.hide()
        col.addWidget(self.settings)

    def choose(self, item, previous):
        if item:
            self.selected.emit(item.data(Qt.UserRole))

    def populate(self, sessions: list[Session], sid: str, running: set[str]):
        self.list.blockSignals(True)
        self.list.clear()
        for session in sessions:
            title = " ".join(session.title.split())
            glyph = "clock" if session.id in running else "chat"
            item = QListWidgetItem(icon(glyph), title)
            item.setData(Qt.UserRole, session.id)
            self.list.addItem(item)
            if session.id == sid:
                self.list.setCurrentItem(item)
        self.filter()
        self.list.blockSignals(False)

    def filter(self):
        needle = self.search.text().strip().casefold()
        matches = 0
        for i in range(self.list.count()):
            item = self.list.item(i)
            show = needle in item.text().casefold()
            item.setHidden(not show)
            matches += show
        self.list.setVisible(matches > 0)
        self.space.setVisible(not matches)
        self.empty.setVisible(not matches)
        self.empty.setText("没有匹配的对话" if needle else "还没有对话")
        self.empty.setMinimumHeight(60)
