import tempfile
from collections.abc import Callable

from PyQt5.QtCore import QProcess
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import PrimaryPushButton, PushButton
from loguru import logger

from app.server_command import autodiscover_command, join_command
from app.server_manager import PROCESS_ERRORS

_WARNING = (
    "Autodiscover communicates over serial ports.\n"
    "Unsupported devices could be placed in an unsafe state.\n\n"
    "Continue?"
)


class DiscoverTab(QWidget):
    def __init__(
        self,
        config_tab,
        parent=None,
        *,
        command: Callable[[], list[str]] | None = None,
    ):
        """``command`` returns the autodiscover command line when Run is clicked.

        The main window passes one that follows the Server tab's command.
        """
        super().__init__(parent)
        self._cfg = config_tab
        self._command = command or (lambda: autodiscover_command(""))
        self._program = ""
        # The working folder of the run in progress, None when none is running.
        self._workdir: tempfile.TemporaryDirectory[str] | None = None
        self._proc = QProcess(self)

        self.output = QPlainTextEdit(readOnly=True)
        run_btn = PrimaryPushButton("Run autodiscover")
        self.copy_btn = PushButton("Copy to editor")
        self.copy_btn.setEnabled(False)

        self.output.setToolTip("Autodiscover output from stdout and stderr.")
        run_btn.setToolTip("Run flowchem-autodiscover after confirming the warning.")
        self.copy_btn.setToolTip("Copy autodiscover output into the Config editor.")

        btn_row = QHBoxLayout()
        btn_row.addWidget(run_btn)
        btn_row.addWidget(self.copy_btn)
        btn_row.addStretch()

        layout = QVBoxLayout(self)
        layout.addLayout(btn_row)
        layout.addWidget(self.output)

        run_btn.clicked.connect(self._run)
        self.copy_btn.clicked.connect(self._copy_to_editor)
        self._proc.readyReadStandardOutput.connect(
            lambda: self._append(self._proc.readAllStandardOutput().data())
        )
        self._proc.readyReadStandardError.connect(
            lambda: self._append(self._proc.readAllStandardError().data())
        )
        self._proc.finished.connect(self._on_finished)
        self._proc.errorOccurred.connect(self._on_error)

    def _run(self):
        if self._workdir is not None:
            return  # autodiscover is still running
        reply = QMessageBox.warning(
            self,
            "Warning",
            _WARNING,
            QMessageBox.Ok | QMessageBox.Cancel,
        )
        if reply != QMessageBox.Ok:
            return
        command = self._command()
        self._program, *args = command
        self.output.clear()
        self.copy_btn.setEnabled(False)
        # A fresh folder for each run: autodiscover writes flowchem_config.toml
        # into its working folder and refuses to run while that file exists.
        self._workdir = tempfile.TemporaryDirectory(
            prefix="flowchem-autodiscover-", ignore_cleanup_errors=True
        )
        self._proc.setWorkingDirectory(self._workdir.name)
        logger.info(f"Running autodiscover: {join_command(command)}")
        self._proc.start(self._program, args)

    def _append(self, data: bytes):
        text = data.decode(errors="replace").rstrip()
        if text:
            self.output.appendPlainText(text)

    def _on_finished(self, exit_code, _status):
        self._remove_workdir()
        logger.info(f"Autodiscover finished (exit code {exit_code})")
        self.copy_btn.setEnabled(bool(self.output.toPlainText()))

    def _on_error(self, error):
        # Without this, a program that can't be found fails silently: QProcess
        # does not emit finished when the process never started.
        msg = PROCESS_ERRORS.get(error, f"Process error ({error})").format(
            program=self._program
        )
        logger.error(f"Autodiscover process error: {msg}")
        self.output.appendPlainText(msg)
        if error == QProcess.FailedToStart:
            self._remove_workdir()

    def _remove_workdir(self):
        if self._workdir is not None:
            self._workdir.cleanup()
            self._workdir = None

    def _copy_to_editor(self):
        self._cfg.set_content(self.output.toPlainText())
        logger.info("Autodiscover output copied to config editor")
