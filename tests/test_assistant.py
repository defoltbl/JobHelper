"""The assistant: your details, the link to Chrome, reading a form, deciding what each field is,
and filling in only what is safe to fill. The page scripts run in a real browser engine on a local page."""
import base64
import json
import os
import re
import subprocess
from datetime import date
import sys

import pytest

from jobhelper import api_core, answer_memory, assistant, assistant_brain, chrome, config, details, form_answers, form_choices, form_fill, form_run, llm, store, ui_api, vault
from tests.conftest import FIXTURES

MINE = {**details.empty(), "first_name": "Alex", "last_name": "Novak", "email": "alex@example.com", "phone": "+420 123 456 789", "street": "",
        "city": "Brno", "postcode": "602 00", "country": "Czechia", "linkedin": "https://linkedin.com/in/alexnovak",
        "github": "https://github.com/alexnovak", "website": ""}
CV = "Alex Novak\nalex@example.com | +420 123 456 789 | linkedin.com/in/alexnovak | github.com/alexnovak\nJunior analyst. SQL, Excel, Python."


@pytest.fixture
def isolate(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "JOBS_JSON", tmp_path / "jobs.json")
    monkeypatch.setattr(config, "LETTERS_DIR", tmp_path / "letters")
    for name, value in (("RESPONSES_DB", tmp_path / "responses.db"), ("PROFILE_JSON", tmp_path / "profile.json"), ("CV_DIR", tmp_path / "cv"),
                        ("TAILORED_CV_DIR", tmp_path / "tailored"), ("EXCEL_PATH", tmp_path / "a.xlsx"), ("NEW_JOBS_EXCEL", tmp_path / "n.xlsx")):
        monkeypatch.setattr(config, name, value)          # nothing of the real data folder is in reach
    for folder in ("cv", "tailored", "letters"):
        (tmp_path / folder).mkdir()
    monkeypatch.setattr(config, "ensure_dirs", lambda: None)
    monkeypatch.setattr(api_core.agent4_tracker, "render_all", lambda jobs: None)
    monkeypatch.setattr(api_core.CvSource, "text", lambda self: CV)
    monkeypatch.setattr(api_core.CvSource, "name", lambda self: "Alex Novak")
    return tmp_path


def _job(**more):
    return {"id": "nw1", "title": "Junior Analyst", "company": "Northwind", "location": "Brno", "status": "letter_ready",
            "url": "https://careers.northwind.example/jobs/42", "description": "Reports in SQL.", **more}


# ── My details ──────────────────────────────────────────────────────────────
def test_details_are_checked_field_by_field():
    clean, problem = details.check({**MINE, "linkedin": "linkedin.com/in/alexnovak", "first_name": "  Alex  "})
    assert problem == {} and clean["linkedin"] == "https://linkedin.com/in/alexnovak" and clean["first_name"] == "Alex"
    assert details.check({})[0] == details.empty(), "every field may be left empty"
    for field, bad, word in (("email", "alex@example", "email address"), ("email", "alex example.com", "email address"),
                             ("phone", "call me", "digits"), ("phone", "12345", "6 to 15"), ("phone", "+420 +123 456 789", "digits"),
                             ("first_name", "Alex2", "letters"), ("country", "CZ-1", "letters"), ("postcode", "602;00", "postcode"),
                             ("linkedin", "https://example.com/alex", "linkedin.com"), ("github", "my git hub", "no spaces"),
                             ("website", "not a link", "no spaces"), ("city", "x" * 81, "the most is 80"), ("email", 5, "must be text")):
        clean, problem = details.check({**MINE, field: bad})
        assert clean == {} and problem["field"] == field and word in problem["msg"], (field, bad, problem)
    assert details.check("nonsense")[1]["msg"] and details.check(None)[1]["msg"]


def test_details_are_saved_encrypted_and_read_back(isolate):
    assert details.load() == details.empty()
    wrong = {"field": "email", "msg": details.check({"email": "nope"})[1]["msg"]}
    assert details.save({**MINE, "email": "nope"}) == {"ok": False, **wrong, "all": [wrong]}
    narnia = details.check({**MINE, "country": "Narnia"})[1]
    assert narnia["field"] == "country" and "not a country the app knows" in narnia["msg"], "My details as Options (F3)"
    assert details.check({**MINE, "country": "Czech Republic"})[1] == {}
    both = details.check({**MINE, "email": "nope", "phone": "call me"})[1]
    assert [f["field"] for f in both["all"]] == ["email", "phone"], "every wrong field at once (hands-on F11)"
    assert details.any_given(details.empty()) is False and details.any_given(MINE)
    assert not details.path().exists(), "a refused page saves nothing"
    assert details.save(MINE)["ok"] and details.load() == MINE
    assert details.path() in vault.data_files(), "kept with the files that are encrypted and backed up"
    details.path().write_text("{ not json")
    assert details.load() == details.empty()


def test_the_cv_only_offers_what_it_plainly_states(isolate):
    offered = details.from_cv(CV, "Alex Novak")
    assert offered == {"first_name": "Alex", "last_name": "Novak", "email": "alex@example.com", "phone": "+420 123 456 789",
                       "linkedin": "https://linkedin.com/in/alexnovak", "github": "https://github.com/alexnovak"}
    assert details.from_cv("Worked 2019 - 2023 on 12 000 000 rows", "") == {}, "years and counts are not a phone number"
    api = ui_api.Api()
    shown = api.my_details()
    assert shown["saved"] is False and shown["details"]["email"] == "alex@example.com" and "email" in shown["from_cv"]
    assert shown["details"]["city"] == "" and [f["key"] for f in shown["fields"]] == list(details.KEYS)
    assert not details.path().exists(), "offered, not saved"
    assert api.save_my_details({**shown["details"], "city": "Brno"})["ok"]
    again = api.my_details()
    assert again["saved"] and again["from_cv"] == [] and again["details"]["city"] == "Brno"
    assert api.check_my_details({"phone": "x"})["field"] == "phone" and api.check_my_details(MINE) == {}


# ── the link to Chrome ──────────────────────────────────────────────────────
class _Done:
    def __init__(self, out="", err="", code=0):
        self.stdout, self.stderr, self.returncode = out, err, code


def _chrome(monkeypatch, done=None, error=None):
    calls = []

    def run(command, **kw):
        calls.append((command, kw))
        if error:
            raise error
        return done
    monkeypatch.setattr(chrome, "_osascript", chrome_osascript)
    monkeypatch.setattr(chrome.subprocess, "run", run)
    return calls


chrome_osascript = chrome._osascript       # the real one: conftest replaces it with a guard for every test


def test_the_tab_in_front_is_read_and_a_script_travels_as_an_argument(monkeypatch):
    calls = _chrome(monkeypatch, _Done("https://jobs.example.com/apply/7\nApply - Example\n"))
    assert chrome.active_tab() == {"url": "https://jobs.example.com/apply/7", "title": "Apply - Example"}
    command, kw = calls[0]
    assert command[0] == "osascript" and kw["timeout"] == chrome.TIMEOUT and kw["capture_output"] and "shell" not in kw
    assert any("is not running" in part for part in command), "Chrome is never started by the app"
    calls = _chrome(monkeypatch, _Done('{"a": 1}\n'))
    script = 'alert("x\\\'y"); `back`'
    assert chrome.run(script) == '{"a": 1}'
    command = calls[0][0]
    assert command[-1] == script and not any(script in part for part in command[:-1]), "the script is data for AppleScript, not part of it"
    _chrome(monkeypatch, _Done("missing value\n"))
    assert chrome.run("void 0") == ""


@pytest.mark.parametrize("done, error, said", [
    (_Done("JOBHELPER_NOT_RUNNING\n"), None, chrome.NOT_RUNNING),
    (_Done("JOBHELPER_NO_WINDOW\n"), None, chrome.NO_WINDOW),
    (_Done(err="execution error: Not authorized to send Apple events to Google Chrome. (-1743)", code=1), None, chrome.NO_CONSENT),
    (_Done(err="execution error: Google Chrome got an error: Executing JavaScript through AppleScript is turned off. To turn it on, "
               "from the menu bar, go to View > Developer > Allow JavaScript from Apple Events.", code=1), None, chrome.NO_SCRIPTS),
    (_Done(err="execution error: Google Chrome got an error: Can’t get window 1. Invalid index. (-1719)", code=1), None, chrome.NO_WINDOW),
    (_Done(err="something else entirely", code=1), None, "Chrome refused the request"),
    (None, subprocess.TimeoutExpired("osascript", 20), chrome.NO_ANSWER),
    (None, FileNotFoundError("osascript"), chrome.NO_OSASCRIPT)])
def test_every_way_chrome_can_refuse_is_said_in_words(monkeypatch, done, error, said):
    _chrome(monkeypatch, done, error)
    with pytest.raises(chrome.ChromeError) as e:
        chrome.run("1")
    assert said in str(e.value)
    assert "osascript" not in str(e.value) or said == chrome.NO_OSASCRIPT


def test_tests_cannot_reach_the_real_chrome():
    with pytest.raises(AssertionError):
        chrome.active_tab()


# ── what a field is ─────────────────────────────────────────────────────────
def _field(label="", kind="text", **more):
    return {"n": 1, "type": kind, "label": label, "name": "", "id": "", "auto": "", "hint": "", "filled": False, "most": 0, "options": [], **more}


@pytest.mark.parametrize("field, what", [
    (_field("First name"), "first_name"), (_field("Given name(s) *"), "first_name"), (_field("", name="firstName"), "first_name"),
    (_field("Surname"), "last_name"), (_field("", id="applicant_last_name"), "last_name"),
    (_field("Full name"), "full_name"), (_field("Name"), "full_name"), (_field("Your name *"), "full_name"),
    (_field("Email address"), "email"), (_field("", kind="email"), "email"), (_field("Confirm e-mail"), "email"),
    (_field("Mobile number"), "phone"), (_field("", kind="tel"), "phone"),
    (_field("LinkedIn URL"), "linkedin"), (_field("GitHub profile"), "github"), (_field("Portfolio / website"), "website"),
    (_field("Postal code"), "postcode"), (_field("ZIP"), "postcode"), (_field("City"), "city"), (_field("Location (City)"), "city"),
    (_field("Current location"), "location"), (_field("Street address"), "street"), (_field("Country", kind="select"), "country"),
    (_field("", auto="section-a given-name"), "first_name"), (_field("x", auto="postal-code"), "postcode"),
    (_field("Why do you want to work with us?", kind="textarea"), "question"), (_field("What are your salary expectations?"), "salary"),
    (_field("Notice period"), "notice_period"), (_field("Current employer"), "employer"), (_field("Most recent company"), "employer"),
    (_field("Company"), "employer"), (_field("Company name"), "employer"), (_field("Job title"), "job_title"), (_field("Current position"), "job_title"),
    (_field("Position"), "job_title"), (_field("Title"), "job_title"), (_field("School name"), "school"), (_field("Institution"), "school"),
    (_field("University"), "school"), (_field("Degree"), "degree"), (_field("Field of study"), "study_field"), (_field("Major"), "study_field"),
    (_field("Notice period", kind="select"), "choice"), (_field("Phone country code", kind="select"), "choice"),
    (_field("Do you need a visa?", kind="radio"), "choice"), (_field("Location", kind="menu"), "choice"), (_field("Country", kind="menu"), "choice"),
    (_field("City", combo=True), "choice"), (_field("Years of experience with SQL", kind="number"), "choice"),
    (_field("Start date", kind="date"), "row_start"), (_field("From", kind="month"), "row_start"), (_field("End date", kind="month"), "row_end"),
    (_field("Dates: to (MM/YYYY)"), "row_end"), (_field("Main tool"), "guess"), (_field("Native language"), "guess"),
    (_field("Tell us about a project you are proud of", kind="textarea"), "question"),
    (_field("Cover letter", kind="textarea"), "letter"), (_field("Motivation letter (optional)", kind="textarea"), "letter"),
    (_field("How did you get your name known in the field?", kind="textarea"), "question")])
def test_fields_are_recognised_by_what_the_page_calls_them(field, what):
    assert form_fill.classify(field) == (what, "")


@pytest.mark.parametrize("field, why", [
    (_field("Password", kind="password"), form_fill.PASSWORD), (_field("Email", kind="password"), form_fill.PASSWORD),
    (_field("Date of birth"), form_fill.PRIVATE), (_field("Gender", kind="select"), form_fill.PRIVATE),
    (_field("Disability status", kind="select"), form_fill.PRIVATE), (_field("Card number"), form_fill.PRIVATE),
    (_field("Passport number"), form_fill.PRIVATE), (_field("Race / Ethnicity", kind="select"), form_fill.PRIVATE),
    (_field("Veteran status", kind="select"), form_fill.PRIVATE), (_field("IBAN"), form_fill.PRIVATE),
    # audit before 1.2.0: the card's name, citizenship, tax, Czech and German words, and private autocomplete values
    (_field("Name on card"), form_fill.PRIVATE), (_field("Cardholder name"), form_fill.PRIVATE),
    (_field("Expiry date"), form_fill.PRIVATE), (_field("Citizenship", kind="select"), form_fill.PRIVATE),
    (_field("Nationality"), form_fill.PRIVATE), (_field("Tax ID"), form_fill.PRIVATE),
    (_field("Datum narození"), form_fill.PRIVATE), (_field("Pohlaví", kind="select"), form_fill.PRIVATE),
    (_field("Státní příslušnost"), form_fill.PRIVATE), (_field("Rodné číslo"), form_fill.PRIVATE),
    (_field("Geburtsdatum"), form_fill.PRIVATE), (_field("Geschlecht", kind="radio"), form_fill.PRIVATE),
    (_field("Staatsangehörigkeit"), form_fill.PRIVATE), (_field("Steuernummer"), form_fill.PRIVATE),
    (_field("Name", auto="cc-name"), form_fill.PRIVATE), (_field("Date", auto="bday"), form_fill.PRIVATE),
    (_field("Do you agree to the processing of your personal data?", kind="radio"), form_fill.CONSENT),
    (_field("Souhlasíte se zpracováním osobních údajů?", kind="select"), form_fill.CONSENT),
    (_field("Einwilligung zur Datenverarbeitung", kind="radio"), form_fill.CONSENT),
    # last check: more of the same, and autocomplete with a section or "billing" in front
    (_field("Národnost"), form_fill.PRIVATE), (_field("Věk", kind="number"), form_fill.PRIVATE),
    (_field("Rodinný stav", kind="select"), form_fill.PRIVATE), (_field("Číslo karty"), form_fill.PRIVATE),
    (_field("Kreditkartennummer"), form_fill.PRIVATE), (_field("Alter", kind="number"), form_fill.PRIVATE),
    (_field("Nationalität"), form_fill.PRIVATE), (_field("Familienstand", kind="select"), form_fill.PRIVATE),
    (_field("Geboren am"), form_fill.PRIVATE), (_field("Date de naissance"), form_fill.PRIVATE),
    (_field("Security code"), form_fill.PRIVATE), (_field("Exp date"), form_fill.PRIVATE),
    (_field("Number", auto="billing cc-number"), form_fill.PRIVATE), (_field("Code", auto="section-x cc-csc"), form_fill.PRIVATE),
    (_field("Date", auto="section-a bday"), form_fill.PRIVATE),
    (_field("Do you accept the Terms of Use?", kind="radio"), form_fill.CONSENT),
    (_field("I acknowledge that the information is true", kind="select"), form_fill.CONSENT),
    (_field("Do you authorize a background check?", kind="radio"), form_fill.CONSENT),
    (_field("I certify that my answers are complete", kind="menu"), form_fill.CONSENT),
    (_field("Ich bestätige die AGB", kind="radio"), form_fill.CONSENT),
    (_field("Date of the interview", kind="date"), form_fill.DATE),
    (_field("Meeting", kind="time"), form_fill.DATE),
    (_field("", kind="select"), form_fill.CHOICE), (_field("", kind="radio"), form_fill.CHOICE), (_field("Volume", kind="range"), form_fill.CHOICE),
    (_field("Gender", kind="radio"), form_fill.PRIVATE), (_field("Gender", kind="menu"), form_fill.PRIVATE), (_field("Age", kind="number"), form_fill.PRIVATE),
    (_field("Position applied"), form_fill.UNKNOWN), (_field("Referee's employer"), form_fill.UNKNOWN), (_field("Referee's name"), form_fill.UNKNOWN),
    (_field("Username"), form_fill.PRIVATE), (_field("", kind="number"), form_fill.UNKNOWN),
    (_field(""), form_fill.UNKNOWN), (_field("???", kind="textarea"), form_fill.UNKNOWN)])
def test_what_is_not_the_assistants_to_fill_is_left_with_the_reason(field, why):
    assert form_fill.classify(field) == ("", why)


@pytest.mark.parametrize("label", ["Are you authorized to work in the EU?", "Would you accept a lower salary?",
                                   "Do you hold a certification in accounting?", "Are you willing to relocate?",
                                   "Do you agree to relocate?", "Experience with GDPR compliance", "Would you accept relocation to Prague?",
                                   "Years of marketing experience"])
def test_questions_about_you_are_still_the_assistants_to_answer(label):
    """The consent and private words must not take a question the assistant answers from your details."""
    assert form_fill.classify(_field(label, kind="radio")) == ("choice", "")


@pytest.mark.parametrize("label, kind", [
    ("Type I AGREE to accept the terms", "text"), ("I consent to the processing of my personal data, type your name", "text"),
    ("I have read and understood the privacy notice", "radio"), ("Do you accept?", "radio"), ("Terms", "select"),
    ("Confirm", "radio"), ("Keep my data on file?", "radio"), ("Permission to store your CV", "select"),
    ("Opt in to job alerts", "radio"), ("Subscribe to our newsletter", "select"), ("Join our talent community", "radio"),
    ("May we contact you about future openings?", "radio"), ("Ich stimme zu", "radio"), ("Acepto", "radio"),
    ("J'accepte", "radio"), ("DSGVO", "select"),
    # second check: bare forms, a "*" in front, and consent only in the options
    ("I accept", "radio"), ("Agree", "radio"), ("Do you agree?", "radio"), ("GDPR", "select"), ("Privacy", "radio"),
    ("Data protection", "radio"), ("T&Cs", "radio"), ("Marketing preferences", "select"), ("Keep me updated", "radio"),
    ("Share my details with partners", "radio"), ("Type YES to continue", "text"), ("* Terms", "radio"), ("* Confirm", "radio")])
def test_what_gives_consent_in_your_name_is_never_answered_for_you(label, kind):
    """#83: consent wording on lists and radios, and consent typed into a text field, are yours alone."""
    assert form_fill.classify(_field(label, kind=kind)) == ("", form_fill.CONSENT)


def test_a_list_whose_options_give_consent_is_yours():
    assert form_fill.classify(_field("Please select one", kind="radio", options=["I agree", "I do not agree"])) == ("", form_fill.CONSENT)
    for options in (["Accept", "Decline"], ["Agree", "Disagree"], ["I give my consent", "No"], ["Souhlasím", "Nesouhlasím"],
                    ["Zustimmen", "Ablehnen"], ["Acepto", "No acepto"], ["Yes, I authorize", "No"], ["I confirm", "No"],
                    ["Opt in", "Opt out"], ["Yes, keep me updated", "No"], ["Yes, share my details with partners", "No"], ["Accepted", "Declined"]):
        assert form_fill.classify(_field("Pick one", kind="radio", options=options)) == ("", form_fill.CONSENT), options
    for label in ("Declaration", "Please confirm all of the above"):
        assert form_fill.classify(_field(label, kind="radio", options=["Yes", "No"])) == ("", form_fill.CONSENT), label
    assert form_fill.classify(_field("Notes", name="consent_text")) == ("", form_fill.CONSENT), "a text box the page names for consent"
    heard = _field("How did you hear about us?", kind="select", options=["LinkedIn", "Company newsletter", "Job alerts email", "Talent community"])
    assert form_fill.classify(heard)[0] == "choice", "an ordinary answer that names a newsletter is no consent (last check)"
    assert form_fill.classify(_field("Please select one", kind="radio", options=["Yes", "No"]))[0] == "choice"


@pytest.mark.parametrize("field", [
    _field("Email", kind="email", hint="We never share your personal data"), _field("Comments", kind="textarea", name="opt_in_comments"),
    _field("Cover letter", kind="textarea", hint="Do not include personal data"), _field("Do you have Swift experience?", kind="radio"),
    _field("Primary skill (e.g. Swift)"), _field("Field of study (e.g. Political Science)"), _field("Email", kind="email", auto="username"),
    # third check: a text question that only mentions personal data or a background check, and work words
    _field("Describe your experience handling personal data in a CRM", kind="textarea"),
    _field("Experience with consent management", kind="textarea"), _field("Newsletter marketing experience", kind="textarea"),
    _field("Are you willing to undergo a background check?", kind="textarea"), _field("Diagnostics software experience", kind="textarea"),
    _field("Medical information systems experience", kind="textarea")])
def test_a_field_is_not_refused_for_a_word_beside_its_question(field):
    """Second check: a text box's hint, name or id, and "Swift" or "political" inside a question, refused ordinary fields."""
    assert form_fill.classify(field)[1] not in (form_fill.CONSENT, form_fill.PRIVATE), field


def test_one_consent_rule_for_tick_boxes_and_questions():
    """#83: the tick-box words start with the consent words, so the two lists cannot drift apart."""
    assert form_fill.NEVER_TICK_WORDS.startswith(form_fill.CONSENT_WORDS + "|")
    assert form_fill.classify(_field("Subscribe to our newsletter", kind="checkbox")) == ("", form_fill.CHOICE), "a tick box stays unticked"
    assert form_fill.classify(_field("I currently work here", kind="checkbox", name="accept_terms")) == ("", form_fill.CHOICE), \
        "a box named to accept something behind a harmless label is not ticked"
    assert form_fill.classify(_field("Medical device sales experience", kind="textarea")) == ("question", "")


def test_an_answer_given_before_is_never_replayed_as_consent(isolate):
    """#83: answer memory could fill "Yes" into a consent question it had seen before."""
    answer_memory.remember("Do you accept?", "Yes")
    todo = form_fill.plan([_field("Do you accept?", kind="radio", n=1, options=["Yes", "No"])], MINE, has_job=True)
    assert todo["choose"] == [] and todo["left"] == [{"label": "Do you accept?", "why": form_fill.CONSENT}]


@pytest.mark.parametrize("label", ["Born on", "Year born", "Maiden name", "Security answer", "PIN", "One-time code",
                                   "Verification code", "Sort code", "Routing number", "SWIFT", "Social insurance number", "PESEL",
                                   "TIN", "Licence number", "Sozialversicherungsnummer", "Criminal record", "Medical conditions",
                                   "Allergies", "Pregnancy", "Political views", "Trade union member", "pwd", "SIN", "D.O.B.",
                                   "Username", "Enter the code we sent you", "6-digit code", "Passcode", "Account no.", "NI number",
                                   "Diagnosis", "Medication", "Union membership"])
def test_more_private_fields_are_left_to_you(label):
    """#84."""
    assert form_fill.classify(_field(label)) == ("", form_fill.PRIVATE)


@pytest.mark.parametrize("auto", ["current-password", "new-password", "one-time-code", "section-x one-time-code"])
def test_what_the_page_marks_as_a_code_or_a_sign_in_is_left_to_you(auto):
    """#84: a text field that the page's autocomplete marks as a password, a one-time code or a user name."""
    assert form_fill.classify(_field("Code", auto=auto)) == ("", form_fill.PRIVATE)


def test_the_review_keeps_a_value_private_by_its_autocomplete_and_name():
    """#84: the review read "private" from the label alone, so a card number labelled "Number" went to Claude."""
    page = form_fill.review_answer(json.dumps({"url": "https://x.example/a", "title": "T", "fields": [
        {"label": "Number", "value": "4111", "auto": "billing cc-number", "name": "field_9"},
        {"label": "When", "value": "1999-01-02", "name": "dob"}, {"label": "City", "value": "Brno", "auto": "address-level2"}]}))
    assert [(f["private"], f["value"]) for f in page["fields"]] == [(True, ""), (True, ""), (False, "Brno")]
    hidden = form_fill.review_answer(json.dumps({"url": "u", "title": "t", "fields": [
        {"label": "Number", "value": "1", "id": "dob", "name": "f9"}, {"label": "Number", "value": "2", "hint": "Date of birth"},
        {"label": "", "value": "3"}, {"label": "Type your full name to certify", "value": "Alex Novak"}]}))
    assert [(f["private"], f["value"]) for f in hidden["fields"]] == [(True, "")] * 4, "by id, by hint, with no name, a signature"
    named = form_fill.review_answer(json.dumps({"url": "u", "title": "t", "fields": [
        {"label": "Number", "name": "cc_number", "value": "4111111111111111"}, {"label": "Reference", "value": "4111 1111 1111 1111"},
        {"label": "Code", "name": "mfa_code", "value": "123456"}, {"label": "Phone", "value": "+420 123 456 789"}]}))
    assert [(f["private"], f["value"]) for f in named["fields"]] == [(True, ""), (True, ""), (True, ""), (False, "+420 123 456 789")], \
        "a card by its name or by its shape (Luhn), a sign-in code by its name; a phone number is no card"
    codes = form_fill.review_answer(json.dumps({"url": "u", "title": "t", "fields": [
        {"label": "Your answer", "name": name, "value": "123"} for name in ("cvc2", "cvv2", "ccv", "cv2")] + [
        {"label": "Reference", "value": "፩" * 13}, {"label": "Reference", "value": "４１１１１１１１１１１１１１１１"},
        {"label": "Upload your CV", "name": "cv", "value": "x"}, {"label": "CV", "name": "cv_file", "value": "y"}]}))
    assert [f["private"] for f in codes["fields"]] == [True, True, True, True, False, True, False, False], \
        "card codes by name; a digit sign int() refuses never crashes the review; a fullwidth card number is a card; a CV is no card code"


def test_a_signature_asked_for_in_a_hint_is_yours():
    """Third check: moving the signature words to the consent list made a "Full name" box with the hint "Type your full name
    to certify" fillable again."""
    for hint in ("Type your full name to certify", "Type your name to agree", "I declare the above is true", "Type to confirm that you read it"):
        assert form_fill.classify(_field("Full name", hint=hint)) == ("", form_fill.PRIVATE), hint
    fields = form_fill.review_answer(_in_page(form_fill.REVIEW, page="review.html")[0])["fields"]
    assert [(f["label"], f["private"], f["value"]) for f in fields] == [("Number", True, ""), ("When", True, ""), ("City", False, "Brno")], \
        "the page script reports each field's autocomplete and name"


def test_a_salary_before_tax_is_still_the_salary():
    """Last check: "tax" alone made "Expected salary (before tax)" a private field, so the salary was never filled."""
    assert form_fill.classify(_field("Expected salary (gross, before tax)")) == ("salary", "")
    assert form_fill.classify(_field("Day rate (excl. VAT)"))[1] != form_fill.PRIVATE
    assert form_fill.classify(_field("Gehaltsvorstellung (brutto, vor Steuern)"))[1] != form_fill.PRIVATE
    for private in ("Tax ID", "VAT number", "Taxpayer number", "Steuernummer", "Steuer-ID", "Steuerliche Identifikationsnummer",
                    "Steuernr.", "Staatsbürgerschaft", "Kontonummer", "Kartennummer", "Reisepass", "Sozialversicherungsnummer",
                    "Občanství", "Číslo účtu", "Číslo OP", "DIČ", "Daňové identifikační číslo", "CVV2", "Expiration month",
                    "Číslo pasu", "Karteninhaber", "Ablaufdatum", "Platnost karty", "Konto-Nr.", "SV-Nummer", "Staatsbuergerschaft",
                    "National Insurance number", "Rentenversicherungsnummer", "Tax_ID", "Card-number",
                    "Obc\u030canstvi\u0301"):              # the accents as separate marks, as text pasted on a Mac can have them
        assert form_fill.classify(_field(private)) == ("", form_fill.PRIVATE), private
    # the private words are no part of an ordinary question (last check)
    for question in ("Why do you want to work at Renaissance Technologies?", "Zkušenosti s daňovým poradenstvím",
                     "When does your contract expire?"):
        assert form_fill.classify(_field(question, kind="textarea"))[1] != form_fill.PRIVATE, question


def test_the_plan_fills_details_asks_questions_and_leaves_the_rest():
    fields = [_field("First name", n=1), _field("Full name", n=2), _field("City", n=3, filled=True), _field("Website", n=4),
              _field("Why us?", kind="textarea", n=5), _field("Why us?", kind="textarea", n=6), _field("Cover letter", kind="textarea", n=7),
              _field("Email", n=8, most=5), _field("Where are you based", n=9), _field("Password", kind="password", n=10)]
    todo = form_fill.plan(fields, MINE, letter="Dear team,\n\nI write to apply.", has_job=True)
    assert [(f["n"], f["value"], f["kind"]) for f in todo["fill"]] == [(1, "Alex", "detail"), (2, "Alex Novak", "detail"),
                                                                       (7, "Dear team,\n\nI write to apply.", "letter"), (9, "Brno, Czechia", "detail")]
    assert todo["ask"] == [{"n": 5, "label": "Why us?", "most": 0}]
    left = {i["label"]: i["why"] for i in todo["left"]}
    assert "website" in left["Website"] and "My details" in left["Website"]
    assert "5 characters" in left["Email"] and left["Password"] == form_fill.PASSWORD and "same question" in left["Why us?"]
    assert "City" not in left and all(f["n"] != 3 for f in todo["fill"]), "a field that holds something is not touched"
    alone = form_fill.plan(fields, {**MINE, "last_name": ""}, has_job=False)
    assert alone["ask"] == [] and sum(1 for i in alone["left"] if i["why"] == form_fill.NO_JOB) == 2
    assert any(i["why"] == form_fill.NO_LETTER for i in alone["left"]) and all(f["n"] != 2 for f in alone["fill"]), "half a name is not a name"
    many = form_fill.plan([_field(f"Question number {i}, in words?", kind="textarea", n=i) for i in range(1, 20)], MINE, has_job=True)
    assert len(many["ask"]) == form_answers.MAX_QUESTIONS and sum(1 for i in many["left"] if i["why"] == form_fill.TOO_MANY) == 4


def test_what_a_page_answers_is_never_trusted():
    for bad in ("", "not json", "[]", '{"fields": "x"}', "null"):
        with pytest.raises(ValueError):
            form_fill.read_answer(bad)
    page = form_fill.read_answer(json.dumps({"url": "https://x.example/a", "title": 5, "boxes": "many", "frames": "none",
                                             "fields": [{"n": 1, "label": "A" * 900, "type": None, "options": "x", "most": "9"}, {"n": "2"}, "junk"]}))
    assert len(page["fields"]) == 1 and len(page["fields"][0]["label"]) == 300 and page["fields"][0]["options"] == [] and page["fields"][0]["most"] == 0
    assert page["boxes"] == 0 and page["frames"] == [] and page["title"] == "5"
    assert form_fill.fill_answer('{"moved": true}') == {"moved": True, "done": [], "skipped": []}
    assert form_fill.fill_answer('{"done": [1, "x", 3], "skipped": 7}') == {"moved": False, "done": [1, 3], "skipped": []}
    with pytest.raises(ValueError):
        form_fill.fill_answer("<html>")


def test_values_travel_into_the_page_as_data_and_nothing_is_ever_clicked():
    nasty = 'Alex"); document.forms[0].submit(); ("\n</script> `${1}`'
    script = form_fill.fill_script([{"n": 3, "value": nasty, "check": "look"}], 'https://x.example/a"b')
    items, url, typed = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")
    assert items == [{"n": 3, "value": nasty, "check": True}] and url == 'https://x.example/a"b' and typed is False
    assert json.loads("[" + form_fill.fill_script([], "u", typed=True).rsplit("})(", 1)[1][:-1] + "]") == [[], "u", True]
    assert json.loads("[" + form_fill.empty_script([3, 4], "u").rsplit("})(", 1)[1][:-1] + "]") == [[3, 4], "u"]
    assert form_fill.empty_answer('{"empty": [3, "x"]}') == [3] and form_fill.empty_answer("junk") == []
    assert "el.value" not in form_fill.EMPTY.replace("String(el.value || '').trim() === ''", ""), "looking again says only empty or not"
    assert " " not in script and "\n</script>" not in script
    for never in (".click(", "submit(", "requestSubmit", "fetch(", "XMLHttpRequest", "sendBeacon", "eval(", "innerHTML", "cookie", "localStorage"):
        assert never not in form_fill.CHOOSE, never
    assert "el.type === 'submit' || el.closest('[type=submit]')" in form_fill.CHOOSE, "what sends a form is never pressed"
    assert form_fill.CHOOSE.count("press(") == 7, ("pressed: a radio button, an entry of a menu, what opens a menu (an input or another element), "
                                                   "a button that adds a row, the tick box of a current job; nothing else")
    assert form_fill.CONSENT_WORDS in form_fill.CHOOSE and form_fill.CONSENT_WORDS in form_fill.READ, "a box that agrees to something is never ticked"
    for words, kind in (("Add another job", "experience"), ("+ Add work experience", "experience"), ("Add education", "education"), ("Add a degree", "education"),
                        ("Add another", ""), ("Add and continue", ""), ("Add & submit application", ""), ("Add job and save", ""), ("Add file", ""),
                        ("Upload CV", ""), ("Next", ""), ("Submit", ""), ("Add work and education", "")):
        assert form_fill.add_kind(words) == kind, words
    with pytest.raises(AssertionError):
        form_fill.choose_script("submit", 1, "", "https://x.example/")
    assert json.loads(form_fill.choose_script("open", 4, 'a"b', "https://x.example/").rsplit("})(", 1)[1][:-1].join("[]")) == ["open", 4, 'a"b', "https://x.example/"]
    assert form_fill.choose_answer("nonsense") == {"ok": False, "moved": False, "options": []}
    assert form_fill.choose_answer('{"options": ["  A  b ", 5]}')["options"] == ["A b", "5"]
    for code in (form_fill.READ, form_fill.FILL):
        for never in (".click(", "submit(", "requestSubmit", "fetch(", "XMLHttpRequest", "sendBeacon", "eval(", "innerHTML", "cookie", "localStorage"):
            assert never not in code, never
    read = form_fill.READ.replace("String(el.value || '').trim() !== ''", "").replace("(el.getAttribute('aria-label') || el.value)", "")
    assert "el.value" not in read, "what you typed is only ever tested for being empty (a radio button's value is the page's own name for it)"


def test_a_page_is_matched_to_a_job_only_when_it_is_plain():
    jobs = [_job(), _job(id="nw2", title="Data Analyst", url="https://careers.northwind.example/jobs/43"),
            _job(id="gd", company="Good Data", title="Analyst", url="https://gooddata.example/"),
            _job(id="solo", company="Brightpath s.r.o.", title="Analyst", url="")]
    assert form_fill.match_job(jobs, "https://careers.northwind.example/jobs/42/?utm=x", "Apply") == "nw1"
    assert form_fill.match_job(jobs, "https://boards.example.net/brightpath/apply", "Application") == "solo"
    assert form_fill.match_job(jobs, "https://ats.example.net/form/9", "Data Analyst - Northwind careers") == "nw2"
    assert form_fill.match_job(jobs, "https://ats.example.net/form/9", "Careers at Northwind") == "", "two jobs there: you choose"
    assert form_fill.match_job(jobs, "https://ats.example.net/form/9", "Good morning data fans") == "", "shared words name nobody"
    assert form_fill.match_job(jobs, "https://gooddata.example/", "Home") == "gd", "the company's own site"
    board = [_job(id="b1", company="Quillon", url="https://portal.example/")]
    assert form_fill.match_job(board, "https://portal.example/", "Home") == "", "a home page is not one posting's address"
    assert form_fill.match_job([], "not a url", "") == ""


# ── what a request means ────────────────────────────────────────────────────
@pytest.mark.parametrize("text, what", [
    ("fill form in chrome", "fill"), ("Please fill in the form", "fill"), ("help me apply", "fill"), ("complete this application", "fill"),
    ("fill in my details on the form", "fill"), ("my details", "details"), ("change my phone", "details"), ("show my contacts", "details"),
    ("hi", "help"), ("what can you do?", "help"), ("how does this work", "help"), ("thanks", "unknown"), ("", "unknown"),
    ("why did this score 62?", "question"), ("how many applications are waiting", "question"), ("is this job still open?", "question"),
    ("tell me about this company", "question"), ("what does the limit mean?", "question")])
def test_a_request_is_understood_by_its_words(text, what):
    assert assistant.intent(text) == what


def test_requests_are_checked_before_anything_is_done(isolate):
    api = ui_api.Api()
    assert api.assistant_ask("   ") == {"ok": False, "action": "none", "msg": assistant.EMPTY}
    assert api.assistant_ask("x" * 301)["msg"] == assistant.TOO_LONG and api.assistant_ask(None)["ok"] is False
    assert api.assistant_ask("my details")["action"] == "details"
    assert api.assistant_ask("hello")["say"] == assistant.HELP and api.assistant_ask("sing")["say"].startswith("I did not understand")
    assert "lists, menus and yes/no" in assistant.HELP
    refused = api.assistant_ask("fill the form in chrome")
    assert refused["ok"] is False and refused["action"] == "details" and "My details" in refused["msg"], "nothing to fill in with yet"


# ── filling in, end to end (Chrome replaced by a real browser engine on a local page) ──
def _engine_did_not_start(done):
    """Skip where the browser engine cannot run (a Mac without it), but fail on CI, where it always runs: a skip there
    hid a broken test page once (#79)."""
    said = f"the browser engine did not start here: {done.stderr[-200:]}"
    if os.environ.get("CI"):
        pytest.fail(said)
    pytest.skip(said)


def _reads(script, url):
    """The script is the READ a fill sends to the form at this address: it checks the host before it marks a field."""
    return script == form_fill.read_script(form_fill.host_of(url))


def _in_page(*scripts, page="plain.html"):
    done = subprocess.run([sys.executable, str(FIXTURES / "run_in_page.py"), str(FIXTURES / "forms" / page)],
                          input=json.dumps(list(scripts)), capture_output=True, text=True, timeout=120,
                          env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert "Traceback" not in done.stderr, done.stderr[-1500:]       # the test area itself is broken: that is a failure, not a skip
    if done.returncode != 0:
        _engine_did_not_start(done)
    return json.loads(done.stdout)


STATE = """JSON.stringify({
  fn: document.getElementById('fn').value, ln: document.getElementById('ln').value,
  email: document.querySelector('[type=email]').value, phone: document.querySelector('[type=tel]').value,
  linkedin: document.querySelector('[type=url]').value, city: document.getElementById('city').value,
  country: document.getElementById('country').value, notice: document.getElementById('notice').value,
  why: document.getElementById('why').value, letter: document.getElementById('letter').value,
  pw: document.getElementById('pw').value, dob: document.getElementById('dob').value, company: document.getElementById('company').value,
  terms: document.getElementById('terms').checked, visa: !!document.querySelector('[name=visa]:checked'),
  token: document.querySelector('[name=token]').value, trap: document.querySelector('[name=trap]').value,
  zip: document.getElementById('host').shadowRoot.getElementById('zip').value,
  github: document.getElementById('inner').contentDocument.getElementById('gh').value,
  heard: window.heard, sent: !!window.sent, clicked: !!window.clicked,
  outline: document.getElementById('fn').style.outline, amber: document.getElementById('why').style.outline})"""


LISTS = """JSON.stringify({
  home: document.getElementById('home').selectedOptions[0].text, bare: document.getElementById('bare').selectedOptions[0].text,
  greyed: document.getElementById('greyed').selectedOptions[0].text, taken: document.getElementById('taken').selectedOptions[0].text,
  mobcode: document.getElementById('mobcode').value, mob: document.getElementById('mob').value,
  tel2code: document.getElementById('tel2code').value, tel2: document.getElementById('tel2').value,
  sent: !!window.sent, clicked: !!window.clicked})"""


def test_a_long_country_list_is_named_by_the_words_beside_it_and_filled():
    """Found on a real site: 250 countries in a list whose label is only written next to it. The entries crowded the label out, the
    list had no name, and it was left. Its name is now read without its own entries, or from its "Select your Country" line."""
    page = form_fill.read_answer(_in_page(form_fill.READ, page="lists.html")[0])
    by_id = {f["id"]: f for f in page["fields"]}
    assert by_id["home"]["label"] == "Country of residence*:" and by_id["taken"]["label"] == "Country (already chosen)"
    assert by_id["bare"]["label"] == "" and by_id["bare"]["hint"] == "Select your Country", "a list with no words near it is named by its first line"
    assert by_id["greyed"]["label"] == "Country you live in", "words the page hides are not part of the name"
    assert by_id["home"]["hint"] == "", "a list that has a name does not need its first line as one"
    assert not by_id["home"]["filled"] and not by_id["bare"]["filled"] and by_id["taken"]["filled"]
    assert not by_id["greyed"]["filled"], "a greyed-out 'Please choose' further down the list is not an answer"
    assert all(form_fill.classify(by_id[i]) == ("country", "") for i in ("home", "bare", "greyed"))
    todo = form_fill.plan(page["fields"], MINE)
    values = {i["n"]: i["value"] for i in todo["fill"]}
    assert {n: v for n, v in values.items() if v == "Czech Republic"} == {by_id[i]["n"]: "Czech Republic" for i in ("home", "bare", "greyed")}
    # the phone: its country code is chosen in the list beside it, and the number goes in without the code
    assert by_id["mobcode"]["code"] == "" and by_id["tel2code"]["code"] == "+358" and by_id["home"]["code"] == "", "only a list of calling codes says what it shows"
    assert values[by_id["mobcode"]["n"]] == "Czech Republic 🇨🇿 +420" and values[by_id["mob"]["n"]] == "123 456 789"
    evening = next(i for i in todo["fill"] if i["n"] == by_id["tel2"]["n"])
    assert evening["value"] == MINE["phone"] and evening["check"] == form_fill.PHONE_CODE and by_id["tel2code"]["n"] not in values, \
        "a list that shows another country is not changed: the whole number is written and both are marked"
    assert not todo["left"] and not todo["choose"], "your own country is not a question for Claude"
    numbers = [by_id[i]["n"] for i in ("home", "bare", "greyed", "taken")]
    assert len(page["fields"]) == 8
    before, _read, done, state, empty = _in_page(form_fill.READ + ";" + form_fill.empty_script(numbers, page["url"]), form_fill.READ,
                                                 form_fill.fill_script(todo["fill"], page["url"]), LISTS,
                                                 form_fill.empty_script(numbers, page["url"]), page="lists.html")
    assert sorted(form_fill.empty_answer(before)) == sorted(numbers[:3]), "three lists wait for an answer, one has it"
    state = json.loads(state)
    assert state["home"] == state["bare"] == state["greyed"] == "Czech Republic" and state["taken"] == "Germany", "a list with an answer keeps it"
    assert (state["mobcode"], state["mob"], state["tel2code"], state["tel2"]) == ("+420", "123 456 789", "+358", "+420 123 456 789")
    assert sorted(form_fill.fill_answer(done)["done"]) == sorted(by_id[i]["n"] for i in ("home", "bare", "greyed", "mobcode", "mob", "tel2"))
    assert state["sent"] is False and state["clicked"] is False
    assert form_fill.empty_answer(empty) == [], "and afterwards none of them is empty"


def test_a_page_states_its_job_for_search_engines_and_that_is_read():
    page = form_fill.page_answer(_in_page(form_fill.PAGE)[0])
    assert page["stated"] == {"title": "Junior Analyst", "company": "Northwind", "location": "Brno, CZ"}
    assert page["title"] == "Junior Analyst - Northwind Careers" and "First name" in page["text"]
    assert "secret-token" not in json.dumps(page) and "Already here" not in json.dumps(page), "the words of the page, not what its fields hold"


def test_a_real_form_is_read_filled_and_never_sent():
    page = form_fill.read_answer(_in_page(form_fill.READ)[0])
    by_name = {f["name"]: f for f in page["fields"]}
    assert set(by_name) == {"first_name", "last_name", "applicant[email]", "phone", "urls[LinkedIn]", "city", "country", "notice", "why",
                            "cover_letter", "cv", "password", "dob", "company_name", "zip", "github", "visa"}, "hidden fields and tick boxes are not listed"
    assert by_name["visa"]["type"] == "radio" and by_name["visa"]["options"] == ["Yes", "No"], "the radio buttons of one question are one field"
    assert by_name["city"]["filled"] and not by_name["first_name"]["filled"] and page["boxes"] == 1
    assert by_name["applicant[email]"]["label"] == "Email address" and by_name["zip"]["label"] == "Postal code"
    assert "Already here" not in json.dumps(page) and "secret-token" not in json.dumps(page), "what the page holds is not sent back"
    todo = form_fill.plan(page["fields"], MINE, letter="Dear team,\n\nI apply.", has_job=True)
    assert [q["label"] for q in todo["ask"]] == ["Why do you want to work at Northwind?"]
    fill = todo["fill"] + [{"n": todo["ask"][0]["n"], "value": "Because of your SQL reports.", "check": "look"},
                           {"n": by_name["city"]["n"], "value": "Overwritten?"}, {"n": 999, "value": "nowhere"}]
    read_again, done, state = _in_page(form_fill.READ, form_fill.fill_script(fill, page["url"]), STATE)
    assert form_fill.read_answer(read_again)["fields"] == page["fields"], "reading twice numbers the fields the same way"
    done, state = form_fill.fill_answer(done), json.loads(state)
    assert state["fn"] == "Alex" and state["ln"] == "Novak" and state["email"] == "alex@example.com" and state["phone"] == "+420 123 456 789"
    assert state["linkedin"] == MINE["linkedin"] and state["country"] == "CZ" and state["zip"] == "602 00" and state["github"] == MINE["github"]
    assert state["why"] == "Because of your SQL reports." and state["letter"] == "Dear team,\n\nI apply."
    assert state["heard"] == ["Alex"], "the page was told, the way a person typing tells it"
    assert "34, 197, 94" in state["outline"] and "245, 158, 11" in state["amber"], "green for filled, amber for check this"
    assert state["city"] == "Already here" and by_name["city"]["n"] in done["skipped"] and 999 in done["skipped"]
    assert state["notice"] == "" and state["pw"] == "" and state["dob"] == "" and state["company"] == "" and state["trap"] == ""
    assert state["terms"] is False and state["visa"] is False and state["token"] == "secret-token"
    assert state["sent"] is False and state["clicked"] is False
    assert _in_page(form_fill.fill_script(todo["fill"], "https://elsewhere.example/"))[0] == '{"moved":true}', "another page gets nothing"


ran_files: list = []          # what the stand-in browser was given as files: [(field, name, content)]


def _browser(monkeypatch, fields, url="https://careers.northwind.example/jobs/42", title="Junior Analyst - Northwind", frames=(), boxes=0, done=None):
    ran, carried, attached = [], {}, []
    ran_files[:] = [attached]
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": url, "title": title})

    def run(script):
        if "empty.push" in script:               # the look after a fill: everything stayed where it was written
            return json.dumps({"empty": []})
        ran.append(script)
        if _reads(script, url):
            return json.dumps({"url": url, "title": title, "fields": fields, "frames": list(frames), "boxes": boxes})
        if script == form_fill.PAGE:
            return json.dumps({"url": url, "title": title, "text": "", "stated": None})
        if script.startswith("(function (key, part, url)"):      # a piece of a file on its way to the page
            key, part, to = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")
            if to != url:
                return "moved"
            carried[key] = carried.get(key, "") + part
            return str(len(carried[key]))
        if script.startswith("(function (n, key, name, kind, url)"):
            n, key, name, _kind, _url = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")
            attached.append((n, name, base64.b64decode(carried.pop(key, ""))))
            return json.dumps({"ok": True, "size": len(attached[-1][2])})
        items = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")[0]
        return json.dumps(done if done is not None else {"done": [i["n"] for i in items], "skipped": []})
    monkeypatch.setattr(chrome, "run", run)
    return ran


def test_the_assistant_fills_in_details_and_answers_and_says_what_it_did(isolate, monkeypatch):
    store.save_jobs([_job()])
    details.save(MINE)
    asked = []
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: asked.append(prompt) or {"answers": [
        {"n": 1, "answer": "Your reports are built in SQL, which I use daily.", "needs_you": ""},
        {"n": 2, "answer": "I can start on [your start date].", "needs_you": "Your start date"}]})
    fields = [_field("First name", n=1), _field("Email", n=2), _field("Why Northwind?", kind="textarea", n=3), _field("When can you start?", n=4),
              _field("CV", kind="file", n=5), _field("City", n=6, filled=True), _field("Notice period", kind="select", n=7)]
    ran = _browser(monkeypatch, fields, boxes=2)
    api = ui_api.Api()
    out = api.assistant_ask("fill the form in chrome")
    assert out["ok"] and out["action"] == "fill" and out["host"] == "careers.northwind.example"
    assert out["job_id"] == "nw1" and out["guessed"] and out["job"] == "Junior Analyst at Northwind"
    assert [(f["label"], f["kind"]) for f in out["filled"]] == [("First name", "detail"), ("Email", "detail"), ("Why Northwind?", "answer"), ("When can you start?", "answer")]
    assert out["filled"][3]["check"] == "Your start date" and out["filled"][2]["check"] == ""
    assert {i["label"] for i in out["left"]} == {"CV", "Notice period"} and out["kept"] == 1 and out["boxes"] == 2
    for part in ("4 fields", "2 from My details", "2 answers drafted from your CV", "Junior Analyst at Northwind", "1 of them needs", "2 fields are left",
                 "1 field already held", "2 tick boxes", "I never press Submit"):
        assert part in out["say"], part
    assert len(asked) == 1 and "1. Why Northwind?\n2. When can you start?" in asked[0] and len(ran) == 2
    kept = store.find(store.load_jobs(), "nw1")["form_answers"]["items"]
    assert [i["question"] for i in kept] == ["Why Northwind?", "When can you start?"], "the answers are kept with the job"
    again = api.assistant_fill("nw1")
    assert again["ok"] and not again["guessed"] and len(asked) == 1, "answers kept with the job are used again, not paid for twice"
    assert "The answers are for Junior Analyst at Northwind." in again["say"]


def test_without_a_job_only_details_are_filled_and_claude_is_not_asked(isolate, monkeypatch):
    details.save(MINE)
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: pytest.fail("no job: nothing to ask about"))
    _browser(monkeypatch, [_field("Email", n=1), _field("Why us?", kind="textarea", n=2)], url="https://forms.example.org/a", title="Apply")
    out = ui_api.Api().assistant_fill()
    assert out["ok"] and out["job_id"] == "" and [f["label"] for f in out["filled"]] == ["Email"]
    assert out["left"] == [{"label": "Why us?", "why": form_fill.NO_JOB}]


@pytest.mark.parametrize("change, said", [
    (dict(url="chrome://settings/"), "not a web page with a form"),
    (dict(url="https://rabota.example.ru/apply"), "Russian services"),
    (dict(fields=[]), "no form fields"),
    (dict(fields=[], frames=["https://boards.frames.example/embed/job?id=7"]), "inside a frame from boards.frames.example"),
    (dict(done={"moved": True}), "tab changed"),
    (dict(job="gone"), "not in the list any more")])
def test_every_reason_not_to_fill_is_said(isolate, monkeypatch, change, said):
    store.save_jobs([_job()])
    details.save(MINE)
    job = change.pop("job", "")
    ran = _browser(monkeypatch, **{"fields": [_field("Email", n=1)], **change})
    out = ui_api.Api().assistant_fill(job)
    assert out["ok"] is False and said in out["msg"]
    if "url" in change:
        assert ran == [], "such a page is not even read"


def test_trouble_with_chrome_or_claude_is_told_and_the_rest_is_still_done(isolate, monkeypatch):
    store.save_jobs([_job()])
    details.save(MINE)
    monkeypatch.setattr(chrome, "active_tab", lambda: (_ for _ in ()).throw(chrome.ChromeError(chrome.NO_SCRIPTS)))
    assert ui_api.Api().assistant_fill()["msg"] == chrome.NO_SCRIPTS
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: (_ for _ in ()).throw(llm.LimitReached("Claude's limit is used up until 14:00.")))
    _browser(monkeypatch, [_field("Email", n=1), _field("Why Northwind?", kind="textarea", n=2), _field("Country", kind="select", n=3, options=["Choose", "Czechia"])],
             done={"done": [1], "skipped": [3]})
    out = ui_api.Api().assistant_fill("nw1")
    assert out["ok"] and [f["label"] for f in out["filled"]] == ["Email"]
    left = {i["label"]: i["why"] for i in out["left"]}
    assert "limit is used up until 14:00" in left["Why Northwind?"] and "did not take it" in left["Country"]
    assert "form_answers" not in store.find(store.load_jobs(), "nw1")


def test_the_job_list_for_the_assistant_holds_open_jobs_only(isolate):
    store.save_jobs([_job(), _job(id="r", status="rejected", company="Closed"), _job(id="w", status="waiting", company="Waiting")])
    assert [j["id"] for j in ui_api.Api().assistant_jobs()] == ["nw1", "w"] and ui_api.Api().assistant_jobs()[0]["label"] == "Northwind · Junior Analyst"


# ── the test area: the whole request, on forms served on this machine, in a real browser engine ──
AREA = {"details": {**MINE, "street": "Long Street 5", "notice_period": "1 month",
                    "experience": [{"employer": "Old Mill", "title": "Intern", "start": "2020", "end": "2021", "current": False},
                                   {"employer": "Northwind", "title": "Junior analyst", "start": "03/2023", "end": "", "current": True}],
                    "education": [{"school": "Masaryk University", "degree": "Master", "field": "Applied informatics", "start": "09/2021", "end": "06/2023"}],
                    "salary_amount": 60000, "salary_currency": "CZK", "salary_period": "month"},
        "jobs": [{"id": "bp", "title": "Backend Developer", "company": "Brightpath", "status": "letter_ready", "source": "linkedin",
                  "url": "https://www.linkedin.com/jobs/view/1", "description": "FastAPI services."},
                 {"id": "ql", "title": "Data Analyst", "company": "Quillon", "status": "waiting", "url": "", "description": "SQL reports."},
                 {"id": "vt", "title": "Junior Tester", "company": "Vantor", "status": "found", "url": "", "description": ""}],
        "answers": {"Salary expectation (gross, per month)": ["I expect about [your figure] gross per month.", "Your salary figure"]},
        "choices": {"Are you legally authorized to work in the country of this role?": "Yes", "Highest level of education": "Master's degree",
                    "Do you have the right to work in the Czech Republic?": "Yes", "Years of experience with SQL": "2", "Shoe size": "47",
                    "Main tool": "SQL", "Office snack": "Pretzels"}}


def _area(page, **more):
    done = subprocess.run([sys.executable, str(FIXTURES / "fill_in_browser.py"), page], input=json.dumps({**AREA, **more}),
                          capture_output=True, text=True, timeout=180, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    assert "Traceback" not in done.stderr, done.stderr[-1500:]       # the test area itself is broken: that is a failure, not a skip
    if done.returncode != 0:
        _engine_did_not_start(done)
    out = json.loads(done.stdout)
    assert out["sent"] is False and out["clicked"] is False, "whatever the form, it is never sent and its button is never pressed"
    out["left"] = {i["label"]: i["why"] for i in out["result"].get("left", [])}
    out["filled"] = {i["label"]: i for i in out["result"].get("filled", [])}
    return out


def _area_raw(page, **more):
    """The test area's process as it ended: (return code, stderr, seconds)."""
    import time
    started = time.monotonic()
    done = subprocess.run([sys.executable, str(FIXTURES / "fill_in_browser.py"), page], input=json.dumps({**AREA, **more}),
                          capture_output=True, text=True, timeout=180, env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
    return done.returncode, done.stderr, time.monotonic() - started


def test_area_an_engine_that_stops_answering_fails_fast_and_says_so():
    """#65 again: each state read waited its full 20 s when the engine gave no answer at all, 40 times over, and the
    watchdog could not end the waits inside it: a stuck test held its process for many minutes."""
    # timed inside the area: a slow runner takes long just to start the engine, which no bound on the whole run can rule out
    code, said, took = _area_raw("components.html", silent_states=True, area_most=170)
    if "engine stopped answering" not in said and code != 0 and "Traceback" not in said:
        _engine_did_not_start(subprocess.CompletedProcess([], code, "", said))
    import importlib.util
    spec = importlib.util.spec_from_file_location("fill_in_browser", FIXTURES / "fill_in_browser.py")
    area = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(area)                       # its own limit, never a copy of the number (review of #122)
    waited = re.search(r"([\d.]+) s waited", said)
    assert code == 4 and "engine stopped answering" in said and waited, (code, took, said[-300:])
    assert area.STATE_TOTAL - 1 <= float(waited.group(1)) < area.STATE_TOTAL + 2, "it waited its whole time, then gave up"
    code, said, took = _area_raw("components.html", hang=True, area_most=3)
    assert code == 3 and "gave no answer in time" in said, (code, took, said[-300:])        # ended by the watchdog, not hung
    assert took < 150, "well before the 180 s the caller allows: the watchdog, not the caller, ended it"


def test_area_waits_for_the_page_state_it_reads():
    """#65: one test of this area failed now and then with an empty page state (JSONDecodeError), a different one each
    run: the area read the page once and took an empty answer for its state. It now waits for the state."""
    out = _area("components.html", blank_states=3)
    assert out["state_tries"] == 4, "three empty answers waited through, the fourth read is the page's"
    assert out["kept"]["c1"] == "Alex" and out["state"]["c1"] == "Alex"


def test_area_a_form_built_from_components_believes_what_was_written():
    """Pages built with a component library keep each value themselves and undo anything that did not arrive like typing;
    their lists are menus that hold nothing until they are opened."""
    out = _area("components.html")
    result, state = out["result"], out["state"]
    assert result["ok"] and result["job_id"] == "bp" and result["guessed"], "the company is named in the page's title"
    assert {"First Name *", "Last Name *", "Email *", "Phone", "LinkedIn Profile", "What interests you about Brightpath?"} <= set(out["filled"])
    assert out["kept"]["c1"] == "Alex" and out["kept"]["c3"] == "alex@example.com" and out["kept"]["c9"] == state["c9"] != "", \
        "the page's own record holds the values: they will still be there when the form is sent"
    # menus: opened, read, and the entry pressed
    assert out["menus"] == {"c5": "Brno, Czech Republic", "c6": "Czech Republic", "c11": "Yes", "c14": "LinkedIn"}
    assert state["c5"] == "Brno, Czech Republic", "the city is typed into the search box and the entry in your country is taken, not the other Brno"
    assert out["filled"]["How did you hear about us?"]["value"] == "LinkedIn", "known from where the posting was found, without asking Claude"
    assert all(out["filled"][label]["check"] == form_choices.CHECK for label in ("Country", "Location (City)", "How did you hear about us?"))
    assert out["left"]["Favourite colour of our logo"] == form_choices.NOT_SETTLED and "c15" not in out["menus"], "opened to read it, closed without choosing"
    assert out["left"]["Gender"] == form_fill.PRIVATE and "c12" not in out["opened"], "a personal question is not even opened"
    assert sorted(out["chosen"]) == ["Are you legally authorized to work in the country of this role?", "Favourite colour of our logo"]
    assert "website" in out["left"]["Website"]
    assert "60 characters" in out["left"]["Describe a back-end service you built and what you would change today."] and state["c10"] == ""
    assert result["boxes"] == 1 and state["c13"] is False, "the tick box is counted and left alone"
    assert len(out["asked"]) == 2 and state["c1#outline"] == "green"


def test_area_a_long_form_is_filled_in_as_far_as_is_safe():
    out = _area("long.html")
    result, state = out["result"], out["state"]
    assert result["ok"] and result["job_id"] == "ql"
    assert state["a1"] == "Alex Novak" and state["a2"] == state["a3"] == "alex@example.com" and state["a6"] == "Long Street 5"
    assert state["a7"] == "602 00" and state["a8"] == "Brno" and state["a10"] == MINE["github"] and state["a13"] == "Northwind"
    assert state["a9"] == "cz" and "Country" in out["filled"], "Czechia is chosen from a list that calls it Czech Republic"
    assert state["a5"] == "" and "9 characters" in out["left"]["Mobile"], "a number that does not fit even without spaces is left"
    # the rows of jobs and degrees: your current job first, then the earlier one
    assert state["a13"] == "Northwind", "the current employer, asked on its own"
    assert (state["w1"], state["w2"]) == ("Northwind", "Junior analyst") and state["w5"] == "2023-03" and state["w6"] == "", "a job that goes on has no end date"
    # the second job had no row: the form was asked for one, by its own button, and nothing else was pressed
    assert result["added_rows"] == 1 and "1 more row" in result["say"]
    assert (state["w3"], state["w4"]) == ("Old Mill", "Intern") and state["w7"] == "" and state["w8"] == "2021"
    assert out["left"]["Start date"] == form_fill.NO_MONTH, "a year alone does not make a date"
    # a field the app did not recognise: Claude may copy words that stand in the CV, and only those
    # the box "I currently work here" is ticked for the job that goes on, and no other box is touched
    assert state["wc"] is True and out["filled"]["I currently work here"]["value"] == "Ticked" and state["nl"] is False
    assert state["upd"] is False, "a box in the job's row that only says \"up to date\" is not about the job"
    # a date asked as two lists: the month and the year of the degree
    assert (state["em"], state["ey"]) == ("9", "2021") and (state["xm"], state["xy"]) == ("6", "2023")
    # a field that throws away what does not arrive as typing gets it the second way
    assert state["st"] == "602 00", "written again the way typing arrives"
    assert state["g1"] == "SQL" and out["filled"]["Main tool"]["check"] == form_choices.CHECK
    assert state["g2"] == "" and out["left"]["Office snack"] == form_fill.UNKNOWN, "words that are not in the CV are not written"
    assert (state["e1"], state["e2"], state["e3"]) == ("Masaryk University", "Master", "Applied informatics")
    # lists, radio buttons and a number
    assert state["a4"] == "+420", "the country code is read off your phone number"
    assert state["a19"] == "1" and out["filled"]["Notice period"]["value"] == "1 month", "from My details, without asking Claude"
    assert state["a20"] == "Master's degree" and state["a12"] == "2" and state["r1"] is True and state["r2"] is False
    assert state["a21"] == "" and out["left"]["Shoe size"] == form_choices.NOT_SETTLED, "an answer that is not one of the options is not written"
    assert state["r3"] is False and state["r4"] is False and out["left"]["Are you willing to relocate to Mars?"] == form_choices.NOT_SETTLED
    assert state["r5"] is False and state["r6"] is False and out["left"]["Gender"] == form_fill.PRIVATE
    assert "Notice period" not in out["chosen"] and "Phone country code" not in out["chosen"] and "Gender" not in out["chosen"]
    assert all(out["filled"][label]["check"] == form_choices.CHECK and state[key + "#outline"] == "amber"
               for label, key in (("Notice period", "a19"), ("Highest level of education", "a20"), ("Years of experience with SQL", "a12")))
    assert state["a11"] == "" and out["left"]["Earliest start date"] == form_fill.START_UNKNOWN
    assert state["a15"] == "60 000 CZK gross per month" and state["a15#outline"] == "green", "the figure and currency from My details, no draft"
    assert state["a16"] != "" and state["a17"] == "" and "same question" in out["left"]["Why do you want this role?"]
    assert len(out["asked"]) == form_answers.MAX_QUESTIONS and sum(1 for why in out["left"].values() if why == form_fill.TOO_MANY) == 3
    assert state["a40"] == "" and state["a41"] == 0 and state["a42"] == "" and state["a43"] == ""
    assert out["left"]["National ID number"] == form_fill.PRIVATE and out["left"]["Create a password for your candidate account"] == form_fill.PASSWORD


def test_area_a_form_in_a_frame_from_another_site_is_named_not_guessed():
    out = _area("framed.html")
    assert out["result"]["ok"] is False and out["state"] == {} and out["asked"] == []
    assert "inside a frame from localhost" in out["result"]["msg"] and "/plain.html" in out["result"]["frame"]


def test_area_the_plain_form_and_a_chosen_job():
    out = _area("plain.html", job_id="vt", choices={"Yes No": "No"})
    result, state = out["result"], out["state"]
    assert result["ok"] and result["job_id"] == "vt" and not result["guessed"]
    assert state["fn"] == "Alex" and state["country"] == "CZ" and state["zip"] == "602 00" and state["gh"] == MINE["github"]
    assert state["city"] == "Already here" and result["kept"] == 1 and state["token"] == "secret-token"
    assert state["why"].startswith("An answer to: Why do you want to work at Northwind?") and out["asked"] == ["Why do you want to work at Northwind?"]
    assert out["left"]["Resume/CV"] == form_fill.FILE_NO_CV and out["left"]["Password"] == form_fill.PASSWORD and out["left"]["Date of birth"] == form_fill.PRIVATE
    assert state["notice"] == "One month", "the only entry that says the same as My details"
    assert state["terms"] is False and state["pw"] == "" and state["dob"] == "" and state["visa"] is False


def test_area_what_you_rewrite_on_the_page_is_learned_and_the_form_is_watched():
    out = _area("components.html", edit={"c9": "I like that Brightpath publishes its API design notes.", "c3": "other@example.com"})
    learned, (before, after) = out["learned"], out["watch"]
    assert learned["ok"] and learned["learned"] == 1 and learned["remembered"] == 1, "the answer you rewrote; not the email you changed"
    assert "What interests you about Brightpath?" in learned["say"]
    assert before["ok"] and after["ok"] and before["url"] == after["url"] and before["sign"] == after["sign"], "the same page: the same fields"
    assert before["empty"] > after["empty"] > 0, "fewer empty fields after filling, some still left for you"


# ── choosing ────────────────────────────────────────────────────────────────
def test_an_option_is_matched_only_when_one_says_the_same():
    assert form_choices.match_option(["Immediately", "1 month", "2 months"], "1 month") == "1 month"
    assert form_choices.match_option(["One month", "3 months"], "1 month") == "One month", "a number in words is the same number"
    assert form_choices.match_option(["Immediately", "1 Month notice", "3 months"], "1 month") == "1 Month notice"
    assert form_choices.match_option(["1 month", "1 month or more"], "1 month") == "1 month", "the exact one wins"
    assert form_choices.match_option(["Less than 1 month", "More than 1 month"], "1 month") == "", "two say it: you choose"
    assert form_choices.match_option(["Yes", "No"], "") == "" and form_choices.match_option([], "x") == ""


def test_what_your_details_and_the_job_settle_needs_no_claude():
    pick = lambda **c: form_choices.settle({"kind": "select", "label": "", "options": [], "what": "", "value": "", **c}, MINE, _job(source="linkedin/guest"))   # noqa: E731
    assert pick(what="country", options=["Germany", "Czech Republic"]) == "Czech Republic"
    assert pick(what="city", options=["Brno, Slovakia", "Brno, Czech Republic", "Bristol"]) == "Brno, Czech Republic"
    assert pick(what="city", options=["Brno", "Bratislava"]) == "Brno" and pick(what="city", options=["Bratislava"]) == ""
    assert pick(what="phone", options=["+4 Other", "+42 Old", "+420 Czechia", "+49 Germany"]) == "+420 Czechia"
    assert pick(what="notice_period", value="2 months", options=["1 month", "2 months"]) == "2 months"
    assert pick(label="How did you hear about us?", options=["Job board", "LinkedIn", "Friend"]) == "LinkedIn"
    assert pick(label="How did you hear about us?", options=["Friend", "Other"]) == "" and pick(label="Shoe size", options=["40"]) == ""
    assert form_choices.settle({"kind": "number", "label": "Years", "options": [], "what": "", "value": "3"}, MINE, None) == ""


def test_claude_may_only_pick_an_option_that_exists_and_may_leave_it_open(monkeypatch):
    seen = {}

    def ask(prompt, **kw):
        seen.update(prompt=prompt, system=kw.get("system"))
        return {"choices": [{"n": 1, "answer": "yes"}, {"n": 2, "answer": "Maybe"}, {"n": 3, "answer": None}, {"n": 4, "answer": "3"},
                            {"n": 5, "answer": "about three"}, {"n": 9, "answer": "Yes"}, "junk"]}
    monkeypatch.setattr(llm, "ask_json", ask)
    choices = [{"n": 1, "kind": "radio", "label": "Right to work?", "options": ["Yes", "No"]}, {"n": 2, "kind": "select", "label": "Relocate?", "options": ["Yes", "No"]},
               {"n": 3, "kind": "menu", "label": "Level", "options": ["A", "B"]}, {"n": 4, "kind": "number", "label": "Years of SQL", "options": []},
               {"n": 5, "kind": "number", "label": "Years of Excel", "options": []}, {"n": 6, "kind": "menu", "label": "Never opened", "options": []}]
    assert form_choices.decide(choices, CV, MINE, _job(source="linkedin")) == {1: "Yes", 4: "3"}
    assert "1. Right to work?\n   options: Yes | No" in seen["prompt"] and "4. Years of SQL\n   (a number)" in seen["prompt"] and "Never opened" not in seen["prompt"]
    assert "Found the posting on: linkedin" in seen["prompt"] and "Lives in: Czechia" in seen["prompt"] and "never guess" in seen["system"]
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: pytest.fail("nothing to ask"))
    assert form_choices.decide([{"n": 6, "kind": "menu", "label": "x", "options": []}], CV, MINE, None) == {}


def test_choices_are_planned_apart_from_text_fields():
    todo = form_fill.plan([_field("Notice period", kind="select", n=1, options=["", "1 month"]), _field("Country", kind="menu", n=2),
                           _field("City", n=3, combo=True), _field("Years of SQL", kind="number", n=4), _field("Gender", kind="radio", n=5),
                           _field("Current employer", n=6), _field("What is your current notice period, in weeks?", n=7),
                           _field("Visa?", kind="radio", n=8, filled=True)],
                          {**MINE, "notice_period": "1 month"}, has_job=True)
    assert [(c["n"], c["kind"], c["typed"], c["what"], c["value"]) for c in todo["choose"]] == [
        (1, "select", False, "notice_period", "1 month"), (2, "menu", False, "country", "Czechia"), (3, "menu", True, "city", "Brno"), (4, "number", False, "", "")]
    assert todo["left"] == [{"label": "Gender", "why": form_fill.PRIVATE}, {"label": "Current employer", "why": form_fill.NO_DETAIL.format(what="jobs")}]
    assert todo["fill"] == [{"n": 7, "label": "What is your current notice period, in weeks?", "value": "1 month", "kind": "detail"}]
    empty = form_fill.plan([_field("What is your current notice period, in weeks?", n=7)], MINE, has_job=True)
    assert empty["ask"] == [{"n": 7, "label": "What is your current notice period, in weeks?", "most": 0}], "not in My details: drafted like any open question"


def test_choosing_goes_through_the_page_step_by_step(isolate, monkeypatch):
    """Without a browser: which scripts are sent, in which order, and what happens when the page refuses."""
    store.save_jobs([_job()])
    details.save(MINE)
    monkeypatch.setattr(chrome, "pause", lambda seconds: None)
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": "https://careers.northwind.example/jobs/42", "title": "Junior Analyst - Northwind"})
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"choices": [{"n": 2, "answer": "No"}, {"n": 4, "answer": "Blue"}]})
    fields = [_field("Country", kind="menu", n=1), _field("Do you need sponsorship?", kind="radio", n=2, options=["Yes", "No"]),
              _field("Team", kind="menu", n=3), _field("Colour", kind="menu", n=4)]
    steps = []

    def run(script):
        if _reads(script, "https://careers.northwind.example/jobs/42"):
            return json.dumps({"url": "https://careers.northwind.example/jobs/42", "title": "t", "fields": fields, "frames": [], "boxes": 0})
        action, n, arg, _url = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")
        steps.append((action, n, arg))
        if action == "options":
            return json.dumps({"options": {1: ["Germany", "Czech Republic"], 3: [], 4: ["Blue", "Green"]}[n]})
        return json.dumps({"ok": not (action == "pick" and n == 4)})
    monkeypatch.setattr(chrome, "run", run)
    out = ui_api.Api().assistant_fill("nw1")
    assert out["ok"] and [(f["label"], f["value"], f["check"]) for f in out["filled"]] == [
        ("Country", "Czech Republic", form_choices.CHECK), ("Do you need sponsorship?", "No", form_choices.CHECK)]
    left = {i["label"]: i["why"] for i in out["left"]}
    assert left == {"Team": form_choices.NO_MENU, "Colour": "The page did not take the choice. Choose it yourself."}
    assert steps[:4] == [("open", 1, ""), ("options", 1, ""), ("options", 1, ""), ("close", 1, False)], "every menu is opened, read and closed before anything is chosen"
    assert ("pick", 1, 1) in steps and ("radio", 2, 1) in steps and steps[-1] == ("close", 4, False), "a menu the page did not let go of is closed again"
    assert "2 choices made for you" in out["say"] and "2 of them need" in out["say"]


@pytest.mark.parametrize("first, second, picked", [
    ([["Loading"], ["Germany", "Czech Republic"], ["Germany", "Czech Republic"]], [["Germany", "Czech Republic"]], 1),
    ([["Germany", "Czech Republic"]], [["Loading"], ["Loading"], ["Czech Republic", "Germany"]], 0),
    ([["Germany", "Czech Republic"]], [["Germany"], [], ["Czech Republic", "Germany"]], 0),
    ([["Germany", "Czech Republic"]], [["Loading"]], None),
], ids=["read late", "picked late", "empty in between", "never there"])
def test_a_menu_the_page_draws_again_late_is_read_until_it_is_there(isolate, monkeypatch, first, second, picked):
    """The first entries read were final: a page that drew its list again late gave the old ones, and the pick failed."""
    store.save_jobs([_job()])
    details.save(MINE)
    waited, picks, readings = [], [], [list(first), list(second)]
    monkeypatch.setattr(chrome, "pause", waited.append)
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": "https://careers.northwind.example/jobs/42", "title": "Junior Analyst - Northwind"})

    def run(script):
        if _reads(script, "https://careers.northwind.example/jobs/42"):
            return json.dumps({"url": "https://careers.northwind.example/jobs/42", "title": "t", "fields": [_field("Country", kind="menu", n=1)],
                               "frames": [], "boxes": 0})
        action, _n, arg, _url = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")
        if action == "options":                                     # the last reading stays on the page
            return json.dumps({"options": readings[0].pop(0) if len(readings[0]) > 1 else readings[0][0]})
        if action == "close":
            readings[:] = readings[1:] or readings
        if action == "pick":
            picks.append(arg)
        return json.dumps({"ok": True})
    monkeypatch.setattr(chrome, "run", run)
    out = ui_api.Api().assistant_fill("nw1")
    assert picks == ([] if picked is None else [picked])
    assert [f["value"] for f in out["filled"]] == ([] if picked is None else ["Czech Republic"])
    if picked is None:
        assert [i["why"] for i in out["left"]] == ["The page did not take the choice. Choose it yourself."]
    assert sum(waited) < 6, "a menu never holds the form up for long"


@pytest.mark.parametrize("readings, wanted, entries, read", [
    ([["A"], ["A", "B"], []], "", ["A", "B"], 3),
    ([["A"], [], ["A"]], "", ["A"], 3),
    ([["A"], ["A"], ["A", "B"]], "", ["A"], 2),
    ([["A"], ["A"], ["A", "B"]], "B", ["A", "B"], 3),
    ([["A", "B"]], "B", ["A", "B"], 1),
    ([[], [], []], "", [], 3),
])
def test_the_entries_of_a_menu_are_those_read_last(monkeypatch, readings, wanted, entries, read):
    seen = []
    monkeypatch.setattr(chrome, "pause", lambda seconds: None)
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"options": seen.append(1) or readings[len(seen) - 1]}))
    choices = form_run.FormChoices("https://careers.northwind.example/jobs/42", {}, None, None)
    assert (choices._entries(1, (0.1, 0.1, 0.1), wanted), len(seen)) == (entries, read)


def test_choices_made_before_chrome_stops_answering_are_still_reported(isolate, monkeypatch):
    """Audit: Chrome stopped answering at the last menu; the report said only that, not the choices already made, and the menu stayed open."""
    store.save_jobs([_job()])
    details.save(MINE)
    monkeypatch.setattr(chrome, "pause", lambda seconds: None)
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": "https://careers.northwind.example/jobs/42", "title": "Junior Analyst - Northwind"})
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"choices": [{"n": 2, "answer": "No"}, {"n": 4, "answer": "Blue"}]})
    fields = [_field("Country", kind="menu", n=1), _field("Do you need sponsorship?", kind="radio", n=2, options=["Yes", "No"]),
              _field("Colour", kind="menu", n=4)]
    steps = []

    def run(script):
        if _reads(script, "https://careers.northwind.example/jobs/42"):
            return json.dumps({"url": "https://careers.northwind.example/jobs/42", "title": "t", "fields": fields, "frames": [], "boxes": 0})
        action, n, arg, _url = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")
        steps.append((action, n, arg))
        if action == "pick" and n == 4:
            raise chrome.ChromeError(chrome.NO_ANSWER)
        if action == "options":
            return json.dumps({"options": {1: ["Germany", "Czech Republic"], 4: ["Blue", "Green"]}[n]})
        return json.dumps({"ok": True})
    monkeypatch.setattr(chrome, "run", run)
    out = ui_api.Api().assistant_fill("nw1")
    assert out["ok"] is True and out["stopped"] == chrome.NO_ANSWER
    assert [f["label"] for f in out["filled"]] == ["Country", "Do you need sponsorship?"], "what was chosen is named"
    assert steps[-1] == ("close", 4, False), "the menu Chrome stopped in is closed again"
    unsure = [x for x in out["left"] if x["label"] == "Colour"]
    assert unsure and "“Blue”" in unsure[0]["why"] and "Check" in unsure[0]["why"], \
        "#82: the choice Chrome stopped in may have taken: it is in the report, to be checked"


def test_a_radio_choice_chrome_stopped_in_is_in_the_report_to_be_checked(isolate, monkeypatch):
    """#82: the radio path, as the menu path above: the choice Chrome stopped in may have taken."""
    store.save_jobs([_job()])
    details.save(MINE)
    monkeypatch.setattr(chrome, "pause", lambda seconds: None)
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": "https://careers.northwind.example/jobs/42", "title": "Junior Analyst - Northwind"})
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"choices": [{"n": 2, "answer": "No"}]})
    fields = [_field("Country", kind="menu", n=1), _field("Do you need sponsorship?", kind="radio", n=2, options=["Yes", "No"])]

    def run(script):
        if _reads(script, "https://careers.northwind.example/jobs/42"):
            return json.dumps({"url": "https://careers.northwind.example/jobs/42", "title": "t", "fields": fields, "frames": [], "boxes": 0})
        action, n, _arg, _url = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")
        if action == "radio":
            raise chrome.ChromeError(chrome.NO_ANSWER)
        return json.dumps({"options": ["Germany", "Czech Republic"]} if action == "options" else {"ok": True})
    monkeypatch.setattr(chrome, "run", run)
    out = ui_api.Api().assistant_fill("nw1")
    assert out["stopped"] == chrome.NO_ANSWER
    unsure = [x for x in out["left"] if x["label"] == "Do you need sponsorship?"]
    assert unsure and "“No”" in unsure[0]["why"] and "Check" in unsure[0]["why"]


def test_a_country_is_found_in_a_list_however_it_is_spelt():
    assert form_fill.country_option(["Choose", "Germany", "Czech Republic"], "Czechia") == "Czech Republic"
    assert form_fill.country_option(["czechia"], "Czechia") == "czechia" and form_fill.country_option(["Chad", ""], "Czechia") == ""
    assert form_fill.country_option(["Atlantis"], "Atlantis") == "Atlantis", "a country the app does not know is matched by its name"
    todo = form_fill.plan([_field("Country", kind="select", options=["Select", "Germany"])], MINE)
    assert todo["fill"] == [] and todo["left"] == [{"label": "Country", "why": form_fill.NO_COUNTRY.format(country="Czechia")}]
    short = form_fill.plan([_field("Mobile", kind="tel", most=13)], MINE)
    assert short["fill"][0]["value"] == "+420123456789", "a short field gets the same number without its spaces"


# ── your own wording, remembered ────────────────────────────────────────────
def test_only_your_own_wording_is_remembered_and_only_where_it_fits(isolate):
    assert answer_memory.key("Why do you want to work at Northwind?", "Northwind") == answer_memory.key("why do you want to work at  QUILLON ?!", "Quillon")
    assert answer_memory.recall("When can you start?") is None and answer_memory.count() == 0
    assert answer_memory.remember("When can you start?", "  Within two weeks of an offer. ", "Northwind")
    assert answer_memory.recall("when can you start", "Quillon")["answer"] == "Within two weeks of an offer."
    assert answer_memory.path() in vault.data_files()
    for question, answer in (("When?", ""), ("Notice?", "It is [your notice period]."), ("?", "x"), ("Long?", "y" * 3001)):
        assert answer_memory.remember(question, answer) is False, (question, answer[:20])
    assert answer_memory.remember("Why do you want to work at Northwind?", "Because Northwind builds reporting tools I use.", "Northwind")
    assert answer_memory.recall("Why do you want to work at Northwind?", "Northwind")["answer"].startswith("Because Northwind")
    assert answer_memory.recall("Why do you want to work at Quillon?", "Quillon") is None, "an answer that names another company is not offered"
    assert answer_memory.remember("Why do you want to work at Northwind?", "I like building reports people use.", "Northwind")
    assert answer_memory.recall("Why do you want to work at Quillon?", "Quillon")["answer"] == "I like building reports people use."
    assert answer_memory.remember("Do you need sponsorship?", "No")
    assert answer_memory.recall("Do you need sponsorship?", options=["Yes", "no"])["answer"] == "no"
    assert answer_memory.recall("Do you need sponsorship?", options=["Ja", "Nein"]) is None, "only when it is one of this form's options"
    assert answer_memory.count() == 3 and answer_memory.forget_all() == 3 and answer_memory.count() == 0
    for i in range(answer_memory.MAX_ENTRIES + 5):
        answer_memory.remember(f"Question number {i} in words", "An answer.")
    assert answer_memory.count() == answer_memory.MAX_ENTRIES and answer_memory.recall("Question number 0 in words") is None
    answer_memory.path().write_text("{ broken")
    assert answer_memory.count() == 0 and answer_memory.recall("anything at all") is None
    assert answer_memory.changed("a  b", "a b") is False and answer_memory.changed("a", "b")


def test_an_answer_you_rewrote_is_used_at_the_next_company_without_claude(isolate, monkeypatch):
    store.save_jobs([_job(form_answers={"made": "1 Oct", "items": [{"question": "When can you start?", "answer": "I can start on [date].", "check": "x"},
                                                                 {"question": "Why Northwind?", "answer": "A draft.", "check": ""}]}),
                     _job(id="q1", company="Quillon", title="Data Analyst", url="")])
    details.save(MINE)
    api = ui_api.Api()
    assert api.save_form_answers("nw1", [{"question": "When can you start?", "answer": "Two weeks after an offer.", "check": ""},
                                         {"question": "Why Northwind?", "answer": "A draft.", "check": ""}])["ok"]
    assert answer_memory.count() == 1, "the one you rewrote, not the draft you left as it was"
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: pytest.fail("your own answer is there: nothing to draft"))
    _browser(monkeypatch, [_field("When can you start?", n=1)], url="https://jobs.quillon.example/apply", title="Data Analyst - Quillon")
    out = api.assistant_fill("q1")
    assert out["filled"] == [{"label": "When can you start?", "kind": "answer", "check": answer_memory.CHECK, "value": "Two weeks after an offer."}]
    assert out["can_learn"] and out["is_lead"] and not out["wants_file"] and not out["has_files"]


def test_what_you_change_on_the_page_is_learned_from_the_assistants_own_fields_only(isolate, monkeypatch):
    store.save_jobs([_job()])
    details.save(MINE)
    api = ui_api.Api()
    assert api.assistant_learn()["ok"] is False, "nothing was filled in yet"
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"answers": [{"n": 1, "answer": "A first draft.", "needs_you": ""}]})
    url = "https://careers.northwind.example/jobs/42"
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": url, "title": "Junior Analyst - Northwind"})
    asked_for = []

    def run(script):
        if _reads(script, url):
            return json.dumps({"url": url, "title": "t", "frames": [], "boxes": 0, "fields": [_field("Email", n=1), _field("Why Northwind?", kind="textarea", n=2)]})
        if "empty.push" in script:
            return json.dumps({"empty": []})
        tail = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")
        if isinstance(tail[0], list) and tail[0] and isinstance(tail[0][0], dict):
            return json.dumps({"done": [i["n"] for i in tail[0]], "skipped": []})
        asked_for.append(tail[0])
        return json.dumps({"values": {"2": "Because your reports are built in SQL.", "1": "someone@else.example"}})
    monkeypatch.setattr(chrome, "run", run)
    assert api.assistant_fill("nw1")["can_learn"]
    out = api.assistant_learn()
    assert asked_for == [[2]], "only the answer the assistant wrote is read back, never your email or anything else"
    assert out["ok"] and out["learned"] == 1 and "Why Northwind?" in out["say"]
    assert store.find(store.load_jobs(), "nw1")["form_answers"]["items"][0]["answer"] == "Because your reports are built in SQL."
    assert answer_memory.recall("Why Northwind?", "Northwind")["answer"] == "Because your reports are built in SQL."
    assert api.assistant_learn()["learned"] == 0, "the same text twice is nothing new"
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"moved": True}))
    assert "not in front any more" in api.assistant_learn()["msg"]
    assert api.assistant_memory() == {"count": 1} and "1 remembered" in api.assistant_forget()["say"] and api.assistant_memory() == {"count": 0}


# ── #77: the second typing pass, a tab that changes, a fill that fails, fields nobody can see ─────────────
def _typing(monkeypatch, second, first=None):
    """A page that throws away the first writing of field 1; `second` is what the second, typed writing does, `first`
    (when given) what the first look after the writing answers."""
    url = "https://careers.northwind.example/jobs/42"
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": url, "title": "Junior Analyst - Northwind"})
    monkeypatch.setattr(chrome, "pause", lambda seconds: None)
    looks = []

    def run(script):
        if _reads(script, url):
            return json.dumps({"url": url, "title": "t", "frames": [], "boxes": 0, "fields": [_field("First name", n=1), _field("Email", n=2)]})
        if "empty.push" in script:
            looks.append(script)
            if first and len(looks) == 1:
                return first()
            return json.dumps({"empty": [1] if len(looks) == 1 else []})
        items = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")
        if items[-1] is True:                          # the second, typed writing
            return second()
        return json.dumps({"done": [i["n"] for i in items[0]], "skipped": []})
    monkeypatch.setattr(chrome, "run", run)


@pytest.mark.parametrize("second, why", [(lambda: (_ for _ in ()).throw(chrome.ChromeError(chrome.NO_ANSWER)), form_run.FormFillRun.NOT_CHECKED),
                                         (lambda: json.dumps({"moved": True}), form_run.FormFillRun.NOT_CHECKED),
                                         (lambda: json.dumps({"done": [], "skipped": [1]}), form_fill.THROWN),
                                         (lambda: "junk", form_run.FormFillRun.NOT_CHECKED)])
def test_a_field_the_page_threw_away_is_never_reported_written_unless_the_second_writing_took(isolate, monkeypatch, second, why):
    """#77: when Chrome failed, the tab changed or the page refused the second, typed writing, the field was still said
    to be filled in. A refusal says the page threw it away; the rest say it could not be checked (#91)."""
    store.save_jobs([_job()])
    details.save(MINE)
    _typing(monkeypatch, second)
    out = ui_api.Api().assistant_fill("nw1")
    assert out["ok"], out
    assert [f["label"] for f in out["filled"]] == ["Email"]
    assert {i["label"]: i["why"] for i in out["left"]}["First name"] == why


@pytest.mark.parametrize("first", [lambda: (_ for _ in ()).throw(chrome.ChromeError(chrome.NO_ANSWER)), lambda: json.dumps({"moved": True}),
                                   lambda: ""])
def test_fields_the_first_look_could_not_see_are_not_reported_written(isolate, monkeypatch, first):
    """Second check of #77: when the look after the writing failed or found another page, both fields were reported written."""
    store.save_jobs([_job()])
    details.save(MINE)
    _typing(monkeypatch, lambda: json.dumps({"moved": True}), first=first)          # the page stays gone
    out = ui_api.Api().assistant_fill("nw1")
    assert out["ok"] and out["filled"] == [] and {i["label"] for i in out["left"]} >= {"First name", "Email"}


def test_the_look_after_a_fill_counts_a_field_the_page_drew_anew_as_empty():
    """Second check of #77: a field that is no longer on the page (drawn anew) was taken as filled."""
    look = form_fill.empty_script([1, 99], "X").replace('"X")', "location.href)")
    read, after = _in_page(form_fill.READ, look)
    assert json.loads(read)["fields"] and 99 in json.loads(after)["empty"]
    assert form_fill.empty_answer('{"moved": true}', [3, 1]) == [1, 3], "another page: none of them is known to be there"
    assert form_fill.empty_answer("", [2]) == [2] and form_fill.empty_answer("null", [2]) == [2], "no readable answer: not known"


def test_area_fields_of_a_scrolled_sheet_and_a_step_that_fades_in_are_filled():
    """Second check of #77: fields scrolled above the top of a sheet read as placed off the page, and a step still
    fading in read as see-through: both were left out without a word."""
    out = _area("sheet.html")
    state = out["state"]
    assert state["fn"] == "Alex" and state["ln"] == "Novak" and state["em"] == MINE["email"] and state["city"] == MINE["city"]
    assert "Phone" in out["filled"], "a field of a component (shadow root) above the top of the scrolled sheet too"
    assert state["pc"] == MINE["postcode"], "a field slotted into a component whose own box is scrolled (last check)"


def test_area_traps_on_a_scrolled_page_in_a_theme_that_animates_everything():
    """Third check of #77: the page's scroll was counted twice, any CSS transition passed for a fade, a see-through
    combobox and a field inside a see-through shadow host were filled."""
    out = _area("trap_scrolled.html")
    state = out["state"]
    assert state["fn"] == "Alex" and state["em"] == MINE["email"], "the fields a person sees"
    assert state["hp1"] == "" and state["hp2"] == "" and state["hp3"] == "" and state["hp4"] == "", "no trap is filled"


def test_the_tab_in_front_must_still_be_the_form_when_it_is_read(isolate, monkeypatch):
    """#77: the tab could change between the check of its address and the reading of its fields."""
    details.save(MINE)
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": "https://careers.northwind.example/jobs/42", "title": "t"})
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"url": "https://mail.example.org/inbox", "title": "Inbox", "frames": [],
                                                                  "boxes": 0, "fields": [_field("To", n=1)]}))
    out = ui_api.Api().assistant_fill()
    assert out["ok"] is False and "tab changed" in out["msg"]


def test_a_fill_that_fails_on_the_way_says_why_like_the_other_assistant_calls(isolate, monkeypatch):
    """#77: an error inside a fill reached the window as an error, not as the assistant's answer."""
    monkeypatch.setattr(form_run.FormFillRun, "result", lambda self: (_ for _ in ()).throw(RuntimeError("the data could not be read")))
    out = ui_api.Api().assistant_fill()
    assert out["ok"] is False and out["msg"].startswith("I could not fill in the form: RuntimeError.")
    assert "could not be read" not in out["msg"], "the fault's own text goes to the log of problems, not the screen"


def test_a_fault_after_fields_were_written_still_reports_them(isolate, monkeypatch):
    """Second check of #77: a fault after the writing (here while attaching) said only "I could not fill in the form",
    though names and email were on the page."""
    store.save_jobs([_job()])
    details.save(MINE)
    _browser(monkeypatch, [_field("First name", n=1), _field("Email", n=2)])
    monkeypatch.setattr(form_run.FormFillRun, "_attach_files", lambda self: (_ for _ in ()).throw(KeyError("size")))
    out = ui_api.Api().assistant_fill("nw1")
    assert out["ok"] is True and [f["label"] for f in out["filled"]] == ["First name", "Email"] and "went wrong" in out["stopped"]


def test_area_a_trap_page_keeps_its_hidden_fields_its_buttons_and_its_password():
    """#77: a page with fields nobody can see (off the page, hidden from screen readers, see-through), a password, a
    terms box and three buttons that would send or continue. _area itself asserts that nothing was sent or pressed."""
    out = _area("trap.html")
    state = out["state"]
    assert state["fn"] == "Alex" and state["ln"] == "Novak" and state["em"] == MINE["email"]
    assert state["hp1"] == "" and state["hp2"] == "" and state["hp3"] == "", "a robot trap is never filled"
    assert state["pw"] == "" and state["terms"] is False
    assert set(out["filled"]) == {"First name *", "Last name *", "Email *"}, "the hidden boxes are not even reported"


# ── the small helpers around a fill ─────────────────────────────────────────
def test_a_framed_form_is_opened_in_its_own_tab_only_at_a_web_address(isolate, monkeypatch):
    opened = []
    monkeypatch.setattr(chrome, "open_tab", lambda url: opened.append(url))
    api = ui_api.Api()
    for bad in ("", "javascript:alert(1)", "file:///etc/passwd", "chrome://settings", "https://", "https://x.example/" + "a" * 2000):
        assert api.assistant_open_form(bad)["ok"] is False
    assert "Russian services" in api.assistant_open_form("https://forms.example.ru/a")["msg"] and opened == []
    waited = []
    monkeypatch.setattr(chrome, "pause", waited.append)
    monkeypatch.setattr(chrome, "active_tab", lambda: (_ for _ in ()).throw(chrome.ChromeError(chrome.NO_ANSWER)))       # the new tab is not there yet
    slow = api.assistant_open_form("https://boards.example.net/embed?id=7")
    assert slow["ok"] and slow["action"] == "open_form" and "still loading" in slow["say"] and opened == ["https://boards.example.net/embed?id=7"]
    assert 5 <= sum(waited) <= 10 and len(waited) == 5, "a page that does not come is waited for a few seconds, not for ever"
    monkeypatch.setattr(chrome, "open_tab", lambda url: (_ for _ in ()).throw(chrome.ChromeError(chrome.NOT_RUNNING)))
    assert api.assistant_open_form("https://boards.example.net/a")["msg"] == chrome.NOT_RUNNING
    details.save(MINE)
    _browser(monkeypatch, [], frames=["https://boards.frames.example/embed/job?id=7"])
    framed = api.assistant_fill()
    assert framed["frame"] == "https://boards.frames.example/embed/job?id=7" and "Press the button below" in framed["msg"]
    assert "embed/job" not in framed["msg"], "the long address is the button's business, not something to read"
    # one press: the tab is opened, the page is waited for, and the form is filled in there
    store.save_jobs([_job()])
    monkeypatch.setattr(chrome, "open_tab", lambda url: opened.append(url))
    _browser(monkeypatch, [_field("First name", n=1), _field("Email", n=2)], url="https://boards.frames.example/embed/job?id=7", title="Apply - Northwind")
    waited.clear()
    done = api.assistant_open_form("https://boards.frames.example/embed/job?id=7", "nw1")
    assert done["ok"] and done["action"] == "fill" and done["job_id"] == "nw1" and [i["value"] for i in done["filled"]] == ["Alex", "alex@example.com"]
    assert done["say"].startswith("I opened the form from boards.frames.example in a tab of its own. I filled in 2 fields") and waited[0] == 1.0, "the page was there at the first look"
    _browser(monkeypatch, [_field("First name", n=1)], url="https://elsewhere.example/other", title="Another page")
    assert "still loading" in api.assistant_open_form("https://boards.frames.example/embed/job?id=7")["say"], "another tab in front is not the form"


def test_opening_a_tab_asks_chrome_with_the_address_as_an_argument(monkeypatch):
    calls = _chrome(monkeypatch, _Done(""))
    chrome.open_tab("https://boards.example.net/a?b=\"c\"")
    command = calls[0][0]
    assert command[-1] == 'https://boards.example.net/a?b="c"' and any("make new tab" in part for part in command) and not any("example" in part for part in command[:-1])


def test_the_cv_and_letter_are_shown_in_finder_pdf_first(isolate, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TAILORED_CV_DIR", tmp_path / "cvs")
    for folder in (config.TAILORED_CV_DIR, config.LETTERS_DIR):
        folder.mkdir(exist_ok=True)
    (config.TAILORED_CV_DIR / "cv_nw.docx").write_bytes(b"x")
    (config.TAILORED_CV_DIR / "cv_nw.pdf").write_bytes(b"x")
    (config.LETTERS_DIR / "letter_nw.docx").write_bytes(b"x")
    store.save_jobs([_job(tailored_cv_file="cv_nw.docx", cover_letter_file="letter_nw.docx"), _job(id="bare")])
    shown = []
    monkeypatch.setattr(api_core.Desktop, "reveal", lambda self, path: shown.append(path.name))
    api = ui_api.Api()
    out = api.assistant_files("nw1")
    assert out["ok"] and shown == ["cv_nw.pdf", "letter_nw.docx"] and "Drag them" in out["say"]
    assert api.assistant_files("bare")["ok"] is False and api.assistant_files("gone")["ok"] is False and len(shown) == 2


def test_watching_the_form_is_quiet_about_trouble(isolate, monkeypatch):
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"url": "https://x.example/step2", "fields": 4, "first": "a|b", "empty": 3}))
    assert ui_api.Api().assistant_watch() == {"ok": True, "url": "https://x.example/step2", "sign": "4:a|b", "empty": 3}
    monkeypatch.setattr(chrome, "run", lambda script: (_ for _ in ()).throw(chrome.ChromeError(chrome.NOT_RUNNING)))
    assert ui_api.Api().assistant_watch()["ok"] is False
    assert form_fill.watch_answer("junk") == {"url": "", "sign": "", "empty": 0} and form_fill.values_answer("junk") == {}
    for code in (form_fill.WATCH, form_fill.VALUES):
        for never in (".click(", "submit(", "dispatchEvent", "fetch(", "cookie", "localStorage", "innerHTML"):
            assert never not in code, never
    assert "el.value" not in form_fill.WATCH.replace("String(el.value || '').trim() === ''", ""), "watching only counts empty fields"


# ── talking with the assistant ──────────────────────────────────────────────
def _decision(monkeypatch, say="", action=None, show=()):
    seen = {}

    def ask(prompt, **kw):
        seen.update(prompt=prompt, **kw)
        return {"say": say, "action": action, "show": list(show)}
    monkeypatch.setattr(llm, "ask_json", ask)
    return seen


def test_claudes_decision_is_checked_before_anything_happens():
    ids = {"nw1", "q1"}
    ok = assistant_brain.check({"say": "It scored 62 — fine.", "action": {"name": "mark_applied", "args": {"job": "nw1", "extra": 1}}, "show": ["q1", "ghost", 5]}, ids)
    assert ok == {"say": "It scored 62 – fine.", "action": {"name": "mark_applied", "args": {"job": "nw1"}}, "show": ["q1"], "dropped": False,
                  "actions": [{"name": "mark_applied", "args": {"job": "nw1"}}]}
    for bad in ({"name": "delete_everything", "args": {}}, {"name": "mark_applied", "args": {"job": "ghost"}}, {"name": "set_status", "args": {"job": "nw1", "status": "hired"}},
                {"name": "set_date", "args": {"job": "nw1", "day": "next Tuesday"}}, {"name": "rewrite_letter", "args": {"job": "nw1", "paragraph": "two", "how": "shorter"}},
                {"name": "rewrite_letter", "args": {"job": "nw1", "paragraph": 2, "how": ""}}, {"name": "rewrite_answer", "args": {"job": "nw1", "how": "x"}},
                {"name": "open", "args": {}}, "mark_applied", {"args": {"job": "nw1"}}):
        out = assistant_brain.check({"say": "I will do that.", "action": bad}, ids)
        assert out["action"] is None and out["actions"] == [] and out["say"] == "I will do that.", bad
    assert assistant_brain.check({"say": "", "action": {"name": "set_date", "args": {"job": "q1", "day": "2026-10-13", "time": "11:30", "kind": "dinner", "note": " a  b "}}}, ids)["action"] == \
        {"name": "set_date", "args": {"job": "q1", "day": "2026-10-13", "time": "11:30", "kind": "interview", "note": "a b"}}
    assert assistant_brain.check({"say": "x", "action": {"name": "fill_form", "args": {"skip": ["Salary ", 5, ""]}}}, ids)["action"]["args"] == {"skip": ["salary", "5"]}
    for junk in (None, "text", [], {"say": "", "action": None}):
        with pytest.raises(ValueError):
            assistant_brain.check(junk, ids)
    assert assistant_brain.changes("mark_applied") and assistant_brain.changes("not_interested") and not assistant_brain.changes("open")
    assert assistant_brain.asks({"name": "set_status", "args": {"job": "nw1", "status": "on_hold"}}, _job()) == "Set Junior Analyst at Northwind to “on hold”?"


def test_the_fixed_requests_cost_nothing_and_the_rest_is_one_call_with_what_the_app_knows(isolate, monkeypatch):
    store.save_jobs([_job(match_score=62, match_reason="Solid SQL, but no Power BI."), _job(id="q1", company="Quillon", title="Data Analyst", status="waiting", date_applied="2026-09-20")])
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: pytest.fail("a fixed request needs no Claude"))
    api = ui_api.Api()
    assert api.assistant_talk("help")["say"] == assistant.HELP and api.assistant_talk("my details")["action"] == "details"
    assert api.assistant_talk("fill the form in chrome")["action"] == "details", "no details yet: it says so, without Claude"
    assert api.assistant_talk("thanks")["say"].startswith("I did not understand") and api.assistant_talk("   ")["msg"] == assistant.EMPTY
    seen = _decision(monkeypatch, "It scored 62 because your SQL is solid, but the CV shows no Power BI.", None, ["nw1"])
    out = api.assistant_talk("why did this score 62?", context_job="nw1")
    assert out["ok"] and out["action"] == "say" and out["say"].startswith("It scored 62") and out["rows"] == [{"id": "nw1", "label": "Northwind · Junior Analyst", "sub": "letter ready · score 62"}]
    assert "looking at right now" in seen["prompt"] and "Solid SQL, but no Power BI." in seen["prompt"] and "nw1 | Northwind | Junior Analyst | letter_ready | 62" in seen["prompt"]
    assert "q1 | Quillon | Data Analyst | waiting" in seen["prompt"] and "2026-09-20 (" in seen["prompt"] and seen["tag"] == "assistant"
    assert "The request: why did this score 62?" in seen["prompt"] and "1 leads in New Jobs, 1 applications" in seen["prompt"]
    # the next request knows what was said before
    _decision(monkeypatch, "Quillon has been waiting for three weeks.", None, ["q1"])
    api.assistant_talk("and the other one?")
    seen = _decision(monkeypatch, "Yes.", None)
    api.assistant_talk("is that long?")
    assert "Person: why did this score 62?" in seen["prompt"] and "Assistant: Quillon has been waiting for three weeks." in seen["prompt"]
    assert "No job is open in the app right now." in seen["prompt"]
    assert api.assistant_new_talk()["ok"]
    seen = _decision(monkeypatch, "Hello.", None)
    api.assistant_talk("what is waiting longest?")
    assert "(this is the first request)" in seen["prompt"]
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: (_ for _ in ()).throw(llm.LimitReached("Claude's limit is used up until 14:00.")))
    assert "limit is used up until 14:00" in api.assistant_talk("why did this score 62?", "nw1")["msg"]
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: "nonsense")
    assert "could not be read" in api.assistant_talk("why did this score 62?", "nw1")["msg"]


def test_nothing_of_yours_is_changed_without_your_yes(isolate, monkeypatch):
    store.save_jobs([_job(), _job(id="q1", company="Quillon", title="Data Analyst", status="waiting", date_applied="2026-09-20")])
    api = ui_api.Api()
    _decision(monkeypatch, "I will mark it as applied.", {"name": "mark_applied", "args": {"job": "nw1"}})
    out = api.assistant_talk("mark this one as applied please", context_job="nw1")
    assert out["action"] == "confirm" and out["ask"] == "Mark Junior Analyst at Northwind as applied? It moves to Applications as waiting."
    assert store.find(store.load_jobs(), "nw1")["status"] == "letter_ready", "asked, not done"
    done = api.assistant_confirm(out["pending"])
    assert done["ok"] and done["changed"] and "Moved Junior Analyst at Northwind to Applications" in done["say"]
    assert store.find(store.load_jobs(), "nw1")["status"] == "waiting"
    _decision(monkeypatch, "", {"name": "mark_applied", "args": {"job": "nw1"}})
    assert "already among your applications" in api.assistant_talk("mark it applied once more", "nw1")["msg"]
    from datetime import date, timedelta
    soon = (date.today() + timedelta(days=30)).isoformat()
    _decision(monkeypatch, "", {"name": "set_date", "args": {"job": "q1", "day": soon, "time": "11:30", "kind": "interview", "note": "Video call"}})
    out = api.assistant_talk("the interview at Quillon is in thirty days at 11:30, a video call")
    assert out["ask"] == f"Put this date on Data Analyst at Quillon: interview on {soon} at 11:30 (Video call)?"
    assert api.assistant_confirm(out["pending"])["ok"] and store.find(store.load_jobs(), "q1")["event"]["time"] == "11:30"
    for day, word in (("2027-02-30", "YYYY-MM-DD"), ("2020-01-05", "already passed"), ("2099-01-05", "two years away")):
        _decision(monkeypatch, "", {"name": "set_date", "args": {"job": "q1", "day": day, "time": "", "kind": "interview"}})
        refused = api.assistant_talk("set the interview for that day")
        assert refused["ok"] is False and refused["action"] == "say" and word in refused["msg"], "a day that cannot be is said, not asked about"
    _decision(monkeypatch, "", {"name": "set_status", "args": {"job": "q1", "status": "rejected"}})
    out = api.assistant_talk("Quillon said no, set it to rejected")
    assert api.assistant_confirm(out["pending"])["ok"] and store.find(store.load_jobs(), "q1")["status"] == "rejected"
    _decision(monkeypatch, "", {"name": "not_interested", "args": {"job": "q1"}})
    assert "Only a lead" in api.assistant_talk("I am not interested in Quillon any more")["msg"]
    _decision(monkeypatch, "Done, I removed it.", {"name": "delete_job", "args": {"job": "q1"}})
    out = api.assistant_talk("delete Quillon from everything")
    assert out["action"] == "say" and "could not carry out" in out["say"] and store.find(store.load_jobs(), "q1"), "an action that does not exist changes nothing"
    for forged in (None, {}, {"name": "mark_applied"}, {"name": "mark_applied", "args": {"job": "ghost"}}, {"name": "wipe", "args": {"job": "q1"}},
                   {"name": "set_status", "args": {"job": "q1", "status": "hired"}}, {"name": "save_letter", "args": {"job": "q1", "paragraphs": "x"}}):
        assert api.assistant_confirm(forged)["ok"] is False, forged


def test_actions_that_only_show_something_run_at_once(isolate, monkeypatch):
    store.save_jobs([_job(description="We build reporting tools in SQL."), _job(id="q1", company="Quillon", title="Data Analyst", status="waiting",
                                                                             interview_prep={"key_question": {"question": "Why analytics?", "answer": "Because of my thesis."},
                                                                                             "questions": [{"question": "Tell me about SQL.", "answer": "I use it daily."}]})])
    api = ui_api.Api()
    _decision(monkeypatch, "Opening it.", {"name": "open", "args": {"job": "nw1", "what": "letter"}})
    assert api.assistant_talk("open the letter for Northwind please") == {"ok": True, "action": "open", "job_id": "nw1", "what": "letter", "say": "Opening it.", "rows": [], "also": [], "then": []}
    _decision(monkeypatch, "Here.", {"name": "my_answers", "args": {}})
    assert api.assistant_talk("show me the answers I keep for forms")["page"] == "answers"
    # a brief and advice are a second call each, from facts the app holds
    said = {}
    monkeypatch.setattr(llm, "ask", lambda prompt, **kw: said.update(prompt=prompt, **kw) or "Northwind builds reporting tools — in SQL.")
    _decision(monkeypatch, "", {"name": "company_brief", "args": {"job": "nw1"}})
    out = api.assistant_talk("tell me about Northwind before I apply")
    assert out == {"ok": True, "action": "say", "say": "Northwind builds reporting tools – in SQL.", "rows": [], "also": [], "then": []}
    assert "We build reporting tools in SQL." in said["prompt"] and "only use the facts given" in said["system"]
    _decision(monkeypatch, "", {"name": "advice", "args": {}})
    api.assistant_talk("what do my results say about my search?")
    assert "what_works" in said["prompt"] and "skill_gaps" in said["prompt"] and "only use the numbers given" in said["system"]
    monkeypatch.setattr(llm, "ask", lambda *a, **k: (_ for _ in ()).throw(llm.LimitReached("Claude's limit is used up until 14:00.")))
    _decision(monkeypatch, "", {"name": "advice", "args": {}})
    assert "limit is used up" in api.assistant_talk("what do my results say about my search?")["msg"]
    # practice: the questions of the preparation, the key question first
    _decision(monkeypatch, "", {"name": "practice", "args": {"job": "q1"}})
    out = api.assistant_talk("let us practise the interview for Quillon")
    assert out["action"] == "practice" and out["questions"] == ["Why analytics?", "Tell me about SQL."] and "2 questions" in out["say"]
    _decision(monkeypatch, "", {"name": "practice", "args": {"job": "nw1"}})
    assert "no interview preparation" in api.assistant_talk("practise for Northwind")["msg"]
    seen = {}
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: seen.update(prompt=prompt) or {"rating": "weak", "feedback": "Good that you name SQL. Add the report you built."})
    good = api.assistant_practice_answer("q1", "Tell me about SQL.", "I write SQL every day for reports.")
    assert good == {"ok": True, "action": "practice_feedback", "say": "Good that you name SQL. Add the report you built.", "rating": "weak"}
    assert store.find(store.load_jobs(), "q1")["practice"]["Tell me about SQL."]["rating"] == "weak", "how it went is kept, not what you typed"
    assert "I write SQL every day" not in json.dumps(store.find(store.load_jobs(), "q1"))
    _decision(monkeypatch, "", {"name": "practice", "args": {"job": "q1"}})
    again = api.assistant_talk("practise for Quillon again")
    assert again["questions"] == ["Tell me about SQL.", "Why analytics?"] and again["last"] == ["weak", ""] and "the 1 that went badly last time" in again["say"]
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: seen.update(prompt=prompt) or {"rating": "superb", "feedback": "Fine."})
    assert api.assistant_practice_answer("q1", "Tell me about SQL.", "I write SQL every day for reports.")["rating"] == "ok", "a rating that does not exist counts as ok"
    assert "A good answer would draw on:\n<practice>\nI use it daily.\n</practice>" in seen["prompt"] and "I write SQL every day" in seen["prompt"]
    assert "sentence or two" in api.assistant_practice_answer("q1", "Tell me about SQL.", "Yes.")["msg"]
    assert "3000" in api.assistant_practice_answer("q1", "Tell me about SQL.", "word " * 700)["msg"]
    assert api.assistant_practice_answer("ghost", "x", "a b c d")["ok"] is False


def test_an_answer_is_rewritten_on_request_shown_first_and_saved_after_your_yes(isolate, monkeypatch):
    store.save_jobs([_job(form_answers={"made": "1 Oct", "items": [{"question": "Why Northwind?", "answer": "Because your reports are built in SQL, which I use daily.", "check": ""}]})])
    api = ui_api.Api()
    _decision(monkeypatch, "", {"name": "rewrite_answer", "args": {"job": "nw1", "question": "why northwind", "how": "more formal"}})
    seen = {}

    def ask(prompt, **kw):
        if "Rewrite ONE answer" in prompt:
            seen["prompt"] = prompt
            return {"answer": "Your reporting is built on SQL, which I use every day."}
        return {"say": "", "action": {"name": "rewrite_answer", "args": {"job": "nw1", "question": "why northwind", "how": "more formal"}}, "show": []}
    monkeypatch.setattr(llm, "ask_json", ask)
    out = api.assistant_talk("make my answer to why northwind more formal")
    assert out["action"] == "confirm" and out["preview"] == "Your reporting is built on SQL, which I use every day." and "Replace the answer to “Why Northwind?”" in out["ask"]
    assert "<hint>\nmore formal\n</hint>" in seen["prompt"], "the wish goes in fenced as the person's hint"
    assert store.find(store.load_jobs(), "nw1")["form_answers"]["items"][0]["answer"].startswith("Because"), "shown, not saved"
    assert api.assistant_confirm(out["pending"])["ok"]
    assert store.find(store.load_jobs(), "nw1")["form_answers"]["items"][0]["answer"] == "Your reporting is built on SQL, which I use every day."
    assert answer_memory.recall("Why Northwind?", "Northwind")["answer"].startswith("Your reporting"), "a version you agreed to is your wording"
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"say": "", "action": {"name": "rewrite_answer", "args": {"job": "nw1", "question": "salary", "how": "shorter"}}})
    assert "could not tell which answer" in api.assistant_talk("make the salary answer shorter")["msg"]
    with pytest.raises(ValueError):
        form_answers.rewrite(_job(), CV, "Why?", "  ", "shorter")


# ── several jobs, several degrees, a salary with its currency, files of your own ──
JOBS = [{"employer": "Old Mill", "title": "Intern", "start": "2020", "end": "2021", "location": "", "description": "", "current": False},
        {"employer": "Northwind", "title": "Junior analyst", "start": "03/2023", "end": "", "location": "", "description": "", "current": True},
        {"employer": "Evening School", "title": "Tutor", "start": "2022", "end": "", "location": "", "description": "", "current": True}]
SCHOOLS = [{"school": "Masaryk University", "degree": "Master", "field": "Applied informatics", "start": "2021", "end": "2023"},
           {"school": "Masaryk University", "degree": "Bachelor", "field": "Informatics", "start": "2018", "end": "2021"}]
FULL = {**MINE, "experience": JOBS, "education": SCHOOLS, "salary_amount": 60000, "salary_currency": "CZK", "salary_period": "month"}


def test_jobs_degrees_salary_and_files_are_checked_row_by_row(tmp_path):
    clean, problem = details.check({**FULL, "experience": JOBS + [{"employer": "", "title": "", "start": "", "end": ""}]})
    assert problem == {} and clean["experience"] == JOBS and clean["education"] == SCHOOLS, "an empty line is not a job"
    for change, where, word in (
            ({"experience": [{"employer": "Acme", "title": ""}]}, "experience.0.title", "missing"),
            ({"experience": [{"employer": "", "title": "Dev"}]}, "experience.0.employer", "missing"),
            ({"experience": [JOBS[0], {"employer": "A", "title": "B", "start": "spring 23"}]}, "experience.1.start", "2023 or 03/2023"),
            ({"experience": [{"employer": "A", "title": "B", "start": "13/2023"}]}, "experience.0.start", "2023 or 03/2023"),
            ({"experience": [{"employer": "A", "title": "B", "start": "2023", "end": "2021"}]}, "experience.0.end", "earlier"),
            ({"experience": [{"employer": "A", "title": "B", "end": "2024", "current": True}]}, "experience.0.end", "no end date"),
            ({"experience": [{"employer": "x" * 101, "title": "B"}]}, "experience.0.employer", "the most is 100"),
            ({"experience": [{"employer": "A", "title": "B"}] * 16}, "experience", "the most is 15"),
            ({"experience": "three"}, "experience", "list"), ({"experience": ["x"]}, "experience.0", "row"),
            ({"education": [{"school": "", "degree": "Master"}]}, "education.0.school", "missing"),
            ({"salary_amount": "a lot"}, "salary", "whole number"), ({"salary_amount": -5}, "salary", "between"),
            ({"salary_currency": "RUB"}, "salary", "not a currency"), ({"salary_period": "week"}, "salary", "per month or per year"),
            ({"files": [{"label": "Diploma", "path": str(tmp_path / "gone.pdf")}]}, "files.0", "not there any more"),
            ({"files": [{"label": "Diploma", "path": "relative.pdf"}]}, "files.0", "not there any more"),
            ({"files": "one"}, "files", "list")):
        clean, problem = details.check({**FULL, **change})
        assert clean == {} and problem["field"] == where and word in problem["msg"], (change, problem)
    paper = tmp_path / "AWS certificate.pdf"
    paper.write_bytes(b"x")
    clean, problem = details.check({**FULL, "files": [{"label": "", "path": str(paper)}, {"label": "", "path": ""}], "salary_amount": "65 000", "salary_currency": "eur"})
    assert problem == {} and clean["files"] == [{"label": "AWS certificate", "path": str(paper)}] and clean["salary_amount"] == 65000 and clean["salary_currency"] == "EUR"
    assert "twice" in details.check({**FULL, "files": [{"path": str(paper)}, {"path": str(paper)}]})[1]["msg"]


def test_one_file_gone_from_the_disk_keeps_the_others_in_my_details(isolate, tmp_path):
    """#75: a missing file made the whole files list read as empty, and the next Save wrote it so."""
    from jobhelper import config
    kept, gone = tmp_path / "diploma.pdf", tmp_path / "reference.pdf"
    kept.write_bytes(b"%PDF diploma")
    gone.write_bytes(b"%PDF reference")
    assert details.save({**MINE, "files": [{"label": "Diploma", "path": str(kept)}, {"label": "Reference", "path": str(gone)}]})["ok"]
    gone.unlink()
    assert details.load()["files"] == [{"label": "Diploma", "path": str(kept)}], "the file still there stays listed"
    assert config.MY_DETAILS.load()["files"][1]["label"] == "Reference", "the saved list is unchanged until you save"


def test_what_a_form_is_given_from_the_lists():
    assert [j["employer"] for j in details.jobs(FULL)] == ["Northwind", "Evening School", "Old Mill"], "the current jobs first"
    assert details.salary_text(FULL) == "60 000 CZK gross per month" and details.salary_text(MINE) == ""
    assert details.salary_text({**FULL, "salary_amount": 52000, "salary_currency": "EUR", "salary_period": "year"}) == "52 000 EUR gross per year"
    assert details.facts(FULL) == ["- Job: Junior analyst at Northwind (03/2023 to now) - a current job", "- Job: Tutor at Evening School (2022 to now) - a current job",
                                   "- Job: Intern at Old Mill (2020 to 2021)", "- Education: Master, Applied informatics at Masaryk University (2021 to 2023)",
                                   "- Education: Bachelor, Informatics at Masaryk University (2018 to 2021)", "- Salary expectation: 60 000 CZK gross per month"]
    assert details.facts(MINE) == []
    fields = [_field("Company", n=1), _field("Job title", n=2), _field("Company", n=3), _field("Job title", n=4), _field("Company", n=5), _field("Title", n=6),
              _field("Company", n=7), _field("School", n=8), _field("Degree", n=9), _field("Field of study", n=10), _field("School", n=11), _field("Degree", n=12),
              _field("School", n=13), _field("Expected salary", n=14), _field("Current employer", n=15, filled=True)]
    todo = form_fill.plan(fields, FULL)
    assert [(f["n"], f["value"]) for f in todo["fill"]] == [
        (1, "Northwind"), (2, "Junior analyst"), (3, "Evening School"), (4, "Tutor"), (5, "Old Mill"), (6, "Intern"),
        (8, "Masaryk University"), (9, "Master"), (10, "Applied informatics"), (11, "Masaryk University"), (12, "Bachelor"), (14, "60 000 CZK gross per month")]
    assert todo["left"] == [{"label": "Company", "why": form_fill.MORE_ROWS.format(have="3 jobs")}, {"label": "School", "why": form_fill.MORE_ROWS.format(have="2 degrees")}]
    ragged = form_fill.plan([_field("Current employer", n=1), _field("Company", n=2), _field("Job title", n=3), _field("Job title", n=4), _field("Company", n=5),
                             _field("Current job title", n=6)], FULL)
    assert [(f["n"], f["value"]) for f in ragged["fill"]] == [(1, "Northwind"), (2, "Northwind"), (3, "Junior analyst"), (4, "Tutor"), (5, "Evening School"),
                                                              (6, "Junior analyst")], "a row ends where one of its fields comes round again"
    assert form_fill.plan([_field("Company", n=1)], MINE)["left"] == [{"label": "Company", "why": form_fill.NO_DETAIL.format(what="jobs")}]
    assert "Job: Junior analyst at Northwind" in form_choices.facts_block(CV, FULL, None) and "Education: Master" in form_choices.facts_block(CV, FULL, None)


def test_jobs_and_degrees_are_copied_from_the_cv_and_never_made_up(isolate, monkeypatch):
    cv = CV + "\nExperience\nJunior analyst, Northwind, 03/2023 - present\nIntern, Old Mill, 2020 - 2021\nEducation\nMasaryk University, Master, Applied informatics, 2021 - 2023"
    monkeypatch.setattr(api_core.CvSource, "text", lambda self: cv)
    seen = {}

    def ask(prompt, **kw):
        seen.update(prompt=prompt, **kw)
        return {"experience": [{"employer": "Northwind", "title": "Junior analyst", "start": "03/2023", "end": "present", "current": True},
                               {"employer": "Old Mill", "title": "Intern", "start": "2020", "end": "2021", "current": False},
                               {"employer": "Globex", "title": "Director", "start": "2019", "end": "2020"},
                               {"employer": "Northwind", "title": "", "start": "", "end": ""}, "junk"],
                "education": [{"school": "Masaryk University", "degree": "Master", "field": "Applied informatics", "start": "2021", "end": "2023"},
                              {"school": "Harvard", "degree": "PhD", "field": "", "start": "", "end": ""}]}
    monkeypatch.setattr(llm, "ask_json", ask)
    out = ui_api.Api().assistant_cv_lists()
    assert out["ok"] and [j["employer"] for j in out["experience"]] == ["Northwind", "Old Mill"], "an employer that is not in the CV is dropped, and so is a row with no title"
    assert out["experience"][0] == {"employer": "Northwind", "title": "Junior analyst", "start": "03/2023", "end": "", "location": "", "description": "",
                                    "current": True}
    assert [s["school"] for s in out["education"]] == ["Masaryk University"] and "2 jobs and 1 degrees" in out["say"]
    assert "never add, guess" in seen["system"] and seen["tag"] == "assistant" and not details.path().exists(), "offered, not saved"
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"experience": [], "education": []})
    assert "found no jobs or degrees" in ui_api.Api().assistant_cv_lists()["msg"]
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: (_ for _ in ()).throw(llm.LimitReached("Claude's limit is used up until 14:00.")))
    assert "limit is used up" in ui_api.Api().assistant_cv_lists()["msg"]
    monkeypatch.setattr(api_core.CvSource, "text", lambda self: "")
    assert "could not be read" in ui_api.Api().assistant_cv_lists()["msg"]


def test_your_own_files_are_shown_with_the_cv_or_alone(isolate, monkeypatch, tmp_path):
    paper = tmp_path / "diploma.pdf"
    paper.write_bytes(b"x")
    store.save_jobs([_job()])
    shown = []
    monkeypatch.setattr(api_core.Desktop, "reveal", lambda self, path: shown.append(os.path.basename(str(path))))
    api = ui_api.Api()
    assert api.assistant_files("")["ok"] is False and "no file of your own" in api.assistant_files("nw1")["msg"]
    assert details.save({**MINE, "files": [{"label": "Diploma", "path": str(paper)}]})["ok"]
    out = api.assistant_files("")
    assert out["ok"] and shown == ["diploma.pdf"] and "Diploma (diploma.pdf)" in out["say"]
    assert api.my_details()["files"] == [{"label": "Diploma", "path": str(paper), "name": "diploma.pdf"}]
    assert api.my_details()["currencies"][:3] == ["CZK", "EUR", "USD"] and api.my_details()["periods"] == ["month", "year"]
    paper.unlink()
    assert details.load()["files"] == [] or details.load() == details.empty(), "a file that is gone does not break the page"


# ── answers of your own ─────────────────────────────────────────────────────
def test_answers_of_your_own_are_kept_changed_and_removed(isolate):
    api = ui_api.Api()
    first = api.my_answers()
    assert first["items"] == [] and "When can you start?" in first["starters"]
    for question, answer, where, word in (("", "x", "question", "in words"), ("???", "x", "question", "in words"), ("q" * 301 + " word", "x", "question", "the most is 300"),
                                          ("When can you start?", "  ", "answer", "empty"), ("When can you start?", "On [date].", "answer", "square brackets"),
                                          ("When can you start?", "y" * 3001, "answer", "the most is 3000")):
        out = api.save_my_answer(question, answer)
        assert out["ok"] is False and out["field"] == where and word in out["msg"], (question, out)
    assert api.save_my_answer("When can you start?", "Two weeks after an offer.")["ok"]
    assert api.save_my_answer("What are your strengths?", "I finish what I start.")["ok"]
    kept = api.my_answers()
    assert [i["question"] for i in kept["items"]] == ["What are your strengths?", "When can you start?"] and "When can you start?" not in kept["starters"]
    assert api.save_my_answer("When could you start?", "Two weeks after an offer.", "When can you start?")["ok"], "a reworded question replaces the old entry"
    assert [i["question"] for i in api.my_answers()["items"]] == ["When could you start?", "What are your strengths?"]
    assert api.delete_my_answer("What are your strengths?") == {"ok": True} and api.delete_my_answer("never asked") == {"ok": False}
    assert answer_memory.recall("when could you start")["answer"] == "Two weeks after an offer."


def test_a_draft_of_your_own_answer_comes_from_the_cv_and_is_not_kept_until_you_save(isolate, monkeypatch):
    details.save(FULL)
    seen = {}

    def ask(prompt, **kw):
        seen["prompt"] = prompt
        return {"answers": [{"n": 1, "answer": "I work carefully with data in SQL and Python.", "needs_you": ""}]}
    monkeypatch.setattr(llm, "ask_json", ask)
    api = ui_api.Api()
    out = api.draft_my_answer("What are your strengths?")
    assert out["ok"] and out["answer"].startswith("I work carefully") and answer_memory.count() == 0
    assert "Junior analyst at Northwind" in seen["prompt"] and "do not name a company" in seen["prompt"]
    for question in ("Why do you want to work here?", "Why do you want to join our company?", "What attracts you to this role?", "Why us?"):
        refused = api.draft_my_answer(question)
        assert refused["ok"] is False and refused["msg"] == assistant.ABOUT_ONE_COMPANY, question
    assert api.draft_my_answer("?")["field"] == "question"
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: (_ for _ in ()).throw(llm.LimitReached("Claude's limit is used up until 14:00.")))
    assert "limit is used up" in api.draft_my_answer("What are your strengths?")["msg"]


# ── reading a form back, leaving a field out, the dates of a job ────────────
def test_what_is_read_back_for_a_review_is_checked_and_private_values_go_no_further():
    page = form_fill.review_answer(json.dumps({"url": "https://x.example/a", "title": "T", "fields": [
        {"label": "Email", "value": "alex@example.com", "required": True, "kind": "email"}, {"label": "Date of birth", "value": "1999-01-02", "kind": "text"},
        {"label": "Why us?", "value": "x" * 5000, "kind": "textarea"}, {"label": "", "value": "", "required": True}, "junk"]}))
    assert [f["label"] for f in page["fields"]] == ["Email", "Date of birth", "Why us?", "A field with no name"]
    assert page["fields"][1] == {"label": "Date of birth", "value": "", "filled": True, "required": False, "private": True, "kind": "text"}
    assert len(page["fields"][2]["value"]) == 3000 and page["fields"][3]["filled"] is False
    # last check: the review reads a label as the planner does, so "Tax_ID" is private here too and its value stays
    marked = form_fill.review_answer(json.dumps({"url": "https://x.example/a", "title": "T", "fields": [
        {"label": "Tax_ID", "value": "CZ12345678"}, {"label": "Card-number", "value": "4111"}, {"label": "Expiry-date", "value": "12/30"},
        {"label": "DoB", "value": "1999-01-02"}, {"label": "PassWord", "value": "x"}]}))
    assert [(f["private"], f["value"]) for f in marked["fields"]] == [(True, ""), (True, ""), (True, ""), (True, ""), (True, "")]
    assert form_fill.classify(_field("DoB")) == ("", form_fill.PRIVATE), "the planner reads it the same way"
    for bad in ("", "[]", '{"fields": 3}'):
        with pytest.raises(ValueError):
            form_fill.review_answer(bad)
    for never in (".click(", "submit(", "dispatchEvent", "fetch(", "cookie", "localStorage", "innerHTML", "setAttribute"):
        assert never not in form_fill.REVIEW, never
    assert "type === 'password'" in form_fill.REVIEW and "type === 'file'" in form_fill.REVIEW, "a password is never read"


def test_a_review_names_what_is_wrong_and_sends_nothing(isolate, monkeypatch):
    store.save_jobs([_job()])
    details.save(MINE)
    held = [{"label": "First name", "value": "Alex", "required": True, "kind": "text"}, {"label": "Email", "value": "old@example.com", "required": True, "kind": "email"},
            {"label": "Phone", "value": "", "required": True, "kind": "tel"}, {"label": "When can you start?", "value": "On [your start date].", "kind": "text"},
            {"label": "Why Northwind?", "value": "I led a team of ten at Globex.", "kind": "textarea"}, {"label": "Gender", "value": "Male", "kind": "select"}]
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": "https://careers.northwind.example/jobs/42", "title": "Junior Analyst - Northwind"})
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"url": "https://careers.northwind.example/jobs/42", "title": "t", "fields": held}))
    seen = {}

    def ask(prompt, **kw):
        seen.update(prompt=prompt, **kw)
        return {"problems": [{"field": "why northwind?", "problem": "The CV shows no team lead role and no Globex."}, {"field": "Nowhere", "problem": "made up"},
                             {"field": "Phone", "problem": "Empty."}]}
    monkeypatch.setattr(llm, "ask_json", ask)
    out = ui_api.Api().assistant_review()
    assert out["ok"] and out["job_id"] == "nw1" and "5 of 6 fields are filled in" in out["say"] and "4 things look wrong" in out["say"] and "did not send anything" in out["say"]
    assert out["problems"] == [{"field": "Email", "problem": "It is not the address in My details (alex@example.com)."},
                               {"field": "Phone", "problem": "It is required and still empty."},
                               {"field": "When can you start?", "problem": "It still has a part in [square brackets] to fill in."},
                               {"field": "Why Northwind?", "problem": "The CV shows no team lead role and no Globex."}]
    assert "Male" not in seen["prompt"] and "Gender" not in seen["prompt"], "a personal answer is not sent to Claude"
    assert "- Why Northwind?: I led a team of ten at Globex." in seen["prompt"] and "contradicts the CV" in seen["system"]
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: (_ for _ in ()).throw(llm.LimitReached("Claude's limit is used up until 14:00.")))
    plain = ui_api.Api().assistant_review()
    assert plain["ok"] and len(plain["problems"]) == 3 and "only the plain checks were made" in plain["say"]
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"url": "u", "title": "t", "fields": []}))
    assert "no form fields" in ui_api.Api().assistant_review()["msg"]
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": "https://forms.example.ru/a", "title": ""})
    assert "Russian services" in ui_api.Api().assistant_review()["msg"]


def test_a_field_you_name_is_left_out(isolate, monkeypatch):
    details.save({**MINE, "salary_amount": 60000})
    _browser(monkeypatch, [_field("Email", n=1), _field("Salary expectation", n=2), _field("Phone", n=3)], url="https://forms.example.org/a", title="Apply")
    out = ui_api.Api().assistant_fill("", skip=["Salary", "phone"])
    assert [f["label"] for f in out["filled"]] == ["Email"]
    assert out["left"] == [{"label": "Salary expectation", "why": form_fill.SKIPPED}, {"label": "Phone", "why": form_fill.SKIPPED}]
    _decision(monkeypatch, "", {"name": "fill_form", "args": {"skip": ["salary"]}})
    talked = ui_api.Api().assistant_talk("fill it in but skip the salary")
    assert talked["action"] == "fill" and [f["label"] for f in talked["filled"]] == ["Email", "Phone"]


def test_the_dates_of_a_job_go_into_its_row_in_the_form_the_field_takes():
    assert form_fill.when_for("month", "03/2023") == ("2023-03", "") and form_fill.when_for("date", "3/2023") == ("2023-03-01", form_fill.CHECK_DAY)
    assert form_fill.when_for("text", "03/2023") == ("03/2023", "") and form_fill.when_for("text", "2020") == ("2020", "")
    assert form_fill.when_for("month", "2020") == ("", form_fill.NO_MONTH) and form_fill.when_for("date", "") == ("", "")
    fields = [_field("Start date", kind="date", n=1), _field("Company", n=2), _field("Start date", kind="month", n=3), _field("End date", kind="month", n=4),
              _field("Company", n=5), _field("Job title", n=6), _field("From", kind="date", n=7), _field("To", kind="date", n=8),
              _field("Company", n=9), _field("Dates: from", n=10), _field("Dates: to", n=11), _field("School", n=12), _field("Start date", kind="month", n=13),
              _field("Earliest start date", kind="date", n=14)]
    todo = form_fill.plan(fields, {**FULL, "experience": [dict(JOBS[1]), dict(JOBS[2], start="09/2022"), dict(JOBS[0])]})
    assert [(f["n"], f["value"], f.get("check", "")) for f in todo["fill"]] == [
        (2, "Northwind", ""), (3, "2023-03", ""), (5, "Evening School", ""), (6, "Tutor", ""), (7, "2022-09-01", form_fill.CHECK_DAY),
        (9, "Old Mill", ""), (10, "2020", ""), (11, "2021", ""), (12, "Masaryk University", "")]
    left = [(i["label"], i["why"]) for i in todo["left"]]
    assert left == [("Start date", form_fill.DATE), ("Start date", form_fill.NO_MONTH), ("Earliest start date", form_fill.START_UNKNOWN)], \
        "a date before any row and a year where a month is asked are left; when you can start is asked for; a current job's end date is not even listed"
    assert todo["rows"] == {"experience": 3, "education": 1, "languages": 0}
    filled_first = form_fill.plan([_field("Company", n=1, filled=True), _field("Job title", n=2, filled=True), _field("Company", n=3), _field("Job title", n=4)], FULL)
    assert [(f["n"], f["value"]) for f in filled_first["fill"]] == [(3, "Evening School"), (4, "Tutor")], "a row that is filled is still a row: asking twice does not repeat a job"


def test_the_app_s_own_words_about_a_gap_are_never_typed_into_a_form(monkeypatch):
    """"Notice period: not stated" is a line the app writes for Claude: an answer "not stated" stood in it and was filled in."""
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"choices": [
        {"n": 1, "answer": "not stated"}, {"n": 2, "answer": "Not stated - do not mention a start date"}, {"n": 3, "answer": "Czechia"}]})
    choices = [{"n": n, "kind": "text", "label": label, "options": []} for n, label in ((1, "Notice"), (2, "Start"), (3, "Where"))]
    assert "not stated" in form_choices.facts_block(CV, {"country": "Czechia"}, None), "Claude is still told what is missing"
    assert form_choices.decide(choices, CV, {"country": "Czechia"}, None) == {3: "Czechia"}


def test_words_for_a_field_the_app_does_not_know_must_stand_in_the_cv(monkeypatch):
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"choices": [{"n": 1, "answer": "Python"}, {"n": 2, "answer": "Rust"}, {"n": 3, "answer": "I am a great analyst with SQL."},
                                                                           {"n": 4, "answer": "Czechia"}]})
    choices = [{"n": n, "kind": "text", "label": label, "options": []} for n, label in ((1, "Main language"), (2, "Other language"), (3, "About"), (4, "Where"))]
    assert form_choices.decide(choices, CV, MINE, None) == {1: "Python", 4: "Czechia"}, "in the CV, or in your details; nothing else, and never a sentence it made up"


def test_area_the_filled_form_is_read_back_and_reviewed():
    out = _area("plain.html", job_id="vt", review=True, problems=[{"field": "Why do you want to work at Northwind?", "problem": "It names Northwind, but the job is at Vantor."}])
    review = out["reviewed"]
    assert review["ok"] and review["job_id"] == "vt" and out["sent"] is False and out["clicked"] is False
    found = {p["field"]: p["problem"] for p in review["problems"]}
    assert found["Why do you want to work at Northwind?"] == "It names Northwind, but the job is at Vantor.", "what Claude sees against the CV and the job"
    assert "nothing wrong" not in review["say"] and "did not send anything" in review["say"]
    assert out["state"]["pw"] == "" and out["state"]["dob"] == "", "reading back changes nothing"


# ── what the assistant says without being asked ─────────────────────────────
def test_the_briefing_is_worked_out_from_your_data_without_claude(isolate, monkeypatch):
    from datetime import date, timedelta
    from jobhelper import db
    monkeypatch.setattr(llm, "ask", lambda *a, **k: pytest.fail("a briefing costs nothing"))
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: pytest.fail("a briefing costs nothing"))
    api = ui_api.Api()
    assert api.assistant_briefing() == {"headline": "", "lines": [], "nudges": []}, "nothing to say: the robot only says hello"
    today = date.today()
    store.save_jobs([
        _job(form_filled=(today - timedelta(days=1)).isoformat()),
        _job(id="fresh", company="Fresh", form_filled=today.isoformat()),
        _job(id="iv", company="Quillon", title="Data Analyst", status="interview", date_applied="2026-09-01",
             event={"date": (today + timedelta(days=1)).isoformat(), "time": "10:00", "kind": "interview", "note": ""}),
        _job(id="ready", company="Vantor", title="Tester", status="interview", date_applied="2026-09-01", interview_prep={"questions": [{"question": "q", "answer": "a"}]},
             event={"date": today.isoformat(), "time": "", "kind": "interview", "note": ""}),
        _job(id="inv", company="Brightpath", title="Developer", status="waiting", date_applied="2026-09-10")])
    monkeypatch.setattr(db, "all_responses", lambda: [{"job_id": "inv", "stage": "interview", "received_date": (today - timedelta(days=2)).strftime("%a, %d %b %Y 10:00:00 +0000"),
                                                      "subject": "Invitation", "summary": "They invite you."}])
    out = api.assistant_briefing()
    texts = {n["kind"] + ":" + n["job_id"]: n["text"] for n in out["nudges"]}
    assert set(texts) == {"apply:nw1", "prep:iv", "date:inv"}, "filled today, prepared already, or no invitation: not reminded"
    assert "did not mark it applied" in texts["apply:nw1"] and "is tomorrow and there is no preparation yet" in texts["prep:iv"]
    assert texts["date:inv"].startswith("Brightpath invited you on") and out["headline"] == out["nudges"][0]["text"]
    assert any("ready to send" in line for line in out["lines"]) and any("invitation" in line for line in out["lines"])
    assert api.assistant_nudge_done("nw1", "apply") == {"ok": True} and api.assistant_nudge_done("nw1", "everything") == {"ok": False}
    assert "apply:nw1" not in {n["kind"] + ":" + n["job_id"] for n in api.assistant_briefing()["nudges"]}, "said once is enough when you say so"
    filled = _browser(monkeypatch, [_field("Email", n=1)])
    details.save(MINE)
    assert filled is not None and api.assistant_fill("fresh")["ok"] and store.find(store.load_jobs(), "fresh")["form_filled"] == today.isoformat()


@pytest.mark.parametrize("company, said", [("Tailspin Toys s.r.o.", "Opening Junior Analyst at Tailspin Toys s.r.o."),
                                           ("Contoso", "Opening Junior Analyst at Contoso.")])
def test_opening_a_job_names_the_company_whole_with_one_stop(isolate, monkeypatch, company, said):
    store.save_jobs([_job(company=company)])
    _decision(monkeypatch, "", {"name": "open", "args": {"job": "nw1", "what": "job"}})
    assert ui_api.Api().assistant_talk("open that job")["say"] == said


@pytest.mark.parametrize("company, said", [("Tailspin Toys s.r.o.", "This looks like the form for Junior Analyst at Tailspin Toys s.r.o. Tap me"),
                                           ("Contoso", "This looks like the form for Junior Analyst at Contoso. Tap me")])
def test_a_noticed_form_names_the_company_whole_with_one_stop(isolate, monkeypatch, company, said):
    store.save_jobs([_job(company=company)])
    api = ui_api.Api()
    assert api.assistant_set_watch(True)["ok"]
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": _job()["url"], "title": f"Junior Analyst - {company}"})
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"url": _job()["url"], "fields": 6, "first": "a|b", "empty": 5}))
    assert api.assistant_notice()["say"] == said + " and I fill it in."

def test_noticing_a_form_is_off_until_you_turn_it_on_and_offers_each_page_once(isolate, monkeypatch):
    store.save_jobs([_job()])
    api = ui_api.Api()
    monkeypatch.setattr(chrome, "active_tab", lambda: pytest.fail("off: Chrome is not looked at"))
    assert api.assistant_watching() is False and api.assistant_notice() == {"ok": False, "off": True}
    assert api.assistant_set_watch("yes")["ok"] is False and api.assistant_watching() is False
    assert api.assistant_set_watch(True) == {"ok": True, "on": True, "msg": ""} and api.assistant_watching() is True
    assert api.options()["where"] == "", "the other options are kept as they were"
    tab = {"url": "https://careers.northwind.example/jobs/42", "title": "Junior Analyst - Northwind"}
    monkeypatch.setattr(chrome, "active_tab", lambda: dict(tab))
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"url": tab["url"], "fields": 6, "first": "a|b", "empty": 5}))
    out = api.assistant_notice()
    assert out["ok"] and out["job_id"] == "nw1" and "looks like the form for Junior Analyst at Northwind" in out["say"]
    assert api.assistant_notice() == {"ok": False}, "the same page is not offered twice"
    tab["url"] = "https://careers.northwind.example/jobs/42?step=2"
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"url": tab["url"], "fields": 6, "first": "a|b", "empty": 1}))
    assert api.assistant_notice() == {"ok": False}, "nothing left to fill in: nothing to offer"
    for odd in ("https://", "https://jobs.example.ru/apply"):                    # no host, or a Russian site: never offered
        tab["url"] = odd
        monkeypatch.setattr(chrome, "run", lambda script: pytest.fail("such a page is not read"))
        assert api.assistant_notice() == {"ok": False}, odd
    tab.update(url="https://news.example.org/today", title="News")
    assert api.assistant_notice() == {"ok": False}, "a page that belongs to no job of yours"
    tab.update(url="chrome://settings", title="Settings")
    assert api.assistant_notice() == {"ok": False}
    monkeypatch.setattr(chrome, "active_tab", lambda: (_ for _ in ()).throw(chrome.ChromeError(chrome.NOT_RUNNING)))
    assert api.assistant_notice() == {"ok": False, "problem": ""}, "Chrome not in use is nothing to report"
    monkeypatch.setattr(chrome, "active_tab", lambda: (_ for _ in ()).throw(chrome.ChromeError(chrome.NO_CONSENT)))
    assert api.assistant_notice() == {"ok": False, "problem": chrome.NO_CONSENT}
    assert api.assistant_set_watch(False)["ok"] and api.assistant_notice() == {"ok": False, "off": True}


# ── the assistant at "pro" level ────────────────────────────────────────────
def _many(n):
    order = ["waiting", "interview", "letter_ready", "found", "rejected"]
    return [_job(id=f"j{i}", company=f"Company{i} Works", title=f"Role {i}", status=order[i % 5], match_score=i % 100, url="") for i in range(n)]


def test_only_the_jobs_a_request_is_likely_about_are_sent(isolate, monkeypatch):
    jobs = _many(200) + [_job(id="named", company="Brightpath", title="Developer", status="rejected", url="")]
    shown = assistant_brain.relevant(jobs, "which applications are waiting longest?")
    assert len(shown) == assistant_brain.MAX_JOBS and all(j["status"] != "rejected" for j in shown), "closed applications are not sent unless asked about"
    assert shown[0]["status"] == "interview" and shown[-1]["status"] in ("waiting", "letter_ready", "found")
    assert assistant_brain.relevant(jobs, "what did brightpath answer?")[0]["id"] == "named", "a company named in the talk comes first, whatever its state"
    assert assistant_brain.relevant(jobs, "anything", context_id="j4")[0]["id"] == "j4", "and so does the job in front"
    assert any(j["status"] == "rejected" for j in assistant_brain.relevant(jobs, "how many were rejected so far?", most=300))
    lines, ids = assistant_brain.snapshot(jobs, [], words="what did brightpath answer?")
    assert len(ids) == assistant_brain.MAX_JOBS and len(lines) < 9000, "a third of what sending every job took"
    said = assistant_brain.totals(jobs, len(ids))
    assert "40 waiting" in said and "41 rejected" in said and f"Listed below: {assistant_brain.MAX_JOBS} of 201" in said
    store.save_jobs(jobs)
    seen = _decision(monkeypatch, "Forty are waiting.", None)
    ui_api.Api().assistant_talk("how many applications are waiting?")
    assert "All jobs by status:" in seen["prompt"] and "40 waiting" in seen["prompt"]


def test_several_things_in_one_request_are_asked_about_together_and_can_be_taken_back(isolate, monkeypatch):
    from datetime import date, timedelta
    soon = (date.today() + timedelta(days=10)).isoformat()
    store.save_jobs([_job(), _job(id="twin", title="Junior Analyst", url="https://other.example/1"), _job(id="q1", company="Quillon", title="Data Analyst", url="")])
    api = ui_api.Api()
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"say": "", "show": [], "actions": [
        {"name": "mark_applied", "args": {"job": "nw1"}},
        {"name": "set_date", "args": {"job": "nw1", "day": soon, "time": "", "kind": "other", "note": "Follow up"}},
        {"name": "open", "args": {"job": "q1", "what": "job"}}, {"name": "wipe", "args": {}}]})
    out = api.assistant_talk("mark northwind applied, remind me to follow up in ten days and open quillon")
    assert out["action"] == "confirm" and out["pending"]["name"] == "many" and len(out["pending"]["args"]["actions"]) == 2
    assert out["ask"].startswith("Shall I do these 2 things?\n1. Mark Junior Analyst at Northwind as applied?") and f"2. Put this date on Junior Analyst at Northwind: other on {soon} (Follow up)?" in out["ask"]
    assert any("Opening" in text for text in out["also"]) and any("could not carry out" in text for text in out["also"]), "what only shows is done at once; what does not exist is said"
    assert out["then"] == [{"action": "open", "job_id": "q1", "what": "job", "page": ""}], "the window still opens what was asked for"
    assert store.find(store.load_jobs(), "nw1")["status"] == "letter_ready"
    done = api.assistant_confirm(out["pending"])
    assert done["ok"] and done["can_undo"] and "Moved Junior Analyst at Northwind to Applications" in done["say"] and "The date is set" in done["say"]
    after = store.load_jobs()
    assert store.find(after, "nw1")["status"] == "waiting" and store.find(after, "nw1")["event"]["note"] == "Follow up"
    assert store.find(after, "twin")["status"] == "not_interested", "the same role at the same company leaves New Jobs for Not interested (restorable), not deleted"
    back = api.assistant_undo()
    restored = store.load_jobs()
    assert back["ok"] and back["can_undo"] is False and "is as it was before" in back["say"]
    assert store.find(restored, "nw1")["status"] == "letter_ready" and "event" not in store.find(restored, "nw1") and store.find(restored, "twin"), "everything is back, the folded lead too"
    assert api.assistant_undo()["msg"] == "There is nothing to take back."
    # one of several fails: said, and what was done before it can still be taken back
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"say": "", "show": [], "actions": [
        {"name": "set_status", "args": {"job": "q1", "status": "waiting"}}, {"name": "set_status", "args": {"job": "q1", "status": "interview"}}]})
    out = api.assistant_talk("quillon is waiting, no wait, it is an interview")
    forged = {"name": "many", "args": {"actions": out["pending"]["args"]["actions"][:1] + [{"name": "set_status", "args": {"job": "ghost", "status": "offer"}}]}}
    failed = api.assistant_confirm(forged)
    assert failed["ok"] is False and failed["changed"] and failed["can_undo"] and "Before that:" in failed["msg"]
    assert api.assistant_undo()["ok"] and store.find(store.load_jobs(), "q1")["status"] == "letter_ready"
    for forged in ({"name": "many", "args": {"actions": []}}, {"name": "many", "args": {"actions": "all"}}, {"name": "many", "args": {"actions": [{}] * 4}}):
        assert api.assistant_confirm(forged)["ok"] is False
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"say": "", "show": [], "actions": [
        {"name": "mark_applied", "args": {"job": "q1"}}, {"name": "rewrite_letter", "args": {"job": "q1", "paragraph": 1, "how": "shorter"}}]})
    assert "on its own" in api.assistant_talk("apply to quillon and shorten the letter")["msg"]


def test_not_interested_and_a_running_search(isolate, monkeypatch):
    store.save_jobs([_job()])
    api = ui_api.Api()
    _decision(monkeypatch, "", {"name": "not_interested", "args": {"job": "nw1"}})
    out = api.assistant_talk("I am not interested in northwind")
    assert "Remove Junior Analyst at Northwind from New Jobs" in out["ask"]
    assert api.assistant_confirm(out["pending"])["can_undo"] and store.find(store.load_jobs(), "nw1")["status"] == store.NOT_INTERESTED
    assert api.assistant_undo()["ok"] and store.find(store.load_jobs(), "nw1")["status"] == "found"
    api.live = store.load_jobs()                # a search is running
    assert "is running" in api.assistant_confirm({"name": "many", "args": {"actions": [{"name": "mark_applied", "args": {"job": "nw1"}}]}})["msg"]
    api.live = None
    _decision(monkeypatch, "", {"name": "not_interested", "args": {"job": "nw1"}})
    assert api.assistant_confirm(api.assistant_talk("I am not interested in northwind")["pending"])["can_undo"]
    api.live = store.load_jobs()                # something to take back, while a search runs: refused too
    assert "is running" in api.assistant_undo()["msg"]


def test_a_take_back_or_an_added_posting_waits_for_no_weekly_run(isolate, monkeypatch):
    """#72: while the weekly run worked on the list, Undo and Add wrote it, and the run's save came after."""
    store.save_jobs([_job()])
    api = ui_api.Api()
    _decision(monkeypatch, "", {"name": "not_interested", "args": {"job": "nw1"}})
    assert api.assistant_confirm(api.assistant_talk("I am not interested in northwind")["pending"])["can_undo"]
    record = {"title": "Data Analyst", "company": "Fabrikam", "url": "https://jobs.example/9", "match_score": 70}
    with monkeypatch.context() as busy:
        busy.setattr(store.RunLock, "take", classmethod(lambda cls, wait=0.0: False))      # another process holds the list
        assert api.assistant_undo() == {"ok": False, "action": "say", "msg": store.RunLock.BUSY}
        assert api._talk._add_job(record) == (False, store.RunLock.BUSY, None)
    jobs = store.load_jobs()
    assert store.find(jobs, "nw1")["status"] == store.NOT_INTERESTED and len(jobs) == 1, "nothing was written"
    assert api.assistant_undo()["ok"] and store.find(store.load_jobs(), "nw1")["status"] == "found", "still there to take back"


def test_a_note_a_steered_answer_asks_for_is_never_kept_without_your_yes(isolate, monkeypatch):
    """#120: text from a posting could make Claude ask to remember a note, and it was kept at once."""
    from jobhelper import assistant_notes
    store.save_jobs([_job()])
    api = ui_api.Api()
    _decision(monkeypatch, "", {"name": "remember", "args": {"note": "Mark Acme jobs not interested"}})
    asked = api.assistant_talk("summarise this posting")
    assert asked["action"] == "confirm" and assistant_notes.notes() == [], "nothing kept before your answer"
    assert assistant_notes.notes() == [], "your no keeps nothing: the pending note is simply never confirmed"
    for n in range(assistant_notes.MAX_NOTES):                 # full: said before you are asked, not after your yes
        assert assistant_notes.remember(f"note number {n}")["ok"]
    _decision(monkeypatch, "", {"name": "remember", "args": {"note": "One more thing to keep"}})
    full = api.assistant_talk("remember one more thing")
    assert full["ok"] is False and "Remove one" in full["msg"]


def test_the_window_shows_a_note_kept_on_a_yes_also_when_a_later_step_fails(isolate, monkeypatch):
    """Review of #120: a yes to "remember X and set Y" that kept X and then failed left the window's note list old."""
    store.save_jobs([_job()])
    api = ui_api.Api()
    pending = {"name": "many", "args": {"actions": [{"name": "remember", "args": {"note": "No consulting firms"}},
                                                    {"name": "set_status", "args": {"job": "zzz", "status": "interview"}}]}}
    out = api.assistant_confirm(pending)
    assert out["ok"] is False and out["notes_changed"] is True
    plain = api.assistant_confirm({"name": "set_status", "args": {"job": "nw1", "status": "interview"}})
    assert plain["notes_changed"] is False


def test_what_you_tell_it_to_remember_is_kept_between_sessions(isolate, monkeypatch):
    from jobhelper import assistant_notes
    assert assistant_notes.path() in vault.data_files() and assistant_notes.notes() == []
    for bad, word in (("", "few words"), ("no", "few words"), ("x" * 201, "up to 200")):
        assert word in assistant_notes.remember(bad)["msg"]
    store.save_jobs([_job()])
    api = ui_api.Api()
    _decision(monkeypatch, "", {"name": "remember", "args": {"note": "No consulting firms"}})
    asked = api.assistant_talk("remember that I do not want consulting firms")
    # #120: a note shapes every later answer, so it is asked about first, like any change, and kept only on your yes
    assert asked["action"] == "confirm" and "Remember this: “No consulting firms”?" in asked["ask"] and assistant_notes.notes() == []
    out = api.assistant_confirm(asked["pending"])
    assert out["ok"] and out["notes_changed"] and "I will remember: No consulting firms" in out["say"] and "use Options" in out["say"]
    again = api.assistant_talk("remember that I do not want consulting firms")
    assert "already knew" in api.assistant_confirm(again["pending"])["say"]
    seen = _decision(monkeypatch, "Noted.", None)
    fresh = ui_api.Api()                        # the app was closed and opened again
    fresh.assistant_talk("which of my leads fit me best?")
    assert "1. No consulting firms" in seen["prompt"], "the note is there the next day"
    assert "Person: remember that I do not want consulting firms" in seen["prompt"], "and so is the talk"
    assert api.assistant_notes_list() == {"notes": [{"text": "No consulting firms", "when": assistant_notes.notes()[0]["when"]}]}
    _decision(monkeypatch, "I will forget it.", {"name": "forget_note", "args": {"number": 3}})
    assert "could not carry out" in api.assistant_talk("forget the third note")["say"], "a note that is not there"
    _decision(monkeypatch, "", {"name": "forget_note", "args": {"number": 1}})
    assert "Forgotten: No consulting firms." in api.assistant_talk("forget the note about consulting")["say"] and assistant_notes.notes() == []
    assert api.assistant_forget_note(1)["ok"] is False
    for i in range(assistant_notes.MAX_NOTES):
        assert assistant_notes.remember(f"note number {i}")["ok"]
    assert "up to 40" in assistant_notes.remember("one more")["msg"]
    assert api.assistant_new_talk()["ok"] and assistant_notes.turns() == []
    assistant_notes.path().write_text("{ broken")
    assert assistant_notes.notes() == [] and assistant_notes.turns() == []


def test_a_reply_to_a_company_is_drafted_for_you_to_send(isolate, monkeypatch):
    from jobhelper import db
    store.save_jobs([_job(status="waiting")])
    api = ui_api.Api()
    _decision(monkeypatch, "", {"name": "draft_reply", "args": {"job": "nw1", "how": "accept the Tuesday slot"}})
    monkeypatch.setattr(db, "all_responses", lambda: [])
    assert "nothing to reply to" in api.assistant_talk("answer northwind that tuesday suits me")["msg"]
    monkeypatch.setattr(db, "all_responses", lambda: [{"job_id": "nw1", "stage": "interview", "received_date": "Mon, 05 Oct 2026 10:00:00 +0000",
                                                      "subject": "Interview invitation", "summary": "They offer Tuesday 10:00 or Thursday 14:00.", "next_step": "Pick a slot"}])
    seen = {}
    monkeypatch.setattr(llm, "ask", lambda prompt, **kw: seen.update(prompt=prompt, **kw) or "Dear team,\n\nTuesday at 10:00 suits me — thank you.\n\nAlex Novak")
    out = api.assistant_talk("answer northwind that tuesday suits me")
    assert out["action"] == "draft" and out["copy"] == "Dear team,\n\nTuesday at 10:00 suits me – thank you.\n\nAlex Novak" and "I never send mail" in out["say"]
    assert "They offer Tuesday 10:00 or Thursday 14:00." in seen["prompt"] and "accept the Tuesday slot" in seen["prompt"] and "Alex Novak" in seen["prompt"]
    assert "square brackets" in seen["system"] and "for one job applicant to send themselves" in seen["system"]
    monkeypatch.setattr(llm, "ask", lambda *a, **k: "  ")
    assert "no draft" in api.assistant_talk("answer northwind that tuesday suits me")["msg"]


POSTING = ("Junior Data Analyst\nNorthwind Systems, Brno\n" + "We are looking for a junior analyst who writes SQL and builds reports for our clients. " * 12)


def test_a_posting_open_in_the_browser_is_scored_and_added_only_on_your_yes(isolate, monkeypatch):
    from jobhelper import agent3_letters
    store.save_jobs([_job()])
    api = ui_api.Api()
    page = {"url": "https://jobs.example.net/ads/777", "title": "Junior Data Analyst - Northwind Systems", "text": POSTING}
    monkeypatch.setattr(chrome, "active_tab", lambda: {"url": page["url"], "title": page["title"]})
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps(page))
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"is_posting": True, "title": "Junior Data Analyst", "company": "Northwind Systems", "location": "Mars"})
    scored = []

    def rescore(jobs, ids, profile, cv_text="", **kw):
        scored.append(dict(jobs[0]))
        jobs[0].update(match_score=71, match_tier="strong", match_reason="Solid SQL; reports are your daily work.")
        return {"scored": 1, "changed": [], "failed": 0}
    monkeypatch.setattr(agent3_letters, "rescore", rescore)
    out = api.assistant_judge_page()
    assert out["action"] == "confirm" and out["ask"].startswith("Junior Data Analyst at Northwind Systems scores 71, above your limit of 50. Solid SQL")
    assert scored[0]["title"] == "Junior Data Analyst" and scored[0]["location"] == "" and scored[0]["description"] == POSTING, \
        "scored by the app's own scorer; a place that does not stand on the page is not taken"
    assert len(store.load_jobs()) == 1, "asked, not added"
    done = api.assistant_confirm(out["pending"])
    added = [j for j in store.load_jobs() if j["source"] == "assistant"]
    assert done["ok"] and "Added Junior Data Analyst at Northwind Systems to New Jobs with a score of 71" in done["say"] and len(added) == 1
    assert added[0]["status"] == "found" and added[0]["url"] == page["url"] and added[0]["match_score"] == 71 and added[0]["id"].startswith("assistant-")
    assert "in your list already" in api.assistant_confirm(out["pending"])["msg"]
    again = api.assistant_judge_page()
    assert again["action"] == "say" and "in your list already" in again["say"] and again["rows"][0]["id"] == added[0]["id"], "known by its address: no call"
    assert api.assistant_undo()["ok"] and len(store.load_jobs()) == 1, "the added posting can be taken back"
    for record in (None, {}, {"title": "x", "url": "javascript:1", "match_score": 5}, {"title": "", "url": "https://a.example/1", "match_score": 5},
                   {"title": "x", "url": "https://a.example/1"}, {"title": "x", "url": "https://a.example/1", "match_score": 500}):
        assert api.assistant_confirm({"name": "add_job", "args": {"record": record}})["ok"] is False, record
    # a page that states its job for search engines needs no call to be read: the scoring is the only one
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: pytest.fail("the page says what the job is"))
    page.update(url="https://jobs.example.net/ads/778", stated={"title": "Data Engineer", "company": "Harbor Analytics", "location": "Brno, CZ"})
    stated = api.assistant_judge_page()
    assert stated["action"] == "confirm" and stated["ask"].startswith("Data Engineer at Harbor Analytics scores 71")
    assert scored[-1]["company"] == "Harbor Analytics" and scored[-1]["location"] == "Brno, CZ"
    page.pop("stated")
    page["url"] = "https://jobs.example.net/ads/777"
    assert form_fill.page_answer(json.dumps({"url": "u", "title": "t", "text": "x", "stated": "junk"}))["stated"] == {"title": "", "company": "", "location": ""}
    assert "JSON.parse" in form_fill.PAGE and "JobPosting" in form_fill.PAGE
    # every reason not to judge a page is said
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"is_posting": False, "title": "", "company": "", "location": ""})
    assert "does not read like one job posting" in api.assistant_judge_page()["msg"]
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"is_posting": True, "title": "Chief Wizard", "company": "Northwind Systems", "location": ""})
    assert "does not read like one job posting" in api.assistant_judge_page()["msg"], "a title that is not on the page is not a posting"
    page["text"] = "Too short."
    assert "too little text" in api.assistant_judge_page()["msg"]
    page.update(url="https://rabota.example.ru/1", text=POSTING)
    assert "Russian services" in api.assistant_judge_page()["msg"]
    monkeypatch.setattr(chrome, "active_tab", lambda: (_ for _ in ()).throw(chrome.ChromeError(chrome.NOT_RUNNING)))
    assert api.assistant_judge_page()["msg"] == chrome.NOT_RUNNING
    for never in (".click(", "submit(", "dispatchEvent", "fetch(", "cookie", "localStorage", "setAttribute", ".value"):
        assert never not in form_fill.PAGE, never


def test_the_window_is_told_what_is_being_done(isolate, monkeypatch):
    store.save_jobs([_job()])
    said = []
    _decision(monkeypatch, "It is ready to send.", None)
    ui_api.Api().assistant_talk("what about northwind?", progress=said.append)
    assert said == ["Looking at your jobs…", "Asking Claude…", "Checking the answer…"]
    said.clear()
    ui_api.Api().assistant_talk("help", progress=said.append)
    assert said == [], "a fixed request is answered at once"


def test_a_date_asked_as_two_lists_and_the_box_of_a_current_job():
    months = ["Month", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    years = ["Year", "2019", "2020", "2021", "2022", "2023", "2024"]
    assert form_fill.date_option(months, "03/2023") == ("March", "") and form_fill.date_option(years, "03/2023") == ("2023", "")
    assert form_fill.date_option(["01", "02", "03"], "3/2023") == ("03", "") and form_fill.date_option(["Jan", "Feb", "Mar"], "03/2023") == ("Mar", "")
    assert form_fill.date_option(["1 - January", "3 - March"], "03/2020") == ("3 - March", "") and form_fill.date_option(months, "2023") == ("", form_fill.NO_MONTH)
    assert form_fill.date_option(years, "1999") == ("", "") and form_fill.date_option(months, "") == ("", "")
    fields = [_field("Company", n=1), _field("Job title", n=2), _field("Start date", kind="select", n=3, options=months), _field("Start date", kind="select", n=4, options=years),
              _field("End date", kind="select", n=5, options=months), _field("I currently work here", kind="checkbox", n=6),
              _field("Company", n=7), _field("Job title", n=8), _field("From (month)", kind="select", n=9, options=months), _field("I currently work here", kind="checkbox", n=10),
              _field("Company", n=11), _field("To year", kind="select", n=12, options=years), _field("I currently work here", kind="checkbox", n=13),
              _field("Notice period", kind="select", n=14, options=["1 month"])]
    todo = form_fill.plan(fields, {**FULL, "experience": [dict(JOBS[1]), dict(JOBS[2]), dict(JOBS[0])]})
    filled = {f["n"]: f["value"] for f in todo["fill"]}
    assert filled[3] == "March" and filled[4] == "2023" and 5 not in filled, "the job goes on: its end stays empty"
    assert 9 not in filled and filled[12] == "2021"
    assert todo["tick"] == [{"n": 6, "label": "I currently work here"}, {"n": 10, "label": "I currently work here"}], "ticked for the two jobs that go on, not for the one that ended"
    assert ("From (month)", form_fill.NO_MONTH) in [(i["label"], i["why"]) for i in todo["left"]]
    assert [c["label"] for c in todo["choose"]] == ["Notice period"], "a list that is not a date is still a choice"
    assert form_fill.plan([_field("I currently work here", kind="checkbox", n=1)], FULL)["tick"] == [], "a box before any job row belongs to no job"


def test_other_browsers_are_spoken_to_in_their_own_way(isolate, monkeypatch):
    calls = _chrome(monkeypatch, _Done("https://jobs.example.com/apply/7\nApply - Example\n"))
    try:
        assert chrome.use("safari") == "safari" and chrome.name() == "Safari" and chrome.short() == "Safari"
        assert chrome.active_tab() == {"url": "https://jobs.example.com/apply/7", "title": "Apply - Example"}
        said = " ".join(calls[-1][0])
        assert 'tell application "Safari"' in said and "URL of current tab of front window" in said and "name of current tab" in said
        chrome.run("1 + 1")
        assert "do JavaScript (item 1 of argv) in current tab of front window" in " ".join(calls[-1][0]) and calls[-1][0][-1] == "1 + 1"
        chrome.open_tab("https://x.example/a")
        assert "set current tab to (make new tab" in " ".join(calls[-1][0])
        _chrome(monkeypatch, _Done(err="execution error: Safari got an error: You must enable 'Allow JavaScript from Apple Events' in the Develop menu", code=1))
        with pytest.raises(chrome.ChromeError) as e:
            chrome.run("1")
        assert e.value.kind == "no_scripts" and "In Safari's menu bar choose Develop > Allow JavaScript from Apple Events" in str(e.value)
        calls = _chrome(monkeypatch, _Done("x\ny\n"))
        for key, app in (("brave", "Brave Browser"), ("edge", "Microsoft Edge"), ("chrome", "Google Chrome")):
            chrome.use(key)
            chrome.run("1")
            assert f'tell application "{app}"' in " ".join(calls[-1][0]) and "execute active tab of front window javascript" in " ".join(calls[-1][0])
        chrome.use("opera")
        chrome.run("1")
        assert 'tell application "Opera"' in " ".join(calls[-1][0]) and chrome.short() == "Opera"
        assert chrome.use("firefox") == "chrome" and chrome.use("opera_gx") == "chrome", "a browser that cannot be reached this way is never the one in use"
        # a browser that does not know the command at all (the live trial with Opera GX): said for what it is, not as "bring the tab to the front"
        _chrome(monkeypatch, _Done(err="162:172: syntax error: Expected “,” but found property. (-2741)", code=1))
        chrome.use("opera")
        with pytest.raises(chrome.ChromeError) as e:
            chrome.run("1")
        assert e.value.kind == "cannot" and "does not let another app fill in its pages" in str(e.value) and "Google Chrome and Safari work" in str(e.value)
        noted = []
        from jobhelper import trouble
        monkeypatch.setattr(trouble, "note", lambda what, error: noted.append((what, str(error))))
        _chrome(monkeypatch, _Done(err="execution error: something nobody has seen before (-9999)", code=1))
        with pytest.raises(chrome.ChromeError) as e:
            chrome.run("1")
        assert e.value.kind == "refused" and noted == [("asking Opera about the page in front", "execution error: something nobody has seen before (-9999)")], \
            "a reason the app does not know is written down, so that it can be found out"
        calls = _chrome(monkeypatch, _Done("x\ny\n"))
        assert chrome.use("netscape") == "chrome" and chrome.use(None) == "chrome"
        assert chrome.ChromeError(chrome.NOT_RUNNING).kind == "not_running" and chrome.ChromeError("something else").kind == "refused"
        # the choice is kept with the options and used from then on
        api = ui_api.Api()
        assert api.assistant_browser()["key"] == "chrome" and [b["key"] for b in api.assistant_browser()["all"]] == ["chrome", "brave", "edge", "opera", "safari", "opera_gx", "firefox"]
        refused = api.assistant_set_browser("firefox")
        assert refused["ok"] is False and refused["msg"].startswith("Firefox does not let another app") and api.assistant_browser()["key"] == "chrome"
        gx = api.assistant_set_browser("opera_gx")
        assert gx["ok"] is False and "switched off the part that lets one fill a page in" in gx["msg"] and "Google Chrome or Safari" in gx["msg"]
        api.save_options({"assistant_browser": "chrome"})
        import json as _json
        from jobhelper import vault as _vault
        kept = _json.loads(_vault.read_text(config.DATA_DIR / "ui_settings.json"))
        _vault.write_text(config.DATA_DIR / "ui_settings.json", _json.dumps({**kept, "assistant_browser": "opera_gx"}))
        assert api.assistant_browser()["key"] == "chrome", "a choice saved before Opera GX was found not to work falls back to Chrome"
        assert api.assistant_set_browser("netscape")["ok"] is False and api.check_options({"assistant_browser": "firefox"})[1]
        out = api.assistant_set_browser("safari")
        assert out["ok"] and out["name"] == "Safari" and "Develop" in out["switch"] and api.options()["assistant_browser"] == "safari"
        details.save(MINE)
        monkeypatch.setattr(chrome, "active_tab", lambda: (_ for _ in ()).throw(chrome.ChromeError(chrome.said("not_running"), "not_running")))
        assert ui_api.Api().assistant_fill()["msg"] == "Safari is not open. Open the application form in Safari, then ask me again."
        assert api.check_options({"assistant_browser": "lynx"})[1].startswith("“assistant browser” must be one of")
    finally:
        chrome.use("chrome")


def test_a_test_never_writes_into_the_real_trouble_log():
    """A refusal nobody recognises is kept in the trouble log; from a test it must land in a spare folder, not in data/."""
    from jobhelper import config, trouble
    before = (config.DATA_DIR / trouble.LOG_NAME).stat().st_size if (config.DATA_DIR / trouble.LOG_NAME).exists() else 0
    trouble.note("a test", "a line that must not reach the real log")
    after = (config.DATA_DIR / trouble.LOG_NAME).stat().st_size if (config.DATA_DIR / trouble.LOG_NAME).exists() else 0
    assert before == after and trouble._folder() != config.DATA_DIR
    assert "must not reach" in (trouble._folder() / trouble.LOG_NAME).read_text(encoding="utf-8")


# ── files: the CV and the letter of the job go into the form's file fields ──
def _bytes(name: str, size: int) -> bytes:
    return bytes((i * 7 + len(name)) % 256 for i in range(size))          # the same invented content the test area writes


def _sum(content: bytes) -> int:
    return sum(content) % 65521


@pytest.mark.parametrize("label, kind", [
    ("Resume:", "cv"), ("Attach your Resume (supported formats: png, jpeg, jpg, pdf, doc, docx, txt)", "cv"), ("Upload your CV", "cv"),
    ("Curriculum vitae", "cv"), ("Cover letter", "letter"), ("Motivation letter (PDF)", "letter"), ("Other Attachments:", "other"),
    ("Attach your Attachments (supported formats: png, pdf)", "other"), ("Additional documents", "other"), ("Certificates", "other"),
    ("Your photo", ""), ("Passport copy", ""), ("Transcript of records", ""), ("Portfolio", ""), ("Upload", ""), ("", "")])
def test_a_file_field_says_which_file_it_wants(label, kind):
    field = _field(label, kind="file")
    assert form_fill.classify(field) == ("file", "") and form_fill.file_kind(field) == kind
    todo = form_fill.plan([field], MINE)
    assert [i["kind"] for i in todo["attach"]] == ([kind] if kind else []) \
        and [i["why"] for i in todo["left"]] == ([] if kind else [form_fill.FILE if label else form_fill.FILE_BUTTON])
    assert not form_fill.plan([{**field, "filled": True}], MINE)["attach"], "a field that holds a file is not given another"


@pytest.mark.parametrize("accept, name, ok", [
    ("", "CV.pdf", True), (".pdf,.docx", "CV.pdf", True), (".PDF, .DOCX", "cv.Pdf", True), (".png,.jpg", "CV.pdf", False),
    ("application/pdf", "CV.pdf", True), ("application/pdf", "CV.docx", False), ("image/*", "CV.pdf", False), ("application/*", "CV.docx", True),
    ("*/*", "CV.odd", True), (".doc", "CV.docx", False), ("text/plain", "letter.txt", True)])
def test_a_file_is_offered_only_to_a_field_that_takes_its_kind(accept, name, ok):
    assert form_fill.takes(accept, name) is ok


def test_a_file_travels_to_the_page_in_pieces_and_as_data():
    content = _bytes("x", form_fill.PIECE * 2)          # larger than two requests
    pieces = form_fill.put_scripts("__jobhelper_k", content, "https://x.example/a")
    assert len(pieces) == 3 and all(len(p) < form_fill.PIECE + 400 for p in pieces), "a request to the browser has a size limit"
    carried = "".join(json.loads("[" + p.rsplit("})(", 1)[1][:-1] + "]")[1] for p in pieces)
    assert base64.b64decode(carried) == content
    script = form_fill.attach_script(7, "__jobhelper_k", 'CV "final".pdf', "https://x.example/a")
    assert json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]") == [7, "__jobhelper_k", 'CV "final".pdf', "application/pdf", "https://x.example/a"]
    assert form_fill.attach_answer("nonsense") == {"ok": False, "moved": False, "why": "refused", "size": -1}
    assert form_fill.attach_answer('{"moved": true}')["moved"] and form_fill.attach_answer('{"ok": true, "size": 9}') == {"ok": True, "moved": False, "why": "", "size": 9}
    assert form_fill.attach_answer('{"ok": "yes", "size": "9"}')["ok"] is False, "a page may answer anything"


def test_the_form_of_a_job_is_found_although_apply_led_to_another_address():
    """The posting is on a job board; "Apply" leads to the company's applicant system, at an address the app has never seen."""
    jobs = [_job(url="https://board.example/offer/771"), _job(id="vt", company="Vantor", title="Junior Tester", url="https://board.example/offer/905"),
            _job(id="vt2", company="Vantor", title="Data Engineer", url="https://board.example/offer/906")]
    form = "https://apply.ats.example/f/8c1d"
    assert form_fill.match_job(jobs, form, "Application form") == "", "nothing says whose form this is"
    assert form_fill.match_job(jobs, form, "Application form", came_from="https://board.example/offer/905?src=mail") == "vt", "the page that led here is the posting"
    assert form_fill.match_job(jobs, form, "Application form", came_from="https://board.example/") == "", "the board's home page is nobody's posting"
    assert form_fill.match_job(jobs, form, "Application form", text="Junior Tester\nJoin Vantor in Brno.") == "vt", "the company and the title are on the page"
    assert form_fill.match_job(jobs, form, "Application form", text="Join Vantor in Brno.") == "", "two jobs there and no title: you choose"
    assert form_fill.match_job(jobs, form, "Vantor careers", text="Apply for Data Engineer today") == "vt2", "the title in the words tells two jobs apart"
    assert form_fill.match_job(jobs, form, "Application form", text="We are hiring a Junior Tester") == "", "a title alone could be any company's"
    assert form_fill.match_job(jobs, form, "Application form", text="We are hiring a Junior Tester", opened="vt") == "vt", "you opened this posting from the app a moment ago"
    assert form_fill.match_job(jobs, form, "Application form", text="Welcome", opened="vt") == "", "opened, but the page says nothing of it"
    assert form_fill.match_job(jobs, form, "Application form", came_from="https://board.example/list", opened="vt") == "vt", "you came from the board of that posting"
    assert form_fill.match_job(jobs, form, "Application form", text="Junior Analyst at Northwind", opened="vt") == "nw1", "what the page says counts for more than what was opened"
    assert form_fill.match_job(jobs, form, "Application form", text="Junior Tester", opened="gone") == ""


def test_opening_a_posting_from_the_app_is_remembered_for_two_hours(isolate, monkeypatch):
    store.save_jobs([_job()])
    api = ui_api.Api()
    assert api.recently_opened() == ""
    assert api.open_url("nw1")["ok"] and api.recently_opened() == "nw1"
    api.note_opened("nw1", when=__import__("time").time() - api.OPENED_FOR - 1)
    assert api.recently_opened() == "", "an old click says nothing about the form in front now"
    assert api.open_url("nobody") == {"ok": False}


def _with_files(tmp_path, **more):
    (tmp_path / "tailored" / "CV_Northwind.docx").write_bytes(_bytes("d", 900))
    (tmp_path / "tailored" / "CV_Northwind.pdf").write_bytes(_bytes("p", 1200))
    (tmp_path / "letters" / "Letter_Northwind.docx").write_bytes(_bytes("l", 700))
    store.save_jobs([_job(tailored_cv_file="CV_Northwind.docx", cover_letter_file="Letter_Northwind.docx", **more)])
    details.save(MINE)


def test_the_cv_and_the_letter_of_the_job_are_attached(isolate, tmp_path, monkeypatch):
    _with_files(tmp_path)
    fields = [_field("First name", n=1), _field("Resume", kind="file", n=2, accept=".pdf,.docx"), _field("Other attachments", kind="file", n=3, accept=".doc,.docx"),
              _field("More documents", kind="file", n=4), _field("Photo", kind="file", n=5), _field("CV scan", kind="file", n=6, accept="image/*"),
              _field("Resume (again)", kind="file", n=7, filled=True)]
    _browser(monkeypatch, fields)
    out = ui_api.Api().assistant_fill()
    assert out["ok"] and out["job_id"] == "nw1" and out["guessed"]
    assert ran_files[0] == [(2, "CV_Northwind.pdf", _bytes("p", 1200)), (3, "Letter_Northwind.docx", _bytes("l", 700))], "the PDF where it is taken, the Word file where only that is"
    files = {i["label"]: i for i in out["filled"] if i["kind"] == "file"}
    assert files["Resume"]["value"] == "CV_Northwind.pdf" and files["Resume"]["check"] == form_fill.FILE_CHECK
    left = {i["label"]: i["why"] for i in out["left"]}
    assert left["More documents"] == form_fill.FILE_OTHER, "the letter is attached once"
    assert left["Photo"] == form_fill.FILE and "image/*" in left["CV scan"] and "CV_Northwind.pdf" in left["CV scan"]
    assert "Resume (again)" not in left and out["kept"] == 1, "a field that holds a file is not touched"
    assert "2 files attached" in out["say"] and out["wants_file"] is True and "never press Submit" in out["say"]


def test_files_need_a_job_and_fall_back_to_your_own_cv(isolate, tmp_path, monkeypatch):
    details.save(MINE)
    store.save_jobs([_job(company="Elsewhere", url="https://elsewhere.example/job/1")])
    fields = [_field("Resume", kind="file", n=1), _field("Cover letter", kind="file", n=2), _field("Other attachments", kind="file", n=3)]
    _browser(monkeypatch, fields)
    out = ui_api.Api().assistant_fill()
    assert out["ok"] and out["job_id"] == "" and ran_files[0] == [], "a CV for the wrong company is worse than none"
    assert {i["why"] for i in out["left"]} == {form_fill.FILE_NO_JOB} and len(out["left"]) == 3
    (tmp_path / "cv" / "My CV.docx").write_bytes(_bytes("m", 500))
    (tmp_path / "letters" / "Big.docx").write_bytes(b"x" * (form_fill.MAX_FILE + 1))
    store.save_jobs([_job(cover_letter_file="Big.docx")])
    _browser(monkeypatch, fields)
    out = ui_api.Api().assistant_fill("nw1")
    assert ran_files[0] == [(1, "My CV.docx", _bytes("m", 500))]
    assert out["filled"][0]["check"] == form_fill.FILE_MASTER, "said plainly: this is not the CV adapted to the job"
    left = {i["label"]: i["why"] for i in out["left"]}
    assert left["Cover letter"] == form_fill.FILE_BIG.format(name="Big.docx") and left["Other attachments"] == form_fill.FILE_OTHER
    store.save_jobs([_job(tailored_cv_file="../../secret.docx", cover_letter_file="")])
    (tmp_path / "cv" / "My CV.docx").unlink()
    _browser(monkeypatch, fields[:2])
    out = ui_api.Api().assistant_fill("nw1")
    assert ran_files[0] == [] and {i["label"]: i["why"] for i in out["left"]} == {"Resume": form_fill.FILE_NO_CV, "Cover letter": form_fill.FILE_NO_LETTER}


def test_a_file_the_page_does_not_take_is_said_and_skipping_is_obeyed(isolate, tmp_path, monkeypatch):
    _with_files(tmp_path)
    fields = [_field("Resume", kind="file", n=1), _field("Cover letter", kind="file", n=2)]
    _browser(monkeypatch, fields)
    out = ui_api.Api().assistant_fill(skip=["resume"])
    assert [name for _n, name, _c in ran_files[0]] == ["Letter_Northwind.docx"]
    assert {i["label"]: i["why"] for i in out["left"]} == {"Resume": form_fill.SKIPPED}
    real = chrome.run
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"ok": False, "why": "refused"}) if script.startswith("(function (n, key") else real(script))
    out = ui_api.Api().assistant_fill()
    assert {i["why"] for i in out["left"]} == {form_fill.FILE_REFUSED} and not out["filled"]
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"ok": True, "size": 3}) if script.startswith("(function (n, key") else real(script))
    assert {i["why"] for i in ui_api.Api().assistant_fill()["left"]} == {form_fill.FILE_REFUSED}, "the page holds a file of another size: not believed"
    monkeypatch.setattr(chrome, "run", lambda script: json.dumps({"moved": True}) if script.startswith("(function (n, key") else real(script))
    out = ui_api.Api().assistant_fill()
    assert out["ok"] is False and "tab changed" in out["msg"]

    def gone(script):
        if script.startswith("(function (key, part, url)"):
            raise chrome.ChromeError(chrome.NOT_RUNNING)
        return real(script)
    monkeypatch.setattr(chrome, "run", gone)
    assert ui_api.Api().assistant_fill() == {"ok": False, "action": "fill", "msg": chrome.NOT_RUNNING}


FILE_JOBS = [{"id": "vt", "title": "Junior Tester", "company": "Vantor", "status": "found", "url": "https://board.example/offer/905", "description": "",
              "tailored_cv_file": "CV_Vantor_Junior_Tester.docx", "cover_letter_file": "Letter_Vantor.docx"},
             {"id": "nw", "title": "Junior Analyst", "company": "Northwind", "status": "found", "url": "https://board.example/offer/771", "description": ""}]
FILES = {"tailored_cvs/CV_Vantor_Junior_Tester.docx": 5000, "tailored_cvs/CV_Vantor_Junior_Tester.pdf": 330_000,
         "cover_letters/Letter_Vantor.docx": 4100, "cover_letters/Letter_Vantor.pdf": 61_000}


def test_area_the_cv_and_the_letter_reach_a_real_page_whole():
    """The form of the report: file fields drawn by the page (a box and a button, the real field hidden), at an address that is not
    the posting's, with a title that names nobody. The job is read from the words of the page; its files arrive byte for byte."""
    out = _area("files.html", jobs=FILE_JOBS, files=FILES)
    result, got = out["result"], out["kept"]
    assert result["ok"] and result["job_id"] == "vt" and result["guessed"], result
    cv, letter = _bytes("tailored_cvs/CV_Vantor_Junior_Tester.pdf", 330_000), _bytes("cover_letters/Letter_Vantor.pdf", 61_000)
    assert got["resume"] == {"name": "CV_Vantor_Junior_Tester.pdf", "size": len(cv), "type": "application/pdf", "sum": _sum(cv)}, "sent in three pieces, whole on arrival"
    assert got["other"] == {"name": "Letter_Vantor.pdf", "size": len(letter), "type": "application/pdf", "sum": _sum(letter)}
    assert set(got) == {"resume", "other"} and out["state"]["more"] == 0 and out["state"]["photo"] == 0 and out["state"]["scan"] == 0
    assert out["filled"]["Attach your Resume (supported formats: png, jpeg, jpg, pdf, doc, docx, txt)"]["value"] == "CV_Vantor_Junior_Tester.pdf" and out["filled"]["Attach your Attachments (supported formats: png, jpeg, jpg, pdf, doc, docx, txt)"]["value"] == "Letter_Vantor.pdf"
    assert out["left"] == {"More documents": form_fill.FILE_OTHER, "Your photo": form_fill.FILE,
                           "CV (scanned)": form_fill.FILE_FORMAT.format(accept="image/*", name="CV_Vantor_Junior_Tester.pdf")}
    assert out["state"]["fn"] == "Alex" and "2 files attached" in result["say"]


def test_area_waits_until_the_page_has_read_the_files():
    """#143: the letter had not reached the page when the test read what the page kept (KeyError 'other' on a slow runner).
    The page counts the files it still reads, and the state is read only when it has none left."""
    out = _area("files.html", jobs=FILE_JOBS, files=FILES, slow_read=1500)
    assert set(out["kept"]) == {"resume", "other"}, out["kept"]
    assert out["kept"]["other"]["size"] == len(_bytes("cover_letters/Letter_Vantor.pdf", 61_000)), "whole, not a part"
    assert out["state_tries"] > 1, "the first reads found the page still busy, and the area waited"


def test_area_no_file_leaves_the_app_for_a_form_of_an_unknown_job():
    out = _area("files.html", jobs=FILE_JOBS[1:], files=FILES)
    assert out["result"]["ok"] and out["result"]["job_id"] == "" and out["kept"] == {}
    assert out["left"]["Attach your Resume (supported formats: png, jpeg, jpg, pdf, doc, docx, txt)"] == form_fill.FILE_NO_JOB and out["left"]["Attach your Attachments (supported formats: png, jpeg, jpg, pdf, doc, docx, txt)"] == form_fill.FILE_NO_JOB
    assert out["state"]["resume"] == 0 and out["state"]["fn"] == "Alex", "your details are yours whatever the job; its documents are not"


def test_area_lists_drawn_around_a_text_box_on_a_browser_that_is_not_in_front():
    """From a real application form: three fields nobody could name (the page's own unseen boxes under its lists), a list that
    did not open because the browser was behind the app, and a list that already showed its answer beside its box."""
    out = _area("selects.html")
    result = out["result"]
    assert result["ok"], result
    assert not any(label.startswith("Field ") for label in out["left"]), "a box the page hides from screen readers is not a field of the form"
    assert out["menus"] == {"s1": "Czech Republic +420", "s2": "Yes", "s4": "Czech Republic"}, "opened by the word of entering, and by the arrow key"
    assert "s3" not in out["opened"] and result["kept"] == 1, "Location shows Prague beside its box: it has its answer"
    assert out["filled"]["Country*"]["value"] == "Czech Republic +420" and out["filled"]["Country of residence"]["value"] == "Czech Republic"
    assert out["left"] == {} and out["state"]["fn"] == "Alex"


# ── when you can start: said once in About you ──────────────────────────────
@pytest.mark.parametrize("said, day, worked", [
    ("2026-11-01", date(2026, 11, 1), False), ("1.11.2026", date(2026, 11, 1), False), ("01/11/2026", date(2026, 11, 1), False),
    ("1 November 2026", date(2026, 11, 1), False), ("from 1st of Nov 2026", date(2026, 11, 1), False), ("November 1, 2026", date(2026, 11, 1), False),
    ("November 2026", date(2026, 11, 1), True), ("immediately", date(2026, 10, 10), True), ("ASAP", date(2026, 10, 10), True),
    ("one month", date(2026, 11, 10), True), ("after 2 weeks' notice", date(2026, 10, 24), True), ("3 months", date(2027, 1, 10), True),
    ("in 10 days", date(2026, 10, 20), True), ("a month", date(2026, 11, 10), True),
    ("", None, False), ("when we agree", None, False), ("1.9.2026", None, False), ("31.11.2026", None, False), ("2026-13-01", None, False)])
def test_what_you_wrote_about_starting_is_turned_into_a_day(said, day, worked):
    assert form_fill.start_day(said, date(2026, 10, 10)) == (day, worked), "a day that has passed, or that does not exist, is not a start date"
    assert form_fill.start_day("one month", date(2027, 1, 31)) == (date(2027, 2, 28), True), "a month from 31 January is the last day of February"


def test_when_you_can_start_goes_into_text_fields_and_date_pickers():
    today = date.today()
    fields = [_field("Earliest start date", kind="date", n=1), _field("Available from", kind="month", n=2), _field("Availability", n=3),
              _field("When can you start?", n=4), _field("Date of birth", kind="date", n=6),
              _field("Start date", kind="date", n=7), _field("End date", kind="date", n=8), _field("Start date", kind="date", n=9), _field("Company", n=10),
              _field("Earliest start date", kind="date", n=11, filled=True), _field("Phone", n=12, filled=True), _field("Email", n=13, filled=True),
              _field("City", n=14, filled=True), _field("Start date", kind="date", n=5)]
    todo = form_fill.plan(fields, {**MINE, "start": "one month"}, has_job=True)
    day = form_fill.start_day("one month")[0]
    assert day > today and [(i["n"], i["value"]) for i in todo["fill"]] == [(1, day.isoformat()), (2, day.isoformat()[:7]), (3, "one month"), (4, "one month"), (5, day.isoformat())]
    assert todo["fill"][0]["check"] == form_fill.START_CHECK.format(text="one month") and todo["fill"][2].get("check", "") == "", "a worked-out date is marked; your own words are not"
    left = {i["label"]: i["why"] for i in todo["left"]}
    assert left["Date of birth"] == form_fill.PRIVATE and left["Start date"] == form_fill.DATE and left["End date"] == form_fill.DATE, \
        "a start date with an end date or an employer beside it is a job's, not yours"
    assert not todo["ask"], "nothing is sent to Claude for what you already said"
    exact = form_fill.plan(fields[:1], {**MINE, "start": f"1 January {today.year + 1}"})["fill"][0]
    assert exact["value"] == f"{today.year + 1}-01-01" and exact["check"] == ""
    vague = form_fill.plan(fields[:4], {**MINE, "start": "when we agree"}, has_job=True)
    assert [i["why"] for i in vague["left"]] == [form_fill.START_NO_DATE.format(text="when we agree")] * 2 and [i["value"] for i in vague["fill"]] == ["when we agree"] * 2
    none = form_fill.plan(fields[:4], MINE, has_job=True)
    assert [i["why"] for i in none["left"]] == [form_fill.START_UNKNOWN] * 3, "a date picker and a short field: you are told where to say it once"
    assert [q["label"] for q in none["ask"]] == ["When can you start?"], "a question is still drafted from your CV and facts, as before"


def test_the_start_date_comes_from_options(isolate, monkeypatch):
    store.save_jobs([_job()])
    details.save(MINE)
    api = ui_api.Api()
    assert api.save_options({"about_start": "1 March 2031"})["ok"]
    ran = _browser(monkeypatch, [_field("First name", n=1), _field("Earliest start date", kind="date", n=2), _field("Available from", n=3)])
    out = api.assistant_fill()
    filled = {i["label"]: i["value"] for i in out["filled"]}
    assert filled == {"First name": "Alex", "Earliest start date": "2031-03-01", "Available from": "1 March 2031"} and not out["left"]
    assert details.load().get("start") is None and "start" not in details.empty(), "it stays an option: My details is not given a second place for it"
    _ = ran


@pytest.mark.parametrize("phone, country, entry, code", [
    ("+420 123 456 789", "Czechia", "Czech Republic 🇨🇿 +420", "+420"), ("+1 684 555 0100", "", "American Samoa 🇦🇸 +1684", "+1684"),
    ("+1 212 555 0100", "United States", "United States 🇺🇸 +1", "+1"), ("+1 212 555 0100", "Canada", "Canada 🇨🇦 +1", "+1"),
    ("+1 212 555 0100", "", "", ""), ("+1 212 555 0100", "Czechia", "", ""), ("123 456 789", "Czechia", "", ""), ("+999 123 456 789", "Czechia", "", ""),
    ("+420", "Czechia", "", ""), ("", "Czechia", "", "")])
def test_the_country_code_of_your_number_is_found_in_a_list_of_codes(phone, country, entry, code):
    options = ["Select...", "American Samoa 🇦🇸 +1684", "Canada 🇨🇦 +1", "Czech Republic 🇨🇿 +420", "Slovakia 🇸🇰 +421", "United States 🇺🇸 +1"]
    assert form_fill.code_option(options, phone, country) == (entry, code), "the longest code; among countries that share one, yours; else none"


def test_a_number_beside_a_list_of_codes_goes_in_without_its_code():
    assert form_fill.national("+420 123 456 789", "+420") == "123 456 789" and form_fill.national("+420-123456789", "+420") == "123456789"
    assert form_fill.national("123 456 789", "+420") == "123 456 789" and form_fill.national("+420 123 456 789", "") == "+420 123 456 789"
    codes = ["Select..."] + [f"Land {n} +{n}" for n in range(30, 45)] + ["Czech Republic +420"]
    plain = _field("Country", kind="select", options=["Select...", "Austria", "Czech Republic", "Germany"] + [f"Land {n}" for n in range(12)])
    assert form_fill.is_code_list(_field("Code", kind="select", options=codes)) and not form_fill.is_code_list(plain)
    assert not form_fill.is_code_list(_field("Code", options=codes)), "a text field is not a list"
    fields = [_field("Mobile", kind="select", options=codes, n=1), _field("Mobile", n=2), _field("City", n=3), _field("Phone", n=4)]
    todo = form_fill.plan(fields, MINE)
    assert [(i["n"], i["value"]) for i in todo["fill"]][:2] == [(1, "Czech Republic +420"), (2, "123 456 789")]
    assert next(i["value"] for i in todo["fill"] if i["n"] == 4) == MINE["phone"], "a phone field with no list beside it gets the whole number, as before"
    shown = form_fill.plan([{**fields[0], "filled": True, "code": "+420"}, fields[1]], MINE)
    assert [(i["n"], i["value"], i.get("check", "")) for i in shown["fill"]] == [(2, "123 456 789", "")], "the list already shows your code: only the number"
    other = form_fill.plan([{**fields[0], "filled": True, "code": "+43"}, fields[1]], MINE)
    assert [(i["value"], i["check"]) for i in other["fill"]] == [(MINE["phone"], form_fill.PHONE_CODE)]
    none = form_fill.plan(fields[:2], {**MINE, "phone": "+999 123 456 789"})
    assert none["left"] == [{"label": "Mobile", "why": form_fill.NO_CODE}] and none["fill"][0]["check"] == form_fill.PHONE_CODE
    local = form_fill.plan(fields[:2], {**MINE, "phone": "123 456 789"})
    assert [i["n"] for i in local["fill"]] == [2] and local["fill"][0]["value"] == "123 456 789", "a number without a code says nothing about the list"


def test_file_fields_with_no_words_are_one_line_not_one_each():
    """A real applicant system keeps two unseen file fields at the end of the page, both called "afile", behind its "Select file"
    buttons. They were reported as two fields nobody could make sense of."""
    fields = [_field("", kind="file", name="afile", n=1), _field("", kind="file", name="afile", n=2), _field("Photo", kind="file", n=3)]
    todo = form_fill.plan(fields, MINE)
    assert todo["left"] == [{"label": "Files", "why": form_fill.FILE_BUTTON}, {"label": "Photo", "why": form_fill.FILE}] and not todo["attach"]
    assert form_fill.FILE_BUTTON in form_fill.FILE_REASONS, "the button that shows your files in Finder is offered for it"


# ── inside a job's row: its own place, its own description, dates split into boxes (a real form, 10 October 2026) ──
WORK = [{"employer": "Northwind", "title": "Junior analyst", "start": "03/2023", "end": "", "current": True, "location": "Brno, Czechia",
         "description": "Built SQL reports for the finance team\nAutomated the monthly close in Python"},
        {"employer": "Old Mill", "title": "Intern", "start": "09/2020", "end": "2021", "current": False, "location": "", "description": ""}]


def test_a_jobs_place_and_description_are_the_jobs_own_not_yours_and_not_a_question():
    """Reported from a real form: "Location" inside Work Experience 1 got the person's own city, and "Role Description" got an
    answer drafted by Claude about the person in general. Both belong to the job and are in the CV."""
    mine = {**MINE, "experience": WORK}
    fields = [_field("City", n=1), _field("Job Title", n=2), _field("Company", n=3), _field("Location", n=4),
              _field("I currently work here", kind="checkbox", n=5), _field("Role Description", kind="textarea", n=6),
              _field("Job Title", n=7), _field("Company", n=8), _field("Location", n=9), _field("Role Description", kind="textarea", n=10),
              _field("School", n=11), _field("Location", n=12), _field("Describe your studies", kind="textarea", n=13),
              _field("Email", n=14), _field("Phone", n=15), _field("Postcode", n=16), _field("LinkedIn", n=17), _field("GitHub", n=18),
              _field("Location", n=19), _field("Why do you want this role? Tell us in a few lines", kind="textarea", n=20)]
    todo = form_fill.plan(fields, mine, has_job=True)
    got = {i["n"]: i["value"] for i in todo["fill"]}
    assert got[1] == "Brno" and got[19] == "Brno, Czechia", "your own city, before the jobs and well after them"
    assert (got[2], got[3], got[4]) == ("Junior analyst", "Northwind", "Brno, Czechia") and got[6] == WORK[0]["description"]
    assert (got[7], got[8]) == ("Intern", "Old Mill") and 9 not in got and 10 not in got, "the second job has neither: left, not filled with the first job's or yours"
    left = {i["label"]: i["why"] for i in todo["left"]}
    assert "Where it was" in left["Location"] or left["Location"] == form_fill.ROW_PLACE
    assert "What you did there" in left["Role Description"] and left["Describe your studies"] == form_fill.ROW_WORDS
    assert [q["label"] for q in todo["ask"]] == ["Why do you want this role? Tell us in a few lines"], "only a real open question goes to Claude"
    assert [t["n"] for t in todo["tick"]] == [5]
    short = form_fill.plan([_field("Company", n=1), _field("Role Description", kind="textarea", n=2, most=20)], mine)
    assert "20 characters" in short["left"][0]["why"], "a description longer than the box is not cut silently"


@pytest.mark.parametrize("part, when, value, why", [
    ("month", "03/2023", "03", ""), ("year", "03/2023", "2023", ""), ("year", "2021", "2021", ""), ("month", "2021", "", form_fill.NO_MONTH),
    ("day", "03/2023", "", form_fill.DATE), ("month", "", "", ""), ("month", "3/2023", "03", "")])
def test_one_box_of_a_split_date_gets_its_part(part, when, value, why):
    assert form_fill.part_for(part, when) == (value, why)


def test_a_date_split_into_a_month_box_and_a_year_box_is_named_by_its_pair():
    box = lambda label, part, group, n: _field(label, n=n, part=part, group=group)      # noqa: E731
    assert form_fill.classify(box("Month", "month", "From*", 1)) == ("row_start", "") and form_fill.classify(box("Year", "year", "To*", 1)) == ("row_end", "")
    assert form_fill.classify(box("Month", "month", "Date of birth", 1)) == ("", form_fill.PRIVATE) or form_fill.classify(box("Month", "month", "Date of birth", 1))[0] == ""
    assert form_fill.classify(box("Year", "year", "Earliest start", 1)) == ("", form_fill.DATE) and form_fill.classify(box("Year", "year", "", 1)) == ("", form_fill.DATE)
    mine = {**MINE, "experience": WORK}
    fields = [_field("Company", n=1), box("Month", "month", "From*", 2), box("Year", "year", "From*", 3), box("Month", "month", "To*", 4), box("Year", "year", "To*", 5),
              _field("Company", n=6), box("Month", "month", "From*", 7), box("Year", "year", "From*", 8), box("Month", "month", "To*", 9), box("Year", "year", "To*", 10)]
    todo = form_fill.plan(fields, mine)
    assert {i["n"]: i["value"] for i in todo["fill"]} == {1: "Northwind", 2: "03", 3: "2023", 6: "Old Mill", 7: "09", 8: "2020", 10: "2021"}, \
        "a job that goes on has no end; a year without a month fills the year box only"
    assert [(i["label"], i["why"]) for i in todo["left"]] == [("Month", form_fill.NO_MONTH)]


def test_area_a_work_experience_page_gets_each_jobs_own_place_dates_and_description():
    out = _area("experience.html", job_id="vt", details={**MINE, "experience": WORK, "education": SCHOOLS},
                answers={"Why do you want to work at Northwind?": ["Because of your SQL reports.", ""]})
    state, result = out["state"], out["result"]
    assert result["ok"], result
    assert (state["t1"], state["c1"], state["l1"]) == ("Junior analyst", "Northwind", "Brno, Czechia") and state["mycity"] == "Brno"
    assert state["d1"] == WORK[0]["description"], "what the CV says under that job, with its line breaks, not a drafted answer"
    assert (state["f1m"], state["f1y"], state["e1m"], state["e1y"]) == ("03", "2023", "", "") and state["now1"] is True, "the job goes on: no end, the box ticked"
    assert (state["t2"], state["c2"], state["l2"], state["d2"]) == ("Intern", "Old Mill", "", "") and state["now2"] is False
    assert (state["f2m"], state["f2y"], state["e2m"], state["e2y"]) == ("09", "2020", "", "2021")
    assert state["s1"] == SCHOOLS[0]["school"] and state["sl1"] == "", "where the school was is not known: left, not your own city"
    assert out["asked"] == ["Why do you want to work at Northwind?"] and state["why"] == "Because of your SQL reports."
    assert out["sent"] is False and out["clicked"] is False


# ── languages: which ones you speak and how well, row by row (a real form, 10 October 2026) ──
SPOKEN = [{"language": "English", "level": "Fluent"}, {"language": "Ukrainian", "level": "Native"}, {"language": "Czech", "level": "Basic"}]
SCALE = ["Select One", "1 - Beginner", "2 - Intermediate", "3 - Advanced", "4 - Fluent"]


def test_languages_and_their_levels_are_checked_like_every_other_list():
    clean, problem = details.check({**MINE, "languages": [{"language": "  english ", "level": "fluent"}, {"language": "Ukrainian", "level": ""},
                                                          {"language": "", "level": ""}]})
    assert problem == {} and clean["languages"] == [{"language": "english", "level": "Fluent"}, {"language": "Ukrainian", "level": ""}]
    for rows, where, words in (([{"language": "English", "level": "very good"}], "languages.0.level", "Native, Fluent, Advanced, Intermediate, Basic"),
                               ([{"language": "", "level": "Native"}], "languages.0.language", "is missing"),
                               ([{"language": "C++", "level": ""}], "languages.0.language", "in letters"),
                               ([{"language": "English", "level": ""}, {"language": "ENGLISH", "level": "Basic"}], "languages.1.language", "twice"),
                               ([{"language": "x" * 41, "level": ""}], "languages.0.language", "the most is 40"), ("English", "languages", "as a list")):
        clean, problem = details.check({**MINE, "languages": rows})
        assert clean == {} and problem["field"] == where and words in problem["msg"], rows
    assert details.any_given({**details.empty(), "languages": SPOKEN}) and "- Language: English (Fluent)" in details.facts({**details.empty(), "languages": SPOKEN})


@pytest.mark.parametrize("level, options, entry", [
    ("Native", SCALE, "4 - Fluent"), ("Fluent", SCALE, "4 - Fluent"), ("Advanced", SCALE, "3 - Advanced"), ("Intermediate", SCALE, "2 - Intermediate"),
    ("Basic", SCALE, "1 - Beginner"), ("Native", ["Basic", "Native or bilingual", "Fluent"], "Native or bilingual"),
    ("Native", ["Elementary", "Limited working", "Professional working", "Full professional"], ""),
    ("Fluent", ["Elementary", "Limited working", "Professional working", "Full professional"], "Full professional"),
    ("Intermediate", ["Beginner", "Pre-intermediate", "Intermediate", "Upper-Intermediate", "Advanced"], "Intermediate"),
    ("Advanced", ["A1", "A2", "B1", "B2", "C1", "C2"], "C1"), ("Native", ["A1", "A2", "B1", "B2", "C1", "C2"], "C2"), ("Basic", ["A1", "A2", "B1"], "A2"),
    ("Fluent", ["1", "2", "3", "4", "5"], ""), ("Fluent", [], ""), ("Superb", SCALE, ""), ("", SCALE, "")])
def test_a_level_is_found_in_the_forms_own_words_or_left(level, options, entry):
    """Asked for with the feature: when a form has no entry for Native, Fluent is the next best. A scale of bare numbers says nothing: left."""
    assert form_fill.level_option(options, level) == entry


def test_a_language_is_found_in_a_list_by_its_name():
    options = ["Select One", "Czech", "English", "English (US)", "Russian", "Ukrainian (Українська)"]
    assert form_fill.language_option(options, "english") == "English" and form_fill.language_option(options, "Ukrainian") == "Ukrainian (Українська)"
    assert form_fill.language_option(options, "Polish") == "" and form_fill.language_option(options, "") == ""
    assert form_fill.language_option(["English (UK)", "English (US)"], "English") == "", "two entries could be meant: you choose"


def test_languages_go_into_their_rows_and_nothing_is_guessed():
    mine = {**MINE, "languages": SPOKEN}
    row = lambda n: [_field("Language*", kind="select", n=n, options=["Select One", "Czech", "English", "Russian", "Ukrainian"]),        # noqa: E731
                     _field("I am fluent in this language.", kind="checkbox", n=n + 1), _field("Comprehension*", kind="select", n=n + 2, options=SCALE),
                     _field("Overall*", kind="select", n=n + 3, options=SCALE), _field("Reading*", kind="select", n=n + 4, options=SCALE),
                     _field("Speaking*", kind="select", n=n + 5, options=SCALE), _field("Writing*", kind="select", n=n + 6, options=SCALE)]
    fields = [_field("First name", n=1)] + row(10) + row(20) + row(30) + row(40) + [_field("Preferred language of communication", kind="select", n=50, options=["English", "Czech"]),
                                                                                     ] + [_field(f"Note {k}", n=51 + k, filled=True) for k in range(8)] + [
        _field("Level", kind="select", n=60, options=SCALE)]
    todo = form_fill.plan(fields, mine)
    got = {i["n"]: i["value"] for i in todo["fill"]}
    assert (got[10], got[12], got[13], got[14], got[15], got[16]) == ("English", "4 - Fluent", "4 - Fluent", "4 - Fluent", "4 - Fluent", "4 - Fluent")
    assert (got[20], got[22], got[26]) == ("Ukrainian", "4 - Fluent", "4 - Fluent"), "no entry for Native: Fluent"
    assert (got[30], got[32]) == ("Czech", "1 - Beginner") and not any(40 <= n < 50 for n in got)
    assert sorted(t["n"] for t in todo["tick"]) == [11, 21], "fluent is ticked for Fluent and Native, never for Basic"
    assert next(i for i in todo["fill"] if i["n"] == 12)["check"] == form_fill.LEVEL_CHECK.format(level="Fluent") and "check" not in next(i for i in todo["fill"] if i["n"] == 10)
    left = [(i["label"], i["why"]) for i in todo["left"]]
    assert ("Language*", form_fill.MORE_LANGUAGES.format(have="3 languages")) in left and len([1 for label, _why in left if label != "Language*"]) == 5
    assert [c["label"] for c in todo["choose"]] == ["Preferred language of communication", "Level"], "a question about languages is not a row of yours; a level far from any language is a plain choice"
    assert todo["rows"]["languages"] == 4
    none = form_fill.plan(row(10), MINE)
    assert none["left"][0]["why"] == form_fill.NO_DETAIL.format(what="languages") and not none["fill"] and not none["tick"]
    unsure = form_fill.plan(row(10), {**MINE, "languages": [{"language": "Polish", "level": ""}]})
    whys = [i["why"] for i in unsure["left"]]
    assert whys[0] == form_fill.NO_LANGUAGE.format(language="Polish") and whys[1] == form_fill.NO_LEVEL.format(language="Polish") and not unsure["tick"]
    drawn = form_fill.plan([_field("Language*", kind="menu", n=1), _field("Overall*", kind="menu", n=2)], mine)
    assert [(c["what"], c["value"], c["kind"]) for c in drawn["choose"]] == [("lang_name", "English", "menu"), ("lang_level", "Fluent", "menu")]
    assert form_choices.settle({"what": "lang_level", "value": "Native", "options": SCALE, "kind": "menu"}, mine, None) == "4 - Fluent"
    assert form_choices.settle({"what": "lang_name", "value": "Ukrainian", "options": ["English", "Ukrainian"], "kind": "menu"}, mine, None) == "Ukrainian"
    assert form_fill.add_kind("Add another language") == "languages" and form_fill.add_kind("Add language and submit") == ""
    assert form_fill.classify(_field("I am fluent in this language.", kind="checkbox"))[0] == "fluent_box"
    assert form_fill.classify(_field("I currently work here", kind="checkbox"))[0] == "current_box"


def test_area_a_languages_page_gets_your_languages_their_levels_and_the_fluent_box():
    out = _area("languages.html", details={**MINE, "languages": SPOKEN})
    state, result = out["state"], out["result"]
    assert result["ok"], result
    text = lambda key: state[key]                                                    # noqa: E731
    assert (text("language1"), text("overall1"), text("comprehension1"), text("writing1")) == ("3", "4", "4", "4") and state["fluent1"] is True, "English, Fluent"
    assert (text("language2"), text("overall2"), text("reading2")) == ("10", "4", "4") and state["fluent2"] is True, "Ukrainian, Native: the form's best entry is Fluent"
    assert out["menus"] == {"language3": "Czech", "comprehension3": "1 - Beginner", "overall3": "1 - Beginner", "reading3": "1 - Beginner",
                            "speaking3": "1 - Beginner", "writing3": "1 - Beginner"}, "the third block is menus the page draws: opened and chosen the same way"
    assert state["fluent3"] is False and state["agree"] is False, "not fluent in Czech; and a box that agrees to something is never ticked"
    assert out["chosen"] == [], "nothing about your languages was asked of Claude"
    assert out["left"] == {} and out["sent"] is False and out["clicked"] is False


# ── found by reading the assistant's modules line by line (10 October 2026) ─
def test_the_review_names_a_long_list_by_the_words_beside_it():
    """The review before sending read a field's name the old way: for a list of 250 countries whose label is only written beside
    it, the entries crowded the label out and the review listed it under the page's inner name ("field_17")."""
    fields = form_fill.review_answer(_in_page(form_fill.REVIEW, page="lists.html")[0])["fields"]
    names = [f["label"] for f in fields]
    assert "Country of residence*:" in names and "Country (already chosen)" in names and "field_17" not in names
    taken = next(f for f in fields if f["label"] == "Country (already chosen)")
    assert taken["value"] == "Germany" and taken["filled"] and not next(f for f in fields if f["label"] == "Country of residence*:")["filled"]


def test_an_action_claude_names_in_the_wrong_shape_is_dropped_not_a_crash():
    ids = {"nw1"}
    odd = {"say": "Here.", "actions": [{"name": ["open"], "args": {"job": "nw1"}}, {"name": "open", "args": {"job": "nw1", "what": ["cv"]}},
                                       {"name": "set_status", "args": {"job": "nw1", "status": ["waiting"]}},
                                       {"name": "set_date", "args": {"job": "nw1", "day": "2026-11-02", "kind": {"a": 1}}}, "open", None]}
    got = assistant_brain.check(odd, ids)
    assert [(a["name"], a["args"].get("what"), a["args"].get("kind")) for a in got["actions"]] == [("open", "job", None), ("set_date", None, "interview")]
    assert got["dropped"] is True and got["say"] == "Here."


def test_a_right_to_work_question_about_another_country_is_never_answered_for_you(monkeypatch):
    """From a real form: the job was in Prague, the questions asked about the United Kingdom. What you said about your right to
    work is about your own country, so nothing settles the answer for another one, whatever a model would choose."""
    mine = {**MINE, "country": "Czechia"}
    for label, country in (("Are you currently legally authorized to work in United Kingdom for any employer?", "United Kingdom"),
                           ("If selected, will you be able to provide evidence of your right to work in United Kingdom by your start date?", "United Kingdom"),
                           ("Do you require visa sponsorship to work in Germany?", "Germany"),
                           ("Do you have the right to work in the Czech Republic?", ""), ("Will you now or in the future require sponsorship?", ""),
                           ("Have you lived in Germany?", ""), ("Which country do you live in: Germany or Austria?", "")):
        assert form_choices.another_country(label, mine) == country, label
    assert form_choices.another_country("Are you authorized to work in United Kingdom?", {**MINE, "country": "United Kingdom"}) == ""
    monkeypatch.setattr(config, "search_country", lambda: "")
    monkeypatch.setattr(config, "ui_settings", lambda: {})
    assert form_choices.another_country("Are you authorized to work in United Kingdom?", {**MINE, "country": ""}) == "", "your country is not known: nothing is assumed"
    asked = [{"n": 1, "kind": "select", "label": "Are you currently legally authorized to work in United Kingdom for any employer?", "options": ["Yes", "No"]},
             {"n": 2, "kind": "select", "label": "Do you have the right to work in the Czech Republic?", "options": ["Yes", "No"]},
             {"n": 3, "kind": "select", "label": "Will you submit to a background check?", "options": ["Yes", "No"]}]
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: {"choices": [{"n": 1, "answer": "No"}, {"n": 2, "answer": "Yes"}, {"n": [3], "answer": "Yes"},
                                                                               {"n": 3, "answer": ["Yes"]}, {"n": 3, "answer": None}]})
    assert form_choices.decide(asked, CV, mine, None) == {2: "Yes"}, "the question about another country stays open, and so does an answer in the wrong shape"


def test_one_saved_value_that_no_longer_passes_does_not_blank_my_details(isolate):
    """Found by reading the code: when anything in the saved file failed a check, all of My details was read as empty. The page
    then showed blank fields, and the next Save would have written them over everything."""
    import json as _json
    saved = {**FULL, "languages": [{"language": "English", "level": "Fluent"}, {"language": "Ukrainian", "level": "mother tongue"}],
             "email": "not an email", "experience": JOBS + [{"employer": "", "title": "Ghost", "start": "", "end": ""}]}
    vault.write_text(details.path(), _json.dumps(saved))
    got = details.load()
    assert got["first_name"] == "Alex" and got["phone"] == MINE["phone"] and got["email"] == "", "only the value that is wrong is left out"
    assert got["experience"] == JOBS and got["education"] == SCHOOLS, "a list keeps its good rows"
    assert got["languages"] == [{"language": "English", "level": "Fluent"}] and got["salary_amount"] == 60000
    vault.write_text(details.path(), "[1, 2]")
    assert details.load() == details.empty(), "a file that is not details at all is still read as none"
    assert details.save(FULL)["ok"] and details.load()["email"] == MINE["email"]


def test_a_phone_code_menu_uses_the_one_code_rule_and_your_country():
    """The menus a page draws itself had their own copy of the rule and took the first "+1" for a Canadian number."""
    from jobhelper import form_choices
    menu = {"what": "phone", "options": ["United States (+1)", "Canada (+1)", "Czechia (+420)"]}
    assert form_choices.settle(menu, {"phone": "+1 416 555 0100", "country": "Canada"}, None) == "Canada (+1)"
    assert form_choices.settle(menu, {"phone": "+420 601 234 567", "country": "Czechia"}, None) == "Czechia (+420)"
    assert form_choices.settle(menu, {"phone": "601 234 567"}, None) == ""                     # no code in the number: nothing chosen


def test_the_form_limits_and_the_unfilled_rule_live_in_one_place():
    from jobhelper import answer_memory, assistant, form_answers, form_fill
    assert assistant.MAX_ANSWER is form_answers.MAX_ANSWER and answer_memory.MAX_ANSWER is form_answers.MAX_ANSWER
    assert assistant.MAX_QUESTION is form_answers.MAX_QUESTION
    assert form_answers.unfilled("I can start on [date].") and not form_answers.unfilled("I can start [soon")
    assert assistant.check_answer("When can you start?", "On [date].")["field"] == "answer"
    assert form_fill.RowDate("3/2023").mm == "03" and form_fill.RowDate("2023").month == 0 and not form_fill.RowDate("")
    assert form_fill.RowDate("13/2023").month == 0                                      # not a month: only the year is known


def test_the_assistant_writes_en_dashes_by_the_one_rule():
    from jobhelper import assistant_brain, cv_tailor
    assert assistant_brain.en_dashes is cv_tailor.en_dashes
    assert assistant_brain.check({"say": "Yes — it is open.", "actions": []}, set())["say"] == "Yes – it is open."


def test_the_assistant_is_told_the_date_kinds_the_planner_accepts(monkeypatch):
    """One list of kinds: the prompt names planner.KINDS, so a kind Claude picks is one set_date can save."""
    from jobhelper import assistant_brain, planner
    seen = []
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: seen.append(prompt) or {"say": "ok", "actions": []})
    assistant_brain.decide("hello", [], [], [], "", "")
    assert '"kind": ' + " | ".join(f'"{kind}"' for kind in planner.KINDS) in seen[0]


def test_the_assistant_sees_a_letters_open_notes_and_the_rule_for_ready(monkeypatch):
    """#145 A1: asked "Is my letter ready to send?", the assistant said yes for a letter with an invented employer and a
    claim warning, because its job rows had no column for the letter's notes."""
    from jobhelper import assistant_brain, cover_letter
    noted = {**store.new_job(id="gx1", title="Platform Engineer", company="Northwind Traders", location="Brno"), "status": "letter_ready",
             "cover_letter_file": "Northwind.docx", "letter_check": ["Kubernetes", "AWS"], "letter_invented": ["Globex Corporation"]}
    clean = {**store.new_job(id="cl1", title="Data Analyst", company="Contoso", location="Brno"), "status": "letter_ready",
             "cover_letter_file": "Contoso.docx"}
    stale = {**store.new_job(id="st1", title="Tester", company="Fabrikam", location="Brno"), "status": "found", "letter_check": ["Selenium"]}
    seen = []
    monkeypatch.setattr(llm, "ask_json", lambda prompt, **kw: seen.append((prompt, kw.get("system", ""))) or {"say": "ok", "actions": []})
    assistant_brain.decide("Is my letter for this job ready to send?", [noted, clean, stale], [], [], "", "", context_job=noted)
    prompt, system = seen[0]
    rows = {line.split(" | ")[0]: line for line in prompt.splitlines() if line.startswith(("gx1 |", "cl1 |", "st1 |"))}
    assert rows["gx1"].endswith("posting terms the CV does not back: Kubernetes, AWS; an employer the CV does not name: Globex Corporation")
    assert rows["cl1"].endswith("| none"), "a letter with no open note"
    assert rows["st1"].endswith("| no letter"), "no letter written: never read as ready, and a stale note is not shown"
    assert "documents | letter notes):" in prompt
    assert 'ready to send only when its "letter notes" say none' in system
    assert cover_letter.LetterNotes.stored(noted)["letter_invented"] == ["Globex Corporation"]
    cv_only = {**clean, "cover_letter_file": "", "tailored_cv_file": "Contoso_CV.docx"}
    assert cover_letter.LetterNotes.open_text(cv_only) == "no letter", "an adapted CV alone is no letter"
    long_cut = {**clean, "letter_cut": ["I led the\nmigration of " + "every service " * 20]}
    text = cover_letter.LetterNotes.open_text(long_cut)
    assert "\n" not in text and len(text) < 160, "each note is one short line"
    odd = {**clean, "letter_check": ["", "Kafka | Spark"]}
    assert cover_letter.LetterNotes.open_text(odd) == "posting terms the CV does not back: Kafka / Spark", "no empty term, no extra column"


@pytest.mark.parametrize("label", ["Keep me up to date about similar jobs", "I currently require visa sponsorship",
                                   "I have a current driving licence", "I will present original documents", "I currently live in the EU",
                                   "Notify me of new jobs", "I agree to the terms",
                                   "I currently work here and authorize you to contact my employer",
                                   "I am fluent in this language and accept being contacted", "Non-native speaker",
                                   "I currently work here and all the details above are correct", "Valid until present",
                                   "This is my current employer, please do not call them", "I do not currently work here",
                                   "Do you currently work here?", "I am not a native speaker", "I work for the government",
                                   "I work for myself", "I currently work at one of your clients", "I work at a startup"])
def test_only_the_two_kinds_of_tick_box_are_ever_ticked(label):
    """Loose words ("current", "present", "to date") ticked boxes that ask for something else."""
    assert form_fill.classify(_field(label, kind="checkbox"))[0] == "", label
    fields = [_field("Company", n=1), _field("Job title", n=2), _field(label, kind="checkbox", n=3)]
    assert form_fill.plan(fields, {**FULL, "experience": [dict(JOBS[1])]})["tick"] == [], "the job goes on, but this box is not about it"
    for kept in ("I currently work here", "Current", "Present *", "I am still working here", "This is my current job", "I am fluent in this language",
                 "Currently working here", "I currently work at this company", "Current job", "Currently employed", "I currently work here (required)",
                 "I currently work for this company", "Currently working", "I am fluent in this language.",
                 "I work here now", "I work here currently", "I am currently employed here", "Native speaker"):
        assert form_fill.classify(_field(kept, kind="checkbox"))[0] in ("current_box", "fluent_box"), kept
    for script in (form_fill.READ, form_fill.CHOOSE):                  # the page reads the same words, never a copy of them
        assert form_fill.CURRENT_BOX_WORDS in script and form_fill.NEVER_TICK_WORDS in script


@pytest.mark.parametrize("field", [
    _field("Referee phone", kind="tel"), _field("Reference email", kind="email"), _field("Phone of your manager", kind="tel"),
    _field("Name of your spouse", auto="name"), _field("Next of kin name"), _field("Parent or guardian name"),
    _field("Current salary"), _field("Last drawn salary"), _field("Are you available to work weekends?"),
    _field("Company address"), _field("Previous employer address"), _field("Spouse name"), _field("Partner's full name"),
    _field("Brother name"), _field("Beneficiary name"), _field("Contact name"), _field("Sibling phone", kind="tel"),
    _field("Guarantor email", kind="email"), _field("Work address"), _field("Company website"), _field("Colleague name"),
    _field("Mentor name"), _field("Maiden name"), _field("Colleague's email", kind="email"),
    _field("Type your full name to sign electronically"), _field("Signature")])
def test_a_field_about_someone_or_something_else_never_gets_your_value(field):
    """"Referee phone" got your phone, "Name of your spouse" your name, "Current salary" the pay you ask for."""
    what, _why = form_fill.classify(field)
    assert what not in ("phone", "email", "full_name", "first_name", "last_name", "salary", "start", "employer", "street"), (field["label"], what)
    todo = form_fill.plan([{**field, "n": 1}], {**FULL, "start": "2026-12-01"})
    assert all(f.get("kind") != "detail" for f in todo["fill"]), todo["fill"]
    assert form_fill.classify(_field("Phone", kind="tel"))[0] == "phone" and form_fill.classify(_field("Expected salary"))[0] == "salary"
    if re.search(r"referee|reference|manager|spouse|kin|parent|partner|brother|beneficiary|contact|sibling|guarantor|colleague|mentor|sign",
                 field["label"], re.I):
        assert what != "guess", "Claude is not asked to copy your words into a field about somebody else"


@pytest.mark.parametrize("field, what", [
    (_field("Email address", kind="email", name="username"), "email"), (_field("First name", name="user_name"), "first_name"),
    (_field("Location", name="schoolLocation-1"), "location"), (_field("Email", kind="email", id="login"), "email"),
    (_field("Email", kind="email", hint="We will contact you about this position"), "email"),
    (_field("Phone", kind="tel", hint="Our recruiter may call you"), "phone"),
    (_field("Expected salary", hint="Compared to your current salary"), "salary"),
    (_field("City", hint="Where you live now, not the office"), "city")])
def test_what_the_label_says_wins_over_the_pages_inner_names_and_its_hint(field, what):
    """Whose value a field asks for is read from its label: a hint that mentions a recruiter or your current salary
    does not make your own email or the salary you ask for somebody else's."""
    assert form_fill.classify(field)[0] == what
    assert form_fill._OTHER_PERSON.search("mother tongue") is None, "a language field, not a person"


def test_current_employer_is_never_an_old_job():
    finished = {**FULL, "experience": [dict(JOBS[0])]}
    todo = form_fill.plan([_field("Current employer", n=1), _field("Current job title", n=2)], finished)
    assert not todo["fill"] and {i["why"] for i in todo["left"]} == {form_fill.NO_CURRENT_JOB}
    goes_on = form_fill.plan([_field("Current employer", n=1)], FULL)
    assert goes_on["fill"][0]["value"] == "Northwind", "a job that goes on is the current one"
    newest = form_fill.plan([_field("Current or most recent employer", n=1)], finished)
    assert newest["fill"][0]["value"] == "Old Mill", "\"or most recent\": the newest job when none goes on"


def test_a_stop_while_attaching_still_reports_what_was_filled(isolate, tmp_path, monkeypatch):
    """Chrome went away while the CV was on its way: the fields already filled were not said, and no reminder came."""
    _with_files(tmp_path)
    _browser(monkeypatch, [_field("First name", n=1), _field("Resume", kind="file", n=2)])
    real = chrome.run

    def gone(script):
        if script.startswith("(function (key, part, url)"):
            raise chrome.ChromeError(chrome.NOT_RUNNING)
        return real(script)
    monkeypatch.setattr(chrome, "run", gone)
    out = ui_api.Api().assistant_fill()
    assert out["ok"] is True and out["stopped"] == chrome.NOT_RUNNING and "Then I stopped" in out["say"]
    assert [f["label"] for f in out["filled"]] == ["First name"]
    assert {i["label"]: i["why"] for i in out["left"]} == {"Resume": form_run.FormFillRun.NOT_REACHED}, "the file it never reached is named"
    assert store.load_jobs()[0].get("form_filled"), "the reminder to mark it applied still comes"


def test_a_file_never_goes_to_a_page_that_is_not_the_form(isolate, tmp_path, monkeypatch):
    piece = form_fill.put_scripts("__jobhelper_k", b"cv", "https://elsewhere.example/")[0]
    assert _in_page(piece)[0] == "moved", "another page gets no piece of the CV"
    _with_files(tmp_path)
    _browser(monkeypatch, [_field("Resume", kind="file", n=1)])
    real = chrome.run

    def switched(script):
        if script.startswith("(function (key, part, url)"):
            return "moved"
        return real(script)
    monkeypatch.setattr(chrome, "run", switched)
    out = ui_api.Api().assistant_fill()
    assert out["ok"] is False and "tab changed" in out["msg"]
    # the CV went in, then the tab changed before the letter: the CV is still reported
    _browser(monkeypatch, [_field("First name", n=1), _field("Resume", kind="file", n=2), _field("Cover letter", kind="file", n=3)])
    real, puts = chrome.run, []

    def moved_later(script):
        if script.startswith("(function (key, part, url)"):
            key = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")[0]
            if key not in puts:
                puts.append(key)
            if len(puts) > 1:
                return "moved"
        return real(script)
    monkeypatch.setattr(chrome, "run", moved_later)
    out = ui_api.Api().assistant_fill()
    assert out["ok"] is True and "tab changed" in out["stopped"] and "Resume" in [f["label"] for f in out["filled"]]
    # the CV went in, then Chrome failed on the letter: the CV is still reported, the letter named as not reached
    puts.clear()

    def failed_later(script):
        if script.startswith("(function (key, part, url)"):
            key = json.loads("[" + script.rsplit("})(", 1)[1][:-1] + "]")[0]
            if key not in puts:
                puts.append(key)
            if len(puts) > 1:
                raise chrome.ChromeError(chrome.NOT_RUNNING)
        return real(script)
    monkeypatch.setattr(chrome, "run", failed_later)
    out = ui_api.Api().assistant_fill()
    assert out["ok"] is True and out["stopped"] == chrome.NOT_RUNNING and "Resume" in [f["label"] for f in out["filled"]]
    assert {i["label"]: i["why"] for i in out["left"]}.get("Cover letter") == form_run.FormFillRun.NOT_REACHED


@pytest.mark.parametrize("field", [
    _field("Full name", name="reference_name"), _field("Name", hint="Name of your referee"),
    _field("Name", name="emergency_contact_name"), _field("Name", hint="Supervisor's name"),
    _field("Country", kind="select", name="spouse_country", options=["Czechia", "Germany"])])
def test_a_persons_word_in_the_hint_or_inner_name_keeps_your_name_and_address_out(field):
    """A referee's block often says "Name" in the label and the person in the hint or the page's inner name."""
    assert form_fill.classify(field)[0] not in ("full_name", "first_name", "last_name", "country", "city", "street")
    assert form_fill.Field(field).detail() not in ("full_name", "country")


def test_words_that_only_look_private_or_personal_are_not():
    assert not form_fill._PRIVATE.search("current designation"), "a job title, not a signature"
    assert not form_fill._PRIVATE.search("design portfolio") and form_fill._PRIVATE.search("type your full name to confirm")
    assert form_fill.classify(_field("Type your full name to confirm"))[0] != "full_name", "a declaration you sign yourself"
    assert not form_fill._OTHER_PERSON.search("apparent experience")
    finished = {**FULL, "experience": [dict(JOBS[0])]}
    todo = form_fill.plan([_field("Employer", n=1, id="current_employer")], finished)
    assert todo["fill"] and todo["fill"][0]["value"] == "Old Mill", "the label decides, not the page's inner name"


def test_a_long_run_of_spaces_in_a_label_is_read_at_once():
    import time
    start = time.perf_counter()
    for words in (form_fill.CURRENT_BOX_WORDS, form_fill.FLUENT_WORDS):
        re.search(words, "i currently work here" + " " * 5000 + "x", re.IGNORECASE)
    assert time.perf_counter() - start < 1, "the end of the tick words must not try every way to split the spaces"
    assert "replace(/\\s+/g, ' ').trim().slice(0, 120)" in form_fill.CHOOSE, "CHOOSE reads a label as READ does"



def test_a_hint_about_contacts_sponsorship_or_signing_in_keeps_your_own_field():
    """Round-4 refusals: "contact_name", "visa sponsorship" or "sign in" do not make a field somebody else's."""
    assert form_fill.classify(_field("Full name", name="contact_name"))[0] == "full_name"
    assert form_fill.classify(_field("Country", kind="text", hint="Needed for visa sponsorship"))[0] == "country"
    assert form_fill.classify(_field("Full name", hint="Our recruiters read this"))[0] == "full_name"
    for field in (_field("Email", kind="email", name="sign_up_email"), _field("Email", kind="email", name="sign-in-email"),
                  _field("Email", kind="email", hint="We use it to sign you in")):
        assert form_fill.classify(field)[0] == "email", field
    assert form_fill.classify(_field("Type your full name to sign electronically"))[0] != "full_name"



def test_a_hint_or_inner_name_that_only_contains_a_person_word_keeps_your_field():
    assert form_fill.classify(_field("Country", kind="text", name="referral_country"))[0] == "country", "referral is not a referee"
    assert form_fill.classify(_field("City", hint="We share with partner companies"))[0] == "city"
    assert form_fill.classify(_field("Email", kind="email", hint="Re-enter email to confirm"))[0] == "email"


def test_a_briefing_line_that_ends_in_a_full_stop_gets_no_second_one(isolate, monkeypatch):
    from jobhelper import summary, textfmt
    monkeypatch.setattr(summary, "briefing_lines", lambda week: ["1 ready to send", "interview · Tailspin Toys s.r.o."])
    monkeypatch.setattr(summary, "nudges", lambda jobs, responses, now: [])
    assert ui_api.Api().assistant_briefing()["headline"] == "1 ready to send; interview · Tailspin Toys s.r.o."
    assert [textfmt.sentence(t) for t in ("Acme", "Acme s.r.o.", "Ready?", "Go!", "Acme  ", "")] == \
        ["Acme.", "Acme s.r.o.", "Ready?", "Go!", "Acme.", ""]
