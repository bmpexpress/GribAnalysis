"""Read-only live Expedition acquisition.

Nightjar can receive an Expedition TCP or UDP text stream or tail Expedition's
sparse CSV log.  The source is never opened for writing and the worker has no
commands capable of sending data back to Expedition.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import base64
import binascii
import csv
import json
import math
import re
from pathlib import Path
import socket
import threading
import time
from typing import Callable

from .expedition_log import derive_ground_relative_wind, excel_serial_to_datetime
from .replay import REPLAY_FIELDS
from .storage import Observation

KNOTS_PER_MPS = 1.9438444924406
TRACK_SECONDS = 10  # Least time between stored track points.
GUST_WINDOW_SECONDS = 600
# Boat observations stored by v0.7.7 and earlier under these labels hold wind
# relative to the water, which must not be compared with forecast ground wind.
WATER_WIND_QUALITIES = {"expedition-live", "expedition-network-true-north"}


def is_water_wind(row: dict) -> bool:
    return row.get("provider") == "Expedition" and row.get("quality") in WATER_WIND_QUALITIES


def _number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _latlon(value: str, hemisphere: str) -> float | None:
    raw = _number(value)
    if raw is None:
        return None
    degrees = int(raw // 100)
    result = degrees + (raw - degrees * 100) / 60
    return -result if hemisphere.upper() in ("S", "W") else result


def _nmea_valid(line: str) -> bool:
    if "*" not in line:
        return True
    body, supplied = line.lstrip("$").split("*", 1)
    checksum = 0
    for char in body:
        checksum ^= ord(char)
    try:
        return checksum == int(supplied[:2], 16)
    except ValueError:
        return False


# The transport envelope is not part of NMEA 2000.
_N2K_PGNS = {127250, 128267, 129025, 129026, 129029, 129291, 128259, 130306, 129284, 129301}
# PGNs longer than one CAN frame, with their shortest and longest payloads.
_N2K_MULTI_FRAME = {129029: (43, 223), 129284: (34, 34), 129301: (10, 10)}
_CAN_COMPACT = re.compile(r"(?:\(\d+(?:\.\d+)?\)\s+)?(?:[\w.-]+\s+)?([0-9A-Fa-f]{8})#([0-9A-Fa-f]{16})")


def _n2k_frame(line: str, input_format: str,
               assembler: "FastPacketAssembler | None" = None) -> tuple[int, bytes] | None:
    line = line.strip()
    if len(line) > 1024:
        return None
    if input_format == "n2k_standard":
        match = _CAN_COMPACT.fullmatch(line)
        if not match:
            return None
        can_id = int(match[1], 16)
        if can_id > 0x1FFFFFFF:
            return None
        pgn = (can_id >> 8) & 0x3FFFF
        if ((can_id >> 16) & 0xFF) < 240:
            pgn &= 0x3FF00  # PDU1: destination is not part of the PGN.
        data = bytes.fromhex(match[2])
        if pgn in _N2K_MULTI_FRAME:
            whole = assembler.add(can_id, pgn, data) if assembler else None
            return (pgn, whole) if whole else None
        return pgn, data
    if input_format != "n2k_digital_yacht":
        return None
    parts = line.split(",")
    if parts[0] != "!PDGY":
        return None
    if len(parts) == 4:
        # Expedition UDP: !PDGY,PGN,destination,base64-payload
        _, pgn_text, destination_text, encoded = parts
        if not (pgn_text.isascii() and pgn_text.isdecimal()
                and destination_text.isascii() and destination_text.isdecimal()):
            return None
        pgn, destination = int(pgn_text), int(destination_text)
        if destination != 255 or pgn not in _N2K_PGNS:
            return None
    elif len(parts) == 7:
        # Preserve the existing Digital Yacht seven-field envelope.
        _, pgn_text, priority, source, destination, timer, encoded = parts
        if not all(re.fullmatch(r"[0-9]+", word) for word in (pgn_text, priority, source, destination)):
            return None
        pgn, priority, source, destination = map(int, (pgn_text, priority, source, destination))
        if not (pgn in _N2K_PGNS and priority <= 7 and source <= 253 and destination == 255):
            return None
        if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", timer):
            return None
    else:
        return None
    try:
        payload = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        return None
    # Accept only an already reassembled multi-frame payload; never mistake an
    # isolated eight-byte CAN fragment for a complete message.
    shortest, longest = _N2K_MULTI_FRAME.get(pgn, (8, 8))
    return (pgn, payload) if shortest <= len(payload) <= longest else None


class FastPacketAssembler:
    """Joins the CAN frames of NMEA 2000 messages longer than eight bytes."""

    def __init__(self):
        self.pending: dict[tuple[int, int], dict] = {}

    def add(self, can_id: int, pgn: int, data: bytes) -> bytes | None:
        """Return the whole message once its last frame has arrived."""
        sequence, frame = data[0] >> 5, data[0] & 0x1F
        key = (can_id, sequence)
        if frame == 0:
            shortest, longest = _N2K_MULTI_FRAME[pgn]
            if not shortest <= data[1] <= longest:
                self.pending.pop(key, None)
                return None
            self.pending[key] = {"length": data[1], "next": 1, "data": data[2:]}
            while len(self.pending) > 32:
                self.pending.pop(next(iter(self.pending)))
            return None
        message = self.pending.get(key)
        if message is None or message["next"] != frame:
            self.pending.pop(key, None)  # A frame was lost; wait for the next start.
            return None
        message["data"] += data[1:]
        message["next"] += 1
        if len(message["data"]) < message["length"]:
            return None
        del self.pending[key]
        return message["data"][:message["length"]]


def decode_n2k_line(line: str, input_format: str,
                    assembler: FastPacketAssembler | None = None) -> tuple[int, dict] | None:
    """Decode one supported PGN. Never treat magnetic/relative wind as true north."""
    frame = _n2k_frame(line, input_format, assembler)
    if frame is None:
        return None
    pgn, data = frame
    if pgn not in _N2K_PGNS:
        return None

    if pgn == 129029:
        # SID(1), date(2), time(4), lat(8), lon(8): signed 1e-16 degrees.
        lat_raw = int.from_bytes(data[7:15], "little", signed=True)
        lon_raw = int.from_bytes(data[15:23], "little", signed=True)
        if lat_raw in ((1 << 63)-1, -(1 << 63)) or lon_raw in ((1 << 63)-1, -(1 << 63)):
            return pgn, {}
        lat, lon = lat_raw * 1e-16, lon_raw * 1e-16
        return pgn, {"lat": lat, "lon": lon} if abs(lat) <= 90 and abs(lon) <= 180 else {}
    def uint(offset, length, scale=1):
        raw = int.from_bytes(data[offset:offset + length], "little")
        return raw * scale if raw < (1 << (length * 8)) - 3 else None

    def angle(offset):
        value = uint(offset, 2, 0.0001)
        return math.degrees(value) % 360 if value is not None and value <= 6.2832 else None

    values = {}
    if pgn == 129284:
        # Waypoint fields have their own names so that they can never be taken
        # for the position, course or speed of the boat.
        distance = uint(1, 4, 0.01)
        closing = int.from_bytes(data[32:34], "little", signed=True)
        values = {"wp_distance_nm": None if distance is None else distance / 1852,
                  "wp_bearing": angle(14), "wp_leg_bearing": angle(12),
                  "wp_bearing_reference": {0: "true", 1: "magnetic"}.get(data[5] & 3),
                  "wp_origin": uint(16, 4), "wp_destination": uint(20, 4),
                  "wp_closing_kn": None if closing >= 0x7FFD else closing * 0.01 * KNOTS_PER_MPS}
        lat_raw, lon_raw = (int.from_bytes(data[at:at + 4], "little", signed=True) for at in (24, 28))
        if abs(lat_raw) <= 900000000 and abs(lon_raw) <= 1800000000:
            values.update(wp_lat=lat_raw * 1e-7, wp_lon=lon_raw * 1e-7)
        seconds, days = uint(6, 4, 0.0001), uint(10, 2)
        if seconds is not None and days is not None and seconds < 86401:
            values["wp_eta"] = (datetime(1970, 1, 1, tzinfo=timezone.utc) +
                                timedelta(days=days, seconds=seconds)).isoformat(timespec="seconds")
    elif pgn == 129301:
        time_to_mark = int.from_bytes(data[1:5], "little", signed=True)
        if time_to_mark < 0x7FFFFFFD:
            values = {"wp_time_to_mark_s": time_to_mark * 0.001, "wp_mark_type": data[5] & 15,
                      "wp_mark_id": uint(6, 4)}
    elif pgn == 129025:
        lat = int.from_bytes(data[:4], "little", signed=True) * 1e-7
        lon = int.from_bytes(data[4:], "little", signed=True) * 1e-7
        if abs(lat) <= 90 and abs(lon) <= 180:
            values = {"lat": lat, "lon": lon}
    elif pgn == 129291:
        # Only true-north set reference is safe for vector calculations.
        if (data[1] & 3) == 0:
            values = {"set": angle(2), "drift": uint(4, 2, 0.01 * KNOTS_PER_MPS)}
    elif pgn == 128259:
        values = {"stw": uint(1, 2, 0.01 * KNOTS_PER_MPS)}
    elif pgn == 129026:
        values = {"sog": uint(4, 2, 0.01 * KNOTS_PER_MPS)}
        if (data[1] & 3) == 0:
            values["cog"] = angle(2)
    elif pgn == 127250 and (data[7] & 3) == 0:
        values = {"hdg": angle(1)}
    elif pgn == 128267:
        values = {"depth_m": uint(1, 4, 0.01)}  # Below transducer; no offset assumed.
    elif pgn == 130306:
        reference = data[5] & 7
        if reference in (0, 2, 3, 4):
            speed, direction = uint(1, 2, 0.01 * KNOTS_PER_MPS), angle(3)
            if reference == 0:
                values = {"tws": speed, "twd": direction}
            elif reference == 2:
                values = {"aws": speed, "awa": direction}
            else:
                # True wind relative to vessel (3) or water (4).
                # Preserve reference; no conversion without valid heading.
                values = {"boat_tws": speed, "boat_twa": direction,
                          "boat_wind_reference": reference}
    return pgn, {key: value for key, value in values.items() if value is not None}


def parse_live_line(line: str, state: dict) -> bool:
    """Merge one NMEA/JSON/key-value line into a sparse live state."""
    line = line.strip()
    if not line:
        return False
    changed = False
    if line.startswith("{"):
        try:
            values = json.loads(line)
        except json.JSONDecodeError:
            return False
        aliases = {"ground_wind_speed": "gws", "ground_wind_direction": "gwd", "latitude": "lat", "longitude": "lon", "true_wind_speed": "tws",
                   "true_wind_direction": "twd", "true_wind_speed_gust": "tws_gust",
                   "true_wind_direction_gust": "twd_gust", "wind_gust": "tws_gust",
                   "tws gust": "tws_gust", "twd gust": "twd_gust",
                   "current_rate": "drift", "current rate": "drift",
                   "current_speed": "drift", "current_set": "set",
                   "current set": "set", "set_deg": "set", "drift_kn": "drift",
                   "heading": "hdg", "speed_over_ground": "sog",
                   "course_over_ground": "cog"}
        for key, value in values.items():
            target = aliases.get(str(key).lower(), str(key).lower())
            if target in {"lat", "lon", "tws", "twd", "gws", "gwd", "tws_gust", "twd_gust",
                          "set", "drift", "aws", "awa", "hdg", "sog", "cog"}:
                number = _number(value)
                if number is not None:
                    state[target] = number; changed = True
        stamp = values.get("utc") or values.get("timestamp")
        if stamp:
            try:
                parsed = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
                state["utc"] = (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
            except ValueError:
                pass
        return changed
    if not line.startswith("$"):
        pairs = {}
        for token in line.replace(";", ",").split(","):
            if "=" in token:
                key, value = token.split("=", 1); pairs[key.strip().lower()] = value.strip()
        if pairs:
            return parse_live_line(json.dumps(pairs), state)
        return False
    if not _nmea_valid(line):
        return False
    fields = line.split("*", 1)[0].split(",")
    sentence = fields[0][-3:].upper()
    try:
        if sentence == "MWD" and len(fields) >= 7:
            direction = _number(fields[1]); speed = _number(fields[5])
            if direction is not None: state["twd"] = direction % 360; changed = True
            if speed is not None: state["tws"] = speed; changed = True
        elif sentence == "MWV" and len(fields) >= 6 and fields[5].upper() == "A":
            angle, speed = _number(fields[1]), _number(fields[3])
            if speed is not None:
                unit = fields[4].upper(); speed = speed * (KNOTS_PER_MPS if unit == "M" else .5399568 if unit == "K" else 1)
            if fields[2].upper() == "T":
                # The angle is relative to the bow, so a direction needs the heading.
                if angle is not None and state.get("hdg") is not None:
                    state["twd"] = (state["hdg"] + angle) % 360; changed = True
                if speed is not None: state["tws"] = speed; changed = True
            else:
                if angle is not None: state["awa"] = angle; changed = True
                if speed is not None: state["aws"] = speed; changed = True
        elif sentence == "RMC" and len(fields) >= 9 and fields[2].upper() == "A":
            lat, lon = _latlon(fields[3], fields[4]), _latlon(fields[5], fields[6])
            if lat is not None and lon is not None: state.update(lat=lat, lon=lon); changed = True
            sog, cog = _number(fields[7]), _number(fields[8])
            if sog is not None: state["sog"] = sog
            if cog is not None: state["cog"] = cog
        elif sentence == "GGA" and len(fields) >= 7 and fields[6] != "0":
            lat, lon = _latlon(fields[2], fields[3]), _latlon(fields[4], fields[5])
            if lat is not None and lon is not None: state.update(lat=lat, lon=lon); changed = True
        elif sentence == "HDT" and len(fields) >= 2:
            value = _number(fields[1])
            if value is not None: state["hdg"] = value % 360; changed = True
        elif sentence == "VHW" and len(fields) >= 2:
            value = _number(fields[1])
            if value is not None: state["hdg"] = value % 360; changed = True
    except (IndexError, ValueError):
        return False
    return changed


# Expedition does not say in its messages whether directions are true or
# magnetic, so the user states which it is by choosing one of two formats.
EXPEDITION_FORMATS = ("expedition_true", "expedition_magnetic")
_EXPEDITION_FIELDS = {**{key: name for key, name in REPLAY_FIELDS.items() if key != "0"},
                      "17": "depth_m", "94": "gwd", "95": "gws"}
_DIRECTION_FIELDS = {"twd", "gwd", "hdg", "cog", "set"}


def decode_expedition_line(line: str, input_format: str) -> dict | None:
    """Decode one ``#boat,channel,value,...*XX`` message of Expedition's own format.

    The checksum covers the leading ``#``, unlike NMEA 0183. Only boat 0, the
    own vessel, is read. Commands and other boats return ``None``. Magnetic
    directions are left out because the app works in degrees true.
    """
    line = line.strip()
    body, separator, supplied = line.rpartition("*")
    if len(line) > 4096 or not separator or not body.startswith("#0,") or not re.fullmatch("[0-9A-Fa-f]{2}", supplied):
        return None
    checksum = 0
    for byte in body.encode("utf-8"):
        checksum ^= byte
    if checksum != int(supplied, 16):
        return None
    parts = body.split(",")[1:]
    values = {}
    for channel, raw in zip(parts[0::2], parts[1::2]):
        name, value = _EXPEDITION_FIELDS.get(channel.strip()), _number(raw)
        if name is None or value is None or (input_format == "expedition_magnetic" and name in _DIRECTION_FIELDS):
            continue
        if (name == "lat" and abs(value) > 90) or (name == "lon" and abs(value) > 180):
            continue
        values[name] = value % 360 if name in _DIRECTION_FIELDS else value
    return values


def ground_wind(values: dict) -> dict:
    """Wind over the ground, by the best method the readings allow.

    Expedition's own GWD/GWS come first. Its TWD/TWS are relative to the water,
    so they need the current. Apparent wind is the last choice.
    """
    if values.get("gws") is not None and values.get("gwd") is not None:
        return {"available": True, "method": "expedition_gwd_gws", "speed_kn": float(values["gws"]),
                "direction_deg": float(values["gwd"]) % 360, "missing_inputs": []}
    with_current = derive_ground_relative_wind({key: values.get(key) for key in ("tws", "twd", "set", "drift")})
    return with_current if with_current["available"] else derive_ground_relative_wind(values)


def observation_from_state(state: dict, when: datetime | None = None) -> Observation | None:
    """A boat observation in ground wind, or None if it cannot be worked out."""
    lat, lon = state.get("lat"), state.get("lon")
    if lat is None or lon is None:
        return None
    wind = ground_wind(state)
    if not wind["available"]:
        return None
    speed, direction, quality = wind["speed_kn"], wind["direction_deg"], f"expedition-live-{wind['method']}"
    stamp = when or state.get("utc") or datetime.now(timezone.utc)
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return Observation("Expedition", "EXPEDITION_BOAT", "Nightjar (live Expedition)",
                       stamp.astimezone(timezone.utc).isoformat(), float(lat), float(lon),
                       wind_speed_kn=float(speed), wind_direction_deg=float(direction) % 360,
                       quality=quality)


@dataclass
class LiveStatus:
    configured: bool = False
    mode: str = "off"
    state: str = "stopped"
    connected: bool = False
    last_message_at: str | None = None
    last_observation_at: str | None = None
    messages: int = 0
    observations: int = 0
    reconnects: int = 0
    error: str | None = None


class LiveExpedition:
    def __init__(self, store, error_callback: Callable[[str, Exception], None] | None = None):
        self.store = store
        self.error_callback = error_callback
        self.lock = threading.RLock()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.config: dict = {"enabled": False, "mode": "off", "host": "127.0.0.1", "port": 0, "path": "", "input_format": "legacy"}
        self.status = LiveStatus()
        self.values: dict = {}
        self._pgn_position_at: float | None = None
        self._seen: dict[str, float] = {}
        self._assembler = FastPacketAssembler()
        self._gusts: deque = deque()  # Falling speeds, so the first is the highest.
        self._gusts_since: float | None = None
        self._track_last: tuple | None = None  # Time and position of the last track point.
        self.raw_packets = deque(maxlen=30)
        self.raw_received = 0
        self.raw_rejected = 0

    def public_status(self) -> dict:
        with self.lock:
            payload = dict(self.status.__dict__)
            payload["config"] = {k: v for k, v in self.config.items() if k != "enabled" or True}
            payload["values"] = {
                key: (value.isoformat() if isinstance(value, datetime) else value)
                for key, value in self.values.items()
                if key in {"tws", "twd", "gws", "gwd", "tws_gust", "twd_gust", "set", "drift",
                           "lat", "lon", "sog", "cog", "hdg", "aws", "awa", "utc", "depth_m"}
                or key.startswith("wp_")
            }
            payload["ground_wind"] = self._ground_wind_status()
            payload["calculated_gust"] = self._calculated_gust()
            payload["boat"] = self._boat_pose()
            payload["raw_diagnostics"] = {"received": self.raw_received,
                "unparsed_lines": self.raw_rejected, "recent": list(self.raw_packets)}
            payload["read_only"] = True
            payload["notice"] = "Nightjar only reads the selected Expedition source; it never sends data or opens a log for writing."
            return payload

    def _fresh(self, now: float | None = None, seconds: float = 60) -> dict:
        """Readings received recently. Text and log inputs do not record when each arrived."""
        if self.config.get("input_format") == "legacy":
            return dict(self.values)
        now = time.monotonic() if now is None else now
        return {key: value for key, value in self.values.items()
                if now - self._seen.get(key, float("-inf")) <= seconds}

    def _ground_wind_status(self) -> dict | None:
        """Ground wind from current readings, with its method and whether it is scored."""
        input_format = self.config.get("input_format")
        if input_format == "expedition_magnetic" or not self.values:
            return None
        inputs = self._fresh()
        if input_format in ("n2k_standard", "n2k_digital_yacht"):
            water = inputs.get("boat_wind_reference") == 4 and all(
                inputs.get(key) is not None for key in ("hdg", "boat_twa", "boat_tws"))
            inputs.pop("tws", None); inputs.pop("twd", None)  # Already ground wind there.
            if water:
                inputs.update(tws=inputs["boat_tws"], twd=(inputs["hdg"] + inputs["boat_twa"]) % 360)
        wind = ground_wind(inputs)
        scored = wind["available"] and (input_format == "legacy" or (
            input_format in EXPEDITION_FORMATS and wind["method"] != "apparent_plus_ground_velocity"))
        return {**{key: wind[key] for key in ("available", "method", "speed_kn", "direction_deg", "missing_inputs")},
                "scored": scored}

    def _note_ground_wind(self, speed: float, direction: float, now: float) -> None:
        if self._gusts_since is None:
            self._gusts_since = now
        while self._gusts and self._gusts[-1][1] <= speed:
            self._gusts.pop()
        self._gusts.append((now, speed, direction))

    def _track_point(self, at: datetime) -> tuple | None:
        """A new point for the boat's track, if it has moved and enough time has passed."""
        position = self.values.get("lat"), self.values.get("lon")
        if None in position:
            return None
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        if self._track_last is not None:
            last_at, *last_position = self._track_last
            if tuple(last_position) == position or abs((at - last_at).total_seconds()) < TRACK_SECONDS:
                return None
        self._track_last = (at, *position)
        return self._track_last

    def _calculated_gust(self) -> dict | None:
        """Highest ground wind of the last ten minutes. Calculated here, not by Expedition."""
        now = time.monotonic()
        while self._gusts and now - self._gusts[0][0] > GUST_WINDOW_SECONDS:
            self._gusts.popleft()
        if not self._gusts:
            self._gusts_since = None
            return None
        _at, speed, direction = self._gusts[0]
        return {"speed_kn": speed, "direction_deg": direction,
                "minutes": int(min(GUST_WINDOW_SECONDS, now - self._gusts_since) // 60)}

    def _boat_pose(self) -> dict | None:
        """Position and pointing direction for the map symbol."""
        values = self._fresh()
        if values.get("lat") is None or values.get("lon") is None:
            return None
        reference = next((key for key in ("hdg", "cog") if values.get(key) is not None), None)
        return {"lat": values["lat"], "lon": values["lon"], "reference": reference,
                "direction_deg": values[reference] if reference else None}

    def configure(self, config: dict) -> dict:
        mode = str(config.get("mode", "off"))
        if mode not in ("off", "tcp_client", "udp_listener", "logfile"):
            raise ValueError("Live Expedition mode must be off, tcp_client, udp_listener or logfile")
        input_format = str(config.get("input_format") or "legacy")
        if input_format not in ("legacy", "n2k_standard", "n2k_digital_yacht", *EXPEDITION_FORMATS):
            raise ValueError("Unsupported live input format")
        if mode == "logfile" and input_format != "legacy":
            raise ValueError("Expedition sparse CSV does not contain raw PGNs")
        clean = {"input_format": input_format, "enabled": bool(config.get("enabled", mode != "off")), "mode": mode,
                 "host": str(config.get("host") or "127.0.0.1"),
                 "port": int(config.get("port") or 0), "path": str(config.get("path") or "")}
        if clean["enabled"] and mode in ("tcp_client", "udp_listener") and not (1 <= clean["port"] <= 65535):
            raise ValueError("A TCP/UDP port from 1 to 65535 is required")
        if clean["enabled"] and mode == "logfile" and not Path(clean["path"]).expanduser().is_file():
            raise ValueError("The Expedition log file does not exist")
        self.stop()
        with self.lock:
            if input_format != "legacy" or self.config.get("input_format") != "legacy":
                self.values.clear(); self._seen.clear()
                self._pgn_position_at = None
            self._gusts.clear(); self._gusts_since = None
            self.config = clean
            self.raw_packets.clear()
            self.raw_received = 0
            self.raw_rejected = 0
            self.status = LiveStatus(configured=clean["enabled"], mode=mode,
                                     state="starting" if clean["enabled"] else "stopped")
        if clean["enabled"]:
            # A new event each time, so a worker still waiting on an old
            # connection can never start again.
            self.stop_event = threading.Event()
            self.thread = threading.Thread(target=self._run, args=(self.stop_event,), name="nightjar-expedition-live", daemon=True)
            self.thread.start()
        return self.public_status()

    def stop(self) -> None:
        self.stop_event.set()
        thread = self.thread
        if thread and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=1.5)
        self.thread = None
        with self.lock:
            self.status.connected = False
            if self.status.state != "error": self.status.state = "stopped"

    def _record_line(self, line: str, when: datetime | None = None) -> None:
        now, tick = datetime.now(timezone.utc), time.monotonic()
        with self.lock:
            input_format = self.config.get("input_format", "legacy")
            if input_format == "legacy":
                if not parse_live_line(line, self.values):
                    return
                observation = observation_from_state(self.values, when)
            elif input_format in EXPEDITION_FORMATS:
                fields = decode_expedition_line(line, input_format)
                if not fields:
                    return
                self.values.update(fields)
                self._seen.update(dict.fromkeys(fields, tick))
                observation = None
                # Expedition sends a channel only when it changes, so a message
                # may hold just one of speed and direction. TWS/TWD are relative
                # to the water and are used only with the current, when
                # Expedition's own ground wind is not being received.
                fresh = self._fresh(tick)
                direct = "gws" in fresh and "gwd" in fresh
                if fields.keys() & ({"gws", "gwd"} if direct else {"tws", "twd"}):
                    keys = ("gws", "gwd") if direct else ("tws", "twd", "set", "drift")
                    observation = observation_from_state(
                        {key: fresh[key] for key in (*keys, "lat", "lon") if key in fresh}, now)
            else:
                decoded = decode_n2k_line(line, input_format, self._assembler)
                if decoded is None:
                    return
                pgn, fields = decoded
                if pgn in (129025, 129029):
                    self._pgn_position_at = tick if fields else None
                if not fields:
                    return
                self.values.update(fields)
                self._seen.update(dict.fromkeys(fields, tick))
                if pgn == 130306 and fields.get("boat_wind_reference") in (3, 4):
                    # True heading from PGN 127250, not magnetic heading.
                    heading = self.values.get("hdg")
                    if heading is not None and fields.get("boat_twa") is not None:
                        fields = {"tws": fields["boat_tws"],
                                  "twd": (heading + fields["boat_twa"]) % 360}
                        # Water-relative wind (reference 4) must not be
                        # stored as ground wind without vector correction.
                        if self.values.get("boat_wind_reference") == 4:
                            fields = {}
                        else:
                            self.values.update(fields)
                observation = None
                # Store only a complete true-north wind reading from this frame,
                # with a position received within 60 seconds. Other PGNs do not replay old wind.
                if (pgn == 130306 and {"tws", "twd"} <= fields.keys()
                        and self._pgn_position_at is not None and tick - self._pgn_position_at <= 60):
                    position = {key: self.values[key] for key in ("lat", "lon")}
                    # The PGN states that this wind is not relative to the water.
                    observation = observation_from_state(
                        {**position, "gws": fields["tws"], "gwd": fields["twd"]}, now)
                    if observation is not None:
                        observation.quality = "nmea2000-live-true-north"
            self.status.messages += 1; self.status.last_message_at = now.isoformat()
            if observation:
                self._note_ground_wind(observation.wind_speed_kn, observation.wind_direction_deg, tick)
            track_point = self._track_point(when or now)
        if track_point:
            self.store.add_track_point(*track_point)
        if observation:
            self.store.add_observations([observation])
            with self.lock:
                self.status.observations += 1; self.status.last_observation_at = observation.observed_at

    def _run(self, stop: threading.Event) -> None:
        try:
            if self.config["mode"] == "tcp_client": self._run_tcp(stop)
            elif self.config["mode"] == "udp_listener": self._run_udp(stop)
            elif self.config["mode"] == "logfile": self._run_log(stop)
        except Exception as exc:
            if stop.is_set():
                return
            with self.lock:
                self.status.state = "error"; self.status.error = str(exc); self.status.connected = False
            if self.error_callback: self.error_callback("expedition-live", exc)

    def _run_tcp(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                with socket.create_connection((self.config["host"], self.config["port"]), timeout=5) as sock:
                    sock.settimeout(1)
                    if stop.is_set():
                        return
                    with self.lock:
                        if self.config.get("input_format") != "legacy":
                            self.values.clear(); self._seen.clear()
                            self._pgn_position_at = None
                        self.status.state = "connected"; self.status.connected = True; self.status.error = None
                    buffer = b""
                    while not stop.is_set():
                        try: chunk = sock.recv(65536)
                        except socket.timeout: continue
                        if not chunk: raise ConnectionError("Expedition TCP stream closed")
                        buffer += chunk
                        while b"\n" in buffer:
                            raw, buffer = buffer.split(b"\n", 1)
                            self._record_line(raw.decode("utf-8", errors="replace"))
            except Exception as exc:
                if stop.is_set():
                    return
                with self.lock:
                    self.status.connected = False; self.status.state = "reconnecting"; self.status.error = str(exc); self.status.reconnects += 1
                if stop.wait(2): break

    def _run_udp(self, stop: threading.Event) -> None:
        """Listen passively for UDP datagrams; never transmit to Expedition.

        The configured host is the *local bind address*, not a remote peer.
        Bind failures retry; packets with multiple lines are parsed individually.
        """
        while not stop.is_set():
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    sock.bind((self.config["host"], self.config["port"]))
                    sock.settimeout(1)
                    if stop.is_set():
                        return
                    with self.lock:
                        if self.config.get("input_format") != "legacy":
                            self.values.clear(); self._seen.clear()
                            self._pgn_position_at = None
                        self.status.state = "listening"
                        self.status.connected = True
                        self.status.error = None
                    while not stop.is_set():
                        try: packet, _address = sock.recvfrom(65535)
                        except socket.timeout: continue
                        # Capture bounded volatile UDP evidence before parsing.
                        lines = packet.decode("utf-8", errors="replace").splitlines()
                        with self.lock:
                            self.raw_received += 1
                            entry = {"utc": datetime.now(timezone.utc).isoformat(),
                                     "source": f"{_address[0]}:{_address[1]}",
                                     "bytes": len(packet),
                                     "preview": packet[:256].decode("utf-8", errors="replace"),
                                     "hex": packet[:64].hex(" "),
                                     "truncated": len(packet) > 256,
                                     "lines": len(lines), "parsed": 0}
                            self.raw_packets.append(entry)
                        for line in lines:
                            with self.lock:
                                before = self.status.messages
                            self._record_line(line)
                            with self.lock:
                                if self.status.messages > before:
                                    entry["parsed"] += 1
                                else:
                                    self.raw_rejected += 1
            except OSError as exc:
                with self.lock:
                    self.status.state = "reconnecting"
                    self.status.connected = False
                    self.status.error = str(exc)
                    self.status.reconnects += 1
                if stop.wait(2): break

    def _run_log(self, stop: threading.Event) -> None:
        path = Path(self.config["path"]).expanduser()
        values: dict = {}
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            if not all(handle.readline() for _ in range(3)):
                raise ValueError("Expedition log is missing its three header rows")
            with self.lock:
                self.status.state = "connected"; self.status.connected = True; self.status.error = None
            while not stop.is_set():
                position = handle.tell()
                raw = handle.readline()
                if not raw:
                    handle.seek(position); stop.wait(.5); continue
                row = next(csv.reader([raw]), [])
                if len(row) % 2: row = row[:-1]
                pairs = dict(zip(row[0::2], row[1::2]))
                for field_id, name in (*REPLAY_FIELDS.items(), ("94", "gwd"), ("95", "gws")):
                    value = _number(pairs.get(field_id))
                    if value is not None: values[name] = value
                if pairs.get("0"):
                    try: values["utc"] = excel_serial_to_datetime(pairs["0"])
                    except (ValueError, OverflowError): pass
                self.values.update(values)
                self._record_line(json.dumps({k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in values.items()}), values.get("utc"))
