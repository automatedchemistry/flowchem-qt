import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QObject, pyqtSignal
from PyQt5.QtWidgets import QApplication, QMessageBox

import app.main_window as main_window
from app.main_window import MainWindow
from app.updates import Update

BUNDLED_PYTHON = Path(r"C:\Program Files\FlowChem Manager\python\python.exe")
UPDATE = Update(
    version="1.3.0",
    notes="* Update FlowChem to 1.3.0",
    page_url="https://github.com/automatedchemistry/flowchem-qt/releases/tag/v1.3.0",
    installer_url="https://github.com/automatedchemistry/flowchem-qt/releases/download/v1.3.0/FlowChem-Manager-1.3.0-setup.exe",
    sha256="0" * 64,
)

_APP = None


class FakeSettings:
    def __init__(self):
        self.values = {}

    def value(self, key, default=None):
        return self.values.get(key, default)

    def setValue(self, key, value):
        self.values[key] = value


class FakeChecker(QObject):
    update_found = pyqtSignal(object)
    progress = pyqtSignal(int)
    downloaded = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, current, parent=None):
        super().__init__(parent)
        self.current = current
        self.started = False
        self.downloads = []

    def start(self):
        self.started = True

    def download(self, update):
        self.downloads.append(update)


def get_app():
    global _APP
    _APP = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])
    _APP.setQuitOnLastWindowClosed(False)
    return _APP


def create_window(monkeypatch, *, bundled=True):
    get_app()
    python = BUNDLED_PYTHON if bundled else None
    for where in (
        "app.main_window.bundled_python",
        "app.tabs.server_tab.bundled_python",
        "app.server_command.bundled_python",
    ):
        monkeypatch.setattr(where, lambda: python)
    monkeypatch.setattr(main_window, "UpdateChecker", FakeChecker)
    monkeypatch.setattr(main_window, "current_version", lambda: "1.2.0")
    return MainWindow(minimize_to_tray=False, settings=FakeSettings())


def test_pip_and_dev_installs_never_check_for_updates(monkeypatch):
    window = create_window(monkeypatch, bundled=False)

    assert window.update_checker is None
    assert window.update_btn.isHidden()

    window.close()


def test_installed_app_shows_the_icon_only_when_an_update_exists(monkeypatch):
    window = create_window(monkeypatch)

    assert window.update_checker.started
    assert window.update_btn.isHidden()

    window.update_checker.update_found.emit(UPDATE)

    assert not window.update_btn.isHidden()
    assert window.update_btn.isEnabled()
    assert "FlowChem 1.3.0</b> are available (you have 1.2.0)" in (
        window.update_btn.toolTip()
    )

    window.close()


def test_update_icon_sits_beside_the_theme_button(monkeypatch):
    app = get_app()
    window = create_window(monkeypatch)
    window.update_checker.update_found.emit(UPDATE)
    window.show()
    app.processEvents()

    assert window.update_btn.parent() is window.statusBar()
    assert window.update_btn.geometry().right() <= window.theme_btn.geometry().left()

    window.close()


def test_update_waits_until_the_server_is_stopped(monkeypatch):
    window = create_window(monkeypatch)
    window.update_checker.update_found.emit(UPDATE)
    monkeypatch.setattr(window.server_manager, "is_running", lambda: True)
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: shown.append(args))

    window.update_btn.click()

    assert "Stop the server first" in shown[0]
    assert window.update_checker.downloads == []

    window.close()


def test_declined_update_does_nothing(monkeypatch):
    window = create_window(monkeypatch)
    window.update_checker.update_found.emit(UPDATE)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.No)

    window.update_btn.click()

    assert window.update_checker.downloads == []
    assert window.update_btn.isEnabled()

    window.close()


def test_confirmed_update_downloads_the_installer(monkeypatch):
    window = create_window(monkeypatch)
    window.update_checker.update_found.emit(UPDATE)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)

    window.update_btn.click()
    window.update_checker.progress.emit(42)

    assert window.update_checker.downloads == [UPDATE]
    assert not window.update_btn.isEnabled()
    assert window.statusBar().currentMessage() == "Downloading update… 42 %"

    window.close()


def test_downloaded_installer_runs_and_the_app_quits(monkeypatch):
    window = create_window(monkeypatch)
    started, quits = [], []
    monkeypatch.setattr(main_window, "start_installer", started.append)
    monkeypatch.setattr(QApplication, "quit", lambda: quits.append(True))
    installer = Path(r"C:\Temp\FlowChem-Manager-1.3.0-setup.exe")

    window.update_checker.downloaded.emit(installer)

    assert started == [installer]
    assert quits == [True]

    window.close()


def test_server_started_during_the_download_postpones_the_update(monkeypatch):
    window = create_window(monkeypatch)
    started = []
    monkeypatch.setattr(main_window, "start_installer", started.append)
    monkeypatch.setattr(window.server_manager, "is_running", lambda: True)
    monkeypatch.setattr(QMessageBox, "information", lambda *args: None)

    window.update_checker.downloaded.emit(Path(r"C:\Temp\setup.exe"))

    assert started == []
    assert window.update_btn.isEnabled()

    window.close()


def test_failed_update_can_be_tried_again(monkeypatch):
    window = create_window(monkeypatch)
    window.update_checker.update_found.emit(UPDATE)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.Yes)
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args))
    window.update_btn.click()

    window.update_checker.failed.emit("The download was damaged.")

    assert window.update_btn.isEnabled()
    assert "The download was damaged." in warnings[0]

    window.close()
