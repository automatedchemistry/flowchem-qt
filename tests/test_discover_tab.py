import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QProcess
from PyQt5.QtWidgets import QApplication, QMessageBox

from app.main_window import MainWindow
from app.tabs.discover_tab import DiscoverTab

_APP = None


class FakeProcess:
    def __init__(self):
        self.calls = []
        self.working_directories = []

    def setWorkingDirectory(self, path):
        self.working_directories.append(Path(path))

    def start(self, program, args):
        self.calls.append((program, args))


class FakeConfigTab:
    def set_content(self, _text):
        pass


class FakeSettings:
    def __init__(self):
        self.values = {}

    def value(self, key, default=None):
        return self.values.get(key, default)

    def setValue(self, key, value):
        self.values[key] = value


def get_app():
    global _APP
    _APP = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])
    _APP.setQuitOnLastWindowClosed(False)
    return _APP


def make_tab(command):
    get_app()
    tab = DiscoverTab(FakeConfigTab(), command=lambda: command)
    proc = FakeProcess()
    tab._proc = proc
    return tab, proc


def test_run_starts_the_command_after_confirmation(monkeypatch):
    tab, proc = make_tab(["uv", "run", "flowchem-autodiscover", "--assume-yes"])
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: QMessageBox.Ok)

    tab._run()

    assert proc.calls == [("uv", ["run", "flowchem-autodiscover", "--assume-yes"])]


def test_run_does_nothing_when_the_warning_is_cancelled(monkeypatch):
    tab, proc = make_tab(["flowchem-autodiscover", "--assume-yes"])
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: QMessageBox.Cancel)

    tab._run()

    assert proc.calls == []


def test_failed_start_is_shown_in_the_output(monkeypatch):
    tab, _proc = make_tab(["uv", "run", "flowchem-autodiscover", "--assume-yes"])
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: QMessageBox.Ok)

    tab._run()
    tab._on_error(QProcess.FailedToStart)

    assert "Failed to start — is 'uv' on your PATH?" in tab.output.toPlainText()
    assert not tab.copy_btn.isEnabled()


def test_each_run_works_in_a_new_temporary_folder(monkeypatch):
    tab, proc = make_tab(["flowchem-autodiscover", "--assume-yes"])
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: QMessageBox.Ok)

    tab._run()
    first = proc.working_directories[-1]
    assert first.is_dir()
    # What autodiscover leaves behind would stop the next run.
    (first / "flowchem_config.toml").write_text("[device.pump]\n", encoding="utf-8")
    tab._on_finished(0, QProcess.NormalExit)

    assert not first.exists()

    tab._run()
    second = proc.working_directories[-1]
    assert second != first
    assert second.is_dir()
    assert len(proc.calls) == 2

    tab._on_finished(0, QProcess.NormalExit)
    assert not second.exists()


def test_run_is_ignored_while_autodiscover_is_running(monkeypatch):
    tab, proc = make_tab(["flowchem-autodiscover", "--assume-yes"])
    warnings = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *args: warnings.append(args) or QMessageBox.Ok
    )

    tab._run()
    tab._run()

    assert len(warnings) == 1
    assert len(proc.calls) == 1

    tab._on_finished(0, QProcess.NormalExit)


def test_failed_start_removes_the_temporary_folder(monkeypatch):
    tab, proc = make_tab(["uv", "run", "flowchem-autodiscover", "--assume-yes"])
    monkeypatch.setattr(QMessageBox, "warning", lambda *_args: QMessageBox.Ok)

    tab._run()
    folder = proc.working_directories[-1]
    tab._on_error(QProcess.FailedToStart)

    assert not folder.exists()
    tab._run()
    assert len(proc.calls) == 2

    tab._on_error(QProcess.FailedToStart)


def test_main_window_runs_autodiscover_the_way_the_server_command_runs_flowchem():
    get_app()
    window = MainWindow(minimize_to_tray=False, settings=FakeSettings())
    window.server_tab.command_edit.setText(
        r"uv run --project D:\lab flowchem config.toml --host 127.0.0.1"
    )

    assert window.discover_tab._command() == [
        "uv",
        "run",
        "--project",
        r"D:\lab",
        "flowchem-autodiscover",
        "--assume-yes",
    ]

    window.close()
