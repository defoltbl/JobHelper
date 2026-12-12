"""Company career-site scrapers via common ATS public APIs.

Greenhouse, Lever, SmartRecruiters and Recruitee all publish a company's open
roles as public JSON, so we can pull a company's career center directly. You
list the companies you care about in ``data/companies.json``::

    [
      {"name": "Bloomreach", "ats": "greenhouse", "token": "bloomreach"},
      {"name": "GitLab",     "ats": "greenhouse", "token": "gitlab"},
      {"name": "Acme",       "ats": "lever",      "token": "acme"}
    ]

The ``token`` is the slug in the board URL (e.g. boards.greenhouse.io/**gitlab**).

NOT supported (they block scraping or are bespoke): SAP (jobs.sap.com) and
Microsoft careers. For those, set up their own "job agent" email alert – Agent 5
reads the replies into your tracker.
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Any

import requests

from . import config, filters, posting, store, textfmt, web

_H = web.headers(language=None, accept="application/json")
_T = 15
_DELAY = 0.3

# cache a company's roles for the session so repeated queries don't refetch
_cache: dict[tuple[str, str], list[dict[str, Any]]] = {}


class _Unread:
    """The career sites this search could not read, by name (#76): those that gave nothing, and those read only in
    part. Both are named to the person and keep their Filtered out rows; only a site that gave nothing counts as down."""

    def __init__(self) -> None:
        self._names: dict[tuple[str, str], str] = {}
        self._in_part: set[tuple[str, str]] = set()

    def note(self, key: tuple[str, str], name: str, in_part: bool = False) -> None:
        self._names[key] = name
        if in_part:
            self._in_part.add(key)
        else:
            self._in_part.discard(key)                  # a site that later failed whole gave nothing after all

    def names(self) -> list[str]:
        return list(self._names.values())

    def names_in_part(self) -> list[str]:
        """The sites that gave postings but were not read whole (#145 S1)."""
        return [name for key, name in self._names.items() if key in self._in_part]

    def gave_nothing(self, key: tuple[str, str]) -> bool:
        return key in self._names and key not in self._in_part

    def clear(self) -> None:
        self._names.clear()
        self._in_part.clear()


_unread = _Unread()


def _strip_html(raw: str) -> str:
    return textfmt.strip_tags(raw)[:6000]


# ── per-ATS fetchers: return a company's open roles as normalized records; posting.read_each leaves out one it
# cannot read (#146: one such posting lost the whole company) ──
def _greenhouse(name: str, token: str) -> list[dict[str, Any]]:
    r = requests.get(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
                     params={"content": "true"}, headers=_H, timeout=_T)
    r.raise_for_status()
    return _each("greenhouse", name, token, r.json().get("jobs", []), lambda j: _norm(
        f"gh-{token}-{j.ident()}", j.text("title"), name, j.part("location").text("name"), j.text("absolute_url"),
        _strip_html(j.text("content")), j.day("first_published", "updated_at")))


def _lever(name: str, token: str) -> list[dict[str, Any]]:
    r = requests.get(f"https://api.lever.co/v0/postings/{token}",
                     params={"mode": "json"}, headers=_H, timeout=_T)
    r.raise_for_status()
    return _each("lever", name, token, r.json(), lambda j: _norm(
        f"lever-{token}-{j.ident()}", j.text("text"), name, j.part("categories").text("location"), j.text("hostedUrl"),
        _strip_html(j.text("descriptionPlain", "description")), j.day_of_millis("createdAt")))


_SR_PAGE, _SR_PAGES = 100, 20       # SmartRecruiters gives at most 100 postings an answer; read up to 2,000


def _smartrecruiters_postings(token: str) -> tuple[list[Any], bool]:
    """Every page of a company's postings as sent (#76: only the first 100 were read), and whether all of them were read."""
    out: list[Any] = []
    for page in range(_SR_PAGES):
        try:
            r = requests.get(f"https://api.smartrecruiters.com/v1/companies/{token}/postings",
                             params={"limit": _SR_PAGE, "offset": page * _SR_PAGE}, headers=_H, timeout=_T)
            r.raise_for_status()
            data = r.json()
        except (requests.RequestException, ValueError):
            if not out:
                raise                                       # the first page: the site could not be read
            print(f"  ! the career site {token} stopped answering after {len(out)} postings; those are kept")
            return out, False
        content = (data.get("content") or []) if isinstance(data, dict) else None
        if not isinstance(content, list):
            raise ValueError("SmartRecruiters answered with something that is not a list of postings.")
        out += content
        total = data.get("totalFound")
        if len(content) < _SR_PAGE or (isinstance(total, int) and len(out) >= total):
            return out, True
    print(f"  ! the career site {token} lists more than {len(out)} postings; the first {len(out)} are read")
    return out, True


def _smartrecruiters(name: str, token: str) -> list[dict[str, Any]]:
    postings, whole = _smartrecruiters_postings(token)
    if not whole:
        _unread.note(("smartrecruiters", token), name, in_part=True)    # named, and its Filtered out rows are kept

    def job(j: posting.Posting) -> dict[str, Any]:
        jid, place = j.ident(), j.part("location")
        loc = " ".join(x for x in (place.text("city"), place.text("country")) if x)
        return _norm(f"sr-{token}-{jid}", j.text("name"), name,
                     loc, f"https://jobs.smartrecruiters.com/{token}/{jid}", "", j.day("releasedDate"))
    return _each("smartrecruiters", name, token, postings, job)


def _recruitee(name: str, token: str) -> list[dict[str, Any]]:
    r = requests.get(f"https://{token}.recruitee.com/api/offers/", headers=_H, timeout=_T)
    r.raise_for_status()
    return _each("recruitee", name, token, r.json().get("offers", []), lambda j: _norm(
        f"rc-{token}-{j.ident()}", j.text("title"), name, j.text("location"), j.text("careers_url"),
        _strip_html(j.text("description")), j.day("published_at")))


def _each(ats: str, name: str, token: str, items: Any,
          make: Callable[[posting.Posting], dict[str, Any]]) -> list[dict[str, Any]]:
    """A company's postings as jobs (posting.read_each). When some could not be read, the site counts as read only in
    part: it is named at the end of the search, and its Filtered out rows are kept (#146)."""
    return posting.read_each(_site(name), items, make, lambda _count: _unread.note((ats, token), name, in_part=True))


def _site(name: str) -> str:
    """How the search log names a company's career site."""
    return f"the career site of {name}"


_FETCHERS = {"greenhouse": _greenhouse, "lever": _lever,
             "smartrecruiters": _smartrecruiters, "recruitee": _recruitee}
ATS_NAMES = tuple(_FETCHERS)          # the career-site systems a company can use: the Options list offers these


def _norm(jid: str, title: str, company: str, location: str, url: str,
          description: str, posted: str) -> dict[str, Any]:
    return store.new_job(id=jid, title=(title or "").strip(), company=company,
                         location=(location or "").strip(), url=url,
                         description=description, date_posted=posted, source="careers")


def is_token(token: str) -> bool:
    """A career site's own short name as it stands in its address ("gitlab", "Acme-Corp"): letters, digits, - and _ only.
    The token becomes part of an address the app asks, so nothing else is accepted (no dots, slashes or spaces)."""
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", str(token or "")))


def forget() -> None:
    """Forget what the career sites answered: each search asks them again (the app can stay open for days)."""
    _cache.clear()
    _unread.clear()


def failed() -> list[str]:
    """The companies whose career site this search could not read, or read only in part."""
    return _unread.names()


def read_in_part() -> list[str]:
    """The companies among `failed` whose career site gave postings but was not read whole."""
    return _unread.names_in_part()


def load_companies() -> list[dict[str, str]]:
    p = config.DATA_DIR / "companies.json"
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - a file that cannot be read lists no company
        return []
    if not isinstance(data, list):
        return []
    # entry by entry: one line that is not a company (a note, a typo) must not hide all the others
    return [c for c in data if isinstance(c, dict) and c.get("ats") in _FETCHERS and isinstance(c.get("token"), str) and is_token(c["token"])]


def _company_jobs(name: str, ats: str, token: str) -> list[dict[str, Any]]:
    key = (ats, token)
    if key not in _cache:
        try:
            _cache[key] = _FETCHERS[ats](name, token)
        except requests.RequestException as e:
            print(f"  ! {_site(name)} could not be read ({type(e).__name__}); the others go on")
            _cache[key] = []
            _unread.note(key, name)
        except Exception as e:  # noqa: BLE001 - one career site that answers in a shape nobody expects must not stop the others
            from . import trouble
            trouble.note(f"reading {_site(name)}", RuntimeError(type(e).__name__))
            print(f"  ! {_site(name)} answered in a way the app cannot read; the others go on")
            _cache[key] = []
            _unread.note(key, name)
        time.sleep(_DELAY)
    return _cache[key]


# words we ignore when matching a query to a job title
_STOP = {"junior", "senior", "medior", "mid", "entry", "graduate", "intern", "trainee",
         "the", "for", "and", "with", "our", "developer", "engineer", "specialist"}


def _loc_ok(loc: str, where: str) -> bool:
    """In the searched city, in its country, or remote in a way that fits (one location; `careers` makes its Placement once)."""
    return filters.location_fits(loc, where)


def _matches(title: str, terms: list[str], keyword: str) -> bool:
    """Whether a posting's title fits the role searched for: one of its telling words, or, when the role has none
    ("QA Engineer", "Junior Developer": short or common words only), every word of it. An empty filter once let every
    posting of every career site through."""
    if terms:
        return any(t in title for t in terms)
    words = re.findall(r"[a-z0-9+#]+", keyword.lower())
    return bool(words) and all(re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", title) for w in words)


def careers(keyword: str, where: str, limit: int, with_description: bool = True) -> list[dict[str, Any]]:
    """Search the configured company career centers for a keyword near `where`.

    Signature matches the other providers so it plugs into agent2_search.
    """
    companies = load_companies()
    if not companies:
        return []
    terms = [t for t in re.findall(r"[a-z0-9+#]{3,}", keyword.lower()) if t not in _STOP]
    placement = filters.Placement.for_search(where)                 # Options read once, not for every posting
    results: list[dict[str, Any]] = []
    for c in companies:
        for job in _company_jobs(c.get("name", c["token"]), c["ats"], c["token"]):
            if not placement.fits(job["location"]):
                continue
            title = job["title"].lower()
            if not _matches(title, terms, keyword):
                continue
            results.append(job)
            if len(results) >= limit * 3:
                return results
    if all(_unread.gave_nothing((c["ats"], c["token"])) for c in companies):    # a site read in part gave postings
        raise requests.ConnectionError("No career site could be read.")        # not "no posting fits" (#76)
    return results
