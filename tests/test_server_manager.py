from PyQt5.QtCore import QProcess

from app.server_manager import ServerManager


class FakeProcess:
    def __init__(self):
        self.calls = []

    def start(self, exe, args):
        self.calls.append((exe, args))


def make_manager():
    manager = ServerManager()
    fake_proc = FakeProcess()
    manager._proc = fake_proc
    return manager, fake_proc


def test_start_runs_the_given_command():
    manager, proc = make_manager()

    manager.start(["flowchem", "config.toml", "--host", "127.0.0.1"])

    assert proc.calls == [("flowchem", ["config.toml", "--host", "127.0.0.1"])]


def test_start_runs_a_launcher_with_its_arguments():
    manager, proc = make_manager()

    manager.start(
        ["uv", "run", "flowchem-sim", "config.toml", "--host", "0.0.0.0", "--debug"]
    )

    assert proc.calls == [
        (
            "uv",
            ["run", "flowchem-sim", "config.toml", "--host", "0.0.0.0", "--debug"],
        )
    ]


def test_failed_start_names_the_program():
    manager, _proc = make_manager()
    errors = []
    manager.error.connect(errors.append)

    manager.start(["uv", "run", "flowchem", "config.toml"])
    manager._on_error(QProcess.FailedToStart)

    assert errors == ["Failed to start — is 'uv' on your PATH?"]
