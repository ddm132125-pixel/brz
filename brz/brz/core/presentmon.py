"""FPS/frametimes reales vía PresentMon 2.x (Intel, opcional; el usuario lo descarga y configura la ruta).
La app NO instala nada. PresentMon usa ETW (no inyecta DLLs), apto con EasyAntiCheat."""
import csv, subprocess, sys, tempfile, time, os

CREATE_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def parse_csv(path):
    ft, col = [], None
    try:
        with open(path, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                if col is None:
                    col = next((c for c in ("FrameTime", "MsBetweenPresents", "msBetweenPresents") if c in row), None)
                    if col is None:
                        return None
                try: v = float(row[col])
                except (ValueError, TypeError): continue
                if v > 0: ft.append(v)
    except OSError:
        return None
    if len(ft) < 30:
        return None
    s, n = sorted(ft), len(ft)
    med, p99 = s[n // 2], s[min(n - 1, int(n * 0.99))]
    return {"frames": n, "avg_fps": 1000 * n / sum(ft), "low1_fps": 1000 / p99, "p99_ms": p99,
            "median_ms": med, "stutters": sum(1 for x in ft if x > 2 * med)}


class PresentMon:
    def __init__(self, exe, process_name):
        self.exe, self.proc_name = exe, process_name
        self.csv = os.path.join(tempfile.gettempdir(), f"brz_pm_{int(time.time())}.csv")
        self.p = None

    def start(self):
        try:
            self.p = subprocess.Popen([self.exe, "--process_name", self.proc_name, "--output_file", self.csv,
                                       "--stop_existing_session", "--no_console_stats"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                      creationflags=CREATE_NO_WINDOW)
            time.sleep(1.5)
            if self.p.poll() is not None:
                return False, "PresentMon terminó al iniciar (¿versión 2.x? ¿ejecutando como administrador?)"
            return True, "ok"
        except OSError as e:
            return False, str(e)

    def stop(self):
        if self.p and self.p.poll() is None:
            self.p.terminate()
            try: self.p.wait(5)
            except subprocess.TimeoutExpired: self.p.kill()
        return parse_csv(self.csv)
