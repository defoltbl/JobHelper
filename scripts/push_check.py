#!/usr/bin/env python3
"""Check what a push would publish, before it leaves this Mac.

    python scripts/push_check.py                      # check the whole history of this repository
    python scripts/push_check.py --repo PATH          # check another repository (a bare copy too)
    python scripts/push_check.py --install-hook       # run the check by itself before every git push

The check looks at every commit that a push would send, and at every file in those commits
(also inside Word files and PDFs). It stops the push when it finds:

- a personal detail of the owner: the name, an email address, a phone number or a profile
  address. They are read at run time from the master CV and the mailbox settings in the data
  home (and from push_check_words.txt there, one word per line), so the list itself is never
  in the repository. Allowed: the README's "## Author" section and the copyright line of LICENSE.md
  ("Copyright (c) …" or "Required Notice: Copyright …");
- a secret: an API key, a token, a password, a private key;
- an author or committer email that is not a GitHub noreply address;
- an assistant credit line in a commit message;
- the data folder or a .env file.

What it reports names the kind and the place, never the private word itself. It never passes what it could
not read: a Word file or PDF it cannot open is reported, an object git does not give stops the check, and a master
CV it cannot read is named in the output.
"""
from __future__ import annotations

import argparse
import io
import re
import shlex
import subprocess
import sys
import zipfile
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
SKIP = (".png", ".jpg", ".icns", ".wav", ".lock", ".ico")


@dataclass(frozen=True)
class Finding:
    """One thing that must not be published: what kind, and where (never the private word itself)."""
    kind: str
    where: str

    def __str__(self) -> str:
        return f"{self.kind}: {self.where}"


@dataclass
class PrivateWords:
    """The owner's details to look for, read from their own data (never stored in the repository), and what of that
    data could not be read (said in the output, without its content)."""
    words: list[str] = field(default_factory=list)
    unread: list[str] = field(default_factory=list)

    @classmethod
    def from_data_home(cls) -> "PrivateWords":
        sys.path.insert(0, str(ROOT))
        from jobhelper import agent1_cv, config
        text, unread = "", []
        try:                                                # not CvSource: it reads a CV that cannot be read as no CV
            cv = agent1_cv.find_cv()
            text = agent1_cv.read_cv_text(cv) if cv else ""
        except Exception as err:  # noqa: BLE001 - any reader fault: the run names it and checks the settings and the word list
            unread.append(f"the master CV in the data home ({type(err).__name__})")    # never its file name: it may hold the name
        words: set[str] = set()
        first = next((line for line in text.splitlines() if line.strip()), "")
        words |= {w for w in re.findall(r"[^\W\d_]{3,}", first)}                    # the name on the CV
        words |= set(re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", text))
        for phone in re.findall(r"\+?\d[\d \-()]{8,}\d", text):
            digits = re.sub(r"\D", "", phone)
            if len(digits) >= 9:
                words |= {phone.strip(), digits, digits[-9:]}
        words |= {u.rstrip("/.,)") for u in re.findall(r"(?:linkedin\.com/in/|github\.com/)[\w\-./]+", text)}
        words |= {str(config.IMAP_USER or ""), str(config.IMAP_USER_2 or "")}
        extra = config.HOME.library / "push_check_words.txt"
        if extra.is_file():
            words |= {line.strip() for line in extra.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")}
        return cls(sorted(w for w in words if len(w) >= 3), unread)


class PushCheck:
    """Everything a push would publish, checked against the rules above."""

    LICENCE_FILES = ("LICENSE.md", "LICENSE")      # the licence, and its name in older commits

    def __init__(self, repo: Path, private: PrivateWords) -> None:
        self._repo = Path(repo)
        self._words = [(w, w.lower()) for w in private.words]
        self._secrets = {kind: re.compile(rx) for kind, rx in SECRETS.items()}

    def _git(self, *args: str, binary: bool = False, stdin: bytes | None = None):
        done = subprocess.run(["git", "-C", str(self._repo), *args], input=stdin, capture_output=True)
        if done.returncode:
            raise RuntimeError(done.stderr.decode("utf-8", "ignore").strip() or f"git {' '.join(args)} failed")
        return done.stdout if binary else done.stdout.decode("utf-8", "ignore")

    # ── what a push sends ────────────────────────────────────────────────────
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

    # ── the checks ───────────────────────────────────────────────────────────
    def check_commit(self, sha: str) -> list[Finding]:
        found = []
        author, committer, message = self._git("show", "-s", "--format=%ae%x00%ce%x00%B", sha).split("\x00", 2)
        short = sha[:9]
        for who, email in (("author", author), ("committer", committer)):
            if not email.strip().endswith(NOREPLY):
                found.append(Finding(f"the {who} email is not a GitHub noreply address", f"commit {short}"))
        if CREDIT.search(message):
            found.append(Finding("an assistant credit line in the message", f"commit {short}"))
        found += [Finding("a personal detail in the message", f"commit {short}") for _w, low in self._words if low in message.lower()][:1]
        return found

    def check_file(self, path: str, data: bytes) -> list[Finding]:
        if path == ".env" or path.endswith("/.env") or path.startswith("data/"):
            return [Finding("a private file (the data folder or .env)", path)]
        if path.endswith(SKIP):
            return []
        text = self._text_of(path, data)
        if text is None:
            return [Finding(UNREADABLE, path)]
        found = []
        for kind, rx in self._secrets.items():
            if any(self._random(m) for m in rx.finditer(text)):
                found.append(Finding(kind, path))
        lines = text.splitlines()
        allowed = self._allowed_lines(path, lines)
        for number, line in enumerate(lines, 1):
            if number in allowed:
                continue
            low = self._without_own_address(line.lower())
            if any(w in low for _w, w in self._words):
                found.append(Finding("a personal detail", f"{path}:{number}" if not path.endswith((".docx", ".pdf")) else path))
                if path.endswith((".docx", ".pdf")):
                    break
        return found

    def _without_own_address(self, low: str) -> str:
        """The line without this repository's own GitHub address (the owner's name in it is public with the repository)."""
        for word, w in self._words:
            if w.startswith("github.com/"):
                low = low.replace(f"{w}/{PROJECT.lower()}", "")
        return low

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

    @staticmethod
    def _text_of(path: str, data: bytes) -> str | None:
        try:
            if path.endswith(".docx"):
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    return "\n".join(z.read(p).decode("utf-8", "ignore") for p in z.namelist() if p.endswith((".xml", ".rels")))
            if path.endswith(".pdf"):
                from pypdf import PdfReader
                reader = PdfReader(io.BytesIO(data))
                meta = " ".join(str(v) for v in (reader.metadata or {}).values())
                return meta + "\n" + "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception:  # noqa: BLE001 - any reader fault (a broken file, no pypdf): the caller reports the file
            return None
        return data.decode("utf-8", "ignore")

    def run(self, ranges: list[tuple[str, str]] | None = None) -> list[Finding]:
        commits = self.commits(ranges)
        findings: list[Finding] = []
        for sha in commits:
            findings += self.check_commit(sha)
        if commits:
            public = self._remote_tips(ranges) if ranges else ["--remotes"]
            objects = self._git("rev-list", "--objects", *commits, "--not", *public)
            paths: dict[str, str] = {}
            for line in objects.splitlines():
                sha, _, path = line.partition(" ")
                if path and sha not in paths:
                    paths[sha] = path
            for sha, data in self._blobs(list(paths)):
                findings += self.check_file(paths[sha], data)
        return list(dict.fromkeys(findings))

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
    ranges = None
    if args.hook:                                           # git gives: <local ref> <local sha> <remote ref> <remote sha>
        ranges = [(parts[1], parts[3]) for parts in (line.split() for line in sys.stdin) if len(parts) == 4]
    private = PrivateWords.from_data_home()
    for what in private.unread:
        print(f"Push check: could not read {what}; its details are not checked.")
    if not private.words:
        print("Push check: no personal details could be read (no CV in the data home); only secrets and emails are checked.")
    try:
        findings = PushCheck(repo, private).run(ranges)
    except RuntimeError as err:                             # git failed or gave less than asked: never pass what was not read
        print(f"Push check: could not read everything a push would publish – {err}. Nothing was pushed.")
        return 1
    if not findings:
        print("Push check: nothing private found. The push may go ahead.")
        return 0
    print(f"Push check: {len(findings)} problems. Nothing was pushed.")
    kinds: dict[str, list[Finding]] = {}
    for finding in findings:
        kinds.setdefault(finding.kind, []).append(finding)
    for kind, items in sorted(kinds.items(), key=lambda kv: -len(kv[1])):
        places = ", ".join(f.where for f in items[:6]) + (f", … and {len(items) - 6} more" if len(items) > 6 else "")
        print(f"  - {kind} ({len(items)}): {places}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
