"""What the language model is asked to return. Every call is constrained to one of these shapes."""

from typing import Literal

from pydantic import BaseModel, Field
from pydantic.json_schema import SkipJsonSchema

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
    units: SkipJsonSchema[list[str]] = []
    """The units in the problem text. Filled in from the text itself, so the model is never asked for it."""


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


# ---- the whiteboard --------------------------------------------------------------------------------------------------


class BrokenLine(BaseModel):
    index: int = Field(description="Which line of the working this replaces")
    line: LineModel
    why: Bilingual


class RedPen(BaseModel):
    lines: list[LineModel] = Field(description="Only when asked to write the working out more fully, otherwise empty")
    breaks: list[BrokenLine] = Field(min_length=2, max_length=4)


class ReasonReview(BaseModel):
    understood: bool
    reply: str


class Choice(BaseModel):
    value: str = Field(description="What fills the gap, as LaTeX without dollar signs")
    engine: str = Field(description="The same thing in the expression language")
    says: Bilingual


class Gap(BaseModel):
    shown: str = Field(description="The line as LaTeX without dollar signs, with \\square where the gap is")
    claim: str = Field(description="The same line in the expression language, with the word BLANK where the gap is")
    choices: list[Choice] = Field(min_length=3, max_length=3)


class SmallQuestion(BaseModel):
    ask: Bilingual
    options: list[Bilingual] = Field(min_length=3, max_length=3)
    best: int = Field(description="Position of the right option, counting from 0")


class Twin(BaseModel):
    problem_text: Bilingual
    problem: ProblemModel
    lines: list[LineModel] = Field(min_length=1, max_length=4)
    gap: Gap


class TwinHelp(BaseModel):
    question: SmallQuestion
    step: LineModel
    step_why: Bilingual
    rule: Bilingual


class SecondGap(BaseModel):
    problem_text: Bilingual
    problem: ProblemModel
    lines: list[LineModel] = Field(min_length=1, max_length=3)
    gap: Gap


# ---- speech ------------------------------------------------------------------------------------------------------------


class Transcript(BaseModel):
    heard: bool = Field(description="false if nobody speaks or the words cannot be made out")
    text: str
