"""Which application a reply is about (jobhelper/reply_filing.py and the matching it asks): invented companies only."""
import sqlite3

import pytest

from jobhelper import agent5_responses as a5, assistant_brain, config, db, email_client, form_fill, llm, reply_filing, store, textfmt, ui_api, vault


def _reply(msg_id, day, stage, job_id="", company="Contoso", role="", subject="News", **more):
    db.upsert_response({"msg_id": msg_id, "received_date": f"{day} 09:00:00 +0000", "from_addr": "hr@contoso.example",
                        "subject": subject, "job_id": job_id, "company": company, "role": role, "stage": stage, **more})


def _jobs(*statuses, company="Contoso"):
    titles = (("tester", "Junior Tester"), ("analyst", "Data Analyst"), ("writer", "Technical Writer"))
    return [store.new_job(id=i, company=company, title=title, status=status) for (i, title), status in zip(titles, statuses)]


def _filed():
    return {r["msg_id"]: r["job_id"] for r in db.all_responses()}


def _scan(monkeypatch, jobs, *mails):
    """One scan of mails given as (day, sender, subject, body, what the model answers)."""
    answers = {subject: {"is_response": True, "summary": "x", **answer} for _d, _s, subject, _b, answer in mails}
    monkeypatch.setattr(email_client, "fetch_recent", lambda *a, **k: email_client.Fetched([
        {"msg_id": f"<{subject}>", "date": f"{day} 10:00:00 +0000", "sender": sender, "subject": subject, "body": body}
        for day, sender, subject, body, _a in mails]))
    monkeypatch.setattr(llm, "ask_json", lambda prompt, *a, **k: next(v for s, v in answers.items() if s in prompt))
    a5.process_inbox(jobs)


# ── a reply filed under no application ─────────────────────────────────────
def test_one_unlinked_rejection_closes_one_application(isolate_data):
    """Each pass over the replies asked again which application it was about, and closed the next one still waiting."""
    jobs = _jobs("waiting", "waiting", "waiting")
    _reply("<1>", "Wed, 25 Nov 2026", "rejection")
    for _time in range(3):
        a5.annotate_progress(jobs)
        assert sorted(j["status"] for j in jobs) == ["rejected", "waiting", "waiting"]


def test_an_unlinked_reply_goes_to_the_role_it_names(isolate_data):
    jobs = _jobs("interview", "waiting", "waiting")
    _reply("<1>", "Wed, 25 Nov 2026", "rejection", role="Data Analyst (m/f)")
    _reply("<gone>", "Thu, 26 Nov 2026", "interview", "deleted", role="Technical Writer")     # its application is gone
    a5.annotate_progress(jobs)
    assert [j["status"] for j in jobs] == ["interview", "rejected", "interview"]
    assert _filed() == {"<1>": "analyst", "<gone>": "writer"}


def test_an_unlinked_reply_of_another_company_changes_nothing(isolate_data):
    jobs = _jobs("waiting", company="Redfox Racing")
    _reply("<1>", "Wed, 25 Nov 2026", "rejection", company="Redfox Hat")
    a5.annotate_progress(jobs)
    assert jobs[0]["status"] == "waiting" and _filed() == {"<1>": ""}


# ── one offer, several mails ───────────────────────────────────────────────
def test_mails_about_the_offer_join_it_from_the_rejected_application(isolate_data):
    """Older versions filed "your contract" and "welcome" under the company's other application, rejected before."""
    jobs = _jobs("rejected", "rejected")
    _reply("<start>", "Mon, 05 Oct 2026", "interview", "tester", role="Junior Tester")
    _reply("<no>", "Tue, 06 Oct 2026", "rejection", "analyst", role="Data Analyst")
    _reply("<visit>", "Tue, 03 Nov 2026", "assessment", "analyst")
    _reply("<offer>", "Wed, 25 Nov 2026", "offer", "tester", role="Junior Tester")
    _reply("<contract>", "Fri, 04 Dec 2026", "offer", "analyst")
    _reply("<meeting>", "Tue, 29 Dec 2026", "interview", "analyst")
    for _time in range(2):
        a5.annotate_progress(jobs)
        assert _filed() == {"<no>": "analyst"} | dict.fromkeys(("<start>", "<visit>", "<offer>", "<contract>", "<meeting>"), "tester")
        assert [j["status"] for j in jobs] == ["offer", "rejected"] and jobs[1]["stages_path"] == "rejection"


@pytest.mark.parametrize("before, stage, after", [("waiting", "", "waiting"), ("interview", "assessment", "interview"), ("rejected", "rejection", "rejected")])
def test_an_offer_read_before_its_role_is_named_is_one_offer(isolate_data, monkeypatch, before, stage, after):
    """The first mail names no role and goes to one application; the next one names the other. The first had shown an offer."""
    jobs = _jobs("waiting", before)
    jobs[1]["last_update"] = "2027-01-01"                               # the one touched last: the first mail goes there
    if stage:
        _reply("<old>", "Tue, 06 Oct 2026", stage, "analyst", role="Data Analyst")
        jobs[0]["status"] = before
    hello = ("Fri, 20 Nov 2026", "hr@contoso.example", "Good news", "Contoso", {"stage": "offer", "company": "Contoso", "role": ""})
    _scan(monkeypatch, jobs, hello)
    a5.annotate_progress(jobs)
    assert [j["status"] for j in jobs] == [before, "offer"]
    _scan(monkeypatch, jobs, ("Wed, 25 Nov 2026", "hr@contoso.example", "Your offer", "Contoso",
                              {"stage": "offer", "company": "Contoso", "role": "Junior Tester"}), hello)
    a5.annotate_progress(jobs)
    assert [j["status"] for j in jobs] == ["offer", after]


def test_what_stays_where_it_is(isolate_data):
    """A mail that names its own role or title, one that came before the rejection, a rejection, and what you filed yourself."""
    jobs = _jobs("waiting", "rejected")
    _reply("<offer>", "Mon, 05 Oct 2026", "offer", "tester", role="Junior Tester")
    _reply("<early>", "Mon, 05 Oct 2026", "acknowledged", "analyst")
    _reply("<no>", "Tue, 06 Oct 2026", "rejection", "analyst")
    _reply("<title>", "Fri, 04 Dec 2026", "interview", "analyst", subject="Interview: Analyst at Contoso")
    _reply("<role>", "Fri, 04 Dec 2026", "interview", "analyst", role="Data Analyst")
    _reply("<yours>", "Fri, 04 Dec 2026", "interview", "analyst", by_hand="1")
    before = _filed()
    a5.annotate_progress(jobs)
    assert _filed() == before and [j["status"] for j in jobs] == ["offer", "rejected"]


def test_two_applications_with_an_offer_keep_their_mails(isolate_data):
    jobs = _jobs("offer", "offer", "rejected")
    _reply("<1>", "Wed, 25 Nov 2026", "offer", "tester", role="Junior Tester")
    _reply("<2>", "Thu, 26 Nov 2026", "offer", "analyst", role="Data Analyst")
    _reply("<3>", "Fri, 04 Dec 2026", "offer", "analyst")
    _reply("<4>", "Sat, 05 Dec 2026", "offer", "writer")                 # nobody can say which of the two it is about
    a5.annotate_progress(jobs)
    assert _filed()["<3>"] == "analyst" and _filed()["<4>"] == "writer"
    assert [j["status"] for j in jobs] == ["offer", "offer", "rejected"]


@pytest.mark.parametrize("closed", ["by the company", "by you"])
def test_an_offer_that_is_over_takes_no_later_mail(isolate_data, closed):
    """The company withdrew the offer, or you turned it down. Its next offer, for the other role, did reopen that application."""
    jobs = _jobs("rejected", "interview")
    _reply("<offer>", "Mon, 05 Oct 2026", "offer", "tester", role="Junior Tester")
    if closed == "by you":
        jobs[0]["status_by_hand"] = "2026-10-20T10:00:00"
    else:
        _reply("<over>", "Tue, 20 Oct 2026", "rejection", "tester", role="Junior Tester")
    _reply("<talk>", "Tue, 10 Nov 2026", "interview", "analyst", role="Data Analyst")
    _reply("<second>", "Fri, 04 Dec 2026", "offer", "analyst")
    for _time in range(2):
        a5.annotate_progress(jobs)
        assert _filed()["<second>"] == "analyst" and [j["status"] for j in jobs] == ["rejected", "offer"]


def test_a_mail_from_before_you_closed_the_application_still_belongs_to_the_offer(isolate_data):
    jobs = _jobs("rejected", "offer")
    jobs[0]["status_by_hand"] = "2026-12-20T10:00:00"
    _reply("<offer>", "Wed, 25 Nov 2026", "offer", "tester", role="Junior Tester")
    _reply("<contract>", "Fri, 04 Dec 2026", "offer", "analyst")
    a5.annotate_progress(jobs)
    assert _filed()["<contract>"] == "tester" and [j["status"] for j in jobs] == ["rejected", "waiting"]


def test_the_status_goes_back_also_when_a_pass_was_not_saved(isolate_data):
    """A search and `status.py rebuild` put the replies on a copy of the list that is never saved. The mail had moved in
    the database by then, and the saved application kept an offer without a mail for good."""
    store.save_jobs(_jobs("waiting", "offer"))
    _reply("<named>", "Wed, 25 Nov 2026", "offer", "tester", role="Junior Tester")
    _reply("<contract>", "Fri, 04 Dec 2026", "offer", "analyst")
    a5.annotate_progress(store.load_jobs())
    jobs = store.load_jobs()
    a5.annotate_progress(jobs)
    assert _filed()["<contract>"] == "tester" and [j["status"] for j in jobs] == ["offer", "waiting"]
    jobs[1].update(status="offer", status_by_hand="2026-12-20T10:00:00")          # you know better: it stays
    a5.annotate_progress(jobs)
    assert jobs[1]["status"] == "offer"


def test_filing_by_hand_during_a_run_corrects_both_copies(isolate_data):
    """While a search runs, the change is made on the saved list and again on the list the run saves at its end."""
    saved, live = _jobs("waiting", "offer"), _jobs("waiting", "offer")
    _reply("<named>", "Wed, 25 Nov 2026", "offer", "tester", role="Junior Tester")
    _reply("<contract>", "Fri, 04 Dec 2026", "offer", "analyst")
    for jobs in (saved, live):
        a5.annotate_progress(jobs)
        assert [j["status"] for j in jobs] == ["offer", "waiting"]


def test_an_application_whose_only_mail_moved_shows_no_steps(isolate_data):
    jobs = _jobs("waiting", "waiting")
    _reply("<contract>", "Fri, 04 Dec 2026", "offer", "analyst")
    a5.annotate_progress(jobs)
    assert (jobs[1]["status"], jobs[1]["stages_path"], jobs[1]["result"]) == ("offer", "offer", "offer")
    _reply("<named>", "Wed, 25 Nov 2026", "offer", "tester", role="Junior Tester")
    a5.annotate_progress(jobs)
    assert (jobs[1]["status"], jobs[1]["stages_path"], jobs[1]["result"]) == ("waiting", "", "")


def test_a_rejection_without_a_date_proves_no_order(isolate_data):
    jobs = _jobs("offer", "waiting")
    _reply("<offer>", "Mon, 05 Oct 2026", "offer", "tester", role="Junior Tester")
    _reply("<no>", "someday", "rejection", "analyst")
    _reply("<talk>", "Fri, 04 Dec 2026", "interview", "analyst")
    a5.annotate_progress(jobs)
    assert _filed()["<talk>"] == "analyst"


@pytest.mark.parametrize("by_hand, after", [("2026-12-05T10:00:00", "offer"), ("2026-10-01T10:00:00", "waiting")])
def test_an_offer_you_set_yourself_stays_when_its_mail_moves(isolate_data, by_hand, after):
    jobs = _jobs("waiting", "offer")
    jobs[1]["status_by_hand"] = by_hand
    _reply("<1>", "Wed, 25 Nov 2026", "offer", "tester", role="Junior Tester")
    _reply("<2>", "Fri, 04 Dec 2026", "offer", "analyst")
    a5.annotate_progress(jobs)
    assert _filed()["<2>"] == "tester" and [j["status"] for j in jobs] == ["offer", after]


def test_offers_without_a_role_that_alternate_are_one_offer(isolate_data):
    """Each application had an offer mail older than the other's newest one, and the two cancelled each other out."""
    jobs = _jobs("rejected", "rejected")
    for n, (day, job) in enumerate((("Wed, 25 Nov 2026", "tester"), ("Fri, 04 Dec 2026", "analyst"), ("Thu, 10 Dec 2026", "tester"))):
        _reply(f"<{n}>", day, "offer", job)
    a5.annotate_progress(jobs)
    assert [j["status"] for j in jobs] == ["offer", "rejected"]


# ── what you filed yourself ────────────────────────────────────────────────
def test_a_reply_you_filed_under_none_stays_there(isolate_data):
    """"It belongs to none of my applications" was forgotten: the next pass gave the reply to one of them again."""
    store.save_jobs(_jobs("interview", "waiting"))
    _reply("<1>", "Wed, 25 Nov 2026", "acknowledged", "tester")
    _reply("<2>", "Thu, 26 Nov 2026", "rejection")                      # one the app has not filed yet
    db.set_response_job("<2>", "", by_hand=True)
    assert ui_api.Api().refile_response("<1>", "")["ok"]
    jobs = store.load_jobs()
    a5.annotate_progress(jobs)
    assert _filed() == {"<1>": "", "<2>": ""} and [j["status"] for j in jobs] == ["interview", "waiting"]
    assert {row["job_id"] for row in a5.progress_rows(jobs)} == {""}


def test_a_reply_you_filed_or_pasted_is_yours(isolate_data, monkeypatch):
    jobs = _jobs("waiting", "rejected")
    store.save_jobs(jobs)
    _reply("<1>", "Wed, 25 Nov 2026", "interview", "tester")
    ui_api.Api().refile_response("<1>", "analyst")
    a5.add_pasted_reply(jobs, "analyst", "We invite you to a call next week.", use_model=False)
    assert [r["by_hand"] for r in db.all_responses()] == ["1", "1"]


def test_a_database_from_before_opens_and_keeps_its_replies(isolate_data):
    old = sqlite3.connect(":memory:")
    old.execute("CREATE TABLE responses (msg_id TEXT PRIMARY KEY, received_date TEXT, from_addr TEXT, subject TEXT, job_id TEXT, "
                "company TEXT, role TEXT, stage TEXT, rejection_reason TEXT, rejection_category TEXT, sentiment TEXT, next_step TEXT, summary TEXT)")
    old.execute("INSERT INTO responses (msg_id, job_id, company, role, stage, received_date, from_addr) VALUES "
                "('<1>', 'tester', 'Contoso', '', 'interview', '2026-11-25', 'hr@contoso.example'), "
                "('<2>', 'tester', 'Contoso', '', 'interview', '2026-11-24', 'added by hand')")
    old.commit()
    vault.write_bytes(config.RESPONSES_DB, old.serialize())
    assert [(r["job_id"], r["by_hand"]) for r in db.all_responses()] == [("tester", ""), ("tester", "1")]      # pasted: yours
    db.set_response_job("<1>", "analyst", by_hand=True)
    assert [(r["job_id"], r["by_hand"], r["company"]) for r in db.all_responses()][0] == ("analyst", "1", "Contoso")


# ── the names ──────────────────────────────────────────────────────────────
def test_accents_make_no_other_company(isolate_data):
    assert email_client.surely_same_company("Šípek Nářadí", "Sipek Naradi") and email_client.same_company("Dvořák Data", "Dvorak Labs")
    jobs = _jobs("waiting", company="Dvořák Nábytek")
    match = email_client.match_job("Personalista <hr@post.example>", "Pozice ve firmě Dvorak", "", jobs)
    assert match is jobs[0] and email_client.names_tracked_company("hr@post.example", "Firma Dvorak", jobs)
    assert form_fill._named_in(jobs[0], form_fill._plain("Kariéra – Dvořák Nábytek"))
    assert assistant_brain.relevant(jobs + _jobs("waiting"), "co je nového u Dvořák?", most=1) == [jobs[0]]


@pytest.mark.parametrize("subject", ["Contoso’s hiring team", "Interview—Contoso", "Contoso–Junior Tester", "“Contoso”"])
def test_a_sign_beside_a_name_parts_the_words(isolate_data, subject):
    """Folding the accents dropped a curly apostrophe or a dash, and "Contoso–Junior" became one word."""
    jobs = _jobs("waiting")
    assert email_client.match_job("jobs@post.example", subject, "", jobs) is jobs[0]
    assert email_client.names_tracked_company("jobs@post.example", subject, jobs)
    assert form_fill._named_in(jobs[0], form_fill._plain(subject))
    assert assistant_brain.relevant([*_jobs("waiting", company="Fabrikam"), *jobs], subject, most=1) == jobs
    assert textfmt.words("Dvor\u030ca\u0301k—Ře\u017ea") == ["dvorak", "reza"]          # accents typed as their own signs


def test_a_mail_that_names_no_tracked_company_goes_by_the_model(isolate_data, monkeypatch):
    jobs = _jobs("waiting", "waiting")
    _scan(monkeypatch, jobs, ("Wed, 25 Nov 2026", "no-reply@greenhouse.io", "Thank you for your application", "We received it.",
                              {"stage": "acknowledged", "company": "Contoso", "role": "Data Analyst"}))
    assert _filed() == {"<Thank you for your application>": "analyst"}


def test_the_model_corrects_a_company_guessed_from_a_word_in_the_text(isolate_data, monkeypatch):
    """"Lantern" is a company and a word: a mail of Contoso that names a lantern was filed under Lantern."""
    jobs = [store.new_job(id="lantern", company="Lantern", title="Tester", status="waiting"), *_jobs("waiting", "waiting")]
    _scan(monkeypatch, jobs, ("Wed, 25 Nov 2026", "no-reply@greenhouse.io", "Thank you for your application", "We meet at the lantern.",
                              {"stage": "acknowledged", "company": "Contoso", "role": "Data Analyst"}),
          ("Thu, 26 Nov 2026", "hr@lantern.example", "Your application at Lantern", "Hello",
           {"stage": "interview", "company": "Contoso", "role": ""}))      # the sender says Lantern: the model is wrong
    assert _filed() == {"<Thank you for your application>": "analyst", "<Your application at Lantern>": "lantern"}


# ── smaller ones ───────────────────────────────────────────────────────────
def test_a_moved_interview_shows_one_date(isolate_data):
    stats = a5.ScanStats(scanned=2)
    stats.filed("interview", "Contoso")
    stats.dated("tester", "13 Oct 11:30 · Contoso")
    stats.dated("tester", "15 Oct 09:00 · Contoso")
    stats.dated("analyst", "20 Oct · Contoso")
    assert stats.summary().endswith("Date saved: 15 Oct 09:00 · Contoso; 20 Oct · Contoso.")


def test_a_rejection_found_again_does_not_close_a_newer_offer(isolate_data):
    jobs = _jobs("offer", "waiting")
    _reply("<old>", "Mon, 05 Oct 2026", "other", "tester")
    _reply("<offer>", "Wed, 25 Nov 2026", "offer", "tester")
    _reply("<other>", "Mon, 05 Oct 2026", "other", "analyst")
    mails = [{"msg_id": m, "date": "Mon, 05 Oct 2026 09:00:00 +0000", "sender": "hr@contoso.example", "subject": "Your application",
              "body": "Unfortunately we will not be moving forward with your application.", "was_html_only": True} for m in ("<old>", "<other>")]
    stats = a5.repair_unread_bodies(jobs, mails)
    assert [j["status"] for j in jobs] == ["offer", "rejected"] and (stats["rejections_found"], stats["jobs_rejected"]) == (2, 1)
    assert "found on re-reading" in jobs[1]["notes"] and "found on re-reading" not in (jobs[0].get("notes") or "")


def test_settling_twice_writes_once(isolate_data, monkeypatch):
    jobs = _jobs("waiting")
    _reply("<1>", "Wed, 25 Nov 2026", "interview")
    reply_filing.Filing(jobs).settle()
    monkeypatch.setattr(db, "set_response_job", lambda *a, **k: pytest.fail("nothing is left to file"))
    reply_filing.Filing(jobs).settle()


def test_a_repair_looks_at_every_application(isolate_data):
    """The re-read mail was a rejection without a role, and the repair saw only its own application: the offer of the
    other one was not known, and a later offer mail reopened the rejected application."""
    jobs = _jobs("offer", "waiting")
    _reply("<named>", "Wed, 25 Nov 2026", "offer", "tester", role="Junior Tester")
    _reply("<old>", "Mon, 05 Oct 2026", "other", "analyst")
    _reply("<yours>", "Mon, 05 Oct 2026", "other", "analyst", by_hand="1")
    _reply("<late>", "Fri, 04 Dec 2026", "offer", "analyst")
    for m in ("<old>", "<yours>"):
        db.mark_seen(m)
    body = {"<old>": "Unfortunately we will not be moving forward with your application.", "<yours>": "Hello from Contoso."}
    mails = [{"msg_id": m, "date": "Mon, 05 Oct 2026 09:00:00 +0000", "sender": "hr@contoso.example", "subject": "Your application",
              "body": text, "was_html_only": True} for m, text in body.items()]
    stats = a5.repair_unread_bodies(jobs, mails)
    assert [j["status"] for j in jobs] == ["offer", "rejected"] and stats["jobs_rejected"] == 1
    assert stats["requeued"] == 0 and db.is_seen("<yours>"), "a reply you filed yourself is not read and filed again"
