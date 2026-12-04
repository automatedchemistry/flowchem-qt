import hashlib
import io
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt5.QtWidgets import QApplication

from app import updates
from app.updates import (
    Update,
    UpdateChecker,
    UpdateError,
    download_installer,
    find_update,
    installer_command,
    tooltip,
)

INSTALLER = b"FlowChem Manager setup " * 4096
SHA256 = hashlib.sha256(INSTALLER).hexdigest()
NOTES = (
    "## What's Changed\n"
    "* Update FlowChem to 1.3.0 by @github-actions in #12\n\n"
    "**Full Changelog**: https://github.com/automatedchemistry/flowchem-qt/compare"
)

_APP = None


def get_app():
    global _APP
    _APP = QApplication.instance() or QApplication(["test", "-platform", "offscreen"])
    return _APP


def release(tag="v1.3.0", body=NOTES, **asset_changes):
    version = tag.removeprefix("v")
    asset = {
        "name": f"FlowChem-Manager-{version}-setup.exe",
        "browser_download_url": (
            "https://github.com/automatedchemistry/flowchem-qt/releases/download/"
            f"{tag}/FlowChem-Manager-{version}-setup.exe"
        ),
        "digest": f"sha256:{SHA256}",
    }
    asset.update(asset_changes)
    return {
        "tag_name": tag,
        "draft": False,
        "prerelease": False,
        "body": body,
        "html_url": f"https://github.com/automatedchemistry/flowchem-qt/releases/tag/{tag}",
        "assets": [asset],
    }


class FakeResponse(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}


def serving(data):
    """An urlopen stand-in that answers every request with ``data``."""

    def open_url(request, timeout):
        open_url.requests.append(request)
        return FakeResponse(data)

    open_url.requests = []
    return open_url


def test_newer_release_with_an_installer_is_an_update():
    assert find_update(release(), "1.2.0") == Update(
        version="1.3.0",
        notes=NOTES,
        page_url="https://github.com/automatedchemistry/flowchem-qt/releases/tag/v1.3.0",
        installer_url=(
            "https://github.com/automatedchemistry/flowchem-qt/releases/download/"
            "v1.3.0/FlowChem-Manager-1.3.0-setup.exe"
        ),
        sha256=SHA256,
    )


@pytest.mark.parametrize("current", ["1.3.0", "1.4.0", "1.10.0"])
def test_same_or_older_release_is_no_update(current):
    assert find_update(release(), current) is None


@pytest.mark.parametrize("field", ["draft", "prerelease"])
def test_unpublished_release_is_no_update(field):
    assert find_update({**release(), field: True}, "1.2.0") is None


@pytest.mark.parametrize(
    "asset_changes",
    [
        {"name": "flowchem_qt-1.3.0-py3-none-any.whl"},
        {"digest": None},
        {"digest": "md5:0123"},
        {"browser_download_url": "http://example.com/setup.exe"},
    ],
)
def test_release_without_a_checkable_installer_is_no_update(asset_changes):
    assert find_update(release(**asset_changes), "1.2.0") is None


def test_tag_that_is_not_a_version_is_no_update():
    assert find_update(release(tag="nightly"), "1.2.0") is None


def test_fetch_latest_release_asks_github():
    open_url = serving(json.dumps(release()).encode())

    assert updates.fetch_latest_release(open_url) == release()
    assert open_url.requests[0].full_url == updates.RELEASES_URL


def test_download_checks_the_installer_and_reports_progress(tmp_path):
    progress = []

    installer = download_installer(
        find_update(release(), "1.2.0"),
        tmp_path / "update",
        progress.append,
        open_url=serving(INSTALLER),
    )

    assert installer == tmp_path / "update" / "FlowChem-Manager-1.3.0-setup.exe"
    assert installer.read_bytes() == INSTALLER
    assert progress[-1] == 100


def test_download_replaces_earlier_downloads(tmp_path):
    folder = tmp_path / "update"
    folder.mkdir()
    (folder / "FlowChem-Manager-1.2.5-setup.exe").write_bytes(b"old")

    installer = download_installer(
        find_update(release(), "1.2.0"), folder, open_url=serving(INSTALLER)
    )

    assert list(folder.iterdir()) == [installer]


def test_damaged_download_is_refused_and_removed(tmp_path):
    folder = tmp_path / "update"

    with pytest.raises(UpdateError, match="doesn't match"):
        download_installer(
            find_update(release(), "1.2.0"), folder, open_url=serving(b"tampered")
        )

    assert list(folder.iterdir()) == []


def test_failed_download_is_an_update_error(tmp_path):
    def offline(request, timeout):
        raise OSError("no network")

    with pytest.raises(UpdateError, match="no network"):
        download_installer(
            find_update(release(), "1.2.0"), tmp_path / "update", open_url=offline
        )


def test_installer_runs_silently_and_starts_the_new_version():
    assert installer_command(Path(r"C:\Temp\setup.exe")) == [
        r"C:\Temp\setup.exe",
        "/SILENT",
        "/NORESTART",
        "/RELAUNCH=1",
    ]


def test_tooltip_shows_the_versions_and_the_release_notes():
    text = tooltip(find_update(release(), "1.2.0"), "1.2.0")

    assert "FlowChem Manager and FlowChem 1.3.0</b> are available" in text
    assert "(you have 1.2.0)" in text
    assert "What&#x27;s Changed" in text
    assert "• Update FlowChem to 1.3.0 by @github-actions in #12" in text
    assert "Full Changelog" not in text
    assert "Click to install the update" in text


def test_tooltip_escapes_and_shortens_the_release_notes():
    body = "* Handle <b>bold</b> names\n" + "\n".join(
        f"* change {n}" for n in range(30)
    )

    text = tooltip(find_update(release(body=body), "1.2.0"), "1.2.0")

    assert "Handle &lt;b&gt;bold&lt;/b&gt; names" in text
    assert "change 10" in text
    assert "change 11" not in text  # 12 lines of notes at most


def test_checker_reports_an_update():
    get_app()
    checker = UpdateChecker("1.2.0", fetch=release)
    found = []
    checker.update_found.connect(found.append)

    checker._check()

    assert [update.version for update in found] == ["1.3.0"]


def test_checker_stays_quiet_when_github_cant_be_reached():
    get_app()

    def offline():
        raise OSError("no network")

    checker = UpdateChecker("1.2.0", fetch=offline)
    found = []
    checker.update_found.connect(found.append)

    checker._check()

    assert found == []


def test_checker_reports_downloads_and_their_failures(tmp_path):
    get_app()
    update = find_update(release(), "1.2.0")
    results = []

    def download(update, report_progress):
        report_progress(100)
        return tmp_path / "setup.exe"

    def broken_download(update, report_progress):
        raise UpdateError("damaged")

    checker = UpdateChecker("1.2.0", download=download)
    checker.progress.connect(lambda percent: results.append(("progress", percent)))
    checker.downloaded.connect(lambda path: results.append(("downloaded", path)))
    checker._fetch_installer(update)
    failing = UpdateChecker("1.2.0", download=broken_download)
    failing.failed.connect(lambda message: results.append(("failed", message)))
    failing._fetch_installer(update)

    assert results == [
        ("progress", 100),
        ("downloaded", tmp_path / "setup.exe"),
        ("failed", "damaged"),
    ]
