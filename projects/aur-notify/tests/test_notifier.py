"""投递编排：节流、失败隔离与超时。"""


from aur_notify import Alert, build_notifier
from aur_notify.models import DeliveryResult


class _Collector:
    def __init__(self, name: str = "c", *, fail: bool = False) -> None:
        self.name = name
        self.fail = fail
        self.alerts: list[Alert] = []

    async def send(self, alert: Alert) -> None:
        self.alerts.append(alert)
        if self.fail:
            raise RuntimeError("boom")


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _alert(source: str = "pkg", body: str = "failed") -> Alert:
    return Alert(source=source, title="t", body=body)


async def test_no_channels_returns_empty() -> None:
    notifier = build_notifier([])

    assert notifier.enabled is False
    assert await notifier.notify(_alert()) == []


async def test_delivery_isolates_failures() -> None:
    ok = _Collector("ok")
    bad = _Collector("bad", fail=True)
    notifier = build_notifier([ok, bad])

    results = await notifier.notify(_alert())

    assert len(ok.alerts) == 1
    assert {r.channel: r.ok for r in results} == {"ok": True, "bad": False}


async def test_cooldown_suppresses_repeated_alert() -> None:
    clock = _Clock()
    channel = _Collector()
    notifier = build_notifier([channel], cooldown_seconds=60)
    notifier._clock = clock  # 测试注入时间源

    await notifier.notify(_alert(body="same"))
    clock.now = 30
    await notifier.notify(_alert(body="same"))
    clock.now = 61
    await notifier.notify(_alert(body="same"))

    assert len(channel.alerts) == 2


async def test_cooldown_distinguishes_source_and_body() -> None:
    clock = _Clock()
    channel = _Collector()
    notifier = build_notifier([channel], cooldown_seconds=60)
    notifier._clock = clock

    await notifier.notify(_alert(source="a", body="x"))
    await notifier.notify(_alert(source="b", body="x"))
    await notifier.notify(_alert(source="a", body="different"))

    assert len(channel.alerts) == 3


async def test_no_cooldown_sends_every_time() -> None:
    channel = _Collector()
    notifier = build_notifier([channel])

    await notifier.notify(_alert())
    await notifier.notify(_alert())

    assert len(channel.alerts) == 2


async def test_result_type_for_success() -> None:
    notifier = build_notifier([_Collector("c")])

    results = await notifier.notify(_alert())

    assert results == [DeliveryResult(channel="c", ok=True)]


async def test_cooldown_only_starts_after_successful_delivery() -> None:
    """全部渠道失败时不得占用冷却窗口，否则一次故障会让告警静默到窗口结束"""
    clock = _Clock()

    class _Failing:
        name = "f"

        def __init__(self) -> None:
            self.calls = 0

        async def send(self, alert: Alert) -> None:
            self.calls += 1
            raise RuntimeError(f"down: {alert.source}")

    channel = _Failing()
    notifier = build_notifier([channel], cooldown_seconds=60)
    notifier._clock = clock

    await notifier.notify(_alert(body="same"))
    clock.now = 1
    await notifier.notify(_alert(body="same"))

    assert channel.calls == 2
