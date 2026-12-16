"""Speaking instead of typing: what is accepted, what is sent on, and what is never kept."""

import io
import logging
import math
import wave
from array import array
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.gemini.client import GeminiUnavailable, ImagePart
from app.gemini.outputs import Transcript
from app.models import Base
from app.routers import speech
from app.security import ai_limit
from tests.conftest import FakeGemini

Join = Callable[..., TestClient]


def sound(seconds: float = 1.0, peak: int = 8000, rate: int = 16_000, width: int = 2, channels: int = 1) -> bytes:
    samples = array("h", (int(peak * math.sin(i / 8)) for i in range(int(seconds * rate) * channels)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setparams((channels, width, rate, 0, "NONE", "not compressed"))
        out.writeframes(samples.tobytes() if width == 2 else bytes(128 for _ in samples))
    return buffer.getvalue()


def say(client: TestClient, audio: bytes, language: str = "en") -> httpx.Response:
    return client.post("/api/transcribe", files={"audio": ("speech.wav", audio)}, data={"language": language})


def test_speech_comes_back_as_text(join: Join, gemini: FakeGemini) -> None:
    gemini.queue(Transcript(heard=True, text="  the minus 6\n becomes plus 6 "))
    response = say(join("Asha"), sound())
    assert (response.status_code, response.json()) == (200, {"text": "the minus 6 becomes plus 6"})


def test_model_gets_the_recording_and_the_language(
    join: Join, gemini: FakeGemini, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Any] = []

    def generate(schema: type, system: str, parts: list[Any], **_: Any) -> Transcript:
        seen.extend(parts)
        return Transcript(heard=True, text="चिह्न बदलेगा")

    monkeypatch.setattr(gemini, "generate", generate)
    audio = sound()
    assert say(join("Asha"), audio, "hi").json() == {"text": "चिह्न बदलेगा"}
    assert "Hindi" in seen[0]
    assert seen[1] == ImagePart(audio, "audio/wav")


@pytest.mark.parametrize(
    ("audio", "status", "code"),
    [
        (b"", 422, "bad_audio"),
        (b"not a recording", 422, "bad_audio"),
        (b"\x1aE\xdf\xa3webm", 422, "bad_audio"),
        (sound()[:30], 422, "bad_audio"),
        (sound(width=1), 422, "bad_audio"),
        (sound(channels=2), 422, "bad_audio"),
        (sound(rate=4000), 422, "bad_audio"),
        (sound(seconds=0), 422, "nothing_heard"),
        (sound(seconds=0.1), 422, "nothing_heard"),
        (sound(peak=50), 422, "nothing_heard"),
        (sound(seconds=61), 413, "audio_too_long"),
    ],
)
def test_unusable_recordings_never_reach_the_model(
    join: Join, gemini: FakeGemini, audio: bytes, status: int, code: str
) -> None:
    response = say(join("Asha"), audio)
    assert (response.status_code, response.json()["code"]) == (status, code)
    assert gemini.requests == []


def test_a_full_minute_is_allowed(join: Join, gemini: FakeGemini) -> None:
    gemini.queue(Transcript(heard=True, text="a long reason"))
    assert say(join("Asha"), sound(seconds=60)).status_code == 200


@pytest.mark.parametrize("transcript", [Transcript(heard=False, text=""), Transcript(heard=True, text="  ")])
def test_nothing_heard_is_said_plainly(join: Join, gemini: FakeGemini, transcript: Transcript) -> None:
    gemini.queue(transcript)
    response = say(join("Asha"), sound())
    assert (response.status_code, response.json()["code"]) == (422, "nothing_heard")


def test_long_text_is_cut_to_what_a_message_may_hold(join: Join, gemini: FakeGemini) -> None:
    gemini.queue(Transcript(heard=True, text="sign " * 900))
    assert len(say(join("Asha"), sound()).json()["text"]) <= speech.MAX_TEXT


def test_only_signed_in_students_can_speak(join: Join, gemini: FakeGemini, _server: None) -> None:
    from app.main import app

    assert say(TestClient(app), sound()).status_code == 401
    assert say(join("Meera", "teacher"), sound()).status_code == 403


def test_bad_language_and_missing_audio_are_refused(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    assert say(client, sound(), "fr").status_code == 422
    assert client.post("/api/transcribe", data={"language": "en"}).status_code == 422


def test_speaking_counts_towards_the_ai_limit(join: Join, gemini: FakeGemini, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ai_limit, "limit", 1)
    client = join("Asha")
    gemini.queue(Transcript(heard=True, text="one"))
    assert say(client, sound()).status_code == 200
    assert say(client, sound()).json()["code"] == "slow_down"


def test_busy_model_is_reported_as_busy(join: Join, gemini: FakeGemini) -> None:
    gemini.queue(GeminiUnavailable("busy"), schema="Transcript")
    assert say(join("Asha"), sound()).json()["code"] == "ai_busy"


def test_nothing_is_stored_or_logged(join: Join, gemini: FakeGemini, caplog: pytest.LogCaptureFixture) -> None:
    client = join("Asha")

    def rows() -> dict[str, int]:
        with SessionLocal() as db:
            return {t.name: len(db.execute(t.select()).all()) for t in Base.metadata.sorted_tables}

    before = rows()
    gemini.queue(Transcript(heard=True, text="a secret reason"))
    with caplog.at_level(logging.DEBUG):
        assert say(client, sound()).status_code == 200
    assert rows() == before
    assert "a secret reason" not in caplog.text
