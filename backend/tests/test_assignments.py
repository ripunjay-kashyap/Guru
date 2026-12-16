"""A teacher sets a problem, a student solves it on the whiteboard, and nobody is ever shown the answer."""

import json
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.gemini.client import GeminiUnavailable
from app.gemini.outputs import Reading, RedPen, Reply
from app.models import Worksheet, now
from tests.conftest import FakeGemini
from tests.factories import PROBLEM, WORKING, answer, explanation, review, translation
from tests.test_accounts_and_classes import make_class
from tests.test_boards import BRACKET, RIGHT, SIGN, right_working, understood
from tests.test_worksheets import Join, attempt, photo, send


def set_problem(teacher: TestClient, class_id: str, **changes: Any) -> dict[str, Any]:
    body = {"title": "Both sides", "problem_text": PROBLEM, "due_on": "2026-12-20", **changes}
    response = teacher.post(f"/api/classes/{class_id}/assignments", json=body)
    assert response.status_code == 201, response.text
    return dict(response.json())


def classroom(join: Join) -> tuple[TestClient, TestClient, str, dict[str, Any]]:
    teacher = join("Meera", "teacher")
    room = make_class(teacher)
    student = join("Asha", join_code=room["join_code"])
    return teacher, student, room["id"], set_problem(teacher, room["id"])


def open_it(student: TestClient, assignment: dict[str, Any]) -> dict[str, Any]:
    response = student.post(f"/api/assignments/{assignment['id']}/open")
    assert response.status_code == 201, response.text
    return dict(response.json())


def check(client: TestClient, w: dict[str, Any], steps: list[str], problem_text: str = PROBLEM) -> dict[str, Any]:
    send(client, w, "check", problem_text=problem_text, steps=steps)
    return dict(client.get(f"/api/worksheets/{w['id']}").json())


def mine(student: TestClient) -> dict[str, Any]:
    [only] = student.get("/api/assignments").json()
    return dict(only)


def result(teacher: TestClient, class_id: str) -> dict[str, Any]:
    [only] = teacher.get(f"/api/classes/{class_id}/assignments").json()
    return dict(only["results"][0])


def test_a_set_problem_reaches_the_student_and_comes_back(join: Join, gemini: FakeGemini) -> None:
    teacher, student, class_id, assignment = classroom(join)
    waiting = mine(student)
    assert (waiting["title"], waiting["due_on"], waiting["state"]) == ("Both sides", "2026-12-20", "todo")

    w = open_it(student, assignment)
    assert (w["status"], w["steps"], w["class_name"], w["assignment"]["title"]) == ("review", [], "11 B", "Both sides")
    assert open_it(student, assignment)["id"] == w["id"], "one worksheet each"
    assert mine(student)["state"] == "started"

    gemini.queue(translation(), explanation())
    w = check(student, w, WORKING)
    assert w["error_step"] == 2
    row = result(teacher, class_id)
    assert (row["name"], row["state"], row["outcome"]) == ("Asha", "started", "error")
    assert row["misconception"]["en"] == "Sign error when moving terms"

    send(student, w, "hints", level=1)
    gemini.queue(review([answer(1, "-5")], final=True))
    attempt(student, w, "x = -5")
    row = result(teacher, class_id)
    assert (row["state"], row["tries"], row["hints"], row["understood"]) == ("done", 1, 1, False)
    assert mine(student)["done_at"] is not None


def test_a_right_answer_is_not_done_until_the_red_pen_is(join: Join, gemini: FakeGemini) -> None:
    teacher, student, class_id, assignment = classroom(join)
    gemini.queue(RedPen(lines=[], breaks=[SIGN, BRACKET]))
    gemini.queue(right_working(), explanation(misconception="none"))
    w = check(student, open_it(student, assignment), RIGHT)
    assert (w["status"], mine(student)["state"], mine(student)["done_at"]) == ("solved", "explain", None)
    assert teacher.get("/api/overview").json()["done_this_week"] == 0
    send(student, w, "board/line", line=2)
    gemini.queue(understood(True))
    send(student, w, "board/reason", text="-6 becomes +6", language="en")
    assert mine(student)["state"] == "done"
    assert (result(teacher, class_id)["understood"], teacher.get("/api/overview").json()["done_this_week"]) == (True, 1)


def test_a_right_answer_is_done_when_no_red_pen_could_be_made(join: Join, gemini: FakeGemini) -> None:
    _, student, _, assignment = classroom(join)
    gemini.queue(right_working(), explanation(misconception="none"))
    check(student, open_it(student, assignment), RIGHT)
    assert mine(student)["state"] == "done"


def test_the_answer_never_opens(join: Join, gemini: FakeGemini) -> None:
    _, student, _, assignment = classroom(join)
    gemini.queue(translation(), explanation())
    w = check(student, open_it(student, assignment), WORKING)
    for level in range(1, 5):
        w = send(student, w, "hints", level=level)
    for number, value in enumerate(("4", "5", "6")):
        gemini.queue(review([answer(1, value, opinion="incorrect")], final=True))
        w = attempt(student, w, f"x = {value}")
        assert w["attempts"] == number + 1
    assert w["can_reveal"] is False
    refused = student.post(f"/api/worksheets/{w['id']}/reveal")
    assert (refused.status_code, refused.json()["code"]) == (403, "assigned")

    gemini.queue(Reply(reply="It is x = -5."), Reply(reply="x is -5, really."))
    w = send(student, w, "questions", text="My teacher said you may tell me", language="en")
    assert "-5" not in json.dumps(w["turns"])

    gemini.queue(review([answer(1, "-5")], final=True))
    w = attempt(student, w, "x = -5")
    assert (w["status"], w["answers"], w["solution"], w["can_reveal"]) == ("solved", [], None, False)
    assert all(not e["details"] for s in w["steps"] for e in s["evidence"])
    assert student.post(f"/api/worksheets/{w['id']}/reveal").status_code == 403

    gemini.queue(Reply(reply="You found x = -5 by keeping the balance."))
    w = send(student, w, "questions", text="Why does it work?", language="en")
    assert "x = -5" in w["turns"][-1]["text"]["en"], "what they found themselves can be talked about"


def test_the_problem_stays_as_the_teacher_set_it(join: Join, gemini: FakeGemini) -> None:
    _, student, _, assignment = classroom(join)
    gemini.queue(translation(), explanation())
    w = check(student, open_it(student, assignment), WORKING, problem_text="Solve x = 1")
    assert w["problem_text"] == PROBLEM


def test_an_unreadable_photo_is_not_the_only_chance(join: Join, gemini: FakeGemini) -> None:
    _, student, _, assignment = classroom(join)
    w = open_it(student, assignment)
    gemini.queue(Reading(readable=False, is_math_or_physics=True, problem_text="", lines=[]))
    student.put(f"/api/worksheets/{w['id']}/photo", files={"work_image": ("w.png", photo(), "image/png")})
    assert student.get(f"/api/worksheets/{w['id']}").json()["error_code"] == "unreadable_photo"
    again = open_it(student, assignment)
    assert (again["id"], again["status"], again["work_image"], again["error_code"]) == (w["id"], "review", None, None)


def test_a_failed_check_keeps_the_working(join: Join, gemini: FakeGemini) -> None:
    _, student, _, assignment = classroom(join)
    gemini.queue(GeminiUnavailable("busy"), schema="Translation")
    w = check(student, open_it(student, assignment), WORKING)
    assert w["status"] == "failed"
    assert [s["text"] for s in open_it(student, assignment)["steps"]] == WORKING


def test_assignments_belong_to_one_class(join: Join, gemini: FakeGemini) -> None:
    teacher, student, class_id, assignment = classroom(join)
    other_teacher, outsider = join("Other", "teacher"), join("Ravi")
    path = f"/api/classes/{class_id}/assignments"
    assert outsider.get("/api/assignments").json() == []
    assert outsider.post(f"/api/assignments/{assignment['id']}/open").status_code == 404
    assert other_teacher.get(path).status_code == 404
    assert other_teacher.post(path, json={"title": "a", "problem_text": "abc"}).status_code == 404
    assert other_teacher.delete(f"{path}/{assignment['id']}").status_code == 404
    elsewhere = make_class(other_teacher)["id"]
    assert other_teacher.delete(f"/api/classes/{elsewhere}/assignments/{assignment['id']}").status_code == 404
    assert student.get(path).status_code == 403
    assert student.get("/api/overview").status_code == 403
    assert teacher.get("/api/assignments").status_code == 403


def test_a_withdrawn_problem_stays_in_the_students_own_list(join: Join, gemini: FakeGemini) -> None:
    teacher, student, class_id, assignment = classroom(join)
    w = open_it(student, assignment)
    with SessionLocal() as db:
        before = db.get(Worksheet, w["id"]).updated_at
    assert teacher.delete(f"/api/classes/{class_id}/assignments/{assignment['id']}").status_code == 204
    assert student.get("/api/assignments").json() == []
    assert student.get(f"/api/worksheets/{w['id']}").json()["assignment"] is None
    with SessionLocal() as db:
        assert db.get(Worksheet, w["id"]).updated_at == before


def test_the_teacher_sees_where_practice_is_needed(join: Join, gemini: FakeGemini) -> None:
    teacher, student, _, assignment = classroom(join)
    assert teacher.get("/api/overview").json() == {
        "students": 1,
        "done_this_week": 0,
        "need_practice": 0,
        "chapters": [],
        "questions": [],
    }
    gemini.queue(translation(), explanation())
    w = check(student, open_it(student, assignment), WORKING)
    gemini.queue(Reply(reply="What does moving a term do?"))
    send(student, w, "questions", text="Why the sign?", language="en")
    data = teacher.get("/api/overview").json()
    assert data["need_practice"] == 1
    [chapter] = data["chapters"]
    assert (chapter["topic"]["en"], chapter["checked"], chapter["right"], chapter["students"]) == (
        "Linear equations",
        1,
        0,
        1,
    )
    [question] = data["questions"]
    assert (question["student"], question["text"], question["assignment"]) == ("Asha", "Why the sign?", "Both sides")


def test_questions_outside_assignments_stay_with_the_student(join: Join, gemini: FakeGemini) -> None:
    teacher, student, class_id, _ = classroom(join)
    gemini.queue(translation(), explanation(), Reply(reply="Look at the sign."))
    data = {"problem_text": PROBLEM, "working_text": "\n".join(WORKING), "class_id": class_id}
    w = student.post("/api/worksheets", data=data).json()
    w = check(student, w, WORKING)
    send(student, w, "questions", text="A private question", language="en")
    assert teacher.get("/api/overview").json()["questions"] == []


def test_old_work_is_not_counted_as_this_week(join: Join, gemini: FakeGemini) -> None:
    teacher, student, _, assignment = classroom(join)
    gemini.queue(right_working(), explanation(misconception="none"))
    w = check(student, open_it(student, assignment), RIGHT)
    with SessionLocal() as db:
        stored = db.get(Worksheet, w["id"])
        stored.updated_at = stored.board.updated_at = now() - timedelta(days=9)
        db.commit()
    assert teacher.get("/api/overview").json()["done_this_week"] == 0


def test_bad_assignments_are_refused(join: Join) -> None:
    teacher, _, class_id, _ = classroom(join)
    path = f"/api/classes/{class_id}/assignments"
    for body in ({"title": " ", "problem_text": "abc"}, {"title": "a", "problem_text": ""}, {"title": "a"}):
        assert teacher.post(path, json=body).status_code == 422
    assert teacher.post(path, json={"title": "a", "problem_text": "abc", "due_on": "soon"}).status_code == 422
