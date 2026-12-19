"""Run the held-out set of the model check of letters (tests/fixtures/letter_fact_evals.json) against REAL Claude.

One Claude call per case and repeat, on the owner's subscription: it needs the flag --real-calls (the owner's yes first),
and it refuses while ANTHROPIC_API_KEY is set. It prints the number of calls before it starts, then recall per kind (by
quote overlap), kind agreement, false alarms on the hard negatives, the unusable-answer rate and the failed cases. It exits
with 1 when the gate fails. It reads the fixture and jobhelper.letter_facts only; it writes a file only when --out names one.

    env -u ANTHROPIC_API_KEY python scripts/letter_fact_evals.py --real-calls [--repeats 3] [--out result.json]

The gate (the numbers are named below; the fixture's about text repeats them):
  - false alarms on the negatives: at most 1 in 15 in each run, and (with two or more repeats) no negative flagged in every
    repeat;
  - recall by overlap: at least 80 % for method, effect, hint and duty, and 70 % for joined;
  - unusable answers: at most 5 % of the calls. An unusable answer counts as a miss and as no clean pass.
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
MOST_FALSE_ALARM_PER_RUN = 1 / 15  # false alarms per negative in one run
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


class EvalRun:
    """The numbers of one eval: feed it the answers, ask it for the report and the gate."""

    def __init__(self, repeats: int = 1) -> None:
        self.repeats = repeats
        self.found: dict[str, int] = {}
        self.total: dict[str, int] = {}
        self.kind_same: dict[str, int] = {}
        self.calls = 0
        self.unusable = 0
        self.negatives_per_run = [0] * repeats
        self.alarms_per_run = [0] * repeats
        self.alarm_runs: dict[str, int] = {}       # negative id -> the repeats in which it was flagged
        self.failed: list[str] = []
        self.batches: dict[str, list[int]] = {}    # batch ("h172") -> [found, expected, false alarms, negatives]

    def _batch(self, case: dict) -> list[int]:
        return self.batches.setdefault(case["id"].split("-")[0], [0, 0, 0, 0])

    def add(self, case: dict, answer: dict, repeat: int = 0) -> None:
        self.calls += 1
        batch = self._batch(case)
        usable = bool(answer.get("ok"))
        items = answer.get("items", []) if usable else []
        if not usable:
            self.unusable += 1
            self.failed.append(f"{case['id']}: the check gave no usable answer")
        if not case["expect"]:
            self.negatives_per_run[repeat] += 1
            batch[3] += 1
            if items:
                batch[2] += 1
                self.alarms_per_run[repeat] += 1
                self.alarm_runs[case["id"]] = self.alarm_runs.get(case["id"], 0) + 1
                self.failed.append(f"{case['id']}: false alarm on {[i['quote'] for i in items]}")
            return
        for expected in case["expect"]:
            kind = expected["kind"]
            self.total[kind] = self.total.get(kind, 0) + 1
            batch[1] += 1
            hit = next((i for i in items if matches(i, expected)), None)
            if hit:
                batch[0] += 1
                self.found[kind] = self.found.get(kind, 0) + 1
                self.kind_same[kind] = self.kind_same.get(kind, 0) + (hit["kind"] == kind)
            elif usable:
                self.failed.append(f"{case['id']}: missed {kind} '{expected['quote']}'")

    def recall(self, kind: str) -> float:
        return self.found.get(kind, 0) / self.total[kind] if self.total.get(kind) else 1.0

    def unusable_rate(self) -> float:
        return self.unusable / self.calls if self.calls else 0.0

    def always_flagged(self) -> list[str]:
        """Negatives flagged in every repeat (only meaningful from two repeats on)."""
        return sorted(i for i, n in self.alarm_runs.items() if n == self.repeats) if self.repeats > 1 else []

    def gate_failures(self) -> list[str]:
        out = []
        for alarms, negatives in zip(self.alarms_per_run, self.negatives_per_run):
            if negatives and alarms / negatives > MOST_FALSE_ALARM_PER_RUN:
                out.append(f"false alarms {alarms}/{negatives} in one run (most 1 in 15)")
        if self.always_flagged():
            out.append(f"flagged in every repeat: {', '.join(self.always_flagged())}")
        for kind, least in MIN_RECALL.items():
            if self.total.get(kind) and self.recall(kind) < least:
                out.append(f"recall {kind} {self.recall(kind):.0%} is under {least:.0%}")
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
        for name, (found, expected, alarms, negatives) in sorted(self.batches.items()):
            lines.append(f"  {name}: {found}/{expected}, {alarms}/{negatives}")
        return lines

    def as_dict(self) -> dict:
        return {"calls": self.calls, "repeats": self.repeats, "recall": {k: [self.found.get(k, 0), n] for k, n in self.total.items()},
                "kind_agreement": [sum(self.kind_same.values()), sum(self.found.values())],
                "false_alarms_per_run": self.alarms_per_run, "negatives_per_run": self.negatives_per_run,
                "always_flagged": self.always_flagged(), "unusable": [self.unusable, self.calls],
                "batches": self.batches, "failed": self.failed, "gate_failures": self.gate_failures()}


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
