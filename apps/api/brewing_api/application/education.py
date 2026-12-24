"""Education placement: score a quiz by topic and turn it into a study plan.

Each topic has one question per level (1-3). A topic is placed at the highest
level where that question and every easier one were answered correctly, so a
lucky guess on a hard question alone does not skip the basics. "I don't know"
is a valid answer and counts as not correct.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.auth import SignedIn
from brewing_api.application.errors import DomainError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.domain.education.models import PlacementResult
from brewing_api.domain.education.questions import (
    BY_ID,
    LEVELS,
    QUESTIONS,
    QUIZ_VERSION,
    TOPICS,
)

PLACED = {0: "Foundations", 1: "Foundations", 2: "Intermediate", 3: "Advanced"}
NEXT_STEP = {
    0: "Start with the foundations",
    1: "Review the foundations, then move on",
    2: "Work on the advanced material",
    3: "Solid; keep it current",
}


def quiz() -> dict:
    return {
        "quiz_version": QUIZ_VERSION,
        "topics": TOPICS,
        "questions": [
            {
                "id": q.id,
                "topic": q.topic,
                "level": q.level,
                "prompt": q.prompt,
                "options": list(q.options),
            }
            for q in QUESTIONS
        ],
    }


def score(answers: dict[str, int | None]) -> tuple[list[dict], str]:
    unknown = sorted(set(answers) - set(BY_ID))
    if unknown:
        raise DomainError(f"Unknown question ids: {', '.join(unknown)}")
    results = []
    for topic, title in TOPICS.items():
        questions = sorted((q for q in QUESTIONS if q.topic == topic), key=lambda q: q.level)
        correct = {q.level: answers.get(q.id) == q.answer for q in questions}
        reached = 0
        for q in questions:
            if not correct[q.level]:
                break
            reached = q.level
        review = [
            {
                "id": q.id,
                "level": q.level,
                "prompt": q.prompt,
                "your_answer": None if answers.get(q.id) is None else q.options[answers[q.id]],
                "correct_answer": q.options[q.answer],
                "explanation": q.explanation,
            }
            for q in questions
            if not correct[q.level]
        ]
        results.append(
            {
                "topic": topic,
                "title": title,
                "correct": sum(correct.values()),
                "out_of": len(questions),
                "level_reached": reached,
                "placement": PLACED[reached],
                "next_step": NEXT_STEP[reached],
                "review": review,
            }
        )
    # Study plan order: weakest topics first, ties in the order topics are listed.
    order = list(TOPICS)
    results.sort(key=lambda r: (r["level_reached"], r["correct"], order.index(r["topic"])))
    reached = sorted(r["level_reached"] for r in results)
    overall = LEVELS.get(max(1, reached[len(reached) // 2]), "Foundations")
    return results, overall


def submit(db: Session, signed_in: SignedIn, answers: dict[str, int | None]) -> PlacementResult:
    for question_id, choice in answers.items():
        question = BY_ID.get(question_id)
        if question is not None and choice is not None and not 0 <= choice < len(question.options):
            raise DomainError(f"Answer for {question_id} is not one of its options")
    topic_results, overall = score(answers)
    result = PlacementResult(
        owner_id=signed_in.brewery.id,
        account_id=signed_in.account.id,
        quiz_version=QUIZ_VERSION,
        answers=answers,
        topic_results=topic_results,
        overall_level=overall,
    )
    db.add(result)
    db.flush()
    audit(
        db,
        signed_in.brewery.id,
        "PLACEMENT_COMPLETED",
        "PlacementResult",
        result.id,
        {"overall": overall},
    )
    db.commit()
    db.refresh(result)
    return result


def find_latest(db: Session, signed_in: SignedIn) -> PlacementResult | None:
    """The person's own latest result, whichever brewery was open when they took the quiz."""
    return db.scalar(
        select(PlacementResult)
        .where(PlacementResult.account_id == signed_in.account.id)
        .order_by(PlacementResult.created_at.desc())
        .limit(1)
    )


def latest(db: Session, signed_in: SignedIn) -> PlacementResult:
    result = find_latest(db, signed_in)
    if result is None:
        raise NotFoundError("No placement quiz taken yet")
    return result
