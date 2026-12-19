[casedash-readme.md](https://github.com/user-attachments/files/36599267/casedash-readme.md)
# CASE DASH

A compact, live Windows system monitor built with Python, Tkinter, and `psutil`. Tracks real-time hardware usage and terminates stubborn multi-process apps with one click.

## Features

* **Live Telemetry:** Real-time CPU %, RAM usage (GB + percentage), and mounted drive capacity refreshed every 1.5 seconds.
* **Top 10 Memory Processes:** Continuously tracks the most RAM-intensive processes on your system.
* **Multi-Instance Force-Kill:** Selecting any process and clicking **End Selected Process** terminates *all* running instances of that executable (ideal for Electron apps and browsers like Discord, Chrome, or Edge).
* **Always on Top:** Built-in pin toggle to keep the dashboard floating over other windows.

## Requirements

* Windows 10 / 11
* Python 3.12+
* `psutil` (`py -m pip install psutil`)

## Run from Source

```powershell
py dashboard_gui.pyw
```

## Build Standalone Executable

Compiled with `--uac-admin` so process termination works on elevated applications:

```powershell
py -m PyInstaller --onefile --windowed --uac-admin --icon="dash.ico" --add-data "dash.ico;." --name "CaseDash" dashboard_gui.pyw
```
