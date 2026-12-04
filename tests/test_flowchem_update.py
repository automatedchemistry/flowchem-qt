import importlib.util
import tomllib
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = PROJECT_ROOT / "scripts" / "flowchem_update.py"

PYPROJECT = """[project]
name = "flowchem-qt"
# Always the same as the FlowChem version pinned below.
version = "1.2.0"
dependencies = [
    "flowchem==1.2.0",
    "PyQt5 ~= 5.15.11",
]
"""


def load_script():
    spec = importlib.util.spec_from_file_location("flowchem_update", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


flowchem_update = load_script()


def files(*, yanked=False):
    return [{"filename": "flowchem-x-py3-none-any.whl", "yanked": yanked}]


def test_latest_flowchem_skips_pre_releases_yanked_and_empty_releases():
    pypi = {
        "releases": {
            "1.1.0.post3": files(),
            "1.2.0": files(),
            "1.3.0rc1": files(),
            "1.2.1": files(yanked=True),
            "1.4.0": [],
            "not-a-version": files(),
        }
    }

    assert flowchem_update.latest_flowchem(pypi) == "1.2.0"


def test_latest_flowchem_compares_versions_not_text():
    pypi = {"releases": {"1.9.0": files(), "1.10.0": files()}}

    assert flowchem_update.latest_flowchem(pypi) == "1.10.0"


def test_pinned_flowchem_reads_the_exact_pin():
    assert flowchem_update.pinned_flowchem(PYPROJECT) == "1.2.0"


def test_pinned_flowchem_needs_an_exact_pin():
    with pytest.raises(SystemExit):
        flowchem_update.pinned_flowchem(PYPROJECT.replace("==1.2.0", ">=1.2"))


def test_with_version_moves_both_versions_and_keeps_the_rest():
    text = flowchem_update.with_version(PYPROJECT, "1.3.0")

    assert text == PYPROJECT.replace("1.2.0", "1.3.0")


def test_with_version_works_on_the_real_pyproject():
    pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")

    text = flowchem_update.with_version(pyproject, "9.9.9")

    assert tomllib.loads(text)["project"]["version"] == "9.9.9"
    assert flowchem_update.pinned_flowchem(text) == "9.9.9"
