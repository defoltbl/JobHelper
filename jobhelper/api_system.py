"""The app itself: the sign-in and connections, Claude usage, the log of small problems, backups, the start-up check and the change list.

Part of the window's back end: the facade `ui_api.Api` hands calls to this service."""
from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

from . import trouble
from .claude_cli import ClaudeCli
from . import agent1_cv, agent4_tracker, health, config, integrity, pdf, store, usage, vault
from .api_base import _holding_jobs


def _claude_auth_status():
    """Ask the Claude program who is signed in: the same program the SDK asks with (tests replace this,
    so they never run the real one)."""
    return ClaudeCli.of_the_sdk().auth_status()


SIGN_IN = "Log in to Claude first (open Account)."
SIGN_IN_FRESH = 600         # seconds a signed-in answer of the Claude program is good for a run start (#80)
SIGN_IN_KEYS = ("claude", "plan", "claude_email")     # what of connections() such an answer is
UNSURE = "Claude did not answer the sign-in check, so it is not known whether you are signed in. Try again in a moment."


class SystemService:
    """The app itself: the sign-in and connections, Claude usage, the log of small problems, backups, the start-up check and the change list."""

    def __init__(self, app, editor, cv, desktop) -> None:
        """`app` is the facade (`ui_api.Api`): what this service needs from the others is asked through it."""
        self._app, self._editor, self._cv, self._desktop = app, editor, cv, desktop
        self._widget_reloader = None              # made on the first widget update: it remembers what it last asked macOS to redraw

    # ── notifications: whether macOS shows them ─────────────────
    _NOTIFICATION_SETTINGS = "x-apple.systempreferences:com.apple.Notifications-Settings.extension"

    def notification_permission(self):
        """"allowed", "off" (turned off in System Settings), "not asked" or "unknown" (outside the installed app)."""
        from . import notify
        return notify.notifier().permission()

    def test_notification(self):
        """One test notification from Options, with what macOS did in words."""
        from . import notify
        return notify.send_test()

    def open_notification_settings(self):
        """System Settings at its Notifications page, where JobHelper's notifications are turned on."""
        return self._desktop.opened(self._NOTIFICATION_SETTINGS, "System Settings could not be opened. Open it yourself, "
                                                                  "then Notifications → JobHelper.")

    # ── read: status / data ─────────────────────────────────────
    @staticmethod
    def _ask_claude() -> tuple[bool, str, str, bool]:
        """(signed in, plan, e-mail, unsure) as the Claude program says it; unsure when it could not be asked."""
        claude, plan, claude_email, unsure = False, "", "", False
        try:
            out = _claude_auth_status()
            try:
                info = json.loads(out.stdout)
                claude = info.get("loggedIn") is True
                plan = str(info.get("subscriptionType") or "")
                claude_email = str(info.get("email") or "")
            except ValueError:
                claude = '"loggedIn": true' in out.stdout
        except FileNotFoundError:
            claude = False                                   # no Claude program: signing in is what to do
        except (subprocess.TimeoutExpired, OSError) as e:
            unsure = True
            trouble.note("the Claude sign-in check", e)
        return claude, plan, claude_email, unsure

    def connections(self, sign_in=None):
        """What is set up. `claude_unsure`: the sign-in could not be checked (Claude was slow or could not be asked),
        which is not the same as signed out; `claude_msg` says what to do when `claude` is not True. `changes_unchecked`:
        the protected files could not be checked (nothing to approve), `changes_msg` says so. `sign_in`: a recent
        signed-in answer ({claude, plan, claude_email}) to use instead of asking the Claude program, which can take
        seconds (#80: a run start on the window's thread); everything else is checked again."""
        if sign_in and sign_in.get("claude") is True:
            claude, plan, claude_email = (True, *(str(sign_in.get(k) or "") for k in SIGN_IN_KEYS[1:]))
            unsure = False
        else:
            claude, plan, claude_email, unsure = self._ask_claude()
        cv = agent1_cv.find_cv()
        changed = integrity.changed_titles()        # a check that could not run stops a run too, never "nothing changed"
        unchecked = integrity.not_checked(changed)  # then the window offers Check again, never Approve
        return {"vault": vault.state(), "backup_kept": vault.how_kept(vault.enabled()), "changed_files": changed, "pdf": pdf.available(),
                "changes_unchecked": unchecked, "changes_msg": integrity.NOT_CHECKED_CARD if unchecked else "",
                "claude": claude, "plan": plan if claude else "",
                "claude_unsure": unsure, "claude_msg": "" if claude else (UNSURE if unsure else SIGN_IN),
                "claude_email": claude_email if claude else "",
                "paid_api": config.using_paid_api(), "paid_setting": config.paid_setting_named(),
                "email": config.has_imap(), "email_addr": config.IMAP_USER,
                "email2": bool(config.IMAP_USER_2 and config.IMAP_PASSWORD_2), "email2_addr": config.IMAP_USER_2,
                "email_host": config.IMAP_HOST, "email2_host": config.IMAP_HOST_2,       # a server typed by hand ('' = read from the address)
                "cv": cv.name if cv else ""}

    def usage_info(self):
        """The usage card: how much of each limit is used now, and when a used one frees."""
        totals = usage.totals()
        now = datetime.now()
        out = {"model": config.MODEL, "calls": totals["calls"], "cost": round(totals["cost_usd"], 2)}
        def moment(epoch):                    # today's time alone, another day's with its date
            when = datetime.fromtimestamp(epoch)
            return when.strftime("%H:%M") if when.date() == now.date() else when.strftime("%d %b %H:%M")
        windows = usage.windows(now.timestamp())
        for name, w in windows.items():
            out[name + "_used"] = None if w["used"] is None else min(100, max(0, round(w["used"] * 100)))
            out[name + "_low"] = out[name + "_used"] is not None and 100 - out[name + "_used"] <= usage.LOW_LEFT
            out[name + "_resets"] = moment(w["resets_at"]) if w["resets_at"] else ""
            out[name + "_stale"] = w["stale"]                                   # an old number (usage.STALE_AFTER) ...
            out[name + "_as_of"] = moment(w["as_of"]) if w["stale"] else ""     # ... and when Claude last said it
            out[name + "_held_until"] = moment(w["held_until"]) if w["held_until"] else ""   # the used-up week frees it then
        # seconds until the next limit comes back, so the card can correct itself then (0 = none is counting down)
        coming = [w["resets_at"] - now.timestamp() for w in windows.values() if w["resets_at"] and w["used"]]
        out["next_reset_in"] = int(min(coming)) + 1 if coming else 0
        # worth one small question to Claude now (usage.refresh_due: an old reading, a reset since, no refusal holding)
        out["should_refresh"] = usage.refresh_due(now.timestamp(), windows)
        return out

    # ── the check made when the app starts ──────────────────────
    def self_check(self, claude_signed_in=None):
        return health.run(claude_signed_in)

    # ── what the start-up check offers to put right ─────────────
    _RESTORABLE = {"jobs": ("JOBS_JSON", "job list"), "replies": ("RESPONSES_DB", "replies database")}

    def fix_problem(self, action):
        """Do what a problem of the start-up check offers (its `action`): {ok, msg}."""
        fixes = {"repair_statuses": self.repair_statuses,
                 "restore_jobs": lambda: self.restore_data("jobs"),
                 "restore_replies": lambda: self.restore_data("replies")}
        fix = fixes.get(str(action or ""))
        if fix is None:
            return {"ok": False, "msg": "The app has no fix for this problem. Select Show all to read what to do."}
        return fix()

    def _refused_during_run(self, what):
        """The refusal while a search, scan or scoring run of this window holds its own copy of the job list (`live`), or
        None: RunLock lets the run's own process in, and the run's save at its end would write its copy over the fix."""
        if self._editor.live is None:
            return None
        return {"ok": False, "msg": f"A search or scan is running. {what} when it has finished."}

    @_holding_jobs()
    def repair_statuses(self):
        """Give every job whose status the app does not know a status it knows. A backup is made first."""
        refused = self._refused_during_run("Repair the statuses")
        if refused:
            return refused
        try:
            jobs = store.load_jobs()
        except Exception as e:  # noqa: BLE001 - shown as the reason
            return {"ok": False, "msg": f"Your job list could not be read: {trouble._safe(e)}"}
        if not any(j.get("status") not in store.STATUSES for j in jobs):
            return {"ok": True, "fixed": 0, "msg": "Every job has a status the app knows. Nothing was changed."}
        try:
            vault.make_backup("before_status_repair")
            fixed = store.repair_statuses(jobs)
            store.save_jobs(jobs)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"The statuses were not repaired: {trouble._safe(e)}"}
        try:
            agent4_tracker.render_all(jobs)
        except Exception as e:  # noqa: BLE001 - the spreadsheets are made again on the next change
            trouble.note("repairing statuses: the spreadsheets", e)
        count = len(fixed)
        return {"ok": True, "fixed": count,
                "msg": f"Repaired {count} {'job' if count == 1 else 'jobs'}. Each one has a note that tells what was changed."}

    @_holding_jobs()
    def restore_data(self, kind):
        """Put back the newest backup copy of the job list or the replies database that opens. The damaged
        file is moved into the backups (folder vault.DAMAGED), never deleted."""
        refused = self._refused_during_run("Restore the backup")
        if refused:
            return refused
        if kind not in self._RESTORABLE:
            return {"ok": False, "msg": "Only the job list and the replies database can be restored here."}
        attr, what = self._RESTORABLE[kind]
        path = getattr(config, attr)
        try:
            found = vault.newest_good_copy(path)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"The backups could not be read: {trouble._safe(e)}"}
        if found is None:
            return {"ok": False, "msg": f"No backup copy of your {what} opens, so nothing was changed. "
                                        "If you have a copy of your own, put it back in the app's data folder."}
        data, copy = found
        try:
            vault.set_aside(path, vault.DAMAGED, move=False)     # a copy: the file stays until its replacement is whole (#75)
            vault.write_bytes(path, data)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"Your {what} was not restored: {trouble._safe(e)}"}
        made = datetime.fromtimestamp(copy.stat().st_mtime).strftime("%d %B %Y, %H:%M")
        return {"ok": True, "msg": f"Your {what} is back as it was on {made}. Changes made after that time are not in it. "
                                   "The damaged file is kept in the backups, in the folder damaged."}

    # ── the macOS widget ────────────────────────────────────────
    def widget_update(self):
        """Write the summary the macOS widget shows: {ok} (msg when it could not be written)."""
        from . import widget_feed
        try:
            if self._widget_reloader is None:
                self._widget_reloader = widget_feed.WidgetReloader.of_the_app()
            widget_feed.WidgetFeed(self._app, widget_feed.folder(), self._widget_reloader).write()
        except Exception as e:  # noqa: BLE001 - the widget keeps its last summary; noted for the log of small problems
            trouble.note("writing the summary for the widget", e)
            return {"ok": False, "msg": trouble._safe(e)}
        return {"ok": True}

    # ── what changed (CHANGELOG.md, shown in Help) ──────────────
    def limits(self):
        """How long what you type may be, and the ranges of the number boxes, from the module that checks each one, so the
        window says it before the check refuses. Only constants: it works while the data is locked too (the window's
        bindings read it at once, and a missing key would break them)."""
        from . import (agent3_letters, agent5_responses, assistant, config, cover_letter, form_answers, housekeeping, mailhosts,
                       places, planner, prefilter, schedule, scrapers_ats)
        app = self._app                             # the Options' own limits: asked through the facade, like any other service
        return {"request": assistant.MAX_REQUEST, "question": form_answers.MAX_QUESTION, "answer": form_answers.MAX_ANSWER,
                "event_note": planner.MAX_EVENT_NOTE, "company_notes": dict(planner.NOTE_LIMITS),
                "experience_notes": config.MAX_EXPERIENCE_NOTES, "letter_hint": cover_letter.MAX_HINT,
                "rewrite_calls": cover_letter.REWRITE_CALLS,
                "list_word": app.MAX_WORD, "list_max": app.MAX_LIST, "options": dict(app.OPTION_TEXTS),
                "labels": app.labels(), "companies_max": app.MAX_COMPANIES,
                "schedule": {"hour": list(schedule.HOURS), "minute": list(schedule.MINUTES)},
                "company_name": app.MAX_COMPANY_NAME, "pay_role": app.MAX_PAY_ROLE,
                "salary_max": app.MAX_SALARY,
                "mail_server": mailhosts.MAX_HOST,
                # a pasted posting (shortest, longest), a pasted reply, the job search of the assistant (#71)
                "paste": list(config.PASTED_POSTING), "reply": [agent5_responses.MIN_PASTED, agent5_responses.MAX_PASTED],
                "job_find": assistant.MAX_JOB_FIND,
                # the most a posting scores in another field, or naming a role you do not want (the Options hints say them)
                "score_caps": {"other_field": agent3_letters.OTHER_FIELD_CAP, "unwanted": agent3_letters.UNWANTED_CAP,
                               "no_text": agent3_letters.NO_TEXT_CAP},
                # the ranges of the Options' numbers: a saved value is never cut to fit a box that allows less
                "numbers": {key: list(span) for key, span in app.OPTION_NUMBERS.items()},
                "shelf_days": [housekeeping.SHELF_MIN_DAYS, app.SHELF_MAX_DAYS], "look_back": list(config.LOOK_BACK_ONCE),
                # the choices a list offers: the same ones the check accepts
                "choices": {"event_kinds": list(planner.KINDS), "ats": list(scrapers_ats.ATS_NAMES),
                            "models": list(app.MODELS), "text_sizes": list(config.TEXT_SIZES),
                            "cities": list(places.SUGGESTED_CITIES), "roles": list(prefilter.ROLE_SUGGESTIONS)}}

    def changelog(self):
        """[{date, items}] from CHANGELOG.md, newest first; **words** become <b>words</b>."""
        import html
        try:
            text = (config.ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        except OSError:
            return []
        out = []
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("## "):
                out.append({"date": line[3:].strip(), "items": []})
            elif line.startswith("- ") and out:
                out[-1]["items"].append(re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(line[2:].strip(), quote=False)))
        return [entry for entry in out if entry["items"]]

    # ── what the app used, what went wrong, and backups: all without a terminal ──
    USAGE_NAMES = {"agent1_cv": "Reading your CV", "agent3_letters": "Scoring jobs and writing letters", "agent3_cv": "Adapting CVs",
                   "agent5_responses": "Reading replies", "form_answers": "Form answers", "assistant": "Questions to the assistant", "interview_prep": "Interview preparation",
                   "letter_facts": "Comparing texts with your CV", "prep_facts": "Comparing texts with your CV",
                   "usage_ping": "Asking how much is left", "limit_check": "Asking how much is left", "general": "Other"}

    def usage_overview(self):
        """Everything the app has asked Claude so far: {calls, cost, kinds: [{name, calls, cost}]}, most used first.
        The cost is what the same work would have cost through the paid API; nothing was billed."""
        totals = usage.totals()
        kinds: dict[str, dict] = {}
        for tag, d in usage.by_tag().items():
            name = self.USAGE_NAMES.get(tag, "Trials and other work" if tag.endswith("_trial") else tag.replace("_", " ").capitalize())
            row = kinds.setdefault(name, {"name": name, "calls": 0, "cost": 0.0})
            row["calls"] += int(d["calls"])
            row["cost"] += float(d["cost_usd"])
        rows = sorted(kinds.values(), key=lambda r: -r["cost"])
        for row in rows:
            row["cost"] = round(row["cost"], 2)
        return {"calls": int(totals["calls"]), "cost": round(float(totals["cost_usd"]), 2), "kinds": rows}

    def trouble_log(self, most=25):
        """The last lines of the log of errors the app carried on after, newest first: {lines, total, file}."""
        path = config.DATA_DIR / trouble.LOG_NAME
        try:
            lines = [ln.strip() for ln in path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        except OSError:
            lines = []
        return {"lines": list(reversed(lines[-int(most):])), "total": len(lines), "file": trouble.LOG_NAME}

    def show_trouble_log(self):
        path = config.DATA_DIR / trouble.LOG_NAME
        if not path.is_file():
            return {"ok": False, "msg": "There is no log yet: nothing has gone wrong."}
        self._desktop.reveal(path)
        return {"ok": True}

    def backup_all(self):
        """One backup of everything (encrypted while protection is on): the data, your CV, your letters, the documents, the rules."""
        try:
            done = vault.backup_everything()
        except Exception as e:  # noqa: BLE001 - shown as the reason
            return {"ok": False, "msg": f"The backup was not made: {trouble._safe(e)}"}
        return {"ok": True, "folder": done["folder"].name,
                "msg": f"Backed up {done['files']} files ({done['bytes'] / 1_048_576:.1f} MB), {vault.how_kept(done['encrypted'])}, "
                       f"in the folder {done['folder'].name} of the app's backups."}

    def backup_check(self):
        """Prove that backups can be restored: make one, restore it into a throwaway folder, compare."""
        try:
            report = vault.restore_test()
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"The backups could not be checked: {trouble._safe(e)}"}
        bad = [f["name"] for f in report["files"] if not f["ok"]] + list(report["older"]["unreadable"])
        if report["ok"]:
            return {"ok": True, "msg": f"Your backups can be restored: {len(report['files'])} files compared with the live data, "
                                       f"{report['older']['readable']} of {report['older']['files']} older backup files can be opened."}
        return {"ok": False, "msg": "Something is wrong with the backups: " + ", ".join(bad[:6]) + ("…" if len(bad) > 6 else "") + "."}

    def backup_export(self, folder):
        """Save a readable (not encrypted) copy of the newest full backup into an empty folder the person chose."""
        text = str(folder or "")
        if text.startswith("file://"):
            from urllib.parse import unquote, urlparse
            text = unquote(urlparse(text).path)
        target = Path(text) if text else None
        if target is None or not target.is_dir():
            return {"ok": False, "msg": "Choose a folder that exists."}
        if any(p for p in target.iterdir() if p.name != ".DS_Store"):
            return {"ok": False, "msg": "Choose an empty folder, so that nothing in it is mixed up or replaced."}
        data = config.DATA_DIR.resolve()
        if target.resolve() == data or data in target.resolve().parents:
            return {"ok": False, "msg": "Choose a folder outside the app's own data folder."}
        fulls = sorted((p for p in vault.backups_dir().glob("everything_*") if p.is_dir()), key=lambda p: p.name)
        if not fulls:
            made = self.backup_all()
            if not made.get("ok"):
                return made
            fulls = sorted((p for p in vault.backups_dir().glob("everything_*") if p.is_dir()), key=lambda p: p.name)
        try:
            count = vault.restore_backup(fulls[-1], target)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "msg": f"The copy was not made: {trouble._safe(e)}"}
        return {"ok": True, "msg": f"Saved {count} readable files from the backup {fulls[-1].name}. They are not encrypted: "
                                   "keep that folder safe, and delete it when you no longer need it."}
