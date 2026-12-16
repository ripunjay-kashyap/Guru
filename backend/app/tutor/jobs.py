"""Background work for a worksheet: reading the photos, then checking the working."""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.engine.worker import EngineUnavailable
from app.errors import AppError
from app.gemini import prompts
from app.gemini.client import GeminiClient, GeminiRefused, GeminiUnavailable, ImagePart, get_gemini
from app.gemini.outputs import Explanation, HintRewrite, Reading
from app.models import Board, Image, Misconception, Mistake, Turn, Worksheet
from app.taxonomy import MISCONCEPTIONS
from app.tutor import boards
from app.tutor.analysis import analyse, numbered
from app.tutor.leaks import FALLBACK_HINTS, LeakGuard

log = logging.getLogger("guru.jobs")

MAX_STEPS = 30
_pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="worksheet")


def submit(job: Callable[[str], None], worksheet_id: str) -> None:
    _pool.submit(job, worksheet_id)


def recover_interrupted() -> None:
    """A restart loses running jobs. Mark them failed so the student sees "try again" and not an endless spinner."""
    with SessionLocal() as db:
        for status, phase in (("reading", "reading"), ("checking", "checking")):
            db.execute(
                update(Worksheet)
                .where(Worksheet.status == status)
                .values(status="failed", failed_phase=phase, error_code="interrupted", stage=None)
            )
        db.execute(
            update(Worksheet).where(Worksheet.stage == "explaining").values(stage=None, error_code="interrupted")
        )
        db.execute(update(Board).where(Board.status == "preparing").values(status="none"))
        db.commit()


def read_photos(worksheet_id: str) -> None:
    _run(worksheet_id, "reading", _read_photos)


def check_working(worksheet_id: str) -> None:
    _run(worksheet_id, "checking", _check_working)


def explain_working(worksheet_id: str) -> None:
    _run(worksheet_id, "explaining", _explain_working)


def _run(worksheet_id: str, phase: str, job: Callable[[Session, Worksheet], None]) -> None:
    with SessionLocal() as db:
        worksheet = db.get(Worksheet, worksheet_id)
        if worksheet is None:
            return
        try:
            job(db, worksheet)
            db.commit()
            return
        except AppError as exc:
            code = exc.code
        except GeminiRefused:
            code = "refused"
        except GeminiUnavailable:
            code = "ai_busy"
        except EngineUnavailable:
            code = "engine_busy"
        except Exception:
            log.exception("worksheet %s failed while %s", worksheet_id, phase)
            code = "internal"
        db.rollback()
        worksheet = db.get(Worksheet, worksheet_id)
        if worksheet is not None and phase == "explaining":
            # The marks on the lines stand. Only the words are missing, and they can be asked for again.
            if worksheet.stage == "explaining":
                worksheet.stage, worksheet.error_code = None, code
                db.commit()
        elif worksheet is not None:
            worksheet.status, worksheet.stage = "failed", None
            worksheet.failed_phase, worksheet.error_code = phase, code
            db.commit()


def _set_stage(db: Session, worksheet: Worksheet, stage: str) -> None:
    worksheet.stage = stage
    db.commit()


# ---- reading -----------------------------------------------------------------------------------------------------


def _read_photos(db: Session, worksheet: Worksheet) -> None:
    parts: list[str | ImagePart] = []
    if worksheet.problem_image_id:
        parts += ["Photo of the problem:", _image(db, worksheet.problem_image_id)]
    else:
        parts.append(f"<problem>\n{worksheet.problem_text}\n</problem>\nCopy this into problem_text unchanged.")
    if worksheet.work_image_id:
        parts += ["Photo of the student's working:", _image(db, worksheet.work_image_id)]
    elif worksheet.steps:
        parts.append("The student's working was typed separately. Return lines = [].")
    else:
        parts.append("The student's working, if there is any, is in the same photo.")

    reading = get_gemini().generate(Reading, prompts.READ_PHOTO, parts, thinking="low", temperature=0.0)
    if not reading.readable:
        raise AppError(422, "unreadable_photo", "unreadable")
    if not reading.is_math_or_physics:
        raise AppError(422, "not_a_problem", "not a maths or physics problem")
    if not worksheet.problem_text:
        worksheet.problem_text = reading.problem_text.strip()
    if not worksheet.problem_text:
        raise AppError(422, "no_problem_found", "no problem found")
    if not worksheet.steps:
        worksheet.steps = [
            {"text": line.text.strip(), "unsure": line.unsure} for line in reading.lines if line.text.strip()
        ][:MAX_STEPS]
    worksheet.status, worksheet.stage = "review", None


def _image(db: Session, image_id: str) -> ImagePart:
    image = db.get(Image, image_id)
    if image is None:
        raise AppError(404, "unreadable_photo", "photo is missing")
    return ImagePart(image.data)


# ---- checking ----------------------------------------------------------------------------------------------------


def _check_working(db: Session, worksheet: Worksheet) -> None:
    """Finds the wrong line and shows it straight away. The explanation and the whiteboard follow."""
    lines = [step["text"] for step in worksheet.steps]
    analysis = analyse(get_gemini(), worksheet.problem_text, lines, lambda stage: _set_stage(db, worksheet, stage))
    worksheet.subject = analysis.translation.subject
    worksheet.topic = analysis.translation.topic
    worksheet.analysis = analysis.as_json()
    worksheet.hints_used = worksheet.attempts = 0
    worksheet.solution = None
    worksheet.status = "solved" if analysis.outcome == "correct" else "tutoring"
    worksheet.stage = "explaining"
    worksheet.error_code = worksheet.failed_phase = None
    db.execute(delete(Turn).where(Turn.worksheet_id == worksheet.id))
    db.execute(delete(Mistake).where(Mistake.worksheet_id == worksheet.id))
    db.execute(delete(Board).where(Board.worksheet_id == worksheet.id))
    kind = boards.kind_for(worksheet.analysis)
    if kind:
        db.add(Board(worksheet_id=worksheet.id, kind=kind))
    db.commit()
    if kind:
        submit(boards.prepare, worksheet.id)
    submit(explain_working, worksheet.id)


def _explain_working(db: Session, worksheet: Worksheet) -> None:
    analysis = worksheet.analysis
    if analysis is None:
        return
    lines = [step["text"] for step in worksheet.steps]
    explanation = explain(db, get_gemini(), worksheet.problem_text, lines, analysis)

    # The student may have corrected a line meanwhile. Then this explanation is about something they did not write.
    db.expire_all()
    if worksheet.stage != "explaining" or worksheet.analysis != analysis:
        return
    worksheet.analysis = {
        **analysis,
        "headline": explanation.headline.model_dump(),
        "why": explanation.why.model_dump(),
        "hints": [hint.model_dump() for hint in explanation.hints],
    }
    worksheet.stage = None
    if analysis["outcome"] == "error":
        _record_mistake(db, worksheet, explanation)


def explain(
    db: Session, gemini: GeminiClient, problem_text: str, lines: list[str], analysis: dict[str, Any]
) -> Explanation:
    custom = db.scalars(select(Misconception).where(Misconception.builtin.is_(False)).limit(40)).all()
    known = {slug: entry[2] for slug, entry in MISCONCEPTIONS.items()} | {
        m.slug: f"{m.name['en']}. {m.description['en']}" for m in custom
    }
    request = (
        f"<problem>\n{problem_text}\n</problem>\n"
        f"<student_working>\n{numbered(lines)}\n</student_working>\n"
        f"Findings: {_findings(analysis)}\n"
        "Misconceptions:\n" + "\n".join(f"- {slug}: {text}" for slug, text in known.items())
    )
    db.commit()  # nothing may hold the database while the model is writing
    explanation = gemini.generate(Explanation, prompts.EXPLAIN, [request], thinking="low", temperature=0.4)
    if explanation.misconception not in known and not (explanation.misconception == "new" and explanation.new_name):
        explanation.misconception = "arithmetic_slip" if analysis["outcome"] == "error" else "none"
    if analysis["outcome"] != "correct":
        _seal(gemini, request, explanation, guard_for(problem_text, lines, analysis), analysis["error_step"])
    return explanation


def _findings(analysis: dict[str, Any]) -> str:
    if analysis["outcome"] == "correct":
        return "every line is right and the final answer is correct."
    if analysis["outcome"] == "unfinished":
        return "every line so far is right, but the working stops before the final answer. Hints are for the next step."
    source = "confirmed by the algebra system" if analysis["verified"] else "judged by reading, not by algebra"
    evidence = ""
    for step in analysis["report"]["steps"]:
        if step["index"] == analysis["error_step"]:
            evidence = "; ".join(
                f"{c['code']} {c['private'] or ''}".strip() for c in step["checks"] if c["verdict"] == "fail"
            )
    return f"line {analysis['error_step']} is the first wrong line ({source}). Evidence: {evidence or 'none'}."


def guard_for(problem_text: str, lines: list[str], analysis: dict[str, Any]) -> LeakGuard:
    report = analysis["report"]
    protected = list(report["reference"]["answers"])
    for step in report["steps"]:
        if step["index"] != analysis["error_step"]:
            continue
        for check in step["checks"]:
            # `u = 72` judged against a true u of 20: the 20 is the student's next step to find.
            value = check["private"].get("left")
            if check["verdict"] == "fail" and value and check["kind"] in ("equation", "identity"):
                name = (check["read_as"] or "").split("=")[0].strip()
                if check["code"] == "arithmetic" or re_is_name(name):
                    protected.append(
                        {"symbol": name if re_is_name(name) else "", "numeric": [value], "latex": [], "forms": []}
                    )
    return LeakGuard(protected, [problem_text, *lines])


def re_is_name(text: str) -> bool:
    return text.replace("_", "").replace("{", "").replace("}", "").isalnum() and not text.isdigit()


def _seal(
    gemini: GeminiClient, request: str, explanation: Explanation, guard: LeakGuard, error_step: int | None
) -> None:
    """Makes sure nothing shown before unlocking contains the answer."""

    def leaking() -> bool:
        texts = [explanation.headline, explanation.why, *explanation.hints]
        return any(guard.leaks(text.en) or guard.leaks(text.hi) for text in texts)

    if not leaking():
        return
    log.info("explanation gave away the answer, rewriting")
    rewritten = gemini.generate(
        HintRewrite,
        prompts.EXPLAIN,
        [
            request,
            "Your earlier version gave away the answer or the corrected value. Write headline, why and hints again "
            f"without it.\nEarlier version: {explanation.model_dump_json(include={'headline', 'why', 'hints'})}",
        ],
        thinking="low",
        temperature=0.4,
    )
    explanation.headline, explanation.why = rewritten.headline, rewritten.why
    explanation.hints = rewritten.hints
    if guard.leaks(explanation.headline.en) or guard.leaks(explanation.headline.hi):
        explanation.headline.en = f"Look again at line {error_step}." if error_step else "Good so far. Keep going."
        explanation.headline.hi = f"पंक्ति {error_step} को फिर से देखिए।" if error_step else "अब तक सब ठीक है। आगे बढ़िए।"
    if guard.leaks(explanation.why.en) or guard.leaks(explanation.why.hi):
        explanation.why.en = "This line does not follow from the problem. The hints will help you find the reason."
        explanation.why.hi = "यह पंक्ति प्रश्न से मेल नहीं खाती। कारण ढूँढने में संकेत आपकी मदद करेंगे।"
    for hint, fallback in zip(explanation.hints, FALLBACK_HINTS, strict=True):
        if guard.leaks(hint.en) or guard.leaks(hint.hi):
            hint.en, hint.hi = fallback["en"], fallback["hi"]


def _record_mistake(db: Session, worksheet: Worksheet, explanation: Explanation) -> None:
    analysis = worksheet.analysis or {}
    slug = explanation.misconception
    if slug == "none":
        slug = "arithmetic_slip"
    if slug == "new" and explanation.new_name:
        slug = _slugify(explanation.new_name.en)
        if db.get(Misconception, slug) is None:
            description = explanation.new_description or explanation.teacher_summary
            db.add(
                Misconception(slug=slug, name=explanation.new_name.model_dump(), description=description.model_dump())
            )
            db.flush()
    db.add(
        Mistake(
            worksheet_id=worksheet.id,
            student_id=worksheet.student_id,
            class_id=worksheet.class_id,
            misconception_slug=slug,
            step_index=analysis["error_step"] or 1,
            summary=explanation.teacher_summary.model_dump(),
            subject=worksheet.subject,
            topic=worksheet.topic,
            verified=analysis["verified"],
        )
    )


def _slugify(name: str) -> str:
    slug = "_".join("".join(ch if ch.isalnum() else " " for ch in name.lower()).split())
    return slug[:60] or "unnamed"
