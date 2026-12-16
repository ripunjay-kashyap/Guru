from typing import Any

import pytest

from app.gemini.client import GeminiUnavailable
from app.gemini.outputs import ProblemModel
from app.tutor import typed
from app.tutor.turns import judge_attempt
from tests.conftest import FakeGemini
from tests.factories import problem
from tests.test_worksheets import Join, send, start

TRAIN = problem(
    symbols=[{"name": n, "meaning": n, "domain": "real", "role": "quantity"} for n in "vtd"],
    equations=["v = 72*u_km/u_h", "t = 10*u_s", "d = v*t"],
    asked=["d"],
    expected=[{"symbol": "d", "values": ["200*u_m"]}],
)
ROOTS = problem(equations=["x**2 = 5*x"], expected=[{"symbol": "x", "values": ["0", "5"]}])


@pytest.mark.parametrize(
    ("model", "text", "verdict"),
    [
        (problem(), "2x - 5x = 9 + 6", "step_ok"),
        (problem(), "$-3x = 15$", "step_ok"),
        (problem(), "−3x = 9 − 6", "wrong"),
        (problem(), "x = -5", "solved"),
        (problem(), "x = 5", "wrong"),
        (problem(), "2(x - 3) = 5x + 9", "step_ok"),
        (problem(), "-3x = 15\nx = -5", "solved"),
        (problem(), "-3x = 3\nx = -5", "wrong"),
        (ROOTS, "x(x - 5) = 0", "step_ok"),
        (ROOTS, "x² - 5x = 0", "step_ok"),
        (ROOTS, "x = 0 or x = 5", "solved"),
        (ROOTS, "x = 0, x = 5", "solved"),
        (ROOTS, "x = 5", "wrong"),
        (TRAIN, "v = 20 m/s", "step_ok"),
        (TRAIN, "d = 20 × 10", "solved"),
        (TRAIN, "d = 200 m", "solved"),
        (TRAIN, "d = 0.2 km", "solved"),
        (TRAIN, "d = 720 m", "wrong"),
        (TRAIN, "v = 72 m/s", "wrong"),
    ],
)
def test_simple_lines_are_judged_without_the_model(model: ProblemModel, text: str, verdict: str) -> None:
    review = typed.read(text, model, "en")
    assert review is not None
    assert judge_attempt(model, review, trusted=True) == (verdict, True)


@pytest.mark.parametrize(
    "text",
    [
        "I think it is -5",
        "x equals 5",
        "what is x?",
        "x = 1/2x",
        "x2 = 5",
        "x = sin(30)",
        "y = 5",
        "x < 5",
        "x = ",
        "5 = 5",
        "x = __import__('os')",
        "x = 2 = 2",
        "",
        "उत्तर बताओ",
    ],
)
def test_everything_else_is_left_to_the_model(text: str) -> None:
    assert typed.read(text, problem(), "en") is None


def test_a_right_line_needs_no_model_call(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    calls = len(gemini.requests)
    w = send(client, w, "attempts", text="2x - 5x = 9 + 6", language="hi")
    assert w["turns"][-1]["meta"] == {"verdict": "step_ok", "verified": True, "counted": True}
    assert "hi" in w["turns"][-1]["text"]
    w = send(client, w, "attempts", text="x = -5", language="en")
    assert w["status"] == "solved"
    assert len(gemini.requests) == calls


def test_a_wrong_line_is_still_judged_when_the_model_is_busy(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    gemini.queue(GeminiUnavailable("busy"), schema="AttemptReview")
    w = send(client, w, "attempts", text="x = 7", language="en")
    feedback: Any = w["turns"][-1]
    assert (feedback["meta"]["verdict"], w["attempts"]) == ("wrong", 1)
    assert "-5" not in feedback["text"]["en"]
