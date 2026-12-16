from collections.abc import Callable
from datetime import timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal
from app.gemini.outputs import QuickCheck, ReteachOutline
from app.main import app
from app.models import Mistake, now
from tests.conftest import FakeGemini
from tests.factories import PROBLEM, WORKING, both, explanation, problem, translation

Join = Callable[..., TestClient]


def make_class(teacher: TestClient, name: str = "11 B") -> dict[str, Any]:
    return teacher.post("/api/classes", json={"name": name}).json()


def submit_mistake(student: TestClient, gemini: FakeGemini, class_id: str, **details: Any) -> None:
    gemini.queue(translation(), explanation(**details))
    data = {"problem_text": PROBLEM, "working_text": "\n".join(WORKING), "class_id": class_id}
    w = student.post("/api/worksheets", data=data).json()
    student.post(f"/api/worksheets/{w['id']}/check", json={"problem_text": PROBLEM, "steps": WORKING})


def test_sign_up_sign_out_sign_in(join: Join) -> None:
    client = join("Asha Rao")
    assert client.get("/api/me").json()["name"] == "Asha Rao"
    cookie = next(iter(client.cookies.jar))
    assert cookie.has_nonstandard_attr("HttpOnly")
    client.post("/api/auth/signout")
    assert client.get("/api/me").json() is None
    assert client.get("/api/worksheets").status_code == 401
    body = {"email": "ASHA.RAO@example.com ", "password": "long enough"}
    assert client.post("/api/auth/signin", json=body).status_code == 200


def test_wrong_password_and_unknown_email_look_the_same(join: Join) -> None:
    join("Asha")
    client = TestClient(app)
    wrong = client.post("/api/auth/signin", json={"email": "asha@example.com", "password": "nope"})
    unknown = client.post("/api/auth/signin", json={"email": "who@example.com", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_sign_in_is_rate_limited() -> None:
    client = TestClient(app)
    codes = [
        client.post("/api/auth/signin", json={"email": "a@example.com", "password": "x"}).status_code for _ in range(11)
    ]
    assert codes[-1] == 429


def test_sign_up_validation(join: Join) -> None:
    join("Asha")
    client = TestClient(app)
    body = {"name": "Asha", "email": "asha@example.com", "password": "long enough", "role": "student"}
    assert client.post("/api/auth/signup", json=body).json()["code"] == "email_taken"
    short = client.post("/api/auth/signup", json={**body, "email": "b@example.com", "password": "short"})
    assert (short.status_code, short.json()["details"]["fields"]) == (422, ["password"])
    bad_code = client.post("/api/auth/signup", json={**body, "email": "c@example.com", "join_code": "WRONG1"})
    assert bad_code.json()["code"] == "unknown_code"
    assert (
        client.post("/api/auth/signin", json={"email": "c@example.com", "password": "long enough"}).status_code == 401
    )


def test_other_sites_cannot_make_changes(join: Join) -> None:
    client = join("Asha")
    response = client.patch("/api/me", json={"language": "hi"}, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    response = client.patch("/api/me", json={"language": "hi"}, headers={"Origin": "http://localhost:5173"})
    assert response.json()["language"] == "hi"


def test_join_leave_and_change_code(join: Join) -> None:
    teacher = join("Meera", "teacher")
    classroom = make_class(teacher)
    student = join("Asha", join_code=classroom["join_code"].lower())
    assert [c["name"] for c in student.get("/api/me").json()["classes"]] == ["11 B"]
    renewed = teacher.post(f"/api/classes/{classroom['id']}/code").json()
    assert renewed["join_code"] != classroom["join_code"]
    late = join("Late")
    assert late.post("/api/me/classes", json={"join_code": classroom["join_code"]}).status_code == 404
    assert student.delete(f"/api/me/classes/{classroom['id']}").json()["classes"] == []


def test_dashboard_clusters_mistakes_with_counts(join: Join, gemini: FakeGemini) -> None:
    teacher = join("Meera", "teacher")
    classroom = make_class(teacher)
    asha, bilal = (join(name, join_code=classroom["join_code"]) for name in ("Asha", "Bilal"))
    submit_mistake(asha, gemini, classroom["id"])
    submit_mistake(asha, gemini, classroom["id"])
    submit_mistake(bilal, gemini, classroom["id"])
    submit_mistake(bilal, gemini, classroom["id"], misconception="unit_conversion")
    fresh = {"misconception": "new", "new_name": both("Drops the modulus"), "new_description": both("Ignores |x|.")}
    submit_mistake(bilal, gemini, classroom["id"], **fresh)
    submit_mistake(bilal, gemini, classroom["id"], misconception="drops_the_modulus")

    board = teacher.get(f"/api/classes/{classroom['id']}/dashboard").json()
    found = {c["misconception"]["slug"]: (c["count"], c["students"]) for c in board["clusters"]}
    assert found == {"sign_moving_terms": (3, 2), "drops_the_modulus": (2, 1), "unit_conversion": (1, 1)}
    assert [c["count"] for c in board["clusters"]] == [3, 2, 1]
    assert (board["checked"], board["mistakes"], board["active_students"]) == (6, 6, 2)
    assert board["timeline"][-1]["count"] == 6
    assert [(r["name"], r["mistakes"]) for r in board["roster"]] == [("Asha", 2), ("Bilal", 4)]
    physics = teacher.get(f"/api/classes/{classroom['id']}/dashboard?subject=physics").json()
    assert physics["clusters"] == []

    detail = teacher.get(f"/api/classes/{classroom['id']}/clusters/sign_moving_terms").json()
    assert detail["count"] == 3
    assert detail["examples"][0]["error_step"] == 2


def test_dashboard_compares_with_the_previous_period(join: Join, gemini: FakeGemini) -> None:
    teacher = join("Meera", "teacher")
    classroom = make_class(teacher)
    student = join("Asha", join_code=classroom["join_code"])
    submit_mistake(student, gemini, classroom["id"])
    submit_mistake(student, gemini, classroom["id"])
    with SessionLocal() as db:
        db.scalars(select(Mistake)).first().created_at = now() - timedelta(days=10)
        db.commit()
    week = teacher.get(f"/api/classes/{classroom['id']}/dashboard?days=7").json()
    assert (week["clusters"][0]["count"], week["clusters"][0]["previous"]) == (1, 1)
    everything = teacher.get(f"/api/classes/{classroom['id']}/dashboard?days=all").json()
    assert (everything["clusters"][0]["count"], everything["clusters"][0]["previous"]) == (2, None)


def test_removed_student_disappears_from_the_numbers(join: Join, gemini: FakeGemini) -> None:
    teacher = join("Meera", "teacher")
    classroom = make_class(teacher)
    student = join("Asha", join_code=classroom["join_code"])
    submit_mistake(student, gemini, classroom["id"])
    student_id = student.get("/api/me").json()["id"]
    assert teacher.delete(f"/api/classes/{classroom['id']}/students/{student_id}").status_code == 204
    board = teacher.get(f"/api/classes/{classroom['id']}/dashboard").json()
    assert (board["mistakes"], board["checked"], board["roster"]) == (0, 0, [])


def test_classes_are_private_to_their_teacher(join: Join) -> None:
    classroom = make_class(join("Meera", "teacher"))
    other = join("Other", "teacher")
    student = join("Asha")
    for path in ("dashboard", "export.csv", "clusters/unit_conversion"):
        assert other.get(f"/api/classes/{classroom['id']}/{path}").status_code == 404
        assert student.get(f"/api/classes/{classroom['id']}/{path}").status_code == 403


def test_reteach_plan_drops_questions_with_wrong_answers(join: Join, gemini: FakeGemini) -> None:
    teacher = join("Meera", "teacher")
    classroom = make_class(teacher)
    submit_mistake(join("Asha", join_code=classroom["join_code"]), gemini, classroom["id"])
    good = QuickCheck(question="Good", answer="-5", problem=problem())
    bad = QuickCheck(question="Bad", answer="9", problem=problem(expected=[{"symbol": "x", "values": ["9"]}]))
    gemini.queue(
        ReteachOutline(insight="i", likely_cause="c", activity=["a", "b", "c"], quick_checks=[good, bad, good])
    )
    url = f"/api/classes/{classroom['id']}/clusters/sign_moving_terms"
    plan = teacher.post(f"{url}/reteach", json={"language": "en"}).json()
    assert [q["question"] for q in plan["quick_checks"]] == ["Good", "Good"]
    assert "Asha" not in gemini.requests[-1][1]
    assert teacher.get(url).json()["reteach"]["mistake_count"] == 1


def test_export_neutralises_spreadsheet_formulas(join: Join, gemini: FakeGemini) -> None:
    teacher = join("Meera", "teacher")
    classroom = make_class(teacher)
    student = TestClient(app)
    student.post(
        "/api/auth/signup",
        json={
            "name": "=HYPERLINK(1)",
            "email": "h@example.com",
            "password": "long enough",
            "role": "student",
            "join_code": classroom["join_code"],
        },
    )
    submit_mistake(student, gemini, classroom["id"])
    text = teacher.get(f"/api/classes/{classroom['id']}/export.csv").text
    assert "'=HYPERLINK(1)" in text
