"""Muestreo a 1 Hz en un hilo propio. Lo reales: psutil + NVML. Si un sensor no existe se devuelve None (nunca un valor inventado)."""
import threading, time
import psutil

try:
    import pynvml
except Exception:  # pragma: no cover
    pynvml = None

THROTTLE_BITS = {0x4: "límite de potencia (SW)", 0x8: "slowdown HW", 0x20: "térmico (SW)",
                 0x40: "térmico (HW)", 0x80: "power brake HW"}


class Telemetry:
    def __init__(self):
        self.latest: dict = {}
        self._subs, self._stop = [], threading.Event()
        self._gpu = None
        self.gpu_name = self.driver = None
        if pynvml:
            try:
                pynvml.nvmlInit()
                self._gpu = pynvml.nvmlDeviceGetHandleByIndex(0)
                n = pynvml.nvmlDeviceGetName(self._gpu)
                self.gpu_name = n.decode() if isinstance(n, bytes) else n
                d = pynvml.nvmlSystemGetDriverVersion()
                self.driver = d.decode() if isinstance(d, bytes) else d
            except Exception:
                self._gpu = None
        psutil.cpu_percent(percpu=True)
        self._t = threading.Thread(target=self._run, daemon=True)

    def start(self): self._t.start()
    def stop(self): self._stop.set()
    def subscribe(self, fn): self._subs.append(fn)
    def unsubscribe(self, fn):
        if fn in self._subs: self._subs.remove(fn)

    def _gpu_sample(self):
        g = {"gpu_util": None, "gpu_temp": None, "gpu_clock": None, "gpu_mem_gb": None,
             "gpu_power_w": None, "gpu_throttle": []}
        if not self._gpu:
            return g
        try:
            g["gpu_util"] = pynvml.nvmlDeviceGetUtilizationRates(self._gpu).gpu
            g["gpu_temp"] = pynvml.nvmlDeviceGetTemperature(self._gpu, pynvml.NVML_TEMPERATURE_GPU)
            g["gpu_clock"] = pynvml.nvmlDeviceGetClockInfo(self._gpu, pynvml.NVML_CLOCK_GRAPHICS)
            g["gpu_mem_gb"] = pynvml.nvmlDeviceGetMemoryInfo(self._gpu).used / 2**30
            g["gpu_power_w"] = pynvml.nvmlDeviceGetPowerUsage(self._gpu) / 1000
            fn = getattr(pynvml, "nvmlDeviceGetCurrentClocksEventReasons", None) or \
                getattr(pynvml, "nvmlDeviceGetCurrentClocksThrottleReasons", None)
            if fn:
                mask = fn(self._gpu)
                g["gpu_throttle"] = [n for b, n in THROTTLE_BITS.items() if mask & b]
        except Exception:
            pass
        return g

    def _run(self):
        while not self._stop.wait(1.0):
            cores = psutil.cpu_percent(percpu=True)
            vm = psutil.virtual_memory()
            s = {"t": time.time(), "cpu": sum(cores) / len(cores), "cpu_max_core": max(cores),
                 "ram_used_gb": (vm.total - vm.available) / 2**30, "ram_pct": vm.percent, **self._gpu_sample()}
            self.latest = s
            for fn in list(self._subs):
                try: fn(s)
                except Exception: pass
