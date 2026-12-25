import pytest

from jobhelper import agent2_search, config, form_choices, insights, job_sources, scrapers_intl, scrapers_page, store


def test_new_job_defaults():
    j = store.new_job(id="x-1", title="Dev", company="Acme")
    assert j["id"] == "x-1"
    assert j["status"] == "found"
    assert j["match_score"] is None
    assert j["date_found"]  # today, defaulted
    # every column key Agent 4 expects is present
    for key in ("location", "url", "salary", "description", "cover_letter_file", "notes"):
        assert key in j


def test_upsert_dedupes_by_id():
    jobs = [store.new_job(id="a", title="A")]
    added, skipped = store.upsert(jobs, [store.new_job(id="a", title="A dup"),
                                         store.new_job(id="b", title="B")])
    assert added == 1
    assert skipped == 1
    assert {j["id"] for j in jobs} == {"a", "b"}


def test_find():
    jobs = [store.new_job(id="a"), store.new_job(id="b")]
    assert store.find(jobs, "b")["id"] == "b"
    assert store.find(jobs, "zzz") is None


def test_slugify():
    assert store.slugify("Acme s.r.o.") == "Acme-sro"
    assert store.slugify("Python Developer (Senior)") == "Python-Developer-Senior"
    assert store.slugify("") == "job"


def test_save_and_load_roundtrip(isolate_data):
    jobs = [store.new_job(id="a", title="Ž vývojář")]  # unicode survives
    store.save_jobs(jobs)
    loaded = store.load_jobs()
    assert loaded[0]["title"] == "Ž vývojář"


def test_statuses_contains_lifecycle():
    for s in ("found", "letter_ready", "waiting", "interview", "offer", "rejected"):
        assert s in store.STATUSES
    assert store.LEAD_STATUSES == {"found", "letter_ready"}
    assert "waiting" in store.APPLICATION_STATUSES


# ── the board a posting came from: every part gives the same answer ─────────
BOARDS = [("linkedin", "linkedin"), ("linkedin/x", "linkedin"), ("jobs.cz", "jobs.cz"), ("careers/Fabrikam", "careers"),
          ("careers/Fabrikam/Brno", "careers"), ("We Work Remotely", "We Work Remotely"), ("manual", "manual"), ("email", "email"),
          ("", ""), (None, "")]


@pytest.mark.parametrize("source, board", BOARDS)
def test_the_board_is_the_first_part_of_the_source(source, board):
    assert store.board_of({"source": source}) == board and store.board_of({}) == ""


@pytest.mark.parametrize("source, board", BOARDS)
def test_insights_group_applications_by_their_board(source, board):
    job = store.new_job(id="a", title="Dev", company="Acme", status="waiting")
    job["source"] = source
    shown = {"manual": "your own applications", "email": "found through emails", "": "unknown"}.get(board, board)
    assert [row["name"] for row in insights.what_works([job], [])["by_source"]] == [shown]


@pytest.mark.parametrize("source, board", BOARDS)
def test_a_posting_is_read_again_from_its_board(monkeypatch, source, board):
    monkeypatch.setattr(scrapers_intl, "read_posting", lambda job: ("linkedin's reader", False, ""))
    monkeypatch.setattr(scrapers_page, "posting_text", lambda url: "the page's own copy")
    read = agent2_search.real_refetch_description({"url": "https://fabrikam.example/jobs/7", "source": source})
    assert read == ("linkedin's reader" if board == "linkedin" else "the page's own copy")


@pytest.mark.parametrize("source, board", BOARDS)
def test_the_filtered_out_rows_of_a_board_that_was_down_stay(isolate_data, source, board):
    config.ensure_dirs()
    rows = [{"url": "row", "source": source}, {"url": "posting", "source": "", "job": {"id": "p", "source": source}},
            {"url": "row first", "source": source or "other", "job": {"id": "r", "source": "other"}}]
    agent2_search.save_dropped(rows)
    kept = [row["url"] for row in agent2_search._with_earlier([], [job_sources.Unread(board or "unknown")], [])]
    assert kept == (["row", "posting", "row first"] if board else [])


@pytest.mark.parametrize("source, board", BOARDS)
def test_a_form_is_told_the_board_the_posting_was_found_on(isolate_data, source, board):
    said = form_choices.facts_block("Jane Doe", {}, {"source": source})
    assert f"- Found the posting on: {board or config.NOT_STATED}" in said.split("\n")


def test_a_form_without_a_job_or_with_a_blank_source_names_no_board(isolate_data):
    for job in (None, {}, {"source": " / Fabrikam"}):
        assert f"- Found the posting on: {config.NOT_STATED}" in form_choices.facts_block("Jane Doe", {}, job).split("\n")


@pytest.mark.parametrize("source, chosen", [("linkedin", "LinkedIn"), ("linkedin/x", "LinkedIn"), ("careers/Fabrikam", "Careers page"),
                                            ("jobs.cz", "Jobs.cz"), ("manual", ""), ("", ""), (None, "")])
def test_how_did_you_hear_about_us_is_settled_by_the_board(source, chosen):
    choice = {"label": "How did you hear about us?", "options": ["LinkedIn", "Careers page", "Jobs.cz", "Fabrikam staff"]}
    assert form_choices.settle(choice, {}, {"source": source}) == chosen


def test_the_company_in_a_source_is_not_how_you_heard_about_the_job():
    choice = {"label": "How did you hear about us?", "options": ["LinkedIn", "Jobs.cz", "Fabrikam staff"]}   # no careers entry
    assert form_choices.settle(choice, {}, {"source": "careers/Fabrikam"}) == ""
