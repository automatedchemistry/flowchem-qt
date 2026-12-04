"""Updates for the app installed by the Windows installer.

The installed app asks GitHub for the latest FlowChem Manager release. Its
version is also the version of the FlowChem it ships, so one update brings both.
When a newer release has an installer, an icon beside the theme button offers
it. Clicking it downloads the installer, checks its SHA-256 and runs it
silently; the installer replaces this copy and starts the new version (see the
[Run] section of installer/flowchem-manager.iss).

pip and development installs don't check for updates: their owners update them
with pip.
"""

from __future__ import annotations

import hashlib
import html
import importlib.metadata
import json
import shutil
import subprocess  # nosec B404 - only runs the downloaded installer, after checking its SHA-256
import tempfile
import threading
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from loguru import logger
from packaging.version import InvalidVersion, Version
from PyQt5.QtCore import QObject, QTimer, pyqtSignal

RELEASES_URL = (
    "https://api.github.com/repos/automatedchemistry/flowchem-qt/releases/latest"
)
# What publish.yml attaches to each GitHub Release.
INSTALLER_NAME = "FlowChem-Manager-{version}-setup.exe"
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "flowchem-manager-update"
USER_AGENT = "FlowChem-Manager-update-check"

FIRST_CHECK_MS = 5_000
CHECK_INTERVAL_MS = 24 * 60 * 60 * 1000  # the app often runs for days in the tray
NOTES_LINES = 12
_TIMEOUT_SECONDS = 15  # for connecting and for each read, not the whole download
_CHUNK_BYTES = 1024 * 1024

OpenUrl = Callable[..., Any]


class UpdateError(Exception):
    pass


@dataclass(frozen=True)
class Update:
    """A newer FlowChem Manager release that has an installer."""

    version: str
    notes: str
    page_url: str
    installer_url: str
    sha256: str


def current_version() -> str:
    return importlib.metadata.version("flowchem-qt")


def find_update(release: dict[str, Any], current: str) -> Update | None:
    """The update that a GitHub release offers over version ``current``, if any.

    Only a published, newer release whose installer has a SHA-256 digest counts.
    """
    if release.get("draft") or release.get("prerelease"):
        return None
    version = str(release.get("tag_name", "")).removeprefix("v")
    try:
        if Version(version) <= Version(current):
            return None
    except InvalidVersion:
        return None
    name = INSTALLER_NAME.format(version=version)
    for asset in release.get("assets", []):
        url = str(asset.get("browser_download_url", ""))
        digest = str(asset.get("digest") or "")
        if (
            asset.get("name") == name
            and url.startswith("https://")
            and digest.startswith("sha256:")
        ):
            return Update(
                version=version,
                notes=str(release.get("body") or ""),
                page_url=str(release.get("html_url", "")),
                installer_url=url,
                sha256=digest.removeprefix("sha256:").lower(),
            )
    return None


def fetch_latest_release(open_url: OpenUrl = urllib.request.urlopen) -> dict[str, Any]:
    """The latest FlowChem Manager release, as GitHub's API describes it."""
    request = urllib.request.Request(
        RELEASES_URL,
        headers={"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT},
    )
    # RELEASES_URL is a fixed https URL.
    with open_url(request, timeout=_TIMEOUT_SECONDS) as response:  # nosec B310
        release: dict[str, Any] = json.load(response)
    return release


def download_installer(
    update: Update,
    folder: Path = DOWNLOAD_DIR,
    report_progress: Callable[[int], None] | None = None,
    open_url: OpenUrl = urllib.request.urlopen,
) -> Path:
    """Download the update's installer into ``folder`` and check its SHA-256.

    Earlier downloads in ``folder`` are removed first. Raises UpdateError when the
    download fails or the file doesn't match the release's digest.
    """
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    installer = folder / INSTALLER_NAME.format(version=update.version)
    partial = installer.with_name(installer.name + ".part")
    digest = hashlib.sha256()
    request = urllib.request.Request(
        update.installer_url, headers={"User-Agent": USER_AGENT}
    )
    try:
        # find_update only accepts https URLs.
        with open_url(request, timeout=_TIMEOUT_SECONDS) as response:  # nosec B310
            size = int(response.headers.get("Content-Length") or 0)
            done = 0
            with partial.open("wb") as file:
                while chunk := response.read(_CHUNK_BYTES):
                    file.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    if report_progress is not None and size:
                        report_progress(min(100, done * 100 // size))
    except OSError as error:  # urllib's errors are OSErrors too
        partial.unlink(missing_ok=True)
        raise UpdateError(f"Downloading {installer.name} failed: {error}") from error
    if digest.hexdigest() != update.sha256:
        partial.unlink(missing_ok=True)
        raise UpdateError(
            f"The downloaded {installer.name} doesn't match the release's"
            " SHA-256, so it wasn't installed."
        )
    partial.replace(installer)
    return installer


def installer_command(installer: Path) -> list[str]:
    """Run the installer with only its progress window.

    It keeps the install folder and mode ("just me" or "all users") and, with
    /RELAUNCH=1, starts the new version when it's done. Errors still show a
    message, since someone just clicked the update icon.
    """
    return [str(installer), "/SILENT", "/NORESTART", "/RELAUNCH=1"]


def start_installer(installer: Path) -> None:
    # The checked installer with fixed arguments, and no shell.
    command = installer_command(installer)
    subprocess.Popen(command)  # nosec B603


def tooltip(update: Update, current: str) -> str:
    """What the update icon says: the new version and its release notes."""
    version = html.escape(update.version)
    parts = [
        f"<b>FlowChem Manager and FlowChem {version}</b> are available"
        f" (you have {html.escape(current)})."
    ]
    notes = _note_lines(update.notes)
    if notes:
        parts.append("<br>".join(html.escape(line) for line in notes))
    parts.append(
        "Click to install the update. FlowChem Manager closes and starts again"
        " when it's done."
    )
    return "<qt>" + "<br><br>".join(parts) + "</qt>"


def _note_lines(notes: str) -> list[str]:
    """Release notes as plain lines, without Markdown headings or the changelog link."""
    lines = []
    for line in notes.splitlines():
        line = line.strip().lstrip("#").strip()
        if not line or line.startswith("**Full Changelog**"):
            continue
        if line.startswith(("* ", "- ")):
            line = "• " + line[2:]
        lines.append(line)
    return lines[:NOTES_LINES]


class UpdateChecker(QObject):
    """Looks for updates in the background, and downloads one on request."""

    update_found = pyqtSignal(object)  # Update
    progress = pyqtSignal(int)  # percent of the download done
    downloaded = pyqtSignal(object)  # Path of the checked installer
    failed = pyqtSignal(str)  # why the download failed

    def __init__(
        self,
        current: str,
        parent: QObject | None = None,
        *,
        fetch: Callable[[], dict[str, Any]] = fetch_latest_release,
        download: Callable[..., Path] = download_installer,
    ):
        super().__init__(parent)
        self.current = current
        self._fetch = fetch
        self._download = download
        self._timer = QTimer(self)
        self._timer.setInterval(CHECK_INTERVAL_MS)
        self._timer.timeout.connect(self.check)

    def start(self) -> None:
        """Check shortly after startup, then once a day."""
        QTimer.singleShot(FIRST_CHECK_MS, self.check)
        self._timer.start()

    def check(self) -> None:
        threading.Thread(target=self._check, daemon=True).start()

    def download(self, update: Update) -> None:
        threading.Thread(
            target=self._fetch_installer, args=(update,), daemon=True
        ).start()

    def _check(self) -> None:
        try:
            update = find_update(self._fetch(), self.current)
        except Exception as error:  # offline, rate-limited, …: try again tomorrow
            logger.info(f"Update check failed: {error}")
            return
        if update is not None:
            logger.info(f"Update available: FlowChem Manager {update.version}")
            self.update_found.emit(update)

    def _fetch_installer(self, update: Update) -> None:
        try:
            installer = self._download(update, report_progress=self.progress.emit)
        except Exception as error:
            logger.error(f"Update download failed: {error}")
            self.failed.emit(str(error))
            return
        self.downloaded.emit(installer)
