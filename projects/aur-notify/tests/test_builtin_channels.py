"""两个内置渠道的投递格式。"""

import smtplib
from email.message import EmailMessage
from typing import Any, Self

import httpx
import pytest

from aur_notify import Alert, ChannelConfig, build_channels

_BARK_STYLE = {
    "device_key": "iGADX9gzZgZ9QX2hbduSfA",
    "title": "title",
    "body": "body",
    "group": "example",
    "ttl": 600,
}


def _alert() -> Alert:
    return Alert(source="pkg", title="更新失败", body="pkg: metadata 不可达")


def _bark(monkeypatch: pytest.MonkeyPatch, handler: httpx.MockTransport) -> None:
    """让渠道构造的 AsyncClient 走 MockTransport，不触网"""
    real_client = httpx.AsyncClient

    def _factory(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        kwargs["transport"] = handler
        return real_client(*args, **kwargs)

    monkeypatch.setattr("aur_notify.channels_bark.httpx.AsyncClient", _factory)


async def test_bark_default_server_and_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["json"] = request.content
        return httpx.Response(200, json={"code": 200})

    _bark(monkeypatch, httpx.MockTransport(handler))
    channels = build_channels(
        [
            ChannelConfig(
                type="bark",
                options={"device_key": _BARK_STYLE["device_key"], "group": "example"},
            )
        ]
    )

    await channels[0].send(_alert())

    assert captured["url"] == "https://api.day.app/push"
    raw: bytes = captured["json"]
    assert b'"device_key":"iGADX9gzZgZ9QX2hbduSfA"' in raw
    assert b'"group":"example"' in raw
    assert b'"ttl"' not in raw


async def test_bark_custom_server_and_ttl(monkeypatch: pytest.MonkeyPatch) -> None:
    urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        urls.append(str(request.url))
        return httpx.Response(200)

    _bark(monkeypatch, httpx.MockTransport(handler))
    channels = build_channels(
        [
            ChannelConfig(
                type="bark",
                options={
                    "device_key": "k",
                    "server": "https://bark.self.host/",
                    "ttl": 600,
                },
            )
        ]
    )

    await channels[0].send(_alert())

    assert urls == ["https://bark.self.host/push"]


async def test_bark_non_2xx_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    _bark(monkeypatch, httpx.MockTransport(handler))
    channels = build_channels([ChannelConfig(type="bark", options={"device_key": "k"})])

    with pytest.raises(httpx.HTTPStatusError):
        await channels[0].send(_alert())


def test_bark_missing_device_key_is_invalid() -> None:
    assert build_channels([ChannelConfig(type="bark", options={})]) == []


async def test_email_sends_via_smtp(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[EmailMessage] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: float = 0) -> None:
            self.host = host
            self.port = port

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def login(self, _user: str, _password: str) -> None:
            return None

        def send_message(self, message: EmailMessage) -> None:
            sent.append(message)

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    channels = build_channels(
        [
            ChannelConfig(
                type="email",
                options={
                    "host": "smtp.example",
                    "sender": "bot@example",
                    "recipients": ["a@example", "b@example"],
                },
            )
        ]
    )

    await channels[0].send(_alert())

    assert len(sent) == 1
    assert sent[0]["Subject"] == "更新失败"
    assert sent[0]["To"] == "a@example, b@example"
    assert sent[0]["From"] == "bot@example"


def test_email_invalid_port_is_skipped() -> None:
    """port 写错时渠道应被跳过，而不是抛异常让调用方崩溃"""
    channels = build_channels(
        [
            ChannelConfig(
                type="email",
                options={
                    "host": "smtp.example",
                    "sender": "x@example",
                    "recipients": ["y@example"],
                    "port": "smtp",
                },
            )
        ]
    )
    assert channels == []


def test_bark_invalid_ttl_is_skipped() -> None:
    channels = build_channels(
        [ChannelConfig(type="bark", options={"device_key": "k", "ttl": "abc"})]
    )
    assert channels == []


def test_email_missing_recipients_is_invalid() -> None:
    channels = build_channels(
        [ChannelConfig(type="email", options={"host": "smtp.example", "sender": "x"})]
    )

    assert channels == []


def test_email_starttls_uses_plain_smtp() -> None:
    channels = build_channels(
        [
            ChannelConfig(
                type="email",
                options={
                    "host": "smtp.example",
                    "sender": "x@example",
                    "recipients": ["y@example"],
                    "use_ssl": False,
                    "use_starttls": True,
                    "port": 2525,
                },
            )
        ]
    )

    assert len(channels) == 1
