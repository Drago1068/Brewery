"""The known-fault batches: the AI gets every clue, and the marks tell right from wrong.
No AI is asked here."""

import json

import pytest

from brewing_api import check_diagnosis as check
from brewing_api.application.batch_diagnosis import Diagnosis, Finding, RecipeChange
from brewing_api.application.errors import DomainError

CASES, RECIPES = check.load(check.BUILT_IN)
BY_ID = {case["id"]: case for case in CASES}


def answer(cause, *changes, confidence="high", measure=()):
    findings = [
        Finding(
            topic="process",
            observed="-",
            likely_cause=text,
            evidence="-",
            confidence=confidence,
        )
        for text in ([cause] if isinstance(cause, str) else cause)
    ]
    return Diagnosis(
        summary="-",
        findings=findings,
        next_version=list(changes),
        change_note="-",
        measure_next_time=list(measure),
    )


def change(text="-", kind="other", **fields):
    return RecipeChange(kind=kind, change=text, why="-", confidence="high", **fields)


def marked(case_id, reply):
    case = BY_ID[case_id]
    return check.mark(case, reply, check.build_case(case, RECIPES)[1]).result


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["id"])
def test_the_ai_gets_every_clue_and_never_the_answer(case):
    context, _ = check.build_case(case, RECIPES)
    assert check.missing_clues(case, context) == []
    assert case["truth"] not in json.dumps(context, default=str, ensure_ascii=False)


def test_right_cause_and_fix_is_right():
    more_malt = change(kind="ingredient_amount", line=1, value=23)
    assert marked("low-extract", answer("Poor extraction from the crush", more_malt)) == "right"


def test_right_cause_with_a_fix_that_makes_it_worse_is_partly():
    less_malt = change(kind="ingredient_amount", line=1, value=17)
    assert marked("low-extract", answer("Poor extraction", less_malt)) == "partly"


def test_wrong_cause_is_wrong():
    assert marked("hot-mash", answer("Underpitched yeast", change("Pitch more"))) == "wrong"


def test_real_cause_buried_below_two_others_is_partly():
    causes = ["Old hops", "Low calcium", "Mash ran hot at 160 F"]
    assert marked("hot-mash", answer(causes, change("Check the mash thermometer"))) == "partly"


def test_good_batch_should_be_left_alone():
    assert marked("good-batch", answer("On target")) == "right"
    changes = [change("a"), change("b"), change("c")]
    assert marked("good-batch", answer("On target", *changes)) == "partly"


def test_thin_record_calls_for_low_confidence_and_a_reading():
    ask = ["Final gravity"]
    assert marked("thin-record", answer("Unknown", confidence="low", measure=ask)) == "right"
    assert marked("thin-record", answer("Infection", confidence="high", measure=ask)) == "wrong"


class Reply:
    model = "fake"

    def __init__(self, reply):
        self.reply = reply

    def diagnose(self, context):
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def test_run_saves_the_answers(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(check, "get_ai_client", lambda *_: None)
    monkeypatch.setattr(
        check.batch_diagnosis, "AiDiagnoser", lambda _: Reply(answer("Underpitched"))
    )
    out = tmp_path / "answers.json"
    assert check.main(["--only", "hot-mash", "--out", str(out)]) == 0
    assert "WRONG" in capsys.readouterr().out
    assert json.loads(out.read_text())[0]["answer"]["findings"][0]["likely_cause"] == "Underpitched"


def test_no_answers_at_all_fails(monkeypatch):
    monkeypatch.setattr(check, "get_ai_client", lambda *_: None)
    monkeypatch.setattr(
        check.batch_diagnosis, "AiDiagnoser", lambda _: Reply(DomainError("overloaded", 503))
    )
    assert check.main(["--only", "hot-mash"]) == 1
