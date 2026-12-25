import sys
from functools import partial
from uuid import uuid4

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QMainWindow, QVBoxLayout, QWidget

from vesper.core.events import Finished, Request, TextDelta

from .chat import STATUS, Composer, Conversation
from .jobs import Job, converse
from .style import STYLE, icon, label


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
        self.active = None
        base = QWidget()
        base.setObjectName("base")
        self.setCentralWidget(base)
        self.layout_row = QHBoxLayout(base)
        self.layout_row.setContentsMargins(0, 0, 0, 0)
        self.layout_row.setSpacing(0)
        main = QVBoxLayout()
        main.setSpacing(0)
        self.layout_row.addLayout(main, 1)
        header = QFrame()
        header.setObjectName("header")
        self.top = QHBoxLayout(header)
        self.top.setContentsMargins(22, 14, 24, 14)
        self.title = label("新对话", "title")
        self.top.addWidget(self.title, 1)
        main.addWidget(header)
        body = QWidget()
        from PySide6.QtWidgets import QSizePolicy

        body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        body.setMaximumWidth(870)
        content = QVBoxLayout(body)
        content.setContentsMargins(32, 0, 32, 22)
        content.setSpacing(10)
        self.chat = Conversation()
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

    def controls(self):
        busy = self.active is not None
        send = self.composer.send
        send.setEnabled(busy or bool(self.edit.toPlainText().strip()))
        send.setIcon(icon("stop" if busy else "send", "white"))
        text = "停止生成" if busy else "发送消息"
        send.setAccessibleName(text)
        send.setToolTip(text)

    def send_or_stop(self):
        if self.active:
            self.active.cancel()
        else:
            self.submit()

    def submit(self):
        text = self.edit.toPlainText().strip()
        if not text or self.active:
            return
        self.notice.hide()
        request = Request(self.sid, uuid4().hex, *self.target, text, self.agent)
        self.edit.clear()
        self.edit.setFocus()
        self.chat.follow = True
        self.chat.append(text, True)
        answer = self.chat.append("…")
        answer.copy.hide()
        parts = []

        def progress(event):
            if isinstance(event, TextDelta):
                parts.append(event.text)
                answer.body.setText("".join(parts))
            elif isinstance(event, Finished):
                answer.status.setText(STATUS.get(event.status, ""))
                if event.detail and event.status != "cancelled":
                    self.warn(event.detail)

        def done(_, error):
            if self.active.stopping.is_set():
                answer.status.setText("已停止")
            self.active = None
            if error:
                self.warn(error)
                answer.status.setText("未发送")
            answer.copy.setVisible(bool(parts))
            self.controls()

        self.active = self.work(partial(converse, request), done, progress)
        self.controls()

    def warn(self, text):
        self.notice.setText(text)
        self.notice.show()

    def closeEvent(self, event):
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
