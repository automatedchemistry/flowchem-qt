<p align="center">
  <img src="resources/icons/flowchem_logo.svg" alt="FlowChem logo" width="400"/>
</p>

<p align="center">
  A desktop application to manage the <a href="https://github.com/automatedchemistry/flowchem">FlowChem</a> server — configure devices, control the server process, and auto-discover hardware, all from one window.
</p>

---

## Requirements

- **Windows installer:** Windows 10 or 11, 64-bit. Nothing else: the installer brings its own Python with FlowChem.
- **pip install:**
  - Python ≥ 3.11
  - GUI runtime: PyQt5 and PyQt-Fluent-Widgets
  - FlowChem installed and available on `PATH` (activate your FlowChem virtualenv before launching), or a [server command](#server-command) that reaches it, such as `uv run flowchem`

## Installation

### Windows installer (recommended)

Download `FlowChem-Manager-<version>-setup.exe` from the [Releases](https://github.com/automatedchemistry/flowchem-qt/releases) page and run it. It installs FlowChem Manager together with its own Python and FlowChem, so nothing else needs to be installed.

- Choose **Install for all users** (into `C:\Program Files`, needs administrator rights) or **Install for me only** (no administrator rights needed).
- Start **FlowChem Manager** from the Start menu, or from the desktop shortcut if you chose one.
- The installer isn't code-signed yet, so Windows SmartScreen may warn about it: click **More info**, then **Run anyway**.
- When the server first starts, Windows Firewall may ask whether **Python** can use the network. Allow it if other computers on your network should reach the server.
- **Updates:** once a day, the app checks GitHub for a newer version. When there is one, an update icon appears beside the theme button. Hover over it to see what's new, and click it to install the update: FlowChem Manager closes and starts again when it's done. Stop the server first. Installs for all users ask for administrator rights during the update. Running a newer installer yourself works too.
- To remove the app, use **Settings → Apps**. Your settings are kept.

### With pip

```bash
pip install flowchem-qt
```

Or, to install from source:

```bash
pip install -e .
```

For development, use a fresh virtual environment when switching Qt bindings. The QFluentWidgets PyQt5, PyQt6, PySide2, and PySide6 packages all provide the same `qfluentwidgets` import package, so they should not be installed together.

### Versions

flowchem-qt and FlowChem share version numbers: flowchem-qt 1.2.0 ships and requires FlowChem 1.2.0. A new flowchem-qt is released whenever FlowChem releases a new version, and changes to flowchem-qt in between ship with that release.

### Licenses

PyQt5 and PyQt-Fluent-Widgets are GPL/commercial-license runtime dependencies. The FlowChem Qt application license is unchanged, but downstream distribution should account for those dependency licenses. The Windows installer redistributes them, along with Qt (LGPL) and Python; `THIRD-PARTY-NOTICES.txt` in the install folder lists every bundled package and its license.

### Building the Windows installer

On Windows, with [uv](https://docs.astral.sh/uv/) and [Inno Setup 6](https://jrsoftware.org/isinfo.php) installed (`winget install JRSoftware.InnoSetup`):

```powershell
python scripts\build_installer.py
```

The script downloads the python.org embeddable Python, installs flowchem-qt and the versions pinned in `uv.lock` into it, checks that the app and FlowChem run with it, and writes `dist\FlowChem-Manager-<version>-setup.exe`. Without Inno Setup it stops before that last step, leaving the installer's contents in `build\installer\stage`. CI builds and tests the installer (`.github/workflows/installer.yml`), and attaches it to the GitHub Release of every version tag.

### Releasing

Releases follow FlowChem's. Every day, the FlowChem update workflow (`.github/workflows/flowchem-update.yml`) checks PyPI. When FlowChem has published a new version, it moves flowchem-qt to the same version on a branch, runs the tests and the installer checks there, and opens a pull request. Merge it, then push the tag:

```bash
git tag v1.3.0
git push origin v1.3.0
```

The Publish workflow then releases to PyPI and creates the GitHub Release with the installer, and installed apps offer the update within a day.

## Usage

```bash
flowchem-qt              # launches silently with tray (no console window on Windows)
flowchem-qt --no-tray    # launches silently without tray; closing the window exits
python main.py           # development / debug
```

### Windows virtualenv launcher

To create a double-clickable launcher that uses the project's `.venv`, run:

```powershell
python scripts/build_bat.py
```

This writes `flowchem-qt.bat` in the project root. Double-click it to start the
application without leaving a command window open. A `cmd.exe` window may flash
briefly while the launcher starts `pythonw.exe`.

The launcher prepends `.venv\Scripts` to `PATH`, allowing the GUI to find
`flowchem`, `flowchem-sim`, and `flowchem-autodiscover`. To use a different
virtual environment, regenerate it with:

```powershell
python scripts/build_bat.py --venv-dir path\to\venv
```

Relative virtual-environment paths are resolved from the project root. Regenerate
the launcher whenever the virtual environment is moved or replaced.

On Windows, the **Create shortcut** button beside the theme button provides the
same setup from the GUI. Choose a destination folder and the application rebuilds
`flowchem-qt.bat` using the Python environment currently running the GUI, then
creates `FlowChem Qt.lnk` with the FlowChem icon. Recreate the shortcut if the
project or an external Python environment is moved. The app installed with the
Windows installer doesn't show this button: the installer creates its shortcuts.

---

## Window Overview

The main window has four tabs and a persistent status bar at the bottom showing a coloured dot:

- **Red dot** — server is stopped
- **Green dot** — server is running
- **Dark mode / Light mode** — switches the theme and remembers the selection

### Config editor

Edit the FlowChem `config.toml` directly in the app. Browse for a file, load it into the editor, make changes, and save — no external editor needed. This tab is disabled while the server is running.

<p align="center">
  <img src="resources/editor.png" alt="Config editor tab" width="480"/>
</p>

| Element     | Description                                                                           |
| ----------- | ------------------------------------------------------------------------------------- |
| Path field  | Full path to the config file. Remembered between sessions.                            |
| Browse      | Opens a file dialog to pick a `.toml` file.                                           |
| Load        | Reads the selected file into the editor.                                              |
| Save        | Writes the editor content back to disk.                                               |
| Editor area | Plain-text editor for the raw TOML content. The FlowChem server validates on startup. |

---

### Server

Start and stop the FlowChem server and open the interactive API browser.

<p align="center">
  <img src="resources/server.png" alt="Server tab" width="480"/>
</p>

| Element          | Description                                                                                                                                                                       |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Server address   | Base URL of the running server (default `http://localhost:8000`).                                                                                                                 |
| Server access    | Controls who can connect to the server. `This computer only` binds to `127.0.0.1`; `Local network` binds to `0.0.0.0` so other computers on the same trusted network can connect. |
| Debug mode       | Passes `--debug` to FlowChem for verbose log output.                                                                                                                              |
| Simulation mode  | Launches `flowchem-sim` instead of `flowchem`. All device drivers are replaced with simulated counterparts — no physical hardware required.                                       |
| Command          | The command that **Start** runs. It follows the settings above and the config path, and you can edit it for your installation — see [Server command](#server-command).            |
| Reset            | Discards your edits to the command and restores the default.                                                                                                                      |
| Start / Stop     | Single toggle button. Starts or stops the server process.                                                                                                                         |
| Open API browser | Opens `<server address>/docs` in the system browser.                                                                                                                              |

> The address field, server access selector, debug checkbox, simulation mode checkbox, and command field are disabled while the server is running.

#### Server command

The **Command** field shows exactly what **Start** runs, for example:

```text
flowchem-sim "D:\Lab configs\config.toml" --host 127.0.0.1 --debug
```

By default it is `flowchem …`, or `uv run flowchem …` when `flowchem` is not on `PATH` but `uv` is.

The app installed with the [Windows installer](#windows-installer-recommended) doesn't show the **Command** field: it always runs its bundled FlowChem with its own Python (`"C:\Program Files\FlowChem Manager\python\python.exe" -I -m flowchem …`, where `-I` keeps packages installed for your user account out of it), whatever command another FlowChem Manager saved.

If FlowChem is installed somewhere else, edit the command to match:

- Put a launcher in front, such as `uv run` or `uv run --project C:\path\to\project`. `uv run` updates that project's environment before every start; use `uv run --no-sync` to skip this, for example on an offline lab PC.
- Replace `flowchem` with its full path, such as `C:\envs\flowchem\Scripts\flowchem.exe`.
- Add other FlowChem options at the end, such as `--log server.log`.

The program name (`flowchem` or `flowchem-sim`; `-m flowchem` or `-m flowchem.sim` when run with Python), the config file, `--host`, and `--debug` always follow the settings above; everything else you type is kept. Wrap paths that contain spaces in double quotes. Your edits are remembered between sessions, and **Reset** restores the default. A command that runs neither `flowchem` nor `flowchem-sim`, such as a script of your own, runs exactly as typed, and the settings above don't change it.

---

### Discover

Run `flowchem-autodiscover` to detect connected devices and generate a starter config.

Autodiscover reaches FlowChem the same way as the [server command](#server-command): with the same launcher in front (`uv run --project C:\path\to\project flowchem-autodiscover`), from the same folder when the command gives the full path to `flowchem.exe`, or with the same Python when the command runs `python -m flowchem` (as in the installed app). If it can't be started, the error appears in the output area.

Each run works in a new temporary folder, so autodiscover can run again and leaves no files behind. To keep the generated configuration, use **Copy to editor** and save it from the Config editor.

<p align="center">
  <img src="resources/discover.png" alt="Discover tab" width="480"/>
</p>

| Element          | Description                                                                             |
| ---------------- | --------------------------------------------------------------------------------------- |
| Run autodiscover | Shows a safety warning, then runs `flowchem-autodiscover`. Output streams in real time. |
| Output area      | Read-only display of autodiscover stdout and stderr.                                    |
| Copy to editor   | Copies the output into the Config editor for review and saving.                         |

> **Warning:** autodiscovery communicates over serial ports and may place unsupported devices in an unsafe state. A confirmation dialog is shown before running.
>
> This tab is disabled while the server is running.

---

### Logs

Live log viewer — always accessible, even while the server is running.

| Element    | Description                                                                                                                                                                                                                                                                                 |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Log area   | Streams output from the FlowChem server process and internal GUI events. Auto-scrolls to the latest entry.                                                                                                                                                                                  |
| Auto-save… | Opens a dialog to choose where and under which name to save the log. Everything already in the log area is written immediately, and every new message is appended to the file as it arrives. Click **Stop auto-save** to stop. Auto-save is not remembered after the application is closed. |
| Saving to  | Shows the file currently receiving the log output.                                                                                                                                                                                                                                          |
| Clear      | Clears the log area. The auto-save file is not affected.                                                                                                                                                                                                                                    |

---

## System tray

By default, closing the main window minimises to the system tray — the application keeps running in the background. Launch with `flowchem-qt --no-tray` to disable the tray and make closing the window exit the application.

FlowChem Manager allows one running instance per operating-system user.
Launching it again from the shortcut, BAT, or command line restores and focuses
the existing window; options passed to the second launch are ignored.

Right-click the tray icon to access:

| Menu item    | Description                                                                 |
| ------------ | --------------------------------------------------------------------------- |
| Show window  | Brings the main window back to the foreground.                              |
| Start server | Starts the FlowChem server (uses the config path set in the Config editor). |
| Stop server  | Stops the running server.                                                   |
| Quit         | Fully exits the application.                                                |
