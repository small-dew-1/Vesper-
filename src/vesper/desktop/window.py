import sys
from dataclasses import dataclass
from functools import partial
from uuid import uuid4

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFont, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from vesper.core.events import Finished, Request, Started, TextDelta

from .chat import Composer, Conversation
from .connections import Connections, model_title
from .jobs import Job, converse, read_page
from .sidebar import Sidebar
from .style import STYLE, button, icon, label


@dataclass
class Running:
    request: Request
    job: Job
    reply: str = ""
    detail: str = ""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Vesper  ·  晚星")
        self.setWindowIcon(icon("logo", size=64))
        self.setStyleSheet(STYLE)
        self.resize(1120, 760)
        self.setMinimumSize(820, 590)
        self.sid = uuid4().hex
        self.target = ("fake", "echo")
        self.agent = "chat"
        self.jobs = set()
        self.closing = False
        self.runs: dict[str, Running] = {}
        self.drafts = {}
        self.agents = {}
        self.loading = True
        self.readonly = ""
        self.revision = 0
        self.history = []
        self.answer = None
        self.sessions = []
        self.dialog = None
        base = QWidget()
        base.setObjectName("base")
        self.setCentralWidget(base)
        self.layout_row = QHBoxLayout(base)
        self.layout_row.setContentsMargins(0, 0, 0, 0)
        self.layout_row.setSpacing(0)
        self.sidebar = Sidebar()
        self.layout_row.addWidget(self.sidebar)
        self.sidebar.new.clicked.connect(self.new_session)
        self.sidebar.selected.connect(self.select)
        self.sidebar.reload.clicked.connect(self.refresh)
        self.sidebar.settings.show()
        self.sidebar.settings.clicked.connect(self.settings)
        QShortcut("Ctrl+N", self, self.new_session)
        QShortcut("Ctrl+K", self, self.focus_search)
        main = QVBoxLayout()
        main.setSpacing(0)
        self.layout_row.addLayout(main, 1)
        header = QFrame()
        header.setObjectName("header")
        self.top = QHBoxLayout(header)
        self.top.setContentsMargins(22, 14, 24, 14)
        toggle = button(glyph="panel", tip="展开或收起侧栏")
        toggle.clicked.connect(lambda: self.sidebar.setVisible(not self.sidebar.isVisible()))
        self.top.addWidget(toggle)
        self.title = label("新对话", "title")
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.top.addWidget(self.title, 1)
        self.models = button(glyph="model", kind="outline", tip="选择模型", color="#6451c3")
        self.models.clicked.connect(self.settings)
        self.top.addWidget(self.models)
        main.addWidget(header)
        body = QWidget()

        body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        body.setMaximumWidth(870)
        content = QVBoxLayout(body)
        content.setContentsMargins(32, 0, 32, 22)
        content.setSpacing(10)
        self.chat = Conversation()
        self.connect_button = button("  连接模型", "settings", "outline", color="#6451c3")
        self.connect_button.clicked.connect(self.settings)
        self.chat.suggestions.addWidget(self.connect_button)
        self.chat.suggestions.addStretch()
        content.addWidget(self.chat, 1)
        self.notice = label("", "notice")
        self.notice.setWordWrap(True)
        self.notice.hide()
        content.addWidget(self.notice)
        self.composer = Composer()
        self.edit = self.composer.edit
        self.composer.send.clicked.connect(self.send_or_stop)
        self.edit.submit.connect(self.submit)
        self.edit.textChanged.connect(self.controls)
        content.addWidget(self.composer)
        center = QHBoxLayout()
        center.addStretch(1)
        center.addWidget(body, 1000)
        center.addStretch(1)
        main.addLayout(center, 1)
        self.controls()
        self.edit.setFocus()
        self.refresh()

    def work(self, op, done, progress=None):
        def finish(result, error):
            self.jobs.discard(job)
            if self.closing:
                if not self.jobs:
                    self.close()
            else:
                done(result, error)

        job = Job(self, op, finish, progress)
        self.jobs.add(job)
        job.start()
        return job

    def focus_search(self):
        self.sidebar.show()
        self.sidebar.search.setFocus()
        self.sidebar.search.selectAll()

    def settings(self):
        if self.dialog or self.loading or self.sid in self.runs:
            return
        self.dialog = Connections(self, self.sid, self.target, self.history)
        self.dialog.switched.connect(self.use_model)
        self.dialog.finished.connect(self.settings_closed)
        self.dialog.open()

    def use_model(self, target):
        self.target = target
        self.agent = "chat"
        self.readonly = ""
        self.notice.hide()
        self.controls()

    def settings_closed(self):
        self.dialog = None
        if self.closing:
            self.close()
        else:
            self.refresh()

    def changeEvent(self, event):
        super().changeEvent(event)
        if (
            event.type() == QEvent.ActivationChange
            and self.isActiveWindow()
            and hasattr(self, "edit")
            and not self.loading
            and not self.closing
        ):
            self.refresh()

    def new_session(self):
        self.sidebar.search.clear()
        self.select(uuid4().hex)

    def select(self, sid):
        if sid == self.sid:
            return
        self.drafts[self.sid] = self.edit.toPlainText()
        self.agents[self.sid] = self.agent
        self.sid = sid
        self.agent = self.agents.get(sid, "chat")
        self.target = ("fake", "echo")
        self.readonly = ""
        self.title.setText("新对话")
        self.history = []
        self.answer = None
        self.chat.show_history([])
        self.notice.hide()
        self.edit.setPlainText(self.drafts.pop(sid, ""))
        self.edit.setFocus()
        self.loading = True
        self.refresh()

    def refresh(self):
        # A slow history read must not replace a newer selection or live stream.
        self.revision += 1
        revision = self.revision
        self.controls()

        def apply(page, error):
            if revision != self.revision:
                return
            self.loading = False
            if error:
                self.readonly = error
                self.warn(error)
                self.controls()
                return
            self.sessions = page.sessions
            self.sidebar.populate(page.sessions, self.sid, set(self.runs))
            selected = next((s for s in page.sessions if s.id == self.sid), None)
            if selected:
                self.target = (selected.provider, selected.model)
                self.title.setText(" ".join(selected.title.split()))
            if self.readonly and not page.readonly:
                self.notice.hide()
            self.readonly = page.readonly
            live = self.runs.get(self.sid)
            if live:
                if self.answer is None:
                    self.history = [row for row in page.history if row.status != "running"]
                    self.chat.show_history(self.history)
                    self.show_run(live)
            elif page.history != self.history or self.answer is not None:
                self.history = page.history
                self.chat.show_history(self.history)
                self.answer = None
            if self.readonly:
                self.warn("只读模式 · " + self.readonly)
            self.controls()

        self.work(partial(read_page, self.sid), apply)

    def controls(self):
        busy = self.sid in self.runs
        for widget in (self.models, self.sidebar.settings, self.connect_button):
            widget.setEnabled(not self.loading and not busy)
        name = model_title(self.target)
        self.models.setText(
            "  " + self.models.fontMetrics().elidedText(name, Qt.ElideRight, 235) + "   ▾"
        )
        self.chat.subtitle.setText(
            "当前为离线回声模式，连接模型后即可开始智能对话。"
            if self.target[0] == "fake"
            else "天色渐晚，我们接着上次聊。"
        )
        self.connect_button.setText("  连接模型" if self.target[0] == "fake" else "  切换模型")
        send = self.composer.send
        send.setEnabled(
            busy
            or (not self.loading and not self.readonly and bool(self.edit.toPlainText().strip()))
        )
        send.setIcon(icon("stop" if busy else "send", "white"))
        text = "停止生成" if busy else "发送消息"
        send.setAccessibleName(text)
        send.setToolTip(text)

    def send_or_stop(self):
        if self.sid in self.runs:
            self.runs[self.sid].job.cancel()
        else:
            self.submit()

    def show_run(self, run):
        self.chat.follow = True
        self.chat.append(run.request.text, True)
        self.answer = self.chat.append(run.reply or "…")
        self.answer.copy.hide()
        self.answer.status.setText(run.detail or "正在回复…")

    def submit(self):
        text = self.edit.toPlainText().strip()
        if not text or self.sid in self.runs or self.loading or self.readonly:
            return
        self.edit.clear()
        self.start(Request(self.sid, uuid4().hex, *self.target, text, self.agent))

    def start(self, request):
        sid = request.session_id
        self.notice.hide()
        self.edit.setFocus()

        def progress(event):
            # Bind to this particular request, even if the user changes chats.
            if self.runs.get(sid) is not run:
                return
            if isinstance(event, Started):
                self.refresh()
            elif isinstance(event, TextDelta):
                run.reply += event.text
                if self.sid == sid and self.answer:
                    self.answer.body.update_text(run.reply)
            elif (
                isinstance(event, Finished)
                and event.detail
                and event.status != "cancelled"
                and sid == self.sid
            ):
                self.warn(event.detail)

        def done(_, error):
            self.runs.pop(sid, None)
            if error:
                if sid == self.sid:
                    self.warn(error)
                    if not self.edit.toPlainText():
                        self.edit.setPlainText(request.text)
                else:
                    self.drafts.setdefault(sid, request.text)
            self.refresh()

        job = self.work(partial(converse, request), done, progress)
        run = Running(request, job)
        self.runs[sid] = run
        self.show_run(run)
        self.controls()

    def warn(self, text):
        self.notice.setText(text)
        self.notice.show()

    def closeEvent(self, event):
        if self.dialog:
            event.ignore()
            self.closing = True
            self.dialog.reject()
            return
        if self.jobs:
            self.closing = True
            self.setEnabled(False)
            for job in self.jobs:
                job.cancel()
            event.ignore()
        else:
            event.accept()


def launch():
    app = QApplication([sys.argv[0]])
    app.setApplicationName("Vesper")
    app.setStyle("Fusion")
    if sys.platform == "win32":
        app.setFont(QFont("Microsoft YaHei UI", 10))
    window = MainWindow()
    window.show()
    return app.exec()
