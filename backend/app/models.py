import secrets
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.engine import Dialect
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def new_id() -> str:
    return secrets.token_urlsafe(12)


def now() -> datetime:
    return datetime.now(UTC)


class UtcDateTime(TypeDecorator[datetime]):
    """SQLite drops time zones; this puts UTC back so comparisons and JSON output are unambiguous."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None and value.tzinfo is None else value


class Base(DeclarativeBase):
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy reads this class attribute
        datetime: UtcDateTime,
        dict[str, Any]: JSON,
        list[dict[str, Any]]: JSON,
    }


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(10))
    language: Mapped[str] = mapped_column(String(2), default="en")
    password_hash: Mapped[str] = mapped_column(String(200))
    guest_key: Mapped[str | None] = mapped_column(String(32), index=True)
    """Shared by the student and the teacher that one visitor can try without signing up. Null for real accounts."""
    created_at: Mapped[datetime] = mapped_column(default=now)


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime]

    user: Mapped[User] = relationship()


class Classroom(Base):
    __tablename__ = "classrooms"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    teacher_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    join_code: Mapped[str] = mapped_column(String(12), unique=True)
    created_at: Mapped[datetime] = mapped_column(default=now)

    teacher: Mapped[User] = relationship()


class Enrollment(Base):
    __tablename__ = "enrollments"

    class_id: Mapped[str] = mapped_column(ForeignKey("classrooms.id", ondelete="CASCADE"), primary_key=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True)
    joined_at: Mapped[datetime] = mapped_column(default=now)

    student: Mapped[User] = relationship()
    classroom: Mapped[Classroom] = relationship()


class Assignment(Base):
    """One problem that a teacher has set for a class. Its answer is never shown to the students."""

    __tablename__ = "assignments"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    class_id: Mapped[str] = mapped_column(ForeignKey("classrooms.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(80))
    problem_text: Mapped[str] = mapped_column(Text)
    due_on: Mapped[date | None]
    created_at: Mapped[datetime] = mapped_column(default=now)

    classroom: Mapped[Classroom] = relationship()


class Image(Base):
    __tablename__ = "images"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Worksheet(Base):
    """One problem and one student's working on it, from photo to solved."""

    __tablename__ = "worksheets"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    class_id: Mapped[str | None] = mapped_column(ForeignKey("classrooms.id", ondelete="SET NULL"), index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("worksheets.id", ondelete="SET NULL"))
    """The worksheet this one is a follow-up practice problem for."""
    assignment_id: Mapped[str | None] = mapped_column(ForeignKey("assignments.id"))

    status: Mapped[str] = mapped_column(String(12))
    """reading -> review -> checking -> tutoring -> solved | revealed. `failed` can be retried."""
    stage: Mapped[str | None] = mapped_column(String(20))
    error_code: Mapped[str | None] = mapped_column(String(40))
    failed_phase: Mapped[str | None] = mapped_column(String(12))

    problem_image_id: Mapped[str | None] = mapped_column(ForeignKey("images.id", ondelete="SET NULL"))
    work_image_id: Mapped[str | None] = mapped_column(ForeignKey("images.id", ondelete="SET NULL"))
    problem_text: Mapped[str] = mapped_column(Text, default="")
    steps: Mapped[list[dict[str, Any]]] = mapped_column(default=list)
    subject: Mapped[str | None] = mapped_column(String(10))
    topic: Mapped[str | None] = mapped_column(String(40))

    example: Mapped[str | None] = mapped_column(String(20))
    """Set when this was made from the ready examples instead of being checked live, see `app.examples`."""
    analysis: Mapped[dict[str, Any] | None]
    solution: Mapped[dict[str, Any] | None]
    hints_used: Mapped[int] = mapped_column(default=0)
    attempts: Mapped[int] = mapped_column(default=0)
    """Genuine tries only: blank, repeated or off-topic messages do not count towards unlocking."""

    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)

    student: Mapped[User] = relationship()
    classroom: Mapped[Classroom | None] = relationship()
    assignment: Mapped[Assignment | None] = relationship()
    turns: Mapped[list["Turn"]] = relationship(order_by="Turn.position", cascade="all, delete-orphan")
    board: Mapped["Board | None"] = relationship(cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_worksheets_student_created", "student_id", "created_at"),
        Index("ix_worksheets_assignment_student", "assignment_id", "student_id", unique=True),
    )


class Turn(Base):
    """One entry in the conversation beside the working."""

    __tablename__ = "turns"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    worksheet_id: Mapped[str] = mapped_column(ForeignKey("worksheets.id", ondelete="CASCADE"))
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(String(12))
    """hint | attempt | feedback | question | reply"""
    text: Mapped[dict[str, Any]]
    """Keyed by language: {"en": ..., "hi": ...}. Conversation turns only have the language they were written in."""
    meta: Mapped[dict[str, Any]] = mapped_column(default=dict)
    created_at: Mapped[datetime] = mapped_column(default=now)

    __table_args__ = (UniqueConstraint("worksheet_id", "position"),)


class Board(Base):
    """The whiteboard beside a checked problem: a broken copy of a right answer, or a similar problem to learn from."""

    __tablename__ = "boards"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    worksheet_id: Mapped[str] = mapped_column(ForeignKey("worksheets.id", ondelete="CASCADE"), unique=True)
    kind: Mapped[str] = mapped_column(String(8))
    """redpen | twin"""
    status: Mapped[str] = mapped_column(String(10), default="preparing")
    """preparing -> ready, or none when nothing sound could be made"""
    content: Mapped[dict[str, Any] | None]
    """Everything that was prepared, including what the student has to find. Never sent as it is."""
    progress: Mapped[dict[str, Any]] = mapped_column(default=dict)
    passed: Mapped[bool] = mapped_column(default=False)
    """The student found the broken line and could say why it was wrong, or worked through the similar problem."""
    created_at: Mapped[datetime] = mapped_column(default=now)
    updated_at: Mapped[datetime] = mapped_column(default=now, onupdate=now)


class Misconception(Base):
    """A cluster that mistakes are grouped into. Starts from a fixed list and grows when nothing fits."""

    __tablename__ = "misconceptions"

    slug: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[dict[str, Any]]
    description: Mapped[dict[str, Any]]
    builtin: Mapped[bool] = mapped_column(default=False)


class Mistake(Base):
    __tablename__ = "mistakes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    worksheet_id: Mapped[str] = mapped_column(ForeignKey("worksheets.id", ondelete="CASCADE"), unique=True)
    student_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    class_id: Mapped[str | None] = mapped_column(ForeignKey("classrooms.id", ondelete="SET NULL"))
    misconception_slug: Mapped[str] = mapped_column(ForeignKey("misconceptions.slug"))
    step_index: Mapped[int]
    summary: Mapped[dict[str, Any]]
    subject: Mapped[str] = mapped_column(String(10))
    topic: Mapped[str] = mapped_column(String(40))
    verified: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(default=now)

    worksheet: Mapped[Worksheet] = relationship()
    student: Mapped[User] = relationship()
    misconception: Mapped[Misconception] = relationship()

    __table_args__ = (Index("ix_mistakes_class_created", "class_id", "created_at"),)


class ReteachPlan(Base):
    __tablename__ = "reteach_plans"

    class_id: Mapped[str] = mapped_column(ForeignKey("classrooms.id", ondelete="CASCADE"), primary_key=True)
    misconception_slug: Mapped[str] = mapped_column(ForeignKey("misconceptions.slug"), primary_key=True)
    language: Mapped[str] = mapped_column(String(2), primary_key=True)
    content: Mapped[dict[str, Any]]
    mistake_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=now)
