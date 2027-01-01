"""Run the held-out set of the model check of letters (tests/fixtures/letter_fact_evals.json) against REAL Claude, or with
--prep the set of the check of interview preparations (tests/fixtures/prep_fact_evals.json), by the same gate.

One Claude call per case and repeat, on the owner's subscription: it needs the flag --real-calls (the owner's yes first),
and it refuses while ANTHROPIC_API_KEY is set. It prints the number of calls before it starts, then recall per kind (by
quote overlap), kind agreement, false alarms on the hard negatives, the unusable-answer rate and the failed cases. It exits
with 1 when the gate fails. It reads the fixture and the check only; it writes files only when --out names one: the result,
and beside it each answer as it arrives (result.answers.jsonl). A run that a limit, a sign-out or 3 failed calls in a row
stop goes on from there with the same command: an answer is never asked for twice while prompts, set and model are the
same. One call that fails (no answer in time, an error) counts as an unusable answer.

    env -u ANTHROPIC_API_KEY python scripts/letter_fact_evals.py --real-calls [--prep] [--batch p202] [--repeats 3] [--out result.json]

--batch asks only for the cases of one batch: the fresh one decides alone, so a run need not pay for the spent ones.
A batch older than one with enough cases is not judged, and the run fails.

The gate (the owner's decisions of 24 and 25 Dec; the numbers are named below): the run is decided by the FRESH held-out
batch. A batch is the prefix of the case id ("h173"); each round adds a new blind batch with a higher number from another
writer, and the older ones are spent. The fresh batch is the one with the highest number among the batches with ENOUGH
cases: at least 5 expected details of each gated kind and at least 20 negatives, counted once however many repeats run.
  - A newer batch without enough cases is reported as "too small to decide", with what it lacks and its own numbers. It
    never decides and never fails the gate.
  - When no batch has enough cases, the gate fails and says what the newest one lacks. A run with no cases at all fails.
  - When two or more batches with enough cases share the highest number (for example names without a number), the gate
    fails and names them: give each batch a number.
The fresh batch passes when:
  - at most 1 of its negatives is not clean in each run, and with two or more repeats each negative is clean in at least
    one repeat. A negative is clean only with a usable answer and no item; a false alarm and an unusable answer count
    against the same limit and are reported apart (the limit is a count, because a few dozen negatives cannot show a rate);
  - its own recall by overlap is at least 80 % for method, effect, hint and duty, and 70 % for joined (a preparation has no
    hint). An unusable answer counts as a miss. In a preparation a detail is also found when several quotes inside it
    hold enough of its words together.
The gate also fails when unusable answers are over 5 % of all calls; this limit counts every batch.
The older batches are a regression check only: their numbers are reported apart, and a batch with a false alarm, an
unusable negative, a miss or a kind's recall under its floor gets warning lines ("regression" in the result). These
warnings never fail the gate.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "letter_fact_evals.json"
PREP_FIXTURE = ROOT / "tests" / "fixtures" / "prep_fact_evals.json"

MIN_OVERLAP = 0.6                  # share of the expected quote's words that the item's quote must hold
MOST_FRESH_FALSE_ALARMS = 1        # false alarms and unusable answers together on the fresh batch's negatives in one run
MIN_RECALL = {"method": 0.8, "effect": 0.8, "hint": 0.8, "duty": 0.8, "joined": 0.7}
PREP_RECALL = {kind: least for kind, least in MIN_RECALL.items() if kind != "hint"}      # a preparation has no Rewrite hint
MOST_UNUSABLE = 0.05               # unusable answers per call
# Enough distinct cases to decide: with a recall floor of 80 %, 5 details of a kind are the fewest that allow one miss; with
# 20 negatives, the limit of 1 that is not clean means at most 5 %.
ENOUGH_DETAILS_PER_KIND = 5
ENOUGH_NEGATIVES = 20


def load_cases(fixture: Path | None = None) -> tuple[dict, list[dict]]:
    data = json.loads((fixture or FIXTURE).read_text(encoding="utf-8"))
    return data["people"], data["cases"]


def batch_of(case: dict) -> str:
    """The batch of a case, the prefix of its id ("h173-02" -> "h173")."""
    return case["id"].split("-")[0]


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


def found_in(items: list[dict], expected: dict, together: bool) -> dict | None:
    """The item that names an expected detail. With `together` also the first of several whose quotes lie inside the detail
    and hold enough of its words only as a whole: the prompt asks for the shortest span, so one detail can come in two."""
    hit = next((i for i in items if matches(i, expected)), None)
    if hit or not together:
        return hit
    whole = f" {' '.join(words_of(expected['quote']))} "
    inside = [i for i in items if words_of(i["quote"]) and f" {' '.join(words_of(i['quote']))} " in whole]
    return inside[0] if inside and matches({"quote": " ".join(i["quote"] for i in inside)}, expected) else None


class Batch:
    """One batch of cases (the prefix of the case id, "h172"): its counts, whether it has enough cases to decide the gate,
    and the gate itself."""

    def __init__(self, name: str, repeats: int, floors: dict[str, float] | None = None) -> None:
        self.name = name
        self.floors = floors or MIN_RECALL              # the gated kinds and the least recall of each
        self.kinds_by_case: dict[str, list[str]] = {}   # case id -> the kinds of its expected details ([] = a negative)
        self.found: dict[str, int] = {}                 # kind -> expected details found
        self.expected: dict[str, int] = {}              # kind -> expected details
        self.alarms_per_run = [0] * repeats
        self.unusable_per_run = [0] * repeats           # unusable answers on negatives
        self.negatives_per_run = [0] * repeats
        self.alarm_runs: dict[str, int] = {}            # negative id -> the repeats in which it was flagged
        self.unusable_runs: dict[str, int] = {}         # negative id -> the repeats without a usable answer

    @property
    def number(self) -> int:
        """The number in the name ("h172" -> 172), -1 without one; a higher number is a newer batch."""
        digits = re.search(r"\d+", self.name)
        return int(digits.group()) if digits else -1

    def add_case(self, case: dict) -> None:
        """Note a distinct case; a repeat of the same case adds nothing."""
        self.kinds_by_case[case["id"]] = [e["kind"] for e in case["expect"]]

    def add_negative(self, case_id: str, repeat: int, flagged: bool, usable: bool) -> None:
        self.negatives_per_run[repeat] += 1
        if not usable:
            self.unusable_per_run[repeat] += 1
            self.unusable_runs[case_id] = self.unusable_runs.get(case_id, 0) + 1
        elif flagged:
            self.alarms_per_run[repeat] += 1
            self.alarm_runs[case_id] = self.alarm_runs.get(case_id, 0) + 1

    def add_expected(self, kind: str, hit: bool) -> None:
        self.expected[kind] = self.expected.get(kind, 0) + 1
        self.found[kind] = self.found.get(kind, 0) + hit

    def lacks(self) -> list[str]:
        """What the batch has too few of to decide the gate, counted in distinct cases; empty when it has enough."""
        cases = self.kinds_by_case.values()
        details = {kind: sum(kinds.count(kind) for kinds in cases) for kind in self.floors}
        out = [f"{kind} {n} of {ENOUGH_DETAILS_PER_KIND}" for kind, n in details.items() if n < ENOUGH_DETAILS_PER_KIND]
        negatives = sum(not kinds for kinds in cases)
        return out + ([f"negatives {negatives} of {ENOUGH_NEGATIVES}"] if negatives < ENOUGH_NEGATIVES else [])

    def recall_under_floor(self, label: str) -> list[str]:
        """One line per kind of this batch whose recall is under its floor (a kind with no case has none)."""
        return [f"{label}: recall {kind} {self.found[kind]}/{self.expected[kind]} ({self.found[kind] / self.expected[kind]:.0%}) "
                f"is under {least:.0%}" for kind, least in self.floors.items()
                if self.expected.get(kind) and self.found[kind] / self.expected[kind] < least]

    def recall_lines(self) -> list[str]:
        """The recall per gated kind, for the report of the fresh batch (it has cases of each kind)."""
        return [f"  {kind}: {self.found[kind]}/{self.expected[kind]} (least {least:.0%})" for kind, least in self.floors.items()]

    def always_flagged(self) -> list[str]:
        """Negatives flagged in every repeat (only meaningful from two repeats on)."""
        return self._bad_in_every_repeat(self.alarm_runs)

    def never_clean(self) -> list[str]:
        """Negatives flagged or without a usable answer in every repeat (only meaningful from two repeats on)."""
        return self._bad_in_every_repeat(self.alarm_runs, self.unusable_runs)

    def _bad_in_every_repeat(self, *bad_runs: dict[str, int]) -> list[str]:
        """The negatives whose bad repeats, added up over `bad_runs`, are all the repeats; none when there is only one."""
        repeats, bad = len(self.alarms_per_run), sum(map(Counter, bad_runs), Counter())
        return sorted(i for i, n in bad.items() if n == repeats) if repeats > 1 else []

    def never_clean_lines(self, label: str) -> list[str]:
        return [f"{label}: {i} is not clean in any repeat (false alarms {self.alarm_runs.get(i, 0)}, "
                f"unusable answers {self.unusable_runs.get(i, 0)})" for i in self.never_clean()]

    def row(self) -> list[int]:
        """[found, expected, false alarms, negatives], summed over the repeats."""
        return [sum(self.found.values()), sum(self.expected.values()), sum(self.alarms_per_run), sum(self.negatives_per_run)]

    def numbers_line(self) -> str:
        found, expected, alarms, negatives = self.row()
        return (f"{self.name}: false alarms {alarms}/{negatives}, unusable negatives {sum(self.unusable_per_run)}/{negatives}, "
                f"found {found}/{expected}")

    def gate_failures(self) -> list[str]:
        """The gate for the fresh batch: its negatives and its own recall per kind."""
        label = f"{self.name} (fresh)"
        return self.negative_failures(label) + self.recall_under_floor(label)

    def negative_failures(self, label: str) -> list[str]:
        """At most MOST_FRESH_FALSE_ALARMS negatives not clean per run, and each one clean in at least one repeat."""
        runs = zip(self.alarms_per_run, self.unusable_per_run, self.negatives_per_run)
        return [f"{label}: false alarms {alarms}/{negatives}, unusable negatives {unusable}/{negatives} in run {run} "
                f"(most {MOST_FRESH_FALSE_ALARMS} together per run)"
                for run, (alarms, unusable, negatives) in enumerate(runs, 1)
                if alarms + unusable > MOST_FRESH_FALSE_ALARMS] + self.never_clean_lines(label)

    def regression_lines(self) -> list[str]:
        """Warnings for an older batch: a negative that is not clean or a miss (compare it with the batch's last run), and
        each kind whose recall is under its floor. They never fail the gate."""
        found, expected, alarms, _ = self.row()
        if not alarms and not sum(self.unusable_per_run) and found == expected:
            return []
        return [self.numbers_line()] + self.never_clean_lines(self.name) + self.recall_under_floor(self.name)

    def too_small_lines(self) -> list[str]:
        """What a batch without enough cases lacks, and its own numbers."""
        return [f"{self.name} is too small to decide: it has only {', '.join(self.lacks())}", self.numbers_line()]


def newer_batches(cases: list[dict], name: str, floors: dict[str, float]) -> list[str]:
    """The batches of the set that came after `name` and have enough cases to decide: they make it a spent one."""
    batches: dict[str, Batch] = {}
    for case in cases:
        batches.setdefault(batch_of(case), Batch(batch_of(case), 1, floors)).add_case(case)
    return sorted(b.name for b in batches.values() if b.number > batches[name].number and not b.lacks())


class EvalRun:
    """The numbers of one eval: feed it the answers, ask it for the report and the gate."""

    def __init__(self, repeats: int = 1, floors: dict[str, float] | None = None, together: bool = False) -> None:
        self.repeats, self.floors, self.together = repeats, floors, together       # together: see found_in
        self.found: dict[str, int] = {}
        self.total: dict[str, int] = {}
        self.kind_same: dict[str, int] = {}
        self.calls = 0
        self.unusable = 0
        self.failed: list[str] = []
        self.batches: dict[str, Batch] = {}
        self.newer: list[str] = []           # newer batches this run leaves out: then its own are spent and decide nothing

    def _batch(self, case: dict) -> Batch:
        name = batch_of(case)
        return self.batches.setdefault(name, Batch(name, self.repeats, self.floors))

    def add(self, case: dict, answer: dict, repeat: int = 0) -> None:
        self.calls += 1
        batch = self._batch(case)
        batch.add_case(case)
        usable = bool(answer.get("ok"))
        items = answer.get("items", []) if usable else []
        if not usable:
            self.unusable += 1
            self.failed.append(f"{case['id']}: the check gave no usable answer")
        if not case["expect"]:
            batch.add_negative(case["id"], repeat, bool(items), usable)
            if items:
                self.failed.append(f"{case['id']}: false alarm on {[i['quote'] for i in items]}")
            return
        for expected in case["expect"]:
            kind = expected["kind"]
            self.total[kind] = self.total.get(kind, 0) + 1
            hit = found_in(items, expected, self.together)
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

    def never_clean(self) -> list[str]:
        """Negatives of any batch flagged or without a usable answer in every repeat (from two repeats on)."""
        return sorted(i for b in self.batches.values() for i in b.never_clean())

    def _newest_with_enough(self) -> list[Batch]:
        """The batches with the highest number among those with enough cases, sorted by name."""
        enough = [b for b in self.batches.values() if not b.lacks()]
        best = max((b.number for b in enough), default=None)
        return sorted((b for b in enough if b.number == best), key=lambda b: b.name)

    def tied(self) -> list[str]:
        """Two or more batches with enough cases share the highest number: no batch is picked as the fresh one."""
        newest = self._newest_with_enough()
        return [b.name for b in newest] if len(newest) > 1 else []

    def fresh(self) -> Batch | None:
        """The batch that decides the gate: the newest one with enough cases (None when there is none, on a tie, or when
        the set has a newer one that this run leaves out)."""
        if self.newer:
            return None
        newest = self._newest_with_enough()
        return newest[0] if len(newest) == 1 else None

    def too_small(self) -> list[Batch]:
        """The batches newer than the newest one with enough cases (all when none has enough), newest first."""
        if self.newer:
            return []
        newest = self._newest_with_enough()
        return sorted((b for b in self.batches.values() if not newest or b.number > newest[0].number),
                      key=lambda b: (b.number, b.name), reverse=True)

    def older(self) -> list[Batch]:
        """The spent batches, a regression check only."""
        apart = [self.fresh(), *self.too_small()]
        return [b for _, b in sorted(self.batches.items()) if b not in apart]

    def regression(self) -> list[str]:
        """Warning lines for the older batches; they never fail the gate."""
        return [line for b in self.older() for line in b.regression_lines()]

    def gate_failures(self) -> list[str]:
        if not self.batches:
            return ["no cases: the run has nothing to judge"]
        if self.newer:
            return [f"not judged: {', '.join(self.batches)} is spent, {', '.join(self.newer)} is newer (regression only)"]
        fresh, tied = self.fresh(), self.tied()
        if fresh:
            out = fresh.gate_failures()
        elif tied:
            out = [f"no fresh batch: {', '.join(tied)} share the highest number (give each batch a number, such as h173)"]
        else:
            newest = self.too_small()[0]
            out = [f"no batch has enough cases to judge by: the newest, {newest.name}, has only {', '.join(newest.lacks())}"]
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
        unusable_negatives = sum(sum(b.unusable_per_run) for b in self.batches.values())
        lines.append(f"Unusable answers on negatives: {unusable_negatives}/{sum(self.negatives_per_run)}")
        lines.append(f"Unusable answers: {self.unusable}/{self.calls} ({self.unusable_rate():.0%})")
        lines.append("Per batch (found/expected, false alarms/negatives, unusable negatives/negatives):")
        for name, batch in sorted(self.batches.items()):
            found, expected, alarms, negatives = batch.row()
            lines.append(f"  {name}: {found}/{expected}, {alarms}/{negatives}, {sum(batch.unusable_per_run)}/{negatives}")
        fresh, tied = self.fresh(), self.tied()
        if self.newer:
            lines.append(f"Spent, regression only: {', '.join(self.batches)}")
        elif fresh:
            older = ", ".join(b.name for b in self.older()) or "none"
            lines.append(f"Gate decided by the fresh batch {fresh.name}; spent, regression only: {older}")
            lines.append(f"Recall of the fresh batch {fresh.name} (the gate):")
            lines += fresh.recall_lines()
        elif tied:
            lines.append(f"No fresh batch: {', '.join(tied)} share the highest number; the gate fails")
        elif self.batches:
            lines.append("No batch has enough cases to decide; the gate fails")
        for batch in self.too_small():
            lines += batch.too_small_lines()
        regression = self.regression()
        lines.append("Regression warnings (older batches, not the gate):" if regression else "Regression warnings: none.")
        lines += ["  " + line for line in regression]
        return lines

    def as_dict(self) -> dict:
        fresh = self.fresh()
        return {"calls": self.calls, "repeats": self.repeats, "recall": {k: [self.found.get(k, 0), n] for k, n in self.total.items()},
                "kind_agreement": [sum(self.kind_same.values()), sum(self.found.values())],
                "false_alarms_per_run": self.alarms_per_run, "negatives_per_run": self.negatives_per_run,
                "always_flagged": self.always_flagged(), "never_clean": self.never_clean(),
                "unusable_negatives_per_run": {name: b.unusable_per_run for name, b in self.batches.items()}, "unusable": [self.unusable, self.calls],
                "batches": {name: b.row() for name, b in self.batches.items()},
                "fresh_batch": fresh.name if fresh else None, "too_small": {b.name: b.lacks() for b in self.too_small()},
                "fresh_recall": {k: [fresh.found[k], n] for k, n in fresh.expected.items()} if fresh else {}, "regression": self.regression(),
                "failed": self.failed, "gate_failures": self.gate_failures()}


def run_all(people: dict, cases: list[dict], repeats: int, ask: Callable[[dict, str], dict],
            floors: dict[str, float] | None = None, together: bool = False) -> EvalRun:
    """Ask for every case and repeat. `ask(case, person's cv-notes record)` is the boundary; a stop error goes up."""
    run = EvalRun(repeats, floors, together)
    for repeat in range(repeats):
        for case in cases:
            run.add(case, ask(case, people[case["person"]]), repeat)
    return run


def prompt_hash(system: str) -> str:
    return hashlib.sha256(system.encode("utf-8")).hexdigest()


class AnswerFile:
    """The answers of one run on disk, one line each as they arrive, so that a run that stops loses none. They count only
    for the same run (`run`: the hash of its prompts and its set, and the model)."""

    def __init__(self, path: Path, run: dict) -> None:
        self.path, self.run = path, run
        self.kept: dict[tuple[str, int], dict] = {}          # (case id, repeat) -> the answer

    def problem(self) -> str:
        """Why the file cannot be used, "" when it is ready (it then holds the answers of an earlier start)."""
        try:
            with self.path.open("a+", encoding="utf-8") as f:
                f.seek(0)
                lines = f.read().splitlines()
                if not lines:
                    f.write(json.dumps({"run": self.run}) + "\n")
        except OSError as e:
            return f"{self.path} cannot be written ({e.strerror}): choose another --out."
        rows = [row for row in map(self._row, lines) if row]
        if lines and (not rows or rows[0].get("run") != self.run):
            return f"{self.path} holds the answers of another run (another prompt, set or model): choose another --out."
        self.kept = {(row["id"], row["repeat"]): row["answer"] for row in rows[1:]}
        return ""

    @staticmethod
    def _row(line: str) -> dict:
        try:
            return json.loads(line)
        except ValueError:                                   # cut when the program was ended: that case is asked again
            return {}

    def add(self, case_id: str, repeat: int, answer: dict) -> None:
        self.kept[case_id, repeat] = answer
        with self.path.open("a", encoding="utf-8") as f:
            f.write("\n" + json.dumps({"id": case_id, "repeat": repeat, "answer": answer}) + "\n")     # plain ASCII: no sign can part a row


class TooManyFailed(RuntimeError):
    """Calls failed one after the other: the cause is not the case (no network, a broken program)."""


class Asker:
    """Asks for one case at a time: takes an answer that is already kept, keeps each new one, and makes a call that fails
    one unusable answer instead of the end of the run. `stops` are the errors that do end it."""

    MOST_IN_A_ROW = 3

    def __init__(self, ask: Callable[[dict, dict], dict], stops: tuple[type[BaseException], ...], file: AnswerFile | None = None) -> None:
        self.ask, self.stops, self.file = ask, stops, file
        self.turns: Counter = Counter()                      # case id -> how often this run has come to it
        self.in_a_row = 0
        self.answers: list[dict] = []

    def __call__(self, case: dict, person: dict) -> dict:
        case_id, repeat = case["id"], self.turns[case["id"]]
        self.turns[case_id] += 1
        answer = self.file.kept.get((case_id, repeat)) if self.file else None
        if answer is None:
            answer = self._new(case, person, repeat)
        self.answers.append({"id": case_id, "repeat": repeat, **answer})
        return answer

    def _new(self, case: dict, person: dict, repeat: int) -> dict:
        try:
            answer = self.ask(case, person)
        except self.stops:
            raise
        except Exception as e:  # noqa: BLE001 - reported as an unusable answer; not kept, so a new start asks again
            self.in_a_row += 1
            if self.in_a_row >= self.MOST_IN_A_ROW:
                raise TooManyFailed(f"{self.in_a_row} calls failed one after the other, the last with: {e}") from e
            return {"ok": False, "items": [], "error": f"{type(e).__name__}: {e}"}
        self.in_a_row = 0
        if self.file:
            self.file.add(case["id"], repeat, answer)
        return answer


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--real-calls", action="store_true", help="really ask Claude (one call per case and repeat)")
    parser.add_argument("--prep", action="store_true", help="the check of interview preparations instead of letters")
    parser.add_argument("--batch", help="only the cases of this batch, such as p202 (default: every batch)")
    parser.add_argument("--repeats", type=int, default=1, help="how often to run the whole set (default 1)")
    parser.add_argument("--out", help="write the result (JSON) to this file; by default nothing is written")
    args = parser.parse_args(argv)
    if args.repeats < 1:
        parser.error("--repeats must be 1 or more")
    people, cases = load_cases(PREP_FIXTURE if args.prep else FIXTURE)
    floors, newer = PREP_RECALL if args.prep else MIN_RECALL, []
    if args.batch is not None:
        names = sorted({batch_of(c) for c in cases})
        if args.batch not in names:
            parser.error(f"--batch {args.batch} is not in the set: {', '.join(names)}")
        newer = newer_batches(cases, args.batch, floors)
        cases = [c for c in cases if batch_of(c) == args.batch]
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
    from jobhelper.prep_facts import PrepFactCheck

    def check_of(case: dict, person: dict):
        """The check of one case and the text it reads."""
        if args.prep:
            return PrepFactCheck(person["cv"], person.get("notes", ""), person.get("details", "")), [tuple(p) for p in case["parts"]]
        return LetterFactCheck(person["cv"], case.get("notes", person.get("notes", "")), case.get("hint", "")), case["text"]

    def ask(case: dict, person: dict) -> dict:
        check, text = check_of(case, person)
        return {**check.run(text), "raw": check.answer}

    system = (PrepFactCheck if args.prep else LetterFactCheck).SYSTEM
    answers = None
    if args.out and Path(args.out).is_dir():
        print(f"Refused: {args.out} is a folder: name a file in it.")
        return 2
    if args.out:
        prompts = []
        for case in cases:
            check, text = check_of(case, people[case["person"]])
            prompts.append([case["id"], check.prompt(text), case["expect"]])
        answers = AnswerFile(Path(args.out).with_suffix(".answers.jsonl"),
                             {"sha256": prompt_hash(json.dumps([system, prompts])), "model": config.MODEL})
        problem = answers.problem()
        if problem:
            print("Refused: " + problem)
            return 2
        calls -= len(answers.kept)
    print(f"This run makes {calls} Claude calls ({len(cases)} cases x {args.repeats} repeats"
          + (f", {len(answers.kept)} answers are already there)." if answers and answers.kept else ")."))
    asker = Asker(ask, (*(s for s in llm.STOPS_A_RUN if s is not llm.CallTimedOut), llm.PaidApiRefused), answers)
    try:
        run = run_all(people, cases, args.repeats, asker, floors, args.prep)
    except (*asker.stops, TooManyFailed) as stop:
        print(f"Stopped: {stop}" + (" The answers so far are kept: the same command goes on from there." if answers else ""))
        return 1
    run.newer = newer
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
        record = {"date": datetime.date.today().isoformat(), "model": config.MODEL, "prompt_sha256": prompt_hash(system),
                  "run_sha256": answers.run["sha256"], **run.as_dict(), "answers": asker.answers}
        Path(args.out).write_text(json.dumps(record, indent=1), encoding="utf-8")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
