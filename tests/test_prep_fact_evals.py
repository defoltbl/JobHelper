"""The held-out set of the check of interview preparations (tests/fixtures/prep_fact_evals.json), run offline through the real
code path with a faked answer. The run against real Claude is scripts/letter_fact_evals.py --prep (the owner's yes first); its
gate is tested in tests/test_letter_fact_evals.py."""
import json
from pathlib import Path

import pytest

from jobhelper import llm
from jobhelper.prep_facts import PrepFactCheck
from tests.test_letter_fact_evals import runner

SET = json.loads((Path(__file__).parent / "fixtures" / "prep_fact_evals.json").read_text(encoding="utf-8"))
CASES = SET["cases"]


def voice(case):
    return [(where, text) for where, text in case["parts"]]


def check_for(case):
    person = SET["people"][case["person"]]
    return PrepFactCheck(person["cv"], person["notes"], person["details"])


def test_the_set_is_well_formed():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids)) and {c["person"] for c in CASES} == set(SET["people"])
    for case in CASES:
        assert len(case["parts"]) >= 2 and all(where.strip() and text.strip() for where, text in case["parts"]), case["id"]
        for expected in case["expect"]:
            assert expected["kind"] in PrepFactCheck.KINDS, case["id"]
            assert any(expected["quote"] in text for _where, text in case["parts"]), case["id"]
    assert "\u2014" not in json.dumps(SET, ensure_ascii=False), "en dash only"


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_a_case_gives_exactly_its_expected_details_with_their_part(monkeypatch, case):
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **k: {"items": [{"quote": e["quote"], "why": "x", "kind": e["kind"]}
                                                                       for e in case["expect"]]})
    got = check_for(case).run(voice(case))
    assert got["ok"] is True and [(i["quote"], i["kind"]) for i in got["items"]] == [(e["quote"], e["kind"]) for e in case["expect"]]
    assert all(i["quote"] in dict(voice(case))[i["where"]] for i in got["items"])


def test_right_answers_to_the_batch_pass_the_gate_and_wrong_ones_do_not():
    script = runner()
    right = script.run_all(SET["people"], CASES, 3, lambda case, person: {"ok": True, "items": case["expect"]}, script.PREP_RECALL)
    assert right.fresh().name == "p202" and right.fresh().lacks() == [] and right.gate_failures() == []
    wrong = script.run_all(SET["people"], CASES, 3, lambda case, person: {"ok": True, "items": []}, script.PREP_RECALL)
    assert {line.split("recall ")[1].split()[0] for line in wrong.gate_failures()} == set(PrepFactCheck.KINDS)


def test_the_runner_names_its_calls_and_refuses_without_a_yes(capsys):
    assert runner().main(["--prep", "--repeats", "3"]) == 2
    assert f"{len(CASES) * 3} real Claude calls" in capsys.readouterr().out


def test_the_runner_asks_the_preparations_check_with_the_persons_details(monkeypatch, tmp_path):
    seen = []
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **k: seen.append((prompt, k["tag"])) or {"items": []})
    assert runner().main(["--prep", "--real-calls", "--out", str(tmp_path / "out.json")]) == 1      # all details missed
    assert len(seen) == len(CASES) and {tag for _prompt, tag in seen} == {"prep_facts"}
    first = SET["people"][CASES[0]["person"]]
    assert first["cv"].strip() in seen[0][0] and (not first["details"] or first["details"].strip() in seen[0][0])


def test_the_runner_asks_only_for_the_batch_it_is_told(monkeypatch, tmp_path, capsys):
    """A spent batch decides nothing: a run need not pay for it."""
    asked = []
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **k: asked.append(prompt) or {"items": []})
    fresh = [c for c in CASES if runner().batch_of(c) == "p202"]
    assert runner().main(["--prep", "--batch", "p202"]) == 2 and not asked
    assert f"{len(fresh)} real Claude calls" in capsys.readouterr().out
    runner().main(["--prep", "--batch", "p202", "--real-calls", "--out", str(tmp_path / "out.json")])
    saved = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert len(asked) == len(fresh) and set(saved["batches"]) == {"p202"}


@pytest.mark.parametrize("name", ["p2", ""])       # "" is a shell variable that was not set: never the whole set
def test_a_batch_that_is_not_there_is_refused_by_name(name, capsys):
    with pytest.raises(SystemExit):
        runner().main(["--prep", "--batch", name])
    assert f"--batch {name} is not in the set: p201, p202" in capsys.readouterr().err


def test_a_spent_batch_alone_never_passes_the_gate(monkeypatch, tmp_path, capsys):
    """Its right answers say nothing about a prompt that was changed after them."""
    answers = iter([{"items": [{**e, "why": "x"} for e in c["expect"]]} for c in CASES if runner().batch_of(c) == "p201"])
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **k: next(answers))
    assert runner().main(["--prep", "--batch", "p201", "--real-calls", "--out", str(tmp_path / "out.json")]) == 1
    assert "not judged: p201 is spent, p202 is newer" in capsys.readouterr().out
    saved = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert "not judged" in saved["gate_failures"][0] and saved["fresh_batch"] is None and saved["regression"] == []


def test_a_spent_batch_alone_still_warns_of_what_it_missed(monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **k: {"items": []})
    runner().main(["--prep", "--batch", "p201", "--real-calls"])
    said = capsys.readouterr().out
    assert "Spent, regression only: p201" in said and "recall method 0/12" in said and "warnings: none" not in said


def test_only_a_newer_batch_with_enough_cases_makes_one_spent():
    script, few = runner(), [{**c, "id": c["id"].replace("p202", "p203")} for c in CASES if c["id"].startswith("p202")][:5]
    assert script.newer_batches(CASES + few, "p202", script.PREP_RECALL) == []
    assert script.newer_batches(CASES + few, "p201", script.PREP_RECALL) == ["p202"]
