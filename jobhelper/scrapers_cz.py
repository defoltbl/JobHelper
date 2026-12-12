"""Scrapers for the two biggest Czech job boards: jobs.cz and prace.cz.

Both run on LMC's platform, so job detail pages share the same description
container (``[data-test=jd-body-richtext]``). Search pages differ, so each has
its own card parser. Parsers key off stable ``data-test`` / ``data-testid``
attributes rather than hashed CSS-module class names.

For personal use only. Be polite: modest volumes, a short delay between detail
fetches. If a board changes its markup, the selectors here are what to update.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Callable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from . import store, textfmt, web

_HEADERS = web.headers("cs,en;q=0.9")
_TIMEOUT = 25
_DETAIL_DELAY = 0.3  # seconds between detail-page fetches (politeness)

# English → Czech city names used in board URLs.
_CITY_MAP = {"prague": "praha", "pilsen": "plzen", "budweis": "ceske-budejovice"}


def _slug(text: str) -> str:
    text = text.strip().lower()
    text = _CITY_MAP.get(text, text)
    text = textfmt.fold(text)
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "praha"


def _get(url: str, params: dict[str, Any] | None = None) -> requests.Response:
    """A page of the board's own search, at its fixed address."""
    resp = requests.get(url, params=params, headers=_HEADERS, timeout=_TIMEOUT)
    resp.raise_for_status()
    return resp


def _read_link(url: str) -> web.Page:
    """A page a posting links to (its own page, its script): only a public address, each redirect checked, never this
    Mac or the local network (#76), and at most web.MAX_PAGE bytes within web.FETCH_TOTAL (#98)."""
    resp = web.public_page(url, headers=_HEADERS, timeout=_TIMEOUT)
    if resp is None:
        raise requests.ConnectionError("The link does not lead to a page on the public internet.")
    resp.raise_for_status()
    return resp


def parse_detail(html_text: str) -> tuple[str, str]:
    """(description, company) from a posting's page.

    Company-branded pages (eph.jobs.cz, cdt.jobs.cz …) load the text by script, so
    the page itself holds only a summary in its meta tags and the company after
    the "|" in its title. That is little, but enough to know the company and the
    language of the ad."""
    soup = BeautifulSoup(html_text, "lxml")
    description = ""
    for sel in ("[data-test=jd-body-richtext]", "[data-jobad-body]", ".RichContent", "main"):
        el = soup.select_one(sel)
        if el:
            text = el.get_text(" ", strip=True)
            if len(text) > 80:
                description = re.sub(r"\s+", " ", text)[:6000]
                break

    def meta(*names: str) -> str:
        for name in names:
            el = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
            if el and (el.get("content") or "").strip():
                return re.sub(r"\s+", " ", el["content"]).strip()
        return ""

    if not description:
        summary = meta("og:description", "description")
        if len(summary) >= 40 and not summary.lower().startswith(("kariéra v", "career at", "careers at")):
            description = summary[:6000]
    company = ""
    title = meta("og:title") or (soup.title.get_text(" ", strip=True) if soup.title else "")
    if " | " in title:
        tail = title.rsplit(" | ", 1)[1].strip()
        if tail and tail.lower() not in ("jobs.cz", "prace.cz", "práce.cz") and re.search(r"[^\W\d_]{2}", tail):
            company = tail
    return description, company


# Company-branded pages (name.jobs.cz) show the posting through a script that asks this
# address for it, with the page's own public key. The app asks the same way a browser does.
_WIDGET_API = "https://api.capybara.lmc.cz/api/graphql/widget"
_WIDGET_QUERY = """query DETAIL_QUERY($widgetId: ID!, $jobAdId: ID!, $host: String, $isNotLoggableToSessionLog: Boolean) {
  widget(id: $widgetId, host: $host, isNotLoggableToSessionLog: $isNotLoggableToSessionLog) {
    jobAd(id: $jobAdId, isNotLoggableToSessionLog: $isNotLoggableToSessionLog) {
      title content { htmlContent sections { title text } } employer { companyName } } } }"""
_FULL_ENOUGH = 400        # a shorter text is only a summary: worth asking the page's own source


def widget_script(page_html: str) -> str:
    """Address of the script that holds a branded page's settings ('' on an ordinary page)."""
    if 'id="vacancy-detail"' not in page_html:
        return ""
    found = re.search(r'<script[^>]*src="([^"]*/assets/js/script\.min\.js[^"]*)"', page_html)
    return found.group(1) if found else ""


def widget_of(page_html: str, script_text: str) -> dict[str, str]:
    """{id, key} of the posting widget a branded page uses ({} if the script has none)."""
    found = re.search(r'"widgets":(\{.*?\}\})\s*,\s*"', script_text)
    if not found:
        return {}
    widgets = None
    for raw in (found.group(1), found.group(1).replace("\\'", "'").replace('\\\\', '\\')):
        try:
            widgets = json.loads(raw)
            break
        except ValueError:
            continue
    if not isinstance(widgets, dict) or not widgets:
        return {}
    named = re.search(r'data-widget="([^"]+)"', page_html)
    one = widgets.get(named.group(1)) if named else None
    one = one if isinstance(one, dict) else next((w for w in widgets.values() if isinstance(w, dict)), {})
    return {"id": str(one["id"]), "key": str(one["apiKey"])} if one.get("id") and one.get("apiKey") else {}


def widget_in_page(page_html: str) -> dict[str, str]:
    """{id, key} when a branded page carries its widget's settings in the page itself ({} otherwise)."""
    found = re.search(r"__LMC_CAREER_WIDGET__\.push\(\s*(\{.*?\})\s*\)\s*;", page_html, re.S)
    if not found:
        return {}
    try:
        one = json.loads(found.group(1))
    except ValueError:
        return {}
    if not isinstance(one, dict) or not one.get("widgetId") or not one.get("apiKey"):
        return {}
    return {"id": str(one["widgetId"]), "key": str(one["apiKey"])}


def widget_text(answer: Any) -> tuple[str, str]:
    """(description, company) from the answer of a branded page's source."""
    try:
        ad = answer["data"]["widget"]["jobAd"] or {}
    except (KeyError, TypeError):
        return "", ""
    content = ad.get("content") or {}
    text = BeautifulSoup(content.get("htmlContent") or "", "lxml").get_text(" ", strip=True)
    if not text:
        text = " ".join(f"{part.get('title') or ''} {BeautifulSoup(part.get('text') or '', 'lxml').get_text(' ', strip=True)}"
                        for part in content.get("sections") or [] if isinstance(part, dict))
    return re.sub(r"\s+", " ", text).strip()[:6000], ((ad.get("employer") or {}).get("companyName") or "").strip()


def _posting_number(url: str) -> str:
    found = re.search(r"[?&]id=(\d+)", url) or re.search(r"/r?pd/(\d+)", url)
    return found.group(1) if found else ""


def _fetch_widget(page_html: str, page_url: str) -> tuple[str, str]:
    """The full posting of a branded page, read from the page's own source. ('', '') if it cannot be."""
    number = _posting_number(page_url)
    if not number:
        return "", ""
    try:
        widget = widget_in_page(page_html)
        if not widget:
            script = widget_script(page_html)
            widget = widget_of(page_html, _read_link(urljoin(page_url, script)).text) if script else {}
        if not widget:
            return "", ""
        # the key belongs to the page and is only used for this one question; it is never stored or shown
        resp = requests.post(_WIDGET_API, timeout=_TIMEOUT,
                             headers={**_HEADERS, "Content-Type": "application/json", "X-API-KEY": widget["key"]},
                             json={"query": _WIDGET_QUERY, "variables": {
                                 "widgetId": widget["id"], "jobAdId": number, "host": urlparse(page_url).netloc,
                                 "isNotLoggableToSessionLog": True}})
        resp.raise_for_status()
        return widget_text(resp.json())
    except (requests.RequestException, ValueError):
        return "", ""


def _fetch_detail(url: str) -> tuple[str, str]:
    try:
        page = _read_link(url)
    except requests.RequestException:
        return "", ""
    description, company = parse_detail(page.text)
    if len(description) < _FULL_ENOUGH:
        full, employer = _fetch_widget(page.text, page.url)
        if len(full) > len(description):
            description, company = full, company or employer
    return description, company


# ── jobs.cz ─────────────────────────────────────────────────────────────────
def parse_jobs_cz(html_text: str, where: str, limit: int = 1000) -> list[dict[str, Any]]:
    """Pure parser: search-page HTML → job records (no network, no descriptions)."""
    soup = BeautifulSoup(html_text, "lxml")
    out: list[dict[str, Any]] = []
    for card in soup.select("article.SearchResultCard")[:limit]:
        a = card.select_one("a.SearchResultCard__titleLink")
        if not a:
            continue
        jid = a.get("data-jobad-id") or ""
        href = a.get("href", "")
        if not jid and not href:
            continue                            # no address: nothing to read or apply at
        detail_url = f"https://www.jobs.cz/rpd/{jid}/" if jid else urljoin("https://www.jobs.cz/", href)   # "/rpd/1/" too
        footer = [x.get_text(" ", strip=True) for x in card.select(".SearchResultCard__footerItem")]
        company = footer[0] if footer else ""
        logo = card.select_one(".CompanyLogo img")
        if not company and logo:
            company = logo.get("alt", "")
        loc_el = card.select_one("[data-test=serp-locality]")
        location = loc_el.get_text(strip=True) if loc_el else where
        out.append(store.new_job(
            id=f"jobscz-{jid}" if jid else f"jobscz-{store.url_id(detail_url)}",
            title=a.get_text(strip=True), company=company, location=location,
            source="jobs.cz", url=detail_url, description="",
        ))
    return out


def jobs_cz(keyword: str, where: str, limit: int, with_description: bool = True) -> list[dict[str, Any]]:
    return JOBS_CZ.search(keyword, where, limit, with_description)


# ── prace.cz ────────────────────────────────────────────────────────────────
def parse_prace_cz(html_text: str, where: str, limit: int = 1000) -> list[dict[str, Any]]:
    """Pure parser: search-page HTML → job records (no network, no descriptions)."""
    soup = BeautifulSoup(html_text, "lxml")
    out: list[dict[str, Any]] = []
    articles = [a for a in soup.select("article[id^=advert-]") if a.select_one("a[data-testid=advert-link]")]
    for card in articles[:limit]:
        a = card.select_one("a[data-testid=advert-link]")
        href = a.get("href", "")
        detail_url = urljoin("https://www.prace.cz/", href)      # "/nabidka/…" and "//firma.jobs.cz/…" too
        detail_url = detail_url.split("?")[0]
        m = re.search(r"nabidka/([0-9a-f-]+)", href)
        jid = m.group(1) if m else store.url_id(detail_url)
        logo = card.select_one("img[alt]")
        company = logo.get("alt", "") if logo else ""
        location = where
        for li in card.select("li"):
            txt = li.get_text(" ", strip=True)
            if txt.startswith("Lokalita"):
                location = txt.split(":", 1)[-1].strip() or where
                break
        out.append(store.new_job(
            id=f"pracecz-{jid}", title=a.get_text(strip=True), company=company,
            location=location, source="prace.cz", url=detail_url, description="",
        ))
    return out


def prace_cz(keyword: str, where: str, limit: int, with_description: bool = True) -> list[dict[str, Any]]:
    return PRACE_CZ.search(keyword, where, limit, with_description)


# ── the search pages of both: one loop ─────────────────────────────────────
class LmcBoard:
    """A board of LMC's platform (jobs.cz, prace.cz): its search pages for a city, read page by page until
    `limit` postings are found, then each posting's own page – all of these for one search, for all its roles,
    within web.DETAILS_TOTAL (#146). The boards differ only in their address, the name of the search field and how a
    result card looks."""

    PAGES = 5               # about 30 cards a page

    def __init__(self, address: str, field: str, parse: Callable[[str, str, int], list[dict[str, Any]]]) -> None:
        self._address, self._field, self._parse = address, field, parse
        self._details_time = web.Deadline(web.DETAILS_TOTAL)

    def forget(self) -> None:
        """A new search: its postings' pages get their whole time again."""
        self._details_time.forget()

    def search(self, keyword: str, where: str, limit: int, with_description: bool = True) -> list[dict[str, Any]]:
        url = self._address.format(city=_slug(where))
        jobs: list[dict[str, Any]] = []
        seen: set[str] = set()
        for page in range(1, self.PAGES + 1):
            if len(jobs) >= limit:
                break
            params = {self._field: keyword} if page == 1 else {self._field: keyword, "page": page}
            try:
                page_jobs = self._parse(_get(url, params=params).text, where, 1000)
            except requests.RequestException:
                if page == 1:
                    raise                       # the board cannot be reached at all: the search says so
                break                           # a later page failed: what the earlier pages gave is kept
            new = [j for j in page_jobs if j["id"] not in seen]
            if not new:
                break                           # no more results
            seen.update(j["id"] for j in new)
            jobs.extend(new)
            time.sleep(_DETAIL_DELAY)
        jobs = jobs[:limit]
        if with_description:
            self._add_details(jobs)
        return jobs

    def _add_details(self, jobs: list[dict[str, Any]]) -> None:
        """Fetch each posting's page: its text, and the company when the list did not give one. Once this search's
        time for them is up, the postings left keep no text, as one whose page could not be read (#146)."""
        for done, job in enumerate(jobs):
            if self._details_time.passed():
                print(self._details_time.kept_without_text(job["source"], len(jobs) - done))
                return
            description, company = _fetch_detail(job["url"])
            job["description"] = description
            if company and not (job.get("company") or "").strip():
                job["company"] = company
            time.sleep(_DETAIL_DELAY)


JOBS_CZ = LmcBoard("https://www.jobs.cz/prace/{city}/", "q[]", lambda html, where, limit: parse_jobs_cz(html, where, limit))
PRACE_CZ = LmcBoard("https://www.prace.cz/nabidky/{city}/", "q", lambda html, where, limit: parse_prace_cz(html, where, limit))
