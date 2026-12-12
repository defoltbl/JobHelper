"""Agent 3: the limit wait has an end, a CV that could not be written says why, and the CV goes into the prompt as data.
Claude is faked: no subscription use, no network."""
import pytest

from jobhelper import agent3_letters, llm, store

TEXT = "We build planning tools in Python and SQL for small shops. " * 10
CV = "Alex Novak\nJunior Developer\nalex@example.com\nSkills: Python, SQL"


def _job(job_id="jobscz-1"):
    return store.new_job(id=job_id, title="Python Developer", company="Acme", location="Praha", description=TEXT)


def _always_limit(calls):
    """A step that Claude refuses every time; stops a test that would loop for ever (the old, unbounded wait)."""
    def refuse(*a, **k):
        calls.append(1)
        if len(calls) > 50:
            pytest.fail("the step was asked again and again: the wait has no end")
        raise llm.LimitReached("Claude's 5-hour limit is used up.")
    return refuse


@pytest.mark.parametrize("step", ["scoring", "writing"])
def test_a_limit_that_stays_after_the_waits_ends_the_run(isolate_data, monkeypatch, step):
    """The usage state still says blocked when on_limit returns: the step must not ask and wait for ever."""
    calls, waits = [], []
    if step == "scoring":
        monkeypatch.setattr(llm, "ask_json", _always_limit(calls))
    else:
        monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"match_score": 85, "match_reason": "fit"})
        monkeypatch.setattr(llm, "ask", _always_limit(calls))
    jobs = [_job()]
    with pytest.raises(llm.LimitReached):
        agent3_letters.process(jobs, {"summary": "x"}, threshold=60, on_limit=waits.append)
    assert len(waits) == llm.LimitWait.MOST_WAITS
    assert len(calls) == llm.LimitWait.MOST_WAITS + 1
    if step == "writing":
        assert jobs[0].get("doc_attempts", 0) == 0, "the limit is no fault of the job: it keeps its try"


def _cv_fails(monkeypatch):
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"match_score": 85, "match_reason": "fit"})
    monkeypatch.setattr(agent3_letters, "_make_tailored_cv",
                        lambda *a: (_ for _ in ()).throw(RuntimeError("Word could not open the master CV")))


def test_a_cv_that_could_not_be_written_in_a_search_says_why(isolate_data, monkeypatch):
    """The search printed the CV's failure and left the job with a letter and no reason for the missing CV."""
    _cv_fails(monkeypatch)
    monkeypatch.setattr(agent3_letters, "_make_letter", lambda *a: "acme-letter.md")
    jobs = [_job()]
    stats = agent3_letters.process(jobs, {}, threshold=60, cv_text=CV)
    assert stats["letters"] == 1 and stats["tailored_cvs"] == 0
    assert jobs[0]["status"] == "letter_ready" and not jobs[0]["tailored_cv_file"]
    assert jobs[0]["hold"] == "The CV could not be written: Word could not open the master CV. Write it again from this window."


def test_a_failed_letter_keeps_the_reason_of_the_failed_cv(isolate_data, monkeypatch):
    """A failed letter wrote its note over the CV's: the window said nothing about the CV."""
    _cv_fails(monkeypatch)
    monkeypatch.setattr(agent3_letters, "_make_letter",
                        lambda *a: (_ for _ in ()).throw(RuntimeError("LibreOffice could not open the template")))
    jobs = [_job()]
    agent3_letters.process(jobs, {}, threshold=60, cv_text=CV)
    assert jobs[0]["hold"] == ("The CV could not be written: Word could not open the master CV. The letter could not be "
                               "written: LibreOffice could not open the template. Write them again from this window.")


def test_one_jobs_documents_keep_both_reasons_too(isolate_data, monkeypatch):
    _cv_fails(monkeypatch)
    monkeypatch.setattr(agent3_letters, "_make_letter", lambda *a: "")
    job = {**_job(), "hold": "an old reason from the run before"}
    done = agent3_letters.generate_for(job, cv_text=CV, cv_path=None)
    assert done == {"letter": False, "cv": False}
    assert job["hold"] == ("The CV could not be written: Word could not open the master CV. The letter could not be "
                           f"written: {agent3_letters.EMPTY_ANSWER}. Write them again from this window.")



def test_a_second_pass_that_writes_both_documents_clears_the_first_pass_reason(isolate_data, monkeypatch):
    """status.py retailor: pass 1 failed the CV and left its reason; pass 2 wrote both, and the old reason stayed."""
    _cv_fails(monkeypatch)
    monkeypatch.setattr(agent3_letters, "_make_letter", lambda *a: "acme-letter.md")
    job = _job()
    agent3_letters.generate_for(job, cv_text=CV, cv_path=None)
    assert job["hold"].startswith("The CV could not be written")
    monkeypatch.setattr(agent3_letters, "_make_tailored_cv", lambda *a: "acme-cv.docx")
    done = agent3_letters.generate_for(job, cv_text=CV, cv_path=None)
    assert done == {"letter": False, "cv": True}
    assert job.get("hold", "") == ""


@pytest.mark.parametrize("files, hold, shown", [
    ({}, agent3_letters.NO_COMPANY, agent3_letters.NO_COMPANY),                    # no letter: every reason shows
    ({}, "The CV could not be written: x.", "The CV could not be written: x."),
    ({"cover_letter_file": "L.docx"}, agent3_letters.NO_COMPANY, ""),              # "nothing was written" is past
    ({"cover_letter_file": "L.docx"}, agent3_letters.NO_TEXT, ""),
    ({"cover_letter_file": "L.docx"}, "The CV could not be written: x.", "The CV could not be written: x."),
    ({"cover_letter_file": "L.docx", "tailored_cv_file": "CV.docx"}, "The CV could not be written: x.", ""),
    ({}, "", ""),
])
def test_the_window_shows_a_hold_line_only_while_it_is_true(files, hold, shown):
    assert agent3_letters.shown_hold({**_job(), **files, "hold": hold}) == shown


def test_the_cv_goes_into_the_profile_prompt_as_data(isolate_data, monkeypatch):
    asked = []
    monkeypatch.setattr(llm, "ask", lambda prompt, system="", **k: asked.append((prompt, system)) or "Python developer.")
    agent3_letters._make_tailored_cv(_job(), CV, None, agent3_letters.posting_fields(_job(), "", 4000))
    prompt, system = asked[0]
    assert "<cv>" in system and llm.PERSON_RULE in system
    assert "<cv>\n" + CV + "\n</cv>" in prompt and "---" not in prompt
