"""Window follow-ups from #145: About you asks the back end about a job's name, and a second PDF says why it waits."""
from __future__ import annotations

import threading

import pytest

pytest.importorskip("PySide6")

from jobhelper import details, ui_api  # noqa: E402
from tests.window_harness import _open_job, _until_closed, _until_open, _until_true  # noqa: E402

pytestmark = pytest.mark.xdist_group("test_window_followups")


def test_save_in_about_you_names_the_job_whose_name_is_wrong(ui):
    """#145: Save in About you did not check a job's name; the back end refused it without naming the job or its box."""
    start = ui.bridge.options()
    ui.bridge.saveOptions({**start, "about_jobs": []})
    details.save({**details.empty(), "first_name": "Alex", "last_name": "Novak", "email": "alex@example.com",
                  "experience": [{"employer": "Northwind", "title": "Junior analyst", "start": "03/2023", "end": "", "current": True}]})
    dialog = ui.find("aboutDialog")
    ui.js("aboutDialog.show()")
    _until_open(ui, "aboutDialog")
    try:
        most = ui.js("aboutDialog.info.max_job_name", dialog)
        ui.js("boxModel.setProperty(0, 'job', '')", dialog)
        ui.js("aboutDialog.save()", dialog)
        assert dialog.property("opened") is True, "Save is refused"
        assert ui.find("aboutErr").property("text") == "“Junior analyst, Northwind” needs a name. Write one, or remove the job."
        assert ui.js("aboutBlame.box", dialog) == "job"
        ui.js(f"boxModel.setProperty(0, 'job', 'x'.repeat({most + 1}))", dialog)
        ui.js("aboutDialog.save()", dialog)
        assert dialog.property("opened") is True
        assert ui.find("aboutErr").property("text") == f"A job's name takes up to {most} characters." and ui.js("aboutBlame.box", dialog) == "job"
        ui.js("boxModel.setProperty(0, 'job', 'Reporting analyst')", dialog)
        ui.js("aboutDialog.save()", dialog)
        _until_closed(ui, "aboutDialog")
        assert {"job": "Reporting analyst", "from": "Junior analyst, Northwind"} in ui.bridge.options()["about_jobs"]
    finally:
        ui.js("aboutDialog.confirmClose = true; aboutDialog.close()")
        _until_closed(ui, "aboutDialog")
        ui.bridge.saveOptions({**start, "about_jobs": start.get("about_jobs") or []})
        details.save(details.empty())
    assert ui.warnings == []


def test_one_pdf_for_another_job_says_why_it_waits(ui, monkeypatch):
    """#145: while one PDF was made, "One PDF" on another job did nothing and said nothing."""
    release = threading.Event()
    asked = []
    monkeypatch.setattr(ui_api.Api, "can_combine", lambda self, j: True)
    monkeypatch.setattr(ui_api.Api, "combined_pdf",
                        lambda self, job_id: asked.append(job_id) or release.wait(10) and {"ok": False, "msg": "Stopped by the test."})
    _open_job(ui, "app")
    try:
        ui.js("detailDialog.onePdf()")
        assert ui.js("detailDialog.pdfBusy") is True and ui.find("onePdf").property("enabled") is False, "the same job's button is grey"
        ui.js('detailDialog.show("lead")')
        assert _until_true(ui, lambda: ui.js("detailDialog.job.id") == "lead")
        assert ui.find("onePdf").property("enabled") is True
        ui.js("detailDialog.onePdf()")
        assert ui.js("ticker.text") == "One PDF is already being made for Beta. Wait until it opens, then try again."
        assert ui.js("detailDialog.pdfJob") == "app", "the PDF being made stays the one asked for"
    finally:
        release.set()
        _until_true(ui, lambda: ui.js("detailDialog.pdfBusy") is False)
        ui.js("detailDialog.close()")
        _until_closed(ui, "detailDialog")
    assert asked == ["app"], "no second PDF was started"
    assert ui.warnings == []
