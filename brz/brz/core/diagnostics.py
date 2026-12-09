import os, re, statistics
import psutil
from . import winapi
from .changes import active_scheme, HIGH, ULTIMATE


def _reg(hive, path, name):
    try:
        import winreg
        with winreg.OpenKey(getattr(winreg, hive), path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except Exception:
        return None


def system_checks(tel):
    """Lista de (comprobación, valor, estado[ok|warn|info], nota). Solo LECTURA: nada se modifica."""
    r = []
    try:
        g, t = active_scheme()
        ok = g in (HIGH, ULTIMATE)
        r.append(("Plan de energía activo", t.split("(")[-1].strip(") "), "ok" if ok else "info",
                  "El Game Booster lo cambia temporalmente a alto rendimiento y lo restaura."))
    except Exception as e:
        r.append(("Plan de energía activo", f"error: {e}", "warn", ""))
    b = psutil.sensors_battery()
    r.append(("Alimentación", "cargador" if (b is None or b.power_plugged) else "batería",
              "ok" if (b is None or b.power_plugged) else "warn", "En batería el portátil limita CPU/GPU; juega siempre con cargador."))
    dm = winapi.display_mode()
    if dm:
        r.append(("Pantalla", f"{dm[0]}x{dm[1]} @ {dm[2]} Hz", "ok" if dm[2] >= 144 else "warn",
                  "Debería ser 165 Hz (Configuración > Pantalla > Pantalla avanzada). Windows a veces lo deja en 60 Hz."))
    gm = _reg("HKEY_CURRENT_USER", r"Software\Microsoft\GameBar", "AutoGameModeEnabled")
    r.append(("Modo Juego de Windows", "activado" if gm in (None, 1) else "desactivado", "ok" if gm in (None, 1) else "warn",
              "Recomendado ACTIVADO: Windows evita tareas en segundo plano (p. ej. Windows Update) durante el juego."))
    hags = _reg("HKEY_LOCAL_MACHINE", r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode")
    r.append(("Programación de GPU acelerada (HAGS)", {2: "activada", 1: "desactivada"}.get(hags, "desconocido"), "info",
              "Solo informativo: cambiarlo exige reinicio (no es temporal) y su efecto depende del juego. Compáralo con el benchmark A/B si quieres."))
    dvr = _reg("HKEY_CURRENT_USER", r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled")
    r.append(("Captura en segundo plano (Xbox Game Bar)", "activada" if dvr else "desactivada/no definida",
              "warn" if dvr else "ok", "Si no la usas, desactívala tú en Configuración > Juegos > Capturas. (OBS no depende de esto.)"))
    ma = winapi.mouse_accel()
    if ma:
        r.append(("Precisión del puntero (aceleración)", "activada" if ma[0] else "desactivada", "info",
                  "Fortnite usa entrada RAW: esta opción no afecta la mira en partida, solo el cursor en menús. Por eso la app no la toca."))
    tr = winapi.timer_resolution_ms()
    if tr:
        r.append(("Resolución del temporizador", f"{tr:.2f} ms", "info",
                  "Solo lectura. En Windows 11 es por-proceso; forzarla globalmente es placebo y sube el consumo, por eso no se modifica."))
    if tel.gpu_name:
        r.append(("GPU NVIDIA", f"{tel.gpu_name} · driver {tel.driver}", "ok", ""))
    else:
        r.append(("GPU NVIDIA", "NVML no disponible", "warn", "Instala/actualiza el driver NVIDIA; sin NVML no hay métricas de GPU."))
    r.append(("Privilegios", "administrador" if winapi.is_admin() else "usuario estándar",
              "ok" if winapi.is_admin() else "warn", "PresentMon y algunos cambios necesitan ejecutar como administrador."))
    return r


def analyze_bottleneck(samples):
    """Heurística explicada (no un veredicto absoluto). Úsala MIENTRAS juegas."""
    if len(samples) < 10:
        return "Muestras insuficientes (mínimo 10 s)."
    gpu = [s["gpu_util"] for s in samples if s.get("gpu_util") is not None]
    cpu = [s["cpu"] for s in samples]
    core = [s["cpu_max_core"] for s in samples]
    thr = sorted({t for s in samples for t in s.get("gpu_throttle", [])})
    if not gpu:
        return "Sin datos de GPU (NVML no disponible)."
    g, c, m = statistics.median(gpu), statistics.mean(cpu), statistics.mean(core)
    head = f"Mediana GPU {g:.0f}% · CPU total {c:.0f}% · hilo más cargado {m:.0f}%"
    if g >= 95:
        v = "Limitado por GPU: la GPU está saturada. Bajar resolución/calidad de efectos aumenta FPS; más CPU no ayudaría."
    elif g < 90 and (m >= 90 or c >= 85):
        v = "Limitado por CPU (probablemente un hilo principal): la GPU tiene margen pero un núcleo está al límite."
    else:
        v = "Sin cuello claro: posible tope de FPS, VSync o mapa/escena ligera. Repite con FPS sin límite."
    if thr:
        v += "\n⚠ La GPU reportó throttling: " + ", ".join(thr) + " (revisa refrigeración, cargador y modo de rendimiento del fabricante)."
    return head + "\n" + v


def fortnite_config():
    p = os.path.join(os.environ.get("LOCALAPPDATA", ""), "FortniteGame", "Saved", "Config", "WindowsClient", "GameUserSettings.ini")
    if not os.path.isfile(p):
        return p, None
    vals = {}
    with open(p, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"\s*([A-Za-z0-9_]+)\s*=\s*(.*)\s*$", line)
            if m: vals[m.group(1)] = m.group(2)
    return p, vals


def fortnite_findings(vals, refresh_hz):
    """Solo lectura + observaciones verificables. Los ajustes dentro del juego los decides tú."""
    if vals is None:
        return ["No se encontró GameUserSettings.ini (abre Fortnite al menos una vez)."]
    out = []
    keys = ("FrameRateLimit", "bUseVSync", "FullscreenMode", "PreferredRHI", "ResolutionSizeX", "ResolutionSizeY")
    out.append("Valores leídos: " + ", ".join(f"{k}={vals[k]}" for k in keys if k in vals))
    try:
        fl = float(vals.get("FrameRateLimit", "0"))
        if 0 < fl < (refresh_hz or 0) - 1:
            out.append(f"⚠ Límite de FPS ({fl:.0f}) menor que tu pantalla ({refresh_hz} Hz): no aprovechas los 165 Hz.")
    except ValueError:
        pass
    if str(vals.get("bUseVSync", "False")).lower() == "true":
        out.append("⚠ VSync activado: añade latencia de entrada. Desactívalo si no ves tearing molesto.")
    out.append("ℹ Modo de renderizado 'Rendimiento' (en el juego) es el que menos carga de CPU/GPU genera; compáralo con el benchmark A/B de la app.")
    return out
