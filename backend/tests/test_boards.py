"""The whiteboard through the HTTP API, with the real engine and scripted model output."""

import json
from typing import Any

import pytest

from app.gemini.client import GeminiUnavailable
from app.gemini.outputs import (
    BrokenLine,
    Choice,
    Gap,
    LineModel,
    ReasonReview,
    RedPen,
    SecondGap,
    SmallQuestion,
    Twin,
    TwinHelp,
)
from app.tutor import boards
from tests.conftest import FakeGemini
from tests.factories import PROBLEM, WORKING, answer, both, explanation, problem, translation
from tests.test_worksheets import Join, send, start

RIGHT = ["$2x - 6 = 5x + 9$", "$2x - 5x = 9 + 6$", "$-3x = 15$", "$x = -5$"]


def line(index: int, written: str, lhs: str, rhs: str) -> LineModel:
    return LineModel.model_validate(
        {
            "index": index,
            "written": written,
            "opinion": "unsure",
            "checks": [{"kind": "equation", "lhs": lhs, "rhs": rhs}],
        }
    )


def right_working() -> Any:
    final = answer(1, "-5")
    final.index = 4
    return translation(
        [line(1, "", "2*x-6", "5*x+9"), line(2, "", "2*x-5*x", "9+6"), line(3, "", "-3*x", "15"), final], RIGHT
    )


def broken(index: int, written: str, lhs: str, rhs: str) -> BrokenLine:
    return BrokenLine(index=index, line=line(index, written, lhs, rhs), why=both(f"reason {index}"))


SIGN = broken(2, "$2x - 5x = 9 - 6$", "2*x-5*x", "9-6")
BRACKET = broken(1, "$2x - 3 = 5x + 9$", "2*x-3", "5*x+9")
HARMLESS = broken(3, "$3x = -15$", "3*x", "-15")


def red_pen(join: Join, gemini: FakeGemini, *breaks: BrokenLine) -> tuple[Any, dict[str, Any]]:
    client = join("Asha")
    gemini.queue(RedPen(lines=[], breaks=list(breaks or (SIGN, BRACKET))))
    return client, start(client, gemini, right_working(), explanation(misconception="none"), steps=RIGHT)


def understood(yes: bool) -> ReasonReview:
    return ReasonReview(understood=yes, reply="Well put." if yes else "What happens to the sign?")


# ---- the red pen -------------------------------------------------------------------------------------------------------


def test_a_right_answer_comes_back_with_one_line_broken(join: Join, gemini: FakeGemini) -> None:
    _, w = red_pen(join, gemini)
    board = w["board"]
    assert (w["status"], board["kind"], board["status"], board["at"]) == ("solved", "redpen", "ready", "find")
    assert [text == right for text, right in zip(board["lines"], RIGHT, strict=True)] == [True, False, True, True]


def test_where_the_broken_line_is_stays_on_the_server(join: Join, gemini: FakeGemini) -> None:
    client, w = red_pen(join, gemini)
    assert (w["board"]["found"], w["board"]["original"], w["board"]["why"]) == (None, None, None)
    assert "reason 2" not in json.dumps(w)
    w = send(client, w, "board/line", line=3)
    assert (w["board"]["ticked"], w["board"]["found"], w["board"]["at"]) == ([3], None, "find")


def test_finding_the_line_and_saying_why_passes(join: Join, gemini: FakeGemini) -> None:
    client, w = red_pen(join, gemini)
    w = send(client, w, "board/line", line=2)
    assert (w["board"]["at"], w["board"]["found"], w["board"]["why"]) == ("explain", 2, None)
    assert w["board"]["passed"] is False
    gemini.queue(understood(False), understood(True))
    w = send(client, w, "board/reason", text="it should be 9 + 6", language="en")
    assert (w["board"]["at"], w["board"]["tries_left"]) == ("explain", 2)
    w = send(client, w, "board/reason", text="-6 becomes +6 on the other side", language="en")
    assert (w["board"]["at"], w["board"]["passed"], w["board"]["original"]) == ("done", True, RIGHT[1])
    assert w["board"]["why"]["en"] == "reason 2"


def test_after_three_reasons_it_is_explained_and_another_line_can_be_tried(join: Join, gemini: FakeGemini) -> None:
    client, w = red_pen(join, gemini)
    w = send(client, w, "board/line", line=2)
    gemini.queue(*[understood(False)] * 3)
    for _ in range(3):
        w = send(client, w, "board/reason", text="because", language="en")
    assert (w["board"]["at"], w["board"]["another"], w["board"]["passed"]) == ("shown", True, False)
    w = send(client, w, "board/another")
    assert (w["board"]["at"], w["board"]["lines"][0], w["board"]["lines"][1]) == (
        "find",
        BRACKET.line.written,
        RIGHT[1],
    )
    assert (w["board"]["ticked"], w["board"]["tries"]) == ([], [])


def test_moves_out_of_turn_are_refused(join: Join, gemini: FakeGemini) -> None:
    client, w = red_pen(join, gemini)
    base = f"/api/worksheets/{w['id']}/board"
    assert client.post(f"{base}/reason", json={"text": "why", "language": "en"}).status_code == 409
    assert client.post(f"{base}/another").status_code == 409
    assert client.post(f"{base}/choice", json={"part": "gap", "choice": 0}).status_code == 409
    assert client.post(f"{base}/line", json={"line": 9}).status_code == 422
    send(client, w, "board/line", line=2)
    assert client.post(f"{base}/line", json={"line": 2}).status_code == 409


def test_nobody_else_can_touch_a_board(join: Join, gemini: FakeGemini) -> None:
    _, w = red_pen(join, gemini)
    other = join("Ravi")
    assert other.post(f"/api/worksheets/{w['id']}/board/line", json={"line": 2}).status_code == 404


def test_a_busy_tutor_keeps_the_round_open(join: Join, gemini: FakeGemini) -> None:
    client, w = red_pen(join, gemini)
    w = send(client, w, "board/line", line=2)
    gemini.queue(GeminiUnavailable("busy"), schema="ReasonReview")
    path = f"/api/worksheets/{w['id']}/board/reason"
    assert client.post(path, json={"text": "the sign", "language": "en"}).status_code == 503
    w = client.get(f"/api/worksheets/{w['id']}").json()
    assert (w["board"]["at"], w["board"]["tries"]) == ("explain", [])


def test_a_change_that_is_still_true_is_not_used(join: Join, gemini: FakeGemini) -> None:
    _, w = red_pen(join, gemini, HARMLESS, SIGN)
    assert w["board"]["lines"][2] == RIGHT[2]
    assert w["board"]["lines"][1] == SIGN.line.written


def test_a_sign_convention_does_not_spoil_the_round(join: Join, gemini: FakeGemini) -> None:
    """`v^2 = u^2 + 2as` with g taken as positive is only forgiven beside a right answer, so it must not count here."""
    names = ("u", "v", "g", "h", "a", "s")
    ball = problem(
        symbols=[
            {"name": n, "meaning": n, "domain": "positive" if n in "gh" else "real", "role": "quantity"} for n in names
        ],
        equations=["u = 20*u_m/u_s", "v = 0*u_m/u_s", "g = 10*u_m/u_s**2", "a = g", "s = h", "v**2 = u**2 - 2*g*h"],
        asked=["h"],
        expected=[{"symbol": "h", "values": ["20*u_m"]}],
    )
    texts = ["$v^2 = u^2 + 2as$", "$0 = 20^2 - 2(10)h$", "$20h = 400$", "$h = 20$ m"]
    final = answer(1, "20*u_m")
    final.index, final.checks[0].symbol = 4, "h"
    lines = [line(1, "", "v**2", "u**2 + 2*a*s"), line(2, "", "0", "20**2 - 2*10*h"), line(3, "", "20*h", "400"), final]
    gravity = broken(2, "$0 = 20^2 + 2(10)h$", "0", "20**2 + 2*10*h")
    half = broken(3, "$10h = 400$", "10*h", "400")
    gemini.queue(RedPen(lines=[], breaks=[gravity, half]))
    w = start(
        join("Asha"), gemini, translation(lines, texts, problem=ball), explanation(misconception="none"), steps=texts
    )
    assert (w["status"], w["board"]["kind"]) == ("solved", "redpen")
    assert w["board"]["lines"][1] == gravity.line.written


def test_a_wrong_sign_counts_even_where_marking_would_excuse_it(join: Join, gemini: FakeGemini) -> None:
    ball = problem(
        symbols=[{"name": n, "meaning": n, "domain": "real", "role": "quantity"} for n in "uvgh"],
        equations=["u = 20*u_m/u_s", "v = 0*u_m/u_s", "g = 10*u_m/u_s**2", "v**2 = u**2 - 2*g*h"],
        asked=["h"],
        expected=[{"symbol": "h", "values": ["20*u_m"]}],
    )
    texts = ["$0 = 20^2 - 2(10)h$", "$20h = 400$", "$h = 20$ m"]
    final = answer(1, "20*u_m")
    final.index, final.checks[0].symbol = 3, "h"
    lines = [line(1, "", "0", "20**2 - 2*10*h"), line(2, "", "20*h", "400"), final]
    gravity = broken(1, "1. $0 = 20^2 + 2(10)h$", "0", "20**2 + 2*10*h")
    last = broken(3, "$h = 40$ m", "h", "40*u_m")
    gemini.queue(RedPen(lines=[], breaks=[last, gravity]))
    w = start(
        join("Asha"), gemini, translation(lines, texts, problem=ball), explanation(misconception="none"), steps=texts
    )
    assert w["board"]["lines"] == ["$0 = 20^2 + 2(10)h$", *texts[1:]], "and the last line is only a spare"


def test_without_a_sound_change_there_is_no_board(join: Join, gemini: FakeGemini) -> None:
    gemini.queue(*[RedPen(lines=[], breaks=[HARMLESS, HARMLESS])] * boards.DRAFTS)
    client = join("Asha")
    w = start(client, gemini, right_working(), explanation(misconception="none"), steps=RIGHT)
    assert (w["status"], w["board"]) == ("solved", None)


def test_a_bare_answer_is_written_out_before_a_line_is_broken(join: Join, gemini: FakeGemini) -> None:
    final = answer(1, "-5")
    full = right_working().lines
    for item, text in zip(full, RIGHT, strict=True):
        item.written = text
    gemini.queue(RedPen(lines=full, breaks=[SIGN, BRACKET]))
    client = join("Asha")
    w = start(
        client,
        gemini,
        translation([final], ["$x = -5$"]),
        explanation(misconception="none"),
        steps=["$x = -5$"],
    )
    assert len(w["board"]["lines"]) == 4
    assert "too short" in next(text for schema, text in gemini.requests if schema == "RedPen")


# ---- the similar problem -------------------------------------------------------------------------------------------------


def choose(client: Any, w: dict[str, Any], part: str, choice: int | None) -> dict[str, Any]:
    return send(client, w, "board/choice", part=part, choice=choice)


def places(w: dict[str, Any], part: str = "gap") -> tuple[int, list[int]]:
    """The right choice and the wrong ones, worked out from the equation on the board the way a student would."""
    board = w["board"] if part == "gap" else w["board"]["second"]
    sign = "-" if "+" in board["lines"][0] else "+"
    right = next(i for i, c in enumerate(board["gap"]["choices"]) if c["value"] == sign)
    return right, [i for i in range(3) if i != right]


def test_a_sign_slip_gets_a_board_at_once_and_without_the_model(join: Join, gemini: FakeGemini) -> None:
    w = start(join("Asha"), gemini)
    board = w["board"]
    assert (board["kind"], board["status"], board["at"], board["writing"]) == ("twin", "ready", "gap", False)
    assert "Twin" not in [schema for schema, _ in gemini.requests]
    assert board["picture"]["kind"] == "scale"


def test_the_board_gives_nothing_away_before_a_choice(join: Join, gemini: FakeGemini) -> None:
    board = start(join("Asha"), gemini)["board"]
    assert (board["question"], board["step"], board["rule"], board["second"]) == (None, None, None, None)
    assert all(c["right"] is None and c["says"] is None and c["after"] is None for c in board["gap"]["choices"])
    assert "after" not in board["picture"]


def test_right_first_time_goes_straight_back_to_their_own_line(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    right, _ = places(w)
    w = choose(client, w, "gap", right)
    board = w["board"]
    assert (board["at"], board["helps"], board["passed"], w["hints_used"]) == ("own", 0, True, 0)
    assert board["gap"]["choices"][right]["after"]["tilt"] == 0
    assert board["rule"] and board["question"] is None
    assert w["can_reveal"] is False


def test_the_ladder_opens_one_rung_at_a_time(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    right, wrong = places(w)
    w = choose(client, w, "gap", wrong[0])
    assert (w["board"]["at"], w["board"]["helps"], w["hints_used"]) == ("question", 1, 1)
    assert w["board"]["gap"]["choices"][wrong[0]]["after"]["tilt"] != 0
    assert w["board"]["gap"]["choices"][right]["right"] is None
    assert w["board"]["question"]["best"] is None and w["board"]["step"] is None

    w = choose(client, w, "question", None)
    assert (w["board"]["at"], w["board"]["helps"]) == ("gap", 2)
    assert w["board"]["step"] and w["board"]["rule"] is None

    w = choose(client, w, "gap", wrong[1])
    assert (w["board"]["at"], w["board"]["helps"]) == ("second", 3)
    assert w["board"]["rule"] and w["board"]["gap"]["choices"][right]["right"] is True
    assert w["can_reveal"] is False

    right, _ = places(w, "second")
    w = choose(client, w, "second", right)
    assert (w["board"]["at"], w["board"]["passed"], w["hints_used"]) == ("own", True, 3)


def test_help_used_on_the_board_counts_towards_the_solution(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    for part in ("gap", "question", "gap", "second"):
        assert w["can_reveal"] is False
        w = choose(client, w, part, None)
    assert (w["board"]["at"], w["hints_used"], w["can_reveal"]) == ("own", 4, True)


def test_more_help_is_there_after_going_back_to_their_own_line(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    w = choose(client, w, "gap", places(w)[0])
    seen = []
    for _ in range(2):
        w = send(client, w, "board/help")
        seen.append((w["board"]["helps"], w["board"]["question"] is not None, w["board"]["step"] is not None))
    assert seen == [(1, True, False), (2, True, True)]
    w = send(client, w, "board/help")
    assert (w["board"]["at"], w["hints_used"], w["can_reveal"]) == ("second", 4, True)


def test_the_students_answer_is_never_on_the_board(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    for part in ("gap", "question", "gap", "second"):
        w = choose(client, w, part, None)
    assert "x = -5" not in json.dumps(w["board"]).replace("  ", " ")


def test_checking_again_makes_a_new_board(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    w = start(client, gemini)
    w = choose(client, w, "gap", None)
    gemini.queue(translation(), explanation())
    send(client, w, "check", problem_text=PROBLEM, steps=WORKING)
    w = client.get(f"/api/worksheets/{w['id']}").json()
    assert (w["board"]["at"], w["board"]["helps"], w["hints_used"]) == ("gap", 0, 0)


# ---- similar problems written by the model ---------------------------------------------------------------------------------


def quadratic(root_a: int, root_b: int) -> Any:
    return problem(
        equations=[f"x**2 - {root_a + root_b}*x + {root_a * root_b} = 0"],
        expected=[{"symbol": "x", "values": [str(root_a), str(root_b)]}],
    )


def gap(shown: str, claim: str, *choices: tuple[str, str]) -> Gap:
    return Gap(
        shown=shown,
        claim=claim,
        choices=[Choice(value=value, engine=engine, says=both(f"says {value}")) for value, engine in choices],
    )


def twin(**changes: Any) -> Twin:
    content: dict[str, Any] = {
        "problem_text": both("Solve $x^2 - 5x + 6 = 0$"),
        "problem": quadratic(2, 3),
        "lines": [line(1, "$x^2 - 5x + 6 = 0$", "x**2 - 5*x + 6", "0")],
        "gap": gap(r"(x - 2)(x - \square) = 0", "(x - 2)*(x - BLANK) = 0", ("3", "3"), ("5", "5"), ("6", "6")),
        **changes,
    }
    return Twin.model_validate(content)


def twin_help() -> TwinHelp:
    return TwinHelp(
        question=SmallQuestion(ask=both("Which two numbers?"), options=[both("a"), both("b"), both("c")], best=1),
        step=line(1, "$x^2 - 2x - 3x + 6 = 0$", "x**2 - 2*x - 3*x + 6", "0"),
        step_why=both("split"),
        rule=both("the rule"),
    )


def second() -> SecondGap:
    return SecondGap(
        problem_text=both("again"),
        problem=quadratic(4, 6),
        lines=[line(1, "$x^2 - 10x + 24 = 0$", "x**2 - 10*x + 24", "0")],
        gap=gap(r"(x - 4)(x - \square) = 0", "(x - 4)*(x - BLANK) = 0", ("6", "6"), ("10", "10"), ("24", "24")),
    )


def unfinished(join: Join, gemini: FakeGemini, *outputs: Any) -> tuple[Any, dict[str, Any]]:
    gemini.queue(*outputs)
    client = join("Asha")
    steps = ["$x^2 - 8x + 7 = 0$"]
    half = translation(
        [line(1, steps[0], "x**2 - 8*x + 7", "0")], steps, problem=quadratic(1, 7), reaches_final_answer=False
    )
    return client, start(client, gemini, half, explanation(misconception="none"), steps=steps)


def test_a_model_written_problem_is_used_once_sympy_agrees(join: Join, gemini: FakeGemini) -> None:
    client, w = unfinished(join, gemini, twin(), twin_help(), second())
    board = w["board"]
    assert (w["outcome"], board["at"], board["picture"], board["writing"]) == ("unfinished", "gap", None, False)
    values = [c["value"] for c in board["gap"]["choices"]]
    w = choose(client, w, "gap", values.index("5"))
    w = choose(client, w, "question", 1)
    w = choose(client, w, "gap", values.index("3"))
    assert w["board"]["at"] == "second"
    assert w["board"]["second"]["lines"] == ["$x^2 - 10x + 24 = 0$"]


@pytest.mark.parametrize(
    "bad",
    [
        twin(gap=gap(r"(x - \square) = 0", "x - BLANK = 0", ("2", "2"), ("3", "3"), ("6", "6"))),  # two are true
        twin(gap=gap(r"(x - 2)(x - \square) = 0", "(x-2)*(x-BLANK) = 0", ("3", "3"), ("3", "3"), ("6", "6"))),
        twin(gap=gap("(x - 2)(x - 3) = 0", "(x-2)*(x-3) = 0", ("3", "3"), ("5", "5"), ("6", "6"))),  # no gap
        twin(problem=quadratic(2, 4)),  # the line on the board does not belong to the problem
        twin(
            problem=quadratic(7, 3),  # shares the 7 with the student's own answer
            lines=[line(1, "$x^2 - 10x + 21 = 0$", "x**2 - 10*x + 21", "0")],
            gap=gap(r"(x - 7)(x - \square) = 0", "(x-7)*(x-BLANK) = 0", ("3", "3"), ("5", "5"), ("6", "6")),
        ),
    ],
)
def test_unsound_problems_are_thrown_away(join: Join, gemini: FakeGemini, bad: Twin) -> None:
    _, w = unfinished(join, gemini, bad, bad, bad, bad, bad, bad)
    assert w["board"] is None
    assert w["status"] == "tutoring"


def test_a_sloppy_sign_is_read_the_way_it_is_shown(join: Join, gemini: FakeGemini) -> None:
    sloppy = gap(r"x^2 \square 5x = -6", "x**2 \; BLANK 5*x = -6", ("-", "+"), ("+", "+"), (r"\times", "x"))
    client, w = unfinished(join, gemini, twin(gap=sloppy), twin_help(), second())
    values = [c["value"] for c in w["board"]["gap"]["choices"]]
    assert sorted(values) == ["+", "-", r"\times"]
    assert choose(client, w, "gap", values.index("-"))["board"]["at"] == "own"


def test_the_board_works_without_the_extra_help(join: Join, gemini: FakeGemini) -> None:
    client, w = unfinished(join, gemini, twin())
    values = [c["value"] for c in w["board"]["gap"]["choices"]]
    w = choose(client, w, "gap", values.index("5"))
    assert w["board"]["at"] == "gap"
    w = choose(client, w, "gap", values.index("6"))
    assert (w["board"]["at"], w["hints_used"], w["can_reveal"]) == ("own", 4, True)


def test_unverified_working_keeps_the_ordinary_hints(join: Join, gemini: FakeGemini) -> None:
    proof = problem(equations=[], asked=[], expected=[])
    words = [LineModel(index=1, written="so it is true", checks=[], opinion="incorrect")]
    w = start(
        join("Asha"),
        gemini,
        translation(words, ["so it is true"], problem=proof),
        explanation(),
        steps=["so it is true"],
    )
    assert (w["outcome"], w["verified"], w["board"]) == ("error", False, None)


def test_stuck_student_without_equations_still_gets_a_twin_when_problem_is_solved(
    join: Join, gemini: FakeGemini
) -> None:
    linear = problem(equations=["4*x + 7 = 2*x + 15"], asked=[], expected=[])
    stuck = [LineModel(index=1, written="teach me", checks=[], opinion="incorrect")]
    w = start(
        join("Asha"),
        gemini,
        translation(stuck, ["teach me"], problem=linear),
        explanation(),
        steps=["teach me"],
    )
    assert (w["outcome"], w["verified"], w["board"]["kind"], w["board"]["status"]) == ("error", False, "twin", "ready")
    assert w["board"]["picture"]["kind"] == "scale"


# ---- marks first, words after ------------------------------------------------------------------------------------------


def test_the_marks_stand_when_the_explanation_fails(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    gemini.queue(GeminiUnavailable("busy"), schema="Explanation")
    w = start(client, gemini, translation())
    assert (w["status"], w["stage"], w["error_code"], w["error_step"]) == ("tutoring", None, "ai_busy", 2)
    assert (w["headline"], w["why"]) == (None, None)
    assert w["board"]["status"] == "ready"

    gemini.queue(explanation())
    send(client, w, "retry")
    w = client.get(f"/api/worksheets/{w['id']}").json()
    assert w["headline"]["en"] == "A term kept its sign"
    assert w["misconception"]["slug"] == "sign_moving_terms"
    assert client.post(f"/api/worksheets/{w['id']}/retry").status_code == 409


def test_hints_can_be_read_before_the_explanation_is_there(join: Join, gemini: FakeGemini) -> None:
    client = join("Asha")
    gemini.queue(GeminiUnavailable("busy"), schema="Explanation")
    w = start(client, gemini, translation())
    w = send(client, w, "hints", level=1)
    assert w["turns"][0]["text"]["en"].startswith("Read the marked line")
