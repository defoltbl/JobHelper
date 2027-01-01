"""Whether a text written in the person's voice claims more than their CV shows, and whether it talks
about them instead of as them. One check for the cover letter, the form answers and the interview
preparation (and the adapted CV's "never claim" terms), so the rules cannot drift apart.

A technology the CV cannot back up may be named as the employer's platform, as a wish ("I would like to
work with …") or, in an interview, as an honest bridge ("I have not used X; the closest I have done is …"),
never as something already done.
"""
from __future__ import annotations

import bisect
import re
from dataclasses import dataclass

from . import keywords

# A sentence that admits a gap (a cover letter sells strengths only).
GAP = re.compile(
    r"\b(not yet|have not|haven't|do not have|don't have|lack(s|ing)?|gaps?|honest(ly)?|limited|"
    r"unfamiliar|despite|although|no experience|little experience|never (used|worked))\b", re.IGNORECASE)
# A forward-looking wish: naming a technology this way is not a claim. Its "-ing" forms open a sentence too ("Hoping to
# learn Spark, …"), and "aspiring" says what someone is not yet ("an aspiring Kafka engineer", #142).
WISH = re.compile(r"\b(would like|would love|keen|look(ing)? forward|looking to|want(ing)? to|eager|hop(e|ing) to|"
                  r"excited to|wish(ing)? to|aim(ing)? to|motivated to|aspir(e|es|ing))\b", re.IGNORECASE)
# A clause that describes a team as it works now ("a team where we use Kafka"), not the candidate's own work: present
# tense only, so "a team where we built Kafka pipelines" is still a claim (#82). It ends at the next "I" or "but" (a
# claim may start there) as well as at a stop.
_TEAM_CLAUSE = re.compile(r"\bwhere\s+we\s+(?:use|run|work|build|deploy|manage|have|are|love|value)\b"
                          r"(?:(?!\b(?:I|but)\b)[^.;,])*", re.IGNORECASE)
# Wording that claims hands-on experience.
# "lead with" / "lead by" is a manner, not leading a project (#82). A team clause ("a team where we use Kafka") is taken
# out before this is asked (_TEAM_CLAUSE). "I wrote" and "I have written" are read by _work, which knows "I wrote to you" is
# the letter (#113, #131).
# Its verbs of work also say a claim after "and" in a first-person sentence ("… and use Kafka daily": _works_now).
_CLAIM_VERBS = (r"work(ed)?|use[ds]?|built|build|"
                r"deploy(ed)?|ran|run|administer(ed)?|manage[ds]?|configure[ds]?|operate[ds]?|maintain(ed)?|"
                r"set up|automate[ds]?|implemented?|develop(ed)?|lead(?!\s+(?:with|by)\b)|led|design(ed)?|create[ds]?|"
                r"deliver(ed)?|migrate[ds]?|own(ed)?")
_CLAIM_VERB = re.compile(_CLAIM_VERBS, re.IGNORECASE)
CLAIM = re.compile(
    r"\b(I|I've|we)\s+(have\s+|also\s+|regularly\s+|currently\s+)*(" + _CLAIM_VERBS + r")\b|"
    r"\bhaving\s+(?:built|used|worked|deployed|run|written|developed|designed|created|maintained|led|delivered|migrated)\b|"
    r"\b(experience(d)? (with|in)|hands-on|proficient|skilled|familiar with|expertise|background in|"
    r"knowledge of|my work with)\b", re.IGNORECASE)
# Work done, said with any verb in the past tense ("I scheduled", "we reconciled", "I gave CPR"): CLAIM's verbs are a fixed
# list, and a letter can claim a tool with any other (#78). Verbs of seeing, wanting, learning about or joining are no
# claim of the work itself (_NOT_DONE); a few say work or learning by what they act on (_BY_OBJECT, #113). "used" is
# too short for the "-ed" pattern, so it is named (#113). A form with "re" is done again ("rebuilt", "rewrote": #131).
_PAST = (r"[a-z]{3,}ed|(?:re)?(?:used|gave|made|wrote|written|drew|drove|held|kept|taught|sold|brought|fed|ran|led|built|done|"
         r"troubleshot|cut|put)")
_PAST_WORD = re.compile(_PAST)
# Where a wish ends: the next "I" or "we" (a new claim may start there), "but", a semicolon, or a clause about what was
# done ("eager to learn Spark, having built Kafka pipelines": #82). An "-ing" word after a comma goes on with the wish:
# "I would love to join you, building Kafka pipelines".
_WISH_ENDS = r"\b(?:I|I've|I'm|[Ww]e|but)\b|;|,\s*(?:having|after|since|while)\b|$"
_WISH_END = r".*?(?=" + _WISH_ENDS + r")"
# A wish that opens a sentence without a subject ("Eager to learn Spark, …") ends at a comma before a past form in lower
# case too: the past form says what the same person did ("…, built Kafka pipelines", #142). After a subject a past form
# there can only be in a list of adjectives, which goes on with the wish ("I would love to build reliable, automated Kafka
# pipelines"), as does a list after an "-ing" word ("Keen to join a growing, distributed team").
# shortcut: an opening wish with such a list ("Keen to work on large, distributed Kafka systems") still ends at it; tell an
# adjective from a verb only if a letter shows one.
_OPENING_WISH_END = (r".*?(?=" + _WISH_ENDS + r"|(?<!ing),\s*(?-i:(?:[a-z]+ly\s+)?(?:" + _PAST + r"))\b)")
# "took" is a verb of work only before "over" or "on" and what was taken (_took_work), so it is named here, not in _PAST.
_DONE = re.compile(r"\b(?:I|I've|we)\s+(?:have\s+|also\s+|then\s+|once\s+|\w+ly\s+)*(" + _PAST + r"|took)\b"
                   r"|\b(?:I'm|I am|I've been|I have been|we're|we've been|we have been)\s+(?:\w+ly\s+)?([a-z]{2,}ing)\b",
                   re.IGNORECASE)
# Words that only look like an "-ing" verb of work: they join what follows like a preposition ("services including Kafka",
# #142, #143).
_ING_PREPOSITIONS = frozenset("regarding concerning including according excluding pending".split())
_NOT_DONE = frozenset({"noticed", "noted", "learned", "wanted", "hoped", "liked", "loved", "enjoyed",
                       "decided", "discovered", "realised", "realized", "followed", "watched", "admired",
                       "appreciated", "considered", "wondered", "mentioned", "attended", "researched", "studied", "started",
                       "joined", "talked", "asked", "believed", "expected", "missed", "lacked", "visited", "needed",
                       "interested", "excited", "impressed", "pleased", "delighted", "inspired", "intrigued", "reached",
                       "discussed", "contacted", "confirmed", "graduated", "explored",
                       "subscribed", "registered", "signed", "presented",
                       # the letter's own frame: "I attached my CV", "Enclosed is …"
                       "attached", "received", "stumbled", "enclosed", "forwarded",
                       "submitting", "attaching", "enclosing", "responding", "addressing", "contacting", "sending",
                       # what someone is doing now that is no work done: "I'm looking forward to", "I'm learning Kafka"
                       "looking", "hoping", "learning", "planning", "applying", "writing", "reaching", "studying", "going",
                       "trying", "wondering", "thinking", "considering", "following", "reading",
                       # a sentence that opens with how someone feels or where something is: "Based in Prague, …" (#113)
                       "fascinated", "based", "located", "thrilled", "motivated", "honoured", "honored", "humbled", "amazed",
                       "convinced", "detailed", "listed", "outlined", "described", "required", "requested", "preferred",
                       # seeing or hearing of something (#142)
                       "seeing", "hearing",
                       # words that only look like a past tense
                       "indeed", "speed", "proceed", "succeed", "exceed", "hundred"}) | _ING_PREPOSITIONS
# Verbs that are work or learning by what they act on: "I trained the team on Terraform" is work, "I trained in
# Terraform", "I completed a course in Kafka" and "I submitted my application" are not (#113); "I did Kafka migrations" is
# work, "I did a Kafka course" is not (#142); "I am taking over the Kafka platform" is work, "I am taking a class in Kafka"
# is not (#143: an "-ing" verb is judged by its past, _as_past).
_BY_OBJECT = frozenset("trained completed reviewed submitted spotted finished passed earned did took picked".split())
# Verbs of the letter's own frame by who they go to: "I wrote to you", "I emailed to your team", "I emailed you", "I phoned
# your office about the role" is the letter, "I wrote Kafka consumers" and "I wrote your Kafka connector about retries" are
# work (#113, #131). "sent" and "e-mailed" are no past form the walk reads (_PAST), so they are not here.
_TO_THEM = frozenset("wrote written emailed messaged phoned".split())
_LEARNING = frozenset("""course courses training trainings webinar webinars certificate certificates certification
    certifications class classes degree degrees bootcamp bootcamps workshop workshops tutorial tutorials exam exams lesson
    lessons lecture lectures diploma basics fundamentals""".split())         # "I picked up Kafka basics" (#149)
# the posting the text answers (the reader's own text), and the application itself
_POSTING = frozenset("posting vacancy advert advertisement ad listing description".split())
_APPLYING = _POSTING | frozenset("application cv résumé resume letter form documents opening role".split())
# what someone applies for or to as a candidate: "I applied for the role", "I applied to your company" (#113)
_APPLIED_TO = _APPLYING | frozenset("job jobs position positions company roles your".split())
# where the words a verb acts on end ("a course | in Kafka")
_PREPOSITIONS = frozenset("in on at for with about from to by of into using via during under over through across as like "
                          "before after".split())
_TOKEN = re.compile(r"[A-Za-z][A-Za-z'’-]*(?:\.[A-Za-z][A-Za-z'’-]*)*|[,;:.!?]")     # "Node.js" is one word (#131)
_SUBJECTS = frozenset("i i've i’ve i'm i’m we we've we’ve we're we’re".split())
_JOINERS = frozenset({"and", ",", "then"})
_STOPS = frozenset(".;:!?")


def _work(verb: str, acts_on: list[str], after: str, then: list[str], terms=()) -> bool:
    """Whether a verb said as done is work, by the verb and what it acts on (`acts_on`, up to `after`, the preposition
    or mark that ends it, and `then`, the words after that preposition). "your" and at most two words before "about"
    are the people the letter goes to ("your hiring team") unless they name one of `terms`, the ones the CV lacks
    ("your Kafka connector" is a thing worked on, #131)."""
    verb = verb.lower()
    if verb in _NOT_DONE:
        return False
    if verb == "applied":   # a method applied to work is work; applying with no object, or for a job, is not (#113)
        return bool(acts_on) and not (after in ("for", "to") and any(w in _APPLIED_TO for w in then))
    to_your = acts_on[:1] == ["your"] and len(acts_on) <= 3 and after == "about"
    if verb in _TO_THEM and (acts_on == ["you"] or (to_your and not any(mentions(" ".join(acts_on), t) for t in terms))
                             or (not acts_on and after == "to" and then[:1] in (["you"], ["your"]))):
        return False
    if verb not in _BY_OBJECT:
        return True
    if not acts_on:                   # "I trained in …" is learning; "took over" or "took on" the work is work (#143)
        return verb == "took" and after in ("over", "on")
    if acts_on[0] == "that" or "your" in acts_on:                   # "I spotted that …", "your posting"
        return False
    return not (any(w in _APPLYING for w in acts_on) or _a_lesson(acts_on, after))


def _a_lesson(acts_on: list[str], after: str) -> bool:
    """Whether what a verb acts on is a lesson: "a course | in Kafka", "an evening class", "a module | on Kafka"."""
    return any(w in _LEARNING for w in acts_on) or (acts_on[-1:] in (["module"], ["modules"]) and after in ("on", "in", "about", "of"))


def _words(tokens: list[str], i: int) -> tuple[list[str], int]:
    """The words from token `i` up to a preposition, a joiner, a stop or a new subject, and where they end. The subject
    ends them too, so a long run of clauses ("I noticed your I noticed your …") is read once, not once per verb (#131)."""
    words = []
    while i < len(tokens) and tokens[i] not in _JOINERS and not _ends_clause(tokens[i]) and tokens[i].lower() not in _PREPOSITIONS:
        words.append(tokens[i].lower())
        i += 1
    return words, i


def _acts_on(tokens: list[str], i: int) -> tuple[list[str], str, list[str]]:
    """The words from token `i` up to a preposition, a joiner or a stop, the token that ends them, and the words after
    that token when it is a preposition ("the role" in "applied last week | for | the role")."""
    words, i = _words(tokens, i)
    after = tokens[i].lower() if i < len(tokens) else ""
    return words, after, (_words(tokens, i + 1)[0] if after in _PREPOSITIONS else [])


def _ends_clause(token: str) -> bool:
    """A stop, or "I" or "we", who start a clause of their own."""
    return token in _STOPS or token.lower() in _SUBJECTS


def _took_work(tokens: list[str], i: int) -> bool:
    """Whether token `i` is the "took" of work taken over or on ("I took over the Kafka platform"): right after "over" or
    "on" comes a thing that _work reads as work, not a lesson ("took on a Kafka course"), a verb ("took on learning Kafka")
    or a clause of its own ("took over when …"), and it is no task told by a verb or a lesson after "to" or "of" ("the
    challenge to learn Kafka", "the job of running Kafka"). "I took a Kafka course" and "I took over from a colleague" are
    none."""
    if [t.lower() for t in tokens[i:i + 2]] not in (["took", "over"], ["took", "on"]):
        return False
    taken, after, then = _acts_on(tokens, i + 2)
    a_task = after == "to" or (after == "of" and any(_an_ing_verb(word) or word in _LEARNING for word in then))
    return bool(taken) and not (_an_ing_verb(taken[0]) or taken[0] in _OWN_CLAUSE or a_task) and \
        _work("took", taken, after, then)


def _clause(tokens: list[str], verb: str, i: int):
    """Each verb of one first-person clause, from `verb` (the first one, '' when it has no past form) and token `i` after
    it, with what it acts on: the verbs joined by "and", "," or "then" ("I sent events and built consumers"). It ends at a
    stop, at "I" or "we" (their own clause), and where a joiner leads to a new subject with its own verb ("and the team
    built"). Each token is read at most five times, so a long text stays linear."""
    while True:
        if verb:
            yield (verb, *_acts_on(tokens, i))
        while i < len(tokens) and tokens[i] not in _JOINERS:
            if _ends_clause(tokens[i]):
                return
            i += 1
        while i < len(tokens) and (tokens[i] in _JOINERS or tokens[i].endswith("ly") or tokens[i] == "also"):
            i += 1
        if i >= len(tokens):
            return
        if _PAST_WORD.fullmatch(tokens[i]) or _took_work(tokens, i):
            verb, i = tokens[i], i + 1
            continue
        verb = ""                                    # more of what the verb acts on, unless a new subject starts here
        while i < len(tokens) and tokens[i] not in _JOINERS:
            if _ends_clause(tokens[i]) or _PAST_WORD.fullmatch(tokens[i]):
                return
            i += 1


# the words that open a clause about the employer or its product after an opening phrase ("…, your team runs …")
_THEIRS = frozenset("your their its".split())
# a year in the opening phrase: "Founded in 1998, the firm …", "Opened in the 1990s, this agency …" (#113)
_YEAR = re.compile(r"\b(?:19|20)\d{2}s?\b")


def _describes_them(tokens: list[str], k: int, sentence: str, starts: list[int], terms=()) -> bool:
    """Whether the past participle at token `k` opens a phrase about the employer, its product or its posting, not work
    done (#113): a preposition follows it, and right after that preposition comes "your" or the posting ("Advertised on
    your careers page: …", "Published in the vacancy text: …"), or the clause after the phrase's comma starts with
    "your", "their" or "its" ("Hosted on Kubernetes, its storefront …"), or with "the" or "this" when the phrase holds a
    year ("Founded in 1998, the firm …"). `sentence` and `starts` (where each token starts) give the year, which is no
    token. A "your" later in the phrase is the candidate's work for them ("Worked with Kafka in your field", #113). The
    posting and the year count only when the phrase names none of `terms` (the ones the CV lacks): "Migrated to Kafka in
    2021, the team …" and "Worked on the listing pages for Kafka" are work done (#131).
    shortcut: an opening phrase about the product before "the" with no year ("Designed for scale, the platform is …")
    reads as a claim; add a rule only if letters show it often. A founding phrase that names a missing term ("Founded in
    2012 around Kafka, the startup …") reads as work too: a false alarm the owner accepted (15 Nov)."""
    if k + 1 >= len(tokens) or tokens[k + 1].lower() not in _PREPOSITIONS:
        return False
    end = next((i for i in range(k + 1, len(tokens)) if tokens[i] == "," or tokens[i] in _STOPS), len(tokens))
    phrase_end = starts[end] if end < len(tokens) else len(sentence)
    own = any(mentions(sentence[starts[k + 1]:phrase_end], term) for term in terms)
    head = [t.lower() for t in tokens[k + 2:min(end, k + 4)]]          # the first words after the preposition
    if head[:1] in (["the"], ["this"]):
        head = head[1:]
    if head[:1] == ["your"] or (head and head[0] in _POSTING and not own):
        return True
    if tokens[end:end + 1] != [","] or end + 1 >= len(tokens):
        return False
    then = tokens[end + 1].lower()
    return then in _THEIRS or (then in ("the", "this") and not own and bool(_YEAR.search(sentence, starts[k + 1], phrase_end)))


def _fragment(tokens: list[str], sentence: str, starts: list[int], terms=()) -> int:
    """Where the verb of a sentence that opens with one is ("Built pipelines in Kafka.", "Recently led a team"), or -1. A
    name that only looks like a verb is none when a verb or a possessive follows it ("Ahmed built", "Ahmed's"), or a
    comma without a verb after it ("Alfred, your CTO, …"). A participle that describes the employer is none either
    (_describes_them, which reads `terms`).
    shortcut: a name ending in "-ed" before another kind of verb ("Ahmed told me") still reads as work; add a list of
    names only if a letter shows one."""
    k = 0
    while k < len(tokens) and tokens[k] == ",":                 # a wish cut before it: "Eager to learn Spark, | built …" (#142)
        k += 1
    k += k < len(tokens) and tokens[k].lower().endswith("ly")
    if _took_work(tokens, k):                                   # never a participle, so it describes no employer
        return k
    if k >= len(tokens) or not _PAST_WORD.fullmatch(tokens[k].lower()):
        return -1
    after = tokens[k + 1:k + 3]
    if after and _PAST_WORD.fullmatch(after[0]):
        return -1
    if after[:1] == [","] and not (len(after) > 1 and _PAST_WORD.fullmatch(after[1])):
        return -1
    return -1 if _describes_them(tokens, k, sentence, starts, terms) else k


def _deeds(sentence: str, terms=()):
    """Each verb the sentence says as done by the person, with what it acts on: after "I" or "we" (_DONE), joined to one
    of those, or opening a sentence without a subject (the candidate's own: owner's decision on #113). An "-ing" verb after
    "I am" is judged by its past (_as_past: "I am attending a class" is no work, #143). `terms` are the ones the CV lacks
    (_describes_them)."""
    found = list(_TOKEN.finditer(sentence))
    tokens, starts = [m.group(0) for m in found], [m.start() for m in found]
    done = {}
    for m in _DONE.finditer(sentence):
        i = bisect.bisect_left(starts, m.end())
        if (m.group(1) or "").lower() != "took" or _took_work(tokens, i - 1):
            done[m.start()] = (m.group(1) or _as_past(m.group(2).lower()), i)
    k = _fragment(tokens, sentence, starts, terms)
    if k >= 0:
        yield from _clause(tokens, tokens[k], k + 1)
    for k, token in enumerate(tokens):
        if token.lower() in _SUBJECTS:
            skip = k + 2 if k + 1 < len(tokens) and tokens[k + 1] not in _JOINERS | _STOPS else k + 1
            yield from _clause(tokens, *done.get(starts[k], ("", skip)))


def _done(sentence: str, terms=()) -> bool:
    """Whether the sentence says, in the first person or as a fragment, that work was done (see _deeds and _work)."""
    return any(_work(*deed, terms) for deed in _deeds(sentence, terms))


# The verbs of learning in _NOT_DONE, by their past and their "-ing" form (_as_past keeps "learning" and "studying").
_LEARNS = frozenset("learned learning studied studying attended trained".split())


def learns(text: str, term: str) -> bool:
    """Whether `text` says the person learns or learned `term`, not that they worked with it (#143): a verb of learning
    names it ("I am learning Kafka", "I studied Kafka") or a lesson does ("I am taking an evening course in Kafka", "I
    completed a module on Kafka"), and the text (its wishes cut) shows no sign of work at all: no verb said as done is work
    ("I took a course in Kafka and ran its clusters"), no claiming wording (CLAIM), no statement of knowing, being or a
    duty (_stated), no "my Kafka pipelines" (_owned) and no work said in the present (_works_now: "… and use Kafka daily")."""
    said = unwished(text)
    deeds = list(_deeds(said))
    return (any((verb.lower() in _LEARNS or _a_lesson(acts_on, after)) and mentions(" ".join(acts_on + then), term)
                for verb, acts_on, after, then in deeds)
            and not (any(_work(*deed) for deed in deeds) or CLAIM.search(said) or _stated(said) or _owned(said, term)
                     or _works_now(said)))


# Present forms whose past is no "-ed" form, as _work reads them; the rest add "-ed" ("use" → "used", "study" → "studied").
_PRESENT_PAST = {"do": "did", "take": "took", "write": "wrote", "make": "made", "run": "ran", "lead": "led", "build": "built"}
_STILL = frozenset("also then still now".split())                         # and every word in "-ly"


def _present_past(verb: str) -> str:
    """The past form _work judges a present first-person verb by."""
    if verb in _PRESENT_PAST:
        return _PRESENT_PAST[verb]
    if verb.endswith("e"):
        return verb + "d"
    return verb[:-1] + "ied" if len(verb) > 2 and verb[-1] == "y" and verb[-2] not in "aeiou" else verb + "ed"


def _works_now(said: str) -> bool:
    """Whether a first-person sentence says work in the present or with "have" after a joiner, which _deeds (past forms and
    "I am …ing") does not read: right after "I" or "we" any verb in lower case that is no auxiliary (_FINITE, _BEING) and
    no verb of learning, seeing or feeling (_NOT_DONE) is judged by its past ("I run Kafka", "I take a class in Kafka" is
    learning); after "and", "," or "then" in such a sentence only a verb of CLAIM ("… and use it daily") or "have" and a
    past form ("… and have used Kafka") counts, since a noun can follow a joiner ("a course in Kafka and data").
    shortcut: another verb after a joiner ("… and process events with it") is not read; add it only if a letter shows one.
    Each token is read a few times at most."""
    tokens = [m.group(0) for m in _TOKEN.finditer(said)]
    lower = [t.lower() for t in tokens]
    first = False
    for k, word in enumerate(lower):
        if word in _STOPS:
            first = False
            continue
        by_subject = word in _SUBJECTS
        if not (by_subject or (first and word in _JOINERS)):
            continue
        first = True
        j = k + 1
        while j < len(lower) and (lower[j] in _STILL or lower[j].endswith("ly")):
            j += 1
        if j >= len(lower) or not tokens[j].isalpha() or not tokens[j].islower():
            continue
        verb = lower[j]
        if verb in ("have", "has") and j + 1 < len(lower) and _PAST_WORD.fullmatch(lower[j + 1]):
            if not by_subject and _work(lower[j + 1], *_acts_on(tokens, j + 2)):
                return True                                     # after "I", _deeds reads "I have used"
        elif not by_subject:
            if _CLAIM_VERB.fullmatch(verb):
                return True
        elif not (verb in _FINITE or verb in _BEING or verb in _NOT_DONE or _not_done(verb) or _PAST_WORD.fullmatch(verb)
                  or verb.endswith("ing")) and _work(_present_past(verb), *_acts_on(tokens, j + 1)):
            return True
    return False


# ── #142: knowing, being and a duty, said about a term ──
# Verbs of knowing or doing that CLAIM's list lacks, in the first person: "I know Kafka well", "I handle the Kafka side", "I
# specialise in SAP", "I did Kafka migrations". They claim only what they act on (_stated): "I know your team uses Kafka"
# claims nothing.
_KNOWS = frozenset("know knew understand handle specialise specialize did".split())
# A duty and the word before what it is over: "Responsible for …", "I took ownership of …", "I was in charge of …".
_DUTIES = {"responsible": "for", "accountable": "for", "responsibility": "for", "ownership": "of", "charge": "of", "care": "of"}
_BEING = frozenset("am are was were been".split())
_TAKES = frozenset("take takes took taken have has had".split())             # a duty taken on or had
_I = frozenset("i i'm i’m i've i’ve".split())
_I_AM = frozenset("i'm i’m we're we’re".split())
_ADVERBS = frozenset("also well very quite".split())                         # and every word in "-ly"
# What a statement acts on ends where a clause of its own starts ("I know that …", "… while learning Kafka") or where the
# speaker is acted on ("Managing a team taught me …").
_ME = frozenset("me us myself ourselves".split())
_OWN_CLAUSE = frozenset("that which who whom whose while when whereas because although though if unless until where how what "
                        "why whether but".split()) | _ME
# A verb of its own makes it a clause about something ("I know Kafka is central to you", "Managing expectations is key"), and
# the reader, another party or a "not" make it no claim ("I know your team uses Kafka", "I did not use Kafka").
_FINITE = frozenset("is are was were has have had do does did can could will would shall should may might must".split())
_NOT_ACTED = _FINITE | frozenset("you your yours they their them he she his her not never no without".split())
# After the comma of an opening phrase, these start another subject: "Using Kafka, the platform …".
_NEW_SUBJECT = frozenset("the this these those a an its their your his her our my".split())
# The words that open what a verb in "-s" acts on but never follow a plural noun a phrase acts on: an article or a
# possessive ("… takes a steady hand"; not "this", "these" or "those": "clusters this year", #143).
_DETERMINERS = _NEW_SUBJECT - {"this", "these", "those"}
# People new to a thing or fond of it, not doing it: "a Kafka fan", "a Kafka beginner". The doer of a verb of _NOT_DONE
# ("learner", "follower", "attendee") is none either (_a_doer).
_NOVICES = frozenset("fan enthusiast beginner newcomer novice newbie student member candidate applicant".split())


def _not_done(stem: str) -> bool:
    """Whether a verb's stem ("learn" of "learner", "lov" of "lover", "study") is a verb of _NOT_DONE in one of its forms."""
    return any(form in _NOT_DONE for form in (stem + "ed", stem + "d", stem[:-1] + "ied", stem + "ing"))


# The irregular pasts of the verbs _work's lists name ("did", "took"); every other one there ends in "-ed".
_IRREGULAR = {"doing": "did", "taking": "took"}


def _an_ing_verb(word: str) -> bool:
    """Whether a lower-case word has the shape of an "-ing" verb: a vowel before "-ing" ("string" and "thing" have none,
    "nothing" is no verb), and no preposition ("during", "using", "including")."""
    return (word.endswith("ing") and word.isalpha() and any(ch in "aeiouy" for ch in word[:-3]) and not word.endswith("thing")
            and word not in _PREPOSITIONS and word not in _ING_PREPOSITIONS)


def _as_past(ing: str) -> str:
    """How _work judges a lower-case "-ing" verb, in an opening phrase and after "I am" alike (#143): as itself when
    _NOT_DONE names it ("learning"), else as its past, by _IRREGULAR ("doing" → "did", "taking" → "took") or by its ending
    ("managing" → "managed", "studying" → "studied", "attending" → "attended")."""
    if ing in _IRREGULAR:
        return _IRREGULAR[ing]
    if ing in _NOT_DONE:
        return ing
    stem = ing[:-3]
    return stem[:-1] + "ied" if len(stem) > 2 and stem[-1] == "y" and stem[-2] not in "aeiou" else stem + "ed"


def _a_doer(noun: str) -> bool:
    """Whether the last word of "I am a …" names a person by what they do ("engineer", "expert", "lead", "specialist"), not
    by an interest or a start (_NOVICES) or by a verb of _NOT_DONE ("learner", "follower", "attendee")."""
    word = singular(noun)
    stem = re.sub(r"(?:er|or|ee)$", "", word)
    return word not in _NOVICES and not (stem != word and _not_done(stem))


def _in_clause(tokens: list[str], j: int) -> bool:
    """Whether token `j` is still in the clause a statement opens: no stop, no "I" or "we", and no comma before a new
    subject ("Using Kafka, | the platform …")."""
    return j < len(tokens) and not _ends_clause(tokens[j]) and not (
        tokens[j] == "," and j + 1 < len(tokens) and tokens[j + 1].lower() in _NEW_SUBJECT)


def _verb_in_s(tokens: list[str], i: int) -> bool:
    """Whether token `i` is a verb in "-s" after its subject, told by the word after it: a determiner (_DETERMINERS: "… takes
    a steady hand") or an "-ing" verb in lower case ("… means guarding every message", #143). A plural noun is followed by
    a preposition, a joiner, a stop, a clause of its own, "this" or "every" ("clusters since 2020", "clusters, I …",
    "workloads every night").
    shortcut: a plural noun before "a" or "the", or before an "-ing" verb of its own ("Processing Kafka events a second",
    "Running Kafka clusters serving shops"), reads as a verb, and a verb before a bare noun or an adjective ("… takes
    discipline", "… matters most") does not; tell them apart only if a letter shows one."""
    word = tokens[i]
    if len(word) < 4 or not (word.isalpha() and word.islower() and word.endswith("s")) or word.endswith(("ss", "us", "is")):
        return False
    then = tokens[i + 1] if i + 1 < len(tokens) else ""
    return then.lower() in _DETERMINERS or (then.islower() and _an_ing_verb(then))


def _has_a_verb(tokens: list[str], i: int) -> bool:
    """Whether the clause from token `i` holds a verb of its own: a finite one (_FINITE, "isn't"), also past a clause of its
    own ("the platforms on which our apps are deployed is …"), or one that acts on the speaker (_ME: "… matters to me").
    After a phrase that opens a sentence with an "-ing" word, such a verb makes the phrase its subject, which says what the
    work is, not that the person did it ("Managing expectations is key", "Running Kafka for a bank is demanding", #142).
    Each token is read once.
    A verb in "-s" counts after the first word, which is what the "-ing" word acts on (_verb_in_s: "Running Kafka at a bank
    means guarding …", but "Leading teams shipping …", #143). Each token is read once, and the one after it once more.
    shortcut: the verb of a clause of its own counts too, so "Managing Kafka clusters that are critical" is no claim;
    count only the main verb if a letter shows one (a clause's own verb is often no word of _FINITE: "systems that scale")."""
    first = i
    while _in_clause(tokens, i):
        word = tokens[i].lower()
        if word in _FINITE or word in _ME or word.endswith(("n't", "n’t")) or (i > first and _verb_in_s(tokens, i)):
            return True
        i += 1
    return False


def _object(tokens: list[str], i: int, whole: bool) -> tuple[int, int]:
    """The tokens a statement acts on, from token `i`, as a range: up to a stop, a new subject or a word of _OWN_CLAUSE,
    and, unless `whole` (a duty or an opening verb, which act on the rest of their clause), up to a preposition or a
    joiner. Empty when a word of _NOT_ACTED is in it. Each token is read once."""
    j = i
    while _in_clause(tokens, j) and tokens[j].lower() not in _OWN_CLAUSE and \
            (whole or (tokens[j].lower() not in _JOINERS and tokens[j].lower() not in _PREPOSITIONS)):
        j += 1
    acted = [t.lower() for t in tokens[i:j]]
    return (i, j) if acted and not any(w in _NOT_ACTED or w.endswith(("n't", "n’t")) for w in acted) else (i, i)


def _duty(lower: list[str], d: int) -> int:
    """Where what a duty from token `d` is over starts ("responsible for |", "in charge of |", "full ownership of |"), or 0."""
    if lower[d:d + 1] == ["in"]:
        d += 1
    elif d + 1 < len(lower) and lower[d + 1] in _DUTIES and lower[d] not in _NEW_SUBJECT and lower[d] not in _NOT_ACTED:
        d += 1                                                  # one word before the duty: "full", "sole", "good"
    return d + 2 if d + 1 < len(lower) and _DUTIES.get(lower[d]) == lower[d + 1] else 0


def _opening(tokens: list[str], lower: list[str], c: int, first: bool, last_subject: int, terms) -> tuple[int, int]:
    """What a clause that opens without a subject at token `c` acts on, CV style: a duty ("Responsible for …", "Took
    ownership of …"), an "-ing" verb of work judged by _work as its past form ("Managing Kafka clusters since 2020"; not
    "Looking forward", "Training in …", "Regarding"), "Having" and a past form, either of them not the subject of a verb
    after it (_has_a_verb: "Building Kafka platforms is engineering"), or "As a" / "Being a" and a role in a
    sentence that goes on in the first person ("As a Kafka engineer, I …"). An "-ing" word in capitals after the first word
    is a name ("Spring"), and one with no vowel before "-ing" is no verb ("String", "Thing")."""
    if c < len(lower) and lower[c].endswith("ly"):              # "Currently managing …"
        c += 1
    if c + 1 >= len(lower):
        return c, c
    word, then = lower[c], lower[c + 1]
    if word in ("as", "being") and then in ("a", "an"):
        i, j = _object(tokens, c + 2, False)
        return (i, j) if i < j < last_subject and _a_doer(lower[j - 1]) else (c, c)
    duty = _duty(lower, c + 1 if word in _TAKES else c)
    if duty:
        return _object(tokens, duty, True)
    if word == "having" and _PAST_WORD.fullmatch(then):         # "Having managed Kafka clusters, …"
        c, verb = c + 1, then
    elif _an_ing_verb(word) and word not in ("being", "having") and (first or tokens[c][0].islower()):
        verb = _as_past(word)               # "Knowing Kafka, …" is a claim, as "I know Kafka well" is (fix round of #143)
    else:
        return c, c
    if _has_a_verb(tokens, c + 1) or not _work(verb, *_acts_on(tokens, c + 1), terms):
        return c, c
    return _object(tokens, c + 1, True)


def _being(tokens: list[str], lower: list[str], b: int, by_i: bool, terms) -> tuple[int, int]:
    """What "I am", "we were" … from token `b` says the speaker is: in charge of something ("responsible for …", "in charge
    of …"), a role ("a Kafka engineer", said by "I" only), or versed in something (a past form of work before "in", "with"
    or "at": "well versed in SAP"; not "interested in Kafka" or "trained in Kafka")."""
    duty = _duty(lower, b)
    if duty:
        return _object(tokens, duty, True)
    if b + 1 >= len(lower):
        return b, b
    if lower[b] in ("a", "an", "the") and by_i:
        i, j = _object(tokens, b + 1, False)
        return (i, j) if i < j and _a_doer(lower[j - 1]) else (b, b)
    done = lower[b].rsplit("-", 1)[-1]                          # "well-versed", "self-taught"
    if _PAST_WORD.fullmatch(done) and lower[b + 1] in ("in", "with", "at") and \
            _work(done, [], lower[b + 1], _words(tokens, b + 2)[0], terms):
        return _object(tokens, b + 2, True)
    return b, b


def _first_person(tokens: list[str], lower: list[str], k: int, terms) -> tuple[int, int]:
    """What "I" or "we" at token `k` know, do, are or have taken on: "I know Kafka", "I handle …", "I did …", "I specialise in
    …", "I know how to …", and _being's forms, "I took care of …", "I had ownership of …"."""
    j = k + 1
    while j < len(lower) and (lower[j].endswith("ly") or lower[j] in _ADVERBS):
        j += 1
    if j + 1 < len(lower) and lower[j] in ("have", "has", "had") and lower[j + 1] in ("been", "taken"):
        j += 1                                                  # "I have been", "I have taken"
    if j >= len(lower):
        return k, k
    if lower[k] in _I_AM or lower[j] in _BEING:
        b = j if lower[k] in _I_AM else j + 1
        while b < len(lower) and (lower[b].endswith("ly") or lower[b] in _ADVERBS):
            b += 1
        return _being(tokens, lower, b, lower[k] in _I, terms)
    if lower[j] in _TAKES:
        duty = _duty(lower, j + 1)
        return _object(tokens, duty, True) if duty else (k, k)
    if lower[j] not in _KNOWS or (lower[j] == "did" and not _work("did", *_acts_on(tokens, j + 1), terms)):
        return k, k
    i = j + 1
    if lower[i:i + 2] == ["how", "to"]:                         # "I know how to run Kafka"
        i += 2
    elif i < len(lower) and lower[i] in _PREPOSITIONS:          # "I specialise in SAP"
        i += 1
    span = _object(tokens, i, False)
    return span if span[0] == span[1] or not _not_done(lower[span[0]]) else (k, k)   # "I did learn Kafka"


def _stated(said: str, terms=()) -> list[str]:
    """What each statement of knowing, being or a duty in a sentence (its wishes cut) acts on, as text (#142): "Kafka well"
    in "I know Kafka well", "Kafka engineer" in "I'm a Kafka engineer", "the Kafka clusters" in "Responsible for the Kafka
    clusters", "I took care of the Kafka clusters" or "Managing the Kafka clusters". A term claimed so must be in that text.
    A clause opens without a subject at the sentence's start, after a semicolon, and after a comma right behind "I" or "I
    am" (where a wish was cut: "I am eager to learn Spark, having built …"). Each token is read a few times at most."""
    found = list(_TOKEN.finditer(said))
    tokens, lower = [m.group(0) for m in found], [m.group(0).lower() for m in found]
    last_subject = max((k for k, w in enumerate(lower) if w in _SUBJECTS), default=-1)
    start = next((k for k, w in enumerate(lower) if w != ","), len(lower))
    spans = [_opening(tokens, lower, start, True, last_subject, terms)]
    for k, w in enumerate(lower):
        if w in _SUBJECTS:
            spans.append(_first_person(tokens, lower, k, terms))
        elif w == ";" or (w == "," and k and (lower[k - 1] in _SUBJECTS or (lower[k - 1] in _BEING and k > 1
                                                                            and lower[k - 2] in _SUBJECTS))):
            spans.append(_opening(tokens, lower, k + 1, False, last_subject, terms))
    return [said[found[i].start():found[j].start() if j < len(found) else len(said)] for i, j in spans if i < j]


# An honest bridge names the missing thing on purpose (in an interview that is the right answer).
HONEST = re.compile(r"\b(have not|haven't|do not have|don't have|not (?:yet )?(?:used|worked)|"
                    r"no (?:(?:professional|production|hands-on|commercial|prior|direct) )?experience|"
                    r"closest|would (?:get|learn|pick)|new to me|only (?:read|studied))\b", re.IGNORECASE)
FIRST_PERSON = re.compile(r"\b(?:I|my|me|I'm|I've)\b")


def unwished(sentence: str, wish: re.Pattern = WISH) -> str:
    """The sentence without its wishes and without a clause about a team as it works now: from each wish word to where
    the wish ends. "I have used Kafka and would like to learn Spark" keeps "I have used Kafka and"; a wish elsewhere in a
    sentence never hides a claim. The team clause goes first: a wish ends at its "we" and would leave "we use Kafka"
    without its "where" (#109)."""
    kept = _TEAM_CLAUSE.sub(" ", sentence)
    flags = (wish.flags & re.IGNORECASE) | re.DOTALL
    kept = re.sub(r"^\W*(?:\w+ly\s+)?(?:" + wish.pattern + ")" + _OPENING_WISH_END, " ", kept, count=1, flags=flags)
    return re.sub(f"(?:{wish.pattern}){_WISH_END}", " ", kept, flags=flags)


_SENTENCE_GAP = r"(?<=[.!?])(\s+)"


def sentences(text: str) -> list[str]:
    return [s for s in re.split(_SENTENCE_GAP, text or "")[::2] if s.strip()]


def mentions(text: str, term: str) -> bool:
    """Whether `text` names `term` as a whole word (case blind)."""
    return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(term)}(?![A-Za-z0-9])", text or "", re.IGNORECASE))


_INTEREST = re.compile(r"\b(?:interests?|passion|curiosity|enthusiasm|wish|goal|plans?|aim|hope)\b", re.IGNORECASE)


def _owned(text: str, term: str) -> bool:
    """Whether `text` speaks of `term` as the person's own: "my Kafka pipelines", "our streaming Kafka cluster". "My
    interest in Kafka" owns an interest, not Kafka (#82)."""
    return any(not _INTEREST.search(found.group(1)) for found in
               re.finditer(rf"\b(?:my|our)\s+((?:[\w-]+\s+){{0,2}}){re.escape(term)}(?![A-Za-z0-9])", text, re.IGNORECASE))


def names_candidate(text: str, first_name: str) -> bool:
    """Whether a text written as the person uses their own first name (it talks about them, not as them)."""
    return bool(first_name) and bool(re.search(rf"\b{re.escape(first_name)}\b", text or ""))


# A spoken language said with a level is a claim of it (owner's decision on #113): "I am fluent in German", "I speak
# English and German", "native German speaker", "German (C1)", "German at B2 level", "My German is at C1 level", "My
# German level is B2" (#131). Named any other way ("German
# clients", "German-speaking customers", "I worked with German clients") it is no claim of the language.
_LANGUAGE = r"[A-Z][a-z]++(?![\w'’-])"                     # any language a list names: "fluent in Spanish and German"
_LANGUAGE_LIST = _LANGUAGE + r"(?:\s*(?:,\s*(?:(?:and|or)\s+)?|(?:and|or|&)\s+)" + _LANGUAGE + r")*"
_LEVEL_BEFORE = (r"(?i:\b(?:fluent(?:ly)?|native|bilingual|speaks?|spoke|speaking|speaker|proficient|business[- ]level|"
                 r"working\s+knowledge|mother\s+tongue))\s+(?:(?i:in|of)\s+)?"
                 r"(?:(?i:fluent|native|good|basic|some|conversational|excellent|business[- ]level)\s+)?")
_LEVEL_AFTER = (r"(?:\s*\(\s*|\s*[:–-]\s*|\s+(?:(?i:is\s+my|is\s+at|is|at|level\s+is)\s+)?(?:(?i:an?)\s+)?(?:(?i:level)\s+)?)"
                r"(?:[ABC][12]\b|(?i:native|fluent(?:ly)?|bilingual|business[- ]level|proficient|mother\s+tongue|speaker)\b)")
_SPOKEN_LEVEL = re.compile(rf"{_LEVEL_BEFORE}(?P<listed>{_LANGUAGE_LIST})"
                           rf"|(?<![\w-])(?P<named>{'|'.join(map(re.escape, keywords.SPOKEN))})(?![\w'’-])(?=(?P<level>{_LEVEL_AFTER}))")
# What the job needs, right after a level and its language: "Fluent German is a must", "German (C1) is required for the
# role", "German at B2 level or higher is preferred" state the job's need, not the person's skill (#113). Possessive
# repeats, each after a fixed word or mark, so a long run of spaces is read once.
_REQUIRED = re.compile(r"(?:\s*+\))?+(?:\s++(?i:level)\b)?+(?:\s++(?i:or\s++(?:higher|above|better))\b)?+(?:\s*+[,–-])?+"
                       r"\s++(?i:(?:is|are)\s++(?:required|a\s++must|needed|essential|preferred|expected|mandatory|a\s++plus"
                       r"|an\s++advantage))\b")
# Words before a level, in its clause, that give the language to someone else, to the job, to a wish to learn or to a
# "not": "your clients speak German", "the role needs fluent German", "I do not speak German", "with native German speakers".
_NOT_THEIRS = re.compile(r"(?i:\b(?:you|your|yours|they|their|he|she|his|her|who|everyone|someone"
                         r"|(?:the|this|that|a|an|our)\s+(?:role|position|job|posting|vacancy|team|company|office|business)"
                         r"|requires?|required|requirements?|asks?\s+for|asking\s+for|needs?|needed|seeking|looking\s+for|preferred"
                         r"|clients?|customers?|colleagues?|partners?|users?|people|staff|candidates?"
                         r"|not|never|cannot|learn|learning|study|studying|improve|improving|with|for|among)\b|n['’]t\b)")
_CLAUSE_BREAK = re.compile(r"[,;:()]|\s[–—-]\s")


def spoken_claims(said: str) -> set[str]:
    """The languages a sentence (its wishes cut) gives the person with a level (#113): no word of _NOT_THEIRS before the
    level in its clause, and no need of the job right after it (_REQUIRED). Every list name is returned ("Spanish" too);
    the caller keeps the ones it checks.
    shortcut: a need said further away ("Fluent German, as your ad says, is a must") still reads as a claim; add the
    words only if a letter shows one."""
    breaks = [m.end() for m in _CLAUSE_BREAK.finditer(said)]
    others = [m.start() for m in _NOT_THEIRS.finditer(said)]
    out: set[str] = set()
    for m in _SPOKEN_LEVEL.finditer(said):
        i, k = bisect.bisect_right(breaks, m.start()), bisect.bisect_left(others, m.start())
        level_end = m.end("level") if m.group("named") else m.end()      # "German (C1|) is required", "Fluent German| is …"
        if k and others[k - 1] >= (breaks[i - 1] if i else 0) or _REQUIRED.match(said, level_end):
            continue
        out.update(re.findall(r"[A-Z][a-z]+", m.group("listed")) if m.group("listed") else [m.group("named")])
    return out


class ClaimCheck:
    """The technologies and spoken languages the CV cannot back up (`cover_letter.unverified_terms`), and whether a text
    claims one. A language is claimed only when it is said with a level (spoken_claims): "I worked with German clients"
    claims no German (#113)."""

    def __init__(self, unverified: list[str]) -> None:
        self.terms = list(unverified or [])
        self._spoken = frozenset(t for t in self.terms if t in keywords.SPOKEN)

    def claimed_terms(self, sentence: str, honest_ok: bool = False) -> list[str]:
        """Every technology this sentence presents as experience, in the order of `terms` ([] if none), so a note names
        them all ("Kubernetes" and "AWS", #149): claiming wording, "my"/"our" up to two words before it ("my Kafka
        pipelines"), or a statement of knowing, being or a duty that acts on it ("I know Kafka well", "Responsible for
        Kafka clusters": _stated, #142); a language said with a level. What a wish names is never a claim; with
        `honest_ok` an honest bridge is not one either."""
        if honest_ok and HONEST.search(sentence):
            return []
        said = unwished(sentence)
        spoken = spoken_claims(said) if self._spoken else set()
        claims_any = bool(CLAIM.search(said)) or _done(said, self.terms)
        stated = _stated(said, self.terms)
        return [term for term in self.terms if (term in spoken if term in self._spoken else
                                                mentions(said, term) and (claims_any or _owned(said, term)
                                                                          or any(mentions(s, term) for s in stated)))]

    def claimed_in(self, sentence: str, honest_ok: bool = False) -> str:
        """The first technology this sentence presents as experience ('' if none): see claimed_terms."""
        return next(iter(self.claimed_terms(sentence, honest_ok)), "")

    def unbacked(self, text: str, honest_ok: bool = False) -> str:
        """The first technology a text presents as experience though the CV lacks it ('' if none)."""
        return next((term for term in (self.claimed_in(s, honest_ok) for s in sentences(text)) if term), "")


_WORD = re.compile(r"[A-Za-z][A-Za-z0-9+#]*")
# A position's dates: a range ("2023 – 2024", "Sep 2025 – Apr 2026", "2024 – present") or a year in brackets ("(2021)")
_DATES = re.compile(r"\b(?:19|20)\d{2}\s*[–—-]\s*(?:[A-Za-z]{3,9}\.?\s+)?(?:(?:19|20)\d{2}|present|now|today|current)\b"
                    r"|\([^()]*\b(?:19|20)\d{2}\b[^()]*\)", re.IGNORECASE)
_BULLET = re.compile(r"^[-–—•·*▪◦]")
# a month just before the dates' year ("…, Jan 2022 – Mar 2023"): part of the dates, never of the job's name
_MONTH_END = re.compile(r"[\s,(]*\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june|july|"
                        r"august|september|october|november|december)\.?\s*$", re.IGNORECASE)
# Between a job's title and its employer: "Developer – Contoso", "Developer, Contoso", "Developer | Contoso"
_SEPARATOR = re.compile(r"\s[–—|-]\s|,\s")
# Study, not work: a section of it, a place of it, or a degree as the first word ("BSc, Computer Science – …").
# "Research Intern (Pre-Diploma Practice) – Diskret" is a job: a degree word later in the line does not count.
# The part of a CV that lists skills outside any position ("SKILLS", "Technical skills:", "TOOLS AND TECHNOLOGIES", #149):
# a heading word, never a piece of one ("Toolbox Talks", "Biotechnology", "Skillshare")
_SKILLS_SECTION = re.compile(r"\b(?:skills?|tools?|technolog(?:y|ies))\b", re.IGNORECASE)
# a letter-spaced heading with even gaps ("K E Y S K I L L S") shows no word ends: a skills word last opens the part, so
# "B I O T E C H N O L O G Y" does not. shortcut: a heading that ends in another word after the skills word stays closed.
_SKILLS_LAST = re.compile(r"(?:skills?|tools?|technologies)$", re.IGNORECASE)
_STUDY_SECTION = re.compile(r"(education|studies|certificat|course|training|language|award|publication|conference)", re.IGNORECASE)
# a course, whatever job it trains for: "Teacher Training Course, …", "Data Analyst Bootcamp, …"
_COURSE = re.compile(r"\b(training|course|bootcamp|diploma|degree|programme|program|certificate|studies)\b", re.IGNORECASE)
_STUDY_PLACE = re.compile(r"\b(university|college|school|institute|academy|faculty|polytechnic|gymnasium|lyceum|conservatory)\b",
                          re.IGNORECASE)
# A job title is short and opens with no action verb ("Head of Sales", "Full-stack Developer", "Data scientist"),
# unlike work done ("Led migration, …", "Built dashboards – …", "Designed APIs for …"). These "-ed" words open real titles.
_TITLE_WORD = re.compile(r"[A-Za-z][\w+#'’-]*")
_TITLE_ED = frozenset("applied embedded licensed certified registered qualified chartered accredited advanced "
                      "self-employed".split())
_ACTION = frozenset("led built wrote ran made cut won drove grew taught sold set took gave kept rebuilt rewrote oversaw "
                    "began brought held spent got".split())
# a degree as the first words: "Master of Science", "Master's in …", "BSc" – never "Master Data Engineer"
_DEGREE = re.compile(r"^(?:(?:bsc|msc|ba|ma|phd|mba|bachelor\w*|degree|diploma)\b|"
                     r"master(?:[’']?s)?(?:\s+(?:of|in|degree|programme|program|\d)\b|[’']s\b))", re.IGNORECASE)
# The nouns of a job in the title part: with one of them, a school or an academy is an employer ("Teacher – International
# School"); a field of study ("Software Engineering", "Data Science") has none. A closed list on purpose.
# shortcut: a job whose noun is not here is read as study; add the noun when one is seen (#66 added the ones at places
# of study: pianist, postdoc, fellow, dean, … and "working student", a phrase, since "student" alone is study)
_JOB_WORDS = frozenset("""intern trainee assistant developer engineer programmer analyst manager consultant specialist
    administrator architect designer tester coordinator technician head lead teacher tutor lecturer professor instructor
    trainer coach researcher scientist librarian nurse counsellor counselor officer clerk receptionist bookkeeper accountant
    pianist musician accompanist organist singer postdoc postdoctoral fellow dean director curator secretary""".split())
_JOB_PHRASES = re.compile(r"\bworking\s+student\b", re.IGNORECASE)
# Words of a job title, not of an employer: a position is named by its employer, never by "Junior" or "Developer".
_ROLE_WORDS = frozenset("""junior senior lead principal staff chief head intern internship trainee student assistant associate
    developer engineer programmer analyst manager consultant specialist administrator architect designer tester officer
    coordinator technician software web data full stack backend frontend front back end and the for with present
    engineering research practice production development
    jan feb mar apr may jun jul aug sep sept oct nov dec january february march april june july august september october
    november december""".split())


def singular(word: str) -> str:
    """Only the plural goes ("APIs" and "API" are one thing); cv_tailor's longer list of endings is for the posting's
    phrases, where "reconciling" and "reconciled" must meet."""
    w = word.lower()
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def _heading(line: str) -> bool:
    letters = "".join(ch for ch in line if ch.isalpha())
    return 3 <= len(letters) and len(line) <= 60 and letters.isupper() and ":" not in line


def _unspaced(line: str) -> str:
    """A heading written letter by letter as words ("K E Y  S K I L L S" is "KEY SKILLS": the wider gaps part the words);
    any other line as it is."""
    parts = re.split(r"(\s+)", line.strip())
    letters, gaps = parts[::2], parts[1::2]
    if len(letters) < 3 or any(len(p) != 1 for p in letters):
        return line
    narrow = min(map(len, gaps))
    return "".join(part if i % 2 == 0 else (" " if len(part) > narrow else "") for i, part in enumerate(parts))


def _named_work(line: str) -> set[str]:
    """The stems of the words in one line of a CV's description of a job that name a thing, not an action: "REST",
    "API", "Django" (capitals inside the word, or a capital after a word or a comma). "Built" at the start of a line
    or after a bullet, "internal" and "pytest" are left out."""
    out = set()
    for m in _WORD.finditer(line):
        word, before = m.group(0), line[:m.start()].rstrip()
        mid_clause = word[0].isupper() and bool(before) and (before[-1].isalnum() or before[-1] == ",")
        if len(word) >= 2 and (sum(ch.isupper() for ch in word) >= 2 or mid_clause):
            out.add(singular(word))
    return out


def _names(text: str, name: str) -> bool:
    """Whether `text` names an employer's word as it is written (case counts: "engineering" is no "Engineering")."""
    return bool(re.search(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", text))


@dataclass(frozen=True)
class _Position:
    names: tuple[str, ...]          # the employer's own words in the position's heading ("Fabrikam", "Labs")
    words: frozenset[str]           # the stems of every word of the position
    named_work: frozenset[str]      # the things its description names (see _named_work)
    current: bool = False           # its dates end now ("2024 – present"): "my current role" names it


class EmployerCheck:
    """The positions of a CV and whether a text gives one employer work that the CV names only under another ("at
    Fabrikam Labs I built REST APIs" when the CV built the REST API at Northwind Parcel).

    The layout it reads: one line per position with its dates ("Junior Developer – Northwind Parcel (2024 – present)"),
    its work on the same line after the dates or on the lines below, up to the next position or heading. A CV that
    names its employers some other way (on a line of their own, in the profile too) gives no names, and nothing is
    judged: the check stays quiet rather than guess."""

    def __init__(self, cv_text: str) -> None:
        self._cv = cv_text or ""
        raw = self._read(cv_text or "")
        heads = " ".join(head for head, _body in raw)
        self._positions = self._merged([self._position(head, body, cv_text or "", heads) for head, body in raw])
        self._skills = self._skill_words(cv_text or "")
        now = [p for p in self._positions if p.current]
        self._current = now[0] if len(now) == 1 else None     # several, or none: "my current role" names no one

    # A part or a line of the skills that names no tool: "Soft skills: …", "PERSONAL QUALITIES", "Interests: …" (#149)
    _NO_TOOLS = re.compile(r"\b(?:soft|personal|interest|hobb|strength|qualit)", re.IGNORECASE)
    _LANGUAGES = re.compile(r"(?:spoken\s+|foreign\s+)?languages?", re.IGNORECASE)
    # A quality or a way of working, not a tool ("Communication", "Teamwork", "Empathy", "Agile"), or the first word of one
    # ("Time management", "Problem-solving", "Attention to detail"). A closed list on purpose: a product whose name only
    # looks like a quality ("Airship", "Clarity", "Insight") stays a tool. shortcut: a quality not listed ("Diligence")
    # counts as a tool, so a letter that writes it with a capital next to an employer is noted; add it when one is seen.
    _QUALITIES = frozenset("""communication teamwork leadership empathy flexibility adaptability creativity collaboration
        cooperation mentoring coaching ownership initiative curiosity patience reliability responsibility punctuality
        motivation organisation organization organisational organizational presentation negotiation attention detail time
        problem critical analytical thinking resilience integrity honesty independence accountability professionalism
        persistence perseverance proactivity proactive openness dependability multitasking prioritisation prioritization
        planning listening storytelling interpersonal emotional conflict decision public stakeholder written verbal
        project self team agile scrum kanban lean waterfall""".split())

    @classmethod
    def _skill_words(cls, cv_text: str) -> frozenset[str]:
        """The stems of the tools a CV's skills part names, outside every position (#149): each capitalised word under a
        skills heading ("SKILLS" and then "Python, Docker") or after a skills label ("Technical skills: Git, Docker"), a
        label before a colon left out. Qualities (_quality) and the lines of soft skills or interests name no tool; a
        "Languages:" line names only the programming languages the keywords know ("Python, SQL", not "English, Czech")."""
        out: set[str] = set()
        inside = False
        for line in cv_text.splitlines():
            line = line.strip()
            label, colon, items = line.partition(":")
            if _heading(line):
                name = _unspaced(line)                                               # also "K E Y  S K I L L S"
                joined = name != line and " " not in name                            # even gaps: "KEYSKILLS"
                inside = bool(_SKILLS_SECTION.search(name) or (joined and _SKILLS_LAST.search(name))) \
                    and not cls._NO_TOOLS.search(name)
                continue
            labelled = bool(colon) and len(label.split()) <= 3
            if labelled and cls._NO_TOOLS.search(label):
                continue
            if not (labelled and _SKILLS_SECTION.search(label)):    # else the items after the label
                if not inside:
                    continue
                items = line.rsplit(":", 1)[-1]
            spoken = labelled and cls._LANGUAGES.fullmatch(label.strip())
            out |= {singular(w) for w in _WORD.findall(items) if (w[0].isupper() or sum(ch.isupper() for ch in w) >= 2)
                    and ((w in keywords.VOCABULARY and w not in keywords.SPOKEN) if spoken else not cls._quality(w))}
        return frozenset(out)

    @classmethod
    def _quality(cls, word: str) -> bool:
        """Whether a word of the skills names a quality or a way of working, not a tool (see _QUALITIES)."""
        return word.lower() in cls._QUALITIES or singular(word) in cls._QUALITIES

    @staticmethod
    def _head_end(line: str) -> int:
        """Where the heading of a position ends (after its dates), or 0 when the line heads no position. A heading is
        a title and an employer with a separator between them, then the dates ("Applied Scientist – Contoso Research
        (2022 – 2024)"). A bullet, a line of work with a year in it ("Built a dashboard (Tableau, 2023)") and a degree
        ("BSc Computer Science – Charles University") head none."""
        dates = _DATES.search(line[:160])
        before = line[:dates.start()] if dates else ""
        title = _SEPARATOR.split(before, maxsplit=1)[0] if dates else ""
        job = (any(w.lower() in _JOB_WORDS for w in _TITLE_WORD.findall(title)) or bool(_JOB_PHRASES.search(title))) \
            and not _COURSE.search(title)
        if (not dates or _BULLET.match(line) or not _SEPARATOR.search(before)
                or (_STUDY_PLACE.search(before) and not job) or _DEGREE.match(line)):
            return 0
        return dates.end() if EmployerCheck._title(_SEPARATOR.split(before, maxsplit=1)[0]) else 0

    @staticmethod
    def _title(text: str) -> bool:
        """Whether the text before the separator reads like a job title, not like a piece of work (see _TITLE_ED)."""
        words = _TITLE_WORD.findall(re.sub(r"\([^()]*\)", " ", text))      # "(Pre-Diploma Practice)" says what kind of job
        if not words or len(words) > 6:
            return False
        first = words[0].lower()
        return first not in _ACTION and not (first.endswith("ed") and first not in _TITLE_ED)

    @classmethod
    def _read(cls, cv_text: str) -> list[tuple[str, list[str]]]:
        raw: list[tuple[str, list[str]]] = []
        studies = False                        # under EDUCATION, CERTIFICATES … a dated line is no job
        for line in cv_text.splitlines():
            line = line.strip()
            end = 0 if studies else cls._head_end(line)
            if end:
                raw.append((line[:end], [line[end:]]))
            elif _heading(line):
                studies = bool(_STUDY_SECTION.search(re.sub(r"\s+", "", line)))     # also "E D U C A T I O N"
                raw.append(("", []))           # a new section ends the position before it
            elif line and raw and raw[-1][0]:
                raw[-1][1].append(line)
        return [(head, body) for head, body in raw if head]

    @classmethod
    def job_names(cls, cv_text: str) -> list[str]:
        """The jobs a CV names, in its order, as "title, employer" ("Junior Developer, Northwind Parcel"): the headings of
        its positions without their dates. None when the CV names its jobs some other way (see the class)."""
        names = []
        for head, _body in cls._read(cv_text or ""):
            dates = _DATES.search(head)
            before = (_MONTH_END.sub("", head[:dates.start()]) if dates else head).strip(" ,–—|-(")   # only before real dates
            name = ", ".join(p.strip(" ,–—|-") for p in _SEPARATOR.split(before, maxsplit=1) if p.strip(" ,–—|-"))
            if name and name not in names:
                names.append(name)
        return names

    @staticmethod
    def _position(head: str, body: list[str], cv_text: str, heads: str) -> _Position:
        # an employer's name is a word the CV uses only in the headings of positions: "Fabrikam", never "Machine
        # Learning" or "Engineering", which the CV also uses for skills, titles or other places
        def count(text: str, word: str) -> int:
            return sum(1 for w in _WORD.findall(text) if singular(w) == singular(word))
        employer = _SEPARATOR.split(_DATES.sub(" ", head), maxsplit=1)[-1]     # after the title: "Freelance" names no one
        candidates = [w for w in _WORD.findall(employer) if len(w) >= 3 and w[0].isupper() and w.lower() not in _ROLE_WORDS]
        names = tuple(dict.fromkeys(w for w in candidates if count(cv_text, w) == count(heads, w)))
        dates = _DATES.search(head)
        return _Position(names, frozenset(singular(w) for w in _WORD.findall(" ".join([head, *body]))),
                         frozenset().union(*map(_named_work, body)),
                         bool(dates and EmployerCheck._ONGOING.search(dates.group(0))))

    @staticmethod
    def _merged(positions: list[_Position]) -> list[_Position]:
        """Two roles at one employer (headings sharing two name words, or one's names inside the other's) are one."""
        out: list[_Position] = []
        for p in positions:
            same = next((q for q in out if p.names and q.names and (len(set(p.names) & set(q.names)) >= 2
                                                                    or set(p.names) <= set(q.names) or set(q.names) <= set(p.names))), None)
            if same is None:
                out.append(p)
            else:
                out[out.index(same)] = _Position(tuple(dict.fromkeys(same.names + p.names)), same.words | p.words,
                                                 same.named_work | p.named_work, same.current or p.current)
        # a word in the headings of two employers ("Brno", "Labs") names neither of them
        shared = {n for p in out for q in out if q is not p for n in p.names if n in q.names}
        return [_Position(tuple(n for n in p.names if n not in shared), p.words, p.named_work, p.current) for p in out]

    # dates that end now ("2024 – present", "(Mar 2023 – now)"): the CV's current position
    _ONGOING = re.compile(r"\b(?:present|now|today|current)\b", re.IGNORECASE)
    # "in my current role", "at my present employer": the sentence names the current position without its name
    _MY_CURRENT = re.compile(r"\b(?:in|at)\s+my\s+(?:current|present)\s+(?:role|job|position|employer|company)\b", re.IGNORECASE)

    # "I built the API at Contoso Labs", "I worked for Contoso": a name after "at", after "for" only right after a word of
    # employment (so "a tool for Slack" is no employer), after "with" only with a legal ending ("with Contoso Ltd"). It is
    # followed by punctuation or a word that ends the name, so "for Kubernetes clusters" is none either.
    _INTRO = r"(?:\b[Aa]t|\b(?:work(?:ed|ing)?|interned|intern|internship|consulted|freelanced|contracted)\s+for|\b[Ww]ith)\s+"
    # capitalised words; "At" or "With" starts the next name and never continues this one (so a run of them stays linear)
    _CAPITALS = r"(?:(?!(?:At|With)\b)[A-Z][\w&'’.-]*)(?:\s+(?:(?!(?:At|With)\b)[A-Z][\w&'’.-]*|&|of))*"
    _ENDS = ("as on in at where from until during and to for with since before after while last this next every each over "
             "that which who when because but so I we")
    # a place of work after a possessive: "at Fabrikam’s office" is Fabrikam, "at Contoso's event" names no one (#113)
    _PREMISES = "office offices site headquarters plant factory warehouse store branch"
    _END = (rf"\s*(?:[,.;:)]|$)|\s+(?:{'|'.join(_ENDS.split())})\b|\s+\d"      # "… at Wingtip Toys last year", "… in 2023"
            rf"|['’]s\s+(?:{'|'.join(_PREMISES.split())})\b")
    # a lowercase name ("at contoso labs") has no capital to start it: lowercase words up to a word that ends a name or a
    # determiner, so "at a startup" and "at the weekend" give none
    _LOWER = rf"(?!(?:{'|'.join((_ENDS + ' of or a an the my our your his her their its').split())})\b)[a-z][\w&'’-]*"
    _NAME = rf"(?:(?P<capital>{_CAPITALS})(?={_END})|(?P<lower>{_LOWER}(?:\s+{_LOWER})*))"
    _AT_NAME = re.compile(_INTRO + _NAME)
    _AND_NAME = re.compile(r"\s+and\s+" + _NAME)                                # "at Contoso Labs and Globex Labs"
    # "My work at Contoso Labs taught me …": the phrase itself says the candidate worked there, and a verb may follow the
    # name. The nouns are the ones that mean a time employed; "my talk at PyCon" is no job.
    _MY_TIME_AT = re.compile(rf"\b[Mm]y\s+(?:[a-z]+\s+)?(?:work|time|years?|months?|role|job|internship|placement|stint|experience)"
                             rf"\s+at\s+(?P<capital>{_CAPITALS})(?={_END}|\s+[a-z])")
    # "I joined Contoso Labs in 2022", "Joined Globex in 2021", "I was employed by Contoso Labs": the verb says the job, so
    # the name right after it counts; "joined the team" or "joined your webinar" names no one (#113)
    _JOINED = re.compile(r"\b(?:(?P<joined>[Jj]oined)|[Ee]mployed\s+by)\s+" + _NAME)
    # a role noun of the code's job words before "for": "as a tester for Globex", "Developer for Contoso Labs" (#113)
    _ROLE_FOR = re.compile(r"(?i:\b(?:" + "|".join(sorted(_JOB_WORDS)) + r")s?)\s+for\s+" + _NAME)
    _OPENERS = frozenset("as was were am been".split())
    # being somewhere, said without a verb of work: "I was at Wingtip Toys", "I spent two years at …", "I trained at …"
    _THERE = re.compile(r"\b(?:was|were|interned|trained|spent)\b")
    # a visit, not work: "I interviewed at Globex", "I spoke at PyCon" – the verb right before "at", so "I presented the
    # results at Contoso Labs" is still work. A place after a visit is never read as an employer; the rest of the sentence
    # is ("I interviewed at Globex, and I tested apps at Contoso Labs" names Contoso Labs).
    _VISITED = re.compile(r"\b(?:interviewed|visited|spoke|presented|applied|exhibited|competed)\s+$")
    _LEGAL = frozenset("ltd limited inc corp corporation llc plc gmbh ag sa s.r.o a.s".split())
    # words of a name that say nothing about which company it is: they never clear a name by themselves
    _GENERIC = frozenset("""software data cloud systems system solutions services service technologies technology tech digital
        group labs lab consulting global international company partners studio studios""".split())
    # A lowercase name counts only when it ends in a word for a firm or a place of work: a closed list on purpose, as a
    # field of work ("good at corporate finance", "at personal care") also follows "at" without a capital. So
    # "at globex audit" is not caught.
    _WORKPLACE = frozenset("labs lab works industries holdings partners associates hospital clinic hospice centre center "
                           "pharmacy agency bank".split())
    _NOT_A_NAME = frozenset("""i the a an my our your this that these mr mrs ms miss dr prof sir madam hiring team monday tuesday
        wednesday thursday friday saturday sunday january february march april may june july august september october
        november december christmas easter""".split())
    # "at" with a bare noun is an English idiom, not a place ("at scale", "at home"): a closed set of phrases. A one-word
    # name is also ordinary when the text, the CV, the company or the posting writes it in lowercase.
    _AT_IDIOMS = frozenset("""home work school night scale least last first once times heart hand risk length large ease best
        worst most all random sea speed pace present noon midnight dawn dusk lunch weekends""".split())
    # a name with one of these names an event: being at one is no job ("I was at Contoso Expo last year")
    _EVENTS = frozenset("expo fair conference summit meetup hackathon festival congress convention forum".split())

    def invented(self, text: str, company: str = "", posting: str = "") -> list[str]:
        """Employers a first-person sentence places the candidate at or works for ("I built the API at Contoso Labs", "my
        time at Globex Partners") that neither the CV, the company written to nor the posting names (#63): a name the model
        made up. [] when none. A name counts as known when the whole of it is in one of them, or its first telling word is,
        written there with a capital as a name ("Initech Software" is not cleared by "software", "Present Labs" not by "2024 –
        present": #113). What a wish names is no claim. Not caught: a lowercase name that
        ends in a field of work, not a firm or a place ("at globex audit"); the middle names of a list of three ("at A, B and
        C" names A only); a lowercase name after "my work at"; "we built … at X" (first person only). A false alarm left:
        "my time at" an event without an event word ("My time at PyCon Prague was fun")."""
        known = " ".join((self._cv.lower(), (company or "").lower(), (posting or "").lower()))
        # the sources' words only: the model's own text never clears a name it made up ("quality … at Quality")
        lowercase = {w for w in _WORD.findall(" ".join((self._cv, company or "", posting or ""))) if w.islower()}

        known_words = set(re.findall(r"[a-z0-9]+", known))
        sources = _DATES.sub(" ", " ".join((self._cv, company or "", posting or "")))     # "2024 – Present" names no one
        capitalised: dict[str, bool] = {}

        def as_name(word: str) -> bool:     # the sources write it with a capital somewhere ("Northwind", "NORTHWIND")
            if word not in capitalised:
                capitalised[word] = any(m.group(0)[0].isupper() for m in re.finditer(
                    rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])", sources, re.IGNORECASE))
            return capitalised[word]

        def named(words: str) -> bool:      # each piece of the name a word of the sources first: one search per name is slow
            phrase = words.lower()
            return set(re.findall(r"[a-z0-9]+", phrase)) <= known_words and \
                bool(re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", known))
        out: dict[str, None] = {}
        seen: set[str] = set()
        for sentence in sentences(text):
            for name in self._names_in(unwished(sentence)):
                name = re.sub(r"['’]s$", "", name)          # "at Contoso's" is Contoso
                if name in seen:
                    continue
                seen.add(name)
                words = [w for w in re.findall(r"[A-Za-z0-9][\w&'’.-]*", name) if w.lower().strip(".") not in self._LEGAL]
                if self._ordinary(words, lowercase):
                    continue
                telling = [w for w in words if w.lower() not in self._GENERIC and len(w) >= 3]
                if named(" ".join(words)) or (telling and named(telling[0]) and as_name(telling[0])):
                    continue                    # the whole name, or its first telling word, is in a source ("EY", "Northwind")
                out[name] = None
        return list(out)

    def _names_in(self, said: str):
        """The names a sentence (its wishes cut) places the candidate at: after "at" or "worked for" only where it says
        they did something ("I built", "I was"), each name of "at A and B", after "my work at" ("My" opens a sentence too),
        after the candidate's role and "for", and after "joined" or "employed by" (#113)."""
        yield from (m.group("capital").rstrip(".") for m in self._MY_TIME_AT.finditer(said))
        yield from self._roles_for(said)
        deeds = list(_deeds(said))
        verbs = {verb.lower() for verb, *_rest in deeds}
        works = bool(FIRST_PERSON.search(said)) and bool(CLAIM.search(said) or any(_work(*deed) for deed in deeds)
                                                         or self._THERE.search(said))
        for found in self._JOINED.finditer(said):     # "I joined" or a fragment ("Joined Globex"), never "Contoso joined"
            if ("joined" in verbs if found.group("joined") else works or "employed" in verbs):
                yield from filter(None, [self._name(found)])
        if not works:
            return
        for found in self._AT_NAME.finditer(said):
            if self._VISITED.search(said[max(0, found.start() - 20):found.start()]):
                continue                                             # "I interviewed at Globex": a visit
            legal_only = found.group(0).lower().startswith("with")   # "with Docker": a tool, unless "with Contoso Ltd"
            more = found
            while more:
                name = self._name(more)
                if name and not (legal_only and not any(w.lower().strip(".") in self._LEGAL for w in name.split())):
                    yield name
                more = self._AND_NAME.match(said, more.end())

    def _roles_for(self, said: str):
        """The names after a role noun and "for" that is the candidate's own job: after "as" ("as a tester for Globex", not
        "applied as …"), after "I was", "I am", "I have been" ("I was a junior developer for Contoso Labs"), or a title that
        opens the sentence ("Senior Developer for Fabrikam since 2021"). "I built a password manager for Slack" makes a
        thing, so a verb, a preposition, a subject or a stop before the role ends the search.
        Not caught: a role said of another person with "as" ("Ms Novak works as lead developer for Globex") is read as
        the candidate's."""
        found = list(_TOKEN.finditer(said)) if self._ROLE_FOR.search(said) else []
        tokens, starts = [m.group(0).lower() for m in found], [m.start() for m in found]
        for match in self._ROLE_FOR.finditer(said):
            if self._own_role(said, found, tokens, bisect.bisect_left(starts, match.start())):
                yield from filter(None, [self._name(match)])

    def _own_role(self, said: str, found: list[re.Match], tokens: list[str], k: int) -> bool:
        """Whether the role at token `k` is the candidate's (see _roles_for). The walk back ends at the "for" of the role
        before, so a sentence is read once."""
        for j in range(k - 1, -1, -1):
            word = tokens[j]
            if word == "as":
                return not self._VISITED.search(said[max(0, found[j].start() - 20):found[j].start()])
            if word in self._OPENERS:                               # "I was", "I am", "I have been", "I've been"
                return j > 0 and (tokens[j - 1] in _SUBJECTS or tokens[j - 1] in ("have", "had"))
            if word in ("i'm", "i’m"):
                return True
            if word in _PREPOSITIONS or word in _STOPS or word in _SUBJECTS or word == "," or \
                    (_PAST_WORD.fullmatch(word) and word not in _TITLE_ED):           # "as an applied scientist" goes on
                return False
        return found[k].group(0)[0].isupper() and tokens[0].strip(".") not in self._NOT_A_NAME   # "The Lead Developer for …"

    def _name(self, found: re.Match) -> str:
        """The name a match holds: its capitalised words, or lowercase words that end in a legal or workplace word."""
        if found.group("capital"):
            return found.group("capital").rstrip(".")
        words = found.group("lower").split()
        return " ".join(words) if len(words) >= 2 and (words[-1] in self._LEGAL or words[-1] in self._WORKPLACE) else ""

    def _ordinary(self, words: list[str], lowercase: set[str]) -> bool:
        """Whether a name's words are no employer's: a title, a day, an idiom ("at Scale"), a word the sources write in
        lowercase (`lowercase`: the words of the CV, the company and the posting written so), or an event."""
        if not words or words[0].lower().strip(".") in self._NOT_A_NAME or any(w.lower() in self._EVENTS for w in words):
            return True
        return len(words) == 1 and (words[0].lower() in self._AT_IDIOMS or words[0].lower() in lowercase)

    # What ties work to an employer is the clause that names it: a sentence's clauses part at a semicolon, a dash or a
    # comma before a joining word ("I built REST APIs, and my time at Fabrikam Labs taught me …"). A name in an opening
    # phrase ("At Fabrikam Labs I …", "While I was with Contoso, I …") frames every clause of the sentence.
    _JOINT = re.compile(r";|,\s*(?:and|but|so|yet|or|whereas|although|though)\b|\s[–—]\s")
    # in a sentence that only points back, "while" parts two people's work too ("The developers there ran Docker, while I …")
    _WHILE = re.compile(r",\s*while\b")
    _JOINT_GOING_ON = re.compile(f"{_JOINT.pattern}|{_WHILE.pattern}")
    _OURS = re.compile(r"\b(?:we|our)\b", re.IGNORECASE)
    _FRAMES = _PREPOSITIONS | frozenset("while whilst when once throughout".split())
    # an opening phrase that sets a thing aside ("Beyond API development, …"): what it names is not the work of the
    # sentence, so it is read without it. shortcut: a short list on purpose, add an opener when a letter shows one.
    _ASIDE = re.compile(r"\s*(?:beyond|besides|apart\s+from|aside\s+from|other\s+than|outside(?:\s+of)?)\s[^,;]*,", re.IGNORECASE)
    # a clause that points back to the employer named before it ("…, and I built REST APIs there"); "there were" is none
    _POINTS_BACK = re.compile(r"\bthere\b(?!\s+(?:is|are|was|were|has|have|had|will|would)\b)", re.IGNORECASE)

    # A later sentence that goes on about the job named before it: "I used Docker there" (_POINTS_BACK), or what was done
    # there is its subject ("These changes used Docker", "All of this ran on Docker"). A short list on purpose: "This
    # experience taught me …" and "It is a tool I like" say nothing about where.
    _GOES_ON = re.compile(r"\s*(?:(?:all|both|most)\s+(?:of\s+)?)?(?:this|that|these|those|it)\s+(?:[a-z-]+\s+){0,3}?"
                          r"(?:used|ran|relied|combined|involved|included|needed|required)\b", re.IGNORECASE)
    # the same job without its name: "in that role", "at that school", "it was also where I …". A time ("during
    # those two years") says when, not where: the evenings at home were in those years too.
    # Never "this role": in a letter that is the job applied for. A closed list of nouns, so "in that case" is none
    _SAME_JOB = re.compile(r"\b(?:in|at|during|on|with|throughout)\s+(?:that|those|the\s+same)\s+(?:[a-z-]+\s+){0,2}?"
                           r"(?:role|job|position|post|placement|internship|company|employer|firm|team|department|office|school"
                           r"|clinic|hospital|shop|warehouse|restaurant|place)\b"
                           r"|\bit\s+was\s+(?:also\s+)?where\b", re.IGNORECASE)
    # not done there: said with a "not", or of what may come ("I can use Docker in that role", of the job applied for)
    _NOT_DONE_THERE = re.compile(r"\b(?:not|never|no|without|nor|neither|can|could|will|would|may|might|ready\s+to)\b|['’](?:ll|d)\b"
                                 r"|n['’]t\b", re.IGNORECASE)
    # work of the person's own time or studies: what follows it ("It used Docker") was done at no employer
    _OWN_TIME = re.compile(r"\b(?:stud(?:y|ies|ied)|thesis|bootcamp|hackathon|hobby|(?:personal|side|own|private)\s+projects?"
                           r"|(?:own|free|spare)\s+time|at\s+(?:home|university|college|school))\b|(?<!\bof )\bcourses?\b",
                           re.IGNORECASE)
    # another job, or the reader's company: the employer named before is no longer the one spoken of
    _MOVES_ON = re.compile(r"\b(?:joined|moved\s+to|left|(?:next|previous|other|another)\s+(?:job|role|position|employer|company)"
                           r"|before\s+that|since\s+then|you|your|yours)\b", re.IGNORECASE)

    # the sentence that names the employer already goes on to another: "After leaving Contoso I joined a software house"
    _LEFT_IT = re.compile(r"\b(?:left|leaving|joined\s+(?:an?|another))\b", re.IGNORECASE)

    def _leaves(self, sentence: str, target: set[str]) -> bool:
        """Whether a sentence that names no employer of the CV turns to something else than the job named before it: the
        person's own time, another job, a place with a name of its own, or the company written to (`target`)."""
        return bool(self._OWN_TIME.search(sentence) or self._MOVES_ON.search(sentence)
                    or any(m.group("capital") and not m.group(0).lower().startswith("with")      # "with Docker": a tool
                           for m in self._AT_NAME.finditer(sentence))
                    or any(w[0].isupper() and singular(w) in target for w in _WORD.findall(sentence)))

    def _goes_on(self, said: str) -> str:
        """The part of a sentence with no employer in it that still speaks of the job named before it: the whole of it when
        it opens so, else its clauses that point back; "" when none does ("I know Docker" ties nothing to a job) and when
        no "I" or "we" in them says whose work it is ("The developers there ran Docker, while I wrote the tests")."""
        if self._GOES_ON.match(said):
            return said
        if not FIRST_PERSON.search(said):
            return ""
        if self._SAME_JOB.match(said.lstrip()):
            return said

        def ours(part: str) -> bool:
            return bool(FIRST_PERSON.search(part) or self._OURS.search(part))
        # "I used Docker, while I was there" is one person's work on both sides: nothing to part
        joint = self._JOINT if all(map(ours, self._WHILE.split(said))) else self._JOINT_GOING_ON
        return self._tied(said, lambda part: ours(part) and (self._POINTS_BACK.search(part) or self._SAME_JOB.search(part)), joint)

    def _tied(self, said: str, names_it, joint: re.Pattern = _JOINT) -> str:
        """The part of a sentence (`said`, its wishes cut) that its one employer frames: the clauses that name it
        (`names_it`) or point back to it with "there" after one that names it, or the whole sentence when an opening
        phrase names it (see _JOINT)."""
        clauses = joint.split(said)
        opening = _TOKEN.match(clauses[0].lstrip())
        if opening and opening.group(0).lower() in self._FRAMES and names_it(clauses[0]):
            return said
        tied, named = [], False
        for clause in clauses:
            names = names_it(clause)
            if names or (named and self._POINTS_BACK.search(clause)):
                tied.append(clause)
            named = named or names
        return " ".join(tied)

    def misplaced(self, text: str, company: str = "") -> list[str]:
        """For each sentence that names one employer and work the CV names under another one, or a skill the CV names
        under no position ("At Fabrikam Labs I ran Docker" when Docker is only in the skills, #149), a note such as
        "'REST', 'APIs' at Fabrikam Labs" (empty: nothing is out of place). Words of `company` (the employer the text
        is written to) name no former employer: "join Contoso Labs" is no "Fabrikam Labs". "In my current role" names the
        position whose dates end now (none when the CV has no such position, or several). What a wish names, what
        the sentence says was learned there ("I learned about Docker at …": learns), what an opening phrase sets aside
        ("Beyond API development, …") and a clause that does not name the employer (_tied) are no work there.
        The next sentence of the paragraph belongs to the employer named before it only when it points back ("I used
        Docker there", "in that role", "These changes used Docker": _goes_on) and says it was done (_NOT_DONE_THERE), and
        so on from sentence to sentence. The first one that does not point back ends that, whatever it turns to ("My
        latest project is a game. It used Docker."), as do own-time work, another job and the company written to
        (_leaves)."""
        target = {singular(w) for w in _WORD.findall(company or "")}
        out = []
        before = None                           # the one employer the sentences before this one speak of
        parts = re.split(_SENTENCE_GAP, text or "")            # sentences() with the gap before each one
        for gap, sentence in zip(["", *parts[1::2]], parts[::2]):
            before = None if "\n" in gap else before          # a new paragraph is a new subject
            aside = self._ASIDE.match(sentence)
            sentence = sentence[aside.end():] if aside else sentence
            now = self._current if self._current and self._MY_CURRENT.search(sentence) else None

            def names_it(part: str, p: _Position) -> bool:
                return (p is now and bool(self._MY_CURRENT.search(part))) or \
                    any(_names(part, n) for n in p.names if singular(n) not in target)
            named = [p for p in self._positions if names_it(sentence, p)]
            said = unwished(sentence)
            if len(named) == 1:
                here = named[0]
                tied = self._tied(said, lambda part: names_it(part, here))
                before = None if self._OWN_TIME.search(sentence) or self._LEFT_IT.search(sentence) else here
            elif named or before is None or self._leaves(sentence, target):
                before = None                   # several employers, or none: the sentence ties nothing to one of them
                continue
            else:
                here, tied = before, self._goes_on(said)
                before = here if tied else None
                if self._NOT_DONE_THERE.search(sentence):
                    continue
            others = self._skills.union(*(p.named_work for p in self._positions if p is not here))
            things = _named_work(said)
            # a skills-part term written with its capital names a thing wherever it stands, also first ("Docker images …")
            words = [w for w in dict.fromkeys(_WORD.findall(tied)) if singular(w) in others and singular(w) not in here.words
                     and (singular(w) in things or (w[0].isupper() and singular(w) in self._skills))
                     and not learns(sentence, w)]
            if words:
                out.append(", ".join(f"'{w}'" for w in words) + " at " + (" ".join(here.names) or "the current position"))
        return out


class ImpactCheck:
    """Results a first-person sentence gives the candidate's own work that nothing the person wrote shows (#149): "my
    scripts greatly reduced the manual work", "the API I built became the foundation for …", "I saved hundreds of hours".
    The work is the candidate's when "my" or a verb of work said as done comes before the result (_done), with no "your",
    "their" or "whose" between: "your platform is the backbone" and "I admired how your tools greatly improved …" are no
    claim, and what a wish says ("I hope to make it noticeably smoother") is none either. A clause of its own
    ("because", "that", "where", a colon) between that start and the result gives the result to someone else, unless a
    verb said as done comes first (_other_clause): "… caught my attention because the platform greatly improved …" and
    "a platform that thousands of clinics rely on" are no claim, "I built a tool that saved hundreds of hours" is one.
    A sentence that opens by pointing back ("It made …", "This made …") gives its result to the sentence before it when
    that one is the candidate's own work with nothing of theirs after it.
    A result is backed only by a result about the same thing (owner's decision on #149): the CV or the notes use the result
    word in any form ("reduce", "reduced") with the thing the letter names (_thing) in that word's own stretch of a line
    (_about): "reduced order errors" backs "greatly reduced order errors" and "order errors were reduced" does too, but not
    "massively reduced waiting times". A size ("hundreds of hours") is backed by the same size word with that thing, or by
    a figure at least that big right before it ("about 300 invoices" backs "hundreds of invoices"). A result that names no
    thing ("made it far easier") is backed by its word alone.
    shortcut: the ways of saying a big result are a short list on purpose (an intensifier with a past form or a
    comparative, a result verb with "a great deal" or "a lot", "became the backbone of", or "hundreds of"); "we greatly
    improved" and a result said with no such word are not caught. What the work did to me ("improved my German"), a
    feeling ("greatly enjoyed") and a fit ("better suited to … than") are no result. The thing is one word, the last of
    its group ("the hours lost" is "lost"), and a line that lists several verbs before their things ("built X and Y,
    reduced Z") may back a result about the wrong one. A verb said as done before the clause keeps it the candidate's
    ("I worked at Contoso, a platform that serves millions of users" is noted), and a clause with no such verb before it
    is someone else's ("My scripts, which handled thousands of orders …" is not)."""

    _INTENSIFIER = (r"(?:greatly|significantly|dramatically|noticeably|considerably|substantially|vastly|markedly|far|drastically|"
                    r"massively|hugely|tremendously|immensely|radically)")
    # "far over", "far after" are no comparative
    _NOT_MORE = r"(?!(?:over|under|after|other|ever|never|rather|whether|either|neither|later|together)\b)"
    # no result of work: what it did to me ("improved my German"), a fit or a comparison ("far better suited to", "than email")
    _NOT_ON_ME = r"(?!\s+(?:my|me|myself|suited)\b|\s+than\b(?!\s+(?:before|ever)\b))"
    # "made me considerably faster" is about me too; group `i`: "I" right before the result ("I greatly reduced waste")
    _RESULT = re.compile(r"(?<!\bme\s)(?P<i>(?<=\b(?-i:I)\s))?(?:"
                         r"\b" + _INTENSIFIER + r"\s+" + _NOT_MORE + r"(?P<word>[a-z]{3,}(?:ed|er)|cut|sped|better|fewer|less|more)\b"
                         + _NOT_ON_ME +
                         r"|\b(?P<did>improved|reduced|cut|saved|increased|lowered|raised|simplified|shortened|boosted|sped)\b"
                         + _NOT_ON_ME + r"\s+(?:[a-z]+\s+)?a\s+(?:great\s+deal|lot)\b"
                         r"|\b(?:became|become|becomes)\s+(?:the|a|an)\s+(?:[a-z]+\s+)?(?P<role>backbone|foundation|cornerstone|basis)\b"
                         r"|\b(?P<size>dozens|hundreds|thousands|millions)\s+of\b)",
                         re.IGNORECASE)
    # a feeling or a state, not a result: "greatly enjoyed", "greatly impressed", "greatly relied on", "greatly shaped"
    _NOT_RESULT = _NOT_DONE | {"relied", "shaped", "deepened", "surprised", "influenced", "valued", "broadened", "widened"}
    _THEIRS_BETWEEN = re.compile(r"\b(?:your|you|their|whose|his|her)\b", re.IGNORECASE)
    _MY = re.compile(r"\bmy\b", re.IGNORECASE)          # "My scripts greatly reduced …": the work is the candidate's
    # where a clause of its own starts ("because", "that", "where", a colon); "helped us save …" goes on with the work
    _CLAUSE = (_OWN_CLAUSE - _ME) | {":"}
    # a sentence that opens by pointing back ("It made …", "This habit made …") is about the sentence before it
    _BACK = re.compile(r"\W*(?:it|this|that|these|they|which)\b", re.IGNORECASE)
    # words that name no thing ("made it far easier"); in "the whole team" the last word, "team", is the thing.
    # shortcut: a short list on purpose, add a word when a letter shows one.
    _NOT_THING = frozenset("""the a an this these those that its it their them they our us we my me your you his him her
        every each all some several many much most few any no both other others such own whole everyone everything something
        anything nothing great deal lot""".split())
    # a measure of the thing, not the thing: "the number of order errors" is about "errors".
    # shortcut: a short list on purpose, add a word when a letter shows one.
    _MEASURES = frozenset("number amount rate level volume share count frequency risk".split())
    # the passive's verbs ("order errors were reduced"), and with them the verbs that give a thing its new state ("made the
    # nights calmer", "the nights got quieter"). shortcut: a short list on purpose, add a verb when a letter shows one.
    _PASSIVE = frozenset("is are was were be been being got get gets".split())
    _LINKS = _PASSIVE | frozenset("""made make makes making getting became become becomes kept keep keeps left leave leaves
        grew grow grows turned turns felt feels seemed seems ran runs""".split())
    # result verbs of one direction back each other ("cut packing costs" backs "greatly reduced packing costs"), never the
    # other direction; as stems (_stem). "improve", "save", "simplify" and "speed" stay their own.
    # shortcut: a short list on purpose, add a verb when one is seen.
    _SAME_WAY = {**dict.fromkeys("cut reduc lower decreas shorten halv".split(), "lower"),
                 **dict.fromkeys("increas rais boost grow grew grown".split(), "raise")}
    # the least a figure right before the thing must be to back a size ("about 300 invoices" backs "hundreds of invoices")
    _SIZES = {"dozens": 24, "hundreds": 200, "thousands": 2000, "millions": 2_000_000}

    def __init__(self, backed: str) -> None:
        self._lines = [[t.lower() for t in _THING_TOKEN.findall(_digits(line))] for line in (backed or "").splitlines()]
        self._at: dict[str, list[tuple[int, int]]] = {}         # each result word's places, by its root (_root)
        self._counted: dict[str, float] = {}                    # each thing and the biggest figure right before it
        for n, words in enumerate(self._lines):
            for k, word in enumerate(words):
                if word[0].isalpha():
                    if root := self._root_at(words, k):
                        self._at.setdefault(root, []).append((n, k))
                elif word[0].isdigit() and not _YEAR.fullmatch(word) and _figure(word).count(".") < 2:     # no year or version
                    # the last word of the group right after it (_after): "250 parcels a shift" counts parcels, not
                    # shifts, and "3,000 customer orders" counts orders, not customers
                    thing = self._after(words, k + 1, len(words))
                    if thing:
                        self._counted[thing] = max(float(_figure(word)), self._counted.get(thing, 0))
        self._known: dict[tuple[str, bool], frozenset[str]] = {}

    def unbacked(self, text: str) -> list[str]:
        """The result phrases of `text` no source backs, as written ("greatly reduced", "became the foundation"); [] when
        none. Each sentence is read a fixed number of times, however many results it states."""
        out: dict[str, None] = {}
        after_own = False                   # the sentence before was the candidate's own work, none of theirs after it
        for sentence in sentences(text):
            said = unwished(sentence)
            found = list(self._RESULT.finditer(said))
            own = self._own_from(said, found[-1].start()) if found else -1
            if own < 0:                     # "I greatly reduced waste": the result is the verb of "I" itself
                own = next((m.start() for m in found if m.group("i") is not None), -1)
            back = self._BACK.match(said) if found and own < 0 and after_own else None
            own = back.end() if back else own   # "I rewrote the alerts. It made the nights markedly calmer."
            whole = self._own_from(said, len(said))
            after_own = whole >= 0 and not self._THEIRS_BETWEEN.search(said, whole)
            theirs = [m.start() for m in self._THEIRS_BETWEEN.finditer(said)] if own >= 0 else []
            tokens = list(_THING_TOKEN.finditer(said)) if found else []
            words, starts = [t.group(0).lower() for t in tokens], [t.start() for t in tokens]
            edges = [bisect.bisect_left(starts, m.start()) for m in found] + [len(words)]
            other = self._other_clause(words, bisect.bisect_left(starts, own)) if own >= 0 else len(words)
            for n, result in enumerate(found):
                k = bisect.bisect_left(theirs, own)
                if own < 0 or result.start() < own or (k < len(theirs) and theirs[k] < result.start()) \
                        or (result.group("word") or "").lower() in self._NOT_RESULT \
                        or other < edges[n] or (result.group("size") and self._subject(words, edges[n])):
                    continue
                last = bisect.bisect_left(starts, result.end())         # the token after the result
                lo = bisect.bisect_left(starts, found[n - 1].end()) if n else 0
                if not self._backs(result, self._thing(result, words, edges[n], last, lo, edges[n + 1])):
                    out[" ".join(result.group(0).split())] = None
        return list(out)

    def _own_from(self, said: str, last: int) -> int:
        """Where the candidate's own work starts in a sentence, before its last result at `last`: after "my", or after the
        first "I" when a verb of work said as done comes before that result (_done); -1 when neither."""
        mine = self._MY.search(said, 0, last)
        if mine:
            return mine.end()
        first = FIRST_PERSON.search(said, 0, last)
        return first.end() if first and _done(said[:last]) else -1

    def _other_clause(self, words: list[str], own: int) -> int:
        """The token where someone else's clause starts after the candidate's work starts at token `own`: the first clause
        of its own when no verb said as done comes before it; len(words) when none."""
        for k in range(own, len(words)):
            if _PAST_WORD.fullmatch(words[k]) and words[k] not in _NOT_DONE:
                break
            if words[k] in self._CLAUSE:
                return k
        return len(words)

    def _subject(self, words: list[str], at: int) -> bool:
        """Whether a size at token `at` opens a clause as its subject: "…, and thousands of clinics use it", "where
        hundreds of guests check in"."""
        return at == 0 or words[at - 1] in self._CLAUSE or words[at - 1] in _JOINERS or words[at - 1] in _STOPS

    @staticmethod
    def _word(result: re.Match) -> str:
        return (result.group("word") or result.group("did") or result.group("role") or result.group("size")).lower()

    def _compares(self, result: re.Match) -> bool:
        """Whether the result is a comparative ("markedly calmer", "far more"): said of a thing before it."""
        word = result.group("word") or ""
        return bool(word) and not (word.lower().endswith("ed") or word.lower() in ("cut", "sped"))

    def _thing(self, result: re.Match, words: list[str], first: int, last: int, lo: int, hi: int) -> str:
        """What a result in the letter is about, as one singular word ('' when it names none). Its tokens run from
        `first` to `last`; the walk stays between `lo` and `hi`, the results before and after it. A verb acts on the words
        after it ("greatly reduced | waiting times | for …"), or on the ones before when it is passive ("waiting times were
        greatly reduced"); "improved | searching | a great deal" names its thing inside, "saved a lot | of time" after it;
        a comparative is said of the thing before it ("made the nights | markedly calmer"), else of the one after it ("far
        fewer | errors"); a role and a size are of what follows ("the foundation for | several tools", "hundreds of |
        hours")."""
        if self._compares(result):
            return self._before(words, first, lo) or self._after(words, last, hi)
        if result.group("did"):
            inside = [w for w in words[first + 1:last] if self._names(w)]
            return singular(inside[0]) if inside else self._after(words, last + (words[last:last + 1] == ["of"]), hi)
        if result.group("role"):
            return self._after(words, last + (words[last:last + 1] in (["of"], ["for"], ["to"])), hi)
        if first > lo and words[first - 1] in self._PASSIVE:
            return self._before(words, first, lo)
        return self._after(words, last, hi)

    def _names(self, word: str) -> bool:
        """Whether a word may name a thing: no function word, pronoun, link verb, adverb or mark."""
        return (word[0].isalpha() and word not in self._NOT_THING and word not in self._LINKS and word not in _PREPOSITIONS
                and word not in _SUBJECTS and word not in _OWN_CLAUSE and word not in _JOINERS and not word.endswith("ly"))

    def _after(self, words: list[str], i: int, hi: int) -> str:
        """The last word of the group a result acts on, from token `i`: it ends at a preposition, a joiner, a mark, a
        clause of its own, or, after a thing, a past form, an "-ing" word or a new determiner ("several tools | used across
        …", "driver calls | every month")."""
        head = ""
        while i < hi and not (words[i] in _STOPS or words[i] in _JOINERS or words[i] in _PREPOSITIONS
                              or words[i] in _SUBJECTS or words[i] in _OWN_CLAUSE):
            if words[i] in self._MEASURES and words[i + 1:i + 2] == ["of"]:     # "the number of | order errors"
                i += 2
                continue
            if head and (_PAST_WORD.fullmatch(words[i]) or _an_ing_verb(words[i]) or words[i] in self._NOT_THING):
                break
            if self._names(words[i]):
                head = words[i]
            i += 1
        return singular(head) if head else ""

    def _before(self, words: list[str], i: int, lo: int) -> str:
        """The thing right before token `i`, past the verbs that link it ("the nights | got | vastly quieter")."""
        j = i - 1
        while j >= lo and (words[j] in self._LINKS or words[j].endswith("ly")):
            j -= 1
        return singular(words[j]) if j >= lo and self._names(words[j]) else ""

    def _backs(self, result: re.Match, thing: str) -> bool:
        """Whether the CV or the notes give this result about this thing (see the class)."""
        stem = self._root(self._word(result))
        if not thing:
            return stem in self._at
        size = (result.group("size") or "").lower()
        if size and self._counted.get(thing, 0) >= self._SIZES[size]:
            return True
        return thing in self._about(stem, self._compares(result))

    def _about(self, stem: str, both: bool) -> frozenset[str]:
        """The words in the stretch of each place the sources use a result word: after it up to a mark, a subject or
        another verb in a past form, and before it too for a comparative (`both`) or a passive ("order errors were
        reduced"). Each line is read once per word asked."""
        if (stem, both) not in self._known:
            found: set[str] = set()
            for n, k in self._at.get(stem, ()):
                line = self._lines[n]
                found.update(self._stretch(line, k, 1, stem))
                if both or (k and line[k - 1] in self._PASSIVE):
                    found.update(self._stretch(line, k, -1, stem))
            self._known[(stem, both)] = frozenset(found)
        return self._known[(stem, both)]

    @classmethod
    def _stretch(cls, line: list[str], k: int, step: int, stem: str):
        """The singular words from token `k` in one direction, up to a mark, a subject, a past form or the same word."""
        j = k + step
        while 0 <= j < len(line) and not (line[j] in _STOPS or line[j] in _SUBJECTS or _PAST_WORD.fullmatch(line[j])
                                          or cls._root_at(line, j) == stem):
            yield singular(line[j])
            j += step

    @classmethod
    def _root_at(cls, line: list[str], k: int) -> str:
        """The root (_root) of the source word at token `k` of a line; '' for a bare "lower", which is no verb of lowering
        unless "to" or a form of "help" comes right before it ("to lower costs", "helped lower costs"): "a lower price
        tier" and "Lower back pain" back no "greatly reduced". "lowered", "lowering" and "lowers" stay verbs.
        shortcut: a CV line that opens with the bare verb ("Lower costs by …") is not read as one."""
        if line[k] == "lower" and not (k and _stem(line[k - 1]) in ("to", "help")):
            return ""
        return cls._root(line[k])

    @classmethod
    def _root(cls, word: str) -> str:
        """What a result word is compared by: its stem, or its direction for a verb of one (see _SAME_WAY)."""
        stem = _stem(word)
        return cls._SAME_WAY.get(stem, stem)


# The words and figures of a text, for what a result is about: "Node.js" and "s.r.o." are one word, "1,200" one figure.
_THING_TOKEN = re.compile(_TOKEN.pattern + r"|\d+(?:[.,]\d+)*")
_ENDINGS = ("ing", "ed", "es", "e", "s")


def _stem(word: str) -> str:
    """One form for a result word's inflections: "reduce", "reduces", "reduced", "reducing" are "reduc"; "simplified" and
    "simplify" are "simplify"; "cutting" is "cut". A comparative keeps its "-er" ("calmer")."""
    w = word.lower()
    for ending in _ENDINGS:
        if w.endswith(ending) and len(w) - len(ending) >= 3:
            w = w[:-len(ending)]
            break
    if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "aeiouls":       # "cutting", "stopped"
        w = w[:-1]
    return w[:-1] + "y" if w.endswith("i") else w


# A figure, with its thousands groups ("60 000", "60,000", "60.000") read as one number.
FIGURE = re.compile(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f,.]\d{3})+(?!\d)(?:[.,]\d{1,2}(?!\d))?|\d+(?:[.,]\d+)*")
# In the text checked, a digit right after a letter is part of a name ("k8s", "S3", "EC2", "Python3"), not a figure it
# states (#78); "10x" stays one. The name takes its dotted parts too ("Python3.12", "v2.1", group `name`), so "12" is no
# figure, and nor are "Q4" and "H2" (#113). Sources are read with FIGURE as before: whatever digit they hold backs that figure.
STATED = re.compile(r"(?P<name>[A-Za-z]\d+(?:\.\d+)*)"
                    r"|(?<![\d.,A-Za-z])\d{1,3}(?:[ \u00a0\u202f,.]\d{3})+(?!\d)(?:[.,]\d{1,2}(?!\d))?|(?<![A-Za-z\d])\d+(?:[.,]\d+)*")
# A figure used as an amount of something: "5 years", "40%", "1,200 users", "3x" – a claim, not a reference ("situation 3").
# A measure (a time, a share, a multiple) stays with its figure (#149): "5 %" in a CV backs "5 %" and "five per cent", never
# "a team of five" or "5 years". A count of people or things and a scale ("1,200 users", "2 million") back the figure alone.
_MEASURES = {"year": r"years?|yrs", "month": r"months?", "week": r"weeks?", "day": r"days?", "hour": r"hours?",
             "percent": r"%|per ?cent", "times": r"times|x\b"}
_UNIT = (r"\s*(?:\+\s*)?(?:" + "|".join(f"(?P<{name}>{forms})" for name, forms in _MEASURES.items()) +
         r"|users|customers|clients|people|persons?|developers|engineers|employees|members|teams?|projects|countries|languages|"
         r"million|thousand|k\b)")
_NUMBER_WORDS = {w: str(n) for n, w in enumerate(("two three four five six seven eight nine ten eleven twelve").split(), 2)}  # not "one": "one team"
# A number word counts something when a unit comes right after it or one or two words later ("five years", "five senior
# engineers"), when it ends a team ("a team of five", "a staff of three") or in a hyphen form for people ("a five-person
# team"): read as digits, the figure check sees it (#149, L4). "five of us" and "two main reasons" count nothing.
_NUMBER_WORD = re.compile(r"\b(" + "|".join(_NUMBER_WORDS) + r")\b", re.IGNORECASE)
_NEXT_WORD = re.compile(r"\s+[A-Za-z][A-Za-z-]*")
_GROUP_OF = re.compile(r"\b(?:teams?|group|crew|staff|squad|department)\s+of\s+$", re.IGNORECASE)
_PER_HEAD = re.compile(r"-(?:person|people|member|strong)\b", re.IGNORECASE)


def _counts(text: str, found: re.Match) -> bool:
    """Whether the number word `found` counts something (_NUMBER_WORD); a few words around it are read, no more."""
    if _PER_HEAD.match(text, found.end()) or _GROUP_OF.search(text, max(0, found.start() - 20), found.start()):
        return True
    end = found.end()
    for _ in range(3):
        if _UNIT_AFTER.match(text, end):
            return True
        word = _NEXT_WORD.match(text, end)
        if not word:
            return False
        end = word.end()
    return False


def _figure(text: str) -> str:
    """One way to write a figure: thousands groups joined, a decimal comma as a point, no leading zeros ("01" is "1")."""
    t = re.sub(r"[ \u00a0\u202f]", "", text)
    if re.fullmatch(r"\d{1,3}(?:[,.]\d{3})+", t):
        t = re.sub(r"[,.]", "", t)
    t = re.sub(r",(\d{1,2})$", r".\1", t)
    return ".".join(part.lstrip("0") or "0" for part in re.split(r"[.,]", t))


_SCALED = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s?(k|K|M|million)\b")


def _digits(text: str) -> str:
    """Number words that count something ("five years", "a team of five": _counts) and scaled figures ("60k", "1.5M")
    written as plain digits, so they are checked like "5 years" and "60000"."""
    from decimal import Decimal

    def scaled(m: re.Match) -> str:              # the unit stays: "40k" is still an amount, now 40000 k
        value = Decimal(m.group(1).replace(",", ".")) * (1000 if m.group(2) in ("k", "K") else 1_000_000)
        return f"{value.normalize():f} {m.group(2)}"
    text = text or ""
    return _SCALED.sub(scaled, _NUMBER_WORD.sub(lambda m: _NUMBER_WORDS[m.group(1).lower()] if _counts(text, m) else m.group(0), text))


def _amount(plain: str, figure: str) -> bool:
    return bool(re.search(r"(?<![\d.,])" + re.escape(figure) + _UNIT, plain, re.IGNORECASE))


def as_quantity(text: str, figure: str) -> bool:
    """Whether a text uses this figure as an amount ("5 years", "40%"), not as a name or reference ("situation 3")."""
    return _amount(_digits(text), figure)


# A date in a source ("05/2019", "2026-10-01", "1.10.2026"): its numbers back a date, never an amount like "5 years".
_DATE = re.compile(r"(?<![\d.,/])(?:(?:19|20)\d\d[-/.](?:0?[1-9]|1[0-2])(?:[-/.]\d{1,2})?|\d{1,2}[-/.](?:0?[1-9]|1[0-2])[-/.]\d{2,4}"
                   r"|(?:0?[1-9]|1[0-2])[-/.](?:19|20)\d\d)(?![\d/])")


def _known(texts) -> tuple[set[str], set[str], dict[str, set[str]]]:
    """(whole figures, all figures and their parts, the measures each figure said with one has). A figure said with a
    measure ("5 %", "3 years": _measure) backs that measure alone, so it is no whole figure or part for the rest ("a team
    of five"). The parts of a date or a version back a date or a reference only."""
    plain = [_digits(text) for text in texts]
    dates = {part.lstrip("0") or "0" for text in plain for d in _DATE.findall(text) for part in re.split(r"[-/.]", d)}
    whole, measured = set(), {}
    for text in plain:
        undated = _DATE.sub(" ", text)
        for found in FIGURE.finditer(undated):
            unit = _measure(undated, found.end())
            if unit:
                measured.setdefault(_figure(found.group(0)), set()).add(unit)
            else:
                whole.add(_figure(found.group(0)))
    return whole, whole | dates | {part for f in whole for part in f.split(".")}, measured


def unbacked_figures(text: str, sources=(), references=(), brackets_ok: bool = True) -> list[str]:
    """The figures a text states that its sources do not give: a model may invent them (years, users, per cent …).
    `sources` are the person's own (CV, notes, facts, what they typed): they back any figure. `references` (the posting,
    the question) may be repeated as a reference – "your team of 50" – but never back an amount the text claims, such
    as "my 5 years". A part in [square brackets] is the person's to fill in and is skipped where `brackets_ok`.
    A date or a version is known when each of its parts is. A figure a source says with a measure ("5 %") backs only the
    same figure with the same measure (_known). Limit: figures are compared, not claims, so a bare "3" in the person's
    sources backs every "3"."""
    (own, own_parts, own_measured), (_, quoted_parts, quoted_measured) = _known(sources), _known(references)
    body = _digits(re.sub(r"\[[^\]]*\]", "", text or "") if brackets_ok else text or "")

    def backed(figure: str, units: set[str]) -> bool:
        """`units`: the measure of each place the text states the figure ('' for none)."""
        whole, parts = _figure(figure), _figure(figure).split(".")
        left = units - own_measured.get(whole, set())     # "5 %" of your own backs "five per cent", "3 years" a "3-year plan"
        if not left:
            return True
        if _amount(body, figure):                         # an amount you claim: only a whole figure of your own backs it
            return whole in own
        return whole in own_parts or whole in quoted_parts or left <= quoted_measured.get(whole, set()) \
            or (len(parts) > 2 and all(p in own_parts | quoted_parts for p in parts))
    stated: dict[str, set[str]] = {}                      # each figure once, so the text is searched once per figure
    for found in STATED.finditer(body):
        if not found.group("name") and not _version(body, found):
            stated.setdefault(found.group(0), set()).add(_measure(body, found.end()))
    return [figure for figure, units in stated.items() if not backed(figure, units)]


# a tool's names, as keywords knows them ("Python", "Java", "Node", ".NET"): a dotted number after one is its version
_TOOLS = frozenset(n for name, spellings in keywords.VOCABULARY.items() for n in (name, *spellings))
_UNIT_AFTER = re.compile(_UNIT, re.IGNORECASE)
_MEASURE_AFTER = re.compile(r"-?" + _UNIT, re.IGNORECASE)


def _measure(text: str, end: int) -> str:
    """The measure a figure that ends at `end` is said with ("year", "percent" …: _MEASURES), also in a hyphen form ("a
    5-year plan"); '' for a count, a scale or no unit. Only the unit right after the figure counts: "5 drivers a year"
    counts drivers."""
    found = _MEASURE_AFTER.match(text, end)
    return (found.lastgroup or "") if found else ""


def _version(body: str, found: re.Match) -> bool:
    """Whether a figure is a version: a dotted number right after a tool's name ("Python 3.12", "Java 1.8"), with no
    unit after it ("Python 2.5 years" is an amount). "Java 17" stays a figure: without a dot it may count something (#113)."""
    if not re.fullmatch(r"\d+(?:\.\d+)+", found.group(0)) or _UNIT_AFTER.match(body, found.end()):
        return False
    before = body[max(0, found.start() - 30):found.start()]
    words = before.split()
    return before.endswith((" ", "\u00a0")) and bool(words) and words[-1].lstrip("(\"'“‘") in _TOOLS


def rejected(problems: list[str], what: str = "version") -> str:
    """The note sent back with the next request when a draft broke a rule."""
    return f"\nYour previous {what} was rejected. Fix these problems:\n" + "\n".join(f"- {p}" for p in problems) + "\n"
