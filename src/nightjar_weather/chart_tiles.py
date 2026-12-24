"""Prepares chart tiles in separate low-priority processes.

Cutting a chart into tiles takes seconds, so a request never waits for it: the
caller is told that the chart is being prepared and asks again. Charts on screen
come first; other charts are prepared one at a time in the background.
"""
from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
import multiprocessing
import os
from pathlib import Path
import shutil
import sys
import threading
import time
from typing import Callable, Iterable

from .kap import ChartTiles, build_tiles, ready_tiles

STILL_WANTED_SECONDS = 3.0
IDLE_SECONDS = 15.0
MINIMUM_FREE_BYTES = 3 * 1024 ** 3


def _exit_with_app() -> None:
    """End this helper if the app disappears without stopping it."""
    multiprocessing.parent_process().join()
    os._exit(1)


def _start_helper() -> None:
    threading.Thread(target=_exit_with_app, daemon=True).start()
    try:
        if sys.platform == "win32":
            import ctypes
            kernel = ctypes.windll.kernel32
            kernel.GetCurrentProcess.restype = ctypes.c_void_p
            kernel.SetPriorityClass(ctypes.c_void_p(kernel.GetCurrentProcess()), 0x4000)  # Below normal.
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass


class ChartPreparer:
    def __init__(self, cache_dir: Path, on_change: Callable[[int, int, str], None] | None = None,
                 on_error: Callable[[str, Exception], None] | None = None,
                 workers: int | None = None, processes: bool = True):
        self.cache_dir = cache_dir
        self.workers = workers or max(1, min(3, (os.cpu_count() or 2) - 1))
        self._on_change, self._on_error = on_change, on_error
        self._processes = processes
        self._pool: ProcessPoolExecutor | None = None
        self._changed = threading.Condition()
        self._wanted: dict[Path, list[float]] = {}  # First and latest request for charts on screen.
        self._background: OrderedDict[Path, None] = OrderedDict()
        self._running: dict[Path, bool] = {}  # Whether each is a background job.
        self._failed: dict[Path, Exception] = {}
        self._threads = self._finished = 0
        self._stopped = False

    def get(self, path: Path) -> ChartTiles | None:
        """The chart's tiles, or None while they are being prepared."""
        tiles = ready_tiles(path, self.cache_dir)
        if tiles is not None:
            return tiles
        now = time.monotonic()
        with self._changed:
            failure = self._failed.pop(path, None)
            if failure is not None:
                raise failure
            if path in self._running:
                return None
            self._wanted.setdefault(path, [now, now])[1] = now
            self._background.pop(path, None)
            self._start()
        return None

    def prepare(self, paths: Iterable[Path], first: bool = False) -> None:
        """Prepare charts in the background, ahead of those already waiting if ``first``."""
        paths = [path for path in paths if ready_tiles(path, self.cache_dir, remember=False) is None]
        with self._changed:
            for path in reversed(paths) if first else paths:
                if path in self._wanted or path in self._running:
                    continue
                self._background.setdefault(path)
                if first:
                    self._background.move_to_end(path, last=False)
            self._start()

    def clear_background(self) -> None:
        with self._changed:
            self._background.clear()

    def stop(self) -> None:
        with self._changed:
            self._stopped = True
            self._wanted.clear()
            self._background.clear()
            pool, self._pool = self._pool, None
            self._changed.notify_all()
        if pool is not None:
            children = list((getattr(pool, "_processes", None) or {}).values())
            pool.shutdown(wait=False, cancel_futures=True)
            for child in children:
                child.terminate()

    def _start(self) -> None:
        while not self._stopped and self._threads < min(self.workers, len(self._wanted) + len(self._background) +
                                                        len(self._running)):
            self._threads += 1
            threading.Thread(target=self._work, name="nightjar-charts", daemon=True).start()
        self._changed.notify_all()

    def _next(self) -> tuple[Path, bool] | None:
        fresh = time.monotonic() - STILL_WANTED_SECONDS
        on_screen = [path for path, (_first, latest) in self._wanted.items() if latest >= fresh]
        if on_screen:
            path = min(on_screen, key=lambda item: self._wanted[item][0])
            del self._wanted[path]
            return path, False
        for path in self._wanted:  # Asked for, but the map has since moved.
            self._background.setdefault(path)
        self._wanted.clear()
        if not self._background or any(self._running.values()):
            return None
        if shutil.disk_usage(self.cache_dir).free < MINIMUM_FREE_BYTES:
            self._background.clear()
            return None
        return self._background.popitem(last=False)[0], True

    def _work(self) -> None:
        idle_since = time.monotonic()
        while True:
            with self._changed:
                job = None if self._stopped else self._next()
                if job is None:
                    if self._stopped or time.monotonic() - idle_since > IDLE_SECONDS:
                        self._threads -= 1
                        if not self._threads:
                            self._finished = 0
                            pool, self._pool = self._pool, None
                            if pool is not None:
                                pool.shutdown(wait=False)
                        return
                    self._changed.wait(.5)
                    continue
                path, background = job
                self._running[path] = background
            self._report(path.name)
            error = None
            try:
                self._build(path)
            except Exception as exc:
                error = exc
            with self._changed:
                del self._running[path]
                self._finished += 1
                stopped = self._stopped
                if error is not None and not stopped:
                    if len(self._failed) > 200:
                        self._failed.clear()
                    self._failed[path] = error
                self._changed.notify_all()
            if stopped:
                continue
            if error is not None and self._on_error:
                self._on_error(path.name, error)
            self._report("")
            idle_since = time.monotonic()

    def _build(self, path: Path) -> None:
        if self._processes:
            try:
                with self._changed:
                    if self._stopped:
                        return
                    if self._pool is None:
                        self._pool = ProcessPoolExecutor(self.workers, multiprocessing.get_context("spawn"),
                                                         initializer=_start_helper)
                    result = self._pool.submit(build_tiles, path, self.cache_dir)
                result.result()
                if ready_tiles(path, self.cache_dir, remember=False) is not None:
                    return
            except (BrokenProcessPool, OSError, RuntimeError) as exc:
                if self._stopped or isinstance(exc, OSError) and not path.is_file():
                    raise
                if not isinstance(exc, BrokenProcessPool) and self._pool is not None:
                    raise
                # Separate processes are not possible here; use this one.
                self._processes, self._pool = False, None
        build_tiles(path, self.cache_dir)

    def _report(self, name: str) -> None:
        if self._on_change:
            with self._changed:
                left = len(self._wanted) + len(self._background) + len(self._running)
                finished = self._finished
            self._on_change(finished, finished + left, name)
