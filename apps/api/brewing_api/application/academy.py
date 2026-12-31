"""The Academy: lessons, tests that measure knowledge, and spaced review that measures retention.

Four kinds of test share one bank of questions:

* lesson check: the lesson's own questions, right after reading it
* module test: ten questions from the module; passing it also works as a test-out
* course exam: three questions from every module
* review: questions seen before, when they are due

Every answer moves the question's card. A right answer after its waiting time doubles or triples
the wait; a wrong one brings it back tomorrow. Answers to questions last seen a week or more ago
are counted apart, because they show what was remembered rather than what was just read.
"""

from __future__ import annotations

import random
import uuid
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from brewing_api.application import education
from brewing_api.application.auth import SignedIn
from brewing_api.application.errors import DomainError, ForbiddenError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.application.skills import signed_off
from brewing_api.domain.education.curriculum import (
    CheckQuestion,
    Lesson,
    Module,
    built_in,
    shuffled,
)
from brewing_api.domain.education.models import (
    AcademyCard,
    AcademyLesson,
    AcademyTest,
    PlacementResult,
)
from brewing_api.domain.identity.models import Account, BreweryMember, User
from brewing_api.platform.time import utc_now

# Days until a question comes back, by right answers in a row.
WAITS = (1, 3, 7, 21, 60, 120)
REMEMBERED_AFTER = timedelta(days=7)
RETENTION_WINDOW = timedelta(days=180)
PASS_PERCENT = {"lesson": 75, "module": 80, "exam": 75, "review": 0}
MODULE_QUESTIONS = 10
EXAM_PER_MODULE = 3
REVIEW_QUESTIONS = 12
NEW_FOR = timedelta(days=60)
OWN = "own-"


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


class Course:
    """The built-in curriculum plus the open brewery's own lessons."""

    def __init__(self, db: Session, brewery: User) -> None:
        own: dict[str, list[Lesson]] = defaultdict(list)
        self.own_rows: dict[str, AcademyLesson] = {}
        for row in db.scalars(
            select(AcademyLesson)
            .where(AcademyLesson.owner_id == brewery.id)
            .order_by(AcademyLesson.created_at, AcademyLesson.id)
        ):
            lesson = _own_lesson(row)
            self.own_rows[lesson.id] = row
            own[row.module_id].append(lesson)
        self.modules: list[Module] = built_in()
        self.lessons_of = {m.id: [*m.lessons, *own[m.id]] for m in self.modules}
        self.module = {m.id: m for m in self.modules}
        self.lesson = {x.id: x for lessons in self.lessons_of.values() for x in lessons}
        self.question: dict[str, tuple[CheckQuestion, Lesson]] = {
            q.id: (q, x) for x in self.lesson.values() for q in x.questions
        }

    def get_lesson(self, lesson_id: str) -> Lesson:
        if lesson_id not in self.lesson:
            raise NotFoundError("Lesson not found")
        return self.lesson[lesson_id]

    def get_module(self, module_id: str) -> Module:
        if module_id not in self.module:
            raise NotFoundError("Module not found")
        return self.module[module_id]

    def bank(self, module_id: str) -> list[str]:
        return [q.id for x in self.lessons_of[module_id] for q in x.questions]


def _own_lesson(row: AcademyLesson) -> Lesson:
    lesson_id = f"{OWN}{row.id}"
    return Lesson(
        id=lesson_id,
        module_id=row.module_id,
        title=row.title,
        body=row.body,
        minutes=max(1, round(len(row.body.split()) / 180) + 1),
        revision=row.revision,
        checked=_utc(row.updated_at).date().isoformat(),
        sources=((row.source_title or row.source_url, row.source_url),)
        if row.source_title or row.source_url
        else (),
        questions=tuple(
            shuffled(
                CheckQuestion(
                    id=f"{lesson_id}?{q['number']}",
                    prompt=q["prompt"],
                    options=tuple(q["options"]),
                    answer=q["answer"],
                    explanation=q["explanation"],
                )
            )
            for q in row.questions
        ),
        own=True,
    )


class Progress:
    """One person's tests and cards."""

    def __init__(self, db: Session, account_id: uuid.UUID) -> None:
        self.tests = list(
            db.scalars(
                select(AcademyTest)
                .where(AcademyTest.account_id == account_id)
                .order_by(AcademyTest.created_at)
            )
        )
        self.cards = {
            card.question_id: card
            for card in db.scalars(select(AcademyCard).where(AcademyCard.account_id == account_id))
        }

    def lesson_status(self, lesson: Lesson) -> str:
        """new, started (tried, not passed), done, or updated since it was passed."""
        taken = [t for t in self.tests if t.kind == "lesson" and t.subject == lesson.id]
        passed = [t for t in taken if t.passed]
        if passed:
            return "done" if max(t.revision for t in passed) >= lesson.revision else "updated"
        return "started" if taken else "new"

    def best(self, kind: str, subject: str) -> AcademyTest | None:
        tests = [t for t in self.tests if t.kind == kind and t.subject == subject]
        return max(tests, key=lambda t: (t.correct / t.out_of, t.created_at), default=None)

    def due(self, course: Course, now: datetime) -> list[str]:
        """Questions to review now, longest overdue first."""
        due = []
        for question_id, card in self.cards.items():
            if question_id not in course.question:
                continue  # Removed from the course, or another brewery's lesson.
            _question, lesson = course.question[question_id]
            if card.revision < lesson.revision:
                due.append((datetime.min.replace(tzinfo=UTC), question_id))
            elif _utc(card.due_at) <= now:
                due.append((_utc(card.due_at), question_id))
        return [question_id for _, question_id in sorted(due)]

    def retention(self, now: datetime) -> dict | None:
        recent = [t for t in self.tests if _utc(t.created_at) >= now - RETENTION_WINDOW]
        right = sum(t.remembered[0] for t in recent if t.remembered)
        asked = sum(t.remembered[1] for t in recent if t.remembered)
        return {"percent": round(100 * right / asked), "asked": asked} if asked else None


def _score(test: AcademyTest | None) -> dict | None:
    if test is None:
        return None
    return {
        "correct": test.correct,
        "out_of": test.out_of,
        "percent": round(100 * test.correct / test.out_of),
        "passed": test.passed,
        "taken_at": _utc(test.created_at),
    }


def _brief(lesson: Lesson, progress: Progress) -> dict:
    return {
        "id": lesson.id,
        "module_id": lesson.module_id,
        "title": lesson.title,
        "minutes": lesson.minutes,
        "level": lesson.level,
        "audience": lesson.audience,
        "own": lesson.own,
        "status": progress.lesson_status(lesson),
    }


def _module_done(course: Course, progress: Progress, module: Module) -> bool:
    best = progress.best("module", module.id)
    return best is not None and best.passed


def _next_lesson(course: Course, progress: Progress, weak_topics: list[str]) -> dict | None:
    """Finish the module that was begun; otherwise start with the weakest placement topic."""
    open_modules = [m for m in course.modules if not _module_done(course, progress, m)]
    status = {x.id: progress.lesson_status(x) for x in course.lesson.values()}

    def rank(module: Module) -> tuple:
        lessons = course.lessons_of[module.id]
        begun = any(status[x.id] != "new" for x in lessons)
        weak = weak_topics.index(module.topic) if module.topic in weak_topics else 99
        return (not begun, module.audience == "pro", weak, course.modules.index(module))

    for module in sorted(open_modules, key=rank):
        for lesson in course.lessons_of[module.id]:
            if status[lesson.id] != "done":
                return {
                    **_brief(lesson, progress),
                    "module_title": module.title,
                    "why": "Carry on where you left off"
                    if any(status[x.id] != "new" for x in course.lessons_of[module.id])
                    else "Your weakest topic in the placement quiz"
                    if weak_topics and module.topic == weak_topics[0]
                    else "Next in the course",
                }
    return None


def overview(db: Session, signed_in: SignedIn) -> dict:
    now = utc_now()
    course = Course(db, signed_in.brewery)
    progress = Progress(db, signed_in.account.id)
    placement = education.find_latest(db, signed_in)
    shown = signed_off(db, signed_in.brewery.id, signed_in.account.id)
    weak = [r["topic"] for r in placement.topic_results] if placement else []
    news = [
        x
        for x in course.lesson.values()
        if x.checked
        and datetime.fromisoformat(x.checked).replace(tzinfo=UTC) >= now - NEW_FOR
        and progress.lesson_status(x) != "done"
    ]
    news.sort(key=lambda x: (x.checked, x.own), reverse=True)
    return {
        "modules": [
            {
                "id": m.id,
                "title": m.title,
                "summary": m.summary,
                "audience": m.audience,
                "lessons": [_brief(x, progress) for x in course.lessons_of[m.id]],
                "test": _score(progress.best("module", m.id)),
                "skills": len(m.skills),
                "skills_shown": sum(s.id in shown for s in m.skills),
            }
            for m in course.modules
        ],
        "exam": _score(progress.best("exam", "course")),
        "review_due": len(progress.due(course, now)),
        "retention": progress.retention(now),
        "placement": {"level": placement.overall_level, "taken_at": _utc(placement.created_at)}
        if placement
        else None,
        "next": _next_lesson(course, progress, weak),
        "news": [_brief(x, progress) for x in news],
        "can_see_team": signed_in.account.is_admin,
    }


def lesson(db: Session, signed_in: SignedIn, lesson_id: str) -> dict:
    course = Course(db, signed_in.brewery)
    progress = Progress(db, signed_in.account.id)
    found = course.get_lesson(lesson_id)
    module = course.module[found.module_id]
    siblings = course.lessons_of[module.id]
    index = siblings.index(found)
    after = siblings[index + 1] if index + 1 < len(siblings) else None
    return {
        **_brief(found, progress),
        "module_title": module.title,
        "body": found.body,
        "takeaways": list(found.takeaways),
        "home": found.home,
        "pro": found.pro,
        "practice": {"text": found.practice[0], "href": found.practice[1]}
        if found.practice
        else None,
        "sources": [{"title": title, "url": url} for title, url in found.sources],
        "checked": found.checked,
        "revision": found.revision,
        "score": _score(progress.best("lesson", found.id)),
        "next": {"id": after.id, "title": after.title} if after else None,
    }


# Tests


def _ask(course: Course, question_ids: list[str]) -> list[dict]:
    """Questions as shown: options in a new order each time, never saying which is right."""
    asked = []
    for question_id in question_ids:
        question, found = course.question[question_id]
        options = [{"key": i, "text": text} for i, text in enumerate(question.options)]
        random.shuffle(options)
        asked.append(
            {
                "id": question.id,
                "module_title": course.module[found.module_id].title,
                "prompt": question.prompt,
                "options": options,
            }
        )
    return asked


def _pool(course: Course, progress: Progress, kind: str, subject: str) -> tuple[str, list, int]:
    """Title, the groups of questions it may draw from, and how many from each."""
    if kind == "lesson":
        found = course.get_lesson(subject)
        return found.title, [[q.id for q in found.questions]], len(found.questions)
    if kind == "module":
        module = course.get_module(subject)
        return module.title, [course.bank(module.id)], MODULE_QUESTIONS
    if kind == "exam" and subject == "course":
        return "Course exam", [course.bank(m.id) for m in course.modules], EXAM_PER_MODULE
    if kind == "review" and subject == "review":
        return "Review", [progress.due(course, utc_now())], REVIEW_QUESTIONS
    raise NotFoundError("Test not found")


def start_test(db: Session, signed_in: SignedIn, kind: str, subject: str) -> dict:
    course = Course(db, signed_in.brewery)
    progress = Progress(db, signed_in.account.id)
    title, groups, count = _pool(course, progress, kind, subject)
    picked: list[str] = []
    for group in groups:
        size = min(count, len(group))
        # Review takes the most overdue. The others draw at random, so a retake differs.
        picked += group[:size] if kind == "review" else random.sample(group, size)
    if kind != "lesson":
        random.shuffle(picked)
    return {
        "kind": kind,
        "subject": subject,
        "title": title,
        "pass_percent": PASS_PERCENT[kind],
        "questions": _ask(course, picked),
    }


def submit_test(
    db: Session, signed_in: SignedIn, kind: str, subject: str, answers: dict[str, int | None]
) -> dict:
    now = utc_now()
    course = Course(db, signed_in.brewery)
    progress = Progress(db, signed_in.account.id)
    _title, groups, count = _pool(course, progress, kind, subject)
    _check_answers(course, kind, groups, count, answers)

    results, by_module = [], defaultdict(lambda: [0, 0])
    remembered = [0, 0]
    for question_id, choice in answers.items():
        question, found = course.question[question_id]
        right = choice == question.answer
        by_module[found.module_id][0] += right
        by_module[found.module_id][1] += 1
        card = progress.cards.get(question_id)
        if card is not None and now - _utc(card.answered_at) >= REMEMBERED_AFTER:
            remembered[0] += right
            remembered[1] += 1
        _move_card(db, signed_in.account.id, card, question_id, found.revision, right, now)
        results.append(
            {
                "id": question_id,
                "lesson_id": found.id,
                "lesson_title": found.title,
                "prompt": question.prompt,
                "correct": right,
                "your_answer": None if choice is None else question.options[choice],
                "right_answer": question.options[question.answer],
                "explanation": question.explanation,
            }
        )
    correct = sum(r["correct"] for r in results)
    percent = 100 * correct / len(results)
    test = AcademyTest(
        account_id=signed_in.account.id,
        kind=kind,
        subject=subject,
        revision=course.lesson[subject].revision if kind == "lesson" else 1,
        correct=correct,
        out_of=len(results),
        passed=percent >= PASS_PERCENT[kind],
        by_module=dict(by_module),
        remembered=remembered,
    )
    db.add(test)
    db.flush()
    audit(
        db,
        signed_in.brewery.id,
        "ACADEMY_TEST_TAKEN",
        "AcademyTest",
        test.id,
        {"kind": kind, "subject": subject, "correct": correct, "out_of": len(results)},
    )
    db.commit()
    return {
        "kind": kind,
        "subject": subject,
        "pass_percent": PASS_PERCENT[kind],
        **_score(test),
        "results": results,
        "by_module": [
            {
                "id": m.id,
                "title": m.title,
                "correct": by_module[m.id][0],
                "out_of": by_module[m.id][1],
            }
            for m in course.modules
            if m.id in by_module
        ],
    }


def _check_answers(
    course: Course, kind: str, groups: list[list[str]], count: int, answers: dict[str, int | None]
) -> None:
    """The whole test, and nothing else, must be answered; "I don't know" is null."""
    allowed = {question_id for group in groups for question_id in group}
    if not answers or not set(answers) <= allowed:
        raise DomainError("The test changed since it was opened. Start it again.", 409)
    if kind == "review":
        complete = len(answers) <= count
    else:
        complete = all(sum(q in answers for q in g) == min(count, len(g)) for g in groups)
    if not complete:
        raise DomainError("Answer every question, or choose I don't know", 422)
    for question_id, choice in answers.items():
        if choice is not None and not 0 <= choice < len(course.question[question_id][0].options):
            raise DomainError("An answer is not one of the options", 422)


def _move_card(
    db: Session,
    account_id: uuid.UUID,
    card: AcademyCard | None,
    question_id: str,
    revision: int,
    right: bool,
    now: datetime,
) -> None:
    if card is None:
        card = AcademyCard(account_id=account_id, question_id=question_id, streak=0, due_at=now)
        db.add(card)
    was_due = _utc(card.due_at) <= now or (card.revision or 0) < revision
    if not right:
        card.streak = 0
    elif was_due:
        card.streak = min(card.streak + 1, len(WAITS) - 1)
    if not right or was_due:
        card.due_at = now + timedelta(days=WAITS[card.streak])
    # Answering early proves little, so it neither earns a longer wait nor resets this one.
    card.answered_at = now
    card.revision = revision


def reset_progress(db: Session, signed_in: SignedIn) -> None:
    """Start the course over: this person's tests, reviews and placement, in every brewery."""
    removed = {
        table.__tablename__: db.execute(
            delete(table).where(table.account_id == signed_in.account.id)
        ).rowcount
        for table in (AcademyTest, AcademyCard, PlacementResult)
    }
    audit(
        db,
        signed_in.brewery.id,
        "ACADEMY_PROGRESS_RESET",
        "Account",
        signed_in.account.id,
        removed,
    )
    db.commit()


# The brewery's own lessons


def _own_row(db: Session, brewery: User, lesson_id: str) -> AcademyLesson:
    course = Course(db, brewery)
    if lesson_id not in course.own_rows:
        raise NotFoundError("Lesson not found")
    return course.own_rows[lesson_id]


def own_lesson(db: Session, brewery: User, lesson_id: str) -> dict:
    row = _own_row(db, brewery, lesson_id)
    return {
        "id": lesson_id,
        "module_id": row.module_id,
        "title": row.title,
        "body": row.body,
        "source_title": row.source_title,
        "source_url": row.source_url,
        "questions": row.questions,
    }


def save_own_lesson(db: Session, brewery: User, command, lesson_id: str | None = None) -> dict:
    if command.module_id not in {m.id for m in built_in()}:
        raise DomainError("Choose one of the modules", 422)
    row = _own_row(db, brewery, lesson_id) if lesson_id else None
    questions = [q.model_dump() for q in command.questions]
    # An edited question keeps its number, and so its review history; a new one gets the next.
    old = {q["number"]: q for q in row.questions} if row else {}
    numbers = max(old, default=0)
    for q in questions:
        if q["number"] not in old:
            numbers += 1
            q["number"] = numbers
    if len({q["number"] for q in questions}) != len(questions):
        raise DomainError("Two questions have the same number", 422)
    if row is None:
        row = AcademyLesson(owner_id=brewery.id, revision=1)
        db.add(row)
    elif (row.body, row.questions) != (command.body, questions):
        row.revision += 1
    row.module_id = command.module_id
    row.title = command.title
    row.body = command.body
    row.source_title = command.source_title
    row.source_url = command.source_url
    row.questions = questions
    row.updated_at = utc_now()
    db.flush()
    audit(db, brewery.id, "ACADEMY_LESSON_SAVED", "AcademyLesson", row.id, {"title": row.title})
    db.commit()
    return own_lesson(db, brewery, f"{OWN}{row.id}")


def delete_own_lesson(db: Session, brewery: User, lesson_id: str) -> None:
    row = _own_row(db, brewery, lesson_id)
    audit(db, brewery.id, "ACADEMY_LESSON_DELETED", "AcademyLesson", row.id, {"title": row.title})
    db.delete(row)
    db.commit()


def team(db: Session, signed_in: SignedIn) -> list[dict]:
    """How everyone in this brewery is doing, for the person who manages it."""
    if not signed_in.account.is_admin:
        raise ForbiddenError("Only the first sign-in can see the team")
    now = utc_now()
    course = Course(db, signed_in.brewery)
    people = db.scalars(
        select(Account)
        .join(BreweryMember, BreweryMember.account_id == Account.id)
        .where(BreweryMember.brewery_id == signed_in.brewery.id, Account.is_active.is_(True))
        .order_by(Account.created_at, Account.id)
    )
    rows = []
    for person in people:
        progress = Progress(db, person.id)
        lessons = [progress.lesson_status(x) for x in course.lesson.values()]
        rows.append(
            {
                "id": person.id,
                "name": person.display_name or person.username,
                "lessons_done": sum(s in ("done", "updated") for s in lessons),
                "lessons": len(lessons),
                "modules_passed": [
                    m.title for m in course.modules if _module_done(course, progress, m)
                ],
                "modules": len(course.modules),
                "skills_shown": len(signed_off(db, signed_in.brewery.id, person.id)),
                "skills": sum(len(m.skills) for m in course.modules),
                "exam": _score(progress.best("exam", "course")),
                "retention": progress.retention(now),
                "review_due": len(progress.due(course, now)),
                "last_active": max((_utc(t.created_at) for t in progress.tests), default=None),
            }
        )
    return rows
