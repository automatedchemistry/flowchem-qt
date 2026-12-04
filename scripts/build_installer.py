"""Build the FlowChem Manager Windows installer.

    python scripts/build_installer.py
    python scripts/build_installer.py --check "C:\\Program Files\\FlowChem Manager"

The installer ships a private Python, the way FreeCAD does: the python.org
embeddable package, with flowchem-qt and the versions pinned in uv.lock in its
site-packages. Users don't need Python or FlowChem installed.

The build:

1. downloads the embeddable Python and checks its SHA-256,
2. installs the locked dependencies and the flowchem-qt wheel into it,
3. precompiles it and checks that the app and FlowChem run with it,
4. compiles installer/flowchem-manager.iss with Inno Setup 6 into
   dist/FlowChem-Manager-<version>-setup.exe.

It needs Windows and uv, plus Inno Setup 6 for step 4
(``winget install JRSoftware.InnoSetup``). Without Inno Setup it stops after
step 3; build/installer/stage then holds what the installer would install.

``--check FOLDER`` only runs the checks of step 3 against an installed copy,
and also starts the GUI. CI runs it after installing silently.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
import tomllib
import urllib.request
import zipfile
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BUILD_DIR = PROJECT_ROOT / "build" / "installer"
STAGE_DIR = BUILD_DIR / "stage"
DIST_DIR = PROJECT_ROOT / "dist"
ISS_FILE = PROJECT_ROOT / "installer" / "flowchem-manager.iss"

# The python.org embeddable package that the installer ships. The SHA-256 is the
# one listed on https://www.python.org/downloads/release/python-31410/.
PYTHON_VERSION = "3.14.10"
PYTHON_SHA256 = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"
PYTHON_MINOR = ".".join(PYTHON_VERSION.split(".")[:2])
PYTHON_URL = (
    f"https://www.python.org/ftp/python/{PYTHON_VERSION}/"
    f"python-{PYTHON_VERSION}-embed-amd64.zip"
)
# Wheels are picked for the embeddable Python's platform, whatever runs the build.
PYTHON_PLATFORM = "x86_64-pc-windows-msvc"
# Locked packages published only as source (all pure Python). Everything else
# must come as a wheel, so the build never compiles anything.
SOURCE_ONLY = ("aioserial",)

# Must match app.bundle.MARKER and app.bundle.PYTHON_FLAGS. -I keeps the user's
# site-packages, which the ._pth file leaves on, from shadowing the bundle's.
BUNDLE_MARKER = "flowchem-qt-bundle.txt"
PYTHON_FLAGS = ("-I",)

IMPORT_CHECK = (
    "import site\n"
    "assert not site.ENABLE_USER_SITE, 'the user site-packages are on'\n"
    "import main, app.main_window, flowchem, PyQt5.QtWidgets, qfluentwidgets\n"
    "from app.bundle import bundled_python\n"
    "assert bundled_python() is not None, 'the bundle marker is missing'\n"
)
MODULE_CHECKS = ("flowchem", "flowchem.sim", "flowchem.utils.device_finder")
GUI_CHECK_SECONDS = 20

# Windows paths can have at most 259 characters (MAX_PATH). The installer
# refuses install folders longer than MAX_APP_DIR_LENGTH, so every file must
# still fit after the longest folder allowed.
MAX_PATH = 259
MAX_APP_DIR_LENGTH = 120


class BuildError(Exception):
    pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the FlowChem Manager Windows installer."
    )
    parser.add_argument(
        "--check",
        metavar="FOLDER",
        type=Path,
        help="only check the FlowChem Manager installed in FOLDER, GUI included",
    )
    args = parser.parse_args(argv)
    try:
        if sys.platform != "win32":
            raise BuildError("The Windows installer can only be built on Windows.")
        if args.check:
            check(args.check / "python", gui=True)
            print(f"FlowChem Manager in {args.check} works.")
        else:
            build()
    except (BuildError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def build() -> None:
    version = project_version()
    uv = shutil.which("uv")
    if uv is None:
        raise BuildError(
            "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"
        )
    print(f"Building FlowChem Manager {version} with Python {PYTHON_VERSION}")

    if STAGE_DIR.exists():
        shutil.rmtree(STAGE_DIR)
    python_dir = STAGE_DIR / "python"
    site_packages = python_dir / "Lib" / "site-packages"
    with zipfile.ZipFile(download_python()) as archive:
        archive.extractall(python_dir)
    pth = python_dir / f"python{PYTHON_MINOR.replace('.', '')}._pth"
    pth.write_text(enable_site(pth.read_text(encoding="utf-8")), encoding="utf-8")
    site_packages.mkdir(parents=True)

    install_packages(uv, site_packages)
    (python_dir / BUNDLE_MARKER).write_text(
        f"FlowChem Manager {version}\n", encoding="utf-8"
    )
    icon = PROJECT_ROOT / "resources" / "icons" / "flowchem_app_icon.ico"
    shutil.copy2(icon, STAGE_DIR)
    shutil.copy2(PROJECT_ROOT / "LICENSE", STAGE_DIR / "LICENSE.txt")
    notices = third_party_notices(site_packages)
    (STAGE_DIR / "THIRD-PARTY-NOTICES.txt").write_text(notices, encoding="utf-8")

    # Program Files is read-only, so Python can't cache bytecode at runtime.
    python = str(python_dir / "python.exe")
    run(
        [python, *PYTHON_FLAGS, "-m", "compileall", "-q", "-j", "0"]
        + ["--invalidation-mode", "unchecked-hash", str(site_packages)]
    )
    check(python_dir, gui=False)
    check_path_lengths(
        str(path.relative_to(STAGE_DIR))
        for path in STAGE_DIR.rglob("*")
        if path.is_file()
    )

    iscc = find_iscc()
    if iscc is None:
        print(
            f"Staged in {STAGE_DIR}. To build the installer, install Inno Setup 6"
            " (winget install JRSoftware.InnoSetup) and run this again."
        )
        return
    run(
        [
            str(iscc),
            f"/DAppVersion={version}",
            f"/DFileVersion={file_version(version)}",
            f"/DMaxAppDirLength={MAX_APP_DIR_LENGTH}",
            f"/DStageDir={STAGE_DIR}",
            f"/DOutputDir={DIST_DIR}",
            str(ISS_FILE),
        ]
    )
    print(f"Built {DIST_DIR / f'FlowChem-Manager-{version}-setup.exe'}")


def project_version() -> str:
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as file:
        return str(tomllib.load(file)["project"]["version"])


def download_python() -> Path:
    """The embeddable Python zip, downloaded once and checked against its hash."""
    path = BUILD_DIR / "downloads" / PYTHON_URL.rsplit("/", 1)[1]
    if path.is_file() and sha256(path) == PYTHON_SHA256:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {PYTHON_URL}", flush=True)
    partial = path.with_name(path.name + ".part")
    with urllib.request.urlopen(PYTHON_URL, timeout=60) as response:
        with partial.open("wb") as file:
            shutil.copyfileobj(response, file)
    digest = sha256(partial)
    if digest != PYTHON_SHA256:
        partial.unlink()
        raise BuildError(f"{PYTHON_URL} has SHA-256 {digest}, expected {PYTHON_SHA256}")
    partial.replace(path)
    return path


def sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def enable_site(pth: str) -> str:
    """A ._pth file's text with ``import site`` turned on.

    The embeddable Python ignores its site-packages until then.
    """
    lines = [
        "import site" if line.strip() == "#import site" else line
        for line in pth.splitlines()
    ]
    if "import site" not in lines:
        lines.append("import site")
    return "\n".join(lines) + "\n"


def install_packages(uv: str, site_packages: Path) -> None:
    """Install the versions pinned in uv.lock, then flowchem-qt itself."""
    requirements = BUILD_DIR / "requirements.txt"
    run(
        [uv, "export", "--frozen", "--no-dev", "--no-emit-project"]
        + ["--format", "requirements-txt", "--output-file", str(requirements)],
        cwd=PROJECT_ROOT,
    )
    wheel_dir = BUILD_DIR / "wheel"
    shutil.rmtree(wheel_dir, ignore_errors=True)
    run([uv, "build", "--wheel", "--out-dir", str(wheel_dir)], cwd=PROJECT_ROOT)
    wheels = list(wheel_dir.glob("flowchem_qt-*.whl"))
    if len(wheels) != 1:
        raise BuildError(f"Expected one flowchem-qt wheel in {wheel_dir}: {wheels}")

    install = [
        uv,
        "pip",
        "install",
        "--python",
        build_python(uv),
        "--python-platform",
        PYTHON_PLATFORM,
        "--target",
        str(site_packages),
        "--no-deps",
        "--only-binary",
        ":all:",
    ]
    for package in SOURCE_ONLY:
        install += ["--no-binary", package]
    run([*install, "--require-hashes", "--requirement", str(requirements)])
    run([*install, str(wheels[0])])
    # Entry-point launchers hard-code the build machine's paths. The installed
    # app runs everything with python -m instead.
    for launchers in ("bin", "Scripts"):
        shutil.rmtree(site_packages / launchers, ignore_errors=True)


def build_python(uv: str) -> str:
    """A regular CPython with the embeddable Python's minor version.

    uv reads markers with it and builds the source-only packages, which the
    embeddable Python can't do. It is never a virtual environment, so a
    development .venv is left alone.
    """
    find = [uv, "python", "find", "--system", "--no-project", PYTHON_MINOR]
    found = subprocess.run(find, capture_output=True, text=True, check=False)
    if found.returncode != 0:
        run([uv, "python", "install", PYTHON_MINOR])
        found = subprocess.run(find, capture_output=True, text=True, check=True)
    return found.stdout.strip()


def third_party_notices(site_packages: Path) -> str:
    """What the installer redistributes, and under which licenses."""
    lines = [
        "FlowChem Manager includes Python and the packages listed below.",
        "",
        "Python's license is in python\\LICENSE.txt. Each package's license text",
        "is in its .dist-info folder in python\\Lib\\site-packages.",
        "",
    ]
    distributions = importlib.metadata.distributions(path=[str(site_packages)])
    for dist in sorted(distributions, key=lambda d: d.metadata["Name"].lower()):
        metadata = dist.metadata
        lines.append(
            f"{metadata['Name']} {metadata['Version']}: {license_of(metadata)}"
        )
    return "\n".join(lines) + "\n"


def license_of(metadata: Any) -> str:
    """A short license description from a package's core metadata."""
    expression = (metadata.get_all("License-Expression") or [""])[0]
    if expression:
        return str(expression)
    classifiers = [
        classifier.rsplit(" :: ", 1)[-1]
        for classifier in metadata.get_all("Classifier") or []
        if classifier.startswith("License :: ") and classifier.count(" :: ") > 1
    ]
    if classifiers:
        return ", ".join(classifiers)
    text = str((metadata.get_all("License") or [""])[0]).strip()
    if text and "\n" not in text and len(text) <= 80:
        return text
    return "see its license file"


def check(python_dir: Path, *, gui: bool) -> None:
    """Check that the bundled Python runs the app and FlowChem."""
    python = python_dir / "python.exe"
    if not python.is_file():
        raise BuildError(f"{python} not found")
    run([str(python), *PYTHON_FLAGS, "-c", IMPORT_CHECK])
    for module in MODULE_CHECKS:
        command = [str(python), *PYTHON_FLAGS, "-m", module, "--help"]
        run(command, stdout=subprocess.DEVNULL)
    if gui:
        check_gui(python_dir / "pythonw.exe")


def check_gui(pythonw: Path) -> None:
    """Start the GUI and check that it is still running a while later."""
    error_log = Path.home() / ".flowchem-qt" / "error.log"
    logged = error_log.stat().st_size if error_log.is_file() else 0
    command = [str(pythonw), *PYTHON_FLAGS, "-m", "main", "--no-tray"]
    print(f"+ {subprocess.list2cmdline(command)}", flush=True)
    process = subprocess.Popen(command)
    try:
        exit_code = process.wait(timeout=GUI_CHECK_SECONDS)
    except subprocess.TimeoutExpired:
        print(f"The GUI is running after {GUI_CHECK_SECONDS} s.")
        return
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    errors = ""
    if error_log.is_file():
        errors = error_log.read_bytes()[logged:].decode(errors="replace")
    hint = " Is FlowChem Manager already running?" if exit_code == 0 else ""
    raise BuildError(
        f"The GUI exited with code {exit_code} within {GUI_CHECK_SECONDS} s."
        f"{hint}\n{errors}"
    )


def check_path_lengths(relative_paths: Iterable[str]) -> None:
    """Check that the installed files fit in MAX_PATH in any allowed folder."""
    longest = max(relative_paths, key=len)
    if MAX_APP_DIR_LENGTH + 1 + len(longest) > MAX_PATH:
        raise BuildError(
            f"{longest} has {len(longest)} characters: installed in a folder of"
            f" {MAX_APP_DIR_LENGTH}, its path would be longer than Windows allows."
            " Lower MAX_APP_DIR_LENGTH."
        )


def iscc_candidates(environ: Mapping[str, str]) -> list[Path]:
    """Where Inno Setup 6 puts ISCC.exe: installed for all users, then for one."""
    bases = [environ.get("ProgramFiles(x86)"), environ.get("ProgramFiles")]
    local_app_data = environ.get("LOCALAPPDATA")
    if local_app_data:
        bases.append(str(Path(local_app_data) / "Programs"))
    return [Path(base) / "Inno Setup 6" / "ISCC.exe" for base in bases if base]


def find_iscc() -> Path | None:
    on_path = shutil.which("iscc")
    if on_path:
        return Path(on_path)
    return next((path for path in iscc_candidates(os.environ) if path.is_file()), None)


def file_version(version: str) -> str:
    """The numeric start of a version, as Windows file versions need it."""
    match = re.match(r"\d+(\.\d+){0,3}", version)
    if match is None:
        raise BuildError(f"Version {version!r} doesn't start with a number")
    return match.group(0)


def run(command: list[str], **kwargs: Any) -> None:
    print(f"+ {subprocess.list2cmdline(command)}", flush=True)
    subprocess.run(command, check=True, **kwargs)


if __name__ == "__main__":
    raise SystemExit(main())
