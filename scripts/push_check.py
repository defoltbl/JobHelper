#!/usr/bin/env python3
"""Check what a push would publish, before it leaves this Mac.

    python scripts/push_check.py                      # check the whole history of this repository
    python scripts/push_check.py --repo PATH          # check another repository (a bare copy too)
    python scripts/push_check.py --install-hook       # run the check by itself before every git push

The check looks at every commit that a push would send, at every file in those commits
(also inside Word files and PDFs), and at the message and tagger of every annotated tag that it
would send. Without a push it asks each remote which tags it has. It stops the push when it finds:

- a personal detail of the owner: the name, an email address, a phone number or a profile
  address. They are read at run time from the master CV and the mailbox settings in the data
  home (and from push_check_words.txt there, one word per line), so the list itself is never
  in the repository. Allowed: the README's "## Author" section and the copyright line of LICENSE.md
  ("Copyright (c) …" or "Required Notice: Copyright …"), and the name of an author, committer or tagger;
- a secret: an API key, a token, a password, a private key;
- an author, committer or tagger email that is not a GitHub noreply address;
- an assistant credit line in the message of a commit or a tag;
- the data folder or a .env file.

What it reports names the kind and the place, never the private word itself. Each run says which kinds of
personal detail it looks for. It never passes what it could not read. It stops the push when:

- a master CV is set but cannot be read, has no clear name at its top, or its first line is not the name the app knows;
- push_check_words.txt is there but cannot be read;
- a Word file or PDF cannot be opened, or git does not give an object (Git 2.50 or newer is needed).

Without a master CV (a contributor, CI) the check still runs, and says that the details of a CV are not checked.
Pictures and sounds (SKIP, with a zero byte in the file), and what a Word file holds besides its text, are not
read: the check says how many there were.
"""
from __future__ import annotations

import argparse
import io
import os
import re
import shlex
import subprocess
import sys
import zipfile
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ZERO = "0" * 40
PROJECT = "JobHelper"        # the repository's own address github.com/<owner>/JobHelper is public anyway (badges need it)
NOREPLY = "@users.noreply.github.com"

SECRETS = {
    "an Anthropic API key": r"sk-ant-[A-Za-z0-9_\-]{10,}",
    "an API key (sk-…)": r"\bsk-[A-Za-z0-9]{20,}",
    "a GitHub token": r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}",
    "an AWS key": r"\bAKIA[0-9A-Z]{16}\b",
    "a Slack token": r"\bxox[baprs]-[A-Za-z0-9-]{10,}",
    "a Google API key": r"\bAIza[0-9A-Za-z_\-]{30,}",
    "a private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "a web token (JWT)": r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
    # also JOOBLE_API_KEY=…, ADZUNA_APP_KEY=…: the secret word may end a longer setting name
    "a password or key in a setting": r"(?i:\b\w*(?:password|passwd|secret|api_key|apikey|app_key|app_id|token))\s*[=:]\s*[\"']?(?P<value>[A-Za-z0-9/+_\-]{16,})",
}
UNREADABLE = "a Word file or PDF that could not be read (it may hide a personal detail)"
CREDIT = re.compile(r"(?im)^\s*(co-authored-by:|.*generated with \[?claude code)")
SKIP = (".png", ".jpg", ".icns", ".wav", ".ico")        # pictures and sounds; endings are compared in small letters
DOCUMENTS = (".docx", ".pdf")
GIT_TOO_OLD = ("Git 2.50 or newer is needed to read the file names of a push. See yours with `git --version`; update it with "
               "macOS Software Update (Command Line Tools) or `brew install git`")
REF_UNREAD = "git named a branch to push in a way the check does not know (update this script or git)"


@dataclass(frozen=True)
class Finding:
    """One thing that must not be published: what kind, and where (never the private word itself)."""
    kind: str
    where: str

    def __str__(self) -> str:
        return f"{self.kind}: {self.where}"


class PrivateWordsUnread(RuntimeError):
    """The owner's details cannot be known, so nothing may be pushed. The message says what to do; it never holds a
    private word, a file name of the owner or the text of the fault (that text may hold them)."""


@dataclass
class PrivateWords:
    """The owner's details to look for, read from their own data (never stored in the repository)."""
    words: list[str]
    kinds: list[str] = field(default_factory=lambda: ["own word list"])      # what the words are, for the output
    whole_name: str = ""        # a name with only short words ("Li Wu"): looked for as a whole, not inside other words

    WORD_LIST = "push_check_words.txt"      # in the data home
    CV_UNREAD = ("your master CV is set but cannot be read ({fault}). Nothing was pushed. The likeliest cause is a CV you "
                 "just updated: choose the CV again in the app, then push again.")
    OPTIONS_UNREAD = ("your master CV is set but cannot be read: the app's Options, which name it, do not open ({fault}). "
                      "Nothing was pushed. Start the app and do what its start-up check says, then push again.")
    NO_NAME = ("your master CV has no clear name at its top. Nothing was pushed. The likeliest cause is a CV you just "
               "updated (a new layout, or a scan without text): put your name alone on the first line of the CV (at "
               "most 4 words, no comma, no title), choose the CV again in the app, then push again.")
    LIST_UNREAD = (f"your own word list {WORD_LIST} cannot be read ({{fault}}). Nothing was pushed. Save it as plain "
                   "text (UTF-8) that you may open, then push again.")

    def __post_init__(self) -> None:
        self._lowered = [w.lower() for w in self.words]
        self._whole = re.compile(rf"(?<![a-z]){re.escape(self.whole_name.lower())}(?![a-z])") if self.whole_name else None
        hidden = [self._parts(w) for w in sorted(self.words, key=len, reverse=True) if w.strip()]      # an address before the name in it
        if self.whole_name:
            hidden.append(rf"(?<![a-z]){self._parts(self.whole_name)}(?![a-z])")
        self._hidden = re.compile("|".join(hidden), re.IGNORECASE) if hidden else None

    @staticmethod
    def _parts(word: str) -> str:
        """A pattern for a private word, with any marks between its parts: a path has "Li_Wu" for "Li Wu"."""
        return r"[\W_]+".join(map(re.escape, word.split()))

    def found_in(self, text: str) -> bool:
        low = text.lower()
        return any(w in low for w in self._lowered) or bool(self._whole and self._whole.search(low))

    def hidden_in(self, text: str) -> str:
        """The text for the output, each private word in it as "[hidden]": a path or git's own message may hold one."""
        return self._hidden.sub("[hidden]", text) if self._hidden else text

    @property
    def summary(self) -> str:
        """What the check looks for, for the output: the kinds only, never a value."""
        looks = f"looking for these private details: {', '.join(self.kinds)}."
        if "name" in self.kinds:
            return looks
        if self.kinds:
            return f"no master CV is set, so the details of a CV are not checked; {looks}"
        return "no master CV is set, so the owner's details are not checked, only secrets and commit emails."

    @classmethod
    def from_data_home(cls) -> "PrivateWords":
        """Raises PrivateWordsUnread when a detail that is there cannot be read."""
        sys.path.insert(0, str(ROOT))
        from jobhelper import config, cover_letter
        found: dict[str, set[str]] = {}
        name, text = "", cls._cv_text()
        if text is not None:
            name = cover_letter.LetterHead.clear_name(text)
            if not name or cls._is_not_the_name(name):
                raise PrivateWordsUnread(cls.NO_NAME)
            found["name"] = set(re.findall(r"[^\W\d_]{3,}", name))
            found["e-mail"] = set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text))
            found["phone"] = set()
            for phone in re.findall(r"\+?\d[\d \-()]{8,}\d", text):
                digits = re.sub(r"\D", "", phone)
                if len(digits) >= 9:
                    found["phone"] |= {phone.strip(), digits, digits[-9:]}
            found["profile links"] = {u.rstrip("/.,)") for u in re.findall(r"(?:linkedin\.com/in/|github\.com/)[\w\-./]+", text)}
        found["mail accounts"] = {str(config.IMAP_USER or ""), str(config.IMAP_USER_2 or "")}
        found["own word list"] = cls._own_words(config.HOME.library / cls.WORD_LIST)
        found = {kind: {w for w in words if len(w) >= 3} for kind, words in found.items()}
        whole_name = "" if found.get("name") else name
        return cls(sorted(set().union(*found.values())),
                   [kind for kind, words in found.items() if words or (kind == "name" and whole_name)], whole_name)

    @classmethod
    def _is_not_the_name(cls, first_line: str) -> bool:
        """A headline ("Software Engineer") looks like a name: it is not one when it shares no word with a name the app knows."""
        words = cls._name_words(first_line)
        return any(known and not known & words for known in map(cls._name_words, cls._known_names()))

    @staticmethod
    def _name_words(name: str) -> set[str]:
        """The words of a name in small letters, as written and without accents (either may be typed)."""
        from jobhelper import textfmt
        return set(re.findall(r"[^\W\d_]+", f"{name.lower()} {textfmt.fold(name)}"))

    @staticmethod
    def _known_names() -> list[str]:
        """The person's name in the CV analysis and in My details; one that is not given or cannot be read is not there."""
        from jobhelper import config, details
        names = []
        for read in (lambda: config.PROFILE.load().get("name"), lambda: details.full_name(details.load())):
            try:
                names.append(str(read() or ""))
            except Exception:  # noqa: BLE001 - no file, no key, a damaged file: this name is not known, the CV still is
                continue
        return names

    @classmethod
    def _cv_text(cls) -> str | None:
        """The text of the master CV, None when none is set. Not CvSource: it reads a CV that cannot be read as no CV."""
        from jobhelper import agent1_cv, config
        try:                                                # not ui_settings(): it reads Options that do not open as none
            chosen, cv = agent1_cv.chosen_cv(config.UI_SETTINGS.load() or {})
        except Exception as err:  # noqa: BLE001 - no key, a damaged file: whether a CV is set is not known
            raise PrivateWordsUnread(cls.OPTIONS_UNREAD.format(fault=type(err).__name__)) from None
        try:
            if chosen and cv is None:                       # find_cv would take another CV: it may be another person's
                raise FileNotFoundError
            cv = cv or agent1_cv.find_cv()
            return agent1_cv.read_cv_text(cv) if cv else None
        except Exception as err:  # noqa: BLE001 - any reader fault
            raise PrivateWordsUnread(cls.CV_UNREAD.format(fault=type(err).__name__)) from None

    @classmethod
    def _own_words(cls, path: Path) -> set[str]:
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()      # a hidden mark at the start is not part of a word
        except FileNotFoundError:
            return set()
        except (OSError, ValueError) as err:
            raise PrivateWordsUnread(cls.LIST_UNREAD.format(fault=type(err).__name__)) from None
        return {line.strip() for line in lines if line.strip() and not line.startswith("#")}


class PushCheck:
    """Everything a push would publish, checked against the rules above."""

    LICENCE_FILES = ("LICENSE.md", "LICENSE")      # the licence, and its name in older commits
    REMOTE_SECONDS = 20                            # how long one remote may take to list its tags

    def __init__(self, repo: Path, private: PrivateWords) -> None:
        self._repo = Path(repo)
        self._private = private
        self._own_addresses = [f"{w.lower()}/{PROJECT.lower()}" for w in private.words if w.lower().startswith("github.com/")]
        self._skipped: Counter[str] = Counter()             # files not read, by type
        self._skipped_in_word = 0
        self._secrets = {kind: re.compile(rx) for kind, rx in SECRETS.items()}

    def _git(self, *args: str, binary: bool = False, stdin: bytes | None = None, **run):
        done = subprocess.run(["git", "-C", str(self._repo), *args], input=stdin, capture_output=True, **run)
        if done.returncode:
            raise RuntimeError(done.stderr.decode("utf-8", "ignore").strip() or f"git {' '.join(args)} failed")
        return done.stdout if binary else done.stdout.decode("utf-8", "ignore")

    # ── what a push sends ────────────────────────────────────────────────────
    @staticmethod
    def pushed(lines: Iterable[str]) -> list[tuple[str, str]]:
        """The (local, remote) pairs git gives a pre-push hook: "<local ref> <local sha> <remote ref> <remote sha>" on each
        line. Only the local ref can hold a space ("HEAD@{1 day ago}"), so a line is split from the right."""
        pairs = []
        for line in filter(str.strip, lines):
            parts = line.rstrip("\n").rsplit(" ", 3)
            if len(parts) != 4:                              # a line left out would be a branch pushed without a check
                raise RuntimeError(REF_UNREAD)
            pairs.append((parts[1], parts[3]))
        return pairs

    def commits(self, ranges: list[tuple[str, str]] | None = None) -> list[str]:
        """The commits to check: for each (local, remote) pair those the remote does not have; without pairs, every
        commit no remote has (all of them in a repository that was never pushed). A commit that any remote branch
        already has is public already and is not checked again: GitHub's own commit of a squashed pull request
        (committer noreply@github.com) is on main, and every later branch contains it."""
        if not ranges:
            return self._git("rev-list", "--all", "--not", "--remotes").split()
        out: list[str] = []
        for local, remote in ranges:
            if local == ZERO:                               # a branch is deleted: nothing is sent
                continue
            spec = ([local] if remote == ZERO else [local, f"^{remote}"]) + ["--not", "--remotes"]
            out += self._git("rev-list", *spec).split()
        return list(dict.fromkeys(out))

    def tags(self, ranges: list[tuple[str, str]] | None = None) -> list[str]:
        """The tag objects to check, also those on a commit that is public already: the annotated tags among the pairs,
        or without a push every one no remote has. A lightweight tag is only a name for its commit."""
        if ranges is not None:
            known = {ZERO} | {remote for _local, remote in ranges}      # a deleted ref, or what the remote has there
            return [local for local, _remote in ranges
                    if local not in known and self._git("cat-file", "-t", local).strip() == "tag"]
        refs = [line.split() for line in self._git("for-each-ref", "--format=%(objectname) %(objecttype)", "refs/tags").splitlines()]
        own = [sha for sha, kind in refs if kind == "tag"]
        public = self._remote_tags() if own else set()
        return [sha for sha in own if sha not in public]

    def _remote_tags(self) -> set[str]:
        """The tag objects the remotes have. Git keeps no copy of a remote's tags, so each remote is asked, without a
        question to the person. One that does not answer adds none: its tags are then checked again, the safe side."""
        ssh = os.environ.get("GIT_SSH_COMMAND") or self._git("config", "--default", "ssh", "--get", "core.sshCommand").strip()
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "", "GIT_SSH_COMMAND": f"{ssh} -o BatchMode=yes"}
        found: set[str] = set()
        for remote in self._git("remote").splitlines():
            try:
                listed = self._git("ls-remote", "--tags", remote, env=env, timeout=self.REMOTE_SECONDS)
            except (RuntimeError, subprocess.TimeoutExpired):
                continue
            found |= {line.split("\t")[0] for line in listed.splitlines()}
        return found

    # ── the checks ───────────────────────────────────────────────────────────
    def check_commit(self, sha: str) -> list[Finding]:
        author, committer, message = self._git("show", "-s", "--format=%ae%x00%ce%x00%B", sha).split("\x00", 2)
        where = f"commit {sha[:9]}"
        return (self._check_email("author", author, where) + self._check_email("committer", committer, where)
                + self._check_message(message, where))

    def check_tag(self, sha: str) -> list[Finding]:
        """A tag object, and the tag under it when it is a tag of a tag."""
        head, _, message = self._git("cat-file", "tag", sha).partition("\n\n")
        name = re.search(r"(?m)^tag (.*)", head)[1]
        where = f"tag {name}"
        found = self._check_message(message, where)
        if tagger := re.search(r"(?m)^tagger (?:.*<(.*)>)?", head):      # very old tags have no such line
            found += self._check_email("tagger", tagger[1] or "", where)
        if self._private.found_in(name):
            found.append(Finding("a personal detail in the name of a tag", where))
        if inner := re.match(r"object (\w+)\ntype tag\n", head):
            found += self.check_tag(inner[1])
        return found

    @staticmethod
    def _check_email(who: str, email: str, where: str) -> list[Finding]:
        return [] if email.strip().endswith(NOREPLY) else [Finding(f"the {who} email is not a GitHub noreply address", where)]

    def _check_message(self, message: str, where: str) -> list[Finding]:
        """The message of a commit or a tag."""
        kinds = self._secrets_in(message)
        if CREDIT.search(message):
            kinds.append("an assistant credit line")
        if self._private.found_in(message):
            kinds.append("a personal detail")
        return [Finding(f"{kind} in the message", where) for kind in kinds]

    def _secrets_in(self, text: str) -> list[str]:
        """The kinds of secret the text holds."""
        return [kind for kind, rx in self._secrets.items() if any(self._random(m) for m in rx.finditer(text))]

    def check_file(self, path: str, data: bytes) -> list[Finding]:
        if path == ".env" or path.endswith("/.env") or path.startswith("data/"):
            return [Finding("a private file (the data folder or .env)", path)]
        low = path.lower()
        if low.endswith(SKIP) and b"\0" in data:             # text with such an ending ("notes.PNG") is read
            self._skipped[next(kind for kind in SKIP if low.endswith(kind))] += 1
            return []
        text = self._text_of(path, data)
        if text is None:
            return [Finding(UNREADABLE, path)]
        found = [Finding(kind, path) for kind in self._secrets_in(text)]
        lines = text.splitlines()
        allowed = self._allowed_lines(path, lines)
        for number, line in enumerate(lines, 1):
            if number in allowed:
                continue
            if self._private.found_in(self._without_own_address(line.lower())):
                found.append(Finding("a personal detail", f"{path}:{number}" if not low.endswith(DOCUMENTS) else path))
                if low.endswith(DOCUMENTS):
                    break
        return found

    def _without_own_address(self, low: str) -> str:
        """The line without this repository's own GitHub address (the owner's name in it is public with the repository)."""
        for address in self._own_addresses:
            low = low.replace(address, "")
        return low

    @property
    def not_read(self) -> str:
        """What the check did not read, for the output ("" = it read everything): the person looks at it."""
        parts = [f"{count} {kind}" for kind, count in self._skipped.most_common()]
        if self._skipped_in_word:
            parts.append(f"{self._skipped_in_word} file{'s' if self._skipped_in_word > 1 else ''} inside Word files")
        return f"not read: {', '.join(parts)}. Look at them yourself." if parts else ""

    @staticmethod
    def _random(match: re.Match) -> bool:
        """A real secret is random: a test's made-up value ("abcdabcdabcdabcd") has few different characters."""
        value = match.groupdict().get("value")
        return value is None or len(set(value)) >= 10

    @staticmethod
    def _allowed_lines(path: str, lines: list[str]) -> set[int]:
        """Where the owner may be named: README's Author section (the last one), and the licence's copyright line
        (LICENSE.md; LICENSE in commits from before 17 October 2026)."""
        if path == "README.md" and "## Author" in lines:
            return set(range(lines.index("## Author") + 1, len(lines) + 1))
        if path in PushCheck.LICENCE_FILES:
            return {n for n, line in enumerate(lines, 1) if line.startswith(("Copyright (c)", "Required Notice: Copyright"))}
        return set()

    def _text_of(self, path: str, data: bytes) -> str | None:
        try:
            if path.lower().endswith(".docx"):
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    files = [p for p in z.namelist() if not p.endswith("/")]
                    read = [p for p in files if p.lower().endswith((".xml", ".rels"))]
                    text = "\n".join(z.read(p).decode("utf-8", "ignore") for p in read)
                    self._skipped_in_word += len(files) - len(read)
                    return text
            if path.lower().endswith(".pdf"):
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(data))
                meta = " ".join(str(v) for v in (reader.metadata or {}).values())
                return meta + "\n" + "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception:  # noqa: BLE001 - any reader fault (a broken file, no pypdf): the caller reports the file
            return None
        return data.decode("utf-8", "ignore")

    def run(self, ranges: list[tuple[str, str]] | None = None) -> list[Finding]:
        commits = self.commits(ranges)
        findings = [finding for sha in self.tags(ranges) for finding in self.check_tag(sha)]
        for sha in commits:
            findings += self.check_commit(sha)
        if commits:
            # a new branch has no remote tip, and git gave every file of the history again (1.7 GB, minutes). Only a
            # remote's main counts as public here: another branch may be gone there, and its files only look public
            paths = self._paths(commits, self._remote_tips(ranges) + self._remote_mains() if ranges else ["--remotes"])
            for sha, data in self._blobs(list(paths)):
                findings += self.check_file(paths[sha], data)
        return list(dict.fromkeys(findings))

    def _paths(self, commits: list[str], public: list[str]) -> dict[str, str]:
        """{object: its path} of all that the commits hold and `public` does not. With -z git gives "<sha> NUL" and then
        "path=<path> NUL": without it a path is cut at a line break. An older git refuses -z or gives lines as before."""
        try:
            out = self._git("rev-list", "--objects", "-z", *commits, "--not", *public, binary=True)
        except RuntimeError as err:
            if "git rev-list [" in str(err):                 # git's usage text: it does not know -z
                raise RuntimeError(GIT_TOO_OLD) from err
            raise
        paths: dict[str, str] = {}
        sha = ""
        *parts, rest = out.decode("utf-8", "backslashreplace").split("\0")
        for part in parts:
            if part.startswith("path="):
                if part != "path=":
                    paths.setdefault(sha, self._on_one_line(part.removeprefix("path=")))
            elif re.fullmatch(r"[0-9a-f]{40,64}", part):
                sha = part
            else:
                raise RuntimeError(GIT_TOO_OLD)
        if rest:                                             # lines: this git took -z for something else
            raise RuntimeError(GIT_TOO_OLD)
        return paths

    @staticmethod
    def _on_one_line(path: str) -> str:
        """A path as the output shows it: a line break or another hidden character is written out (\\n)."""
        return "".join(c if c.isprintable() else c.encode("unicode_escape").decode() for c in path)

    def _blobs(self, shas: list[str]):
        """(sha, content) of every file among `shas`, read through one git process (one per object took minutes).
        Every object asked for must come back, in order: a check that skipped one would pass what it never read."""
        if not shas:
            return
        out, at = self._git("cat-file", "--batch", binary=True, stdin="\n".join(shas).encode() + b"\n"), 0
        for number, sha in enumerate(shas):
            end = out.find(b"\n", at)
            header = out[at:end].decode("utf-8", "ignore").split() if end >= 0 else []
            if header[:1] != [sha]:
                raise RuntimeError(f"git gave {number} of {len(shas)} objects; the check cannot read the rest")
            if len(header) != 3:                             # "<sha> missing" (or "ambiguous")
                raise RuntimeError(f"git cannot read object {sha} ({' '.join(header[1:])})")
            at, size = end + 1, int(header[2])
            if len(out) < at + size + 1:
                raise RuntimeError(f"git gave only part of object {sha}; the check cannot read it")
            if header[1] == "blob":
                yield sha, out[at:at + size]
            at += size + 1
        if at != len(out):
            raise RuntimeError(f"git gave more than the {len(shas)} objects asked for")

    @staticmethod
    def _remote_tips(ranges: list[tuple[str, str]] | None) -> list[str]:
        return [remote for _local, remote in (ranges or []) if remote != ZERO]

    def _remote_mains(self) -> list[str]:
        """The main branch of each remote, as known here (for-each-ref: "*" is one name, never "origin/feature")."""
        return self._git("for-each-ref", "--format=%(objectname)", "refs/remotes/*/main").split()


def install_hook(repo: Path) -> Path:
    """Write the pre-push hook of a repository (a working one or a bare copy): this script, with this Python."""
    git_dir = Path(subprocess.run(["git", "-C", str(repo), "rev-parse", "--absolute-git-dir"],
                                  capture_output=True, text=True, check=True).stdout.strip())
    hook = git_dir / "hooks" / "pre-push"
    hook.parent.mkdir(parents=True, exist_ok=True)
    command = shlex.join([sys.executable, str(Path(__file__).resolve()), "--hook", "--repo", str(git_dir)])
    hook.write_text(f'#!/bin/sh\n# JobHelper: check what this push would publish (scripts/push_check.py)\nexec {command}\n',
                    encoding="utf-8")
    hook.chmod(0o755)
    return hook


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Check what a git push would publish.")
    parser.add_argument("--repo", default=str(ROOT), help="the repository to check (default: this project)")
    parser.add_argument("--hook", action="store_true", help="run as git's pre-push hook (reads the refs from stdin)")
    parser.add_argument("--install-hook", action="store_true", help="make git run this check before every push")
    args = parser.parse_args(argv)
    repo = Path(args.repo)
    if args.install_hook:
        print(f"Installed: {install_hook(repo)}")
        return 0
    try:
        private = PrivateWords.from_data_home()
    except PrivateWordsUnread as err:
        print(f"Push check: {err}")
        return 1
    print(f"Push check: {private.summary}")
    check = PushCheck(repo, private)
    try:
        findings = check.run(check.pushed(sys.stdin) if args.hook else None)
    except RuntimeError as err:                             # git failed or gave less than asked: never pass what was not read
        print(f"Push check: could not read everything a push would publish – {private.hidden_in(str(err))}. Nothing was pushed.")
        return 1
    if check.not_read:
        print(f"Push check: {check.not_read}")
    if not findings:
        print("Push check: nothing private found. The push may go ahead.")
        return 0
    print(f"Push check: {len(findings)} problems. Nothing was pushed.")
    kinds: dict[str, list[Finding]] = {}
    for finding in findings:
        kinds.setdefault(finding.kind, []).append(finding)
    for kind, items in sorted(kinds.items(), key=lambda kv: -len(kv[1])):
        places = ", ".join(private.hidden_in(f.where) for f in items[:6]) + (f", … and {len(items) - 6} more" if len(items) > 6 else "")
        print(f"  - {kind} ({len(items)}): {places}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
