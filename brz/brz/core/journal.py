"""Diario write-ahead: el estado original se guarda en disco ANTES de modificar. Permite recuperar tras un crash."""
import json, os, threading, time
from .paths import data_dir
from .changes import Change

PENDING, APPLIED, REVERTED, FAILED, SKIPPED, RESTORE_FAILED = (
    "pending", "applied", "reverted", "failed", "skipped", "restore_failed")


class ChangeManager:
    def __init__(self, log=print, directory=None):
        d = directory or data_dir()
        self.path, self.logfile = d / "journal.json", d / "changes.log"
        self.changes: list[Change] = []     # activos (por revertir)
        self.history: list[Change] = []     # todos los de esta sesión
        self._ext_log, self.lock = log, threading.RLock()

    def log(self, msg):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
        try:
            with open(self.logfile, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass
        self._ext_log(msg)

    def _save(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([c.to_dict() for c in self.changes], indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def load_leftovers(self) -> int:
        """Cambios que quedaron aplicados en una sesión anterior (crash / cierre forzado)."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return 0
        self.changes = [Change.from_dict(d) for d in data if d["state"] in (PENDING, APPLIED, RESTORE_FAILED)]
        self.history += self.changes
        return len(self.changes)

    def apply(self, change: Change) -> bool:
        with self.lock:
            self.history.append(change)
            try:
                change.original = change.capture()
            except Exception as e:
                change.state, change.detail = SKIPPED, f"no se pudo leer el estado original: {e}"
                self.log(f"OMITIDO  {change.describe()} — {change.detail}")
                return False
            change.state = PENDING
            self.changes.append(change)
            self._save()                                  # write-ahead
            try:
                change.apply()
                change.state = APPLIED
                self.log(f"APLICADO {change.describe()} | original={change.original}")
                self._save()
                return True
            except Exception as e:
                change.detail = f"{type(e).__name__}: {e}"
                try:
                    change.revert()
                    change.state = FAILED
                    self.changes.remove(change)
                except Exception:
                    change.state = APPLIED                # que restore_all lo reintente
                self.log(f"FALLÓ    {change.describe()} — {change.detail}")
                self._save()
                return False

    def restore_all(self) -> list[dict]:
        with self.lock:
            results = []
            for c in reversed(list(self.changes)):
                try:
                    c.revert()
                    ok = c.verify_reverted()
                    c.state = REVERTED if ok else RESTORE_FAILED
                    detail = c.detail or ("verificado" if ok else "el valor no coincide con el original")
                except Exception as e:
                    ok, c.state, detail = False, RESTORE_FAILED, f"{type(e).__name__}: {e}"
                c.detail = detail
                self.log(f"{'RESTAURADO' if ok else 'ERROR-RESTAURANDO'} {c.describe()} — {detail}")
                results.append({"desc": c.describe(), "ok": ok, "detail": detail})
            self.changes = [c for c in self.changes if c.state == RESTORE_FAILED]
            self._save()
            return results
