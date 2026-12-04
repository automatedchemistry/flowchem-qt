"""Running from the Windows installer's private Python.

The installer (built by ``scripts/build_installer.py``) ships a python.org
embeddable Python in ``<install folder>\\python``, with flowchem-qt, FlowChem
and their dependencies in its site-packages. That one Python runs the GUI
(``pythonw.exe -m main``) and FlowChem (``python.exe -m flowchem``).
"""

import os
import sys
from pathlib import Path

# Written next to the bundled python.exe by scripts/build_installer.py.
MARKER = "flowchem-qt-bundle.txt"

# Flags for every run of the bundled Python. Its ._pth file isolates it from
# the environment but not from the user's site-packages (%APPDATA%\Python),
# which would otherwise shadow the bundled packages; -I turns that off too.
PYTHON_FLAGS = ("-I",)


def bundled_python() -> Path | None:
    """The installed app's python.exe, or None when not running from the installer."""
    prefix = Path(sys.prefix)
    if not (prefix / MARKER).is_file():
        return None
    return prefix / "python.exe"


def leave_install_folder() -> None:
    """Work from the home folder in the installed app.

    Started from the Start menu, the app's working folder is not writable
    (System32, or the install folder under Program Files), and FlowChem writes
    files there when given relative paths, such as ``--log server.log``.
    """
    if bundled_python() is not None:
        os.chdir(Path.home())
