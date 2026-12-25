"""The locks must pin every package by exact version and SHA-256, and the app is built only from them."""
import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
try:
    import build_app
    import lock_requirements
finally:
    sys.path.remove(str(ROOT / "scripts"))

APP, BUILD, CHECK = lock_requirements.APP, lock_requirements.BUILD, lock_requirements.CHECK
every_lock = pytest.mark.parametrize("lock", [APP, BUILD, CHECK], ids=["app", "build", "check"])


def _wanted(requirements: Path) -> list[str]:
    names = []
    for line in requirements.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            names.append(lock_requirements.normal_name(re.split(r"[<>=!~\[ ]", line, maxsplit=1)[0]))
    return names


@every_lock
def test_every_line_is_pinned_with_a_hash(lock):
    text = lock.path.read_text(encoding="utf-8")
    body = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    entries = lock.ENTRY.findall(text)
    assert entries, f"{lock.path.name} is empty"
    assert len(body) == 2 * len(entries), "a line is not a 'name==version' + '--hash=sha256:' pair"
    assert not any(">=" in ln or "~=" in ln for ln in body)


@every_lock
def test_every_direct_requirement_is_locked(lock):
    missing = [name for name in _wanted(lock.requirements) if name not in lock.names()]
    assert not missing, f"run scripts/lock_requirements.py - not locked: {missing}"


def test_the_encryption_library_is_locked():
    assert "cryptography" in APP.names()


def test_the_build_tools_are_locked_and_can_be_installed_beside_the_app():
    assert {"pyinstaller", "setuptools", "macholib"} <= BUILD.names()
    assert not APP.names() & BUILD.names(), "a package in both locks: pip refuses to install the two together"
    assert f"-r {APP.path.name} -r {BUILD.path.name}" in BUILD.path.read_text(encoding="utf-8")


def test_the_check_tools_are_locked_and_can_be_installed_beside_the_app_and_the_build_tools():
    assert "pyflakes" in CHECK.names()
    assert not CHECK.names() & (APP.names() | BUILD.names()), "a package in two locks: pip refuses to install them together"
    assert f"-r {APP.path.name} -r {CHECK.path.name}" in CHECK.path.read_text(encoding="utf-8")


def test_ci_installs_nothing_without_a_hash():
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")
    installs = [ln.strip() for ln in workflow.splitlines() if re.search(r"\bpip3? .*\binstall\b", ln)]
    checked = [ln for ln in installs if "--require-hashes" in ln.split()]
    assert any(f"-r {CHECK.path.name}" in ln for ln in checked)
    assert [ln for ln in installs if ln not in checked] == ["python -m pip install --upgrade pip"]


def test_a_lock_made_beside_another_leaves_out_what_that_one_pins(tmp_path):
    first = tmp_path / "first.lock"
    first.write_text("Shared_Name==1.0 \\\n    --hash=sha256:" + "a" * 64 + "\n", encoding="utf-8")
    second = lock_requirements.Lock(tmp_path / "second.txt", tmp_path / "second.lock",
                                    beside=lock_requirements.Lock(tmp_path / "first.txt", first))

    def item(name):
        return {"metadata": {"name": name, "version": "2.0"},
                "download_info": {"archive_info": {"hashes": {"sha256": "b" * 64}}}}
    text = second.render([item("shared-name"), item("own-tool")])
    assert "own-tool==2.0 \\\n    --hash=sha256:" + "b" * 64 in text
    assert "shared" not in text.lower()
    assert "-r first.lock -r second.lock" in text


def test_a_missing_lock_pins_nothing(tmp_path):
    assert lock_requirements.Lock(tmp_path / "x.txt", tmp_path / "x.lock").names() == set()


# ── the build runs only from locked packages: PyInstaller takes whatever the app's code can import ──
def _locked_install():
    return {name: entry[0] for lock in (APP, BUILD) for name, entry in lock.entries().items()}


def test_the_locked_packages_and_the_check_tools_may_build_the_app():
    installed = {**_locked_install(), "pip": "26.2.1", "pyflakes": "4.0.2"}
    assert build_app.BuildPackages(installed).problem() == ""


def test_a_package_in_no_lock_stops_the_build_and_is_named():
    problem = build_app.BuildPackages({**_locked_install(), "Pillow": "12.3.0", "pystray": "0.19.5"}).problem()
    assert "not built" in problem
    assert "in no lock: pillow, pystray." in problem
    assert "pip uninstall pillow pystray" in problem


def test_a_package_at_another_version_than_the_lock_stops_the_build():
    installed = {**_locked_install(), "setuptools": "84.0.0"}
    problem = build_app.BuildPackages(installed).problem()
    assert f"setuptools 84.0.0 (locked {BUILD.entries()['setuptools'][0]})" in problem
    assert build_app.BuildPackages({}).install in problem
    assert build_app.BuildPackages({}).install == f"pip install --require-hashes -r {APP.path.name} -r {BUILD.path.name}"


def test_two_copies_of_one_package_are_both_checked():
    locked = BUILD.entries()["setuptools"][0]
    installed = [*_locked_install().items(), ("setuptools", "84.0.0")]
    assert f"setuptools 84.0.0 (locked {locked})" in build_app.BuildPackages(installed).problem()


def test_the_build_refuses_before_pyinstaller_runs(monkeypatch, capsys):
    monkeypatch.setattr(build_app.util, "find_spec", lambda name: object())     # CI installs no PyInstaller
    ran = []
    monkeypatch.setattr(build_app.subprocess, "run", lambda *a, **k: ran.append(a))
    assert build_app.build(build_app.BuildPackages({**_locked_install(), "bottle": "0.13"})) == 1
    assert ran == [] and "bottle" in capsys.readouterr().out


def test_the_build_runs_the_pyinstaller_of_the_checked_python(monkeypatch):
    monkeypatch.setattr(build_app.util, "find_spec", lambda name: object())     # CI installs no PyInstaller
    ran = []
    monkeypatch.setattr(build_app.subprocess, "run", lambda args, **k: ran.append(args) or type("Done", (), {"returncode": 0}))
    monkeypatch.setattr(build_app.shutil, "which", lambda name: "/somewhere/else/pyinstaller")   # never the one on PATH
    assert build_app.build(build_app.BuildPackages(_locked_install())) == 0
    assert ran[0][:3] == [sys.executable, "-m", "PyInstaller"]


def test_without_pyinstaller_the_build_says_how_to_install_it(monkeypatch, capsys):
    monkeypatch.setattr(build_app.util, "find_spec", lambda name: None)
    assert build_app.build(build_app.BuildPackages(_locked_install())) == 1
    assert build_app.BuildPackages({}).install in capsys.readouterr().out


def test_the_spec_leaves_out_every_build_only_package():
    spec = (ROOT / "packaging" / "JobHelper.spec").read_text(encoding="utf-8")
    assert "from build_app import BUILD_ONLY" in spec and "*BUILD_ONLY]" in spec
    assert {"setuptools", "pkg_resources", "_distutils_hack"} <= set(build_app.BUILD_ONLY)


def test_an_app_with_no_program_packs_no_modules(tmp_path):
    assert build_app.AppCheck(tmp_path / "Nothing.app").packed_modules() == set()


def _app_with_program(tmp_path, program: bytes | None = None, modules=()):
    """An app folder whose program file is PyInstaller's archive packing `modules`, or the given bytes."""
    app = tmp_path / "Packed.app"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    target = app / "Contents" / "MacOS" / "JobHelper"
    if program is not None:
        target.write_bytes(program)
        return app
    writers = pytest.importorskip("PyInstaller.archive.writers")
    source = tmp_path / "m.py"
    source.write_text("x = 1\n", encoding="utf-8")
    code = compile("x = 1\n", "m.py", "exec")
    writers.ZlibArchiveWriter(str(tmp_path / "PYZ.pyz"), [(name, str(source), "PYMODULE") for name in modules],
                              code_dict={name: code for name in modules})
    writers.CArchiveWriter(str(target), [("PYZ.pyz", str(tmp_path / "PYZ.pyz"), False, "z")], "libpython.dylib")
    return app


def test_the_packed_modules_are_read_from_the_program(tmp_path):
    app = _app_with_program(tmp_path, modules=("myapp.part", "setuptools", "setuptools._vendor"))
    assert build_app.AppCheck(app).packed_modules() == {"myapp", "setuptools"}


def test_a_packed_build_tool_is_a_problem_although_no_folder_shows_it(tmp_path):
    check = build_app.AppCheck(_app_with_program(tmp_path, modules=("myapp", "pkg_resources")))
    check.check_build_tools()
    assert check.problems == ["it carries no build tool (setuptools, pkg_resources, _distutils_hack)"]


def test_an_app_with_only_its_own_modules_has_no_build_tool_problem(tmp_path):
    check = build_app.AppCheck(_app_with_program(tmp_path, modules=("myapp", "PySide6.QtCore")))
    check.check_build_tools()
    assert check.problems == []


def test_a_program_that_cannot_be_read_is_reported_not_raised(tmp_path, monkeypatch):
    check = build_app.AppCheck(_app_with_program(tmp_path, program=b"not an archive"))
    monkeypatch.setattr(check, "packed_modules", lambda: (_ for _ in ()).throw(ValueError("no archive")))
    check.check_build_tools()
    assert check.problems == ["its packed modules can be read (ValueError: no archive)"]


def test_a_text_file_as_the_program_is_reported(tmp_path):
    pytest.importorskip("PyInstaller")
    check = build_app.AppCheck(_app_with_program(tmp_path, program=b"not an archive"))
    check.check_build_tools()
    assert len(check.problems) == 1 and check.problems[0].startswith("its packed modules can be read (")


def test_an_empty_resolve_leaves_the_old_lock(tmp_path, monkeypatch):
    lock = lock_requirements.Lock(tmp_path / "r.txt", tmp_path / "r.lock")
    lock.requirements.write_text("tool==1.0\n", encoding="utf-8")
    lock.path.write_text("old lock\n", encoding="utf-8")

    def pip(args, **kwargs):
        assert kwargs.get("timeout") == lock_requirements.PIP_TIME
        if "--report" in args:
            Path(args[args.index("--report") + 1]).write_text('{"install": []}', encoding="utf-8")
        return type("Done", (), {"stdout": ""})
    monkeypatch.setattr(lock_requirements.subprocess, "run", pip)
    with pytest.raises(SystemExit, match="resolved nothing for r.txt"):
        lock.write()
    assert lock.path.read_text(encoding="utf-8") == "old lock\n"
    assert list(tmp_path.glob("*.part")) == []


def test_the_persons_pip_settings_never_reach_the_lock(tmp_path, monkeypatch):
    monkeypatch.setenv("PIP_INDEX_URL", "https://index.example/simple")
    monkeypatch.setenv("PIP_CONFIG_FILE", str(tmp_path / "pip.conf"))
    lock = lock_requirements.Lock(tmp_path / "r.txt", tmp_path / "r.lock")
    calls = []

    def pip(args, **kwargs):
        calls.append(args)
        env = kwargs.get("env") or os.environ      # no env given: pip gets this process's own
        assert {name: value for name, value in env.items() if name.startswith("PIP_")} == {"PIP_CONFIG_FILE": os.devnull}
        assert "--isolated" in args and env["PATH"] == os.environ["PATH"]
        if "--report" in args:
            Path(args[args.index("--report") + 1]).write_text(json.dumps({"install": [
                {"metadata": {"name": "tool", "version": "1.0"},
                 "download_info": {"archive_info": {"hashes": {"sha256": "c" * 64}}}}]}), encoding="utf-8")
        return type("Done", (), {"stdout": ""})
    monkeypatch.setattr(lock_requirements.subprocess, "run", pip)
    assert lock.write() == 1
    assert ["freeze" in args for args in calls] == [True, False] and "install" in calls[1]


def test_a_failed_write_leaves_the_old_lock_and_no_part_file(tmp_path, monkeypatch):
    lock = lock_requirements.Lock(tmp_path / "r.txt", tmp_path / "r.lock")
    lock.path.write_text("old lock\n", encoding="utf-8")
    monkeypatch.setattr(lock, "_resolve", lambda: [])
    monkeypatch.setattr(lock_requirements.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        lock.write()
    assert lock.path.read_text(encoding="utf-8") == "old lock\n" and list(tmp_path.glob("*.part")) == []
