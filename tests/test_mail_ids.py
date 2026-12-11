"""#74 follow-up: a mail without a Message-ID was saved as read under its number in the folder before the stable id.
After the upgrade such a mail must not cost a second question to Claude, but a NEW mail that now has the same number
must still be read: taking it for the old one would lose a recruiter's reply without a word."""

from jobhelper import agent5_responses, db, email_client, llm, store

USER, FOLDER = "me@example.com", "INBOX"
OLD_MAIL = (b"From: HR <hr@contoso.example>\r\nDate: Mon, 5 Oct 2026 10:15:00 +0200\r\n"
            b"Subject: Your application\r\n\r\nThank you for your application.")
NEW_MAIL = (b"From: Recruiting <jobs@fabrikam.example>\r\nDate: Tue, 3 Nov 2026 09:00:00 +0100\r\n"
            b"Subject: Interview invitation\r\n\r\nWe would like to invite you to an interview.")


def _read_before_the_upgrade(raw: bytes, num: bytes) -> dict:
    """What a version before #74 left behind for a reply it read: the mail seen and its reply stored under the number."""
    mail = email_client._message(raw, num, USER, FOLDER)
    db.mark_seen(mail["old_id"])
    db.upsert_response({"msg_id": mail["old_id"], "received_date": mail["date"], "from_addr": mail["sender"],
                        "subject": mail["subject"], "job_id": "contoso", "company": "Contoso", "stage": "acknowledged"})
    return mail


def _scan(monkeypatch, mail: dict, asked: list):
    jobs = [store.new_job(id="contoso", title="QA Engineer", company="Contoso", status="waiting"),
            store.new_job(id="fabrikam", title="QA Engineer", company="Fabrikam", status="waiting")]
    monkeypatch.setattr(email_client, "fetch_recent", lambda days=None: email_client.Fetched([mail]))
    monkeypatch.setattr(email_client, "looks_like_application", lambda *a, **k: True)
    monkeypatch.setattr(email_client, "match_job", lambda *a, **k: jobs[1])
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: asked.append(True) or {
        "is_response": True, "stage": "interview", "company": "Fabrikam", "summary": "An interview invitation."})
    return agent5_responses.process_inbox(jobs)


def test_a_mail_without_a_message_id_also_carries_the_id_older_versions_gave_it():
    mail = email_client._message(OLD_MAIL, b"7", USER, FOLDER)
    assert mail["old_id"] == "num-me@example.com-INBOX-7" and mail["msg_id"].startswith("made-")
    given = email_client._message(b"Message-ID: <1@contoso.example>\r\n" + OLD_MAIL, b"7", USER, FOLDER)
    assert given["old_id"] == "" and given["msg_id"] == "<1@contoso.example>"


def test_a_mail_read_before_the_upgrade_is_not_asked_about_again(isolate_data, monkeypatch):
    _read_before_the_upgrade(OLD_MAIL, b"7")
    asked = []
    stats = _scan(monkeypatch, email_client._message(OLD_MAIL, b"7", USER, FOLDER), asked)
    assert asked == [] and stats.already_read == 1
    assert db.is_seen(email_client._message(OLD_MAIL, b"31", USER, FOLDER)["msg_id"]), "seen by its stable id from now on"


def test_a_new_mail_that_now_has_the_old_number_is_read(isolate_data, monkeypatch):
    _read_before_the_upgrade(OLD_MAIL, b"7")
    new = email_client._message(NEW_MAIL, b"7", USER, FOLDER)            # the old mail was deleted: its number came free
    assert new["old_id"] == "num-me@example.com-INBOX-7"
    asked = []
    stats = _scan(monkeypatch, new, asked)
    assert asked == [True] and stats.already_read == 0
    assert db.has_response(new["msg_id"]) and db.is_seen(new["msg_id"])


def test_a_mail_seen_under_its_old_number_without_a_stored_reply_is_read_again(isolate_data, monkeypatch):
    """Only a stored reply shows which mail the number named; a number seen alone may have been any mail."""
    mail = email_client._message(NEW_MAIL, b"7", USER, FOLDER)
    db.mark_seen(mail["old_id"])
    asked = []
    _scan(monkeypatch, mail, asked)
    assert asked == [True] and db.has_response(mail["msg_id"])
