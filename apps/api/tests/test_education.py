from brewing_api.application.education import score
from brewing_api.domain.education.questions import BY_ID, QUESTIONS, TOPICS

URL = "/api/v1/education/placement"


def _answers(correct_up_to: dict[str, int]) -> dict[str, int | None]:
    """Answer each topic correctly up to the given level, wrong above it."""
    answers: dict[str, int | None] = {}
    for q in QUESTIONS:
        if q.level <= correct_up_to.get(q.topic, 0):
            answers[q.id] = q.answer
        else:
            answers[q.id] = (q.answer + 1) % len(q.options)
    return answers


def test_question_bank_is_complete_and_varied():
    assert len(QUESTIONS) == 24
    for topic in TOPICS:
        assert sorted(q.level for q in QUESTIONS if q.topic == topic) == [1, 2, 3]
    for q in QUESTIONS:
        assert len(q.options) == 4 and len(set(q.options)) == 4
        assert 0 <= q.answer < 4
        assert q.explanation
    # The correct answer is not always in the same position.
    assert len({q.answer for q in QUESTIONS}) >= 3


def test_quiz_hides_answers(authenticated_client):
    body = authenticated_client.get(f"{URL}/quiz").json()
    assert len(body["questions"]) == 24
    assert all("answer" not in q and "explanation" not in q for q in body["questions"])


def test_placement_takes_highest_level_with_all_easier_correct():
    answers = _answers({"water": 3, "mash": 2, "hops": 1})
    # A lucky advanced answer without the intermediate one does not count.
    yeast_advanced = next(q for q in QUESTIONS if q.topic == "yeast" and q.level == 3)
    answers[yeast_advanced.id] = yeast_advanced.answer
    results, overall = score(answers)
    by_topic = {r["topic"]: r for r in results}
    assert by_topic["water"]["placement"] == "Advanced"
    assert by_topic["mash"]["placement"] == "Intermediate"
    assert by_topic["hops"]["placement"] == "Foundations"
    assert by_topic["yeast"]["level_reached"] == 0
    assert by_topic["yeast"]["correct"] == 1
    assert overall == "Foundations"
    # Weakest topics come first in the study plan.
    assert results[0]["level_reached"] == 0
    assert results[-1]["topic"] == "water"


def test_dont_know_counts_as_not_correct_and_is_reviewed():
    answers = _answers({topic: 3 for topic in TOPICS})
    answers["sensory-2"] = None
    results, overall = score(answers)
    sensory = next(r for r in results if r["topic"] == "sensory")
    assert sensory["level_reached"] == 1
    assert sensory["review"][0]["your_answer"] is None
    assert (
        sensory["review"][0]["correct_answer"]
        == BY_ID["sensory-2"].options[BY_ID["sensory-2"].answer]
    )
    assert overall == "Advanced"


def test_submit_saves_and_latest_returns_it(authenticated_client):
    assert authenticated_client.get(f"{URL}/latest").status_code == 404
    answers = _answers({topic: 2 for topic in TOPICS})
    created = authenticated_client.post(URL, json={"answers": answers})
    assert created.status_code == 201, created.text
    assert created.json()["overall_level"] == "Intermediate"
    latest = authenticated_client.get(f"{URL}/latest").json()
    assert latest["id"] == created.json()["id"]
    assert len(latest["topic_results"]) == 8


def test_bad_answers_are_rejected(authenticated_client):
    assert authenticated_client.post(URL, json={"answers": {"nope-1": 0}}).status_code == 400
    assert authenticated_client.post(URL, json={"answers": {"water-1": 9}}).status_code == 400
