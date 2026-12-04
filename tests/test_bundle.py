import sys
from pathlib import Path

from app.bundle import MARKER, bundled_python, leave_install_folder


def make_python_folder(folder: Path, *, marked: bool) -> Path:
    folder.mkdir()
    if marked:
        (folder / MARKER).write_text("FlowChem Manager 0.0.8\n", encoding="utf-8")
    return folder


def test_other_installs_are_not_bundled(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", marked=False)
    monkeypatch.setattr(sys, "prefix", str(python_folder))

    assert bundled_python() is None


def test_bundled_python_is_next_to_the_marker(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", marked=True)
    monkeypatch.setattr(sys, "prefix", str(python_folder))

    assert bundled_python() == python_folder / "python.exe"


def test_installed_app_leaves_the_install_folder_for_home(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", marked=True)
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(sys, "prefix", str(python_folder))
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.chdir(python_folder)

    leave_install_folder()

    assert Path.cwd().resolve() == home.resolve()


def test_other_installs_keep_their_working_folder(monkeypatch, tmp_path):
    python_folder = make_python_folder(tmp_path / "python", marked=False)
    monkeypatch.setattr(sys, "prefix", str(python_folder))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.chdir(python_folder)

    leave_install_folder()

    assert Path.cwd().resolve() == python_folder.resolve()
