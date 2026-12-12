"""Where postings come from: each job board, feed or API is one `JobSource`.

A search asks every source that the chosen setting includes and that is available (a key is set,
a company list exists). A source forgets what it read in an earlier search when asked (`reset`),
so the search never reaches into a scraper's own memory. A new board is a new source: the search
itself does not change.
"""
from __future__ import annotations

import functools
from abc import ABC, abstractmethod
from typing import Any, Callable

import requests

from . import config, scrapers_ats, scrapers_cz, scrapers_intl, scrapers_remote, store, textfmt

_clean = textfmt.strip_tags          # text from a board, without its HTML

Fetch = Callable[[str, str, int], list[dict[str, Any]]]


class JobSource(ABC):
    """One place to find postings. Its `kind` is one of `SourceChoice.KINDS` or `EXTRA` ("boards", "linkedin",
    "remote" …); which settings include it is decided by `SourceChoice`, not here."""

    # The countries a source has postings for (as `places.country_of` names them); empty = anywhere.
    countries: tuple[str, ...] = ()

    def __init__(self, name: str, kind: str) -> None:
        self.name = name
        self.kind = kind

    @property
    def remote_only(self) -> bool:
        """Does it list remote jobs only (RemoteOK, We Work Remotely)? Their postings are remote even when
        the location says only "USA Only" or "Europe"."""
        return self.kind == "remote"

    def serves(self, country: str) -> bool:
        """Whether it has postings for a search in `country` ('' = a place the app does not know: it may be
        in any country, so a source is not left out for it)."""
        return not self.countries or not country or country in self.countries

    def available(self) -> bool:
        """Whether it can be asked now (a key that is set, a list of companies that exists)."""
        return True

    def _keyed(self, send) -> requests.Response:
        """`send()` for a board whose key travels in the address: an error says the status alone, never the address
        (it would reach the screen and the log of problems), and nothing of the first error is chained on."""
        try:
            resp = send()
            resp.raise_for_status()
            return resp
        except Exception as e:                             # noqa: BLE001 - any error's text may carry the address
            status = getattr(getattr(e, "response", None), "status_code", None)
            label = self.name.capitalize()
            if status:
                raise requests.HTTPError(f"{label} answered {status}.") from None
            raise requests.ConnectionError(f"{label} could not be reached.") from None

    def reset(self) -> None:
        """Forget what an earlier search read. A source that keeps nothing has nothing to forget."""

    # Does a part `failures` names stand for one company (a career site of many)? Else it is a reason that touches
    # all of this source (LinkedIn rate limited), and all of its earlier Filtered out rows stay.
    parts_are_companies = True

    def failures(self) -> list[str]:
        """The parts of this source a search could not read although the source answered (one company's career site
        of many), as the log names them. Most sources fail as a whole, with an error from `find`."""
        return []

    def unread(self, part: str = "") -> Unread:
        """This source, or one of the parts `failures` names, as the search names what it could not read."""
        kind = PartlyRead if isinstance(part, PartlyRead) else Unread
        return kind(self.name, part, company=self.parts_are_companies)

    @abstractmethod
    def find(self, query: str, where: str, per_query: int) -> list[dict[str, Any]]:
        """The postings for one search role in one place, as job records."""


class Unread(str):
    """What a search could not read, as the log and the end of the search name it (`JobSource.unread`): a whole source
    ("jobs.cz"), one company of a source ("careers (Fabrikam)"), or a source for a reason that touches all of it
    ("linkedin (rate limited)"). It decides which of the earlier Filtered out rows stay: those of its company, or else
    all of its source's (#76, #146)."""

    source: str
    company: str                        # "" = every row of the source

    def __new__(cls, source: str, part: str = "", company: bool = True) -> Unread:
        """`part` names a company when `company` is true; else it is the reason the source was not read whole."""
        entry = super().__new__(cls, f"{source} ({part})" if part else source)
        entry.source, entry.company = source, str(part) if company else ""
        return entry

    @classmethod
    def named(cls, entry: str) -> Unread:
        """An entry given as text only ("careers (Fabrikam)"): a part in brackets names a company, as it did before
        the sources said it themselves."""
        if isinstance(entry, Unread):
            return entry
        source, _, part = entry.partition(" (")
        return cls(source, part.removesuffix(")"))

    def covers(self, source: str, company: str) -> bool:
        """Is an earlier Filtered out row of this source and company one this entry keeps?"""
        return source == self.source and (not self.company or company == self.company)


class PartlyRead(Unread):
    """A part of a source (one company's career site, or LinkedIn once it rate-limited) that gave postings but was not
    read whole: still named among the parts not read, so its Filtered out rows stay, but said as "read only in part"
    (#145 S1). A source's `failures` give the part alone (PartlyRead("Fabrikam")); `JobSource.unread` names it whole."""


class Board(JobSource):
    """A board read by a scraper function (jobs.cz, prace.cz, RemoteOK, We Work Remotely, the career sites)."""

    def __init__(self, name: str, fetch: Fetch, kind: str = "",
                 forget: Callable[[], None] | None = None, needs: Callable[[], Any] | None = None,
                 countries: tuple[str, ...] = (), failed: Callable[[], list[str]] | None = None,
                 in_part: Callable[[], list[str]] | None = None) -> None:
        super().__init__(name, kind)
        self._fetch, self._forget, self._needs, self._failed, self._in_part = fetch, forget, needs, failed, in_part
        self.countries = countries

    def available(self) -> bool:
        return bool(self._needs()) if self._needs else True

    def reset(self) -> None:
        if self._forget:
            self._forget()

    def failures(self) -> list[str]:
        partly = set(self._in_part()) if self._in_part else set()
        return [PartlyRead(part) if part in partly else part for part in self._failed()] if self._failed else []

    def find(self, query: str, where: str, per_query: int) -> list[dict[str, Any]]:
        return self._fetch(query, where, per_query)


class LinkedInSource(JobSource):
    """LinkedIn's public job search, limited to recent postings when Options asks for that. When it gave postings and
    then stopped answering (rate limited), its failures say so as a part read only in part (#146)."""

    parts_are_companies = False         # its parts are reasons ("rate limited"): all its Filtered out rows stay

    def __init__(self, max_age_days: int = 0) -> None:
        super().__init__("linkedin", "linkedin")
        self._max_age_days = max_age_days

    def reset(self) -> None:
        scrapers_intl.forget()

    def failures(self) -> list[str]:
        return [PartlyRead(reason) for reason in scrapers_intl.read_in_part()]

    def find(self, query: str, where: str, per_query: int) -> list[dict[str, Any]]:
        return scrapers_intl.linkedin(query, where, per_query, max_age_days=self._max_age_days)


class AdzunaSource(JobSource):
    """The Adzuna API (not for Czechia): needs ADZUNA_* in the settings."""

    URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"

    def __init__(self) -> None:
        super().__init__("adzuna", "adzuna")

    def available(self) -> bool:
        return bool(config.adzuna_available())

    def find(self, query: str, where: str, per_query: int) -> list[dict[str, Any]]:
        params = {"app_id": config.ADZUNA_APP_ID, "app_key": config.ADZUNA_APP_KEY, "what": query, "where": where,
                  "results_per_page": per_query, "content-type": "application/json"}
        resp = self._keyed(lambda: requests.get(self.URL.format(country=config.ADZUNA_COUNTRY, page=1), params=params, timeout=30))
        out = []
        for raw in resp.json().get("results", []):
            smin, smax = raw.get("salary_min"), raw.get("salary_max")
            salary = f"{int(smin or 0):,} - {int(smax or 0):,}".replace(",", " ") if (smin or smax) else ""
            out.append(store.new_job(
                id=f"adzuna-{raw.get('id')}", title=_clean(raw.get("title", "")),
                company=_clean((raw.get("company") or {}).get("display_name", "")),
                location=_clean((raw.get("location") or {}).get("display_name", "")),
                source="adzuna", url=raw.get("redirect_url", ""), salary=salary,
                description=_clean(raw.get("description", "")), date_posted=(raw.get("created") or "")[:10]))
        return out


class JoobleSource(JobSource):
    """The Jooble API: needs JOOBLE_API_KEY for the region."""

    URL = "https://jooble.org/api/{key}"

    def __init__(self) -> None:
        super().__init__("jooble", "jooble")

    def available(self) -> bool:
        return bool(config.has_jooble())

    def find(self, query: str, where: str, per_query: int) -> list[dict[str, Any]]:
        resp = self._keyed(lambda: requests.post(self.URL.format(key=config.JOOBLE_API_KEY), json={"keywords": query, "location": where},
                                                 timeout=30))
        return [store.new_job(
            id=f"jooble-{raw.get('id')}", title=_clean(raw.get("title", "")), company=_clean(raw.get("company", "")),
            location=_clean(raw.get("location", "")), source=f"jooble/{_clean(raw.get('source', ''))}"[:40],
            url=raw.get("link", ""), salary=_clean(raw.get("salary", "")), description=_clean(raw.get("snippet", "")))
            for raw in resp.json().get("jobs", [])[:per_query]]


def all_sources(max_age_days: int = 0) -> list[JobSource]:
    """Every source the app knows, in the order a search asks them."""
    return [
        Board("jobs.cz", scrapers_cz.jobs_cz, "boards", forget=scrapers_cz.JOBS_CZ.forget, countries=("czechia",)),  # Czech
        Board("prace.cz", scrapers_cz.prace_cz, "boards", forget=scrapers_cz.PRACE_CZ.forget, countries=("czechia",)),  # only
        LinkedInSource(max_age_days),
        Board("remoteok", scrapers_remote.remoteok, "remote", forget=scrapers_remote.forget_remoteok),
        Board("weworkremotely", scrapers_remote.weworkremotely, "remote", forget=scrapers_remote.forget_wwr),
        Board("careers", scrapers_ats.careers, "careers", forget=scrapers_ats.forget, needs=scrapers_ats.load_companies,
              failed=scrapers_ats.failed, in_part=scrapers_ats.read_in_part),
        JoobleSource(),
        AdzunaSource(),
    ]


@functools.cache
def _remote_board_names() -> frozenset[str]:
    return frozenset(s.name for s in all_sources() if s.remote_only)


def is_remote_board(name: str) -> bool:
    """Is a posting's `source` one of the boards that list remote jobs only (`JobSource.remote_only`)?"""
    return name in _remote_board_names()


class SourceChoice:
    """Which kinds of job source a search reads: any combination of the ones Options offers (the Czech
    boards, LinkedIn, the career sites, the remote boards). The search, the weekly run and the main
    screen's chips all read it from here, so they cannot disagree.

    Older settings had one "Job source" value and an "Include remote jobs" switch; they are read as the
    same choice, so nothing changes until the person changes it."""

    KINDS = (("boards", "Czech boards"), ("linkedin", "LinkedIn"), ("careers", "Career sites"), ("remote", "Remote boards"))
    EXTRA = (("adzuna", "Adzuna"), ("jooble", "Jooble"))          # with a key, from the command line
    _LEGACY = {"czech": ("boards", "linkedin", "careers"), "linkedin": ("linkedin",), "careers": ("careers",),
               "remote": ("remote",), "adzuna": ("adzuna",), "jooble": ("jooble",),
               "all": ("boards", "linkedin", "careers", "remote", "adzuna", "jooble")}

    def __init__(self, kinds) -> None:
        wanted = set(kinds or ())
        self._kinds = tuple(key for key, _name in self.KINDS + self.EXTRA if key in wanted)

    @classmethod
    def offered(cls) -> list[dict[str, str]]:
        """The kinds Options lets you pick, in their order: [{key, name}]."""
        return [{"key": key, "name": name} for key, name in cls.KINDS]

    @classmethod
    def known(cls, key) -> bool:
        return any(key == k for k, _name in cls.KINDS + cls.EXTRA)

    @classmethod
    def of(cls, value) -> "SourceChoice":
        """Any way a setting is written, as one choice: a SourceChoice, a list of kinds, or one older word
        ("czech", "all", "linkedin" …; `--source` on the command line). An unknown word reads no source."""
        if isinstance(value, SourceChoice):
            return value
        if isinstance(value, str):
            return cls(cls._LEGACY.get(value, ()))
        return cls(value)

    @classmethod
    def from_options(cls, opts: dict[str, Any]) -> "SourceChoice":
        chosen = opts.get("sources")
        if isinstance(chosen, (list, tuple)) and any(cls.known(k) for k in chosen):
            return cls(chosen)
        source = str(opts.get("source") or "czech")
        kinds = cls._LEGACY.get(source, cls._LEGACY["czech"])
        if opts.get("include_remote") is True and source == "czech":   # the old switch added them to the mixed source only
            kinds += ("remote",)
        return cls(kinds)

    @classmethod
    def from_command_line(cls, source: str, include_remote: bool) -> "SourceChoice":
        """`--source` as typed, and `--include-remote`, which adds the remote boards to any source."""
        return cls(cls.of(source).kinds + (("remote",) if include_remote else ()))

    @property
    def kinds(self) -> tuple[str, ...]:
        return self._kinds

    def names(self) -> list[str]:
        """The names to show, e.g. ["Czech boards", "LinkedIn"]."""
        return [name for key, name in self.KINDS + self.EXTRA if key in self._kinds]

    def includes(self, source: "JobSource") -> bool:
        return source.kind in self._kinds


def sources_for(source="czech", max_age_days: int = 0, country: str = "") -> list[JobSource]:
    """The sources a search uses for Options' "Job source" setting:

      "czech"    jobs.cz + prace.cz + LinkedIn + your companies' career sites (default; the Prague market)
      "linkedin" LinkedIn only
      "remote"   RemoteOK + We Work Remotely (English remote roles)
      "careers"  your companies' career sites (data/companies.json)
      "adzuna"   the Adzuna API (pl/de/gb/..., not Czech)
      "jooble"   the Jooble API (needs a key for the region)
      "all"      every source that is set up

    `max_age_days` limits LinkedIn to recent postings. `country` is where the search is: a board for
    another country only (jobs.cz, prace.cz outside Czechia) is left out, see `left_out`. `source` may
    also be a SourceChoice (or a list of its kinds): then every source of any chosen kind is asked."""
    choice = SourceChoice.of(source)
    return [s for s in all_sources(max_age_days) if choice.includes(s) and s.available() and s.serves(country)]


def left_out(source, country: str) -> list[tuple[list[str], tuple[str, ...]]]:
    """The sources of this setting that a search in `country` does not use, because they are for another
    country: [(their names, the countries they are for)], one entry per set of countries."""
    grouped: dict[tuple[str, ...], list[str]] = {}
    choice = SourceChoice.of(source)
    for s in all_sources():
        if choice.includes(s) and not s.serves(country):
            grouped.setdefault(s.countries, []).append(s.name)
    return [(names, served) for served, names in grouped.items()]
