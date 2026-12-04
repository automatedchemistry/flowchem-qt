import socket
from urllib.parse import urlparse

from PyQt5.QtCore import QSettings, QUrl
from PyQt5.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    CheckBox,
    ComboBox,
    HyperlinkButton,
    LineEdit,
    PrimaryPushButton,
    PushButton,
)

from app.bundle import bundled_python
from app.server_command import (
    ServerOptions,
    apply_server_options,
    default_command,
    split_command,
)

_LOCAL_ONLY_INDEX = 0
_LOCAL_NETWORK_INDEX = 1
_ACCESS_OPTIONS = [
    ("This computer only", "127.0.0.1"),
    ("Local network", "0.0.0.0"),  # nosec B104 - explicit user opt-in for LAN access
]
_ACCESS_DESCRIPTIONS = {
    _LOCAL_ONLY_INDEX: "Recommended. FlowChem can be opened only from this computer.",
    _LOCAL_NETWORK_INDEX: (
        "Other computers on the same Wi-Fi or lab network may open FlowChem. "
        "Use this only on a network you trust."
    ),
}
_COMMAND_KEY = "server_command"
_CUSTOM_COMMAND_HINT = (
    "This command doesn't run flowchem or flowchem-sim, so Debug mode, "
    "Simulation mode and Server access don't change it."
)


class ServerTab(QWidget):
    def __init__(
        self,
        server_manager,
        config_tab,
        parent=None,
        settings: QSettings | None = None,
    ):
        super().__init__(parent)
        self._mgr = server_manager
        self._cfg = config_tab
        self._settings = (
            settings if settings is not None else QSettings("flowchem", "gui")
        )

        self.address_edit = LineEdit()
        self.address_edit.setText("http://localhost:8000")
        self.debug_chk = CheckBox("Debug mode")
        self.sim_chk = CheckBox("Simulation mode")
        self.access_combo = ComboBox()
        self.access_combo.addItems([label for label, _host in _ACCESS_OPTIONS])
        self.access_description = QLabel()
        self.access_description.setWordWrap(True)
        self.command_edit = LineEdit()
        self.command_reset_btn = PushButton("Reset")
        self.command_hint = QLabel(_CUSTOM_COMMAND_HINT)
        self.command_hint.setWordWrap(True)
        self.command_hint.hide()
        self.toggle_btn = PrimaryPushButton("Start")
        self.open_btn = HyperlinkButton(self._resolved_docs_url(), self._docs_label())

        self.address_edit.setToolTip("Base URL for the running FlowChem server.")
        self.debug_chk.setToolTip("Pass --debug to FlowChem for verbose logging.")
        self.sim_chk.setToolTip("Launch flowchem-sim instead of real device drivers.")
        self.access_combo.setToolTip("Choose who can open the running FlowChem server.")
        self.access_description.setToolTip("Explanation of the selected access option.")
        self.command_edit.setToolTip(
            "Command that Start runs. Add a launcher in front (for example uv run)\n"
            "or extra options at the end. The program name, config file, --host\n"
            "and --debug follow the settings above."
        )
        self.command_reset_btn.setToolTip(
            "Discard your edits and restore the default command."
        )
        self.command_hint.setToolTip("The settings above can't change this command.")
        self.toggle_btn.setToolTip("Start or stop the FlowChem server.")
        self.open_btn.setToolTip("Open the server API documentation in your browser.")
        self._update_access_description()

        command_row = QHBoxLayout()
        command_row.addWidget(self.command_edit)
        command_row.addWidget(self.command_reset_btn)
        self.command_label = QLabel("Command:")
        self.command_box = QWidget()
        command_box = QVBoxLayout(self.command_box)
        command_box.setContentsMargins(0, 0, 0, 0)
        command_box.addLayout(command_row)
        command_box.addWidget(self.command_hint)

        form = QFormLayout()
        form.addRow("Server address:", self.address_edit)
        form.addRow("", self.debug_chk)
        form.addRow("", self.sim_chk)
        form.addRow("Server access:", self.access_combo)
        form.addRow("", self.access_description)
        form.addRow(self.command_label, self.command_box)

        # The installed app always runs its bundled FlowChem, so its command is
        # neither shown nor editable. The hidden field still holds it for Start
        # and the Discover tab.
        self._fixed_command = bundled_python() is not None
        self.command_label.setVisible(not self._fixed_command)
        self.command_box.setVisible(not self._fixed_command)

        btn_row = QHBoxLayout()
        btn_row.addWidget(self.toggle_btn)
        btn_row.addWidget(self.open_btn)
        btn_row.addStretch()

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(btn_row)
        layout.addStretch()

        # pip and development installs share these settings, so a command saved
        # there (such as uv run …) must not replace the installed app's own.
        saved_command = (
            "" if self._fixed_command else self._settings.value(_COMMAND_KEY, "")
        )
        self.command_edit.setText(saved_command or default_command(self._options()))
        self._sync_command()

        self.toggle_btn.clicked.connect(self._toggle)
        self.address_edit.textChanged.connect(self._update_open_btn)
        self.access_combo.currentIndexChanged.connect(self._on_access_changed)
        self.debug_chk.toggled.connect(self._sync_command)
        self.sim_chk.toggled.connect(self._sync_command)
        config_tab.config_path_changed.connect(self._sync_command)
        if not self._fixed_command:
            self.command_edit.textEdited.connect(self._save_command)
        self.command_edit.editingFinished.connect(self._sync_command)
        self.command_reset_btn.clicked.connect(self._reset_command)
        server_manager.started.connect(self._on_started)
        server_manager.stopped.connect(self._on_stopped)

    def _toggle(self):
        if self._mgr.is_running():
            self._mgr.stop()
            return
        if not self._cfg.get_config_path():
            QMessageBox.warning(
                self,
                "No config file",
                "Please select a config file in the Config editor tab before starting the server.",
            )
            return
        self._sync_command()
        command = split_command(self.command_edit.text())
        if not command:
            QMessageBox.warning(
                self,
                "No command",
                "Enter the command that starts the FlowChem server, or click Reset.",
            )
            return
        self._mgr.start(command)

    def _options(self) -> ServerOptions:
        return ServerOptions(
            config_path=self._cfg.get_config_path(),
            sim=self.sim_chk.isChecked(),
            debug=self.debug_chk.isChecked(),
            host=self._selected_host(),
        )

    def _sync_command(self):
        """Apply the settings above to the command, keeping the user's edits."""
        command = apply_server_options(self.command_edit.text(), self._options())
        self.command_hint.setVisible(command is None)
        if command is not None and command != self.command_edit.text():
            self.command_edit.setText(command)

    def _save_command(self, text: str):
        self._settings.setValue(_COMMAND_KEY, text)

    def _reset_command(self):
        self._settings.remove(_COMMAND_KEY)
        self.command_edit.setText(default_command(self._options()))
        self._sync_command()

    def _selected_host(self) -> str:
        return _ACCESS_OPTIONS[self.access_combo.currentIndex()][1]

    def _is_local_network_access(self) -> bool:
        return self.access_combo.currentIndex() == _LOCAL_NETWORK_INDEX

    def _resolved_docs_url(self) -> str:
        base = self.address_edit.text().rstrip("/")
        try:
            parsed = urlparse(base)
            if self._is_local_network_access() and parsed.hostname in (
                "localhost",
                "127.0.0.1",
                "::1",
            ):
                ip = socket.gethostbyname(socket.gethostname())
                base = base.replace(parsed.hostname, ip, 1)
        except OSError:
            pass
        return base + "/docs"

    def _docs_label(self) -> str:
        url = self._resolved_docs_url()
        display = url.replace("http://", "").replace("https://", "")
        return f"Open API browser — {display}"

    def _update_open_btn(self):
        self.open_btn.setUrl(QUrl(self._resolved_docs_url()))
        self.open_btn.setText(self._docs_label())

    def _on_access_changed(self):
        self._update_access_description()
        self._update_open_btn()
        self._sync_command()

    def _update_access_description(self):
        self.access_description.setText(
            _ACCESS_DESCRIPTIONS[self.access_combo.currentIndex()]
        )

    def _on_started(self):
        self.toggle_btn.setText("Stop")
        self.toggle_btn.setToolTip("Stop the running FlowChem server.")
        self.address_edit.setEnabled(False)
        self.debug_chk.setEnabled(False)
        self.sim_chk.setEnabled(False)
        self.access_combo.setEnabled(False)
        self.command_edit.setEnabled(False)
        self.command_reset_btn.setEnabled(False)

    def _on_stopped(self, _exit_code):
        self.toggle_btn.setText("Start")
        self.toggle_btn.setToolTip("Start the FlowChem server.")
        self.address_edit.setEnabled(True)
        self.debug_chk.setEnabled(True)
        self.sim_chk.setEnabled(True)
        self.access_combo.setEnabled(True)
        self.command_edit.setEnabled(True)
        self.command_reset_btn.setEnabled(True)
