"""Ready problems and guest visitors: everything here has to work with the model switched off."""

import json
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.engine.worker import run_engine
from app.examples import CLASS, HISTORY, PROBLEMS
from app.gemini.client import GeminiUnavailable
from app.gemini.outputs import LineModel, ProblemModel, ReasonReview
from app.main import app
from app.models import now
from app.taxonomy import MISCONCEPTIONS, TOPICS
from app.tutor import typed
from app.tutor.analysis import engine_payload
from tests.conftest import FakeGemini
from tests.test_worksheets import Join, send

MATHS, PHYSICS = 0, 1


@pytest.fixture
def guest(gemini: FakeGemini) -> TestClient:
    client = TestClient(app)
    assert client.post("/api/auth/guest", json={"language": "en"}).status_code == 201
    return client


def open_example(client: TestClient, name: str) -> dict[str, Any]:
    response = client.post(f"/api/examples/{name}")
    assert response.status_code == 201, response.text
    return dict(response.json())


def dashboard(client: TestClient, subject: int = MATHS) -> dict[str, Any]:
    """The guest teacher's view of one of their two classes, switching there and back."""
    assert client.post("/api/auth/guest/switch").json()["role"] == "teacher"
    classroom = client.get("/api/classes").json()[subject]
    data = client.get(f"/api/classes/{classroom['id']}/dashboard").json()
    assert client.post("/api/auth/guest/switch").json()["role"] == "student"
    return dict(data)


def count(data: dict[str, Any], slug: str) -> int:
    return next((c["count"] for c in data["clusters"] if c["misconception"]["slug"] == slug), 0)


# ---- what is stored is true ----------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", PROBLEMS)
def test_the_engine_still_agrees_with_every_example(name: str) -> None:
    analysis = PROBLEMS[name]["analysis"]
    lines = [LineModel.model_validate(line) for line in analysis["lines"]]
    report = run_engine(engine_payload(ProblemModel.model_validate(analysis["problem_model"]), lines))
    assert report["first_error"] == analysis["error_step"]
    assert report["reference"]["expected_matches"] is True
    assert analysis["verified"] and len(PROBLEMS[name]["steps"]) == len(lines)


@pytest.mark.parametrize("name", [n for n, p in PROBLEMS.items() if p["board"]["kind"] == "redpen"])
def test_every_broken_line_is_false_and_the_rest_is_true(name: str) -> None:
    problem = ProblemModel.model_validate(PROBLEMS[name]["analysis"]["problem_model"])
    content = PROBLEMS[name]["board"]["content"]
    assert len(content["breaks"]) >= 2
    for broken in content["breaks"]:
        for number, text in enumerate(content["lines"], 1):
            shown = broken["text"] if number == broken["line"] else text
            review = typed.read(shown, problem, "en")
            if review is None:
                assert number == 1, "only the general formula cannot be read on its own"
                continue
            [step] = run_engine(engine_payload(problem, review.lines))["steps"]
            assert (step["verdict"] == "fail") == (number == broken["line"]), shown


@pytest.mark.parametrize("item", HISTORY, ids=lambda item: item["problem_text"])
def test_the_engine_agrees_with_what_a_guest_has_done_before(item: dict[str, Any]) -> None:
    lines = [LineModel.model_validate(line) for line in item["analysis"]["lines"]]
    report = run_engine(engine_payload(ProblemModel.model_validate(item["analysis"]["problem_model"]), lines))
    assert report["first_error"] == item["analysis"]["error_step"]
    assert report == item["analysis"]["report"]


def test_the_example_class_uses_known_names() -> None:
    for item in [*CLASS["mistakes"], *CLASS["right"]]:
        assert item["topic"] in TOPICS
    for item in CLASS["mistakes"]:
        assert item["misconception"] in MISCONCEPTIONS
        assert 1 <= item["error_step"] <= len(item["steps"])
        assert item["summary"]["en"] and item["summary"]["hi"]


# ---- a guest's dashboards --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("language", ["en", "hi"])
def test_a_guest_starts_with_dashboards_that_have_something_on_them(gemini: FakeGemini, language: str) -> None:
    client = TestClient(app)
    client.post("/api/auth/guest", json={"language": language})
    home, assigned = client.get("/api/worksheets").json(), client.get("/api/assignments").json()
    assert all(w["example"] for w in home["worksheets"])
    assert (home["checked"], home["solved"]) == (5, 4)
    assert [(t["checked"], t["solved"]) for t in home["topics"]] == [(3, 2), (1, 1), (1, 1)]
    today = (now() + timedelta(hours=5, minutes=30)).date().isoformat()
    waiting = [a["due_on"] for a in assigned if a["state"] == "todo"]
    assert (len(assigned), len(waiting)) == (6, 4)
    assert (sum(d == today for d in waiting), sum(d < today for d in waiting)) == (1, 1)
    for item in home["worksheets"]:
        opened = client.get(f"/api/worksheets/{item['id']}")
        assert opened.status_code == 200, opened.text
        assert opened.json()["answers"] == [] or opened.json()["assignment"] is None

    client.post("/api/auth/guest/switch")
    overview = client.get("/api/overview").json()
    assert (overview["students"], len(overview["questions"])) == (6, 3)
    assert overview["need_practice"] >= 3 and overview["done_this_week"] >= 5
    assert [c["right"] / c["checked"] for c in overview["chapters"]] == sorted(
        c["right"] / c["checked"] for c in overview["chapters"]
    )
    assert all(c["students"] for c in overview["chapters"])


def test_a_guest_can_finish_what_they_seem_to_have_started(guest: TestClient, gemini: FakeGemini) -> None:
    [going] = [w for w in guest.get("/api/worksheets").json()["worksheets"] if w["status"] == "tutoring"]
    w = guest.get(f"/api/worksheets/{going['id']}").json()
    w = send(guest, w, "board/choice", part="gap", choice=[c["value"] for c in w["board"]["gap"]["choices"]].index("+"))
    assert w["board"]["at"] == "own"
    w = send(guest, w, "attempts", text="5x - 2x = 9 + 6", language="en")
    w = send(guest, w, "attempts", text="x = 5", language="en")
    assert (w["status"], gemini.requests) == ("solved", [])


# ---- a guest's visit -------------------------------------------------------------------------------------------------------


def test_every_example_runs_to_the_end_without_the_model(guest: TestClient, gemini: FakeGemini) -> None:
    listed = guest.get("/api/examples").json()
    assert [p["id"] for p in listed] == list(PROBLEMS)
    fixes = {
        "sign": ["2x - 5x = 9 + 6", "x = -5"],
        "train": ["v = 20 m/s", "d = 200 m"],
        "root": ["x(x - 5) = 0", "x = 0 or x = 5"],
        "bracket": ["3x - 6 = 9", "x = 5"],
    }
    for name, tries in fixes.items():
        w = open_example(guest, name)
        assert (w["status"], w["example"], w["solution"]) == ("tutoring", True, None)
        right = PROBLEMS[name]["board"]["content"]["gap"]["right"]
        w = send(guest, w, "board/choice", part="gap", choice=right)
        assert w["board"]["at"] == "own"
        for text in tries:
            w = send(guest, w, "attempts", text=text, language="en")
        assert w["status"] == "solved", name
        assert send(guest, w, "reveal")["solution"]["steps"]
    assert gemini.requests == []


def test_the_red_pen_example_ends_even_when_the_model_is_busy(guest: TestClient, gemini: FakeGemini) -> None:
    w = open_example(guest, "ball")
    first = PROBLEMS["ball"]["board"]["content"]["breaks"][0]
    w = send(guest, w, "board/line", line=first["line"])
    gemini.queue(GeminiUnavailable("busy"), schema="ReasonReview")
    w = send(guest, w, "board/reason", text="gravity pulls down", language="en")
    assert (w["board"]["at"], w["board"]["passed"], w["board"]["another"]) == ("shown", False, True)
    assert w["board"]["why"]["en"] == first["why"]["en"]


def test_their_own_work_arrives_in_the_example_class(guest: TestClient, gemini: FakeGemini) -> None:
    before = dashboard(guest, PHYSICS)
    open_example(guest, "train")
    w = open_example(guest, "ball")
    middle = dashboard(guest, PHYSICS)
    assert count(middle, "unit_conversion") == count(before, "unit_conversion") + 1
    assert (middle["right"], middle["understood"]) == (before["right"] + 1, before["understood"])

    w = send(guest, w, "board/line", line=PROBLEMS["ball"]["board"]["content"]["breaks"][0]["line"])
    gemini.queue(ReasonReview(understood=True, reply="Yes."))
    send(guest, w, "board/reason", text="gravity pulls down", language="en")
    after = dashboard(guest, PHYSICS)
    assert after["understood"] == before["understood"] + 1
    [me] = [row for row in after["roster"] if row["name"] == "Guest student"]
    assert (me["right"], me["understood"], me["mistakes"]) == (2, 2, 1)
    assert all("example" in row["name"] for row in after["roster"] if row is not me and row["id"] != me["id"])


def test_opening_an_example_again(guest: TestClient) -> None:
    before = count(dashboard(guest), "sign_moving_terms")
    w = open_example(guest, "sign")
    assert open_example(guest, "sign")["id"] == w["id"]
    for text in ("2x - 5x = 9 + 6", "x = -5"):
        send(guest, w, "attempts", text=text, language="en")
    again = open_example(guest, "sign")
    assert again["id"] != w["id"] and again["status"] == "tutoring"
    assert count(dashboard(guest), "sign_moving_terms") == before + 1, "practising twice is not a second mistake"


def test_an_example_gives_nothing_away_early(guest: TestClient) -> None:
    w = open_example(guest, "sign")
    assert (w["answers"], w["solution"], w["can_reveal"]) == ([], None, False)
    assert "-5" not in json.dumps(w["board"])
    assert guest.post(f"/api/worksheets/{w['id']}/reveal").status_code == 403
    ball = open_example(guest, "ball")
    assert ball["board"]["why"] is None and "Gravity" not in json.dumps(ball)


def test_guests_are_kept_apart(guest: TestClient, gemini: FakeGemini) -> None:
    w = open_example(guest, "sign")
    other = TestClient(app)
    other.post("/api/auth/guest", json={"language": "hi"})
    assert [c["name"] for c in other.get("/api/me").json()["classes"]] == ["कक्षा 10-B: गणित", "कक्षा 10-B: भौतिकी"]
    assert other.get(f"/api/worksheets/{w['id']}").status_code == 404
    assert w["id"] not in [item["id"] for item in other.get("/api/worksheets").json()["worksheets"]]
    assert count(dashboard(other), "sign_moving_terms") == count(dashboard(guest), "sign_moving_terms") - 1


def test_a_guest_cannot_be_signed_in_to(guest: TestClient) -> None:
    email = guest.get("/api/me").json()["email"]
    for password in ("!", "", "password"):
        assert TestClient(app).post("/api/auth/signin", json={"email": email, "password": password}).status_code == 401


def test_only_guests_can_switch_sides(join: Join) -> None:
    assert join("Asha").post("/api/auth/guest/switch").status_code == 403
    assert TestClient(app).post("/api/auth/guest/switch").status_code == 401


def test_the_old_session_ends_when_switching(guest: TestClient) -> None:
    old = dict(guest.cookies)
    guest.post("/api/auth/guest/switch")
    stale = TestClient(app, cookies=old)
    assert stale.get("/api/me").json() is None


def test_an_account_can_open_examples_without_them_counting(join: Join) -> None:
    client = join("Asha")
    w = open_example(client, "train")
    assert (w["example"], w["class_name"]) == (True, None)
    assert client.get("/api/worksheets").json()["patterns"] == []
    assert client.post("/api/examples/nope").status_code == 404
