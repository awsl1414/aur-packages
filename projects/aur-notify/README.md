# aur-notify

故障告警的共享库，`aur-auto-update` 与 `aur-metadata` 共用渠道实现与投递语义。

## 结构

- `models.py`：中立的告警消息、渠道配置与投递结果
- `channels.py`：渠道协议、`type` 注册表、环境变量覆盖、配置 → 实例构造
- `channels_email.py`：SMTP 渠道
- `channels_bark.py`：Bark 推送渠道
- `notifier.py`：按配置构造投递器（记录不可用原因）、节流与并发投递、失败隔离

## 扩展新渠道

1. 新模块里实现一个带 `name: str` 与 `async def send(alert) -> None` 的类
2. 实现 `factory(options: Mapping[str, Any]) -> Channel | None`，缺必填字段返回 `None`
3. 调用 `register("<type>", factory)`
4. 在 `__init__.py` 里导入该模块（导入即注册）

使用方不需要改动——它们只按配置里的 `type` 构造。

## 构造与可用性

应用把各自的配置段转成 `ChannelConfig` 后交给 `build_configured_notifier`。该函数不抛异常：
开关关闭、没有渠道、渠道全部构造失败或构造过程出错时，都返回 `enabled` 为假的投递器，
调用方不必再兜底。

| 属性 | 含义 |
| ---- | ---- |
| `enabled` | 至少有一个可用渠道 |
| `disabled_reason` | 无可用渠道时的原因；可用时为 `None` |
| `misconfigured` | 配置已开启并声明了渠道，却没有一个能构造出来，属于需要修正的配置错误 |

`notify()` 同样不抛异常，每次投递都留下一条结果日志：

| 日志 | 含义 |
| ---- | ---- |
| `告警已投递（source=…，成功渠道: …）` | 至少一个渠道送达 |
| `告警投递失败，所有渠道均未送达` | 全部渠道失败；不占用冷却窗口，下次仍会重试 |
| `告警已抑制（冷却窗口内重复）` | 同一来源的同一条错误在 `cooldown_seconds` 内已发过 |
| `跳过告警投递：…` | 投递器没有可用渠道，`…` 即 `disabled_reason` |

## 环境变量

环境变量优先于配置文件。

| 变量 | 作用 |
| ---- | ---- |
| `AUR_NOTIFY_ENABLED` | 告警总开关，取 `1`/`true`/`yes`/`on` 为开，其余非空值为关；未设置时沿用配置的开关 |
| `AUR_NOTIFY_CHANNELS` | JSON 数组，整段替换配置里的渠道列表，每项含 `type` 与 `options`；不是合法 JSON 时忽略并告警 |
| `AUR_NOTIFY_<TYPE>_<FIELD>` | 覆盖单个渠道选项，如 `AUR_NOTIFY_EMAIL_PASSWORD`、`AUR_NOTIFY_BARK_DEVICE_KEY` |

`AUR_NOTIFY_<TYPE>_<FIELD>` 只覆盖配置里已出现的字段，环境变量不能凭空引入字段。因此渠道
定义放在 `AUR_NOTIFY_CHANNELS` 时，要注入的字段需先以空字符串占位，否则不会被采纳：

```text
AUR_NOTIFY_CHANNELS=[{"type":"bark","options":{"device_key":"","group":"ci"}}]
AUR_NOTIFY_BARK_DEVICE_KEY=<真实值>
```

密码、device_key 等凭证不要写进仓库，用环境变量注入。
