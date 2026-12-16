"""Request and response bodies of the HTTP API."""

from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

Language = Literal["en", "hi"]
Role = Literal["student", "teacher"]
Text = dict[str, str]

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Password = Annotated[str, StringConstraints(min_length=8, max_length=128)]
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]
JoinCode = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=4, max_length=12)]
Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1500)]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]


# ---- accounts and classes ------------------------------------------------------------------------------------------


class SignUp(BaseModel):
    name: Name
    email: Email
    password: Password
    role: Role
    language: Language = "en"
    join_code: JoinCode | None = None

    @field_validator("join_code", mode="before")
    @classmethod
    def blank_is_none(cls, value: Any) -> Any:
        return None if isinstance(value, str) and not value.strip() else value


class SignIn(BaseModel):
    email: Email
    password: str = Field(max_length=128)


class LanguageChoice(BaseModel):
    language: Language


class StudentClass(BaseModel):
    id: str
    name: str
    teacher: str


class Me(BaseModel):
    id: str
    name: str
    email: str
    role: Role
    language: Language
    guest: bool = False
    """Trying the app without an account, with a student and a teacher to switch between."""
    classes: list[StudentClass] = []
    """Classes a student belongs to. Teachers use the classes endpoint."""


class ClassName(BaseModel):
    name: Name


class JoinClass(BaseModel):
    join_code: JoinCode


class TeacherClass(BaseModel):
    id: str
    name: str
    join_code: str
    students: int
    mistakes_this_week: int
    top_misconception: Text | None


# ---- worksheets ----------------------------------------------------------------------------------------------------


class CheckRequest(BaseModel):
    problem_text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=4000)]
    steps: list[Line] = Field(min_length=1, max_length=30)


class HintRequest(BaseModel):
    level: int = Field(ge=1, le=4)


class MessageRequest(BaseModel):
    text: Message
    language: Language


class LanguageRequest(BaseModel):
    language: Language


class LinePick(BaseModel):
    line: int = Field(ge=1, le=30)


class BoardChoice(BaseModel):
    part: Literal["gap", "question", "second"]
    choice: int | None = Field(default=None, ge=0, le=9)
    """None means "I am not sure"."""


class Evidence(BaseModel):
    """What SymPy found for one claim in a line. Values that give the answer away are only sent once unlocked."""

    verdict: Literal["pass", "fail", "unknown"]
    code: str
    method: Literal["symbolic", "numeric"] | None
    read_as: str | None
    details: dict[str, Any]


class StepOut(BaseModel):
    text: str
    unsure: bool
    mark: Literal["right", "wrong", "carried", "after_error", "unchecked"] | None
    evidence: list[Evidence]


class TurnOut(BaseModel):
    id: str
    kind: Literal["hint", "attempt", "feedback", "question", "reply"]
    text: Text
    meta: dict[str, Any]
    created_at: datetime


class AnswerOut(BaseModel):
    symbol: str
    name: str
    """The symbol as LaTeX."""
    latex: list[str]
    unit: str


class SolutionOut(BaseModel):
    steps: list[Text]
    takeaway: Text


class MisconceptionOut(BaseModel):
    slug: str
    name: Text
    description: Text


class AssignmentRef(BaseModel):
    id: str
    title: str
    due_on: date | None


class WorksheetOut(BaseModel):
    id: str
    status: Literal["reading", "review", "checking", "tutoring", "solved", "revealed", "failed"]
    stage: str | None
    error_code: str | None
    failed_phase: str | None
    created_at: datetime
    parent_id: str | None
    class_name: str | None
    assignment: AssignmentRef | None
    """Set by a teacher. The answer stays closed for good, even once the student has found it."""
    example: bool
    subject: str | None
    topic: Text | None
    problem_text: str
    problem_image: str | None
    work_image: str | None
    steps: list[StepOut]

    outcome: Literal["error", "correct", "unfinished"] | None
    verified: bool
    error_step: int | None
    headline: Text | None
    why: Text | None
    misconception: MisconceptionOut | None

    hints_used: int
    hints_total: int
    attempts: int
    attempts_needed: int
    can_reveal: bool
    answers: list[AnswerOut]
    answer_region: str | None
    solution: SolutionOut | None
    turns: list[TurnOut]
    board: dict[str, Any] | None
    """See `boards.describe`, which decides what may be shown at each point."""


class WorksheetSummary(BaseModel):
    id: str
    status: str
    outcome: str | None
    problem_text: str
    topic: Text | None
    misconception: Text | None
    is_practice: bool
    example: bool
    created_at: datetime


class ReadyProblem(BaseModel):
    id: str
    title: Text
    problem_text: str
    outcome: Literal["error", "correct"]


class Pattern(BaseModel):
    misconception: MisconceptionOut
    count: int
    solved: int


class TopicScore(BaseModel):
    topic: Text
    checked: int
    solved: int


class StudentHome(BaseModel):
    worksheets: list[WorksheetSummary]
    has_more: bool
    checked: int
    solved: int
    topics: list[TopicScore]
    patterns: list[Pattern]


# ---- assignments ---------------------------------------------------------------------------------------------------


class NewAssignment(BaseModel):
    title: Name
    problem_text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=4000)]
    due_on: date | None = None


AssignmentState = Literal["todo", "started", "explain", "done"]
"""`explain`: the answer is right, and the student still has to find the line that the red pen broke."""


class StudentAssignment(BaseModel):
    id: str
    class_id: str
    title: str
    problem_text: str
    due_on: date | None
    created_at: datetime
    state: AssignmentState
    worksheet_id: str | None
    done_at: datetime | None


class AssignmentResult(BaseModel):
    student_id: str
    name: str
    state: AssignmentState
    outcome: Literal["error", "correct", "unfinished"] | None
    tries: int
    hints: int
    understood: bool
    """Their working was right, and they could also say why the broken line was wrong."""
    misconception: Text | None


class TeacherAssignment(BaseModel):
    id: str
    title: str
    problem_text: str
    due_on: date | None
    created_at: datetime
    results: list[AssignmentResult]


class ChapterPractice(BaseModel):
    topic: Text
    subject: str
    checked: int
    right: int
    students: int
    """Students with a mistake in this chapter that they have not put right yet."""


class StudentQuestion(BaseModel):
    id: str
    student: str
    class_id: str
    class_name: str
    assignment: str
    text: str
    created_at: datetime


class TeacherOverview(BaseModel):
    students: int
    done_this_week: int
    need_practice: int
    chapters: list[ChapterPractice]
    questions: list[StudentQuestion]


# ---- teacher dashboard ---------------------------------------------------------------------------------------------


class TopicCount(BaseModel):
    topic: Text
    count: int


class Cluster(BaseModel):
    misconception: MisconceptionOut
    count: int
    previous: int | None
    """Count in the period before this one, or None when looking at all time."""
    students: int
    solved: int
    verified: int
    topics: list[TopicCount]


class DayCount(BaseModel):
    day: str
    count: int


class RosterRow(BaseModel):
    id: str
    name: str
    joined_at: datetime
    checked: int
    mistakes: int
    solved: int
    right: int
    understood: int
    top_misconception: Text | None
    last_active: datetime | None


class Dashboard(BaseModel):
    id: str
    name: str
    join_code: str
    checked: int
    mistakes: int
    active_students: int
    solved_after_mistake: int
    right: int
    """Problems whose first version was already right."""
    understood: int
    """Of those, how many times the student then found the broken line and could say why it was wrong."""
    clusters: list[Cluster]
    timeline: list[DayCount]
    roster: list[RosterRow]


class Example(BaseModel):
    id: str
    student: str
    problem_text: str
    steps: list[str]
    error_step: int
    summary: Text
    topic: Text | None
    verified: bool
    solved: bool
    created_at: datetime


class QuickCheckOut(BaseModel):
    question: str
    answer: str


class ReteachOut(BaseModel):
    insight: str
    likely_cause: str
    activity: list[str]
    quick_checks: list[QuickCheckOut]
    mistake_count: int
    created_at: datetime


class ClusterDetail(BaseModel):
    misconception: MisconceptionOut
    count: int
    examples: list[Example]
    reteach: ReteachOut | None


# ---- speech --------------------------------------------------------------------------------------------------------


class TranscriptOut(BaseModel):
    text: str
