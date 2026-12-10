"""Offline eval rows for how the app reads Claude's answers (#145): the cases are in tests/fixtures/answer_evals.json,
one row per answer shape seen or feared. No call to Claude: each row is read by the app's own code."""
import json

import pytest

from jobhelper import agent3_letters, config, llm, store
from tests.conftest import FIXTURES

EVALS = json.loads((FIXTURES / "answer_evals.json").read_text(encoding="utf-8"))
POSTING = "We analyse sales data with SQL and Python and build weekly reports for the team. " * 6   # a whole posting, not a title


def _rows(kind):
    return pytest.mark.parametrize("row", EVALS[kind], ids=[row["case"] for row in EVALS[kind]])


@_rows("json")
def test_json_is_read_from_an_answer(row):
    if row.get("error"):
        with pytest.raises(ValueError):
            llm._extract_json(row["raw"])
    else:
        assert llm._extract_json(row["raw"]) == row["expect"]


@_rows("refusal")
def test_a_short_refusal_is_told_from_a_document(row):
    assert llm.refused(row["text"]) is row["refused"]


@_rows("score")
def test_one_score_is_read_or_refused(row):
    job = store.new_job(id="s1", title="Data Analyst", company="Contoso", location="Brno", description=POSTING)
    kept = agent3_letters.apply_score(job, row["answer"])
    assert kept is (row["expect"] is not None)
    assert job.get("match_score") == row["expect"]


@_rows("batch")
def test_a_batch_of_scores_lands_on_the_right_jobs(row, isolate_data, monkeypatch):
    """Batch answers by id J1..J3; a job the batch gave no usable score is asked alone (here it gets 1)."""
    monkeypatch.setattr(config, "SCORE_BATCH", 3)
    calls = []

    def ask_json(*a, **k):
        calls.append(1)
        return row["answer"] if len(calls) == 1 else {"match_score": 1, "match_reason": "asked alone"}

    monkeypatch.setattr(llm, "ask_json", ask_json)
    jobs = [store.new_job(id=f"b{i}", title=f"Analyst {i}", company=f"Co{i}", location="Brno", description=POSTING) for i in (1, 2, 3)]
    agent3_letters.process(jobs, {"summary": "x"}, threshold=100)
    assert [j["match_score"] for j in jobs] == row["expect"]
    assert len(calls) == 1 + row["expect"].count(1)                      # one batch call, then one call per job it missed


def test_the_eval_set_is_big_enough_and_named():
    assert sum(len(EVALS[k]) for k in ("json", "refusal", "score", "batch")) >= 30
    for kind in ("json", "refusal", "score", "batch"):
        names = [row["case"] for row in EVALS[kind]]
        assert len(names) == len(set(names)), f"{kind}: each case has its own name"


def test_a_score_with_no_reason_keeps_an_empty_reason():
    """null as the reason was saved as the text "None"."""
    job = store.new_job(id="s2", title="Data Analyst", company="Contoso", location="Brno", description=POSTING)
    assert agent3_letters.apply_score(job, {"match_score": 60, "match_reason": None}) is True
    assert job["match_reason"] == ""
