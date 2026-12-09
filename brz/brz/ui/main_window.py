import os, threading, time
from collections import deque
from PySide6.QtCore import Qt, QTimer, Signal, QObject, QPointF
from PySide6.QtGui import QPainter, QColor, QPen, QPolygonF
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
                               QStackedWidget, QFrame, QTableWidget, QTableWidgetItem, QHeaderView, QPlainTextEdit,
                               QCheckBox, QSpinBox, QLineEdit, QFileDialog, QMessageBox, QProgressBar)
from ..core import benchmark, diagnostics, booster as bz, paths, winapi
from ..core.presentmon import PresentMon
from .theme import ACCENT


class Bus(QObject):
    log = Signal(str); cands = Signal(object); diag = Signal(object); bneck = Signal(str)
    prog = Signal(int, int); bench_done = Signal(str, object); restored = Signal(object)


class Spark(QWidget):
    def __init__(self, vmax=100):
        super().__init__(); self.v, self.vmax = deque(maxlen=60), vmax; self.setMinimumHeight(36)

    def push(self, x):
        self.v.append(0 if x is None else x); self.update()

    def paintEvent(self, _):
        if len(self.v) < 2: return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        pts = [QPointF(i * w / 59, h - 2 - min(max(x, 0), self.vmax) / self.vmax * (h - 4)) for i, x in enumerate(self.v)]
        p.setPen(QPen(QColor(ACCENT), 2)); p.drawPolyline(QPolygonF(pts))


class Card(QFrame):
    def __init__(self, title, vmax=100):
        super().__init__(); self.setObjectName("card")
        l = QVBoxLayout(self); t = QLabel(title); t.setObjectName("cardTitle")
        self.val = QLabel("—"); self.val.setObjectName("cardValue"); self.spark = Spark(vmax)
        for w in (t, self.val, self.spark): l.addWidget(w)

    def set(self, text, num=None):
        self.val.setText(text); self.spark.push(num)


def table(headers, stretch=-1):
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False); t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setSelectionMode(QTableWidget.NoSelection)
    h = t.horizontalHeader(); h.setStretchLastSection(True)
    for i in range(len(headers) - 1): h.setSectionResizeMode(i, QHeaderView.ResizeToContents)
    return t


def fill(t, rows):
    t.setRowCount(len(rows))
    for r, row in enumerate(rows):
        for c, v in enumerate(row): t.setItem(r, c, QTableWidgetItem(str(v)))


class MainWindow(QMainWindow):
    def __init__(self, tel, manager, booster, settings):
        super().__init__()
        self.tel, self.m, self.b, self.s = tel, manager, booster, settings
        self.bus = Bus(); self.sessions = {}
        self.setWindowTitle("BRZ Game Optimizer"); self.resize(1100, 720)
        root = QWidget(); root.setObjectName("root"); self.setCentralWidget(root)
        lay = QHBoxLayout(root); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        side = QWidget(); side.setObjectName("side"); side.setFixedWidth(200); sl = QVBoxLayout(side)
        logo = QLabel("BRZ"); logo.setObjectName("h1"); logo.setStyleSheet(f"color:{ACCENT};font-size:26px;font-weight:800;padding:14px 18px")
        sl.addWidget(logo); self.stack = QStackedWidget(); self.navs = []
        pages = [("Dashboard", self._dash()), ("Fortnite", self._fn()), ("Diagnóstico", self._diag()),
                 ("Benchmark", self._bench()), ("Cambios", self._changes())]
        for i, (n, w) in enumerate(pages):
            b = QPushButton(n); b.setObjectName("nav"); b.setCheckable(True)
            b.clicked.connect(lambda _, i=i: self._go(i)); sl.addWidget(b); self.navs.append(b); self.stack.addWidget(w)
        sl.addStretch(); lay.addWidget(side); lay.addWidget(self.stack, 1); self._go(0)
        self.bus.log.connect(self._on_log); self.bus.cands.connect(self._fill_cands)
        self.bus.diag.connect(self._fill_diag); self.bus.bneck.connect(lambda s: self.bn_out.setPlainText(s))
        self.bus.prog.connect(lambda i, n: self.bar.setValue(int(100 * i / n)))
        self.bus.bench_done.connect(self._bench_done); self.bus.restored.connect(self._show_restore)
        self.timer = QTimer(self); self.timer.timeout.connect(self._tick); self.timer.start(1000)

    def _go(self, i):
        self.stack.setCurrentIndex(i)
        for k, b in enumerate(self.navs): b.setChecked(k == i)

    # ---------- Dashboard ----------
    def _dash(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(24, 20, 24, 20)
        h = QLabel("Dashboard de rendimiento"); h.setObjectName("h1"); l.addWidget(h)
        g = QGridLayout(); self.c_cpu, self.c_gpu, self.c_ram, self.c_tmp = Card("CPU"), Card("GPU"), Card("RAM"), Card("TEMPERATURA", 100)
        for i, c in enumerate((self.c_cpu, self.c_gpu, self.c_ram, self.c_tmp)): g.addWidget(c, 0, i)
        l.addLayout(g)
        self.state = QLabel(); self.state.setObjectName("state"); l.addWidget(self.state)
        self.boost = QPushButton("BOOST"); self.boost.setObjectName("boost"); self.boost.clicked.connect(self._boost_click); l.addWidget(self.boost)
        r = QHBoxLayout(); rb = QPushButton("RESTORE ALL"); rb.setObjectName("restore"); rb.clicked.connect(self._restore_click)
        self.auto = QCheckBox("Armar automáticamente al abrir Fortnite"); self.auto.setChecked(bool(self.s["auto_arm"]))
        self.auto.toggled.connect(lambda v: (self.s.__setitem__("auto_arm", v), paths.save_settings(self.s)))
        r.addWidget(rb); r.addWidget(self.auto); r.addStretch(); l.addLayout(r)
        if not winapi.is_admin():
            warn = QLabel("⚠ Sin permisos de administrador: algunos procesos y PresentMon pueden fallar."); warn.setStyleSheet("color:#e0a43b"); l.addWidget(warn)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); l.addWidget(self.log, 1)
        return w

    def _tick(self):
        s = self.tel.latest
        if s:
            self.c_cpu.set(f"{s['cpu']:.0f}%", s["cpu"])
            self.c_gpu.set("N/D" if s["gpu_util"] is None else f"{s['gpu_util']}%", s["gpu_util"])
            self.c_ram.set(f"{s['ram_used_gb']:.1f} GB", s["ram_pct"])
            self.c_tmp.set("GPU " + ("N/D" if s["gpu_temp"] is None else f"{s['gpu_temp']}°C") + " · CPU N/D", s["gpu_temp"])
            self.c_tmp.val.setToolTip("Windows no expone la temperatura de CPU sin un driver de sensores; no se muestra un valor inventado.")
        st = self.b.state
        gp = bz.find_game() is not None
        self.state.setText(f"Fortnite: {'EJECUTÁNDOSE' if gp else 'no detectado'}   ·   Game Booster: {st}")
        self.boost.setProperty("active", st == "ACTIVE"); self.boost.setProperty("armed", st == "ARMED")
        self.boost.setText({"IDLE": "BOOST", "ARMED": "ESPERANDO FORTNITE…  (cancelar)", "ACTIVE": "BOOST ACTIVO  —  DETENER"}[st])
        self.boost.style().unpolish(self.boost); self.boost.style().polish(self.boost)
        self.ch_table_refresh()

    def _on_log(self, msg): self.log.appendPlainText(f"{time.strftime('%H:%M:%S')}  {msg}")

    def _boost_click(self):
        if self.b.state == "IDLE": threading.Thread(target=self.b.boost, daemon=True).start()
        else: self._restore_click()

    def _restore_click(self):
        threading.Thread(target=lambda: self.bus.restored.emit(self.b.restore()), daemon=True).start()

    def _show_restore(self, res):
        bad = [r for r in res if not r["ok"]]
        if bad: QMessageBox.warning(self, "Restauración con errores", "\n".join(f"• {r['desc']}: {r['detail']}" for r in bad))
        else: QMessageBox.information(self, "Restauración", f"{len(res)} cambios revertidos y verificados." if res else "No había nada que restaurar.")

    # ---------- Fortnite ----------
    def _fn(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(24, 20, 24, 20)
        h = QLabel("Optimización de Fortnite"); h.setObjectName("h1"); l.addWidget(h)
        self.fn_cfg = QPlainTextEdit(); self.fn_cfg.setReadOnly(True); self.fn_cfg.setMaximumHeight(140); l.addWidget(self.fn_cfg)
        row = QHBoxLayout(); b = QPushButton("Escanear procesos y config"); b.clicked.connect(self._scan_click)
        row.addWidget(b); row.addWidget(QLabel("Desmarca un proceso para excluirlo siempre.")); row.addStretch(); l.addLayout(row)
        self.t_c = table(["✔", "Proceso", "PID", "CPU %", "RAM MB", "Disco MB/s", "Acción", "Motivo"]); l.addWidget(self.t_c, 1)
        self.t_c.itemChanged.connect(self._excl_changed); return w

    def _scan_click(self):
        _, vals = diagnostics.fortnite_config(); dm = winapi.display_mode()
        self.fn_cfg.setPlainText("\n".join(diagnostics.fortnite_findings(vals, dm[2] if dm else None)))
        threading.Thread(target=lambda: self.bus.cands.emit(bz.scan(self.s)), daemon=True).start()

    def _fill_cands(self, cands):
        self.t_c.blockSignals(True); self.t_c.setRowCount(len(cands))
        for r, c in enumerate(cands):
            chk = QTableWidgetItem(); chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Checked if c.action != "info" else Qt.Unchecked); self.t_c.setItem(r, 0, chk)
            if c.action == "info": chk.setFlags(Qt.ItemIsEnabled)
            for i, v in enumerate((c.name, c.pid, f"{c.cpu:.1f}", f"{c.rss_mb:.0f}", f"{c.disk_mbps:.1f}",
                                   {"suspend": "Suspender", "deprioritize": "Bajar prioridad", "info": "Solo informar"}[c.action], c.reason), 1):
                self.t_c.setItem(r, i, QTableWidgetItem(str(v)))
        self.t_c.blockSignals(False)

    def _excl_changed(self, it):
        if it.column() != 0: return
        name = self.t_c.item(it.row(), 1).text().lower(); ex = set(self.s["excluded"])
        (ex.discard if it.checkState() == Qt.Checked else ex.add)(name)
        self.s["excluded"] = sorted(ex); paths.save_settings(self.s)

    # ---------- Diagnóstico ----------
    def _diag(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(24, 20, 24, 20)
        h = QLabel("Diagnóstico (solo lectura)"); h.setObjectName("h1"); l.addWidget(h)
        row = QHBoxLayout(); b1 = QPushButton("Ejecutar diagnóstico del sistema"); b1.clicked.connect(
            lambda: threading.Thread(target=lambda: self.bus.diag.emit(diagnostics.system_checks(self.tel)), daemon=True).start())
        b2 = QPushButton("Analizar cuello de botella (30 s, con el juego abierto)"); b2.clicked.connect(self._bneck_click)
        row.addWidget(b1); row.addWidget(b2); row.addStretch(); l.addLayout(row)
        self.t_d = table(["Comprobación", "Valor", "Estado", "Nota"]); l.addWidget(self.t_d, 1)
        self.bn_out = QPlainTextEdit(); self.bn_out.setReadOnly(True); self.bn_out.setMaximumHeight(120); l.addWidget(self.bn_out)
        return w

    def _fill_diag(self, rows):
        fill(self.t_d, [(a, b, {"ok": "✔ OK", "warn": "⚠ Revisar", "info": "ℹ Info"}[c], d) for a, b, c, d in rows])

    def _bneck_click(self):
        self.bn_out.setPlainText("Capturando 30 s…")
        def run():
            samples = []; self.tel.subscribe(samples.append); time.sleep(30); self.tel.unsubscribe(samples.append)
            self.bus.bneck.emit(diagnostics.analyze_bottleneck(samples))
        threading.Thread(target=run, daemon=True).start()

    # ---------- Benchmark ----------
    def _bench(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(24, 20, 24, 20)
        h = QLabel("Benchmark A/B"); h.setObjectName("h1"); l.addWidget(h)
        n = QLabel("Misma escena en ambas capturas (p. ej. el mismo mapa/recorrido). Una sola captura no es concluyente: repite 3 veces. "
                   "Los resultados marcados «dentro del ruido» no demuestran mejora."); n.setWordWrap(True); l.addWidget(n)
        r = QHBoxLayout(); r.addWidget(QLabel("Duración (s):")); self.sp = QSpinBox(); self.sp.setRange(15, 600); self.sp.setValue(int(self.s["bench_seconds"])); r.addWidget(self.sp)
        for key, txt in (("A", "Capturar A (SIN boost)"), ("B", "Capturar B (CON boost)")):
            b = QPushButton(txt); b.clicked.connect(lambda _, k=key: self._capture(k)); r.addWidget(b)
        r.addStretch(); l.addLayout(r)
        r2 = QHBoxLayout(); r2.addWidget(QLabel("PresentMon 2.x (opcional, FPS/frametimes):"))
        self.pm = QLineEdit(self.s["presentmon_path"]); r2.addWidget(self.pm, 1); bb = QPushButton("Examinar…"); bb.clicked.connect(self._pick_pm); r2.addWidget(bb); l.addLayout(r2)
        self.bar = QProgressBar(); l.addWidget(self.bar)
        self.t_b = table(["Métrica", "A (sin boost)", "B (con boost)", "Δ (B−A)", "Lectura"]); l.addWidget(self.t_b, 1)
        self.b_info = QLabel(""); self.b_info.setWordWrap(True); l.addWidget(self.b_info); return w

    def _pick_pm(self):
        p, _ = QFileDialog.getOpenFileName(self, "PresentMon.exe", "", "Ejecutable (*.exe)")
        if p: self.pm.setText(p); self.s["presentmon_path"] = p; paths.save_settings(self.s)

    def _capture(self, key):
        secs = self.sp.value(); self.s["bench_seconds"] = secs; paths.save_settings(self.s)
        applied = [c.describe() for c in self.m.changes if c.state == "applied"]
        pm = PresentMon(self.pm.text(), "FortniteClient-Win64-Shipping.exe") if self.pm.text() and os.path.isfile(self.pm.text()) else None
        meta = {"boost_state": self.b.state, "cambios_aplicados": applied, "suspendidos": sum(1 for c in self.m.changes if c.kind == "suspend" and c.state == "applied")}
        def run():
            s = benchmark.capture(self.tel, secs, key, meta, pm, progress=lambda i, n: self.bus.prog.emit(i, n))
            self.bus.bench_done.emit(key, s)
        threading.Thread(target=run, daemon=True).start()

    def _bench_done(self, key, s):
        self.sessions[key] = s
        if "A" in self.sessions and "B" in self.sessions:
            fill(self.t_b, benchmark.compare(self.sessions["A"], self.sessions["B"]))
            m = self.sessions["B"]["meta"]
            self.b_info.setText(f"En B: estado booster={m.get('boost_state')}, procesos suspendidos={m.get('suspendidos')}, "
                                f"cambios aplicados={len(m.get('cambios_aplicados', []))}. Sesiones guardadas en {paths.data_dir() / 'benchmarks'}")
        else:
            self.b_info.setText(f"Sesión {key} guardada. Captura la otra para comparar.")

    # ---------- Cambios ----------
    def _changes(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(24, 20, 24, 20)
        h = QLabel("Registro de cambios (valor original → estado)"); h.setObjectName("h1"); l.addWidget(h)
        self.t_ch = table(["Cambio", "Estado", "Detalle / valor original"]); l.addWidget(self.t_ch, 1)
        l.addWidget(QLabel(f"Registro completo en: {self.m.logfile}")); return w

    def ch_table_refresh(self):
        if self.stack.currentIndex() != 4: return
        names = {"applied": "● aplicado", "reverted": "✔ restaurado y verificado", "failed": "✖ falló (revertido)",
                 "skipped": "— omitido", "restore_failed": "⚠ ERROR AL RESTAURAR", "pending": "… pendiente"}
        fill(self.t_ch, [(c.describe(), names.get(c.state, c.state), c.detail or str(c.original)) for c in self.m.history[-300:]])

    def closeEvent(self, e):
        if self.b.state != "IDLE" or self.m.changes:
            self.b.restore()
        self.b.shutdown(); self.tel.stop(); e.accept()
