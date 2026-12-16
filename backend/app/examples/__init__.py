"""Ready problems that run without a live AI call, and the example class that a guest can look around in.

`problems.json` holds what the real checks and boards produced for five problems, read through by hand. `class.json`
holds made-up classmates. Everything made from either is labelled as an example wherever it is shown.
"""

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import not_found
from app.models import Board, Classroom, Enrollment, Mistake, User, Worksheet, new_id, now
from app.security import new_join_code
from app.tutor import boards

_HERE = Path(__file__).parent
PROBLEMS: dict[str, dict[str, Any]] = {p["id"]: p for p in json.loads((_HERE / "problems.json").read_text("utf-8"))}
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
        class_id = db.scalar(select(Enrollment.class_id).where(Enrollment.student_id == student.id))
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
    names = sorted({item["student"] for group in CLASS.values() for item in group})
    classmates = {name: person(f"{name} ({label})", "student") for name in names}
    db.flush()
    classroom = Classroom(
        teacher_id=teacher.id, name="उदाहरण कक्षा" if hindi else "Example class", join_code=new_join_code(db)
    )
    db.add(classroom)
    db.flush()
    joined = now() - timedelta(days=14)
    db.add(Enrollment(class_id=classroom.id, student_id=student.id))
    db.add_all(Enrollment(class_id=classroom.id, student_id=c.id, joined_at=joined) for c in classmates.values())
    for item in CLASS["mistakes"]:
        worksheet = _classmate_worksheet(item, classmates[item["student"]], classroom, "error")
        worksheet.status = "solved" if item["solved"] else "tutoring"
        db.add(worksheet)
        db.flush()
        db.add(
            Mistake(
                worksheet_id=worksheet.id,
                student_id=worksheet.student_id,
                class_id=classroom.id,
                misconception_slug=item["misconception"],
                step_index=item["error_step"],
                summary=item["summary"],
                subject=item["subject"],
                topic=item["topic"],
                verified=True,
                created_at=worksheet.created_at,
            )
        )
    for item in CLASS["right"]:
        worksheet = _classmate_worksheet(item, classmates[item["student"]], classroom, "correct")
        worksheet.status = "solved"
        worksheet.board = Board(
            kind="redpen", status="ready", content=None, progress=boards.start("redpen"), passed=item["understood"]
        )
        db.add(worksheet)
    return student


def _classmate_worksheet(item: dict[str, Any], student: User, classroom: Classroom, outcome: str) -> Worksheet:
    when = now() - timedelta(days=item["days_ago"], hours=len(item["problem_text"]) % 5)
    return Worksheet(
        student_id=student.id,
        class_id=classroom.id,
        example="class",
        problem_text=item["problem_text"],
        steps=[{"text": step, "unsure": False} for step in item["steps"]],
        subject=item["subject"],
        topic=item["topic"],
        analysis={"outcome": outcome, "error_step": item.get("error_step"), "verified": True},
        created_at=when,
        updated_at=when,
    )
