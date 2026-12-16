"""Key rotation and model fallback, tested against a scripted transport instead of the network."""

import json
import logging
import threading
from collections.abc import Callable

import httpx
import pytest
from pydantic import BaseModel

from app.config import Settings
from app.gemini.client import GeminiClient, GeminiError, GeminiRefused, GeminiUnavailable

KEYS = ["secret-aaa", "secret-bbb", "secret-ccc"]


class Out(BaseModel):
    value: int


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def ok(value: int = 7) -> httpx.Response:
    part = {"text": json.dumps({"value": value})}
    return httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": {"parts": [part]}}]})


def failure(status: int, message: str = "", **details: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"message": message, "details": [details] if details else []}})


class Harness:
    def __init__(
        self,
        reply: Callable[[str, str], httpx.Response],
        models: tuple[str, ...] = ("big", "small"),
        slow_after: float = 6.0,
    ) -> None:
        self.calls: list[tuple[str, str]] = []
        self.clock = Clock()

        def handle(request: httpx.Request) -> httpx.Response:
            key = request.headers["x-goog-api-key"]
            model = request.url.path.rsplit("/", 1)[-1].split(":")[0]
            assert key not in str(request.url)
            self.calls.append((model, key[-3:]))
            return reply(model, key[-3:])

        self.client = GeminiClient(
            KEYS,
            list(models),
            transport=httpx.MockTransport(handle),
            clock=self.clock,
            sleep=self.clock.sleep,
            slow_after=slow_after,
        )

    def ask(self) -> int:
        return self.client.generate(Out, "system", ["prompt"]).value


def test_comma_separated_keys_are_split_and_never_printed() -> None:
    settings = Settings(gemini_api_key="one,two, three,")  # type: ignore[arg-type]
    assert settings.gemini_keys == ["one", "two", "three"]
    assert "two" not in repr(settings)


def test_load_is_spread_across_keys() -> None:
    h = Harness(lambda *_: ok())
    assert [h.ask() for _ in range(4)] == [7] * 4
    assert h.calls == [("big", "aaa"), ("big", "bbb"), ("big", "ccc"), ("big", "aaa")]


def test_rate_limited_key_is_skipped_until_its_delay_passes() -> None:
    limited = {"aaa"}
    h = Harness(lambda _, key: failure(429, "quota", retryDelay="30s") if key in limited else ok())
    h.ask()
    assert h.calls == [("big", "aaa"), ("big", "bbb")]
    limited.clear()
    h.ask()
    h.ask()
    assert "aaa" not in [key for _, key in h.calls[2:]]
    h.clock.now += 31
    h.ask()
    h.ask()
    assert "aaa" in [key for _, key in h.calls[4:]]


def test_daily_quota_rests_the_key_for_longer() -> None:
    reply = {"aaa": failure(429, "quota", quotaId="GenerateRequestsPerDayPerProject", retryDelay="5s")}
    h = Harness(lambda _, key: reply.get(key, ok()))
    h.ask()
    h.clock.now += 600
    for _ in range(3):
        h.ask()
    assert [key for _, key in h.calls].count("aaa") == 1


def test_quota_on_every_key_falls_back_to_the_next_model() -> None:
    h = Harness(lambda model, _: failure(429, "quota") if model == "big" else ok(3))
    assert h.ask() == 3
    assert h.calls == [("big", "aaa"), ("big", "bbb"), ("big", "ccc"), ("small", "aaa")]


def test_rejected_key_is_not_used_again_on_any_model() -> None:
    h = Harness(lambda _, key: failure(400, "API key not valid") if key == "aaa" else ok())
    for _ in range(5):
        h.ask()
    assert [key for _, key in h.calls].count("aaa") == 1


def test_busy_model_is_tried_on_each_key_then_rested() -> None:
    h = Harness(lambda model, _: failure(503) if model == "big" else ok())
    h.ask()
    assert [model for model, _ in h.calls] == ["big", "big", "big", "small"]
    h.calls.clear()
    h.ask()
    assert [model for model, _ in h.calls] == ["small"]


def test_hanging_model_is_abandoned_after_one_timeout() -> None:
    def reply(model: str, _: str) -> httpx.Response:
        if model == "big":
            raise httpx.ReadTimeout("slow")
        return ok()

    h = Harness(reply)
    h.ask()
    assert [model for model, _ in h.calls] == ["big", "small"]


def test_waits_out_a_short_spike_when_everything_is_busy() -> None:
    h = Harness(lambda *_: ok() if len(h.calls) > 6 else failure(503))
    started = h.clock.now
    assert h.ask() == 7
    assert h.clock.now - started == pytest.approx(2.0)


def test_gives_up_with_a_clear_error_that_contains_no_key(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    h = Harness(lambda *_: failure(429, "quota"))
    with pytest.raises(GeminiUnavailable) as error:
        h.ask()
    assert "secret" not in str(error.value) + caplog.text


def test_malformed_output_is_retried() -> None:
    bad = httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "not json"}]}}]})
    h = Harness(lambda _, key: bad if key == "aaa" else ok())
    assert h.ask() == 7


def test_blocked_content_and_bad_requests_are_not_retried() -> None:
    blocked = Harness(lambda *_: httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}}))
    with pytest.raises(GeminiRefused):
        blocked.ask()
    bad = Harness(lambda *_: failure(400, "schema is invalid"))
    with pytest.raises(GeminiError):
        bad.ask()
    assert len(blocked.calls) == len(bad.calls) == 1


def test_no_keys_configured() -> None:
    with pytest.raises(GeminiUnavailable):
        GeminiClient([], ["big"]).generate(Out, "system", ["prompt"])


def test_a_slow_model_gets_company_and_the_first_answer_wins() -> None:
    release = threading.Event()

    def reply(model: str, _: str) -> httpx.Response:
        if model == "big":
            release.wait(5)
            return ok(1)
        return ok(2)

    h = Harness(reply, slow_after=0.05)
    try:
        assert h.ask() == 2
        assert [model for model, _ in h.calls] == ["big", "small"]
    finally:
        release.set()


def test_the_slow_model_still_wins_if_its_company_fails() -> None:
    failed = threading.Event()

    def reply(model: str, _: str) -> httpx.Response:
        if model == "big":
            failed.wait(5)
            return ok(1)
        failed.set()
        return failure(400, "schema is invalid")

    assert Harness(reply, slow_after=0.05).ask() == 1


def test_a_quick_model_is_asked_alone() -> None:
    h = Harness(lambda *_: ok())
    h.ask()
    assert len(h.calls) == 1
