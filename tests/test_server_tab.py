import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtWidgets import QApplication, QMessageBox

from app.tabs.server_tab import ServerTab

_APP = None


class FakeConfigTab(QObject):
    config_path_changed = pyqtSignal(str)

    def __init__(self, path="config.toml"):
        super().__init__()
        self.path = path

    def get_config_path(self):
        return self.path

    def set_path(self, path):
        self.path = path
        self.config_path_changed.emit(path)


class FakeSettings:
    def __init__(self, values=None):
        self.values = dict(values or {})

    def value(self, key, default=None):
        return self.values.get(key, default)

    def setValue(self, key, value):
        self.values[key] = value

    def remove(self, key):
        self.values.pop(key, None)


class FakeServerManager(QObject):
    started = pyqtSignal()
    stopped = pyqtSignal(int)

    def __init__(self):
        super().__init__()
        self.running = False
        self.start_calls = []
        self.stop_calls = 0

    def is_running(self):
        return self.running

    def start(self, command):
        self.start_calls.append(command)

    def stop(self):
        self.stop_calls += 1


@pytest.fixture(autouse=True)
def flowchem_on_path(monkeypatch):
    """Make the auto-detected default command `flowchem ...` on every machine."""
    monkeypatch.setattr("app.server_command.shutil.which", lambda name: name)


@pytest.fixture
def lab_pc_network(monkeypatch):
    monkeypatch.setattr("app.tabs.server_tab.socket.gethostname", lambda: "lab-pc")
    monkeypatch.setattr(
        "app.tabs.server_tab.socket.gethostbyname", lambda _host: "192.168.1.20"
    )


def make_tab(config_tab=None, settings=None):
    global _APP
    _APP = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])
    _APP.setQuitOnLastWindowClosed(False)
    manager = FakeServerManager()
    tab = ServerTab(
        manager,
        config_tab or FakeConfigTab(),
        settings=settings or FakeSettings(),
    )
    return tab, manager


def type_command(tab, text):
    """Do what Qt does when the user types a command and presses Enter."""
    tab.command_edit.setText(text)
    tab.command_edit.textEdited.emit(text)
    tab.command_edit.editingFinished.emit()


def test_server_access_defaults_to_local_only():
    tab, _manager = make_tab()

    assert tab.access_combo.currentText() == "This computer only"
    assert tab._selected_host() == "127.0.0.1"
    assert "Recommended" in tab.access_description.text()
    assert tab._resolved_docs_url() == "http://localhost:8000/docs"


def test_server_access_local_network_updates_description_and_docs_url(
    lab_pc_network,
):
    tab, _manager = make_tab()

    tab.access_combo.setCurrentIndex(1)

    assert tab._selected_host() == "0.0.0.0"
    assert "Other computers" in tab.access_description.text()
    assert tab._resolved_docs_url() == "http://192.168.1.20:8000/docs"


def test_command_shows_what_start_will_run():
    tab, _manager = make_tab()

    assert tab.command_edit.text() == "flowchem config.toml --host 127.0.0.1"
    assert tab.command_hint.isHidden()


def test_settings_update_command_and_keep_the_users_launcher(lab_pc_network):
    config_tab = FakeConfigTab()
    tab, _manager = make_tab(config_tab=config_tab)
    type_command(tab, "uv run " + tab.command_edit.text())

    tab.sim_chk.setChecked(True)
    tab.debug_chk.setChecked(True)
    tab.access_combo.setCurrentIndex(1)
    config_tab.set_path(r"D:\My Files\lab.toml")

    assert tab.command_edit.text() == (
        r'uv run flowchem-sim "D:\My Files\lab.toml" --host 0.0.0.0 --debug'
    )


def test_user_edits_are_remembered():
    settings = FakeSettings()
    tab, _manager = make_tab(settings=settings)

    type_command(tab, "uv run flowchem config.toml --host 127.0.0.1")
    reopened, _manager = make_tab(settings=settings)

    assert settings.values["server_command"] == (
        "uv run flowchem config.toml --host 127.0.0.1"
    )
    assert reopened.command_edit.text() == (
        "uv run flowchem config.toml --host 127.0.0.1"
    )


def test_remembered_command_follows_the_current_settings():
    settings = FakeSettings(
        {"server_command": "uv run flowchem-sim old.toml --host 0.0.0.0 --debug"}
    )

    tab, _manager = make_tab(settings=settings)

    assert tab.command_edit.text() == "uv run flowchem config.toml --host 127.0.0.1"


def test_reset_restores_the_default_command():
    settings = FakeSettings()
    tab, _manager = make_tab(settings=settings)
    type_command(tab, "run-flowchem.bat")

    tab.command_reset_btn.click()

    assert tab.command_edit.text() == "flowchem config.toml --host 127.0.0.1"
    assert tab.command_hint.isHidden()
    assert "server_command" not in settings.values


def test_start_runs_the_command_shown():
    tab, manager = make_tab(config_tab=FakeConfigTab(r"D:\My Files\lab.toml"))
    type_command(tab, "uv run --no-sync " + tab.command_edit.text())

    tab._toggle()

    assert manager.start_calls == [
        [
            "uv",
            "run",
            "--no-sync",
            "flowchem",
            r"D:\My Files\lab.toml",
            "--host",
            "127.0.0.1",
        ]
    ]


def test_start_passes_the_selected_settings(lab_pc_network):
    tab, manager = make_tab()
    tab.access_combo.setCurrentIndex(1)
    tab.debug_chk.setChecked(True)
    tab.sim_chk.setChecked(True)

    tab._toggle()

    assert manager.start_calls == [
        ["flowchem-sim", "config.toml", "--host", "0.0.0.0", "--debug"]
    ]


def test_custom_command_shows_hint_and_runs_as_typed():
    tab, manager = make_tab()
    type_command(tab, "run-flowchem.bat config.toml")

    tab.sim_chk.setChecked(True)
    tab._toggle()

    assert not tab.command_hint.isHidden()
    assert tab.command_edit.text() == "run-flowchem.bat config.toml"
    assert manager.start_calls == [["run-flowchem.bat", "config.toml"]]


def test_empty_command_warns_instead_of_starting(monkeypatch):
    warnings = []
    monkeypatch.setattr(
        QMessageBox, "warning", lambda _parent, title, _text: warnings.append(title)
    )
    tab, manager = make_tab()
    type_command(tab, "")

    tab._toggle()

    assert warnings == ["No command"]
    assert manager.start_calls == []


def test_settings_are_disabled_while_running():
    tab, _manager = make_tab()
    controls = [tab.access_combo, tab.command_edit, tab.command_reset_btn]

    tab._on_started()

    assert not any(control.isEnabled() for control in controls)

    tab._on_stopped(0)

    assert all(control.isEnabled() for control in controls)


BUNDLED_PYTHON = r"C:\Program Files\FlowChem Manager\python\python.exe"


@pytest.fixture
def installed_app(monkeypatch):
    """Run as the app from the Windows installer, with its own Python."""
    from pathlib import Path

    python = Path(BUNDLED_PYTHON)
    monkeypatch.setattr("app.tabs.server_tab.bundled_python", lambda: python)
    monkeypatch.setattr("app.server_command.bundled_python", lambda: python)


def test_other_installs_show_the_command():
    tab, _manager = make_tab()

    assert not tab.command_label.isHidden()
    assert not tab.command_box.isHidden()


def test_installed_app_hides_the_command(installed_app):
    tab, _manager = make_tab()

    assert tab.command_label.isHidden()
    assert tab.command_box.isHidden()


def test_installed_app_ignores_commands_saved_by_other_installs(installed_app):
    saved = FakeSettings(
        {"server_command": "uv run flowchem old.toml --host 127.0.0.1"}
    )

    tab, _manager = make_tab(settings=saved)

    assert tab.command_edit.text() == (
        f'"{BUNDLED_PYTHON}" -I -m flowchem config.toml --host 127.0.0.1'
    )


def test_installed_app_starts_its_bundled_flowchem_and_simulator(installed_app):
    tab, manager = make_tab()

    tab._toggle()
    tab.sim_chk.setChecked(True)
    tab._toggle()

    assert manager.start_calls == [
        [BUNDLED_PYTHON, "-I", "-m", "flowchem", "config.toml", "--host", "127.0.0.1"],
        [
            BUNDLED_PYTHON,
            "-I",
            "-m",
            "flowchem.sim",
            "config.toml",
            "--host",
            "127.0.0.1",
        ],
    ]
