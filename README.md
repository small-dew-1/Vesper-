# 晚星 · Vesper

> 天色渐晚，我们接着上次聊。

Vesper 是一个以本地数据为基础的个人智能体。v0.1.1 提供终端对话、DeepSeek 流式回复和可恢复的本地会话。桌面端、Codex、跨会话长期记忆与工具执行尚在规划中。

## 在 Windows 上运行

需要 Python 3.11+ 和 SQLite 3.35+。在仓库根目录打开 PowerShell。已有项目虚拟环境时，直接从第三行运行。

```powershell
python -m pip install uv
uv sync --locked
.\.venv\Scripts\vesper.exe chat
```

默认是离线回声模式，明确标为 fake。它会分片复述输入，方便验证界面、停止和恢复流程。输入 `/exit` 退出，生成中按 Ctrl+C 停止当前轮。

```powershell
.\.venv\Scripts\vesper.exe sessions
.\.venv\Scripts\vesper.exe resume <会话ID>
```

把尖括号及其中的文字替换为实际值。激活虚拟环境后可直接使用 `vesper`。在其他平台使用 `uv sync --locked` 后执行 `uv run vesper chat`。

## 连接 DeepSeek

只从环境变量 DEEPSEEK_API_KEY 获取密钥，不读取 .env。模型名由用户明确提供。在 PowerShell 7 中可以用以下方式临时输入，避免写入终端命令历史。

```powershell
$env:DEEPSEEK_API_KEY = Read-Host -MaskInput "DeepSeek API Key"
$model = Read-Host "可用的 DeepSeek 模型名"
.\.venv\Scripts\vesper.exe chat --provider deepseek --model $model
```

继续 DeepSeek 会话时需保留该环境变量。用完可执行 `Remove-Item Env:DEEPSEEK_API_KEY`。没有密钥时仍能只读查看记录。使用在线服务会将当前输入及此会话最近 10 个完整轮次发往 [DeepSeek](https://api-docs.deepseek.com/api/create-chat-completion)，可能产生费用。不要把密钥粘贴到聊天消息中。

## 会话与备份

- 数据通过 platformdirs 放在用户数据目录，Windows 默认路径为 `%LOCALAPPDATA%\Vesper\state.db`。设置 VESPER_HOME 可指定独立目录。请使用仓库外的目录。
- 聊天记录为本地明文 SQLite 数据，备份也含聊天正文。关闭所有 Vesper 进程后，复制整个数据目录到受保护位置，保留可能存在的 WAL 文件。恢复时先将备份复制到新目录，指定 VESPER_HOME 并运行 sessions 验证。
- 取消、失败和异常退出的轮次不进入后续模型上下文。流式文本在终态写入，强制关闭进程可能丢失尚未保存的回答。异常退出后重新发送最多需等待 60 秒，旧进程不能覆盖后续回复。
- 同一会话一次只生成一条回复，其他会话可并行。连接失败不会自动重发、切换模型或转发给其他供应商。

## 开发与测试

```powershell
uv sync --locked
uv run python -m pytest -q
uv run ruff check src tests
uv run ruff format --check src tests
uv build --wheel
```

离线测试使用临时数据目录和模拟 HTTP 响应。Windows 测试还会启动独立隐藏控制台检查 Ctrl+C。真实账号可用无隐私的测试消息验证流式回复、中断和重启续聊。

## 一条消息如何执行

1. [CLI](src/vesper/cli/main.py) 调用 [open_app](src/vesper/app/bootstrap.py)，通过 VesperApp.connect 选择后端。每个客户端线程独立打开应用和 SQLite 连接。
2. [ConversationRuntime.send](src/vesper/core/runtime.py) 检查连接、占用当前轮次、记录用户输入，再启动 Agent。此时数据库写事务已经结束。
3. [ChatAgent](src/vesper/agents/chat.py) 通过上下文构建器取得最近 10 个完整轮次，追加当前输入一次，再发起一次模型调用。
4. 模型适配器将协议响应转换成 ModelText 和 ModelCompleted。ChatAgent 将可见文本传给运行时，客户端依次收到 Started、TextDelta 和 Finished。模型结束与整轮保存成功是两个独立事件。
5. 运行时管理续租、取消和结果保存。客户端中途放弃消费时，使用 `contextlib.aclosing` 关闭事件流，释放上游资源。

### 扩展入口

| 想增加的能力 | 实现接口 | 组装或注册位置 |
| --- | --- | --- |
| 新的文本模型 | [BaseProvider.stream_events](src/vesper/providers/base.py) | 在 [PROVIDERS](src/vesper/providers/registry.py) 增加 ProviderSpec，CLI 自动读取可选项 |
| 不依赖文本模型的执行方式 | [BaseAgent.run](src/vesper/agents/base.py) | 在 [BACKENDS](src/vesper/app/bootstrap.py) 注册 Backend 的构造函数 |
| 摘要或记忆注入 | [BaseContextBuilder.build](src/vesper/context/base.py) | 在 chat_backend 中替换 [默认滑动窗口](src/vesper/context/builder.py) |
| 新存储引擎 | [SessionRepository](src/vesper/core/repository.py) | 在 open_app 中替换 [SQLiteSessionRepository](src/vesper/storage/sqlite_sessions.py) |

新代码从 app.bootstrap 进入。旧的 Conversation、Sessions.begin、create_provider 和文本 stream 入口仍用于兼容 v0.1.0。升级表结构时添加新迁移，保留 tests/fixtures/v0_1.sql 作为兼容性测试样本。

[版本记录](CHANGELOG.md)
