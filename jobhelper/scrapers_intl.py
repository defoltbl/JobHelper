"""International source: LinkedIn public "guest" job search (no login).

Uses LinkedIn's unauthenticated jobs-guest endpoints, which return plain HTML
job cards and descriptions. Great for English-language Prague roles. Be polite:
modest volumes and a short delay. LinkedIn may rate-limit (HTTP 429); then the
postings already found are kept, and the search says LinkedIn was read only in
part (read_in_part).

Note: Indeed and Glassdoor are intentionally NOT here – both hard-block
scraping (Cloudflare / no public API), so a scraper for them would be
unreliable. LinkedIn's guest endpoint is the one that works.
"""
from __future__ import annotations

import re
import time
from typing import Any

import requests
from bs4 import BeautifulSoup

from . import filters, store, web

_HEADERS = web.headers()
_SEARCH = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
_DETAIL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{id}"
_TIMEOUT = 20
_DELAY = 0.4


class _RateLimited(Exception):
    """LinkedIn answered 429 (too many requests): asking it for more pages now only makes the wait longer."""


class _Unanswered:
    """Why this search read LinkedIn only in part (#146): it gave postings, then answered no more – "rate limited"
    (HTTP 429) or "stopped answering" (a server fault, 5xx, or no answer at all). Each reason once, until a new search
    forgets them."""

    RATE_LIMITED, STOPPED = "rate limited", "stopped answering"

    def __init__(self) -> None:
        self._reasons: dict[str, None] = {}          # a dict keeps the order they came in

    def note(self, status: int | None) -> str | None:
        """Note a failure by its HTTP status (None: no answer at all); the reason, as the log says it. None for any
        other status: on a later search page, LinkedIn says so past the last result (400), which is no failure."""
        if status == 429:
            reason = self.RATE_LIMITED
        elif status is None or status >= 500:
            reason = self.STOPPED
        else:
            return None
        self._reasons[reason] = None
        return reason

    @property
    def rate_limited(self) -> bool:
        return self.RATE_LIMITED in self._reasons

    def reasons(self) -> list[str]:
        return list(self._reasons)

    def clear(self) -> None:
        self._reasons.clear()


_unanswered = _Unanswered()
_details_time = web.Deadline(web.DETAILS_TOTAL)     # for the postings' own pages of one search, all its roles


def forget() -> None:
    """Forget why an earlier search read LinkedIn only in part, and the time its postings' pages took: each search
    starts afresh."""
    _unanswered.clear()
    _details_time.forget()


def read_in_part() -> list[str]:
    """Why this search read LinkedIn only in part ("rate limited" …); [] when it was read whole."""
    return _unanswered.reasons()


_CZECH_CITIES = {"praha": "Prague", "prague": "Prague", "brno": "Brno", "ostrava": "Ostrava", "plzeň": "Pilsen",
                 "plzen": "Pilsen", "pilsen": "Pilsen", "olomouc": "Olomouc", "liberec": "Liberec",
                 "české budějovice": "České Budějovice", "ceske budejovice": "České Budějovice", "budweis": "České Budějovice",
                 "hradec králové": "Hradec Králové", "hradec kralove": "Hradec Králové", "pardubice": "Pardubice", "zlín": "Zlín", "zlin": "Zlín"}


def _location(where: str) -> str:
    """The place as LinkedIn wants it. A Czech city gets its country; any other city
    (the Options offer Vienna, Berlin, Warsaw …) or a "City, Country" is passed as written."""
    w = (where or "").strip()
    known = _CZECH_CITIES.get(w.lower())
    return f"{known}, Czechia" if known else w


def parse_linkedin(html_text: str, where: str, limit: int = 1000) -> list[dict[str, Any]]:
    """Pure parser: guest search HTML → job records (no network, no descriptions)."""
    soup = BeautifulSoup(html_text, "lxml")
    out: list[dict[str, Any]] = []
    for li in soup.select("li")[:limit]:
        a = li.select_one('a[href*="/jobs/view/"]')
        title = li.select_one("h3")
        company = li.select_one("h4")
        loc = li.select_one(".job-search-card__location")
        if not (a and title):
            continue
        href = a.get("href", "").split("?")[0]
        m = re.search(r"(\d{6,})", href)
        jid = m.group(1) if m else store.url_id(href)
        t = li.select_one("time")
        date_posted = (t.get("datetime") or "").strip()[:10] if t else ""
        out.append(store.new_job(
            id=f"linkedin-{jid}",
            title=title.get_text(strip=True),
            company=company.get_text(strip=True) if company else "",
            location=loc.get_text(strip=True) if loc else where,
            source="linkedin",
            url=href,
            description="",
            date_posted=date_posted,
        ))
    return out


_RELATIVE = re.compile(r"(\d+)\s+(hour|day|week|month|year)s?\s+ago", re.IGNORECASE)


def _relative_to_date(text: str) -> str:
    """Turn a '3 weeks ago' / '2 years ago' / 'Reposted 2 days ago' phrase into
    an ISO date (approximate). Returns '' if none found."""
    import datetime
    low = (text or "").lower()
    if "yesterday" in low:
        return (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
    if "today" in low or "just now" in low or "hours ago" in low:
        return datetime.date.today().isoformat()
    m = _RELATIVE.search(low)
    if not m:
        return ""
    n, unit = int(m.group(1)), m.group(2)
    days = {"hour": 0, "day": 1, "week": 7, "month": 30, "year": 365}.get(unit, 0) * n
    return (datetime.date.today() - datetime.timedelta(days=days)).isoformat()


def _fetch_detail(job_id: str) -> tuple[str, bool, str]:
    """Return (description, is_closed, posted_date_iso) for a LinkedIn posting. _RateLimited on HTTP 429."""
    try:
        r = requests.get(_DETAIL.format(id=job_id), headers=_HEADERS, timeout=_TIMEOUT)
        if r.status_code == 429:
            raise _RateLimited()
        if r.status_code != 200:
            return "", r.status_code in (404, 410), ""
        closed = filters.is_closed(r.text)          # the same words that mark a closed posting everywhere
        soup = BeautifulSoup(r.text, "lxml")
        el = soup.select_one(".show-more-less-html__markup, .description__text")
        desc = re.sub(r"\s+", " ", el.get_text(" ", strip=True))[:6000] if el else ""
        # posted date: machine <time> first, else a 'N weeks ago' phrase
        posted = ""
        t = soup.select_one("time[datetime], .posted-time-ago__text")
        if t and t.get("datetime"):
            posted = t["datetime"].strip()[:10]
        if not posted and t is not None:
            # only the words of the posting's own date ("3 weeks ago"): the whole page has "today" and "hours ago"
            # somewhere (other postings, "apply today"), and read from there every old posting looked new
            posted = _relative_to_date(t.get_text(" ", strip=True))
        return desc, closed, posted
    except requests.RequestException:
        return "", False, ""


def is_linkedin(job: dict[str, Any]) -> bool:
    """Whether a job record comes from LinkedIn (its id, its source or its link says so)."""
    return (str(job.get("id") or "").startswith("linkedin-") or (job.get("source") or "") == "linkedin"
            or "linkedin.com" in (job.get("url") or ""))


def posting_number(job: dict[str, Any]) -> str:
    """The number LinkedIn gives a posting ('' when the job is not one of LinkedIn's or has none)."""
    if not is_linkedin(job):
        return ""
    found = re.search(r"(\d{6,})", f"{job.get('id') or ''} {job.get('url') or ''}")
    return found.group(1) if found else ""


def read_posting(job: dict[str, Any]) -> tuple[str, bool, str]:
    """(text, closed, posted date) of a LinkedIn job, read from its page; ('', False, '') when it has no number."""
    number = posting_number(job)
    if not number:
        return "", False, ""
    try:
        return _fetch_detail(number)
    except _RateLimited:
        return "", False, ""                    # not read now, which says nothing about whether it is closed


def linkedin(keyword: str, where: str, limit: int, with_description: bool = True,
             max_age_days: int = 0) -> list[dict[str, Any]]:
    """Search LinkedIn's public guest endpoint, newest first, paginating to reach
    `limit`. When max_age_days>0, restrict to postings from that window (f_TPR)."""
    base_params = {"keywords": keyword, "location": _location(where), "sortBy": "DD"}
    if max_age_days and max_age_days > 0:
        base_params["f_TPR"] = f"r{max_age_days * 86400}"   # seconds window

    jobs: list[dict[str, Any]] = []
    seen: set[str] = set()
    for start in range(0, max(limit, 10) * 2, 10):   # 10 cards/page; paginate to reach limit
        if len(jobs) >= limit:
            break
        try:
            r = requests.get(_SEARCH, params={**base_params, "start": start},
                             headers=_HEADERS, timeout=_TIMEOUT)
            if r.status_code != 200:
                if start == 0:                  # not read at all: the search says so, never "nothing found" (#76)
                    raise requests.HTTPError(f"LinkedIn answered {r.status_code}.")
                _stopped_after(len(jobs), r.status_code)   # a 400 past the last result is only the end
                break
        except requests.RequestException:
            if start == 0:
                raise
            _stopped_after(len(jobs), None)     # a later page: what the earlier ones gave is kept
            break
        page = parse_linkedin(r.text, where, 1000)
        if not page:
            break
        for job in page:
            if job["id"] not in seen:
                seen.add(job["id"])
                jobs.append(job)
        time.sleep(_DELAY)
    jobs = jobs[:limit]
    return _add_details(jobs) if with_description else jobs


def _stopped_after(found: int, status: int | None) -> None:
    """A later search page was not read (its HTTP status, None: no answer): the postings found are kept, and when
    LinkedIn failed (not only reached the end of its results) the search says it was read only in part."""
    reason = _unanswered.note(status)
    if reason:
        print(f"  ! linkedin stopped answering after {found} postings ({reason}); those are kept")


def _add_details(jobs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The postings with their text and date from their own pages, without those that are closed. All of one search
    within web.DETAILS_TOTAL, and no pages once LinkedIn rate-limits: the postings left keep no text, and are kept
    (their page was not read, so they cannot be known to be closed) (#146)."""
    if jobs and _unanswered.rate_limited:          # asking now only makes the wait longer
        print(f"  ! linkedin is rate limited: {len(jobs)} posting{'' if len(jobs) == 1 else 's'} kept without the text")
        return jobs
    open_jobs: list[dict[str, Any]] = []
    for done, job in enumerate(jobs):
        if _details_time.passed():
            print(_details_time.kept_without_text("linkedin", len(jobs) - done))
            return open_jobs + jobs[done:]
        try:
            desc, closed, posted = _fetch_detail(job["id"].replace("linkedin-", ""))
        except _RateLimited:
            print(f"  ! linkedin stopped answering its postings' pages ({_unanswered.note(429)}); "
                  f"{len(jobs) - done} kept without the text")
            return open_jobs + jobs[done:]
        if closed:
            continue  # skip postings that no longer accept applications
        job["description"] = desc
        if posted and not job.get("date_posted"):
            job["date_posted"] = posted   # backfill missing dates so recency works
        open_jobs.append(job)
        time.sleep(_DELAY)
    return open_jobs
