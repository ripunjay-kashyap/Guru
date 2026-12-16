"""Problems that a teacher sets: the student solves them on the whiteboard, the teacher sees how it went."""

from datetime import datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import and_, case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer, selectinload

from app.db import get_db
from app.errors import not_found
from app.models import Assignment, Classroom, Enrollment, Mistake, Turn, User, Worksheet, now
from app.routers.classes import CHECKED, own_class, understood
from app.routers.worksheets import describe
from app.schemas import (
    AssignmentResult,
    AssignmentState,
    ChapterPractice,
    NewAssignment,
    StudentAssignment,
    StudentQuestion,
    TeacherAssignment,
    TeacherOverview,
    WorksheetOut,
)
from app.security import current_student, current_teacher
from app.taxonomy import topic_name

router = APIRouter(prefix="/api", tags=["assignments"])

Db = Annotated[Session, Depends(get_db)]
Teacher = Annotated[User, Depends(current_teacher)]
Student = Annotated[User, Depends(current_student)]


def state_of(worksheet: Worksheet | None) -> AssignmentState:
    """A right answer is not the end: the red pen comes after it, when a broken copy could be made."""
    if worksheet is None:
        return "todo"
    if worksheet.status != "solved":
        return "started"
    board = worksheet.board
    if board and board.kind == "redpen" and not board.passed and board.status != "none":
        first_round = board.progress.get("round", 0) == 0
        if first_round and board.progress.get("at", "find") in ("find", "explain"):
            return "explain"
    return "done"


def _done_at(worksheet: Worksheet | None) -> datetime | None:
    if worksheet is None or state_of(worksheet) != "done":
        return None
    return max(worksheet.updated_at, worksheet.board.updated_at) if worksheet.board else worksheet.updated_at


# ---- for students ------------------------------------------------------------------------------------------------


@router.get("/assignments")
def my_assignments(db: Db, student: Student) -> list[StudentAssignment]:
    mine = select(Enrollment.class_id).where(Enrollment.student_id == student.id)
    rows = db.scalars(
        select(Assignment).where(Assignment.class_id.in_(mine)).order_by(Assignment.created_at.desc(), Assignment.id)
    ).all()
    started = db.scalars(
        select(Worksheet)
        .where(Worksheet.student_id == student.id, Worksheet.assignment_id.in_([a.id for a in rows]))
        .options(selectinload(Worksheet.board))
    )
    work = {w.assignment_id: w for w in started}
    return [
        StudentAssignment(
            id=a.id,
            class_id=a.class_id,
            title=a.title,
            problem_text=a.problem_text,
            due_on=a.due_on,
            created_at=a.created_at,
            state=state_of(work.get(a.id)),
            worksheet_id=work[a.id].id if a.id in work else None,
            done_at=_done_at(work.get(a.id)),
        )
        for a in rows
    ]


@router.post("/assignments/{assignment_id}/open", status_code=201)
def open_assignment(assignment_id: str, db: Db, student: Student) -> WorksheetOut:
    """The student's one worksheet for this problem, started now or picked up where it was left."""
    assignment = db.get(Assignment, assignment_id)
    if assignment is None or db.get(Enrollment, (assignment.class_id, student.id)) is None:
        raise not_found("problem")
    existing = select(Worksheet).where(Worksheet.assignment_id == assignment_id, Worksheet.student_id == student.id)
    worksheet = db.scalar(existing)
    if worksheet is None:
        worksheet = Worksheet(
            student_id=student.id,
            class_id=assignment.class_id,
            assignment_id=assignment_id,
            problem_text=assignment.problem_text,
            steps=[],
            status="review",
        )
        db.add(worksheet)
        try:
            db.commit()
        except IntegrityError:  # opened twice at once
            db.rollback()
            worksheet = db.scalars(existing).one()
    elif worksheet.status == "failed" and worksheet.failed_phase == "reading":
        # A photo that could not be read must not be the only chance.
        worksheet.status, worksheet.steps, worksheet.work_image_id = "review", [], None
        worksheet.error_code = worksheet.failed_phase = None
        db.commit()
    return describe(db, worksheet)


# ---- for teachers ------------------------------------------------------------------------------------------------


def _results(db: Session, assignment: Assignment, students: list[User]) -> TeacherAssignment:
    worksheets = db.scalars(
        select(Worksheet).where(Worksheet.assignment_id == assignment.id).options(selectinload(Worksheet.board))
    ).all()
    work = {w.student_id: w for w in worksheets}
    mistakes = db.scalars(select(Mistake).where(Mistake.worksheet_id.in_([w.id for w in worksheets])))
    named = {m.worksheet_id: m.misconception.name for m in mistakes}

    def result(student: User) -> AssignmentResult:
        w = work.get(student.id)
        return AssignmentResult(
            student_id=student.id,
            name=student.name,
            state=state_of(w),
            outcome=w.analysis["outcome"] if w and w.analysis else None,
            tries=w.attempts if w else 0,
            hints=w.hints_used if w else 0,
            understood=understood(w) if w else False,
            misconception=named.get(w.id) if w else None,
        )

    return TeacherAssignment(
        id=assignment.id,
        title=assignment.title,
        problem_text=assignment.problem_text,
        due_on=assignment.due_on,
        created_at=assignment.created_at,
        results=[result(s) for s in students],
    )


def _students(db: Session, class_id: str) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .join(Enrollment, Enrollment.student_id == User.id)
            .where(Enrollment.class_id == class_id)
            .order_by(User.name)
        )
    )


@router.get("/classes/{class_id}/assignments")
def class_assignments(class_id: str, db: Db, teacher: Teacher) -> list[TeacherAssignment]:
    own_class(db, teacher, class_id)
    students = _students(db, class_id)
    rows = db.scalars(
        select(Assignment).where(Assignment.class_id == class_id).order_by(Assignment.created_at.desc(), Assignment.id)
    )
    return [_results(db, a, students) for a in rows]


@router.post("/classes/{class_id}/assignments", status_code=201)
def set_assignment(class_id: str, body: NewAssignment, db: Db, teacher: Teacher) -> TeacherAssignment:
    own_class(db, teacher, class_id)
    assignment = Assignment(class_id=class_id, **body.model_dump())
    db.add(assignment)
    db.commit()
    return _results(db, assignment, _students(db, class_id))


@router.delete("/classes/{class_id}/assignments/{assignment_id}", status_code=204)
def withdraw_assignment(class_id: str, assignment_id: str, db: Db, teacher: Teacher) -> None:
    """Takes it off the class. What students have already done stays in their own list."""
    own_class(db, teacher, class_id)
    assignment = db.get(Assignment, assignment_id)
    if assignment is None or assignment.class_id != class_id:
        raise not_found("assignment")
    kept = update(Worksheet).where(Worksheet.assignment_id == assignment_id)
    db.execute(kept.values(assignment_id=None, updated_at=Worksheet.updated_at))
    db.delete(assignment)
    db.commit()


@router.get("/overview")
def overview(db: Db, teacher: Teacher) -> TeacherOverview:
    """Across all of a teacher's classes. Only students who are still in the class are counted."""
    enrolled = (
        select(Enrollment.class_id, Enrollment.student_id)
        .join(Classroom, Classroom.id == Enrollment.class_id)
        .where(Classroom.teacher_id == teacher.id)
        .subquery()
    )
    in_class = and_(enrolled.c.class_id == Worksheet.class_id, enrolled.c.student_id == Worksheet.student_id)
    week, month = now() - timedelta(days=7), now() - timedelta(days=30)
    solved = db.scalars(
        select(Worksheet)
        .join(enrolled, in_class)
        .where(Worksheet.assignment_id.is_not(None), Worksheet.status == "solved")
        .options(selectinload(Worksheet.board), defer(Worksheet.analysis))
    )

    stuck = (
        select(Mistake.topic, Mistake.student_id)
        .join(Worksheet, Worksheet.id == Mistake.worksheet_id)
        .join(enrolled, in_class)
        .where(Worksheet.status != "solved", Mistake.created_at >= month)
        .distinct()
    )
    stuck_in: dict[str, set[str]] = {}
    for topic, student_id in db.execute(stuck):
        stuck_in.setdefault(topic, set()).add(student_id)
    right = func.sum(case((Worksheet.analysis["outcome"].as_string() == "correct", 1), else_=0))
    chapters = db.execute(
        select(Worksheet.topic, Worksheet.subject, func.count(), right)
        .join(enrolled, in_class)
        .where(Worksheet.topic.in_(stuck_in), Worksheet.status.in_(CHECKED), Worksheet.created_at >= month)
        .group_by(Worksheet.topic, Worksheet.subject)
    ).all()

    asked = db.execute(
        select(Turn, Worksheet, Assignment)
        .join(Worksheet, Worksheet.id == Turn.worksheet_id)
        .join(Assignment, Assignment.id == Worksheet.assignment_id)
        .join(enrolled, in_class)
        .where(Turn.kind == "question")
        .order_by(Turn.created_at.desc())
        .limit(5)
    ).all()
    return TeacherOverview(
        students=db.scalar(select(func.count(enrolled.c.student_id.distinct()))) or 0,
        done_this_week=sum(1 for w in solved if (done := _done_at(w)) and done >= week),
        need_practice=len(set().union(*stuck_in.values())),
        chapters=[
            ChapterPractice(
                topic=topic_name(topic) or {},
                subject=subject,
                checked=checked,
                right=correct,
                students=len(stuck_in[topic]),
            )
            for topic, subject, checked, correct in sorted(chapters, key=lambda c: (c[3] / c[2], -len(stuck_in[c[0]])))
        ][:4],
        questions=[
            StudentQuestion(
                id=turn.id,
                student=worksheet.student.name,
                class_id=assignment.class_id,
                class_name=assignment.classroom.name,
                assignment=assignment.title,
                text=next(iter(turn.text.values())),
                created_at=turn.created_at,
            )
            for turn, worksheet, assignment in asked
        ],
    )
