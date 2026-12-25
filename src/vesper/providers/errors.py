def http_error(status: int) -> str:
    if status in (401, 403):
        return "认证失败，请检查 DEEPSEEK_API_KEY 和账号权限。"
    if status == 402:
        return "DeepSeek 余额不足，请检查账户。"
    if status == 429:
        return "请求过于频繁，请稍后重试。"
    if status in (400, 413, 422):
        return "请求不符合模型要求，请检查模型名、缩短输入或新开会话。"
    return f"DeepSeek 请求失败（HTTP {status}），请稍后重试。"
