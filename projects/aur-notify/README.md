# aur-notify

故障告警的共享库，`aur-auto-update` 与 `aur-metadata` 共用渠道实现与投递语义。

## 结构

- `models.py`：中立的告警消息、渠道配置与投递结果
- `channels.py`：渠道协议、`type` 注册表、环境变量覆盖、配置 → 实例构造
- `channels_email.py`：SMTP 渠道
- `channels_bark.py`：Bark 推送渠道
- `notifier.py`：节流与并发投递，失败隔离

## 扩展新渠道

1. 新模块里实现一个带 `name: str` 与 `async def send(alert) -> None` 的类
2. 实现 `factory(options: Mapping[str, Any]) -> Channel | None`，缺必填字段返回 `None`
3. 调用 `register("<type>", factory)`
4. 在 `__init__.py` 里导入该模块（导入即注册）

使用方不需要改动——它们只按配置里的 `type` 构造。

## 凭证

任一渠道选项都可用环境变量覆盖，命名 `AUR_NOTIFY_<TYPE>_<FIELD>`，例如
`AUR_NOTIFY_EMAIL_PASSWORD`、`AUR_NOTIFY_BARK_DEVICE_KEY`。环境变量优先于配置文件。
