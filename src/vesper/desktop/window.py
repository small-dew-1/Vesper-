import sys
from dataclasses import dataclass
from functools import partial
from uuid import uuid4

from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QFont, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QMenu,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from vesper.app.connections import agent_modes
from vesper.core.events import (
    CheckpointSaved,
    Finished,
    Request,
    Started,
    TextDelta,
    ToolFinished,
    ToolStarted,
)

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
        # availableGeometry is in logical pixels, including on high-DPI displays.
        screen = self.screen().availableGeometry()
        self.setMinimumSize(760, 440)
        self.resize(min(1120, screen.width() - 36), min(760, screen.height() - 56))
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
        self.checkpoint = None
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
        self.models = button(
            glyph="model", kind="outline", tip="选择模型", color="#6451c3", picker=True
        )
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
        # Coalesce high-frequency provider deltas before relaying out wrapped text.
        self.paint_timer = QTimer(self)
        self.paint_timer.setSingleShot(True)
        self.paint_timer.timeout.connect(self.paint_reply)
        self.connect_button = button("  连接模型", "settings", "outline", color="#6451c3")
        self.connect_button.clicked.connect(self.settings)
        self.try_echo = button("  试试回声", "chat", "outline", color="#6451c3")
        self.try_echo.clicked.connect(lambda: self.example("你好，晚星！", "chat"))
        self.clock = button("  现在几点", "clock", "outline", color="#6451c3")
        self.clock.clicked.connect(lambda: self.example("现在几点了？", "tools"))
        self.chat.suggestions.addWidget(self.try_echo)
        self.chat.suggestions.addWidget(self.clock)
        self.chat.suggestions.addWidget(self.connect_button)
        self.chat.suggestions.addStretch()
        content.addWidget(self.chat, 1)
        self.notice = label("", "notice")
        self.notice.setWordWrap(True)
        self.notice.hide()
        content.addWidget(self.notice)
        self.resume = button(
            "  从上次工具检查点继续",
            "refresh",
            "outline",
            tip="沿用原模型和原助手继续未完成的工具对话",
        )
        self.resume.clicked.connect(self.resume_run)
        content.addWidget(self.resume)
        self.composer = Composer()
        self.mode = button(glyph="spark", tip="选择助手模式", color="#6554ce", picker=True)
        self.mode.clicked.connect(self.choose_mode)
        self.composer.actions.insertWidget(0, self.mode)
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

    def choose_mode(self):
        menu = QMenu(self)
        for key, title in (("chat", "普通对话"), ("tools", "工具助手 · 本机时间")):
            if key not in agent_modes(self.target[0]):
                continue
            action = menu.addAction(title)
            action.setCheckable(True)
            action.setChecked(self.agent == key)
            action.setData(key)
        choice = menu.exec(self.mode.mapToGlobal(self.mode.rect().topLeft()))
        if choice:
            self.agent = choice.data()
            self.controls()
        menu.deleteLater()

    def example(self, text, agent):
        self.agent = agent
        if not self.edit.toPlainText().strip():
            self.edit.setPlainText(text)
            self.submit()
        self.edit.setFocus()
        self.controls()

    def resume_run(self):
        if self.checkpoint and self.sid not in self.runs and not self.loading and not self.readonly:
            self.start(self.checkpoint)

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
        self.composer.hint.setText("Enter 发送   ·   Shift + Enter 换行")
        self.drafts[self.sid] = self.edit.toPlainText()
        self.agents[self.sid] = self.agent
        self.sid = sid
        self.agent = self.agents.get(sid, "chat")
        self.checkpoint = None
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
                if self.agent not in agent_modes(selected.provider):
                    self.agent = "chat"
                self.title.setText(" ".join(selected.title.split()))
            if self.readonly and not page.readonly:
                self.notice.hide()
            self.readonly = page.readonly
            self.checkpoint = page.checkpoint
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

        self.work(
            partial(read_page, self.sid, check_login=self.loading or bool(self.readonly)), apply
        )

    def controls(self):
        busy = self.sid in self.runs
        self.resume.setVisible(
            bool(self.checkpoint and not self.readonly and not busy and not self.loading)
        )
        multiple = len(agent_modes(self.target[0])) > 1
        self.mode.setText("  普通对话" if self.agent == "chat" else "  工具助手")
        self.mode.setEnabled(multiple and not busy and not self.loading)
        self.mode.setIcon(icon("spark" if self.agent == "chat" else "tools", "#6554ce"))
        for widget in (self.clock, self.try_echo):
            widget.setVisible(self.target[0] == "fake")
            widget.setEnabled(not self.loading and not busy and not self.edit.toPlainText().strip())
        for widget in (self.models, self.sidebar.settings, self.connect_button):
            widget.setEnabled(not self.loading and not busy)
        name = model_title(self.target)
        self.models.setText("  " + self.models.fontMetrics().elidedText(name, Qt.ElideRight, 235))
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

    def paint_reply(self):
        live = self.runs.get(self.sid)
        if live and self.answer:
            self.answer.body.update_text(live.reply)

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
        self.checkpoint = None
        self.composer.hint.setText("Enter 发送   ·   Shift + Enter 换行")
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
                if self.sid == sid and not self.paint_timer.isActive():
                    self.paint_timer.start(32)
            elif isinstance(event, (ToolStarted, ToolFinished, CheckpointSaved)):
                if isinstance(event, CheckpointSaved):
                    run.detail = f"已保存第 {event.step} 步检查点"
                else:
                    run.detail = (
                        "正在调用 " if isinstance(event, ToolStarted) else "已完成 "
                    ) + event.name
                if self.sid == sid and self.answer:
                    self.answer.status.setText(run.detail)
            elif (
                isinstance(event, Finished)
                and event.detail
                and event.status != "cancelled"
                and sid == self.sid
            ):
                self.warn(event.detail)

        def done(_, error):
            self.runs.pop(sid, None)
            if not error and run.detail and self.sid == sid and not self.notice.isVisible():
                self.composer.hint.setText(run.detail)
            if error:
                if sid == self.sid:
                    self.warn(error)
                    if not request.resume_from and not self.edit.toPlainText():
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
            QTimer.singleShot(0, self.dialog.reject)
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
