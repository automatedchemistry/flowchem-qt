from pathlib import Path

import pytest

from app.server_command import (
    ServerOptions,
    apply_server_options,
    autodiscover_command,
    default_command,
    default_launcher,
    join_command,
    split_command,
)

BUNDLED_PYTHON = Path(r"C:\Program Files\FlowChem Manager\python\python.exe")


def fake_which(*found):
    return lambda name: f"/usr/bin/{name}" if name in found else None


@pytest.fixture(autouse=True)
def not_installed_app(monkeypatch):
    """Run as a pip or development install unless a test says otherwise."""
    monkeypatch.setattr("app.server_command.bundled_python", lambda: None)


@pytest.fixture
def installed_app(monkeypatch):
    """Run as the app from the Windows installer, with flowchem and uv on PATH."""
    monkeypatch.setattr("app.server_command.bundled_python", lambda: BUNDLED_PYTHON)
    monkeypatch.setattr("app.server_command.shutil.which", fake_which("flowchem", "uv"))


def test_split_keeps_windows_paths_and_quoted_spaces():
    command = r'uv run flowchem "D:\My Files\config.toml" --host 127.0.0.1'

    assert split_command(command) == [
        "uv",
        "run",
        "flowchem",
        r"D:\My Files\config.toml",
        "--host",
        "127.0.0.1",
    ]


def test_split_reads_literal_quotes_and_empty_arguments():
    assert split_command('say """hi""" "" ok') == ["say", '"hi"', "", "ok"]


@pytest.mark.parametrize(
    "args",
    [
        ["flowchem", r"C:\Program Files\lab\config.toml", "--host", "0.0.0.0"],
        ["say", 'a "quoted" word', "", '"', 'end"'],
    ],
)
def test_join_round_trips_through_split(args):
    assert split_command(join_command(args)) == args


def test_join_quotes_only_arguments_that_need_it():
    args = ["flowchem", r"D:\My Files\config.toml", "--host", "127.0.0.1"]

    assert join_command(args) == r'flowchem "D:\My Files\config.toml" --host 127.0.0.1'


def test_sim_switches_program_and_keeps_launcher():
    command = "uv run flowchem config.toml --host 127.0.0.1"

    sim = apply_server_options(command, ServerOptions("config.toml", sim=True))

    assert sim == "uv run flowchem-sim config.toml --host 127.0.0.1"
    assert apply_server_options(sim, ServerOptions("config.toml")) == command


def test_debug_flag_is_added_and_removed():
    command = "flowchem config.toml --host 127.0.0.1"

    debug = apply_server_options(command, ServerOptions("config.toml", debug=True))

    assert debug == "flowchem config.toml --host 127.0.0.1 --debug"
    assert apply_server_options(debug, ServerOptions("config.toml")) == command


@pytest.mark.parametrize(
    "command",
    [
        "flowchem old.toml --host 0.0.0.0 --debug",
        "flowchem old.toml --host=0.0.0.0 -d",
        "flowchem -h 0.0.0.0 old.toml",
        "flowchem old.toml -h0.0.0.0",
    ],
)
def test_config_host_and_debug_follow_the_settings(command):
    options = ServerOptions("new.toml", host="127.0.0.1")

    assert apply_server_options(command, options) == (
        "flowchem new.toml --host 127.0.0.1"
    )


def test_other_options_are_kept():
    command = "flowchem --log server.log old.toml --host 127.0.0.1 --version"

    assert apply_server_options(command, ServerOptions("new.toml", sim=True)) == (
        "flowchem-sim new.toml --host 127.0.0.1 --log server.log --version"
    )


def test_config_path_with_spaces_is_quoted():
    options = ServerOptions(r"D:\My Files\lab.toml", host="0.0.0.0")

    assert apply_server_options("uv run flowchem", options) == (
        r'uv run flowchem "D:\My Files\lab.toml" --host 0.0.0.0'
    )


def test_empty_config_path_is_left_out():
    command = "flowchem old.toml --host 127.0.0.1"

    assert apply_server_options(command, ServerOptions("")) == (
        "flowchem --host 127.0.0.1"
    )


def test_full_path_keeps_its_folder_and_exe_suffix():
    command = r'"C:\Program Files\lab\Scripts\flowchem.exe" config.toml'

    assert apply_server_options(command, ServerOptions("config.toml", sim=True)) == (
        r'"C:\Program Files\lab\Scripts\flowchem-sim.exe" config.toml --host 127.0.0.1'
    )


@pytest.mark.parametrize("launcher", ["python -m", "uv run -m", "uv run --module"])
def test_module_form_switches_to_the_sim_module(launcher):
    command = f"{launcher} flowchem config.toml --host 127.0.0.1"
    options = ServerOptions("config.toml", sim=True)

    sim = apply_server_options(command, options)

    assert sim == f"{launcher} flowchem.sim config.toml --host 127.0.0.1"
    assert apply_server_options(sim, ServerOptions("config.toml")) == command


@pytest.mark.parametrize(
    "launcher",
    [r"uv run --project D:\Projects\flowchem", "conda run -n flowchem"],
)
def test_launcher_mentioning_flowchem_is_not_mistaken_for_the_program(launcher):
    command = f"{launcher} flowchem config.toml --host 127.0.0.1"

    assert apply_server_options(command, ServerOptions("config.toml", sim=True)) == (
        f"{launcher} flowchem-sim config.toml --host 127.0.0.1"
    )


@pytest.mark.parametrize("command", ["", "run-flowchem.bat config.toml", "flowchemx"])
def test_command_without_flowchem_cannot_be_updated(command):
    assert apply_server_options(command, ServerOptions("config.toml")) is None


def test_default_is_plain_flowchem_when_it_is_on_path(monkeypatch):
    monkeypatch.setattr("app.server_command.shutil.which", fake_which("flowchem", "uv"))
    options = ServerOptions("config.toml", sim=True, debug=True)

    assert default_launcher() == []
    assert default_command(options) == (
        "flowchem-sim config.toml --host 127.0.0.1 --debug"
    )


def test_default_uses_uv_when_only_uv_is_on_path(monkeypatch):
    monkeypatch.setattr("app.server_command.shutil.which", fake_which("uv"))

    assert default_launcher() == ["uv", "run"]
    assert default_command(ServerOptions(r"D:\My Files\config.toml")) == (
        r'uv run flowchem "D:\My Files\config.toml" --host 127.0.0.1'
    )


def test_default_is_plain_flowchem_when_nothing_is_found(monkeypatch):
    monkeypatch.setattr("app.server_command.shutil.which", fake_which())

    assert default_launcher() == []
    assert default_command(ServerOptions("config.toml")) == (
        "flowchem config.toml --host 127.0.0.1"
    )


@pytest.mark.parametrize(
    ("server_command", "expected"),
    [
        (
            "flowchem config.toml --host 127.0.0.1 --debug",
            ["flowchem-autodiscover", "--assume-yes"],
        ),
        (
            r'uv run --project "D:\My Files\lab" flowchem-sim config.toml',
            [
                "uv",
                "run",
                "--project",
                r"D:\My Files\lab",
                "flowchem-autodiscover",
                "--assume-yes",
            ],
        ),
        (
            # A folder called flowchem in the launcher is not the program.
            r"uv run --project D:\flowchem flowchem config.toml",
            [
                "uv",
                "run",
                "--project",
                r"D:\flowchem",
                "flowchem-autodiscover",
                "--assume-yes",
            ],
        ),
        (
            r"C:\envs\flowchem\Scripts\flowchem.exe config.toml --log server.log",
            [r"C:\envs\flowchem\Scripts\flowchem-autodiscover.exe", "--assume-yes"],
        ),
        (
            "uv run python -m flowchem.sim config.toml",
            [
                "uv",
                "run",
                "python",
                "-m",
                "flowchem.utils.device_finder",
                "--assume-yes",
            ],
        ),
    ],
)
def test_autodiscover_reaches_flowchem_like_the_server_command(
    server_command, expected
):
    assert autodiscover_command(server_command) == expected


@pytest.mark.parametrize("server_command", ["", "run-flowchem.bat config.toml"])
def test_autodiscover_without_flowchem_command_uses_uv_when_only_uv_is_on_path(
    monkeypatch, server_command
):
    monkeypatch.setattr("app.server_command.shutil.which", fake_which("uv"))

    assert autodiscover_command(server_command) == [
        "uv",
        "run",
        "flowchem-autodiscover",
        "--assume-yes",
    ]


def test_autodiscover_without_flowchem_command_prefers_the_script_on_path(
    monkeypatch,
):
    monkeypatch.setattr(
        "app.server_command.shutil.which",
        fake_which("flowchem-autodiscover", "uv"),
    )

    assert autodiscover_command("") == ["flowchem-autodiscover", "--assume-yes"]


def test_installed_app_runs_flowchem_with_its_own_python(installed_app):
    assert default_command(ServerOptions("config.toml", debug=True)) == (
        r'"C:\Program Files\FlowChem Manager\python\python.exe" -I -m flowchem'
        " config.toml --host 127.0.0.1 --debug"
    )


def test_installed_app_switches_its_own_python_to_the_simulator(installed_app):
    command = default_command(ServerOptions("config.toml"))

    assert apply_server_options(command, ServerOptions("config.toml", sim=True)) == (
        r'"C:\Program Files\FlowChem Manager\python\python.exe" -I -m flowchem.sim'
        " config.toml --host 127.0.0.1"
    )
    assert default_command(ServerOptions("config.toml", sim=True)) == (
        r'"C:\Program Files\FlowChem Manager\python\python.exe" -I -m flowchem.sim'
        " config.toml --host 127.0.0.1"
    )


@pytest.mark.parametrize("server_command", ["", "run-flowchem.bat config.toml"])
def test_installed_app_runs_autodiscover_with_its_own_python(
    installed_app, server_command
):
    expected = [
        str(BUNDLED_PYTHON),
        "-I",
        "-m",
        "flowchem.utils.device_finder",
        "--assume-yes",
    ]

    assert autodiscover_command(server_command) == expected
    assert autodiscover_command(default_command(ServerOptions("x.toml"))) == expected
