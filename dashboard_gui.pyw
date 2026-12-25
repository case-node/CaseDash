"""
CASE DASH v2.0 — Live System Telemetry & Process Console
Upgraded with real-time neon sparklines, full searchable/sortable process table,
process detail inspector, per-core & storage bars, network interfaces, and netrecon UI.
"""

from __future__ import annotations

import json
import os
import platform
import socket
import sys
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Optional

_CODE_DIR = Path(__file__).resolve().parent
if str(_CODE_DIR) not in sys.path:
    sys.path.insert(0, str(_CODE_DIR))

import case_theme as ct

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore[assignment]


def _gb(val: float) -> str:
    return f"{val / (1024 ** 3):.1f} GB"


class DashboardApp:
    REFRESH_OPTIONS = [
        ("1s", 1000),
        ("2s", 2000),
        ("5s", 5000),
        ("Paused", 0),
    ]

    def __init__(self, root: tk.Tk):
        self.root = root
        ct.apply_window_chrome(
            root,
            title="CASE DASH // LIVE TELEMETRY",
            icon_name="dash.ico",
            geometry="1120x760",
            minsize=(920, 640),
        )
        ct.setup_ttk_styles(root)

        self.hints = ct.HintManager(root)
        self.toast = ct.ToastManager(root)

        self._topmost = False
        self._refresh_var = tk.StringVar(value="2s")
        self._refresh_ms = 2000
        self._after_id: Optional[str] = None
        self._active_tab = "telemetry"
        self._io_chart_mode = "net"  # "net" or "disk"

        self._search_var = tk.StringVar(value="")
        self._proc_filter = "all"
        self._sort_col = "ram"
        self._sort_desc = True

        self._last_procs: list[dict[str, Any]] = []
        self._selected_pid: Optional[int] = None
        self._last_snapshot: dict[str, Any] = {}
        self._core_bars: list[tuple[tk.Canvas, tk.Label]] = []
        self._drive_widgets: dict[str, tuple[tk.Canvas, tk.Label, tk.Label]] = {}

        # Baseline counters for rate calculations
        self._prev_time = time.perf_counter()
        self._prev_net = psutil.net_io_counters() if psutil else None
        self._prev_disk = psutil.disk_io_counters() if psutil else None
        if psutil:
            psutil.cpu_percent(interval=None, percpu=True)

        self._build_ui()
        self._search_var.trace_add("write", lambda *_: self._render_process_table())

        if psutil is None:
            self._show_missing_psutil_banner()
        else:
            self._poll_stats()

    def _build_ui(self) -> None:
        shell = tk.Frame(self.root, bg=ct.BG, padx=14, pady=12)
        shell.pack(fill=tk.BOTH, expand=True)
        self._shell = shell

        # Header
        self.header = ct.CyberHeader(
            shell,
            eyebrow="CASEWARE // LIVE TELEMETRY",
            title="CASE DASH",
            subtitle=f"{socket.gethostname()} • {platform.system()} {platform.release()}",
            emblem="dash",
            status_text="MONITORING" if psutil else "NO PSUTIL",
            hints=self.hints,
        )
        self.header.pack(fill=tk.X, pady=(0, 12))

        # Header controls
        tk.Label(
            self.header.actions_frame,
            text="RATE:",
            bg=ct.BG_ELEV,
            fg=ct.TEXT_MUTED,
            font=ct.mono_font(self.root, 7, bold=True),
        ).pack(side=tk.LEFT, padx=(0, 4))

        rate_cb = ttk.Combobox(
            self.header.actions_frame,
            textvariable=self._refresh_var,
            values=[r[0] for r in self.REFRESH_OPTIONS],
            state="readonly",
            style="Cyber.TCombobox",
            width=7,
            font=ct.mono_font(self.root, 8),
        )
        rate_cb.pack(side=tk.LEFT, padx=(0, 6))
        rate_cb.bind("<<ComboboxSelected>>", self._on_rate_change)
        self.hints.bind(rate_cb, "Telemetry Refresh Rate", "Controls how frequently CPU, RAM, I/O, and process lists update. Choose Paused to freeze the view.")

        self.pin_btn = ct.CyberButton(
            self.header.actions_frame,
            text="PIN: OFF",
            variant="default",
            command=self._toggle_pin,
            padx=9,
            pady=5,
            font_size=7,
        )
        self.pin_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.hints.bind(self.pin_btn, "Always on Top", "Keeps CASE DASH pinned above other windows while gaming or debugging.")

        self.export_btn = ct.CyberButton(
            self.header.actions_frame,
            text="SNAPSHOT",
            variant="primary",
            command=self.export_snapshot,
            padx=11,
            pady=5,
            font_size=8,
        )
        self.export_btn.pack(side=tk.LEFT)
        self.hints.bind(self.export_btn, "Export Telemetry Snapshot", "Saves current CPU, RAM, disks, network, and running processes to a JSON report.")

        # 5 Bracketed HUD Cards
        hud = tk.Frame(shell, bg=ct.BG)
        hud.pack(fill=tk.X, pady=(0, 12))
        for i in range(5):
            hud.columnconfigure(i, weight=1, uniform="hud")

        self.card_cpu = ct.HudCard(hud, "01", "CPU Load", "--%", "Scanning cores...", color="blue")
        self.card_cpu.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.hints.bind(self.card_cpu, "CPU Load", "Total processor utilization across all logical cores. Turns red-pink above 85%.")

        self.card_ram = ct.HudCard(hud, "02", "Memory", "--%", "-- / -- GB", color="purple")
        self.card_ram.grid(row=0, column=1, sticky="nsew", padx=(0, 8))
        self.hints.bind(self.card_ram, "Physical Memory", "Active RAM usage compared to total installed memory.")

        self.card_disk = ct.HudCard(hud, "03", "Disk I/O", "0 B/s", "R: 0 | W: 0", color="mint")
        self.card_disk.grid(row=0, column=2, sticky="nsew", padx=(0, 8))
        self.hints.bind(self.card_disk, "Disk Throughput", "Live combined disk read and write transfer speed across local drives.")

        self.card_net = ct.HudCard(hud, "04", "Network", "0 B/s", "↓ 0 | ↑ 0", color="blue")
        self.card_net.grid(row=0, column=3, sticky="nsew", padx=(0, 8))
        self.hints.bind(self.card_net, "Network Throughput", "Live aggregate download and upload traffic across active network adapters.")

        self.card_up = ct.HudCard(hud, "05", "Uptime / Procs", "--", "0 running", color="soft")
        self.card_up.grid(row=0, column=4, sticky="nsew")
        self.hints.bind(self.card_up, "System Uptime", "Time elapsed since last Windows boot and total active process count.")

        # Main Panel
        panel = tk.Frame(shell, bg=ct.SURFACE, highlightbackground=ct.BORDER, highlightthickness=1)
        panel.pack(fill=tk.BOTH, expand=True)

        self.tab_bar = ct.ViewTabBar(
            panel,
            tabs=[
                ("telemetry", "Telemetry & Processes"),
                ("storage", "Storage & Cores"),
                ("network", "Network Interfaces"),
            ],
            on_change=self._switch_tab,
            hint_text="Click any process to inspect path, threads, or terminate",
            hints=self.hints,
            tab_tips={
                "telemetry": ("Telemetry & Processes", "Real-time CPU/RAM/I/O sparklines plus full searchable, sortable process manager."),
                "storage": ("Storage & CPU Cores", "Per-drive storage capacity bars and individual logical CPU core utilization meters."),
                "network": ("Network Interfaces", "Active network adapters, IPv4/MAC addresses, link speeds, and cumulative traffic."),
            },
        )
        self.tab_bar.pack(fill=tk.X)
        tk.Frame(panel, bg=ct.BORDER, height=1).pack(fill=tk.X)

        self.pane_wrap = tk.Frame(panel, bg=ct.SURFACE)
        self.pane_wrap.pack(fill=tk.BOTH, expand=True)

        self._build_telemetry_pane()
        self._build_storage_pane()
        self._build_network_pane()
        self._switch_tab("telemetry")

    def _build_telemetry_pane(self) -> None:
        pane = tk.Frame(self.pane_wrap, bg=ct.SURFACE)
        self.pane_telemetry = pane

        # Top Charts Row (side-by-side neon sparklines)
        charts = tk.Frame(pane, bg=ct.SURFACE, padx=12, pady=10)
        charts.pack(fill=tk.X)
        charts.columnconfigure(0, weight=1, uniform="ch")
        charts.columnconfigure(1, weight=1, uniform="ch")

        self.chart_cpu_ram = ct.SparklineChart(
            charts,
            title="CPU & RAM Utilization",
            series_a=("CPU", ct.BLUE),
            series_b=("RAM", ct.PURPLE_LIGHT),
            fixed_max=100.0,
            unit="%",
            height=105,
        )
        self.chart_cpu_ram.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        right_chart_box = tk.Frame(charts, bg=ct.SURFACE)
        right_chart_box.grid(row=0, column=1, sticky="nsew")

        self.chart_io = ct.SparklineChart(
            right_chart_box,
            title="Network Throughput (Click To Toggle Disk)",
            series_a=("DOWN", ct.BLUE),
            series_b=("UP", ct.MINT),
            fixed_max=None,
            unit="",
            height=105,
        )
        self.chart_io.pack(fill=tk.BOTH, expand=True)
        self.chart_io.bind("<Button-1>", lambda _e: self._toggle_io_chart())
        self.hints.bind(self.chart_io, "Throughput Graph", "Click to switch this chart between Network (Down/Up) and Disk I/O (Read/Write) history.")

        # Process Filter Bar
        ctrl = tk.Frame(pane, bg=ct.BG_ELEV, padx=12, pady=8)
        ctrl.pack(fill=tk.X)
        tk.Frame(pane, bg=ct.BORDER, height=1).pack(fill=tk.X)

        search = ct.CyberSearchBox(ctrl, self._search_var, placeholder="Filter process name, PID, or path...")
        search.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

        self.proc_chips = ct.FilterChipBar(
            ctrl,
            chips=[
                ("all", "All"),
                ("top_ram", "Top RAM"),
                ("top_cpu", "Top CPU"),
                ("high", "High Load"),
            ],
            on_change=self._on_proc_filter,
            bg=ct.BG_ELEV,
            alert_keys={"high"},
        )
        self.proc_chips.pack(side=tk.LEFT, padx=(0, 10))

        self.proc_count_lbl = tk.Label(
            ctrl,
            text="0 procs",
            bg=ct.PURPLE_DIM,
            fg=ct.PURPLE_LIGHT,
            font=ct.mono_font(self.root, 7, bold=True),
            padx=9,
            pady=4,
            highlightbackground=ct.PURPLE,
            highlightthickness=1,
        )
        self.proc_count_lbl.pack(side=tk.RIGHT)

        # Process Treeview
        table_box = tk.Frame(pane, bg=ct.SURFACE, padx=12, pady=6)
        table_box.pack(fill=tk.BOTH, expand=True)

        cols = [
            ("pid", "PID", 75, "center"),
            ("name", "Process", 240, "w"),
            ("cpu", "CPU %", 85, "e"),
            ("ram", "Memory", 110, "e"),
            ("ram_pct", "RAM %", 80, "e"),
            ("threads", "Threads", 75, "e"),
            ("status", "Status", 95, "center"),
            ("path", "Executable", 260, "w"),
        ]
        wrap, self.proc_tree = ct.make_cyber_treeview(table_box, cols, height=10)
        wrap.pack(fill=tk.BOTH, expand=True)

        for cid, _, _, _ in cols:
            self.proc_tree.heading(cid, command=lambda c=cid: self._sort_procs(c))
        self.proc_tree.bind("<<TreeviewSelect>>", lambda _e: self._on_proc_select())

        # Bottom Process Inspector Bar
        insp = tk.Frame(
            pane,
            bg=ct.BG_ELEV,
            highlightbackground=ct.BORDER,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        insp.pack(fill=tk.X, padx=12, pady=(0, 10))

        info_col = tk.Frame(insp, bg=ct.BG_ELEV)
        info_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.insp_title = tk.Label(
            info_col,
            text="INSPECTOR // Select a process above",
            bg=ct.BG_ELEV,
            fg=ct.BLUE,
            font=ct.mono_font(self.root, 8, bold=True),
            anchor="w",
        )
        self.insp_title.pack(fill=tk.X)

        self.insp_detail = tk.Label(
            info_col,
            text="Click any row to inspect its executable path, instance count, or terminate it safely.",
            bg=ct.BG_ELEV,
            fg=ct.TEXT_MUTED,
            font=ct.mono_font(self.root, 8),
            anchor="w",
        )
        self.insp_detail.pack(fill=tk.X, pady=(2, 0))

        act_col = tk.Frame(insp, bg=ct.BG_ELEV)
        act_col.pack(side=tk.RIGHT, padx=(10, 0))

        self.btn_open_exe = ct.CyberButton(act_col, text="OPEN PATH", variant="ghost", command=self._open_selected_exe, padx=8, pady=4, font_size=7)
        self.btn_open_exe.pack(side=tk.LEFT, padx=(0, 5))

        self.btn_copy_proc = ct.CyberButton(act_col, text="COPY", variant="ghost", command=self._copy_selected_proc, padx=8, pady=4, font_size=7)
        self.btn_copy_proc.pack(side=tk.LEFT, padx=(0, 5))

        self.btn_kill_pid = ct.CyberButton(act_col, text="END PID", variant="danger", command=lambda: self._kill_selected(all_instances=False), padx=9, pady=4, font_size=7)
        self.btn_kill_pid.pack(side=tk.LEFT, padx=(0, 5))
        self.hints.bind(self.btn_kill_pid, "End Single PID", "Terminates only the single selected process ID.")

        self.btn_kill_all = ct.CyberButton(act_col, text="END ALL", variant="danger", command=lambda: self._kill_selected(all_instances=True), padx=9, pady=4, font_size=7)
        self.btn_kill_all.pack(side=tk.LEFT)
        self.hints.bind(self.btn_kill_all, "End All Instances", "Terminates every running process sharing the selected executable name.")

    def _build_storage_pane(self) -> None:
        pane = tk.Frame(self.pane_wrap, bg=ct.SURFACE, padx=14, pady=12)
        self.pane_storage = pane

        # Drives section
        tk.Label(
            pane,
            text="MOUNTED STORAGE VOLUMES",
            bg=ct.SURFACE,
            fg=ct.PURPLE_LIGHT,
            font=ct.mono_font(self.root, 8, bold=True),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 8))

        self.drives_container = tk.Frame(pane, bg=ct.SURFACE)
        self.drives_container.pack(fill=tk.X, pady=(0, 14))

        # Per-Core CPU section
        tk.Label(
            pane,
            text="LOGICAL CPU CORE UTILIZATION",
            bg=ct.SURFACE,
            fg=ct.PURPLE_LIGHT,
            font=ct.mono_font(self.root, 8, bold=True),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 8))

        self.cores_container = tk.Frame(pane, bg=ct.BG_ELEV, highlightbackground=ct.BORDER, highlightthickness=1, padx=12, pady=10)
        self.cores_container.pack(fill=tk.BOTH, expand=True)

        if psutil:
            num_cores = psutil.cpu_count(logical=True) or 1
            cols = 4 if num_cores >= 8 else max(2, num_cores)
            for c in range(cols):
                self.cores_container.columnconfigure(c, weight=1, uniform="core")
            for idx in range(num_cores):
                r, c = divmod(idx, cols)
                cell = tk.Frame(self.cores_container, bg=ct.BG_ELEV, padx=6, pady=5)
                cell.grid(row=r, column=c, sticky="ew")
                head = tk.Frame(cell, bg=ct.BG_ELEV)
                head.pack(fill=tk.X)
                tk.Label(head, text=f"CORE {idx:02d}", bg=ct.BG_ELEV, fg=ct.TEXT_MUTED, font=ct.mono_font(self.root, 7, bold=True)).pack(side=tk.LEFT)
                val_lbl = tk.Label(head, text="0.0%", bg=ct.BG_ELEV, fg=ct.BLUE, font=ct.mono_font(self.root, 7, bold=True))
                val_lbl.pack(side=tk.RIGHT)
                bar = tk.Canvas(cell, height=7, bg=ct.INPUT_BG, highlightthickness=0, bd=0)
                bar.pack(fill=tk.X, pady=(3, 0))
                self._core_bars.append((bar, val_lbl))

    def _build_network_pane(self) -> None:
        pane = tk.Frame(self.pane_wrap, bg=ct.SURFACE, padx=12, pady=12)
        self.pane_network = pane

        bar = tk.Frame(pane, bg=ct.SURFACE)
        bar.pack(fill=tk.X, pady=(0, 8))
        tk.Label(
            bar,
            text="LOCAL NETWORK ADAPTERS & TRAFFIC",
            bg=ct.SURFACE,
            fg=ct.PURPLE_LIGHT,
            font=ct.mono_font(self.root, 8, bold=True),
        ).pack(side=tk.LEFT)

        cols = [
            ("iface", "Interface", 220, "w"),
            ("state", "Status", 80, "center"),
            ("ipv4", "IPv4 Address", 145, "w"),
            ("mac", "MAC Address", 160, "w"),
            ("speed", "Link Speed", 100, "e"),
            ("sent", "Total Sent", 115, "e"),
            ("recv", "Total Recv", 115, "e"),
        ]
        wrap, self.net_tree = ct.make_cyber_treeview(pane, cols, height=14)
        wrap.pack(fill=tk.BOTH, expand=True)

    def _show_missing_psutil_banner(self) -> None:
        banner = tk.Frame(
            self._shell,
            bg=ct.ALERT_DIM,
            highlightbackground=ct.ALERT,
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        banner.pack(fill=tk.X, pady=(0, 10))
        tk.Label(
            banner,
            text="MISSING DEPENDENCY: psutil is not installed in this Python environment. Run: pip install psutil",
            bg=ct.ALERT_DIM,
            fg="#fda4af",
            font=ct.mono_font(self.root, 9, bold=True),
        ).pack(anchor="w")

    # -----------------------------------------------------------------------
    # UI Interaction Handlers
    # -----------------------------------------------------------------------

    def _switch_tab(self, key: str) -> None:
        self._active_tab = key
        for p in (self.pane_telemetry, self.pane_storage, self.pane_network):
            p.pack_forget()
        if key == "telemetry":
            self.pane_telemetry.pack(fill=tk.BOTH, expand=True)
        elif key == "storage":
            self.pane_storage.pack(fill=tk.BOTH, expand=True)
        else:
            self.pane_network.pack(fill=tk.BOTH, expand=True)

    def _toggle_pin(self) -> None:
        self._topmost = not self._topmost
        self.root.attributes("-topmost", self._topmost)
        self.pin_btn.set_text("PIN: ON" if self._topmost else "PIN: OFF")
        self.pin_btn.set_variant("active" if self._topmost else "default")
        self.toast.show("Pinned always on top" if self._topmost else "Unpinned", ct.BLUE)

    def _on_rate_change(self, _e=None) -> None:
        chosen = self._refresh_var.get()
        for lbl, ms in self.REFRESH_OPTIONS:
            if lbl == chosen:
                self._refresh_ms = ms
                break
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._refresh_ms == 0:
            self.header.set_status("PAUSED", tone="amber", busy=False)
            self.toast.show("Telemetry paused", ct.AMBER)
        else:
            self.header.set_status("MONITORING", tone="mint", busy=False)
            self.toast.show(f"Refresh rate: {chosen}", ct.BLUE)
            self._poll_stats()

    def _toggle_io_chart(self) -> None:
        if self._io_chart_mode == "net":
            self._io_chart_mode = "disk"
            self.chart_io._name_a = "READ"
            self.chart_io._name_b = "WRITE"
            self.chart_io.data_a = [0.0] * self.chart_io.max_points
            self.chart_io.data_b = [0.0] * self.chart_io.max_points
            self.toast.show("Chart switched to Disk I/O", ct.PURPLE_LIGHT)
        else:
            self._io_chart_mode = "net"
            self.chart_io._name_a = "DOWN"
            self.chart_io._name_b = "UP"
            self.chart_io.data_a = [0.0] * self.chart_io.max_points
            self.chart_io.data_b = [0.0] * self.chart_io.max_points
            self.toast.show("Chart switched to Network I/O", ct.BLUE)

    def _on_proc_filter(self, key: str) -> None:
        self._proc_filter = key
        if key == "top_cpu":
            self._sort_col, self._sort_desc = "cpu", True
        elif key == "top_ram":
            self._sort_col, self._sort_desc = "ram", True
        self._render_process_table()

    def _sort_procs(self, col: str) -> None:
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col = col
            self._sort_desc = col in ("cpu", "ram", "ram_pct", "threads")
        self._render_process_table()

    # -----------------------------------------------------------------------
    # Live Telemetry Polling
    # -----------------------------------------------------------------------

    def _poll_stats(self) -> None:
        if psutil is None or not self.root.winfo_exists():
            return

        now = time.perf_counter()
        dt = max(0.1, now - self._prev_time)
        self._prev_time = now

        # CPU
        per_core = psutil.cpu_percent(interval=None, percpu=True)
        cpu_total = sum(per_core) / max(1, len(per_core))
        freq = psutil.cpu_freq()
        freq_txt = f"{freq.current / 1000:.2f} GHz" if freq and freq.current else ""
        cores_txt = f"{len(per_core)} logical" + (f" @ {freq_txt}" if freq_txt else "")
        self.card_cpu.set(
            f"{cpu_total:.1f}%",
            cores_txt,
            color="alert" if cpu_total >= 85 else "blue",
            alert_hot=(cpu_total >= 85),
        )

        # RAM
        ram = psutil.virtual_memory()
        self.card_ram.set(
            f"{ram.percent:.1f}%",
            f"{_gb(ram.used)} / {_gb(ram.total)}",
            color="alert" if ram.percent >= 85 else "purple",
            alert_hot=(ram.percent >= 85),
        )

        # Disk I/O rate
        cur_disk = psutil.disk_io_counters()
        read_bps = write_bps = 0.0
        if cur_disk and self._prev_disk:
            read_bps = max(0.0, (cur_disk.read_bytes - self._prev_disk.read_bytes) / dt)
            write_bps = max(0.0, (cur_disk.write_bytes - self._prev_disk.write_bytes) / dt)
        self._prev_disk = cur_disk
        self.card_disk.set(
            ct.format_rate(read_bps + write_bps),
            f"R: {ct.format_rate(read_bps)} | W: {ct.format_rate(write_bps)}",
            color="mint",
        )

        # Network I/O rate
        cur_net = psutil.net_io_counters()
        down_bps = up_bps = 0.0
        if cur_net and self._prev_net:
            down_bps = max(0.0, (cur_net.bytes_recv - self._prev_net.bytes_recv) / dt)
            up_bps = max(0.0, (cur_net.bytes_sent - self._prev_net.bytes_sent) / dt)
        self._prev_net = cur_net
        self.card_net.set(
            ct.format_rate(down_bps + up_bps),
            f"↓ {ct.format_rate(down_bps)} | ↑ {ct.format_rate(up_bps)}",
            color="blue",
        )

        # Push Sparklines
        self.chart_cpu_ram.push(cpu_total, ram.percent)
        if self._io_chart_mode == "net":
            self.chart_io.push(down_bps, up_bps, fmt_a=ct.format_rate(down_bps), fmt_b=ct.format_rate(up_bps))
        else:
            self.chart_io.push(read_bps, write_bps, fmt_a=ct.format_rate(read_bps), fmt_b=ct.format_rate(write_bps))

        # Processes
        ncpu = max(1, len(per_core))
        procs: list[dict[str, Any]] = []
        for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "memory_percent", "num_threads", "status", "exe"]):
            try:
                info = p.info
                mem_info = info.get("memory_info")
                rss_mb = (mem_info.rss / (1024 ** 2)) if mem_info else 0.0
                cpu_p = min(100.0, (info.get("cpu_percent") or 0.0) / ncpu)
                procs.append(
                    {
                        "pid": info["pid"],
                        "name": info.get("name") or "Unknown",
                        "cpu": round(cpu_p, 1),
                        "ram_mb": round(rss_mb, 1),
                        "ram_pct": round(info.get("memory_percent") or 0.0, 1),
                        "threads": info.get("num_threads") or 0,
                        "status": (info.get("status") or "").upper(),
                        "exe": info.get("exe") or "",
                    }
                )
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        self._last_procs = procs
        uptime_s = time.time() - psutil.boot_time()
        self.card_up.set(ct.format_uptime(uptime_s), f"{len(procs)} active processes", color="soft")

        self._render_process_table()
        self._update_cores_and_drives(per_core)
        self._update_network_table()

        self._last_snapshot = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "hostname": socket.gethostname(),
            "cpu_percent": round(cpu_total, 1),
            "per_core": per_core,
            "ram_percent": ram.percent,
            "ram_used_gb": round(ram.used / (1024 ** 3), 2),
            "ram_total_gb": round(ram.total / (1024 ** 3), 2),
            "disk_read_bps": round(read_bps, 1),
            "disk_write_bps": round(write_bps, 1),
            "net_down_bps": round(down_bps, 1),
            "net_up_bps": round(up_bps, 1),
            "process_count": len(procs),
            "top_processes": sorted(procs, key=lambda x: x["ram_mb"], reverse=True)[:40],
        }

        if self._refresh_ms > 0:
            self._after_id = self.root.after(self._refresh_ms, self._poll_stats)

    def _render_process_table(self) -> None:
        q = self._search_var.get().strip().lower()
        filtered: list[dict[str, Any]] = []
        for p in self._last_procs:
            if self._proc_filter == "high" and p["cpu"] < 10.0 and p["ram_mb"] < 500.0:
                continue
            if q:
                if q not in p["name"].lower() and q not in str(p["pid"]) and q not in p["exe"].lower():
                    continue
            filtered.append(p)

        key_map = {
            "pid": lambda p: p["pid"],
            "name": lambda p: p["name"].lower(),
            "cpu": lambda p: p["cpu"],
            "ram": lambda p: p["ram_mb"],
            "ram_pct": lambda p: p["ram_pct"],
            "threads": lambda p: p["threads"],
            "status": lambda p: p["status"],
            "path": lambda p: p["exe"].lower(),
        }
        filtered.sort(key=key_map.get(self._sort_col, lambda p: p["ram_mb"]), reverse=self._sort_desc)

        if self._proc_filter in ("top_ram", "top_cpu"):
            display = filtered[:30]
        else:
            display = filtered[:120]

        self.proc_count_lbl.configure(text=f"{len(display)} / {len(self._last_procs)} procs")

        self.proc_tree.delete(*self.proc_tree.get_children())
        for idx, p in enumerate(display):
            tags = ["even" if idx % 2 == 0 else "odd"]
            if p["cpu"] >= 25.0 or p["ram_mb"] >= 1500.0:
                tags.append("alert")
            elif p["cpu"] >= 8.0 or p["ram_mb"] >= 500.0:
                tags.append("purple")
            iid = str(p["pid"])
            self.proc_tree.insert(
                "",
                tk.END,
                iid=iid,
                values=(
                    p["pid"],
                    p["name"],
                    f"{p['cpu']:.1f}%",
                    f"{p['ram_mb']:.1f} MB",
                    f"{p['ram_pct']:.1f}%",
                    p["threads"],
                    p["status"],
                    p["exe"] or "-",
                ),
                tags=tuple(tags),
            )
            if self._selected_pid is not None and p["pid"] == self._selected_pid:
                self.proc_tree.selection_set(iid)

    def _on_proc_select(self) -> None:
        sel = self.proc_tree.selection()
        if not sel:
            return
        try:
            pid = int(sel[0])
        except ValueError:
            return
        self._selected_pid = pid
        match = next((p for p in self._last_procs if p["pid"] == pid), None)
        if not match:
            return
        same_count = sum(1 for p in self._last_procs if p["name"].lower() == match["name"].lower())
        self.insp_title.configure(
            text=f"INSPECTOR // {match['name']}  (PID {pid} • {same_count} instance(s) • CPU {match['cpu']:.1f}% • RAM {match['ram_mb']:.1f} MB)"
        )
        exe_txt = match["exe"] or "Executable path restricted (run as Administrator to view system processes)"
        self.insp_detail.configure(text=exe_txt)
        self.btn_kill_all.set_text(f"END ALL ({same_count})")

    def _selected_proc_obj(self) -> Optional[dict[str, Any]]:
        if self._selected_pid is None:
            return None
        return next((p for p in self._last_procs if p["pid"] == self._selected_pid), None)

    def _open_selected_exe(self) -> None:
        p = self._selected_proc_obj()
        if not p or not p.get("exe"):
            self.toast.show("No executable path available for selected process", ct.AMBER)
            return
        ct.open_in_explorer(p["exe"], select_file=True)

    def _copy_selected_proc(self) -> None:
        p = self._selected_proc_obj()
        if not p:
            return
        txt = f"{p['name']} (PID {p['pid']}) | RAM: {p['ram_mb']} MB | {p['exe']}"
        self.root.clipboard_clear()
        self.root.clipboard_append(txt)
        self.toast.show(f"Copied PID {p['pid']} info", ct.BLUE)

    def _kill_selected(self, all_instances: bool) -> None:
        if psutil is None:
            return
        p = self._selected_proc_obj()
        if not p:
            self.toast.show("Select a process first", ct.AMBER)
            return

        if all_instances:
            targets = [proc for proc in psutil.process_iter(["pid", "name"]) if (proc.info["name"] or "").lower() == p["name"].lower()]
            prompt = f"Force-kill all {len(targets)} instance(s) of '{p['name']}'?"
        else:
            try:
                targets = [psutil.Process(p["pid"])]
            except psutil.NoSuchProcess:
                self.toast.show("Process already exited", ct.AMBER)
                return
            prompt = f"Force-kill '{p['name']}' (PID {p['pid']})?"

        if not messagebox.askyesno("Terminate Process", prompt):
            return

        killed = 0
        errors = []
        for proc in targets:
            try:
                proc.kill()
                killed += 1
            except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
                errors.append(f"PID {proc.pid}: {e}")

        if errors:
            messagebox.showwarning("Partial Termination", "\n".join(errors))
        if killed:
            self.toast.show(f"Terminated {killed} process(es)", ct.ALERT)
            self._selected_pid = None

    # -----------------------------------------------------------------------
    # Storage & Per-Core Visuals
    # -----------------------------------------------------------------------

    def _update_cores_and_drives(self, per_core: list[float]) -> None:
        # Update Per-Core Bars
        for idx, pct in enumerate(per_core):
            if idx >= len(self._core_bars):
                break
            canvas, lbl = self._core_bars[idx]
            color = ct.ALERT if pct >= 85 else (ct.PURPLE_LIGHT if pct >= 55 else ct.BLUE)
            lbl.configure(text=f"{pct:.0f}%", fg=color)
            w = max(10, canvas.winfo_width())
            canvas.delete("all")
            canvas.create_rectangle(0, 0, int(w * min(1.0, pct / 100.0)), 7, fill=color, outline="")

        # Update Drives
        if psutil is None:
            return
        parts = [p for p in psutil.disk_partitions(all=False) if "cdrom" not in p.opts and p.fstype]
        for part in parts:
            dev = part.device
            try:
                usage = psutil.disk_usage(part.mountpoint)
            except PermissionError:
                continue

            if dev not in self._drive_widgets:
                row = tk.Frame(
                    self.drives_container,
                    bg=ct.BG_ELEV,
                    highlightbackground=ct.BORDER,
                    highlightthickness=1,
                    padx=12,
                    pady=8,
                )
                row.pack(fill=tk.X, pady=(0, 6))
                top = tk.Frame(row, bg=ct.BG_ELEV)
                top.pack(fill=tk.X)
                title_lbl = tk.Label(
                    top,
                    text=f"{dev}  [{part.fstype}]",
                    bg=ct.BG_ELEV,
                    fg=ct.BLUE,
                    font=ct.mono_font(self.root, 9, bold=True),
                )
                title_lbl.pack(side=tk.LEFT)
                open_btn = ct.CyberButton(top, text="OPEN", variant="ghost", command=lambda m=part.mountpoint: ct.open_in_explorer(m), padx=7, pady=2, font_size=7)
                open_btn.pack(side=tk.RIGHT, padx=(8, 0))
                stat_lbl = tk.Label(top, text="", bg=ct.BG_ELEV, fg=ct.TEXT_SOFT, font=ct.mono_font(self.root, 8))
                stat_lbl.pack(side=tk.RIGHT)
                bar = tk.Canvas(row, height=8, bg=ct.INPUT_BG, highlightthickness=0, bd=0)
                bar.pack(fill=tk.X, pady=(6, 0))
                self._drive_widgets[dev] = (bar, stat_lbl, title_lbl)

            bar, stat_lbl, _ = self._drive_widgets[dev]
            pct = usage.percent
            color = ct.ALERT if pct >= 90 else (ct.AMBER if pct >= 75 else ct.MINT)
            stat_lbl.configure(text=f"{pct:.1f}% used  •  {_gb(usage.free)} free of {_gb(usage.total)}", fg=color if pct >= 90 else ct.TEXT_SOFT)
            w = max(20, bar.winfo_width())
            bar.delete("all")
            bar.create_rectangle(0, 0, int(w * min(1.0, pct / 100.0)), 8, fill=color, outline="")

    # -----------------------------------------------------------------------
    # Network Interfaces Table
    # -----------------------------------------------------------------------

    def _update_network_table(self) -> None:
        if psutil is None or self._active_tab != "network":
            return
        addrs = psutil.net_if_addrs()
        stats = psutil.net_if_stats()
        io_per_nic = psutil.net_io_counters(pernic=True)

        self.net_tree.delete(*self.net_tree.get_children())
        for idx, (iface, addr_list) in enumerate(sorted(addrs.items())):
            ipv4 = "-"
            mac = "-"
            for a in addr_list:
                if a.family == socket.AF_INET:
                    ipv4 = a.address
                elif getattr(psutil, "AF_LINK", -1) == a.family:
                    mac = a.address
            st = stats.get(iface)
            is_up = bool(st and st.isup)
            speed = f"{st.speed} Mbps" if st and st.speed else "-"
            io = io_per_nic.get(iface)
            sent = ct.format_bytes(io.bytes_sent) if io else "-"
            recv = ct.format_bytes(io.bytes_recv) if io else "-"
            tags = ["even" if idx % 2 == 0 else "odd", "mint" if is_up else "muted"]
            self.net_tree.insert(
                "",
                tk.END,
                values=(iface, "UP" if is_up else "DOWN", ipv4, mac, speed, sent, recv),
                tags=tuple(tags),
            )

    # -----------------------------------------------------------------------
    # Export Snapshot
    # -----------------------------------------------------------------------

    def export_snapshot(self) -> None:
        if not self._last_snapshot:
            self.toast.show("No telemetry data collected yet", ct.AMBER)
            return
        filepath = filedialog.asksaveasfilename(
            title="Export Telemetry Snapshot",
            defaultextension=".json",
            initialfile=f"case_dash_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            filetypes=[("JSON Data", "*.json")],
        )
        if not filepath:
            return
        try:
            Path(filepath).write_text(json.dumps(self._last_snapshot, indent=2), encoding="utf-8")
            self.toast.show(f"Saved {Path(filepath).name}", ct.MINT)
        except OSError as e:
            messagebox.showerror("Export Error", f"Could not write snapshot:\n{e}")


if __name__ == "__main__":
    root = tk.Tk()
    app = DashboardApp(root)
    root.mainloop()
