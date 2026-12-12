"""#146: one posting a board sent in a shape the app cannot read lost the whole company or board.
Offline: the boards' answers are faked, nothing reaches the network."""
import calendar
import os
import time

import pytest

from jobhelper import agent2_search, job_sources, scrapers_ats, scrapers_remote


class _Answer:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


def _fabrikam_answers(monkeypatch, ats, answer):
    """One company on `ats` whose site answers `answer`, for a fresh search."""
    scrapers_ats.forget()
    monkeypatch.setattr(scrapers_ats, "load_companies", lambda: [{"name": "Fabrikam", "ats": ats, "token": "fabrikam"}])
    monkeypatch.setattr(scrapers_ats, "_DELAY", 0)
    monkeypatch.setattr(scrapers_ats.requests, "get", lambda url, params=None, **kw: _Answer(answer))


def _search_fabrikam(monkeypatch, ats, answer):
    """`careers` for one company on `ats` whose site answers `answer`, from a fresh search."""
    _fabrikam_answers(monkeypatch, ats, answer)
    return scrapers_ats.careers("python", "Prague", 100)


# each career-site system: a good posting as it sends one, and three it cannot read (no id, a title that is a number,
# a place that is not a record); a list item that is not a record at all is added to each
_SITES = {
    "greenhouse": (lambda i: {"id": i, "title": f"Python Developer {i}", "location": {"name": "Prague"}},
                   [{"title": "Python Developer"}, {"id": 9, "title": 42}, {"id": 8, "title": "Python", "location": "Prague"}],
                   "jobs"),
    "lever": (lambda i: {"id": f"u{i}", "text": f"Python Developer {i}", "categories": {"location": "Prague"}},
              [{"text": "Python Developer"}, {"id": "u9", "text": ["Python"]}, {"id": "u8", "text": "Python", "categories": "Prague"}],
              None),
    "recruitee": (lambda i: {"id": i, "title": f"Python Developer {i}", "location": "Prague"},
                  [{"title": "Python Developer"}, {"id": 9, "title": 42}, {"id": 8, "title": "Python", "location": {"city": "Prague"}}],
                  "offers"),
    "smartrecruiters": (lambda i: {"id": f"p{i}", "name": f"Python Developer {i}", "location": {"city": "Prague"}},
                        [{"name": "Python Developer"}, {"id": "p9", "name": 42}, {"id": "p8", "name": "Python", "location": "Prague"}],
                        "content"),
}


def _answer(key, postings):
    return postings if key is None else {key: postings}


@pytest.mark.parametrize("ats", sorted(_SITES))
def test_a_posting_that_cannot_be_read_is_left_out_and_said(monkeypatch, capsys, ats):
    good, bad, key = _SITES[ats]
    found = _search_fabrikam(monkeypatch, ats, _answer(key, [good(1), "not a posting", *bad, good(2)]))
    assert sorted(j["title"] for j in found) == ["Python Developer 1", "Python Developer 2"], "the good ones are kept"
    assert "  ! the career site of Fabrikam: 4 postings could not be read and were left out" in capsys.readouterr().out
    assert scrapers_ats.failed() == scrapers_ats.read_in_part() == ["Fabrikam"], "read only in part, not down"
    scrapers_ats.forget()


@pytest.mark.parametrize("ats", ["greenhouse", "lever"])
def test_a_site_with_postings_left_out_is_read_only_in_part(monkeypatch, capsys, ats):
    """#146: a career site that left out a posting it could not read still counted as read whole, so the end of the
    search did not name it and the Filtered out rows of what it left out were dropped."""
    good, bad, key = _SITES[ats]
    _fabrikam_answers(monkeypatch, ats, _answer(key, [good(1), bad[0], good(2)]))
    careers = next(s for s in job_sources.all_sources() if s.name == "careers")
    failed = []
    try:
        found = agent2_search._collect([careers], ["python"], "Prague", 100, failed=failed)
        assert sorted(j["title"] for j in found) == ["Python Developer 1", "Python Developer 2"], "the good ones are kept"
        assert careers.failures() == ["Fabrikam"] and isinstance(careers.failures()[0], job_sources.PartlyRead)
        assert failed == ["careers (Fabrikam)"] and failed[0].company == "Fabrikam", "its own rows stay, no others"
        assert agent2_search.not_read_note(failed) == " Read only in part: careers (Fabrikam)."
        assert "Read only in part: careers (Fabrikam)." in capsys.readouterr().out
    finally:
        scrapers_ats.forget()


@pytest.mark.parametrize("ats", sorted(_SITES))
def test_a_site_whose_postings_none_can_be_read_is_not_read(monkeypatch, ats):
    _good, bad, key = _SITES[ats]
    with pytest.raises(scrapers_ats.requests.ConnectionError, match="No career site could be read."):
        _search_fabrikam(monkeypatch, ats, _answer(key, bad))
    assert scrapers_ats.failed() == ["Fabrikam"]
    scrapers_ats.forget()


def test_one_posting_left_out_is_said_once_in_the_singular(monkeypatch, capsys):
    good, _bad, _key = _SITES["lever"]
    assert len(_search_fabrikam(monkeypatch, "lever", [good(1), 7])) == 1
    assert "the career site of Fabrikam: 1 posting could not be read and was left out" in capsys.readouterr().out
    scrapers_ats.forget()


def test_a_date_the_app_cannot_read_keeps_the_posting_without_it(monkeypatch):
    """A Lever createdAt that is text, a Greenhouse date that is a number: the posting is whole without its date."""
    lever = _search_fabrikam(monkeypatch, "lever", [{"id": "u1", "text": "Python Developer", "createdAt": "2026-03-09"},
                                                    {"id": "u2", "text": "Python Tester", "createdAt": True},
                                                    {"id": "u3", "text": "Python Analyst", "createdAt": 1e300}])
    assert [j["date_posted"] for j in lever] == ["", "", ""]
    greenhouse = _search_fabrikam(monkeypatch, "greenhouse", {"jobs": [{"id": 1, "title": "Python Developer",
                                                                        "first_published": 20260309, "updated_at": "2026-03-08T10:00:00Z"}]})
    assert [j["date_posted"] for j in greenhouse] == ["2026-03-08"]
    scrapers_ats.forget()


@pytest.fixture
def los_angeles_time():
    """The process's local time zone set to Los Angeles (8 hours behind UTC in March), and put back after."""
    before = os.environ.get("TZ")
    os.environ["TZ"] = "America/Los_Angeles"
    time.tzset()
    yield
    if before is None:
        os.environ.pop("TZ", None)
    else:
        os.environ["TZ"] = before
    time.tzset()


def test_a_lever_date_is_the_day_in_utc_wherever_the_app_runs(monkeypatch, los_angeles_time):
    """Lever sends milliseconds since 1970; the local time zone made 9 March 02:00 UTC into 8 March in Los Angeles."""
    created = calendar.timegm((2026, 3, 9, 2, 0, 0)) * 1000
    assert time.localtime(created / 1000).tm_mday == 8, "the test needs a time whose local day is not the UTC day"
    found = _search_fabrikam(monkeypatch, "lever", [{"id": "u1", "text": "Python Developer", "createdAt": created}])
    assert [j["date_posted"] for j in found] == ["2026-03-09"]
    scrapers_ats.forget()


# ── RemoteOK ──
_NOTICE = {"legal": "The first item of RemoteOK's list is its legal notice."}


def _remoteok(monkeypatch, answer):
    scrapers_remote.forget_remoteok()
    monkeypatch.setattr(scrapers_remote.requests, "get", lambda url, **kw: _Answer(answer))
    try:
        return scrapers_remote.remoteok("python", "", 10)
    finally:
        scrapers_remote.forget_remoteok()


def test_a_remoteok_posting_that_cannot_be_read_is_left_out_and_said(monkeypatch, capsys):
    found = _remoteok(monkeypatch, [_NOTICE,
                                    {"id": 1, "position": "Python Developer", "date": 1773021600},     # a date as a number
                                    {"position": "Python Tester"},                                    # no id
                                    {"id": 3, "position": "Python Analyst", "company": ["Contoso"]},  # a company that is a list
                                    "not a posting",
                                    {"id": "4", "position": "Python Engineer", "date": "2026-03-09T10:00:00+00:00",
                                     "salary_min": float("nan")}])
    assert [(j["id"], j["date_posted"], j["salary"]) for j in found] == [("remoteok-1", "", ""), ("remoteok-4", "2026-03-09", "")]
    assert "  ! RemoteOK: 3 postings could not be read and were left out" in capsys.readouterr().out


def test_remoteok_says_once_in_a_search_what_it_left_out(monkeypatch, capsys):
    """#146: the line about the postings left out came again for each search role, as RemoteOK's list was read again."""
    scrapers_remote.forget_remoteok()
    monkeypatch.setattr(scrapers_remote.requests, "get", lambda url, **kw: _Answer(
        [_NOTICE, {"id": 1, "position": "Python Developer"}, {"id": 2, "position": "Java Developer"}, {"position": "x"}]))
    try:
        python = scrapers_remote.remoteok("python", "", 10)
        java = scrapers_remote.remoteok("java", "", 10)
        python[0]["title"] = "Changed by the search"
        again = scrapers_remote.remoteok("python", "", 10)
    finally:
        scrapers_remote.forget_remoteok()
    assert [j["id"] for j in python + java] == ["remoteok-1", "remoteok-2"]
    assert again[0]["title"] == "Python Developer", "each role gets its own copy of a posting"
    assert capsys.readouterr().out.count("RemoteOK: 1 posting could not be read and was left out") == 1


@pytest.mark.parametrize("answer", [{"error": "busy"}, [_NOTICE, "a", 2, None]])
def test_remoteok_with_no_list_it_can_read_is_not_read(monkeypatch, answer):
    """An answer that is not a list, or a list of nothing the app can read, is a board not read – never "nothing found"."""
    with pytest.raises(scrapers_remote.requests.ConnectionError):
        _remoteok(monkeypatch, answer)


# ── We Work Remotely ──
def _item(slug, title):
    return (f"<item><title>{title}</title><link>https://weworkremotely.com/remote-jobs/{slug}</link>"
            f"<description>Python services</description><region>Anywhere</region></item>")


def test_a_posting_in_two_of_the_lists_is_found_once(monkeypatch):
    """The board puts one posting in several lists; it was found twice and used up the limit."""
    feeds = {"programming": f"<rss>{_item('acme-python', 'Acme: Python Developer')}</rss>",
             "devops": f"<rss>{_item('acme-python', 'Acme: Python Developer')}{_item('contoso-python', 'Contoso: Python SRE')}</rss>"}
    monkeypatch.setattr(scrapers_remote, "wwr_feeds", lambda fields=None: list(feeds))
    monkeypatch.setattr(scrapers_remote, "_wwr_feed", lambda url: feeds[url])
    assert [j["id"] for j in scrapers_remote.weworkremotely("python", "", 10)] == ["wwr-acme-python", "wwr-contoso-python"]
    assert [j["id"] for j in scrapers_remote.weworkremotely("python", "", 2)] == ["wwr-acme-python", "wwr-contoso-python"], \
        "the limit counts different postings"
