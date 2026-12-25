"""The Qt bridge between the window and the agents – everything external is stubbed."""
import ast
import time
from collections import Counter
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from jobhelper import (api_core, agent1_cv, agent2_search, agent3_letters, agent4_tracker,  # noqa: E402
                       agent5_responses, chrome, config, form_fill, form_run, integrity, letters, qt_bridge, store, ui_api, usage, vault)
from tests import test_assistant as in_browser  # noqa: E402 - its stand-in browser and its job

isolate = in_browser.isolate

READY = {"claude": True, "plan": "pro", "claude_email": "me@example.com", "paid_api": False,
         "email": True, "email_addr": "jobs@example.com", "cv": "cv.docx"}


@pytest.fixture
def bridge(qapp, isolate_data, monkeypatch):
    conn = dict(READY)
    monkeypatch.setattr(ui_api.Api, "connections", lambda self, sign_in=None: dict(conn))
    monkeypatch.setattr(config, "MODEL", config.MODEL)
    monkeypatch.setattr(config, "MIN_LEAD_SCORE", config.MIN_LEAD_SCORE)
    b = qt_bridge.Bridge()
    b.conn = conn
    return b


def _no_thread(monkeypatch):
    """Make runSearch/scanEmail record the worker instead of starting it."""
    started = []

    class FakeThread:
        def __init__(self, target=None, args=(), daemon=None):
            self.target, self.args = target, args

        def start(self):
            worker = self.args[0] if self.target.__name__ == "_counted" else self.target   # a run starts under its count of calls
            started.append(worker.__name__)

    monkeypatch.setattr(qt_bridge.threading, "Thread", FakeThread)
    return started


# ── start guards ────────────────────────────────────────────────────────────
def test_run_search_starts_when_everything_is_connected(bridge, monkeypatch):
    started = _no_thread(monkeypatch)
    assert bridge.runSearch({"where": "Brno"}) == {"ok": True}
    assert started == ["_pipeline"] and bridge.running is True


def test_run_search_refuses_a_second_run(bridge, monkeypatch):
    _no_thread(monkeypatch)
    bridge.runSearch({"where": "Brno"})
    again = bridge.runSearch({"where": "Brno"})
    assert again["ok"] is False and "already" in again["msg"]


@pytest.mark.parametrize("change, fix", [({"claude": False}, "claude"), ({"cv": ""}, "cv")])
def test_run_search_points_at_what_is_missing(bridge, monkeypatch, change, fix):
    started = _no_thread(monkeypatch)
    bridge.conn.update(change)
    result = bridge.runSearch({"where": "Brno"})
    assert result["ok"] is False and result["fix"] == fix
    assert started == [] and bridge.running is False


def test_a_sign_in_check_that_got_no_answer_is_not_called_signed_out(bridge, monkeypatch):
    """Audit: a slow `claude auth status` said "Log in to Claude first" and opened Account, though you were signed in."""
    from jobhelper import api_system
    started = _no_thread(monkeypatch)
    bridge.conn.update(claude=False, claude_unsure=True, claude_msg=api_system.UNSURE)
    for result in (bridge.runSearch({"where": "Brno"}), bridge.rescoreAll()):
        assert result == {"ok": False, "msg": api_system.UNSURE}, "no sign-in offered"
    assert started == [] and bridge.running is False


def test_a_sign_in_that_could_not_be_checked_is_no_fault_of_the_start_up_check(bridge, monkeypatch):
    """Last check: the start-up line said "You are not signed in to Claude" while the Account chip said "not checked"."""
    from jobhelper import api_system
    names = lambda result: [c["name"] for c in result["checks"]]
    assert "Claude" not in names(bridge.selfCheckFor({"claude": False, "claude_unsure": True}))
    out = bridge.selfCheckFor({"claude": False})
    assert "Claude" in names(out) and "not signed in" in next(c["problem"] for c in out["checks"] if c["name"] == "Claude")
    sent = []
    monkeypatch.setattr(ui_api.Api, "connections", lambda self, sign_in=None: (_ for _ in ()).throw(RuntimeError("broken")))
    monkeypatch.setattr(qt_bridge.threading, "Thread", lambda target=None, daemon=None: type("T", (), {"start": lambda self: target()})())
    bridge.connectionsReady.connect(sent.append)
    bridge.checkConnections()
    assert sent and sent[0]["claude_unsure"] is True and sent[0]["claude_msg"] == api_system.UNSURE
    import json
    assert "Claude" not in [c["name"] for c in json.loads(sent[0]["health"])["checks"]]


def test_run_search_refuses_the_paid_api(bridge, monkeypatch):
    started = _no_thread(monkeypatch)
    bridge.conn["paid_api"] = True
    result = bridge.runSearch({"where": "Brno"})
    assert result["ok"] is False and "ANTHROPIC_API_KEY" in result["msg"]
    assert started == []


def test_scan_email_needs_the_job_email(bridge, monkeypatch):
    started = _no_thread(monkeypatch)
    monkeypatch.setattr(config, "IMAP_USER", "")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "")
    result = bridge.scanEmail()
    assert result["ok"] is False and result["fix"] == "email" and started == []
    monkeypatch.setattr(config, "IMAP_USER", "jobs@example.com")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "abcdabcdabcdabcd")
    assert bridge.scanEmail() == {"ok": True} and started == ["_scan"]


# ── the pipeline worker ─────────────────────────────────────────────────────
def _stub_agents(monkeypatch, search=None):
    def default_search(queries, progress=None, **kw):
        if progress:
            progress(0, 2)
            progress(1, 2)
        return [store.new_job(id="n1", title="Dev", company="Acme")]

    def process(jobs, profile, progress=None, **kw):
        if progress:
            progress(0, 1)
        return {"scored": 1, "letters": 1, "tailored_cvs": 1, "skipped": 0}

    monkeypatch.setattr(agent1_cv, "load_profile", lambda current_only=False: {"seniority": "junior", "search_queries": ["dev"]})
    monkeypatch.setattr(agent1_cv, "find_cv", lambda: None)
    monkeypatch.setattr(agent2_search, "search", search or default_search)
    monkeypatch.setattr(letters, "import_letters", lambda jobs: {"scanned": 0, "linked": 0, "seeded": 0})
    monkeypatch.setattr(agent3_letters, "process", process)
    monkeypatch.setattr(agent5_responses, "annotate_progress", lambda jobs: None)
    monkeypatch.setattr(agent4_tracker, "render_all", lambda jobs: None)


def _record(bridge):
    events = []
    bridge.agentChanged.connect(lambda key, status, info: events.append(("agent", key, status)))
    bridge.progressChanged.connect(lambda key, done, total: events.append(("progress", key, done, total)))
    bridge.runFinished.connect(lambda mode, summary: events.append(("finished", mode, summary)))
    return events


def test_pipeline_runs_agents_in_order_and_reports_progress(bridge, monkeypatch):
    _stub_agents(monkeypatch)
    events = _record(bridge)
    bridge._set_running(True)
    bridge._pipeline({})
    agents = [(e[1], e[2]) for e in events if e[0] == "agent"]
    assert agents == [("a1", "running"), ("a1", "done"), ("a2", "running"), ("a2", "done"),
                      ("a3", "running"), ("a3", "done"), ("a4", "running"), ("a4", "done")]
    progress = [e[1:] for e in events if e[0] == "progress"]
    assert ("a3", 0, 1) in progress
    assert [p for p in progress if p[0] == "a2"], "search progress must reach the UI"
    assert events[-1][0] == "finished" and events[-1][2].startswith("Done")
    assert bridge.running is False
    assert [j["id"] for j in store.load_jobs()] == ["n1"]


def test_a_search_notes_what_it_alone_would_have_cost(bridge, monkeypatch):
    """The Last run card shows the price of the last run, not of everything ever asked."""
    _stub_agents(monkeypatch)
    usage.record({"cost_usd": 33.5}, tag="earlier")

    def process(jobs, profile, progress=None, **kw):
        usage.record({"cost_usd": 0.4}, tag="score")
        usage.record({"cost_usd": 0.014}, tag="letter")
        return {"scored": 1, "letters": 1, "tailored_cvs": 1, "skipped": 0}

    monkeypatch.setattr(agent3_letters, "process", process)
    bridge._set_running(True)
    bridge._pipeline({})
    last = bridge.lastRun()
    assert last["cost"] == 0.41 and last["cost_of"] == "search"


def test_a_longer_scan_can_be_asked_for_once(bridge, monkeypatch):
    started = _no_thread(monkeypatch)
    monkeypatch.setattr(config, "IMAP_USER", "jobs@example.com")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "abcdabcdabcdabcd")
    for wrong in (0, -5, 366, 100000):
        assert bridge.scanEmailBack(wrong)["ok"] is False and "between {} and {}".format(*config.LOOK_BACK_ONCE) in bridge.scanEmailBack(wrong)["msg"]
    assert started == []
    assert bridge.scanEmailBack(90) == {"ok": True} and started == ["_scan"]
    assert "running" in bridge.scanEmailBack(90)["msg"] and started == ["_scan"]


def test_a_longer_scan_reads_that_period_and_leaves_the_setting(bridge, monkeypatch):
    seen = []

    def read(jobs, lookback_days=None, progress=None, on_limit=None):
        seen.append(lookback_days)
        return agent5_responses.ScanStats(scanned=45, already_read=40, asked=5)

    monkeypatch.setattr(agent5_responses, "process_inbox", read)
    for name in ("backfill_roles", "annotate_progress", "build_report"):
        monkeypatch.setattr(agent5_responses, name, lambda jobs: None)
    monkeypatch.setattr(agent4_tracker, "render_all", lambda jobs: None)
    events = _record(bridge)
    before = bridge.options()["scan_days"]
    bridge._scan(90)
    bridge._scan()
    assert seen == [90, before] and bridge.options()["scan_days"] == before
    assert bridge.lastRun()["scan_detail"] == "45 · 5 asked"
    assert "Scanned 45 emails (40 read before, 5 sent to Claude) · 0 new." in events[-1][2]


def test_saving_a_mailbox_tries_it_first(bridge, monkeypatch):
    from jobhelper import email_client
    saved, tried = [], []
    monkeypatch.setattr(config, "set_imap", lambda user, pwd, lookback=None, host=None: saved.append((1, user, pwd, host)))
    monkeypatch.setattr(config, "set_imap2", lambda user, pwd, host=None: saved.append((2, user, pwd, host)))
    monkeypatch.setattr(config, "IMAP_USER", "main@gmail.com")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "oldpasswordoldpw")
    monkeypatch.setattr(config, "IMAP_PASSWORD_2", "")
    answer = {"ok": True, "msg": ""}
    monkeypatch.setattr(email_client, "try_login", lambda user, password, timeout=8.0, host="": tried.append((user, password, host)) or dict(answer))
    check = bridge._save_email_checked
    # wrong input never reaches the mail server; each refusal names the box it is about
    assert check(3, "a@gmail.com", "abcdabcdabcdabcd")["ok"] is False
    assert check(1, "not an address", "abcdabcdabcdabcd")["field"] == "address"
    main = check(2, "MAIN@gmail.com", "abcdabcdabcdabcd")
    assert "main job email" in main["msg"] and main["field"] == "address"
    assert check(2, "two@gmail.com", "") == {"ok": False, "msg": "Enter the password for that address.", "field": "password"}
    assert "16 letters" in check(2, "two@gmail.com", "short")["msg"] and check(2, "two@gmail.com", "abcdabcdabcd1234")["field"] == "password"
    assert check(1, "me@smallfirm.example", "secret123", "not a server")["field"] == "server"
    assert check(1, "me@smallfirm.example", "secret123")["field"] == "server"            # no server typed for an unknown provider
    assert check(1, "me@outlook.com", "secret123")["field"] == "address"
    assert tried == [] and saved == []
    # accepted: saved; an empty password means the one already kept
    assert check(1, " main@gmail.com ", "") == {"ok": True}
    assert tried == [("main@gmail.com", "oldpasswordoldpw", "imap.gmail.com")] and saved == [(1, "main@gmail.com", "oldpasswordoldpw", "")]
    # refused: not saved, and the reason does not repeat the password
    answer.update(ok=False, msg="The mail server refused this address and password.", field="password")
    result = check(2, "two@gmail.com", "wrongwrongwrongw")
    assert result["ok"] is False and "refused" in result["msg"] and "wrongwrongwrongw" not in result["msg"] and len(saved) == 1
    assert result["field"] == "password"
    answer.update(msg=email_client.UNTRUSTED, field="server")                          # a certificate fault is the server's
    assert check(2, "two@gmail.com", "abcdabcdabcdabcd")["field"] == "server"
    answer.pop("field")
    # the server cannot be reached: saved, with a note
    answer.update(ok=None, msg="The mail server could not be reached. The password was not tried.")
    result = check(2, "two@gmail.com", "abcdabcdabcdabcd")
    assert result["ok"] is True and "not tried" in result["note"] and saved[-1] == (2, "two@gmail.com", "abcdabcdabcdabcd", "")


def test_a_mailbox_at_any_provider_can_be_connected(bridge, monkeypatch):
    """It used to be Gmail or nothing: a 16-letter password was demanded and Google's server was asked, whatever the address."""
    from jobhelper import email_client
    saved, tried = [], []
    monkeypatch.setattr(config, "set_imap", lambda user, pwd, lookback=None, host=None: saved.append((user, pwd, host)))
    monkeypatch.setattr(config, "IMAP_USER", "")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "")
    monkeypatch.setattr(email_client, "try_login", lambda user, password, timeout=8.0, host="": tried.append(host) or {"ok": True, "msg": ""})
    check = bridge._save_email_checked
    # a provider the app knows: the server comes from the address, and its own kind of password is accepted
    assert check(1, "me@seznam.cz", "My-Real.Pass9") == {"ok": True}
    assert check(1, "me@icloud.com", "abcd-efgh-ijkl-mnop") == {"ok": True}
    assert tried == ["imap.seznam.cz", "imap.mail.me.com"] and saved[-1] == ("me@icloud.com", "abcd-efgh-ijkl-mnop", "")
    # a provider it does not know: the server must be typed, and must look like one
    assert "IMAP server" in check(1, "me@smallfirm.example", "secret123")["msg"]
    for wrong in ("imap", "http://imap.smallfirm.example", "imap smallfirm", "imap..example", "-imap.example.com", "imap.example.com/x"):
        assert "not a mail server's name" in check(1, "me@smallfirm.example", "secret123", wrong)["msg"], wrong
    assert check(1, "me@smallfirm.example", "secret123", " IMAP.SmallFirm.example ") == {"ok": True}
    assert tried[-1] == "imap.smallfirm.example" and saved[-1] == ("me@smallfirm.example", "secret123", "imap.smallfirm.example")
    # a company address hosted by Google: typing Google's server brings Google's password rule with it
    assert "16 letters" in check(1, "me@smallfirm.example", "secret123", "imap.gmail.com")["msg"]
    # providers that cannot be read with a password say so, and say what to do instead
    for address in ("me@outlook.com", "me@hotmail.com", "me@proton.me"):
        result = check(1, address, "whatever123")
        assert result["ok"] is False and "Forward your job mail" in result["msg"], address
    # a password a mail server cannot take here
    assert "English letters" in check(1, "me@seznam.cz", "пароль123")["msg"]
    assert "the most is 128" in check(1, "me@seznam.cz", "x" * 129)["msg"]
    assert len(saved) == 3


def test_what_the_app_knows_about_a_mail_provider(bridge):
    gmail = bridge.mailServer("me@gmail.com", "")
    assert gmail["host"] == "imap.gmail.com" and gmail["known"] is True and gmail["gmail"] is True and "Google App Password" in gmail["hint"]
    assert bridge.mailServer("ME@Yahoo.com", "")["host"] == "imap.mail.yahoo.com"
    unknown = bridge.mailServer("me@smallfirm.example", "")
    assert unknown["host"] == "" and unknown["known"] is False and "imap.smallfirm.example" in unknown["hint"] and unknown["problem"] == ""
    assert bridge.mailServer("me@smallfirm.example", "mail.smallfirm.example")["host"] == "mail.smallfirm.example"
    assert "Outlook.com" in bridge.mailServer("me@outlook.com", "")["problem"]
    assert bridge.mailServer("", "") == {"host": "", "known": False, "gmail": False, "hint": "", "problem": "", "about": ""}


def test_each_mailbox_is_read_from_its_own_server(bridge, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / ".env")
    for name in ("IMAP_USER", "IMAP_PASSWORD", "IMAP_USER_2", "IMAP_PASSWORD_2", "IMAP_HOST", "IMAP_HOST_2"):
        monkeypatch.setattr(config, name, "")
        monkeypatch.delenv(name, raising=False)
    assert bridge._save_email_checked(1, "me@gmail.com", "abcdabcdabcdabcd") == {"ok": True}
    assert bridge._save_email_checked(2, "me@smallfirm.example", "secret123", "imap.smallfirm.example") == {"ok": True}
    boxes = config.mailboxes()
    assert [(b["user"], b["host"]) for b in boxes] == [("me@gmail.com", "imap.gmail.com"), ("me@smallfirm.example", "imap.smallfirm.example")]
    env_text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "IMAP_HOST_2=imap.smallfirm.example" in env_text and "IMAP_HOST=" not in env_text.replace("IMAP_HOST_2", "") and "secret123" not in env_text
    assert bridge.removeEmail2() == {"ok": True} and config.IMAP_HOST_2 == "" and "IMAP_HOST_2" not in (tmp_path / ".env").read_text(encoding="utf-8")
    # an old set-up with no server written anywhere is still Gmail's
    monkeypatch.setattr(config, "IMAP_USER", "someone@oldsetup.example")
    assert config.imap_host(1) == "imap.gmail.com"


def test_the_mailbox_check_answers_the_window(bridge, monkeypatch):
    got = []
    bridge.emailSaved.connect(got.append)
    monkeypatch.setattr(qt_bridge.Bridge, "_save_email_checked", lambda self, box, user, password, host="": (_ for _ in ()).throw(RuntimeError("boom")))
    bridge.saveEmailChecked(2, "two@example.com", "abcdabcdabcdabcd", "")
    from PySide6.QtTest import QTest
    for _ in range(100):
        QTest.qWait(10)
        time.sleep(0.005)
        if got:
            break
    assert got == [{"ok": False, "msg": "The mailbox could not be saved.", "box": 2}]


def test_an_email_scan_notes_its_own_cost(bridge, monkeypatch):
    usage.record({"cost_usd": 33.5}, tag="earlier")

    def read(jobs, lookback_days=None, progress=None, on_limit=None):
        usage.record({"cost_usd": 0.075}, tag="email")
        return agent5_responses.ScanStats(scanned=5)

    monkeypatch.setattr(agent5_responses, "process_inbox", read)
    for name in ("backfill_roles", "annotate_progress", "build_report"):
        monkeypatch.setattr(agent5_responses, name, lambda jobs: None)
    monkeypatch.setattr(agent4_tracker, "render_all", lambda jobs: None)
    bridge._scan()
    last = bridge.lastRun()
    assert last["cost"] == 0.07 or last["cost"] == 0.08
    assert last["cost_of"] == "email scan" and last["scan"].endswith("0 new")


def test_a_run_that_asked_nothing_cost_nothing(bridge, monkeypatch):
    _stub_agents(monkeypatch)
    usage.record({"cost_usd": 12.0}, tag="earlier")
    bridge._set_running(True)
    bridge._pipeline({})
    assert bridge.lastRun()["cost"] == 0.0


def test_pipeline_uses_the_keywords_from_options(bridge, monkeypatch):
    asked = {}

    def search(queries, progress=None, **kw):
        asked.update(queries=list(queries), where=kw["where"], source=kw["source"].kinds)
        return []

    _stub_agents(monkeypatch, search)
    bridge._pipeline({"queries": ["qa engineer"], "where": "Brno", "sources": ["linkedin"]})
    assert asked == {"queries": ["qa engineer"], "where": "Brno", "source": ("linkedin",)}
    bridge._pipeline({"queries": ["qa engineer"], "where": "Brno", "sources": ["remote", "boards"]})
    assert asked["source"] == ("boards", "remote")                                              # what Options ticks, in one search


def test_pipeline_failure_ends_cleanly(bridge, monkeypatch):
    def broken(queries, **kw):
        raise RuntimeError("No usable job source")

    _stub_agents(monkeypatch, broken)
    events = _record(bridge)
    bridge._set_running(True)
    bridge._pipeline({})
    assert events[-1] == ("finished", "search", "Error: No usable job source")
    assert bridge.running is False


# ── connections and settings ────────────────────────────────────────────────
def test_check_connections_answers_through_the_signal(bridge, qapp):
    got = []
    bridge.connectionsReady.connect(lambda info: got.append(dict(info)))
    bridge.checkConnections()
    deadline = time.time() + 5
    while not got and time.time() < deadline:      # the answer is queued to the UI thread
        qapp.processEvents()
        time.sleep(0.02)
    assert got and got[0]["claude"] is True and got[0]["plan"] == "pro"


CV_WORDS = ("Mara Example, Junior Developer. Built an internal REST API in Django, wrote pytest suites and cut a nightly "
            "report from forty to six minutes at Northwind Parcel in Brno.")


def _cv_file(path, words=CV_WORDS):
    """A small Word CV of an invented person, with enough text for the app to use."""
    import docx
    path.parent.mkdir(parents=True, exist_ok=True)
    d = docx.Document()
    d.add_paragraph(words)
    d.save(str(path))
    return path


def test_set_master_cv_copies_the_file(bridge, tmp_path):
    src = _cv_file(tmp_path / "outside" / "My CV.docx")
    result = bridge._set_master_cv("file://" + str(src).replace(" ", "%20"))
    assert result == {"ok": True, "name": "My CV.docx"}
    assert (config.CV_DIR / "My CV.docx").read_bytes() == src.read_bytes()
    assert bridge._set_master_cv(str(config.CV_DIR / "My CV.docx")) == {"ok": True, "name": "My CV.docx"}


def test_a_damaged_or_empty_cv_is_refused_and_an_old_one_is_kept(bridge, tmp_path):
    """Hands-on check F1: an 8-byte broken.docx and an empty PDF were taken as your CV with a green tick."""
    broken = tmp_path / "broken.docx"
    broken.write_bytes(b"not docx")
    assert "cannot be read" in bridge._set_master_cv(str(broken))["msg"]
    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    assert "empty" in bridge._set_master_cv(str(empty))["msg"]
    thin = _cv_file(tmp_path / "thin.docx", "Mara")
    assert "almost no text" in bridge._set_master_cv(str(thin))["msg"]
    first = _cv_file(tmp_path / "a" / "Mara_CV.docx")
    assert bridge._set_master_cv(str(first))["ok"] is True
    second = _cv_file(tmp_path / "b" / "Mara_CV.docx", CV_WORDS + " Also speaks Czech.")
    assert bridge._set_master_cv(str(second))["ok"] is True
    kept = list((vault.backups_dir() / "cv_versions").glob("*"))
    assert kept, "the CV of the same name was kept before it was replaced"


def test_set_master_cv_rejects_bad_files(bridge, tmp_path):
    picture = tmp_path / "photo.png"
    picture.write_bytes(b"x")
    assert bridge._set_master_cv(str(picture))["ok"] is False
    missing = bridge._set_master_cv(str(tmp_path / "nope.docx"))
    assert missing == {"ok": False, "msg": "File not found."}


def test_save_options_applies_model_and_lead_floor(bridge):
    bridge.saveOptions({"model": "opus", "min_lead_score": 40})
    assert (config.MODEL, config.MIN_LEAD_SCORE) == ("opus", 40)
    assert bridge.options()["model"] == "opus"


def test_save_companies_tolerates_odd_rows(bridge):
    result = bridge.saveCompanies([{"name": "Proton", "ats": "greenhouse", "token": "proton"}, 42, None])
    assert bridge.companies() == [{"name": "Proton", "ats": "greenhouse", "token": "proton"}]
    assert result["ok"] is False and "Not saved: 42, None" in result["msg"], "an odd row is named, never dropped silently"


def test_save_email_writes_to_env(bridge, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ENV_PATH", tmp_path / ".env")
    for name in ("IMAP_USER", "IMAP_PASSWORD"):
        monkeypatch.setattr(config, name, "")
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(config, "IMAP_HOST", "")
    assert bridge._save_email_checked(1, "jobs@gmail.com", "abcdabcdabcdabcd") == {"ok": True}
    env_text = (tmp_path / ".env").read_text(encoding="utf-8")
    assert "IMAP_USER=jobs@gmail.com" in env_text and "abcdabcdabcdabcd" not in env_text
    assert vault.get_secret(vault.IMAP_ACCOUNT) == "abcdabcdabcdabcd"
    assert bridge._save_email_checked(1, "other@gmail.com", "") == {"ok": True}        # blank keeps the password
    assert config.IMAP_PASSWORD == "abcdabcdabcdabcd" and config.IMAP_USER == "other@gmail.com"


# ── data protection ─────────────────────────────────────────────────────────
def test_run_search_refuses_while_the_data_is_locked(bridge, monkeypatch):
    started = _no_thread(monkeypatch)
    bridge.conn["vault"] = "locked"
    result = bridge.runSearch({"where": "Brno"})
    assert result["ok"] is False and result["fix"] == "vault" and started == []


def test_run_search_refuses_files_changed_outside_the_app(bridge, monkeypatch):
    started = _no_thread(monkeypatch)
    bridge.conn["changed_files"] = ["CV rules"]
    result = bridge.runSearch({"where": "Brno"})
    assert result["ok"] is False and result["fix"] == "integrity" and "CV rules" in result["msg"]
    assert started == []


def test_choosing_a_cv_in_the_app_counts_as_approved(bridge, tmp_path):
    integrity.approve()
    src = _cv_file(tmp_path / "outside" / "cv.docx")
    assert bridge._set_master_cv(str(src))["ok"] is True
    assert integrity.problems() == []


def test_approve_changes_clears_the_warning(bridge):
    config.ensure_dirs()
    config.CV_INSTRUCTION.write_text("rules v1", encoding="utf-8")
    integrity.approve()
    config.CV_INSTRUCTION.write_text("rules v2 - edited by hand", encoding="utf-8")
    assert [f["name"] for f in integrity.problems()] == ["cv_rules"]
    assert "cv_rules" in bridge.approveChanges()
    assert integrity.problems() == []


# ── Stop ────────────────────────────────────────────────────────────────────
def test_stop_does_nothing_when_idle(bridge):
    assert bridge.stopRun() is False


def test_stop_during_scoring_saves_finished_jobs(bridge, monkeypatch):
    rendered = []

    def process(jobs, profile, progress=None, **kw):
        for n, job in enumerate(jobs):
            progress(n, len(jobs))               # the stop point before each job
            job["match_score"] = 80
            if n == 0:
                bridge.stopRun()                 # user presses Stop while job 1 is being written
        return {"scored": len(jobs), "letters": 0, "tailored_cvs": 0, "skipped": 0}

    def search(queries, progress=None, **kw):
        return [store.new_job(id="n1", title="Dev", company="Acme"), store.new_job(id="n2", title="Dev", company="Beta")]

    _stub_agents(monkeypatch, search)
    monkeypatch.setattr(agent3_letters, "process", process)
    monkeypatch.setattr(agent4_tracker, "render_all", lambda jobs: rendered.append(len(jobs)))
    events = _record(bridge)
    bridge._stop.clear()
    bridge._set_running(True)
    bridge._pipeline({})
    assert events[-1][0] == "finished" and events[-1][2].startswith("Stopped")
    assert bridge.running is False and rendered == [2]
    saved = {j["id"]: j["match_score"] for j in store.load_jobs()}
    assert saved == {"n1": 80, "n2": None}                    # job 1 kept, job 2 never started
    assert ("a4", "running") not in [(e[1], e[2]) for e in events if e[0] == "agent"]


def test_stop_during_search_ends_before_scoring(bridge, monkeypatch):
    def search(queries, progress=None, **kw):
        bridge.stopRun()
        progress(0, 3)
        raise AssertionError("the search must stop at the next request")

    _stub_agents(monkeypatch, search)
    monkeypatch.setattr(agent3_letters, "process", lambda *a, **k: pytest.fail("scoring must not start"))
    events = _record(bridge)
    bridge._stop.clear()
    bridge._set_running(True)
    bridge._pipeline({})
    assert events[-1][2].startswith("Stopped") and bridge.running is False


def test_a_folder_a_scan_could_not_read_is_named_at_its_end(bridge, monkeypatch):
    warning = "The spam folder of jordan@example.com could not be read."
    monkeypatch.setattr(agent5_responses, "process_inbox", lambda jobs, lookback_days=None, progress=None, on_limit=None:
                        agent5_responses.ScanStats(scanned=3, asked=1, warnings=(warning,)))
    for name in ("backfill_roles", "annotate_progress", "build_report"):
        monkeypatch.setattr(agent5_responses, name, lambda jobs: None)
    monkeypatch.setattr(agent4_tracker, "render_all", lambda jobs: None)
    events = _record(bridge)
    bridge._scan(30)
    assert events[-1][2] == "Scanned 3 emails (0 read before, 1 sent to Claude) · 0 new. " + warning
    monkeypatch.setattr(agent5_responses, "process_inbox", lambda jobs, lookback_days=None, progress=None, on_limit=None:
                        agent5_responses.ScanStats(scanned=3, asked=1))
    bridge._scan(30)
    assert events[-1][2].endswith("· 0 new."), "the next scan does not repeat an old warning"


def test_a_scan_refused_by_an_untrusted_certificate_says_so(bridge, monkeypatch):
    import ssl
    from jobhelper import email_client

    def refused(jobs, **kw):
        raise ssl.SSLCertVerificationError(1, "certificate verify failed: self-signed certificate")
    monkeypatch.setattr(agent5_responses, "process_inbox", refused)
    events = _record(bridge)
    bridge._scan(30)
    assert events[-1][1:] == ("scan", email_client.UNTRUSTED)


@pytest.mark.parametrize("fault, said, noted", [
    (lambda: __import__("socket").gaierror(8, "nodename nor servname"), "could not be found", False),
    (lambda: TimeoutError(), "did not answer in time", False),
    (lambda: KeyError("x"), "fault in the app", True),
    (lambda: PermissionError(13, "disk"), "fault in the app", True)])      # a disk fault is no network fault
def test_a_failed_scan_says_its_cause_and_writes_down_an_app_fault(bridge, monkeypatch, fault, said, noted):
    """Hands-on check F16: every failure said "check your connection", and a disk fault was taken for a network one."""
    from jobhelper import trouble
    written = []
    monkeypatch.setattr(trouble, "note", lambda where, e: written.append(where))

    def failing(jobs, **kw):
        raise fault()
    monkeypatch.setattr(agent5_responses, "process_inbox", failing)
    events = _record(bridge)
    bridge._scan(30)
    assert events[-1][1] == "scan" and events[-1][2].startswith("Email scan failed. ") and said in events[-1][2]
    assert bool(written) is noted

def test_stop_during_email_scan_saves_progress(bridge, monkeypatch):
    def process_inbox(jobs, progress=None, **kw):
        progress(0, 5)
        jobs[0]["status"] = "interview"
        bridge.stopRun()
        progress(1, 5)
        raise AssertionError("the scan must stop before the second email")

    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting")])
    monkeypatch.setattr(agent5_responses, "process_inbox", process_inbox)
    monkeypatch.setattr(agent4_tracker, "render_all", lambda jobs: None)
    events = _record(bridge)
    bridge._stop.clear()
    bridge._set_running(True)
    bridge._scan()
    assert events[-1] == ("finished", "scan", "Stopped. Emails read before that are saved.")
    assert ("progress", "a5", 0, 5) in events
    assert store.load_jobs()[0]["status"] == "interview" and bridge.running is False


def test_a_new_run_clears_an_old_stop_request(bridge, monkeypatch):
    _no_thread(monkeypatch)
    bridge._stop.set()
    assert bridge.runSearch({"where": "Brno"}) == {"ok": True}
    assert not bridge._stop.is_set()


# ── job detail and follow-ups ───────────────────────────────────────────────
def test_job_detail_and_followup_slots(bridge, qapp):
    from datetime import date, timedelta
    store.save_jobs([store.new_job(id="w", title="QA Engineer", company="Acme", status="waiting",
                                   date_applied=(date.today() - timedelta(days=20)).isoformat(),
                                   description="Python and Kubernetes")])
    detail = bridge.jobDetail("w")
    assert detail["title"] == "QA Engineer" and detail["followup"]["due"] is True
    assert "Kubernetes" in detail["missing"]
    assert bridge.jobDetail("nope") == {}
    draft = bridge.followupDraft("w")
    assert "QA Engineer" in draft["subject"] and "Acme" in draft["body"]
    assert bridge.copyText(draft["body"]) is True
    assert bridge.markFollowedUp("w") is True and bridge.markFollowedUp("nope") is False
    assert bridge.jobDetail("w")["followup"]["due"] is False


def test_email_scan_uses_the_period_from_options(bridge, monkeypatch):
    seen = {}
    monkeypatch.setattr(agent5_responses, "process_inbox",
                        lambda jobs, lookback_days=None, progress=None, on_limit=None: seen.update(days=lookback_days) or
                        agent5_responses.ScanStats())
    for name in ("backfill_roles", "annotate_progress", "build_report"):
        monkeypatch.setattr(agent5_responses, name, lambda jobs: None)
    monkeypatch.setattr(agent4_tracker, "render_all", lambda jobs: None)
    assert bridge.options()["scan_days"] == config.IMAP_LOOKBACK_DAYS
    bridge.saveOptions({**bridge.options(), "scan_days": 14})
    bridge._scan()
    assert seen == {"days": 14}


def test_pipeline_drops_a_lead_already_listed_from_another_board(bridge, monkeypatch):
    store.save_jobs([store.new_job(id="jobscz-1", title="IT Helpdesk Specialist", company="RÖDL", match_score=35)])

    def search(queries, progress=None, **kw):
        return [store.new_job(id="pracecz-9", title="IT Helpdesk Specialist", company="Rödl"),
                store.new_job(id="new", title="QA Engineer", company="Beta")]

    _stub_agents(monkeypatch, search)
    events = _record(bridge)
    bridge._pipeline({})
    assert sorted(j["id"] for j in store.load_jobs()) == ["jobscz-1", "new"]
    assert ("agent", "a2", "done") in [e[:3] for e in events]


def test_pipeline_passes_full_time_only_from_options(bridge, monkeypatch):
    seen = []

    def search(queries, progress=None, **kw):
        seen.append(kw["full_time_only"])
        return []

    _stub_agents(monkeypatch, search)
    bridge._pipeline({})
    bridge._pipeline({"full_time_only": False})
    assert seen == [True, False]


def test_search_and_scan_results_are_kept_for_the_last_run_card(bridge, monkeypatch):
    _stub_agents(monkeypatch)
    bridge._pipeline({})
    saved = bridge.lastRun()
    assert saved["found"] == "+1 new" and (saved["letters"], saved["cvs"]) == (1, 1) and saved["when"]
    assert vault.file_is_encrypted(config.DATA_DIR / "last_run.json")
    monkeypatch.setattr(agent5_responses, "process_inbox",
                        lambda jobs, lookback_days=None, progress=None, on_limit=None:
                        agent5_responses.ScanStats(scanned=9, new_responses=2, rejections=1))
    for name in ("backfill_roles", "annotate_progress", "build_report"):
        monkeypatch.setattr(agent5_responses, name, lambda jobs: None)
    bridge._scan()
    again = qt_bridge.Bridge().lastRun()                       # a fresh start still knows
    assert again["scan"].endswith("· 2 new") and again["found"] == "+1 new"


# ── dates, notes, pasted replies, CV comparison ─────────────────────────────
def test_reminder_slot_sends_one_notification_per_due_date(bridge, monkeypatch):
    from datetime import date, timedelta

    from jobhelper import notify, store
    sent = []
    monkeypatch.setattr(notify, "send", lambda message, subtitle="": sent.append((message, subtitle)) or True)
    store.save_jobs([store.new_job(id="a", title="Developer", company="Acme", status="waiting"),
                     store.new_job(id="b", title="Tester", company="Beta", status="waiting")])
    today, later = date.today().isoformat(), (date.today() + timedelta(days=9)).isoformat()
    assert bridge.setEvent("a", today, "", "deadline", "")["ok"] is True
    assert bridge.setEvent("b", later, "09:00", "interview", "")["ok"] is True
    assert bridge.setEvent("a", "tomorrow", "", "deadline", "")["ok"] is False
    assert [u["id"] for u in bridge.upcoming()] == ["a", "b"]
    assert bridge.remind() == 1 and bridge.remind() == 0
    assert sent == [("Today: deadline · Acme", "Reminder")]
    assert bridge.clearEvent("a")["ok"] is True and [u["id"] for u in bridge.upcoming()] == ["b"]


def test_notes_and_compare_slots(bridge):
    from jobhelper import planner, store
    store.save_jobs([store.new_job(id="a", title="Developer", company="Acme", status="waiting")])
    assert bridge.saveCompanyNotes("Acme", {"contact": "Jana"}) == {
        "ok": True,
        "msg": "Saved for Acme.",
    }
    assert planner.company_notes("ACME")["contact"] == "Jana"
    assert bridge.saveCompanyNotes("", {"contact": "Jana"})["ok"] is False
    assert bridge.cvCompare("a")["ok"] is False                 # no adapted CV: a reason, not a crash


def test_add_reply_answers_through_the_signal_even_on_failure(bridge, monkeypatch, qapp):
    import time

    from jobhelper import store, ui_api as api_module
    store.save_jobs([store.new_job(id="a", title="Developer", company="Acme", status="waiting")])
    got = []
    bridge.replyReady.connect(got.append)

    def boom(self, job_id, text):
        raise RuntimeError("disk full")
    monkeypatch.setattr(api_module.Api, "add_reply", boom)
    bridge.addReply("a", "Thank you for applying, we will get back to you soon.")
    for _ in range(200):
        time.sleep(0.01)
        qapp.processEvents()
        if got:
            break
    assert got == [{"ok": False, "msg": "disk full", "job_id": "a"}]


def test_a_search_saves_what_it_filtered_out_and_counts_it(bridge, monkeypatch):
    from jobhelper import store

    def search(queries, progress=None, dropped=None, **kw):
        agent2_search.note_dropped(dropped, {"title": "Intern", "company": "Acme", "url": "https://example.com/i"},
                                   "skip word", 'The title has a word you skip ("intern").')
        return [store.new_job(id="n1", title="Dev", company="Acme"),
                store.new_job(id="n2", title="QA Engineer", company="Beta")]
    _stub_agents(monkeypatch, search)
    store.save_jobs([store.new_job(id="old", title="QA Engineer", company="Beta", status="waiting")])
    bridge._pipeline({})
    saved = bridge.filteredOut()
    assert [(r["group"], r["title"]) for r in saved["rows"]] == [("skip word", "Intern"), ("already applied", "QA Engineer")]
    assert bridge.lastRun()["filtered"] == 2
    opened = []
    monkeypatch.setattr(api_core.Desktop, "open", lambda self, target: opened.append(target) or True)
    assert bridge.openFiltered(0) == {"ok": True} and opened == ["https://example.com/i"]
    assert bridge.openFiltered(1) == {"ok": False}


def test_pipeline_passes_level_words_and_years_from_options(bridge, monkeypatch):
    seen = []

    def search(queries, progress=None, **kw):
        seen.append((kw["level_words"], kw["max_years"]))
        return []
    _stub_agents(monkeypatch, search)
    bridge._pipeline({})
    bridge._pipeline({"level_words": [], "max_years": 0})
    assert "senior" in seen[0][0] and seen[0][1] == 4                 # a junior CV: the usual words and limit
    assert seen[1] == ([], 0)


def test_run_search_needs_a_city(bridge, monkeypatch):
    _no_thread(monkeypatch)
    got = bridge.runSearch({})
    assert got == {"ok": False, "fix": "city", "msg": "Choose the city to search in first (Options)."}
    assert bridge.runSearch({"where": "   "})["fix"] == "city"
    bridge._api.save_options({"where": "Vienna"})                        # a saved city is enough
    assert bridge.runSearch({}) == {"ok": True}


def test_draft_answers_reports_through_the_signal(bridge, monkeypatch, qapp):
    import time

    from jobhelper import store, ui_api as api_module
    store.save_jobs([store.new_job(id="a", title="Developer", company="Acme")])
    got = []
    bridge.answersReady.connect(got.append)
    monkeypatch.setattr(api_module.Api, "make_form_answers", lambda self, job_id, text: {"ok": True, "count": 2, "to_check": 1})
    bridge.draftAnswers("a", "Why us?\nSalary?")
    for _ in range(200):
        time.sleep(0.01)
        qapp.processEvents()
        if got:
            break
    assert got == [{"ok": True, "count": 2, "to_check": 1, "job_id": "a"}]

    def boom(self, job_id, text):
        raise RuntimeError("disk full")
    monkeypatch.setattr(api_module.Api, "make_form_answers", boom)
    bridge.draftAnswers("a", "Why us?")
    for _ in range(200):
        time.sleep(0.01)
        qapp.processEvents()
        if len(got) == 2:
            break
    assert got[1] == {"ok": False, "msg": "disk full", "job_id": "a"}
    assert bridge.formAnswers("a")["company"] == "Acme" and bridge.saveFormAnswers("a", [{"question": "Q?", "answer": "A."}])["count"] == 1


# ── score again ─────────────────────────────────────────────────────────────
def test_score_all_again_runs_like_a_search_and_reports(bridge, monkeypatch):
    from jobhelper import llm, store
    monkeypatch.setattr(agent1_cv, "load_profile", lambda current_only=False: {"target_roles": ["Python developer"]})
    monkeypatch.setattr(agent4_tracker, "render_all", lambda jobs: None)
    store.save_jobs([store.new_job(id="e", title="Economist", company="A", match_score=80, description="x"),
                     store.new_job(id="d", title="Developer", company="B", match_score=60, description="y"),
                     store.new_job(id="app", title="QA", company="C", status="waiting", match_score=70)])
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"scores": [{"id": "J1", "match_score": 30, "match_reason": "Another field."},
                                                                   {"id": "J2", "match_score": 72, "match_reason": "Fits."}]})
    events = _record(bridge)
    assert bridge.rescorePlan() == {"jobs": 2, "calls": 1}
    bridge._rescore()
    saved = {j["id"]: j["match_score"] for j in store.load_jobs()}
    assert saved == {"e": 30, "d": 72, "app": 70}                              # an application is never rescored
    finished = [e for e in events if e[0] == "finished"]
    assert finished[-1][1:] == ("rescore", "Scored 2 jobs again: 2 changed (1 lower, 1 higher).")
    assert ("agent", "a3", "done") in [e[:3] for e in events] and bridge._api.live is None


def test_score_all_again_refuses_when_there_is_nothing_or_no_sign_in(bridge, monkeypatch):
    from jobhelper import store
    _no_thread(monkeypatch)
    assert bridge.rescoreAll() == {"ok": False, "msg": "There are no scored new jobs to score again."}
    store.save_jobs([store.new_job(id="e", title="Economist", company="A", match_score=80)])
    bridge.conn["claude"] = False
    assert bridge.rescoreAll()["fix"] == "claude"
    bridge.conn["claude"] = True
    assert bridge.rescoreAll() == {"ok": True}
    assert bridge.rescoreAll() == {"ok": False, "msg": "A run is already in progress."}


def test_score_again_for_one_job_answers_through_the_signal(bridge, monkeypatch, qapp):
    import time

    from jobhelper import ui_api as api_module
    got = []
    bridge.rescoreReady.connect(got.append)
    monkeypatch.setattr(api_module.Api, "rescore_one", lambda self, job_id: {"ok": True, "score": 30, "before": 80})
    bridge.rescoreJob("e")
    for _ in range(200):
        time.sleep(0.01)
        qapp.processEvents()
        if got:
            break
    assert got == [{"ok": True, "score": 30, "before": 80, "job_id": "e"}]


# ── the bridge and the main window are put together from parts ──────────────
def test_every_bridge_call_in_the_window_is_a_real_slot_and_no_name_is_defined_twice():
    import re

    from jobhelper import bridge_jobs, bridge_runs
    parts = [qt_bridge.Bridge, bridge_runs.RunSlots, bridge_jobs.JobSlots]
    seen = {}
    for part in parts:
        for name in vars(part):
            if name.startswith("__") or name == "staticMetaObject":
                continue
            assert name not in seen, f"{name} is defined in {seen[name].__name__} and in {part.__name__}"
            seen[name] = part
    root = Path(qt_bridge.__file__).resolve().parent.parent / "ui_qt"
    text = "\n".join(p.read_text(encoding="utf-8") for p in list(root.glob("*.qml")) + list(root.glob("*.js")))
    called = set(re.findall(r"\bbridge\.([A-Za-z_]\w*)\(", text)) - {"running"}        # `running` is a property, named in a comment
    meta = qt_bridge.Bridge.staticMetaObject
    slots = {bytes(meta.method(i).name()).decode() for i in range(meta.methodCount())}
    assert len(called) > 80 and called <= slots, sorted(called - slots)


def test_the_main_window_is_made_of_its_parts():
    root = Path(qt_bridge.__file__).resolve().parent.parent / "ui_qt"
    main = (root / "Main.qml").read_text(encoding="utf-8")
    for part in ("NavPanel", "StagePanel", "StatusPanel", "PipelineBar"):
        assert (root / f"{part}.qml").is_file() and f"{part} {{ id: " in main, part
    assert 'import "views.js" as Views' in main and len(main.splitlines()) < 600
    stage = (root / "StagePanel.qml").read_text(encoding="utf-8")
    assert "theme: theme;" not in stage            # inside a part that would bind a robot's theme to itself


def test_a_saved_mailbox_can_be_tried(bridge, monkeypatch):
    from PySide6.QtTest import QTest

    from jobhelper import email_client
    got, tried = [], []
    bridge.emailTested.connect(got.append)

    def wait(n):
        for _ in range(200):
            QTest.qWait(10)
            time.sleep(0.005)
            if len(got) >= n:
                return
    monkeypatch.setattr(config, "IMAP_USER", "")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "")
    bridge.testMailbox(1)
    wait(1)
    assert got[-1] == {"ok": False, "msg": "That mailbox is not connected yet.", "box": 1}
    monkeypatch.setattr(config, "IMAP_USER", "me@seznam.cz")
    monkeypatch.setattr(config, "IMAP_PASSWORD", "secret123")
    monkeypatch.setattr(config, "IMAP_HOST", "")
    monkeypatch.setattr(email_client, "try_login", lambda user, password, timeout=8.0, host="": tried.append((user, host)) or {"ok": True, "msg": ""})
    bridge.testMailbox(1)
    wait(2)
    assert tried == [("me@seznam.cz", "imap.seznam.cz")] and got[-1] == {"ok": True, "msg": "Signed in to me@seznam.cz: the mailbox can be read.", "box": 1}
    monkeypatch.setattr(email_client, "try_login", lambda user, password, timeout=8.0, host="": {"ok": False, "msg": "The mail server refused this address and password."})
    bridge.testMailbox(1)
    wait(3)
    assert got[-1]["ok"] is False and "refused" in got[-1]["msg"] and "secret123" not in got[-1]["msg"]
    bridge.testMailbox(7)
    wait(4)
    assert got[-1]["ok"] is False


def test_more_providers_are_known_and_some_are_said_to_be_impossible(bridge):
    for address, host in (("a@t-online.de", "secureimap.t-online.de"), ("a@mailbox.org", "imap.mailbox.org"), ("a@onet.pl", "imap.poczta.onet.pl")):
        seen = bridge.mailServer(address, "")
        assert seen["host"] == host and seen["known"] is True and seen["hint"], address
    assert "cannot be read by another program" in bridge.mailServer("a@tuta.com", "")["problem"]


def test_russian_mail_services_are_never_used(bridge, monkeypatch):
    """A standing rule of the project: no Russian service is added or used, as a mailbox or as a server."""
    from jobhelper import email_client, mailhosts
    tried = []
    monkeypatch.setattr(email_client, "try_login", lambda user, password, timeout=8.0, host="": tried.append(host) or {"ok": True, "msg": ""})
    saved = []
    monkeypatch.setattr(config, "set_imap", lambda *a, **k: saved.append(a))
    for address in ("a@yandex.com", "a@yandex.ru", "a@ya.ru", "a@mail.ru", "a@bk.ru", "a@list.ru", "a@inbox.ru", "a@rambler.ru", "a@firma.ru", "a@post.su"):
        seen = bridge.mailServer(address, "")
        assert seen["host"] == "" and "does not work with Russian mail services" in seen["problem"], address
        result = bridge._save_email_checked(1, address, "secret12345")
        assert result["ok"] is False and "Russian mail services" in result["msg"], address
    # nor as the server typed for another address
    for server in ("imap.yandex.com", "imap.mail.ru", "mail.firma.ru"):
        assert "Russian mail services" in bridge._save_email_checked(1, "me@smallfirm.example", "secret12345", server)["msg"], server
    assert tried == [] and saved == [], "nothing is tried and nothing is saved"
    for domain, (host, _hint) in mailhosts.PROVIDERS.items():
        assert not mailhosts.never_used(domain) and not mailhosts.never_used(host), domain
    for fine in ("gmail.com", "seznam.cz", "ukr.net", "imap.example.com", "truro.example", "guru.example"):
        assert mailhosts.never_used(fine) is False, fine


def test_a_used_up_limit_is_not_noted_as_a_problem(bridge, monkeypatch):
    """Every refresh while the limit was used up wrote a line to the log of problems."""
    from jobhelper import llm, trouble
    noted = []
    monkeypatch.setattr(trouble, "note", lambda where, error: noted.append(where))
    monkeypatch.setattr(ui_api.Api, "connections", lambda self, sign_in=None: {"claude": True})
    monkeypatch.setattr(llm, "ask", lambda *a, **k: (_ for _ in ()).throw(llm.LimitReached("Claude's 5-hour limit is used up.")))
    bridge._ping_usage()
    assert noted == []
    monkeypatch.setattr(llm, "ask", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no connection")))
    bridge._ping_usage()
    assert noted == ["asking Claude for the current usage"]            # a real failure still is


def test_refresh_asks_claude_at_once_also_while_a_limit_holds(bridge, monkeypatch, isolate_data):
    """The refresh button reads the limits now, whatever the ten-minute check or a remembered refusal says."""
    import time
    from jobhelper import llm, usage
    asked = []
    monkeypatch.setattr(ui_api.Api, "connections", lambda self, sign_in=None: {"claude": True})
    monkeypatch.setattr(llm, "ask", lambda *a, **k: asked.append(k.get("force")) or "ok")
    usage.record({"input_tokens": 1, "output_tokens": 1, "cost_usd": 0.0, "rate_limit_info": {"unifiedWindows": {}}}, tag="usage_ping")
    usage.note_limit(time.time() + 3600, "You've hit your weekly limit · resets 9am")
    assert usage.refresh_due() is False, "the automatic check would wait"
    bridge._ping_usage()
    assert asked == [True], "one question, past the limit check"
    noted = []
    monkeypatch.setattr(usage, "note_try", lambda: noted.append(True))
    bridge._ping_usage()
    assert noted == [True], "the question is noted for the automatic check"


def test_the_start_up_check_button_is_refused_during_a_run(bridge, monkeypatch):
    calls = []
    monkeypatch.setattr(ui_api.Api, "fix_problem", lambda self, action: calls.append(action) or {"ok": True, "msg": ""})
    bridge._set_running(True)
    result = bridge.fixProblem("repair_statuses")
    assert result["ok"] is False and "running" in result["msg"] and calls == []
    bridge._set_running(False)
    assert bridge.fixProblem("repair_statuses")["ok"] is True and calls == ["repair_statuses"]


def test_a_scan_the_mailbox_refuses_part_way_keeps_what_was_read(bridge, monkeypatch):
    import imaplib

    def refused_later(jobs, **kw):
        jobs[0]["status"] = "interview"                     # one reply was read before the mailbox refused
        raise imaplib.IMAP4.error("[AUTHENTICATIONFAILED]")
    store.save_jobs([store.new_job(id="a", title="Dev", company="Acme", status="waiting")])
    monkeypatch.setattr(agent5_responses, "process_inbox", refused_later)
    bridge._scan(30)
    assert store.find(store.load_jobs(), "a")["status"] == "interview"


def test_a_search_scan_or_rescore_is_refused_while_the_weekly_run_holds_the_jobs(bridge, monkeypatch, jobs_held_elsewhere):
    """#72: the window's run loaded the list, worked for minutes and wrote it back over the weekly run's results."""
    started = _no_thread(monkeypatch)
    monkeypatch.setattr(config, "has_imap", lambda: True)
    monkeypatch.setattr(ui_api.Api, "rescore_ids", lambda self: ["j1"])
    busy = {"ok": False, "msg": store.RunLock.BUSY}
    assert bridge.runSearch({"where": "Brno"}) == busy
    assert bridge.scanEmail() == busy
    assert bridge.rescoreAll() == busy
    assert started == [] and bridge._running is False and store.RunLock._held == 0


def test_the_end_of_a_run_gives_the_job_list_back(bridge, monkeypatch):
    import subprocess
    import sys
    started = _no_thread(monkeypatch)
    monkeypatch.setattr(config, "has_imap", lambda: True)
    assert bridge.scanEmail() == {"ok": True} and started == ["_scan"]
    assert store.RunLock._held == 1, "the run holds the list"
    bridge._set_running(False)
    assert store.RunLock._held == 0
    other = subprocess.run([sys.executable, "-c", (
        "import fcntl, sys; fcntl.flock(open(sys.argv[1], 'a+'), fcntl.LOCK_EX | fcntl.LOCK_NB); print('free')"),
        str(store.RunLock.path())], capture_output=True, text=True, timeout=30)
    assert other.stdout.strip() == "free", "the weekly run can take it now"


@pytest.mark.parametrize("start, worker", [(lambda b: b.runSearch({"where": "Brno"}), "_pipeline"),
                                           (lambda b: b.scanEmailBack(60), "_scan"), (lambda b: b.rescoreAll(), "_rescore")])
def test_a_run_whose_worker_cannot_start_gives_the_job_list_back(bridge, monkeypatch, start, worker):
    """#96: a start that raised ("can't start new thread") kept the job list's lock and left the window "running"."""
    class Refused:
        def __init__(self, target=None, args=(), daemon=None):
            pass

        def start(self):
            raise RuntimeError("can't start new thread")
    monkeypatch.setattr(qt_bridge.threading, "Thread", Refused)
    monkeypatch.setattr(config, "has_imap", lambda: True)
    monkeypatch.setattr(ui_api.Api, "rescore_ids", lambda self: ["j1"])
    result = start(bridge)
    assert result == {"ok": False, "msg": "The run could not start: can't start new thread. Close some apps, then try again."}
    assert bridge.running is False and store.RunLock._held == 0
    assert store.RunLock.take() is True, "the job list is free"
    store.RunLock.release()
    started = _no_thread(monkeypatch)
    assert start(bridge) == {"ok": True} and started == [worker], "the next start works"


def test_a_run_that_breaks_at_its_first_line_still_gives_the_job_list_back(bridge, monkeypatch):
    _no_thread(monkeypatch)
    monkeypatch.setattr(config, "has_imap", lambda: True)
    assert bridge.scanEmail() == {"ok": True}
    monkeypatch.setattr(usage, "total_cost", lambda: (_ for _ in ()).throw(ValueError("usage.json is damaged")))
    bridge._scan()
    assert store.RunLock._held == 0 and bridge._running is False


def test_a_search_with_no_source_answering_says_so_and_files_no_fault(bridge, monkeypatch):
    """#76: an offline search reads as an error in words, and an offline Mac is not a fault of the app."""
    from jobhelper import trouble

    def down(queries, progress=None, **kw):
        raise agent2_search.SourcesDown("No job source could be read (jobs.cz).")
    _stub_agents(monkeypatch, search=down)
    noted = []
    monkeypatch.setattr(trouble, "note", lambda *a, **k: noted.append(a))
    events = _record(bridge)
    bridge._set_running(True)
    bridge._pipeline({})
    assert events[-1][:2] == ("finished", "search") and events[-1][2].startswith("Error: No job source could be read (jobs.cz)")
    assert noted == [] and bridge.running is False


def test_the_end_of_a_search_names_a_source_it_could_not_read(bridge, monkeypatch):
    def partly(queries, progress=None, failed=None, **kw):
        failed.append("careers (Contoso)")
        return [store.new_job(id="n1", title="Dev", company="Acme")]
    _stub_agents(monkeypatch, search=partly)
    events = _record(bridge)
    bridge._set_running(True)
    bridge._pipeline({})
    assert events[-1][2].endswith("Not read this time: careers (Contoso).")
def test_a_run_start_uses_a_recent_sign_in_answer_instead_of_asking_claude(qapp, isolate_data, monkeypatch):
    """#80: Run search asked `claude auth status` on the window's thread, so a slow Claude stopped the window."""
    import subprocess
    import time as clock
    from jobhelper import api_system
    asked = []

    def status(*a, **kw):
        asked.append(1)
        return subprocess.CompletedProcess([], 0, stdout='{"loggedIn": true, "subscriptionType": "pro", "email": "me@example.com"}')
    monkeypatch.setattr(api_system, "_claude_auth_status", status)

    class Now:                                                  # the background check, run here at once
        def __init__(self, target=None, args=(), daemon=None):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(qt_bridge.threading, "Thread", Now)
    b = qt_bridge.Bridge()
    b.checkConnections()
    assert asked == [1] and b._recent_sign_in() == {"claude": True, "plan": "pro", "claude_email": "me@example.com"}
    conn = b._api.connections(sign_in=b._recent_sign_in())
    assert asked == [1] and conn["claude"] is True and conn["claude_email"] == "me@example.com", "not asked again"
    seen_at, answer = b._sign_in
    b._sign_in = (seen_at - api_system.SIGN_IN_FRESH - 1, answer)
    assert b._recent_sign_in() is None, "an old answer is asked again"
    b._sign_in = (clock.monotonic(), answer)
    monkeypatch.setattr(qt_bridge.sys, "platform", "darwin")      # Sign in works on a Mac only
    monkeypatch.setattr(qt_bridge.subprocess, "Popen", lambda *a, **kw: None)
    monkeypatch.setattr(qt_bridge.ClaudeCli, "of_the_sdk", classmethod(lambda cls: type("C", (), {"login_script": lambda self: []})()))
    b.claudeLogin()
    assert b._recent_sign_in() is None, "another account may sign in: the next run start asks"
    passed = []
    monkeypatch.setattr(ui_api.Api, "connections", lambda self, sign_in=None: passed.append(sign_in) or {"claude": False, "claude_msg": "x"})
    b._sign_in = (clock.monotonic(), answer)
    b.runSearch({"where": "Brno"})
    assert passed == [answer], "the run start hands the recent answer on"
    monkeypatch.setattr(ui_api.Api, "connections", lambda self, sign_in=None: {"claude": False, "claude_unsure": True})
    b.checkConnections()
    assert b._recent_sign_in() is None, "a check that does not know the sign-in drops the stored answer"
    monkeypatch.setattr(ui_api.Api, "connections", lambda self, sign_in=None: b.claudeLogin() and dict(answer))
    b.checkConnections()                                         # Sign in is pressed while this check runs
    assert b._recent_sign_in() is None, "the answer of a check from before the new sign-in is not kept"


def test_a_sign_in_answer_that_is_not_signed_in_still_asks_claude_and_checks_the_rest(isolate_data, monkeypatch):
    import subprocess
    from jobhelper import api_system, integrity
    asked = []
    monkeypatch.setattr(api_system, "_claude_auth_status", lambda *a, **k: asked.append(1) or subprocess.CompletedProcess([], 0, stdout='{"loggedIn": false}'))
    monkeypatch.setattr(integrity, "changed_titles", lambda: ["CV rules"])
    api = ui_api.Api()
    for given in ({"claude": False}, {}, None):
        conn = api.connections(sign_in=given)
        assert conn["claude"] is False and conn["changed_files"] == ["CV rules"], given
    assert len(asked) == 3
    conn = api.connections(sign_in={"claude": True, "plan": "pro", "claude_email": "me@example.com"})
    assert len(asked) == 3 and conn["changed_files"] == ["CV rules"] and "cv" in conn, "only the Claude question is saved"


def test_a_chosen_cv_is_read_off_the_window_s_thread(bridge, monkeypatch, tmp_path):
    """#67: choosing a master CV read a PDF of up to 20 MB on the window's thread, so the window stopped."""
    started, answers = [], []

    class Later:                                              # the work runs when the test says, not inside the slot
        def __init__(self, target=None, args=(), daemon=None):
            self.target = target

        def start(self):
            started.append(self.target)
    monkeypatch.setattr(qt_bridge.threading, "Thread", Later)
    monkeypatch.setattr(qt_bridge.Bridge, "_post", lambda self, name, value: answers.append((name, value)))
    assert bridge.chooseMasterCV(str(tmp_path / "nope.docx")) is True
    assert answers == [] and len(started) == 1, "the slot returns at once"
    assert bridge.chooseMasterCV(str(tmp_path / "other.docx")) is False and len(started) == 1, "one CV at a time"
    started[0]()
    assert answers[0][0] == "cvSet" and answers[0][1]["ok"] is False
    assert bridge.chooseMasterCV(str(tmp_path / "other.docx")) is True, "free again once the first is done"


def test_a_scan_that_fails_names_the_server_of_its_own_mailbox(bridge, monkeypatch):
    """#67: the window named the first mailbox's server also when the second one failed."""
    import socket
    from jobhelper import email_client
    monkeypatch.setattr(config, "imap_host", lambda box=1: "imap.first.example" if box == 1 else "imap.second.example")
    monkeypatch.setattr(email_client, "read_mailbox", lambda *a, **k: (_ for _ in ()).throw(socket.gaierror("no such name")))
    with pytest.raises(socket.gaierror) as failed:
        email_client._read_box({"user": "two@example.org", "password": "x", "host": ""}, 2, "01-Jan-2026", False)
    assert email_client.mail_host_of(failed.value) == "imap.second.example"
    assert "imap.second.example" in email_client.scan_problem(failed.value, email_client.mail_host_of(failed.value))
    assert email_client.mail_host_of(ValueError("x")) == "imap.first.example", "not known: the first mailbox's"


def test_a_cv_choice_whose_thread_cannot_start_leaves_the_next_one_free(bridge, monkeypatch, tmp_path):
    class Refused:
        def __init__(self, target=None, args=(), daemon=None):
            pass

        def start(self):
            raise RuntimeError("can't start new thread")
    monkeypatch.setattr(qt_bridge.threading, "Thread", Refused)
    with pytest.raises(RuntimeError):
        bridge.chooseMasterCV(str(tmp_path / "a.docx"))
    started = []

    class Later:
        def __init__(self, target=None, args=(), daemon=None):
            started.append(target)

        def start(self):
            pass
    monkeypatch.setattr(qt_bridge.threading, "Thread", Later)
    assert bridge.chooseMasterCV(str(tmp_path / "b.docx")) is True, "the lock was given back"
    answers = []
    monkeypatch.setattr(qt_bridge.Bridge, "_set_master_cv", lambda self, path: (_ for _ in ()).throw(KeyboardInterrupt()))
    monkeypatch.setattr(qt_bridge.Bridge, "_post", lambda self, name, value: answers.append((name, value)))
    with pytest.raises(KeyboardInterrupt):
        started[0]()
    assert answers and answers[0][0] == "cvSet" and answers[0][1]["ok"] is False, "an answer comes even when the work dies"
    assert bridge.chooseMasterCV(str(tmp_path / "c.docx")) is True


@pytest.mark.parametrize("call, signal", [
    (lambda b: b.rescoreJob("j1"), "rescoreReady"),
    (lambda b: b.writeDocuments("j1"), "docsReady"),
    (lambda b: b.draftAnswers("j1", "Why us?"), "answersReady"),
    (lambda b: b.prepareInterview("j1"), "prepReady"),
    (lambda b: b.rewriteParagraph("j1", ["a"] * 5, 1, ""), "paragraphReady"),
])
def test_an_action_that_asks_claude_waits_for_no_run(bridge, monkeypatch, call, signal):
    """#79: Score again, Write documents, the answers, the preparation and a rewrite were not refused during a run."""
    started, answers = _no_thread(monkeypatch), []
    monkeypatch.setattr(qt_bridge.Bridge, "_post", lambda self, name, value: answers.append((name, value)))
    bridge._running = True
    try:
        call(bridge)
    finally:
        bridge._running = False
    assert started == [] and answers and answers[0][0] == signal
    assert answers[0][1]["ok"] is False and "search or scan is running" in answers[0][1]["msg"] and answers[0][1]["job_id"] == "j1"


def test_merging_jobs_waits_for_no_run(bridge, monkeypatch):
    merged = []
    monkeypatch.setattr(ui_api.Api, "merge_jobs", lambda self, a, b: merged.append((a, b)) or {"ok": True})
    bridge._running = True
    try:
        assert "search or scan is running" in bridge.mergeJobs("a", "b")["msg"] and merged == []
    finally:
        bridge._running = False
    assert bridge.mergeJobs("a", "b") == {"ok": True}


def test_a_letter_save_and_the_single_pdf_answer_from_the_background(bridge, monkeypatch):
    """#79: saving a letter and making the single PDF ran LibreOffice on the window's thread, and a failed save raised."""
    from jobhelper import trouble

    class Now:
        def __init__(self, target=None, args=(), daemon=None):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(qt_bridge.threading, "Thread", Now)
    answers, noted = [], []
    monkeypatch.setattr(qt_bridge.Bridge, "_post", lambda self, name, value: answers.append((name, value)))
    monkeypatch.setattr(trouble, "note", lambda *a, **k: noted.append(a))
    monkeypatch.setattr(ui_api.Api, "save_letter", lambda self, job_id, texts: (_ for _ in ()).throw(OSError("disk full")))
    bridge.saveLetter("j1", ["a"] * 5)
    assert answers[-1] == ("letterSaved", {"ok": False, "msg": "The letter could not be saved.", "job_id": "j1"}) and noted
    monkeypatch.setattr(ui_api.Api, "combined_pdf", lambda self, job_id: {"ok": True, "file": "both.pdf", "pages": 3})
    bridge.combinedPdf("j1")
    assert answers[-1] == ("pdfReady", {"ok": True, "file": "both.pdf", "pages": 3, "job_id": "j1"})


def test_an_error_s_text_reaches_the_window_scrubbed(monkeypatch):
    """#93: the bridge put an error's raw text on screen; now every handler asks trouble.said."""
    from jobhelper import config, trouble
    monkeypatch.setattr(config, "JOOBLE_API_KEY", "fakekey-fakekey-fake")
    assert trouble.said(RuntimeError("bad key fakekey-fakekey-fake at https://x.example/a?q=1")) == "bad key [hidden] at https://x.example/a"
    assert trouble.said(RuntimeError()) == "RuntimeError"


class RawErrorText:
    """Finds, in one module's syntax tree, each handler that lets the raw text of its exception out: into a returned
    value, a signal, `_post` or a new exception. The text is followed through the variables of the handler's function, in
    no order: a variable that held it once counts everywhere. An exception itself counts as its text in a signal, in
    `_post` and inside a dict, list, tuple or set. Not followed: a bare `return e` or `yield e`, an exception given whole
    to another function, its other attributes (`e.filename`), and what is kept on `self` and read by another method."""

    CLEANERS = {"trouble.said", "trouble.kind_of", "trouble.scrub", "agent2_search.safe_error", "safe_error"}
    TEXT_OF = {"str", "repr", "ascii", "format"}         # each gives the raw text of an exception
    NO_TEXT = {"len", "bool"}                            # what these give back holds no words
    FILLS = {"append", "add", "insert", "extend", "update", "setdefault"}
    FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)

    def __init__(self, source: str, module: str) -> None:
        self._module, self._tree = module, ast.parse(source)

    def places(self) -> list[str]:
        """"module.Class.function: exception types" of each hit; the second such handler of a function ends in " #2"."""
        seen, found = Counter(), []
        for handler, function, name in self._handlers(self._tree, self._tree, self._module):
            place = f"{name}: {ast.unparse(handler.type).strip('()')}"
            seen[place] += 1
            if self._gets_out(handler, function):
                found.append(place if seen[place] == 1 else f"{place} #{seen[place]}")
        return found

    def copies_the_rule(self) -> bool:
        """The module has its own `trouble.said`: str(x) or type(x).__name__."""
        ors = [n.values for n in ast.walk(self._tree) if isinstance(n, ast.BoolOp) and isinstance(n.op, ast.Or)]
        return any(isinstance(first, ast.Call) and ast.unparse(first.func) == "str" and first.args
                   and ast.unparse(second) == f"type({ast.unparse(first.args[0])}).__name__" for first, second, *_ in ors)

    def _handlers(self, node, function, name):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ExceptHandler) and child.name:
                yield child, function, name
            if isinstance(child, (*self.FUNCTIONS, ast.ClassDef)):
                yield from self._handlers(child, child if isinstance(child, self.FUNCTIONS) else function, f"{name}.{child.name}")
            else:
                yield from self._handlers(child, function, name)

    def _gets_out(self, handler, function) -> bool:
        nodes, inside = list(ast.walk(function)), {id(n) for n in ast.walk(handler)}
        errors, held = {handler.name}, set()             # what names the exception itself, and what holds its raw text

        def named(n):                                    # the handler's own name for it lives only in the handler
            return errors if id(n) in inside else errors - {handler.name}
        known = 0
        while known < len(errors) + len(held):           # until a round finds no further variable
            known = len(errors) + len(held)
            for n in nodes:
                for target, value in self._kept(n):
                    if ast.unparse(value) in named(n):
                        errors.add(ast.unparse(target))
                    elif self._raw(value, named(n), held):
                        held.add(ast.unparse(target))
        return any(self._raw(value, named(n), held, as_text) for n in nodes for value, as_text in self._ways_out(n))

    @staticmethod
    def _given(call) -> list:
        return [*call.args, *(k.value for k in call.keywords)]

    def _kept(self, n):
        """(variable, value) of each value the node puts in a variable, a list or a dict; in a list or a dict it is `[value]`."""
        pairs = []
        if isinstance(n, ast.Assign):
            pairs = [(t, n.value) for t in n.targets]
        elif isinstance(n, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr)) and n.value is not None:
            pairs = [(n.target, n.value)]
        elif isinstance(n, (ast.For, ast.comprehension)):
            pairs = [(n.target, n.iter)]
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in self.FILLS:
            pairs = [(n.func.value, ast.List([value])) for value in self._given(n)]
        for target, value in pairs:
            if isinstance(target, (ast.Tuple, ast.List)):
                apart = isinstance(value, (ast.Tuple, ast.List)) and len(value.elts) == len(target.elts)
                yield from ((self._holder(t), v) for t, v in zip(target.elts, value.elts if apart else [value] * len(target.elts)))
            else:
                yield self._holder(target), ast.List([value]) if isinstance(target, ast.Subscript) else value

    @staticmethod
    def _holder(target):
        while isinstance(target, (ast.Subscript, ast.Starred)):          # answer["msg"] = …: the answer holds it
            target = target.value
        return target

    def _ways_out(self, n):
        """(value, whether the exception itself is shown as text there) of each way out."""
        if isinstance(n, (ast.Return, ast.Yield)) and n.value is not None:
            yield n.value, False
        elif isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call):
            yield from ((value, True) for value in self._given(n.exc))
        elif isinstance(n, ast.Raise) and n.exc is not None:             # an exception made before; `raise e` is no hit
            yield n.exc, False
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("emit", "_post"):
            yield from ((value, True) for value in self._given(n))

    def _raw(self, node, errors: set, held: set, as_text: bool = False) -> bool:
        """Can the value of this expression hold the raw text? `as_text`: an exception standing here is made into text."""
        def any_raw(nodes, as_text=False):
            return any(self._raw(x, errors, held, as_text) for x in nodes)
        if isinstance(node, (ast.Name, ast.Attribute)):
            words = ast.unparse(node)
            if words in held or (as_text and words in errors):
                return True
            return isinstance(node, ast.Attribute) and ((node.attr == "args" and ast.unparse(node.value) in errors) or any_raw([node.value]))
        if isinstance(node, ast.Call):
            called = ast.unparse(node.func)
            if called in self.CLEANERS | self.NO_TEXT:
                return False
            makes_text = called in self.TEXT_OF or (isinstance(node.func, ast.Attribute) and node.func.attr == "format")
            return any_raw(self._given(node), makes_text) or any_raw([node.func])
        if isinstance(node, ast.IfExp):                                  # its condition is asked, not shown
            return any_raw([node.body, node.orelse], as_text)
        if isinstance(node, (ast.Compare, ast.Lambda)) or (isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not)):
            return False
        if isinstance(node, ast.Subscript):
            return any_raw([node.value])
        if isinstance(node, (ast.Dict, ast.List, ast.Tuple, ast.Set)):   # the window shows an exception in it as text
            return any_raw(ast.iter_child_nodes(node), True)
        if isinstance(node, ast.comprehension):
            return any_raw([node.iter])
        if isinstance(node, ast.FormattedValue):
            return any_raw([node.value], True)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            return any_raw([node.left]) or any_raw([node.right], True)
        return any_raw(ast.iter_child_nodes(node), as_text)


_BROWSER_WORDS = "chrome._fail writes every ChromeError from the app's own fixed messages; what macOS said goes to the log"
_CAP_WORDS = "llm.CallCapReached writes its own text: how many calls the run made"
RAW_TEXT_ALLOWED = {      # who writes the exception's text, so that nothing from outside is in it
    "api_base._holding_jobs.wrap.inner: store.JobsBusy": "RunLock.refusal: the app's words, with the lock file's name and the system's reason",
    "api_talk.TalkService.assistant_judge_page: _Said": "_Said is made only in this service, from its own words or trouble.said",
    "api_talk.TalkService.assistant_notice: chrome.ChromeError": _BROWSER_WORDS,
    "api_talk.TalkService.assistant_notice: chrome.ChromeError #2": _BROWSER_WORDS,
    "bridge_jobs.JobSlots.restoreKey: vault.VaultError": "shown only when it is vault.restore_key's own \"does not belong to this data\"",
    "bridge_runs.RunSlots._pipeline: llm.CallCapReached": _CAP_WORDS,
    "bridge_runs.RunSlots._rescore: llm.CallCapReached": _CAP_WORDS,
    "form_run.FormFillRun._choose: Exception": f"only a ChromeError is said, any other fault goes on: {_BROWSER_WORDS}",
    "form_run.FormFillRun._read_page: chrome.ChromeError": _BROWSER_WORDS,
    "form_run.FormFillRun._tick: chrome.ChromeError": _BROWSER_WORDS,
    "llm.ask: Exception": "_limit_hit reads the reset time from the notice; its LimitReached says limit_message's own words",
    "qt_bridge.Bridge.claudeLogin: FileNotFoundError": "shown only when it equals claude_cli.MISSING",
}


def test_no_raw_error_text_reaches_the_window():
    """#93: an error's text may hold a path, a key or an address query, so a handler shows trouble.said or kind_of."""
    found = set()
    for path in sorted(Path(__file__).resolve().parent.parent.joinpath("jobhelper").glob("*.py")):
        if path.name != "trouble.py":
            module = RawErrorText(path.read_text(encoding="utf-8"), path.stem)
            assert not module.copies_the_rule(), f"{path.name}: ask trouble.said"
            found.update(module.places())
    assert sorted(found - set(RAW_TEXT_ALLOWED)) == [], "raw text of an exception gets out: ask trouble.said, or trouble.kind_of"
    assert sorted(set(RAW_TEXT_ALLOWED) - found) == [], "no such place any more: take it off the list"


def _handler(body: str, after: str = "") -> list[str]:
    """What the finder says of one handler with this body, in a method with `after` behind the try."""
    lines = "".join(f"            {line}\n" for line in body.split("\n"))
    return RawErrorText("class A:\n    def f(self):\n        try:\n            work()\n        except (OSError, m.Fault) as e:\n"
                        f"{lines}        {after or 'return None'}\n", "mod").places()


@pytest.mark.parametrize("body, after", [
    ("return str(e)", ""), ("return {'ok': False, 'msg': str(e)}", ""), ("return repr(e)", ""), ("return e.args[0]", ""),
    ("return f'Failed: {e}'", ""), ("return f'{e!r}'", ""), ("return f'{e!s:>9}'", ""), ("return f'({e.strerror or e})'", ""),
    ("return 'Failed: %s' % e", ""), ("return '%s, %s' % (1, e)", ""), ("return '%(why)s' % {'why': e}", ""),
    ("return 'Failed: {}'.format(e)", ""), ("return '{why}'.format(why=e)", ""), ("return 'Failed: ' + str(e)", ""),
    ("return str(e).strip()[:200]", ""), ("return str(e) or 'No reason'", ""), ("return str(e) if self.loud else ''", ""),
    ("return no(str(e))", ""), ("return ', '.join(str(a) for a in e.args)", ""), ("yield str(e)", ""),
    ("self.done.emit('search', str(e))", ""), ("self._post('ready', {'msg': f'{e}'})", ""),
    ("raise Stop(str(e)) from e", ""), ("raise Stop('Failed', why=str(e))", ""), ("raise Stop(e) from e", ""),
    ("fault = Stop(str(e))\nraise fault", ""),
    ("text = str(e)\nreturn text", ""), ("text = 'Failed: '\ntext += str(e)\nself.done.emit(text)", ""),
    ("text = str(e)\nsaid = 'Failed: ' + text\nreturn said", ""), ("ok, text = False, str(e)\nreturn text", ""),
    ("text = str(e)", "return text"), ("fault = e", "return str(fault)"), ("out = {}\nout['msg'] = str(e)", "return out"),
    ("left = []\nleft.append({'why': str(e)})", "return left"), ("self.why = str(e)", "return self.why"),
    ("for line in str(e).splitlines():\n    self.done.emit(line)", ""),
    ("self.done.emit('scan', e)", ""), ("fault = e\nself.done.emit(fault)", ""), ("self._post('x', {'msg': e})", ""),
    ("self._post('x', msg=e)", ""), ("return {'ok': False, 'msg': e}", ""), ("return False, e", ""),
    ("return {'ok': False, 'rows': [{'why': e}]}", ""), ("return {'msg': e if self.loud else ''}", ""),
    ("out = {'msg': e}", "return out"), ("out = {}\nout['msg'] = e", "return out"), ("left = []\nleft.append(e)", "return left"),
])
def test_the_finder_sees_the_raw_text_of_an_error(body, after):
    assert _handler(body, after) == ["mod.A.f: OSError, m.Fault"]


@pytest.mark.parametrize("body, after", [
    ("return trouble.said(e)", ""), ("return trouble.kind_of(e)", ""), ("return trouble.scrub(str(e))", ""),
    ("return 'Error: %s' % agent2_search.safe_error(e)", ""), ("raise Stop(trouble.said(e)) from e", ""),
    ("text = trouble.said(e)\nself.done.emit(f'Failed: {text}')", ""),
    ("return 'gone' in str(e)", ""), ("return 'Gone.' if str(e) == GONE else 'Failed.'", ""),
    ("if 'gone' in str(e):\n    return 'Gone.'\nraise", ""), ("text = str(e)\nif text == GONE:\n    return 'Gone.'", ""),
    ("return not str(e)", ""), ("return len(str(e))", ""), ("return type(e).__name__", ""), ("return '%s' % type(e).__name__", ""),
    ("print(f'failed: {e}')\ntrouble.note('work', e)\ntrouble.note('work', str(e))\nreturn 'Failed.'", ""),
    ("raise", ""), ("raise e", ""), ("raise Stop('Failed.') from e", ""), ("return e.kind", ""),
    ("ok, text = False, str(e)\nprint(text)\nreturn ok", ""),
    ("self.done.emit('scan', trouble.said(e))", ""), ("self._post('x', {'msg': trouble.said(e)})", ""),
    ("return {'ok': False, 'msg': trouble.said(e)}", ""), ("self.done.emit(type(e).__name__)", ""),
    ("return {'ok': isinstance(e, OSError), 'code': e.errno}", ""), ("ok, fault = False, e\nreturn {'ok': ok}", ""),
])
def test_the_finder_leaves_harmless_uses_of_an_error_alone(body, after):
    assert _handler(body, after) == []


def test_the_finder_names_each_handler_apart_and_sees_the_old_expression():
    source = ("def f():\n    try:\n        a()\n    except OSError as e:\n        return trouble.said(e)\n"
              "    try:\n        b()\n    except OSError as e:\n        return str(e)\n")
    assert RawErrorText(source, "mod").places() == ["mod.f: OSError #2"], "the first one asks the owner of the rule"
    assert RawErrorText("text = str(fault) or type(fault).__name__", "mod").copies_the_rule()
    assert not RawErrorText("text = str(fault) or type(other).__name__\nname = a or b", "mod").copies_the_rule()


def _fill(api):
    return api.assistant_fill("nw1")


@pytest.mark.parametrize("owner, name, field, call", [
    (form_fill, "read_answer", "Email", _fill),
    (form_run.FormFillRun, "_more_rows", "Email", _fill),
    (form_fill, "fill_answer", "Email", _fill),
    (form_fill, "attach_answer", "Resume", _fill),
    (form_run.FormFiles, "docs", "Resume", _fill),
    (chrome, "run", "Email", lambda api: api.assistant_review("nw1")),
    (form_fill, "page_answer", "Email", lambda api: api.assistant_judge_page()),
], ids=["read", "add rows", "write", "attach", "find files", "review", "judge"])
def test_a_fault_on_the_page_in_front_is_said_scrubbed(isolate, tmp_path, monkeypatch, owner, name, field, call):
    """These handlers also catch ValueError, which a library may raise with any text; they showed it raw."""
    in_browser._with_files(tmp_path)                      # the job "nw1" with a CV and a letter, and My details
    in_browser._browser(monkeypatch, [in_browser._field(field, kind="file" if field == "Resume" else "text", n=1)])
    if name == "_more_rows":                              # asked only when the page has a button that adds rows
        read = form_fill.read_answer
        monkeypatch.setattr(form_fill, "read_answer", lambda text: {**read(text), "adds": [{"kind": "education", "k": 0}]})
    monkeypatch.setattr(config, "JOOBLE_API_KEY", "fakekey-fakekey-fake")
    monkeypatch.setattr(owner, name, lambda *a, **k: (_ for _ in ()).throw(
        ValueError("bad fakekey-fakekey-fake at https://x.example/a?q=secret")))
    out = call(ui_api.Api())
    assert out["ok"] is False and out["msg"] == "bad [hidden] at https://x.example/a"


def test_scoring_one_job_again_shows_its_error_scrubbed(isolate_data, monkeypatch):
    """Review of #93: the rescore of one job returned the raw text of a Claude or network error."""
    from jobhelper import agent3_letters, config, store, ui_api
    monkeypatch.setattr(config, "JOOBLE_API_KEY", "fakekey-fakekey-fake")
    store.save_jobs([store.new_job(id="r1", title="Dev", company="Acme", status="found", match_score=50)])
    monkeypatch.setattr(agent3_letters, "rescore", lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("bad fakekey-fakekey-fake at https://x.example/a?q=secret")))
    said = ui_api.Api().rescore_one("r1")
    assert said["ok"] is False and "[hidden]" in said["msg"] and "q=secret" not in said["msg"]


@pytest.mark.parametrize("error, said", [
    (ValueError("bad fakekey-fakekey-fake at https://x.example/a?q=secret"), "bad [hidden] at https://x.example/a"),
    (ValueError("x" * 190 + " fakekey-fakekey-fake"), "x" * 190 + " [hidden]"),      # scrubbed before it is cut short
    (ValueError(), "no reason was given"),
], ids=["key and address", "key at the cut", "no text"])
@pytest.mark.parametrize("write", [
    lambda job: agent3_letters.process([job], {}, threshold=60, cv_text="Alex Example, developer"),
    lambda job: agent3_letters.generate_for(job, cv_text="Alex Example, developer", cv_path=None),
], ids=["search", "one job"])
def test_the_hold_line_of_a_job_says_an_error_scrubbed(isolate_data, monkeypatch, write, error, said):
    """The hold line showed the raw text of an error in the job window, and the job list saved it."""
    def fails(*args):
        raise error
    monkeypatch.setattr(config, "JOOBLE_API_KEY", "fakekey-fakekey-fake")
    monkeypatch.setattr(agent3_letters, "_make_tailored_cv", fails)
    monkeypatch.setattr(agent3_letters, "_make_letter", fails)
    job = store.new_job(id="h1", title="Dev", company="Acme", status="found", match_score=85, description="Python work. " * 60)
    write(job)
    assert job["hold"] == (f"The CV could not be written: {said}. The letter could not be written: {said}. "
                           "Write them again from this window.")
