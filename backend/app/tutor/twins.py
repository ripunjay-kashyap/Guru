"""Similar problems for the steps that students trip over most, written without the language model.

Moving a term, dividing by a coefficient, opening a bracket and turning km/h into m/s always go the same way, so these
boards are there the moment SymPy has found the mistake, and their pictures fit the numbers exactly. Every other step
gets a problem written by the model, see `boards`.
"""

import ast
import random
import re
from collections.abc import Callable, Iterator
from typing import Any

from app.engine.worker import EngineUnavailable, run_engine
from app.gemini.outputs import CheckSpec, LineModel, ProblemModel
from app.tutor import pictures
from app.tutor.analysis import engine_payload

Text = dict[str, str]
Content = dict[str, Any]
Parts = list[tuple[ast.expr, int]]


def ready_made(analysis: dict[str, Any], own_answers: list[float], rng: random.Random | None = None) -> Content | None:
    """A complete board if the first wrong line shows one of the common mistakes, otherwise None."""
    rng = rng or random.Random()  # noqa: S311 - picks numbers for a school problem
    problem = ProblemModel.model_validate(analysis["problem_model"])
    lines = [LineModel.model_validate(line) for line in analysis["lines"]]
    wrong = next((line for line in lines if line.index == analysis["error_step"]), None)
    if wrong is None:
        return None
    if kmh := _unconverted_speed(problem, lines, wrong):
        return _speed(rng, kmh, own_answers)
    if _divided_by_unknown(problem, wrong, analysis["report"]):
        return _lost_zero(rng, own_answers)
    if len(problem.asked) != 1 or len(own_answers) != 1:
        return None
    symbol = problem.asked[0]
    try:
        before = _equation_before(problem, lines, wrong.index, symbol)
        claim = _equation_in(wrong, symbol)
        if before and claim:
            make = _slip(before, claim, symbol, own_answers[0])
        elif before and not claim and not analysis["verified"]:
            make = _start_linear(before, symbol)
        else:
            make = None
    except (ValueError, SyntaxError, ZeroDivisionError):
        return None  # not a simple equation, so not one of these mistakes
    return make(rng, own_answers[0]) if make else None


# ---- recognising the mistake ---------------------------------------------------------------------------------------


def _unconverted_speed(problem: ProblemModel, lines: list[LineModel], wrong: LineModel) -> float | None:
    """`72` written where 72 km/h should have become 20 m/s. Putting the unit back has to make the line true."""
    for equation in problem.equations:
        given = re.search(r"=\s*(\d+(?:\.\d+)?)\s*\*\s*u_km\s*/\s*u_h\b", equation)
        if not given:
            continue
        number = given[1]
        bare = rf"(?<![\w.]){re.escape(number)}(?![\w.])(?!\s*\*\s*u_km)(?:\s*\*\s*u_m\s*/\s*u_s\b)?"
        turned = wrong.model_copy(deep=True)
        changed = 0
        for check in turned.checks:
            for side in ("lhs", "rhs"):
                text, count = re.subn(bare, f"({number}*u_km/u_h)", getattr(check, side))
                setattr(check, side, text)
                changed += count
            if check.kind == "answer":
                fixed = [re.subn(bare, f"({number}*u_km/u_h)", value) for value in check.values]
                check.values = [text for text, _ in fixed]
                changed += sum(count for _, count in fixed)
        if not changed:
            continue
        try:
            report = run_engine(engine_payload(problem, [turned]))
        except EngineUnavailable:
            return None
        if report["steps"][0]["verdict"] == "pass":
            return float(number)
    return None


def _divided_by_unknown(problem: ProblemModel, wrong: LineModel, report: dict[str, Any]) -> bool:
    """`x = 5` from `x^2 = 5x`: everything is found except the 0 that dividing by x threw away."""
    step = next(step for step in report["steps"] if step["index"] == wrong.index)
    if len(problem.asked) != 1 or not any(c["code"] in ("missing_solution", "lost_solution") for c in step["checks"]):
        return False
    answers = report["reference"]["answers"]
    values = [float(value) for value in answers[0]["numeric"]] if len(answers) == 1 else []
    return len(values) == 2 and 0 in values and not _solved_by_zero(wrong, problem.asked[0])


def _solved_by_zero(line: LineModel, symbol: str) -> bool:
    for check in line.checks:
        sides = [check.lhs, check.rhs] if check.kind == "equation" else [symbol, *check.values]
        try:
            left, *rest = [_evaluate(side, {symbol: 0.0}) for side in sides]
        except (ValueError, SyntaxError, ZeroDivisionError):
            return True  # cannot tell, so leave it to the model
        if any(abs(left - value) < 1e-9 for value in rest):
            return True
    return False


def _evaluate(text: str, values: dict[str, float]) -> float:
    return sum(sign * pictures.evaluate(part, values) for part, sign in pictures.parts_of(text))


def _equation_in(line: LineModel, symbol: str) -> tuple[str, str] | None:
    if len(line.checks) != 1:
        return None
    check: CheckSpec = line.checks[0]
    if check.kind == "equation":
        return check.lhs, check.rhs
    if check.kind == "answer" and check.symbol == symbol and len(check.values) == 1:
        return symbol, check.values[0]
    return None


def _equation_before(problem: ProblemModel, lines: list[LineModel], index: int, symbol: str) -> tuple[str, str] | None:
    """What the wrong line was made from: the line before it, or the equation in the question."""
    for line in reversed([line for line in lines if line.index < index]):
        if found := _equation_in(line, symbol):
            return found
    for equation in problem.equations:
        left, sign, right = equation.partition("=")
        if sign and re.search(rf"\b{re.escape(symbol)}\b", equation):
            return left.strip(), right.strip()
    return None


def _slip(
    before: tuple[str, str], claim: tuple[str, str], symbol: str, value: float
) -> Callable[[random.Random, float], Content] | None:
    """Which of the common slips turns the line before into the wrong one."""
    at = {symbol: value}

    def weigh(parts: Parts) -> float:
        return sum(sign * pictures.evaluate(part, at) for part, sign in parts)

    old = [pictures.parts_of(text) for text in before]
    new = [pictures.parts_of(text) for text in claim]
    if any(not pictures.is_linear(part, symbol) for side in (*old, *new) for part, _ in side):
        return None
    off = weigh(new[0]) - weigh(new[1])
    size = max(abs(weigh(new[0])), abs(weigh(new[1])), 1.0)

    def close(a: float, b: float) -> bool:
        return abs(abs(a) - abs(b)) <= 1e-6 * size

    if close(off, 0):
        return None
    if claim[0].strip() == symbol and _is_multiple(old[0], symbol) and not _mentions(old[1], symbol):
        return _division
    for part, _ in [*old[0], *old[1]]:
        bracket = _bracket_in(part, symbol)
        if bracket and close(off, (bracket[0] - 1) * bracket[1]):
            return lambda rng, own: _bracket(rng, own, plus=bracket[2])
    crossed = [
        (part, sign)
        for side in old
        if len(side) > 1
        for part, sign in side
        if close(off, 2 * pictures.evaluate(part, at))
    ]
    numbers = [sign for part, sign in crossed if not pictures.mentions(part, symbol)]
    if numbers:
        several = any(_coefficient(side, symbol) not in (0, 1) for side in old)
        return lambda rng, own: _move_number(rng, own, plus=numbers[0] > 0, several=several)
    return _move_unknown if crossed else None


def _start_linear(before: tuple[str, str], symbol: str) -> Callable[[random.Random, float], Content] | None:
    """When a student has not written a maths step yet on a linear equation, guide them on the first step."""
    old = [pictures.parts_of(text) for text in before]
    if any(not pictures.is_linear(part, symbol) for side in old for part, _ in side):
        return None
    for part, _ in [*old[0], *old[1]]:
        if bracket := _bracket_in(part, symbol):
            return lambda rng, own: _bracket(rng, own, plus=bracket[2])
    if _mentions(old[0], symbol) and _mentions(old[1], symbol):
        return _move_unknown
    for side in old:
        if _mentions(side, symbol) and len(side) > 1:
            numbers = [sign for part, sign in side if not pictures.mentions(part, symbol)]
            if numbers:
                several = any(_coefficient(s, symbol) not in (0, 1) for s in old)
                return lambda rng, own: _move_number(rng, own, plus=numbers[0] > 0, several=several)
    if _is_multiple(old[0], symbol) and not _mentions(old[1], symbol):
        return _division
    return None


def _mentions(parts: Parts, symbol: str) -> bool:
    return any(pictures.mentions(part, symbol) for part, _ in parts)


def _coefficient(parts: Parts, symbol: str) -> float:
    def total(x: float) -> float:
        return sum(sign * pictures.evaluate(part, {symbol: x}) for part, sign in parts)

    return total(1) - total(0)


def _is_multiple(parts: Parts, symbol: str) -> bool:
    """`3*x` alone on its side."""
    if len(parts) != 1 or not _mentions(parts, symbol):
        return False
    return pictures.evaluate(parts[0][0], {symbol: 0}) == 0 and _coefficient(parts, symbol) > 1


def _bracket_in(part: ast.expr, symbol: str) -> tuple[float, float, bool] | None:
    """The 2, the 3 and whether it is a plus in `2*(x + 3)`."""
    match part:
        case ast.BinOp(
            left=ast.Constant(value=int() | float() as factor),
            op=ast.Mult(),
            right=ast.BinOp(
                op=ast.Add() | ast.Sub() as op, right=ast.Constant(value=int() | float() as inner)
            ) as inside,
        ) if pictures.mentions(inside, symbol) and factor > 1:
            return float(factor), float(inner), isinstance(op, ast.Add)
    return None


# ---- writing the boards ----------------------------------------------------------------------------------------------


def _t(en: str, hi: str) -> Text:
    return {"en": en, "hi": hi}


def _gap(
    rng: random.Random, shown: str, choices: list[tuple[str, Text]], afters: list[Any]
) -> tuple[Content, list[Any]]:
    """The first choice is the right one. They are shuffled here, together with what each does to the picture."""
    order = list(range(len(choices)))
    rng.shuffle(order)
    gap = {
        "shown": shown,
        "choices": [{"value": choices[i][0], "says": choices[i][1]} for i in order],
        "right": order.index(0),
    }
    return gap, [afters[i] for i in order]


def _question(rng: random.Random, ask: Text, options: list[Text]) -> Content:
    order = list(range(len(options)))
    rng.shuffle(order)
    return {"ask": ask, "options": [options[i] for i in order], "best": order.index(0)}


def _scale(before: str, claim: str, pieces: list[str], x: int) -> Content:
    return pictures.scale(before, claim, pieces, "x", x)


def _number_sets(rng: random.Random, own: float, build: Callable[[], tuple[int, ...]]) -> Iterator[tuple[int, ...]]:
    """Endless draws in which the last number, the solution, is not the student's own answer."""
    while True:
        numbers = build()
        if abs(numbers[-1] - own) > 1e-9:
            yield numbers


def _solve(equation: str) -> Text:
    return _t(f"Solve ${equation}$.", f"${equation}$ को हल कीजिए।")


def _content(
    problem: Text, lines: list[str], gap: Content, picture: Content | None, help_: Content, second: Content
) -> Content:
    return {
        "problem_text": problem,
        "lines": lines,
        "gap": gap,
        "picture": picture,
        "help": help_,
        "second": second,
        "pending": [],
    }


def _times_x(a: int) -> str:
    return "x" if a == 1 else f"{a}x"


def _move_number(rng: random.Random, own: float, *, plus: bool, several: bool) -> Content:
    """x + 3 = 9, or 5x - 4 = 11 when their own equation also has a number in front of x."""

    def draw() -> tuple[int, ...]:
        a, x = rng.randint(2, 5) if several else 1, rng.randint(2, 9)
        b = rng.randint(2, 9)
        return a, b, a * x + (b if plus else -b), x

    sign, other = ("+", "-") if plus else ("-", "+")

    def board(a: int, b: int, c: int, x: int) -> tuple[str, Content, Content]:
        left = _times_x(a)
        right_says = (
            _t(f"Both sides lost {b}, so the scale stays level.", f"दोनों ओर से {b} घटा, इसलिए तराज़ू बराबर रहा।")
            if plus
            else _t(f"Both sides gained {b}, so the scale stays level.", f"दोनों ओर {b} जुड़ा, इसलिए तराज़ू बराबर रहा।")
        )
        wrong_says = (
            _t(
                f"The left side lost {b}, but the right side gained {b}. The scale tips.",
                f"बाईं ओर से {b} हटा, पर दाईं ओर {b} जुड़ गया। तराज़ू झुक गया।",
            )
            if plus
            else _t(
                f"The left side gained {b}, but the right side lost {b}. The scale tips.",
                f"बाईं ओर {b} जुड़ा, पर दाईं ओर से {b} घट गया। तराज़ू झुक गया।",
            )
        )
        choices = [
            (other, right_says),
            (sign, wrong_says),
            (
                r"\times",
                _t(
                    f"Now the right side is {b} times as heavy. The scale tips.",
                    f"अब दाईं ओर {b} गुना भारी हो गई। तराज़ू झुक गया।",
                ),
            ),
        ]
        py = "x" if a == 1 else f"{a}*x"
        picture = _scale(f"{py} {sign} {b} = {c}", f"{py} = {c} BLANK {b}", [other, sign, "*"], x)
        gap, after = _gap(rng, rf"{left} = {c} \;\square\; {b}", choices, picture["after"])
        return rf"{left} {sign} {b} = {c}", gap, {**picture, "after": after}

    # Something has to be left on the right, and 2 + 2 is also 2 times 2.
    sets = (n for n in _number_sets(rng, own, draw) if n[2] > 0 and n[1] * n[2] != n[1] + n[2])
    first = next(sets)
    then = next(numbers for numbers in sets if not {numbers[1], numbers[3]} & {first[1], first[3]})
    a, b, c, _ = first
    equation, gap, picture = board(*first)
    second_equation, second_gap, _ = board(*then)
    left = _times_x(a)
    does = (
        (_t(f"Take {b} away from both sides", f"दोनों ओर से {b} घटाएँ"), _t(f"Add {b} to both sides", f"दोनों ओर {b} जोड़ें"))
        if plus
        else (
            _t(f"Add {b} to both sides", f"दोनों ओर {b} जोड़ें"),
            _t(f"Take {b} away from both sides", f"दोनों ओर से {b} घटाएँ"),
        )
    )
    return _content(
        _solve(equation),
        [f"${equation}$"],
        gap,
        picture,
        {
            "question": _question(
                rng,
                _t(
                    f"What can we do to both sides so that ${left}$ is alone?",
                    f"दोनों ओर क्या करें कि ${left}$ अकेला रह जाए?",
                ),
                [*does, _t(f"Multiply both sides by {b}", f"दोनों ओर {b} से गुणा करें")],
            ),
            "step": f"${left} {sign} {b} {other} {b} = {c} {other} {b}$",
            "step_why": _t(
                f"{'Take' if plus else 'Add'} {b} {'from' if plus else 'to'} each side and the scale stays level.",
                f"दोनों ओर {'से ' if plus else ''}{b} {'घटाइए' if plus else 'जोड़िए'}, तराज़ू बराबर रहेगा।",
            ),
            "rule": _t(
                f"That is why ${sign}{b}$ on the left becomes ${other}{b}$ on the right.",
                f"इसीलिए बाईं ओर का ${sign}{b}$ दाईं ओर जाकर ${other}{b}$ हो जाता है।",
            ),
        },
        {"problem_text": _solve(second_equation), "lines": [f"${second_equation}$"], "gap": second_gap},
    )


def _move_unknown(rng: random.Random, own: float) -> Content:
    """5x = 2x + 12: the term that crosses has the unknown in it."""

    def draw() -> tuple[int, ...]:
        b, x = rng.randint(2, 4), rng.randint(2, 9)
        a = b + rng.randint(1, 3)
        return a, b, (a - b) * x, x

    def board(a: int, b: int, c: int, x: int) -> tuple[str, Content, Content]:
        choices = [
            (
                f"-{b}x",
                _t(f"Both sides lost {b}x, so the scale stays level.", f"दोनों ओर से {b}x घटा, इसलिए तराज़ू बराबर रहा।"),
            ),
            (
                f"+{b}x",
                _t(
                    f"The right side lost {b}x, but the left side gained {b}x. The scale tips.",
                    f"दाईं ओर से {b}x हटा, पर बाईं ओर {b}x जुड़ गया। तराज़ू झुक गया।",
                ),
            ),
            (
                f"-{b}",
                _t(
                    f"The right side lost {b}x, but the left side lost only {b}. The scale tips.",
                    f"दाईं ओर से {b}x हटा, पर बाईं ओर से सिर्फ़ {b}। तराज़ू झुक गया।",
                ),
            ),
        ]
        picture = _scale(f"{a}*x = {b}*x + {c}", f"{a}*x BLANK = {c}", [f"- {b}*x", f"+ {b}*x", f"- {b}"], x)
        gap, after = _gap(rng, rf"{a}x \;\square\; = {c}", choices, picture["after"])
        return f"{a}x = {b}x + {c}", gap, {**picture, "after": after}

    # With x = 1 hidden in the draw, -2x and -2 would weigh the same; x starts at 2 so they never do.
    sets = _number_sets(rng, own, draw)
    first = next(sets)
    then = next(numbers for numbers in sets if numbers[1] != first[1] and numbers[3] != first[3])
    a, b, c, _ = first
    equation, gap, picture = board(*first)
    second_equation, second_gap, _ = board(*then)
    return _content(
        _solve(equation),
        [f"${equation}$"],
        gap,
        picture,
        {
            "question": _question(
                rng,
                _t(
                    "What can we do to both sides so that no $x$ is left on the right?",
                    "दोनों ओर क्या करें कि दाईं ओर कोई $x$ न बचे?",
                ),
                [
                    _t(f"Take {b}x away from both sides", f"दोनों ओर से {b}x घटाएँ"),
                    _t(f"Add {b}x to both sides", f"दोनों ओर {b}x जोड़ें"),
                    _t(f"Take {b} away from both sides", f"दोनों ओर से {b} घटाएँ"),
                ],
            ),
            "step": f"${a}x - {b}x = {b}x + {c} - {b}x$",
            "step_why": _t(
                f"Take {b}x from each side and the scale stays level.",
                f"दोनों ओर से {b}x घटाइए, तराज़ू बराबर रहेगा।",
            ),
            "rule": _t(
                f"That is why $+{b}x$ on the right becomes $-{b}x$ on the left.",
                f"इसीलिए दाईं ओर का $+{b}x$ बाईं ओर जाकर $-{b}x$ हो जाता है।",
            ),
        },
        {"problem_text": _solve(second_equation), "lines": [f"${second_equation}$"], "gap": second_gap},
    )


def _division(rng: random.Random, own: float) -> Content:
    """3x = 12."""

    def draw() -> tuple[int, ...]:
        a, x = rng.randint(2, 5), rng.randint(3, 9)
        return a, a * x, x

    def board(a: int, c: int, x: int) -> tuple[str, Content, Content]:
        choices = [
            (
                r"\div",
                _t(
                    f"The {c} is shared equally between {a} boxes, so one box balances one share.",
                    f"{c} को {a} डिब्बों में बराबर बाँटा, इसलिए एक डिब्बा एक हिस्से के बराबर है।",
                ),
            ),
            (
                "-",
                _t(
                    f"The left side went from {a} boxes to 1, but the right side only lost {a}. The scale tips.",
                    f"बाईं ओर {a} डिब्बों से 1 रह गया, पर दाईं ओर से सिर्फ़ {a} घटा। तराज़ू झुक गया।",
                ),
            ),
            (
                r"\times",
                _t(
                    f"The left side got lighter, but the right side got {a} times as heavy. The scale tips.",
                    f"बाईं ओर हल्की हुई, पर दाईं ओर {a} गुना भारी हो गई। तराज़ू झुक गया।",
                ),
            ),
        ]
        picture = _scale(f"{a}*x = {c}", f"x = {c} BLANK {a}", ["/", "-", "*"], x)
        gap, after = _gap(rng, rf"x = {c} \;\square\; {a}", choices, picture["after"])
        return f"{a}x = {c}", gap, {**picture, "after": after}

    # 2x = 4 would be true with a minus as well.
    sets = (numbers for numbers in _number_sets(rng, own, draw) if numbers[1] - numbers[0] != numbers[2])
    first = next(sets)
    then = next(numbers for numbers in sets if numbers[0] != first[0] and numbers[2] != first[2])
    a, c, _ = first
    equation, gap, picture = board(*first)
    second_equation, second_gap, _ = board(*then)
    return _content(
        _solve(equation),
        [f"${equation}$"],
        gap,
        picture,
        {
            "question": _question(
                rng,
                _t(
                    f"{a} equal boxes weigh {c} together. How do we find one box?",
                    f"{a} बराबर डिब्बों का कुल भार {c} है। एक डिब्बे का भार कैसे पता करें?",
                ),
                [
                    _t(f"Share {c} into {a} equal parts", f"{c} को {a} बराबर भागों में बाँटें"),
                    _t(f"Take {a} away from {c}", f"{c} में से {a} घटाएँ"),
                    _t(f"Multiply {c} by {a}", f"{c} को {a} से गुणा करें"),
                ],
            ),
            "step": rf"$\frac{{{a}x}}{{{a}}} = \frac{{{c}}}{{{a}}}$",
            "step_why": _t(
                f"Divide each side by {a} and the scale stays level.",
                f"दोनों ओर {a} से भाग दीजिए, तराज़ू बराबर रहेगा।",
            ),
            "rule": _t(
                f"That is why the {a} that multiplies $x$ divides on the other side.",
                f"इसीलिए $x$ से गुणा हो रहा {a} दूसरी ओर जाकर भाग करता है।",
            ),
        },
        {"problem_text": _solve(second_equation), "lines": [f"${second_equation}$"], "gap": second_gap},
    )


def _bracket(rng: random.Random, own: float, *, plus: bool) -> Content:
    """2(x + 3) = 14."""
    sign = "+" if plus else "-"

    def draw() -> tuple[int, ...]:
        a, b = rng.randint(2, 4), rng.randint(2, 5)
        x = rng.randint(2, 8) if plus else b + rng.randint(1, 5)
        return a, b, a * (x + b if plus else x - b), x

    def board(a: int, b: int, c: int, x: int) -> tuple[str, Content, Content]:
        lighter = _t("too light", "हल्की") if plus else _t("too heavy", "भारी")
        choices = [
            (
                f"{sign}{a * b}",
                _t(
                    f"The {a} multiplied everything in the bracket, so the scale stays level.",
                    f"{a} ने कोष्ठक की हर चीज़ को गुणा किया, इसलिए तराज़ू बराबर रहा।",
                ),
            ),
            (
                f"{sign}{b}",
                _t(
                    f"Only the $x$ was multiplied by {a}. The left side is now {lighter['en']}.",
                    f"सिर्फ़ $x$ को {a} से गुणा किया गया। बाईं ओर अब {lighter['hi']} है।",
                ),
            ),
            (
                f"{sign}{a + b}",
                _t(
                    f"That adds {a} and {b} together, but the bracket is multiplied by {a}. The scale tips.",
                    f"यहाँ {a} और {b} जोड़ दिए गए, पर कोष्ठक को तो {a} से गुणा करना है। तराज़ू झुक गया।",
                ),
            ),
        ]
        pieces = [f"{sign} {number}" for number in (a * b, b, a + b)]
        picture = _scale(f"{a}*(x {sign} {b}) = {c}", f"{a}*x BLANK = {c}", pieces, x)
        gap, after = _gap(rng, rf"{a}x \;\square\; = {c}", choices, picture["after"])
        return f"{a}(x {sign} {b}) = {c}", gap, {**picture, "after": after}

    # 2(x + 2) is the one case where adding and multiplying give the same.
    sets = (numbers for numbers in _number_sets(rng, own, draw) if numbers[0] * numbers[1] != numbers[0] + numbers[1])
    first = next(sets)
    then = next(numbers for numbers in sets if numbers[1] != first[1] and numbers[3] != first[3])
    a, b, _, _ = first
    equation, gap, picture = board(*first)
    second_equation, second_gap, _ = board(*then)
    inside = f"x {sign} {b}"
    return _content(
        _solve(equation),
        [f"${equation}$"],
        gap,
        picture,
        {
            "question": _question(
                rng,
                _t(
                    f"${a}({inside})$ means {a} bags, each holding ${inside}$. What is in them altogether?",
                    f"${a}({inside})$ का मतलब है {a} थैले, हर एक में ${inside}$। सबमें मिलाकर कितना है?",
                ),
                [
                    _t(f"${a}x {sign} {a * b}$", f"${a}x {sign} {a * b}$"),
                    _t(f"${a}x {sign} {b}$", f"${a}x {sign} {b}$"),
                    _t(f"$x {sign} {a * b}$", f"$x {sign} {a * b}$"),
                ],
            ),
            "step": f"${a}({inside}) = " + " + ".join([f"({inside})"] * a) + "$",
            "step_why": _t(
                f"Every one of the {a} bags brings its own $x$ and its own ${sign}{b}$.",
                f"{a} में से हर थैला अपना $x$ और अपना ${sign}{b}$ लाता है।",
            ),
            "rule": _t(
                f"That is why the {a} outside multiplies both the $x$ and the {b}.",
                f"इसीलिए बाहर का {a}, $x$ और {b} दोनों से गुणा होता है।",
            ),
        },
        {"problem_text": _solve(second_equation), "lines": [f"${second_equation}$"], "gap": second_gap},
    )


def _speed(rng: random.Random, own_kmh: float, own_answers: list[float]) -> Content:
    """A cyclist at 18 km/h for 20 s. Unconverted, they shoot past the finish."""
    options = [
        (metres * 18 // 5, metres, seconds)
        for metres in (5, 10)
        for seconds in (4, 5, 8, 10, 20)
        if metres * 18 // 5 != own_kmh and not any(abs(metres * seconds - own) < 1e-6 for own in own_answers)
    ]
    kmh, metres, seconds = rng.choice(options)
    goal = metres * seconds
    wrong_way = f"{kmh * 3.6:g}"

    def gap_for(kmh: int, metres: int, goal: int | None) -> Content:
        def lands(speed: float) -> tuple[str, str]:
            if goal is None:
                return "", ""
            stop = f"{speed * seconds:g}"
            return f" The cyclist shoots past the flag, to {stop} m.", f" साइकिल झंडे से आगे निकलकर {stop} m पर रुकी।"

        raw, back = lands(kmh), lands(kmh * 3.6)
        finish = (" The cyclist stops right at the flag.", " साइकिल ठीक झंडे पर रुकी।") if goal else ("", "")
        choices = [
            (
                str(metres),
                _t(
                    f"{kmh} km in an hour is {metres} m every second.{finish[0]}",
                    f"एक घंटे में {kmh} km का मतलब है हर सेकंड {metres} m।{finish[1]}",
                ),
            ),
            (
                str(kmh),
                _t(
                    f"The number was copied, but a km/h is not a m/s.{raw[0]}",
                    f"संख्या वैसी ही उतार दी गई, पर km/h और m/s एक नहीं हैं।{raw[1]}",
                ),
            ),
            (
                f"{kmh * 3.6:g}",
                _t(
                    f"That went the wrong way round: it made the speed bigger.{back[0]}",
                    f"यह उलटा हो गया: चाल और बड़ी हो गई।{back[1]}",
                ),
            ),
        ]
        shown = rf"{kmh} \text{{ km/h}} = \square \text{{ m/s}}"
        if goal is None:
            return _gap(rng, shown, choices, [None] * 3)[0]
        picture = pictures.road(f"BLANK*{seconds}", [str(metres), str(kmh), wrong_way], 0)
        gap, after = _gap(rng, shown, choices, picture["after"])
        return {"gap": gap, "picture": {**picture, "after": after}}

    first = gap_for(kmh, metres, goal)
    then = rng.choice([speed for speed in (5, 10, 15, 25) if speed != metres and speed * 18 // 5 != own_kmh])
    return _content(
        _t(
            f"A cyclist rides at {kmh} km/h. How far do they go in {seconds} s?",
            f"एक साइकिल {kmh} km/h की चाल से चल रही है। {seconds} s में वह कितनी दूर जाएगी?",
        ),
        [rf"$\text{{distance}} = \text{{speed}} \times {seconds}\text{{ s}}$"],
        first["gap"],
        first["picture"],
        {
            "question": _question(
                rng,
                _t(
                    f"At {kmh} km/h, how many metres are covered in one whole hour?",
                    f"{kmh} km/h की चाल से पूरे एक घंटे में कितने मीटर तय होते हैं?",
                ),
                [_t(f"{n} m", f"{n} मीटर") for n in (kmh * 1000, kmh, kmh * 60)],
            ),
            "step": rf"${kmh} \times \frac{{1000}}{{3600}} = {metres}$",
            "step_why": _t(
                "1 km is 1000 m, and that distance is spread over 3600 seconds.",
                "1 km में 1000 m होते हैं, और यह दूरी 3600 सेकंड में बँटती है।",
            ),
            "rule": _t(
                r"That is why km/h becomes m/s when you multiply by $\frac{1000}{3600} = \frac{5}{18}$.",
                r"इसीलिए km/h को $\frac{1000}{3600} = \frac{5}{18}$ से गुणा करने पर m/s मिलता है।",
            ),
        },
        {
            "problem_text": _t(
                f"A bus moves at {then * 18 // 5} km/h. What is that in m/s?",
                f"एक बस {then * 18 // 5} km/h की चाल से चल रही है। m/s में यह कितना है?",
            ),
            "lines": [],
            "gap": gap_for(then * 18 // 5, then, None),
        },
    )


def _lost_zero(rng: random.Random, own_answers: list[float]) -> Content:
    a, b, c = rng.sample([n for n in range(2, 10) if float(n) not in own_answers], 3)
    gap, _ = _gap(
        rng,
        rf"x = \square \;\text{{ or }}\; x = {a}",
        [
            (
                "0",
                _t(
                    f"If $x$ is 0, then $x(x - {a})$ is 0. It fits.",
                    f"$x$ अगर 0 हो तो $x(x - {a})$ भी 0 है। यह ठीक बैठता है।",
                ),
            ),
            ("1", _t(f"Put 1 in: $1(1 - {a})$ is not 0.", f"1 रखकर देखिए: $1(1 - {a})$ का मान 0 नहीं है।")),
            (
                f"-{a}",
                _t(
                    f"Put $-{a}$ in: both parts are negative numbers, so their product is not 0.",
                    f"$-{a}$ रखकर देखिए: दोनों हिस्से ऋणात्मक हैं, इसलिए गुणनफल 0 नहीं है।",
                ),
            ),
        ],
        [None] * 3,
    )
    second, _ = _gap(
        rng,
        rf"{b}x(x - \square) = 0",
        [
            (
                f"{c}",
                _t(
                    f"${b} \\times {c} = {b * c}$, so both terms are still there.",
                    f"${b} \\times {c} = {b * c}$, इसलिए दोनों पद बने रहे।",
                ),
            ),
            (
                f"{b * c}",
                _t(
                    f"Multiply it out: that gives ${b * b * c}x$, not ${b * c}x$.",
                    f"गुणा करके देखिए: इससे ${b * b * c}x$ मिलता है, ${b * c}x$ नहीं।",
                ),
            ),
            ("0", _t(f"Multiply it out: the ${b * c}x$ is gone.", f"गुणा करके देखिए: ${b * c}x$ गायब हो गया।")),
        ],
        [None] * 3,
    )
    return _content(
        _solve(f"x^2 = {a}x"),
        [f"$x^2 - {a}x = 0$", f"$x(x - {a}) = 0$"],
        gap,
        None,
        {
            "question": _question(
                rng,
                _t(f"Put $x = 0$ into $x^2 = {a}x$. What happens?", f"$x^2 = {a}x$ में $x = 0$ रखिए। क्या होता है?"),
                [
                    _t("Both sides are 0, so it fits", "दोनों ओर 0 आता है, इसलिए यह ठीक है"),
                    _t("The right side is bigger", "दाईं ओर बड़ी हो जाती है"),
                    _t("It cannot be worked out", "इसका मान निकल ही नहीं सकता"),
                ],
            ),
            "step": f"$0^2 = {a} \\times 0$",
            "step_why": _t(
                "0 is a solution too. Dividing by $x$ would have thrown it away.",
                "0 भी एक हल है। $x$ से भाग देने पर यह छूट जाता।",
            ),
            "rule": _t(
                "That is why we take $x$ out as a factor and never divide by it: $x$ might be 0.",
                "इसीलिए $x$ को बाहर निकालते हैं, उससे भाग नहीं देते: $x$ खुद 0 हो सकता है।",
            ),
        },
        {
            "problem_text": _solve(f"{b}x^2 = {b * c}x"),
            "lines": [f"${b}x^2 - {b * c}x = 0$"],
            "gap": second,
        },
    )
