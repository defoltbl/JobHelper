"""Offline tests for the ATS career-site provider (no network)."""
import pytest

from jobhelper import scrapers_ats


def test_loc_ok_accepts_prague_and_eu_remote():
    ok = scrapers_ats._loc_ok
    assert ok("Prague, Czechia", "Prague")
    assert ok("Remote, Europe", "Prague")
    assert ok("Remote", "Prague")
    assert ok("", "Prague")            # unknown location kept


def test_loc_ok_rejects_non_eu_remote_and_other_cities():
    ok = scrapers_ats._loc_ok
    assert not ok("Remote, US", "Prague")
    assert not ok("Remote, Canada", "Prague")
    assert not ok("Tokyo, Japan", "Prague")


def test_careers_filters_by_keyword_and_location(monkeypatch):
    sample = [
        scrapers_ats._norm("gh-x-1", "Junior Python Developer", "X", "Prague", "u", "", "2026-10-01"),
        scrapers_ats._norm("gh-x-2", "Senior Rust Engineer", "X", "Remote, US", "u", "", "2026-10-01"),
        scrapers_ats._norm("gh-x-3", "Data Analyst", "X", "Remote, Europe", "u", "", "2026-10-01"),
    ]
    monkeypatch.setattr(scrapers_ats, "load_companies", lambda: [{"name": "X", "ats": "greenhouse", "token": "x"}])
    monkeypatch.setattr(scrapers_ats, "_company_jobs", lambda *a: sample)

    res = scrapers_ats.careers("python", "Prague", 10)
    titles = [j["title"] for j in res]
    assert "Junior Python Developer" in titles          # keyword + Prague
    assert "Senior Rust Engineer" not in titles          # non-EU remote dropped
    assert "Data Analyst" not in titles                  # keyword mismatch


class _Answer:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


def test_smartrecruiters_is_read_to_its_last_page(monkeypatch):
    """#76: only the first 100 postings of a company were read."""
    asked = []

    def get(url, params=None, **kw):
        asked.append(params["offset"])
        start = params["offset"]
        count = max(0, min(100, 237 - start))
        return _Answer({"totalFound": 237, "content": [{"id": f"p{start + i}", "name": "Data Analyst"} for i in range(count)]})
    monkeypatch.setattr(scrapers_ats.requests, "get", get)
    jobs = scrapers_ats._smartrecruiters("Fabrikam", "fabrikam")
    assert len(jobs) == 237 and asked == [0, 100, 200] and len({j["id"] for j in jobs}) == 237
    endless = lambda url, params=None, **kw: _Answer({"content": [{"id": f"q{params['offset'] + i}"} for i in range(100)]})
    monkeypatch.setattr(scrapers_ats.requests, "get", endless)
    assert len(scrapers_ats._smartrecruiters("Fabrikam", "fabrikam")) == scrapers_ats._SR_PAGE * scrapers_ats._SR_PAGES


def test_a_career_site_that_cannot_be_read_is_said_and_named(monkeypatch, capsys):
    """#76: a career site that did not answer gave no postings and no word."""
    scrapers_ats.forget()
    companies = [{"name": "Fabrikam", "ats": "greenhouse", "token": "fabrikam"},
                 {"name": "Contoso", "ats": "lever", "token": "contoso"}]
    monkeypatch.setattr(scrapers_ats, "load_companies", lambda: companies)
    monkeypatch.setattr(scrapers_ats, "_DELAY", 0)

    def down(name, token):
        raise scrapers_ats.requests.ConnectionError("down")
    good = lambda name, token: [scrapers_ats._norm("lv-1", "Python Developer", name, "Prague", "u", "", "")]
    monkeypatch.setattr(scrapers_ats, "_FETCHERS", {"greenhouse": down, "lever": good})
    assert [j["company"] for j in scrapers_ats.careers("python", "Prague", 10)] == ["Contoso"]
    assert "career site of Fabrikam could not be read" in capsys.readouterr().out
    assert scrapers_ats.failed() == ["Fabrikam"]
    scrapers_ats.forget()
    monkeypatch.setattr(scrapers_ats, "_FETCHERS", {"greenhouse": down, "lever": down})
    with pytest.raises(scrapers_ats.requests.ConnectionError):
        scrapers_ats.careers("python", "Prague", 10)                             # none answered: not "nothing fits"
    scrapers_ats.forget()
    assert scrapers_ats.failed() == []


def test_smartrecruiters_keeps_the_pages_it_read_and_says_where_it_stopped(monkeypatch, capsys):
    def get(url, params=None, **kw):
        if params["offset"] >= 200:
            raise scrapers_ats.requests.ConnectionError("down")
        return _Answer({"totalFound": 500, "content": [{"id": f"p{params['offset'] + i}"} for i in range(100)]})
    monkeypatch.setattr(scrapers_ats.requests, "get", get)
    assert len(scrapers_ats._smartrecruiters("Fabrikam", "fabrikam")) == 200
    assert "stopped answering after 200 postings" in capsys.readouterr().out
    monkeypatch.setattr(scrapers_ats.requests, "get", lambda url, params=None, **kw: (_ for _ in ()).throw(scrapers_ats.requests.ConnectionError("down")))
    with pytest.raises(scrapers_ats.requests.ConnectionError):
        scrapers_ats._smartrecruiters("Fabrikam", "fabrikam")                    # nothing read: the site failed
    endless = lambda url, params=None, **kw: _Answer({"content": [{"id": f"q{params['offset'] + i}"} for i in range(100)]})
    monkeypatch.setattr(scrapers_ats.requests, "get", endless)
    scrapers_ats._smartrecruiters("Fabrikam", "fabrikam")
    assert "lists more than 2000 postings" in capsys.readouterr().out


def test_a_career_site_read_in_part_is_named_as_not_read(monkeypatch):
    scrapers_ats.forget()

    def get(url, params=None, **kw):
        if params["offset"] >= 100:
            raise scrapers_ats.requests.ConnectionError("down")
        return _Answer({"totalFound": 300, "content": [{"id": f"p{i}"} for i in range(100)]})
    monkeypatch.setattr(scrapers_ats.requests, "get", get)
    assert len(scrapers_ats._smartrecruiters("Fabrikam", "fabrikam")) == 100
    assert scrapers_ats.failed() == ["Fabrikam"], "so its Filtered out rows are kept and the end of the search names it"
    monkeypatch.setattr(scrapers_ats.requests, "get", lambda url, params=None, **kw: _Answer(["not", "postings"]))
    with pytest.raises(ValueError):
        scrapers_ats._smartrecruiters("Fabrikam", "fabrikam")
    scrapers_ats.forget()


def _careers_of(monkeypatch, companies, fetchers):
    """`careers` over these companies and fake fetchers, from a fresh search (no pause between sites)."""
    scrapers_ats.forget()
    monkeypatch.setattr(scrapers_ats, "load_companies", lambda: companies)
    monkeypatch.setattr(scrapers_ats, "_DELAY", 0)
    monkeypatch.setattr(scrapers_ats, "_FETCHERS", fetchers)
    return lambda: scrapers_ats.careers("python", "Prague", 100)


def _sr_page_two_down(url, params=None, **kw):
    if params["offset"] >= 100:
        raise scrapers_ats.requests.ConnectionError("down")
    return _Answer({"totalFound": 300, "content": [{"id": f"p{i}", "name": "Python Developer",
                                                    "location": {"city": "Prague"}} for i in range(100)]})


def _down(name, token):
    raise scrapers_ats.requests.ConnectionError("down")


def test_one_career_site_read_in_part_keeps_its_postings(monkeypatch):
    """Audit: page 1 of the only company gave 100 postings, page 2 timed out – the search raised and lost all 100."""
    monkeypatch.setattr(scrapers_ats.requests, "get", _sr_page_two_down)
    search = _careers_of(monkeypatch, [{"name": "Fabrikam", "ats": "smartrecruiters", "token": "fabrikam"}],
                         {"smartrecruiters": scrapers_ats._smartrecruiters})
    assert len(search()) == 100
    assert scrapers_ats.failed() == ["Fabrikam"], "still named, so its earlier Filtered out rows are kept"
    scrapers_ats.forget()


def test_one_career_site_that_gave_nothing_still_says_none_could_be_read(monkeypatch):
    search = _careers_of(monkeypatch, [{"name": "Fabrikam", "ats": "greenhouse", "token": "fabrikam"}],
                         {"greenhouse": _down})
    with pytest.raises(scrapers_ats.requests.ConnectionError, match="No career site could be read."):
        search()
    assert scrapers_ats.failed() == ["Fabrikam"]
    scrapers_ats.forget()


def test_a_career_site_read_whole_with_nothing_that_fits_is_not_down(monkeypatch):
    other = lambda name, token: [scrapers_ats._norm("gh-1", "Accountant", name, "Prague", "u", "", "")]
    search = _careers_of(monkeypatch, [{"name": "Fabrikam", "ats": "greenhouse", "token": "fabrikam"}],
                         {"greenhouse": other})
    assert search() == [] and scrapers_ats.failed() == []
    scrapers_ats.forget()


def test_a_site_down_and_a_site_read_in_part_keep_the_postings_read(monkeypatch):
    monkeypatch.setattr(scrapers_ats.requests, "get", _sr_page_two_down)
    search = _careers_of(monkeypatch, [{"name": "Contoso", "ats": "greenhouse", "token": "contoso"},
                                       {"name": "Fabrikam", "ats": "smartrecruiters", "token": "fabrikam"}],
                         {"greenhouse": _down, "smartrecruiters": scrapers_ats._smartrecruiters})
    assert {j["company"] for j in search()} == {"Fabrikam"}
    assert scrapers_ats.failed() == ["Contoso", "Fabrikam"]
    scrapers_ats.forget()


def test_the_end_of_a_search_says_a_site_read_in_part_apart_from_one_not_read(monkeypatch):
    """#145 S1: "Not read this time: careers (Contoso), careers (Fabrikam)" although Fabrikam gave its first 100 postings."""
    from jobhelper import agent2_search, job_sources
    monkeypatch.setattr(scrapers_ats.requests, "get", _sr_page_two_down)
    _careers_of(monkeypatch, [{"name": "Contoso", "ats": "greenhouse", "token": "contoso"},
                              {"name": "Fabrikam", "ats": "smartrecruiters", "token": "fabrikam"}],
                {"greenhouse": _down, "smartrecruiters": scrapers_ats._smartrecruiters})
    careers = next(s for s in job_sources.all_sources() if s.name == "careers")
    failed = []
    found = agent2_search._collect([careers], ["python"], "Prague", 100, failed=failed)
    assert {j["company"] for j in found} == {"Fabrikam"}
    assert failed == ["careers (Contoso)", "careers (Fabrikam)"], "both still named, so both keep their Filtered out rows"
    assert agent2_search.not_read_note(failed) == " Read only in part: careers (Fabrikam). Not read this time: careers (Contoso)."
    assert scrapers_ats.read_in_part() == ["Fabrikam"]
    scrapers_ats.forget()
    assert scrapers_ats.read_in_part() == []


def test_a_site_read_in_part_whose_postings_cannot_be_read_counts_as_down(monkeypatch):
    def get(url, params=None, **kw):
        if params["offset"] >= 100:
            raise scrapers_ats.requests.ConnectionError("down")
        return _Answer({"totalFound": 300, "content": [{"id": "p1", "location": "Prague"}] * 100})   # not a place record
    monkeypatch.setattr(scrapers_ats.requests, "get", get)
    search = _careers_of(monkeypatch, [{"name": "Fabrikam", "ats": "smartrecruiters", "token": "fabrikam"}],
                         {"smartrecruiters": scrapers_ats._smartrecruiters})
    with pytest.raises(scrapers_ats.requests.ConnectionError, match="No career site could be read."):
        search()
    scrapers_ats.forget()
