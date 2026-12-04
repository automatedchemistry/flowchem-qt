import importlib.util
from email.message import Message
from pathlib import Path

import pytest

from app import bundle

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_installer.py"


def load_build_script():
    spec = importlib.util.spec_from_file_location("build_installer", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_installer = load_build_script()


def test_build_marks_and_runs_the_bundle_the_way_the_app_expects():
    assert build_installer.BUNDLE_MARKER == bundle.MARKER
    assert build_installer.PYTHON_FLAGS == bundle.PYTHON_FLAGS


def test_enable_site_uncomments_import_site():
    # python314._pth as the embeddable package ships it.
    pth = (
        "python314.zip\r\n.\r\n\r\n"
        "# Uncomment to run site.main() automatically\r\n#import site\r\n"
    )

    assert build_installer.enable_site(pth).splitlines() == [
        "python314.zip",
        ".",
        "",
        "# Uncomment to run site.main() automatically",
        "import site",
    ]


@pytest.mark.parametrize("pth", ["python314.zip\n.\n", "python314.zip\nimport site\n"])
def test_enable_site_leaves_exactly_one_import_site(pth):
    lines = build_installer.enable_site(pth).splitlines()

    assert lines.count("import site") == 1
    assert lines[0] == "python314.zip"


def test_iscc_is_looked_for_in_all_users_installs_first():
    environ = {
        "ProgramFiles(x86)": r"C:\Program Files (x86)",
        "ProgramFiles": r"C:\Program Files",
        "LOCALAPPDATA": r"C:\Users\me\AppData\Local",
    }

    assert build_installer.iscc_candidates(environ) == [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Users\me\AppData\Local\Programs\Inno Setup 6\ISCC.exe"),
    ]


def test_iscc_candidates_skip_missing_folders():
    assert build_installer.iscc_candidates({}) == []


@pytest.mark.parametrize(
    ("version", "expected"),
    [("0.0.8", "0.0.8"), ("1.2.0rc1", "1.2.0"), ("2.0.post1", "2.0")],
)
def test_file_version_keeps_the_numeric_start(version, expected):
    assert build_installer.file_version(version) == expected


def metadata(fields: list[tuple[str, str]]) -> Message:
    message = Message()
    for name, value in fields:
        message[name] = value
    return message


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        (
            [
                ("License-Expression", "MIT"),
                ("Classifier", "License :: OSI Approved :: BSD License"),
            ],
            "MIT",
        ),
        (
            [
                ("Classifier", "Programming Language :: Python :: 3"),
                (
                    "Classifier",
                    "License :: OSI Approved :: GNU General Public License v3 (GPLv3)",
                ),
            ],
            "GNU General Public License v3 (GPLv3)",
        ),
        (
            [("Classifier", "License :: OSI Approved"), ("License", "BSD-3-Clause")],
            "BSD-3-Clause",
        ),
        ([("License", "Copyright (c) someone\nAll rights...")], "see its license file"),
        ([], "see its license file"),
    ],
)
def test_license_of_prefers_the_most_precise_field(fields, expected):
    assert build_installer.license_of(metadata(fields)) == expected


def test_installed_paths_fit_in_the_longest_allowed_install_folder():
    room = build_installer.MAX_PATH - build_installer.MAX_APP_DIR_LENGTH - 1

    build_installer.check_path_lengths(["python/python.exe", "x" * room])


def test_installed_paths_too_long_for_windows_fail_the_build():
    room = build_installer.MAX_PATH - build_installer.MAX_APP_DIR_LENGTH - 1

    with pytest.raises(build_installer.BuildError, match="Lower MAX_APP_DIR_LENGTH"):
        build_installer.check_path_lengths(["python/python.exe", "x" * (room + 1)])
