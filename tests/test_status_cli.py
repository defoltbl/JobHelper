"""status.py commands added with follow-ups and PDF copies."""
from datetime import date, timedelta

import status
from jobhelper import config, pdf, store


def _run(monkeypatch, *args):
    monkeypatch.setattr("sys.argv", ["status.py", *args])
    return status.main()


def test_followups_lists_quiet_applications(isolate_data, monkeypatch, capsys):
    old = (date.today() - timedelta(days=20)).isoformat()
    new = date.today().isoformat()
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="quiet", title="QA Engineer", company="Acme", status="waiting", date_applied=old, last_update=old),
                     store.new_job(id="fresh", title="Dev", company="Beta", status="waiting", date_applied=new, last_update=new)])
    assert _run(monkeypatch, "followups") == 0
    out = capsys.readouterr().out
    assert "Acme · QA Engineer" in out and "20 days" in out and "Beta" not in out
    assert _run(monkeypatch, "followups", "--days", "30") == 0
    assert "No application has been waiting 30+ days" in capsys.readouterr().out


def test_pdf_command_explains_when_libreoffice_is_missing(isolate_data, monkeypatch, capsys):
    assert _run(monkeypatch, "pdf") == 1
    assert "LibreOffice is not installed" in capsys.readouterr().out


def test_pdf_command_converts_generated_documents_only(isolate_data, monkeypatch, capsys):
    made = []
    monkeypatch.setattr(pdf, "find_soffice", lambda: "/fake/soffice")
    monkeypatch.setattr(pdf, "to_pdf", lambda doc: (made.append(doc.name), doc.with_suffix(".pdf"))[1])
    monkeypatch.setattr(pdf, "page_count", lambda path: 1)
    config.ensure_dirs()
    for name in ("cv.docx", "have.docx"):
        (config.TAILORED_CV_DIR / name).write_bytes(b"x")
    (config.TAILORED_CV_DIR / "have.pdf").write_bytes(b"x")
    for name in ("app_letter.docx", "my_own.docx"):
        (config.LETTERS_DIR / name).write_bytes(b"x")
    store.save_jobs([
        store.new_job(id="1", title="A", company="A", source="linkedin", tailored_cv_file="cv.docx", cover_letter_file="app_letter.docx"),
        store.new_job(id="2", title="B", company="B", source="linkedin", tailored_cv_file="have.docx"),
        store.new_job(id="3", title="C", company="C", source="manual", cover_letter_file="my_own.docx"),
    ])
    assert _run(monkeypatch, "pdf") == 0
    assert sorted(made) == ["app_letter.docx", "cv.docx"]            # not the user's own letter, not the existing PDF
    assert "already there: 1" in capsys.readouterr().out


# ── found by reading the file line by line (10 October 2026) ────────────────
def test_apply_is_for_a_new_job_and_does_not_reopen_an_application(isolate_data, monkeypatch, capsys):
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="lead", title="Dev", company="Acme", status="letter_ready"),
                     store.new_job(id="closed", title="QA", company="Beta", status="rejected", date_applied="2026-09-01")])
    assert _run(monkeypatch, "apply", "closed") == 1
    out = capsys.readouterr().out
    assert "not a new job any more (status: rejected)" in out and "status.py update closed" in out
    assert store.find(store.load_jobs(), "closed")["status"] == "rejected", "a rejection is not turned into a waiting application by a slip"
    assert _run(monkeypatch, "apply", "lead") == 0
    applied = store.find(store.load_jobs(), "lead")
    assert applied["status"] == "waiting" and applied["date_applied"] == date.today().isoformat()
    assert _run(monkeypatch, "apply", "nobody") == 1 and "No job with id" in capsys.readouterr().out
    assert _run(monkeypatch, "update", "lead", "applied") == 1 and "Unknown status 'applied'" in capsys.readouterr().out
    assert "update adzuna-123 applied" not in status.__doc__ and "waiting" in status.__doc__, "the file's own examples are commands that work"


def test_sync_names_what_it_could_not_read(isolate_data, monkeypatch, capsys):
    from jobhelper import agent4_tracker, agent5_responses, notify
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting", date_applied="2026-09-01")])
    warning = "Couldn't sign in to second@example.com: check its password in the Account card."
    monkeypatch.setattr(agent5_responses, "process_inbox", lambda jobs, lookback_days=None, **kw:
                        agent5_responses.ScanStats(scanned=2, asked=0, warnings=(warning,)))
    for name in ("backfill_roles", "annotate_progress", "build_report", "print_report"):
        monkeypatch.setattr(agent5_responses, name, lambda jobs: None)
    monkeypatch.setattr(agent4_tracker, "render_all", lambda jobs: None)
    sent = []
    monkeypatch.setattr(notify, "send", lambda text, title: sent.append((text, title)))
    assert _run(monkeypatch, "sync") == 0
    assert "! " + warning in capsys.readouterr().out and sent == [("No new replies.", "Email scan finished")]


def test_responses_scan_keeps_what_was_read_when_the_limit_is_reached(isolate_data, monkeypatch, capsys):
    from jobhelper import agent5_responses, llm
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting", date_applied="2026-09-01")])
    asked = []

    def read(jobs, lookback_days=None, **kw):
        asked.append(lookback_days)
        jobs[0]["status"] = "interview"                     # one reply was read before the limit
        raise llm.LimitReached("Claude's 5-hour limit is used up (100%).")
    monkeypatch.setattr(agent5_responses, "process_inbox", read)
    assert _run(monkeypatch, "responses", "--scan") == 3
    assert "What was read is saved" in capsys.readouterr().out and store.find(store.load_jobs(), "a")["status"] == "interview"
    assert asked == [config.scan_days()], "without --days it looks as far back as the app's Options say, not nowhere"
    monkeypatch.setattr(agent5_responses, "process_inbox", lambda jobs, lookback_days=None, **kw: (_ for _ in ()).throw(RuntimeError("No mailbox is connected.")))
    assert _run(monkeypatch, "responses", "--scan") == 1 and "No mailbox is connected." in capsys.readouterr().out
    warning = "The spam folder of jordan@example.com could not be read."
    monkeypatch.setattr(agent5_responses, "process_inbox", lambda jobs, lookback_days=None, **kw:
                        agent5_responses.ScanStats(scanned=4, asked=0, warnings=(warning,)))
    monkeypatch.setattr(agent5_responses, "build_report", lambda jobs: None)
    assert _run(monkeypatch, "responses", "--scan") == 0
    out = capsys.readouterr().out
    assert "Scanned 4 emails → 0 new responses." in out and "! " + warning in out


def test_repair_emails_says_why_it_cannot_read_the_mailbox(isolate_data, monkeypatch, capsys):
    from jobhelper import email_client, vault
    config.ensure_dirs()
    backups = []
    monkeypatch.setattr(vault, "make_backup", lambda label: backups.append(label))
    monkeypatch.setattr(email_client, "fetch_recent", lambda days=None: (_ for _ in ()).throw(RuntimeError("No mailbox is connected. Add your job email in the app's Account card.")))
    assert _run(monkeypatch, "repair-emails") == 1
    assert "No mailbox is connected" in capsys.readouterr().out and backups == [], "nothing was read, so nothing is backed up or changed"


def test_the_package_and_the_example_settings_describe_the_app_as_it_is():
    import jobhelper
    from pathlib import Path
    root = Path(status.__file__).resolve().parent
    assert "Agent 5" in jobhelper.__doc__ and "4-agent" not in jobhelper.__doc__ and "form" in jobhelper.__doc__
    env = (root / ".env.example").read_text(encoding="utf-8")
    assert "Email sync (Agent 5" in env and "ANTHROPIC_API_KEY=" not in env.replace("Do NOT set ANTHROPIC_API_KEY", "")
    from jobhelper import weekly
    assert "send the week" not in (weekly.__doc__ or ""), "the app never sends anything: the summary is a notification"


def test_a_mailbox_that_refuses_or_cannot_be_reached_is_one_sentence_in_the_log(isolate_data, monkeypatch, capsys):
    """The weekly run writes what these commands print into its log. A wrong password or no network used to leave a traceback."""
    import imaplib
    from jobhelper import agent5_responses, email_client
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting", date_applied="2026-09-01")])
    for error, words in ((imaplib.IMAP4.error("[AUTHENTICATIONFAILED] hunter2"), "Couldn't sign in to your email"),
                         (TimeoutError("timed out"), "could not be reached"), (KeyError("odd"), "could not be read (KeyError)")):
        monkeypatch.setattr(agent5_responses, "process_inbox", lambda jobs, lookback_days=None, _e=error, **kw: (_ for _ in ()).throw(_e))
        monkeypatch.setattr(email_client, "fetch_recent", lambda days=None, _e=error: (_ for _ in ()).throw(_e))
        for command in (("sync",), ("responses", "--scan"), ("repair-emails",)):
            assert _run(monkeypatch, *command) == 1
            out = capsys.readouterr().out
            assert words in out and "Traceback" not in out and "hunter2" not in out, (command, out)


def test_a_scan_stopped_by_a_stuck_claude_keeps_what_was_read(isolate_data, monkeypatch, capsys):
    """The scan ends at a timeout now; it must save first, as at the limit, or a reply already marked read is lost."""
    from jobhelper import agent5_responses, llm
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting", date_applied="2026-09-01")])

    def read(jobs, lookback_days=None, **kw):
        jobs[0]["status"] = "interview"                     # one reply was read before Claude stopped answering
        raise llm.CallTimedOut()
    monkeypatch.setattr(agent5_responses, "process_inbox", read)
    assert _run(monkeypatch, "responses", "--scan") == 1
    assert "What was read is saved" in capsys.readouterr().out and store.find(store.load_jobs(), "a")["status"] == "interview"


def test_retailor_keeps_the_letters_made_before_claude_stopped_answering(isolate_data, monkeypatch, capsys):
    from jobhelper import agent1_cv, agent3_letters, llm
    config.ensure_dirs()
    store.save_jobs([store.new_job(id=i, title="Dev", company=f"Co{i}", status="letter_ready", match_score=90) for i in ("a", "b")])
    monkeypatch.setattr(agent1_cv, "find_cv", lambda: None)
    done = []

    def write(job, **kw):
        if done:
            raise llm.CallTimedOut()
        job["cover_letter_file"] = "L_a.docx"
        done.append(job["id"])
        return {"letter": True, "cv": False}
    monkeypatch.setattr(agent3_letters, "generate_for", write)
    _run(monkeypatch, "retailor")
    assert store.find(store.load_jobs(), "a")["cover_letter_file"] == "L_a.docx", "the first letter's file name is saved"
    assert "did not answer" in capsys.readouterr().out

def test_the_mail_server_gets_a_time_limit_and_an_empty_answer_is_no_mail(monkeypatch):
    from jobhelper import email_client
    made = {}

    class Server:
        def __init__(self, host, port, timeout=None, ssl_context=None):
            made.update(host=host, timeout=timeout)

        def login(self, user, password): pass
        def select(self, folder, readonly=False): made["readonly"] = readonly
        def search(self, *args): return "OK", [None]
        def logout(self): made["out"] = True
    monkeypatch.setattr(email_client.imaplib, "IMAP4_SSL", Server)
    assert email_client.read_mailbox("me@example.com", "pw", "01-Oct-2026", host="imap.example.com") == email_client.Fetched([])
    assert made == {"host": "imap.example.com", "timeout": email_client.SERVER_TIMEOUT, "readonly": True, "out": True}
    assert email_client._numbers([b"1 2 3"]) == [b"1", b"2", b"3"] and email_client._numbers([]) == [] and email_client._numbers(None) == []


def test_every_mail_command_says_a_mailbox_problem_the_same_way(isolate_data, monkeypatch, capsys):
    """sync, responses --scan and repair-emails share one way to stop on the mailbox (status.scan_inbox / fetch_mail)."""
    import imaplib
    from jobhelper import agent5_responses, email_client
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting", date_applied="2026-09-01")])
    refused = imaplib.IMAP4.error("AUTHENTICATIONFAILED")
    monkeypatch.setattr(agent5_responses, "process_inbox", lambda jobs, lookback_days=None, **kw: (_ for _ in ()).throw(refused))
    monkeypatch.setattr(email_client, "fetch_recent", lambda days=None: (_ for _ in ()).throw(refused))
    said = set()
    for command in (["sync"], ["responses", "--scan"], ["repair-emails"]):
        assert _run(monkeypatch, *command) == 1, command
        said.add(capsys.readouterr().out.strip().splitlines()[-1])
    assert said == {"✗ Couldn't sign in to your email. Check its password in the app's Account card."}


def test_a_scan_that_fails_part_way_keeps_what_was_read(isolate_data, monkeypatch, capsys):
    """Each reply is marked read as it is read; a fault later lost the job changes, and the next scan skipped them."""
    from jobhelper import agent5_responses
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting", date_applied="2026-09-01")])

    def read(jobs, lookback_days=None, **kw):
        jobs[0]["status"] = "rejected"
        raise OSError("connection lost")
    monkeypatch.setattr(agent5_responses, "process_inbox", read)
    assert _run(monkeypatch, "responses", "--scan") == 1
    assert store.find(store.load_jobs(), "a")["status"] == "rejected"


def test_a_scan_whose_save_fails_does_not_say_it_was_saved(isolate_data, monkeypatch, capsys):
    from jobhelper import agent5_responses, llm
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting", date_applied="2026-09-01")])

    def read(jobs, lookback_days=None, **kw):
        raise llm.LimitReached("Claude's 5-hour limit is used up (100%).")
    monkeypatch.setattr(agent5_responses, "process_inbox", read)
    monkeypatch.setattr(store, "save_jobs", lambda jobs: (_ for _ in ()).throw(OSError("No space left on /private-data/jobs.json")))
    _run(monkeypatch, "responses", "--scan")
    out = capsys.readouterr().out
    assert "could not be saved (OSError)" in out and "is saved" not in out and "private-data" not in out


def test_a_command_that_changes_jobs_protects_the_data_inside_the_lock(isolate_data, monkeypatch, capsys):
    """#96: protect_all may encrypt jobs.json in place, so it ran outside the lock while another process held the list."""
    from jobhelper import vault
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a1", title="QA Engineer", company="Acme", status="found")])
    held = []
    monkeypatch.setattr(vault, "protect_all", lambda: held.append(store.RunLock._held) or {"state": "off"})
    assert _run(monkeypatch, "update", "a1", "waiting") == 0
    assert held == [1] and store.RunLock._held == 0


def test_a_changing_command_refused_as_busy_leaves_the_data_files_alone(jobs_held_elsewhere, monkeypatch, capsys):
    from jobhelper import vault
    called = []
    monkeypatch.setattr(vault, "protect_all", lambda: called.append(1) or {"state": "off"})
    assert _run(monkeypatch, "update", "a1", "waiting") == 1
    assert store.RunLock.COMMAND_BUSY in capsys.readouterr().out and called == []


def test_a_command_that_only_reads_takes_no_lock_and_rewrites_no_data_file(isolate_data, monkeypatch, capsys):
    from jobhelper import vault
    taken, protected = [], []
    monkeypatch.setattr(store.RunLock, "take", classmethod(lambda cls, wait=0.0: taken.append(1) or True))
    monkeypatch.setattr(vault, "protect_all", lambda: protected.append(1) or {"state": "off"})
    for argv in (["list"], ["usage"], ["followups"], ["security", "status"]):
        assert _run(monkeypatch, *argv) == 0, argv
    assert taken == [] and protected == []


# ── the hands-on check before 1.3.0: nothing said that the next line takes back ──
def test_a_mail_command_without_a_mailbox_names_no_empty_address(isolate_data, monkeypatch, capsys):
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting", date_applied="2026-09-01")])
    for name in ("IMAP_USER", "IMAP_PASSWORD", "IMAP_USER_2", "IMAP_PASSWORD_2"):
        monkeypatch.setattr(config, name, "")
    for command in (["sync"], ["responses", "--scan"]):
        assert _run(monkeypatch, *command) == 1, command
        out = capsys.readouterr().out
        assert "()" not in out and "Reading inbox" in out and out.strip().endswith("No mailbox is connected. Add your job email in the app's Account card."), out
    monkeypatch.setattr(config, "IMAP_USER", "alex.novak@example.com")         # an address with no password: named, then refused
    assert _run(monkeypatch, "sync") == 1
    assert "Reading inbox (alex.novak@example.com), last" in capsys.readouterr().out


def test_backup_all_says_encrypted_only_when_protection_is_on(isolate_data, monkeypatch, capsys):
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme")])
    assert _run(monkeypatch, "security", "backup-all") == 0
    out = capsys.readouterr().out
    assert ", encrypted, in" in out and "not encrypted" not in out
    monkeypatch.setenv("JOBHELPER_ENCRYPT", "0")                                 # protection off: what test-restore says too
    assert _run(monkeypatch, "security", "backup-all") == 0
    out = capsys.readouterr().out
    assert ", encrypted, in" not in out and "not encrypted, because protection is off on this Mac" in out
    assert _run(monkeypatch, "security", "test-restore") == 1
    assert "Protection is off on this Mac" in capsys.readouterr().out


def test_recovery_key_says_why_there_is_none_before_any_header(isolate_data, monkeypatch, capsys):
    config.ensure_dirs()
    monkeypatch.setenv("JOBHELPER_ENCRYPT", "0")
    assert _run(monkeypatch, "security", "recovery-key") == 1
    out = capsys.readouterr().out
    assert out.startswith("✗ ") and "Keep this somewhere safe" not in out
    monkeypatch.delenv("JOBHELPER_ENCRYPT")
    assert _run(monkeypatch, "security", "recovery-key") == 0
    assert capsys.readouterr().out.startswith("Keep this somewhere safe")


def test_prune_says_the_leads_go_to_not_interested_and_keeps_them(isolate_data, monkeypatch, capsys):
    """#145 W2: a lead you have applied to elsewhere is moved to Not interested, not deleted, and the command says so."""
    config.ensure_dirs()
    store.save_jobs([store.new_job(id="app", title="Data Engineer", company="Fabrikam", status="waiting"),
                     store.new_job(id="lead", title="Data Engineer", company="Fabrikam", status="found")])
    assert _run(monkeypatch, "prune") == 0
    out = capsys.readouterr().out
    assert "Moved 1 lead(s) to Not interested" in out and "Removed" not in out
    assert store.find(store.load_jobs(), "lead")["status"] == "not_interested"
