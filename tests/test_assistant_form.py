"""The form the assistant opened itself is the only one it fills (#145): a tab of another site that comes to the front
between the look that found the form loaded and the fill is neither read nor written."""

from jobhelper import chrome, details, store, ui_api
from tests import test_assistant
from tests.test_assistant import MINE, _browser, _field, _job

isolate = test_assistant.isolate           # the data folder out of reach, as for the other assistant tests

FORM = "https://boards.frames.example/embed/job?id=7"
OTHER = "https://mail.example.org/inbox"


def _opened_then(monkeypatch, *later_tabs):
    """Chrome with the opened form in front at the first look, then the tabs given, one per later look."""
    store.save_jobs([_job()])
    details.save(MINE)
    ran = _browser(monkeypatch, [_field("First name", n=1), _field("Email", n=2)], url=FORM, title="Apply - Northwind")
    tabs = [{"url": FORM, "title": "Apply - Northwind"}, *later_tabs]
    monkeypatch.setattr(chrome, "active_tab", lambda: tabs.pop(0) if len(tabs) > 1 else tabs[0])
    monkeypatch.setattr(chrome, "open_tab", lambda url: None)
    monkeypatch.setattr(chrome, "pause", lambda seconds: None)
    return ran


def test_a_tab_of_another_site_that_came_to_the_front_is_not_filled(isolate, monkeypatch):
    ran = _opened_then(monkeypatch, {"url": OTHER, "title": "Inbox"})
    out = ui_api.Api().assistant_open_form(FORM, "nw1")
    assert out["ok"] is False and out["action"] == "fill"
    assert out["msg"] == ("The tab in front is no longer the form from boards.frames.example, so I wrote nothing. "
                          "Bring that tab to the front and ask me to fill it in.")
    assert len(ran) == 1, "only the look that found the form loaded ran: nothing was read or written on the other site"
    assert "filled" not in out


def test_the_form_still_in_front_is_filled(isolate, monkeypatch):
    ran = _opened_then(monkeypatch, {"url": FORM, "title": "Apply - Northwind"})
    out = ui_api.Api().assistant_open_form(FORM, "nw1")
    assert out["ok"] and [i["value"] for i in out["filled"]] == ["Alex", "alex@example.com"]
    assert out["say"].startswith("I opened the form from boards.frames.example in a tab of its own.") and len(ran) > 1


def test_a_fill_you_ask_for_is_not_held_to_a_site(isolate, monkeypatch):
    """Without an expected site (a typed request) the tab in front is the form, as before."""
    store.save_jobs([_job()])
    details.save(MINE)
    _browser(monkeypatch, [_field("First name", n=1)])
    out = ui_api.Api().assistant_fill("nw1")
    assert out["ok"] and out["host"] == "careers.northwind.example"
