import json, statistics, time
from .paths import data_dir

METRICS = [("cpu", "CPU total (%)"), ("cpu_max_core", "Hilo más cargado (%)"), ("ram_used_gb", "RAM usada (GB)"),
           ("gpu_util", "GPU uso (%)"), ("gpu_temp", "GPU temp (°C)"), ("gpu_clock", "GPU reloj (MHz)")]


def stats(values):
    v = [x for x in values if x is not None]
    if not v: return None
    s = sorted(v)
    return {"mean": statistics.fmean(v), "std": statistics.pstdev(v) if len(v) > 1 else 0.0,
            "p95": s[min(len(s) - 1, int(len(s) * 0.95))], "n": len(v)}


def summarize(samples):
    return {k: stats([s.get(k) for s in samples]) for k, _ in METRICS}


def capture(tel, seconds, label, meta=None, pm=None, progress=None, stop=None):
    samples, cb = [], None
    cb = samples.append
    tel.subscribe(cb)
    pm_msg = None
    if pm:
        ok, pm_msg = pm.start()
        if not ok: pm = None
    try:
        for i in range(seconds):
            if stop and stop.is_set(): break
            time.sleep(1)
            if progress: progress(i + 1, seconds)
    finally:
        tel.unsubscribe(cb)
    session = {"label": label, "started": time.strftime("%Y-%m-%d %H:%M:%S"), "seconds": len(samples),
               "summary": summarize(samples), "presentmon": pm.stop() if pm else None,
               "presentmon_note": pm_msg, "meta": meta or {}, "samples": samples}
    p = data_dir() / "benchmarks"
    p.mkdir(exist_ok=True)
    (p / f"{time.strftime('%Y%m%d_%H%M%S')}_{label}.json").write_text(json.dumps(session), encoding="utf-8")
    return session


def compare(a, b):
    """Filas (métrica, A, B, Δ, nota). 'Dentro del ruido' si |Δ| < desviación estándar de la sesión más variable."""
    rows = []
    for k, name in METRICS:
        sa, sb = a["summary"].get(k), b["summary"].get(k)
        if not sa or not sb: continue
        d = sb["mean"] - sa["mean"]
        noise = abs(d) < max(sa["std"], sb["std"])
        rows.append((name, f"{sa['mean']:.1f} ±{sa['std']:.1f}", f"{sb['mean']:.1f} ±{sb['std']:.1f}",
                     f"{d:+.1f}", "dentro del ruido (no concluyente)" if noise else "diferencia sobre la variabilidad"))
    pa, pb = a.get("presentmon"), b.get("presentmon")
    if pa and pb:
        for key, name, hi in (("avg_fps", "FPS promedio", True), ("low1_fps", "FPS 1% low", True),
                              ("p99_ms", "Frametime p99 (ms)", False), ("stutters", "Tirones (frames >2× mediana)", False)):
            d = pb[key] - pa[key]
            rows.append((name, f"{pa[key]:.1f}", f"{pb[key]:.1f}", f"{d:+.1f}",
                         "mejor" if (d > 0) == hi and d != 0 else ("peor" if d != 0 else "igual")))
    else:
        rows.append(("FPS / frametimes", "N/D", "N/D", "—", "requiere PresentMon configurado en ambas capturas"))
    return rows
