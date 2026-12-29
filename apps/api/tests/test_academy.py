"""The Academy: curriculum files, tests, spaced review, own lessons and recipe links."""

import re
from datetime import timedelta
from pathlib import Path

import pytest

from brewing_api.application.academy import (
    EXAM_PER_MODULE,
    MODULE_QUESTIONS,
    REVIEW_QUESTIONS,
)
from brewing_api.application.academy_links import FAULT_LESSON, RULES, Facts, pick
from brewing_api.domain.education.curriculum import built_in, parse_module
from brewing_api.domain.education.questions import TOPICS
from brewing_api.domain.lab.models import OFF_FLAVORS
from brewing_api.platform.time import frozen_clock, utc_now
from tests.test_accounts import _add_brewery, _add_person, _open, _sign_in
from tests.test_recipe_actions import design  # noqa: F401

API = "/api/v1"
URL = f"{API}/academy"
WEB = Path(__file__).resolve().parents[2] / "web"
LESSONS = {x.id: x for m in built_in() for x in m.lessons}
QUESTIONS = {q.id: q for x in LESSONS.values() for q in x.questions}


def _answers(test: dict, wrong: int = 0) -> dict[str, int | None]:
    """Answer a test, getting the first ``wrong`` questions wrong."""
    given = {}
    for index, asked in enumerate(test["questions"]):
        right = QUESTIONS[asked["id"]].answer
        given[asked["id"]] = (right + 1) % 4 if index < wrong else right
    return given


def _take(client, kind, subject, wrong=0):
    test = client.get(f"{URL}/tests/{kind}/{subject}").json()
    response = client.post(f"{URL}/tests/{kind}/{subject}", json={"answers": _answers(test, wrong)})
    assert response.status_code == 201, response.text
    return response.json()


def _lesson(client, lesson_id):
    return client.get(f"{URL}/lessons/{lesson_id}").json()


# The curriculum itself


def test_curriculum_is_complete():
    modules = built_in()
    assert len({m.id for m in modules}) == len(modules) == 16
    assert len(LESSONS) == sum(len(m.lessons) for m in modules) == 52
    assert len(QUESTIONS) == sum(len(x.questions) for x in LESSONS.values()) == 312
    for module in modules:
        assert module.topic in TOPICS, module.id
        assert module.summary and module.lessons
        assert len([q for x in module.lessons for q in x.questions]) >= MODULE_QUESTIONS
        for lesson in module.lessons:
            assert lesson.takeaways, lesson.id
            assert all(url is None or url.startswith("https://") for _, url in lesson.sources)
            assert len(lesson.body.split()) > 120, lesson.id
            # Every lesson ends with a deeper part on the chemistry behind it.
            _, _, deeper = lesson.body.partition("\n### ")
            assert len(deeper.split()) > 120 and "\n### " not in deeper, lesson.id
            assert 1 <= lesson.level <= 3
            assert lesson.home or lesson.pro, lesson.id
    # The living module names its sources and when each lesson was last checked against them.
    assert all(x.checked and x.sources for x in modules[-1].lessons)


def test_right_answers_cannot_be_guessed_by_position():
    counts = [sum(q.answer == i for q in QUESTIONS.values()) for i in range(4)]
    assert min(counts) > len(QUESTIONS) * 0.15


def test_lesson_text_uses_only_what_the_page_can_show():
    for lesson in LESSONS.values():
        for line in lesson.body.split("\n"):
            assert not re.match(r"(#(?!## )|\?|\*(?!\*)|>|=|!|src:|<)", line), (lesson.id, line)
        assert lesson.body.count("**") % 2 == 0, lesson.id


def test_practice_links_open_a_real_page():
    for lesson in LESSONS.values():
        if lesson.practice and lesson.practice[1]:
            page = lesson.practice[1].split("?")[0].strip("/")
            assert (WEB / "app" / page / "page.tsx").exists(), (lesson.id, page)


@pytest.mark.parametrize("broken", ["- extra wrong answer\n", "* second right answer\n"])
def test_a_badly_written_question_is_refused(broken):
    text = "# M\nid: m\ntopic: water\nsummary: s\n\n## a | A\nText.\n\n?1 Why?\n* yes\n- no\n"
    with pytest.raises(ValueError, match=r"a\?1 needs"):
        parse_module(text + broken + "= because\n")


# Reading and testing


def test_answers_are_not_sent_with_the_questions(authenticated_client):
    lesson = _lesson(authenticated_client, "water-ph")
    assert lesson["status"] == "new" and "questions" not in lesson
    for path in ("lesson/water-ph", "module/water", "exam/course"):
        for asked in authenticated_client.get(f"{URL}/tests/{path}").json()["questions"]:
            assert set(asked) == {"id", "module_title", "prompt", "options"}
            assert len(asked["options"]) == 4


def test_lesson_check_marks_the_lesson_done(authenticated_client):
    failed = _take(authenticated_client, "lesson", "water-ph", wrong=2)
    assert (failed["correct"], failed["out_of"], failed["passed"]) == (4, 6, False)
    assert _lesson(authenticated_client, "water-ph")["status"] == "started"
    wrong = [r for r in failed["results"] if not r["correct"]]
    assert all(r["explanation"] and r["your_answer"] != r["right_answer"] for r in wrong)

    passed = _take(authenticated_client, "lesson", "water-ph", wrong=1)
    assert passed["percent"] == 83 and passed["passed"]
    # A worse retake doesn't undo it.
    _take(authenticated_client, "lesson", "water-ph", wrong=6)
    assert _lesson(authenticated_client, "water-ph")["status"] == "done"
    overview = authenticated_client.get(URL).json()
    assert overview["next"]["module_id"] == "water"
    assert overview["next"]["id"] == "water-ions"


def test_module_test_and_course_exam(authenticated_client):
    module = _take(authenticated_client, "module", "hops", wrong=2)
    assert module["out_of"] == MODULE_QUESTIONS and module["passed"]
    exam = _take(authenticated_client, "exam", "course", wrong=0)
    assert exam["out_of"] == EXAM_PER_MODULE * 16 and exam["percent"] == 100
    assert [m["out_of"] for m in exam["by_module"]] == [EXAM_PER_MODULE] * 16
    overview = authenticated_client.get(URL).json()
    assert overview["exam"]["passed"]
    hops = next(m for m in overview["modules"] if m["id"] == "hops")
    assert hops["test"]["percent"] == 80


def test_a_test_must_be_answered_whole(authenticated_client):
    test = authenticated_client.get(f"{URL}/tests/module/hops").json()
    url = f"{URL}/tests/module/hops"
    answers = _answers(test)
    first = next(iter(answers))
    short = {k: v for k, v in answers.items() if k != first}
    assert authenticated_client.post(url, json={"answers": short}).status_code == 422
    assert authenticated_client.post(url, json={"answers": {}}).status_code == 409
    foreign = {**short, "water-ph?1": 0}
    assert authenticated_client.post(url, json={"answers": foreign}).status_code == 409
    bad = {**answers, first: 9}
    assert authenticated_client.post(url, json={"answers": bad}).status_code == 422
    unknown = {**answers, first: None}
    result = authenticated_client.post(url, json={"answers": unknown}).json()
    assert result["correct"] == MODULE_QUESTIONS - 1
    for path in ("lesson/nope", "module/nope", "exam/nope", "review/nope"):
        assert authenticated_client.get(f"{URL}/tests/{path}").status_code == 404


def test_next_lesson_starts_at_the_weakest_placement_topic(authenticated_client):
    from tests.test_education import _answers as placement

    first = authenticated_client.get(URL).json()["next"]
    assert first["id"] == "process-flow" and first["why"] == "Next in the course"
    skilled = {topic: 3 for topic in TOPICS if topic != "yeast"}
    authenticated_client.post(f"{API}/education/placement", json={"answers": placement(skilled)})
    assert authenticated_client.get(URL).json()["next"]["module_id"] == "yeast"


# Retention


def _later(client, days):
    """The same person signing in again some days later."""
    clock = frozen_clock(utc_now() + timedelta(days=days))
    clock.__enter__()
    assert _sign_in(client, "brewer", "test-password-not-a-secret").status_code == 200
    return clock


def test_questions_come_back_spaced_out_and_measure_retention(authenticated_client):
    client = authenticated_client
    _take(client, "lesson", "water-ph", wrong=1)
    assert client.get(URL).json()["review_due"] == 0
    assert client.get(URL).json()["retention"] is None

    clock = _later(client, 1.1)  # Only the wrong one is back after a day.
    try:
        assert client.get(URL).json()["review_due"] == 1
    finally:
        clock.__exit__(None, None, None)

    clock = _later(client, 8)
    try:
        assert client.get(URL).json()["review_due"] == 6
        review = _take(client, "review", "review", wrong=1)
        assert review["out_of"] == 6
        after = client.get(URL).json()
        assert after["review_due"] == 0
        assert after["retention"] == {"percent": 83, "asked": 6}
    finally:
        clock.__exit__(None, None, None)

    clock = _later(client, 8 + 2)  # The wrong one waits a day again, the right ones longer.
    try:
        assert client.get(URL).json()["review_due"] == 1
    finally:
        clock.__exit__(None, None, None)


def test_review_is_kept_short_and_shuffled_answers_stay_right(authenticated_client):
    _take(authenticated_client, "exam", "course")
    clock = _later(authenticated_client, 30)
    try:
        assert authenticated_client.get(URL).json()["review_due"] == 48
        assert _take(authenticated_client, "review", "review")["percent"] == 100
        assert authenticated_client.get(URL).json()["review_due"] == 48 - REVIEW_QUESTIONS
    finally:
        clock.__exit__(None, None, None)


# Own lessons

OWN = {
    "module_id": "hops",
    "title": "Krush in the whirlpool",
    "body": "Our first two batches with Krush.\n\n- Peach\n- Low bite",
    "source_title": "House trial",
    "questions": [
        {"prompt": "Which aroma?", "options": ["Peach", "Pine"], "answer": 0, "explanation": "Yes."}
    ],
}


def test_own_lesson_joins_its_module_and_comes_back_when_changed(authenticated_client):
    client = authenticated_client
    created = client.post(f"{URL}/own-lessons", json=OWN)
    assert created.status_code == 201, created.text
    own = created.json()
    path = f"tests/lesson/{own['id']}"
    hops = next(m for m in client.get(URL).json()["modules"] if m["id"] == "hops")
    assert hops["lessons"][-1]["id"] == own["id"] and hops["lessons"][-1]["own"]

    asked = client.get(f"{URL}/{path}").json()["questions"][0]
    peach = next(o["key"] for o in asked["options"] if o["text"] == "Peach")
    assert client.post(f"{URL}/{path}", json={"answers": {asked["id"]: peach}}).json()["passed"]
    assert _lesson(client, own["id"])["status"] == "done"

    # A new title changes nothing to learn; new text does.
    own_url = f"{URL}/own-lessons/{own['id']}"
    changed = {**OWN, "title": "Krush", "questions": own["questions"]}
    assert client.put(own_url, json=changed).status_code == 200
    assert _lesson(client, own["id"])["status"] == "done"
    changed["body"] = "Three batches now, and 180 °F works best."
    changed["questions"] = [*own["questions"], {**OWN["questions"][0], "prompt": "Which again?"}]
    saved = client.put(own_url, json=changed).json()
    assert [q["number"] for q in saved["questions"]] == [1, 2]
    assert _lesson(client, own["id"])["status"] == "updated"
    assert client.get(URL).json()["review_due"] == 1
    assert client.get(URL).json()["news"][0]["id"] == own["id"]

    assert client.delete(own_url).status_code == 204
    assert client.get(f"{URL}/lessons/{own['id']}").status_code == 404
    assert client.get(URL).json()["review_due"] == 0


def test_own_lesson_needs_a_marked_answer_and_a_real_module(authenticated_client):
    question = {**OWN["questions"][0], "answer": 2}
    for bad in (
        {"questions": [question]},
        {"questions": []},
        {"module_id": "nope"},
        {"source_url": "javascript:alert(1)"},
        {"title": "  "},
    ):
        response = authenticated_client.post(f"{URL}/own-lessons", json={**OWN, **bad})
        assert response.status_code == 422, bad


# People and breweries


def test_progress_follows_the_person_and_own_lessons_stay_in_the_brewery(authenticated_client):
    client = authenticated_client
    home = client.get(f"{API}/auth/me").json()["brewery_id"]
    _take(client, "lesson", "water-ph")
    own = client.post(f"{URL}/own-lessons", json={**OWN, "module_id": "malt"}).json()
    _add_person(client, [home])

    assert _sign_in(client, "pat", "another-password-1").status_code == 200
    assert _lesson(client, "water-ph")["status"] == "new"
    assert _lesson(client, own["id"])["title"] == OWN["title"]
    assert client.get(f"{URL}/team").status_code == 403
    _take(client, "module", "hops")
    assert _sign_in(client, "brewer", "test-password-not-a-secret").status_code == 200

    rows = client.get(f"{URL}/team").json()
    assert [(r["lessons_done"], r["modules_passed"]) for r in rows] == [
        (1, []),
        (0, ["Hops"]),
    ]

    other = _add_brewery(client)
    _open(client, other if isinstance(other, str) else other["id"])
    assert _lesson(client, "water-ph")["status"] == "done"
    assert client.get(f"{URL}/lessons/{own['id']}").status_code == 404


def test_reset_clears_only_your_own_progress(authenticated_client):
    from tests.test_education import _answers as placement

    client = authenticated_client
    home = client.get(f"{API}/auth/me").json()["brewery_id"]
    own = client.post(f"{URL}/own-lessons", json={**OWN, "module_id": "malt"}).json()
    _add_person(client, [home])
    assert _sign_in(client, "pat", "another-password-1").status_code == 200
    _take(client, "module", "hops")
    assert _sign_in(client, "brewer", "test-password-not-a-secret").status_code == 200
    _take(client, "lesson", "water-ph")
    _take(client, "module", "hops")
    client.post(f"{API}/education/placement", json={"answers": placement({})})

    assert client.delete(f"{URL}/progress").status_code == 204
    clear = client.get(URL).json()
    assert clear["next"]["id"] == "process-flow" and clear["placement"] is None
    assert all(m["test"] is None for m in clear["modules"])
    assert {x["status"] for m in clear["modules"] for x in m["lessons"]} == {"new"}
    clock = _later(client, 30)
    try:
        assert client.get(URL).json()["review_due"] == 0
    finally:
        clock.__exit__(None, None, None)

    assert _lesson(client, own["id"])["title"] == OWN["title"]
    assert [r["modules_passed"] for r in client.get(f"{URL}/team").json()] == [[], ["Hops"]]


# Lessons for what is on screen


def test_every_rule_points_at_a_lesson():
    assert {lesson_id for lesson_id, *_ in RULES} <= set(LESSONS)
    assert set(FAULT_LESSON.values()) <= set(LESSONS)
    assert set(FAULT_LESSON) <= set(OFF_FLAVORS)


def test_rules_pick_what_the_recipe_needs():
    hazy = Facts(
        og=1.075,
        abv=7.5,
        srm=5,
        ibu=50,
        style="Hazy IPA",
        lines=[
            ("FERMENTABLE", "Pale Malt", "MASH", 7000),
            ("FERMENTABLE", "Flaked Oats", "MASH", 2000),
            ("HOP", "Citra", "WHIRLPOOL", 100),
            ("HOP", "Citra Cryo", "DRY_HOP", 100),
        ],
    )
    design_lessons = [lesson_id for lesson_id, _ in pick(hazy, "design")]
    assert design_lessons == ["new-hop-products", "hops-dry", "yeast-pitch", "boil-whirlpool"]
    assert pick(hazy, "mash")[0][0] == "malt-specialty"
    assert "quality-oxygen" in dict(pick(hazy, "package"))

    pils = Facts(og=1.048, abv=5, srm=3, style="German Pils", water_target=True)
    assert "ferm-lager" in dict(pick(pils, "design"))
    assert "hops-dry" not in dict(pick(pils, "ferment"))

    missed = Facts(og_miss=-8, fg_miss=6, off_flavors=("diacetyl", "metallic"))
    assert [x for x, _ in pick(missed, "results")] == [
        "ferm-stages",
        "sensory-faults",
        "ferm-stall",
        "process-math",
    ]


def test_recipe_draft_and_batch_get_lessons(authenticated_client, design):  # noqa: F811
    client = authenticated_client
    version = design["version_id"]
    saved = client.get(f"{URL}/for/recipe-versions/{version}").json()
    assert 1 <= len(saved) <= 4
    assert all(x["why"] and x["takeaways"] and x["status"] == "new" for x in saved)
    assert "design-hoppy" in [x["id"] for x in saved]

    lines = [
        {k: line[k] for k in ("ingredient_id", "amount", "unit", "use_stage")}
        for line in design["ingredients"]
    ]
    lines[1]["use_stage"] = "DRY_HOP"
    draft = client.post(f"{URL}/for/draft", json={"ingredients": lines, "og": 1.05}).json()
    assert draft[0]["id"] == "hops-dry"

    batch = client.post(
        f"{API}/lab/batches", json={"recipe_version_id": version, "label": "One"}
    ).json()
    url = f"{URL}/for/batches/{batch['id']}"
    assert "mash-enzymes" in [x["id"] for x in client.get(url).json()]
    assert client.get(f"{url}?step=water").json()[0]["id"] == "water-ph"
    assert client.get(f"{url}?step=nope").status_code == 422
    client.patch(f"{API}/lab/batches/{batch['id']}", json={"og": "1.030", "fg": "1.028"})
    assert client.get(f"{url}?step=results").json()[0]["id"] == "ferm-stall"
