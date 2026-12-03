"""邮箱渠道：SMTP（SSL 或 STARTTLS）投递。

SMTP 没有标准库异步实现，放线程里跑；告警量级下这比引入异步 SMTP 依赖更划算。
"""

import asyncio
import logging
import smtplib
from collections.abc import Mapping
from email.message import EmailMessage
from typing import Any

from aur_notify.channels import register
from aur_notify.models import Alert

logger = logging.getLogger(__name__)

DEFAULT_PORT_SSL = 465
DEFAULT_PORT_STARTTLS = 587


def _as_bool(value: Any, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _as_recipients(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return [str(item).strip() for item in value if str(item).strip()]


class EmailChannel:
    """通过 SMTP 发送邮件告警。"""

    name = "email"

    def __init__(
        self,
        *,
        host: str,
        port: int,
        sender: str,
        recipients: list[str],
        username: str | None = None,
        password: str | None = None,
        use_ssl: bool = True,
        use_starttls: bool = False,
        timeout: float = 10.0,
    ) -> None:
        self._host = host
        self._port = port
        self._sender = sender
        self._recipients = recipients
        self._username = username
        self._password = password
        self._use_ssl = use_ssl
        self._use_starttls = use_starttls
        self._timeout = timeout

    def _build_message(self, alert: Alert) -> EmailMessage:
        message = EmailMessage()
        message["Subject"] = alert.title
        message["From"] = self._sender
        message["To"] = ", ".join(self._recipients)
        message.set_content(alert.body)
        return message

    def _send_sync(self, alert: Alert) -> None:
        message = self._build_message(alert)
        if self._use_ssl:
            smtp: smtplib.SMTP = smtplib.SMTP_SSL(
                self._host, self._port, timeout=self._timeout
            )
        else:
            smtp = smtplib.SMTP(self._host, self._port, timeout=self._timeout)
        with smtp:
            if self._use_starttls and not self._use_ssl:
                smtp.starttls()
            if self._username and self._password:
                smtp.login(self._username, self._password)
            smtp.send_message(message)

    async def send(self, alert: Alert) -> None:
        await asyncio.to_thread(self._send_sync, alert)


def _factory(options: Mapping[str, Any]) -> EmailChannel | None:
    """构造渠道；配置错误返回 None 并记日志，不让异常穿出。

    渠道配置写错（如 ``port: smtp``）应退化为「该渠道不投递」，而不是让调用方
    在建 notifier 时崩溃——告警是副作用，配置错误不该拖垮主流程或服务启动。
    """
    host = str(options.get("host") or "").strip()
    sender = str(options.get("sender") or options.get("from") or "").strip()
    recipients = _as_recipients(options.get("recipients") or options.get("to"))
    if not host or not sender or not recipients:
        return None
    use_ssl = _as_bool(options.get("use_ssl"), default=True)
    use_starttls = _as_bool(options.get("use_starttls"), default=False)
    default_port = DEFAULT_PORT_SSL if use_ssl else DEFAULT_PORT_STARTTLS
    try:
        port = int(options.get("port") or default_port)
        timeout = float(options.get("timeout") or 10.0)
    except (TypeError, ValueError):
        logger.warning("email 渠道的 port/timeout 不是合法数字，已跳过该渠道")
        return None
    return EmailChannel(
        host=host,
        port=port,
        sender=sender,
        recipients=recipients,
        username=str(options["username"]) if options.get("username") else None,
        password=str(options["password"]) if options.get("password") else None,
        use_ssl=use_ssl,
        use_starttls=use_starttls,
        timeout=timeout,
    )


register("email", _factory)
