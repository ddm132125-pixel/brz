import sys
from PySide6.QtWidgets import QApplication, QMessageBox
from brz.core import paths
from brz.core.telemetry import Telemetry
from brz.core.journal import ChangeManager
from brz.core.booster import Booster
from brz.ui.main_window import MainWindow
from brz.ui.theme import QSS


def main():
    app = QApplication(sys.argv); app.setStyleSheet(QSS)
    settings = paths.load_settings()
    tel = Telemetry(); tel.start()
    win_holder = {}
    log = lambda m: win_holder["w"].bus.log.emit(m) if "w" in win_holder else print(m)
    mgr = ChangeManager(log=log)
    booster = Booster(mgr, settings, emit=mgr.log)
    win = MainWindow(tel, mgr, booster, settings); win_holder["w"] = win
    n = mgr.load_leftovers()
    if n:
        if QMessageBox.question(win, "Sesión anterior sin restaurar",
                                f"Quedaron {n} cambios aplicados (cierre inesperado). ¿Restaurarlos ahora?") == QMessageBox.Yes:
            res = mgr.restore_all(); win._show_restore(res)
    booster.start_watcher(); win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback, pathlib
        tb = traceback.format_exc()
        pathlib.Path(__file__).with_name("crash.log").write_text(tb, encoding="utf-8")
        print(tb)
        input("Error. Presiona Enter para cerrar...")
