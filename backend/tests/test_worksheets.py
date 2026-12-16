"""The student's journey through the HTTP API, with the real engine and scripted model output."""

import io
import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.gemini.client import GeminiUnavailable
from app.gemini.outputs import HintRewrite, LineModel, PracticeProblem, Reading, Reply, Translation
from app.tutor.analysis import _align, engine_payload, units_in
from tests.conftest import FakeGemini
from tests.factories import (
    PROBLEM,
    WORKING,
    answer,
    both,
    equation,
    explanation,
    problem,
    review,
    solution,
    translation,
)

Join = Callable[..., TestClient]


def photo(size: tuple[int, int] = (60, 40)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, "PNG")
    return buffer.getvalue()


def start(
    client: TestClient, gemini: FakeGemini, *outputs: Any, steps: list[str] = WORKING, problem_text: str = PROBLEM
) -> dict[str, Any]:
    """Creates a typed problem and checks it."""
    gemini.queue(*(outputs or (translation(), explanation())))
    created = client.post(
        "/api/worksheets", data={"problem_text": problem_text, "working_text": "\n".join(steps)}
    ).json()
    assert created["status"] == "review"
    response = client.post(
        f"/api/worksheets/{created['id']}/check", json={"problem_text": problem_text, "steps": steps}
    )
    assert response.status_code == 200, response.text
    return client.get(f"/api/worksheets/{created['id']}").json()


def send(client: TestClient, worksheet: dict[str, Any], path: str, **body: Any) -> dict[str, Any]:
    response = client.post(f"/api/worksheets/{worksheet['id']}/{path}", json=body)
    assert response.status_code < 300, response.text
    return response.json()


def attempt(client: TestClient, worksheet: dict[str, Any], text: str) -> dict[str, Any]:
    return send(client, worksheet, "attempts", text=text, language="en")


def test_first_wrong_line_is_marked_and_the_rest_is_carried(join: Join, gemini: FakeGemini) -> None:
    w = start(join("Asha"), gemini)
    assert w["status"] == "tutoring"
    assert (w["outcome"], w["error_step"], w["verified"]) == ("error", 2, True)
    assert [s["mark"] for s in w["steps"]] == ["right", "wrong", "carried"]
    assert w["misconception"]["slug"] == "sign_moving_terms"


def test_nothing_sent_before_unlocking_contains_the_answer(join: Join, gemini: FakeGemini) -> None:
    w = start(join("Asha"), gemini)
    assert w["answers"] == [] and w["solution"] is None and w["can_reveal"] is False
    assert all(not e["details"] for s in w["steps"] for e in s["evidence"])
    assert "-5" not in json.dumps({k: v for k, v in w.items() if k not in ("id", "problem_text", "created_at")})


def test_solution_stays_locked_until_three_genuine_tries(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    assert client.post(f"/api/worksheets/{w['id']}/reveal").status_code == 403

    gemini.queue(review([], is_attempt=False))
    w = attempt(client, w, "please")
    assert (w["attempts"], w["turns"][-1]["meta"]["verdict"]) == (0, "not_counted")

    for number, value in enumerate(("4", "5", "6"), 1):
        assert w["can_reveal"] is False
        gemini.queue(review([answer(1, value, opinion="incorrect")], final=True))
        w = attempt(client, w, f"x = {value}")
        assert (w["attempts"], w["turns"][-1]["meta"]["verdict"]) == (number, "wrong")

    assert w["can_reveal"] is True
    assert w["answers"] == []
    gemini.queue(solution())
    w = send(client, w, "reveal")
    assert w["status"] == "revealed"
    assert w["answers"][0]["latex"] == ["-5"]
    assert w["solution"]["takeaway"]["en"] == "Flip the sign."


def test_repeating_a_try_does_not_count(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    gemini.queue(review([answer(1, "4")], final=True))
    attempt(client, w, "x = 4")
    w = attempt(client, w, "$x=4$")
    assert w["attempts"] == 1
    w = attempt(client, w, WORKING[1])
    assert w["attempts"] == 1


def test_solution_opens_after_the_whole_hint_ladder(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    assert client.post(f"/api/worksheets/{w['id']}/hints", json={"level": 2}).status_code == 409
    for level in range(1, 5):
        assert w["can_reveal"] is False
        w = send(client, w, "hints", level=level)
        w = send(client, w, "hints", level=level)  # a double click
        assert w["hints_used"] == level
    assert [t["kind"] for t in w["turns"]] == ["hint"] * 4
    assert w["can_reveal"] is True
    assert w["status"] == "tutoring"


def test_correct_step_then_correct_answer_solves_it(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    gemini.queue(review([equation(1, "2*x-5*x", "9+6")]))
    w = attempt(client, w, "2x - 5x = 9 + 6")
    assert w["turns"][-1]["meta"] == {"verdict": "step_ok", "verified": True, "counted": True}
    gemini.queue(review([equation(1, "x", "-5")], final=True))
    w = attempt(client, w, "x = -5")
    assert (w["status"], w["turns"][-1]["meta"]["verdict"]) == ("solved", "solved")


def test_model_cannot_overrule_the_engine(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    gemini.queue(review([answer(1, "5", opinion="correct")], final=True))
    w = attempt(client, w, "x = 5")
    assert (w["status"], w["turns"][-1]["meta"]["verdict"]) == ("tutoring", "wrong")


def test_reply_that_gives_the_answer_away_is_replaced(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    gemini.queue(Reply(reply="It is $x = -5$."), Reply(reply="Fine: the answer is -5."))
    w = send(client, w, "questions", text="just tell me", language="en")
    assert [t["kind"] for t in w["turns"]] == ["question", "reply"]
    assert "-5" not in w["turns"][-1]["text"]["en"]

    gemini.queue(review([answer(1, "4", opinion="incorrect")], final=True, reply_if_wrong="No, $x = -5$."))
    w = attempt(client, w, "x = 4")
    assert "-5" not in w["turns"][-1]["text"]["en"]


def test_hints_that_give_the_answer_away_are_rewritten(join: Join, gemini: FakeGemini) -> None:
    leaky = [both("one"), both("two"), both("three"), both("so $x = -5$")]
    still_leaky = HintRewrite(headline=both("Sign"), why=both("Signs flip."), hints=leaky)
    client = join("Asha")
    w = start(client, gemini, translation(), explanation(hints=leaky), still_leaky)
    for level in range(1, 5):
        w = send(client, w, "hints", level=level)
    assert "-5" not in json.dumps([t["text"] for t in w["turns"]])


def test_correct_working_is_solved_at_once_and_records_no_mistake(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    steps = ["$-3x = 15$", "$x = -5$"]
    good = translation([equation(1, "-3*x", "15"), answer(2, "-5")], steps)
    w = start(client, gemini, good, explanation(misconception="none"), steps=steps)
    assert (w["status"], w["outcome"], w["misconception"]) == ("solved", "correct", None)
    assert client.get("/api/worksheets").json()["patterns"] == []


def test_unfinished_working_is_encouraged_not_marked_wrong(join: Join, gemini: FakeGemini) -> None:
    half = translation([equation(1, "2*x-6", "5*x+9")], reaches_final_answer=False)
    w = start(join("Asha"), gemini, half, explanation(misconception="none"), steps=[WORKING[0]])
    assert (w["status"], w["outcome"], w["error_step"]) == ("tutoring", "unfinished", None)


def test_suspect_translation_is_repaired_before_anyone_is_blamed(join: Join, gemini: FakeGemini) -> None:
    steps = [WORKING[0], "$x = -5$"]
    misread = translation([equation(1, "2*x-6", "5*x-9"), answer(2, "-5")], steps)
    faithful = translation([equation(1, "2*x-6", "5*x+9"), answer(2, "-5")], steps)
    w = start(join("Asha"), gemini, misread, faithful, explanation(misconception="none"), steps=steps)
    assert w["outcome"] == "correct"
    assert "algebra system finds it false" in gemini.requests[1][1]


def test_skipped_line_cannot_shift_the_blame(join: Join, gemini: FakeGemini) -> None:
    """The model leaves out line 2 and numbers line 3 as 2, so its verdict would land on an innocent line."""
    steps = [WORKING[0], "$2x - 5x = 9 + 6$", "$x = -1$"]
    short = [equation(1, "2*x-6", "5*x+9"), answer(2, "-1", opinion="incorrect")]
    skipped = translation(short, [steps[0], steps[2]])
    w = start(join("Asha"), gemini, skipped, skipped, explanation(), steps=steps)
    assert "Line 2 has no entry" in gemini.requests[1][1]
    assert [s["mark"] for s in w["steps"]] == ["right", "unchecked", "wrong"]
    assert w["error_step"] == 3


def test_equation_filed_as_a_condition_is_still_solved(join: Join, gemini: FakeGemini) -> None:
    misfiled = translation(problem=problem(equations=[], condition="2*(x-3) == 5*x + 9"))
    w = start(join("Asha"), gemini, misfiled, explanation())
    assert (w["outcome"], w["error_step"], w["verified"]) == ("error", 2, True)


def test_a_second_repair_is_tried_when_the_first_leaves_the_solution_in_doubt(join: Join, gemini: FakeGemini) -> None:
    broken = translation(problem=problem(expected=[{"symbol": "x", "values": ["99"]}]))
    still = translation(problem=problem(expected=[{"symbol": "x", "values": ["98"]}]))
    other = translation(problem=problem(equations=["2*(x-3) = 5*x + 12"], expected=[{"symbol": "x", "values": ["7"]}]))
    w = start(join("Asha"), gemini, broken, other, translation(), explanation())
    assert (w["outcome"], w["error_step"], w["verified"]) == ("error", 2, True)
    w = start(join("Kabir"), gemini, broken, other, still, explanation())
    assert w["verified"] is False


@pytest.mark.parametrize("quoted", [r"$x = 5\text{ cm}$", r"3. x = 5\,\mathrm{cm}", "x = 5 cm"])
def test_lines_are_matched_however_the_unit_is_typeset(quoted: str) -> None:
    line = answer(3, "5")
    line.written = quoted
    aligned = _align([line], [WORKING[0], WORKING[1], "$x = 5$ cm"])
    assert [bool(entry.checks) for entry in aligned] == [False, False, True]


def test_a_name_is_the_same_with_or_without_an_underscore() -> None:
    names = [{"name": n, "meaning": "", "domain": "real", "role": "quantity"} for n in ("V1", "p_i", "u_0", "m_A")]
    line = equation(1, "V_1 + u0", "2*pi*u_m + mA + V_2")
    payload = engine_payload(problem(symbols=names, asked=["V_1"]), [line])
    assert payload["asked"] == ["V1"]
    check = payload["steps"][0]["checks"][0]
    assert (check["lhs"], check["rhs"], check["kind"]) == ("V1 + u_0", "2*pi*u_m + m_A + V_2", "equation")


LENS_TEXT = "An object is 30 cm in front of a convex lens of focal length 20 cm. Find the image distance."
LENS_WORKING = [r"$\frac{1}{v} - \frac{1}{u} = \frac{1}{f}$", "$v = 12$ cm"]


def lens(distance: str, expected: str) -> Translation:
    names = [{"name": n, "meaning": "", "domain": "real", "role": "quantity"} for n in ("u", "v", "f")]
    law = {"kind": "equation", "lhs": "1/v - 1/u", "rhs": "1/f"}
    last = {"kind": "answer", "symbol": "v", "values": ["12*u_cm"]}
    return translation(
        [
            LineModel.model_validate({"index": 1, "written": LENS_WORKING[0], "opinion": "correct", "checks": [law]}),
            LineModel.model_validate(
                {"index": 2, "written": LENS_WORKING[1], "opinion": "incorrect", "checks": [last]}
            ),
        ],
        topic="optics",
        subject="physics",
        problem=problem(
            symbols=names,
            equations=[f"u = {distance}", "f = 20*u_cm", "1/v - 1/u = 1/f"],
            asked=["v"],
            expected=[{"symbol": "v", "values": [expected]}],
        ),
    )


def test_object_distance_with_the_wrong_sign_is_sent_back(join: Join, gemini: FakeGemini) -> None:
    """With u = +30 the equations lead to the student's wrong 12 cm, and the model may well agree with them."""
    wrong, right = lens("30*u_cm", "12*u_cm"), lens("-30*u_cm", "60*u_cm")
    w = start(join("Asha"), gemini, wrong, right, explanation(), problem_text=LENS_TEXT, steps=LENS_WORKING)
    assert "negative distance" in gemini.requests[1][1]
    assert (w["outcome"], w["error_step"], w["verified"]) == ("error", 2, True)


def test_object_distance_that_stays_wrong_is_not_trusted(join: Join, gemini: FakeGemini) -> None:
    wrong = lens("30*u_cm", "12*u_cm")
    w = start(join("Asha"), gemini, wrong, wrong, explanation(), problem_text=LENS_TEXT, steps=LENS_WORKING)
    assert (w["outcome"], w["error_step"], w["verified"]) == ("error", 2, False)


def test_unreliable_reference_falls_back_to_a_labelled_opinion(join: Join, gemini: FakeGemini) -> None:
    broken = translation(problem=problem(expected=[{"symbol": "x", "values": ["99"]}]))
    w = start(join("Asha"), gemini, broken, broken, explanation())
    assert (w["outcome"], w["error_step"], w["verified"]) == ("error", 2, False)
    assert [s["mark"] for s in w["steps"]] == ["unchecked", "wrong", "after_error"]


def test_correcting_a_misread_line_checks_again_from_scratch(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    send(client, w, "hints", level=1)
    fixed = [WORKING[0], "$2x - 5x = 9 + 6$", "$x = -5$"]
    gemini.queue(
        translation([equation(1, "2*x-6", "5*x+9"), equation(2, "2*x-5*x", "9+6"), answer(3, "-5")], fixed),
        explanation(misconception="none"),
    )
    send(client, w, "check", problem_text=PROBLEM, steps=fixed)
    w = client.get(f"/api/worksheets/{w['id']}").json()
    assert (w["status"], w["hints_used"], w["turns"]) == ("solved", 0, [])
    assert client.get("/api/worksheets").json()["patterns"] == []


def test_photo_is_read_then_waits_for_the_student_to_confirm(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    lines = [{"text": WORKING[0], "unsure": False}, {"text": WORKING[1], "unsure": True}]
    gemini.queue(
        Reading.model_validate({"is_math_or_physics": True, "readable": True, "problem_text": PROBLEM, "lines": lines})
    )
    response = client.post("/api/worksheets", files={"problem_image": ("a.png", photo(), "image/png")})
    w = client.get(f"/api/worksheets/{response.json()['id']}").json()
    assert (w["status"], w["problem_text"]) == ("review", PROBLEM)
    assert [s["unsure"] for s in w["steps"]] == [False, True]
    image = client.get(w["problem_image"])
    assert image.headers["content-type"] == "image/jpeg"
    assert join("Nosy").get(w["problem_image"]).status_code == 404


@pytest.mark.parametrize(
    ("readable", "relevant", "code"), [(False, True, "unreadable_photo"), (True, False, "not_a_problem")]
)
def test_unusable_photos_explain_themselves(
    join: Join, gemini: FakeGemini, readable: bool, relevant: bool, code: str
) -> None:
    gemini.queue(Reading(is_math_or_physics=relevant, readable=readable, problem_text="", lines=[]))
    client = join("Asha")
    created = client.post("/api/worksheets", files={"problem_image": ("a.png", photo(), "image/png")}).json()
    w = client.get(f"/api/worksheets/{created['id']}").json()
    assert (w["status"], w["error_code"], w["failed_phase"]) == ("failed", code, "reading")
    assert client.get("/api/worksheets").json()["worksheets"] == []


def test_failure_can_be_retried(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    gemini.queue(GeminiUnavailable("busy"), schema="Translation")
    created = client.post("/api/worksheets", data={"problem_text": PROBLEM, "working_text": WORKING[0]}).json()
    client.post(f"/api/worksheets/{created['id']}/check", json={"problem_text": PROBLEM, "steps": WORKING})
    w = client.get(f"/api/worksheets/{created['id']}").json()
    assert (w["status"], w["error_code"]) == ("failed", "ai_busy")
    gemini.queue(translation(), explanation())
    client.post(f"/api/worksheets/{created['id']}/retry")
    assert client.get(f"/api/worksheets/{created['id']}").json()["status"] == "tutoring"


def test_busy_tutor_during_a_try_does_not_use_one_up(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    gemini.queue(GeminiUnavailable("busy"), schema="AttemptReview")
    response = client.post(f"/api/worksheets/{w['id']}/attempts", json={"text": "I make it 4", "language": "en"})
    assert (response.status_code, response.json()["code"]) == (503, "ai_busy")
    w = client.get(f"/api/worksheets/{w['id']}").json()
    assert (w["attempts"], w["turns"]) == (0, [])


def test_practice_problem_is_only_used_if_the_engine_confirms_it(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    good = translation([answer(1, "-5")], ["$x = -5$"])
    w = start(client, gemini, good, explanation(misconception="none"), steps=["$x = -5$"])
    wrong = PracticeProblem(problem_text="Bad", problem=problem(expected=[{"symbol": "x", "values": ["1"]}]))
    right = PracticeProblem(problem_text="Solve $2(x-3) = 5x + 9$ again", problem=problem())
    gemini.queue(wrong, right)
    p = send(client, w, "practice", language="en")
    assert (p["status"], p["problem_text"], p["parent_id"]) == ("review", right.problem_text, w["id"])
    assert p["steps"] == []


@pytest.mark.parametrize(
    ("data", "files", "status", "code"),
    [
        ({}, None, 422, "problem_missing"),
        ({"problem_text": "x", "class_id": "nope"}, None, 404, "not_found"),
        ({}, {"problem_image": ("a.png", b"not an image", "image/png")}, 422, "bad_image"),
        ({}, {"problem_image": ("a.png", b"0" * (12 * 1024 * 1024 + 1), "image/png")}, 413, "image_too_large"),
    ],
)
def test_bad_submissions_are_rejected(join: Join, data: Any, files: Any, status: int, code: str) -> None:
    response = join("Asha").post("/api/worksheets", data=data, files=files)
    assert (response.status_code, response.json()["code"]) == (status, code)


def test_worksheets_are_private(join: Join, gemini: FakeGemini) -> None:
    w = start(join("Asha"), gemini)
    other = join("Nosy")
    assert other.get(f"/api/worksheets/{w['id']}").status_code == 404
    assert other.post(f"/api/worksheets/{w['id']}/hints", json={"level": 1}).status_code == 404
    assert join("Teach", "teacher").get(f"/api/worksheets/{w['id']}").status_code == 403


def test_photos_are_stripped_of_location_and_shrunk() -> None:
    from app.images import normalise

    source = Image.new("RGB", (4000, 1000), "white")
    exif = Image.Exif()
    exif[0x8825] = {1: "N"}
    exif[0x0112] = 6
    buffer = io.BytesIO()
    source.save(buffer, "JPEG", exif=exif)
    with Image.open(io.BytesIO(normalise(buffer.getvalue()))) as result:
        assert result.size == (500, 2000)
        assert not result.getexif()


def test_the_units_are_read_from_the_problem_and_never_asked_of_the_model() -> None:
    assert units_in("A train moves at 72 km/h for 10 s.") == ["h", "km", "s"]
    assert units_in(r"An object is $30\text{ cm}$ from a lens, $f = 20\,\mathrm{cm}$") == ["cm"]
    assert units_in("2 L of gas, 4 kΩ, 5 μF and g = 10 m/s²") == ["kohm", "litre", "m", "s", "uF"]
    assert units_in("Solve 2x + 3 = 7") == []
    assert "units" not in json.dumps(Translation.model_json_schema()["$defs"]["ProblemModel"]["properties"])
