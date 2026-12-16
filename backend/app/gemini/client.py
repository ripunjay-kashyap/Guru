"""Gemini over HTTPS, with rotation across API keys and fallback across models.

The two kinds of failure need different remedies:

* 429, an exhausted quota or a rejected key belongs to the key, so the next key is tried on the same model.
* 503 is worth one quick try on each key. If they all fail, or a request hangs, the model itself is overloaded and
  the next model takes over.

Failed keys and models rest for a while, so later requests skip straight to something that works.

A request that is merely slow gets company: after a few seconds the next model is asked the same thing, and whichever
answers first is used.
"""

import base64
import json
import logging
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ValidationError

from app.config import get_settings

log = logging.getLogger("guru.gemini")

BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
RATE_LIMIT_REST = 60.0
DAILY_QUOTA_REST = 3600.0
BAD_KEY_REST = 6 * 3600.0
BUSY_MODEL_REST = 120.0
BUSY_PAUSES = (2.0, 5.0, 10.0)
SLOW_AFTER = 6.0

Thinking = Literal["low", "medium", "high"]


class GeminiError(RuntimeError):
    """Base class. The message never contains a key."""


class GeminiUnavailable(GeminiError):
    """Every key and model has been tried or is resting."""


class GeminiRefused(GeminiError):
    """The model declined to answer this content."""


@dataclass(frozen=True)
class ImagePart:
    data: bytes
    mime: str = "image/jpeg"


class _Rests:
    """Remembers until when a key, a model, or one key on one model should be left alone."""

    def __init__(self, clock: Callable[[], float]) -> None:
        self._clock = clock
        self._until: dict[object, float] = {}
        self._lock = threading.Lock()

    def rest(self, what: object, seconds: float) -> None:
        with self._lock:
            self._until[what] = max(self._until.get(what, 0.0), self._clock() + seconds)

    def is_resting(self, what: object) -> bool:
        with self._lock:
            return self._until.get(what, 0.0) > self._clock()


class GeminiClient:
    def __init__(
        self,
        keys: list[str],
        models: list[str],
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        attempt_timeout: float = 28.0,
        total_timeout: float = 110.0,
        slow_after: float = SLOW_AFTER,
    ) -> None:
        self._keys = keys
        self._models = models
        self._http = httpx.Client(transport=transport)
        self._clock = clock
        self._sleep = sleep
        self._rests = _Rests(clock)
        self._attempt_timeout = attempt_timeout
        self._total_timeout = total_timeout
        self._slow_after = slow_after
        self._current_key = 0
        self._lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=32, thread_name_prefix="gemini")

    def generate[T: BaseModel](
        self,
        schema: type[T],
        system: str,
        parts: list[str | ImagePart],
        thinking: Thinking = "low",
        temperature: float = 0.2,
    ) -> T:
        """Returns a validated `schema`, or raises a `GeminiError`."""
        if not self._keys:
            raise GeminiUnavailable("no Gemini API key is configured")
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [_part(p) for p in parts]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema.model_json_schema(),
                "temperature": temperature,
                "thinkingConfig": {"thinkingLevel": thinking},
            },
        }
        settled = threading.Event()
        try:
            running = {self._pool.submit(self._ask, body, schema, settled, 0)}
            done, waiting = wait(running, timeout=self._slow_after)
            if not done and len(self._models) > 1:
                log.info("gemini is slow, asking a second model too")
                waiting.add(self._pool.submit(self._ask, body, schema, settled, 1))
            while waiting:
                finished, waiting = wait(waiting, return_when=FIRST_COMPLETED)
                done |= finished
                if answer := next((f.result() for f in finished if f.exception() is None), None):
                    return answer
            return next(iter(done)).result()  # nobody answered: raises what went wrong
        finally:
            settled.set()

    def _ask[T: BaseModel](self, body: dict[str, Any], schema: type[T], settled: threading.Event, skip: int) -> T:
        """Goes through models and keys until one answers. `skip` starts further down the list of models."""
        deadline = self._clock() + self._total_timeout
        for pause in (*BUSY_PAUSES, None):
            # Resting models go last instead of being dropped: a busy model beats no model.
            models = sorted(self._models, key=self._rests.is_resting)
            models = models[skip:] + models[:skip]
            for position, model in enumerate(models):
                if settled.is_set():
                    raise GeminiUnavailable("another model has already answered")
                is_last = position == len(models) - 1
                result = self._try_model(model, body, schema, deadline, is_last)
                if result is not None:
                    return result
            usable = any(self._key_order(model) for model in self._models)
            if pause is None or not usable or self._clock() + pause >= deadline:
                break
            # Demand spikes usually pass within seconds.
            self._sleep(pause)
        raise GeminiUnavailable("all Gemini keys and models are busy or out of quota")

    def _try_model[T: BaseModel](
        self, model: str, body: dict[str, Any], schema: type[T], deadline: float, is_last: bool
    ) -> T | None:
        malformed = busy = 0
        order = self._key_order(model)
        for index in order:
            remaining = deadline - self._clock()
            if remaining <= 1:
                return None
            # The last model has nothing behind it, so it may use all the time that is left.
            limit = min(remaining, 60.0 if is_last else self._attempt_timeout)
            started = self._clock()
            try:
                response = self._http.post(
                    f"{BASE_URL}/{model}:generateContent",
                    headers={"x-goog-api-key": self._keys[index]},
                    json=body,
                    timeout=httpx.Timeout(limit, connect=10),
                )
            except httpx.TransportError as exc:
                log.warning("gemini %s key #%d: %s", model, index + 1, type(exc).__name__)
                self._rests.rest(model, BUSY_MODEL_REST)
                if is_last:
                    continue
                return None
            log.info(
                "gemini %s key #%d: HTTP %d in %.1fs", model, index + 1, response.status_code, self._clock() - started
            )
            if response.status_code == 200:
                parsed = _parse(response, schema)
                if parsed is not None:
                    self._prefer(index)
                    return parsed
                malformed += 1
                log.warning("gemini %s returned output that does not match %s", model, schema.__name__)
                if malformed >= 2:
                    return None
            elif response.status_code == 404:
                log.error("gemini model %s does not exist or is not available to key #%d", model, index + 1)
                self._rests.rest(model, BAD_KEY_REST)
                return None
            elif response.status_code >= 500:
                busy += 1
            else:
                self._rest_key(response, model, index)
        if order and busy == len(order):
            self._rests.rest(model, BUSY_MODEL_REST)
        return None

    def _rest_key(self, response: httpx.Response, model: str, index: int) -> None:
        status, message = response.status_code, _error_message(response)
        if status == 429:
            self._rests.rest((index, model), _quota_rest(response, message))
        elif status in (401, 403) or (status == 400 and "api key" in message.lower()):
            log.error("gemini key #%d was rejected (HTTP %d)", index + 1, status)
            self._rests.rest(index, BAD_KEY_REST)
        else:
            # A fault in our request, which no other key or model would change.
            raise GeminiError(f"Gemini rejected the request (HTTP {status})")

    def _key_order(self, model: str) -> list[int]:
        with self._lock:
            start = self._current_key
        order = [(start + offset) % len(self._keys) for offset in range(len(self._keys))]
        return [i for i in order if not self._rests.is_resting(i) and not self._rests.is_resting((i, model))]

    def _prefer(self, index: int) -> None:
        """Moves on after each success, which spreads load evenly over the keys' per-minute limits."""
        with self._lock:
            self._current_key = (index + 1) % len(self._keys)


def _part(part: str | ImagePart) -> dict[str, Any]:
    if isinstance(part, str):
        return {"text": part}
    return {"inlineData": {"mimeType": part.mime, "data": base64.b64encode(part.data).decode()}}


def _parse[T: BaseModel](response: httpx.Response, schema: type[T]) -> T | None:
    payload = response.json()
    if payload.get("promptFeedback", {}).get("blockReason"):
        raise GeminiRefused("the request was blocked")
    candidate = (payload.get("candidates") or [{}])[0]
    if candidate.get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII"):
        raise GeminiRefused("the response was blocked")
    parts = candidate.get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    try:
        return schema.model_validate_json(text)
    except ValidationError:
        return None


def _error_message(response: httpx.Response) -> str:
    try:
        return str(response.json()["error"]["message"])
    except (ValueError, KeyError, TypeError):
        return ""


def _quota_rest(response: httpx.Response, message: str) -> float:
    if re.search(r"per ?day|daily", json.dumps(_details(response)) + message, re.IGNORECASE):
        return DAILY_QUOTA_REST
    for detail in _details(response):
        delay = re.fullmatch(r"([\d.]+)s", str(detail.get("retryDelay", "")))
        if delay:
            return max(float(delay.group(1)), 1.0)
    return RATE_LIMIT_REST


def _details(response: httpx.Response) -> list[dict[str, Any]]:
    try:
        return list(response.json()["error"].get("details", []))
    except (ValueError, KeyError, TypeError, AttributeError):
        return []


@lru_cache
def get_gemini() -> GeminiClient:
    settings = get_settings()
    return GeminiClient(settings.gemini_keys, settings.models)
