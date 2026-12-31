"""Shared email access + job-matching helpers (used by Agents 4 and 5).

READ ONLY: connects to your inbox over IMAP with BODY.PEEK, so nothing is ever
marked read, sent, or deleted. For Gmail, use an App Password (not your real
password).
"""
from __future__ import annotations

import email
import hashlib
import imaplib
import re
import ssl
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.header import decode_header
from typing import Any, Callable

from . import config, db, store, textfmt, trouble

# Map an extracted stage → an application status. Never move a job backwards
# (except a decision: "rejected" and "offer" can apply from any status).
STAGE_TO_STATUS = {
    "acknowledged": "waiting",   # they confirmed receipt – still awaiting a decision
    "assessment": "interview",
    "interview": "interview",
    "offer": "offer",
    "rejection": "rejected",
}
DECISIONS = ("rejected", "offer")
RANK = {s: i for i, s in enumerate(store.STATUSES)}


def status_after(current: str, stage: str) -> str:
    """The status a reply of this stage moves an application to, or '' when it leaves it as it is.
    Forward only ("interview" never goes back to "waiting"); a decision applies from any status: a rejection, and an
    offer too – a company that turned you down for one role can offer you another."""
    new = STAGE_TO_STATUS.get(stage, "")
    return new if new and (new in DECISIONS or RANK.get(new, 0) > RANK.get(current, 0)) else ""


def status_from(job: dict[str, Any], reply: dict[str, Any], jobs: list[dict[str, Any]]) -> str:
    """`status_after` for a reply the app filed by itself ({"stage", "company", "role", "received_date"}). An offer
    reopens an application that is rejected or on hold only when it is surely that company's. When it names no role and
    the company made you an offer for another application before it, it is about that one, also when that offer is closed
    by now. (A reply you file yourself needs neither.)"""
    new = status_after(job.get("status", "found"), reply.get("stage", ""))
    if new != "offer" or job.get("status") not in ("rejected", "on_hold"):
        return new
    at = job.get("company", "")
    if reply.get("company") and not surely_same_company(reply["company"], at):
        return ""
    if names_role(reply, job):
        return new
    first = {r["job_id"]: db.received_at(r["received_date"]) for r in db.all_responses() if r["stage"] == "offer"}
    mine = first.get(job["id"]) or db.received_at(reply.get("received_date", ""))      # newest first, so the oldest stays
    made = any(j is not job and (j.get("status") == "offer" or j["id"] in first and first[j["id"]] < mine)
               and surely_same_company(j.get("company", ""), at) for j in jobs)
    return "" if made else new


def status_of(stages: list[str]) -> str:
    """The status an application has from these replies alone, oldest first: 'waiting' when none of them moves it on."""
    status = "waiting"
    for stage in stages:
        status = status_after(status, stage) or status
    return status


def _decode(value: str | None) -> str:
    if not value:
        return ""
    out = []
    try:
        pieces = decode_header(value)
    except Exception:  # noqa: BLE001 - a header nobody can decode is read as it stands
        return str(value)
    for text, enc in pieces:
        if not isinstance(text, bytes):
            out.append(text)
            continue
        try:
            out.append(text.decode(enc or "utf-8", errors="ignore"))
        except LookupError:                  # "unknown-8bit" and other names of no encoding: one such subject ended a whole scan
            out.append(text.decode("utf-8", errors="ignore"))
    return "".join(out)


def _part_text(part: email.message.Message) -> str:
    payload = part.get_payload(decode=True)
    if not payload:
        return ""
    try:
        return payload.decode(part.get_content_charset() or "utf-8", errors="ignore")
    except LookupError:                      # unknown charset name in the header
        return payload.decode("utf-8", errors="ignore")


def html_to_text(html: str) -> str:
    """Readable text of an HTML email (scripts, styles and hidden preheaders dropped)."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html or "", "lxml")
    for tag in soup(["script", "style", "head", "title", "meta"]):
        tag.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    text = soup.get_text(" ")
    lines = [re.sub(r"[ \t\u00a0\u200b\u200c\u200d\ufeff]+", " ", ln).strip() for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def _has_plain_text(msg: email.message.Message) -> bool:
    return any(part.get_content_type() == "text/plain" and _part_text(part).strip()
               for part in (msg.walk() if msg.is_multipart() else [msg]) if not part.is_multipart())


def _body_text(msg: email.message.Message) -> str:
    """The message as plain text. Many ATS mails (Workday, Gem, Greenhouse) are
    HTML only, so the HTML part is used when there is no usable plain part."""
    plain, html = "", ""
    for part in (msg.walk() if msg.is_multipart() else [msg]):
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue
        kind = part.get_content_type()
        if kind == "text/plain" and not plain:
            plain = _part_text(part)
        elif kind == "text/html" and not html:
            html = _part_text(part)
    if plain.strip():
        return plain
    return html_to_text(html) if html.strip() else ""


# Wording that only a rejection uses. Deliberately narrow: it must never fire on
# a confirmation ("unfortunately we cannot reply to every applicant").
_REJECTION = [
    (r"position has (?:now )?been filled|role has (?:now )?been filled|(?:position|role|vacancy) is no longer (?:available|open)"
     r"|pozice (?:již )?byla obsazena", "position_filled"),
    (r"(?:moving|move|proceed(?:ing)?|going) forward with (?:other|another)\b[^.]{0,40}candidate"
     r"|decided to (?:pursue|proceed with|move forward with|go with|continue with) (?:other|another)"
     r"|(?:other|another) candidates? (?:whose|who|that)\b|selected (?:another|a different) candidate"
     r"|rozhodli (?:jsme se )?pro jiného (?:kandidáta|uchazeče)", "went_with_other_candidate"),
    (r"(?:will not|won't|are not|not) be (?:moving|proceeding|progressing|going) (?:forward|further|ahead)"
     r"|(?:not|unable) to (?:move|proceed|progress) (?:forward|further|ahead)? ?with your (?:application|candidacy)"
     r"|decided not to (?:move|proceed|progress|continue)|regret to inform you"
     r"|you (?:have|were) not (?:been )?(?:selected|shortlisted|successful)|your application (?:has not been|was not|will not be) "
     r"(?:successful|selected|shortlisted|progressed|considered further)"
     r"|unfortunately[^.]{0,80}(?:not (?:be )?(?:able to offer|offering|selected|progress|proceed|move)|unsuccessful)"
     r"|bohužel[^.]{0,80}(?:nevybrali|nepostoupil|nebyl[ai]? (?:jste )?vybrán)|litujeme[^.]{0,60}(?:nevybrali|nemůžeme)",
     "no_reason_given"),
]


# A sentence that only explains what *would* mean a rejection ("if you do not hear
# from us ...", "inactive means you were not selected") is not one.
_HYPOTHETICAL = re.compile(
    r"\b(?:if|in the event|in case|whether|either|should you|that means|this means|would mean|may mean|"
    r"serve as|does not mean|pokud|v případě)\b", re.IGNORECASE)


def rejection_wording(text: str) -> str:
    """A rejection category if the text clearly says the application was turned
    down, else ''. Used as a safety net next to the model's own reading."""
    flat = re.sub(r"\s+", " ", (text or "").replace("\u2019", "'").replace("\u2018", "'"))   # "haven’t" as "haven't"
    for pattern, category in _REJECTION:
        for m in re.finditer(pattern, flat, re.IGNORECASE):
            start = max(flat.rfind(". ", 0, m.start()), flat.rfind("! ", 0, m.start()), flat.rfind("? ", 0, m.start())) + 1
            end = flat.find(". ", m.end())
            sentence = flat[start:end if end != -1 else len(flat)]
            if not _HYPOTHETICAL.search(sentence):
                return category
    return ""


@dataclass(frozen=True)
class Fetched:
    """The messages one fetch read, and what it could not read (a folder, the second mailbox) as warnings:
    the fetch goes on without them, and the scan says so at its end."""
    messages: list[dict[str, Any]]
    warnings: tuple[str, ...] = ()


SERVER_TIMEOUT = 60.0       # seconds a mail server gets for one answer


UNTRUSTED = ("Couldn't connect safely: the mail server's certificate is not trusted, so the app did not send your "
             "password. The certificate may come from no known authority, have expired, or not match the server name you typed. "
             "Check the server name, or try again on another network.")


def tls_context() -> ssl.SSLContext:
    """The checks every mail connection makes: the server's certificate must be valid and must name that server.
    Python's IMAP default checks neither, so anyone on the same network could pose as the server. The authorities
    come from certifi, which the app carries: the built app's own OpenSSL looks for them in a folder only Homebrew makes."""
    import certifi
    return ssl.create_default_context(cafile=certifi.where())


def untrusted(error: BaseException) -> bool:
    """True when a connection failed because the server's certificate did not pass `tls_context`'s checks."""
    return isinstance(error, ssl.SSLCertVerificationError)


def network_fault(error: BaseException) -> bool:
    """Whether a scan failed on the way to the mail server (name, connection, time, TLS, no route), not in the app or
    on the disk."""
    import errno
    import socket
    return isinstance(error, (socket.gaierror, ConnectionError, TimeoutError, ssl.SSLError)) or (
        isinstance(error, OSError) and error.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.ENETDOWN, errno.EHOSTDOWN))


def _read_box(box: dict, number: int, since: str, all_folders: bool) -> "Fetched":
    """One mailbox read; an error that leaves it carries the server it was about (`mail_host`), so what the scan says
    names that mailbox's server, not always the first one's (#67)."""
    try:
        return read_mailbox(box["user"], box["password"], since, all_folders, host=box.get("host", ""))
    except Exception as e:
        try:
            e.mail_host = box.get("host", "") or config.imap_host(number)
        except AttributeError:                  # an error that takes no attribute: the caller falls back to the first server
            pass
        raise


def mail_host_of(error: BaseException) -> str:
    """The server of the mailbox an error of a scan came from (the first mailbox's when it is not known)."""
    return str(getattr(error, "mail_host", "") or config.imap_host(1))


def scan_problem(error: BaseException, host: str) -> str:
    """What to say when an email scan fails: the cause in words, never "check your connection" for every fault."""
    import socket
    if untrusted(error):
        return UNTRUSTED
    if isinstance(error, socket.gaierror):
        return f"The mail server “{host}” could not be found. Check its name in the Welcome card, and your internet connection."
    if isinstance(error, TimeoutError):
        return "The mail server did not answer in time. Try again later."
    if isinstance(error, ConnectionRefusedError):
        return f"The mail server “{host}” refused the connection. Check its name in the Welcome card."
    if network_fault(error):
        return "The mail server could not be reached. Check your internet connection and try again."
    return "A fault in the app stopped it (a full or missing disk counts too). It is written in the log of problems."


def _open(host: str, timeout: float) -> imaplib.IMAP4_SSL:
    """A connection to the mail server, made only after its certificate passed the checks."""
    return imaplib.IMAP4_SSL(host or config.imap_host(1), config.IMAP_PORT, timeout=timeout, ssl_context=tls_context())


class Mailbox:
    """One mailbox, opened read-only. Use it with `with`: it signs out at the end, also after an error.

    Read-only by design: `open()` always opens a folder read-only and `message()` always reads
    with PEEK, so nothing is marked, moved or changed. The class has no way to write.
    `connect` makes the connection to the server (tests pass a stand-in)."""

    # The most of one message read: a mail with a big attachment is read only up to here, never whole into memory.
    # Its text comes before the attachments, so the reply is still read; what is cut off is never looked at.
    MAX_MESSAGE_BYTES = 2_000_000
    # PEEK never marks the mail as read; "<0.N>" asks the server for the message's first N bytes only
    FETCH = f"(BODY.PEEK[]<0.{MAX_MESSAGE_BYTES}>)"

    def __init__(self, user: str, password: str, host: str = "", timeout: float = SERVER_TIMEOUT,
                 connect: Callable[[], Any] | None = None) -> None:
        self.user = user
        self._password, self._host, self._timeout = password, host, timeout
        self._connect = connect or (lambda: _open(self._host, self._timeout))
        self._imap: Any = None
        self.warnings: list[str] = []      # folders `recent` could not read

    def __enter__(self) -> "Mailbox":
        # a time limit on every step: a server that stops answering ends the scan with an error, not holds it for ever
        self._imap = self._connect()
        try:
            self._imap.login(self.user, self._password)
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        try:
            if self._imap is not None:
                self._imap.logout()
        except Exception:  # noqa: BLE001 - the connection is gone either way
            pass
        self._imap = None

    def folders(self) -> dict[str, str]:
        """The provider's "all mail" and "spam" folders, whatever they are called
        (their names depend on the account's language), found by their IMAP flags."""
        found: dict[str, str] = {}
        try:
            _typ, lines = self._imap.list()
        except Exception:  # noqa: BLE001
            return found
        for line in lines or []:
            raw = line.decode("ascii", "replace") if isinstance(line, bytes) else str(line)
            name = raw.split(' "/" ', 1)[-1].strip() if ' "/" ' in raw else ""
            if not name:
                continue
            if "\\All" in raw:
                found["archive"] = name
            elif "\\Junk" in raw or "\\Spam" in raw:
                found["spam"] = name
        return found

    def open(self, folder: str) -> None:
        """Open a folder, always read-only."""
        self._imap.select(folder, readonly=True)

    def since(self, since: str) -> list[bytes]:
        """The numbers of the messages in the open folder from that day on ("07-Sep-2026")."""
        _typ, data = self._imap.search(None, f'(SINCE "{since}")')
        return _numbers(data)

    def archive_only(self, since: str) -> list[bytes]:
        """Gmail: the archived messages from that day on that are in no other folder we read or wrote."""
        day, month, year = since.split("-")
        after = f"{year}/{_MONTHS.index(month) + 1:02d}/{int(day):02d}"
        _typ, data = self._imap.search(None, "X-GM-RAW", f'"-in:inbox -in:sent -in:drafts -in:chats after:{after}"')
        return _numbers(data)

    def message(self, num, folder: str) -> dict[str, Any] | None:
        """One message of the open folder, read without marking it, at most its first `MAX_MESSAGE_BYTES`."""
        _typ, msg_data = self._imap.fetch(num, self.FETCH)
        if not msg_data or not isinstance(msg_data[0], tuple):
            return None
        try:
            return _message(msg_data[0][1], num, self.user, folder)
        except Exception as e:  # noqa: BLE001 - one message that cannot be taken apart is left out; the others are still read
            trouble.note("reading one message of the mailbox", RuntimeError(type(e).__name__))
            return None

    def recent(self, since: str, all_folders: bool = False) -> list[dict[str, Any]]:
        """Recent messages: the Inbox, and with all_folders also archived mail and spam (not Sent or
        Drafts, and nothing you wrote yourself). A folder that cannot be opened is a warning."""
        out: list[dict[str, Any]] = []
        seen: set[str] = set()

        def take(folder: str, numbers, own_too: bool = False) -> None:
            for num in reversed(numbers):            # newest first
                item = self.message(num, folder)
                if item and item["msg_id"] not in seen and (own_too or self.user.lower() not in item["sender"].lower()):
                    seen.add(item["msg_id"])
                    out.append(item)

        self.open("INBOX")
        take("inbox", self.since(since), own_too=True)  # the Inbox keeps mail you sent to yourself too
        if all_folders:
            extra = self.folders()
            if extra.get("archive"):
                try:
                    self.open(extra["archive"])
                    try:
                        numbers = self.archive_only(since)
                    except imaplib.IMAP4.error:
                        numbers = self.since(since)
                    take("archive", numbers)
                except imaplib.IMAP4.error:
                    self.warnings.append(f"The archive folder of {self.user} could not be read.")
            if extra.get("spam"):
                try:
                    self.open(extra["spam"])
                    take("spam", self.since(since))
                except imaplib.IMAP4.error:
                    self.warnings.append(f"The spam folder of {self.user} could not be read.")
        return out


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def imap_date(when) -> str:
    """A day as IMAP wants it ("07-Sep-2026"): English month names, never the Mac's language ("lis" in Czech, #74)."""
    return f"{when.day:02d}-{_MONTHS[when.month - 1]}-{when.year}"


def _stable_id(msg, user: str) -> str:
    """An id for a mail without a Message-ID: the same from scan to scan (a message number changes as mail comes and
    goes, so it could name another mail later, #74)."""
    said = "\n".join(_decode(msg.get(k)) for k in ("From", "Date", "Subject")) + "\n" + _body_text(msg)[:400]
    return f"made-{user}-{hashlib.sha256(said.encode('utf-8', 'replace')).hexdigest()[:24]}"


def _message(raw: bytes, num, user: str, folder: str) -> dict[str, Any]:
    msg = email.message_from_bytes(raw)
    given = _decode(msg.get("Message-ID"))
    return {
        "msg_id": given or _stable_id(msg, user),
        # what versions before #74 saved for a mail without a Message-ID: its number in the folder, which may name
        # another mail by now; only for recognising a mail read before the upgrade (agent5_responses)
        "old_id": "" if given else f"num-{user}-{folder}-{num.decode()}",
        "date": _decode(msg.get("Date")),
        "sender": _decode(msg.get("From")),
        "subject": _decode(msg.get("Subject")),
        "body": _body_text(msg),
        "was_html_only": not _has_plain_text(msg),
        "mailbox": user,
        "folder": folder,
    }


def _numbers(data) -> list[bytes]:
    """The message numbers of a search answer; a server that answers with nothing found nothing."""
    return data[0].split() if data and isinstance(data[0], (bytes, bytearray)) else []


def try_login(user: str, password: str, timeout: float = 8.0, host: str = "") -> dict[str, Any]:
    """Sign in to the mailbox and out again, to learn whether the address and password work.

    {ok: True} when they do; {ok: False, msg, field} when the server refused them (field "password") or its
    certificate is not trusted (field "server"); {ok: None, msg} when the server could not be reached, which says
    nothing about the password. Read-only: no folder is opened. The password is never part of a message."""
    try:
        imap = _open(host, timeout)
    except ssl.SSLCertVerificationError:
        return {"ok": False, "msg": UNTRUSTED, "field": "server"}     # not saved: the server is not the one it claims to be
    except (OSError, imaplib.IMAP4.error) as e:          # the cause in words, as a scan says it
        cause = (scan_problem(e, host) if network_fault(e) else "The mail server could not be reached.") if isinstance(e, OSError) \
            else "The mail server did not answer as a mail server does."
        return {"ok": None, "msg": cause + " The password was not tried."}
    try:
        imap.login(user, password)
    except imaplib.IMAP4.error:
        return {"ok": False, "field": "password",
                "msg": "The mail server refused this address and password. Check both. Most providers want a "
                       "separate app password for a program, not the one you sign in with."}
    except OSError:
        return {"ok": None, "msg": "The connection to the mail server was lost, so the password was not tried."}
    finally:
        try:
            imap.logout()
        except Exception:  # noqa: BLE001 - already closed
            pass
    return {"ok": True, "msg": ""}


def read_mailbox(user: str, password: str, since: str, all_folders: bool = False, host: str = "") -> Fetched:
    """Recent messages of one mailbox (see `Mailbox.recent`); it is signed out of at the end."""
    with Mailbox(user, password, host) as box:
        return Fetched(box.recent(since, all_folders), tuple(box.warnings))


def fetch_recent(lookback_days: int | None = None, all_folders: bool | None = None) -> Fetched:
    """Recent messages from the job mailbox, plus the optional second mailbox.

    A problem with the main mailbox is an error. A problem with the second one
    is only a warning: the scan goes on with the main mailbox."""
    boxes = config.mailboxes()
    if not boxes:
        raise RuntimeError(
            "No mailbox is connected. Add your job email in the app's Account card."
        )
    days = lookback_days if lookback_days is not None else config.IMAP_LOOKBACK_DAYS
    since = imap_date(datetime.now() - timedelta(days=days))
    if all_folders is None:
        all_folders = config.ui_settings().get("scan_all_folders") is True
    main = _read_box(boxes[0], 1, since, all_folders)
    out, warnings = list(main.messages), list(main.warnings)
    seen = {m["msg_id"] for m in out}
    for box in boxes[1:]:
        try:
            extra = _read_box(box, 2, since, all_folders)
        except imaplib.IMAP4.error:
            warnings.append(f"Couldn't sign in to {box['user']}: check its password in the Account card.")
            continue
        except OSError as e:
            if not network_fault(e):
                trouble.note("the second mailbox", type(e).__name__)       # the message points to the log of problems
            warnings.append(f"{box['user']}: {scan_problem(e, box.get('host', '') or config.imap_host(2))}")
            continue
        out += [m for m in extra.messages if m["msg_id"] not in seen]     # the same mail delivered to both
        seen.update(m["msg_id"] for m in extra.messages)
        warnings += extra.warnings
    return Fetched(out, tuple(warnings))


# The legal form of a company and words around it ("Acme Corp", "Alfa spol. s r.o.", "Beta LLC"): never part of
# what tells two companies apart. One list for the key and for the name words: when they differed, "Alfa spol.
# s r.o." and "Beta spol. s r.o." shared the word "spol" and counted as one company, and so did two "… Corp"s.
LEGAL_WORDS = {"the", "group", "ltd", "limited", "inc", "incorporated", "corp", "corporation", "llc", "plc", "gmbh", "mbh",
               "sro", "spol", "sa", "se", "ag", "co", "bv", "nv", "oy", "srl", "spa", "sarl", "pte", "pty", "kft", "zrt"}


def words_of(text: str) -> list[str]:
    """The words of three letters or more of a name, a subject or a mail, in order, as names are compared: without
    accents, so "Dvořák" and "Dvorak" are one word."""
    return [w for w in textfmt.words(text) if len(w) >= 3]


def company_tokens(company: str) -> set[str]:
    """The words of a company's name that can tell it apart from another (three letters or more, no legal form)."""
    tokens = words_of(company)
    return {t for t in tokens if t not in LEGAL_WORDS and t not in {"and", "czech", "com"}}


# Words many company names share. Two names that have only such words in common are two companies
# ("Good Data" and "NTT DATA", "Deutsche Bank" and "Deutsche Börse"), unless one is the other plus more.
GENERIC_COMPANY_WORDS = {
    "data", "systems", "system", "software", "solutions", "solution", "technologies", "technology", "tech", "services", "service",
    "bank", "banka", "consulting", "consultants", "international", "global", "digital", "labs", "lab", "holding", "holdings",
    "europe", "european", "prague", "praha", "czechia", "republic", "company", "partners", "capital", "energy", "health", "media",
    "network", "networks", "engineering", "industries", "research", "robotics", "analytics", "cloud", "security", "finance",
    "financial", "insurance", "pharma", "automotive", "logistics", "telecom", "mobile", "games", "studio", "studios", "design",
    "management", "central", "eastern", "deutsche", "ceska", "national", "united", "first", "new", "one", "career", "careers",
    "jobs", "recruitment", "staffing", "personnel", "innovation", "innovations", "development", "business", "enterprise",
    "enterprises", "trading", "investments", "ventures", "aktiengesellschaft",
    # words of job titles that also stand in company names ("Reed Specialist Recruitment", "NN Digital Hub"):
    # a reply about an "IT Support Specialist" role is not from that company
    "specialist", "specialists", "support", "hub", "academy", "talent", "people", "team", "experts", "professionals",
}


def same_company(a: str, b: str) -> bool:
    """Are these two names the same company? Equal once spacing, accents and legal forms are
    ignored; or they share a word that is really a name; or, when all they share is a common
    word, one name is the other with more added ("Data Systems" and "Data Systems Europe")."""
    na, nb = norm_company(a), norm_company(b)
    if na and na == nb:
        return True
    ta, tb = company_tokens(a), company_tokens(b)
    shared = ta & tb
    if not shared:
        return False
    return bool(shared - GENERIC_COMPANY_WORDS) or ta <= tb or tb <= ta


def surely_same_company(a: str, b: str) -> bool:
    """Are these two names surely one company? Equal once spacing, accents and legal forms are ignored, or every word
    of one name is in the other ("Acme" and "Acme Robotics s.r.o."). Stricter than `same_company`, where one shared
    word that is a name is enough ("Red Hat" and "Red Bull Racing"): for when two jobs must count as one company."""
    na = norm_company(a)
    if na and na == norm_company(b):
        return True
    ta, tb = company_tokens(a), company_tokens(b)
    return bool(ta and tb) and (ta <= tb or tb <= ta)


def norm_company(company: str) -> str:
    """A stable identity key for a company name, even when it has no usable
    tokens (e.g. "HP Inc." -> "hp", "NN Group" -> "nn"). Accents, brackets,
    spacing and the usual legal suffixes are ignored, so "Valeo" and
    "Valeo s.r.o.", or "CSOB" and "ČSOB (KBC)", collapse together."""
    text = textfmt.fold(company)
    text = re.sub(r"\([^)]*\)", " ", text)            # "ČSOB (KBC)" is the same company as "CSOB"
    # dotted Czech legal forms would otherwise survive as loose letters
    text = re.sub(r"\bs\.\s*r\.\s*o\.?", " sro ", text)
    text = re.sub(r"(?<=\S)[\s,]+a\.\s*s\.?(?=[\s,]|$)", " ", text)   # trailing "a.s." only
    words = re.findall(r"[a-z0-9]+", text)
    kept = [w for w in words if w not in LEGAL_WORDS]
    return "".join(kept or words)


def job_of_company(company: str, jobs: list[dict[str, Any]], role: str = "") -> dict[str, Any] | None:
    """The tracked job surely at this company that a reply is most likely about: the title closest to the role it names,
    then `_likelier` (an application before a lead). None when the name has no word to match by, or no job is at it: one
    that only shares a word with the name ("Red Bull Racing" for "Red Hat") is another company's."""
    if not company_tokens(company):
        return None
    return _closest(company, role, [j for j in jobs if surely_same_company(company, j.get("company", ""))])


def _closest(company: str, role: str, jobs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Of these jobs, one surely at this company first, then the title closest to the role, then `_likelier`."""
    wanted = _role_words(role, company)
    return max(jobs, default=None, key=lambda j: (surely_same_company(company, j.get("company", "")),
                                                  len(wanted & _role_tokens(j.get("title", ""))), _likelier(j)))


def sender_domain(sender: str) -> str:
    """The domain of a From line ("Anna <anna@hr.acme.com>" -> "hr.acme.com"), lower case."""
    return re.sub(r"[^a-z0-9.]", "", (sender or "").lower().split("@")[-1].split(">")[0])


# Signals that an email is about a job application (EN + CZ), and ATS/recruiting
# sender domains. Used as a cheap pre-filter before spending an LLM call.
_APP_KEYWORDS = [
    "application", "position", "vacancy", "role", "interview", "candidate",
    "we regret", "unfortunately", "thank you for applying", "your cv", "your resume",
    "recruit", "hiring", "job offer", "assessment", "screening", "shortlist",
    "pozice", "přihláš", "životopis", "výběrové řízení", "litujeme", "děkujeme za",
    "pohovor", "nábor", "uchazeč",
]
_ATS_DOMAINS = [
    "greenhouse.io", "workable.com", "lever.co", "smartrecruiters.com", "recruitee.com",
    "teamio", "jobs.cz", "prace.cz", "jobs2web", "successfactors", "myworkday",
    "linkedin.com", "ashbyhq.com", "jobvite.com", "icims.com", "eu.jobs",
]


# Subjects/senders that look like alerts, digests, or confirmations – NOT replies
# to a specific application. Checked before the positive signals.
_NEGATIVE = [
    "new jobs", "jobs posted", "new job opportunit", "job opportunities at",
    "jobs for you", "recommended for you", "recommended jobs", "job alert",
    "job digest", "newsletter", "unsubscribe to stop", "account confirmation",
    "api key", "api account", "verify your email", "confirm your email",
    "cheat code", "weekly", "new matches", "jobs matching",
    "nových nabídek", "nabídek práce", "nabídky práce", "potvrďte svůj e-mail",        # job-board alerts and sign-up mail
    "one-time password", "verification code", "reset your password", "account created", "account creation",
]
_NEGATIVE_SENDERS = ["jobnotification", "jobs2web", "noreply@linkedin", "no-reply@linkedin",
                     "3scale", "newsletter", "digest@"]


# Marks of mail sent to a whole list, and of senders no person writes from.
_BULK = re.compile(r"unsubscribe|odhl[aá]sit|odhl[aá]šen|view (this email |it )?in (your |a )?browser|zobrazit v prohl[ií]že[cč]i"
                   r"|manage (your )?(email )?preferences|email preferences", re.IGNORECASE)
_AUTOMATED_SENDER = re.compile(r"(^|[<\s\"'])(no[-_.]?reply|do[-_.]?not[-_.]?reply|noreply|notifications?|notifikace|statements?"
                               r"|billing|invoices?|receipts?|marketing|news|promo|offers?|info|mailer)[^@\s]*@|@(notifikace|notifications?"
                               r"|news|newsletter|mail|email|e|em|marketing|info|promo)\.", re.IGNORECASE)


def names_tracked_company(sender: str, subject: str, jobs: list[dict[str, Any]]) -> bool:
    """Does the sender or the subject name a company you track, by a word that is really its name?

    A word many companies share ("international", "data", "praha") names nobody: an advert for an
    international conference is not from International SOS. A name made only of such words counts
    when all of it is there. A name too short to be a word ("HP") counts when it is the sender's domain."""
    words = set(words_of(f"{sender} {subject}"))
    labels = set(sender_domain(sender).split(".")[:-1])
    for job in jobs:
        tokens = company_tokens(job.get("company", ""))
        own = tokens - GENERIC_COMPANY_WORDS
        if own & words or (tokens and not own and tokens <= words):
            return True
        short = norm_company(job.get("company", ""))
        if not tokens and len(short) >= 2 and short in labels:
            return True
    return False


def looks_like_application(sender: str, subject: str, body: str,
                          jobs: list[dict[str, Any]]) -> bool:
    """Cheap heuristic: is this email plausibly a reply to a specific application?

    Decides what is worth a question to Claude, so it must let every real reply
    through and keep advertising out:
    - obvious alerts, digests and sign-up mail are rejected first, even from a
      company you track ("New SAP Jobs Posted" is an alert, not a reply);
    - mail from a recruiting system passes;
    - mail whose sender or subject names a company you track passes when it
      talks about an application, and also without such words when a person
      wrote it (a recruiter's "are you free on Tuesday?"). Automatic mail from
      that company with no such words is a statement or an advert;
    - any other mail needs application words and must not be list mail.
    A company's name deep in the text is not enough: shops and newsletters
    mention brands and cities all the time.
    """
    low_sender = sender.lower()
    subj = subject.lower()
    if any(n in subj for n in _NEGATIVE) or any(n in low_sender for n in _NEGATIVE_SENDERS):
        return False
    if any(d in low_sender for d in _ATS_DOMAINS):
        return True
    hay = f"{subject} {(body or '')[:1500]}".lower()
    worded = any(k in hay for k in _APP_KEYWORDS)
    listed = bool(_BULK.search(body or ""))
    if names_tracked_company(sender, subject, jobs):
        return worded or not (listed or _AUTOMATED_SENDER.search(sender or ""))
    return worded and not listed


# Generic words that appear in many job titles – ignored when disambiguating
# which role at a company an email is about.
_ROLE_STOP = {
    "and", "the", "for", "with", "our", "you", "your", "are", "per", "job", "jobs",
    "role", "roles", "position", "positions", "team", "new", "work", "remote", "hybrid",
    "praha", "prague", "czech", "republic", "application", "received", "thank", "thanks",
    "applying", "apply", "re", "fwd", "has", "been", "update", "status",
}


def _role_tokens(text: str) -> set[str]:
    return {t for t in words_of(text) if t not in _ROLE_STOP}


def _role_words(text: str, company: str) -> set[str]:
    """The words of a role or a subject that can tell this company's postings apart: its own name is none of them."""
    return _role_tokens(text) - company_tokens(company)


def names_role(reply: dict[str, Any], job: dict[str, Any]) -> bool:
    """Does this reply say which role it is about, by the role read from it or by this job's title in its subject?"""
    return bool(str(reply.get("role") or "").strip()
                or _role_words(reply.get("subject", ""), job.get("company", "")) & _role_tokens(job.get("title", "")))


def _likelier(job: dict[str, Any]) -> tuple[int, int, str]:
    """When an email names no role and the company has several postings in the list, which one
    it is most likely about: a job you applied to before one you did not; among those, the one
    still open and furthest along (the company's next email continues that conversation, not a
    different application); then the one touched most recently. A rejected one comes last."""
    status = job.get("status", "found")
    applied = status in store.APPLICATION_STATUSES
    open_rank = 0 if status == "rejected" else RANK.get(status, 0)
    return (1 if applied else 0, open_rank if applied else 0, str(job.get("last_update") or ""))


def match_job(sender: str, subject: str, body: str, jobs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Best-effort match an email to a tracked job.

    Word-level (not substring), and by words that are really the company's name. A company name found in the sender/subject counts
    far more than one found only deep in the body (so an Outlook/"Microsoft 365"
    footer in a Valeo email can't hijack the match). Among jobs at the same
    company, the one whose title best matches the subject wins – so "Application
    received for SW Tool Developer" links to that exact role, not a sibling
    posting at the same company. For the same company and role, an application comes
    before a lead, then the one furthest along and newest (`_likelier`), wherever it is in the list.
    """
    strong = set(words_of(f"{sender} {subject}"))
    weak = set(words_of((body or "")[:1500]))
    # words of the company's own name are not role words: "Interview with Brightline Robotics" must not
    # pick the company's "Robotics Software Engineer" posting. The sender's address shows the name.
    domain = sender_domain(sender).rsplit(".", 1)[0].replace(".", "")
    subj_role = {t for t in _role_tokens(subject) if t not in domain}
    found: list[dict[str, Any]] = []                  # each job the mail names
    score: dict[str, tuple[int, int]] = {}            # how strongly the mail names each of their company names
    for job in jobs:
        toks = company_tokens(job.get("company", ""))
        if not toks:
            continue
        # A word many companies share ("data", "international", "praha") names nobody: one of the
        # name's own words must be there, or, for a name made only of such words, all of it.
        own = toks - GENERIC_COMPANY_WORDS
        if own:
            if not own & (strong | weak):
                continue
        elif not toks <= (strong | weak):
            continue
        in_strong = len(toks & strong)
        in_weak = len(toks & weak)
        found.append(job)
        score[job.get("company", "")] = (1 if in_strong else 0, in_strong * 3 + in_weak)
    # the jobs at one company share its best score: a longer name ("Acme Robotics s.r.o.") must not put a lead before
    # your application at "Acme" – but "Red Bull Racing" is not "Red Hat". Once per name, so one company's many jobs
    # stay linear. Among them the role in the subject decides, then `_likelier`.
    group = {name: max(s for other, s in score.items() if surely_same_company(name, other)) for name in score}
    return max(found, default=None, key=lambda job: (
        *group[job.get("company", "")], len(_role_tokens(job.get("title", "")) & subj_role), _likelier(job)))


def best_job_for_company_role(company: str, subject: str, jobs: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the tracked job that best fits a KNOWN company + an email subject.

    Used to re-link stored responses (whose company was already extracted) to the
    right job: among that company's postings, choose the title closest to the
    subject. Returns None if the company isn't tracked.
    """
    if not company_tokens(company):
        return None
    return _closest(company, subject, [j for j in jobs if same_company(company, j.get("company", ""))])
