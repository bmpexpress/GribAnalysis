"""Local-only HTTP application server."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import ipaddress
import json
import math
import mimetypes
import os
from pathlib import Path
import queue
import re
import socket
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import tempfile
import threading
import time
import traceback
import urllib.parse
import webbrowser

from . import __version__, grib_cache, ukv
from .grib2 import GribError, GribFile, inspect_file, np
from .chart_tiles import ChartPreparer
from .kap import KapError, cached_png, inspect_kap
from .live_expedition import LiveExpedition, is_water_wind
from .providers import STATION_CATALOG, fetch_observations, station_key
from .replay import ReplayIndex
from .storage import Store

MAX_UPLOAD = 256 * 1024 * 1024
WEB_ROOT = Path(__file__).with_name("web")
BASEMAP_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".kap"}
MAX_COMPARISON_HOURS = 48
MAX_MATCH_DELTA_MINUTES = 90
MAX_IO_WORKERS = 4
GRIB_STALE_HOURS = 72
DEFAULT_GRIB_FOLDER = Path(r"C:\ProgramData\Expedition\grib")
# Files written by versions up to 0.7.6, removed at startup.
LEGACY_CACHE_NAME = re.compile(r"v[1-3]-[0-9a-f]{64}\.(pickle|tmp)")
LEGACY_BACKUP_NAME = re.compile(r"[0-9a-f]{12}-[0-9a-f]{12}-.+")
MAX_BASEMAP_TILES = 24
MAX_PREPARED_CHARTS = 100  # Prepared ahead of use; the others when first shown.
MAP_PRESETS = [
    {"id": "channel", "label": "English Channel", "bounds": [-6.5, 48.0, 2.5, 52.0]},
    {"id": "irish-sea", "label": "Irish Sea", "bounds": [-7.0, 51.5, -2.5, 55.8]},
    {"id": "western-approaches", "label": "Western Approaches", "bounds": [-12.0, 47.0, -4.0, 52.5]},
    {"id": "solent", "label": "Solent", "bounds": [-1.9, 50.45, -0.7, 51.15]},
    {"id": "normandy", "label": "Normandy", "bounds": [-2.5, 48.1, 1.8, 50.3]},
    {"id": "brittany", "label": "Brittany", "bounds": [-5.8, 47.2, -0.8, 49.5]},
    {"id": "celtic-sea", "label": "Celtic Sea", "bounds": [-10.8, 48.0, -4.0, 52.5]},
    {"id": "southern-ireland", "label": "Southern Irish coast", "bounds": [-11.2, 50.5, -5.5, 53.2]},
    {"id": "all", "label": "Whole analysis area", "bounds": [-12.0, 47.0, 4.0, 56.0]},
]


def default_state_dir() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "NightjarWeather"
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "nightjar-weather"


def process_memory() -> dict:
    """Best-effort current and peak resident memory without third-party modules."""
    current = peak = None
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t),
                            ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]
            counters = Counters(); counters.cb = ctypes.sizeof(counters)
            if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(),
                                                        ctypes.byref(counters), counters.cb):
                current, peak = counters.WorkingSetSize, counters.PeakWorkingSetSize
        else:
            statm = Path("/proc/self/statm")
            if statm.exists():
                pages = int(statm.read_text().split()[1]); current = pages * os.sysconf("SC_PAGE_SIZE")
            import resource
            raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            peak = raw if os.sys.platform == "darwin" else raw * 1024
    except Exception:
        pass
    return {"current_bytes": current, "peak_bytes": peak,
            "current_mib": round(current / 1048576, 1) if current else None,
            "peak_mib": round(peak / 1048576, 1) if peak else None}


def atomic_replace_with_retry(source: Path, destination: Path,
                              attempts: int = 6, delay: float = 0.08) -> None:
    """Replace atomically, tolerating short OneDrive/antivirus Windows locks."""
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            source.replace(destination)
            return
        except PermissionError as exc:
            last = exc
            if attempt + 1 < attempts:
                time.sleep(delay * (attempt + 1))
    assert last is not None
    raise last


def track_segments(points: list[tuple[str, float, float]], gap_minutes: float = 15) -> list[list[list[float]]]:
    """Lines to draw for a track: [longitude, latitude] pairs, broken where data are missing.

    Points under about 25 m apart are left out. The line is also broken where the
    boat would have moved faster than 100 knots, such as after a simulated position.
    """
    segments: list[list[list[float]]] = []
    previous = kept = None
    for at, latitude, longitude in points:
        when = datetime.fromisoformat(at.replace("Z", "+00:00"))
        if previous is not None:
            seconds = (when - previous[0]).total_seconds()
            moved = math.hypot((latitude - previous[1]) * 60,
                               (longitude - previous[2]) * 60 * math.cos(math.radians(latitude)))
            if seconds > gap_minutes * 60 or moved > .05 + seconds / 36:
                if kept != previous[1:]:
                    segments[-1].append([previous[2], previous[1]])
                previous = None
        if previous is None:
            segments.append([[longitude, latitude]])
            kept = latitude, longitude
        elif math.hypot(latitude - kept[0], (longitude - kept[1]) * math.cos(math.radians(latitude))) * 60 >= .0135:
            segments[-1].append([longitude, latitude])
            kept = latitude, longitude
        previous = when, latitude, longitude
    if previous is not None and kept != previous[1:]:
        segments[-1].append([previous[2], previous[1]])
    return [segment for segment in segments if len(segment) > 1]


class Application:
    def __init__(self, state_dir: Path):
        self.state_dir = state_dir
        self.import_dir = state_dir / "imports"
        self.report_dir = state_dir / "reports"
        self.basemap_cache_dir = state_dir / "basemap-cache"
        self.grib_backup_dir = state_dir / "grib-backups"
        self.grib_cache_dir = state_dir / "grib-cache"
        self.import_dir.mkdir(parents=True, exist_ok=True)
        self.report_dir.mkdir(parents=True, exist_ok=True)
        self.basemap_cache_dir.mkdir(parents=True, exist_ok=True)
        self.grib_cache_dir.mkdir(parents=True, exist_ok=True)
        self.store = Store(state_dir / "nightjar.db")
        self.live_expedition = LiveExpedition(self.store, self.log_error)
        self.charts = ChartPreparer(self.basemap_cache_dir, self._chart_progress,
                                    lambda name, exc: self.log_error(f"chart:{name}", exc))
        self.replay = ReplayIndex(state_dir / "replay.db")
        self.files: dict[str, GribFile] = {}
        self._grib_by_fingerprint: dict[str, GribFile] = {}
        self.load_metrics: list[dict] = []
        self.replay_summary: dict | None = None
        self.file_meta: dict[str, dict] = self.store.get_setting("grib_inventory", {})
        self.scan_results: list[dict] = []
        self._basemap_index: dict[str, dict] = {}
        self.errors: list[dict] = []
        self.started = datetime.now(timezone.utc)
        self.last_refresh: str | None = None
        self.refresh_error: str | None = None
        self.refresh_status: str | None = None
        self.refresh_details: dict | None = None
        self.grib_folder_available = False
        self.grib_folder_message: str | None = None
        self.lock = threading.RLock()
        self.scan_lock = threading.RLock()
        self.basemap_lock = threading.RLock()
        self.stop_event = threading.Event()
        self.tasks: dict[str, dict] = {}
        self._background_started = False
        self._decode_queue: queue.Queue = queue.Queue()
        self._cache_lock = threading.Lock()
        self._ukv_lock = threading.Lock()
        self._new_caches: set[str] = set()  # Written but not yet in the inventory.
        self._basemap_index_file = state_dir / "basemap-index.json"
        self._load_persisted_basemap_index()
        configured = self.store.get_setting("grib_folder")
        if not configured and DEFAULT_GRIB_FOLDER.is_dir():
            configured = str(DEFAULT_GRIB_FOLDER)
            self.store.set_setting("grib_folder", configured)
        if configured:
            path = Path(configured).expanduser()
            self.grib_folder_available = path.is_dir()
            if not self.grib_folder_available:
                self.grib_folder_message = (
                    "The saved GRIB folder is unavailable. Enter a replacement "
                    "folder path below and choose Use folder."
                )
                self.log_error("startup:grib_folder", ValueError(f"Folder does not exist: {path}"))
        else:
            self.grib_folder_message = (
                "No GRIB folder is configured. Enter a folder path below and "
                "choose Use folder."
            )
        if not self.store.get_setting("basemap_folder", ""):
            candidate = Path.cwd().parent.parent / "ref files" / "basemap"
            if candidate.exists() and candidate.is_dir():
                self.store.set_setting("basemap_folder", str(candidate))
        live_config = self.store.get_setting("live_expedition", {})
        if live_config.get("enabled"):
            try:
                self.live_expedition.configure(live_config)
            except Exception as exc:
                self.log_error("expedition-live:restore", exc)

    def _set_task(self, task_id: str, *, label: str | None = None,
                  filename: str | None = None, completed: int | None = None,
                  total: int | None = None, state: str | None = None,
                  message: str | None = None) -> None:
        with self.lock:
            task = self.tasks.setdefault(task_id, {"id": task_id, "created_at": datetime.now(timezone.utc).isoformat()})
            for key, value in (("label", label), ("filename", filename),
                               ("completed", completed), ("total", total),
                               ("state", state), ("message", message)):
                if value is not None:
                    task[key] = value
            task["updated_at"] = datetime.now(timezone.utc).isoformat()

    def start_background_loading(self) -> None:
        """Open the server/UI first, then restore retained data and chart indexes.

        The configured external GRIB folder is deliberately not enumerated here.
        Directory scans are expensive and, from v0.5.1, are initiated only by the
        user's explicit ``Scan folder now`` action.
        """
        with self.lock:
            if self._background_started:
                return
            self._background_started = True
        threading.Thread(target=self._startup_load, name="nightjar-startup", daemon=True).start()
        threading.Thread(target=self._decode_worker, name="nightjar-decode", daemon=True).start()

    def _startup_load(self) -> None:
        self._remove_legacy_copies()
        self._prune_grib_cache()
        self._restore_cached_forecasts()
        # Raw files kept by versions up to 0.7.6. New imports keep no raw copy.
        retained = [path for path in self.import_dir.iterdir()
                    if path.is_file() and str(path.resolve()) not in self.files]
        replay_path = self.store.get_setting("replay_source_path", "")
        total = (len(retained) +
                 (1 if self.store.get_setting("basemap_folder", "") else 0) +
                 (1 if replay_path else 0))
        self._set_task("startup", label="Restore dashboard data", completed=0,
                       total=max(1, total), state="running", message="Dashboard is ready")
        completed = 0
        for path in retained:
            self._set_task("startup", filename=path.name, completed=completed)
            try:
                self.import_grib(path, source_kind="retained import")
            except Exception as exc:
                self.log_error(f"startup:import:{path.name}", exc)
            completed += 1
            self._set_task("startup", completed=completed)
        if self.store.get_setting("basemap_folder", ""):
            self._set_task("startup", label="Index external charts", filename=None, completed=completed)
            try:
                self.index_basemaps(task_id="startup")
            except Exception as exc:
                self.log_error("startup:basemap", exc)
            completed += 1
        if replay_path:
            self._set_task("startup", label="Restore copied boat-log replay",
                           filename=Path(replay_path).name, completed=completed)
            try:
                self.replay_summary = self.replay.index_copy(replay_path)
                self.store.set_setting("replay_source_id", self.replay_summary["source_id"])
            except Exception as exc:
                self.log_error("startup:replay", exc)
                self.replay_summary = {"source_available": False, "error": str(exc),
                                       "source_name": Path(replay_path).name}
            completed += 1
        self._set_task("startup", label="Dashboard data ready", filename="", completed=max(completed, total),
                       total=max(1, total), state="complete",
                       message="Retained data restored; external GRIB scans are manual")

    def _load_persisted_basemap_index(self) -> None:
        try:
            payload = json.loads(self._basemap_index_file.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and payload.get("folder") and isinstance(payload.get("index"), dict):
                self._basemap_index[payload["folder"]] = payload["index"]
        except (OSError, ValueError, TypeError):
            pass

    def log_error(self, scope: str, exc: Exception) -> None:
        self.errors.append({"at": datetime.now(timezone.utc).isoformat(), "scope": scope,
                            "type": type(exc).__name__, "message": str(exc)})
        self.errors[:] = self.errors[-100:]

    @staticmethod
    def _file_fingerprint(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _cached_grib_path(self, fingerprint: str) -> Path:
        return grib_cache.cache_path(self.grib_cache_dir, fingerprint)

    def _record_load(self, name: str, kind: str, started: float, memory_before: int | None) -> None:
        after = process_memory().get("current_bytes")
        self.load_metrics.append({"name": name, "cache": kind,
            "seconds": round(time.perf_counter() - started, 4),
            "memory_delta_bytes": (after - memory_before) if after and memory_before else None})
        self.load_metrics[:] = self.load_metrics[-100:]

    def _inspect_cached(self, path: Path, fingerprint: str) -> GribFile:
        """Inventory of a forecast; values are decoded later, when needed."""
        started = time.perf_counter()
        memory_before = process_memory().get("current_bytes")
        memo = self._grib_by_fingerprint.get(fingerprint)
        if memo is not None and (memo.path == path or grib_cache.is_cached(memo)):
            self._record_load(path.name, "memory", started, memory_before)
            return memo
        cache = self._cached_grib_path(fingerprint)
        item, kind = None, "disk"
        if cache.is_file():
            try:
                item = grib_cache.read(cache, path)
            except Exception as exc:
                self.log_error(f"grib-cache:{path.name}", exc)
                cache.unlink(missing_ok=True)
        if item is None:
            item, kind = inspect_file(path), "cold"
        self._grib_by_fingerprint[fingerprint] = item
        self._record_load(path.name, kind, started, memory_before)
        return item

    # ----- decoded cache -------------------------------------------------
    def _remove_legacy_copies(self) -> None:
        """Delete raw backups and pickled caches written by versions up to 0.7.6."""
        for folder, pattern in ((self.grib_cache_dir, LEGACY_CACHE_NAME),
                                (self.grib_backup_dir, LEGACY_BACKUP_NAME)):
            if not folder.is_dir():
                continue
            for path in folder.iterdir():
                if path.is_file() and pattern.fullmatch(path.name):
                    try:
                        path.unlink()
                    except OSError as exc:
                        self.log_error(f"cleanup:{path.name}", exc)

    @staticmethod
    def _older_than(value: str | None, hours: float) -> bool:
        if not value:
            return False
        when = datetime.fromisoformat(value)
        return datetime.now(timezone.utc) - when > timedelta(hours=hours)

    def _prune_grib_cache(self) -> None:
        """Delete decoded caches that are unused or belong to old forecasts."""
        with self.lock:
            active = {self.file_meta.get(key, {}).get("fingerprint") for key in self.files}
            wanted = {meta.get("fingerprint") for meta in self.file_meta.values()
                      if not (self._older_than(meta.get("valid_to"), GRIB_STALE_HOURS) and
                              self._older_than(meta.get("imported_at"), GRIB_STALE_HOURS))}
            for fingerprint in list(self._grib_by_fingerprint):
                if fingerprint not in active | wanted:
                    del self._grib_by_fingerprint[fingerprint]
        keep = {self._cached_grib_path(value).name for value in active | wanted if value}
        keep |= {self._cached_grib_path(value).name for value in self._new_caches}
        with self._cache_lock:
            for path in self.grib_cache_dir.glob("*.njwx"):
                if path.name not in keep:
                    try:
                        path.unlink()
                    except OSError:
                        pass  # Still being read; the next clean-up removes it.

    def _restore_cached_forecasts(self) -> None:
        """Reopen forecasts decoded earlier, without listing the external folder."""
        for key, meta in list(self.file_meta.items()):
            cache = self._cached_grib_path(str(meta.get("fingerprint")))
            if key in self.files or not cache.is_file():
                continue
            try:
                if meta.get("source_stamp"):
                    info = Path(key).stat()
                    if [info.st_size, info.st_mtime_ns] != meta["source_stamp"]:
                        continue
                item = self._inspect_cached(Path(key), meta["fingerprint"])
                with self.lock:
                    self.files[key] = item
            except FileNotFoundError:
                continue
            except Exception as exc:
                self.log_error(f"startup:cache:{Path(key).name}", exc)

    def _sample_points(self) -> list[tuple[float, float]]:
        """Stations and recent boat positions, looked up while a field is decoded."""
        enabled = self.enabled_station_keys()
        points = [(station.latitude, station.longitude) for station in STATION_CATALOG
                  if station.key in enabled]
        boat = {(round(row["latitude"], 2), round(row["longitude"], 2))
                for row in self.store.latest(hours=MAX_COMPARISON_HOURS, station_id="EXPEDITION_BOAT", per_minute=True)
                if row.get("latitude") is not None and row.get("longitude") is not None}
        return points + sorted(boat)

    def _store_decoded(self, item: GribFile, fingerprint: str, name: str, task_id: str) -> None:
        """Decode a whole forecast into the compact cache and switch to it."""
        path = self._cached_grib_path(fingerprint)
        self._new_caches.add(fingerprint)
        self._set_task(task_id, label="Prepare forecast", filename=name, completed=0,
                       total=len(item.fields), state="running", message="")
        try:
            with self._cache_lock:
                grib_cache.write(item, path, self._sample_points(),
                                 lambda done, total: self._set_task(task_id, completed=done, total=total))
                grib_cache.attach(item, path)
        except Exception:
            self._set_task(task_id, label="Forecast could not be prepared", state="error")
            raise
        self._set_task(task_id, label="Forecasts ready", filename="", state="complete")

    def _queue_decode(self, key: str) -> None:
        if self._background_started:
            self._decode_queue.put(key)

    def _decode_worker(self) -> None:
        while not self.stop_event.is_set():
            try:
                key = self._decode_queue.get(timeout=1)
            except queue.Empty:
                continue
            with self.lock:
                item = self.files.get(key)
                meta = dict(self.file_meta.get(key, {}))
            # A forecast that ended long ago is read from its source when opened,
            # which avoids storing something the clean-up would remove.
            if (isinstance(item, GribFile) and not grib_cache.is_cached(item) and
                    not self._older_than(meta.get("valid_to"), GRIB_STALE_HOURS)):
                try:
                    self._store_decoded(item, meta["fingerprint"], meta.get("source_name") or item.path.name,
                                        "grib-decode")
                except Exception as exc:
                    self.log_error(f"decode:{Path(key).name}", exc)
            if self._decode_queue.empty():
                self._warm_boat_history()

    def _warm_boat_history(self) -> None:
        """Look up forecast wind along the boat's recent track before it is asked for."""
        try:
            rows = [row for row in self.store.latest(hours=MAX_COMPARISON_HOURS, station_id="EXPEDITION_BOAT",
                                                   per_minute=True)
                    if row.get("wind_speed_kn") is not None and not is_water_wind(row)]
            with self.lock:
                files = self._included_files()
            for _key, item in files:
                extent = item.extent
                for row in rows:
                    if self.stop_event.is_set():
                        return
                    if extent and extent[0] <= row["longitude"] <= extent[2] and \
                            extent[1] <= row["latitude"] <= extent[3]:
                        item.wind_at(row["latitude"], row["longitude"],
                                     datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00")))
        except Exception as exc:
            self.log_error("boat-history", exc)

    @staticmethod
    def _batch_id(now: datetime | None = None) -> str:
        return (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")

    def _persist_grib_inventory(self) -> None:
        self.store.set_setting("grib_inventory", self.file_meta)

    def import_grib(self, path: str | Path, source_kind: str = "upload",
                    batch_id: str | None = None, fingerprint: str | None = None,
                    item: GribFile | None = None) -> dict:
        """Add a forecast to the inventory. The source file is never copied."""
        source = Path(path)
        resolved = str(source.resolve())
        fingerprint = fingerprint or self._file_fingerprint(source)
        previous = self.file_meta.get(resolved)
        batch_id = batch_id or self._batch_id()
        if previous and previous.get("fingerprint") == fingerprint and resolved in self.files:
            result = self.file_summary(self.files[resolved], resolved)
            result["scan_status"] = "unchanged"
            return result
        try:
            item = item or self._inspect_cached(source, fingerprint)
            item.path = source
        except Exception as exc:
            self.log_error(f"import:{source.name}", exc)
            raise
        source_stamp = None
        if source.is_file():
            info = source.stat()
            source_stamp = [info.st_size, info.st_mtime_ns]
        imported_at = datetime.now(timezone.utc).isoformat()
        meta = {"fingerprint": fingerprint, "source_path": resolved,
                "source_name": source.name, "source_kind": source_kind,
                "imported_at": imported_at, "timestamp_kind": "Imported at",
                "batch_id": batch_id, "source_stamp": source_stamp,
                "valid_to": max(field.valid_time for field in item.fields).isoformat(),
                "replacement_error": None, "previous_usable": False}
        with self.lock:
            self.files[resolved] = item
            self.file_meta[resolved] = meta
            self._persist_grib_inventory()
        self._new_caches.discard(fingerprint)
        self._queue_decode(resolved)
        result = self.file_summary(item, resolved)
        result["scan_status"] = "replaced" if previous else "loaded"
        return result

    # ----- Met Office UKV ------------------------------------------------
    def start_ukv_download(self, hours: int, extras: bool, bounds: list[float] | None = None) -> None:
        """Begin one user-requested download; progress is shown as a task."""
        reason = ukv.availability()["reason"]
        if reason:
            raise ValueError(reason)
        area = ukv.download_area(bounds)
        if not self._ukv_lock.acquire(blocking=False):
            raise ValueError("A UKV download is already running")
        threading.Thread(target=self._ukv_download, args=(hours, extras, area),
                         name="nightjar-ukv", daemon=True).start()

    def _ukv_download(self, hours: int, extras: bool, area: tuple) -> None:
        task = "ukv-download"
        try:
            self._set_task(task, label="Download Met Office UKV", filename="", completed=0,
                           total=1, state="running", message="Finding the latest run")
            item = ukv.download(hours, extras, self.stop_event, lambda done, total, name: self._set_task(
                task, completed=done, total=total, filename=name, message=""), area=area)
            name = item.path.name
            fingerprint = hashlib.sha256(f"ukv|{name}|{len(item.fields)}|{time.time_ns()}".encode()).hexdigest()
            self._store_decoded(item, fingerprint, name, "ukv-prepare")
            self.import_grib(self.import_dir / name, source_kind="Met Office UKV",
                             fingerprint=fingerprint, item=item)
            self._set_task(task, label="Met Office UKV ready", filename=name, state="complete")
        except Exception as exc:
            self.log_error("ukv", exc)
            self._set_task(task, label="Met Office UKV failed", state="error", message=str(exc))
        finally:
            self._ukv_lock.release()

    def scan_folder(self, folder: str, task_id: str = "grib-scan",
                    latest_only: bool = False) -> list[dict]:
        # v0.5.1 calls this path only from an explicit user request.  The lock
        # still protects against a double-click or two browser tabs starting the
        # same expensive scan concurrently.
        with self.scan_lock:
            return self._scan_folder(folder, task_id, latest_only)

    def _scan_folder(self, folder: str, task_id: str = "grib-scan",
                     latest_only: bool = False) -> list[dict]:
        path = Path(folder).expanduser()
        try:
            if not path.is_dir():
                raise ValueError(f"Folder does not exist: {path}")
            children = list(path.iterdir())
        except ValueError:
            raise
        except OSError as exc:
            raise ValueError(f"Folder is unavailable: {path}") from exc
        self.store.set_setting("grib_folder", str(path))
        self.grib_folder_available = True
        self.grib_folder_message = None
        candidates = []
        for child in children:
            try:
                # Expedition .gre files are protected and are deliberately ignored.
                if child.suffix.lower() == ".gre":
                    continue
                if child.is_file() and child.stat().st_size >= 16:
                    with child.open("rb") as handle:
                        if handle.read(4) == b"GRIB":
                            candidates.append(child)
            except OSError as exc:
                self.log_error(f"scan-list:{child.name}", exc)
        summaries = []
        batch_id = self._batch_id()
        self._set_task(task_id, label="Scan GRIB folder now", completed=0,
                       total=len(candidates), state="running", filename="")
        # Hashing is I/O-bound and benefits from a small bounded pool. The scan
        # itself reads metadata only; values are decoded by the background worker.
        fingerprints: dict[Path, str | Exception] = {}
        with ThreadPoolExecutor(max_workers=min(MAX_IO_WORKERS, max(1, len(candidates)))) as pool:
            future_paths = {pool.submit(self._file_fingerprint, child): child for child in candidates}
            for future in as_completed(future_paths):
                child = future_paths[future]
                try:
                    fingerprints[child] = future.result()
                except Exception as exc:
                    fingerprints[child] = exc
        # Decode just enough metadata to select the newest run per model. Older
        # runs are not imported or placed in the active GRIB inventory.
        skipped = []
        if latest_only:
            winners = {}
            for child in candidates:
                fingerprint = fingerprints[child]
                if isinstance(fingerprint, Exception):
                    continue  # Preserve the existing per-file error report below.
                try:
                    item = self._inspect_cached(child, fingerprint)
                    current = winners.get(item.model)
                    if current is None or (item.reference_time, child.name) > (current[0].reference_time, current[1].name):
                        winners[item.model] = (item, child)
                except Exception:
                    continue  # Existing scan path reports invalid files.
            selected = {child for _, child in winners.values()}
            for child in candidates:
                fingerprint = fingerprints[child]
                if isinstance(fingerprint, Exception) or child in selected:
                    continue
                try:
                    item = self._inspect_cached(child, fingerprint)
                except Exception:
                    continue
                skipped.append({"name": child.name, "path": str(child.resolve()),
                                "scan_status": "skipped_older_run", "model": item.model})
            skipped_paths = {Path(x["path"]) for x in skipped}
            candidates = [child for child in candidates if child.resolve() not in skipped_paths]
        for index, child in enumerate(candidates, 1):
            self._set_task(task_id, filename=child.name, completed=index - 1)
            try:
                fingerprint = fingerprints[child]
                if isinstance(fingerprint, Exception):
                    raise fingerprint
                resolved = str(child.resolve())
                previous = self.file_meta.get(resolved)
                if previous and previous.get("fingerprint") == fingerprint:
                    if resolved not in self.files:
                        self.files[resolved] = self._inspect_cached(child, fingerprint)
                        self._queue_decode(resolved)
                    result = self.file_summary(self.files[resolved], resolved)
                    result["scan_status"] = "unchanged"
                else:
                    result = self.import_grib(child, source_kind="folder scan",
                                              batch_id=batch_id)
                summaries.append(result)
            except Exception as exc:
                self.log_error(f"scan:{child.name}", exc)
                resolved = str(child.resolve())
                previous = self.file_meta.get(resolved)
                retained = False
                if previous:
                    previous["replacement_error"] = f"{type(exc).__name__}: {exc}"
                    previous["previous_usable"] = True
                    current = self.files.get(resolved)
                    cache = self._cached_grib_path(str(previous.get("fingerprint")))
                    if current is not None and grib_cache.is_cached(current):
                        retained = True
                    elif cache.is_file():
                        try:
                            self.files[resolved] = grib_cache.read(cache, child)
                            retained = True
                        except Exception as cache_exc:
                            self.log_error(f"grib-cache:{child.name}", cache_exc)
                    if not retained:
                        # Its values were still in the file that has been replaced.
                        self.files.pop(resolved, None)
                    self._persist_grib_inventory()
                summaries.append({"name": child.name, "path": resolved,
                                  "scan_status": "replacement_failed",
                                  "error": str(exc), "previous_usable_retained": retained})
            finally:
                self._set_task(task_id, completed=index)
        summaries.extend(skipped)
        self.scan_results = summaries
        self._prune_grib_cache()
        self._set_task(task_id, label="GRIB folder scan complete", filename="",
                       completed=len(candidates), total=len(candidates), state="complete",
                       message=f"{len(candidates)} forecast files checked; {len(skipped)} older runs skipped")
        return summaries

    @staticmethod
    def forecast_id(item: GribFile, fingerprint: str = "") -> str:
        return hashlib.sha256(f"{item.path.resolve()}|{fingerprint}".encode("utf-8")).hexdigest()[:16]

    def _file_id(self, key: str) -> str:
        fingerprint = self.file_meta.get(key, {}).get("fingerprint", "")
        return hashlib.sha256(f"{key}|{fingerprint}".encode("utf-8")).hexdigest()[:16]

    def file_summary(self, item: GribFile, key: str | None = None) -> dict:
        key = key or str(item.path.resolve())
        meta = self.file_meta.get(key, {})
        decoded = sum(f.values is not None for f in item.fields)
        parameters = sorted({getattr(f, "name", f"{getattr(f, 'discipline', '?')}:{getattr(f, 'category', '?')}:{getattr(f, 'parameter', '?')}") for f in item.fields})
        times = [f.valid_time for f in item.fields]
        excluded_paths = set(self.store.get_setting("excluded_grib_paths", []))
        excluded_batches = set(self.store.get_setting("excluded_grib_batches", []))
        batch_id = meta.get("batch_id", "legacy")
        included = key not in excluded_paths and batch_id not in excluded_batches
        layers = item.layer_catalog() if hasattr(item, "layer_catalog") else {}
        category = ("marine" if any(name in layers for name in ("currents", "waves"))
                    else "wind" if any(name in layers for name in ("wind", "gust"))
                    else "other")
        return {"id": self._file_id(key),
                "name": meta.get("source_name") or item.path.name,
                "path": str(item.path), "model": item.model,
                "centre": getattr(item, "centre", None), "reference_time": item.reference_time.isoformat(),
                "valid_from": min(times).isoformat(), "valid_to": max(times).isoformat(),
                "field_count": len(item.fields), "decoded_fields": decoded,
                "parameters": parameters, "extent": item.extent,
                "layers": layers, "category": category,
                "map_times": [value.isoformat() for value in getattr(item, "map_times", sorted(set(times)))],
                "warnings": getattr(item, "warnings", [])[:8], "fingerprint": meta.get("fingerprint"),
                "batch_id": batch_id, "included": included, "source_kind": meta.get("source_kind"),
                "imported_at": meta.get("imported_at"),
                "timestamp_kind": meta.get("timestamp_kind", "Imported at"),
                "replacement_error": meta.get("replacement_error"),
                "previous_usable": bool(meta.get("previous_usable"))}

    def remove_grib(self, forecast_id: str) -> dict:
        """Take a forecast out of the app. The original file is never touched."""
        with self.lock:
            key = next((key for key in self.files if self._file_id(key) == forecast_id), None)
            if key is None:
                raise ValueError("Unknown GRIB")
            name = self.file_meta.get(key, {}).get("source_name") or self.files[key].path.name
            del self.files[key]
            self._new_caches.discard((self.file_meta.pop(key, None) or {}).get("fingerprint"))
            self._persist_grib_inventory()
            excluded = self.store.get_setting("excluded_grib_paths", [])
            if key in excluded:
                self.store.set_setting("excluded_grib_paths", [path for path in excluded if path != key])
        # Deletes only the app's own decoded copy. It can wait for a decode that
        # is still running, so the page is not made to wait for it.
        threading.Thread(target=self._prune_grib_cache, name="nightjar-prune", daemon=True).start()
        return {"removed": name}

    def _included_files(self) -> list[tuple[str, GribFile]]:
        excluded_paths = set(self.store.get_setting("excluded_grib_paths", []))
        excluded_batches = set(self.store.get_setting("excluded_grib_batches", []))
        included = [(key, item) for key, item in self.files.items()
                    if key not in excluded_paths and self.file_meta.get(key, {}).get("batch_id", "legacy")
                    not in excluded_batches]
        if self.store.get_setting("latest_run_only", False):
            latest = {}
            for key, item in included:
                if item.model not in latest or item.reference_time > latest[item.model][1].reference_time:
                    latest[item.model] = (key, item)
            return list(latest.values())
        return included

    def _forecast_by_id(self, forecast_id: str) -> GribFile:
        with self.lock:
            item = next((candidate for key, candidate in self._included_files()
                         if self._file_id(key) == forecast_id), None)
        if item is None:
            raise ValueError("The selected forecast is no longer loaded")
        return item

    def forecast_map(self, forecast_id: str, valid_time: str,
                     layers: list[str] | None = None,
                     bounds: list[float] | None = None) -> dict:
        item = self._forecast_by_id(forecast_id)
        try:
            when = datetime.fromisoformat(valid_time.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("valid_time must be an ISO 8601 timestamp") from exc
        if not layers:
            return {"forecast_id": forecast_id, "name": item.path.name,
                    "model": item.model, **item.map_layer(when)}
        return {"forecast_id": forecast_id, "name": item.path.name,
                "model": item.model, "valid_time": when.isoformat(),
                "overlays": [item.map_window(when, layer, tuple(bounds)) if bounds
                             else item.map_layer(when, layer=layer) for layer in layers]}

    def meteogram(self, forecast_id: str, lat: float, lon: float) -> dict:
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Meteogram latitude/longitude is invalid")
        item = self._forecast_by_id(forecast_id)
        rows = []
        for when in item.map_times:
            values = item.point_values(lat, lon, when)
            if values:
                rows.append({"valid_time": when.isoformat(), "values": values})
        return {"forecast_id": forecast_id, "model": item.model,
                "name": item.path.name, "latitude": lat, "longitude": lon,
                "rows": rows, "layers": item.layer_catalog()}

    def status(self) -> dict:
        with self.lock:
            files = [self.file_summary(item, key) for key, item in self.files.items()]
        batches = []
        for batch_id in sorted({item["batch_id"] for item in files}, reverse=True):
            members = [item for item in files if item["batch_id"] == batch_id]
            batches.append({"id": batch_id, "included": any(item["included"] for item in members),
                            "file_count": len(members),
                            "imported_at": min((item.get("imported_at") or "" for item in members), default=""),
                            "timestamp_kind": "Imported at"})
        station_management = self.station_management()
        station_summary = {name: sum(item["status"] == name for item in station_management)
                           for name in ("live", "stale", "no_recent_data", "disabled", "feed_error")}
        station_summary["configured"] = len(station_management)
        model_runs = []
        for model in sorted({item["model"] for item in files}):
            runs = sorted({item["reference_time"] for item in files if item["model"] == model}, reverse=True)
            model_runs.append({"model": model, "runs": runs, "latest": runs[0] if runs else None,
                               "file_count": sum(item["model"] == model for item in files)})
        preferences = {"units": self.store.get_setting("display_units", "nautical"),
                       "timezone": self.store.get_setting("display_timezone", "UTC"),
                       "latest_run_only": bool(self.store.get_setting("latest_run_only", False))}
        return {"version": __version__, "started": self.started.isoformat(),
                "grib_folder": self.store.get_setting("grib_folder", ""),
                "grib_folder_available": self.grib_folder_available,
                "grib_folder_needs_selection": not self.grib_folder_available,
                "grib_folder_message": self.grib_folder_message,
                "basemap": self.basemap_status(),
                "files": sorted(files, key=lambda x: (x["category"], x["model"].casefold(),
                                                       x.get("imported_at") or "", x["reference_time"]),
                                reverse=False),
                "grib_batches": batches, "model_runs": model_runs,
                "last_scan_results": self.scan_results,
                "tasks": sorted(self.tasks.values(), key=lambda item: item.get("updated_at", ""), reverse=True)[:8],
                "preferences": preferences, "presets": MAP_PRESETS,
                "decoder": {"numpy": getattr(np, "__version__", None),
                            "mode": "fast (NumPy)" if np is not None else "slow (NumPy is not installed)"},
                "ukv": {**ukv.availability(), "running": self._ukv_lock.locked()},
                "performance": {"memory": process_memory(), "grib_loads": self.load_metrics[-20:],
                                "decoded_object_cache": len(self._grib_by_fingerprint)},
                "grib_folder_scan": {"mode": "manual", "automatic": False,
                                     "last_result_count": len(self.scan_results)},
                "replay": self.replay_status(),
                "stations": self.store.stations(), "last_observation_refresh": self.last_refresh,
                "station_management": station_management, "station_summary": station_summary,
                "refresh_minutes": int(self.store.get_setting("refresh_minutes", 5)),
                "station_updates_enabled": self.station_updates_enabled(),
                "observation_refresh_status": self.refresh_status,
                "observation_refresh_details": self.refresh_details,
                "observation_error": self.refresh_error, "errors": self.errors[-10:]}

    def index_basemaps(self, task_id: str = "basemap-index") -> dict:
        with self.basemap_lock:
            result = self._index_basemaps(task_id)
        self._prepare_charts()
        return result

    def _index_basemaps(self, task_id: str = "basemap-index") -> dict:
        folder_text = self.store.get_setting("basemap_folder", "")
        if not folder_text:
            return {"tiles": [], "skipped": [], "files": []}
        folder = Path(folder_text).expanduser()
        if not folder.is_dir():
            raise ValueError(f"Folder does not exist: {folder}")
        candidates = sorted((child for child in folder.rglob("*")
                             if child.is_file() and child.suffix.lower() in BASEMAP_EXTENSIONS),
                            key=lambda child: child.relative_to(folder).as_posix())
        files = [child.relative_to(folder).as_posix() for child in candidates]
        cache_key = str(folder.resolve())
        previous = self._basemap_index.get(cache_key) or {}
        previous_entries = previous.get("entries", {})
        indexed = {"tiles": [], "skipped": [], "files": files, "entries": {},
                   "indexed_at": datetime.now(timezone.utc).isoformat(),
                   "reused_count": 0, "reindexed_count": 0}
        self._set_task(task_id, label="Index external charts", completed=0,
                       total=len(files), state="running", filename="")
        for position, (name, candidate) in enumerate(zip(files, candidates), 1):
            self._set_task(task_id, filename=name, completed=position - 1)
            try:
                stat = candidate.stat()
                signature = f"{stat.st_size}:{stat.st_mtime_ns}"
                old = previous_entries.get(name)
                if old and old.get("signature") == signature:
                    entry = old
                    indexed["reused_count"] += 1
                elif candidate.suffix.lower() != ".kap":
                    entry = {"signature": signature, "skipped": True,
                             "reason": "Plain image has no dependable embedded calibration; use single-chart mode"}
                    indexed["reindexed_count"] += 1
                else:
                    chart = inspect_kap(candidate)
                    entry = {"signature": signature, "tile": {"name": name, **chart.public_dict()}}
                    indexed["reindexed_count"] += 1
                indexed["entries"][name] = entry
                if entry.get("tile"):
                    indexed["tiles"].append(entry["tile"])
                elif entry.get("skipped"):
                    indexed["skipped"].append({"name": name, "reason": entry.get("reason", "Not indexed")})
            except Exception as exc:
                reason = f"{type(exc).__name__}: {exc}"
                indexed["entries"][name] = {"signature": "error", "skipped": True, "reason": reason}
                indexed["skipped"].append({"name": name, "reason": reason})
                indexed["reindexed_count"] += 1
            self._set_task(task_id, completed=position)
        self._basemap_index[cache_key] = indexed
        try:
            temp = self._basemap_index_file.with_suffix(".tmp")
            temp.write_text(json.dumps({"folder": cache_key, "index": indexed}), encoding="utf-8")
            atomic_replace_with_retry(temp, self._basemap_index_file)
        except OSError as exc:
            self.log_error("basemap-index-cache", exc)
        self._set_task(task_id, label="External chart index ready", filename="",
                       completed=len(files), total=len(files), state="complete",
                       message=(f"{len(indexed['tiles'])} calibrated KAP charts; "
                                f"{indexed['reused_count']} unchanged reused"))
        return indexed

    @staticmethod
    def _coverage_gaps(tiles: list[dict], bounds: list[float]) -> list[dict]:
        """Sample analysis bounds so diagnostics distinguish package gaps from rendering."""
        if not tiles:
            return [{"region": "analysis area", "reason": "no indexed KAP coverage"}]
        west, south, east, north = bounds
        gaps = []
        for yi in range(4):
            for xi in range(6):
                lon = west + (xi + .5) * (east - west) / 6
                lat = south + (yi + .5) * (north - south) / 4
                if not any(tile["bounds"][0] <= lon <= tile["bounds"][2] and
                           tile["bounds"][1] <= lat <= tile["bounds"][3] for tile in tiles):
                    gaps.append({"region": f"{lat:.2f}N, {lon:.2f}E", "reason": "no KAP tile covers sample"})
        return gaps

    def basemap_status(self, include_tiles: bool = False) -> dict:
        """Return selectable images from the configured external folder.

        Source images and KAP charts are read in place and never copied into the
        repository. KAP calibration is read from the BSB header; a browser-ready
        PNG derivative is cached under the local application state directory.
        Plain image bounds remain explicit because PNG/JPEG/WebP files do not
        have one dependable calibration format.
        """
        folder_text = self.store.get_setting("basemap_folder", "")
        selected = self.store.get_setting("basemap_selected", "")
        bounds = self.store.get_setting("basemap_bounds", [-12.0, 47.0, 4.0, 56.0])
        analysis_bounds = self.store.get_setting("basemap_analysis_bounds", bounds)
        select_all = bool(self.store.get_setting("basemap_select_all", False))
        enabled = bool(self.store.get_setting("basemap_enabled", False))
        files: list[str] = []
        error = None
        metadata = None
        tiles: list[dict] = []
        skipped: list[dict] = []
        coverage = None
        indexed_total = reused_count = reindexed_count = 0
        coverage_gaps: list[dict] = []
        if folder_text:
            folder = Path(folder_text).expanduser()
            if not folder.exists() or not folder.is_dir():
                error = f"Folder does not exist: {folder}"
            else:
                cache_key = str(folder.resolve())
                indexed = self._basemap_index.get(cache_key)
                files = list(indexed.get("files", [])) if indexed else []
                indexed_total = len(indexed.get("tiles", [])) if indexed else 0
                reused_count = int(indexed.get("reused_count", 0)) if indexed else 0
                reindexed_count = int(indexed.get("reindexed_count", 0)) if indexed else 0
                if select_all:
                    indexed = indexed or {"tiles": [], "skipped": [], "files": []}
                    skipped = indexed.get("skipped", [])
                    west, south, east, north = [float(value) for value in analysis_bounds]
                    def intersects(tile):
                        tw, ts, te, tn = tile["bounds"]
                        return max(west, tw) < min(east, te) and max(south, ts) < min(north, tn)
                    tiles = [tile for tile in indexed.get("tiles", []) if intersects(tile)]
                    coverage_gaps = self._coverage_gaps(tiles, [west, south, east, north])
                    tiles.sort(key=lambda tile: (tile.get("scale") or 10**12, tile["name"]), reverse=True)
                    if tiles:
                        coverage = [min(tile["bounds"][0] for tile in tiles),
                                    min(tile["bounds"][1] for tile in tiles),
                                    max(tile["bounds"][2] for tile in tiles),
                                    max(tile["bounds"][3] for tile in tiles)]
                        bounds = coverage
                        metadata = {"format": "KAP collection", "projection": "mercator",
                                    "attribution": tiles[0]["attribution"]}
                    elif files and indexed.get("tiles"):
                        error = "No calibrated KAP tile intersects the configured analysis area"
                if selected not in files:
                    selected = files[0] if files else ""
                if not select_all and selected and Path(selected).suffix.lower() == ".kap":
                    try:
                        chart = inspect_kap(folder / selected)
                        metadata = chart.public_dict()
                        bounds = metadata["bounds"]
                    except KapError as exc:
                        error = f"KAP chart cannot be used: {exc}"
        return {"folder": folder_text, "files": files, "selected": selected,
                "select_all": select_all, "tiles": tiles if include_tiles else [], "coverage": coverage,
                "analysis_bounds": analysis_bounds,
                "file_count": len(files), "indexed_count": indexed_total, "reused_count": reused_count,
                "reindexed_count": reindexed_count,
                "intersecting_count": len(tiles),
                "skipped_count": len(skipped), "skipped": skipped[:100],
                "coverage_gaps": coverage_gaps[:100],
                "bounds": bounds, "format": metadata.get("format") if metadata else "image",
                "projection": metadata.get("projection") if metadata else "linear",
                "width": metadata.get("width") if metadata else None,
                "height": metadata.get("height") if metadata else None,
                "scale": metadata.get("scale") if metadata else None,
                "attribution": metadata.get("attribution") if metadata else None,
                "enabled": enabled and bool(tiles if select_all else selected) and not error,
                "requested_enabled": enabled, "error": error,
                 "index_ready": bool(folder_text and self._basemap_index.get(str(Path(folder_text).expanduser().resolve()))),
                 "notice": "Weather analysis only - not for navigation"}

    def basemap_tiles(self, bounds: list[float], metres_per_pixel: float) -> dict:
        status = self.basemap_status(include_tiles=True)
        if not status.get("select_all"):
            return {"tiles": [{"name": status["selected"], "bounds": status["bounds"],
                               "projection": status["projection"], "scale": status.get("scale"),
                               "format": status["format"], "width": status["width"],
                               "height": status["height"]}] if status.get("selected") else []}
        west, south, east, north = bounds
        visible = [tile for tile in status.get("tiles", [])
                   if max(west, tile["bounds"][0]) < min(east, tile["bounds"][2])
                   and max(south, tile["bounds"][1]) < min(north, tile["bounds"][3])]
        if not visible:
            return {"tiles": [], "coverage": status.get("coverage"),
                    "visible_at_scale": 0, "selected_count": 0, "truncated": False,
                    "viewport_coverage_gaps": self._coverage_gaps([], bounds),
                    "fallback_required": True}
        target_scale = max(1.0, metres_per_pixel * 3779.53)
        def scale_distance(tile: dict) -> float:
            return abs(math.log(max(1.0, tile.get("scale") or target_scale) / target_scale))

        chosen = min(visible, key=scale_distance)
        scale = chosen.get("scale")
        same_scale = [tile for tile in visible if tile.get("scale") == scale]
        # Build a coverage-aware set rather than truncating one exact scale by
        # filename or centre distance.  Adjacent chart packages commonly have
        # slightly different scale denominators; exact-scale filtering could
        # therefore leave a blank edge (including the reported east-of-IoW
        # viewport) even though another indexed chart covered it.
        centre_lon, centre_lat = (west + east) / 2, (south + north) / 2
        samples = [(west + (xi + .5) * (east - west) / 8,
                    south + (yi + .5) * (north - south) / 6)
                   for yi in range(6) for xi in range(8)]

        def covers(tile: dict, sample: tuple[float, float]) -> bool:
            tw, ts, te, tn = tile["bounds"]
            return tw <= sample[0] <= te and ts <= sample[1] <= tn

        def centre_distance(tile: dict) -> float:
            return (
                ((tile["bounds"][0] + tile["bounds"][2]) / 2 - centre_lon) ** 2 +
                ((tile["bounds"][1] + tile["bounds"][3]) / 2 - centre_lat) ** 2
            )

        remaining = list(visible)
        uncovered = set(range(len(samples)))
        selected: list[dict] = []
        while remaining and uncovered and len(selected) < MAX_BASEMAP_TILES:
            best = min(remaining, key=lambda tile: (
                -sum(covers(tile, samples[index]) for index in uncovered),
                scale_distance(tile), centre_distance(tile), tile["name"]))
            newly_covered = {index for index in uncovered if covers(best, samples[index])}
            if not newly_covered:
                break
            selected.append(best)
            remaining.remove(best)
            uncovered -= newly_covered

        # Fill spare slots with the most appropriate intersecting charts so
        # panning within the current request does not immediately need a second
        # fetch. Draw broad charts first and detail charts last in the browser.
        remaining.sort(key=lambda tile: (scale_distance(tile), centre_distance(tile), tile["name"]))
        selected.extend(remaining[:max(0, MAX_BASEMAP_TILES - len(selected))])
        selected.sort(key=lambda tile: (tile.get("scale") or target_scale), reverse=True)
        if self._background_started and status.get("enabled"):
            self.charts.prepare((Path(status["folder"]).expanduser() / tile["name"] for tile in selected), first=True)
        same_scale.sort(key=lambda tile: (
            ((tile["bounds"][0] + tile["bounds"][2]) / 2 - centre_lon) ** 2 +
            ((tile["bounds"][1] + tile["bounds"][3]) / 2 - centre_lat) ** 2,
            tile["name"]))
        return {"tiles": selected, "coverage": status.get("coverage"),
                "target_scale": round(target_scale), "selected_scale": scale,
                "visible_total": len(visible), "visible_at_scale": len(same_scale),
                "selected_count": len(selected),
                "truncated": len(visible) > len(selected),
                "coverage_gaps": status.get("coverage_gaps", []),
                "viewport_coverage_gaps": self._coverage_gaps(visible, bounds),
                "selected_coverage_gaps": self._coverage_gaps(selected, bounds),
                "fallback_required": bool(self._coverage_gaps(selected, bounds))}

    def configure_basemap(self, body: dict) -> dict:
        if "folder" in body:
            folder = Path(str(body.get("folder") or "")).expanduser()
            if not folder.exists() or not folder.is_dir():
                raise ValueError(f"Basemap folder does not exist: {folder}")
            self.store.set_setting("basemap_folder", str(folder))
            self.index_basemaps()
        status = self.basemap_status()
        if "selected" in body:
            selected = Path(str(body.get("selected") or "").replace("\\", "/")).as_posix()
            if selected and selected not in status["files"]:
                raise ValueError("Selected basemap is not a supported image in the configured folder")
            self.store.set_setting("basemap_selected", selected)
        if "select_all" in body:
            self.store.set_setting("basemap_select_all", bool(body["select_all"]))
        if "analysis_bounds" in body:
            values = [float(value) for value in body["analysis_bounds"]]
            if len(values) != 4 or not (-180 <= values[0] < values[2] <= 180 and
                                        -90 <= values[1] < values[3] <= 90):
                raise ValueError("Analysis bounds are invalid")
            self.store.set_setting("basemap_analysis_bounds", values)
        selected_status = self.basemap_status()
        if body.get("enabled") or "select_all" in body or "analysis_bounds" in body:
            self._prepare_charts()
        if "bounds" in body and selected_status.get("format") != "KAP":
            values = [float(value) for value in body["bounds"]]
            if len(values) != 4:
                raise ValueError("Basemap bounds require west, south, east and north")
            west, south, east, north = values
            if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
                raise ValueError("Basemap bounds are invalid")
            self.store.set_setting("basemap_bounds", values)
        if "enabled" in body:
            self.store.set_setting("basemap_enabled", bool(body["enabled"]))
        return self.basemap_status(include_tiles=True)

    def basemap_path(self, name: str) -> Path:
        status = self.basemap_status()
        if not status["folder"]:
            raise ValueError("No external basemap folder is configured")
        safe_name = Path(name.replace("\\", "/")).as_posix()
        if safe_name.startswith("../") or safe_name not in status["files"]:
            raise ValueError("Unknown basemap image")
        folder = Path(status["folder"]).resolve()
        path = (folder / safe_name).resolve()
        if folder not in path.parents or path.suffix.lower() not in BASEMAP_EXTENSIONS:
            raise ValueError("Basemap path is outside the configured folder")
        return path

    def rendered_basemap_path(self, name: str) -> Path:
        """Return a browser-readable image for a selected external basemap."""
        path = self.basemap_path(name)
        if path.suffix.lower() != ".kap":
            return path
        _chart, rendered = cached_png(path, self.basemap_cache_dir)
        return rendered

    def basemap_tile(self, name: str, level: int, x: int, y: int) -> bytes | None:
        """One small PNG of a chart, or None while the chart is being prepared."""
        path = self.basemap_path(name)
        if path.suffix.lower() != ".kap":
            raise ValueError("Only KAP charts are divided into tiles")
        tiles = self.charts.get(path)
        return None if tiles is None else tiles.read(level, x, y)

    def _chart_progress(self, finished: int, total: int, name: str) -> None:
        self._set_task("chart-tiles", label="Prepare charts" if finished < total else "Charts ready",
                       filename=name, completed=finished, total=total,
                       state="running" if finished < total else "complete", message="")

    def _prepare_charts(self) -> None:
        """Prepare the charts of the analysis area before they are looked at, broadest first."""
        status = self.basemap_status(include_tiles=True)
        if not (self._background_started and status.get("enabled") and status.get("select_all")):
            return
        charts = sorted(status["tiles"], key=lambda tile: -(tile.get("scale") or 0))[:MAX_PREPARED_CHARTS]
        self.charts.clear_background()
        self.charts.prepare(Path(status["folder"]).expanduser() / tile["name"] for tile in charts)

    def boat_track(self, hours: int, now: datetime | None = None) -> dict:
        hours = max(1, min(MAX_COMPARISON_HOURS, int(hours)))
        return {"hours": hours, "segments": track_segments(self.store.boat_track(hours, now))}

    def replay_status(self) -> dict:
        source_path = self.store.get_setting("replay_source_path", "")
        source_id = self.store.get_setting("replay_source_id", "")
        summary = self.replay_summary or (self.replay.summary(source_id) if source_id else None)
        live = self.live_expedition.public_status()
        return {"configured": bool(source_path), "source_path": source_path,
                "source_id": source_id, "start_utc": self.store.get_setting("replay_start_utc", ""),
                "summary": summary, "read_only": True,
                "live_expedition_connected": bool(live.get("connected")),
                "live": live,
                "notice": "Copied replay and separate read-only live Expedition acquisition"}

    def configure_live_expedition(self, body: dict) -> dict:
        status = self.live_expedition.configure(body)
        self.store.set_setting("live_expedition", self.live_expedition.config)
        return status

    def configure_replay(self, body: dict) -> dict:
        source_text = str(body.get("path") or self.store.get_setting("replay_source_path", "")).strip()
        if not source_text:
            raise ValueError("A copied Expedition logfile.csv path is required")
        source = Path(source_text).expanduser()
        self._set_task("replay-index", label="Index copied boat log", filename=source.name,
                       completed=0, total=1, state="running")
        self.replay_summary = self.replay.index_copy(
            source, progress=lambda count, name: self._set_task(
                "replay-index", filename=name, message=f"{count:,} sparse rows indexed"))
        self.store.set_setting("replay_source_path", str(source.resolve()))
        self.store.set_setting("replay_source_id", self.replay_summary["source_id"])
        start = str(body.get("start_utc") or self.store.get_setting("replay_start_utc", "") or
                    self.replay_summary.get("first_utc") or "")
        if start:
            try:
                parsed = datetime.fromisoformat(start.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                start = parsed.astimezone(timezone.utc).isoformat()
            except ValueError as exc:
                raise ValueError("Replay start must be an ISO 8601 timestamp") from exc
        self.store.set_setting("replay_start_utc", start)
        self._set_task("replay-index", label="Copied boat log ready", filename=source.name,
                       completed=1, total=1, state="complete",
                       message="Read-only source verified unchanged")
        return self.replay_status()

    def replay_timeline(self, start_utc: str | None = None, limit: int = 6000) -> dict:
        source_id = self.store.get_setting("replay_source_id", "")
        if not source_id:
            raise ValueError("No copied Expedition log is configured")
        start = start_utc or self.store.get_setting("replay_start_utc", "") or None
        payload = self.replay.timeline(source_id, start, limit)
        payload["summary"] = self.replay.summary(source_id)
        return payload

    def enabled_station_keys(self) -> set[str]:
        disabled = set(self.store.get_setting("disabled_stations", []))
        return {station.key for station in STATION_CATALOG if station.key not in disabled}

    def station_management(self) -> list[dict]:
        now = datetime.now(timezone.utc)
        disabled = set(self.store.get_setting("disabled_stations", []))
        attempts: dict[str, dict] = {}
        for provider in (self.refresh_details or {}).get("providers", []):
            for result in provider.get("stations", []):
                attempts[station_key(provider.get("provider", ""), result.get("station_id", ""))] = result
        output = []
        for definition in STATION_CATALOG:
            latest = self.store.station(definition.provider, definition.station_id)
            enabled = definition.key not in disabled
            attempt = attempts.get(definition.key)
            age_minutes = None
            if latest:
                try:
                    observed = datetime.fromisoformat(latest["observed_at"].replace("Z", "+00:00"))
                    age_minutes = max(0, int((now - observed).total_seconds() // 60))
                except (TypeError, ValueError):
                    pass
            if not enabled:
                status, reason = "disabled", "Disabled by user; cached history retained"
            elif attempt and not attempt.get("ok"):
                status, reason = "feed_error", (attempt.get("error") or "Latest refresh failed") + \
                    ("; cached reading retained" if latest else "")
            elif latest is None:
                status, reason = "no_recent_data", "No cached observation"
            elif age_minutes is None or age_minutes > definition.freshness_minutes:
                status = "stale"
                reason = f"Older than {definition.freshness_minutes} minute source threshold"
            else:
                status, reason = "live", None
            output.append({**definition.public_dict(), "enabled": enabled, "status": status,
                           "exclusion_reason": reason, "age_minutes": age_minutes,
                           "last_observed_at": latest.get("observed_at") if latest else None,
                           "latest": latest, "last_attempt": attempt,
                           "quality": latest.get("quality") if latest else None})
        boat = self.store.station("Expedition", "EXPEDITION_BOAT")
        if boat:
            age_minutes = max(0, int((now - datetime.fromisoformat(
                boat["observed_at"].replace("Z", "+00:00"))).total_seconds() // 60))
            live = self.live_expedition.public_status()
            output.append({"provider": "Expedition", "station_id": "EXPEDITION_BOAT",
                           "station_name": "Nightjar (live Expedition)",
                           "key": "Expedition|EXPEDITION_BOAT", "region": "Boat",
                           "station_type": "moving platform", "variables": ["wind", "direction", "position"],
                           "latitude": boat["latitude"], "longitude": boat["longitude"],
                           "enabled": True, "status": "live" if live.get("connected") and age_minutes <= 5 else "stale",
                           "exclusion_reason": None if age_minutes <= 5 else "Live source disconnected or older than 5 minutes",
                           "age_minutes": age_minutes, "last_observed_at": boat["observed_at"],
                           "latest": boat, "last_attempt": None, "quality": boat.get("quality")})
        return output

    def station_updates_enabled(self) -> bool:
        return bool(self.store.get_setting("station_updates_enabled", True))

    def refresh_observations(self) -> dict:
        attempted_at = datetime.now(timezone.utc).isoformat()
        refresh = fetch_observations(self.enabled_station_keys())
        count = self.store.add_observations(refresh.observations)
        details = refresh.diagnostic()
        details.update({"attempted_at": attempted_at, "stored": count})
        self.refresh_status = refresh.outcome
        self.refresh_details = details

        if refresh.outcome in ("success", "skipped"):
            self.last_refresh = attempted_at
            self.refresh_error = None
        elif refresh.outcome == "partial":
            self.last_refresh = attempted_at
            failed = ", ".join(value.rsplit("|", 1)[-1] for value in details["failed_stations"])
            self.refresh_error = f"Partial observation refresh; failed stations: {failed}"
            self.log_error("observations", RuntimeError(self.refresh_error))
        else:
            failed = ", ".join(value.rsplit("|", 1)[-1] for value in details["failed_stations"])
            self.refresh_error = f"Total observation refresh failure; failed stations: {failed}"
            self.log_error("observations", RuntimeError(self.refresh_error))
        return details

    def comparison(self, station_id: str, hours: int = 48,
                   now: datetime | None = None, mae_limit_kn: float = 5.0,
                   maae_limit_deg: float = 20.0, overlap_only: bool = True) -> dict:
        hours = max(3, min(MAX_COMPARISON_HOURS, int(hours)))
        mae_limit_kn = max(0.1, min(100.0, float(mae_limit_kn)))
        maae_limit_deg = max(1.0, min(180.0, float(maae_limit_deg)))
        window_end = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        window_start = window_end - timedelta(hours=hours)
        matches = [station for station in STATION_CATALOG if station.station_id == station_id]
        if matches and all(station.key not in self.enabled_station_keys() for station in matches):
            raise ValueError("This station is disabled and excluded from comparison")
        stored = self.store.latest(hours=hours, station_id=station_id, now=window_end,
                                   per_minute=station_id == "EXPEDITION_BOAT")
        observations = [row for row in stored if not is_water_wind(row)]
        with self.lock:
            files = list(self._included_files())
        series: dict[str, list[dict]] = {}
        evidence: dict[str, dict] = {}
        exclusions: dict[str, int] = {"missing_observed_wind": 0,
                                      "water_relative_wind": len(stored) - len(observations),
                                      "direction_calm": 0,
                                      "direction_variable_or_missing": 0}
        eligible_observations = [obs for obs in observations if obs.get("wind_speed_kn") is not None]
        exclusions["missing_observed_wind"] = len(observations) - len(eligible_observations)
        bases = [f"{item.model} · {item.reference_time:%d %b %H%MZ}" for _key, item in files]
        labels, wind_ranges = [], []
        for index, (key, item) in enumerate(files):
            base = bases[index]
            meta = self.file_meta.get(key, {})
            name = meta.get("source_name") or item.path.name
            label = base if bases.count(base) == 1 else f"{base} · {name}"
            labels.append(label)
            wind_times = [field.valid_time for field in item.fields
                          if (field.discipline, field.category, field.parameter) in ((0, 2, 2), (0, 2, 3))
                          and field.values is not None and len(field.values)]
            wind_ranges.append((min(wind_times), max(wind_times)) if wind_times else None)
            series[label] = []
            evidence[label] = {"model": item.model, "run_time": item.reference_time.isoformat(),
                               "file": name, "batch_id": meta.get("batch_id", "legacy"),
                               "matched": [], "exclusions": {}}
        for obs in observations:
            if obs.get("wind_speed_kn") is None:
                continue
            when = datetime.fromisoformat(obs["observed_at"].replace("Z", "+00:00"))
            observed_speed = float(obs["wind_speed_kn"])
            observed_direction = obs.get("wind_direction_deg")
            direction_reason = None
            if observed_speed <= 0.5:
                direction_reason = "calm"
                exclusions["direction_calm"] += 1
            elif observed_direction is None:
                direction_reason = "variable_or_missing"
                exclusions["direction_variable_or_missing"] += 1
            for index, (key, item) in enumerate(files):
                label, wind_range = labels[index], wind_ranges[index]
                reason = None
                extent = item.extent
                if extent and not (extent[0] <= obs["longitude"] <= extent[2]
                                   and extent[1] <= obs["latitude"] <= extent[3]):
                    reason = "outside_model_coverage"
                if not reason and (not wind_range or not wind_range[0] <= when <= wind_range[1]):
                    reason = "outside_forecast_valid_time"
                if reason:
                    bucket = evidence[label]["exclusions"]
                    bucket[reason] = bucket.get(reason, 0) + 1
                    continue
                forecast = item.wind_at(obs["latitude"], obs["longitude"], when)
                if forecast:
                    valid_time = datetime.fromisoformat(forecast["valid_time"].replace("Z", "+00:00"))
                    delta_minutes = abs((valid_time - when).total_seconds()) / 60
                    if delta_minutes > MAX_MATCH_DELTA_MINUTES:
                        bucket = evidence[label]["exclusions"]
                        bucket["forecast_time_too_far"] = bucket.get("forecast_time_too_far", 0) + 1
                        continue
                    signed = round(forecast["speed_kn"] - float(obs["wind_speed_kn"]), 2)
                    row = {"observation_time": obs["observed_at"], **forecast,
                           "observed_speed_kn": obs["wind_speed_kn"],
                           "signed_error_kn": signed, "absolute_error_kn": abs(signed),
                           "time_delta_minutes": round(delta_minutes, 1),
                           "provider": obs["provider"], "station_id": obs["station_id"]}
                    if direction_reason:
                        row["direction_excluded_reason"] = direction_reason
                    elif forecast.get("direction_deg") is None:
                        row["direction_excluded_reason"] = "missing_forecast_direction"
                        bucket = evidence[label]["exclusions"]
                        bucket["missing_forecast_direction"] = bucket.get("missing_forecast_direction", 0) + 1
                    else:
                        angular = ((float(forecast["direction_deg"]) - float(observed_direction) + 180) % 360) - 180
                        row["observed_direction_deg"] = float(observed_direction)
                        row["signed_direction_error_deg"] = round(angular, 1)
                        row["absolute_direction_error_deg"] = round(abs(angular), 1)
                    series[label].append(row)
                    evidence[label]["matched"].append(row)
                else:
                    bucket = evidence[label]["exclusions"]
                    bucket["no_decoded_wind_value"] = bucket.get("no_decoded_wind_value", 0) + 1

        matched_sets = [{row["observation_time"] for row in detail["matched"]}
                        for detail in evidence.values() if detail["matched"]]
        common_times = set.intersection(*matched_sets) if matched_sets else set()
        summaries = []
        for label, detail in evidence.items():
            rows = detail.pop("matched")
            count = len(rows)
            signed = [row["signed_error_kn"] for row in rows]
            absolute = [row["absolute_error_kn"] for row in rows]
            angular = [row["signed_direction_error_deg"] for row in rows
                       if row.get("signed_direction_error_deg") is not None]
            absolute_angular = [abs(value) for value in angular]
            rank_rows = [row for row in rows if row["observation_time"] in common_times] if overlap_only else rows
            rank_absolute = [row["absolute_error_kn"] for row in rank_rows]
            rank_angular = [row["absolute_direction_error_deg"] for row in rank_rows
                            if row.get("absolute_direction_error_deg") is not None]
            rank_mae = sum(rank_absolute) / len(rank_absolute) if rank_absolute else None
            rank_maae = sum(rank_angular) / len(rank_angular) if rank_angular else None
            speed_score = None if rank_mae is None else max(0.0, 100.0 * (1.0 - rank_mae / mae_limit_kn))
            direction_score = None if rank_maae is None else max(0.0, 100.0 * (1.0 - rank_maae / maae_limit_deg))
            components = [value for value in (speed_score, direction_score) if value is not None]
            summaries.append({"series": label, **detail, "sample_count": count,
                              "eligible_observations": len(eligible_observations),
                              "coverage_percent": round(100 * count / len(eligible_observations), 1)
                              if eligible_observations else 0.0,
                              "mean_bias_kn": round(sum(signed) / count, 2) if count else None,
                              "mae_kn": round(sum(absolute) / count, 2) if count else None,
                              "rmse_kn": round(math.sqrt(sum(value * value for value in signed) / count), 2)
                               if count else None,
                               "direction_sample_count": len(angular),
                               "mean_signed_direction_error_deg": round(sum(angular) / len(angular), 1)
                               if angular else None,
                               "mean_absolute_angular_error_deg": round(sum(absolute_angular) / len(absolute_angular), 1)
                               if absolute_angular else None,
                               "latest_delta_kn": rows[-1]["signed_error_kn"] if rows else None,
                               "ranking_sample_count": len(rank_rows),
                               "ranking_mae_kn": round(rank_mae, 2) if rank_mae is not None else None,
                               "ranking_maae_deg": round(rank_maae, 1) if rank_maae is not None else None,
                               "speed_score": round(speed_score, 1) if speed_score is not None else None,
                               "direction_score": round(direction_score, 1) if direction_score is not None else None,
                               "agreement_score": round(sum(components) / len(components), 1) if components else None})
        ranked = [item for item in summaries if item["agreement_score"] is not None and item["ranking_sample_count"]]
        ranked.sort(key=lambda item: (-item["agreement_score"], -item["ranking_sample_count"], item["series"]))
        for rank, item in enumerate(ranked, 1):
            item["rank"] = rank
        station_state = next((item for item in self.station_management()
                              if item["station_id"] == station_id), None)
        latest_observed = max((datetime.fromisoformat(row["observed_at"].replace("Z", "+00:00"))
                               for row in observations), default=None)
        latest_age = None if latest_observed is None else max(
            0, round((window_end - latest_observed).total_seconds() / 60, 1))
        zero_coverage = [{"series": item["series"], "file": item["file"],
                          "reason": "outside_grid" if item["exclusions"].get("outside_model_coverage") else "no_usable_matches",
                          "exclusions": item["exclusions"]}
                         for item in summaries if item["sample_count"] == 0]
        usable = [item for item in summaries if item["sample_count"] > 0]
        usable_labels = {item["series"] for item in usable}
        series = {label: rows for label, rows in series.items() if label in usable_labels}
        return {"station_id": station_id, "hours": hours,
                "window_start": window_start.isoformat(), "window_end": window_end.isoformat(),
                "display_timezone": "UTC", "observations": observations, "forecasts": series,
                "evidence": {"models": usable, "zero_coverage_excluded": zero_coverage,
                              "observation_exclusions": exclusions,
                             "match_tolerance_minutes": MAX_MATCH_DELTA_MINUTES,
                             "station_status": station_state.get("status") if station_state else "unknown",
                             "station_exclusion_reason": station_state.get("exclusion_reason") if station_state else None,
                             "latest_observation_at": latest_observed.isoformat() if latest_observed else None,
                             "latest_observation_age_minutes": latest_age,
                              "score_status": "enabled",
                              "ranking": {"overlap_only": overlap_only,
                                          "common_sample_count": len(common_times),
                                          "mae_limit_kn": mae_limit_kn,
                                          "maae_limit_deg": maae_limit_deg,
                                          "formula": "Each component is max(0, 100 × (1 − error/limit)); agreement is the mean of available speed and direction components."}}}

    def overall_agreement(self, hours: int = 48, now: datetime | None = None,
                          mae_limit_kn: float = 5.0, maae_limit_deg: float = 20.0) -> dict:
        """Mean agreement of each forecast over the stations common to all of them.

        Every station has the same weight. The boat is left out because it is not
        a weather station; the score along its track is given separately.
        """
        now = now or datetime.now(timezone.utc)
        enabled = self.enabled_station_keys()
        scores: dict[str, dict[str, dict]] = {}
        names = {}
        for station in STATION_CATALOG:
            if station.key not in enabled or station.station_id in names:
                continue
            names[station.station_id] = station.station_name
            result = self.comparison(station.station_id, hours, now=now, mae_limit_kn=mae_limit_kn,
                                     maae_limit_deg=maae_limit_deg)
            for item in result["evidence"]["models"]:
                if item["agreement_score"] is not None:
                    scores.setdefault(item["series"], {})[station.station_id] = item
        common = set.intersection(*(set(found) for found in scores.values())) if scores else set()

        def mean(series: str, name: str) -> float | None:
            values = [scores[series][station][name] for station in common
                      if scores[series][station][name] is not None]
            return round(sum(values) / len(values), 1) if values else None

        models = [{"series": series, "model": next(iter(found.values()))["model"],
                   "agreement": mean(series, "agreement_score"), "speed": mean(series, "speed_score"),
                   "direction": mean(series, "direction_score"), "station_count": len(found)}
                  for series, found in scores.items()]
        models.sort(key=lambda item: (-(item["agreement"] or 0), item["series"]))
        track = self.comparison("EXPEDITION_BOAT", hours, now=now, mae_limit_kn=mae_limit_kn,
                                maae_limit_deg=maae_limit_deg)
        ranking = track["evidence"]["ranking"]["common_sample_count"]
        boat = [{"series": item["series"], "model": item["model"], "agreement": item["agreement_score"],
                 "speed": item["speed_score"], "direction": item["direction_score"],
                 "reading_count": item["sample_count"]}
                for item in track["evidence"]["models"] if item["agreement_score"] is not None]
        boat.sort(key=lambda item: (-item["agreement"], item["series"]))
        return {"hours": max(3, min(MAX_COMPARISON_HOURS, int(hours))), "models": models,
                "boat": {"models": boat, "readings": len(track["observations"]), "common_readings": ranking},
                "common_stations": sorted(names[station] for station in common)}

    def report(self) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = self.report_dir / f"nightjar-diagnostic-{stamp}.json"
        payload = self.status()
        # Exact file-system paths are local operational data and are removed from reports.
        for item in payload["files"]:
            item.pop("path", None)
        if payload.get("basemap"):
            payload["basemap"]["folder"] = ""
        if payload.get("replay"):
            payload["replay"]["source_path"] = ""
            if payload["replay"].get("summary"):
                payload["replay"]["summary"]["source_path"] = ""
        payload["system"] = {"python": os.sys.version, "platform": os.name,
                             "hostname": socket.gethostname()}
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return path

    def collector(self) -> None:
        # Delay the first call so startup remains instant and imported files are usable offline.
        while not self.stop_event.wait(int(self.store.get_setting("refresh_minutes", 5)) * 60):
            try:
                if self.station_updates_enabled():
                    self.refresh_observations()
            except Exception:
                pass
            self._warm_boat_history()

class Handler(BaseHTTPRequestHandler):
    server_version = f"NightjarWeather/{__version__}"

    @property
    def app(self) -> Application:
        return self.server.app  # type: ignore[attr-defined]

    def log_message(self, fmt: str, *args) -> None:
        print(f"[{self.log_date_time_string()}] {fmt % args}")

    def json_response(self, payload, status=HTTPStatus.OK) -> None:
        body = json.dumps(payload, default=str).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(body)

    def error_response(self, exc: Exception, status=HTTPStatus.BAD_REQUEST) -> None:
        self.json_response({"error": type(exc).__name__, "message": str(exc)}, status)

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self) -> None:
        self.server.last_request = time.monotonic()
        parsed = urllib.parse.urlparse(self.path)
        try:
            if parsed.path == "/api/status":
                return self.json_response(self.app.status())
            if parsed.path == "/api/observations":
                query = urllib.parse.parse_qs(parsed.query)
                return self.json_response(self.app.store.latest(int(query.get("hours", ["48"])[0]), query.get("station", [None])[0]))
            if parsed.path == "/api/stations":
                return self.json_response(self.app.station_management())
            if parsed.path == "/api/comparison":
                query = urllib.parse.parse_qs(parsed.query)
                station = query.get("station", [""])[0]
                if not station:
                    raise ValueError("station is required")
                return self.json_response(self.app.comparison(
                    station, int(query.get("hours", ["48"])[0]),
                    mae_limit_kn=float(query.get("mae_limit", ["5"])[0]),
                    maae_limit_deg=float(query.get("maae_limit", ["20"])[0]),
                    overlap_only=query.get("overlap_only", ["true"])[0].lower() != "false"))
            if parsed.path == "/api/overall-agreement":
                query = urllib.parse.parse_qs(parsed.query)
                return self.json_response(self.app.overall_agreement(
                    int(query.get("hours", ["48"])[0]),
                    mae_limit_kn=float(query.get("mae_limit", ["5"])[0]),
                    maae_limit_deg=float(query.get("maae_limit", ["20"])[0])))
            if parsed.path == "/api/replay":
                query = urllib.parse.parse_qs(parsed.query)
                return self.json_response(self.app.replay_timeline(
                    query.get("start", [None])[0], int(query.get("limit", ["6000"])[0])))
            if parsed.path == "/api/basemap":
                query = urllib.parse.parse_qs(parsed.query)
                name = query.get("name", [""])[0]
                if not name:
                    raise ValueError("name is required")
                return self.serve_file(self.app.rendered_basemap_path(name), cache_control="no-cache")
            if parsed.path == "/api/basemap-tile":
                query = urllib.parse.parse_qs(parsed.query)
                level, x, y = (int(query.get(key, ["-1"])[0]) for key in ("level", "x", "y"))
                tile = self.app.basemap_tile(query.get("name", [""])[0], level, x, y)
                if tile is None:
                    return self.json_response({"preparing": True}, HTTPStatus.ACCEPTED)
                return self.bytes_response(tile, "image/png", "no-store")
            if parsed.path == "/api/boat-track":
                query = urllib.parse.parse_qs(parsed.query)
                return self.json_response(self.app.boat_track(int(query.get("hours", ["24"])[0])))
            if parsed.path == "/api/basemap-tiles":
                query = urllib.parse.parse_qs(parsed.query)
                bounds = [float(value) for value in query.get("bounds", [""])[0].split(",")]
                if len(bounds) != 4:
                    raise ValueError("bounds requires west,south,east,north")
                resolution = float(query.get("mpp", ["1000"])[0])
                return self.json_response(self.app.basemap_tiles(bounds, resolution))
            if parsed.path == "/api/forecast-map":
                query = urllib.parse.parse_qs(parsed.query)
                forecast_id = query.get("forecast", [""])[0]
                valid_time = query.get("time", [""])[0]
                if not forecast_id or not valid_time:
                    raise ValueError("forecast and time are required")
                layers = [value for value in query.get("layers", [""])[0].split(",") if value]
                bounds = [float(value) for value in query.get("bounds", [""])[0].split(",") if value]
                if bounds and (len(bounds) != 4 or not all(map(math.isfinite, bounds)) or
                               bounds[0] >= bounds[2] or bounds[1] >= bounds[3]):
                    raise ValueError("bounds requires west,south,east,north")
                return self.json_response(self.app.forecast_map(forecast_id, valid_time, layers or None,
                                                                bounds or None))
            if parsed.path == "/api/meteogram":
                query = urllib.parse.parse_qs(parsed.query)
                forecast_id = query.get("forecast", [""])[0]
                if not forecast_id:
                    raise ValueError("forecast is required")
                return self.json_response(self.app.meteogram(forecast_id,
                    float(query.get("lat", [""])[0]), float(query.get("lon", [""])[0])))
            return self.serve_static(parsed.path)
        except Exception as exc:
            self.app.log_error("GET " + parsed.path, exc); return self.error_response(exc)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        try:
            if parsed.path == "/api/import":
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > MAX_UPLOAD:
                    raise ValueError("Upload must be between 1 byte and 256 MB")
                filename = Path(urllib.parse.unquote(self.headers.get("X-File-Name", "forecast.grib2"))).name
                with tempfile.NamedTemporaryFile(dir=self.app.state_dir, delete=False) as temp:
                    remaining = length
                    while remaining:
                        chunk = self.rfile.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise ValueError("Upload ended early")
                        temp.write(chunk); remaining -= len(chunk)
                    temp_path = Path(temp.name)
                try:
                    # Only the decoded cache is kept. It is complete before the
                    # inventory changes, so a failed replacement keeps the old one.
                    named = self.app.import_dir / filename
                    fingerprint = self.app._file_fingerprint(temp_path)
                    item = self.app._inspect_cached(temp_path, fingerprint)
                    if not grib_cache.is_cached(item):
                        self.app._store_decoded(item, fingerprint, filename, f"import-{fingerprint[:8]}")
                    result = self.app.import_grib(named, source_kind="upload",
                                                  fingerprint=fingerprint, item=item)
                finally:
                    temp_path.unlink(missing_ok=True)
                return self.json_response(result, HTTPStatus.CREATED)
            if parsed.path == "/api/scan":
                body = self.read_json()
                return self.json_response(self.app.scan_folder(body.get("folder", ""),
                                                               latest_only=body.get("latest_only") is True))
            if parsed.path == "/api/grib/remove":
                return self.json_response(self.app.remove_grib(str(self.read_json().get("id", ""))))
            if parsed.path == "/api/ukv":
                body = self.read_json()
                self.app.start_ukv_download(int(body.get("hours", 24)), body.get("extras") is True,
                                            body.get("bounds"))
                return self.json_response({"started": True}, HTTPStatus.ACCEPTED)
            if parsed.path == "/api/choose-folder":
                # A native desktop picker can supply the local filesystem path;
                # browsers themselves cannot disclose a selected folder path.
                if not ipaddress.ip_address(self.client_address[0]).is_loopback:
                    return self.error_response(PermissionError("Desktop folder selection is local-only"), HTTPStatus.FORBIDDEN)
                import tkinter as tk
                from tkinter import filedialog
                root = tk.Tk()
                try:
                    root.withdraw()
                    root.attributes("-topmost", True)
                    folder = filedialog.askdirectory(parent=root, mustexist=True,
                                                    title="Select a folder on this computer")
                finally:
                    root.destroy()
                return self.json_response({"folder": folder or ""})
            if parsed.path == "/api/observations/refresh":
                result = self.app.refresh_observations()
                if result["outcome"] == "total_failure":
                    result["message"] = self.app.refresh_error
                    return self.json_response(result, HTTPStatus.BAD_GATEWAY)
                return self.json_response(result)
            if parsed.path == "/api/replay/config":
                return self.json_response(self.app.configure_replay(self.read_json()))
            if parsed.path == "/api/expedition/live":
                return self.json_response(self.app.configure_live_expedition(self.read_json()))
            if parsed.path == "/api/settings":
                body = self.read_json()
                if "refresh_minutes" in body:
                    value = max(1, min(120, int(body["refresh_minutes"])))
                    self.app.store.set_setting("refresh_minutes", value)
                if "station_updates_enabled" in body:
                    self.app.store.set_setting("station_updates_enabled", body["station_updates_enabled"] is True)
                if "station_enabled" in body:
                    change = body["station_enabled"]
                    key = station_key(str(change.get("provider", "")), str(change.get("station_id", "")))
                    known = {station.key for station in STATION_CATALOG}
                    if key not in known:
                        raise ValueError("Unknown provider/station")
                    disabled = set(self.app.store.get_setting("disabled_stations", []))
                    if bool(change.get("enabled")):
                        disabled.discard(key)
                    else:
                        disabled.add(key)
                    self.app.store.set_setting("disabled_stations", sorted(disabled))
                if "grib_enabled" in body:
                    change = body["grib_enabled"]
                    requested_id = str(change.get("id", ""))
                    match = next(((key, item) for key, item in self.app.files.items()
                                  if self.app.file_summary(item, key)["id"] == requested_id), None)
                    if match is None:
                        raise ValueError("Unknown GRIB")
                    excluded = set(self.app.store.get_setting("excluded_grib_paths", []))
                    if bool(change.get("enabled")):
                        excluded.discard(match[0])
                    else:
                        excluded.add(match[0])
                    self.app.store.set_setting("excluded_grib_paths", sorted(excluded))
                if "grib_batch_enabled" in body:
                    change = body["grib_batch_enabled"]
                    batch_id = str(change.get("batch_id", ""))
                    known_batches = {self.app.file_summary(item, key)["batch_id"]
                                     for key, item in self.app.files.items()}
                    if batch_id not in known_batches:
                        raise ValueError("Unknown GRIB batch")
                    excluded = set(self.app.store.get_setting("excluded_grib_batches", []))
                    if bool(change.get("enabled")):
                        excluded.discard(batch_id)
                    else:
                        excluded.add(batch_id)
                    self.app.store.set_setting("excluded_grib_batches", sorted(excluded))
                if "basemap" in body:
                    self.app.configure_basemap(body["basemap"])
                if "preferences" in body:
                    preferences = body["preferences"]
                    if "units" in preferences:
                        units = str(preferences["units"])
                        if units not in ("nautical", "metric"):
                            raise ValueError("Units must be nautical or metric")
                        self.app.store.set_setting("display_units", units)
                    if "timezone" in preferences:
                        zone = str(preferences["timezone"])
                        if zone not in ("UTC", "Europe/London", "local"):
                            raise ValueError("Unsupported display time zone")
                        self.app.store.set_setting("display_timezone", zone)
                    if "latest_run_only" in preferences:
                        self.app.store.set_setting("latest_run_only", bool(preferences["latest_run_only"]))
                return self.json_response({"ok": True, "refresh_minutes": int(self.app.store.get_setting("refresh_minutes", 5)),
                                            "stations": self.app.station_management(),
                                            "basemap": self.app.basemap_status(),
                                            "preferences": self.app.status()["preferences"]})
            if parsed.path == "/api/report":
                path = self.app.report(); return self.json_response({"saved_to": str(path)})
            if parsed.path == "/api/page-closed":
                self.json_response({"ok": True})
                self.server.stop_unless_reopened(); return
            if parsed.path == "/api/shutdown":
                self.json_response({"stopping": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                self.app.live_expedition.stop()
                self.app.stop_event.set(); return
            self.send_error(HTTPStatus.NOT_FOUND)
        except GribError as exc:
            return self.error_response(exc, HTTPStatus.UNPROCESSABLE_ENTITY)
        except Exception as exc:
            self.app.log_error("POST " + parsed.path, exc); return self.error_response(exc)

    def serve_static(self, request_path: str) -> None:
        relative = "index.html" if request_path in ("", "/") else request_path.lstrip("/")
        path = (WEB_ROOT / relative).resolve()
        if WEB_ROOT.resolve() not in path.parents and path != WEB_ROOT.resolve():
            self.send_error(HTTPStatus.FORBIDDEN); return
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND); return
        return self.serve_file(path, cache_control="no-cache")

    def serve_file(self, path: Path, cache_control: str = "no-cache") -> None:
        self.bytes_response(path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream",
                            cache_control)

    def bytes_response(self, body: bytes, mime: str, cache_control: str) -> None:
        self.send_response(HTTPStatus.OK); self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self.end_headers(); self.wfile.write(body)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, app):
        super().__init__(address, handler); self.app = app
        self.last_request = time.monotonic()

    def stop_unless_reopened(self, seconds: float = 8.0) -> None:
        """Stop after the page closes, unless it was reloaded or is open in another tab.

        An open page asks for the status every two seconds. Requests in the first
        second can be left over from the page that closed.
        """
        closed = time.monotonic()

        def check() -> None:
            if self.last_request <= closed + min(1.0, seconds / 8):
                self.app.stop_event.set()
                self.shutdown()

        timer = threading.Timer(seconds, check)
        timer.daemon = True
        timer.start()


def main(argv=None) -> None:
    import argparse
    parser = argparse.ArgumentParser(description="Nightjar local weather comparison app")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--state-dir", type=Path, default=default_state_dir())
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    if args.host not in ("127.0.0.1", "localhost", "::1"):
        parser.error("Milestone one binds to localhost only")
    app = Application(args.state_dir)
    server = Server((args.host, args.port), Handler, app)
    threading.Thread(target=app.collector, daemon=True).start()
    url = f"http://{args.host}:{args.port}/"
    print(f"Nightjar Weather {__version__} running at {url}")
    print("Close the app with the red Stop app button.")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    app.start_background_loading()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.live_expedition.stop(); app.stop_event.set(); app.charts.stop(); server.server_close()
        app.store.close(); app.replay.close()
        print("Nightjar Weather stopped.")


if __name__ == "__main__":
    main()
