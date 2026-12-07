"""Local-only HTTP application server."""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import shutil
import socket
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import tempfile
import threading
import time
import traceback
import urllib.parse
import webbrowser

from . import __version__
from .grib2 import GribError, GribFile, inspect_file
from .providers import STATION_CATALOG, fetch_observations, station_key
from .storage import Store

MAX_UPLOAD = 256 * 1024 * 1024
WEB_ROOT = Path(__file__).with_name("web")


def default_state_dir() -> Path:
    if os.name == "nt":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "NightjarWeather"
    return Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "nightjar-weather"


class Application:
    def __init__(self, state_dir: Path):
        self.state_dir = state_dir
        self.import_dir = state_dir / "imports"
        self.report_dir = state_dir / "reports"
        self.import_dir.mkdir(parents=True, exist_ok=True)
        self.report_dir.mkdir(parents=True, exist_ok=True)
        self.store = Store(state_dir / "nightjar.db")
        self.files: dict[str, GribFile] = {}
        self.errors: list[dict] = []
        self.started = datetime.now(timezone.utc)
        self.last_refresh: str | None = None
        self.refresh_error: str | None = None
        self.refresh_status: str | None = None
        self.refresh_details: dict | None = None
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        for path in self.import_dir.iterdir():
            if path.is_file():
                self.import_grib(path, copy=False)
        configured = self.store.get_setting("grib_folder")
        if configured:
            self.scan_folder(configured)

    def log_error(self, scope: str, exc: Exception) -> None:
        self.errors.append({"at": datetime.now(timezone.utc).isoformat(), "scope": scope,
                            "type": type(exc).__name__, "message": str(exc)})
        self.errors[:] = self.errors[-100:]

    def import_grib(self, path: str | Path, copy: bool = True) -> dict:
        source = Path(path)
        destination = self.import_dir / source.name if copy else source
        if copy:
            shutil.copy2(source, destination)
        try:
            item = inspect_file(destination)
        except Exception as exc:
            self.log_error(f"import:{source.name}", exc)
            if copy:
                destination.unlink(missing_ok=True)
            raise
        with self.lock:
            self.files[str(destination.resolve())] = item
        return self.file_summary(item)

    def scan_folder(self, folder: str) -> list[dict]:
        path = Path(folder).expanduser()
        if not path.exists() or not path.is_dir():
            raise ValueError(f"Folder does not exist: {path}")
        self.store.set_setting("grib_folder", str(path))
        summaries = []
        for child in path.iterdir():
            if child.is_file() and child.stat().st_size >= 16:
                try:
                    with child.open("rb") as handle:
                        header = handle.read(16)
                    if b"GRIB" not in header:
                        continue
                    item = inspect_file(child)
                    with self.lock:
                        self.files[str(child.resolve())] = item
                    summaries.append(self.file_summary(item))
                except Exception as exc:
                    self.log_error(f"scan:{child.name}", exc)
        return summaries

    @staticmethod
    def forecast_id(item: GribFile) -> str:
        return hashlib.sha256(str(item.path.resolve()).encode("utf-8")).hexdigest()[:16]

    @staticmethod
    def file_summary(item: GribFile) -> dict:
        decoded = sum(f.values is not None for f in item.fields)
        parameters = sorted({f.name for f in item.fields})
        times = [f.valid_time for f in item.fields]
        return {"id": Application.forecast_id(item), "name": item.path.name,
                "path": str(item.path), "model": item.model,
                "centre": item.centre, "reference_time": item.reference_time.isoformat(),
                "valid_from": min(times).isoformat(), "valid_to": max(times).isoformat(),
                "field_count": len(item.fields), "decoded_fields": decoded,
                "parameters": parameters, "extent": item.extent,
                "map_times": [value.isoformat() for value in item.map_times],
                "warnings": item.warnings[:8]}

    def forecast_map(self, forecast_id: str, valid_time: str) -> dict:
        with self.lock:
            item = next((candidate for candidate in self.files.values()
                         if self.forecast_id(candidate) == forecast_id), None)
        if item is None:
            raise ValueError("The selected forecast is no longer loaded")
        try:
            when = datetime.fromisoformat(valid_time.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("valid_time must be an ISO 8601 timestamp") from exc
        return {"forecast_id": forecast_id, "name": item.path.name,
                "model": item.model, **item.map_layer(when)}

    def status(self) -> dict:
        with self.lock:
            files = [self.file_summary(item) for item in self.files.values()]
        return {"version": __version__, "started": self.started.isoformat(),
                "grib_folder": self.store.get_setting("grib_folder", ""),
                "files": sorted(files, key=lambda x: (x["model"], x["reference_time"]), reverse=True),
                "stations": self.store.stations(), "last_observation_refresh": self.last_refresh,
                "station_management": self.station_management(),
                "refresh_minutes": int(self.store.get_setting("refresh_minutes", 5)),
                "observation_refresh_status": self.refresh_status,
                "observation_refresh_details": self.refresh_details,
                "observation_error": self.refresh_error, "errors": self.errors[-10:]}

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
                status, reason = "failed", attempt.get("error") or "Latest refresh failed"
            elif latest is None:
                status, reason = "missing", "No cached observation"
            elif latest.get("quality") not in ("provider-real-time", "provider-quality-controlled"):
                status, reason = "suspect", f"Quality flag: {latest.get('quality') or 'unknown'}"
            elif age_minutes is None or age_minutes > definition.freshness_minutes:
                status = "stale"
                reason = f"Older than {definition.freshness_minutes} minute source threshold"
            else:
                status, reason = "current", None
            output.append({**definition.public_dict(), "enabled": enabled, "status": status,
                           "exclusion_reason": reason, "age_minutes": age_minutes,
                           "last_observed_at": latest.get("observed_at") if latest else None,
                           "latest": latest, "last_attempt": attempt})
        return output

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

    def comparison(self, station_id: str, hours: int = 48) -> dict:
        matches = [station for station in STATION_CATALOG if station.station_id == station_id]
        if matches and all(station.key not in self.enabled_station_keys() for station in matches):
            raise ValueError("This station is disabled and excluded from comparison")
        observations = self.store.latest(hours=hours, station_id=station_id)
        with self.lock:
            files = list(self.files.values())
        series: dict[str, list[dict]] = {item.model: [] for item in files}
        for obs in observations:
            when = datetime.fromisoformat(obs["observed_at"].replace("Z", "+00:00"))
            for item in files:
                forecast = item.wind_at(obs["latitude"], obs["longitude"], when)
                if forecast:
                    series[item.model].append({"observation_time": obs["observed_at"], **forecast})
        return {"station_id": station_id, "observations": observations, "forecasts": series}

    def report(self) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = self.report_dir / f"nightjar-diagnostic-{stamp}.json"
        payload = self.status()
        # Exact file-system paths are local operational data and are removed from reports.
        for item in payload["files"]:
            item.pop("path", None)
        payload["system"] = {"python": os.sys.version, "platform": os.name,
                             "hostname": socket.gethostname()}
        path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return path

    def collector(self) -> None:
        # Delay the first call so startup remains instant and imported files are usable offline.
        while not self.stop_event.wait(int(self.store.get_setting("refresh_minutes", 5)) * 60):
            try:
                self.refresh_observations()
            except Exception:
                pass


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
                return self.json_response(self.app.comparison(station, int(query.get("hours", ["48"])[0])))
            if parsed.path == "/api/forecast-map":
                query = urllib.parse.parse_qs(parsed.query)
                forecast_id = query.get("forecast", [""])[0]
                valid_time = query.get("time", [""])[0]
                if not forecast_id or not valid_time:
                    raise ValueError("forecast and time are required")
                return self.json_response(self.app.forecast_map(forecast_id, valid_time))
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
                    named = self.app.import_dir / filename
                    temp_path.replace(named)
                    item = inspect_file(named)
                    with self.app.lock:
                        self.app.files[str(named.resolve())] = item
                    result = self.app.file_summary(item)
                finally:
                    temp_path.unlink(missing_ok=True)
                return self.json_response(result, HTTPStatus.CREATED)
            if parsed.path == "/api/scan":
                return self.json_response(self.app.scan_folder(self.read_json().get("folder", "")))
            if parsed.path == "/api/observations/refresh":
                result = self.app.refresh_observations()
                if result["outcome"] == "total_failure":
                    result["message"] = self.app.refresh_error
                    return self.json_response(result, HTTPStatus.BAD_GATEWAY)
                return self.json_response(result)
            if parsed.path == "/api/settings":
                body = self.read_json()
                if "refresh_minutes" in body:
                    value = max(1, min(120, int(body["refresh_minutes"])))
                    self.app.store.set_setting("refresh_minutes", value)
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
                return self.json_response({"ok": True, "refresh_minutes": int(self.app.store.get_setting("refresh_minutes", 5)),
                                           "stations": self.app.station_management()})
            if parsed.path == "/api/report":
                path = self.app.report(); return self.json_response({"saved_to": str(path)})
            if parsed.path == "/api/shutdown":
                self.json_response({"stopping": True})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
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
        body = path.read_bytes(); mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK); self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers(); self.wfile.write(body)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, app):
        super().__init__(address, handler); self.app = app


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
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        app.stop_event.set(); server.server_close()
        print("Nightjar Weather stopped.")


if __name__ == "__main__":
    main()
