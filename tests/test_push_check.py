"""The push check: what a git push would publish, on throwaway repositories with an invented owner."""
import io
import os
import shlex
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import push_check  # noqa: E402

Words = push_check.PrivateWords
NOREPLY = "12345+jordan-example@users.noreply.github.com"
OWNER = Words(["Jordan", "Weber", "jordan.weber@private-mail.example", "777888999", "linkedin.com/in/jordan-w-1234",
               "github.com/jordan-w"])


PICTURE = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"          # how a picture starts: a zero byte is in no text file


def _git(repo, *args, email=NOREPLY):
    env = {"GIT_AUTHOR_NAME": "Jordan Weber", "GIT_AUTHOR_EMAIL": email, "GIT_COMMITTER_NAME": "Jordan Weber",
           "GIT_COMMITTER_EMAIL": email, "HOME": str(repo), "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"}
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=env).stdout.strip()


def _commit(repo, files: dict, message="Add a feature", email=NOREPLY):
    for name, content in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    _git(repo, "add", "-A", email=email)
    _git(repo, "commit", "-q", "-m", message, email=email)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "project"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _commit(r, {"app.py": "print('hello')\n",
                "README.md": "# App\n\nSome text.\n\n## Author\n\n**Jordan Weber** – [LinkedIn](https://linkedin.com/in/jordan-w-1234)\n",
                "LICENSE": "MIT License\n\nCopyright (c) 2026 Jordan Weber\n\nPermission is hereby granted.\n"}, "First version")
    return r


def _check(repo, ranges=None):
    return [str(f) for f in push_check.PushCheck(repo, OWNER).run(ranges)]


def test_a_clean_history_may_be_pushed(repo):
    assert _check(repo) == []                                   # named only in README's Author section and the copyright line


def test_a_personal_detail_anywhere_else_stops_the_push(repo):
    _commit(repo, {"tests/test_x.py": "CV = 'Jordan Weber, call 777 888 999'\n", "notes.md": "mail: jordan.weber@private-mail.example\n"})
    found = _check(repo)
    assert "a personal detail: tests/test_x.py:1" in found and "a personal detail: notes.md:1" in found
    assert not any("jordan.weber@" in f or "777" in f for f in found), "the report never repeats the private word"


def test_the_readme_allows_the_name_only_in_its_author_section(repo):
    _commit(repo, {"README.md": "# App by Jordan Weber\n\n## Author\n\nJordan Weber\n"})
    assert _check(repo) == ["a personal detail: README.md:1"]


def test_the_licence_allows_the_name_only_on_its_copyright_line(repo):
    _commit(repo, {"LICENSE": "MIT License\n\nCopyright (c) 2026 Jordan Weber\n\nThanks to Jordan.\n"})
    assert _check(repo) == ["a personal detail: LICENSE:5"]


def test_a_detail_removed_later_still_stops_the_push(repo):
    """The whole history goes to the remote: a detail in an old commit is published although it is gone now."""
    _commit(repo, {"old.txt": "phone 777888999\n"})
    _commit(repo, {"old.txt": "nothing\n"})
    assert "a personal detail: old.txt:1" in _check(repo)


def test_word_files_and_their_hidden_author_are_read(repo):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", "<w:document><w:t>Invented text</w:t></w:document>")
        z.writestr("docProps/core.xml", "<cp:lastModifiedBy>Weber</cp:lastModifiedBy>")
    _commit(repo, {"tests/fixtures/cv.docx": buf.getvalue()})
    assert "a personal detail: tests/fixtures/cv.docx" in _check(repo)


@pytest.mark.parametrize("content, kind", [
    ("KEY = 'sk-" + "ant-api03-abcdefghijklmnop'\n", "an Anthropic API key"),          # built in pieces: this file is pushed too
    ("token = gh" + "p_abcdefghijklmnopqrstuvwxyz123456\n", "a GitHub token"),
    ("-----BEGIN RSA " + "PRIVATE KEY-----\n", "a private key"),
    ("JOOBLE_API_" + "KEY=abcdef0123456789abcdef\n", "a password or key in a setting"),
    ("pass" + "word: Tr9vLm2QzK8pW4nB\n", "a password or key in a setting"),
])
def test_secrets_stop_the_push(repo, content, kind):
    _commit(repo, {"config.py": content})
    assert f"{kind}: config.py" in _check(repo)


def test_a_personal_email_on_a_commit_stops_the_push(repo):
    _commit(repo, {"b.py": "x = 1\n"}, email="jordan.weber@private-mail.example")
    found = _check(repo)
    assert any(f.startswith("the author email is not a GitHub noreply address") for f in found)
    assert any(f.startswith("the committer email is not a GitHub noreply address") for f in found)


def test_an_assistant_credit_line_stops_the_push(repo):
    _commit(repo, {"c.py": "y = 2\n"}, message="Add y\n\nCo-Authored-By: Someone <x@example.com>")
    assert any(f.startswith("an assistant credit line") for f in _check(repo))


@pytest.mark.parametrize("name", ["data/jobs.json", ".env", "sub/.env"])
def test_private_files_stop_the_push(repo, name):
    _commit(repo, {name: "anything\n"})
    assert f"a private file (the data folder or .env): {name}" in _check(repo)


def test_the_hook_checks_only_what_the_remote_does_not_have(repo):
    first = _git(repo, "rev-parse", "HEAD")
    _commit(repo, {"old.txt": "phone 777888999\n"})                 # already on the remote
    pushed = _git(repo, "rev-parse", "HEAD")
    new = _commit(repo, {"new.py": "z = 3\n"})
    assert _check(repo, [(new, pushed)]) == []                       # only the new commit goes out
    assert "a personal detail: old.txt:1" in _check(repo, [(new, first)])
    assert "a personal detail: old.txt:1" in _check(repo, [(new, push_check.ZERO)])   # a first push sends everything
    assert _check(repo, [(push_check.ZERO, pushed)]) == []          # deleting a branch sends nothing


def test_the_hook_is_installed_and_blocks_a_bad_push(repo, tmp_path):
    hook = push_check.install_hook(repo)
    assert hook.name == "pre-push" and hook.stat().st_mode & 0o111
    text = hook.read_text()
    assert "push_check.py" in text and "--hook" in text and sys.executable in text


def test_the_command_line_says_what_it_found_and_fails(repo, monkeypatch, capsys):
    _commit(repo, {"x.py": "owner = 'Jordan Weber'\n"})
    monkeypatch.setattr(push_check.PrivateWords, "from_data_home", classmethod(lambda cls: OWNER))
    assert push_check.main(["--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "Nothing was pushed" in out and "a personal detail (1): x.py:1" in out
    clean = repo.parent / "clean"
    clean.mkdir()
    _git(clean, "init", "-q", "-b", "main")
    _commit(clean, {"a.py": "a = 1\n"})
    assert push_check.main(["--repo", str(clean)]) == 0 and "may go ahead" in capsys.readouterr().out


def test_the_owner_words_come_from_their_own_data_and_never_from_the_repository():
    source = (ROOT / "scripts" / "push_check.py").read_text(encoding="utf-8")
    assert "read_cv_text" in source and "push_check_words.txt" in source and "config.IMAP_USER" in source
    assert "jordan" not in source.lower()


def test_a_made_up_test_value_is_not_a_secret(repo):
    _commit(repo, {"tests/test_env.py": "ENV = 'IMAP_PASSWORD=abcdabcdabcdabcd\\nAPP_KEY=oldoldoldoldoldold'\n"})
    assert _check(repo) == []
    _commit(repo, {"settings.py": "ADZUNA_APP_" + "KEY = 'f3a9Kq72LmZ0xW5bT8'\n"})
    assert "a password or key in a setting: settings.py" in _check(repo)


def test_the_repositorys_own_address_may_name_its_owner(repo):
    """A badge needs github.com/<owner>/JobHelper; that address is public with the repository. Other addresses of the owner are not."""
    _commit(repo, {"README.md": "# App\n![Tests](https://github.com/jordan-w/JobHelper/actions/workflows/tests.yml/badge.svg)\n"})
    assert _check(repo) == []
    _commit(repo, {"notes.md": "see https://github.com/jordan-w/other-project\n"})
    assert "a personal detail: notes.md:1" in _check(repo)


def test_a_polyform_required_notice_may_name_the_owner(repo):
    _commit(repo, {"LICENSE": "Required Notice: Copyright 2026 Jordan Weber (https://github.com/jordan-w)\n\n# PolyForm Noncommercial License 1.0.0\n"})
    assert _check(repo) == []
    _commit(repo, {"LICENSE": "Required Notice: Copyright 2026 Jordan Weber\n\nWritten by Jordan Weber.\n"})
    assert _check(repo) == ["a personal detail: LICENSE:3"]


def test_the_licence_as_markdown_keeps_the_same_rule(repo):
    """LICENSE.md (shown with headings on GitHub) may name the owner on its notice line only, like LICENSE did."""
    _commit(repo, {"LICENSE.md": "Required Notice: Copyright 2026 Jordan Weber (https://github.com/jordan-w)\n\n# PolyForm Noncommercial License 1.0.0\n"})
    assert _check(repo) == []
    _commit(repo, {"LICENSE.md": "Required Notice: Copyright 2026 Jordan Weber\n\nWritten by Jordan Weber.\n"})
    assert _check(repo) == ["a personal detail: LICENSE.md:3"]
    _commit(repo, {"NOTICE.md": "Required Notice: Copyright 2026 Jordan Weber\n"})       # only the licence has this exception
    assert "a personal detail: NOTICE.md:1" in _check(repo)


def test_what_a_remote_already_has_is_not_checked_again(repo):
    """GitHub squashes a pull request into a commit of its own (committer noreply@github.com): it is public on main
    already, and every branch made after it contains it, so a push of a new branch must not stop on it."""
    merged = _commit(repo, {"d.py": "w = 4\n"}, message="Squashed pull request", email="noreply@github.com")
    assert any(f.startswith("the committer email is not a GitHub noreply address") for f in _check(repo))      # the whole history
    _git(repo, "update-ref", "refs/remotes/origin/main", merged)                  # main on GitHub has it
    new = _commit(repo, {"e.py": "v = 5\n"})
    assert _check(repo, [(new, push_check.ZERO)]) == []                           # a new branch: only what no remote has
    bad = _commit(repo, {"f.py": "u = 6\n"}, email="jordan.weber@private-mail.example")
    assert any(f.startswith("the author email") for f in _check(repo, [(bad, push_check.ZERO)]))   # a new commit is still checked


def test_a_new_branch_reads_only_the_files_no_remote_has(repo, monkeypatch):
    """Its remote tip is empty, so git gave every file of the history again, and the check took minutes."""
    public = _commit(repo, {"old.txt": "phone 777888999\n", "kept.txt": "same\n"})
    _git(repo, "update-ref", "refs/remotes/origin/main", public)
    new = _commit(repo, {"new.txt": "call 777888999\n"})
    read, real = [], push_check.PushCheck.check_file
    monkeypatch.setattr(push_check.PushCheck, "check_file", lambda self, path, data: read.append(path) or real(self, path, data))
    assert _check(repo, [(new, push_check.ZERO)]) == ["a personal detail: new.txt:1"]
    assert read == ["new.txt"]
    read.clear()
    assert _check(repo, [(new, public)]) == ["a personal detail: new.txt:1"] and read == ["new.txt"]      # a known branch too


def test_a_file_only_an_old_copy_of_a_remote_branch_holds_is_read(repo):
    """The branch was deleted on GitHub and is still in refs/remotes here: its file is not public."""
    known = _git(repo, "rev-parse", "HEAD")
    _git(repo, "update-ref", "refs/remotes/origin/main", known)
    _git(repo, "update-ref", "refs/remotes/origin/feature/main", _commit(repo, {"notes.txt": "phone 777888999\n"}))
    new = _commit(repo, {"b.py": "x = 1\n"})
    assert _check(repo, [(new, push_check.ZERO)]) == _check(repo, [(new, known)]) == ["a personal detail: notes.txt:1"]


def test_a_check_without_a_push_skips_what_a_remote_has_too(repo):
    """Run by hand (no refs from git), the check reads every commit no remote has: the whole history before the first
    push, later only the new work – never GitHub's own squash commits on main."""
    _commit(repo, {"old.txt": "phone 777888999\n"})
    assert "a personal detail: old.txt:1" in _check(repo)                       # never pushed: everything is checked
    merged = _commit(repo, {"d.py": "w = 4\n"}, message="Squashed pull request", email="noreply@github.com")
    _git(repo, "update-ref", "refs/remotes/origin/main", merged)                  # all of it is on GitHub now
    assert _check(repo) == []
    _commit(repo, {"new.txt": "call 777888999\n"})
    assert _check(repo) == ["a personal detail: new.txt:1"]                       # new local work is still checked


# ── the check never passes what it could not read ──────────────────────────────

def _faking_cat_file(monkeypatch, change):
    """Run git for real, but let `change` alter what `git cat-file --batch` gives back."""
    real = subprocess.run

    def run(cmd, *args, **kwargs):
        done = real(cmd, *args, **kwargs)
        return change(done) if "cat-file" in cmd else done
    monkeypatch.setattr(push_check.subprocess, "run", run)


def test_an_object_git_cannot_give_stops_the_check(repo, monkeypatch):
    """`cat-file` answers "<sha> missing" for an object it cannot find (and exits 0): the file was never read."""
    _commit(repo, {"secret.txt": "phone 777888999\n"})
    blob = _git(repo, "rev-parse", "HEAD:secret.txt")
    real = subprocess.run

    def run(cmd, *args, **kwargs):
        if "cat-file" in cmd:                                       # gone after rev-list listed it (a race, a broken store)
            (repo / ".git" / "objects" / blob[:2] / blob[2:]).unlink()
        return real(cmd, *args, **kwargs)
    monkeypatch.setattr(push_check.subprocess, "run", run)
    with pytest.raises(RuntimeError, match=f"cannot read object {blob} \\(missing\\)"):
        _check(repo)


def test_git_failing_while_it_gives_the_files_stops_the_check(repo, monkeypatch):
    _faking_cat_file(monkeypatch, lambda done: subprocess.CompletedProcess(done.args, 128, b"", b"fatal: out of memory"))
    with pytest.raises(RuntimeError, match="out of memory"):
        _check(repo)


def test_fewer_files_than_asked_for_stops_the_check(repo, monkeypatch):
    def only_the_first(done):                                       # "<sha> <type> <size>\n<content>\n", then nothing
        header = done.stdout.split(b"\n", 1)[0]
        return subprocess.CompletedProcess(done.args, 0, done.stdout[:len(header) + int(header.split()[2]) + 2], b"")
    _faking_cat_file(monkeypatch, only_the_first)
    with pytest.raises(RuntimeError, match="git gave 1 of 3 objects"):
        _check(repo)


def test_a_file_cut_short_stops_the_check(repo, monkeypatch):
    _faking_cat_file(monkeypatch, lambda done: subprocess.CompletedProcess(done.args, 0, done.stdout[:-5], b""))
    with pytest.raises(RuntimeError, match="only part of object"):
        _check(repo)


def test_the_command_line_refuses_the_push_when_git_fails(repo, monkeypatch, capsys):
    monkeypatch.setattr(push_check.PrivateWords, "from_data_home", classmethod(lambda cls: OWNER))
    _faking_cat_file(monkeypatch, lambda done: subprocess.CompletedProcess(done.args, 1, b"", b"fatal: bad object"))
    assert push_check.main(["--repo", str(repo)]) == 1
    out = capsys.readouterr().out
    assert "could not read everything" in out and "bad object" in out and "Nothing was pushed" in out


@pytest.mark.parametrize("name, data", [("docs/broken.docx", b"PK not really a zip"), ("docs/broken.pdf", b"%PDF-1.7 cut")])
def test_a_word_file_or_pdf_that_cannot_be_read_stops_the_push(repo, name, data):
    _commit(repo, {name: data})
    assert _check(repo) == [f"{push_check.UNREADABLE}: {name}"]


@pytest.fixture
def owner_home(isolate_data, monkeypatch):
    """An empty data home, with no mail account and no word list."""
    from jobhelper import config, home
    monkeypatch.setattr(config, "HOME", home.DataHome(isolate_data))
    monkeypatch.setattr(config, "IMAP_USER", "")
    monkeypatch.setattr(config, "IMAP_USER_2", "")
    config.CV_DIR.mkdir(parents=True)
    return isolate_data


def _main(repo, capsys, *args):
    """What the command line gives: (its exit code, its output)."""
    code = push_check.main([*args, "--repo", str(repo)])
    return code, capsys.readouterr().out


def _cv(owner_home, content, name="Jordan_Weber_CV.txt"):
    (owner_home / "cv" / name).write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))


def _refused(result):
    code, out = result
    assert code == 1 and "Nothing was pushed" in out and "may go ahead" not in out
    assert not any(private in out for private in ("Jordan", "Weber", "777888999")), "neither the CV's name nor its content"
    return out


@pytest.mark.parametrize("hook", [False, True])
def test_a_master_cv_that_cannot_be_read_stops_the_push(owner_home, repo, monkeypatch, capsys, hook):
    """Without the CV the check does not know the owner's details, so it cannot say that none is published."""
    _cv(owner_home, b"%PDF-1.7 Jordan Weber 777888999", "Jordan_Weber_CV.pdf")
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"refs/heads/main {_git(repo, 'rev-parse', 'HEAD')} refs/heads/main {push_check.ZERO}\n"))
    out = _refused(_main(repo, capsys, *["--hook"] * hook))
    assert Words.CV_UNREAD.format(fault="PdfStreamError") in out


@pytest.mark.parametrize("another", [False, True])
def test_a_chosen_cv_that_is_gone_stops_the_push(owner_home, repo, capsys, another):
    """The app then takes the first other CV; the check does not, for that file may be another person's."""
    from jobhelper import config
    config.save_ui_settings({"master_cv": "Jordan_Weber_CV.docx"})
    if another:
        _cv(owner_home, "Alex Example\nalex@example.com\n", "alex.txt")
    assert Words.CV_UNREAD.format(fault="FileNotFoundError") in _refused(_main(repo, capsys))


@pytest.mark.parametrize("fault", ["VaultError", "JSONDecodeError"])
def test_options_that_do_not_open_stop_the_push(owner_home, repo, capsys, fault):
    """The Options name the master CV: when they do not open, nobody knows whether one is set."""
    from jobhelper import config, vault
    config.save_ui_settings({"master_cv": "Jordan_Weber_CV.docx"})
    if fault == "VaultError":
        vault.use_keychain(vault.MemoryKeychain())                  # the key is not in the Keychain any more
    else:
        config.ui_settings_file().write_text("{cut", encoding="utf-8")
    assert Words.OPTIONS_UNREAD.format(fault=fault) in _refused(_main(repo, capsys))


@pytest.mark.parametrize("text", ["", "Curriculum Vitae\nJordan Weber\n", "jordan.weber@private-mail.example | 777888999\nJordan Weber\n"])
def test_a_cv_without_a_clear_name_stops_the_push(owner_home, repo, capsys, text):
    _cv(owner_home, text)
    assert Words.NO_NAME in _refused(_main(repo, capsys))


@pytest.mark.parametrize("first_line", ["María de la Cruz López", "Jan Novak, MSc"])
def test_a_refused_name_line_is_told_the_limits(owner_home, repo, capsys, first_line):
    """The name is there, but the rule does not take it: "put your name on the first line" alone would not help."""
    _cv(owner_home, f"{first_line}\nDeveloper\n")
    out = _refused(_main(repo, capsys))
    assert "on the first line of the CV (at most 4 words, no comma, no title)" in out


def _known_name(where, first="Jordan", last="Weber"):
    from jobhelper import config
    if where == "the analysis":
        config.PROFILE.write({"name": f"{first} {last}"})
    else:
        config.MY_DETAILS.write({"first_name": first, "last_name": last})


@pytest.mark.parametrize("where", ["the analysis", "My details"])
def test_a_headline_above_the_name_stops_the_push(owner_home, repo, capsys, where):
    """"Software Engineer" looks like a name: the check then looked for these words and said that it looks for the name."""
    _cv(owner_home, "Software Engineer\nJordan Weber\n")
    _known_name(where)
    assert Words.NO_NAME in _refused(_main(repo, capsys))


@pytest.mark.parametrize("cv_name, last", [("JORDAN A. WEBER", "Weber"), ("Jordana Nováková", "Novakova"), ("Йордан Вебер", "Вебер")])
def test_a_name_written_another_way_is_still_the_name(owner_home, repo, capsys, cv_name, last):
    _cv(owner_home, f"{cv_name}\nDeveloper\n")
    _known_name("My details", "Jo", last)
    code, out = _main(repo, capsys)
    assert code == 0 and "looking for these private details: name." in out


@pytest.mark.parametrize("damaged", [False, True])
def test_a_name_the_app_does_not_know_changes_nothing(owner_home, repo, capsys, damaged):
    from jobhelper import config, vault
    _cv(owner_home, "Jordan Weber\n")
    if damaged:
        config.PROFILE.path.write_text("{cut", encoding="utf-8")
        _known_name("My details", "Alex", "Example")
        vault.use_keychain(vault.MemoryKeychain())                  # the key is gone: My details do not open
    assert _main(repo, capsys)[0] == 0


def test_a_scanned_cv_stops_the_push(owner_home, repo, capsys):
    from pypdf import PdfWriter
    pdf = PdfWriter()
    pdf.add_blank_page(200, 200)
    pdf.write(owner_home / "cv" / "scan.pdf")
    assert Words.NO_NAME in _refused(_main(repo, capsys))


def test_a_name_of_short_words_is_looked_for_as_a_whole(owner_home, repo, capsys):
    _cv(owner_home, "Li  Wu\nDeveloper\n")
    _commit(repo, {"food.md": "Deli wurst.\n"})                     # "li wu" inside other words is not the name
    code, out = _main(repo, capsys)
    assert code == 0 and "looking for these private details: name." in out
    _commit(repo, {"notes.md": "Made by Li Wu.\n"})
    code, out = _main(repo, capsys)
    assert code == 1 and "a personal detail (1): notes.md:1" in out


def test_without_a_cv_the_push_works_and_the_output_says_so(owner_home, repo, capsys):
    """A contributor or CI has no data home: only what the owner's own data would add is missing."""
    code, out = _main(repo, capsys)
    assert code == 0 and "no master CV is set, so the owner's details are not checked" in out and "may go ahead" in out


def test_without_a_cv_the_mail_accounts_and_the_word_list_are_still_checked(owner_home, repo, monkeypatch, capsys):
    from jobhelper import config
    monkeypatch.setattr(config, "IMAP_USER", "jordan.weber@private-mail.example")
    (owner_home / Words.WORD_LIST).write_text("\ufeffBluebird Lane\n# a note\n", encoding="utf-8")
    _commit(repo, {"a.md": "jordan.weber@private-mail.example\n", "b.md": "12 Bluebird Lane\n"})
    code, out = _main(repo, capsys)
    assert code == 1 and "a personal detail (2): a.md:1, b.md:1" in out
    assert "the details of a CV are not checked; looking for these private details: mail accounts, own word list." in out


@pytest.mark.parametrize("fault", ["UnicodeDecodeError", "IsADirectoryError"])
def test_a_word_list_that_cannot_be_read_stops_the_push(owner_home, repo, capsys, fault):
    words = owner_home / Words.WORD_LIST
    if fault == "UnicodeDecodeError":
        words.write_bytes("Jordan Weber".encode("utf-16"))
    else:
        words.mkdir()
    assert Words.LIST_UNREAD.format(fault=fault) in _refused(_main(repo, capsys))


@pytest.mark.parametrize("cv, kinds", [
    ("Jordan Weber\n", "name"),
    ("Jordan Weber\njordan.weber@private-mail.example\n+49 777 888 999\nlinkedin.com/in/jordan-w-1234\n", "name, e-mail, phone, profile links"),
])
def test_each_run_says_which_kinds_of_detail_it_looks_for(owner_home, repo, capsys, cv, kinds):
    """A kind the CV does not hold is not in the line, and never stops a push; no value is ever shown."""
    _cv(owner_home, cv)
    code, out = _main(repo, capsys)
    assert code == 0 and f"Push check: looking for these private details: {kinds}.\n" in out
    assert not any(line.lower() in out.lower() for line in cv.splitlines())


def test_a_file_name_with_a_line_break_is_read_whole(owner_home, repo, capsys):
    """Cut at the line break, "a.png\\nnotes.txt" looked like a picture, which the check does not read."""
    _cv(owner_home, "Jordan Weber\n")
    _commit(repo, {"a.png\nnotes.txt": "Made by Jordan\n"})
    code, out = _main(repo, capsys)
    assert code == 1 and "  - a personal detail (1): a.png\\nnotes.txt:1\n" in out


@pytest.mark.parametrize("cv, path, shown", [
    ("Jordan Weber", "cvs/Jordan_WEBER_CV.txt", "cvs/[hidden]_[hidden]_CV.txt:1"),
    ("Li Wu", "cvs/Li_Wu_CV.txt", "cvs/[hidden]_CV.txt:1"),         # a short name is looked for as a whole
])
def test_the_place_of_a_finding_never_shows_a_private_word(owner_home, repo, capsys, cv, path, shown):
    _cv(owner_home, f"{cv}\n")
    _commit(repo, {path: f"{cv}\n"})
    code, out = _main(repo, capsys)
    assert code == 1 and f"a personal detail (1): {shown}\n" in out


def test_a_git_fault_never_shows_a_private_word(owner_home, repo, tmp_path, capsys):
    _cv(owner_home, "Jordan Weber\n")
    out = _refused(_main(tmp_path / "jordan-weber" / "gone", capsys))
    assert "could not read everything" in out and "[hidden]-[hidden]/gone" in out and "jordan" not in out.lower().replace(str(tmp_path).lower(), "")


@pytest.mark.parametrize("name", ["Letter.DOCX", "cv.PDF"])
def test_a_document_with_a_capital_ending_is_read(repo, name):
    """Read as plain bytes, a zipped Word file or a PDF shows no word of its text: it passed unread."""
    if name.endswith("DOCX"):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("word/document.xml", "<w:t>Jordan Weber</w:t>")
        data = buf.getvalue()
    else:
        data = b"%PDF-1.7 cut"
    _commit(repo, {name: data})
    assert _check(repo) == [f"a personal detail: {name}" if name.endswith("DOCX") else f"{push_check.UNREADABLE}: {name}"]


@pytest.mark.parametrize("name", ["notes.LOCK", "requirements.lock", "dump.PNG", "a.png", "list.ico"])
def test_text_with_the_ending_of_a_picture_or_a_lock_is_read(repo, name):
    """The ending alone let a text file pass unread."""
    _commit(repo, {name: "Jordan Weber\n"})
    assert _check(repo) == [f"a personal detail: {name}:1"]


def test_a_picture_with_a_capital_ending_is_counted_as_not_read(owner_home, repo, capsys):
    _commit(repo, {"Photo.PNG": PICTURE + b"1", "b.png": PICTURE + b"2"})
    assert "Push check: not read: 2 .png. Look at them yourself.\n" in _main(repo, capsys)[1]


def _hook(repo, monkeypatch, capsys, line):
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"\n{line}\n"))
    return _main(repo, capsys, "--hook")


def test_a_local_ref_with_a_space_is_checked(owner_home, repo, monkeypatch, capsys):
    """`git push origin "HEAD@{1 day ago}:refs/heads/x"`: the line has 5 parts, and it was left out without a word. A
    check without any line reads all branches, so the bad commit is on none."""
    _cv(owner_home, "Jordan Weber\n")
    good = _git(repo, "rev-parse", "HEAD")
    bad = _commit(repo, {"x.md": "Jordan\n"})
    _git(repo, "reset", "-q", "--hard", good)
    code, out = _hook(repo, monkeypatch, capsys, f"HEAD@{{1 day ago}} {bad} refs/heads/x {push_check.ZERO}")
    assert code == 1 and "a personal detail (1): x.md:1" in out


def test_a_line_from_git_that_is_not_understood_stops_the_push(owner_home, repo, monkeypatch, capsys):
    out = _refused(_hook(repo, monkeypatch, capsys, "refs/heads/main refs/heads/main"))
    assert push_check.REF_UNREAD in out


@pytest.mark.parametrize("refuses", [True, False])
def test_a_git_without_nul_output_stops_the_check(owner_home, repo, monkeypatch, capsys, refuses):
    """Git before 2.50 has no `rev-list --objects -z`: it shows its usage, or takes -z and still gives lines."""
    real = subprocess.run

    def run(cmd, *args, **kwargs):
        if "--objects" not in cmd:
            return real(cmd, *args, **kwargs)
        if refuses:
            return subprocess.CompletedProcess(cmd, 129, b"", b"usage: git rev-list [<options>] <commit>... [--] [<path>...]\n")
        return real([part for part in cmd if part != "-z"], *args, **kwargs)
    monkeypatch.setattr(push_check.subprocess, "run", run)
    out = _refused(_main(repo, capsys))
    assert "would publish – Git 2.50 or newer is needed" in out and "`git --version`" in out
    assert "Software Update (Command Line Tools) or `brew install git`. Nothing was pushed." in out


def test_the_output_counts_the_files_that_were_not_read(owner_home, repo, capsys):
    assert "not read" not in _main(repo, capsys)[1]                 # nothing was skipped: no line
    word = io.BytesIO()
    with zipfile.ZipFile(word, "w") as z:
        for name in ("word/", "word/document.xml", "word/_rels/document.xml.rels", "word/media/image1.png", "word/media/image2.jpeg"):
            z.writestr(name, "")
    _commit(repo, {"a.png": PICTURE + b"1", "b.png": PICTURE + b"2", "x.ico": PICTURE + b"3", "cv.docx": word.getvalue()})
    code, out = _main(repo, capsys)
    assert code == 0 and out.count("not read") == 1
    assert "Push check: not read: 2 .png, 1 .ico, 2 files inside Word files. Look at them yourself.\n" in out


def test_a_real_push_runs_the_hook_and_is_stopped_by_it(repo, tmp_path):
    """git, the installed hook and the script together, with a data home of its own."""
    home, remote = tmp_path / "home", tmp_path / "remote.git"
    (home / "data" / "cv").mkdir(parents=True)
    cv = home / "data" / "cv" / "cv.pdf"
    cv.write_bytes(b"%PDF-1.7 cut")
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    push_check.install_hook(repo)

    def push():
        env = {"HOME": str(home), "JOBHELPER_HOME": str(home), "JOBHELPER_VAULT_BACKEND": "memory",
               "PATH": os.environ["PATH"]}                          # the git of this shell: Apple's own may be older than 2.50
        done = subprocess.run(["git", "-C", str(repo), "push", str(remote), "main"], capture_output=True, text=True, env=env)
        return done.returncode, done.stdout + done.stderr
    code, out = push()
    assert code != 0 and Words.CV_UNREAD.format(fault="PdfStreamError") in out and _git(remote, "branch") == ""
    cv.unlink()
    (home / "data" / "cv" / "cv.txt").write_text("Jordan Weber\n", encoding="utf-8")
    code, out = push()
    assert code == 0 and "may go ahead" in out and "main" in _git(remote, "branch")


def test_the_hook_quotes_every_path(tmp_path):
    """A folder name with a space, a quote or a $ stays one word, and the shell never runs a part of it."""
    odd = tmp_path / 'my "$HOME" project\'s `x`'
    odd.mkdir()
    _git(odd, "init", "-q", "-b", "main")
    hook = push_check.install_hook(odd)
    assert subprocess.run(["sh", "-n", str(hook)], capture_output=True).returncode == 0
    command = hook.read_text().splitlines()[-1]
    assert shlex.split(command) == ["exec", sys.executable, str(ROOT / "scripts" / "push_check.py"), "--hook", "--repo",
                                    _git(odd, "rev-parse", "--absolute-git-dir")]


# ── annotated tags ─────────────────────────────────────────────────────────────

PRIVATE_EMAIL = "jordan.weber@private-mail.example"
GITHUB_TOKEN = "gh" + "p_abcdefghijklmnopqrstuvwxyz123456"         # built in pieces: this file is pushed too


@pytest.fixture
def public(repo, tmp_path):
    """The repository after its push: the remote (a local folder) has main, so a new tag brings no new commit."""
    remote = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    _git(repo, "remote", "add", "origin", str(remote))
    _git(repo, "push", "-q", "origin", "main")
    return repo


def _tag(repo, name="v1.2.0", message="Version 1.2.0", target="HEAD", email=NOREPLY):
    _git(repo, "tag", "-a", name, "-m", message, target, email=email)
    return _git(repo, "rev-parse", name)


@pytest.mark.parametrize("by_hand", [False, True])
@pytest.mark.parametrize("message, email, kind", [
    ("Version 1.2.0", PRIVATE_EMAIL, "the tagger email is not a GitHub noreply address"),
    ("Version 1.2.0\n\nCo-Authored-By: Someone <x@example.com>", NOREPLY, "an assistant credit line in the message"),
    ("Thanks to Jordan", NOREPLY, "a personal detail in the message"),
    (f"Made with {GITHUB_TOKEN}", NOREPLY, "a GitHub token in the message"),
])
def test_a_tag_on_a_public_commit_is_checked(public, by_hand, message, email, kind):
    """The commit is on the remote already, so no commit is checked: the tag went out unread."""
    tag = _tag(public, message=message, email=email)
    assert _check(public, None if by_hand else [(tag, push_check.ZERO)]) == [f"{kind}: tag v1.2.0"]


def test_a_secret_in_a_commit_message_stops_the_push(repo):
    sha = _commit(repo, {"b.py": "x = 1\n"}, message=f"Use {GITHUB_TOKEN}")
    assert _check(repo) == [f"a GitHub token in the message: commit {sha[:9]}"]


@pytest.mark.parametrize("by_hand", [False, True])
def test_the_tag_under_a_tag_is_checked(public, by_hand):
    inner = _tag(public, "inner", "Thanks to Jordan")
    outer = _tag(public, "outer", target=inner)
    _git(public, "tag", "-d", "inner")                              # only the outer tag still leads to it
    assert _check(public, None if by_hand else [(outer, push_check.ZERO)]) == ["a personal detail in the message: tag inner"]


@pytest.mark.parametrize("by_hand", [False, True])
def test_a_clean_tag_may_be_pushed(public, by_hand):
    """The tagger's name is allowed, like the name of a commit's author."""
    annotated = _tag(public)
    _git(public, "tag", "light")
    light = _git(public, "rev-parse", "light")
    assert _check(public, None if by_hand else [(annotated, push_check.ZERO), (light, push_check.ZERO)]) == []


def test_a_private_word_in_the_name_of_a_tag_is_found_and_hidden(owner_home, public, monkeypatch, capsys):
    _cv(owner_home, "Jordan Weber\n")
    tag = _tag(public, "for-jordan")
    code, out = _hook(public, monkeypatch, capsys, f"refs/tags/for-jordan {tag} refs/tags/for-jordan {push_check.ZERO}")
    assert code == 1 and "  - a personal detail in the name of a tag (1): tag for-[hidden]\n" in out


def test_a_very_old_tag_without_a_tagger_is_read(public):
    content = f"object {_git(public, 'rev-parse', 'HEAD')}\ntype commit\ntag v0.1\n\nThanks to Jordan\n"
    done = subprocess.run(["git", "-C", str(public), "hash-object", "-t", "tag", "-w", "--literally", "--stdin"],
                          input=content, capture_output=True, text=True, check=True)
    assert _check(public, [(done.stdout.strip(), push_check.ZERO)]) == ["a personal detail in the message: tag v0.1"]


def test_a_tag_that_is_deleted_or_already_there_sends_nothing(public):
    tag = _tag(public, message="Thanks to Jordan")
    assert _check(public, [(push_check.ZERO, tag)]) == [] and _check(public, [(tag, tag)]) == []


def test_by_hand_a_tag_the_remote_has_is_not_checked_again(public):
    _tag(public, message="Thanks to Jordan")
    assert _check(public) == ["a personal detail in the message: tag v1.2.0"]
    _git(public, "push", "-q", "origin", "v1.2.0")
    assert _check(public) == []
    _git(public, "tag", "-d", "v1.2.0")
    _tag(public, message="Thanks to Weber")                         # the same name, another tag object
    assert _check(public) == ["a personal detail in the message: tag v1.2.0"]


def test_a_remote_that_does_not_answer_leaves_its_tags_checked(public, monkeypatch):
    _tag(public, message="Thanks to Jordan")
    _git(public, "push", "-q", "origin", "v1.2.0")
    found = ["a personal detail in the message: tag v1.2.0"]
    real = subprocess.run

    def run(cmd, *args, **kwargs):
        if "ls-remote" in cmd:
            raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
        return real(cmd, *args, **kwargs)
    with monkeypatch.context() as slow:
        slow.setattr(push_check.subprocess, "run", run)
        assert _check(public) == found
    _git(public, "remote", "set-url", "origin", str(public / "gone.git"))
    assert _check(public) == found


@pytest.mark.parametrize("own", ["environment", "git config"])
def test_a_remote_is_asked_with_the_persons_own_ssh_and_no_question(public, tmp_path, monkeypatch, own):
    """A pretend ssh writes down how git started it and gives up: nothing leaves this Mac."""
    seen, ssh = tmp_path / "seen.txt", tmp_path / "ssh.sh"
    ssh.write_text(f'#!/bin/sh\necho "prompt=$GIT_TERMINAL_PROMPT $*" >> {shlex.quote(str(seen))}\nexit 1\n', encoding="utf-8")
    ssh.chmod(0o755)
    monkeypatch.delenv("GIT_SSH_COMMAND", raising=False)
    if own == "environment":
        monkeypatch.setenv("GIT_SSH_COMMAND", shlex.quote(str(ssh)))
    else:
        _git(public, "config", "core.sshCommand", shlex.quote(str(ssh)))
    _git(public, "remote", "set-url", "origin", "ssh://git.example/project.git")
    assert _check(public) == [] and not seen.exists()               # no annotated tag: no remote is asked
    _tag(public)
    assert _check(public) == []
    assert "prompt=0 " in seen.read_text() and "-o BatchMode=yes" in seen.read_text()


def test_a_real_push_of_a_tag_is_stopped_by_the_hook(public, tmp_path):
    home, remote = tmp_path / "home", tmp_path / "remote.git"
    (home / "data" / "cv").mkdir(parents=True)
    (home / "data" / "cv" / "cv.txt").write_text("Jordan Weber\n", encoding="utf-8")
    push_check.install_hook(public)
    _tag(public, "bad", "Thanks to Jordan")
    _tag(public, "good")

    def push(tag):
        env = {"HOME": str(home), "JOBHELPER_HOME": str(home), "JOBHELPER_VAULT_BACKEND": "memory", "PATH": os.environ["PATH"]}
        done = subprocess.run(["git", "-C", str(public), "push", "origin", tag], capture_output=True, text=True, env=env)
        return done.returncode, done.stdout + done.stderr
    code, out = push("bad")
    assert code != 0 and "a personal detail in the message (1): tag bad" in out and _git(remote, "tag") == ""
    code, out = push("good")
    assert code == 0 and "may go ahead" in out and _git(remote, "tag") == "good"
