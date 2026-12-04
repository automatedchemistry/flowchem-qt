"""The command line that starts the FlowChem server.

The Server tab shows this command and lets the user edit it, for example to put
a launcher such as ``uv run`` in front of it. The parts that the tab's settings
control (the program name, the config file, ``--host`` and ``--debug``) are kept
in step with those settings; everything else the user typed is left alone.

The Discover tab runs ``flowchem-autodiscover`` the same way the server command
runs flowchem (``autodiscover_command``), so one edit makes both work.

In the app installed by the Windows installer, the default command runs FlowChem
with the app's own Python (``python.exe -I -m flowchem``), see ``app.bundle``.
"""

import shutil
from dataclasses import dataclass
from itertools import islice

from app.bundle import PYTHON_FLAGS, bundled_python

_SCRIPT = "flowchem"
_SIM_SCRIPT = "flowchem-sim"
_MODULE = "flowchem"
_SIM_MODULE = "flowchem.sim"
_MODULE_FLAGS = ("-m", "--module")

_AUTODISCOVER_SCRIPT = "flowchem-autodiscover"
# The module behind flowchem's flowchem-autodiscover console script.
_AUTODISCOVER_MODULE = "flowchem.utils.device_finder"
# The Discover tab asks for confirmation itself, so autodiscover must not ask.
_AUTODISCOVER_ARGS = ("--assume-yes",)

# flowchem's own options (``flowchem --help``). In flowchem, -h means --host.
_HOST_OPTIONS = ("--host", "-h")
_DEBUG_FLAGS = ("--debug", "-d")
_LOG_OPTIONS = ("--log", "-l")


@dataclass(frozen=True)
class ServerOptions:
    """The Server tab settings that decide part of the command."""

    config_path: str
    sim: bool = False
    debug: bool = False
    host: str = "127.0.0.1"


def split_command(text: str) -> list[str]:
    """Split a command line into the program and its arguments.

    Whitespace separates arguments and double quotes group them; three double
    quotes in a row stand for a literal quote, as in Qt's
    ``QProcess::splitCommand``. Backslashes have no special meaning, so Windows
    paths can be typed as they are.
    """
    args: list[str] = []
    current: list[str] = []
    in_arg = in_quotes = False
    i = 0
    while i < len(text):
        char = text[i]
        if text.startswith('"""', i):
            current.append('"')
            in_arg = True
            i += 3
            continue
        if char == '"':
            in_quotes = not in_quotes
            in_arg = True
        elif char.isspace() and not in_quotes:
            if in_arg:
                args.append("".join(current))
                current, in_arg = [], False
        else:
            current.append(char)
            in_arg = True
        i += 1
    if in_arg:
        args.append("".join(current))
    return args


def join_command(args: list[str]) -> str:
    """Join arguments into a command line that ``split_command`` reads back."""
    return " ".join(_quote(arg) for arg in args)


def default_launcher(script: str = _SCRIPT) -> list[str]:
    """What to put in front of ``script`` (``flowchem``) so that it can be found.

    Nothing when ``script`` is on PATH (pip, a virtualenv, the .bat launcher or
    ``uv run flowchem-qt``); ``uv run`` when only uv is, for a FlowChem that
    lives in a uv project.
    """
    if shutil.which(script):
        return []
    if shutil.which("uv"):
        return ["uv", "run"]
    return []


def default_command(options: ServerOptions) -> str:
    """The command used until the user edits it."""
    script, module = (_SIM_SCRIPT, _SIM_MODULE) if options.sim else (_SCRIPT, _MODULE)
    call = _default_call(module, [*default_launcher(), script])
    return join_command([*call, *_option_args(options)])


def apply_server_options(command: str, options: ServerOptions) -> str | None:
    """Update the parts of ``command`` that the Server tab settings control.

    The program becomes ``flowchem`` or ``flowchem-sim`` (``flowchem.sim`` when
    run with ``-m``), and the config file, ``--host`` and ``--debug`` are
    replaced. A launcher in front of the program (``uv run``) and other options
    after it (``--log server.log``) are kept. Returns ``None`` when the command
    does not run flowchem, so the settings cannot be applied to it.
    """
    args = split_command(command)
    found = _find_program(args)
    if found is None:
        return None
    index, is_module = found
    program = _program(args[index], is_module=is_module, sim=options.sim)
    return join_command(
        [
            *args[:index],
            program,
            *_option_args(options),
            *_user_args(args[index + 1 :]),
        ]
    )


def autodiscover_command(server_command: str) -> list[str]:
    """The command that runs ``flowchem-autodiscover``.

    It reaches FlowChem the way ``server_command`` does: with the same launcher in
    front (``uv run --project ...``), from the same folder when flowchem is given
    as a path, and as a module when flowchem runs with ``python -m``. A command
    that does not run flowchem falls back to the way the default server command
    reaches FlowChem (``_default_call``).
    """
    args = split_command(server_command)
    found = _find_program(args)
    if found is None:
        call = _default_call(
            _AUTODISCOVER_MODULE,
            [*default_launcher(_AUTODISCOVER_SCRIPT), _AUTODISCOVER_SCRIPT],
        )
        return [*call, *_AUTODISCOVER_ARGS]
    index, is_module = found
    if is_module:
        program = _AUTODISCOVER_MODULE
    else:
        program = _renamed(args[index], _AUTODISCOVER_SCRIPT)
    return [*args[:index], program, *_AUTODISCOVER_ARGS]


def _default_call(module: str, otherwise: list[str]) -> list[str]:
    """How a default command runs a FlowChem program.

    The installed app runs ``module`` with its own Python; anywhere else the
    command is ``otherwise``.
    """
    python = bundled_python()
    if python is not None:
        return [str(python), *PYTHON_FLAGS, "-m", module]
    return otherwise


def _quote(arg: str) -> str:
    if arg and not any(char.isspace() or char == '"' for char in arg):
        return arg
    return '"' + arg.replace('"', '"""') + '"'


def _option_args(options: ServerOptions) -> list[str]:
    config = [options.config_path] if options.config_path else []
    debug = ["--debug"] if options.debug else []
    return [*config, "--host", options.host, *debug]


def _find_program(args: list[str]) -> tuple[int, bool] | None:
    """Locate flowchem in ``args``: its index, and whether it is run with -m."""
    for i, arg in enumerate(args[:-1]):
        if arg in _MODULE_FLAGS and args[i + 1] in (_MODULE, _SIM_MODULE):
            return i + 1, True
    # The last match wins, and a bare name beats a path, so a folder or conda env
    # called "flowchem" in the launcher (uv run --project D:\flowchem flowchem)
    # is not mistaken for the program.
    scripts = [i for i, arg in enumerate(args) if _is_script(arg)]
    bare = [i for i in scripts if args[i] == _file_name(args[i])]
    matches = bare or scripts
    return (matches[-1], False) if matches else None


def _is_script(arg: str) -> bool:
    return _file_name(arg).lower().removesuffix(".exe") in (_SCRIPT, _SIM_SCRIPT)


def _file_name(arg: str) -> str:
    return arg.replace("\\", "/").rsplit("/", 1)[-1]


def _program(arg: str, *, is_module: bool, sim: bool) -> str:
    """``arg`` switched to flowchem or flowchem-sim, keeping its folder and .exe."""
    if is_module:
        return _SIM_MODULE if sim else _MODULE
    return _renamed(arg, _SIM_SCRIPT if sim else _SCRIPT)


def _renamed(arg: str, script: str) -> str:
    """``arg`` with its program name replaced by ``script``, keeping folder and .exe."""
    name = _file_name(arg)
    folder = arg[: len(arg) - len(name)]
    suffix = name[-4:] if name.lower().endswith(".exe") else ""
    return folder + script + suffix


def _user_args(args: list[str]) -> list[str]:
    """The arguments after the program, without those the settings control."""
    kept: list[str] = []
    config_seen = False
    rest = iter(args)
    for arg in rest:
        if arg in _HOST_OPTIONS:
            next(rest, None)  # and its value
        elif arg in _DEBUG_FLAGS or arg.startswith(("--host=", "-h")):
            continue
        elif arg in _LOG_OPTIONS:
            kept.append(arg)
            kept.extend(islice(rest, 1))  # and its value
        elif arg.startswith("-") or config_seen:
            kept.append(arg)
        else:
            config_seen = True  # the config file, set on the Config editor tab
    return kept
