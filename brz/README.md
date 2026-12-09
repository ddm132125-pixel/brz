# BRZ Game Optimizer

Optimizador de Windows para Fortnite basado solo en cambios **temporales, reversibles y verificables**.

## Ejecutar
1. Python 3.11+ para Windows (python.org).
2. Consola **como administrador** → `run_dev.bat` (o `build.bat` para generar `BRZGameOptimizer.exe` con UAC).
3. Opcional: PresentMon 2.x (Intel, gratis) para FPS/frametimes reales. La app NO lo instala: lo descargas tú y eliges la ruta en Benchmark.

## Arquitectura
```
app.py                    arranque + recuperación de sesión interrumpida
brz/core/changes.py       Change: capture() → apply() → revert() → verify_reverted()
                          PowerPlanChange · ProcessTuning (prioridad + EcoQoS) · SuspendChange
brz/core/journal.py       ChangeManager: diario write-ahead (journal.json) + changes.log + restore_all verificado
brz/core/booster.py       escaneo de procesos, listas de protección, máquina de estados IDLE→ARMED→ACTIVE→IDLE
brz/core/telemetry.py     psutil + NVML a 1 Hz (None si un sensor no existe)
brz/core/presentmon.py    FPS, 1% low, frametime p99, tirones (opcional)
brz/core/diagnostics.py   chequeos de solo lectura, cuello de botella, análisis de GameUserSettings.ini
brz/core/benchmark.py     capturas A/B, guardadas en JSON, comparación con criterio de ruido
brz/ui/                   PySide6: Dashboard, Fortnite, Diagnóstico, Benchmark, Cambios
tests/test_core.py        pruebas del sistema de restauración, recuperación tras crash, parsers y heurísticas
```
Datos en `%APPDATA%\BRZGameOptimizer\` (journal.json, changes.log, settings.json, benchmarks/).

## Qué hace el Game Booster y por qué
| Cambio | Fundamento técnico | Cómo verificarlo |
|---|---|---|
| Plan de energía → Alto/Máximo rendimiento | Evita bajadas de frecuencia/estacionamiento de núcleos con carga irregular | `powercfg /getactivescheme`; pestaña Cambios; captura A/B |
| Fortnite: prioridad ALTA + EcoQoS desactivado | Más cuota de CPU frente a procesos de fondo; impide que Windows lo "ahogue" | Administrador de tareas → Detalles → Prioridad; benchmark A/B |
| Fondo con CPU/disco alto: prioridad baja + EcoQoS | Ceden CPU al juego sin dejar de funcionar | Pestaña Fortnite (lista) y Cambios |
| Suspender solo apps de la lista permitida (OneDrive, Dropbox, Drive, Widgets…) | Elimina su actividad de CPU/disco/red durante la partida | Estado "Suspendido" en el Administrador de tareas; se reanudan al restaurar |

**Restauración:** cada valor se guarda en disco *antes* de tocarlo; al restaurar se revierte y se **vuelve a leer** para comprobar que coincide con el original. Si la app se cierra mal, al abrirla ofrece restaurar. Si un valor no se puede verificar, se marca en rojo (no se oculta).

## Deliberadamente NO implementado (y por qué)
- **Timer Resolution global:** en Windows 11 es por proceso; forzarla es placebo y sube consumo. Solo se muestra (lectura).
- **Aceleración del mouse:** Fortnite usa entrada RAW, no afecta la mira. Solo se informa.
- **"Limpiadores" de RAM (EmptyWorkingSet):** Windows recupera esa memoria al instante; empeora el rendimiento. 
- **Tweaks de registro de red/MMCSS/Win32PrioritySeparation:** sin evidencia medible en juegos modernos; imposibles de justificar.
- **Desactivar servicios, Defender, Update, HAGS permanente, afinidad de CPU, prioridad Realtime:** inseguro, no reversible de forma limpia, o sin beneficio en tu CPU (8 núcleos, un solo CCD).
- **Temperatura de CPU:** Windows no la expone sin un driver de sensores; se muestra "N/D" en vez de inventar un valor. La de GPU es real (NVML).

## Límites honestos
- Fortnite está protegido por EasyAntiCheat: Windows puede **denegar** el cambio de prioridad. Si ocurre, aparece como "falló" en Cambios; la app no lo oculta.
- Sin PresentMon no hay FPS/frametimes: los CPU/GPU/RAM se comparan, pero el FPS aparece como N/D.
- El "cuello de botella" es una heurística explicada (uso de GPU vs. hilo más cargado), no un veredicto absoluto.
- No se prometen FPS: el benchmark A/B marca "dentro del ruido" cuando la diferencia no supera la variabilidad.
- Desarrollado y probado (lógica, restauración, parsers, UI) en Linux; las llamadas específicas de Windows (powercfg, EcoQoS, NtSuspendProcess, registro) **no se han podido ejecutar en un Windows real**. Haz primero una prueba con Fortnite cerrado y revisa la pestaña Cambios.
