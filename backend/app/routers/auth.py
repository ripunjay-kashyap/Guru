from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.errors import AppError
from app.examples import make_guest
from app.models import Classroom, Enrollment, User
from app.schemas import JoinClass, LanguageChoice, Me, SignIn, SignUp, StudentClass
from app.security import (
    DUMMY_HASH,
    current_student,
    current_user,
    end_session,
    guest_limit,
    hash_password,
    optional_user,
    sign_in_limit,
    start_session,
    verify_password,
)

router = APIRouter(prefix="/api", tags=["account"])

Db = Annotated[Session, Depends(get_db)]


def describe(db: Session, user: User) -> Me:
    rows = db.scalars(select(Enrollment).where(Enrollment.student_id == user.id).order_by(Enrollment.joined_at))
    classes = [
        StudentClass(id=row.class_id, name=row.classroom.name, teacher=row.classroom.teacher.name) for row in rows
    ]
    return Me.model_validate(
        {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "role": user.role,
            "language": user.language,
            "guest": user.guest_key is not None,
            "classes": classes,
        }
    )


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _enrol(db: Session, student: User, join_code: str) -> None:
    classroom = db.scalar(select(Classroom).where(Classroom.join_code == join_code))
    if classroom is None:
        raise AppError(404, "unknown_code", "No class uses that code. Check it with your teacher.")
    if db.get(Enrollment, (classroom.id, student.id)) is None:
        db.add(Enrollment(class_id=classroom.id, student_id=student.id))


@router.post("/auth/signup", status_code=201)
def sign_up(body: SignUp, request: Request, response: Response, db: Db) -> Me:
    sign_in_limit.check(f"signup:{_client(request)}")
    user = User(
        name=body.name,
        email=body.email,
        role=body.role,
        language=body.language,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists. Sign in instead.") from exc
    if body.role == "student" and body.join_code:
        _enrol(db, user, body.join_code)
    start_session(db, user, response)
    return describe(db, user)


@router.post("/auth/signin")
def sign_in(body: SignIn, request: Request, response: Response, db: Db) -> Me:
    sign_in_limit.check(f"signin:{_client(request)}:{body.email}")
    user = db.scalar(select(User).where(User.email == body.email))
    if not verify_password(body.password, user.password_hash if user else DUMMY_HASH) or user is None:
        raise AppError(401, "wrong_credentials", "That email and password do not match.")
    start_session(db, user, response)
    return describe(db, user)


@router.post("/auth/guest", status_code=201)
def try_as_guest(body: LanguageChoice, request: Request, response: Response, db: Db) -> Me:
    """Starts a private student and teacher pair for someone who wants to look around without an account."""
    guest_limit.check(f"guest:{_client(request)}")
    student = make_guest(db, body.language)
    start_session(db, student, response)
    return describe(db, student)


@router.post("/auth/guest/switch")
def switch_sides(request: Request, response: Response, db: Db, user: Annotated[User, Depends(current_user)]) -> Me:
    """From the guest's student to their teacher, or back."""
    other = None
    if user.guest_key:
        other = db.scalar(select(User).where(User.guest_key == user.guest_key, User.id != user.id))
    if other is None:
        raise AppError(403, "guests_only", "Only guests can switch between a student and a teacher.")
    other.language = user.language
    end_session(db, request, response)
    start_session(db, other, response)
    return describe(db, other)


@router.post("/auth/signout", status_code=204)
def sign_out(request: Request, response: Response, db: Db) -> None:
    end_session(db, request, response)


@router.get("/me")
def me(db: Db, user: Annotated[User | None, Depends(optional_user)]) -> Me | None:
    """Null when signed out: asking who you are is not an error."""
    return describe(db, user) if user else None


@router.patch("/me")
def choose_language(body: LanguageChoice, db: Db, user: Annotated[User, Depends(current_user)]) -> Me:
    user.language = body.language
    db.commit()
    return describe(db, user)


@router.post("/me/classes")
def join_class(body: JoinClass, db: Db, user: Annotated[User, Depends(current_student)]) -> Me:
    sign_in_limit.check(f"join:{user.id}")
    _enrol(db, user, body.join_code)
    db.commit()
    return describe(db, user)


@router.delete("/me/classes/{class_id}")
def leave_class(class_id: str, db: Db, user: Annotated[User, Depends(current_student)]) -> Me:
    enrollment = db.get(Enrollment, (class_id, user.id))
    if enrollment:
        db.delete(enrollment)
        db.commit()
    return describe(db, user)
