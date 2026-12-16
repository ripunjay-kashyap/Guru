"""Finds the first wrong line: the model translates, SymPy decides, and the model is corrected if they disagree."""

import json
import logging
import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any, Literal

from app.engine.parser import CONSTANTS, FUNCTIONS
from app.engine.units import UNITS
from app.engine.worker import EngineUnavailable, run_engine
from app.gemini import prompts
from app.gemini.client import GeminiClient
from app.gemini.outputs import LineModel, ProblemModel, Translation
from app.taxonomy import TOPICS

log = logging.getLogger("guru.analysis")

Outcome = Literal["error", "correct", "unfinished"]
_NEEDS_PROBLEM_MODEL = {"equation", "answer", "condition"}
MAX_REPAIRS = 2


@dataclass
class Analysis:
    outcome: Outcome
    error_step: int | None
    verified: bool
    """True when SymPy settled it. False means it rests on the model's opinion, and the app says so."""
    translation: Translation
    report: dict[str, Any]

    def as_json(self) -> dict[str, Any]:
        return {
            "outcome": self.outcome,
            "error_step": self.error_step,
            "verified": self.verified,
            "problem_model": self.translation.problem.model_dump(),
            "lines": [line.model_dump() for line in self.translation.lines],
            "report": self.report,
        }


def engine_payload(problem: ProblemModel, lines: list[LineModel]) -> dict[str, Any]:
    names = [s.name for s in problem.symbols]
    content = {
        "reference": {
            "equations": problem.equations,
            "constraints": problem.constraints,
            "condition": problem.condition or None,
        },
        "asked": problem.asked,
        "expected": [e.model_dump() for e in problem.expected],
        "units": problem.units,
        "steps": [{"index": line.index, "checks": [c.model_dump() for c in line.checks]} for line in lines],
    }
    return {"symbols": [s.model_dump() for s in problem.symbols], **_spelled_as(names, content)}


def _spelled_as(names: list[str], content: Any) -> Any:
    """`V_1` in a line is the `V1` of the problem. The model does not always spell a name the same way twice."""
    if isinstance(content, dict):
        return {key: _spelled_as(names, value) for key, value in content.items()}
    if isinstance(content, list):
        return [_spelled_as(names, value) for value in content]
    if not isinstance(content, str):
        return content

    def spell(match: re.Match[str]) -> str:
        word = match[0]
        if word in names or word in FUNCTIONS or word in CONSTANTS or word in UNITS:
            return word
        same = [name for name in names if name.replace("_", "") == word.replace("_", "")]
        return same[0] if len(same) == 1 else word

    return re.sub(r"[A-Za-z]\w*", spell, content)


def numbered(steps: list[str]) -> str:
    return "\n".join(f"{i}. {text}" for i, text in enumerate(steps, 1))


def analyse(gemini: GeminiClient, problem_text: str, steps: list[str], on_stage: Any = None) -> Analysis:
    request = (
        f"<problem>\n{problem_text}\n</problem>\n"
        f"<student_working>\n{numbered(steps)}\n</student_working>\n"
        f"The working has {len(steps)} lines."
    )
    translation = _tidy(
        gemini.generate(Translation, prompts.TRANSLATE, [request], thinking="medium"), steps, problem_text
    )
    if on_stage:
        on_stage("verifying")
    report = _run(translation, problem_text)
    raised: list[str] = []
    for _ in range(MAX_REPAIRS):
        issues = _issues(translation, report)
        # Once is enough for small doubts, and for anything that the model has already answered.
        if not issues or issues == raised or (raised and not _doubtful(report)):
            break
        raised = issues
        log.info("translation needs repair: %s", issues)
        repair = prompts.REPAIR.format(
            issues="\n".join(f"- {i}" for i in issues), previous=translation.model_dump_json(exclude={"own_solution"})
        )
        second = _tidy(
            gemini.generate(Translation, prompts.TRANSLATE, [request, repair], thinking="medium"), steps, problem_text
        )
        second_report = _run(second, problem_text)
        if _quality(second_report) >= _quality(report):
            translation, report = second, second_report
    if not _trustworthy(report):
        _distrust_reference(report)
    return decide(translation, report)


def _run(translation: Translation, problem_text: str) -> dict[str, Any]:
    try:
        report = run_engine(engine_payload(translation.problem, translation.lines))
        report["reference"]["wrong_sign"] = _object_distance(translation, problem_text)
        return report
    except EngineUnavailable as exc:
        log.warning("engine unavailable: %s", exc)
        return {
            "reference": {
                "status": "failed",
                "reason": str(exc),
                "answers": [],
                "condition": None,
                "expected_matches": None,
            },
            "steps": [
                {"index": line.index, "verdict": "unknown", "carried": False, "checks": []}
                for line in translation.lines
            ],
            "first_error": None,
            "answer_reached": False,
        }


def _object_distance(translation: Translation, problem_text: str) -> str | None:
    """The object distance, if it is positive in a formula that counts distances in front of the lens as negative."""
    if translation.topic != "optics" or re.search(r"virtual object", problem_text, re.IGNORECASE):
        return None
    mirror = re.search(r"mirror|दर्पण", problem_text, re.IGNORECASE)
    equations = [re.sub(r"\s", "", text) for text in translation.problem.equations]
    written = [re.sub(r"\s", "", f"{c.lhs}={c.rhs}") for line in translation.lines for c in line.checks]
    for symbol in translation.problem.symbols:
        if re.fullmatch(r"u(_?\d)?", symbol.name) and any(
            re.search(rf"{'' if mirror else '-'}1/{symbol.name}\b", text) for text in equations + written
        ):
            for text in equations:
                if re.match(rf"{symbol.name}=\(*[\d.]", text):
                    return symbol.name
    return None


_UNIT_SPELLINGS = {"L": "litre", "l": "litre", "Ω": "ohm", "kΩ": "kohm"}


def units_in(problem_text: str) -> list[str]:
    """The units a problem is stated in: whatever follows a number or a slash, as in `72 km/h`."""
    plain = re.sub(r"\\(?:text|mathrm|rm)\b|[\\{}$,~]", " ", problem_text).replace("μ", "u").replace("µ", "u")
    words = re.findall(r"(?:\d\s*|/\s*)([A-Za-zΩ]+)", plain)
    return sorted({name for word in words if f"u_{(name := _UNIT_SPELLINGS.get(word, word))}" in UNITS})


def _tidy(translation: Translation, steps: list[str], problem_text: str) -> Translation:
    translation.lines = _align(translation.lines, steps)
    problem = translation.problem
    problem.units = units_in(problem_text)
    if problem.condition and not re.search(r"[<>]", problem.condition):
        # An equation filed under `condition`, which is only for inequalities.
        problem.equations, problem.condition = [*problem.equations, problem.condition], ""
    if not problem.asked and not problem.condition and problem.equations:
        if problem.expected:
            problem.asked = [e.symbol for e in problem.expected]
        else:
            quantities = [s.name for s in problem.symbols if s.role == "quantity"]
            if len(quantities) == 1:
                problem.asked = quantities
    if translation.topic not in TOPICS:
        translation.topic = "other"
    return translation


def _align(lines: list[LineModel], steps: list[str]) -> list[LineModel]:
    """One entry per line, matched by the text each entry quotes.

    Models sometimes skip a line and renumber the rest, which would pin a verdict on the wrong line.
    """
    matched: dict[int, LineModel] = {}
    for least in (1.0, 0.8):
        for i, step in enumerate(steps, 1):
            unused = [line for line in lines if not any(line is used for used in matched.values())]
            if i in matched or not unused:
                continue
            likeness = {id(line): _likeness(line.written, step) for line in unused}
            best = max(unused, key=lambda line: (likeness[id(line)], -abs(line.index - i)))
            if likeness[id(best)] >= least:
                matched[i] = best
    for i, line in matched.items():
        line.index = i
    missing = [LineModel(index=i, written="", checks=[], opinion="unsure") for i in range(1, len(steps) + 1)]
    return [matched.get(line.index, line) for line in missing]


def _likeness(a: str, b: str) -> float:
    noise = r"^\s*\d+\.(?!\d)|\\(?:text|mathrm|left|right|displaystyle)(?![A-Za-z])|\\[,;:! ]|[\s$\\{}]"
    plain_a, plain_b = (re.sub(noise, "", text) for text in (a, b))
    return SequenceMatcher(None, plain_a, plain_b, autojunk=False).ratio()


def _issues(translation: Translation, report: dict[str, Any]) -> list[str]:
    issues = []
    reference = report["reference"]
    if reference["status"] == "failed":
        issues.append(f"The problem model could not be solved: {reference['reason']}.")
    if reference["expected_matches"] is False:
        found = json.dumps(reference["answers"])
        advice = (
            "`numeric` is in SI. If yours is the same amount in another unit, write that unit: 25.2*u_kJ, not 25.2."
        )
        if name := reference.get("other_sign"):
            advice = (
                f"They do give it if {name} has the opposite sign. If the formula you used takes {name} as negative by "
                "convention, give it a negative value."
            )
        issues.append(f"Solving your equations gives {found}, which is not the expected answer you listed. {advice}")
    if name := reference.get("wrong_sign"):
        issues.append(
            f"You gave {name} a positive value, but in this formula an object in front of the lens or mirror has a "
            f"negative distance. Use these signs in `equations` and work out `expected` again: {name} = -30*u_cm for "
            "30 cm, f negative for a concave mirror or lens, f positive for a convex one."
        )
    if reference["status"] == "solved" and translation.problem.asked and not reference["answers"]:
        issues.append("The equations do not determine the asked quantity.")
    opinions = {line.index: line.opinion for line in translation.lines}
    for line in translation.lines:
        if not line.written:
            issues.append(f"Line {line.index} has no entry. Every line needs its own, with `written` copied exactly.")
        if any(check.kind == "answer" and not check.values and not check.condition for check in line.checks):
            issues.append(f"Line {line.index}: the answer check is empty. Fill `values`, or `condition` for a region.")
    for step in report["steps"]:
        index = step["index"]
        for check in step["checks"]:
            if check["code"] == "unparsed":
                issues.append(f"Line {index}: {check['private'].get('reason')}.")
            elif check["private"].get("dummies"):
                names = ", ".join(check["private"]["dummies"])
                issues.append(
                    f"Line {index} uses {names}, which only exists inside the integral or sum. If the student wrote "
                    "limits on a bracket, keep them: Bracket(F, (x, a, b))."
                )
            elif check["code"] == "undetermined":
                names = ", ".join(check["private"].get("symbols", []))
                issues.append(f"Line {index} uses {names}, which the equations do not determine. Add what defines it.")
        if index == report["first_error"] and (name := step.get("other_sign")):
            issues.append(
                f"Line {index} is true if {name} has the opposite sign. If the student's formula is a standard one with "
                f"that sign convention, give {name} that sign in `equations`. If the formula is wrong, leave it."
            )
        elif step["verdict"] == "fail" and opinions[index] == "correct" and index == report["first_error"]:
            issues.append(f"Line {index}: the algebra system finds it false, but you thought it was correct.")
        if step["verdict"] == "pass" and opinions[index] == "incorrect" and report["first_error"] is None:
            issues.append(f"Line {index}: the algebra system finds it true, but you thought it was incorrect.")
    return issues


def _trustworthy(report: dict[str, Any]) -> bool:
    reference = report["reference"]
    return (
        reference["status"] != "failed"
        and reference["expected_matches"] is not False
        and not reference.get("wrong_sign")
    )


def _doubtful(report: dict[str, Any]) -> bool:
    """Too shaky to mark anyone by: no reliable solution, or a blamed line that only differs by a sign convention."""
    return not _trustworthy(report) or any(
        step.get("other_sign") and step["verdict"] == "fail" for step in report["steps"]
    )


def _quality(report: dict[str, Any]) -> tuple[bool, int]:
    settled = sum(step["verdict"] != "unknown" for step in report["steps"])
    return _trustworthy(report), settled


def _distrust_reference(report: dict[str, Any]) -> None:
    """Without reliable true values only self-contained identities can be judged, so drop the other verdicts."""
    report["reference"]["answers"] = []
    for step in report["steps"]:
        for check in step["checks"]:
            if check["kind"] in _NEEDS_PROBLEM_MODEL:
                check.update(verdict="unknown", code="no_reference", public={}, private={})
        verdicts = {c["verdict"] for c in step["checks"]}
        step["verdict"] = "fail" if "fail" in verdicts else "pass" if verdicts == {"pass"} else "unknown"
        step["carried"] = False
    report["first_error"] = next((s["index"] for s in report["steps"] if s["verdict"] == "fail"), None)
    report["answer_reached"] = False


def decide(translation: Translation, report: dict[str, Any]) -> Analysis:
    if report["first_error"] is not None:
        return Analysis("error", report["first_error"], True, translation, report)
    settled = {step["index"]: step["verdict"] for step in report["steps"]}
    for line in translation.lines:
        # Where SymPy had nothing to check, the model's opinion is all there is, and is labelled as such.
        if line.opinion == "incorrect" and settled[line.index] == "unknown":
            return Analysis("error", line.index, False, translation, report)
    if report["answer_reached"]:
        return Analysis("correct", None, True, translation, report)
    if translation.reaches_final_answer and translation.lines and settled[translation.lines[-1].index] != "fail":
        verified = all(verdict == "pass" for verdict in settled.values())
        return Analysis("correct", None, verified, translation, report)
    return Analysis("unfinished", None, "unknown" not in settled.values(), translation, report)
