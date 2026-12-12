import pytest

from jobhelper import scrapers_intl


def test_parse_linkedin(linkedin_html):
    jobs = scrapers_intl.parse_linkedin(linkedin_html, "Praha")
    assert len(jobs) == 3
    for j in jobs:
        assert j["id"].startswith("linkedin-")
        assert j["title"]
        assert "/jobs/view/" in j["url"]
        assert j["source"] == "linkedin"


def test_linkedin_id_is_numeric_tail(linkedin_html):
    jobs = scrapers_intl.parse_linkedin(linkedin_html, "Praha")
    for j in jobs:
        assert j["id"].replace("linkedin-", "").isdigit()


def test_location_mapping():
    assert scrapers_intl._location("Praha") == "Prague, Czechia"
    assert scrapers_intl._location("Prague") == "Prague, Czechia"
    assert scrapers_intl._location("Brno") == "Brno, Czechia"


def test_only_czech_cities_get_the_country_added():
    from jobhelper import scrapers_intl
    assert scrapers_intl._location("Praha") == "Prague, Czechia" == scrapers_intl._location("prague")
    assert scrapers_intl._location("Brno") == "Brno, Czechia" and scrapers_intl._location("Plzeň") == "Pilsen, Czechia"
    assert scrapers_intl._location("Vienna") == "Vienna"                      # not "Vienna, Czechia"
    assert scrapers_intl._location("Berlin, Germany") == "Berlin, Germany"
    assert scrapers_intl._location(" Warsaw ") == "Warsaw"


# ── #146: LinkedIn's later pages and its postings' pages, when it stops answering or answers slowly ──
OPEN_PAGE = '<div class="show-more-less-html__markup">' + "You will build Python services. " * 5 + "</div>"
CLOSED_PAGE = "<p>No longer accepting applications</p>"


class _Reply:
    def __init__(self, status=200, text=""):
        self.status_code, self.text = status, text


def linkedin_answers(monkeypatch, search_pages, detail):
    """requests.get as LinkedIn answers: `search_pages` by page (a _Reply each), `detail(number)` for a posting's
    page. Returns the posting numbers whose page was asked for."""
    from jobhelper import scrapers_intl
    asked = []

    def get(url, params=None, **kw):
        if url == scrapers_intl._SEARCH:
            page = params["start"] // 10
            return search_pages[page] if page < len(search_pages) else _Reply(200, "")
        number = url.rsplit("/", 1)[-1]
        asked.append(number)
        return detail(number)
    monkeypatch.setattr(scrapers_intl.requests, "get", get)
    monkeypatch.setattr(scrapers_intl.time, "sleep", lambda s: None)
    return asked


@pytest.fixture
def linkedin_forgets():
    """What LinkedIn did in a search (its reasons, the time its postings' pages took) lasts one search: each test
    starts and ends afresh."""
    scrapers_intl.forget()
    yield
    scrapers_intl.forget()


def test_a_rate_limit_on_a_posting_s_page_stops_asking_for_more(monkeypatch, capsys, linkedin_html, linkedin_forgets):
    """#146: a 429 on a posting's page was swallowed, and every later page was still asked for."""
    asked = linkedin_answers(monkeypatch, [_Reply(200, linkedin_html)],
                             lambda number: _Reply(200, OPEN_PAGE) if not asked[1:] else _Reply(429))
    jobs = scrapers_intl.linkedin("python", "Prague", 10)
    assert asked == ["4461905798", "4414031311"], "no page asked for after the 429"
    assert [bool(j["description"]) for j in jobs] == [True, False, False], "the rest kept, without their text"
    assert scrapers_intl.read_in_part() == ["rate limited"]
    assert "stopped answering its postings' pages (rate limited); 2 kept without the text" in capsys.readouterr().out
    scrapers_intl.forget()
    assert scrapers_intl.read_in_part() == []


def test_a_rate_limit_when_asked_again_is_not_closed(monkeypatch, linkedin_forgets):
    linkedin_answers(monkeypatch, [], lambda number: _Reply(429))
    assert scrapers_intl.read_posting({"id": "linkedin-4461905798"}) == ("", False, "")


def test_the_postings_pages_have_one_time_limit_in_all(monkeypatch, capsys, linkedin_html, linkedin_forgets):
    """#146: each page had its own time limit but all of them together none, so a slow LinkedIn held up the search."""
    from jobhelper import web
    now = [0.0]
    monkeypatch.setattr(web.Deadline, "clock", staticmethod(lambda: now[0]))

    def slow(number):
        now[0] += web.DETAILS_TOTAL * 0.6                    # the second page ends after the time is up
        return _Reply(200, OPEN_PAGE if number != "4385069734" else CLOSED_PAGE)
    asked = linkedin_answers(monkeypatch, [_Reply(200, linkedin_html)], slow)
    jobs = scrapers_intl.linkedin("python", "Prague", 10)
    assert asked == ["4461905798", "4414031311"]
    assert [j["id"] for j in jobs] == ["linkedin-4461905798", "linkedin-4414031311", "linkedin-4385069734"], \
        "the posting not read is kept: it cannot be known to be closed"
    assert jobs[2]["description"] == ""
    assert "linkedin: 1 posting kept without the text" in capsys.readouterr().out


@pytest.mark.parametrize("status, reasons", [(400, []), (404, []), (503, ["stopped answering"]), (429, ["rate limited"])])
def test_only_a_failure_on_a_later_search_page_reads_linkedin_in_part(monkeypatch, capsys, linkedin_html,
                                                                       linkedin_forgets, status, reasons):
    """#146: LinkedIn answers 400 past its last result; that was said as "stopped answering", so LinkedIn was "Read only
    in part" and its old Filtered out rows stayed."""
    from jobhelper import job_sources
    linkedin_answers(monkeypatch, [_Reply(200, linkedin_html), _Reply(status)], lambda number: _Reply(200, OPEN_PAGE))
    source = job_sources.LinkedInSource()
    jobs = source.find("python", "Prague", 10)
    assert len(jobs) == 3, "the postings of the first page are kept"
    assert source.failures() == reasons
    assert ("stopped answering after 3 postings" in capsys.readouterr().out) == bool(reasons)


def test_a_rate_limited_search_asks_for_no_posting_s_page(monkeypatch, capsys, linkedin_html, linkedin_forgets):
    """#146: after a 429 on a search page, each posting's page was still asked for, which only met another 429."""
    asked = linkedin_answers(monkeypatch, [_Reply(200, linkedin_html), _Reply(429)], lambda number: _Reply(200, OPEN_PAGE))
    jobs = scrapers_intl.linkedin("python", "Prague", 10)
    assert asked == [], "no posting's page asked for"
    assert len(jobs) == 3 and not any(j["description"] for j in jobs), "the postings are kept, without the text"
    assert "linkedin is rate limited: 3 postings kept without the text" in capsys.readouterr().out


def test_linkedin_s_time_for_its_postings_pages_is_one_for_all_roles_of_a_search(monkeypatch, capsys, linkedin_html,
                                                                                  linkedin_forgets):
    """#146: the time limit started again for each search role, so six roles on a slow LinkedIn took six times as long."""
    from jobhelper import job_sources, web
    now = [0.0]
    monkeypatch.setattr(web.Deadline, "clock", staticmethod(lambda: now[0]))

    def slow(number):
        now[0] += web.DETAILS_TOTAL * 0.5
        return _Reply(200, OPEN_PAGE)
    asked = linkedin_answers(monkeypatch, [_Reply(200, linkedin_html)], slow)
    source = job_sources.LinkedInSource()
    source.reset()
    assert [bool(j["description"]) for j in source.find("python", "Prague", 10)] == [True, True, False]
    second = source.find("java", "Prague", 10)
    assert len(asked) == 2, "the second role has no time left for the postings' pages"
    assert len(second) == 3 and not any(j["description"] for j in second), "its postings are kept, without the text"
    assert "linkedin: 3 postings kept without the text" in capsys.readouterr().out
    source.reset()                                               # a new search: the whole time again
    assert [bool(j["description"]) for j in source.find("python", "Prague", 10)] == [True, True, False]
    assert len(asked) == 4
