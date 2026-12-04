import re
import tomllib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_flowchem_qt_ships_the_flowchem_of_the_same_version():
    pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    project = tomllib.loads(pyproject)["project"]
    flowchem = [
        requirement
        for requirement in project["dependencies"]
        if re.match(r"flowchem\s*[=<>~!]", requirement)
    ]

    assert flowchem == [f"flowchem=={project['version']}"]
