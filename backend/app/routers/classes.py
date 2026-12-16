import csv
import io
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.errors import not_found
from app.gemini import prompts
from app.gemini.client import get_gemini
from app.gemini.outputs import ReteachOutline
from app.models import Classroom, Enrollment, Misconception, Mistake, ReteachPlan, User, Worksheet, now
from app.routers.worksheets import describe_misconception
from app.schemas import (
    ClassName,
    Cluster,
    ClusterDetail,
    Dashboard,
    DayCount,
    Example,
    LanguageRequest,
    ReteachOut,
    RosterRow,
    TeacherClass,
    TopicCount,
)
from app.security import ai_limit, current_teacher, new_join_code
from app.taxonomy import topic_name
from app.tutor.turns import is_sound

router = APIRouter(prefix="/api/classes", tags=["classes"])

Db = Annotated[Session, Depends(get_db)]
Teacher = Annotated[User, Depends(current_teacher)]
Days = Annotated[Literal["7", "30", "90", "all"], Query()]
Subject = Annotated[Literal["all", "math", "physics"], Query()]

CHECKED = ("tutoring", "solved", "revealed")
IST = timedelta(hours=5, minutes=30)


def own_class(db: Session, teacher: User, class_id: str) -> Classroom:
    classroom = db.get(Classroom, class_id)
    if classroom is None or classroom.teacher_id != teacher.id:
        raise not_found("class")
    return classroom


def _in_class(class_id: str, subject: str = "all", since: datetime | None = None) -> ColumnElement[bool]:
    """Mistakes by students who are in the class now, so that every number on the page agrees with the roster."""
    enrolled = select(Enrollment.student_id).where(Enrollment.class_id == class_id)
    conditions = [Mistake.class_id == class_id, Mistake.student_id.in_(enrolled)]
    if subject != "all":
        conditions.append(Mistake.subject == subject)
    if since:
        conditions.append(Mistake.created_at >= since)
    return and_(*conditions)


def _since(days: str) -> datetime | None:
    return None if days == "all" else now() - timedelta(days=int(days))


# ---- classes -----------------------------------------------------------------------------------------------------


def _summary(db: Session, classroom: Classroom) -> TeacherClass:
    students = db.scalar(select(func.count()).where(Enrollment.class_id == classroom.id)) or 0
    week = db.scalars(select(Mistake).where(_in_class(classroom.id, since=now() - timedelta(days=7)))).all()
    top = Counter(m.misconception_slug for m in week).most_common(1)
    misconception = db.get(Misconception, top[0][0]) if top else None
    return TeacherClass(
        id=classroom.id,
        name=classroom.name,
        join_code=classroom.join_code,
        students=students,
        mistakes_this_week=len(week),
        top_misconception=misconception.name if misconception else None,
    )


@router.get("")
def list_classes(db: Db, teacher: Teacher) -> list[TeacherClass]:
    rows = db.scalars(select(Classroom).where(Classroom.teacher_id == teacher.id).order_by(Classroom.created_at))
    return [_summary(db, row) for row in rows]


@router.post("", status_code=201)
def create_class(body: ClassName, db: Db, teacher: Teacher) -> TeacherClass:
    classroom = Classroom(teacher_id=teacher.id, name=body.name, join_code=new_join_code(db))
    db.add(classroom)
    db.commit()
    return _summary(db, classroom)


@router.patch("/{class_id}")
def rename_class(class_id: str, body: ClassName, db: Db, teacher: Teacher) -> TeacherClass:
    classroom = own_class(db, teacher, class_id)
    classroom.name = body.name
    db.commit()
    return _summary(db, classroom)


@router.post("/{class_id}/code")
def change_code(class_id: str, db: Db, teacher: Teacher) -> TeacherClass:
    """Stops the old code working, for when it has been shared too widely."""
    classroom = own_class(db, teacher, class_id)
    classroom.join_code = new_join_code(db)
    db.commit()
    return _summary(db, classroom)


@router.delete("/{class_id}/students/{student_id}", status_code=204)
def remove_student(class_id: str, student_id: str, db: Db, teacher: Teacher) -> None:
    own_class(db, teacher, class_id)
    enrollment = db.get(Enrollment, (class_id, student_id))
    if enrollment is None:
        raise not_found("student")
    db.delete(enrollment)
    db.commit()


# ---- dashboard -----------------------------------------------------------------------------------------------------


@router.get("/{class_id}/dashboard")
def dashboard(class_id: str, db: Db, teacher: Teacher, days: Days = "30", subject: Subject = "all") -> Dashboard:
    classroom = own_class(db, teacher, class_id)
    since = _since(days)
    mistakes = list(db.scalars(select(Mistake).where(_in_class(class_id, subject, since))))
    enrollments = list(
        db.scalars(
            select(Enrollment)
            .join(User, Enrollment.student_id == User.id)
            .where(Enrollment.class_id == class_id)
            .order_by(User.name)
        )
    )
    query = select(Worksheet).where(
        Worksheet.class_id == class_id,
        Worksheet.status.in_(CHECKED),
        Worksheet.student_id.in_([e.student_id for e in enrollments]),
    )
    if since:
        query = query.where(Worksheet.created_at >= since)
    if subject != "all":
        query = query.where(Worksheet.subject == subject)
    worksheets = list(db.scalars(query.options(selectinload(Worksheet.board))))
    return Dashboard(
        id=classroom.id,
        name=classroom.name,
        join_code=classroom.join_code,
        checked=len(worksheets),
        mistakes=len(mistakes),
        active_students=len({w.student_id for w in worksheets}),
        solved_after_mistake=sum(m.worksheet.status == "solved" for m in mistakes),
        right=sum(map(_was_right, worksheets)),
        understood=sum(map(understood, worksheets)),
        clusters=_clusters(mistakes, _previous_counts(db, class_id, subject, days)),
        timeline=_timeline(mistakes, since),
        roster=[_roster_row(e, worksheets, mistakes) for e in enrollments],
    )


def _was_right(worksheet: Worksheet) -> bool:
    return bool(worksheet.analysis and worksheet.analysis["outcome"] == "correct")


def understood(worksheet: Worksheet) -> bool:
    return bool(_was_right(worksheet) and worksheet.board and worksheet.board.passed)


def _previous_counts(db: Session, class_id: str, subject: str, days: str) -> Counter[str] | None:
    if days == "all":
        return None
    length = timedelta(days=int(days))
    window = and_(_in_class(class_id, subject, now() - 2 * length), Mistake.created_at < now() - length)
    return Counter(db.scalars(select(Mistake.misconception_slug).where(window)))


def _clusters(mistakes: list[Mistake], previous: Counter[str] | None) -> list[Cluster]:
    grouped: dict[str, list[Mistake]] = {}
    for mistake in mistakes:
        grouped.setdefault(mistake.misconception_slug, []).append(mistake)
    clusters = [
        Cluster(
            misconception=describe_misconception(group[0].misconception),
            count=len(group),
            previous=previous[slug] if previous is not None else None,
            students=len({m.student_id for m in group}),
            solved=sum(m.worksheet.status == "solved" for m in group),
            verified=sum(m.verified for m in group),
            topics=[
                TopicCount(topic=topic_name(topic) or {}, count=count)
                for topic, count in Counter(m.topic for m in group).most_common(3)
            ],
        )
        for slug, group in grouped.items()
    ]
    return sorted(clusters, key=lambda c: (-c.count, -c.students, c.misconception.slug))


def _timeline(mistakes: list[Mistake], since: datetime | None) -> list[DayCount]:
    """Mistakes per day in Indian time, with the quiet days filled in."""
    if not mistakes and since is None:
        return []
    first = since or min(m.created_at for m in mistakes)
    counts = Counter((m.created_at + IST).date() for m in mistakes)
    day, today = (first + IST).date(), (datetime.now(UTC) + IST).date()
    days = []
    while day <= today:
        days.append(DayCount(day=day.isoformat(), count=counts[day]))
        day += timedelta(days=1)
    return days


def _roster_row(enrollment: Enrollment, worksheets: list[Worksheet], mistakes: list[Mistake]) -> RosterRow:
    own = [w for w in worksheets if w.student_id == enrollment.student_id]
    wrong = [m for m in mistakes if m.student_id == enrollment.student_id]
    top = Counter(m.misconception_slug for m in wrong).most_common(1)
    return RosterRow(
        id=enrollment.student_id,
        name=enrollment.student.name,
        joined_at=enrollment.joined_at,
        checked=len(own),
        mistakes=len(wrong),
        solved=sum(m.worksheet.status == "solved" for m in wrong),
        right=sum(map(_was_right, own)),
        understood=sum(map(understood, own)),
        top_misconception=next(m.misconception.name for m in wrong if m.misconception_slug == top[0][0])
        if top
        else None,
        last_active=max((w.updated_at for w in own), default=None),
    )


@router.get("/{class_id}/export.csv")
def export(class_id: str, db: Db, teacher: Teacher, days: Days = "30", subject: Subject = "all") -> Response:
    classroom = own_class(db, teacher, class_id)
    rows = db.scalars(
        select(Mistake).where(_in_class(class_id, subject, _since(days))).order_by(Mistake.created_at.desc())
    )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        ["Date", "Student", "Misconception", "What happened", "Topic", "Line", "Confirmed by SymPy", "Solved later"]
    )
    for m in rows:
        writer.writerow(
            [
                (m.created_at + IST).strftime("%Y-%m-%d %H:%M"),
                _plain_cell(m.student.name),
                _plain_cell(m.misconception.name["en"]),
                _plain_cell(m.summary["en"]),
                (topic_name(m.topic) or {"en": ""})["en"],
                m.step_index,
                "yes" if m.verified else "no",
                "yes" if m.worksheet.status == "solved" else "no",
            ]
        )
    filename = "".join(c if c.isascii() and c.isalnum() else "-" for c in classroom.name).strip("-") or "class"
    # The byte order mark makes Excel read the Hindi and maths symbols as UTF-8.
    return Response(
        "﻿" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}-mistakes.csv"'},
    )


def _plain_cell(text: str) -> str:
    """Spreadsheets run cells that start with these characters as formulas, and names are typed by students."""
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


# ---- one cluster -----------------------------------------------------------------------------------------------------


def _cluster_mistakes(db: Session, class_id: str, slug: str, days: str, subject: str) -> list[Mistake]:
    return list(
        db.scalars(
            select(Mistake)
            .where(_in_class(class_id, subject, _since(days)), Mistake.misconception_slug == slug)
            .order_by(Mistake.created_at.desc())
        )
    )


@router.get("/{class_id}/clusters/{slug}")
def cluster(
    class_id: str,
    slug: str,
    db: Db,
    teacher: Teacher,
    days: Days = "30",
    subject: Subject = "all",
    language: Literal["en", "hi"] = "en",
) -> ClusterDetail:
    own_class(db, teacher, class_id)
    misconception = db.get(Misconception, slug)
    if misconception is None:
        raise not_found("misconception")
    mistakes = _cluster_mistakes(db, class_id, slug, days, subject)
    plan = db.get(ReteachPlan, (class_id, slug, language))
    return ClusterDetail(
        misconception=describe_misconception(misconception),
        count=len(mistakes),
        examples=[
            Example(
                id=m.id,
                student=m.student.name,
                problem_text=m.worksheet.problem_text,
                steps=[step["text"] for step in m.worksheet.steps],
                error_step=m.step_index,
                summary=m.summary,
                topic=topic_name(m.topic),
                verified=m.verified,
                solved=m.worksheet.status == "solved",
                created_at=m.created_at,
            )
            for m in mistakes[:30]
        ],
        reteach=_describe_plan(plan) if plan else None,
    )


def _describe_plan(plan: ReteachPlan) -> ReteachOut:
    return ReteachOut.model_validate(
        {**plan.content, "mistake_count": plan.mistake_count, "created_at": plan.created_at}
    )


@router.post("/{class_id}/clusters/{slug}/reteach")
def make_reteach_plan(class_id: str, slug: str, body: LanguageRequest, db: Db, teacher: Teacher) -> ReteachOut:
    own_class(db, teacher, class_id)
    misconception = db.get(Misconception, slug)
    mistakes = _cluster_mistakes(db, class_id, slug, "all", "all")
    if misconception is None or not mistakes:
        raise not_found("misconception")
    ai_limit.check(teacher.id)
    examples = "\n\n".join(
        f"Problem: {m.worksheet.problem_text}\nWrong line: {m.worksheet.steps[m.step_index - 1]['text']}\n"
        f"What happened: {m.summary['en']}"
        for m in mistakes[:8]
    )
    request = (
        f"Misconception: {misconception.name['en']}. {misconception.description['en']}\n"
        f"<student_examples>\n{examples}\n</student_examples>"
    )
    system = prompts.RETEACH.replace("{language}", prompts.LANGUAGE_NAMES[body.language])
    outline = get_gemini().generate(ReteachOutline, system, [request], thinking="medium", temperature=0.5)
    content = {
        "insight": outline.insight,
        "likely_cause": outline.likely_cause,
        "activity": outline.activity,
        # Only questions whose answers SymPy agrees with go in front of a class.
        "quick_checks": [
            {"question": q.question, "answer": q.answer} for q in outline.quick_checks if is_sound(q.problem)
        ],
    }
    plan = db.get(ReteachPlan, (class_id, slug, body.language))
    if plan is None:
        plan = ReteachPlan(class_id=class_id, misconception_slug=slug, language=body.language)
        db.add(plan)
    plan.content, plan.mistake_count, plan.created_at = content, len(mistakes), now()
    db.commit()
    return _describe_plan(plan)
