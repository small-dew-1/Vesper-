# 版本记录

## 0.1.0 · 本地 CLI

- 新增 chat、sessions、resume 命令、离线回声模式和 DeepSeek 文本流。
- SQLite 第 1 版数据结构支持跨进程恢复、重复请求拦截、租约过期接管。每次发送取最近 10 个完整轮次。
- 支持取消并保留已接收的片段。网络异常、截断和缺少结束标记的回复均标记为失败。
- 新增 Windows 与 Linux 的 GitHub Actions 配置及合成数据库快照。

### 本地验收

Windows · Python 3.11.7 · SQLite 3.41.2 · uv 0.14.0。30 项测试通过，包含模拟 DeepSeek 响应、Windows Ctrl+C 和快照恢复。独立环境安装 wheel 后已验证中文输入、进程重启与双端并发。尚未使用真实 DeepSeek 账号测试，远端 CI 尚未运行。
