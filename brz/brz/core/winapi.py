"""APIs documentadas de Windows vía ctypes. Importable en otros SO (devuelven None) para poder probar la lógica."""
import ctypes, sys
from ctypes import wintypes

IS_WIN = sys.platform == "win32"
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
PROCESS_SET_INFORMATION = 0x0200
ProcessPowerThrottling = 4            # PROCESS_INFORMATION_CLASS
PPT_VERSION = 1                       # PROCESS_POWER_THROTTLING_CURRENT_VERSION
PPT_EXECUTION_SPEED = 0x1             # bit de EcoQoS
SPI_GETMOUSE, SPI_GETMOUSESPEED = 0x0003, 0x0070


class _PPT(ctypes.Structure):
    _fields_ = [("Version", ctypes.c_uint32), ("ControlMask", ctypes.c_uint32), ("StateMask", ctypes.c_uint32)]


class DEVMODEW(ctypes.Structure):
    _fields_ = [("dmDeviceName", ctypes.c_uint16 * 32), ("dmSpecVersion", ctypes.c_uint16),
                ("dmDriverVersion", ctypes.c_uint16), ("dmSize", ctypes.c_uint16), ("dmDriverExtra", ctypes.c_uint16),
                ("dmFields", ctypes.c_uint32), ("dmPositionX", ctypes.c_int32), ("dmPositionY", ctypes.c_int32),
                ("dmDisplayOrientation", ctypes.c_uint32), ("dmDisplayFixedOutput", ctypes.c_uint32),
                ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short), ("dmYResolution", ctypes.c_short),
                ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short), ("dmFormName", ctypes.c_uint16 * 32),
                ("dmLogPixels", ctypes.c_uint16), ("dmBitsPerPel", ctypes.c_uint32), ("dmPelsWidth", ctypes.c_uint32),
                ("dmPelsHeight", ctypes.c_uint32), ("dmDisplayFlags", ctypes.c_uint32),
                ("dmDisplayFrequency", ctypes.c_uint32), ("dmICMMethod", ctypes.c_uint32),
                ("dmICMIntent", ctypes.c_uint32), ("dmMediaType", ctypes.c_uint32), ("dmDitherType", ctypes.c_uint32),
                ("dmReserved1", ctypes.c_uint32), ("dmReserved2", ctypes.c_uint32),
                ("dmPanningWidth", ctypes.c_uint32), ("dmPanningHeight", ctypes.c_uint32)]


def _k32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    for fn in (k.GetProcessInformation, k.SetProcessInformation):
        fn.restype = wintypes.BOOL
        fn.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    return k


def get_power_throttling(pid):
    """[ControlMask, StateMask] del proceso (EcoQoS), o None si no es Windows."""
    if not IS_WIN:
        return None
    k = _k32()
    h = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        raise OSError(ctypes.get_last_error(), "OpenProcess(query) denegado")
    try:
        st = _PPT(PPT_VERSION, 0, 0)
        if not k.GetProcessInformation(h, ProcessPowerThrottling, ctypes.byref(st), ctypes.sizeof(st)):
            raise OSError(ctypes.get_last_error(), "GetProcessInformation falló")
        return [int(st.ControlMask), int(st.StateMask)]
    finally:
        k.CloseHandle(h)


def set_power_throttling(pid, control, state):
    if not IS_WIN:
        return
    k = _k32()
    h = k.OpenProcess(PROCESS_SET_INFORMATION, False, pid)
    if not h:
        raise OSError(ctypes.get_last_error(), "OpenProcess(set) denegado")
    try:
        st = _PPT(PPT_VERSION, control, state)
        if not k.SetProcessInformation(h, ProcessPowerThrottling, ctypes.byref(st), ctypes.sizeof(st)):
            raise OSError(ctypes.get_last_error(), "SetProcessInformation falló")
    finally:
        k.CloseHandle(h)


def display_mode():
    """(ancho, alto, Hz) del monitor principal."""
    if not IS_WIN:
        return None
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(dm)
    if ctypes.windll.user32.EnumDisplaySettingsW(None, -1, ctypes.byref(dm)):
        return int(dm.dmPelsWidth), int(dm.dmPelsHeight), int(dm.dmDisplayFrequency)


def mouse_accel():
    """(aceleración 0/1/2, velocidad 1-20) — solo lectura."""
    if not IS_WIN:
        return None
    buf = (ctypes.c_int * 3)()
    spd = ctypes.c_int()
    u = ctypes.windll.user32
    if u.SystemParametersInfoW(SPI_GETMOUSE, 0, buf, 0) and u.SystemParametersInfoW(SPI_GETMOUSESPEED, 0, ctypes.byref(spd), 0):
        return int(buf[2]), int(spd.value)


def timer_resolution_ms():
    """Resolución actual del temporizador del sistema (solo lectura, informativo)."""
    if not IS_WIN:
        return None
    mn, mx, cur = wintypes.ULONG(), wintypes.ULONG(), wintypes.ULONG()
    if ctypes.WinDLL("ntdll").NtQueryTimerResolution(ctypes.byref(mn), ctypes.byref(mx), ctypes.byref(cur)) == 0:
        return cur.value / 10000.0


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False
