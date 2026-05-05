
import os
import sys
import time
import json
import ctypes
import shutil
import socket
import threading
import subprocess
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    import psutil
except Exception:
    psutil = None

APP_NAME = "GameLoop Magic Booster"
CONFIG_FILE = os.path.join(os.path.dirname(__file__), "config.json")

GREEN = "#00ff33"
GREEN_DARK = "#064d12"
BG = "#071008"
PANEL = "#0b1610"
TEXT = "#f3fff3"
MUTED = "#a8ffb1"

GAMELOOP_EXE_NAMES = [
    "AndroidEmulatorEx.exe",
    "AndroidEmulator.exe",
    "aow_exe.exe",
    "AppMarket.exe",
    "GameLoop.exe",
    "TGB.exe",
]

COMMON_GAMELOOP_PATHS = [
    r"C:\Program Files\TxGameAssistant\AppMarket\AppMarket.exe",
    r"C:\Program Files (x86)\Tencent\TxGameAssistant\AppMarket\AppMarket.exe",
    r"C:\Program Files\Tencent\TxGameAssistant\AppMarket\AppMarket.exe",
    r"C:\Program Files (x86)\TxGameAssistant\AppMarket\AppMarket.exe",
    r"D:\Program Files\TxGameAssistant\AppMarket\AppMarket.exe",
    r"D:\Program Files (x86)\Tencent\TxGameAssistant\AppMarket\AppMarket.exe",
]

OVERLAY_PROCESS_HINTS = [
    "GameBar.exe",
    "GameBarFTServer.exe",
    "XboxPcApp.exe",
    "Discord.exe",
    "NVIDIA Share.exe",
    "nvcontainer.exe",
    "RadeonSoftware.exe",
]

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False

def run_cmd(cmd, timeout=10):
    try:
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        out = (result.stdout or "") + (result.stderr or "")
        return result.returncode, out.strip()
    except Exception as e:
        return 1, str(e)

def load_config():
    default = {
        "gameloop_path": "",
        "cores": "all",
        "lock_interval": 1.0,
        "silent_mode": True,
        "ultra_stability": True,
        "fps_drop_guard": True,
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                default.update(json.load(f))
        except Exception:
            pass
    return default

def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

def find_gameloop():
    for p in COMMON_GAMELOOP_PATHS:
        if os.path.exists(p):
            return p

    roots = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), "C:\\", "D:\\", "E:\\"]
    names = set(GAMELOOP_EXE_NAMES)
    for root in [r for r in roots if r and os.path.exists(r)]:
        try:
            for dirpath, _, filenames in os.walk(root):
                if len(dirpath.split(os.sep)) > 8:
                    continue
                for fn in filenames:
                    if fn in names:
                        full = os.path.join(dirpath, fn)
                        if "TxGameAssistant" in full or "Tencent" in full or "GameLoop" in full:
                            return full
        except Exception:
            continue
    return ""

def get_cpu_info():
    if psutil:
        physical = psutil.cpu_count(logical=False) or 0
        logical = psutil.cpu_count(logical=True) or os.cpu_count() or 1
        freq = psutil.cpu_freq()
        freq_text = f"{freq.current:.0f} MHz" if freq else "Onbekend"
    else:
        physical = 0
        logical = os.cpu_count() or 1
        freq_text = "Installeer psutil"
    cpu_name = os.environ.get("PROCESSOR_IDENTIFIER", "Onbekende CPU")
    return cpu_name, physical, logical, freq_text

def get_gpu_info():
    if sys.platform != "win32":
        return "Alleen Windows GPU-detectie"
    try:
        code, out = run_cmd('wmic path win32_VideoController get name', timeout=5)
        lines = [x.strip() for x in out.splitlines() if x.strip() and x.strip().lower() != "name"]
        return ", ".join(lines) if lines else "Onbekend"
    except Exception:
        return "Onbekend"

def trim_ram():
    if not psutil:
        return "psutil ontbreekt: pip install psutil"

    count = 0
    errors = 0
    psapi = ctypes.WinDLL("psapi.dll")
    empty_ws = psapi.EmptyWorkingSet
    empty_ws.argtypes = [ctypes.wintypes.HANDLE]
    empty_ws.restype = ctypes.wintypes.BOOL

    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_SET_QUOTA = 0x0100
    PROCESS_VM_READ = 0x0010
    kernel32 = ctypes.WinDLL("kernel32.dll")
    OpenProcess = kernel32.OpenProcess
    OpenProcess.argtypes = [ctypes.wintypes.DWORD, ctypes.wintypes.BOOL, ctypes.wintypes.DWORD]
    OpenProcess.restype = ctypes.wintypes.HANDLE
    CloseHandle = kernel32.CloseHandle

    for proc in psutil.process_iter(["pid", "name"]):
        try:
            pid = proc.info["pid"]
            if pid in (0, 4):
                continue
            h = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA | PROCESS_VM_READ, False, pid)
            if h:
                if empty_ws(h):
                    count += 1
                CloseHandle(h)
        except Exception:
            errors += 1

    return f"RAM working sets getrimd: {count} processen. Fouten/geen toegang: {errors}"

def set_power_mode():
    # Ultimate Performance exists only on some Windows editions. Balanced fallback is not used; High Performance is safer.
    run_cmd("powercfg -duplicatescheme e9a42b02-d5df-448d-aa00-03f14749eb61", timeout=5)
    code, out = run_cmd("powercfg /setactive e9a42b02-d5df-448d-aa00-03f14749eb61", timeout=5)
    if code != 0:
        code, out = run_cmd("powercfg /setactive SCHEME_MIN", timeout=5)
    return "Power mode ingesteld op Ultimate/High Performance."

def network_stability():
    steps = [
        ("DNS cache flush", "ipconfig /flushdns"),
        ("TCP autotuning normal", "netsh int tcp set global autotuninglevel=normal"),
        ("TCP RSS enabled", "netsh int tcp set global rss=enabled"),
        ("TCP timestamps disabled", "netsh int tcp set global timestamps=disabled"),
    ]
    logs = []
    for name, cmd in steps:
        code, out = run_cmd(cmd, timeout=8)
        logs.append(f"{name}: {'OK' if code == 0 else 'Mogelijk admin nodig'}")
    return "\n".join(logs)

def set_gpu_preference(exe_path):
    if not exe_path or not os.path.exists(exe_path):
        return "Geen geldige GameLoop EXE om GPU voorkeur te zetten."
    if sys.platform != "win32":
        return "GPU preference is alleen voor Windows."
    try:
        import winreg
        key_path = r"Software\Microsoft\DirectX\UserGpuPreferences"
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path)
        # GpuPreference=2 means high performance in Windows Graphics Settings.
        winreg.SetValueEx(key, exe_path, 0, winreg.REG_SZ, "GpuPreference=2;")
        winreg.CloseKey(key)
        return "GPU high-performance voorkeur gezet voor GameLoop."
    except Exception as e:
        return f"GPU preference mislukt: {e}"

def apply_to_gameloop_processes(core_indexes=None, priority="high", ultra=True):
    if not psutil:
        return "psutil ontbreekt."
    touched = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            name = proc.info["name"] or ""
            if name.lower() in [x.lower() for x in GAMELOOP_EXE_NAMES] or "aow" in name.lower() or "gameloop" in name.lower():
                p = psutil.Process(proc.info["pid"])
                if core_indexes is not None:
                    p.cpu_affinity(core_indexes)
                if priority == "high":
                    p.nice(psutil.HIGH_PRIORITY_CLASS)
                elif priority == "realtime":
                    # Realtime can freeze systems, so we intentionally do not use it.
                    p.nice(psutil.HIGH_PRIORITY_CLASS)
                if ultra:
                    try:
                        p.ionice(psutil.IOPRIO_HIGH)
                    except Exception:
                        pass
                touched.append(f"{name}({p.pid})")
        except Exception:
            continue
    return "Geoptimaliseerd: " + (", ".join(touched) if touched else "geen actieve GameLoop/AOW processen gevonden")

def lower_overlay_priority():
    if not psutil:
        return "psutil ontbreekt."
    changed = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            name = proc.info["name"] or ""
            if name in OVERLAY_PROCESS_HINTS:
                p = psutil.Process(proc.info["pid"])
                p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                changed.append(name)
        except Exception:
            pass
    return "Overlays/junk stiller gezet: " + (", ".join(sorted(set(changed))) if changed else "niets gevonden")

class BoosterApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.cfg = load_config()
        self.lock_running = False
        self.lock_thread = None

        self.title(APP_NAME)
        self.geometry("1180x720")
        self.minsize(980, 620)
        self.configure(bg=BG)

        self.cpu_name, self.physical_cores, self.logical_cores, self.freq = get_cpu_info()
        self.gpu_name = get_gpu_info()

        self.selected_cores = tk.StringVar(value=str(self.cfg.get("cores", "all")))
        self.gameloop_path = tk.StringVar(value=self.cfg.get("gameloop_path") or find_gameloop())
        self.status = tk.StringVar(value="Klaar. Start als Administrator voor alle tweaks.")
        self.silent_mode = tk.BooleanVar(value=self.cfg.get("silent_mode", True))
        self.ultra = tk.BooleanVar(value=self.cfg.get("ultra_stability", True))
        self.guard = tk.BooleanVar(value=self.cfg.get("fps_drop_guard", True))

        self.make_ui()

    def make_ui(self):
        self.style = ttk.Style(self)
        self.style.theme_use("clam")
        self.style.configure("TFrame", background=BG)
        self.style.configure("Card.TFrame", background=PANEL)
        self.style.configure("TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 11))
        self.style.configure("Title.TLabel", background=BG, foreground=GREEN, font=("Segoe UI", 24, "bold"))
        self.style.configure("CardTitle.TLabel", background=PANEL, foreground=GREEN, font=("Segoe UI", 16, "bold"))
        self.style.configure("Card.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 11))
        self.style.configure("TButton", font=("Segoe UI", 11, "bold"), padding=10)
        self.style.map("TButton", background=[("active", GREEN_DARK)])
        self.style.configure("Magic.TButton", font=("Segoe UI", 18, "bold"), padding=14)
        self.style.configure("TCombobox", fieldbackground="#102015", background="#102015", foreground=TEXT)

        root = ttk.Frame(self)
        root.pack(fill="both", expand=True)

        sidebar = tk.Frame(root, bg="#050b08", width=230)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        logo = tk.Label(sidebar, text="⚡ MAGIC\nBOOSTER", bg="#050b08", fg=GREEN, font=("Segoe UI", 22, "bold"))
        logo.pack(pady=(24, 18))

        buttons = [
            ("🏠  Home Dashboard", self.home_panel),
            ("🧹  RAM Cleaner", self.ram_cleaner),
            ("🌐  Connectivity Fix", self.connectivity_fix),
            ("🖥️  PC Optimize", self.pc_optimize),
            ("🎮  FPS Boost", self.fps_boost),
            ("🖱️  Sensitivity / Input", self.input_boost),
            ("🚀  GameLoop Engine", self.engine_panel),
        ]
        for text, cmd in buttons:
            b = tk.Button(sidebar, text=text, command=cmd, bg="#08a51b", fg="white",
                          activebackground="#16e02e", activeforeground="white", relief="flat",
                          font=("Segoe UI", 11, "bold"), anchor="w", padx=18, pady=12)
            b.pack(fill="x", padx=18, pady=6)

        self.content = tk.Frame(root, bg=BG)
        self.content.pack(side="right", fill="both", expand=True)

        self.footer = tk.Label(self, textvariable=self.status, bg="#020603", fg=MUTED, font=("Segoe UI", 10), anchor="w", padx=12)
        self.footer.pack(side="bottom", fill="x")

        self.home_panel()

    def clear(self):
        for w in self.content.winfo_children():
            w.destroy()

    def card(self, title):
        frame = ttk.Frame(self.content, style="Card.TFrame", padding=18)
        ttk.Label(frame, text=title, style="CardTitle.TLabel").pack(anchor="w", pady=(0, 10))
        return frame

    def log(self, text):
        self.status.set(text)
        try:
            self.output.insert("end", f"{time.strftime('%H:%M:%S')}  {text}\n")
            self.output.see("end")
        except Exception:
            pass

    def home_panel(self):
        self.clear()
        ttk.Label(self.content, text="HOME DASHBOARD", style="Title.TLabel").pack(anchor="w", padx=28, pady=(24, 10))

        grid = tk.Frame(self.content, bg=BG)
        grid.pack(fill="both", expand=True, padx=28, pady=10)

        sys_card = self.card("Systeem informatie")
        sys_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=12)
        for line in [
            f"CPU: {self.cpu_name}",
            f"Physical cores: {self.physical_cores}",
            f"Logical cores: {self.logical_cores}",
            f"CPU frequency: {self.freq}",
            f"GPU: {self.gpu_name}",
            f"Admin mode: {'JA' if is_admin() else 'NEE - start als Administrator'}",
        ]:
            ttk.Label(sys_card, text=line, style="Card.TLabel", wraplength=480).pack(anchor="w", pady=3)

        engine = self.card("GameLoop Engine")
        engine.grid(row=0, column=1, sticky="nsew", padx=(12, 0), pady=12)

        ttk.Label(engine, text="GameLoop/TGB pad:", style="Card.TLabel").pack(anchor="w")
        row = tk.Frame(engine, bg=PANEL)
        row.pack(fill="x", pady=6)
        tk.Entry(row, textvariable=self.gameloop_path, bg="#102015", fg=TEXT, insertbackground=TEXT, relief="flat").pack(side="left", fill="x", expand=True, ipady=8)
        tk.Button(row, text="Zoek", command=self.browse_gameloop, bg="#08a51b", fg="white", relief="flat", padx=12).pack(side="left", padx=8)

        ttk.Label(engine, text="All Cores / CPU affinity voor GameLoop:", style="Card.TLabel").pack(anchor="w", pady=(12, 0))
        choices = ["all"] + [str(i+1) for i in range(max(1, self.logical_cores))]
        ttk.Combobox(engine, values=choices, textvariable=self.selected_cores, state="readonly").pack(fill="x", pady=6)

        for label, var in [
            ("Ultra Stability starten", self.ultra),
            ("FPS drop guard actief houden", self.guard),
            ("Silent mode zodat tool zelf geen lag maakt", self.silent_mode),
        ]:
            tk.Checkbutton(engine, text=label, variable=var, bg=PANEL, fg=TEXT, selectcolor="#102015", activebackground=PANEL, activeforeground=TEXT).pack(anchor="w", pady=3)

        tk.Button(engine, text="✨ MAGIC START", command=self.magic_start, bg="#13d827", fg="white",
                  activebackground="#28ff40", relief="flat", font=("Segoe UI", 20, "bold"), pady=12).pack(fill="x", pady=18)

        out_card = self.card("Live status")
        out_card.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=0, pady=12)
        self.output = tk.Text(out_card, height=10, bg="#040804", fg=MUTED, insertbackground=TEXT, relief="flat", font=("Consolas", 10))
        self.output.pack(fill="both", expand=True)

        grid.columnconfigure(0, weight=1)
        grid.columnconfigure(1, weight=1)
        grid.rowconfigure(1, weight=1)

    def browse_gameloop(self):
        path = filedialog.askopenfilename(title="Kies GameLoop/TGB EXE", filetypes=[("EXE", "*.exe")])
        if path:
            self.gameloop_path.set(path)
            self.save_current_config()

    def save_current_config(self):
        self.cfg.update({
            "gameloop_path": self.gameloop_path.get(),
            "cores": self.selected_cores.get(),
            "silent_mode": self.silent_mode.get(),
            "ultra_stability": self.ultra.get(),
            "fps_drop_guard": self.guard.get(),
        })
        save_config(self.cfg)

    def selected_core_list(self):
        v = self.selected_cores.get()
        if v == "all":
            return None
        n = int(v)
        return list(range(max(1, min(n, self.logical_cores))))

    def ram_cleaner(self):
        self.clear()
        ttk.Label(self.content, text="RAM CLEANER", style="Title.TLabel").pack(anchor="w", padx=28, pady=24)
        c = self.card("Spike clean")
        c.pack(fill="x", padx=28, pady=12)
        ttk.Label(c, text="Trimt working sets van processen. Dit is veilig, maar Windows kan later RAM opnieuw vullen.", style="Card.TLabel").pack(anchor="w")
        tk.Button(c, text="RAM CLEAN", command=lambda: self.log(trim_ram()), bg="#08a51b", fg="white", relief="flat", font=("Segoe UI", 13, "bold"), pady=10).pack(fill="x", pady=14)

    def connectivity_fix(self):
        self.clear()
        ttk.Label(self.content, text="CONNECTIVITY FIX", style="Title.TLabel").pack(anchor="w", padx=28, pady=24)
        c = self.card("Netwerk stabiel houden")
        c.pack(fill="x", padx=28, pady=12)
        ttk.Label(c, text="Flush DNS en zet TCP instellingen naar stabiele gaming defaults.", style="Card.TLabel").pack(anchor="w")
        tk.Button(c, text="NETWORK STABILITY", command=lambda: self.log(network_stability()), bg="#08a51b", fg="white", relief="flat", font=("Segoe UI", 13, "bold"), pady=10).pack(fill="x", pady=14)

    def pc_optimize(self):
        self.clear()
        ttk.Label(self.content, text="PC OPTIMIZE", style="Title.TLabel").pack(anchor="w", padx=28, pady=24)
        c = self.card("Windows Performance")
        c.pack(fill="x", padx=28, pady=12)
        tk.Button(c, text="POWER MODE HIGH PERFORMANCE", command=lambda: self.log(set_power_mode()), bg="#08a51b", fg="white", relief="flat", font=("Segoe UI", 13, "bold"), pady=10).pack(fill="x", pady=8)
        tk.Button(c, text="GPU HIGH-PERFORMANCE VOOR GAMELOOP", command=lambda: self.log(set_gpu_preference(self.gameloop_path.get())), bg="#08a51b", fg="white", relief="flat", font=("Segoe UI", 13, "bold"), pady=10).pack(fill="x", pady=8)

    def fps_boost(self):
        self.clear()
        ttk.Label(self.content, text="FPS BOOST", style="Title.TLabel").pack(anchor="w", padx=28, pady=24)
        c = self.card("FPS Drop Guard")
        c.pack(fill="x", padx=28, pady=12)
        ttk.Label(c, text="Lockt elke seconde GameLoop/AOW affinity en priority opnieuw zolang de guard actief is.", style="Card.TLabel").pack(anchor="w")
        tk.Button(c, text="START FPS DROP GUARD", command=self.start_lock_guard, bg="#08a51b", fg="white", relief="flat", font=("Segoe UI", 13, "bold"), pady=10).pack(fill="x", pady=8)
        tk.Button(c, text="STOP FPS DROP GUARD", command=self.stop_lock_guard, bg="#b00000", fg="white", relief="flat", font=("Segoe UI", 13, "bold"), pady=10).pack(fill="x", pady=8)

    def input_boost(self):
        self.clear()
        ttk.Label(self.content, text="SENSITIVITY / INPUT BOOST", style="Title.TLabel").pack(anchor="w", padx=28, pady=24)
        c = self.card("Mouse & Keyboard Boost")
        c.pack(fill="x", padx=28, pady=12)
        ttk.Label(c, text="Zet Windows muisversnelling uit. Voor beste resultaat: herstart GameLoop na toepassen.", style="Card.TLabel").pack(anchor="w")
        tk.Button(c, text="MOUSE & KEYBOARD BOOST", command=self.apply_input_boost, bg="#08a51b", fg="white", relief="flat", font=("Segoe UI", 13, "bold"), pady=10).pack(fill="x", pady=14)

    def apply_input_boost(self):
        if sys.platform != "win32":
            self.log("Alleen Windows.")
            return
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Mouse", 0, winreg.KEY_SET_VALUE)
            for name, value in [
                ("MouseSpeed", "0"),
                ("MouseThreshold1", "0"),
                ("MouseThreshold2", "0"),
            ]:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
            winreg.CloseKey(key)
            self.log("Mouse acceleration uitgeschakeld. Log uit/in of herstart voor volledig effect.")
        except Exception as e:
            self.log(f"Input boost mislukt: {e}")

    def engine_panel(self):
        self.home_panel()

    def start_gameloop(self):
        path = self.gameloop_path.get().strip('"')
        if not path or not os.path.exists(path):
            path = find_gameloop()
            self.gameloop_path.set(path)
        if path and os.path.exists(path):
            subprocess.Popen([path], cwd=os.path.dirname(path))
            self.log("GameLoop gestart.")
            return True
        self.log("GameLoop niet automatisch gevonden. Kies handmatig de EXE.")
        return False

    def start_lock_guard(self):
        self.save_current_config()
        if self.lock_running:
            self.log("FPS Drop Guard draait al.")
            return
        self.lock_running = True
        self.lock_thread = threading.Thread(target=self.lock_loop, daemon=True)
        self.lock_thread.start()
        self.log("FPS Drop Guard actief: GameLoop/AOW wordt elke 1 sec gelockt.")

    def stop_lock_guard(self):
        self.lock_running = False
        self.log("FPS Drop Guard gestopt.")

    def lock_loop(self):
        while self.lock_running:
            try:
                msg = apply_to_gameloop_processes(self.selected_core_list(), "high", self.ultra.get())
                if not self.silent_mode.get():
                    self.log(msg)
            except Exception as e:
                if not self.silent_mode.get():
                    self.log(f"Guard fout: {e}")
            time.sleep(1.0)

    def magic_start(self):
        self.save_current_config()
        self.log("MAGIC START gestart...")
        if not is_admin():
            self.log("Tip: start als Administrator voor RAM trim, priority en power tweaks.")

        self.log(set_power_mode())
        self.log(set_gpu_preference(self.gameloop_path.get()))
        self.log(network_stability())
        self.log(trim_ram())
        self.log(lower_overlay_priority())

        self.start_gameloop()
        time.sleep(2)
        self.log(apply_to_gameloop_processes(self.selected_core_list(), "high", self.ultra.get()))
        if self.guard.get():
            self.start_lock_guard()
        self.log("MAGIC START klaar: engine + affinity + priority + power + GPU + spike clean + Ultra mode actief.")

if __name__ == "__main__":
    app = BoosterApp()
    app.mainloop()
