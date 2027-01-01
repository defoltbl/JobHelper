"""Where postings come from: JobSource and its kinds (jobhelper/job_sources.py)."""
import pytest

from jobhelper import config, job_sources, scrapers_ats
from tests.conftest import at_once


def test_each_setting_asks_its_own_sources_in_order(monkeypatch):
    monkeypatch.setattr(scrapers_ats, "load_companies", lambda: [{"name": "Acme", "ats": "greenhouse", "token": "acme"}])
    monkeypatch.setattr(config, "has_jooble", lambda: False)
    monkeypatch.setattr(config, "adzuna_available", lambda: False)
    names = lambda setting: [s.name for s in job_sources.sources_for(setting)]       # noqa: E731
    assert names("czech") == ["jobs.cz", "prace.cz", "linkedin", "careers"]
    assert names("remote") == ["remoteok", "weworkremotely"] and names("careers") == ["careers"] and names("jooble") == []
    assert names("all") == ["jobs.cz", "prace.cz", "linkedin", "remoteok", "weworkremotely", "careers"]
    monkeypatch.setattr(scrapers_ats, "load_companies", lambda: [])
    assert "careers" not in names("czech")                                            # no company list: not asked
    monkeypatch.setattr(config, "has_jooble", lambda: True)
    assert names("jooble") == ["jooble"]


def test_every_source_has_the_same_interface():
    for source in job_sources.all_sources(max_age_days=7):
        assert isinstance(source, job_sources.JobSource) and source.name and job_sources.SourceChoice.known(source.kind)
        assert callable(source.find) and callable(source.reset) and isinstance(source.available(), bool)
    with pytest.raises(TypeError):
        job_sources.JobSource("abstract", "boards")                                   # the interface itself finds nothing


def test_a_board_hands_the_search_to_its_function_and_linkedin_keeps_its_age_limit(monkeypatch):
    asked = []
    board = job_sources.Board("x", lambda q, where, n: asked.append((q, where, n)) or [{"id": "1"}])
    assert board.find("dev", "Prague", 5) == [{"id": "1"}] and asked == [("dev", "Prague", 5)]
    assert board.available() and job_sources.Board("y", lambda q, w, n: [], needs=lambda: []).available() is False
    seen = {}
    monkeypatch.setattr(job_sources.scrapers_intl, "linkedin", lambda q, w, n, max_age_days=0: seen.update(age=max_age_days) or [])
    job_sources.LinkedInSource(max_age_days=7).find("dev", "Prague", 5)
    assert seen == {"age": 7}


class _Reply:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


def test_the_api_sources_turn_their_answers_into_job_records(monkeypatch):
    monkeypatch.setattr(job_sources.requests, "get", lambda url, params, timeout: _Reply({"results": [
        {"id": 7, "title": "<b>Dev</b>", "company": {"display_name": "Acme"}, "location": {"display_name": "Berlin"},
         "salary_min": 50000, "salary_max": 60000, "redirect_url": "https://example.com/7", "created": "2026-10-01T10:00:00Z"}]}))
    job = job_sources.AdzunaSource().find("dev", "Berlin", 5)[0]
    assert (job["id"], job["title"], job["company"], job["salary"], job["date_posted"]) == ("adzuna-7", "Dev", "Acme", "50 000 - 60 000", "2026-10-01")
    monkeypatch.setattr(job_sources.requests, "post", lambda url, json, timeout: _Reply({"jobs": [
        {"id": 1, "title": "QA", "company": "Beta", "location": "Prague", "source": "jobs.cz", "link": "https://example.com/1", "snippet": "Test."},
        {"id": 2, "title": "QA 2"}]}))
    found = job_sources.JoobleSource().find("qa", "Prague", 1)
    assert [j["id"] for j in found] == ["jooble-1"] and found[0]["source"] == "jooble/jobs.cz"


# ── which kinds of job source a search reads ────────────────────────────────
@pytest.mark.parametrize("opts, kinds", [
    ({"source": "czech"}, ("boards", "linkedin", "careers")),
    ({"source": "czech", "include_remote": True}, ("boards", "linkedin", "careers", "remote")),
    ({"source": "linkedin", "include_remote": True}, ("linkedin",)),          # "LinkedIn only" stays only that
    ({"source": "careers", "include_remote": True}, ("careers",)),
    ({"source": "all"}, ("boards", "linkedin", "careers", "remote", "adzuna", "jooble")),
    ({"sources": ["linkedin", "boards"]}, ("boards", "linkedin")),             # any combination, always in one order
    ({"sources": ["remote"], "source": "czech", "include_remote": False}, ("remote",)),   # the newer setting wins
    ({"sources": ["nonsense"]}, ("boards", "linkedin", "careers")),            # nothing known: the default
    ({}, ("boards", "linkedin", "careers"))])
def test_the_choice_reads_the_new_and_the_older_settings(opts, kinds):
    assert job_sources.SourceChoice.from_options(opts).kinds == kinds


def test_a_search_asks_every_source_of_the_kinds_picked(monkeypatch):
    monkeypatch.setattr(scrapers_ats, "load_companies", lambda: [{"name": "Acme"}])
    def names(choice, country="czechia"):
        return [s.name for s in job_sources.sources_for(choice, country=country)]
    choice = job_sources.SourceChoice
    assert names(choice(["linkedin", "boards"])) == ["jobs.cz", "prace.cz", "linkedin"]
    assert names(choice(["linkedin"])) == ["linkedin"] and names(choice(["careers"])) == ["careers"]
    assert names(choice(["remote"])) == ["remoteok", "weworkremotely"]
    assert names("czech") == ["jobs.cz", "prace.cz", "linkedin", "careers"] and names("linkedin") == ["linkedin"]   # the older values still work
    assert names(choice(["boards"]), "germany") == []                           # Czech boards are for Czechia only, and that is said
    assert job_sources.left_out(choice(["boards", "linkedin"]), "germany") == [(["jobs.cz", "prace.cz"], ("czechia",))]


def test_the_names_shown_and_offered():
    choice = job_sources.SourceChoice
    assert choice(["remote", "linkedin"]).names() == ["LinkedIn", "Remote boards"]
    assert [k["name"] for k in choice.offered()] == ["Czech boards", "LinkedIn", "Career sites", "Remote boards"]
    assert choice.known("boards") and choice.known("adzuna") and not choice.known("czech")


def test_the_search_the_weekly_run_the_options_and_the_window_use_one_choice(isolate_data):
    import json
    from pathlib import Path
    from jobhelper import ui_api, vault
    root = Path(__file__).resolve().parent.parent
    assert "settings.run(queries, job_sources.SourceChoice.from_options(o)" in (root / "jobhelper" / "bridge_runs.py").read_text(encoding="utf-8")
    assert "job_sources.SourceChoice.from_options(" in (root / "run.py").read_text(encoding="utf-8")
    assert "optsData.source_names" in (root / "ui_qt" / "NavPanel.qml").read_text(encoding="utf-8")
    assert "bridge.sourceKinds()" in (root / "ui_qt" / "OptionsDialog.qml").read_text(encoding="utf-8")
    config.ensure_dirs()
    vault.write_text(config.DATA_DIR / "ui_settings.json", json.dumps({"source": "czech", "include_remote": True}))
    o = ui_api.Api().options()
    assert o["sources"] == ["boards", "linkedin", "careers", "remote"] and o["source_names"] == ["Czech boards", "LinkedIn", "Career sites", "Remote boards"]
    vault.write_text(config.DATA_DIR / "ui_settings.json", json.dumps({"sources": ["linkedin", "boards"]}))
    assert ui_api.Api().options()["source_names"] == ["Czech boards", "LinkedIn"]
    check = ui_api.Api().check_options
    assert check({"sources": []})[1] == "Choose at least one job source."
    assert "not a job source" in check({"sources": ["somewhere"]})[1]
    clean, problem = check({"sources": ["remote", "boards"], "source_names": ["x"]})
    assert problem == "" and clean["sources"] == ["boards", "remote"] and "source_names" not in clean     # worked out when read, never saved


# ── pinned before the OOP rewrite (18 October 2026): every setting finds exactly the same sources ──
_CZ = ["jobs.cz", "prace.cz"]
_PINNED = [
    ("czech", "czechia", _CZ + ["linkedin", "careers"], []), ("czech", "germany", ["linkedin", "careers"], [(_CZ, ("czechia",))]),
    ("czech", "", _CZ + ["linkedin", "careers"], []), ("linkedin", "germany", ["linkedin"], []),
    ("remote", "czechia", ["remoteok", "weworkremotely"], []), ("careers", "", ["careers"], []),
    ("adzuna", "czechia", ["adzuna"], []), ("jooble", "germany", ["jooble"], []),
    ("all", "czechia", _CZ + ["linkedin", "remoteok", "weworkremotely", "careers", "jooble", "adzuna"], []),
    ("all", "germany", ["linkedin", "remoteok", "weworkremotely", "careers", "jooble", "adzuna"], [(_CZ, ("czechia",))]),
    (["boards"], "czechia", _CZ, []), (["boards"], "germany", [], [(_CZ, ("czechia",))]),
    (["boards", "remote"], "", _CZ + ["remoteok", "weworkremotely"], []),
    (["linkedin", "careers"], "czechia", ["linkedin", "careers"], []),
    (("choice", ["remote", "linkedin"]), "germany", ["linkedin", "remoteok", "weworkremotely"], []),
    (("options", {"source": "czech", "include_remote": True}), "germany",
     ["linkedin", "remoteok", "weworkremotely", "careers"], [(_CZ, ("czechia",))]),
]


@pytest.mark.parametrize("setting, country, names, left", _PINNED)
def test_every_setting_finds_the_same_sources_as_before(setting, country, names, left, monkeypatch):
    for cls in (job_sources.JobSource, job_sources.Board, job_sources.AdzunaSource, job_sources.JoobleSource):
        monkeypatch.setattr(cls, "available", lambda self: True)                     # every source set up
    if isinstance(setting, tuple):
        kind, value = setting
        setting = job_sources.SourceChoice(value) if kind == "choice" else job_sources.SourceChoice.from_options(value)
    assert [s.name for s in job_sources.sources_for(setting, country=country)] == names
    assert job_sources.left_out(setting, country) == left


def test_one_owner_decides_which_sources_a_setting_includes():
    """SourceChoice is the only place that knows the older words; a source knows just its own kind."""
    assert job_sources.SourceChoice.of("czech").kinds == ("boards", "linkedin", "careers")
    assert job_sources.SourceChoice.of(["remote", "boards"]).kinds == ("boards", "remote")
    assert job_sources.SourceChoice.of("no such word").kinds == ()
    choice = job_sources.SourceChoice(["linkedin"])
    assert job_sources.SourceChoice.of(choice) is choice
    assert job_sources.SourceChoice.from_command_line("linkedin", True).kinds == ("linkedin", "remote")
    assert not hasattr(job_sources, "_tags")
    assert {s.kind for s in job_sources.all_sources()} <= {k for k, _n in job_sources.SourceChoice.KINDS + job_sources.SourceChoice.EXTRA}



def test_a_jooble_error_never_shows_its_key(monkeypatch):
    """Audit before 1.2.0: the key is in the address's path, which the error cleaners keep, so a 4xx showed it."""
    import requests
    from jobhelper import config, job_sources
    monkeypatch.setattr(config, "JOOBLE_API_KEY", "fakekey-fakekey-fake")

    def refused(url, **kw):
        response = requests.Response()
        response.status_code, response.url = 403, url
        raise requests.HTTPError(f"403 Client Error: Forbidden for url: {url}", response=response)
    monkeypatch.setattr(job_sources.requests, "post", refused)
    try:
        job_sources.JoobleSource().find("tester", "Brno", 10)
    except requests.HTTPError as e:            # the search's own branch for a board's answer: its words reach the screen
        assert str(e) == "Jooble answered 403." and "fakekey" not in repr(e) and e.__cause__ is None and e.__suppress_context__
    else:
        raise AssertionError("an error was expected")


def test_an_adzuna_outage_never_shows_its_key(monkeypatch):
    """Last check: a connection error names the address with no "https://" ("url: /v1/…?app_key=…"), which the
    cleaner kept, so the key reached the screen and the log of problems."""
    import requests
    from jobhelper import agent2_search, config, job_sources, trouble
    monkeypatch.setattr(config, "ADZUNA_APP_KEY", "fakekey-fakekey-fake")
    monkeypatch.setattr(config, "ADZUNA_APP_ID", "fake-id")

    def down(url, params=None, **kw):
        raise requests.ConnectionError("HTTPSConnectionPool(host='api.adzuna.com', port=443): Max retries exceeded with url: "
                                       "/v1/api/jobs/gb/search/1?app_id=fake-id&app_key=fakekey-fakekey-fake (Caused by X)")
    monkeypatch.setattr(job_sources.requests, "get", down)
    try:
        job_sources.AdzunaSource().find("tester", "London", 10)
    except requests.ConnectionError as e:
        assert str(e) == "Adzuna could not be reached." and e.__cause__ is None and e.__suppress_context__
    else:
        raise AssertionError("an error was expected")
    said = "Max retries exceeded with url: /v1/api/jobs/gb/search/1?app_id=fake-id&app_key=fakekey-fakekey-fake (x)"
    for cleaner in (agent2_search.safe_error, trouble._safe):
        assert "fakekey" not in cleaner(said) and "/v1/api/jobs/gb/search/1" in cleaner(said)
    assert trouble.without_query("Is it on? Yes.") == "Is it on? Yes.", "a question mark in words stays"
    assert trouble.without_query("api.adzuna.com?app_key=SECRET") == "api.adzuna.com", "a host with a query and no path"
    assert trouble.without_query("see https://a.example/b?SECRETTOKEN") == "see https://a.example/b", "an address loses any query"
    assert trouble.without_query("why?https://x.example/a?key=S") == "why?https://x.example/a"
    import time
    started = time.perf_counter()
    trouble.without_query("x" * 50000 + " " + "y/" * 25000)
    assert at_once(started, 0.5), "a long text is read once, not again from every place"


def test_a_key_the_app_holds_is_hidden_wherever_it_stands_in_an_error(monkeypatch):
    """#87: Jooble's key is in the address's path, which the query cleaner keeps; a password could stand in any text."""
    from jobhelper import agent2_search, config, trouble
    monkeypatch.setattr(config, "JOOBLE_API_KEY", "jooble-fake-key-abc")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "fakepass-fakepass")
    said = "404 for url: https://jooble.org/api/jooble-fake-key-abc and login fakepass-fakepass refused"
    for cleaner in (trouble.scrub, agent2_search.safe_error, trouble._safe):
        out = cleaner(said)
        assert "jooble-fake-key" not in out and "fakepass" not in out and "https://jooble.org/api/[hidden]" in out, cleaner
    monkeypatch.setattr(config, "IMAP_PASSWORD", "abc")
    assert trouble.scrub("abc and abcd") == "abc and abcd", "a value too short to be a secret is not hunted for in words"


def test_a_role_of_common_words_only_still_filters_career_sites(monkeypatch):
    """Audit before 1.2.0: "QA Engineer" left no telling word, so every posting of every career site came back."""
    from jobhelper import filters, scrapers_ats
    monkeypatch.setattr(scrapers_ats, "load_companies", lambda: [{"name": "Contoso", "ats": "greenhouse", "token": "contoso"}])
    postings = [{"title": "QA Engineer", "location": "Brno"}, {"title": "Sales Manager", "location": "Brno"},
                {"title": "Senior QA Engineer", "location": "Brno"}, {"title": "Data Engineer", "location": "Brno"}]
    monkeypatch.setattr(scrapers_ats, "_company_jobs", lambda name, ats, token: [dict(p) for p in postings])
    monkeypatch.setattr(filters.Placement, "for_search", classmethod(lambda cls, where: type("P", (), {"fits": lambda self, loc: True})()))
    titles = [j["title"] for j in scrapers_ats.careers("QA Engineer", "Brno", 10)]
    assert titles == ["QA Engineer", "Senior QA Engineer"]
    assert [j["title"] for j in scrapers_ats.careers("Python Developer", "Brno", 10)] == [], "a telling word still decides"


def test_linkedin_that_stops_answering_after_its_first_page_is_read_only_in_part(monkeypatch, capsys, linkedin_html):
    """#146: a 429 on LinkedIn's second search page was swallowed, so the search said nothing about what it missed."""
    from jobhelper import agent2_search, scrapers_intl

    class Reply:
        def __init__(self, status, text=""):
            self.status_code, self.text = status, text

    def get(url, params=None, **kw):
        if url != scrapers_intl._SEARCH:
            return Reply(200, "<p>A posting's page.</p>")
        return Reply(200, linkedin_html) if params["start"] == 0 else Reply(429)
    monkeypatch.setattr(scrapers_intl.requests, "get", get)
    monkeypatch.setattr(scrapers_intl.time, "sleep", lambda s: None)
    linkedin = job_sources.LinkedInSource()
    linkedin.reset()
    failed = []
    try:
        found = agent2_search._collect([linkedin], ["python"], "Prague", 10, failed=failed)
        assert len(found) == 3 and linkedin.failures() == ["rate limited"]
        assert isinstance(linkedin.failures()[0], job_sources.PartlyRead)
        assert failed == ["linkedin (rate limited)"]
        out = capsys.readouterr().out
        assert "linkedin stopped answering after 3 postings (rate limited); those are kept" in out
        assert "Read only in part: linkedin (rate limited)." in out and "Not read this time" not in out
        linkedin.reset()                                                      # a new search starts afresh
        assert linkedin.failures() == []
    finally:
        scrapers_intl.forget()
