"""A modal editor for an explicit connection and model selection."""

from functools import partial

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
)

from vesper.app import connections
from vesper.app.bootstrap import BACKENDS, open_app
from vesper.providers.base import ProviderError
from vesper.settings import API_ENDPOINTS

from .jobs import Job
from .style import button, icon, label


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        with QPainter(self) as painter:
            icon("down", size=16).paint(
                painter, self.width() - 23, (self.height() - 16) // 2, 16, 16
            )


def model_title(target):
    provider, model = target
    if provider == "fake":
        return "本地回声"
    name = (
        "Codex"
        if provider == "codex"
        else BACKENDS[provider].label
        if provider in BACKENDS
        else provider
    )
    return f"{name}  ·  {model}"


async def switch(sid, current, name, model, preview, publish):
    if name == "codex":
        model = await connections.resolve_codex_model(model)
    with open_app() as app:
        if current[0] != name and app.sessions.recent_completed(sid, 10) != preview:
            raise ProviderError("会话历史已更新，请关闭设置后重新预览。")
        runtime = app.switch_model(sid, current, name, model, confirmed=True)
        return runtime.target


class Connections(QDialog):
    switched = Signal(object)

    def __init__(self, parent, sid, current, history):
        super().__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle("模型与连接")
        self.setMinimumWidth(510)
        self.sid = sid
        self.current = current
        self.job = None
        self.dismiss = False
        self.preview = []
        for row in [row for row in history if row.status == "completed"][-10:]:
            self.preview.extend(
                [{"role": "user", "content": row.text}, {"role": "assistant", "content": row.reply}]
            )
        form = QVBoxLayout(self)
        form.setContentsMargins(26, 24, 26, 22)
        form.setSpacing(12)
        form.addWidget(label("模型与连接", "title"))
        form.addWidget(label("选择当前对话使用的连接。登录与密钥设置对本机配置生效。", "sub"))
        self.provider = Choice()
        self.provider.setAccessibleName("连接后端")
        for key, title in [
            ("fake", "本地回声 · 离线"),
            ("codex", "Codex · ChatGPT"),
            ("deepseek", "DeepSeek API"),
            ("openai", "OpenAI API"),
        ]:
            self.provider.addItem(title, key)
        self.provider.setCurrentIndex(max(0, self.provider.findData(current[0])))
        form.addWidget(self.provider)
        self.status = label("", "sub")
        self.status.setWordWrap(True)
        form.addWidget(self.status)
        self.secret = QLineEdit()
        self.secret.setPlaceholderText("输入 API Key，验证后保存到系统密钥库")
        self.secret.setEchoMode(QLineEdit.Password)
        self.secret.setAccessibleName("API Key")
        form.addWidget(self.secret)
        auth = QHBoxLayout()
        self.login = button("连接", "settings", "outline")
        self.login.clicked.connect(self.connect_backend)
        self.unlink = button("断开连接")
        self.unlink.clicked.connect(self.disconnect_backend)
        auth.addWidget(self.login)
        auth.addWidget(self.unlink)
        auth.addStretch()
        form.addLayout(auth)
        self.device = label()
        self.device.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.device.hide()
        form.addWidget(self.device)
        form.addSpacing(5)
        form.addWidget(label("对话模型"))
        row = QHBoxLayout()
        self.model = Choice()
        self.model.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.model.setAccessibleName("对话模型")
        row.addWidget(self.model, 1)
        self.fetch = button("获取列表", "refresh", "outline")
        self.fetch.clicked.connect(self.load_models)
        row.addWidget(self.fetch)
        form.addLayout(row)
        self.message = label("", "sub")
        self.message.setWordWrap(True)
        form.addWidget(self.message)
        footer = QHBoxLayout()
        footer.addStretch()
        cancel = button("取消")
        cancel.clicked.connect(self.reject)
        self.apply = button("应用到当前对话", kind="primary")
        self.apply.clicked.connect(self.commit)
        footer.addWidget(cancel)
        footer.addWidget(self.apply)
        form.addLayout(footer)
        for b in (self.login, self.unlink, self.fetch, self.apply, cancel):
            b.setAutoDefault(False)
        self.provider.currentIndexChanged.connect(self.change_provider)
        self.change_provider()

    @property
    def name(self):
        return self.provider.currentData()

    def change_provider(self):
        self.secret.clear()
        self.model.clear()
        self.device.clear()
        self.device.hide()
        name = self.name
        api = API_ENDPOINTS.get(name)
        self.secret.setVisible(bool(api and not api.from_env()))
        self.login.setVisible(name != "fake")
        self.login.setText(
            "复用登录 / 授权"
            if name == "codex"
            else "验证环境变量"
            if api and api.from_env()
            else "验证并保存"
        )
        self.unlink.setVisible(name != "fake")
        self.fetch.setVisible(name != "fake")
        self.model.setEditable(name != "fake")
        if name == "fake":
            self.model.addItem("echo")
            self.message.setText("离线演示只复述输入，工具模式可以查询本机时间。")
        else:
            self.model.lineEdit().setPlaceholderText(
                "留空使用账号默认模型" if name == "codex" else "获取列表或输入模型名"
            )
            self.model.setEditText(self.current[1] if self.current[0] == name else "")
            self.message.setText(
                "使用 ChatGPT 账号额度，授权会更新本机 Codex 登录。"
                if name == "codex"
                else "API 按用量计费。请选用支持 Chat Completions 的模型。"
            )
        self.status.setText("正在检查连接…")

        async def inspect(publish):
            return await connections.diagnose(name)

        self.run(inspect, self.status.setText, "", diagnostic=True)

    def run(self, operation, success, busy, diagnostic=False):
        if self.job:
            return
        if busy:
            self.message.setText(busy)
        controls = (
            self.provider,
            self.secret,
            self.model,
            self.login,
            self.unlink,
            self.fetch,
            self.apply,
        )
        for widget in controls:
            widget.setEnabled(False)

        def finished(result, error):
            self.job = None
            self.device.clear()
            self.device.hide()
            if self.dismiss:
                super(Connections, self).reject()
                return
            for widget in controls:
                widget.setEnabled(True)
            if error:
                (self.status if diagnostic else self.message).setText(error)
            else:
                success(result)

        def show_device(value):
            url, code = value
            self.device.setText(f"在浏览器打开 {url}\n输入一次性设备码 {code}，请勿分享。")
            self.device.show()
            self.message.setText("等待授权，取消将停止登录。")

        self.job = Job(self, operation, finished, show_device)
        self.job.start()

    def connect_backend(self):
        name = self.name
        key = self.secret.text()
        self.secret.clear()

        async def authenticate(publish):
            return await connections.connect(
                name, lambda: key, lambda url, code: publish((url, code))
            )

        def connected(info):
            self.status.setText(info)
            self.load_models()

        self.run(authenticate, connected, "正在验证连接…")

    def disconnect_backend(self):
        name = self.name
        prompt = (
            "仅停用当前 Vesper 配置，本机 Codex 将保持登录。"
            if name == "codex"
            else "将移除当前配置中保存的密钥，环境变量仍然有效。"
        )
        if (
            QMessageBox.question(
                self,
                "确认断开连接",
                prompt,
                QMessageBox.Yes | QMessageBox.Cancel,
                QMessageBox.Cancel,
            )
            != QMessageBox.Yes
        ):
            return

        async def disconnect(publish):
            return connections.disconnect(name)

        def disconnected(info):
            self.status.setText(info)
            self.message.clear()
            self.model.clear()
            self.secret.clear()

        self.run(disconnect, disconnected, "正在断开…")

    def load_models(self):
        name = self.name

        async def catalog(publish):
            return await connections.catalog(name)

        def loaded(result):
            names, default = result
            selected = self.model.currentText().strip()
            self.model.clear()
            self.model.addItems(names)
            self.model.setCurrentText(selected if selected in names else default or "")
            self.message.setText(f"已获取 {len(names)} 个模型，请确认选择。")

        self.run(catalog, loaded, "正在读取账号可用的模型…")

    def confirm(self):
        box = QDialog(self)
        box.setWindowTitle("确认切换连接")
        box.resize(510, 380)
        col = QVBoxLayout(box)
        what = label(f"后续消息和最近最多 10 轮成功对话将交给 {self.provider.currentText()}。")
        what.setWordWrap(True)
        col.addWidget(what)
        preview = QPlainTextEdit()
        preview.setReadOnly(True)
        preview.setPlainText(
            "\n\n".join(
                ("你  " if m["role"] == "user" else "晚星  ") + m["content"] for m in self.preview
            )
            or "当前没有可携带的历史。"
        )
        col.addWidget(preview)
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = button("取消")
        cancel.clicked.connect(box.reject)
        accept = button("确认切换", kind="primary")
        accept.clicked.connect(box.accept)
        actions.addWidget(cancel)
        actions.addWidget(accept)
        col.addLayout(actions)
        cancel.setDefault(True)
        return box.exec() == QDialog.Accepted

    def commit(self):
        if self.job:
            return
        name = self.name
        model = self.model.currentText().strip() if name != "fake" else None
        if self.secret.text():
            self.message.setText("请先验证并保存密钥，或清除输入。")
            return
        if name in API_ENDPOINTS and not model:
            self.message.setText("请选择或输入模型名。")
            return
        if name != self.current[0] and not self.confirm():
            return

        def applied(target):
            self.switched.emit(target)
            self.accept()

        self.run(
            partial(switch, self.sid, self.current, name, model, self.preview),
            applied,
            "正在检查模型…",
        )

    def reject(self):
        if self.job:
            self.dismiss = True
            self.job.cancel()
        else:
            super().reject()
