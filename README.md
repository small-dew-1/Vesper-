# 晚星 · Vesper

> 天色渐晚，我们接着上次聊。

Vesper 是一个以本地数据为基础的个人智能体。v0.1.2 支持终端对话、DeepSeek 流式回复、会话内切换模型、只读工具调用和检查点恢复。桌面端、Codex 和跨会话长期记忆仍在规划中。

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

## 试用工具与模型切换

运行 `.\.venv\Scripts\vesper.exe chat --agent tools`，输入“现在几点了？”。离线后端会生成一次工具请求，取得本机带时区的时间，再将结果交给下一次模型调用。离线模式仅通过“时间”“几点”或 time 触发演示。

| 对话内命令 | 行为 |
| --- | --- |
| `/agent`、`/agent tools`、`/agent chat` | 查看并切换命名 Agent。默认 chat 仅对话，重新打开窗口也默认使用 chat |
| `/model` | 查看当前后端、模型及可切换的后端 |
| `/model deepseek <模型名>`、`/model fake` | 在当前会话切换。跨后端需输入 yes。切换时检查本地配置，远程模型可用性由实际请求确认 |
| `/continue` | 使用最近一次未完成工具轮次的原 Agent 和完整检查点发起新一轮。不会接着输出中断的半句话 |

从 `resume <会话ID>` 进入原会话后也可运行 `/continue`。当前模型、原请求和工具授权必须匹配。只允许恢复最近一轮，且最后一个步骤必须是完整检查点。若某个工具已开始但其结果尚未确认，需人工核对，不会自动重放。普通对话无工具检查点。

## 连接 DeepSeek

只从环境变量 DEEPSEEK_API_KEY 获取密钥，不读取 .env。模型名由用户明确提供。在 PowerShell 7 中可以用以下方式临时输入，避免写入终端命令历史。

```powershell
$env:DEEPSEEK_API_KEY = Read-Host -MaskInput "DeepSeek API Key"
$model = Read-Host "可用的 DeepSeek 模型名"
.\.venv\Scripts\vesper.exe chat --provider deepseek --model $model
```

继续 DeepSeek 会话时需保留该环境变量。用完可执行 `Remove-Item Env:DEEPSEEK_API_KEY`。没有密钥时仍能只读查看记录。使用在线服务会将当前输入及此会话最近 10 个完整轮次发往 [DeepSeek](https://api-docs.deepseek.com/api/create-chat-completion)，可能产生费用。不要把密钥粘贴到聊天消息中。

工具模式会额外发送工具定义及该轮的工具结果。为避免依赖历史推理内容，适配器只在工具模式显式关闭思考模式。请选用支持相应参数的模型，参见 [DeepSeek 工具调用](https://api-docs.deepseek.com/guides/tool_calls)。同一轮可能产生多次模型请求。

## 会话与备份

- 数据通过 platformdirs 放在用户数据目录，Windows 默认路径为 `%LOCALAPPDATA%\Vesper\state.db`。设置 VESPER_HOME 可指定独立目录。请使用仓库外的目录。
- 聊天记录为本地明文 SQLite 数据，备份也含聊天正文。关闭所有 Vesper 进程后，复制整个数据目录到受保护位置，保留可能存在的 WAL 文件。恢复时先将备份复制到新目录，指定 VESPER_HOME 并运行 sessions 验证。
- 取消、失败和异常退出的轮次不进入后续模型上下文。流式文本在终态写入，强制关闭进程可能丢失尚未保存的回答。异常退出后重新发送最多需等待 60 秒，旧进程不能覆盖后续回复。
- 同一会话一次只生成一条回复，其他会话可并行。连接失败不会自动重发、切换模型或转发给其他供应商。
- 原有 sessions、turns、messages 和 user_version=1 保持不变。首次切换模型、启用非默认 Agent 或委派任务时，在事务内按需建立 [runs 和 run_steps](src/vesper/storage/migrations/002_execution.sql)。旧版客户端写入的普通轮次会在切换模型前按原模型补录。执行记录可能含工具参数和结果，同样按个人数据保护。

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
3. [ContextManager](src/vesper/context/manager.py) 为当前执行创建独立快照，包含可选系统指令、最多 10 个成功轮次和当次输入。不同模型可限制历史轮数。工具中间消息不写入跨轮历史。
4. [ChatAgent](src/vesper/agents/chat.py) 调用一次模型。[ToolCallingAgent](src/vesper/agents/tool_calling.py) 在收到完整结束标记后，校验请求并交给工具执行器，默认最多调用模型 6 次。运行时只把可见文本写入回复，另存工具开始、结束及检查点，客户端不会收到检查点正文。
5. 运行时管理续租、取消和结果保存。客户端中途放弃消费时，使用 `contextlib.aclosing` 关闭事件流，释放上游资源。

### 扩展入口

| 想增加的能力 | 实现接口 | 组装或注册位置 |
| --- | --- | --- |
| 新的文本模型 | [BaseProvider.stream_events](src/vesper/providers/base.py) | 在 [PROVIDERS](src/vesper/providers/registry.py) 增加 ProviderSpec，CLI 自动读取可选项 |
| 不依赖文本模型的执行方式 | [BaseAgent.run](src/vesper/agents/base.py) | 在 [BACKENDS](src/vesper/app/bootstrap.py) 注册 Backend 的构造函数 |
| 命名 Agent | [AgentDefinition 和 AgentFactory](src/vesper/agents/registry.py) | 通过 app.agents.register 注册名称、系统指令、权限和工厂，可复用现有策略 |
| 新的只读工具 | [BaseTool](src/vesper/tools/base.py) | 实现参数校验和执行，向 app.agents.tools 注册，再显式加入对应 AgentDefinition.tools |
| 摘要或记忆注入 | [BaseContextBuilder.build](src/vesper/context/base.py) | 在 ContextManager 中扩展 [默认滑动窗口](src/vesper/context/builder.py) |
| 新存储引擎 | [SessionRepository](src/vesper/core/repository.py) | 在 open_app 中替换 [SQLiteSessionRepository](src/vesper/storage/sqlite_sessions.py) |

应用可在父轮次有效期间调用 `await app.run_child(parent_id, agent_name, instruction)`。子任务只接收自身系统指令和指定任务，继承父模型，不允许用工具或继续委派。调用方负责等待和汇总，尚未开放模型自主分派或子任务断点恢复。示例见 [并发子任务测试](tests/test_children.py)。

工具注册仅面向可信代码。内置工具只有本机时间。命令策略默认拒绝，[沙箱接口](src/vesper/tools/sandbox.py) 默认也拒绝执行。尚未提供 Docker 或操作系统隔离，不能用于运行外部不可信插件。

新代码从 app.bootstrap 进入。旧的 Conversation、Sessions.begin、create_provider 和文本 stream 入口仍用于兼容 v0.1.0。升级表结构时添加新迁移，保留 tests/fixtures/v0_1.sql 作为兼容性测试样本。

[版本记录](CHANGELOG.md)
