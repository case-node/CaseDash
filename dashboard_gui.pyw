import tkinter as tk
from tkinter import messagebox, ttk
import psutil

# Dark Cyan Cyberpunk Palette
BG_MAIN = "#080d14"
BG_PANEL = "#0e1724"
BG_INPUT = "#060a10"
CYAN = "#00f0ff"
CYAN_DIM = "#0099aa"
CYAN_HOVER = "#162a3d"
TEXT_MAIN = "#d8f8ff"
TEXT_MUTED = "#6b8b9e"


def gb(bytes_val: int) -> str:
    return f"{bytes_val / (1024 ** 3):.1f} GB"


class DashboardApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("CASE DASH // SYSTEM MONITOR")
        self.root.geometry("560x600")
        self.root.minsize(500, 520)
        self.root.configure(bg=BG_MAIN)

        self.topmost_var = tk.BooleanVar(value=False)

        self._setup_styles()
        self._build_ui()
        self._update_stats()

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=BG_MAIN)
        style.configure(
            "Cyber.TLabelframe",
            background=BG_PANEL,
            bordercolor=CYAN_DIM,
            borderwidth=1,
        )
        style.configure(
            "Cyber.TLabelframe.Label",
            background=BG_MAIN,
            foreground=CYAN,
            font=("Consolas", 10, "bold"),
        )
        style.configure(
            "Cyber.Horizontal.TProgressbar",
            troughcolor=BG_INPUT,
            background=CYAN,
            bordercolor=CYAN_DIM,
            lightcolor=CYAN,
            darkcolor=CYAN_DIM,
        )
        style.configure(
            "Cyber.TCheckbutton",
            background=BG_MAIN,
            foreground=TEXT_MAIN,
            font=("Consolas", 9),
            indicatorcolor=BG_INPUT,
            indicatorrelief=tk.FLAT,
        )
        style.map(
            "Cyber.TCheckbutton",
            background=[("active", BG_MAIN)],
            foreground=[("active", CYAN)],
            indicatorcolor=[("selected", CYAN)],
        )
        style.configure(
            "Cyber.TButton",
            background=BG_PANEL,
            foreground=CYAN,
            bordercolor=CYAN,
            borderwidth=1,
            font=("Consolas", 9, "bold"),
            padding=(8, 5),
        )
        style.map(
            "Cyber.TButton",
            background=[("active", CYAN_HOVER)],
            foreground=[("active", "#ffffff")],
        )
        style.configure(
            "Treeview",
            background=BG_INPUT,
            foreground=TEXT_MAIN,
            fieldbackground=BG_INPUT,
            font=("Consolas", 9),
            rowheight=22,
        )
        style.configure(
            "Treeview.Heading",
            background=BG_PANEL,
            foreground=CYAN,
            font=("Consolas", 9, "bold"),
        )
        style.map("Treeview", background=[("selected", CYAN_HOVER)], foreground=[("selected", CYAN)])

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=14)
        main.pack(fill=tk.BOTH, expand=True)

        # Header
        header = ttk.Frame(main)
        header.pack(fill=tk.X, pady=(0, 10))

        tk.Label(
            header,
            text="CASE DASH // LIVE TELEMETRY",
            bg=BG_MAIN,
            fg=CYAN,
            font=("Consolas", 13, "bold"),
        ).pack(side=tk.LEFT)

        ttk.Checkbutton(
            header,
            text="Always on Top",
            variable=self.topmost_var,
            style="Cyber.TCheckbutton",
            command=lambda: self.root.attributes("-topmost", self.topmost_var.get()),
        ).pack(side=tk.RIGHT)

        # CPU & RAM
        sys_frame = ttk.LabelFrame(main, text=" CPU & MEMORY ", style="Cyber.TLabelframe", padding=10)
        sys_frame.pack(fill=tk.X, pady=(0, 10))

        self.cpu_label = tk.Label(sys_frame, text="CPU: --%", bg=BG_PANEL, fg=TEXT_MAIN, font=("Consolas", 10))
        self.cpu_label.pack(anchor=tk.W)
        self.cpu_bar = ttk.Progressbar(sys_frame, style="Cyber.Horizontal.TProgressbar", maximum=100)
        self.cpu_bar.pack(fill=tk.X, pady=(2, 8))

        self.ram_label = tk.Label(sys_frame, text="RAM: --%", bg=BG_PANEL, fg=TEXT_MAIN, font=("Consolas", 10))
        self.ram_label.pack(anchor=tk.W)
        self.ram_bar = ttk.Progressbar(sys_frame, style="Cyber.Horizontal.TProgressbar", maximum=100)
        self.ram_bar.pack(fill=tk.X, pady=(2, 2))

        # Drives
        drive_frame = ttk.LabelFrame(main, text=" STORAGE ", style="Cyber.TLabelframe", padding=10)
        drive_frame.pack(fill=tk.X, pady=(0, 10))

        self.drive_label = tk.Label(
            drive_frame, text="Scanning drives...", bg=BG_PANEL, fg=TEXT_MAIN, font=("Consolas", 9), justify=tk.LEFT
        )
        self.drive_label.pack(anchor=tk.W)

        # Top Processes
        proc_frame = ttk.LabelFrame(main, text=" TOP MEMORY PROCESSES ", style="Cyber.TLabelframe", padding=8)
        proc_frame.pack(fill=tk.BOTH, expand=True)

        cols = ("pid", "name", "ram")
        self.tree = ttk.Treeview(proc_frame, columns=cols, show="headings", height=10)
        self.tree.heading("pid", text="PID")
        self.tree.heading("name", text="Process")
        self.tree.heading("ram", text="Memory (MB)")
        self.tree.column("pid", width=70, anchor=tk.CENTER)
        self.tree.column("name", width=280, anchor=tk.W)
        self.tree.column("ram", width=110, anchor=tk.E)
        self.tree.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

        ttk.Button(
            proc_frame, text="[ END SELECTED PROCESS ]", style="Cyber.TButton", command=self.kill_selected
        ).pack(fill=tk.X)

    def kill_selected(self):
        selected = self.tree.selection()
        if not selected:
            return
        name = self.tree.item(selected[0], "values")[1]

        matching = [
            p for p in psutil.process_iter(["pid", "name"])
            if (p.info["name"] or "").lower() == name.lower()
        ]
        count = len(matching)

        if messagebox.askyesno(
            "End Task",
            f"Force-kill all {count} instance(s) of {name}?",
        ):
            errors = []
            for proc in matching:
                try:
                    proc.kill()
                except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
                    errors.append(f"PID {proc.pid}: {e}")
            if errors:
                messagebox.showwarning(
                    "Partial Error",
                    "Some processes couldn't be closed:\n" + "\n".join(errors),
                )

    def _update_stats(self):
        # CPU & RAM
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory()
        self.cpu_label.config(text=f"CPU: {cpu:.1f}%")
        self.cpu_bar["value"] = cpu
        self.ram_label.config(text=f"RAM: {ram.percent:.1f}%  ({gb(ram.used)} / {gb(ram.total)})")
        self.ram_bar["value"] = ram.percent

        # Drives
        drive_lines = []
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in part.opts or not part.fstype:
                continue
            try:
                usage = psutil.disk_usage(part.mountpoint)
                drive_lines.append(
                    f"{part.device:<5} {usage.percent:>5.1f}% used  |  {gb(usage.free)} free of {gb(usage.total)}"
                )
            except PermissionError:
                continue
        self.drive_label.config(text="\n".join(drive_lines) or "No drives found.")

        # Top 10 Processes by RAM
        procs = []
        for p in psutil.process_iter(["pid", "name", "memory_info"]):
            try:
                mem_mb = p.info["memory_info"].rss / (1024 ** 2)
                procs.append((mem_mb, p.info["pid"], p.info["name"] or "Unknown"))
            except (psutil.NoSuchProcess, psutil.AccessDenied, AttributeError):
                continue

        procs.sort(reverse=True)
        selected_pid = None
        if self.tree.selection():
            selected_pid = self.tree.item(self.tree.selection()[0], "values")[0]

        self.tree.delete(*self.tree.get_children())
        for mem_mb, pid, name in procs[:10]:
            iid = self.tree.insert("", tk.END, values=(pid, name, f"{mem_mb:.1f} MB"))
            if str(pid) == str(selected_pid):
                self.tree.selection_set(iid)

        self.root.after(1500, self._update_stats)


if __name__ == "__main__":
    root = tk.Tk()
    app = DashboardApp(root)
    root.mainloop()
