"""Keep flowchem-qt at the same version as FlowChem.

flowchem-qt X.Y.Z ships and pins FlowChem X.Y.Z. When FlowChem publishes a new
version, .github/workflows/flowchem-update.yml uses this script to move
flowchem-qt to it:

    python scripts/flowchem_update.py check          # is there a newer FlowChem?
    python scripts/flowchem_update.py apply 1.3.0    # set both versions to 1.3.0

``check`` prints what it found and, in GitHub Actions, writes to $GITHUB_OUTPUT:
``version`` (the latest FlowChem on PyPI), ``branch`` (flowchem-update/<version>)
and ``needed`` (true when that version is newer than the pinned one and its
branch doesn't exist on origin yet). Needs ``packaging``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import tomllib
import urllib.request
from pathlib import Path
from typing import Any

from packaging.version import InvalidVersion, Version

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = PROJECT_ROOT / "pyproject.toml"
PYPI_URL = "https://pypi.org/pypi/flowchem/json"
BRANCH = "flowchem-update/{version}"

_VERSION_LINE = re.compile(r'^version = "[^"]*"$', re.MULTILINE)
_FLOWCHEM_PIN = re.compile(r'"flowchem==[^"]*"')


def latest_flowchem(pypi: dict[str, Any]) -> str:
    """The newest FlowChem on PyPI, skipping pre-releases and yanked releases."""
    candidates = []
    for text, files in pypi["releases"].items():
        try:
            version = Version(text)
        except InvalidVersion:
            continue
        if version.is_prerelease or not files:
            continue
        if all(file.get("yanked") for file in files):
            continue
        candidates.append((version, text))
    return max(candidates)[1]


def pinned_flowchem(pyproject: str) -> str:
    """The FlowChem version that pyproject.toml pins with ``==``."""
    for requirement in tomllib.loads(pyproject)["project"]["dependencies"]:
        match = re.fullmatch(r"flowchem\s*==\s*(\S+)", requirement.strip())
        if match:
            return match.group(1)
    raise SystemExit("pyproject.toml doesn't pin flowchem with ==")


def with_version(pyproject: str, version: str) -> str:
    """pyproject.toml with flowchem-qt's version and the FlowChem pin both set."""
    text, versions = _VERSION_LINE.subn(f'version = "{version}"', pyproject, count=1)
    text, pins = _FLOWCHEM_PIN.subn(f'"flowchem=={version}"', text)
    if versions != 1 or pins != 1:
        raise SystemExit(
            "pyproject.toml should have one version line and one flowchem== pin"
        )
    return text


def branch_exists(branch: str) -> bool:
    command = ["git", "ls-remote", "--exit-code", "--heads", "origin", branch]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode not in (0, 2):  # 2: no such branch
        raise SystemExit(f"git ls-remote failed: {result.stderr.strip()}")
    return result.returncode == 0


def check() -> None:
    with urllib.request.urlopen(PYPI_URL, timeout=30) as response:
        latest = latest_flowchem(json.load(response))
    pinned = pinned_flowchem(PYPROJECT.read_text(encoding="utf-8"))
    branch = BRANCH.format(version=latest)
    needed = False
    if Version(latest) <= Version(pinned):
        print(f"FlowChem {pinned} is the latest on PyPI: nothing to do.")
    elif branch_exists(branch):
        print(f"{branch} already exists. Delete it to try FlowChem {latest} again.")
    else:
        print(f"FlowChem {latest} is out; flowchem-qt pins {pinned}.")
        needed = True

    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as file:
            file.write(f"version={latest}\nbranch={branch}\n")
            file.write(f"needed={str(needed).lower()}\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Keep flowchem-qt at the same version as FlowChem."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="look for a FlowChem newer than the pinned one")
    apply = commands.add_parser(
        "apply", help="set flowchem-qt's version and its FlowChem pin to VERSION"
    )
    apply.add_argument("version")
    args = parser.parse_args(argv)

    if args.command == "check":
        check()
    else:
        text = with_version(PYPROJECT.read_text(encoding="utf-8"), args.version)
        PYPROJECT.write_text(text, encoding="utf-8")
        print(f"flowchem-qt and its FlowChem pin are now {args.version}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
