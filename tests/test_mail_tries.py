"""The mail agent keeps every reply: an answer that is not a reply still files a clear rejection, an answer that never
parses is not asked for ever, and a repair never undoes a status you set by hand. Mocked mail and Claude."""
import pytest

from jobhelper import agent5_responses, config, db, email_client, llm, store, trouble

REJECTION = "We won't be moving forward with your application."
PLAIN = "Thank you, we will be in touch about the next steps."


def _scan_of(monkeypatch, body, msg_id="<r1@acme>"):
    monkeypatch.setattr(email_client, "fetch_recent", lambda *a, **k: email_client.Fetched([
        {"msg_id": msg_id, "date": "Mon, 05 Oct 2026 10:00:00 +0200", "sender": "hr@acme.com",
         "subject": "Your application", "body": body}]))
    return [store.new_job(id="acme", company="Acme", title="Python Dev", status="waiting")]


@pytest.mark.parametrize("said", ["false", False, None, 1, {}])
def test_only_a_true_is_response_is_a_reply(isolate_data, monkeypatch, said):
    """The text "false" was read as true: a mail the model called no reply was filed as an interview."""
    jobs = _scan_of(monkeypatch, PLAIN)
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"is_response": said, "stage": "interview", "company": "Acme",
                                                            "summary": "Interview"})
    stats = agent5_responses.process_inbox(jobs)
    assert stats.new_responses == 0 and db.total() == 0 and jobs[0]["status"] == "waiting"
    assert db.is_seen("<r1@acme>"), "the call was spent: the mail is not asked again"


@pytest.mark.parametrize("answer", [{"is_response": False, "stage": "other"}, {}, ["not", "a", "dict"]])
def test_a_clear_rejection_the_model_did_not_call_a_reply_is_still_filed(isolate_data, monkeypatch, answer):
    jobs = _scan_of(monkeypatch, REJECTION)
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: answer)
    stats = agent5_responses.process_inbox(jobs)
    assert stats.rejections == 1 and jobs[0]["status"] == "rejected"
    assert [r["stage"] for r in db.all_responses()] == ["rejection"]
    assert store.find(store.load_jobs(), "acme")["status"] == "rejected", "saved before the mail counts as read"
    assert db.is_seen("<r1@acme>")


def _unreadable(*a, **k):
    raise ValueError("Claude's answer is not JSON")


def test_an_answer_that_never_parses_is_asked_at_most_three_times_then_the_wording_decides(isolate_data, monkeypatch):
    jobs = _scan_of(monkeypatch, REJECTION)
    monkeypatch.setattr(llm, "ask_json", _unreadable)
    for _ in range(agent5_responses.MOST_TRIES - 1):
        agent5_responses.process_inbox(jobs)
        assert not db.is_seen("<r1@acme>") and db.total() == 0, "asked again on the next scan"
    stats = agent5_responses.process_inbox(jobs)
    assert db.is_seen("<r1@acme>") and stats.rejections == 1 and jobs[0]["status"] == "rejected"
    assert [r["stage"] for r in db.all_responses()] == ["rejection"]
    log = (config.DATA_DIR / trouble.LOG_NAME).read_text(encoding="utf-8")
    assert log.count("no readable answer after") == 1 and "moving forward" not in log, "noted once, without the mail's text"
    stats = agent5_responses.process_inbox(jobs)
    assert stats.asked == 0 and stats.already_read == 1


def test_a_limit_stop_is_never_a_try_and_a_plain_mail_on_its_job_is_filed_by_the_rules(isolate_data, monkeypatch):
    jobs = _scan_of(monkeypatch, PLAIN)
    monkeypatch.setattr(llm, "ask_json", _unreadable)
    agent5_responses.process_inbox(jobs)                                             # try 1

    def limit(*a, **k):
        raise llm.LimitReached("You've hit your limit")
    monkeypatch.setattr(llm, "ask_json", limit)
    with pytest.raises(llm.LimitReached):
        agent5_responses.process_inbox(jobs)                                         # not a try
    monkeypatch.setattr(llm, "ask_json", _unreadable)
    agent5_responses.process_inbox(jobs)                                             # try 2
    assert not db.is_seen("<r1@acme>")
    agent5_responses.process_inbox(jobs)                                             # try 3
    assert db.is_seen("<r1@acme>") and jobs[0]["status"] == "waiting"
    assert [(r["stage"], r["job_id"]) for r in db.all_responses()] == [("other", "acme")]


def test_a_mail_read_at_last_starts_its_tries_again_when_it_is_queued_again(isolate_data):
    for _ in range(2):
        db.add_try("<a@x>")
    db.mark_seen("<a@x>")
    db.unmark_seen(["<a@x>"])
    assert db.add_try("<a@x>") == 1


def _html_only_rejection(job, by_hand):
    db.upsert_response({"msg_id": "<rej@x>", "job_id": job["id"], "company": "Acme", "stage": "other",
                        "received_date": "Mon, 5 Oct 2026 10:00:00 +0200", "summary": "no details in the body"})
    db.mark_seen("<rej@x>")
    job["status_by_hand"] = by_hand
    return agent5_responses.repair_unread_bodies([job], [
        {"msg_id": "<rej@x>", "date": "Mon, 5 Oct 2026 10:00:00 +0200", "sender": "acme@myworkday.com",
         "subject": "An update on your application", "body": "This role has now been filled.", "was_html_only": True}])


def test_a_repair_keeps_a_status_you_set_by_hand_after_the_mail(isolate_data):
    job = store.new_job(id="acme", company="Acme", title="QA", status="interview")
    stats = _html_only_rejection(job, "2026-10-08T09:30:00")
    assert job["status"] == "interview" and "re-reading" not in (job.get("notes") or "")
    assert stats == {"rejections_found": 1, "jobs_rejected": 0, "requeued": 0}
    assert db.all_responses()[0]["stage"] == "rejection", "the mail's fact is still filed"


def test_a_repair_still_rejects_when_your_status_is_older_than_the_mail(isolate_data):
    job = store.new_job(id="acme", company="Acme", title="QA", status="interview")
    stats = _html_only_rejection(job, "2026-10-01T09:30:00")
    assert job["status"] == "rejected" and stats["jobs_rejected"] == 1


def test_a_limit_that_stays_after_every_wait_ends_the_scan_and_the_mail_stays_unread(isolate_data, monkeypatch):
    """The mail scan waited for ever when the limit was still there after a wait: it had its own uncapped copy."""
    jobs = _scan_of(monkeypatch, REJECTION)
    calls, waits = [], []

    def limit(*a, **k):
        calls.append(1)
        if len(calls) > llm.LimitWait.MOST_WAITS + 1:
            raise AssertionError("asked again after the last wait")
        raise llm.LimitReached("You've hit your limit")
    monkeypatch.setattr(llm, "ask_json", limit)
    with pytest.raises(llm.LimitReached):
        agent5_responses.process_inbox(jobs, on_limit=waits.append)
    assert len(waits) == llm.LimitWait.MOST_WAITS and len(calls) == llm.LimitWait.MOST_WAITS + 1
    assert not db.is_seen("<r1@acme>") and db.total() == 0 and jobs[0]["status"] == "waiting"
    assert db.add_try("<r1@acme>") == 1, "the limit counted no try"


def test_a_second_rejection_for_one_job_adds_no_second_note_or_status_change(isolate_data, monkeypatch):
    monkeypatch.setattr(email_client, "fetch_recent", lambda *a, **k: email_client.Fetched([
        {"msg_id": f"<r{n}@acme>", "date": f"Mon, 0{n} Oct 2026 10:00:00 +0200", "sender": "hr@acme.com",
         "subject": "Your application", "body": REJECTION} for n in (5, 6)]))
    jobs = [store.new_job(id="acme", company="Acme", title="Python Dev", status="waiting")]
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"is_response": True, "stage": "rejection", "company": "Acme",
                                                            "summary": "Rejected by Acme"})
    stats = agent5_responses.process_inbox(jobs)
    assert jobs[0]["status"] == "rejected" and stats.status_updates == 1
    assert jobs[0]["notes"].count("Rejected by Acme") == 1
    assert db.total() == 2, "both replies are still filed"


@pytest.mark.parametrize("said", ["true", " TRUE "])
def test_a_true_is_response_in_text_is_a_reply(isolate_data, monkeypatch, said):
    """A model answer "is_response": "true" (a string) was dropped: the mail was only marked read."""
    jobs = _scan_of(monkeypatch, PLAIN)
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"is_response": said, "stage": "interview", "company": "Acme",
                                                            "summary": "Interview"})
    stats = agent5_responses.process_inbox(jobs)
    assert stats.new_responses == 1 and [r["stage"] for r in db.all_responses()] == ["interview"]
    assert db.is_seen("<r1@acme>")


def _scan_with_no_job(monkeypatch):
    monkeypatch.setattr(email_client, "fetch_recent", lambda *a, **k: email_client.Fetched([
        {"msg_id": "<r1@globex>", "date": "Mon, 05 Oct 2026 10:00:00 +0200", "sender": "hr@globex.com",
         "subject": "Your application", "body": REJECTION}]))
    return [store.new_job(id="acme", company="Acme", title="Python Dev", status="waiting")]


@pytest.mark.parametrize("answer", [{"is_response": False, "stage": "other"}, {}, ["not", "a", "dict"]])
def test_a_mail_the_model_did_not_call_a_reply_adds_no_rejection_without_a_job(isolate_data, monkeypatch, answer):
    """Outside mail with rejection wording and no tracked job added a rejection record with no job."""
    jobs = _scan_with_no_job(monkeypatch)
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: answer)
    stats = agent5_responses.process_inbox(jobs)
    assert stats.asked == 1, "the mail reached the model"
    assert db.total() == 0 and stats.rejections == 0 and jobs[0]["status"] == "waiting"
    assert db.is_seen("<r1@globex>"), "the call was spent: the mail is not asked again"


def test_paid_api_refused_stops_the_scan_and_is_never_a_try(isolate_data, monkeypatch):
    jobs = _scan_of(monkeypatch, REJECTION)

    def paid(*a, **k):
        raise llm.PaidApiRefused(llm.paid_api_message())
    monkeypatch.setattr(llm, "ask_json", paid)
    for _ in range(agent5_responses.MOST_TRIES):
        with pytest.raises(llm.PaidApiRefused):
            agent5_responses.process_inbox(jobs)
    assert not db.is_seen("<r1@acme>") and db.total() == 0 and jobs[0]["status"] == "waiting"
    assert db.add_try("<r1@acme>") == 1, "the refusal counted no try"


def test_a_crash_of_the_call_is_noted_and_never_a_try(isolate_data, monkeypatch):
    jobs = _scan_of(monkeypatch, REJECTION)

    def crash(*a, **k):
        raise RuntimeError("overloaded")
    monkeypatch.setattr(llm, "ask_json", crash)
    for _ in range(agent5_responses.MOST_TRIES):
        agent5_responses.process_inbox(jobs)
    assert not db.is_seen("<r1@acme>") and db.total() == 0 and jobs[0]["status"] == "waiting"
    assert db.add_try("<r1@acme>") == 1, "a crash counted no try"
    assert "reading one email with Claude" in (config.DATA_DIR / trouble.LOG_NAME).read_text(encoding="utf-8")


def test_an_interview_invitation_that_never_parses_is_filed_as_an_interview_at_the_last_try(isolate_data, monkeypatch):
    """At the last try only a rejection was filed: an invitation was marked read and lost."""
    jobs = _scan_of(monkeypatch, "We would like to invite you to an interview next week.")
    monkeypatch.setattr(llm, "ask_json", _unreadable)
    for _ in range(agent5_responses.MOST_TRIES):
        stats = agent5_responses.process_inbox(jobs)
    assert db.is_seen("<r1@acme>")
    assert [(r["stage"], r["job_id"], r["summary"]) for r in db.all_responses()] == [("interview", "acme", "Your application")]
    assert store.find(store.load_jobs(), "acme")["status"] == jobs[0]["status"], "saved before the mail counts as read"
    assert stats.new_responses == 1


def test_a_mail_with_no_job_that_never_parses_files_only_a_clear_rejection(isolate_data, monkeypatch):
    monkeypatch.setattr(email_client, "fetch_recent", lambda *a, **k: email_client.Fetched([
        {"msg_id": "<i1@globex>", "date": "Mon, 05 Oct 2026 10:00:00 +0200", "sender": "hr@globex.com",
         "subject": "Your application", "body": "We would like to invite you to an interview next week."}]))
    jobs = [store.new_job(id="acme", company="Acme", title="Python Dev", status="waiting")]
    monkeypatch.setattr(llm, "ask_json", _unreadable)
    for _ in range(agent5_responses.MOST_TRIES):
        agent5_responses.process_inbox(jobs)
    assert db.is_seen("<i1@globex>") and db.total() == 0
