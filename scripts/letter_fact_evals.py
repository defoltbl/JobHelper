"""Run the held-out set of the model check of letters (tests/fixtures/letter_fact_evals.json) against REAL Claude.

One Claude call per case and repeat, on the owner's subscription: it needs the flag --real-calls (the owner's yes first),
and it refuses while ANTHROPIC_API_KEY is set. It prints the number of calls before it starts, then recall per kind (by
quote overlap), kind agreement, false alarms on the hard negatives, the unusable-answer rate and the failed cases. It exits
with 1 when the gate fails. It reads the fixture and jobhelper.letter_facts only; it writes a file only when --out names one.

    env -u ANTHROPIC_API_KEY python scripts/letter_fact_evals.py --real-calls [--repeats 3] [--out result.json]

The gate (the owner's decisions of 24 and 25 Dec; the numbers are named below): the run is decided by the FRESH held-out
batch. A batch is the prefix of the case id ("h173"); the fresh batch is the one with the highest number, because each
round adds a new blind batch from another writer and the older ones are spent. The report names the fresh batch and lists
the spent ones as "regression only". When two or more batches share the highest number (for example names without a
number), the gate fails and names them: give each batch a number.
  - false alarms on the fresh batch's negatives: at most 1 in each run, and (with two or more repeats) no negative of the
    fresh batch flagged in every repeat (a batch of a few dozen negatives cannot show a rate such as 1 in 15, so the
    limit is a count). A fresh batch with no negatives fails: its false alarms cannot be judged;
  - recall by overlap on the fresh batch's own cases: at least 80 % for method, effect, hint and duty, and 70 % for joined.
    A kind with no case in the fresh batch is not gated (the report says so), but a fresh batch with no positive case at
    all fails: its recall cannot be judged;
  - a run with no cases at all fails;
  - unusable answers: at most 5 % of all calls, over all batches. An unusable answer counts as a miss and as no clean pass.
The older batches are a regression check only: their numbers are reported apart, and a batch with a false alarm, a miss
or a kind's recall under its floor gets a warning line ("regression" in the result). They never fail the gate.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "letter_fact_evals.json"

MIN_OVERLAP = 0.6                  # share of the expected quote's words that the item's quote must hold
MOST_FRESH_FALSE_ALARMS = 1        # false alarms on the fresh batch's negatives in one run
MIN_RECALL = {"method": 0.8, "effect": 0.8, "hint": 0.8, "duty": 0.8, "joined": 0.7}
MOST_UNUSABLE = 0.05               # unusable answers per call


def load_cases() -> tuple[dict, list[dict]]:
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    return data["people"], data["cases"]


def words_of(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def overlap(item_quote: str, expected_quote: str) -> float:
    """The share of the expected quote's words that the item's quote holds (0 when the expected quote has no word)."""
    expected = words_of(expected_quote)
    if not expected:
        return 0.0
    got = set(words_of(item_quote))
    return sum(w in got for w in expected) / len(expected)


def matches(item: dict, expected: dict) -> bool:
    """An item names an expected detail when its quote covers at least MIN_OVERLAP of the expected quote's words."""
    return overlap(item["quote"], expected["quote"]) >= MIN_OVERLAP


class Batch:
    """One batch of cases (the prefix of the case id, "h172"): its counts, with the false alarms per run the gate needs."""

    def __init__(self, name: str, repeats: int) -> None:
        self.name = name
        self.found: dict[str, int] = {}             # kind -> expected details found
        self.expected: dict[str, int] = {}          # kind -> expected details
        self.alarms_per_run = [0] * repeats
        self.negatives_per_run = [0] * repeats
        self.alarm_runs: dict[str, int] = {}       # negative id -> the repeats in which it was flagged

    @property
    def number(self) -> int:
        """The number in the name ("h172" -> 172), -1 without one; the highest number is the fresh batch."""
        digits = re.search(r"\d+", self.name)
        return int(digits.group()) if digits else -1

    def add_negative(self, case_id: str, repeat: int, flagged: bool) -> None:
        self.negatives_per_run[repeat] += 1
        if flagged:
            self.alarms_per_run[repeat] += 1
            self.alarm_runs[case_id] = self.alarm_runs.get(case_id, 0) + 1

    def add_expected(self, kind: str, hit: bool) -> None:
        self.expected[kind] = self.expected.get(kind, 0) + 1
        self.found[kind] = self.found.get(kind, 0) + hit

    def recall_under_floor(self, label: str) -> list[str]:
        """One line per kind of this batch whose recall is under its MIN_RECALL floor (a kind with no case has none)."""
        return [f"{label}: recall {kind} {self.found[kind]}/{self.expected[kind]} ({self.found[kind] / self.expected[kind]:.0%}) "
                f"is under {least:.0%}" for kind, least in MIN_RECALL.items()
                if self.expected.get(kind) and self.found[kind] / self.expected[kind] < least]

    def recall_lines(self) -> list[str]:
        """The recall per gated kind, for the report; a kind with no case here is named as not gated."""
        return [f"  {kind}: {self.found[kind]}/{self.expected[kind]} (least {least:.0%})" if self.expected.get(kind)
                else f"  no fresh case for kind {kind}: not gated" for kind, least in MIN_RECALL.items()]

    def always_flagged(self) -> list[str]:
        """Negatives flagged in every repeat (only meaningful from two repeats on)."""
        repeats = len(self.alarms_per_run)
        return sorted(i for i, n in self.alarm_runs.items() if n == repeats) if repeats > 1 else []

    def row(self) -> list[int]:
        """[found, expected, false alarms, negatives], summed over the repeats."""
        return [sum(self.found.values()), sum(self.expected.values()), sum(self.alarms_per_run), sum(self.negatives_per_run)]

    def gate_failures(self) -> list[str]:
        """The gate for the fresh batch: its false alarms and its own recall per kind."""
        return self.false_alarm_failures() + self.recall_failures()

    def recall_failures(self) -> list[str]:
        """Each gated kind under its floor; no positive case of a gated kind at all cannot pass."""
        if not any(self.expected.get(kind) for kind in MIN_RECALL):
            return [f"the fresh batch {self.name} has no positive cases: recall cannot be judged"]
        return self.recall_under_floor(f"{self.name} (fresh)")

    def false_alarm_failures(self) -> list[str]:
        """At most MOST_FRESH_FALSE_ALARMS per run and none every repeat; no negatives at all cannot pass."""
        if not sum(self.negatives_per_run):
            return [f"the fresh batch {self.name} has no negatives: false alarms cannot be judged"]
        out = [f"{self.name} (fresh): false alarms {alarms}/{negatives} in run {run} (most {MOST_FRESH_FALSE_ALARMS} per run)"
               for run, (alarms, negatives) in enumerate(zip(self.alarms_per_run, self.negatives_per_run), 1)
               if alarms > MOST_FRESH_FALSE_ALARMS]
        if self.always_flagged():
            out.append(f"{self.name} (fresh): flagged in every repeat: {', '.join(self.always_flagged())}")
        return out

    def regression_lines(self) -> list[str]:
        """Warnings for an older batch: a false alarm or a miss (compare it with the batch's last run), and each kind whose
        recall is under its floor. They never fail the gate."""
        found, expected, alarms, negatives = self.row()
        if not alarms and found == expected:
            return []
        line = f"{self.name}: false alarms {alarms}/{negatives}, found {found}/{expected}"
        if self.always_flagged():
            line += f", flagged in every repeat: {', '.join(self.always_flagged())}"
        return [line] + self.recall_under_floor(self.name)


class EvalRun:
    """The numbers of one eval: feed it the answers, ask it for the report and the gate."""

    def __init__(self, repeats: int = 1) -> None:
        self.repeats = repeats
        self.found: dict[str, int] = {}
        self.total: dict[str, int] = {}
        self.kind_same: dict[str, int] = {}
        self.calls = 0
        self.unusable = 0
        self.failed: list[str] = []
        self.batches: dict[str, Batch] = {}

    def _batch(self, case: dict) -> Batch:
        name = case["id"].split("-")[0]
        return self.batches.setdefault(name, Batch(name, self.repeats))

    def add(self, case: dict, answer: dict, repeat: int = 0) -> None:
        self.calls += 1
        batch = self._batch(case)
        usable = bool(answer.get("ok"))
        items = answer.get("items", []) if usable else []
        if not usable:
            self.unusable += 1
            self.failed.append(f"{case['id']}: the check gave no usable answer")
        if not case["expect"]:
            batch.add_negative(case["id"], repeat, bool(items))
            if items:
                self.failed.append(f"{case['id']}: false alarm on {[i['quote'] for i in items]}")
            return
        for expected in case["expect"]:
            kind = expected["kind"]
            self.total[kind] = self.total.get(kind, 0) + 1
            hit = next((i for i in items if matches(i, expected)), None)
            batch.add_expected(kind, hit is not None)
            if hit:
                self.found[kind] = self.found.get(kind, 0) + 1
                self.kind_same[kind] = self.kind_same.get(kind, 0) + (hit["kind"] == kind)
            elif usable:
                self.failed.append(f"{case['id']}: missed {kind} '{expected['quote']}'")

    @property
    def alarms_per_run(self) -> list[int]:
        return [sum(b.alarms_per_run[r] for b in self.batches.values()) for r in range(self.repeats)]

    @property
    def negatives_per_run(self) -> list[int]:
        return [sum(b.negatives_per_run[r] for b in self.batches.values()) for r in range(self.repeats)]

    def recall(self, kind: str) -> float:
        return self.found.get(kind, 0) / self.total[kind] if self.total.get(kind) else 1.0

    def unusable_rate(self) -> float:
        return self.unusable / self.calls if self.calls else 0.0

    def always_flagged(self) -> list[str]:
        """Negatives of any batch flagged in every repeat (only meaningful from two repeats on)."""
        return sorted(i for b in self.batches.values() for i in b.always_flagged())

    def _highest(self) -> list[str]:
        """The names of the batches with the highest number, sorted."""
        best = max((b.number for b in self.batches.values()), default=None)
        return sorted(name for name, b in self.batches.items() if b.number == best)

    def tied(self) -> list[str]:
        """Two or more batches sharing the highest number (names without a number): no batch is picked as the fresh one."""
        highest = self._highest()
        return highest if len(highest) > 1 else []

    def fresh(self) -> Batch | None:
        """The batch that decides the gate: the one with the highest number (None before the first case or on a tie)."""
        highest = self._highest()
        return self.batches[highest[0]] if len(highest) == 1 else None

    def older(self) -> list[Batch]:
        """The spent batches, a regression check only."""
        fresh = self.fresh()
        return [b for name, b in sorted(self.batches.items()) if b is not fresh]

    def regression(self) -> list[str]:
        """Warning lines for the older batches; they never fail the gate."""
        return [line for b in self.older() for line in b.regression_lines()]

    def gate_failures(self) -> list[str]:
        if not self.batches:
            return ["no cases: the run has nothing to judge"]
        fresh, tied = self.fresh(), self.tied()
        out = fresh.gate_failures() if fresh else []
        if tied:
            out.append(f"no fresh batch: {', '.join(tied)} share the highest number (give each batch a number, such as h173)")
        if self.unusable_rate() > MOST_UNUSABLE:
            out.append(f"unusable answers {self.unusable_rate():.0%} are over {MOST_UNUSABLE:.0%}")
        return out

    def report_lines(self) -> list[str]:
        lines = ["Recall per kind (quote overlap):"]
        for kind in sorted(self.total):
            lines.append(f"  {kind}: {self.found.get(kind, 0)}/{self.total[kind]}")
        hits, same = sum(self.found.values()), sum(self.kind_same.values())
        lines.append(f"Kind agreement on the hits: {same}/{hits}")
        lines.append(f"False alarms on negatives: {sum(self.alarms_per_run)}/{sum(self.negatives_per_run)}")
        lines.append(f"Unusable answers: {self.unusable}/{self.calls} ({self.unusable_rate():.0%})")
        lines.append("Per batch (found/expected, false alarms/negatives):")
        for name, batch in sorted(self.batches.items()):
            found, expected, alarms, negatives = batch.row()
            lines.append(f"  {name}: {found}/{expected}, {alarms}/{negatives}")
        fresh, tied = self.fresh(), self.tied()
        if fresh:
            older = ", ".join(b.name for b in self.older()) or "none"
            lines.append(f"Gate decided by the fresh batch {fresh.name}; spent, regression only: {older}")
            lines.append(f"Recall of the fresh batch {fresh.name} (the gate):")
            lines += fresh.recall_lines()
        elif tied:
            lines.append(f"No fresh batch: {', '.join(tied)} share the highest number; the gate fails")
        regression = self.regression()
        lines.append("Regression warnings (older batches, not the gate):" if regression else "Regression warnings: none.")
        lines += ["  " + line for line in regression]
        return lines

    def as_dict(self) -> dict:
        fresh = self.fresh()
        return {"calls": self.calls, "repeats": self.repeats, "recall": {k: [self.found.get(k, 0), n] for k, n in self.total.items()},
                "kind_agreement": [sum(self.kind_same.values()), sum(self.found.values())],
                "false_alarms_per_run": self.alarms_per_run, "negatives_per_run": self.negatives_per_run,
                "always_flagged": self.always_flagged(), "unusable": [self.unusable, self.calls],
                "batches": {name: b.row() for name, b in self.batches.items()},
                "fresh_batch": fresh.name if fresh else None,
                "fresh_recall": {k: [fresh.found[k], n] for k, n in fresh.expected.items()} if fresh else {}, "regression": self.regression(),
                "failed": self.failed, "gate_failures": self.gate_failures()}


def run_all(people: dict, cases: list[dict], repeats: int, ask: Callable[[dict, str], dict]) -> EvalRun:
    """Ask for every case and repeat. `ask(case, person's cv-notes record)` is the boundary; a stop error goes up."""
    run = EvalRun(repeats)
    for repeat in range(repeats):
        for case in cases:
            run.add(case, ask(case, people[case["person"]]), repeat)
    return run


def prompt_hash(system: str) -> str:
    return hashlib.sha256(system.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--real-calls", action="store_true", help="really ask Claude (one call per case and repeat)")
    parser.add_argument("--repeats", type=int, default=1, help="how often to run the whole set (default 1)")
    parser.add_argument("--out", help="write the result (JSON) to this file; by default nothing is written")
    args = parser.parse_args(argv)
    if args.repeats < 1:
        parser.error("--repeats must be 1 or more")
    people, cases = load_cases()
    calls = len(cases) * args.repeats
    if not args.real_calls:
        print(f"Refused: this run makes {calls} real Claude calls ({len(cases)} cases x {args.repeats}). "
              "Start it with --real-calls after the owner says yes.")
        return 2
    if os.environ.get("ANTHROPIC_API_KEY"):
        print("Refused: ANTHROPIC_API_KEY is set. The app uses the subscription; run with env -u ANTHROPIC_API_KEY.")
        return 2
    sys.path.insert(0, str(ROOT))
    from jobhelper import config, llm
    from jobhelper.letter_facts import LetterFactCheck

    def ask(case: dict, person: dict) -> dict:
        check = LetterFactCheck(person["cv"], case.get("notes", person.get("notes", "")), case.get("hint", ""))
        return check.run(case["text"])

    print(f"This run makes {calls} Claude calls ({len(cases)} cases x {args.repeats} repeats).")
    try:
        run = run_all(people, cases, args.repeats, ask)
    except llm.STOPS_A_RUN as stop:
        print(f"Stopped: {stop}")
        return 1
    for line in run.report_lines():
        print(line)
    print("Failed cases:" if run.failed else "No failed case.")
    for line in run.failed:
        print("  " + line)
    failures = run.gate_failures()
    print("Gate: " + ("passed." if not failures else "FAILED."))
    for line in failures:
        print("  " + line)
    if args.out:
        record = {"date": datetime.date.today().isoformat(), "model": config.MODEL,
                  "prompt_sha256": prompt_hash(LetterFactCheck.SYSTEM), **run.as_dict()}
        Path(args.out).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
