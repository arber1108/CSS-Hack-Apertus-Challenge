"""Watches CPU, RAM, memory pressure and the macOS thermal state while a model runs locally.

Stops the run (pytest.exit) on any thermal warning or CPU speed limit below 100 %, memory
pressure "warn" or higher, or 90 % RAM use. On Linux only the RAM checks apply.
"""

from __future__ import annotations

import re
import subprocess
import sys
import threading
import time

import psutil


class ResourceGuard(threading.Thread):
    def __init__(self, every: float = 1.0, max_ram_pct: float = 90.0, stop_pressure: int = 2) -> None:
        super().__init__(daemon=True)
        # stop_pressure: macOS memory pressure level that stops the run (2 warn, 4 critical)
        self.every, self.max_ram_pct, self.stop_pressure = every, max_ram_pct, stop_pressure
        self.samples: list[dict] = []
        self.stop_reason: str | None = None
        self._halt = threading.Event()
        self._proc = psutil.Process()

    @staticmethod
    def _macos_state() -> tuple[int, bool, int]:
        if sys.platform != "darwin":
            return 100, False, 1
        out = subprocess.run(["pmset", "-g", "therm"], capture_output=True, text=True).stdout
        limit = int((re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", out) or [None, 100])[1])
        warning = "No thermal warning level has been recorded" not in out
        level = subprocess.run(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"],
                               capture_output=True, text=True).stdout.strip()
        return limit, warning, int(level or 1)

    def run(self) -> None:
        self._proc.cpu_percent(None)
        while not self._halt.wait(self.every):
            limit, warning, pressure = self._macos_state()
            ram = psutil.virtual_memory().percent
            self.samples.append({"t": time.time(), "cpu_pct": self._proc.cpu_percent(None),
                                 "rss_mb": self._proc.memory_info().rss / 2**20, "ram_pct": ram,
                                 "speed_limit": limit, "thermal_warning": warning, "pressure": pressure})
            if limit < 100 or warning:
                self.stop_reason = f"thermal: CPU speed limit {limit} %, warning={warning}"
            elif pressure >= self.stop_pressure or ram >= self.max_ram_pct:
                self.stop_reason = f"memory: pressure level {pressure}, {ram} % RAM used"
            if self.stop_reason:
                return

    def halt(self) -> None:
        self._halt.set()

    def summary(self) -> str:
        if not self.samples:
            return "no samples"
        s = self.samples
        return (f"CPU avg {sum(x['cpu_pct'] for x in s) / len(s):.0f} % max {max(x['cpu_pct'] for x in s):.0f} %, "
                f"RSS max {max(x['rss_mb'] for x in s):.0f} MB, RAM max {max(x['ram_pct'] for x in s):.0f} %, "
                f"pressure max {max(x['pressure'] for x in s)}, speed limit min {min(x['speed_limit'] for x in s)} %, "
                f"thermal warning {any(x['thermal_warning'] for x in s)}")
