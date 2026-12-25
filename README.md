# CASE DASH v2.0

A live Windows system telemetry console and process inspector built with Python, Tkinter, and `psutil`. Upgraded with a `netrecon`-inspired neon cyan & purple cyber-ops interface, real-time dual-series sparklines, full process search/sorting, per-core CPU & drive bars, and a network adapters view.

## What's New in v2.0

* **Neon Cyber-Ops UI (`netrecon` Style):** Windows 10/11 dark DWM titlebar, 5 bracketed HUD telemetry cards (CPU, Memory, Disk I/O, Network, Uptime/Processes) with alert-hot highlighting above 85%, Always-on-Top pin, configurable refresh rate (`1s` / `2s` / `5s` / `Paused`), and toggleable plain-English hover hints.
* **Live Dual-Series Sparklines:** Real-time rolling Canvas graphs for **CPU & RAM Utilization** and clickable **Network / Disk Throughput**.
* **Searchable & Sortable Process Manager:** Filter by name, PID, executable path, or quick chips (`All`, `Top RAM`, `Top CPU`, `High Load`) across running processes.
* **Inline Process Inspector:** Select any process to inspect its full executable path and instance count, open its folder in Explorer, copy details, kill a **single PID**, or force-kill **all instances** of that executable.
* **Storage & Per-Core CPU Tab:** Visual per-drive capacity bars with one-click Explorer launch alongside live utilization meters for every logical CPU core.
* **Network Interfaces Tab:** Inspect active network adapters, UP/DOWN status, IPv4/MAC addresses, link speed, and cumulative bytes sent/received.
* **JSON Telemetry Snapshot:** Export a full point-in-time system & process report to JSON.

## Requirements

* Windows 10 / 11
* Python 3.12+
* `psutil` (`py -m pip install psutil`)

## Run from Source

Keep `dashboard_gui.pyw` and `case_theme.py` in the same folder:

```powershell
py dashboard_gui.pyw
```

## Build Standalone Executable

Compiled with `--uac-admin` so executable path inspection and process termination work on elevated applications:

```powershell
py -m PyInstaller --onefile --windowed --uac-admin --icon="dash.ico" --add-data "dash.ico;." --hidden-import case_theme --name "CaseDash" dashboard_gui.pyw
```
