"""SQLite persistence for observations, imported GRIB metadata and settings."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import threading
from typing import Iterable


@dataclass(slots=True)
class Observation:
    provider: str
    station_id: str
    station_name: str
    observed_at: str
    latitude: float
    longitude: float
    wind_speed_kn: float | None = None
    wind_direction_deg: float | None = None
    gust_kn: float | None = None
    pressure_hpa: float | None = None
    air_temp_c: float | None = None
    water_temp_c: float | None = None
    wave_height_m: float | None = None
    wave_period_s: float | None = None
    quality: str = "unverified"


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.lock = threading.RLock()
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS observations (
                provider TEXT NOT NULL, station_id TEXT NOT NULL, station_name TEXT NOT NULL,
                observed_at TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL,
                wind_speed_kn REAL, wind_direction_deg REAL, gust_kn REAL,
                pressure_hpa REAL, air_temp_c REAL, quality TEXT NOT NULL,
                water_temp_c REAL, wave_height_m REAL, wave_period_s REAL,
                PRIMARY KEY(provider, station_id, observed_at)
            );
            CREATE INDEX IF NOT EXISTS idx_observation_time ON observations(observed_at);
            CREATE TABLE IF NOT EXISTS boat_track (at TEXT PRIMARY KEY, latitude REAL NOT NULL, longitude REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value_json TEXT NOT NULL);
        """)
        # Add Stage 2 fields without replacing existing user observation history.
        columns = {row[1] for row in self.connection.execute("PRAGMA table_info(observations)")}
        for name in ("water_temp_c", "wave_height_m", "wave_period_s"):
            if name not in columns:
                self.connection.execute(f"ALTER TABLE observations ADD COLUMN {name} REAL")
        self.connection.commit()

    def close(self) -> None:
        with self.lock:
            self.connection.close()

    def add_observations(self, observations: Iterable[Observation]) -> int:
        with self.lock:
            before = self.connection.total_changes
            self.connection.executemany("""
            INSERT INTO observations
            (provider,station_id,station_name,observed_at,latitude,longitude,
             wind_speed_kn,wind_direction_deg,gust_kn,pressure_hpa,air_temp_c,quality,
             water_temp_c,wave_height_m,wave_period_s) VALUES
            (:provider,:station_id,:station_name,:observed_at,:latitude,:longitude,
             :wind_speed_kn,:wind_direction_deg,:gust_kn,:pressure_hpa,:air_temp_c,:quality,
             :water_temp_c,:wave_height_m,:wave_period_s)
            ON CONFLICT(provider,station_id,observed_at) DO UPDATE SET
             station_name=excluded.station_name, latitude=excluded.latitude, longitude=excluded.longitude,
             wind_speed_kn=excluded.wind_speed_kn, wind_direction_deg=excluded.wind_direction_deg,
             gust_kn=excluded.gust_kn, pressure_hpa=excluded.pressure_hpa,
             air_temp_c=excluded.air_temp_c, quality=excluded.quality,
             water_temp_c=excluded.water_temp_c, wave_height_m=excluded.wave_height_m,
             wave_period_s=excluded.wave_period_s
            """, [asdict(item) for item in observations])
            self.connection.commit()
            return self.connection.total_changes - before

    def latest(self, hours: int = 48, station_id: str | None = None,
               now: datetime | None = None, per_minute: bool = False) -> list[dict]:
        """Recent observations; with ``per_minute``, the last one in each minute."""
        cutoff = (now or datetime.now(timezone.utc)).timestamp() - hours * 3600
        query = "SELECT * FROM observations WHERE CAST(strftime('%s', observed_at) AS INTEGER) >= ?"
        args: list[object] = [int(cutoff)]
        if station_id:
            query += " AND station_id = ?"; args.append(station_id)
        if per_minute:
            # SQLite takes the other columns from the row that holds the maximum.
            query = query.replace("*", "*, MAX(observed_at) AS last_in_minute") + \
                " GROUP BY provider, station_id, substr(observed_at, 1, 16)"
        query += " ORDER BY observed_at ASC"
        with self.lock:
            return [dict(row) for row in self.connection.execute(query, args)]

    def add_track_point(self, at: datetime, latitude: float, longitude: float) -> None:
        with self.lock:
            self.connection.execute("INSERT OR REPLACE INTO boat_track VALUES (?,?,?)",
                                    (at.astimezone(timezone.utc).isoformat(), latitude, longitude))
            self.connection.commit()

    def boat_track(self, hours: int, now: datetime | None = None) -> list[tuple[str, float, float]]:
        """Boat positions in time order, including those stored with older wind readings."""
        since = ((now or datetime.now(timezone.utc)) - timedelta(hours=hours)).isoformat()
        with self.lock:
            return [tuple(row) for row in self.connection.execute("""
            SELECT at, latitude, longitude FROM boat_track WHERE at >= :since
            UNION SELECT MAX(observed_at), latitude, longitude FROM observations
            WHERE station_id = 'EXPEDITION_BOAT' AND observed_at >= :since
            GROUP BY substr(observed_at, 1, 16) ORDER BY 1
        """, {"since": since})]

    def stations(self) -> list[dict]:
        with self.lock:
            rows = self.connection.execute("""
            SELECT o.* FROM observations o
            JOIN (SELECT provider,station_id,MAX(observed_at) latest FROM observations GROUP BY provider,station_id) x
            ON o.provider=x.provider AND o.station_id=x.station_id AND o.observed_at=x.latest
            ORDER BY o.station_id
        """)
            return [dict(row) for row in rows]

    def station(self, provider: str, station_id: str) -> dict | None:
        with self.lock:
            row = self.connection.execute("""
            SELECT * FROM observations WHERE provider=? AND station_id=?
            ORDER BY observed_at DESC LIMIT 1
        """, (provider, station_id)).fetchone()
            return None if row is None else dict(row)

    def get_setting(self, key: str, default=None):
        with self.lock:
            row = self.connection.execute("SELECT value_json FROM settings WHERE key=?", (key,)).fetchone()
            if row is None:
                return default
            value = json.loads(row[0])
            return default if value is None and default is not None else value

    def set_setting(self, key: str, value) -> None:
        with self.lock:
            self.connection.execute("INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json",
                                    (key, json.dumps(value)))
            self.connection.commit()
