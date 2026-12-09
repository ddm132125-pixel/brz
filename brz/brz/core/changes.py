"""Cada cambio sabe: capturar su estado original, aplicarse, revertirse y VERIFICAR que se revirtió."""
import re, subprocess, sys
import psutil
from . import winapi

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
REGISTRY = {}


class ChangeError(Exception):
    pass


def register(cls):
    REGISTRY[cls.kind] = cls
    return cls


class Change:
    kind = "base"

    def __init__(self, params=None, original=None, state="pending", detail=""):
        self.params, self.original, self.state, self.detail = params or {}, original, state, detail

    def capture(self): raise NotImplementedError
    def apply(self): raise NotImplementedError
    def revert(self): raise NotImplementedError
    def verify_reverted(self) -> bool: raise NotImplementedError
    def describe(self) -> str: return self.kind

    def to_dict(self):
        return {"kind": self.kind, "params": self.params, "original": self.original,
                "state": self.state, "detail": self.detail}

    @staticmethod
    def from_dict(d):
        return REGISTRY[d["kind"]](d["params"], d["original"], d["state"], d.get("detail", ""))


# ---------------- Plan de energía ----------------
HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
GUID_RE = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")


def _powercfg(*args):
    r = subprocess.run(["powercfg", *args], capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
    if r.returncode != 0:
        raise ChangeError(f"powercfg {' '.join(args)}: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


def active_scheme():
    out = _powercfg("/getactivescheme")
    m = GUID_RE.search(out)
    if not m:
        raise ChangeError("No se pudo leer el plan activo")
    return m.group(0).lower(), out.strip()


@register
class PowerPlanChange(Change):
    """Cambia al plan 'Alto rendimiento' (o clona 'Máximo rendimiento' si no existe) y restaura el original.
    Por qué: evita que el plan equilibrado baje frecuencias/estacione núcleos con carga irregular de juego.
    Verificación: powercfg /getactivescheme antes y después."""
    kind = "power_plan"

    def describe(self): return "Plan de energía → rendimiento"

    def capture(self):
        guid, text = active_scheme()
        return {"guid": guid, "text": text}

    def apply(self):
        cur = self.original["guid"]
        if cur in (HIGH, ULTIMATE):
            self.params["note"] = "ya estaba en un plan de alto rendimiento"
            return
        target = HIGH if HIGH in _powercfg("/list").lower() else None
        if not target:
            m = GUID_RE.search(_powercfg("-duplicatescheme", ULTIMATE))
            if not m:
                raise ChangeError("No se pudo crear el plan Máximo rendimiento")
            target = m.group(0).lower()
            self.params["created"] = target
        _powercfg("/setactive", target)
        self.params["target"] = target

    def revert(self):
        _powercfg("/setactive", self.original["guid"])
        if self.params.get("created"):
            _powercfg("/delete", self.params["created"])

    def verify_reverted(self):
        if active_scheme()[0] != self.original["guid"]:
            return False
        c = self.params.get("created")
        return not (c and c in _powercfg("/list").lower())


# ---------------- Prioridad / EcoQoS de un proceso ----------------
def _prio(name):
    return getattr(psutil, name + "_PRIORITY_CLASS")


@register
class ProcessTuning(Change):
    """Prioridad de clase + EcoQoS (PROCESS_POWER_THROTTLING). Fortnite: HIGH y sin throttling;
    procesos de fondo: BELOW_NORMAL + EcoQoS (pierden CPU frente al juego sin dejar de funcionar)."""
    kind = "process_tuning"

    def describe(self):
        p = self.params
        return f"{p.get('name')} (PID {p.get('pid')}): prioridad {p.get('priority')}, EcoQoS {p.get('throttle')}"

    def _proc(self):
        p = psutil.Process(self.params["pid"])
        if abs(p.create_time() - self.params["create_time"]) > 1.0:
            raise psutil.NoSuchProcess(self.params["pid"])  # PID reutilizado por otro proceso
        return p

    def capture(self):
        p = self._proc()
        return {"priority": p.nice(), "throttle": winapi.get_power_throttling(p.pid)}

    def apply(self):
        p = self._proc()
        if self.params.get("priority"):
            p.nice(_prio(self.params["priority"]))
        if self.params.get("throttle"):
            winapi.set_power_throttling(p.pid, winapi.PPT_EXECUTION_SPEED,
                                        winapi.PPT_EXECUTION_SPEED if self.params["throttle"] == "on" else 0)

    def revert(self):
        try:
            p = self._proc()
        except psutil.NoSuchProcess:
            self.detail = "el proceso ya terminó (nada que restaurar)"
            return
        p.nice(self.original["priority"])
        if self.original.get("throttle") is not None:
            winapi.set_power_throttling(p.pid, *self.original["throttle"])

    def verify_reverted(self):
        try:
            p = self._proc()
        except psutil.NoSuchProcess:
            return True
        ok = p.nice() == self.original["priority"]
        if self.original.get("throttle") is not None:
            ok = ok and winapi.get_power_throttling(p.pid) == self.original["throttle"]
        return ok


@register
class SuspendChange(Change):
    """Suspende un proceso (NtSuspendProcess vía psutil) y lo reanuda. Solo para procesos de la lista permitida."""
    kind = "suspend"

    def describe(self): return f"Suspender {self.params.get('name')} (PID {self.params.get('pid')})"

    def _proc(self):
        p = psutil.Process(self.params["pid"])
        if abs(p.create_time() - self.params["create_time"]) > 1.0:
            raise psutil.NoSuchProcess(self.params["pid"])
        return p

    def capture(self):
        p = self._proc()
        if p.status() == psutil.STATUS_STOPPED:
            raise ChangeError("ya estaba suspendido por otra herramienta; no se toca")
        return {"status": p.status()}

    def apply(self): self._proc().suspend()

    def revert(self):
        try:
            self._proc().resume()
        except psutil.NoSuchProcess:
            self.detail = "el proceso ya terminó"

    def verify_reverted(self):
        try:
            return self._proc().status() != psutil.STATUS_STOPPED
        except psutil.NoSuchProcess:
            return True
