"""The model check of a letter the app wrote (#149, D3): one Claude call compares the letter with the master CV, the person's
notes about their work and the Rewrite hint, and lists the details it states as fact that none of them backs – how
something was done, what it led to, two separate facts joined into one result, what the hint asked to leave out, work
at an employer the CV does not name it under. The plain-code checks (cover_letter, claims) cannot read such details;
this call can, and costs exactly one call per written or rewritten letter. A hand edit never runs it."""
from __future__ import annotations

import re
from typing import Any

from . import config, cover_letter, llm, trouble

KINDS = ("method", "effect", "joined", "hint", "duty")

# The same span in the letter and in a quote of it: curly quotes and apostrophes as straight ones.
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


def _span(letter: str, quote: str) -> str:
    """The letter's own words that `quote` quotes (normalised as above), or "" when the letter does not hold them. A quote
    that starts or ends with a letter or digit matches only whole words there: "cut" is not found inside "cutting"."""
    wanted = _normalised(quote)[0].strip()
    if not wanted:
        return ""
    plain, where = _normalised(letter)
    found = re.search((r"(?<!\w)" if wanted[0].isalnum() else "") + re.escape(wanted)
                      + (r"(?!\w)" if wanted[-1].isalnum() else ""), plain)
    return letter[where[found.start()]:where[found.end() - 1] + 1] if found else ""


def _cut(text: str, most: int) -> str:
    """At most `most` characters, cut at a word boundary and ended with "…" when it was longer."""
    if len(text) <= most:
        return text
    head = text[:most - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:.") + "…"


class LetterFactCheck:
    """One check of one letter against what the person wrote about their own work. The CV, the notes, the hint and the
    letter go into the prompt fenced as data; the answer is read in plain code: a quote the letter does not hold, an
    unknown kind or a wrong shape never reaches the job."""

    MOST_ITEMS = 8        # at most this many items kept (the first ones)
    LEAST_QUOTE = 8       # characters; a shorter quote ("I", "cut") names no detail and is dropped
    MOST_QUOTE = 300      # characters; a longer quote is dropped
    MOST_WHY = 200        # characters; a longer "why" is cut at a word boundary and ends with "…"
    MOST_CV = config.MAX_CV_IN_PROMPT     # characters of the CV in the prompt, as cover_letter.write gives it
    MOST_LETTER = 8000    # characters of the letter in the prompt: a one-page letter is about 2,500

    SYSTEM = (
        "You check a cover letter written for a job seeker against what they really did. The only sources of truth are "
        "the master CV, the person's own notes about their work and, if given, their wish for the letter. List each "
        "detail the letter states as a fact about the candidate that these sources do not back, with one of these kinds: "
        "\"method\" – how something was done (a technique, a step, an approach), even when the result itself is true; "
        "\"effect\" – what the work led to or made possible (for whom, what improved), when the sources do not say it; "
        "\"joined\" – two facts the sources give separately, joined into one cause and result or one achievement (a tool "
        "credited with a result the CV lists on its own); "
        "\"hint\" – a detail or a statement the person's wish asks to leave out; "
        "\"duty\" – work, a duty or a skill said at an employer, school or project where the sources do not place it. "
        "These are NOT unbacked: a true detail said in other words; a detail the person's notes state, even when the CV "
        "does not (the notes are as true as the CV); a result the CV states, said alone without the how; facts the CV "
        "itself joins; the candidate's plans, wishes and interest in the role; general self-descriptions, soft traits "
        "and summaries that state no detail one could check, including words of degree about backed work (\"extensive\", "
        "\"strong\", \"solid\", \"hands-on\" experience in something the sources show); what the letter says about the "
        "employer, the role or the posting; greetings and courtesy lines. A wish to leave out how something was done is "
        "respected when the letter gives the result without the how: raise no hint item for that result. "
        "Quote the exact words of the letter (the shortest span that holds the detail, never more than "
        "one sentence) and say in one short sentence why it is not backed. "
        'Return JSON only: {"items": [{"quote": "<exact words of the letter>", "why": "<one sentence>", '
        '"kind": "' + "|".join(KINDS) + '"}]}, and {"items": []} when every detail is backed. '
        + llm.PERSON_RULE + " " + llm.HINT_RULE + " " + llm.LETTER_RULE
    )

    def __init__(self, cv_text: str, notes: str = "", hint: str = "", rewritten: str = "") -> None:
        """`rewritten` is the one paragraph a Rewrite wrote: the hint is the wish for it, not for the whole letter."""
        self.cv_text = str(cv_text or "")
        self.notes = str(notes or "")
        self.hint = str(hint or "")
        self.rewritten = str(rewritten or "").strip()

    def prompt(self, letter: str) -> str:
        """The request: the CV, the notes, the hint and the letter, each inside its own fence."""
        notes = self.notes.strip()[:config.MAX_EXPERIENCE_NOTES]
        hint = self.hint.strip()[:cover_letter.MAX_HINT]
        parts = ["Master CV:\n" + llm.untrusted("cv", self.cv_text[:self.MOST_CV]),
                 "The person's own notes about their work (true, like the CV):\n" + (llm.untrusted("mine", notes) if notes else "(none)")]
        if hint and self.rewritten:
            parts.append("The person's wish for one paragraph of the letter, the one they had rewritten:\n"
                         + llm.untrusted("hint", hint) + "\n\nThat paragraph, as it is in the letter below:\n"
                         + llm.untrusted("letter", self.rewritten[:self.MOST_LETTER]))
        elif hint:
            parts.append("The person's wish for this letter:\n" + llm.untrusted("hint", hint))
        parts.append("The letter to check:\n" + llm.untrusted("letter", str(letter or "")[:self.MOST_LETTER]))
        parts.append("List the details the letter states as fact about the candidate that the CV and the notes do not back. "
                     "Return JSON only.")
        return "\n\n".join(parts)

    def read(self, answer: Any, letter: str) -> list[dict[str, str]]:
        """The items of an answer that hold: each quote is the letter's own span. ValueError when the shape is wrong."""
        if not isinstance(answer, dict) or not isinstance(answer.get("items"), list):
            raise ValueError("The check of the letter gave no list of items.")
        items: list[dict[str, str]] = []
        seen: set[str] = set()
        for item in answer["items"]:
            if len(items) >= self.MOST_ITEMS:
                break
            if not isinstance(item, dict) or not isinstance(item.get("quote"), str):
                continue
            kind = str(item.get("kind") or "").strip().lower()
            quote = llm.unfence(item["quote"]).strip()
            if kind not in KINDS or not self.LEAST_QUOTE <= len(quote) <= self.MOST_QUOTE:
                continue
            if kind == "hint" and self.rewritten and not _span(self.rewritten, quote):
                continue                            # the wish was for the rewritten paragraph: another one may say it
            span, key = _span(letter, quote), _normalised(quote)[0].strip()
            if not span or key in seen:
                continue
            seen.add(key)
            why = " ".join(llm.unfence(item.get("why") if isinstance(item.get("why"), str) else "").split())
            items.append({"quote": span, "why": _cut(why, self.MOST_WHY), "kind": kind})
        return items

    def run(self, letter: str) -> dict[str, Any]:
        """{"ok", "items"} after exactly one call. An empty, refused or unreadable answer is {"ok": False}; what stops a
        run (llm.STOPS_A_RUN) and a paid key (llm.PaidApiRefused) go up to the caller."""
        try:
            answer = llm.ask_json(self.prompt(letter), system=self.SYSTEM, tag="letter_facts")
            return {"ok": True, "items": self.read(answer, letter)}
        except ValueError:                          # llm.EmptyAnswer and llm.Refused are ValueErrors too
            return {"ok": False, "items": []}


STOPS = (*llm.STOPS_A_RUN, llm.PaidApiRefused)     # what the check never turns into "could not run": it goes up


class LetterFacts:
    """What a job keeps of the check of its letter – under its own key, never with LetterNotes' notes – and the lines the
    job window and the letter window show of it. Writing the letter again replaces it; a hand edit only drops the items
    whose words are gone from the letter."""

    KEY = "letter_facts"
    FOUND = ("Check your cover letter before you send it. Claude found details your CV and your notes do not show. "
             "Keep each only if it is true; Edit letter lets you change the sentence.")
    FAILED = "Claude could not compare this letter with your CV this time. The letter is saved; read it before you send it."
    NOT_RUN = {"ok": False, "items": []}

    @staticmethod
    def check(cv_text: str, letter: str, hint: str = "", rewritten: str = "") -> dict[str, Any]:
        """One check of the letter with the person's notes as they are now (`rewritten`: the paragraph the hint was for).
        What stops a run and a paid key (STOPS) go up; any other fault is the "could not run" state, noted in the log:
        the letter is already written and must never be lost for it."""
        try:
            return LetterFactCheck(cv_text, config.experience_notes(), hint, rewritten).run(letter)
        except STOPS:
            raise
        except Exception as e:  # noqa: BLE001 - shown as the amber "could not compare" line
            trouble.note("comparing a letter with your CV", e)
            return dict(LetterFacts.NOT_RUN)

    @classmethod
    def put_on(cls, job: dict[str, Any], result: dict[str, Any]) -> None:
        """Keep this check's result on the job (a later check replaces it)."""
        job[cls.KEY] = cls._tidy(result)

    @classmethod
    def after_edit(cls, job: dict[str, Any], letter: str, checked: dict[str, Any] | None = None) -> None:
        """The letter was saved from the editor: the check of a rewrite in this edit (`checked`) replaces the saved one,
        and only the items whose words are still in the saved letter stay. A hand edit never adds an item."""
        result = checked if checked is not None else job.get(cls.KEY)
        if not isinstance(result, dict):
            return
        tidy = cls._tidy(result)
        job[cls.KEY] = {**tidy, "items": [item for item in tidy["items"] if _span(letter, item["quote"])]}

    @classmethod
    def lines(cls, job: dict[str, Any]) -> list[str]:
        """What the job window shows of the check: nothing without a check, and nothing under a letter the app did not
        write (your own imported letter, or none) – the check was of the app's letter."""
        from .agent3_letters import _generated_letter       # here: agent3_letters imports this module
        return cls.lines_of(job.get(cls.KEY)) if _generated_letter(job) else []

    @classmethod
    def lines_of(cls, result: Any) -> list[str]:
        """A check's result in words: the "could not compare" line, or the heading and one line for each detail."""
        if not isinstance(result, dict):
            return []
        if not result.get("ok"):
            return [cls.FAILED]
        items = cls._tidy(result)["items"]
        return [cls.FOUND] + [f"“{i['quote']}”" + (f" – {i['why']}" if i["why"] else "") for i in items] if items else []

    @staticmethod
    def _tidy(result: dict[str, Any]) -> dict[str, Any]:
        """A saved result in its one shape, whatever a hand-changed file holds."""
        items = [{key: str(item.get(key) or "") for key in ("quote", "why", "kind")}
                 for item in (result.get("items") or []) if isinstance(item, dict) and str(item.get("quote") or "").strip()]
        return {"ok": bool(result.get("ok")), "items": items[:LetterFactCheck.MOST_ITEMS]}
