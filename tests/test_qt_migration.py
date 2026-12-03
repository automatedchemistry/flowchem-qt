from pathlib import Path
import re
import tomllib


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_project() -> dict:
    pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    return tomllib.loads(pyproject)["project"]


def requirement_names(requirements: list[str]) -> set[str]:
    """The normalized package names in PEP 508 requirements, without versions."""
    names = set()
    for requirement in requirements:
        name = re.match(r"[A-Za-z0-9._-]+", requirement).group(0)
        names.add(re.sub(r"[-_.]+", "-", name).lower())
    return names


def test_runtime_sources_do_not_import_pyside6():
    source_paths = [
        PROJECT_ROOT / "main.py",
        PROJECT_ROOT / "scripts" / "generate_icon.py",
        *sorted((PROJECT_ROOT / "app").rglob("*.py")),
    ]

    offenders = [
        str(path.relative_to(PROJECT_ROOT))
        for path in source_paths
        if "PySide6" in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_runtime_sources_do_not_use_qt6_scoped_enums():
    source_paths = [
        PROJECT_ROOT / "main.py",
        PROJECT_ROOT / "scripts" / "generate_icon.py",
        *sorted((PROJECT_ROOT / "app").rglob("*.py")),
    ]
    qt6_only_patterns = [
        "ActivationReason.",
        "Format.",
        "OpenModeFlag.",
        "ProcessError.",
        "ProcessState.",
        "StandardButton.",
    ]

    offenders = [
        f"{path.relative_to(PROJECT_ROOT)}: {pattern}"
        for path in source_paths
        for pattern in qt6_only_patterns
        if pattern in path.read_text(encoding="utf-8")
    ]

    assert offenders == []


def test_pyproject_uses_pyqt5_dependencies():
    names = requirement_names(load_project()["dependencies"])

    assert {"pyqt5", "pyqt-fluent-widgets"} <= names
    assert not any(name.startswith(("pyside6", "pyqt6")) for name in names)
