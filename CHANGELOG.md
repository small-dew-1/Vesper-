# 版本记录

## 0.2.0 · Codex 登录与多模型管理

- 加入 `doctor`、`connect`、`disconnect`、`models` 和会话内 `/connect`、`/doctor`、`/models`。切换后端前预览将携带的历史，保留原有确认步骤。
- 通过本机 Codex app-server 复用 ChatGPT 登录，支持设备码授权、按账号发现模型、临时线程对话和中断。隔离能力依赖实验性协议，不支持时停止连接。
- 增加 OpenAI Chat Completions 后端，和 DeepSeek 共享流式传输。支持系统密钥库、环境变量覆盖和按地址隔离的密钥。默认后端仍为离线 fake。
- Windows 上 93 项自动化测试通过。实测本机 Codex 回复及 Windows 凭据管理器读写与清理。设备码授权、DeepSeek 和 OpenAI API 使用模拟响应验证。
- 保持 SQLite `user_version=1`。v0.1.0、v0.1.1、v0.1.2 与 v0.2.0 四个安装包在同一临时库完成 7 轮交替读写，完整性与外键检查通过。升级时运行 `uv sync --locked`。

## 0.1.2 · 共享上下文与工具执行

- 新增会话内 `/model`、`/agent`、`/continue`。切换模型时沿用统一会话历史，跨后端需要确认。
- 新增命名 Agent 注册、不可变上下文快照、模型能力声明和只读工具调用循环。支持离线时间查询及 DeepSeek 流式工具协议。
- 增加按需建立的执行记录表、完整工具轮次检查点、应用层命名子任务与默认拒绝的命令执行接口。保留旧表、既有安装方式和普通聊天入口。
- Windows 本地 69 项测试通过，其中原有 46 项保持不变。v0.1.0、v0.1.1 和 v0.1.2 三个安装包已使用同一临时库完成 7 个轮次，SQLite 完整性与外键检查通过。DeepSeek 使用模拟 HTTP 响应，未调用真实在线账号。

## 0.1.1 · 核心架构重构

- 将模型协议、上下文选择、单轮执行与会话生命周期拆分。新增 BaseAgent、BaseProvider、BaseContextBuilder 和 SessionRepository，默认提供 ChatAgent、两种文本后端、滑动窗口及 SQLite 实现。
- CLI 与未来客户端可共用应用入口。连接与请求的后端或模型不一致时，在读取历史前拒绝执行。
- 保留原有命令、默认 10 轮上下文和第 1 版数据库格式，无需迁移。保留 v0.1.0 核心调用入口。
- 保留原有 30 项测试并增加 16 项。Windows 上两个独立安装的 wheel 已交替读写同一临时数据库，完整性检查通过。DeepSeek 使用模拟 HTTP 回放验证。
- 根目录 docs/ 只在本地维护，从本版本起停止 Git 跟踪，旧提交保持原样。

## 0.1.0 · 本地 CLI

- 新增 chat、sessions、resume 命令、离线回声模式和 DeepSeek 文本流。
- SQLite 第 1 版数据结构支持跨进程恢复、重复请求拦截、租约过期接管。每次发送取最近 10 个完整轮次。
- 支持取消并保留已接收的片段。网络异常、截断和缺少结束标记的回复均标记为失败。
- 新增 Windows 与 Linux 的 GitHub Actions 配置及合成数据库快照。

### 本地验收

Windows · Python 3.11.7 · SQLite 3.41.2 · uv 0.14.0。30 项测试通过，包含模拟 DeepSeek 响应、Windows Ctrl+C 和快照恢复。独立环境安装 wheel 后已验证中文输入、进程重启与双端并发。尚未使用真实 DeepSeek 账号测试，远端 CI 尚未运行。
