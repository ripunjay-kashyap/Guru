"""Model outputs for one worked example: 2(x - 3) = 5x + 9 with a sign error in line 2. The answer is x = -5."""

from typing import Any

from app.gemini.outputs import (
    AttemptReview,
    Bilingual,
    CheckSpec,
    Explanation,
    LineModel,
    ProblemModel,
    Translation,
    WorkedSolution,
)

PROBLEM = "Solve $2(x-3) = 5x + 9$"
WORKING = ["$2x - 6 = 5x + 9$", "$2x - 5x = 9 - 6$", "$x = -1$"]


def both(text: str) -> Bilingual:
    return Bilingual(en=text, hi=f"हिंदी {text}")


def problem(**changes: Any) -> ProblemModel:
    return ProblemModel.model_validate(
        {
            "symbols": [{"name": "x", "meaning": "unknown", "domain": "real", "role": "quantity"}],
            "equations": ["2*(x-3) = 5*x + 9"],
            "constraints": [],
            "condition": "",
            "asked": ["x"],
            "expected": [{"symbol": "x", "values": ["-5"]}],
            **changes,
        }
    )


def equation(index: int, lhs: str, rhs: str, opinion: str = "correct") -> LineModel:
    return LineModel.model_validate(
        {
            "index": index,
            "written": WORKING[index - 1],
            "opinion": opinion,
            "checks": [{"kind": "equation", "lhs": lhs, "rhs": rhs}],
        }
    )


def answer(index: int, *values: str, opinion: str = "correct") -> LineModel:
    check = CheckSpec(kind="answer", symbol="x", values=list(values))
    return LineModel.model_validate(
        {"index": index, "written": WORKING[index - 1], "opinion": opinion, "checks": [check]}
    )


def translation(lines: list[LineModel] | None = None, steps: list[str] | None = None, **changes: Any) -> Translation:
    """`steps` is the working that the lines quote, when it is not the standard example."""
    for line, step in zip(lines or [], steps or [], strict=False):
        line.written = step
    default = [
        equation(1, "2*x-6", "5*x+9"),
        equation(2, "2*x-5*x", "9-6", "incorrect"),
        answer(3, "-1", opinion="incorrect"),
    ]
    return Translation.model_validate(
        {
            "own_solution": "x = -5",
            "subject": "math",
            "topic": "linear_equations",
            "problem": problem(),
            "lines": default if lines is None else lines,
            "reaches_final_answer": True,
            **changes,
        }
    )


def explanation(**changes: Any) -> Explanation:
    return Explanation.model_validate(
        {
            "headline": both("A term kept its sign"),
            "why": both("Moving a term across the equals sign changes its sign."),
            "hints": [both(f"hint {word}") for word in ("one", "two", "three", "four")],
            "misconception": "sign_moving_terms",
            "teacher_summary": both("Moved -6 across without changing its sign."),
            **changes,
        }
    )


def review(lines: list[LineModel], final: bool = False, **changes: Any) -> AttemptReview:
    return AttemptReview.model_validate(
        {
            "is_attempt": True,
            "lines": lines,
            "gives_final_answer": final,
            "reply_if_final_correct": "Well done.",
            "reply_if_step_correct": "Right. What comes next?",
            "reply_if_wrong": "Not yet. What happens to the sign?",
            **changes,
        }
    )


def solution() -> WorkedSolution:
    return WorkedSolution.model_validate(
        {"steps": [{"text": both("Collect terms: $-3x = 15$, so $x = -5$.")}], "takeaway": both("Flip the sign.")}
    )
