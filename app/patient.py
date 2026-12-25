# SPDX-License-Identifier: GPL-3.0-or-later
"""File-system calls that may fail or hang: a data folder on a cloud or network drive.

On such a drive (seen with a folder on G:\\Mon Drive), listing one folder can block for minutes
and then fail (OSError, WinError 1450). `Patient.run` makes such calls side by side, each in its own
daemon thread, and stops waiting after `timeout` seconds, so that one bad folder neither
stops the app nor hides the others.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Hashable


class _Call:
    def __init__(self, fn: Callable):
        self.fn, self.value, self.error, self.done = fn, None, None, threading.Event()
        threading.Thread(target=self._run, name="patient-call", daemon=True).start()

    def _run(self):
        try:
            self.value = self.fn()
        except Exception as ex:  # noqa: BLE001 - handed to the caller
            self.error = ex
        self.done.set()


class Patient:
    def __init__(self, timeout: float = 8):
        self.timeout = timeout
        self.late: dict[Hashable, _Call] = {}      # calls that were given up on
        self.lock = threading.Lock()

    def run(self, calls: dict[Hashable, Callable]) -> dict[Hashable, tuple[object, Exception | None]]:
        """{key: (value, None) or (None, exception)}. While a call given up on is still blocked, the
        same key fails at once (TimeoutError) instead of blocking one more thread."""
        out, started = {}, {}
        with self.lock:
            for key, fn in calls.items():
                late = self.late.get(key)
                if late is not None and not late.done.is_set():
                    out[key] = (None, TimeoutError("still no answer from the drive"))
                    continue
                self.late.pop(key, None)
                started[key] = _Call(fn)
        end = time.monotonic() + self.timeout
        for key, call in started.items():
            if call.done.wait(max(0.0, end - time.monotonic())):
                out[key] = (call.value, call.error)
            else:
                with self.lock:
                    self.late[key] = call
                out[key] = (None, TimeoutError(f"no answer from the drive after {self.timeout:g} seconds"))
        return out
