"""Stops the answer slipping out before it is unlocked.

The model is told not to reveal it, but that is a request and not a guarantee, so everything it writes for a
student is also checked here against the values SymPy computed.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass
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


# ---- numbers written as words ----------------------------------------------------------------------------------------

_ONES = (  # noqa: SIM905
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
    "eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()  # noqa: SIM905
# 0 to 100 in order. Spellings that are also common follow a slash. Chandrabindu and nukta are ignored when comparing.
_HINDI = (  # noqa: SIM905
    "शून्य/ज़ीरो/जीरो एक दो तीन चार पाँच/पाच छह/छः/छे/छ/छै सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह/पन्द्रह/पंद्रा सोलह सत्रह/सतरह "
    "अठारह/अट्ठारह उन्नीस बीस इक्कीस बाईस/बाइस तेईस/तेइस चौबीस पच्चीस छब्बीस सत्ताईस/सत्ताइस अट्ठाईस/अठाईस/अट्ठाइस उनतीस/उन्तीस तीस "
    "इकतीस/इकत्तीस बत्तीस तैंतीस/तेंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस/उन्तालीस चालीस इकतालीस बयालीस/ब्यालीस तैंतालीस/तेंतालीस "
    "चौवालीस/चवालीस पैंतालीस छियालीस/छयालीस सैंतालीस अड़तालीस उनचास/उन्चास पचास इक्यावन बावन तिरपन/तिरेपन चौवन/चौअन पचपन छप्पन "
    "सत्तावन अट्ठावन/अठावन उनसठ साठ इकसठ बासठ तिरसठ/तिरेसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर "
    "पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी/उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी/अठासी नवासी नब्बे "
    "इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे/अठानवे निन्यानवे"
).split()


def _plain(word: str) -> str:
    """Lower case, with the spelling differences that Hindi writers do not agree on removed."""
    word = word.lower().replace("ँ", "ं").replace("\u093c", "")
    return word.translate(_WITHOUT_NUKTA)


_WITHOUT_NUKTA = str.maketrans("\u095b\u095c\u095d", "जडढ")
_WORDS: dict[str, float] = {word: i for i, word in enumerate(_ONES)}
_WORDS |= {word: 20 + 10 * i for i, word in enumerate(_TENS)}
_WORDS |= {_plain(word): i for i, words in enumerate(_HINDI) for word in words.split("/")}
_WORDS |= {"fourty": 40, "half": 0.5, "आधा": 0.5, "आधी": 0.5, "आधे": 0.5, _plain("डेढ़"): 1.5, "ढाई": 2.5, "अढाई": 2.5}
_HUNDRED, _THOUSAND = {"hundred", "सौ"}, {"thousand", "हजार"}
_MINUS = {"minus", "negative", "ऋण", "ऋणात्मक", "माइनस"}
_POINT = {"point", "दशमलव", "पॉइंट", "पॉइन्ट", "प्वाइंट"}
_OVER = {"over", "upon", "बटा", "बटे"}
_PARTS = {"half": 2, "halves": 2, "third": 3, "thirds": 3, "quarter": 4, "quarters": 4, "fourth": 4, "fourths": 4}
_PARTS |= {"fifth": 5, "fifths": 5}
_TOKEN = re.compile(r"\d+(?:\.\d+)?|[A-Za-z]+|[\u0900-\u0963\u0970-\u097f]+")
# Everyday words that usually just count or point ("one side", "दो" is also "give"), so they need to be given as a value.
_EVERYDAY = (0.0, 1.0, 2.0, 3.0, 0.5)

_COUNTED = re.compile(
    r"\s*(?:more\s+|such\s+|small\s+|equal\s+|अलग-अलग\s+|और\s+)?(?:(?:terms?|sides?|lines?|steps?|numbers?|times|ways?|parts?|hints?"
    r"|tries|equations?|questions?|values|roots|solutions|brackets?|signs?|unknowns?)\b"
    r"|(?:पद|पक्ष|पंक्ति|कदम|क़दम|चरण|बार|तरीक|तरफ|संख्या|भाग|हिस्स|संकेत|समीकरण|प्रश्न|मान|मूल|चिह्न|कोष्ठक))"
)
_CLOSED = re.compile(
    r"\s*(?:\$|\}|\*)*\s*(?:$|[.,;:!?।)\n]|(?:and|so|or|because|then|metres?|meters?|seconds?|units?|degrees?|newtons?|kg|km|cm|m|s)\b"
    r"|(?:है|हैं|होगा|होगी|होता|आएगा|आयेगा|आता|मिलेगा|मिलता|बचेगा|बचता|और|तो|मीटर|सेकंड|डिग्री))"
)
_HINDI_RESULT = re.compile(r"\s*(?:\$|\*)*\s*(?:है|होगा|होगी|आएगा|आयेगा|आता|मिलेगा|मिलता|बचेगा|बचता)")
_HINDI_OUTCOME = re.compile(r"\s*(?:\$|\*)*\s*(?:आएगा|आयेगा|मिलेगा|मिलता|बचेगा|बचता)")
_CUE = re.compile(
    r"(?:\b(?:answer|result|value|solution)\b|उत्तर|जवाब|का मान)[^.।?!\n]{0,25}$"
    r"|\b(?:get|gets|gives|makes|leaves|obtain)\s*(?:just|only|exactly)?\s*\$?\s*$",
    re.IGNORECASE,
)
_EQUALS = (
    r"(?:_\{?\w+\}?)?\s*\$?\s*(?:=|:|(?:is|must be|will be|would be|should be|equals|becomes)(?: equal to)?"
    r"|का मान|(?:के )?बराबर(?: है)?)\s*(?:just|only|exactly|केवल|सिर्फ)?\s*\$?\s*$"
)


@dataclass(frozen=True)
class _Spoken:
    value: float
    start: int
    end: int


def _spoken(text: str) -> list[_Spoken]:
    """Every number that is written with words, or partly: `minus five`, `two point five`, `ऋण पाँच`, `minus 5`."""
    text = re.sub(r"छ:(?!\w)", "छः", text)
    tokens = [(_plain(m[0]), m.start(), m.end()) for m in _TOKEN.finditer(text)]

    def joined(i: int) -> bool:
        """Token i belongs to the same phrase as the one before it."""
        return 0 < i < len(tokens) and re.fullmatch(r"\s+|\s?-\s?", text[tokens[i - 1][2] : tokens[i][1]]) is not None

    def is_number(word: str) -> bool:
        return word in _WORDS or word in _HUNDRED or word in _THOUSAND or word[0].isdigit()

    def whole(i: int) -> tuple[float | None, int]:
        if i >= len(tokens) or not is_number(tokens[i][0]):
            return None, i
        if tokens[i][0][0].isdigit():
            return float(tokens[i][0]), i + 1
        total, current, at, last = 0.0, 0.0, i, ""
        while at < len(tokens) and (at == i or joined(at)):
            word = tokens[at][0]
            after = tokens[at + 1][0] if joined(at + 1) else ""
            if word in _HUNDRED and current < 100:
                current = max(current, 1) * 100
            elif word in _THOUSAND and total == 0:
                total, current = max(current, 1) * 1000, 0
            elif word == "and" and last in _HUNDRED | _THOUSAND and after in _WORDS and after != "half":
                pass
            elif word in _WORDS and (
                at == i or last in _HUNDRED | _THOUSAND | {"and"} or (last in _TENS and word in _ONES[1:10])
            ):
                current += _WORDS[word]
            else:
                break
            last, at = word, at + 1
        return total + current, at

    found, i = [], 0
    while i < len(tokens):
        start, sign, at = i, 1, i
        if tokens[at][0] in _MINUS and joined(at + 1):
            sign, at = -1, at + 1
        more = 0.0
        if tokens[at][0] in (_plain("साढ़े"), "सवा") and joined(at + 1):
            more, at = (0.5 if tokens[at][0] != "सवा" else 0.25), at + 1
        value, end = whole(at)
        if value is None:
            i += 1
            continue
        value += more
        if end + 1 < len(tokens) and joined(end) and joined(end + 1) and tokens[end][0] in _POINT:
            digits, at = "", end + 1
            while at < len(tokens) and (joined(at) or at == end + 1) and is_number(tokens[at][0]):
                part = _WORDS.get(tokens[at][0], tokens[at][0])
                digits, at = digits + (part if isinstance(part, str) else f"{part:g}"), at + 1
            if digits.isdigit():
                value, end = value + float(f"0.{digits}"), at
        elif end + 1 < len(tokens) and joined(end) and joined(end + 1) and tokens[end][0] in _OVER:
            below, at = whole(end + 1)
            if below:
                value, end = value / below, at
        elif end < len(tokens) and joined(end) and tokens[end][0] in _PARTS and value >= 1:
            value, end = value / _PARTS[tokens[end][0]], end + 1
        elif [t[0] for t in tokens[end : end + 3]] == ["and", "a", "half"]:
            value, end = value + 0.5, end + 3
        if end - start > 1 or not tokens[start][0][0].isdigit():
            found.append(_Spoken(sign * value, tokens[start][1], tokens[end - 1][2]))
        i = end
    return found


class LeakGuard:
    def __init__(self, answers: list[dict[str, Any]], already_visible: Iterable[str]) -> None:
        """`already_visible` is the problem and the student's own lines: repeating those reveals nothing."""
        seen = " \n ".join(already_visible)
        self._seen_numbers = numbers_in(seen) | {spoken.value for spoken in _spoken(_clean(seen))}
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
        if self._leaks_in_words(_clean(text)):
            return True
        for segment in re.findall(r"\$([^$]+)\$", _clean(text)):
            squashed = _squash(segment)
            if squashed in self._seen_latex:
                continue
            if any(all(term in squashed for term in formula) for formula in self._formulas):
                return True
        return False

    def _leaks_in_words(self, text: str) -> bool:
        for spoken in _spoken(text):
            if not any(_same(value, spoken.value) for value in self._values):
                continue
            if self._is_stated(text, spoken):
                return True
            everyday = spoken.value in _EVERYDAY or _COUNTED.match(text, spoken.end)
            if not everyday and not any(_same(spoken.value, n) for n in self._seen_numbers):
                return True
        return False

    def _is_stated(self, text: str, spoken: _Spoken) -> bool:
        """`x is one` and `उत्तर एक है` give a value. `one more step` and `एक बार` do not."""
        if not _CLOSED.match(text, spoken.end):
            return False
        before = text[: spoken.start]
        if _CUE.search(before) or _HINDI_OUTCOME.match(text, spoken.end):
            return True
        for symbol in self._symbols:
            name = rf"(?<![A-Za-z\\]){re.escape(symbol.split('_')[0])}"
            if re.search(name + _EQUALS, before):
                return True
            if _HINDI_RESULT.match(text, spoken.end) and re.search(rf"{name}\$?\s*$", before):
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
