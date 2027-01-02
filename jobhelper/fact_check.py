"""What the model checks of the app's own texts share (#149): one Claude call lists the details a text states as fact that the
person's own sources do not back, and plain code reads the answer. `FactCheck` owns the call and which items of an answer
hold; `KeptFacts` owns the shape they are kept in and the lines the windows show. The letter (letter_facts) and the
interview preparation (prep_facts) each bring their own question and sources."""
from __future__ import annotations

import re
from typing import Any

from . import config, llm, textfmt

# The same span in a text and in a quote of it: curly quotes and apostrophes as straight ones.
_STRAIGHT = str.maketrans({"‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"'})


def _normalised(text: str) -> tuple[str, list[int]]:
    """The text as a quote of it is matched – straight quotes, one space for each run of whitespace, lower case – and
    for each of its characters the place in `text` it came from."""
    out: list[str] = []
    where: list[int] = []
    for i, ch in enumerate(text.translate(_STRAIGHT)):
        if ch.isspace():
            if out and out[-1] == " ":
                continue
            ch = " "
        for low in ch.lower():                   # "İ" is two characters in lower case: both come from the same place
            out.append(low)
            where.append(i)
    return "".join(out), where


def span_of(text: str, quote: str) -> str:
    """The text's own words that `quote` quotes (normalised as above), or "" when the text does not hold them. A quote
    that starts or ends with a letter or digit matches only whole words there: "cut" is not found inside "cutting"."""
    wanted = _normalised(quote)[0].strip()
    if not wanted:
        return ""
    plain, where = _normalised(text)
    found = re.search((r"(?<!\w)" if wanted[0].isalnum() else "") + re.escape(wanted)
                      + (r"(?!\w)" if wanted[-1].isalnum() else ""), plain)
    return text[where[found.start()]:where[found.end() - 1] + 1] if found else ""


STOPS = (*llm.STOPS_A_RUN, llm.PaidApiRefused)     # what a check never turns into "could not run": it goes up


class FactCheck:
    """One check of one text. A subclass brings the prompt (`SYSTEM`, `prompt`) and where a quote must stand (`_placed`);
    the answer is read here: a quote the text does not hold, an unknown kind or a wrong shape never reaches the job."""

    KINDS: tuple[str, ...] = ()
    SYSTEM = ""
    TAG = ""              # the name of the call in the usage list
    MOST_ITEMS = 8        # at most this many items kept (the first ones)
    LEAST_QUOTE = 8       # characters; a shorter quote ("I", "cut") names no detail and is dropped
    MOST_QUOTE = 300      # characters; a longer quote is dropped
    MOST_WHY = 600        # characters, far more than the one sentence asked for; a longer "why" is cut at a word and ends with "…"
    MOST_CV = config.MAX_CV_IN_PROMPT     # characters of the CV in the prompt, as the writing calls give it
    answer: Any = None    # the last answer as Claude gave it, before it was read (None: there was none)

    def prompt(self, text: Any) -> str:
        raise NotImplementedError

    def _placed(self, quote: str, kind: str, text: Any) -> dict[str, str] | None:
        """The quote as the text has it ({"quote": …} and what else the subclass keeps), None when it does not count."""
        raise NotImplementedError

    def read(self, answer: Any, text: Any) -> list[dict[str, str]]:
        """The items of an answer that hold: each quote is the text's own span. ValueError when the shape is wrong."""
        if not isinstance(answer, dict) or not isinstance(answer.get("items"), list):
            raise ValueError("The check of the text gave no list of items.")
        items: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in answer["items"]:
            if len(items) >= self.MOST_ITEMS:
                break
            if not isinstance(item, dict) or not isinstance(item.get("quote"), str):
                continue
            kind = str(item.get("kind") or "").strip().lower()
            quote = llm.unfence(item["quote"]).strip()
            if kind not in self.KINDS or not self.LEAST_QUOTE <= len(quote) <= self.MOST_QUOTE:
                continue
            placed = self._placed(quote, kind, text)
            key = _normalised(placed["quote"])[0].strip() if placed else ""     # the text's own words: a quote can come dressed
            if len(key) < self.LEAST_QUOTE or key in seen:
                continue
            seen.add(key)
            why = llm.unfence(item.get("why") if isinstance(item.get("why"), str) else "")
            why = " ".join("".join(ch if ch.isprintable() else " " for ch in why).split())   # Word refuses a control character
            items.append({**placed, "why": textfmt.shorten(why, self.MOST_WHY), "kind": kind})
        return items

    def run(self, text: Any) -> dict[str, Any]:
        """{"ok", "items"} after exactly one call. An empty, refused or unreadable answer is {"ok": False}; what stops a
        run (llm.STOPS_A_RUN) and a paid key (llm.PaidApiRefused) go up to the caller."""
        self.answer = None
        try:
            self.answer = llm.ask_json(self.prompt(text), system=self.SYSTEM, tag=self.TAG)
            return {"ok": True, "items": self.read(self.answer, text)}
        except ValueError:                          # llm.EmptyAnswer and llm.Refused are ValueErrors too
            return {"ok": False, "items": []}


class KeptFacts:
    """The result of a check as it is kept with a job, and in words. A subclass names its texts and its item's keys."""

    FOUND = FAILED = ""
    HEADING, ITEM, NOTE = "heading", "item", "note"     # what a line is, for who shows it
    KEYS = ("quote", "why", "kind")
    MOST_ITEMS = FactCheck.MOST_ITEMS
    NOT_RUN = {"ok": False, "items": []}

    @classmethod
    def rows_of(cls, result: Any) -> list[dict[str, str]]:
        """A check's result in words, each line with what it is: the "could not compare" line (`NOTE`), or the heading
        (`HEADING`) and one line for each detail (`ITEM`)."""
        if not isinstance(result, dict):
            return []
        if not result.get("ok"):
            return [cls.row(cls.FAILED, cls.NOTE)]
        items = cls._tidy(result)["items"]
        return [cls.row(cls.FOUND, cls.HEADING)] + [cls.row(cls._line(item)) for item in items] if items else []

    @classmethod
    def row(cls, text: str, kind: str = ITEM) -> dict[str, str]:
        return {"text": text, "kind": kind}

    @classmethod
    def lines_of(cls, result: Any) -> list[str]:
        """The words of `rows_of` alone."""
        return [row["text"] for row in cls.rows_of(result)]

    @classmethod
    def _line(cls, item: dict[str, str]) -> str:
        return f"“{item['quote']}”" + (f" – {item['why']}" if item["why"] else "")

    @classmethod
    def _tidy(cls, result: dict[str, Any]) -> dict[str, Any]:
        """A saved result in its one shape, whatever a hand-changed file holds."""
        items = [{key: str(item.get(key) or "") for key in cls.KEYS}
                 for item in (result.get("items") or []) if isinstance(item, dict) and str(item.get("quote") or "").strip()]
        return {"ok": bool(result.get("ok")), "items": items[:cls.MOST_ITEMS]}
