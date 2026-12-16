"""The whiteboard.

A student whose answer is right gets their own working back with one line quietly broken. They find it and say why it is
wrong. A student who is stuck gets a similar problem, worked up to the step that troubles them, with a gap to fill in.

Everything is prepared in the background and checked by SymPy, so that each move on the board is answered at once. What
the student has to find stays here until they have found it.
"""

import logging
import random
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.engine.worker import EngineUnavailable, run_engine
from app.errors import AppError
from app.gemini import prompts
from app.gemini.client import GeminiClient, GeminiError, get_gemini
from app.gemini.outputs import (
    BrokenLine,
    CheckSpec,
    Gap,
    LineModel,
    ProblemModel,
    ReasonReview,
    RedPen,
    SecondGap,
    Twin,
    TwinHelp,
)
from app.models import Board, Worksheet
from app.tutor import pictures, twins
from app.tutor.analysis import engine_payload, numbered
from app.tutor.leaks import numbers_in

log = logging.getLogger("guru.boards")

DRAFTS = 3
FEWEST_LINES = 3
REASONS_ALLOWED = 3
CHOICES = 3
HELPS = 4
"""Smaller question, the step in full, the rule, a second gap. They take the place of the four hints."""


class Unsound(ValueError):
    """SymPy could not confirm a draft. The message goes back to the model, which usually puts it right."""


def kind_for(analysis: dict[str, Any]) -> str | None:
    """Which board this worksheet gets. Without true values from SymPy there is nothing to check a board against."""
    reference = analysis["report"]["reference"]
    if reference["status"] != "solved":
        return None
    if analysis["outcome"] == "correct":
        return "redpen" if analysis["verified"] else None
    return "twin" if reference["answers"] or reference["condition"] else None


# ---- preparing -----------------------------------------------------------------------------------------------------


def prepare(worksheet_id: str) -> None:
    """Background job. Without a sound board the page simply carries on with the ordinary hints."""
    with SessionLocal() as db:
        worksheet = db.get(Worksheet, worksheet_id)
        if worksheet is None or worksheet.board is None or worksheet.analysis is None:
            return
        board_id, make = worksheet.board.id, _make_red_pen if worksheet.board.kind == "redpen" else _make_twin
        db.commit()
        content = None
        try:
            content = make(get_gemini(), worksheet.problem_text, worksheet.steps, worksheet.analysis)
        except (GeminiError, EngineUnavailable, Unsound) as exc:
            log.warning("no board for worksheet %s: %s", worksheet_id, exc)
        except Exception:
            log.exception("preparing a board for worksheet %s failed", worksheet_id)
        db.expire_all()
        board = db.get(Board, board_id)  # gone if the student corrected a line and checked again meanwhile
        if board is not None:
            board.content, board.status = content, "ready" if content else "none"
            board.progress = start(board.kind)
            db.commit()
            if content and content.get("pending"):
                _finish_twin(db, worksheet_id, board_id)


def _finish_twin(db: Session, worksheet_id: str, board_id: str) -> None:
    """Writes the help and one more gap while the student is still looking at the first one."""
    worksheet = db.get(Worksheet, worksheet_id)
    board = db.get(Board, board_id)
    if worksheet is None or worksheet.analysis is None or board is None or board.content is None:
        return
    request, own_answers = _trouble(worksheet.problem_text, worksheet.steps, worksheet.analysis)
    content = board.content
    db.commit()
    for part, make in (("help", _make_help), ("second", _make_second)):
        made = None
        try:
            made = make(get_gemini(), request, content, own_answers)
        except Exception as exc:  # the board works without either of them
            log.warning("no %s for worksheet %s: %s", part, worksheet_id, type(exc).__name__)
        content = {**content, part: made, "pending": [p for p in content["pending"] if p != part]}
        db.expire_all()
        board = db.get(Board, board_id)
        if board is None:
            return
        board.content = content
        db.commit()


def start(kind: str) -> dict[str, Any]:
    if kind == "redpen":
        return {"at": "find", "round": 0, "ticked": [], "tries": []}
    return {"at": "gap", "helps": 0, "gap": [], "question": [], "second": []}


def _make_red_pen(
    gemini: GeminiClient, problem_text: str, steps: list[dict[str, Any]], analysis: dict[str, Any]
) -> dict[str, Any] | None:
    problem = ProblemModel.model_validate(analysis["problem_model"])
    lines = [LineModel.model_validate(line) for line in analysis["lines"]]
    texts = [step["text"] for step in steps]
    passing = {step["index"] for step in analysis["report"]["steps"] if step["verdict"] == "pass"}
    short = len(lines) < FEWEST_LINES or len(passing) < 2
    request = (
        f"<problem>\n{problem_text}\n</problem>\n<student_working>\n{numbered(texts)}\n</student_working>\n"
        f"Problem model, whose symbols the checks must use: {problem.model_dump_json()}\n"
        + (prompts.RED_PEN_FULLER if short else f"Lines that may be changed: {sorted(passing)}. Return lines = [].")
    )
    spare: dict[str, Any] | None = None
    for _ in range(DRAFTS):
        draft = gemini.generate(RedPen, prompts.RED_PEN, [request], thinking="low", temperature=0.6)
        if short:
            lines = [line.model_copy(update={"index": i}) for i, line in enumerate(draft.lines, 1)]
            texts = [line.written for line in lines]
            report = run_engine(engine_payload(problem, lines))
            passing = {step["index"] for step in report["steps"] if step["verdict"] == "pass"}
            if len(lines) < FEWEST_LINES or report["first_error"] is not None or not report["answer_reached"]:
                log.info("discarded a fuller working that SymPy could not confirm")
                continue
        # A changed last line is easy to spot and says little, so it is only kept for want of anything better.
        breaks = sorted(
            _sound_breaks(problem, lines, texts, passing, draft.breaks), key=lambda b: b.index == len(lines)
        )
        if breaks:
            spare = {
                "lines": [_tex(text) for text in texts] if short else texts,
                "breaks": [
                    {"line": b.index, "text": _tex(_unnumbered(b.line.written)), "why": b.why.model_dump()}
                    for b in breaks
                ],
            }
            if breaks[0].index < len(lines):
                return spare
        log.info("discarded a red pen round that SymPy could not confirm")
    return spare


def _sound_breaks(
    problem: ProblemModel, lines: list[LineModel], texts: list[str], passing: set[int], breaks: list[BrokenLine]
) -> list[BrokenLine]:
    """Breaks where SymPy finds exactly the changed line false, with every other line judged as it was before."""
    sound: list[BrokenLine] = []
    for item in breaks:
        taken = {b.index for b in sound}
        if item.index not in passing or item.index in taken or _same(item.line.written, texts[item.index - 1]):
            continue
        item.line.index = item.index
        report = run_engine(
            engine_payload(problem, [item.line if line.index == item.index else line for line in lines])
        )
        verdicts = {step["index"]: step["verdict"] for step in report["steps"]}
        excused = {step["index"] for step in report["steps"] if step["verdict"] == "pass" and step["other_sign"]}
        false = {index for index, verdict in verdicts.items() if verdict == "fail"}
        # A line that only passes beside a right answer (`a = -g` where the model has `a = g`) says nothing about this one.
        false -= {index for index in false - {item.index} if _needs_company(problem, lines, index)}
        if item.index in excused and _contradicts_answer(problem, item.line):
            false.add(item.index)
        if false == {item.index} and all(verdicts[index] != "unknown" for index in passing):
            sound.append(item)
    return sound


def _contradicts_answer(problem: ProblemModel, line: LineModel) -> bool:
    """Marking is kind to a student who counts down as positive. `0 = 20^2 + 2*10*h` is still false beside `h = 20`,
    but a formula with more letters in it may be a fair choice of signs."""
    words = {word for check in line.checks for word in re.findall(r"[A-Za-z_]\w*", f"{check.lhs} {check.rhs}")}
    return words & {symbol.name for symbol in problem.symbols} <= set(problem.asked)


def _needs_company(problem: ProblemModel, lines: list[LineModel], index: int) -> bool:
    alone = [line for line in lines if line.index == index]
    return bool(run_engine(engine_payload(problem, alone))["first_error"])


def _unnumbered(text: str) -> str:
    """`2. 0 = 20^2` copied together with its line number."""
    return re.sub(r"^\s*\d{1,2}[.)]\s+(?=\S)", "", text)


def _same(a: str, b: str) -> bool:
    return "".join(a.replace("$", "").split()) == "".join(b.replace("$", "").split())


def _trouble(problem_text: str, steps: list[dict[str, Any]], analysis: dict[str, Any]) -> tuple[str, list[float]]:
    """What the model is told about the student's own problem, and the answers that a board must not repeat."""
    wrong = analysis["error_step"]
    if not analysis["verified"] and analysis["report"]["first_error"] is None:
        trouble = "They do not know how to start solving this problem. Guide them through the key first step."
    elif wrong:
        trouble = f"The step that troubles them is line {wrong}, which is wrong. The lines before it are right."
    else:
        trouble = "Every line so far is right, but they do not know the next step. That is the step that troubles them."
    request = (
        f"<problem>\n{problem_text}\n</problem>\n"
        f"<student_working>\n{numbered([step['text'] for step in steps])}\n</student_working>\n{trouble}"
    )
    answers = _numeric(analysis["report"])
    # Problems that lose the root 0 all share it, and it is not what gives their answer away.
    answers = [answer for answer in answers if answer != 0] or answers
    if answers:
        listed = ", ".join(f"{answer:g}" for answer in answers)
        request += f"\nThe final answer to any problem you write must be different from {listed}."
    return request, answers


def _make_twin(
    gemini: GeminiClient, problem_text: str, steps: list[dict[str, Any]], analysis: dict[str, Any]
) -> dict[str, Any]:
    request, own_answers = _trouble(problem_text, steps, analysis)
    if known := twins.ready_made(analysis, own_answers):
        return known

    def attempt(request: str) -> dict[str, Any]:
        twin = gemini.generate(Twin, prompts.TWIN, [request], thinking="low", temperature=0.6)
        random.shuffle(twin.gap.choices)
        right = _checked_gap(twin.problem, twin.lines, twin.gap, own_answers)
        return {
            "problem_text": twin.problem_text.model_dump(),
            "lines": [_tex(line.written) for line in twin.lines],
            "gap": _gap_json(twin.gap, right),
            "picture": None,
            "problem": twin.problem.model_dump(),
            "help": None,
            "second": None,
            "pending": ["help", "second"],
        }

    return _first_sound(attempt, request)


def _make_help(gemini: GeminiClient, request: str, twin: dict[str, Any], own_answers: list[float]) -> dict[str, Any]:
    problem = ProblemModel.model_validate(twin["problem"])
    gap = twin["gap"]
    asked = (
        f"The similar problem: {twin['problem_text']['en']}\nWorking so far: {'; '.join(twin['lines'])}\n"
        f"The line with the gap: {gap['shown']}. What goes in the gap: {gap['choices'][gap['right']]['value']}\n"
        f"Problem model, whose symbols the check must use: {problem.model_dump_json()}"
    )

    def attempt(request: str) -> dict[str, Any]:
        draft = gemini.generate(TwinHelp, prompts.TWIN_HELP, [request], thinking="low", temperature=0.5)
        draft.step.index = 1
        if run_engine(engine_payload(problem, [draft.step]))["first_error"] is not None:
            raise Unsound(f"the step {draft.step.written} is not true")
        if not 0 <= draft.question.best < len(draft.question.options):
            raise Unsound("`best` has to be 0, 1 or 2")
        return {**draft.model_dump(exclude={"step"}), "step": _tex(draft.step.written)}

    return _until_sound(attempt, asked)


def _make_second(gemini: GeminiClient, request: str, twin: dict[str, Any], own_answers: list[float]) -> dict[str, Any]:
    asked = (
        f"{request}\nThe similar problem they have just worked on: {twin['problem_text']['en']}\n"
        f"The line with the gap in it was: {twin['gap']['shown']}. Use different numbers."
    )

    def attempt(request: str) -> dict[str, Any]:
        second = gemini.generate(SecondGap, prompts.SECOND_GAP, [request], thinking="low", temperature=0.6)
        random.shuffle(second.gap.choices)
        right = _checked_gap(second.problem, second.lines, second.gap, own_answers)
        return {
            "problem_text": second.problem_text.model_dump(),
            "lines": [_tex(line.written) for line in second.lines],
            "gap": _gap_json(second.gap, right),
        }

    return _until_sound(attempt, asked)


def _first_sound(attempt: Callable[[str], dict[str, Any]], request: str) -> dict[str, Any]:
    """Two drafts side by side. About half of them turn out unsound, and the student is waiting for this one."""
    pool = ThreadPoolExecutor(2)
    drafts = [pool.submit(_until_sound, attempt, request) for _ in range(2)]
    pool.shutdown(wait=False)  # the slower draft is left to finish on its own
    sound = (draft for draft in as_completed(drafts) if draft.exception() is None)
    return next(sound, drafts[0]).result()


def _until_sound(attempt: Callable[[str], dict[str, Any]], request: str) -> dict[str, Any]:
    asked = request
    for _ in range(DRAFTS - 1):
        try:
            return attempt(asked)
        except Unsound as exc:
            log.info("discarded a draft: %s", exc)
            asked = f"{request}\n\nYour last draft could not be used: {exc}. Write a new one that avoids this."
    return attempt(asked)


def _checked_gap(problem: ProblemModel, lines: list[LineModel], gap: Gap, own_answers: list[float]) -> int:
    """Which choice is right. SymPy has to find exactly one choice true."""
    _tidy_gap(gap)
    if gap.claim.count(pictures.BLANK) != 1 or gap.shown.count(r"\square") != 1:
        raise Unsound(r"`shown` needs one \square, and `claim` needs the word BLANK once")
    if len({c.engine.replace(" ", "") for c in gap.choices}) != len(gap.choices):
        raise Unsound("the choices have to be different")
    # `x = 3` is a fair step in a problem that also has x = 0, so failing a strict reading, one case is enough.
    filled = [
        LineModel(index=0, written="", opinion="unsure", checks=[_claim(gap.claim, c.engine, any_case=loose)])
        for loose in (False, True)
        for c in gap.choices
    ]
    # Models like to carry on into the line with the gap, or past it. The working has to stop before that.
    end = next((i for i, line in enumerate(lines) if r"\square" in line.written or "BLANK" in line.written), len(lines))
    del lines[end:]
    everything = [*lines, *filled]
    for index, line in enumerate(everything, 1):
        line.index = index
    report = run_engine(engine_payload(problem, everything))
    reference = report["reference"]
    if reference["status"] != "solved":
        raise Unsound(f"the problem model could not be solved ({reference['reason'] or 'no equations'})")
    if reference["expected_matches"] is False:
        raise Unsound("solving your equations does not give the answer in `expected`")
    results = [step["verdict"] for step in report["steps"][len(lines) :]]
    strict, loose = results[: len(gap.choices)], results[len(gap.choices) :]
    verdicts = strict if strict.count("pass") == 1 else loose
    end = next((i for i, step in enumerate(report["steps"][: len(lines)]) if step["verdict"] == "fail"), len(lines))
    if end == 0 and lines:
        raise Unsound(f"the line {lines[0].written} is false for this problem")
    del lines[end:]
    if sorted(verdicts) != ["fail", "fail", "pass"]:
        found = "; ".join(
            f"{c.engine}: {dict(zip(('pass', 'fail', 'unknown'), ('true', 'false', 'could not be checked'), strict=True))[v]}"
            for c, v in zip(gap.choices, verdicts, strict=True)
        )
        raise Unsound(f"exactly one choice must make {gap.claim} true, but the algebra system finds {found}")
    answers = _numeric(report)
    if any(abs(a - b) <= 0.004 * max(abs(a), abs(b), 1e-9) for a in answers for b in own_answers):
        raise Unsound("its final answer is the one to avoid. Change the given values, angles included")
    return verdicts.index("pass")


def _numeric(report: dict[str, Any]) -> list[float]:
    values = []
    for answer in report["reference"]["answers"]:
        for number in answer["numeric"]:
            values += sorted(numbers_in(str(number)))[:1]
    return values


_SIGNS = {
    "+": "+",
    "-": "-",
    "−": "-",
    "–": "-",
    "\\times": "*",
    "\\cdot": "*",
    "×": "*",
    "*": "*",
    "\\div": "/",
    "÷": "/",
}
_SIGNS |= {
    "<": "<",
    ">": ">",
    "\\lt": "<",
    "\\gt": ">",
    "\\le": "<=",
    "\\leq": "<=",
    "\\ge": ">=",
    "\\geq": ">=",
    "=": "=",
}


def _tidy_gap(gap: Gap) -> None:
    """Small slips in notation that say nothing about whether the maths is right."""
    gap.shown = re.sub(r"\\(?:Box|boxed\{\s*\}|_+)|BLANK|_{2,}|□", r"\\square", gap.shown.replace("$", ""))
    gap.claim = re.sub(r"\\(?:square|Box)|□|_{2,}", pictures.BLANK, gap.claim.replace("$", ""))
    gap.claim = re.sub(r"\\[;,: !]", " ", gap.claim)
    for choice in gap.choices:
        choice.value = choice.value.replace("$", "").strip()
        sign = re.sub(r"\\text\{\s*(.*?)\s*\}", r"\1", choice.value).strip()
        if sign in _SIGNS:
            # The sign the student sees is the one that gets checked, whatever the model wrote beside it.
            choice.engine = _SIGNS[sign]
            choice.value = {"*": r"\times", "/": r"\div", "<=": r"\le", ">=": r"\ge"}.get(choice.engine, choice.engine)


def _claim(claim: str, piece: str, *, any_case: bool) -> CheckSpec:
    text = pictures.fill(claim, piece).strip()
    if re.search(r"[<>]", text):
        return CheckSpec(kind="answer", condition=text)
    cases = [part.partition("=") for part in re.split(r"\bor\b", text)]
    if len(cases) > 1:
        return CheckSpec(kind="answer", symbol=cases[0][0].strip(), values=[value.strip() for _, _, value in cases])
    return CheckSpec(kind="equation", lhs=cases[0][0].strip(), rhs=cases[0][2].strip(), any_case=any_case)


def _tex(text: str) -> str:
    """Marks a line as maths when the model has left out the dollar signs, and uses a proper multiplication sign."""
    if re.search(r"\bu_[a-z]|\*\*", text):
        raise Unsound(f"`{text}` is not how it would be written on a whiteboard. Use LaTeX in `written`")
    if "$" not in text and "\\" in text:
        text = f"${text}$"
    return text.replace("*", r"\times ") if "$" in text else text


def _gap_json(gap: Gap, right: int) -> dict[str, Any]:
    return {
        "shown": gap.shown,
        "choices": [{"value": c.value, "says": c.says.model_dump()} for c in gap.choices],
        "right": right,
    }


# ---- the student's view ----------------------------------------------------------------------------------------------


def describe(board: Board | None) -> dict[str, Any] | None:
    if board is None or board.status == "none":
        return None
    if board.status == "preparing" or board.content is None:
        return {"kind": board.kind, "status": "preparing"}
    view = _describe_red_pen if board.kind == "redpen" else _describe_twin
    return {"kind": board.kind, "status": "ready", "passed": board.passed, **view(board.content, board.progress)}


def _describe_red_pen(content: dict[str, Any], progress: dict[str, Any]) -> dict[str, Any]:
    broken = content["breaks"][progress["round"]]
    lines = list(content["lines"])
    original, lines[broken["line"] - 1] = lines[broken["line"] - 1], broken["text"]
    found, over = progress["at"] != "find", progress["at"] in ("done", "shown")
    return {
        "at": progress["at"],
        "lines": lines,
        "ticked": progress["ticked"],
        "found": broken["line"] if found else None,
        "tries": progress["tries"],
        "tries_left": REASONS_ALLOWED - len(progress["tries"]),
        "original": original if over else None,
        "why": broken["why"] if over else None,
        "another": progress["at"] == "shown" and progress["round"] + 1 < len(content["breaks"]),
    }


def _describe_twin(content: dict[str, Any], progress: dict[str, Any]) -> dict[str, Any]:
    helps, at = progress["helps"], progress["at"]
    solved = at in ("second", "own")
    second, extra = content["second"], content["help"]
    question = extra["question"] if extra and helps >= 1 else None
    return {
        "at": at,
        "helps": helps,
        "writing": bool(content["pending"]),
        "problem_text": content["problem_text"],
        "lines": content["lines"],
        "gap": _describe_gap(content["gap"], progress["gap"], solved, content["picture"]),
        "picture": _opening(content["picture"]),
        "question": {
            "ask": question["ask"],
            "options": question["options"],
            "picked": progress["question"],
            "best": question["best"] if at != "question" else None,
        }
        if question
        else None,
        "step": {"line": extra["step"], "why": extra["step_why"]} if extra and helps >= 2 else None,
        "rule": extra["rule"] if extra and (solved or helps >= 3) else None,
        "second": {
            "problem_text": second["problem_text"],
            "lines": second["lines"],
            "gap": _describe_gap(second["gap"], progress["second"], at == "own", None),
        }
        if second and (at == "second" or progress["second"])
        else None,
    }


def _opening(picture: dict[str, Any] | None) -> dict[str, Any] | None:
    """The picture before any choice. What each choice does to it is sent once that choice has been made."""
    return {key: value for key, value in picture.items() if key != "after"} if picture else None


def _describe_gap(
    gap: dict[str, Any], picked: list[int], solved: bool, picture: dict[str, Any] | None
) -> dict[str, Any]:
    known = {*picked, *([gap["right"]] if solved else [])}
    return {
        "shown": gap["shown"],
        "choices": [
            {
                "value": choice["value"],
                "says": choice["says"] if i in known else None,
                "right": i == gap["right"] if i in known else None,
                "after": picture["after"][i] if picture and i in known else None,
            }
            for i, choice in enumerate(gap["choices"])
        ],
        "picked": picked,
    }


# ---- moves: finding the broken line ------------------------------------------------------------------------------------


def _open(worksheet: Worksheet, kind: str, *at: str) -> tuple[Board, dict[str, Any], dict[str, Any]]:
    board = worksheet.board
    if board is None or board.kind != kind or board.status != "ready" or board.content is None:
        raise AppError(409, "not_open", "There is no board to work on here.")
    if board.progress["at"] not in at:
        raise AppError(409, "not_open", "The board has moved on.")
    return board, board.content, dict(board.progress)


def pick_line(db: Session, worksheet: Worksheet, line: int) -> None:
    board, content, progress = _open(worksheet, "redpen", "find")
    if not 1 <= line <= len(content["lines"]):
        raise AppError(422, "invalid", "There is no such line.")
    if line == content["breaks"][progress["round"]]["line"]:
        progress["at"] = "explain"
    elif line not in progress["ticked"]:
        progress["ticked"] = [*progress["ticked"], line]
    board.progress = progress
    db.commit()


NOT_JUDGED = {
    "en": "The tutor is too busy to read this just now. Here is the reason, so compare it with yours.",
    "hi": "शिक्षक अभी बहुत व्यस्त है और इसे पढ़ नहीं पा रहा। कारण यह है, इसे अपने कारण से मिलाइए।",
}


def give_reason(db: Session, worksheet: Worksheet, text: str, language: str) -> None:
    board, content, progress = _open(worksheet, "redpen", "explain")
    broken = content["breaks"][progress["round"]]
    request = (
        f"<problem>\n{worksheet.problem_text}\n</problem>\n"
        f"The line as it should be: {content['lines'][broken['line'] - 1]}\n"
        f"The line that was shown: {broken['text']}\n"
        f"Why it is wrong: {broken['why']['en']}\n"
        f"Earlier tries: {[t['text'] for t in progress['tries']] or 'none'}\n"
        f"<student_reason>\n{text}\n</student_reason>\n"
        f"Reply in {prompts.LANGUAGE_NAMES[language]}."
    )
    review = None
    try:
        review = get_gemini().generate(ReasonReview, prompts.JUDGE_REASON, [request], thinking="low")
    except GeminiError:
        # The ready problems have to run to the end without the model, so the student compares the reasons themselves.
        if worksheet.example is None:
            raise
    db.refresh(board, ["progress"])
    board, content, progress = _open(worksheet, "redpen", "explain")
    understood = review is not None and review.understood
    reply = review.reply if review else NOT_JUDGED[language]
    progress["tries"] = [*progress["tries"], {"text": text, "reply": reply, "understood": understood}]
    if understood:
        progress["at"], board.passed = "done", True
    elif review is None or len(progress["tries"]) >= REASONS_ALLOWED:
        progress["at"] = "shown"
    board.progress = progress
    db.commit()


def another_round(db: Session, worksheet: Worksheet) -> None:
    board, content, progress = _open(worksheet, "redpen", "shown")
    if progress["round"] + 1 >= len(content["breaks"]):
        raise AppError(409, "not_open", "There are no more rounds for this problem.")
    board.progress = {**start("redpen"), "round": progress["round"] + 1}
    db.commit()


# ---- moves: the similar problem ----------------------------------------------------------------------------------------


def choose(db: Session, worksheet: Worksheet, part: str, choice: int | None) -> None:
    """One move on the similar problem. `choice` is None for "I am not sure", which opens the next bit of help."""
    board, content, progress = _open(worksheet, "twin", part)
    if choice is not None and not 0 <= choice < CHOICES:
        raise AppError(422, "invalid", "There is no such choice.")
    if choice is not None and choice not in progress[part]:
        progress[part] = [*progress[part], choice]
    {"gap": _at_gap, "question": _at_question, "second": _at_second}[part](content, progress, choice)
    _save_twin(db, worksheet, board, progress)


def _at_gap(content: dict[str, Any], progress: dict[str, Any], choice: int | None) -> None:
    if choice == content["gap"]["right"]:
        # Right first time: the idea is there, so go straight back to their own line.
        progress["at"] = "second" if progress["helps"] and content["second"] else "own"
    elif content["help"] is None:
        if not content["pending"] and (choice is None or len(progress["gap"]) >= CHOICES - 1):
            _leave_gap(content, progress)
    elif progress["helps"] == 0:
        progress["helps"], progress["at"] = 1, "question"
    elif progress["helps"] == 1:
        progress["helps"] = 2
    else:
        _leave_gap(content, progress)


def _leave_gap(content: dict[str, Any], progress: dict[str, Any]) -> None:
    """Everything about the first gap has been shown. The second one is where they do it alone."""
    progress["helps"], progress["at"] = (3, "second") if content["second"] else (HELPS, "own")


def _at_question(content: dict[str, Any], progress: dict[str, Any], choice: int | None) -> None:
    progress["at"] = "gap"
    if choice != content["help"]["question"]["best"]:
        progress["helps"] = 2


def _at_second(content: dict[str, Any], progress: dict[str, Any], choice: int | None) -> None:
    if choice == content["second"]["gap"]["right"]:
        progress["at"] = "own"
    elif choice is None or len(progress["second"]) >= 2:
        progress["helps"], progress["at"] = HELPS, "own"


def more_help(db: Session, worksheet: Worksheet) -> None:
    """Still stuck on their own line after the board: open the next bit of help that they have not seen."""
    board, content, progress = _open(worksheet, "twin", "own")
    progress["helps"] = min(progress["helps"] + 1, HELPS)
    if progress["helps"] == 3:
        progress["helps"] = HELPS  # the rule is already on the board by now
    if progress["helps"] == HELPS and content["second"] and not progress["second"]:
        progress["at"] = "second"
    _save_twin(db, worksheet, board, progress)


def _save_twin(db: Session, worksheet: Worksheet, board: Board, progress: dict[str, Any]) -> None:
    board.progress = progress
    board.passed = progress["at"] == "own"
    if worksheet.status == "tutoring":
        worksheet.hints_used = max(worksheet.hints_used, progress["helps"])
    db.commit()
