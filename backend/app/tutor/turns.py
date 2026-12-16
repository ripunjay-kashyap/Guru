"""The Socratic conversation: hints, tries, questions, and the lock on the answer."""

import logging
import re
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.engine.worker import EngineUnavailable, run_engine
from app.errors import AppError
from app.gemini import prompts
from app.gemini.client import GeminiError, get_gemini
from app.gemini.outputs import (
    AttemptReview,
    CheckSpec,
    PracticeProblem,
    ProblemModel,
    Reply,
    WorkedSolution,
)
from app.models import Mistake, Turn, Worksheet
from app.tutor import typed
from app.tutor.analysis import engine_payload, numbered
from app.tutor.jobs import guard_for
from app.tutor.leaks import FALLBACK_HINTS, FALLBACK_REPLY

log = logging.getLogger("guru.turns")

ATTEMPTS_TO_UNLOCK = 3
HINT_COUNT = 4

Verdict = Literal["solved", "step_ok", "wrong", "unclear", "not_counted"]


def can_reveal(worksheet: Worksheet) -> bool:
    """The one rule that protects the answer. Everything that returns a solution goes through here."""
    if worksheet.assignment_id:
        return False
    if worksheet.status in ("solved", "revealed"):
        return True
    return worksheet.status == "tutoring" and (
        worksheet.attempts >= ATTEMPTS_TO_UNLOCK or worksheet.hints_used >= HINT_COUNT
    )


def require_tutoring(worksheet: Worksheet) -> dict[str, Any]:
    if worksheet.status != "tutoring" or worksheet.analysis is None:
        raise AppError(409, "not_open", "This problem is not waiting for a try.")
    return worksheet.analysis


def add_turn(db: Session, worksheet: Worksheet, kind: str, text: dict[str, str], **meta: Any) -> Turn:
    turn = Turn(kind=kind, text=text, meta=meta, position=len(worksheet.turns) + 1)
    worksheet.turns.append(turn)
    return turn


# ---- hints -------------------------------------------------------------------------------------------------------


def give_hint(db: Session, worksheet: Worksheet, level: int) -> None:
    """`level` is the hint being asked for, so that a double click cannot use up two."""
    analysis = require_tutoring(worksheet)
    if level <= worksheet.hints_used:
        return
    if level != worksheet.hints_used + 1 or level > HINT_COUNT:
        raise AppError(409, "hint_order", "Hints open one at a time.")
    worksheet.hints_used = level
    add_turn(db, worksheet, "hint", analysis.get("hints", FALLBACK_HINTS)[level - 1], level=level)
    db.commit()


# ---- tries -------------------------------------------------------------------------------------------------------


def review_attempt(db: Session, worksheet: Worksheet, text: str, language: str) -> None:
    analysis = require_tutoring(worksheet)
    lines = [step["text"] for step in worksheet.steps]
    earlier = [next(iter(t.text.values())) for t in worksheet.turns if t.kind == "attempt"]
    add_turn(db, worksheet, "attempt", {language: text})
    if _squash(text) in {_squash(t) for t in [*earlier, *lines]}:
        message = {
            "en": "You have already written this line. Change something and send it again.",
            "hi": "यह पंक्ति आप पहले ही लिख चुके हैं। कुछ बदलकर फिर भेजिए।",
        }
        add_turn(db, worksheet, "feedback", message, verdict="not_counted", verified=False, counted=False)
        db.commit()
        return

    problem = ProblemModel.model_validate(analysis["problem_model"])
    trusted = bool(analysis["report"]["reference"]["answers"])
    simple = typed.read(text, problem, language) if trusted else None
    judged = judge_attempt(problem, simple, trusted) if simple else None
    if simple and judged and judged in (("solved", True), ("step_ok", True)):
        review, (verdict, verified) = simple, judged
    else:
        request = (
            f"{_context(worksheet)}\n"
            f"Problem model: {problem.model_dump_json(exclude={'expected'})}\n"
            f"Earlier tries: {earlier or 'none'}\n"
            f"<student_try>\n{text}\n</student_try>\n"
            f"Write the replies in {prompts.LANGUAGE_NAMES[language]}."
        )
        try:
            review = get_gemini().generate(AttemptReview, prompts.REVIEW_ATTEMPT, [request], thinking="medium")
            verdict, verified = judge_attempt(problem, review, trusted)
        except GeminiError:
            # The algebra does not need the model. Only a reply written for this very mistake does.
            if not simple or judged != ("wrong", True):
                raise
            review, (verdict, verified) = simple, judged
    counted = verdict != "not_counted"
    reply = {
        "solved": review.reply_if_final_correct,
        "step_ok": review.reply_if_step_correct,
    }.get(verdict, review.reply_if_wrong)
    if verdict != "solved" and guard_for(worksheet.problem_text, [*lines, text], analysis).leaks(reply):
        reply = FALLBACK_REPLY[language]

    # The model call took a while: make sure nothing else finished this problem in the meantime.
    db.refresh(worksheet, ["status", "attempts"])
    if worksheet.status == "tutoring":
        worksheet.attempts += int(counted)
        if verdict == "solved":
            worksheet.status = "solved"
    add_turn(db, worksheet, "feedback", {language: reply}, verdict=verdict, verified=verified, counted=counted)
    db.commit()


def judge_attempt(problem: ProblemModel, review: AttemptReview, trusted: bool) -> tuple[Verdict, bool]:
    """What the try amounts to, and whether SymPy (rather than the model) decided it."""
    if not review.is_attempt or not review.lines:
        return "not_counted", False
    if review.gives_final_answer:
        for line in review.lines:
            line.checks = [_as_answer(check, problem) for check in line.checks]
    opinions = [line.opinion for line in review.lines]
    try:
        report = run_engine(engine_payload(problem, review.lines))
    except EngineUnavailable:
        report = None
    checks = [c for step in report["steps"] for c in step["checks"]] if report else []
    verdicts = {c["verdict"] for c in checks}
    if "fail" in verdicts and (trusted or any(c["verdict"] == "fail" and c["kind"] == "identity" for c in checks)):
        return "wrong", True
    if verdicts == {"pass"} and trusted:
        answered = {
            spec.symbol
            for line, step in zip(review.lines, report["steps"] if report else [], strict=True)
            for spec, check in zip(line.checks, step["checks"], strict=True)
            if check["kind"] == "answer" and check["verdict"] == "pass"
        }
        inequality = bool(problem.condition) and any(c["kind"] == "answer" for c in checks)
        if inequality or (problem.asked and set(problem.asked) <= answered):
            return "solved", True
        return "step_ok", True
    if "incorrect" in opinions:
        return "wrong", False
    if all(opinion == "correct" for opinion in opinions):
        return ("solved" if review.gives_final_answer else "step_ok"), False
    return "unclear", False


def _as_answer(check: CheckSpec, problem: ProblemModel) -> CheckSpec:
    """`a = -4` sent as a final answer is an answer, even when it was translated as a plain equation."""
    unfinished = re.search(r"\b(Integral|Derivative|Limit|Sum|Product)\b", check.rhs)
    if check.kind == "equation" and check.lhs.strip() in problem.asked and not unfinished:
        return CheckSpec(kind="answer", symbol=check.lhs.strip(), values=[check.rhs], approx=check.approx)
    return check


def _squash(text: str) -> str:
    return re.sub(r"[\s$]|\\left|\\right", "", text).lower()


# ---- questions ---------------------------------------------------------------------------------------------------


def answer_question(db: Session, worksheet: Worksheet, text: str, language: str) -> None:
    if worksheet.analysis is None or worksheet.status not in ("tutoring", "solved", "revealed"):
        raise AppError(409, "not_open", "This problem is not ready for questions yet.")
    unlocked = worksheet.status in ("solved", "revealed")
    recent = "\n".join(f"{turn.kind}: {next(iter(turn.text.values()))}" for turn in worksheet.turns[-10:])
    request = (
        f"{_context(worksheet)}\nConversation so far:\n{recent or 'none'}\n"
        f"<student_question>\n{text}\n</student_question>\n"
        f"Reply in {prompts.LANGUAGE_NAMES[language]}."
    )
    system = prompts.CHAT_OPEN if unlocked else prompts.CHAT_LOCKED
    reply = get_gemini().generate(Reply, system, [request], thinking="low", temperature=0.5).reply
    if not unlocked:
        guard = guard_for(worksheet.problem_text, [s["text"] for s in worksheet.steps], worksheet.analysis)
        if guard.leaks(reply):
            log.info("reply gave away the answer, rewriting")
            again = f"{request}\nYour first reply gave away the answer. Write it again without it: {reply}"
            reply = get_gemini().generate(Reply, system, [again], thinking="low", temperature=0.5).reply
        if guard.leaks(reply):
            reply = FALLBACK_REPLY[language]
    add_turn(db, worksheet, "question", {language: text})
    add_turn(db, worksheet, "reply", {language: reply})
    db.commit()


def _context(worksheet: Worksheet) -> str:
    analysis = worksheet.analysis or {}
    lines = [step["text"] for step in worksheet.steps]
    marked = f"The first wrong line is line {analysis['error_step']}." if analysis.get("error_step") else ""
    told = f" What they were told: {analysis['headline']['en']} {analysis['why']['en']}" if "why" in analysis else ""
    return (
        f"<problem>\n{worksheet.problem_text}\n</problem>\n"
        f"<student_working>\n{numbered(lines)}\n</student_working>\n{marked}{told}"
    )


# ---- the answer --------------------------------------------------------------------------------------------------


def reveal(db: Session, worksheet: Worksheet) -> None:
    if worksheet.assignment_id:
        raise AppError(403, "assigned", "Your teacher set this problem, so its answer stays closed.")
    if not can_reveal(worksheet):
        raise AppError(
            403,
            "locked",
            "The solution opens after 3 tries or all the hints.",
            attempts=worksheet.attempts,
            hints_used=worksheet.hints_used,
        )
    if worksheet.status == "tutoring":
        worksheet.status = "revealed"
        db.commit()
    if worksheet.solution is None:
        analysis = worksheet.analysis or {}
        answers = analysis["report"]["reference"]["answers"]
        known = "; ".join(f"{a['symbol']} = {', '.join(a['latex'])}" for a in answers)
        region = analysis["report"]["reference"]["condition"]
        request = (
            f"{_context(worksheet)}\n"
            f"Final answer from the algebra system: {known or region or 'not available, work it out carefully'}"
        )
        worksheet.solution = (
            get_gemini().generate(WorkedSolution, prompts.SOLVE, [request], thinking="medium").model_dump()
        )
        db.commit()


# ---- practice ----------------------------------------------------------------------------------------------------


def make_practice(db: Session, worksheet: Worksheet, language: str) -> Worksheet:
    if worksheet.status not in ("solved", "revealed"):
        raise AppError(409, "not_open", "Finish this problem first.")
    mistake = db.scalar(select(Mistake).where(Mistake.worksheet_id == worksheet.id))
    focus = f"The student's mistake: {mistake.summary['en']}" if mistake else "The student solved this correctly."
    request = f"<problem>\n{worksheet.problem_text}\n</problem>\n{focus}"
    system = prompts.PRACTISE.replace("{language}", prompts.LANGUAGE_NAMES[language])
    for _ in range(3):
        draft = get_gemini().generate(PracticeProblem, system, [request], thinking="medium", temperature=0.8)
        if is_sound(draft.problem):
            practice = Worksheet(
                student_id=worksheet.student_id,
                class_id=worksheet.class_id,
                parent_id=worksheet.id,
                status="review",
                problem_text=draft.problem_text.strip(),
                steps=[],
                subject=worksheet.subject,
                topic=worksheet.topic,
            )
            db.add(practice)
            db.commit()
            return practice
        log.info("discarded a practice problem that SymPy could not confirm")
    raise AppError(503, "ai_busy", "Could not make a practice problem just now.")


def is_sound(problem: ProblemModel) -> bool:
    """SymPy can solve it and agrees with the answer the model had in mind."""
    try:
        reference = run_engine(engine_payload(problem, []))["reference"]
    except EngineUnavailable:
        return False
    if problem.condition:
        return bool(reference["status"] == "solved")
    return reference["status"] == "solved" and reference["expected_matches"] is True
