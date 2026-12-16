"""Ready problems that run without a live AI call, and the example class that a guest can look around in.

`problems.json` holds what the real checks and boards produced for five problems, read through by hand. `history.json`
holds what a guest seems to have done already, checked by the same engine. `class.json` holds made-up classmates and
the problems their teacher has set. Everything made from these is labelled as an example wherever it is shown.
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import not_found
from app.models import Assignment, Board, Classroom, Enrollment, Mistake, Turn, User, Worksheet, new_id, now
from app.security import new_join_code
from app.tutor import boards

_HERE = Path(__file__).parent
PROBLEMS: dict[str, dict[str, Any]] = {p["id"]: p for p in json.loads((_HERE / "problems.json").read_text("utf-8"))}
HISTORY: list[dict[str, Any]] = json.loads((_HERE / "history.json").read_text("utf-8"))
CLASS: dict[str, list[dict[str, Any]]] = json.loads((_HERE / "class.json").read_text("utf-8"))

NO_PASSWORD = "!"  # noqa: S105 - matches no password, because it is not a hash


def open_problem(db: Session, student: User, problem_id: str) -> Worksheet:
    """The student's own copy. One that is still being worked on is picked up where it was left."""
    example = PROBLEMS.get(problem_id)
    if example is None:
        raise not_found("example")
    earlier = list(
        db.scalars(select(Worksheet).where(Worksheet.student_id == student.id, Worksheet.example == problem_id))
    )
    if going := next((w for w in earlier if _unfinished(w)), None):
        return going
    class_id = None
    if student.guest_key:
        mine = select(Enrollment.class_id).where(Enrollment.student_id == student.id)
        class_id = db.scalar(
            select(Worksheet.class_id).where(Worksheet.class_id.in_(mine), Worksheet.subject == example["subject"])
        )
    worksheet = Worksheet(
        student_id=student.id,
        class_id=class_id,
        example=problem_id,
        **{
            key: example[key] for key in ("problem_text", "steps", "subject", "topic", "status", "analysis", "solution")
        },
    )
    kind = example["board"]["kind"]
    worksheet.board = Board(
        kind=kind, status="ready", content=example["board"]["content"], progress=boards.start(kind), passed=False
    )
    db.add(worksheet)
    db.flush()
    # A guest sees it arrive in the example class. Anyone else keeps it out of their own record.
    if student.guest_key and example["mistake"] and not earlier:
        db.add(
            Mistake(
                worksheet_id=worksheet.id,
                student_id=student.id,
                class_id=class_id,
                misconception_slug=example["mistake"]["slug"],
                step_index=example["analysis"]["error_step"],
                summary=example["mistake"]["summary"],
                subject=example["subject"],
                topic=example["topic"],
                verified=True,
            )
        )
    db.commit()
    return worksheet


def _unfinished(worksheet: Worksheet) -> bool:
    if worksheet.status == "tutoring":
        return True
    board = worksheet.board
    return bool(board and board.kind == "redpen" and board.progress.get("at") in ("find", "explain"))


def make_guest(db: Session, language: str) -> User:
    """A student and a teacher for one visitor, in an example class of their own. Returns the student."""
    key = new_id()
    hindi = language == "hi"

    def person(name: str, role: str, guest_key: str | None = None) -> User:
        user = User(
            name=name,
            email=f"{role}-{new_id().lower()}@guest.invalid",
            role=role,
            language=language,
            password_hash=NO_PASSWORD,
            guest_key=guest_key,
        )
        db.add(user)
        return user

    student = person("अतिथि विद्यार्थी" if hindi else "Guest student", "student", key)
    teacher = person("अतिथि शिक्षक" if hindi else "Guest teacher", "teacher", key)
    label = "उदाहरण" if hindi else "example"
    names = sorted({item["student"] for item in [*CLASS["mistakes"], *CLASS["right"]]})
    classmates = {name: person(f"{name} ({label})", "student") for name in names}
    db.flush()
    start = now() - timedelta(days=14)
    classes = {
        "math": Classroom(name="कक्षा 10-B: गणित" if hindi else "Class 10-B: Mathematics"),
        "physics": Classroom(name="कक्षा 10-B: भौतिकी" if hindi else "Class 10-B: Physics"),
    }
    for number, classroom in enumerate(classes.values()):
        classroom.teacher_id, classroom.join_code = teacher.id, new_join_code(db)
        classroom.created_at = start + timedelta(minutes=number)
        db.add(classroom)
        db.flush()
        for someone in (student, *classmates.values()):
            db.add(Enrollment(class_id=classroom.id, student_id=someone.id, joined_at=classroom.created_at))

    today = (now() + timedelta(hours=5, minutes=30)).date()  # in India
    assigned: dict[str, Assignment] = {}
    for item in CLASS["assignments"]:
        assignment = Assignment(
            class_id=classes[item["subject"]].id,
            title=item["title"][language],
            problem_text=item["problem_text"],
            due_on=today + timedelta(days=item["due_in"]),
            created_at=now() - timedelta(days=item["set_ago"]),
        )
        db.add(assignment)
        assigned[item["problem_text"]] = assignment
    db.flush()

    def worksheet(item: dict[str, Any], owner: User, status: str, **details: Any) -> Worksheet:
        when = now() - timedelta(days=item["days_ago"], hours=len(item["problem_text"]) % 5)
        assignment = assigned.get(item["problem_text"])
        made = Worksheet(
            student_id=owner.id,
            class_id=classes[item["subject"]].id,
            assignment_id=assignment.id if assignment else None,
            problem_text=item["problem_text"],
            subject=item["subject"],
            topic=item["topic"],
            status=status,
            created_at=when,
            updated_at=when,
            **details,
        )
        db.add(made)
        db.flush()
        return made

    for item in HISTORY:
        own = worksheet(
            item,
            student,
            item["status"],
            example="history",
            steps=item["steps"],
            analysis=item["analysis"],
            attempts=sum(bool(turn["meta"].get("counted")) for turn in item["turns"]),
        )
        own.turns = [
            Turn(position=n, kind=t["kind"], text={language: t["text"][language]}, meta=t["meta"])
            for n, t in enumerate(item["turns"], 1)
        ]
        if item["board"]:
            own.board = _in_language(item["board"], language, own.created_at)
        if item["mistake"]:
            db.add(_mistake(own, item["mistake"]["slug"], item["analysis"]["error_step"], item["mistake"]["summary"]))

    for item in CLASS["mistakes"]:
        work = worksheet(
            item,
            classmates[item["student"]],
            "solved" if item["solved"] else "tutoring",
            example="class",
            steps=[{"text": step, "unsure": False} for step in item["steps"]],
            analysis={"outcome": "error", "error_step": item["error_step"], "verified": True},
        )
        db.add(_mistake(work, item["misconception"], item["error_step"], item["summary"]))
        if "question" in item:
            asked = Turn(position=1, kind="question", text={language: item["question"][language]})
            asked.created_at = work.created_at
            work.turns = [asked]
    for item in CLASS["right"]:
        work = worksheet(
            item,
            classmates[item["student"]],
            "solved",
            example="class",
            steps=[{"text": step, "unsure": False} for step in item["steps"]],
            analysis={"outcome": "correct", "error_step": None, "verified": True},
        )
        work.board = Board(
            kind="redpen",
            status="ready",
            content=None,
            progress={**boards.start("redpen"), "at": "done" if item["understood"] else "shown"},
            passed=item["understood"],
            created_at=work.created_at,
            updated_at=work.created_at,
        )
    return student


def _mistake(worksheet: Worksheet, slug: str, step: int, summary: dict[str, str]) -> Mistake:
    return Mistake(
        worksheet_id=worksheet.id,
        student_id=worksheet.student_id,
        class_id=worksheet.class_id,
        misconception_slug=slug,
        step_index=step,
        summary=summary,
        subject=worksheet.subject,
        topic=worksheet.topic,
        verified=True,
        created_at=worksheet.created_at,
    )


def _in_language(board: dict[str, Any], language: str, when: datetime) -> Board:
    """The guest's own words on the board are in the language they chose."""
    progress = {**board["progress"]}
    if "tries" in progress:
        progress["tries"] = [
            {**t, "text": t["text"][language], "reply": t["reply"][language]} for t in progress["tries"]
        ]
    return Board(
        kind=board["kind"],
        status="ready",
        content=board["content"],
        progress=progress,
        passed=board["passed"],
        created_at=when,
        updated_at=when,
    )
