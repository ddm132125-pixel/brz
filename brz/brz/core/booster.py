import os, threading, time
from dataclasses import dataclass
import psutil
from .changes import PowerPlanChange, ProcessTuning, SuspendChange

GAME_EXE = "fortniteclient-win64-shipping.exe"

# Nunca se tocan (coincidencia exacta o por fragmento). Prioriza seguridad, audio, drivers, anti-cheat, streaming y trabajo/estudio.
PROTECTED_EXACT = {"system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "winlogon.exe", "services.exe",
                   "lsass.exe", "svchost.exe", "dwm.exe", "explorer.exe", "sihost.exe", "ctfmon.exe",
                   "fontdrvhost.exe", "taskhostw.exe", "runtimebroker.exe", "searchhost.exe", "shellhost.exe",
                   "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe",
                   "python.exe", "pythonw.exe", "brzgameoptimizer.exe"}
PROTECTED_KEYWORDS = ("nvidia", "nvcontainer", "nvdisplay", "amd", "radeon", "realtek", "rtk", "nahimic", "gigabyte",
                      "gcc", "easyanticheat", "eac", "battleye", "defender", "msmpeng", "nissrv", "securityhealth",
                      "antimalware", "audio", "obs", "discord", "epic", "fortnite", "steam", "vpn", "zoom", "teams",
                      "slack", "spotify", "vlc", "media", "wacom", "logi", "razer", "corsair", "update", "msiexec")


@dataclass
class Candidate:
    pid: int
    name: str
    create_time: float
    cpu: float
    rss_mb: float
    disk_mbps: float
    action: str       # suspend | deprioritize | info
    reason: str


def find_game():
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() == GAME_EXE:
            return p
    return None


def on_ac():
    b = psutil.sensors_battery()
    return b is None or bool(b.power_plugged)


def is_protected(name, exe):
    n = name.lower()
    if n in PROTECTED_EXACT or any(k in n for k in PROTECTED_KEYWORDS):
        return True
    win = os.environ.get("SystemRoot", r"C:\Windows").lower()
    return bool(exe) and exe.lower().startswith(win)


def scan(settings) -> list[Candidate]:
    me, ncpu = os.getpid(), psutil.cpu_count() or 1
    allow = {n.lower() for n in settings.get("suspend_allow", [])}
    excluded = {n.lower() for n in settings.get("excluded", [])}
    try: user = psutil.Process().username()
    except Exception: user = None
    procs, io0 = [], {}
    for p in psutil.process_iter(["pid", "name", "exe", "username", "create_time"]):
        if p.info["pid"] in (0, 4, me) or not p.info["name"] or p.info["username"] != user:
            continue
        procs.append(p)
        try:
            p.cpu_percent(None)
            io = p.io_counters(); io0[p.pid] = io.read_bytes + io.write_bytes
        except Exception:
            pass
    time.sleep(1.0)
    out = []
    for p in procs:
        try:
            name = p.info["name"]
            if is_protected(name, p.info["exe"]) or name.lower() in excluded:
                continue
            cpu = p.cpu_percent(None) / ncpu
            rss = p.memory_info().rss / 2**20
            try:
                io = p.io_counters(); disk = (io.read_bytes + io.write_bytes - io0.get(p.pid, 0)) / 2**20
            except Exception:
                disk = 0.0
            if name.lower() in allow:
                a, r = "suspend", "en la lista de suspensión (segundo plano no esencial)"
            elif cpu >= 1.0 or disk >= 1.0:
                a, r = "deprioritize", f"consume CPU {cpu:.1f}% / disco {disk:.1f} MB/s → prioridad baja + EcoQoS"
            elif rss >= 500:
                a, r = "info", f"usa {rss:.0f} MB de RAM; no se toca (no se recorta memoria: sería placebo)"
            else:
                continue
            out.append(Candidate(p.pid, name, p.info["create_time"], cpu, rss, disk, a, r))
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return sorted(out, key=lambda c: (c.action != "suspend", -c.cpu, -c.rss_mb))


class Booster:
    """Estados: IDLE → ARMED (esperando Fortnite) → ACTIVE (cambios aplicados) → IDLE (tras restaurar y verificar)."""

    def __init__(self, manager, settings, emit=print):
        self.m, self.s, self.emit = manager, settings, emit
        self.state, self.game_pid = "IDLE", None
        self.lock = threading.RLock()
        self._seen_since, self._manual_stop = None, False
        self._stop = threading.Event()
        self.last_restore: list[dict] = []
        self._t = threading.Thread(target=self._loop, daemon=True)

    def start_watcher(self): self._t.start()
    def shutdown(self): self._stop.set()

    def _loop(self):
        while not self._stop.wait(2.0):
            try: self._tick()
            except Exception as e: self.emit(f"[watcher] {e}")

    def _tick(self):
        g = find_game()
        with self.lock:
            if not g: self._manual_stop = False
            if self.state == "IDLE" and g and self.s.get("auto_arm") and not self._manual_stop:
                self.state, self._seen_since = "ARMED", time.time()
                self.emit("Fortnite detectado: Game Booster armado automáticamente")
            if self.state == "ARMED":
                if not g: self._seen_since = None
                elif time.time() - (self._seen_since or time.time()) >= 8:   # deja terminar de cargar a EAC/juego
                    self._activate(g)
            elif self.state == "ACTIVE" and (not g or g.pid != self.game_pid):
                self.emit("Fortnite se cerró: restaurando todo…")
                self._restore_locked()

    def boost(self):
        with self.lock:
            if self.state != "IDLE": return False
            if self.s.get("require_ac") and not on_ac():
                self.emit("Conecta el cargador: en batería el plan de alto rendimiento no es recomendable.")
                return False
            self._manual_stop = False
            g = find_game()
            if g: self._activate(g)
            else:
                self.state, self._seen_since = "ARMED", None
                self.emit("Booster armado: se aplicará cuando Fortnite esté ejecutándose.")
            return True

    def _activate(self, g):
        self.emit("Aplicando optimizaciones temporales…")
        self.m.apply(PowerPlanChange())
        self.m.apply(ProcessTuning({"pid": g.pid, "create_time": g.create_time(), "name": g.name(),
                                    "priority": "HIGH", "throttle": "off"}))
        for c in scan(self.s):
            base = {"pid": c.pid, "create_time": c.create_time, "name": c.name}
            if c.action == "suspend":
                self.m.apply(SuspendChange(base))
            elif c.action == "deprioritize":
                self.m.apply(ProcessTuning({**base, "priority": "BELOW_NORMAL", "throttle": "on"}))
        self.state, self.game_pid = "ACTIVE", g.pid
        ok = sum(1 for c in self.m.changes if c.state == "applied")
        self.emit(f"Game Booster ACTIVO: {ok} cambios aplicados y registrados.")

    def restore(self):
        with self.lock:
            if self.state in ("ACTIVE", "ARMED") and find_game():
                self._manual_stop = True
            return self._restore_locked()

    def _restore_locked(self):
        res = self.m.restore_all()
        self.state, self.game_pid, self._seen_since = "IDLE", None, None
        self.last_restore = res
        bad = [r for r in res if not r["ok"]]
        self.emit(f"Restauración: {len(res) - len(bad)}/{len(res)} verificados" + (f", {len(bad)} CON ERROR" if bad else " ✔"))
        return res
