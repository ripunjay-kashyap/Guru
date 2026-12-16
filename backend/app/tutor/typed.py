"""Reads simple lines of typed maths without the language model, so that a try can be judged at once.

Only lines that can be read in exactly one way are handled: `2x - 5x = 9 + 6`, `x = 0 or x = 5`, `v = 20 m/s`.
Anything else, such as a sentence or a function, comes back as None and goes to the model.
"""

import ast
import re

from app.gemini.outputs import AttemptReview, CheckSpec, LineModel, ProblemModel

_LOOKALIKES = str.maketrans({"−": "-", "–": "-", "×": "*", "·": "*", "÷": "/", "²": "^2", "³": "^3", "$": " "})
_UNITS = {
    "km/h": "u_km/u_h",
    "kmph": "u_km/u_h",
    "m/s^2": "u_m/u_s**2",
    "m/s2": "u_m/u_s**2",
    "m/s": "u_m/u_s",
    "km": "u_km",
    "cm": "u_cm",
    "kg": "u_kg",
    "m": "u_m",
    "s": "u_s",
    "h": "u_h",
    "g": "u_g",
    "N": "u_N",
    "J": "u_J",
}
_UNIT = re.compile(rf"(?<=[\d)])\s*({'|'.join(re.escape(unit) for unit in _UNITS)})$")
_TOKEN = re.compile(r"\s*(\d+(?:\.\d+)?|[A-Za-z]|\*\*|[-+*/()^])")

REPLIES = {
    "solved": {
        "en": "That is the answer, and you got there yourself.",
        "hi": "यही उत्तर है, और यहाँ तक आप खुद पहुँचे।",
    },
    "step_ok": {"en": "Yes, that line is true. What comes next?", "hi": "हाँ, यह पंक्ति सही है। इसके बाद क्या आएगा?"},
    "wrong": {
        "en": "The two sides are still not equal here. Compare this line with the one before it, one term at a time.",
        "hi": "यहाँ दोनों ओर अब भी बराबर नहीं हैं। इस पंक्ति को पिछली पंक्ति से मिलाइए, एक-एक पद करके।",
    },
}


def read(text: str, problem: ProblemModel, language: str) -> AttemptReview | None:
    symbols = {symbol.name for symbol in problem.symbols}
    lines = []
    for number, written in enumerate((line for line in text.splitlines() if line.strip()), 1):
        check = _read_line(written, symbols, problem.asked)
        if check is None:
            return None
        lines.append(LineModel(index=number, written=written, opinion="unsure", checks=[check]))
    if not lines:
        return None
    return AttemptReview(
        is_attempt=True,
        lines=lines,
        gives_final_answer=lines[-1].checks[0].kind == "answer",
        reply_if_final_correct=REPLIES["solved"][language],
        reply_if_step_correct=REPLIES["step_ok"][language],
        reply_if_wrong=REPLIES["wrong"][language],
    )


def _read_line(written: str, symbols: set[str], asked: list[str]) -> CheckSpec | None:
    text = written.translate(_LOOKALIKES).strip().rstrip(".")
    claims = [_read_equation(part, symbols) for part in re.split(r"\bor\b|\bया\b|,", text)]
    equations = [claim for claim in claims if claim]
    if len(equations) != len(claims):
        return None
    (left, right), *rest = equations
    values = [side for _, side in equations]
    if left in asked and all(other == left for other, _ in rest) and not any(_names(v) & symbols for v in values):
        return CheckSpec(kind="answer", symbol=left, values=values)
    return (
        None if rest or not _names(f"({left})+({right})") & symbols else CheckSpec(kind="equation", lhs=left, rhs=right)
    )


def _read_equation(text: str, symbols: set[str]) -> tuple[str, str] | None:
    sides = text.split("=")
    if len(sides) != 2:
        return None
    left, right = (_read_side(side, symbols) for side in sides)
    return (left, right) if left and right else None


def _read_side(text: str, symbols: set[str]) -> str | None:
    text, unit = text.strip(), ""
    # `20 m` is 20 metres, unless the problem has a quantity called m.
    if (found := _UNIT.search(text)) and not set(re.findall("[A-Za-z]", found[1])) & symbols:
        text, unit = text[: found.start()], f"*{_UNITS[found[1]]}"
    pieces: list[str] = []
    at = 0
    while at < len(text.rstrip()):
        token = _TOKEN.match(text, at)
        if not token or (token[1].isalpha() and token[1] not in symbols):
            return None
        piece = "**" if token[1] == "^" else token[1]
        touching = pieces and re.match(r"[\w)]", pieces[-1][-1]) and re.match(r"[\w(]", piece)
        if touching:
            if piece[0].isdigit():
                return None  # `x2` or `3 4` could mean several things
            if "/" in pieces:
                return None  # so could `1/2x`
            pieces.append("*")
        pieces.append(piece)
        at = token.end()
    expression = "".join(pieces)
    try:
        ast.parse(expression, mode="eval")
    except SyntaxError:
        return None
    return f"({expression}){unit}" if unit else expression


def _names(expression: str) -> set[str]:
    return {node.id for node in ast.walk(ast.parse(expression, mode="eval")) if isinstance(node, ast.Name)}
