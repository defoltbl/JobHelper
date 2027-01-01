"""Make a scraped job description readable.

Job boards hand over the posting as one long line: headings, list items and
paragraphs run together. This puts the line breaks back for display. It only
adds line breaks and list marks; no word is changed, added or removed (apart
from the board's own "Show more Show less" buttons).
"""
from __future__ import annotations

import re
import unicodedata

# Section headings as postings write them. Longest first, so "Bonus qualifications" wins over "Bonus".
_HEADINGS = sorted([
    "About the role", "About the job", "About the team", "About the company", "About us", "About you",
    "Responsibilities", "Key responsibilities", "Your responsibilities", "What you will do", "What you'll do", "What you’ll do",
    "Your role", "The role", "Your tasks", "Tasks", "Your mission", "Job description", "Role overview", "Overview",
    "Requirements", "Key requirements", "Qualifications", "Minimum qualifications", "Preferred qualifications",
    "Bonus qualifications", "Basic qualifications", "Required skills", "Skills", "Must have", "Must-have", "Nice to have",
    "Nice-to-have", "What we expect", "What we are looking for", "What we're looking for", "What you bring", "Who you are",
    "Your profile", "Your skills", "Experience", "Education",
    "What we offer", "We offer", "Benefits", "Perks", "Bonuses", "Why join us", "Why us", "Our offer", "What's in it for you",
    "How to apply", "Application process", "Hiring process", "Next steps", "Compensation Range", "Compensation", "Salary",
    "Our team", "Who we are", "Equal opportunity",
    "Co budete dělat", "Co nabízíme", "Co očekáváme", "Požadujeme", "Nabízíme", "Náplň práce",
], key=len, reverse=True)
_HEADING_RE = re.compile(
    r"(?<![\w-])(" + "|".join(re.escape(h) for h in _HEADINGS) + r")(?=:?\s+[A-Z0-9€$(“\"•\-–]|:)(?![\w-])")
_JUNK = re.compile(r"\s*(?:Show more\s*Show less|Show more|Show less|…?\s*See more)\s*$", re.IGNORECASE)
# "Work That Ships: We capture…" - a short capitalised label followed by a colon starts a list item
_LABEL = re.compile(r"(?:(?<=[.!?a-z0-9)]) +|(?<=\n))((?:[A-Z][\w'’&/-]*)(?: (?:[A-Z][\w'’&/-]*|and|of|for|the|to|in|on|a|&)){0,5}:) +(?=[A-Z0-9€$])")
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(])")


def unmarked(text: str) -> str:
    """The text with no combining mark (Unicode category Mn) after NFKD: "Pássword" and "Contraseña" read as
    "Password" and "Contrasena". Only the privacy rules of a form read a text so: no other rule loses a mark."""
    if text.isascii():
        return text
    return "".join(c for c in unicodedata.normalize("NFKD", text) if unicodedata.category(c) != "Mn")


def strip_tags(text: str) -> str:
    """Text from a job board without its HTML: entities read, tags removed, spaces tidied."""
    import html
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def readable(text: str) -> str:
    """The description with headings on their own lines, list items marked and long blocks split."""
    text = _JUNK.sub("", (text or "").strip())
    if not text:
        return ""
    if text.count("\n") >= 4:                       # already laid out: only tidy the spacing
        return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+\n", "\n", text)).strip()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*[•·▪●◦]\s*", "\n• ", text)   # list marks the board kept inline

    # a heading only counts when it starts the text or follows the end of a sentence or item
    def heading(m: re.Match) -> str:
        before = text[:m.start()].rstrip()
        if before and before[-1] not in ".!?:)\n" and not before.endswith(("•",)) and len(before) > 0:
            # mid-sentence ("strong experience in …"): leave it alone, unless a run of headings/list follows a lowercase word
            if not re.search(r"[a-z0-9)]$", before) or m.group(1)[0].islower():
                return m.group(0)
            if before.split(" ")[-1][:1].islower() and m.group(1).lower() in ("experience", "skills", "salary", "tasks", "education", "overview"):
                return m.group(0)
        return f"\n\n{m.group(1).upper()}\n"
    text = _HEADING_RE.sub(heading, text)
    text = re.sub(r"\n:\s*", "\n", text)            # "Requirements: …" - the colon went with the heading
    text = re.sub(r"\n +", "\n", text)
    text = _LABEL.sub(lambda m: f"\n• {m.group(1)} ", text)

    blocks = []
    for block in text.split("\n"):
        block = block.strip()
        if len(block) <= 420 or block.startswith("•") or block.isupper():
            blocks.append(block)
            continue
        part, size = [], 0                          # a long paragraph: a break every few sentences
        for sentence in _SENTENCE.split(block):
            if size and size + len(sentence) > 380:
                blocks += [" ".join(part), ""]
                part, size = [], 0
            part.append(sentence)
            size += len(sentence) + 1
        blocks.append(" ".join(part))
    out = "\n".join(blocks)
    out = re.sub(r"\n(?=• )", "\n", out)
    out = re.sub(r"([^\n])\n(?=[A-ZÁ-Ž0-9 '’&/-]{3,}\n)", r"\1\n\n", out)     # an empty line before a heading
    out = re.sub(r"\n{2,}(?=• )", "\n", out)       # list items sit right under their heading
    return re.sub(r"\n{3,}", "\n\n", out).strip()


def tidy_lines(text) -> str:
    """Pasted text with its line ends tidied: one kind of line end, no spaces at line ends, at most one empty line
    in a row (the words are left as they are)."""
    lines = [ln.rstrip() for ln in str(text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out = "\n".join(lines).strip()
    while "\n\n\n" in out:
        out = out.replace("\n\n\n", "\n\n")
    return out


# Scripts that are not Latin letters: Japanese kana, Chinese characters, Hangul, Cyrillic, Greek, Arabic, Hebrew, Thai,
# Devanagari. The window's own `hasNonLatin` (Main.qml) lists the same ranges; a test keeps the two lists equal.
NON_LATIN_RANGES = ("\u3040-\u30ff", "\u3400-\u9fff", "\uac00-\ud7af", "\u0400-\u04ff", "\u0370-\u03ff",
                    "\u0600-\u06ff", "\u0590-\u05ff", "\u0e00-\u0e7f", "\u0900-\u097f")
_NON_LATIN = re.compile("[" + "".join(NON_LATIN_RANGES) + "]")


def sentence(text) -> str:
    """The text as a sentence with one full stop: a name such as "Tailspin Toys s.r.o." or a question already ends it."""
    text = str(text or "").rstrip()
    return text if not text or text.endswith((".", "!", "?", "…")) else text + "."


def shorten(text: str, most: int) -> str:
    """At most `most` characters, cut at a word boundary and ended with "…" when it was longer."""
    if len(text) <= most:
        return text
    head = text[:most - 1]
    if " " in head:
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:.") + "…"


def has_non_latin(text) -> bool:
    """Whether a text has letters of another script than Latin (punctuation such as ’ or – is fine)."""
    return bool(_NON_LATIN.search(str(text or "")))


def plain_letters(text) -> str:
    """The text without accents, its case kept ("Projektový Manažer" → "Projektovy Manazer"): for a file name."""
    return unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode()


def fold(text) -> str:
    """Lower case without accents ("Projektový Manažer" → "projektovy manazer"): how words are compared when the
    accents may or may not be typed. The one accent fold of the app (#98)."""
    return plain_letters(text).lower()


def words(text) -> list[str]:
    """The words of a text, folded, in order. Every sign between two words parts them: `fold` alone drops a curly
    apostrophe or a dash, and "Contoso–Junior" became one word."""
    return re.findall(r"[a-z0-9]+", fold(re.sub(r"[^\w\u0300-\u036f]+", " ", str(text or ""))))
