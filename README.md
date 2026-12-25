# 晚星 · Vesper

> 天色渐晚，我们接着上次聊。

Vesper 是一个以本地数据为基础的个人智能体。v0.3.0 提供 PySide6 原生桌面和 CLI 两个入口，共享 SQLite 会话、Codex 登录、DeepSeek 和 OpenAI API 连接、模型切换、只读工具和检查点。当前上下文来自所选会话，跨会话长期记忆尚未实现。

## 在 Windows 上运行

需要 Python 3.11+ 和 SQLite 3.35+。在仓库根目录打开 PowerShell，首次使用可用 `python -m pip install uv` 安装 uv。升级前请备份本地数据目录。

### 原生桌面

推荐用独立 CPython 3.12。下列命令在单独的虚拟环境中安装可选依赖 PySide6-Essentials，保留原有 CLI 环境。

```powershell
$env:UV_PROJECT_ENVIRONMENT = ".venv-desktop"
uv sync --locked --extra desktop --python 3.12
Remove-Item Env:UV_PROJECT_ENVIRONMENT
.\.venv-desktop\Scripts\vesper.exe desktop
```

若 uv 仅安装在原虚拟环境，把上面的 `uv sync` 替换为 `.\.venv\Scripts\uv.exe sync`。已有兼容环境也可以直接运行 `uv run --extra desktop vesper desktop`。安装 wheel 时用 `pip install ".\dist\vesper_personal_agent-0.3.0-py3-none-any.whl[desktop]"`。若遇到 QtCore DLL 加载失败，请优先检查是否混用了 Anaconda 和独立 Python 的运行库。

1. 首次打开默认使用本地回声。点击「试试回声」验证聊天，或点击「现在几点」使用只读时间工具。离线模式不会请求在线模型。
2. 左下角「模型与连接」和右上角模型按钮都可打开设置。先连接，再选模型并应用到当前对话。跨后端切换时可以预览并取消。保存密钥、授权登录和断开连接是立即生效的独立操作。取消选择模型不会撤销这些操作。
3. 左侧按标题搜索，点击历史记录可继续 CLI 的会话。窗口重新激活时刷新，也可手动刷新。长会话先渲染最近 20 轮，向上加载更早记录。切换会话不会停止正在生成的回复，关闭窗口会请求取消所有本窗口的生成。
4. 输入框左下角可在受支持的模型上选择工具助手。中断后若存在安全的检查点，可按提示继续。恢复时沿用原模型和原助手。缺少凭据时仍可查看本地历史。

| 快捷键 | 操作 |
| --- | --- |
| Enter / Shift + Enter | 发送 / 换行 |
| Ctrl + N | 新对话 |
| Ctrl + K | 定位到会话搜索 |

### 纯 CLI

```powershell
uv sync --locked
.\.venv\Scripts\vesper.exe chat
```

默认是离线回声模式，明确标为 fake。它会分片复述输入，方便验证界面、停止和恢复流程。输入 `/exit` 退出，生成中按 Ctrl+C 停止当前轮。

```powershell
.\.venv\Scripts\vesper.exe sessions
.\.venv\Scripts\vesper.exe resume <会话ID>
```

把尖括号及其中的文字替换为实际值。激活虚拟环境后可直接使用 `vesper`。在其他平台使用 `uv sync --locked` 后执行 `uv run vesper chat`。

## 选择连接

连接交互参考 [Astra](https://github.com/ZihangHe13123/Astra)。`connect` 管理身份，`chat` 和 `/model` 选择本次会话使用的模型。以下命令在项目根目录执行。

| 后端 | 认证与用量 | 模型选择 | 可用 Agent |
| --- | --- | --- | --- |
| fake | 本地离线 | 固定 echo | chat、tools |
| codex | 本机 Codex 的 ChatGPT 登录，使用账号额度 | 自动选择账号默认模型，也可指定 | chat |
| deepseek | DeepSeek API Key，按 API 计费 | 显式指定 | chat、tools |
| openai | OpenAI API Key，按 API 计费 | 显式指定 | chat |

### 复用本机 Codex

```powershell
.\.venv\Scripts\vesper.exe doctor
.\.venv\Scripts\vesper.exe models codex
.\.venv\Scripts\vesper.exe chat --provider codex
```

请确保终端能找到 `codex`。已有 ChatGPT 登录时直接开聊。未登录时运行 `vesper connect codex`，在交互式终端按提示完成官方设备授权，或先运行 `codex login`。登录由本机 Codex 管理，会影响共用该配置的客户端。若 Codex 正在使用 API Key，Vesper 会提示改用独立的 openai 后端，不会自动替你切换计费方式。

通过 [Codex app-server](https://developers.openai.com/codex/app-server/) 的标准输入输出接入。Vesper 不读取 auth.json，不保存令牌。每轮在空临时目录启动独立进程和临时线程，发送选定的本地历史与当前输入。请求只读策略、禁用执行环境、隔离内建工具与 MCP，拒绝服务端审批。模型推理仍需联网。Codex 自身的账号、服务端指令和诊断数据由 Codex 管理。

本机验证版本为 `0.180.0-alpha.5.1`。隔离依赖实验性协议 `isolatedDynamicTools`，启动时检查 CLI 的协议定义，返回的隔离状态或模型不匹配时阻止发送对话。首次检查可能需要几秒。若版本不支持，升级 Codex 或自行选择 API 后端。`vesper disconnect codex` 只在当前 Vesper 数据目录写入停用标记，不登出本机账号。重新连接用 `vesper connect codex`。

### 使用 API Key

```powershell
.\.venv\Scripts\vesper.exe connect deepseek
.\.venv\Scripts\vesper.exe models deepseek
$model = Read-Host "输入列表中支持对话的模型名"
.\.venv\Scripts\vesper.exe chat --provider deepseek --model $model
```

将三条命令中的 `deepseek` 换成 `openai` 即可使用 OpenAI API。两个后端固定使用各自的官方地址。模型列表可能包含不支持 Chat Completions 的模型，实际能力以请求结果为准。

交互输入时隐藏密钥。通过模型列表接口验证后才写入系统密钥库，验证失败保留旧值。保存范围按 VESPER_HOME、供应商和 API 地址区分。更换数据目录后需重新连接。原生密钥库不可用时可使用环境变量。若密钥权限不含模型列表读取，也可以用环境变量和明确的模型名直接对话。

环境变量 `DEEPSEEK_API_KEY`、`OPENAI_API_KEY` 优先，存在时 `connect` 只验证，不复制到密钥库。`doctor` 仅检查 API 密钥来源，不验证远端权限。`vesper disconnect deepseek` 或 `vesper disconnect openai` 删除当前配置保存的密钥，不会撤销供应商密钥或清除环境变量。已打开的 API 对话需退出重开以丢弃缓存的凭据。请勿把密钥粘贴到聊天消息、命令行参数或仓库中。

## 试用工具与模型切换

运行 `.\.venv\Scripts\vesper.exe chat --agent tools`，输入“现在几点了？”。离线后端会生成一次工具请求，取得本机带时区的时间，再将结果交给下一次模型调用。离线模式仅通过“时间”“几点”或 time 触发演示。

| 对话内命令 | 行为 |
| --- | --- |
| `/agent`、`/agent tools`、`/agent chat` | 查看并切换命名 Agent。默认 chat 仅对话，重新打开窗口也默认使用 chat |
| `/model` | 查看当前后端、模型及可切换的后端 |
| `/connect [后端]`、`/doctor` | 连接或检查状态，保留当前会话选择 |
| `/models [后端]` | 列出模型，省略后端时查询当前连接 |
| `/model codex [模型名]`、`/model openai <模型名>`、`/model deepseek <模型名>`、`/model fake` | 跨后端切换前预览最近最多 10 轮成功对话，输入 yes 确认。使用 tools 时先通过 `/agent chat` 切回普通对话再连接纯文本模型 |
| `/continue` | 使用最近一次未完成工具轮次的原 Agent 和完整检查点发起新一轮。不会接着输出中断的半句话 |

从 `resume <会话ID>` 进入原会话后也可运行 `/continue`。当前模型、原请求和工具授权必须匹配。只允许恢复最近一轮，且最后一个步骤必须是完整检查点。若某个工具已开始但其结果尚未确认，需人工核对，不会自动重放。普通对话无工具检查点。

## 临时使用 DeepSeek 环境变量

Vesper 不读取 .env。在 PowerShell 7 中可以用以下方式临时输入，避免写入终端命令历史。

```powershell
$env:DEEPSEEK_API_KEY = Read-Host -MaskInput "DeepSeek API Key"
$model = Read-Host "可用的 DeepSeek 模型名"
.\.venv\Scripts\vesper.exe chat --provider deepseek --model $model
```

用完可执行 `Remove-Item Env:DEEPSEEK_API_KEY`。没有凭据时仍能只读查看记录。在线对话会将当前输入及此会话最近最多 10 个成功轮次发往所选后端，可能产生费用。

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
uv run --extra desktop python -m pytest -q
uv build --wheel
```

未安装 PySide6 时跳过桌面用例。桌面测试使用 Qt 离屏平台与独立数据目录，包含双进程并发、流式停止、跨端续聊、连接设置和工具恢复。离线测试使用模拟 HTTP 响应、Codex 协议回放和本地管道子进程。Windows 测试还会启动独立隐藏控制台检查 Ctrl+C。

## 一条消息如何执行

1. [CLI](src/vesper/cli/main.py) 和 [桌面端](src/vesper/desktop/window.py) 调用 [open_app](src/vesper/app/bootstrap.py)，通过 VesperApp.connect 选择后端。桌面端在 [工作线程](src/vesper/desktop/jobs.py) 中运行 asyncio 和各自的 SQLite 连接，通过信号将事件交回 Qt 主线程。
2. [ConversationRuntime.send](src/vesper/core/runtime.py) 检查连接、占用当前轮次、记录用户输入，再启动 Agent。此时数据库写事务已经结束。
3. [ContextManager](src/vesper/context/manager.py) 为当前执行创建独立快照，包含可选系统指令、最多 10 个成功轮次和当次输入。不同模型可限制历史轮数。工具中间消息不写入跨轮历史。
4. [ChatAgent](src/vesper/agents/chat.py) 调用一次模型。[ToolCallingAgent](src/vesper/agents/tool_calling.py) 在收到完整结束标记后，校验请求并交给工具执行器，默认最多调用模型 6 次。运行时只把可见文本写入回复，另存工具开始、结束及检查点，客户端不会收到检查点正文。
5. 运行时管理续租、取消和结果保存。客户端中途放弃消费时，使用 `contextlib.aclosing` 关闭事件流，释放上游资源。

### 扩展入口

[连接用例](src/vesper/app/connections.py) 负责模型发现、认证与诊断，供 CLI 和桌面端复用。[CodexAgent](src/vesper/agents/codex.py) 通过外部运行时接口消费同一份上下文快照。[CompletionsProvider](src/vesper/providers/completions.py) 实现共用的 API 流式传输，供应商按能力单独启用工具。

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
