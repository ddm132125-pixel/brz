import os, json
from pathlib import Path

def data_dir() -> Path:
    env = os.environ.get("BRZ_DATA_DIR")
    if env:
        d = Path(env)
    elif os.environ.get("APPDATA"):
        d = Path(os.environ["APPDATA"]) / "BRZGameOptimizer"
    else:
        d = Path.home() / ".brz_game_optimizer"
    d.mkdir(parents=True, exist_ok=True)
    return d

DEFAULT_SETTINGS = {
    # Solo estos procesos pueden SUSPENDERSE (lista editable). Todo lo demás, a lo sumo, baja de prioridad.
    "suspend_allow": ["onedrive.exe", "dropbox.exe", "googledrivefs.exe", "widgets.exe",
                      "phoneexperiencehost.exe", "yourphone.exe"],
    "excluded": [],            # procesos que el usuario desmarcó (nunca se tocan)
    "auto_arm": False,         # armar el booster solo al detectar Fortnite
    "require_ac": True,        # exigir cargador (laptop)
    "presentmon_path": "",     # PresentMon 2.x opcional para FPS/frametimes
    "bench_seconds": 60,
}

def load_settings() -> dict:
    p = data_dir() / "settings.json"
    s = dict(DEFAULT_SETTINGS)
    try:
        s.update(json.loads(p.read_text(encoding="utf-8")))
    except Exception:
        pass
    return s

def save_settings(s: dict):
    (data_dir() / "settings.json").write_text(json.dumps(s, indent=2), encoding="utf-8")
