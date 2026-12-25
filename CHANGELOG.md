# 版本记录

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
