"""Persistent, read-only index for copied Expedition sparse CSV logs.

The source CSV is never opened for writing.  Parsed replay points are stored in a
local SQLite derivative so unchanged logs are reused across application launches
without retaining the full log in process memory.
"""
from __future__ import annotations

from datetime import datetime, timezone
import csv
import hashlib
import json
import math
from pathlib import Path
import sqlite3
import threading
from typing import Callable

from .expedition_log import excel_serial_to_datetime, derive_ground_relative_wind

REPLAY_SCHEMA = 1
REPLAY_FIELDS = {
    "0": "utc", "2": "awa", "3": "aws", "4": "twa", "5": "tws", "6": "twd",
    "11": "set", "12": "drift", "13": "hdg", "48": "lat", "49": "lon",
    "50": "cog", "51": "sog",
}


def _number(value: str | None) -> float | None:
    if value in (None, ""):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def source_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class ReplayIndex:
    """SQLite-backed replay index keyed by the immutable source SHA-256."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS replay_sources (
                source_id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL,
                source_path TEXT NOT NULL, source_size INTEGER NOT NULL,
                source_mtime_ns INTEGER NOT NULL, source_sha256 TEXT NOT NULL,
                indexed_at TEXT NOT NULL, summary_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS replay_points (
                source_id TEXT NOT NULL, seq INTEGER NOT NULL, utc TEXT NOT NULL,
                lat REAL, lon REAL, cog REAL, sog REAL, hdg REAL,
                awa REAL, aws REAL, twa REAL, tws REAL, twd REAL,
                set_deg REAL, drift_kn REAL, ground_speed_kn REAL,
                ground_direction_deg REAL, ground_method TEXT,
                missing_inputs TEXT, assumptions TEXT,
                PRIMARY KEY(source_id, seq)
            );
            CREATE INDEX IF NOT EXISTS idx_replay_time ON replay_points(source_id, utc);
        """)
        self.connection.commit()

    def close(self) -> None:
        with self.lock:
            self.connection.close()

    @staticmethod

    def _source_id(digest: str) -> str:
        return digest[:24]

    def _cached(self, digest: str, stat) -> dict | None:
        row = self.connection.execute(
            "SELECT * FROM replay_sources WHERE source_id=?", (self._source_id(digest),)
        ).fetchone()
        if not row or row["schema_version"] != REPLAY_SCHEMA or row["source_sha256"] != digest:
            return None
        summary = json.loads(row["summary_json"])
        summary.update({"cache_reused": True, "source_available": True})
        return summary

    def index_copy(self, path: str | Path,
                   progress: Callable[[int, str], None] | None = None) -> dict:
        source = Path(path).expanduser().resolve()
        if not source.is_file():
            raise ValueError(f"Copied Expedition log does not exist: {source}")
        before = source.stat()
        digest_before = source_sha256(source)
        with self.lock:
            cached = self._cached(digest_before, before)
            if cached:
                return cached

        source_id = self._source_id(digest_before)
        indexed_at = datetime.now(timezone.utc).isoformat()
        field_counts: dict[str, int] = {name: 0 for name in REPLAY_FIELDS.values()}
        missing_ground: dict[str, int] = {}
        assumptions: set[str] = set()
        first_utc = last_utc = previous_utc = None
        first_position = last_position = None
        gap_count = 0
        max_gap_seconds = 0.0
        records = usable_positions = ground_rows = 0
        batch: list[tuple] = []

        with source.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = csv.reader(handle)
            try:
                names = next(rows); identifiers = next(rows); version = next(rows)[0].lstrip("!")
            except StopIteration as exc:
                raise ValueError("Expedition log is missing its three header rows") from exc
            id_to_name = {field_id: name for name, field_id in zip(names[1:], identifiers[1:])}
            with self.lock:
                self.connection.execute("DELETE FROM replay_points WHERE source_id=?", (source_id,))
                for row in rows:
                    if not row:
                        continue
                    records += 1
                    if len(row) % 2:
                        row = row[:-1]
                    pairs = dict(zip(row[0::2], row[1::2]))
                    utc_value = pairs.get("0")
                    if not utc_value:
                        continue
                    try:
                        when = excel_serial_to_datetime(utc_value)
                    except (TypeError, ValueError, OverflowError):
                        continue
                    values = {name: _number(pairs.get(field_id)) for field_id, name in REPLAY_FIELDS.items()}
                    for name, value in values.items():
                        if value is not None:
                            field_counts[name] += 1
                    utc = when.isoformat()
                    first_utc = first_utc or utc
                    last_utc = utc
                    if previous_utc is not None:
                        gap = (when - previous_utc).total_seconds()
                        if gap > 60:
                            gap_count += 1
                            max_gap_seconds = max(max_gap_seconds, gap)
                    previous_utc = when
                    if values["lat"] is not None and values["lon"] is not None:
                        usable_positions += 1
                        position = [values["lon"], values["lat"]]
                        first_position = first_position or position
                        last_position = position
                    ground = derive_ground_relative_wind(values)
                    missing = ground.get("missing_inputs", [])
                    if ground.get("available"):
                        ground_rows += 1
                        assumptions.update(ground.get("assumptions", []))
                    else:
                        for item in missing:
                            missing_ground[item] = missing_ground.get(item, 0) + 1
                    batch.append((source_id, records, utc, values["lat"], values["lon"],
                                  values["cog"], values["sog"], values["hdg"], values["awa"],
                                  values["aws"], values["twa"], values["tws"], values["twd"],
                                  values["set"], values["drift"], ground.get("speed_kn"),
                                  ground.get("direction_deg"), ground.get("method"),
                                  json.dumps(missing), json.dumps(ground.get("assumptions", []))))
                    if len(batch) >= 2000:
                        self._insert(batch); batch.clear()
                        if progress:
                            progress(records, source.name)
                if batch:
                    self._insert(batch)
                self.connection.commit()

        after = source.stat()
        digest_after = source_sha256(source)
        if (before.st_size, before.st_mtime_ns, digest_before) != (after.st_size, after.st_mtime_ns, digest_after):
            with self.lock:
                self.connection.execute("DELETE FROM replay_points WHERE source_id=?", (source_id,))
                self.connection.commit()
            raise RuntimeError("Copied Expedition log changed while it was being indexed")

        summary = {
            "source_id": source_id, "source_name": source.name, "source_path": str(source),
            "source_size": before.st_size, "source_mtime_ns": before.st_mtime_ns,
            "source_sha256": digest_before, "source_unchanged": True, "source_available": True,
            "version": version, "records_scanned": records, "indexed_points": records,
            "position_points": usable_positions, "ground_wind_points": ground_rows,
            "first_utc": first_utc, "last_utc": last_utc,
            "first_position": first_position, "last_position": last_position,
            "timestamp_gaps_over_60s": gap_count, "max_gap_seconds": round(max_gap_seconds, 3),
            "field_counts": field_counts,
            "available_fields": sorted(id_to_name.get(field_id, field_id)
                                       for field_id, name in REPLAY_FIELDS.items()
                                       if field_counts[name]),
            "ground_wind_missing_inputs": missing_ground,
            "ground_wind_assumptions": sorted(assumptions),
            "indexed_at": indexed_at, "cache_reused": False,
        }
        with self.lock:
            self.connection.execute("""
                INSERT INTO replay_sources VALUES (?,?,?,?,?,?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET
                  schema_version=excluded.schema_version, source_path=excluded.source_path,
                  source_size=excluded.source_size, source_mtime_ns=excluded.source_mtime_ns,
                  source_sha256=excluded.source_sha256, indexed_at=excluded.indexed_at,
                  summary_json=excluded.summary_json
            """, (source_id, REPLAY_SCHEMA, str(source), before.st_size, before.st_mtime_ns,
                  digest_before, indexed_at, json.dumps(summary)))
            self.connection.commit()
        return summary

    def _insert(self, rows: list[tuple]) -> None:
        self.connection.executemany("""
            INSERT OR REPLACE INTO replay_points
            (source_id,seq,utc,lat,lon,cog,sog,hdg,awa,aws,twa,tws,twd,set_deg,drift_kn,
             ground_speed_kn,ground_direction_deg,ground_method,missing_inputs,assumptions)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, rows)

    def summary(self, source_id: str) -> dict | None:
        with self.lock:
            row = self.connection.execute(
                "SELECT summary_json FROM replay_sources WHERE source_id=?", (source_id,)
            ).fetchone()
        return None if row is None else json.loads(row[0])

    def timeline(self, source_id: str, start_utc: str | None = None,
                 limit: int = 6000) -> dict:
        limit = max(100, min(20000, int(limit)))
        where = "source_id=?"
        args: list[object] = [source_id]
        if start_utc:
            try:
                parsed = datetime.fromisoformat(start_utc.replace("Z", "+00:00"))
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                start_utc = parsed.astimezone(timezone.utc).isoformat()
            except ValueError as exc:
                raise ValueError("Replay start must be an ISO 8601 timestamp") from exc
            where += " AND utc>=?"; args.append(start_utc)
        with self.lock:
            count = self.connection.execute(f"SELECT COUNT(*) FROM replay_points WHERE {where}", args).fetchone()[0]
            stride = max(1, math.ceil(count / limit))
            query = f"""SELECT seq,utc,lat,lon,cog,sog,hdg,awa,aws,twa,tws,twd,
                        set_deg,drift_kn,ground_speed_kn,ground_direction_deg,
                        ground_method,missing_inputs,assumptions
                        FROM replay_points WHERE {where} AND (seq % ?=0)
                        ORDER BY utc LIMIT ?"""
            rows = [dict(row) for row in self.connection.execute(query, [*args, stride, limit])]
        for row in rows:
            row["missing_inputs"] = json.loads(row.get("missing_inputs") or "[]")
            row["assumptions"] = json.loads(row.get("assumptions") or "[]")
        return {"source_id": source_id, "start_utc": start_utc, "source_rows": count,
                "stride": stride, "points": rows}
