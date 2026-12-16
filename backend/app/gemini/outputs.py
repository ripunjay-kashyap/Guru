"""What the language model is asked to return. Every call is constrained to one of these shapes."""

from typing import Literal

from pydantic import BaseModel, Field

Domain = Literal["real", "positive", "nonnegative", "integer", "natural", "complex"]
Opinion = Literal["correct", "incorrect", "unsure"]


class Bilingual(BaseModel):
    en: str
    hi: str


# ---- reading a photo ---------------------------------------------------------------------------------------------


class ReadLine(BaseModel):
    text: str = Field(description="One line of the student's working, maths in $...$ LaTeX, exactly as written")
    unsure: bool = Field(description="true if any symbol in the line was hard to read")


class Reading(BaseModel):
    is_math_or_physics: bool
    readable: bool
    problem_text: str = Field(description="Full problem statement with maths in $...$ LaTeX")
    lines: list[ReadLine]


# ---- translating maths for the engine ------------------------------------------------------------------------------


class SymbolSpec(BaseModel):
    name: str
    meaning: str
    domain: Domain
    role: Literal["quantity", "parameter"]


class AnswerSpec(BaseModel):
    symbol: str
    values: list[str]


class ProblemModel(BaseModel):
    symbols: list[SymbolSpec]
    equations: list[str]
    constraints: list[str]
    condition: str = Field(description="Only for inequality problems, otherwise empty")
    asked: list[str]
    expected: list[AnswerSpec]


class CheckSpec(BaseModel):
    kind: Literal["equation", "identity", "answer", "condition"]
    lhs: str = ""
    rhs: str = ""
    condition: str = ""
    symbol: str = ""
    values: list[str] = []
    any_case: bool = False
    approx: bool = False


class LineModel(BaseModel):
    index: int
    written: str = Field(description="The student's line, copied character for character")
    checks: list[CheckSpec]
    opinion: Opinion


class Translation(BaseModel):
    own_solution: str = Field(description="Your own brief solution, worked independently of the student")
    subject: Literal["math", "physics"]
    topic: str
    problem: ProblemModel
    lines: list[LineModel]
    reaches_final_answer: bool


# ---- teaching ------------------------------------------------------------------------------------------------------


class Explanation(BaseModel):
    headline: Bilingual
    why: Bilingual
    hints: list[Bilingual] = Field(min_length=4, max_length=4)
    misconception: str
    new_name: Bilingual | None = None
    new_description: Bilingual | None = None
    teacher_summary: Bilingual


class HintRewrite(BaseModel):
    headline: Bilingual
    why: Bilingual
    hints: list[Bilingual] = Field(min_length=4, max_length=4)


class AttemptReview(BaseModel):
    is_attempt: bool
    lines: list[LineModel]
    gives_final_answer: bool
    reply_if_final_correct: str
    reply_if_step_correct: str
    reply_if_wrong: str


class Reply(BaseModel):
    reply: str


class SolutionStep(BaseModel):
    text: Bilingual


class WorkedSolution(BaseModel):
    steps: list[SolutionStep] = Field(min_length=1)
    takeaway: Bilingual


class PracticeProblem(BaseModel):
    problem_text: str
    problem: ProblemModel


class QuickCheck(BaseModel):
    question: str
    answer: str
    problem: ProblemModel


class ReteachOutline(BaseModel):
    insight: str
    likely_cause: str
    activity: list[str] = Field(min_length=3, max_length=6)
    quick_checks: list[QuickCheck] = Field(min_length=3, max_length=4)
