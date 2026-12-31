"""Which application each stored reply is about.

A scan files a mail when it arrives, with what is known then. Later mails can show that it was about another
application: "your contract" names no role, and the offer it belongs to is read after it. `Filing.settle` looks at the
replies of a company together, whenever their steps are put on the applications. A reply you filed yourself stays
where you put it, also under none.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from . import db, email_client, store


class Filing:
    """The stored replies, oldest first, and the applications they are filed under."""

    def __init__(self, jobs: list[dict[str, Any]]) -> None:
        self._jobs = {j["id"]: j for j in jobs}
        self._replies = list(reversed(db.all_responses()))

    def settle(self) -> None:
        """File what has no application yet, then bring the mails about one offer together. Mutates the jobs only where
        a mail moved away; `agent5_responses.follow_replies` sets the other statuses from the replies."""
        self._file_loose()
        self._join_the_offer()
        for job_id in {r["moved_from"] for r in self._replies} & set(self._jobs):
            self._after_leaving(self._jobs[job_id])

    def _file_loose(self) -> None:
        """A reply filed under no application, or under one that is gone, belongs to the company's likeliest one. It is
        filed there once: asked again each time, one rejection closed one more waiting application at every scan."""
        for reply in self._replies:
            if reply["by_hand"] or reply["job_id"] in self._jobs:
                continue
            job = email_client.job_of_company(reply["company"] or "", list(self._jobs.values()), reply["role"] or "")
            if job:
                self._move(reply, job)

    def _join_the_offer(self) -> None:
        """When one application of a company has the offer that names its role, the company's mails without a role that
        were filed under another application go to it: the offers, and what came after that other one was rejected. A
        rejection never moves (it could close the offer), and nothing moves to an offer that was over by then."""
        offered = [self._jobs[job_id] for job_id in dict.fromkeys(
            r["job_id"] for r in self._replies if r["job_id"] in self._jobs and self._names_the_offer(r))]
        for reply in self._replies:
            job = self._jobs.get(reply["job_id"])
            if not job or not offered or job in offered or reply["by_hand"] or reply["stage"] == "rejection" \
                    or email_client.names_role(reply, job):
                continue
            there = [o for o in offered if email_client.surely_same_company(o["company"], job["company"])
                     and not self._offer_was_over(o, reply)]
            if len(there) == 1 and (reply["stage"] == "offer" or self._was_rejected(job, reply) and self._had_begun(there[0], reply)):
                self._move(reply, there[0])

    def _names_the_offer(self, reply: dict[str, Any]) -> bool:
        return reply["stage"] == "offer" and email_client.names_role(reply, self._jobs[reply["job_id"]])

    def _offer_was_over(self, job: dict[str, Any], reply: dict[str, Any]) -> bool:
        """Had the offer been withdrawn, or had you closed this application, when the reply came? What the company
        writes then is about something else."""
        offer = max((r for r in self._of(job) if self._names_the_offer(r)), key=_when)
        return any(r["stage"] == "rejection" and _when(offer) < _when(r) < _when(reply) for r in self._of(job)) \
            or job.get("status") != "offer" and store.set_by_hand_since(job, offer["received_date"]) \
            and not store.set_by_hand_since(job, reply["received_date"])

    def _was_rejected(self, job: dict[str, Any], reply: dict[str, Any]) -> bool:
        """Had this application been rejected when the reply came?"""
        return any(r["stage"] == "rejection" and _NO_DATE < _when(r) < _when(reply) for r in self._of(job))

    def _had_begun(self, job: dict[str, Any], reply: dict[str, Any]) -> bool:
        """Had the company written about this application before the reply?"""
        return any(_NO_DATE < _when(r) <= _when(reply) for r in self._of(job))

    def _after_leaving(self, job: dict[str, Any]) -> None:
        """What an application shows once the app took mails from it: without its last offer mail it has no offer, and
        without any mail it has no steps. Looked at on every pass, because a pass may work on a copy of the jobs that
        is never saved. A status you set yourself since stays."""
        left = [r["stage"] for r in self._of(job)]
        moved = [r for r in self._replies if r["moved_from"] == job["id"] != r["job_id"]]
        offers = [r for r in moved if r["stage"] == "offer"]
        if offers and "offer" not in left and job.get("status") == "offer" \
                and not any(store.set_by_hand_since(job, r["received_date"]) for r in offers):
            job["status"] = email_client.status_of(left)
        if moved and not left and job.get("stages_path"):
            job.update(stages_path="", result="", next_step="")

    def _of(self, job: dict[str, Any]) -> list[dict[str, Any]]:
        return [r for r in self._replies if r["job_id"] == job["id"]]

    def _move(self, reply: dict[str, Any], job: dict[str, Any]) -> None:
        db.set_response_job(reply["msg_id"], job["id"], moved_from=reply["job_id"] or "")
        reply.update(job_id=job["id"], moved_from=reply["job_id"] or "")


def _when(reply: dict[str, Any]) -> datetime:
    return db.received_at(reply["received_date"])


_NO_DATE = db.received_at("")
