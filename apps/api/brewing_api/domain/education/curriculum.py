"""The Academy's built-in curriculum, read from the text files in data/academy.

One file per module, so lessons can be written and reviewed without touching code:

    # Module title
    id: water                   module fields until the first lesson
    topic: water                placement-quiz topic it belongs to
    skill: skill-id | Title     something to show in the brewery, with what to look for:
    + What the person signing off should see
    ## lesson-id | Lesson title
    minutes: 6                  lesson fields, then takeaways, text and questions
    ! A takeaway shown on brew day and at the top of the lesson.
    Text, with **bold**, "- " lists, "1. " lists and "| a | b |" tables.
    ### Heading                 starts a deeper part of the text, such as its chemistry
    ~ A + B → C                 a formula on a line of its own
    > Home: / > Pro: / > Try: text | /page-in-the-app
    src: Title | https://...
    ?1 Question                 the number keeps a question's history when its wording changes
    * right answer
    - wrong answer (three of them)
    = why

Raise a lesson's ``revision`` when its facts change: everyone who finished it is shown that it
was updated, and its questions come back for review. A skill's id must never be reused, because
sign-offs are stored under it.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "academy"
FIELD = re.compile(r"^([a-z]+): (.+)$")
OPTIONS = 4


@dataclass(frozen=True)
class CheckQuestion:
    id: str
    prompt: str
    options: tuple[str, ...]
    answer: int
    explanation: str


@dataclass(frozen=True)
class Lesson:
    id: str
    module_id: str
    title: str
    body: str
    minutes: int = 5
    level: int = 1
    revision: int = 1
    checked: str | None = None
    audience: str = "all"
    takeaways: tuple[str, ...] = ()
    home: str | None = None
    pro: str | None = None
    practice: tuple[str, str | None] | None = None
    sources: tuple[tuple[str, str | None], ...] = ()
    questions: tuple[CheckQuestion, ...] = ()
    own: bool = False


@dataclass(frozen=True)
class Skill:
    id: str
    title: str
    look_for: tuple[str, ...]


@dataclass(frozen=True)
class Module:
    id: str
    title: str
    summary: str
    topic: str
    audience: str = "all"
    lessons: tuple[Lesson, ...] = field(default=())
    skills: tuple[Skill, ...] = field(default=())


def shuffled(question: CheckQuestion) -> CheckQuestion:
    """Put the options in a fixed, question-specific order, so position gives nothing away."""
    order = list(range(len(question.options)))
    random.Random(question.id).shuffle(order)
    return replace(
        question,
        options=tuple(question.options[i] for i in order),
        answer=order.index(question.answer),
    )


def _pair(text: str) -> tuple[str, str | None]:
    title, _, target = text.partition(" | ")
    return title.strip(), target.strip() or None


def _question(lesson_id: str, lines: list[str]) -> CheckQuestion:
    number, _, prompt = lines[0][1:].partition(" ")
    right = [line[2:] for line in lines if line.startswith("* ")]
    options = [line[2:] for line in lines if line.startswith(("* ", "- "))]
    why = [line[2:] for line in lines if line.startswith("= ")]
    if len(right) != 1 or len(set(options)) != OPTIONS or len(why) != 1:
        raise ValueError(f"{lesson_id}?{number} needs 4 options, 1 right answer and 1 reason")
    return shuffled(
        CheckQuestion(
            id=f"{lesson_id}?{number}",
            prompt=prompt,
            options=tuple(options),
            answer=options.index(right[0]),
            explanation=why[0],
        )
    )


def _lesson(module_id: str, audience: str, text: str) -> Lesson:
    head, *lines = text.strip("\n").split("\n")
    lesson_id, title = _pair(head)
    fields: dict[str, str] = {}
    while lines and (match := FIELD.match(lines[0])):
        fields[match[1]] = match[2]
        lines.pop(0)
    body: list[str] = []
    takeaways, sources, notes = [], [], {}
    questions: list[list[str]] = []
    for line in lines:
        if line.startswith("?"):
            questions.append([line])
        elif questions:
            questions[-1].append(line)
        elif line.startswith("! "):
            takeaways.append(line[2:])
        elif line.startswith("src: "):
            sources.append(_pair(line[5:]))
        elif line.startswith("> "):
            kind, _, note = line[2:].partition(": ")
            notes[kind.lower()] = note
        else:
            body.append(line)
    return Lesson(
        id=lesson_id,
        module_id=module_id,
        title=title or lesson_id,
        body="\n".join(body).strip(),
        minutes=int(fields.get("minutes", 5)),
        level=int(fields.get("level", 1)),
        revision=int(fields.get("revision", 1)),
        checked=fields.get("checked"),
        audience=fields.get("audience", audience),
        takeaways=tuple(takeaways),
        home=notes.get("home"),
        pro=notes.get("pro"),
        practice=_pair(notes["try"]) if "try" in notes else None,
        sources=tuple(sources),
        questions=tuple(_question(lesson_id, q) for q in questions),
    )


def _skills(lines: list[str]) -> tuple[Skill, ...]:
    skills: list[Skill] = []
    for line in lines:
        if line.startswith("skill: "):
            skill_id, title = _pair(line[7:])
            skills.append(Skill(id=skill_id, title=title or skill_id, look_for=()))
        elif line.startswith("+ "):
            skills[-1] = replace(skills[-1], look_for=(*skills[-1].look_for, line[2:]))
    return tuple(skills)


def parse_module(text: str) -> Module:
    head, *lessons = re.split(r"^## ", text, flags=re.MULTILINE)
    title, *lines = head.strip().split("\n")
    fields = {m[1]: m[2] for line in lines if (m := FIELD.match(line))}
    audience = fields.get("audience", "all")
    return Module(
        id=fields["id"],
        title=title.removeprefix("# "),
        summary=fields["summary"],
        topic=fields["topic"],
        audience=audience,
        lessons=tuple(_lesson(fields["id"], audience, lesson) for lesson in lessons),
        skills=_skills(lines),
    )


@lru_cache
def built_in() -> tuple[Module, ...]:
    return tuple(parse_module(p.read_text(encoding="utf-8")) for p in sorted(DATA.glob("*.md")))
