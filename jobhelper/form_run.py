"""One fill of the form in the browser tab in front: read it, decide each field, write what is empty, attach the
job's files, and say what was done and what is left. Nothing is ever sent: the only things pressed are a menu, an
entry of a menu, a radio button, the one tick box for a job that goes on, and a form's own "Add another" button."""
from __future__ import annotations

import os
import secrets
from datetime import date
from typing import Any

from . import (agent1_cv, answer_memory, assistant, chrome, config, cover_letter, details, form_answers, form_choices,
               form_fill, store, trouble)

SHOWN = 90      # characters of a filled-in value shown in the report


class Stop(Exception):
    """A step that cannot go on. Its answer is what the person is told; nothing after it runs."""

    def __init__(self, msg: str, **more: Any) -> None:
        super().__init__(msg)
        self.answer = {"ok": False, "action": "fill", "msg": msg, **more}


class FormFillRun:
    """One fill, from reading the page to the report. Only empty fields are written, and the form is not sent.

    `app` is the facade (`ui_api.Api`), `editor` saves a change to one job, `cv` reads the master CV. `skip` names
    what to leave out ("fill it in but skip the salary"). `host`, when given, is the site of the form the fill is for: a tab
    of another site that came to the front meanwhile is neither read nor filled."""

    def __init__(self, app, editor, cv, job_id: str = "", skip=None, host: str = "") -> None:
        self._app, self._editor, self._cv = app, editor, cv
        self._job_id = job_id
        self._expected_host = host
        self._leave = [w for w in (" ".join(str(s).lower().split()) for s in (skip or [])) if w]
        self._mine: dict[str, Any] = {}
        self._page: dict[str, Any] = {}
        self._job = None
        self._guessed = False
        self._todo: dict[str, Any] = {}
        self._added = 0
        self._fill: list[dict] = []           # values to write into the page
        self._filled: list[dict] = []         # what the report shows as done
        self._left: list[dict] = []           # what is left to the person, with the reason
        self._written: list[int] = []         # numbers of the fields the page took
        self._stopped = ""                    # why the fill stopped after the page was changed
        self._wrote = False                   # something may be on the page that the report does not show as filled

    def result(self) -> dict[str, Any]:
        """Do the whole fill and say what happened (see `AssistantService.assistant_fill`)."""
        try:
            self._know_you()
            host = self._read_page()
            self._find_job()
            self._plan()
            self._leave_out_what_you_named()
            self._draft_answers()
        except Stop as stop:
            return stop.answer
        try:                                  # the page changes from here on: a stop still reports what was filled
            self._choose()
            self._tick()
            self._write()
            self._attach_files()
        except Stop as stop:
            if not self._touched:
                return stop.answer
            self._stopped = str(stop)
            self._left_unreached()
        except Exception as e:  # noqa: BLE001 - what was written is on the page: it is reported, and the fault named (#77)
            if not self._touched:
                raise
            trouble.note("filling in a form", e)
            self._stopped = f"Something went wrong: {trouble.kind_of(e)}"
            self._left_unreached()
        return self._report(host)

    @property
    def _touched(self) -> bool:
        """The page may hold something of this fill: filled, chosen, attached, or written but not seen to hold (#91).
        From then on a stop or a fault still gives the report, so that you know what to look at."""
        return bool(self._filled or self._wrote)

    def learned(self) -> dict[str, Any]:
        """What the assistant itself wrote as answers: the only fields it may read back later, to learn your corrections."""
        job = self._job
        return {"url": self._page["url"], "job_id": job["id"] if job else "", "company": job.get("company", "") if job else "",
                "items": [{"n": i["n"], "label": i["label"], "value": i["value"]} for i in self._fill
                          if i["kind"] in ("answer", "choice") and i["n"] in self._written]}

    # ── the steps, in order ─────────────────────────────────────
    def _know_you(self) -> None:
        self._mine = details.load()
        self._app.browser()
        if not details.any_given(self._mine):
            raise Stop("I do not know your details yet. Fill in My details once, save, then ask me again.", action="details")
        self._mine["start"] = str(self._app.options().get("about_start") or "").strip()     # when you can start: said once, in About you

    LOADING = "The page in front is still loading or empty. Wait until the form shows, then ask me again."
    MOVED_READING = "The tab changed while I was reading the form, so I wrote nothing. Go back to the form and ask me again."

    def _read_page(self) -> str:
        try:
            tab = chrome.active_tab()
        except chrome.ChromeError as e:
            raise Stop(str(e)) from e
        address = form_fill.PageAddress(tab["url"])
        host = address.host
        if self._expected_host and host != self._expected_host:
            raise Stop(f"The tab in front is no longer the form from {self._expected_host}, so I wrote nothing. "
                       "Bring that tab to the front and ask me to fill it in.")
        if not address.is_web:
            raise Stop(f"The tab in front is not a web page with a form. Open the application form in {chrome.short()}, bring its tab to the front, and ask me again.")
        if address.refused:
            raise Stop(address.refusal("fill in forms on this site"))
        self._page = self._read(host)                                  # on a tab that changed to another site, nothing is marked
        read_host = form_fill.PageAddress(self._page["url"]).host
        if not read_host:                                              # about:blank, or a page that has not loaded yet (#91)
            raise Stop(self.LOADING)
        if self._page["moved"] or read_host != host:                   # the tab changed between the check and the reading (#77)
            raise Stop(self.MOVED_READING)
        if not self._page["fields"]:
            if self._page["frames"]:
                inner = form_fill.host_of(self._page["frames"][0]) or "another site"
                raise Stop(f"The form on this page sits inside a frame from {inner}, which I cannot reach from outside. "
                           "Press the button below: I open the form in a tab of its own and fill it in there.",
                           frame=self._page["frames"][0])
            raise Stop(f"I found no form fields on this page ({self._page['title'] or host}). Open the page with the application form and ask me again.")
        return host

    def _read(self, host: str) -> dict[str, Any]:
        try:
            return form_fill.read_answer(chrome.run(form_fill.read_script(host)))
        except (chrome.ChromeError, ValueError) as e:
            raise Stop(trouble.said(e)) from e

    def _find_job(self) -> None:
        jobs = store.load_jobs()
        if self._job_id:
            self._job = store.find(jobs, self._job_id)
            if not self._job:
                raise Stop("That job is not in the list any more. Choose another one.")
        else:
            self._job = self._job_of_page([j for j in jobs if j.get("status") in store.OPEN_STATUSES])
            self._guessed = self._job is not None

    def _plan(self) -> None:
        self._todo = form_fill.plan(self._page["fields"], self._mine, self._letter_text(), has_job=self._job is not None)
        if not self._page["adds"]:
            return
        try:                                # the form shows fewer rows than you have jobs or degrees: ask it for more, then read it again
            self._added = self._more_rows()
            if self._added:
                again = self._read(form_fill.host_of(self._page["url"]))     # moved to another site: no fields, the first reading stays
                if again["url"] == self._page["url"] and again["fields"]:
                    self._page = again
                    self._todo = form_fill.plan(self._page["fields"], self._mine, self._letter_text(), has_job=self._job is not None)
        except (chrome.ChromeError, ValueError) as e:
            raise Stop(trouble.said(e)) from e

    def _wanted(self, items: list[dict]) -> list[dict]:
        """The items you did not name to be left out; the others are left, and said so."""
        kept = []
        for item in items:
            if any(w in item["label"].lower() or w == item.get("what", "") for w in self._leave):
                self._left.append({"label": item["label"], "why": form_fill.SKIPPED})
            else:
                kept.append(item)
        return kept

    def _leave_out_what_you_named(self) -> None:
        todo = self._todo
        self._left += todo["left"]
        self._fill = self._wanted(list(todo["fill"]))
        for key in ("ask", "choose", "guess", "attach"):
            todo[key] = self._wanted(todo[key])
        guesses = [{"n": g["n"], "kind": "text", "typed": False, "label": g["label"], "options": [], "what": "", "value": "", "most": g["most"]}
                   for g in todo["guess"][:8]]
        self._left += [{"label": g["label"], "why": form_fill.UNKNOWN} for g in todo["guess"][8:]]
        todo["choose"] = todo["choose"] + guesses

    def _draft_answers(self) -> None:
        asked = self._todo["ask"]
        if not asked:
            return
        answers, why = self._answers(asked)
        for q in asked:
            item = answers.get(q["label"].lower())
            if not item:
                self._left.append({"label": q["label"], "why": why or "No answer was drafted. Write this one yourself."})
            elif q["most"] and len(item["answer"]) > q["most"]:
                self._left.append({"label": q["label"], "why": form_fill.TOO_LONG.format(most=q["most"], size=len(item["answer"]))
                                  + " The answer is kept under Form answers for this job."})
            else:
                self._fill.append({"n": q["n"], "label": q["label"], "value": item["answer"], "kind": "answer", "check": item["check"]})

    def _choose(self) -> None:
        if not self._todo["choose"]:
            return
        maker = FormChoices(self._page["url"], self._mine, self._job, self._cv)
        try:
            values, chosen, open_ones = maker.make(self._todo["choose"])
        except Exception as e:
            self._filled += maker.chosen          # pressed before Chrome stopped answering or a fault: the report names them all
            self._left += maker.left + maker.unsure     # with their own reasons, and the one being chosen then, to be checked (#82)
            self._wrote = self._wrote or bool(maker.chosen or maker.unsure)
            if isinstance(e, chrome.ChromeError):
                raise Stop(str(e)) from e
            raise
        self._fill += values
        self._filled += chosen
        self._left += open_ones

    def _tick(self) -> None:
        for box in self._wanted(self._todo["tick"]):    # "I work here now", for a job of yours that goes on: the one tick box it may tick
            try:
                ticked = form_fill.choose_answer(chrome.run(form_fill.choose_script("tick", box["n"], "", self._page["url"])))
            except chrome.ChromeError as e:
                raise Stop(str(e)) from e
            if ticked["ok"]:
                self._filled.append({"label": box["label"], "value": "Ticked", "kind": "choice", "check": form_choices.CHECK})
            else:
                self._left.append({"label": box["label"], "why": "The page did not take the tick. Tick it yourself."})

    MOVED_WRITING = "The tab changed while I was working, so I wrote nothing. Go back to the form and ask me again."

    def _write(self) -> None:
        fill, url = self._fill, self._page["url"]
        if not fill:
            return
        try:
            done = form_fill.fill_answer(chrome.run(form_fill.fill_script(fill, url)))
        except (chrome.ChromeError, ValueError) as e:
            raise Stop(trouble.said(e)) from e
        if done["moved"]:
            raise Stop(self.MOVED_WRITING)
        self._wrote = self._wrote or bool(done["done"])
        thrown, unchecked = self._type_again([i["n"] for i in fill if i["n"] in done["done"]])
        self._written = [n for n in done["done"] if n not in thrown and n not in unchecked]
        for item in fill:
            if item["n"] in self._written:
                self._filled.append({"label": item["label"], "kind": item["kind"], "check": item.get("check", ""),
                                    "value": item["value"] if len(item["value"]) <= SHOWN else item["value"][:SHOWN].rstrip() + "…"})
            elif item["n"] in thrown:
                self._left.append({"label": item["label"], "why": form_fill.THROWN})
            elif item["n"] in unchecked:
                self._left.append({"label": item["label"], "why": self.NOT_CHECKED})
            else:
                self._left.append({"label": item["label"], "why": "The page did not take it: the field changed or was filled in the meantime. Type this one yourself."})

    NOT_CHECKED = ("I could not check this field: Chrome stopped answering or the tab changed. "
                   "Look at it on the page and type it yourself if it is empty.")

    def _type_again(self, texts: list[int]) -> tuple[list[int], list[int]]:
        """Some pages throw away what did not arrive as typing: look again, and write those the way typing arrives.
        Returns (the fields still empty after that, the fields that could not be checked: Chrome stopped answering
        or the tab changed)."""
        if not texts:
            return [], []
        url, lost = self._page["url"], set(texts)       # not looked at yet: not known to be written
        try:
            chrome.pause(0.35)
            lost = set(form_fill.empty_answer(chrome.run(form_fill.empty_script(texts, url)), texts))
            if not lost:
                return [], []
            again = form_fill.fill_answer(chrome.run(form_fill.fill_script([i for i in self._fill if i["n"] in lost], url, typed=True)))
            if again["moved"]:
                return [], sorted(lost)     # the tab changed: what was thrown away was not written again, nor looked at
            chrome.pause(0.35)
            look = chrome.run(form_fill.empty_script(sorted(lost), url))
            said = set(form_fill.empty_answer(look))         # the page's own word: none when it moved or gave no readable answer
            thrown = said | (lost - set(again["done"]))      # empty again, or never written the second time
            return sorted(thrown), sorted(set(form_fill.empty_answer(look, lost)) - thrown)
        except (chrome.ChromeError, ValueError):
            return [], sorted(lost)         # Chrome stopped answering: every field not seen to hold its value is reported (#77)

    def _attach_files(self) -> None:
        if not self._todo["attach"]:
            return
        files = FormFiles(self._page, self._job)
        try:
            attached, not_attached, stopped = files.attach(self._todo["attach"])
        except Exception as e:
            self._filled += files.attached       # a file the form took is reported, also when a fault stopped the next one
            self._left += files.left
            if isinstance(e, (chrome.ChromeError, ValueError)):
                raise Stop(trouble.said(e)) from e
            raise
        self._filled += attached                 # a file the form took is reported, also when the next one stopped
        self._left += not_attached
        if stopped:
            raise Stop(stopped)

    NOT_REACHED = "Not filled: I stopped before I came to it. Fill it in yourself, or ask me again."
    UNLISTED = " I could not list every field I did not come to, so look at the whole form."

    def _left_unreached(self) -> None:
        """After a stop, every field still waiting for a value, a choice, a tick or a file is listed as left to you.
        A fault here never hides the report of what is already on the page."""
        try:
            said = {i["label"] for i in self._filled} | {i["label"] for i in self._left}
            waiting = [*self._fill, *self._todo.get("choose", []), *self._todo.get("tick", []), *self._todo.get("attach", [])]
            for item in waiting:
                if item["label"] not in said:
                    said.add(item["label"])
                    self._left.append({"label": item["label"], "why": self.NOT_REACHED})
        except Exception as e:  # noqa: BLE001 - noted, and the report says the list of fields left may be short
            trouble.note("listing the fields a stopped fill did not reach", e)
            self._stopped += self.UNLISTED

    def _report(self, host: str) -> dict[str, Any]:
        page, job, filled, left, added = self._page, self._job, self._filled, self._left, self._added
        kept = sum(1 for f in page["fields"] if f["filled"])
        label = f"{job.get('title', '')} at {job.get('company', '')}" if job else ""
        if job and filled and job.get("status") in store.LEAD_STATUSES:
            today = date.today().isoformat()        # so that the app can remind you when a filled form was never marked applied
            self._editor.change(job["id"], lambda jobs, j: j.__setitem__("form_filled", today), render=False)
        return {"ok": True, "action": "fill", "host": host, "url": page["url"],
                "job_id": job["id"] if job else "", "job": label, "guessed": self._guessed,
                "wants_file": any(i["why"] in form_fill.FILE_REASONS or "Attach it yourself" in i["why"] for i in left),
                "has_files": bool(self._mine["files"] or (job and (job.get("tailored_cv_file") or job.get("cover_letter_file")))),
                "is_lead": bool(job and job.get("status") in store.LEAD_STATUSES), "can_learn": bool(self.learned()["items"]),
                "filled": filled, "left": left, "kept": kept, "boxes": page["boxes"],
                "added_rows": added, "stopped": self._stopped,
                "say": assistant.summary(host, filled, left, kept, page["boxes"], label, self._guessed)
                       + (f" I asked the form for {added} more row{'' if added == 1 else 's'} for your jobs and degrees." if added else "")
                       + (f" Then I stopped: {self._stopped}" if self._stopped else "")}

    # ── how each step talks to the page ─────────────────────────
    def _letter_text(self) -> str:
        """The body of the letter the app wrote for this job ('' when there is none it can read)."""
        j = self._job
        try:
            if j and self._app.editable_letter(j):
                return "\n\n".join(p for p in cover_letter.read_letter(self._app.letter_path(j))["paragraphs"] if p.strip())
        except Exception:  # noqa: BLE001 - no letter is not a failure: the field is left to the person
            pass
        return ""

    def _answers(self, asked: list[dict[str, Any]]) -> tuple[dict[str, dict], str]:
        """Answers for the open questions of a form: those kept with the job are used again, the
        rest are drafted in one call and kept. Returns ({question: item}, why some are missing)."""
        job = self._job
        kept = {i["question"].lower(): i for i in form_answers.tidy((job.get("form_answers") or {}).get("items")) if i["answer"]}
        for q in asked:                      # your own wording for the same question elsewhere comes before a new draft
            if q["label"].lower() not in kept:
                mine = answer_memory.recall(q["label"], job.get("company", ""))
                if mine:
                    kept[q["label"].lower()] = {"question": q["label"], "answer": mine["answer"], "check": answer_memory.CHECK}
        fresh = [q["label"] for q in asked if q["label"].lower() not in kept]
        if not fresh:
            return kept, ""
        cv_text = self._cv.text()
        if not cv_text.strip():
            return kept, "Your master CV could not be read, so no answer could be built from it."
        try:
            drafted = form_answers.generate(job, cv_text, fresh, config.experience_notes())
        except Exception as e:  # noqa: BLE001 - said to the person as the reason; the details are still filled in
            return kept, f"The answers could not be drafted: {trouble.said(e)}"
        new = {i["question"].lower(): i for i in drafted}

        def keep(jobs, j):          # may run twice (the running search's copy): the result is the same
            items = [i for i in form_answers.tidy((j.get("form_answers") or {}).get("items")) if i["question"].lower() not in new]
            j["form_answers"] = {"made": form_answers.stamp(), "items": items + list(new.values())}
        self._editor.change(job["id"], keep, render=False)
        return {**kept, **{k: v for k, v in new.items() if v["answer"]}}, ""

    def _more_rows(self) -> int:
        """Ask the form for the rows it does not show yet: one press of "Add another job" for each job of yours that
        has no row, the same for degrees. Returns how many rows were asked for. Nothing else is ever pressed."""
        page, rows, mine = self._page, self._todo["rows"], self._mine
        pressed = 0
        for name, have in (("experience", len(mine.get("experience") or [])), ("education", len(mine.get("education") or [])),
                           ("languages", len(mine.get("languages") or []))):
            button = next((a for a in page["adds"] if a["kind"] == name), None)
            if not button:
                continue
            for _ in range(max(0, min(have - rows.get(name, 0), 6))):
                done = form_fill.choose_answer(chrome.run(form_fill.choose_script("add", 0, button["k"], page["url"])))
                if not done["ok"]:
                    break
                pressed += 1
                chrome.pause(0.4)
        return pressed

    def _job_of_page(self, jobs: list[dict]):
        """The job a form belongs to, although the form is rarely at the address of its posting (see form_fill.match_job)."""
        page = self._page
        found = form_fill.match_job(jobs, page["url"], page["title"], page.get("from", ""))
        if not found:
            try:
                words = form_fill.page_answer(chrome.run(form_fill.PAGE))["text"][:6000]
            except (chrome.ChromeError, ValueError):
                words = ""
            found = form_fill.match_job(jobs, page["url"], page["title"], page.get("from", ""), words, self._app.recently_opened())
        return store.find(jobs, found) if found else None


class FormChoices:
    """The choices of one form: lists and number fields, menus the page draws itself, radio buttons, and text
    fields whose answer is guessed. Settled from your details, your earlier answers, or one call to Claude."""

    UNSURE = "Chrome stopped answering just after the app chose “{pick}” here. Check that the field shows it."

    def __init__(self, url: str, mine: dict[str, Any], job, cv) -> None:
        self._url, self._mine, self._job, self._cv = url, mine, job, cv
        self.chosen: list[dict[str, Any]] = []     # what was pressed so far, also when a later step fails
        self.unsure: list[dict[str, Any]] = []     # a choice being made when Chrome stopped answering: it may have taken
        self.left: list[dict[str, Any]] = []       # what is left so far, with the reason, also when a later step fails

    def make(self, choices: list[dict[str, Any]]) -> tuple[list[dict], list[dict], list[dict]]:
        """Decide and make the choices of a form. Returns (values for plain lists and number fields, to be
        written with the rest; what was chosen by pressing; what is left, with the reason)."""
        url, mine, job = self._url, self._mine, self._job
        to_fill, chosen, left = [], self.chosen, self.left
        for extra in choices[form_choices.MAX_CHOICES + 8:]:
            left.append({"label": extra["label"], "why": form_choices.TOO_MANY})
        choices = choices[:form_choices.MAX_CHOICES + 8]
        for c in choices:                            # a menu shows its entries only once it is open
            if c["kind"] == "menu":
                typed = (mine.get("city", "") if c["what"] in ("city", "location") else c["value"]) if c["typed"] else ""
                c["search"] = typed
                c["options"] = self._menu(c["n"], typed)
                chrome.run(form_fill.choose_script("close", c["n"], bool(typed), url))
                if typed and not c["options"]:      # the list knows your country under another name: all of its entries, then
                    c["search"] = ""
                    c["options"] = self._menu(c["n"], "")
                    chrome.run(form_fill.choose_script("close", c["n"], False, url))
        picks = {c["n"]: form_choices.settle(c, mine, job) for c in choices}
        for c in choices:                            # what you chose for the same question before
            if not picks[c["n"]] and c["options"]:
                earlier = answer_memory.recall(c["label"], (job or {}).get("company", ""), c["options"])
                picks[c["n"]] = earlier["answer"] if earlier else ""
        open_ones = [c for c in choices if not picks[c["n"]] and (c["kind"] in ("number", "text") or c["options"])]
        why = ""
        if open_ones:
            cv_text = self._cv.text()
            if not cv_text.strip():
                why = "Your master CV could not be read, so nothing could be chosen from it."
            else:
                try:
                    picks.update(form_choices.decide(open_ones, cv_text, mine, job))
                except Exception as e:  # noqa: BLE001 - said to the person as the reason; the rest of the form is still filled in
                    why = f"The choice could not be made: {trouble.said(e)}"
        for c in choices:
            pick = picks.get(c["n"], "")
            if not pick:
                left.append({"label": c["label"], "why": form_choices.NO_MENU if c["kind"] == "menu" and not c["options"]
                             else (why or (form_fill.UNKNOWN if c["kind"] == "text" else form_choices.NOT_SETTLED))})
            elif c["kind"] == "text" and c.get("most") and len(pick) > c["most"]:
                left.append({"label": c["label"], "why": form_fill.TOO_LONG.format(most=c["most"], size=len(pick))})
            elif c["kind"] in ("select", "number", "text"):
                to_fill.append({"n": c["n"], "label": c["label"], "value": pick, "kind": "choice", "check": form_choices.CHECK})
            elif c["kind"] == "radio":
                try:
                    done = form_fill.choose_answer(chrome.run(form_fill.choose_script("radio", c["n"], c["options"].index(pick), url)))
                except chrome.ChromeError:
                    self.unsure.append({"label": c["label"], "why": self.UNSURE.format(pick=pick)})     # #82: in the report
                    raise
                (chosen if done["ok"] else left).append({"label": c["label"], "value": pick, "kind": "choice", "check": form_choices.CHECK}
                                                        if done["ok"] else {"label": c["label"], "why": "The page did not take the choice. Choose it yourself."})
            else:
                options = self._menu(c["n"], c.get("search", ""), pick)
                same = [k for k, o in enumerate(options) if o == pick]
                try:
                    done = form_fill.choose_answer(chrome.run(form_fill.choose_script("pick", c["n"], same[0], url))) if same else {"ok": False}
                except chrome.ChromeError:
                    if same:
                        self.unsure.append({"label": c["label"], "why": self.UNSURE.format(pick=pick)})  # #82: in the report
                    self._close(c)                   # never left open on the page when Chrome stops answering
                    raise
                if not done["ok"]:
                    self._close(c)
                (chosen if done["ok"] else left).append({"label": c["label"], "value": pick, "kind": "choice", "check": form_choices.CHECK}
                                                        if done["ok"] else {"label": c["label"], "why": "The page did not take the choice. Choose it yourself."})
        return to_fill, chosen, left

    def _close(self, c: dict[str, Any]) -> None:
        try:
            chrome.run(form_fill.choose_script("close", c["n"], bool(c.get("search")), self._url))
        except chrome.ChromeError:
            pass                                     # Chrome is gone: there is nothing left to close

    def _menu(self, n: int, typed: str = "", wanted: str = "") -> list[str]:
        """Open a menu the page draws itself and read its entries (they are numbered on the page for the pick that follows).
        `wanted` is the entry to pick, when it is known."""
        chrome.run(form_fill.choose_script("open", n, typed, self._url))
        options = self._entries(n, (0.35, 0.7, 1.2), wanted)
        if not options:                     # some lists open on the arrow-down key, not on a press
            chrome.run(form_fill.choose_script("key", n, "", self._url))
            options = self._entries(n, (0.4, 1.0), wanted)
        return options

    def _entries(self, n: int, waits: tuple[float, ...], wanted: str) -> list[str]:
        """The entries of an open menu, read after each wait until the page has drawn them: until `wanted` is there, else
        until two readings agree. A page that draws its list again late showed the old entries at the first reading, and
        the pick failed. After the last wait: the entries read last, [] when there were none."""
        last: list[str] = []
        for wait in waits:
            chrome.pause(wait)
            options = form_fill.choose_answer(chrome.run(form_fill.choose_script("options", n, "", self._url)))["options"]
            if options and (wanted in options if wanted else options == last):
                return options
            last = options or last
        return last


class FormFiles:
    """The file fields of one form, given the CV and the letter of its job."""

    def __init__(self, page: dict[str, Any], job) -> None:
        self._page, self._job = page, job
        self.attached: list[dict[str, Any]] = []   # what the form took so far, also when a later step fails
        self.left: list[dict[str, Any]] = []       # what was not attached so far, with the reason

    MOVED = "The tab changed while I was attaching your files. Go back to the form, look what it holds, and ask me again."

    def attach(self, wanted: list[dict[str, Any]]) -> tuple[list[dict], list[dict], str]:
        """Give the form's file fields the CV and the letter of this job. Returns (attached, left, why it stopped part
        way: the tab moved or Chrome failed, '' when it did not).
        Only a field that holds no file is given one; the field for further documents gets the letter when the
        form has no place of its own for it. Nothing is sent: the page holds the file until you press its button."""
        page, job = self._page, self._job
        filled, left = self.attached, self.left
        docs = self.docs() if job else {"cv": [], "letter": []}
        letter_placed = any(form_fill.classify(f)[0] == "letter" for f in page["fields"]) or any(i["kind"] == "letter" for i in wanted)
        for item in wanted:
            kind, check = item["kind"], form_fill.FILE_CHECK
            if not job:
                left.append({"label": item["label"], "why": form_fill.FILE_NO_JOB})
                continue
            if kind == "other":
                if letter_placed:
                    left.append({"label": item["label"], "why": form_fill.FILE_OTHER})
                    continue
                kind, letter_placed = "letter", True
            paths = docs[kind]
            if kind == "cv" and not paths:              # no CV adapted to this job: your own one, and said so
                master = agent1_cv.find_cv()
                paths, check = ([master] if master else []), form_fill.FILE_MASTER
            if not paths:
                left.append({"label": item["label"], "why": form_fill.FILE_NO_CV if kind == "cv" else form_fill.FILE_NO_LETTER})
                continue
            path = next((p for p in paths if form_fill.takes(item["accept"], p.name)), None)
            if path is None:
                left.append({"label": item["label"], "why": form_fill.FILE_FORMAT.format(accept=item["accept"], name=paths[0].name)})
                continue
            try:
                content = path.read_bytes() if path.stat().st_size <= form_fill.MAX_FILE else None
            except OSError:
                left.append({"label": item["label"], "why": form_fill.FILE_NO_CV if kind == "cv" else form_fill.FILE_NO_LETTER})
                continue
            if content is None:
                left.append({"label": item["label"], "why": form_fill.FILE_BIG.format(name=path.name)})
                continue
            key = "__jobhelper_" + secrets.token_hex(8)
            try:
                if not self._carry(key, content, page["url"]):
                    return filled, left, self.MOVED     # the tab changed: nothing more goes to any page
                got = form_fill.attach_answer(chrome.run(form_fill.attach_script(item["n"], key, path.name, page["url"])))
            except (chrome.ChromeError, ValueError) as e:
                return filled, left, trouble.said(e)    # the files attached before it are still reported
            if got["moved"]:
                return filled, left, self.MOVED
            if got["ok"] and got["size"] == len(content):
                filled.append({"label": item["label"], "value": path.name, "kind": "file", "check": check})
            else:
                left.append({"label": item["label"], "why": form_fill.FILE_REFUSED})
        return filled, left, ""

    @staticmethod
    def _carry(key: str, content: bytes, url: str) -> bool:
        """Send a file to the form's page in pieces. False when the tab in front stopped being that page: then no
        piece goes to another site. shortcut: the form, now in a tab behind, keeps the pieces sent so far until it is
        reloaded (a script reaches only the tab in front); the guide says to reload it."""
        for piece in form_fill.put_scripts(key, content, url):
            if str(chrome.run(piece)).strip().strip('"') == "moved":
                return False
        return True

    def docs(self) -> dict[str, list]:
        """The files of the job that can go into a form: its CV and its letter, the PDF before the Word file."""
        j = self._job
        out: dict[str, list] = {"cv": [], "letter": []}
        for what, base, name in (("cv", config.TAILORED_CV_DIR, j.get("tailored_cv_file", "")), ("letter", config.LETTERS_DIR, j.get("cover_letter_file", ""))):
            name = str(name or "")
            if not name or os.path.basename(name) != name:
                continue
            docx = (base / name).with_suffix(".docx")
            tried = [docx.with_suffix(".pdf"), docx] + ([config.COVER_LETTERS_DIR / name] if what == "letter" else [])
            out[what] = [path for path in dict.fromkeys(tried) if path.is_file()]
        return out
