"""The main-parity gate: the claim code against main's (commit 50837ba), on the cases in
tests/fixtures/claim_parity.json. "main" is what main's own code said (recorded by running it, never the branch). The
gate is two-sided: the branch must say exactly that, no more and no less. Only an owner's decision allows a difference:
such a case has "changed" (the decision) and "now" (the branch's output). A regression is never marked "changed": it
stays a failing case until fixed."""
import json
from pathlib import Path

import pytest

from jobhelper import claims

SET = json.loads((Path(__file__).parent / "fixtures" / "claim_parity.json").read_text(encoding="utf-8"))
CASES = SET["cases"]
FAMILIES = ("duty", "opening", "wish", "from", "took", "impact-unbacked", "impact-backed", "misplaced", "clean", "changed")
SILENT = ("impact-backed", "clean")   # main said nothing


def branch_says(case: dict) -> list[str]:
    if case["check"] == "claimed":
        return claims.ClaimCheck(SET["tools"]).claimed_terms(case["text"])
    if case["check"] == "impact":
        return claims.ImpactCheck(case["cv"]).unbacked(case["text"])
    return claims.EmployerCheck(case["cv"]).misplaced(case["text"])


def test_the_parity_set_is_well_formed():
    ids = [c["id"] for c in CASES]
    assert len(ids) == len(set(ids))
    assert {c["family"] for c in CASES} == set(FAMILIES)
    assert sum(c["family"] not in (*SILENT, "changed") for c in CASES) >= 300
    assert all(c["main"] for c in CASES if c["family"] not in (*SILENT, "changed")), "main said something here"
    assert all(not c["main"] for c in CASES if c["family"] in SILENT), "main said nothing here"
    assert all(c["changed"].startswith("owner, ") and c["now"] != c["main"] for c in CASES if "changed" in c)
    assert all(("changed" in c) == (c["family"] == "changed") for c in CASES)
    assert all(c["check"] == "claimed" or c["cv"] for c in CASES)


def test_the_about_text_names_the_size_of_the_set():
    """A case dropped, or one more marked as decided, must change the about text too, so it shows in the diff."""
    decided = sum("changed" in c for c in CASES)
    assert f" {len(CASES)} cases for the claim code" in SET["about"], f"the about text does not say {len(CASES)} cases"
    assert f" {decided} cases do " in SET["about"], f"the about text does not say {decided} decided cases"


@pytest.mark.parametrize("case", [c for c in CASES if "changed" not in c], ids=lambda c: c["id"])
def test_the_branch_says_exactly_what_main_said(case):
    got = branch_says(case)
    assert got == case["main"], f"{case['text']}: main said {case['main']}, the branch says {got}"


@pytest.mark.parametrize("case", [c for c in CASES if "changed" in c], ids=lambda c: c["id"])
def test_a_decided_difference_is_pinned_to_what_the_branch_says(case):
    assert branch_says(case) == case["now"], f"{case['changed']}: {case['text']}"
