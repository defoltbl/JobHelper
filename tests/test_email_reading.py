"""Reading reply emails: HTML-only messages, rejection wording, and the repair
of replies an older version filed wrongly."""
from email.message import EmailMessage

import pytest

from jobhelper import agent5_responses, config, db, email_client, llm, store

REJECT_HTML = """<html><head><style>p{color:red}</style><title>Update</title></head><body>
<p>Hello Alex,</p><p>Thank you for your interest in our <b>QA&nbsp;Engineer</b> position.<br>
We are moving forward with other candidates at this time.</p><script>track()</script></body></html>"""


def _html_only(html=REJECT_HTML):
    msg = EmailMessage()
    msg.set_content(html, subtype="html")
    return msg


# ── body extraction ─────────────────────────────────────────────────────────
def test_html_only_email_is_read_as_text():
    text = email_client._body_text(_html_only())
    assert "moving forward with other candidates" in text and "QA Engineer" in text
    assert "track()" not in text and "color:red" not in text and "<p>" not in text
    assert email_client._has_plain_text(_html_only()) is False


def test_plain_part_is_preferred_when_present():
    msg = EmailMessage()
    msg.set_content("Plain version of the message.")
    msg.add_alternative("<p>HTML version</p>", subtype="html")
    assert email_client._body_text(msg).strip() == "Plain version of the message."
    assert email_client._has_plain_text(msg) is True


def test_empty_plain_part_falls_back_to_html():
    msg = EmailMessage()
    msg.set_content("   \n")
    msg.add_alternative("<p>We regret to inform you.</p>", subtype="html")
    assert "regret to inform you" in email_client._body_text(msg)


def test_attachments_are_not_read_as_the_body():
    msg = EmailMessage()
    msg.set_content("<p>See attachment</p>", subtype="html")
    msg.add_attachment("secret notes", filename="notes.txt")
    assert email_client._body_text(msg) == "See attachment"


# ── rejection wording ───────────────────────────────────────────────────────
@pytest.mark.parametrize("text, category", [
    ("We wanted to inform you that this role has now been filled.", "position_filled"),
    ("We are moving forward with other candidates at this time.", "went_with_other_candidate"),
    ("Unfortunately, we have made the decision to move forward with other candidates whose experience fits.", "went_with_other_candidate"),
    ("At this time, we will be progressing with other candidates whose background fits better.", "went_with_other_candidate"),
    ("We regret to inform you that we have decided not to move forward with your candidacy.", "no_reason_given"),
    ("After careful consideration, we decided not to continue with you in this hiring process.", "no_reason_given"),
    ("Unfortunately, we will not be moving forward with your application.", "no_reason_given"),
    ("Bohužel jsme Vás nevybrali do dalšího kola.", "no_reason_given"),
])
def test_clear_rejections_are_recognised(text, category):
    assert email_client.rejection_wording(text) == category


@pytest.mark.parametrize("text", [
    "Thank you for applying. Unfortunately we cannot reply to every applicant individually.",
    "If you do not hear from us in the next couple of weeks, please allow this email to serve as a notification "
    "that you were not selected for an initial interview.",
    "If you see the job moved to an inactive state, that means the position is either no longer open, "
    "you withdrew from consideration, or you were not selected for the role.",
    "We received your application. If your profile matches we will move forward and contact you.",
    "Please share your feedback about your interview experience.",
    "",
])
def test_confirmations_and_hypotheticals_are_not_rejections(text):
    assert email_client.rejection_wording(text) == ""


@pytest.mark.parametrize("left, right", [("CSOB", "ČSOB (KBC)"), ("Skoda Auto", "Škoda Auto a.s."), ("TDSYNNEX", "TD SYNNEX")])
def test_company_key_ignores_accents_brackets_and_spacing(left, right):
    assert email_client.norm_company(left) == email_client.norm_company(right)


# ── scanning ────────────────────────────────────────────────────────────────
def _mail(msg_id, body, subject="An update on your application", html_only=True):
    return {"msg_id": msg_id, "date": "Mon, 5 Oct 2026 10:00:00 +0200", "sender": "acme@myworkday.com",
            "subject": subject, "body": body, "was_html_only": html_only}


def test_scan_overrides_a_vague_reading_when_the_text_is_a_rejection(isolate_data, monkeypatch):
    jobs = [store.new_job(id="acme", title="QA Engineer", company="Acme", status="waiting")]
    monkeypatch.setattr(email_client, "fetch_recent", lambda days=None: email_client.Fetched([
        _mail("<1@x>", "Hello, we are moving forward with other candidates at this time.")]))
    monkeypatch.setattr(email_client, "looks_like_application", lambda *a, **k: True)
    monkeypatch.setattr(email_client, "match_job", lambda *a, **k: jobs[0])
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"is_response": True, "stage": "other", "company": "Acme",
                                                          "summary": "A status update."})
    stats = agent5_responses.process_inbox(jobs)
    assert stats.rejections == 1 and jobs[0]["status"] == "rejected"
    rec = db.all_responses()[0]
    assert (rec["stage"], rec["rejection_category"]) == ("rejection", "went_with_other_candidate")


def test_scan_keeps_the_models_reading_for_a_real_confirmation(isolate_data, monkeypatch):
    jobs = [store.new_job(id="acme", title="QA Engineer", company="Acme", status="waiting")]
    monkeypatch.setattr(email_client, "fetch_recent", lambda days=None: email_client.Fetched([
        _mail("<1@x>", "Thank you for applying. Unfortunately we cannot reply to everyone.")]))
    monkeypatch.setattr(email_client, "looks_like_application", lambda *a, **k: True)
    monkeypatch.setattr(email_client, "match_job", lambda *a, **k: jobs[0])
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"is_response": True, "stage": "acknowledged", "company": "Acme"})
    agent5_responses.process_inbox(jobs)
    assert db.all_responses()[0]["stage"] == "acknowledged" and jobs[0]["status"] == "waiting"


# ── repairing what was misread ──────────────────────────────────────────────
def _stored(msg_id, stage, job_id="acme", company="Acme"):
    db.upsert_response({"msg_id": msg_id, "job_id": job_id, "company": company, "stage": stage,
                        "received_date": "Mon, 5 Oct 2026 10:00:00 +0200", "summary": "no details in the body"})
    db.mark_seen(msg_id)


def test_repair_turns_misread_updates_into_rejections_without_the_model(isolate_data, monkeypatch):
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: pytest.fail("the repair must not use Claude"))
    monkeypatch.setattr(llm, "ask", lambda *a, **k: pytest.fail("the repair must not use Claude"))
    jobs = [store.new_job(id="acme", title="QA Engineer", company="Acme", status="waiting"),
            store.new_job(id="beta", title="Dev", company="Beta", status="waiting")]
    _stored("<rej@x>", "other")
    _stored("<ack@x>", "acknowledged", job_id="beta", company="Beta")
    emails = [_mail("<rej@x>", "We wanted to inform you that this role has now been filled."),
              _mail("<ack@x>", "Thank you for applying to Beta. We will review your application.")]
    stats = agent5_responses.repair_unread_bodies(jobs, emails)
    assert stats == {"rejections_found": 1, "jobs_rejected": 1, "requeued": 0}
    by = {r["msg_id"]: r for r in db.all_responses()}
    assert (by["<rej@x>"]["stage"], by["<rej@x>"]["rejection_category"]) == ("rejection", "position_filled")
    assert by["<ack@x>"]["stage"] == "acknowledged"
    assert jobs[0]["status"] == "rejected" and "re-reading" in jobs[0]["notes"]
    assert jobs[1]["status"] == "waiting"


def test_repair_requeues_what_only_the_model_can_judge(isolate_data, monkeypatch):
    monkeypatch.setattr(email_client, "looks_like_application",
                        lambda sender, subject, body, jobs: "application" in body)
    _stored("<other@x>", "other")
    db.mark_seen("<skipped@x>")
    db.mark_seen("<newsletter@x>")
    emails = [_mail("<other@x>", "Your interview feedback survey."),
              _mail("<skipped@x>", "About your application: please pick a time."),
              _mail("<newsletter@x>", "Our quarterly product news."),
              _mail("<plain@x>", "We regret to inform you ...", html_only=False)]
    stats = agent5_responses.repair_unread_bodies([], emails)
    assert stats["requeued"] == 2 and stats["rejections_found"] == 0
    assert not db.is_seen("<other@x>") and not db.is_seen("<skipped@x>") and db.is_seen("<newsletter@x>")


def test_repair_leaves_emails_that_were_read_correctly(isolate_data):
    jobs = [store.new_job(id="acme", title="QA", company="Acme", status="waiting")]
    _stored("<plain@x>", "other")
    stats = agent5_responses.repair_unread_bodies(
        jobs, [_mail("<plain@x>", "We regret to inform you that ...", html_only=False)])
    assert stats == {"rejections_found": 0, "jobs_rejected": 0, "requeued": 0}
    assert jobs[0]["status"] == "waiting"


def test_unmark_seen_counts_only_what_was_there(isolate_data):
    db.mark_seen("<a@x>")
    assert db.unmark_seen(["<a@x>", "<never@x>"]) == 1
    assert db.unmark_seen([]) == 0 and not db.is_seen("<a@x>")


def test_a_czech_confirmation_moves_the_lead_to_applications_with_a_date(isolate_data, monkeypatch):
    """The company may answer in Czech even for an English-speaking role."""
    jobs = [store.new_job(id="jobscz-1", title="IT Application Support Specialist", company="REED SPECIALIST RECRUITMENT",
                          status="letter_ready", match_score=72)]
    mail = {"msg_id": "<cz@x>", "date": "Wed, 7 Oct 2026 12:46:00 +0200", "sender": "noreply@jobs.cz",
            "subject": "Zařadili jsme Vás do výběrového řízení na pozici IT Application Support Specialist",
            "body": "Dobrý den, děkujeme za Váš zájem. Zařadili jsme Vás do výběrového řízení.", "was_html_only": False}
    monkeypatch.setattr(email_client, "fetch_recent", lambda days=None: email_client.Fetched([mail]))
    monkeypatch.setattr(email_client, "match_job", lambda *a, **k: jobs[0])
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"is_response": True, "stage": "acknowledged",
                                                          "company": "REED SPECIALIST RECRUITMENT", "summary": "Application received."})
    assert email_client.looks_like_application(mail["sender"], mail["subject"], mail["body"], []) is True   # Czech keywords
    stats = agent5_responses.process_inbox(jobs)
    assert stats.status_updates == 1
    assert jobs[0]["status"] == "waiting" and jobs[0]["date_applied"] == "2026-10-07"
    assert jobs[0]["status"] in store.APPLICATION_STATUSES


def test_an_apply_date_you_already_have_is_kept(isolate_data, monkeypatch):
    jobs = [store.new_job(id="a", title="Dev", company="Acme", status="letter_ready", date_applied="2026-10-01")]
    monkeypatch.setattr(email_client, "fetch_recent", lambda days=None: email_client.Fetched([_mail("<1@x>", "We received your application.", html_only=False)]))
    monkeypatch.setattr(email_client, "looks_like_application", lambda *a, **k: True)
    monkeypatch.setattr(email_client, "match_job", lambda *a, **k: jobs[0])
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"is_response": True, "stage": "acknowledged", "company": "Acme"})
    agent5_responses.process_inbox(jobs)
    assert jobs[0]["date_applied"] == "2026-10-01" and jobs[0]["status"] == "waiting"


# ── apply dates from the emails ─────────────────────────────────────────────
def _reply(msg_id, job_id, when, stage="acknowledged"):
    db.upsert_response({"msg_id": msg_id, "job_id": job_id, "company": "X", "stage": stage, "received_date": when})


def test_applications_get_their_date_from_the_first_email(isolate_data):
    jobs = [store.new_job(id="empty", title="A", company="A", status="rejected"),
            store.new_job(id="imported", title="B", company="B", status="waiting", source="manual",
                          date_applied="2026-09-13", date_found="2026-09-13"),
            store.new_job(id="real", title="C", company="C", status="waiting", date_applied="2026-07-01"),
            store.new_job(id="no-mail", title="D", company="D", status="waiting"),
            store.new_job(id="lead", title="E", company="E", status="found")]
    _reply("<1@x>", "empty", "Wed, 22 Jul 2026 10:00:00 +0200", "rejection")
    _reply("<2@x>", "empty", "Mon, 20 Jul 2026 09:00:00 +0200")               # the earlier one wins
    _reply("<3@x>", "imported", "Fri, 10 Jul 2026 08:00:00 +0000")
    _reply("<4@x>", "real", "Thu, 9 Jul 2026 08:00:00 +0000")
    _reply("<5@x>", "lead", "Thu, 9 Jul 2026 08:00:00 +0000")
    assert agent5_responses.backfill_apply_dates(jobs) == 2
    by = {j["id"]: j for j in jobs}
    assert (by["empty"]["date_applied"], by["empty"]["date_applied_source"]) == ("2026-07-20", "first email")
    assert by["imported"]["date_applied"] == "2026-07-10"                     # the import day was not a real date
    assert by["real"]["date_applied"] == "2026-07-01" and "date_applied_source" not in by["real"]
    assert by["no-mail"]["date_applied"] == "" and by["lead"]["date_applied"] == ""
    assert agent5_responses.backfill_apply_dates(jobs) == 0                   # nothing more to do


def test_an_earlier_email_found_later_moves_the_date_back(isolate_data):
    jobs = [store.new_job(id="a", title="A", company="A", status="waiting")]
    _reply("<1@x>", "a", "Wed, 22 Jul 2026 10:00:00 +0200")
    agent5_responses.backfill_apply_dates(jobs)
    _reply("<0@x>", "a", "Wed, 15 Jul 2026 10:00:00 +0200")
    assert agent5_responses.backfill_apply_dates(jobs) == 1 and jobs[0]["date_applied"] == "2026-07-15"


def test_marking_applied_in_the_app_is_a_real_date(isolate_data):
    from jobhelper import config, ui_api
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="x", title="Dev", company="Acme", status="letter_ready")])
    ui_api.Api().apply_job("x")
    job = store.load_jobs()[0]
    assert job["date_applied"] and "date_applied_source" not in job
    _reply("<1@x>", "x", "Thu, 9 Jul 2026 08:00:00 +0000")
    assert agent5_responses.backfill_apply_dates([job]) == 0                  # never overwritten by an email


def test_a_legal_form_never_makes_two_companies_one():
    """"Alfa spol. s r.o." and "Beta spol. s r.o." shared the word "spol", two "… Corp"s shared "corp": a reply
    could be filed under the other company's job, and a search could skip a job as already applied for."""
    from jobhelper.email_client import job_of_company, match_job, norm_company, same_company
    for a, b in [("Alfa spol. s r.o.", "Beta spol. s r.o."), ("Acme LLC", "Globex LLC"), ("Acme Corp", "Globex Corp"),
                 ("Acme Corporation", "Globex Corporation"), ("Acme Limited", "Globex Limited"), ("Acme plc", "Globex plc")]:
        assert not same_company(a, b), (a, b)
    assert same_company("Alfa spol. s r.o.", "ALFA") and same_company("Acme Corp", "Acme Corporation")
    assert norm_company("Acme Corp") == norm_company("ACME") == "acme" and norm_company("Limited") == "limited"
    jobs = [{"id": "1", "company": "Globex Limited", "title": "Analyst", "status": "waiting"}]
    assert job_of_company("Acme Limited", jobs) is None and job_of_company("GLOBEX", jobs) is jobs[0]
    # "limited" in the text of an unrelated mail no longer points at "Globex Limited"
    assert match_job("news@acme.example", "Offer for a limited time", "Only a limited number left.", jobs) is None


def test_a_reply_moves_an_application_forward_only_and_a_decision_from_anywhere():
    from jobhelper.email_client import status_after
    assert status_after("waiting", "interview") == "interview" and status_after("found", "acknowledged") == "waiting"
    assert status_after("interview", "acknowledged") == "" and status_after("interview", "interview") == ""
    assert status_after("offer", "rejection") == "rejected" and status_after("waiting", "other") == ""
    assert status_after("rejected", "offer") == "offer" and status_after("on_hold", "offer") == "offer"
    assert status_after("rejected", "interview") == "" and status_after("rejected", "acknowledged") == ""


def test_the_import_day_is_not_an_apply_date_for_any_rule():
    from jobhelper import store
    imported = {"source": "manual", "date_applied": "2026-10-01", "date_found": "2026-10-01"}
    assert store.applied_on_import(imported)
    assert not store.applied_on_import({**imported, "date_applied": "2026-09-20"}) and not store.applied_on_import({**imported, "source": "linkedin"})
    assert not store.applied_on_import({"source": "manual"})


def test_a_scan_counts_into_its_own_stats_and_keeps_its_warnings(isolate_data, monkeypatch):
    from jobhelper import agent5_responses, email_client, llm
    mail = {"msg_id": "<1@x>", "date": "Mon, 5 Oct 2026 10:00:00 +0200", "sender": "hr@acme.com", "subject": "Your application",
            "body": "We would like to invite you to an interview.", "was_html_only": False}
    monkeypatch.setattr(email_client, "fetch_recent", lambda days=None: email_client.Fetched([mail], ("The archive folder of a@example.com could not be read.",)))
    monkeypatch.setattr(email_client, "looks_like_application", lambda *a, **k: True)
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"is_response": True, "stage": "interview", "company": "Acme"})
    stats = agent5_responses.process_inbox([])
    assert (stats.scanned, stats.asked, stats.new_responses, stats.invites) == (1, 1, 1, ["Acme"])
    assert stats.warnings == ("The archive folder of a@example.com could not be read.",)
    assert stats.closing_line().endswith("1 new: 1 invitation. The archive folder of a@example.com could not be read.")
    assert not hasattr(email_client, "last_warnings"), "no warnings kept between scans in the module"


def test_scan_stats_count_each_reply_once_by_its_kind():
    from jobhelper.agent5_responses import ScanStats
    stats = ScanStats()
    for stage, company in (("interview", "Acme"), ("offer", "Borg"), ("rejection", "Cyan"), ("acknowledged", "Dune")):
        stats.filed(stage, company)
    assert (stats.new_responses, stats.rejections, stats.invites) == (4, 1, ["Acme", "Borg"])
    assert ScanStats(asked=None, scanned=1).summary() == "Scanned 1 email · 0 new."            # a pasted reply: no "sent to Claude"
    assert ScanStats(scanned=45, asked=None).detail() == "45 · 0 asked"
    assert ScanStats().invites is not ScanStats().invites                                        # each scan its own list


# ── #74 and #87: the second mailbox, dates for the server, ids of mails without one ─────────
def test_a_date_for_the_mail_server_is_in_english_whatever_the_language(monkeypatch):
    """#74: "%d-%b-%Y" writes the Mac's own month name ("lis" in Czech), and the server answers BAD."""
    import datetime as dt
    import locale
    assert email_client.imap_date(dt.date(2026, 11, 5)) == "05-Nov-2026"
    before = locale.setlocale(locale.LC_TIME)
    try:
        locale.setlocale(locale.LC_TIME, "cs_CZ.UTF-8")
    except locale.Error:
        pass                                            # no Czech locale here: the plain check above still holds
    try:
        searched = []
        fake = type("Imap", (), {"search": lambda self, *a: searched.append(a) or ("OK", [b""])})()
        box = email_client.Mailbox.__new__(email_client.Mailbox)
        box._imap = fake
        box.archive_only(email_client.imap_date(dt.date(2026, 11, 5)))
        assert "after:2026/11/05" in searched[0][-1]
    finally:
        locale.setlocale(locale.LC_TIME, before)


def test_a_mail_without_a_message_id_keeps_one_id_from_scan_to_scan():
    """#74: the id was made from the message's number in its folder, which changes as mail comes and goes."""
    raw = b"From: HR <hr@contoso.example>\r\nDate: Mon, 5 Oct 2026 10:15:00 +0200\r\nSubject: Your application\r\n\r\nThank you."
    first, later = email_client._message(raw, b"7", "me@example.com", "INBOX"), email_client._message(raw, b"31", "me@example.com", "INBOX")
    assert first["msg_id"] == later["msg_id"] and first["msg_id"].startswith("made-me@example.com-")
    other = email_client._message(raw.replace(b"Your application", b"Next steps"), b"7", "me@example.com", "INBOX")
    assert other["msg_id"] != first["msg_id"]


def test_the_second_mailbox_that_cannot_be_reached_says_why_in_the_same_words(monkeypatch):
    """#87: the second mailbox's fault showed its raw text; the first one's says the cause in words."""
    import socket
    monkeypatch.setattr(config, "IMAP_USER", "me@example.com")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "fakepass-1")
    monkeypatch.setattr(config, "IMAP_USER_2", "other@example.org")
    monkeypatch.setattr(config, "IMAP_PASSWORD_2", "fakepass-2")

    def read(user, password, since, all_folders=False, host=""):
        if user == "other@example.org":
            raise socket.gaierror(8, "nodename nor servname provided, or not known")
        return email_client.Fetched([], [])
    monkeypatch.setattr(email_client, "read_mailbox", read)
    fetched = email_client.fetch_recent(7, all_folders=False)
    assert fetched.warnings and fetched.warnings[0].startswith("other@example.org: The mail server")
    assert "could not be found" in fetched.warnings[0] and "nodename" not in fetched.warnings[0]


def test_a_fault_of_the_second_mailbox_that_is_no_network_fault_is_written_down(monkeypatch):
    """Check of #87: the message pointed to the log of problems, but nothing was written there."""
    from jobhelper import trouble
    monkeypatch.setattr(config, "IMAP_USER", "me@example.com")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "fakepass-1")
    monkeypatch.setattr(config, "IMAP_USER_2", "other@example.org")
    monkeypatch.setattr(config, "IMAP_PASSWORD_2", "fakepass-2")
    noted = []
    monkeypatch.setattr(trouble, "note", lambda where, error: noted.append((where, error)))

    def read(user, password, since, all_folders=False, host=""):
        if user == "other@example.org":
            raise FileNotFoundError(2, "No such file", "/certs/fakepass-2.pem")
        return email_client.Fetched([], [])
    monkeypatch.setattr(email_client, "read_mailbox", read)
    email_client.fetch_recent(7, all_folders=False)
    assert noted == [("the second mailbox", "FileNotFoundError")], "its kind only: a path or an account stays out of the log"


def test_two_mails_alike_in_sender_date_and_subject_keep_apart():
    head = b"From: HR <hr@contoso.example>\r\nDate: Mon, 5 Oct 2026 10:15:00 +0200\r\nSubject: Update\r\n\r\n"
    one, two = (email_client._message(head + body, b"1", "me@example.com", "INBOX") for body in (b"You are invited.", b"We chose another."))
    assert one["msg_id"] != two["msg_id"]


# ── #146: one message is read up to a size limit, never whole into memory ────
class _Server:
    """A mail server with one message that keeps to a partial fetch ("BODY.PEEK[]<0.N>": at most the first N bytes)
    and refuses anything that could change the mailbox."""

    def __init__(self, raw: bytes):
        self.raw, self.asked, self.sent = raw, [], 0

    def login(self, user, password):
        pass

    def fetch(self, num, what):
        import re
        self.asked.append(what)
        part = re.search(r"<0\.(\d+)>", what)
        data = self.raw[:int(part.group(1))] if part else self.raw
        self.sent = len(data)
        return "OK", [(b"1 (BODY[]<0> {%d}" % len(data), data), b")"]

    def logout(self):
        pass

    def __getattr__(self, name):                       # store, copy, expunge …
        raise AssertionError(f"reading must not change the mailbox, but called imap.{name}")


def _read_one(raw: bytes) -> tuple[dict | None, _Server]:
    server = _Server(raw)
    with email_client.Mailbox("me@example.com", "pw", connect=lambda: server) as box:
        return box.message(b"1", "inbox"), server


def _with_attachment(size: int) -> bytes:
    msg = EmailMessage()
    msg["From"], msg["Subject"], msg["Message-ID"] = "HR <hr@contoso.example>", "Interview invitation", "<big@contoso.example>"
    msg.set_content("We would like to invite you to an interview on Tuesday.")
    msg.add_attachment(b"\0" * size, maintype="application", subtype="pdf", filename="offer.pdf")
    return msg.as_bytes()


def test_a_mail_over_the_limit_is_read_only_up_to_it_and_still_gives_its_text():
    limit = email_client.Mailbox.MAX_MESSAGE_BYTES
    raw = _with_attachment(limit * 2)                  # the attachment is cut in the middle of its base64 lines
    got, server = _read_one(raw)
    assert len(raw) > limit and server.sent == limit, "never more than the limit leaves the server"
    assert server.asked == [f"(BODY.PEEK[]<0.{limit}>)"], "PEEK: the mail stays unread"
    assert got["msg_id"] == "<big@contoso.example>" and got["subject"] == "Interview invitation"
    assert got["body"].strip() == "We would like to invite you to an interview on Tuesday."


def test_a_mail_cut_inside_its_only_text_gives_what_was_read():
    limit = email_client.Mailbox.MAX_MESSAGE_BYTES
    html = "<p>We regret to inform you that the role has been filled.</p><img src='data:image/png;base64," + "A" * limit + "'>"
    msg = EmailMessage()
    msg["From"], msg["Subject"] = "HR <hr@contoso.example>", "Your application"
    msg.set_content(html, subtype="html", cte="base64")
    got, server = _read_one(msg.as_bytes())
    assert server.sent == limit
    assert "We regret to inform you" in got["body"] and got["was_html_only"] is True
    assert got["msg_id"].startswith("made-me@example.com-"), "no Message-ID: an id made from what was read"


def test_a_normal_mail_is_read_whole_as_before():
    raw = _with_attachment(1000)
    got, server = _read_one(raw)
    assert server.sent == len(raw) and got == email_client._message(raw, b"1", "me@example.com", "inbox")
    assert "BODY.PEEK[]" in server.asked[0]
