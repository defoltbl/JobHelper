"""#149, D3: the one model check of a letter the app wrote, through the real service paths – writing one job's documents,
a search, a rewrite and a save. Claude is faked by its tag: no subscription use, no network."""
import pytest

import shutil

from jobhelper import agent3_letters, api_core, cover_letter, config, letter_facts, llm, store, ui_api
from tests.test_list_tools import CV, PARAS, TEMPLATE, _lead_with_docs

Facts = letter_facts.LetterFacts
LETTER = ("I am applying for the Python role at Acme. At Globex I built the stock report by caching every query, "
          "which let the shop managers plan a week ahead. I would like to bring this care to your team.")


class FakeClaude:
    """Answers each call by its tag and keeps the tags, so a test sees exactly which calls were made."""

    def __init__(self, check=None, other=None) -> None:
        self.tags: list[str] = []
        self.check = check if check is not None else {"items": []}
        self.other = other

    def __call__(self, prompt, system=None, model=None, tag="general"):
        self.tags.append(tag)
        answer = self.check if tag == "letter_facts" else self.other
        if isinstance(answer, BaseException):
            raise answer
        return answer(prompt) if callable(answer) else answer


def _letter_maker(made: list[str]):
    """_make_letter without Word: a plain letter file, named anew each time it is written."""
    def make(job, cv_text, cv_path, fields):
        made.append(job["id"])
        name = f"Letter_{job['id']}_{len(made)}.md"
        (config.LETTERS_DIR / name).write_text(LETTER, encoding="utf-8")
        return name
    return make


@pytest.fixture
def writing(isolate_data, monkeypatch):
    config.ensure_dirs()
    made: list[str] = []
    monkeypatch.setattr(agent3_letters, "_make_letter", _letter_maker(made))
    monkeypatch.setattr(agent3_letters, "_make_tailored_cv", lambda *a: "")
    return made


def _job():
    return store.new_job(id="acme-1", title="Python Developer", company="Acme", description="Python and SQL. " * 20)


ITEMS = {"items": [{"quote": "by caching every query", "why": "The CV does not say how the report was built.", "kind": "method"},
                   {"quote": "which let the shop managers plan a week ahead", "why": "No source gives this result.", "kind": "effect"}]}


def test_writing_a_letter_makes_one_check_and_keeps_its_items_on_the_job(writing, monkeypatch):
    claude = FakeClaude(check=ITEMS)
    monkeypatch.setattr(llm, "ask_json", claude)
    job = _job()
    assert agent3_letters.generate_for(job, cv_text=CV)["letter"] is True
    assert claude.tags == ["letter_facts"], "exactly one call more than the letter's own"
    assert job[Facts.KEY] == {"ok": True, "items": [{**item} for item in ITEMS["items"]]}
    lines = Facts.lines(job)
    assert lines[0] == Facts.FOUND and "“by caching every query” – The CV does not say how the report was built." in lines


def test_a_check_that_fails_keeps_the_letter_with_the_could_not_compare_state(writing, monkeypatch):
    monkeypatch.setattr(llm, "ask_json", FakeClaude(check=llm.Refused("I can't help with that.")))
    job = _job()
    assert agent3_letters.generate_for(job, cv_text=CV)["letter"] is True
    assert job["cover_letter_file"] and job[Facts.KEY] == Facts.NOT_RUN
    assert Facts.lines(job) == [Facts.FAILED]


def test_an_answer_quoting_words_the_letter_does_not_hold_keeps_nothing_of_them(writing, monkeypatch):
    invented = {"items": [{"quote": "led a team of nine", "why": "x", "kind": "effect"},
                          {"quote": "by caching every query", "why": "x", "kind": "made-up kind"}]}
    monkeypatch.setattr(llm, "ask_json", FakeClaude(check=invented))
    job = _job()
    agent3_letters.generate_for(job, cv_text=CV)
    assert job[Facts.KEY] == {"ok": True, "items": []} and Facts.lines(job) == []


def test_a_stop_in_the_check_of_one_jobs_letter_keeps_the_letter_and_the_state(writing, monkeypatch):
    """Write documents keeps only a job that comes back: a stop raised here would lose the letter it paid for."""
    monkeypatch.setattr(llm, "ask_json", FakeClaude(check=llm.LimitReached("Claude's 5-hour limit is used up.")))
    job = _job()
    assert agent3_letters.generate_for(job, cv_text=CV) == {"letter": True, "cv": False}
    assert job[Facts.KEY] == Facts.NOT_RUN and job["status"] == "letter_ready"


def test_a_stop_in_the_check_of_a_search_keeps_the_letter_uses_the_try_and_never_writes_it_again(writing, monkeypatch):
    claude = FakeClaude(check=llm.LimitReached("Claude's 5-hour limit is used up."),
                        other={"match_score": 85, "match_reason": "fit"})
    monkeypatch.setattr(llm, "ask_json", claude)
    jobs = [_job()]
    with pytest.raises(llm.LimitReached):
        agent3_letters.process(jobs, {"summary": "x"}, threshold=60, cv_text=CV)
    job = jobs[0]
    assert job["cover_letter_file"] and job[Facts.KEY] == Facts.NOT_RUN
    assert job["doc_attempts"] == 1, "the letter was written: the try is used, not given back"
    claude.check = ITEMS
    agent3_letters.process(jobs, {"summary": "x"}, threshold=60, cv_text=CV)
    assert writing == ["acme-1"], "the next run does not write the letter again"


def test_writing_the_letter_again_replaces_the_items_and_no_cv_means_no_check(writing, monkeypatch):
    claude = FakeClaude(check=ITEMS)
    monkeypatch.setattr(llm, "ask_json", claude)
    job = _job()
    agent3_letters.generate_for(job, cv_text=CV)
    claude.check = {"items": []}
    agent3_letters.generate_for(job, cv_text=CV, rewrite_letter=True)
    assert writing == ["acme-1", "acme-1"] and job[Facts.KEY] == {"ok": True, "items": []}
    claude.check = ITEMS
    agent3_letters.generate_for(job, cv_text="", rewrite_letter=True)
    assert len(claude.tags) == 2 and Facts.KEY not in job, "without a CV there is nothing to compare with"


# ── the letter window: a rewrite checks once, a save never ──
needs_template = pytest.mark.skipif(not TEMPLATE.exists(), reason="letter template not present")
REWRITTEN = "I made a small booking service with Kotlin and PostgreSQL on Azure, using small typed modules and tests for each endpoint."
EDITOR_ITEMS = {"items": [{"quote": "using small typed modules", "why": "The CV does not say how it was built.", "kind": "method"},
                          {"quote": "tests for each endpoint", "why": "The CV does not name these tests.", "kind": "method"}]}


@pytest.fixture
def api(isolate_data, monkeypatch):
    """The app's back end with the example letter template and an invented CV (as in test_list_tools)."""
    config.ensure_dirs()
    shutil.copy2(TEMPLATE, config.LETTER_TEMPLATE)
    monkeypatch.setattr(api_core.CvSource, "text", lambda self: CV)
    return ui_api.Api()


@needs_template
def test_a_rewrite_is_checked_once_and_save_keeps_only_the_items_still_in_the_letter(api, monkeypatch):
    store.save_jobs([_lead_with_docs()])
    claude = FakeClaude(check=EDITOR_ITEMS, other={"paragraph": REWRITTEN})
    monkeypatch.setattr(llm, "ask_json", claude)
    result = api.rewrite_paragraph("lead", PARAS, 1)
    assert result["ok"] and claude.tags.count("letter_facts") == 1
    assert result["facts"][0] == Facts.FOUND and len(result["facts"]) == 3
    assert Facts.KEY not in store.find(store.load_jobs(), "lead"), "nothing is saved at rewrite time"
    edited = list(PARAS)
    edited[1] = REWRITTEN.replace(", using small typed modules", "")          # your own change after the rewrite
    calls = len(claude.tags)
    saved = api.save_letter("lead", edited)
    assert saved["ok"] and len(claude.tags) == calls, "a save never asks Claude"
    kept = store.find(store.load_jobs(), "lead")[Facts.KEY]
    assert [i["quote"] for i in kept["items"]] == ["tests for each endpoint"]
    assert saved["facts"] == Facts.lines(store.find(store.load_jobs(), "lead")) and len(saved["facts"]) == 2


@needs_template
def test_a_rewrite_asks_claude_as_often_as_the_window_says(api, monkeypatch):
    store.save_jobs([_lead_with_docs()])
    asked = []
    for tries in ([REWRITTEN], ["Alex made a small booking service.", REWRITTEN]):       # the second: sent back once, not in the first person
        replies = iter(tries)
        claude = FakeClaude(other=lambda prompt, replies=replies: {"paragraph": next(replies)})
        monkeypatch.setattr(llm, "ask_json", claude)
        assert api.rewrite_paragraph("lead", PARAS, 1)["paragraph"] == REWRITTEN
        asked.append(len(claude.tags))
    assert asked == [2, 3] and cover_letter.REWRITE_CALLS == "two or three"
    claude = FakeClaude(other={"paragraph": "Alex made a small booking service."})       # refused every time: no third try
    monkeypatch.setattr(llm, "ask_json", claude)
    assert api.rewrite_paragraph("lead", PARAS, 1)["ok"] is False
    assert len(claude.tags) == 2 and "letter_facts" not in claude.tags, "nothing to check, so 3 calls stay the most"


@needs_template
def test_a_hand_edit_makes_no_call_and_only_drops_items(api, monkeypatch):
    job = _lead_with_docs()
    words = PARAS[2].split(".")[0]                                 # a span of the saved letter
    job[Facts.KEY] = {"ok": True, "items": [{"quote": words, "why": "x", "kind": "method"}]}
    store.save_jobs([job])
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: pytest.fail("a hand edit asked Claude"))
    assert api.save_letter("lead", PARAS)["facts"][1].startswith("“" + words)
    edited = ["I build small Python services with clear tests and short reviews. " * 3] * 5
    assert api.save_letter("lead", edited)["facts"] == []
    assert store.find(store.load_jobs(), "lead")[Facts.KEY] == {"ok": True, "items": []}


@needs_template
def test_a_rewrite_in_an_editor_closed_unsaved_is_not_kept_by_a_later_save(api, monkeypatch):
    job = _lead_with_docs()
    job[Facts.KEY] = {"ok": False, "items": []}
    store.save_jobs([job])
    monkeypatch.setattr(llm, "ask_json", FakeClaude(check=EDITOR_ITEMS, other={"paragraph": REWRITTEN}))
    assert api.rewrite_paragraph("lead", PARAS, 1)["ok"]
    assert api.letter_for_edit("lead")["ok"]                         # opened again: the rewrite was never saved
    assert api.save_letter("lead", PARAS)["facts"] == [Facts.FAILED]
    assert cover_letter.read_letter(config.LETTERS_DIR / "Letter_lead.docx")["paragraphs"] == PARAS


@needs_template
def test_a_hint_item_counts_only_inside_the_rewritten_paragraph(api, monkeypatch):
    """The wish was for the rewritten paragraph: another paragraph may still say what it asks to leave out."""
    store.save_jobs([_lead_with_docs()])
    prompts: list[str] = []
    answer = {"items": [{"quote": "the work on data pipelines", "why": "x", "kind": "hint"},
                        {"quote": "tests for each endpoint", "why": "The wish asks not to say how you test.", "kind": "hint"},
                        {"quote": "the work on data pipelines matches", "why": "No source says it.", "kind": "method"}]}
    monkeypatch.setattr(llm, "ask_json", FakeClaude(check=lambda prompt: prompts.append(prompt) or answer, other={"paragraph": REWRITTEN}))
    result = api.rewrite_paragraph("lead", PARAS, 1, "Do not say how I test my code.")
    assert result["ok"], result
    assert [line.split("”")[0] for line in result["facts"][1:]] == [
        "“tests for each endpoint", "“the work on data pipelines matches"]
    assert "the one they had rewritten" in prompts[0] and REWRITTEN in prompts[0]
    assert "The person's wish for this letter" not in prompts[0]


def test_your_own_letter_imported_after_the_apps_letter_was_shelved_shows_no_lines(writing, monkeypatch, tmp_path):
    from tests.test_letters import _letter
    from jobhelper import letters
    monkeypatch.setattr(llm, "ask_json", FakeClaude(check=ITEMS))
    job = _job()
    agent3_letters.generate_for(job, cv_text=CV)
    assert Facts.lines(job)[0] == Facts.FOUND
    job["cover_letter_file"] = ""                                   # the app's letter is shelved
    _letter(tmp_path, "AlexNovak_CoverLetter_Acme.docx", days_old=0)
    letters.import_letters([job], tmp_path)
    assert job["own_letter"] is True and job[Facts.KEY]["items"], "the old check is still saved"
    assert Facts.lines(job) == [], "the check was of the app's letter, not of yours"


@pytest.mark.parametrize("quote, kept", [
    ("cumented the outcomes", False),               # starts inside a word
    ("I documented the outc", False),               # ends inside a word
    ("I documented the", True),                     # the very start of the letter
    ("the outcomes daily.", True),                  # the very end, with its full stop
    ("outcomes daily", True),
])
def test_a_quote_matches_only_whole_words_of_the_letter(quote, kept):
    letter = "I documented the outcomes daily."
    got = letter_facts.LetterFactCheck("cv").read({"items": [{"quote": quote, "why": "x", "kind": "method"}]}, letter)
    assert [i["quote"] for i in got] == ([quote] if kept else [])


def test_a_quote_shorter_than_the_least_is_dropped():
    least = letter_facts.LetterFactCheck.LEAST_QUOTE
    letter = "We cut costs and won a prize for it."
    read = letter_facts.LetterFactCheck("cv").read
    assert read({"items": [{"quote": "cut", "why": "x", "kind": "effect"}]}, letter) == []
    assert len("won a prize") >= least and read({"items": [{"quote": "won a prize", "why": "x", "kind": "effect"}]}, letter)


def test_every_kind_is_explained_in_the_instructions():
    for kind in letter_facts.KINDS:
        assert f'"{kind}" –' in letter_facts.LetterFactCheck.SYSTEM


@pytest.mark.parametrize("rule", [
    "the person's own notes about their work",                      # the notes back a detail beside the CV
    "the notes are as true as the CV",
    "a result the CV states, said alone without the how",
    "words of degree about backed work",
    "without the how: raise no hint item for that result",
])
def test_the_instructions_keep_what_is_not_unbacked(rule):
    assert rule in " ".join(letter_facts.LetterFactCheck.SYSTEM.split())


@pytest.mark.parametrize("where", ["one job", "a search"])
def test_a_paid_key_in_the_check_keeps_the_letter_and_the_not_run_state(writing, monkeypatch, where):
    claude = FakeClaude(check=llm.PaidApiRefused("A paid key is set."), other={"match_score": 85, "match_reason": "fit"})
    monkeypatch.setattr(llm, "ask_json", claude)
    jobs = [_job()]
    if where == "one job":
        assert agent3_letters.generate_for(jobs[0], cv_text=CV)["letter"] is True
    else:
        with pytest.raises(llm.PaidApiRefused):
            agent3_letters.process(jobs, {"summary": "x"}, threshold=60, cv_text=CV)
        assert jobs[0]["doc_attempts"] == 1
    assert jobs[0]["cover_letter_file"] and jobs[0][Facts.KEY] == Facts.NOT_RUN and jobs[0]["status"] == "letter_ready"
