"""The Account card: what a mailbox that did not sign in shows."""
import pytest

pytest.importorskip("PySide6")
pytestmark = pytest.mark.xdist_group("test_window_account")

from tests.window_harness import READY, _until_true  # noqa: E402

FAILED = {"ok": False, "msg": "The mail server imap.example.test cannot be reached."}


def test_a_failed_second_mailbox_is_one_red_item_and_two_faults_are_two(ui):
    """#149: one failed test of the second mailbox showed a red row and a red test line. The red line says why, so the
    row stays calm while it shows; with no line (a new test not answered yet) the row alone says it."""
    welcome, second = ui.find("welcome"), ui.find("secondMailText")
    red_lines = lambda: [i for i in ui.seen("welcome") if i.objectName().startswith("testNote_")                  # noqa: E731
                         and i.property("visible") and ui.js("color === theme.crit", i)]
    red_row = lambda: ui.js("color === theme.crit", second)                                                       # noqa: E731
    ui.js("welcome.openCard()")
    ui.win.setProperty("connData", {**READY, "email2": True, "email2_addr": "second@example.com"})
    try:
        assert _until_true(ui, lambda: welcome.property("shown") is True)
        ui.js("welcome.testBusy = true; welcome.testLeft = 1")
        ui.bridge.emailTested.emit({"box": 2, **FAILED})
        assert _until_true(ui, lambda: len(red_lines()) == 1), "the red line says why"
        assert red_row() is False, "one fault, one red item"
        ui.js("welcome.testLines = []")                         # a new test started: the old failure stays, its line is gone
        assert _until_true(ui, lambda: red_row() is True), "without the line, the row says it"
        assert red_lines() == []
        ui.js("welcome.testLines = []; welcome.failedBoxes = []")
        ui.bridge.emailTested.emit({"box": 1, **FAILED})
        ui.bridge.emailTested.emit({"box": 2, **FAILED})
        assert _until_true(ui, lambda: len(red_lines()) == 2), "two mailboxes that fail are two faults, two red lines"
        assert red_row() is False
    finally:
        ui.js("welcome.testBusy = false; welcome.failedBoxes = []; welcome.testLines = []; welcome.finish()")
        ui.win.setProperty("connData", dict(READY))
    assert ui.warnings == []
