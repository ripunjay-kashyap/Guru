"""The boards that are written without the model: the right mistake is recognised, and the maths on them is true."""

import random
import re
from typing import Any

import pytest

from app.engine.worker import run_engine
from app.gemini.outputs import CheckSpec, LineModel, ProblemModel
from app.tutor import boards, twins
from app.tutor.analysis import engine_payload

UNKNOWN = [{"name": "x", "meaning": "unknown", "domain": "real", "role": "quantity"}]


def analysed(equation: str, answer: str, *lines: tuple[str, str], wrong: int) -> dict[str, Any]:
    """What `analyse` would have stored for a student's working, with the report from the real engine."""
    problem = ProblemModel.model_validate(
        {
            "symbols": UNKNOWN,
            "equations": [equation],
            "constraints": [],
            "condition": "",
            "asked": ["x"],
            "expected": [{"symbol": "x", "values": [answer]}],
        }
    )
    models = [
        LineModel(index=i, written="", opinion="unsure", checks=[CheckSpec(kind="equation", lhs=a, rhs=b)])
        for i, (a, b) in enumerate(lines, 1)
    ]
    report = run_engine(engine_payload(problem, models))
    assert report["first_error"] == wrong
    return {
        "problem_model": problem.model_dump(),
        "lines": [m.model_dump() for m in models],
        "error_step": wrong,
        "report": report,
    }


def board_for(analysis: dict[str, Any], seed: int = 1) -> dict[str, Any] | None:
    return twins.ready_made(analysis, boards._numeric(analysis["report"]), random.Random(seed))


def rule(analysis: dict[str, Any]) -> str:
    board = board_for(analysis)
    assert board is not None
    return str(board["help"]["rule"]["en"])


@pytest.mark.parametrize(
    ("analysis", "expected"),
    [
        (("x + 5 = 10", "5", ("x", "10 + 5")), r"\+\d\$ on the left becomes \$-\d"),
        (("x + 5 = 10", "5", ("x", "15")), r"\+\d\$ on the left becomes \$-\d"),
        (("2*x - 3 = 9", "6", ("2*x", "9 - 3")), r"-\d\$ on the left becomes \$\+\d"),
        (("2*x - 3 = 9", "6", ("2*x", "6")), r"-\d\$ on the left becomes \$\+\d"),
        (("5*x = 2*x + 12", "4", ("5*x + 2*x", "12")), r"\+\dx\$ on the right becomes \$-\dx"),
        (("3*x = 12", "4", ("x", "12 - 3")), "divides on the other side"),
        (("3*x = 12", "4", ("x", "12 * 3")), "divides on the other side"),
        (("2*(x + 3) = 14", "4", ("2*x + 3", "14")), "multiplies both"),
        (("3*(x - 2) = 9", "5", ("3*x - 2", "9")), "multiplies both"),
    ],
)
def test_recognises_the_common_slips(analysis: Any, expected: str) -> None:
    equation, answer, line = analysis
    assert re.search(expected, rule(analysed(equation, answer, line, wrong=1)))


def test_the_line_before_the_mistake_decides_which_term_crossed() -> None:
    analysis = analysed("2*(x-3) = 5*x + 9", "-5", ("2*x - 6", "5*x + 9"), ("2*x - 5*x", "9 - 6"), ("x", "-1"), wrong=2)
    assert re.search(r"-\d\$ on the left becomes", rule(analysis))
    board = board_for(analysis)
    assert board and re.match(r"\$\dx", board["lines"][0]), (
        "their equation has numbers in front of x, so this one does too"
    )


@pytest.mark.parametrize(
    "analysis",
    [
        ("x + 5 = 10", "5", ("x", "10 - 4")),  # arithmetic, not a sign
        ("x**2 = 9*x - 20", "4", ("x", "7")),
        ("-3*x = 15", "-5", ("x", "5")),
    ],
)
def test_leaves_everything_else_to_the_model(analysis: Any) -> None:
    equation, answer, line = analysis
    assert board_for(analysed(equation, answer, line, wrong=1)) is None


def speed(*lines: tuple[str, str], wrong: int) -> dict[str, Any]:
    problem = ProblemModel.model_validate(
        {
            "symbols": [
                {"name": name, "meaning": name, "domain": "real", "role": "quantity"} for name in ("v", "t", "d")
            ],
            "equations": ["v = 72*u_km/u_h", "t = 10*u_s", "d = v*t"],
            "constraints": [],
            "condition": "",
            "asked": ["d"],
            "expected": [{"symbol": "d", "values": ["200*u_m"]}],
        }
    )
    models = [
        LineModel(index=i, written="", opinion="unsure", checks=[CheckSpec(kind="equation", lhs=a, rhs=b)])
        for i, (a, b) in enumerate(lines, 1)
    ]
    report = run_engine(engine_payload(problem, models))
    assert report["first_error"] == wrong
    return {
        "problem_model": problem.model_dump(),
        "lines": [m.model_dump() for m in models],
        "error_step": wrong,
        "report": report,
    }


@pytest.mark.parametrize("line", [("d", "72*10"), ("v", "72*u_m/u_s"), ("d", "72*u_m/u_s * 10*u_s")])
def test_recognises_a_speed_that_was_never_converted(line: tuple[str, str]) -> None:
    board = board_for(speed(("d", "v*t"), line, wrong=2))
    assert board and board["picture"]["kind"] == "road"
    assert "72" not in str(board), "the numbers are not the student's own"


def test_another_mistake_with_a_speed_is_not_a_conversion() -> None:
    assert board_for(speed(("d", "v/t"), wrong=1)) is None


def _value(latex: str, x: float | None = None) -> float:
    text = latex.replace(r"\;", "").replace(r"\times", "*").replace(r"\div", "/")
    text = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"((\1)/(\2))", text)
    text = re.sub(r"(\d|\))\s*(?=[x(])", r"\1*", text)
    return float(eval(text, {"__builtins__": {}}, {"x": x}))


def _holds(equation: str, x: float) -> bool:
    left, right = equation.replace("$", "").split("=")
    return abs(_value(left, x) - _value(right, x)) < 1e-9


SLIPS = [
    analysed("x + 5 = 10", "5", ("x", "10 + 5"), wrong=1),
    analysed("2*x - 3 = 9", "6", ("2*x", "9 - 3"), wrong=1),
    analysed("2*x + 3 = 9", "3", ("2*x", "9 + 3"), wrong=1),
    analysed("x - 3 = 9", "12", ("x", "9 - 3"), wrong=1),
    analysed("5*x = 2*x + 12", "4", ("5*x + 2*x", "12"), wrong=1),
    analysed("3*x = 12", "4", ("x", "12 - 3"), wrong=1),
    analysed("2*(x + 3) = 14", "4", ("2*x + 3", "14"), wrong=1),
    analysed("3*(x - 2) = 9", "5", ("3*x - 2", "9"), wrong=1),
]


@pytest.mark.parametrize("analysis", SLIPS, ids=lambda a: a["problem_model"]["equations"][0])
def test_every_equation_board_is_true_and_never_repeats_the_students_answer(analysis: dict[str, Any]) -> None:
    own = boards._numeric(analysis["report"])[0]
    for seed in range(150):
        board = board_for(analysis, seed)
        assert board is not None
        solutions = []
        for part in (board, board["second"]):
            equation, gap = part["lines"][-1], part["gap"]
            x = next(n for n in range(1, 60) if _holds(equation, n))
            solutions.append(x)
            fits = [_holds(gap["shown"].replace(r"\square", c["value"]), x) for c in gap["choices"]]
            assert fits == [i == gap["right"] for i in range(3)], (equation, gap)
            assert _holds(f"${equation.strip('$')}$", x)
        assert own not in solutions
        assert solutions[0] != solutions[1]
        assert _holds(board["help"]["step"], solutions[0])
        tilts = [state["tilt"] for state in board["picture"]["after"]]
        assert board["picture"]["start"]["tilt"] == 0
        assert [tilt == 0 for tilt in tilts] == [i == board["gap"]["right"] for i in range(3)]
        assert board["pending"] == []


def test_every_speed_board_is_true() -> None:
    analysis = speed(("d", "v*t"), ("d", "72*10"), wrong=2)
    for seed in range(150):
        board = board_for(analysis, seed)
        assert board is not None
        kmh, seconds = map(int, re.findall(r"\d+", board["problem_text"]["en"]))
        picture, gap = board["picture"], board["gap"]
        assert picture["goal"] != 200
        for i, choice in enumerate(gap["choices"]):
            assert picture["after"][i]["reach"] == pytest.approx(float(choice["value"]) * seconds)
            assert (i == gap["right"]) == (float(choice["value"]) == kmh / 3.6)
        assert picture["after"][gap["right"]]["reach"] == picture["goal"]


@pytest.mark.parametrize("analysis", SLIPS[:1])
def test_hindi_is_in_devanagari_everywhere(analysis: dict[str, Any]) -> None:
    board = board_for(analysis)
    assert board is not None

    def texts(node: Any) -> list[str]:
        if isinstance(node, dict):
            return [node["hi"]] if "hi" in node else [t for value in node.values() for t in texts(value)]
        return [t for value in node for t in texts(value)] if isinstance(node, list) else []

    assert all(re.search(r"[ऀ-ॿ]", text) for text in texts(board))


QUADRATIC = ["0", "5"]


def lost_root(*lines: tuple[str, str], wrong: int, equation: str = "x**2 = 5*x", roots: Any = QUADRATIC) -> Any:
    problem = ProblemModel.model_validate(
        {
            "symbols": UNKNOWN,
            "equations": [equation],
            "constraints": [],
            "condition": "",
            "asked": ["x"],
            "expected": [{"symbol": "x", "values": roots}],
        }
    )
    models = [
        LineModel(index=i, written="", opinion="unsure", checks=[CheckSpec(kind="equation", lhs=a, rhs=b)])
        for i, (a, b) in enumerate(lines, 1)
    ]
    models[-1].checks = [CheckSpec(kind="answer", symbol="x", values=[lines[-1][1]])]
    report = run_engine(engine_payload(problem, models))
    assert report["first_error"] == wrong
    return {
        "problem_model": problem.model_dump(),
        "lines": [m.model_dump() for m in models],
        "error_step": wrong,
        "report": report,
    }


def test_recognises_a_root_lost_by_dividing_by_x() -> None:
    board = board_for(lost_root(("x**2", "5*x"), ("x", "5"), wrong=2))
    assert board and board["picture"] is None
    assert "never divide" in board["help"]["rule"]["en"]
    assert "5" not in board["problem_text"]["en"]


def test_a_different_missing_root_is_left_to_the_model() -> None:
    assert board_for(lost_root(("x**2", "9"), ("x", "3"), wrong=2, equation="x**2 = 9", roots=["3", "-3"])) is None
    assert board_for(lost_root(("x**2", "5*x"), ("x", "0"), wrong=2)) is None


@pytest.mark.parametrize("seed", range(40))
def test_the_lost_root_board_is_true(seed: int) -> None:
    board = twins._lost_zero(random.Random(seed), [5.0])
    root = int(board["lines"][1].split("- ")[1].split(")")[0])
    fits = [c["value"] for c in board["gap"]["choices"] if int(c["value"]) * (int(c["value"]) - root) == 0]
    assert fits == ["0"] == [board["gap"]["choices"][board["gap"]["right"]]["value"]]
    found = re.match(r"\$(\d+)x\^2 - (\d+)x = 0\$", board["second"]["lines"][0])
    assert found
    b, bc = int(found[1]), int(found[2])
    gap = board["second"]["gap"]
    assert [c["value"] for c in gap["choices"] if b * int(c["value"]) == bc] == [gap["choices"][gap["right"]]["value"]]
    assert len({c["value"] for c in gap["choices"]}) == 3
