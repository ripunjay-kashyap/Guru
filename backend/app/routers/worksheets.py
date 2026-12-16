from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app import examples
from app.config import get_settings
from app.db import get_db
from app.errors import AppError, not_found
from app.images import normalise
from app.models import Enrollment, Image, Misconception, Mistake, User, Worksheet
from app.schemas import (
    AnswerOut,
    AssignmentRef,
    BoardChoice,
    CheckRequest,
    Evidence,
    HintRequest,
    LanguageRequest,
    LinePick,
    MessageRequest,
    MisconceptionOut,
    Pattern,
    ReadyProblem,
    SolutionOut,
    StepOut,
    StudentHome,
    TopicScore,
    TurnOut,
    WorksheetOut,
    WorksheetSummary,
)
from app.security import ai_limit, current_student
from app.taxonomy import topic_name
from app.tutor import boards, jobs, turns

router = APIRouter(prefix="/api", tags=["worksheets"])

Db = Annotated[Session, Depends(get_db)]
Student = Annotated[User, Depends(current_student)]

PAGE = 20


def _own(db: Session, student: User, worksheet_id: str) -> Worksheet:
    worksheet = db.get(Worksheet, worksheet_id)
    if worksheet is None or worksheet.student_id != student.id:
        raise not_found("problem")
    return worksheet


def describe_misconception(item: Misconception) -> MisconceptionOut:
    return MisconceptionOut(slug=item.slug, name=item.name, description=item.description)


def describe(db: Session, worksheet: Worksheet) -> WorksheetOut:
    """The student's view. Anything that gives the answer away is added only when `can_reveal` allows it."""
    analysis = worksheet.analysis if worksheet.status in ("tutoring", "solved", "revealed") else None
    finished = worksheet.status in ("solved", "revealed") and not worksheet.assignment_id
    report = analysis["report"] if analysis else None
    mistake = db.scalar(select(Mistake).where(Mistake.worksheet_id == worksheet.id)) if analysis else None
    return WorksheetOut.model_validate(
        {
            "id": worksheet.id,
            "status": worksheet.status,
            "stage": worksheet.stage,
            "error_code": worksheet.error_code,
            "failed_phase": worksheet.failed_phase,
            "created_at": worksheet.created_at,
            "parent_id": worksheet.parent_id,
            "class_name": worksheet.classroom.name if worksheet.classroom else None,
            "assignment": AssignmentRef.model_validate(worksheet.assignment, from_attributes=True)
            if worksheet.assignment
            else None,
            "example": worksheet.example is not None,
            "subject": worksheet.subject,
            "topic": topic_name(worksheet.topic),
            "problem_text": worksheet.problem_text,
            "problem_image": _image_url(worksheet.problem_image_id),
            "work_image": _image_url(worksheet.work_image_id),
            "steps": _steps(worksheet, analysis, finished),
            "outcome": analysis["outcome"] if analysis else None,
            "verified": bool(analysis and analysis["verified"]),
            "error_step": analysis["error_step"] if analysis else None,
            "headline": analysis.get("headline") if analysis else None,
            "why": analysis.get("why") if analysis else None,
            "misconception": describe_misconception(mistake.misconception) if mistake else None,
            "hints_used": worksheet.hints_used,
            "hints_total": turns.HINT_COUNT,
            "attempts": worksheet.attempts,
            "attempts_needed": turns.ATTEMPTS_TO_UNLOCK,
            "can_reveal": turns.can_reveal(worksheet),
            "answers": [
                AnswerOut(symbol=a["symbol"], name=a["name"], latex=a["latex"], unit=a["unit"])
                for a in report["reference"]["answers"]
            ]
            if report and finished
            else [],
            "answer_region": report["reference"]["condition"] if report and finished else None,
            "solution": SolutionOut(
                steps=[step["text"] for step in worksheet.solution["steps"]], takeaway=worksheet.solution["takeaway"]
            )
            if worksheet.solution and finished
            else None,
            "turns": [TurnOut.model_validate(t, from_attributes=True) for t in worksheet.turns] if analysis else [],
            "board": boards.describe(worksheet.board) if analysis else None,
        }
    )


def _image_url(image_id: str | None) -> str | None:
    return f"/api/images/{image_id}" if image_id else None


def _steps(worksheet: Worksheet, analysis: dict[str, Any] | None, finished: bool) -> list[StepOut]:
    if analysis is None:
        return [StepOut(text=s["text"], unsure=s["unsure"], mark=None, evidence=[]) for s in worksheet.steps]
    out = []
    for number, (step, result) in enumerate(zip(worksheet.steps, analysis["report"]["steps"], strict=True), 1):
        evidence = [
            Evidence(
                verdict=c["verdict"],
                code=c["code"],
                method=c["method"],
                read_as=c["read_as"],
                details={**c["public"], **(c["private"] if finished else {})},
            )
            for c in result["checks"]
        ]
        mark = _mark(number, result, analysis["error_step"], analysis["outcome"])
        out.append(StepOut.model_validate({"text": step["text"], "unsure": False, "mark": mark, "evidence": evidence}))
    return out


def _mark(number: int, result: dict[str, Any], error_step: int | None, outcome: str) -> str:
    if number == error_step:
        return "wrong"
    if result["verdict"] == "pass":
        return "right"
    if error_step and number > error_step:
        return "carried" if result["carried"] else "after_error"
    return "unchecked"


# ---- home --------------------------------------------------------------------------------------------------------


@router.get("/worksheets")
def home(db: Db, student: Student, offset: int = 0) -> StudentHome:
    # A photo that had no readable problem in it leads nowhere, so it is not worth a place in the list.
    unusable = Worksheet.error_code.in_(("unreadable_photo", "not_a_problem", "no_problem_found"))
    mine = select(Worksheet).where(Worksheet.student_id == student.id, or_(Worksheet.error_code.is_(None), ~unusable))
    page = db.scalars(mine.order_by(Worksheet.created_at.desc()).offset(max(offset, 0)).limit(PAGE + 1)).all()
    mistakes = db.scalars(select(Mistake).where(Mistake.student_id == student.id)).all()
    by_worksheet = {m.worksheet_id: m for m in mistakes}

    grouped: dict[str, list[Mistake]] = {}
    for mistake in mistakes:
        grouped.setdefault(mistake.misconception_slug, []).append(mistake)
    patterns = [
        Pattern(
            misconception=describe_misconception(group[0].misconception),
            count=len(group),
            solved=sum(m.worksheet.status == "solved" for m in group),
        )
        for group in sorted(grouped.values(), key=len, reverse=True)
    ]

    def count(*statuses: str) -> int:
        query = select(func.count()).select_from(Worksheet).where(Worksheet.student_id == student.id)
        return db.scalar(query.where(Worksheet.status.in_(statuses))) or 0

    return StudentHome(
        worksheets=[
            WorksheetSummary(
                id=w.id,
                status=w.status,
                outcome=w.analysis["outcome"] if w.analysis else None,
                problem_text=w.problem_text,
                topic=topic_name(w.topic),
                misconception=by_worksheet[w.id].misconception.name if w.id in by_worksheet else None,
                is_practice=w.parent_id is not None,
                example=w.example is not None,
                created_at=w.created_at,
            )
            for w in page[:PAGE]
        ],
        has_more=len(page) > PAGE,
        checked=count("tutoring", "solved", "revealed"),
        solved=count("solved"),
        topics=_topics(db, student),
        patterns=patterns,
    )


def _topics(db: Session, student: User) -> list[TopicScore]:
    solved = func.sum(case((Worksheet.status == "solved", 1), else_=0))
    rows = db.execute(
        select(Worksheet.topic, func.count(), solved)
        .where(Worksheet.student_id == student.id, Worksheet.status.in_(("tutoring", "solved", "revealed")))
        .group_by(Worksheet.topic)
        .order_by(func.count().desc(), Worksheet.topic)
        .limit(5)
    )
    return [TopicScore(topic=topic_name(topic) or {}, checked=n, solved=right) for topic, n, right in rows if topic]


# ---- ready problems ------------------------------------------------------------------------------------------------


@router.get("/examples")
def ready_problems(student: Student) -> list[ReadyProblem]:
    return [
        ReadyProblem(id=p["id"], title=p["title"], problem_text=p["problem_text"], outcome=p["analysis"]["outcome"])
        for p in examples.PROBLEMS.values()
    ]


@router.post("/examples/{problem_id}", status_code=201)
def open_ready_problem(problem_id: str, db: Db, student: Student) -> WorksheetOut:
    return describe(db, examples.open_problem(db, student, problem_id))


# ---- creating ----------------------------------------------------------------------------------------------------


def _store(db: Session, student: User, upload: UploadFile) -> str:
    limit = get_settings().max_upload_bytes
    raw = upload.file.read(limit + 1)
    if len(raw) > limit:
        raise AppError(413, "image_too_large", "That photo is too large. Keep it under 12 MB.")
    image = Image(owner_id=student.id, data=normalise(raw))
    db.add(image)
    db.flush()
    return image.id


@router.post("/worksheets", status_code=201)
def create(
    db: Db,
    student: Student,
    problem_text: Annotated[str, Form(max_length=4000)] = "",
    working_text: Annotated[str, Form(max_length=12000)] = "",
    class_id: Annotated[str, Form(max_length=40)] = "",
    problem_image: Annotated[UploadFile | None, File()] = None,
    work_image: Annotated[UploadFile | None, File()] = None,
) -> WorksheetOut:
    """Accepts a photo or typed text for the problem, and a photo or typed text for the working."""
    problem, lines = problem_text.strip(), [line.strip() for line in working_text.splitlines() if line.strip()]
    if not problem and problem_image is None:
        raise AppError(422, "problem_missing", "Add a photo of the problem or type it.")
    if class_id and db.get(Enrollment, (class_id, student.id)) is None:
        raise not_found("class")
    has_photo = problem_image is not None or work_image is not None
    if has_photo:
        ai_limit.check(student.id)
    worksheet = Worksheet(
        student_id=student.id,
        class_id=class_id or None,
        problem_text=problem,
        steps=[{"text": line[:600], "unsure": False} for line in lines[: jobs.MAX_STEPS]],
        problem_image_id=_store(db, student, problem_image) if problem_image else None,
        work_image_id=_store(db, student, work_image) if work_image else None,
        status="reading" if has_photo else "review",
    )
    db.add(worksheet)
    db.commit()
    if has_photo:
        jobs.submit(jobs.read_photos, worksheet.id)
    return describe(db, worksheet)


@router.put("/worksheets/{worksheet_id}/photo")
def add_working_photo(worksheet_id: str, db: Db, student: Student, work_image: UploadFile) -> WorksheetOut:
    """Adds a photo of the working to a problem that does not have any yet, such as a practice problem."""
    worksheet = _own(db, student, worksheet_id)
    if worksheet.status != "review":
        raise AppError(409, "not_open", "The working can only be added before it is checked.")
    ai_limit.check(student.id)
    worksheet.work_image_id = _store(db, student, work_image)
    worksheet.steps = []
    worksheet.status = "reading"
    db.commit()
    jobs.submit(jobs.read_photos, worksheet.id)
    return describe(db, worksheet)


# ---- one worksheet -------------------------------------------------------------------------------------------------


@router.get("/worksheets/{worksheet_id}")
def read(worksheet_id: str, db: Db, student: Student) -> WorksheetOut:
    return describe(db, _own(db, student, worksheet_id))


@router.post("/worksheets/{worksheet_id}/check")
def check(worksheet_id: str, body: CheckRequest, db: Db, student: Student) -> WorksheetOut:
    """Starts checking the confirmed text. Also used when a student corrects a misread line afterwards."""
    worksheet = _own(db, student, worksheet_id)
    if worksheet.status not in ("review", "tutoring", "failed"):
        raise AppError(409, "not_open", "This problem cannot be changed any more.")
    ai_limit.check(student.id)
    if not worksheet.assignment_id:  # what the teacher set stays as it is
        worksheet.problem_text = body.problem_text
    worksheet.steps = [{"text": line, "unsure": False} for line in body.steps]
    worksheet.example = None  # from here on it is checked live, like any other
    worksheet.solution = None
    _start_checking(db, worksheet)
    return describe(db, worksheet)


@router.post("/worksheets/{worksheet_id}/retry")
def retry(worksheet_id: str, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    unexplained = worksheet.analysis is not None and "why" not in worksheet.analysis and worksheet.stage is None
    if worksheet.status != "failed" and not (worksheet.status in ("tutoring", "solved") and unexplained):
        raise AppError(409, "not_open", "There is nothing to retry.")
    ai_limit.check(student.id)
    if worksheet.status != "failed":
        worksheet.stage, worksheet.error_code = "explaining", None
        db.commit()
        jobs.submit(jobs.explain_working, worksheet.id)
    elif worksheet.failed_phase == "checking":
        _start_checking(db, worksheet)
    else:
        worksheet.status, worksheet.error_code = "reading", None
        db.commit()
        jobs.submit(jobs.read_photos, worksheet.id)
    return describe(db, worksheet)


def _start_checking(db: Session, worksheet: Worksheet) -> None:
    worksheet.status, worksheet.stage, worksheet.error_code = "checking", "translating", None
    db.commit()
    jobs.submit(jobs.check_working, worksheet.id)


@router.post("/worksheets/{worksheet_id}/hints")
def hint(worksheet_id: str, body: HintRequest, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    turns.give_hint(db, worksheet, body.level)
    return describe(db, worksheet)


@router.post("/worksheets/{worksheet_id}/attempts")
def attempt(worksheet_id: str, body: MessageRequest, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    ai_limit.check(student.id)
    turns.review_attempt(db, worksheet, body.text, body.language)
    return describe(db, worksheet)


@router.post("/worksheets/{worksheet_id}/questions")
def question(worksheet_id: str, body: MessageRequest, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    ai_limit.check(student.id)
    turns.answer_question(db, worksheet, body.text, body.language)
    return describe(db, worksheet)


@router.post("/worksheets/{worksheet_id}/reveal")
def reveal(worksheet_id: str, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    turns.reveal(db, worksheet)
    return describe(db, worksheet)


@router.post("/worksheets/{worksheet_id}/practice", status_code=201)
def practice(worksheet_id: str, body: LanguageRequest, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    ai_limit.check(student.id)
    return describe(db, turns.make_practice(db, worksheet, body.language))


# ---- the whiteboard ------------------------------------------------------------------------------------------------


@router.post("/worksheets/{worksheet_id}/board/line")
def pick_line(worksheet_id: str, body: LinePick, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    boards.pick_line(db, worksheet, body.line)
    return describe(db, worksheet)


@router.post("/worksheets/{worksheet_id}/board/reason")
def give_reason(worksheet_id: str, body: MessageRequest, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    ai_limit.check(student.id)
    boards.give_reason(db, worksheet, body.text, body.language)
    return describe(db, worksheet)


@router.post("/worksheets/{worksheet_id}/board/another")
def another_round(worksheet_id: str, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    boards.another_round(db, worksheet)
    return describe(db, worksheet)


@router.post("/worksheets/{worksheet_id}/board/choice")
def choose(worksheet_id: str, body: BoardChoice, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    boards.choose(db, worksheet, body.part, body.choice)
    return describe(db, worksheet)


@router.post("/worksheets/{worksheet_id}/board/help")
def more_help(worksheet_id: str, db: Db, student: Student) -> WorksheetOut:
    worksheet = _own(db, student, worksheet_id)
    boards.more_help(db, worksheet)
    return describe(db, worksheet)


@router.get("/images/{image_id}")
def image(image_id: str, db: Db, student: Student) -> Response:
    found = db.get(Image, image_id)
    if found is None or found.owner_id != student.id:
        raise not_found("photo")
    return Response(found.data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400, immutable"})
