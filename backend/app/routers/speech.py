"""Speech to text for explaining a step or asking a question. Neither the recording nor the words are kept."""

import io
import wave
from array import array
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.errors import AppError
from app.gemini import prompts
from app.gemini.client import ImagePart, get_gemini
from app.gemini.outputs import Transcript
from app.models import User
from app.schemas import Language, TranscriptOut
from app.security import ai_limit, current_student

router = APIRouter(prefix="/api", tags=["speech"])

LONGEST_SECONDS = 60
MAX_BYTES = LONGEST_SECONDS * 16_000 * 2 + 1024
SHORTEST_SECONDS = 0.3
QUIETEST_PEAK = 200
"""Out of 32767. Below this nobody spoke, and a model asked to transcribe silence sometimes makes something up."""
MAX_TEXT = 1500


@router.post("/transcribe")
def transcribe(
    student: Annotated[User, Depends(current_student)],
    audio: Annotated[UploadFile, File()],
    language: Annotated[Language, Form()] = "en",
) -> TranscriptOut:
    recording = audio.file.read(MAX_BYTES + 1)
    if len(recording) > MAX_BYTES:
        raise AppError(413, "audio_too_long", "That recording is too long. Keep it under a minute.")
    _check_sound(recording)
    ai_limit.check(student.id)
    hint = (
        f"The app is set to {prompts.LANGUAGE_NAMES[language]}, but the student may speak either language or mix them."
    )
    transcript = get_gemini().generate(
        Transcript, prompts.TRANSCRIBE, [hint, ImagePart(recording, "audio/wav")], thinking="low", temperature=0.0
    )
    text = " ".join(transcript.text.split())[:MAX_TEXT]
    if not transcript.heard or not text:
        raise _nothing_heard()
    return TranscriptOut(text=text)


def _check_sound(recording: bytes) -> None:
    """The browser sends 16-bit mono WAV, so anything else did not come from our recorder."""
    try:
        with wave.open(io.BytesIO(recording)) as sound:
            rate, width, channels = sound.getframerate(), sound.getsampwidth(), sound.getnchannels()
            frames = sound.readframes(sound.getnframes())
    except (wave.Error, EOFError, ValueError) as exc:
        raise AppError(422, "bad_audio", "That recording could not be played. Please record it again.") from exc
    if (width, channels) != (2, 1) or not 8_000 <= rate <= 48_000 or len(frames) % 2:
        raise AppError(422, "bad_audio", "That recording could not be played. Please record it again.")
    samples = array("h", frames)
    if len(samples) < SHORTEST_SECONDS * rate or max(max(samples), -min(samples)) < QUIETEST_PEAK:
        raise _nothing_heard()


def _nothing_heard() -> AppError:
    return AppError(422, "nothing_heard", "No speech could be heard. Move closer to the microphone and try again.")
