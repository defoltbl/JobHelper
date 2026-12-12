"""Which tracked job a reply goes to when several fit (#146): for the same company and role, an application comes before
a lead, then the one furthest along and newest – wherever each one stands in the list. A longer company name on the
lead ("Acme Robotics s.r.o.") used to win over your application at "Acme"."""
import pytest

from jobhelper import email_client, store

SENDER, SUBJECT = "Acme Robotics <jobs@acme-robotics.example>", "Your application for QA Engineer"


def _both_orders(*jobs):
    return [list(jobs), list(reversed(jobs))]


@pytest.mark.parametrize("jobs", _both_orders(
    store.new_job(id="lead", title="QA Engineer", company="Acme Robotics s.r.o.", status="found", last_update="2026-11-20"),
    store.new_job(id="applied", title="QA Engineer", company="Acme", status="waiting", last_update="2026-10-01")))
def test_a_reply_goes_to_the_application_not_to_a_lead_at_the_same_company_and_role(jobs):
    assert email_client.match_job(SENDER, SUBJECT, "", jobs)["id"] == "applied"
    assert email_client.job_of_company("Acme Robotics", jobs)["id"] == "applied"
    assert email_client.job_of_company("Acme", jobs)["id"] == "applied"


@pytest.mark.parametrize("jobs", _both_orders(
    store.new_job(id="waiting", title="QA Engineer", company="Acme", status="waiting", last_update="2026-11-20"),
    store.new_job(id="interview", title="QA Engineer", company="Acme Robotics", status="interview", last_update="2026-10-01")))
def test_of_two_applications_the_one_furthest_along_wins(jobs):
    assert email_client.match_job(SENDER, SUBJECT, "", jobs)["id"] == "interview"
    assert email_client.job_of_company("Acme", jobs)["id"] == "interview"


@pytest.mark.parametrize("jobs", _both_orders(
    store.new_job(id="older", title="QA Engineer", company="Acme", status="waiting", last_update="2026-10-01"),
    store.new_job(id="newer", title="QA Engineer", company="Acme", status="waiting", last_update="2026-11-20")))
def test_of_two_applications_as_far_along_the_newest_wins(jobs):
    assert email_client.match_job(SENDER, SUBJECT, "", jobs)["id"] == "newer"
    assert email_client.job_of_company("Acme", jobs)["id"] == "newer"


def test_the_role_in_the_subject_still_decides_before_the_kind_of_job():
    jobs = [store.new_job(id="applied", title="Data Analyst", company="Acme", status="waiting"),
            store.new_job(id="lead", title="QA Engineer", company="Acme Robotics s.r.o.", status="found")]
    assert email_client.match_job(SENDER, SUBJECT, "", jobs)["id"] == "lead"


def test_a_lead_is_still_found_when_it_is_the_only_job_there():
    jobs = [store.new_job(id="lead", title="QA Engineer", company="Acme Robotics s.r.o.", status="found"),
            store.new_job(id="other", title="QA Engineer", company="Globex", status="waiting")]
    assert email_client.match_job(SENDER, SUBJECT, "", jobs)["id"] == "lead"
    assert email_client.job_of_company("Acme", jobs)["id"] == "lead"
    assert email_client.job_of_company("Initech", jobs) is None


@pytest.mark.parametrize("jobs", _both_orders(
    store.new_job(id="red-hat", title="QA Engineer", company="Red Hat", status="found", last_update="2026-10-01"),
    store.new_job(id="red-bull", title="QA Engineer", company="Red Bull Racing", status="waiting", last_update="2026-11-20")))
def test_a_company_that_only_shares_one_word_is_not_the_same_company(jobs):
    # one shared word ("Red") is not one company: the application at Red Bull Racing must not take a Red Hat reply
    assert email_client.match_job("Red Hat <jobs@redhat.com>", "Update on your application", "", jobs)["id"] == "red-hat"
    assert email_client.job_of_company("Red Hat", jobs)["id"] == "red-hat"


def test_many_jobs_at_one_company_compare_each_company_name_once(monkeypatch):
    calls = []
    rule = email_client.surely_same_company
    monkeypatch.setattr(email_client, "surely_same_company", lambda a, b: calls.append((a, b)) or rule(a, b))
    jobs = [store.new_job(id=f"lead-{n}", title="QA Engineer", company="Acme Robotics s.r.o.", status="found")
            for n in range(1000)]
    jobs.append(store.new_job(id="applied", title="QA Engineer", company="Acme", status="waiting"))
    assert email_client.match_job(SENDER, SUBJECT, "", jobs)["id"] == "applied"
    assert len(calls) <= 4                              # two names, each against each – not each job against each
