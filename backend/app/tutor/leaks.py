"""Stops the answer slipping out before it is unlocked.

The model is told not to reveal it, but that is a request and not a guarantee, so everything it writes for a
student is also checked here against the values SymPy computed.
"""

import re
from collections.abc import Iterable
from typing import Any

_FRACTION = re.compile(r"(-?)\s*\\[dt]?frac\s*\{\s*(-?[\d.]+)\s*\}\s*\{\s*([\d.]+)\s*\}")
_SIMPLE_FRACTION = re.compile(r"(?<![\w.])(-?\d+)\s*/\s*(\d+)(?![\w.])")
_NUMBER = re.compile(r"(?<![\w.^{])(-?\d+(?:\.\d+)?)(?![\d]|\.\d)")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _clean(text: str) -> str:
    text = text.translate(_DEVANAGARI_DIGITS).replace("−", "-").replace("–", "-")
    text = re.sub(r"(?<=\d),(?=\d{2,3}\b)", "", text)
    return re.sub(r"-\s+(?=[\d\\])", "-", text)


def _squash(latex: str) -> str:
    """Drops spacing, brackets and multiplication signs, so that different ways of typing a formula compare equal."""
    latex = re.sub(r"\\(left|right|,|;|!|quad|cdot|times|displaystyle|operatorname)(?![a-z])", "", latex)
    latex = latex.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    return re.sub(r"[\s{}()\[\]*$]", "", latex)


def _terms(latex: str) -> list[str]:
    """Additive terms in any order: `2x\\sin x + x^2\\cos x` and its reverse are the same answer."""
    parts = re.split(r"(?<=[^\s{(^])\s*[+-]\s*", latex.strip())
    return [t for t in (_squash(part).lstrip("+-") for part in parts) if t]


def numbers_in(text: str) -> set[float]:
    """Every number written in the text. Fractions count as their value, and minus signs matter."""
    text = _clean(text)
    found: set[float] = set()

    def fraction(match: re.Match[str]) -> str:
        groups = match.groups()
        sign, top, bottom = groups if len(groups) == 3 else ("", *groups)
        if float(bottom):
            found.add((-1 if sign else 1) * float(top) / float(bottom))
        return " "

    text = _FRACTION.sub(fraction, text)
    text = _SIMPLE_FRACTION.sub(fraction, text)
    found.update(float(m) for m in _NUMBER.findall(text))
    return found


class LeakGuard:
    def __init__(self, answers: list[dict[str, Any]], already_visible: Iterable[str]) -> None:
        """`already_visible` is the problem and the student's own lines: repeating those reveals nothing."""
        seen = " \n ".join(already_visible)
        self._seen_numbers = numbers_in(seen)
        self._seen_latex = _squash(seen)
        self._symbols = [a["symbol"] for a in answers if a["symbol"]]
        self._values: list[float] = []
        self._formulas: list[list[str]] = []
        for answer in answers:
            for numeric in answer["numeric"]:
                try:
                    value = float(numeric)
                except (TypeError, ValueError):
                    continue
                self._values.append(value)
                if value < 0 and answer.get("unit"):
                    self._values.append(-value)  # "slows at 4 m/s^2" gives away a = -4
            for latex in {*answer["latex"], *answer.get("forms", [])}:
                terms = _terms(latex)
                if re.search(r"[A-Za-z]", latex) and sum(map(len, terms)) >= 3:
                    self._formulas.append(terms)

    def leaks(self, text: str) -> bool:
        numbers = numbers_in(text)
        for value in self._values:
            if any(_same(value, n) for n in numbers) and (
                not any(_same(value, n) for n in self._seen_numbers) or self._states_value(text, value)
            ):
                return True
        for segment in re.findall(r"\$([^$]+)\$", _clean(text)):
            squashed = _squash(segment)
            if squashed in self._seen_latex:
                continue
            if any(all(term in squashed for term in formula) for formula in self._formulas):
                return True
        return False

    def _states_value(self, text: str, value: float) -> bool:
        """The number is also in the question, so it only leaks when it is given as the answer."""
        text = _clean(text)
        for symbol in self._symbols:
            name = re.escape(symbol.split("_")[0])
            pattern = rf"(?<![A-Za-z\\]){name}(?:_\{{?\w+\}}?)?\s*(?:=|is|का मान|\\approx)\s*(-?\d+(?:\.\d+)?)"
            if any(_same(value, float(m)) for m in re.findall(pattern, text)):
                return True
        stated = re.findall(r"(?:answer|उत्तर)[^.\d।-]{0,25}(-?\d+(?:\.\d+)?)", text, re.IGNORECASE)
        return any(_same(value, float(m)) for m in stated)


def _same(a: float, b: float) -> bool:
    return abs(a - b) <= 0.004 * max(abs(a), abs(b)) if a or b else True


FALLBACK_HINTS: list[dict[str, str]] = [
    {
        "en": "Read the marked line and the line before it side by side. What changed between them?",
        "hi": "चिह्नित पंक्ति और उससे पहले की पंक्ति को साथ-साथ पढ़िए। दोनों के बीच क्या बदला?",
    },
    {
        "en": "Which rule did you use to get from one line to the next? Say it out loud, then check it was followed.",
        "hi": "एक पंक्ति से दूसरी तक आने के लिए आपने कौन-सा नियम लगाया? उसे बोलकर देखिए कि वह पूरा लागू हुआ या नहीं।",
    },
    {
        "en": "Test the step with small, easy numbers in place of the letters. Do both sides still agree?",
        "hi": "अक्षरों की जगह छोटी, आसान संख्याएँ रखकर चरण को जाँचिए। क्या दोनों पक्ष अब भी बराबर हैं?",
    },
    {
        "en": "Cover the marked line and write it again from the line above, one small change at a time.",
        "hi": "चिह्नित पंक्ति को ढक दीजिए और ऊपर वाली पंक्ति से उसे फिर लिखिए, एक बार में एक छोटा बदलाव।",
    },
]

FALLBACK_REPLY = {
    "en": "Good question. I can't give that part away yet, but look closely at the marked line: "
    "which rule takes you there from the line above?",
    "hi": "अच्छा सवाल है। वह हिस्सा मैं अभी नहीं बता सकता, पर चिह्नित पंक्ति को ध्यान से देखिए: "
    "ऊपर वाली पंक्ति से वहाँ तक कौन-सा नियम ले जाता है?",
}
