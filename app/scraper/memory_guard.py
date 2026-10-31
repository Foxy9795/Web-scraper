"""Refuses to start another browser when the computer is short of memory.

A headless browser costs 300-500 MB. With several scrapes at once, a 16 GB machine that also runs the dashboard, the editor and a browser used to run out
of memory and freeze. Below `MIN_FREE_MEMORY_MB` free, the browser layers are skipped (one warning); the plain-HTTP layers and the owner's browser still work.
"""
import logging
import sys
from typing import Optional

from app.core.config import settings

logger = logging.getLogger("pricehound.memory")
_warned = False


def available_mb() -> Optional[int]:
    """Free physical memory in MB, or None when it cannot be read (then nothing is blocked)."""
    try:
        if sys.platform == "win32":
            import ctypes

            class _Status(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

            status = _Status()
            status.dwLength = ctypes.sizeof(_Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullAvailPhys / (1024 * 1024))
            return None
        with open("/proc/meminfo", encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except Exception:
        logger.debug("memory check failed", exc_info=True)
    return None


def low_memory() -> bool:
    """True when free memory is below the floor, so no further browser should be started."""
    global _warned
    floor = settings.MIN_FREE_MEMORY_MB
    free = available_mb()
    if floor <= 0 or free is None or free >= floor:
        _warned = False
        return False
    if not _warned:
        logger.warning("Only %d MB of memory is free (floor %d MB): browser layers are skipped until memory is available.", free, floor)
        _warned = True
    return True


def cpu_busy(threshold: float = 80.0) -> bool:
    """True when the whole machine's processor use is above `threshold` percent right now. Optional work (the headless search pass) waits for it to drop so
    the dashboard stays responsive; unknown (no psutil) counts as not busy."""
    try:
        import psutil

        return psutil.cpu_percent(interval=None) >= threshold
    except Exception:
        return False
