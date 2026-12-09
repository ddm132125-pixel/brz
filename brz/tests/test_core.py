import os, sys, tempfile, json, ctypes
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["BRZ_DATA_DIR"] = tempfile.mkdtemp()
from brz.core.changes import Change, register, REGISTRY
from brz.core.journal import ChangeManager
from brz.core import benchmark, presentmon, diagnostics, winapi, booster

STATE = {"v": "original"}

@register
class Fake(Change):
    kind = "fake"
    def describe(self): return "fake"
    def capture(self): return {"v": STATE["v"]}
    def apply(self):
        STATE["v"] = "modificado"
        if self.params.get("boom"): raise RuntimeError("fallo parcial")
    def revert(self): STATE["v"] = self.original["v"]
    def verify_reverted(self): return STATE["v"] == self.original["v"] and not self.params.get("lie")

def test_apply_restore():
    m = ChangeManager(log=lambda s: None)
    assert m.apply(Fake()) and STATE["v"] == "modificado"
    assert all(r["ok"] for r in m.restore_all()) and STATE["v"] == "original" and not m.changes

def test_partial_failure_reverts():
    m = ChangeManager(log=lambda s: None)
    assert not m.apply(Fake({"boom": 1})) and STATE["v"] == "original" and not m.changes

def test_verify_failure_detected():
    m = ChangeManager(log=lambda s: None)
    m.apply(Fake({"lie": 1}))
    r = m.restore_all()
    assert not r[0]["ok"] and m.changes  # se conserva para reintento

def test_crash_recovery():
    m = ChangeManager(log=lambda s: None); m.apply(Fake()); assert STATE["v"] == "modificado"
    m2 = ChangeManager(log=lambda s: None)       # "nuevo proceso" lee el diario
    assert m2.load_leftovers() == 1
    assert all(r["ok"] for r in m2.restore_all()) and STATE["v"] == "original"

def test_devmode_size():
    assert ctypes.sizeof(winapi.DEVMODEW) == 220

def test_presentmon_parse():
    p = Path(tempfile.mkdtemp()) / "x.csv"
    p.write_text("Application,FrameTime\n" + "\n".join(["a,6.0"] * 197 + ["a,30.0"] * 3))
    s = presentmon.parse_csv(str(p)); assert 150 < s["avg_fps"] < 170 and s["stutters"] == 3 and s["low1_fps"] < 40

def test_compare_noise():
    a = {"summary": {"cpu": {"mean": 30, "std": 5}}, "presentmon": None}
    b = {"summary": {"cpu": {"mean": 31, "std": 5}}, "presentmon": None}
    assert "ruido" in benchmark.compare(a, b)[0][4]

def test_bottleneck():
    mk = lambda g, c, m: [{"gpu_util": g, "cpu": c, "cpu_max_core": m, "gpu_throttle": []}] * 20
    assert "GPU" in diagnostics.analyze_bottleneck(mk(98, 40, 60)).split("\n")[1]
    assert "CPU" in diagnostics.analyze_bottleneck(mk(60, 30, 99)).split("\n")[1]

def test_protection():
    for n in ("obs64.exe", "Discord.exe", "MsMpEng.exe", "audiodg.exe", "NVDisplay.Container.exe", "GigabyteControlCenter.exe"):
        assert booster.is_protected(n, None), n
    assert not booster.is_protected("OneDrive.exe", r"C:\Users\x\OneDrive.exe")
