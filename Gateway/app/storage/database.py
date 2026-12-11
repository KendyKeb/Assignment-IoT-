"""SQLite persistence for local telemetry, command acknowledgements, and events."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _as_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


SCHEMA = """
CREATE TABLE IF NOT EXISTS telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    message_key TEXT UNIQUE,
    device_id TEXT NOT NULL,
    topic TEXT NOT NULL,
    received_at TEXT NOT NULL,
    device_timestamp TEXT,
    seq INTEGER,
    temperature REAL,
    humidity REAL,
    distance_cm REAL,
    near INTEGER,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_telemetry_device_time ON telemetry(device_id, id DESC);

CREATE TABLE IF NOT EXISTS devices (
    device_id TEXT PRIMARY KEY,
    last_seen TEXT NOT NULL,
    last_topic TEXT NOT NULL,
    last_state_json TEXT
);

CREATE TABLE IF NOT EXISTS commands (
    request_id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    command TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    deadline_epoch REAL NOT NULL,
    ack_json TEXT
);
CREATE INDEX IF NOT EXISTS idx_commands_pending ON commands(status, deadline_epoch);

CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    source_topic TEXT NOT NULL,
    device_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    occurred_at TEXT,
    received_at TEXT NOT NULL,
    identity_status TEXT,
    payload_json TEXT NOT NULL,
    acknowledged INTEGER NOT NULL DEFAULT 0,
    acknowledged_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_received ON events(received_at DESC);

-- Durable staging for the CoreIOT Bridge; pending rows survive restarts.
CREATE TABLE IF NOT EXISTS cloud_outbox (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_kind TEXT NOT NULL,
    source_key TEXT NOT NULL,
    device_id TEXT NOT NULL,
    local_topic TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    last_attempt_at TEXT,
    sent_at TEXT,
    UNIQUE(source_kind, source_key)
);
CREATE INDEX IF NOT EXISTS idx_outbox_pending ON cloud_outbox(state, id);

-- Durable cloud RPC correlation/reply: survives Gateway restarts.
CREATE TABLE IF NOT EXISTS cloud_rpc_requests (
    request_id TEXT PRIMARY KEY,
    device_name TEXT NOT NULL,
    rpc_id_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    reply_json TEXT,
    reply_sent INTEGER NOT NULL DEFAULT 0,
    replied_at TEXT,
    UNIQUE(device_name, rpc_id_json)
);
CREATE INDEX IF NOT EXISTS idx_cloud_rpc_reply ON cloud_rpc_requests(reply_sent, created_at);

-- Durable trigger queue for the camera worker. Keep jobs across process restarts.
CREATE TABLE IF NOT EXISTS ai_jobs (
    event_id TEXT PRIMARY KEY,
    trigger_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    result_event_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_ai_jobs_pending ON ai_jobs(status,updated_at);


"""


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connection(self):
        """SQLite context manager: commit/rollback AND close every connection."""
        conn = sqlite3.connect(self.path, timeout=10)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA busy_timeout=10000")
            with conn:
                yield conn
        finally:
            conn.close()

    def initialize(self) -> None:
        with self._connection() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)

    def _touch_device(self, conn: sqlite3.Connection, device_id: str, topic: str, state: dict[str, Any] | None = None) -> None:
        conn.execute(
            """INSERT INTO devices(device_id,last_seen,last_topic,last_state_json)
               VALUES(?,?,?,?) ON CONFLICT(device_id) DO UPDATE SET
               last_seen=excluded.last_seen,
               last_topic=excluded.last_topic,
               last_state_json=COALESCE(excluded.last_state_json,devices.last_state_json)""",
            (device_id, _now(), topic, _as_json(state) if state is not None else None),
        )

    def save_telemetry(self, device_id: str, topic: str, data: dict[str, Any]) -> bool:
        key = None
        if data.get("seq") is not None and data.get("timestamp") is not None:
            # Including timestamp avoids false deduplication after ESP32 reboot resets seq.
            signature = f"{topic}|{device_id}|{data['seq']}|{data['timestamp']}"
            key = hashlib.sha256(signature.encode("utf-8")).hexdigest()
        with self._connection() as conn:
            cursor = conn.execute(
                """INSERT OR IGNORE INTO telemetry
                   (message_key,device_id,topic,received_at,device_timestamp,seq,
                    temperature,humidity,distance_cm,near,payload_json)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    key, device_id, topic, _now(), data.get("timestamp"), data.get("seq"),
                    data.get("temperature"), data.get("humidity"), data.get("distance_cm"),
                    int(data["near"]) if "near" in data else None, _as_json(data),
                ),
            )
            if cursor.rowcount == 1:
                conn.execute(
                    """INSERT INTO cloud_outbox
                       (source_kind,source_key,device_id,local_topic,payload_json,created_at)
                       VALUES(?,?,?,?,?,?)""",
                    ("telemetry", str(cursor.lastrowid), device_id, topic,
                     _as_json(data), _now()),
                )
            self._touch_device(conn, device_id, topic)
            return cursor.rowcount == 1

    def save_state(self, device_id: str, topic: str, data: dict[str, Any]) -> None:
        with self._connection() as conn:
            self._touch_device(conn, device_id, topic, data)

    def save_event(self, topic: str, device_id: str, data: dict[str, Any]) -> bool:
        with self._connection() as conn:
            cursor = conn.execute(
                """INSERT OR IGNORE INTO events
                   (event_id,source_topic,device_id,event_type,occurred_at,received_at,identity_status,payload_json)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    data["event_id"], topic, device_id, data["event"],
                    data.get("timestamp"), _now(), data.get("identity_status"), _as_json(data),
                ),
            )
            if cursor.rowcount == 1:
                conn.execute(
                    """INSERT INTO cloud_outbox
                       (source_kind,source_key,device_id,local_topic,payload_json,created_at)
                       VALUES(?,?,?,?,?,?)""",
                    ("event", data["event_id"], device_id, topic,
                     _as_json(data), _now()),
                )
                if topic == "home/door/event" and data.get("event") == "door_triggered":
                    conn.execute(
                        "INSERT OR IGNORE INTO ai_jobs (event_id,trigger_json,created_at,updated_at) VALUES (?,?,?,?)",
                        (data["event_id"], _as_json(data), _now(), _now()),
                    )
            return cursor.rowcount == 1

    def save_local_ai_people(self, result: dict[str, Any], people: list[dict[str, Any]]) -> None:
        """Write per-person dashboard rows only to the local events table."""
        with self._connection() as conn:
            for index, person in enumerate(people, start=1):
                data = dict(result)
                data.update({
                    "event_id": f'{result["event_id"]}-p{index}',
                    "person_index": index,
                    "person_count": 1,
                    "identity_status": person["status"],
                    "identity": person["status"],
                    "reason": person["reason"],
                })
                conn.execute(
                    """INSERT OR IGNORE INTO events
                       (event_id,source_topic,device_id,event_type,occurred_at,
                        received_at,identity_status,payload_json)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (data["event_id"], "home/ai/event", data["device_id"], data["event"],
                     data.get("timestamp"), _now(), data["identity_status"], _as_json(data)),
                )

    def save_command(self, payload: dict[str, Any], timeout_s: float) -> bool:
        current = _now()
        with self._connection() as conn:
            cursor = conn.execute(
                """INSERT OR IGNORE INTO commands
                   (request_id,device_id,command,payload_json,status,created_at,updated_at,deadline_epoch)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (
                    payload["request_id"], payload["device_id"], payload["command"],
                    _as_json(payload), "pending", current, current, time.time() + timeout_s,
                ),
            )
            return cursor.rowcount == 1

    def mark_command(self, request_id: str, status: str) -> None:
        if status not in {"sent", "offline", "publish_error"}:
            raise ValueError("invalid transition")
        with self._connection() as conn:
            conn.execute(
                """UPDATE commands SET status=?,updated_at=?
                   WHERE request_id=? AND status='pending'""",
                (status, _now(), request_id),
            )

    def acknowledge(self, request_id: str, device_id: str, data: dict[str, Any]) -> str | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT status FROM commands WHERE request_id=? AND device_id=?",
                (request_id, device_id),
            ).fetchone()
            if row is None:
                return None
            if row["status"] in {"acked", "failed", "late_acked", "late_failed"}:
                return None  # duplicate ACK
            if row["status"] not in {"pending", "sent", "timeout"}:
                return None
            prefix = "late_" if row["status"] == "timeout" else ""
            status = prefix + ("acked" if data["applied"] else "failed")
            conn.execute(
                """UPDATE commands SET status=?,updated_at=?,ack_json=? WHERE request_id=?""",
                (status, _now(), _as_json(data), request_id),
            )
            return status

    def expire_commands(self) -> list[dict[str, str]]:
        current = time.time()
        with self._connection() as conn:
            rows = conn.execute(
                """SELECT request_id, device_id FROM commands
                   WHERE status IN ('pending','sent') AND deadline_epoch <= ?""",
                (current,),
            ).fetchall()
            conn.execute(
                """UPDATE commands SET status='timeout',updated_at=?
                   WHERE status IN ('pending','sent') AND deadline_epoch <= ?""",
                (_now(), current),
            )
            return [dict(row) for row in rows]

    def recent(self, table: str, limit: int = 10) -> list[dict[str, Any]]:
        order = {"telemetry": "id DESC", "commands": "created_at DESC", "events": "received_at DESC", "devices": "last_seen DESC", "cloud_outbox": "id DESC", "ai_jobs": "updated_at DESC"}
        if table not in order:
            raise ValueError("unsupported table")
        with self._connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM {table} ORDER BY {order[table]} LIMIT ?", (min(100, max(1, limit)),),
            ).fetchall()
            return [dict(row) for row in rows]

    def dashboard_snapshot(self, env_id: str, door_id: str) -> dict[str, Any]:
        with self._connection() as conn:
            conn.execute("PRAGMA query_only = ON")
            env = conn.execute(
                """SELECT received_at, temperature, humidity FROM telemetry
                   WHERE device_id = ? AND topic = 'home/env/telemetry'
                   ORDER BY id DESC LIMIT 40""", (env_id,),
            ).fetchall()
            door = conn.execute(
                """SELECT received_at, distance_cm, near FROM telemetry
                   WHERE device_id = ? AND topic = 'home/door/telemetry'
                   ORDER BY id DESC LIMIT 40""", (door_id,),
            ).fetchall()
            events = conn.execute(
                """SELECT source_topic, device_id, event_type, identity_status,
                          COALESCE(occurred_at, received_at) AS event_time,
                          CASE WHEN json_valid(payload_json)
                               THEN json_extract(payload_json, '$.distance_cm') END AS distance_cm,
                          CASE WHEN json_valid(payload_json)
                               THEN json_extract(payload_json, '$.person_index') END AS person_index
                   FROM events
                   WHERE NOT EXISTS (
                       SELECT 1 FROM events child WHERE child.event_id = events.event_id || '-p1'
                   )
                   ORDER BY received_at DESC, rowid DESC LIMIT 30""",
            ).fetchall()
        return {
            "env": [dict(row) for row in reversed(env)],
            "door": [dict(row) for row in reversed(door)],
            "events": [dict(row) for row in events],
        }

    def pending_outbox(self, limit: int = 100) -> list[dict[str, Any]]:
        """Return oldest unsent cloud data. Caller must control successful delivery."""
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT * FROM cloud_outbox WHERE state='pending' ORDER BY id LIMIT ?",
                (min(1000, max(1, limit)),),
            ).fetchall()
            return [dict(row) for row in rows]

    def mark_outbox_sent(self, outbox_id: int) -> bool:
        """Mark sent only after the bridge confirms MQTT QoS 1 PUBACK."""
        with self._connection() as conn:
            cursor = conn.execute(
                """UPDATE cloud_outbox SET state='sent',sent_at=?,last_error=NULL,
                   attempts=attempts+1,last_attempt_at=?
                   WHERE id=? AND state='pending'""",
                (_now(), _now(), outbox_id),
            )
            return cursor.rowcount == 1

    def mark_outbox_invalid(self, outbox_id: int, error: str) -> bool:
        """Quarantine permanently unmappable rows rather than blocking newer telemetry."""
        with self._connection() as conn:
            cursor = conn.execute(
                "UPDATE cloud_outbox SET state='invalid', attempts=attempts+1, "
                "last_attempt_at=?,last_error=? WHERE id=? AND state='pending'",
                (_now(), error[:500], outbox_id),
            )
            return cursor.rowcount == 1

    def mark_outbox_retry(self, outbox_id: int, error: str) -> bool:
        """Record failure; keep item pending for retry after cloud recovers."""
        with self._connection() as conn:
            cursor = conn.execute(
                """UPDATE cloud_outbox SET attempts=attempts+1,last_attempt_at=?,last_error=?
                   WHERE id=? AND state='pending'""",
                (_now(), error[:500], outbox_id),
            )
            return cursor.rowcount == 1

    def list_events(self, *, event_type: str | None = None,
                    identity_status: str | None = None,
                    acknowledged: bool | None = None,
                    limit: int = 50) -> list[dict[str, Any]]:
        """Query persistent N06 events with optional filters (Flask can reuse later)."""
        clauses = []
        args: list[Any] = []
        if event_type is not None:
            clauses.append("event_type=?")
            args.append(event_type)
        if identity_status is not None:
            clauses.append("identity_status=?")
            args.append(identity_status)
        if acknowledged is not None:
            clauses.append("acknowledged=?")
            args.append(int(acknowledged))
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        args.append(min(500, max(1, limit)))
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT * FROM events" + where + " ORDER BY received_at DESC, rowid DESC LIMIT ?",
                args,
            ).fetchall()
            return [dict(row) for row in rows]

    def acknowledge_event(self, event_id: str) -> bool:
        """Mark event reviewed; never remove immutable event history."""
        with self._connection() as conn:
            cursor = conn.execute(
                "UPDATE events SET acknowledged=1,acknowledged_at=? "
                "WHERE event_id=? AND acknowledged=0",
                (_now(), event_id),
            )
            return cursor.rowcount == 1

    def device_health(self, timeout_seconds: float = 90.0) -> list[dict[str, Any]]:
        """Online is inferred from the last local MQTT message, not the hardware LED."""
        from datetime import timedelta
        cutoff = datetime.now(timezone.utc) - timedelta(seconds=timeout_seconds)
        with self._connection() as conn:
            rows = conn.execute("SELECT * FROM devices ORDER BY device_id").fetchall()
        result = []
        for r in rows:
            d = dict(r)
            last = datetime.fromisoformat(d["last_seen"].replace("Z", "+00:00"))
            d["online"] = last >= cutoff
            result.append(d)
        return result

    def register_cloud_rpc(self, request_id: str, device_name: str, rpc_id: int | str) -> bool:
        """Persist request correlation BEFORE dispatch to local node."""
        encoded = json.dumps(rpc_id, ensure_ascii=False)
        with self._connection() as conn:
            result = conn.execute(
                "INSERT OR IGNORE INTO cloud_rpc_requests "
                "(request_id,device_name,rpc_id_json,created_at) VALUES (?,?,?,?)",
                (request_id, device_name, encoded, _now()),
            )
            return result.rowcount == 1

    def cloud_rpc_by_request(self, request_id: str) -> dict[str, Any] | None:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM cloud_rpc_requests WHERE request_id=?", (request_id,)
            ).fetchone()
            return dict(row) if row else None

    def store_cloud_rpc_reply(self, request_id: str, reply_json: str) -> bool:
        with self._connection() as conn:
            result = conn.execute(
                "UPDATE cloud_rpc_requests SET reply_json=?,reply_sent=0,replied_at=NULL "
                "WHERE request_id=? AND (reply_json IS NULL OR reply_sent=0)",
                (reply_json, request_id),
            )
            return result.rowcount == 1

    def requeue_cloud_rpc_reply(self, device_name: str, rpc_id: int | str) -> None:
        # Duplicated CoreIOT RPC must not re-execute actuator command.
        with self._connection() as conn:
            conn.execute(
                "UPDATE cloud_rpc_requests SET reply_sent=0 WHERE device_name=? "
                "AND rpc_id_json=? AND reply_json IS NOT NULL",
                (device_name, json.dumps(rpc_id, ensure_ascii=False)),
            )

    def pending_cloud_rpc_replies(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute(
                "SELECT * FROM cloud_rpc_requests WHERE reply_json IS NOT NULL "
                "AND reply_sent=0 ORDER BY created_at LIMIT ?", (max(1, min(limit, 100)),)
            ).fetchall()
            return [dict(row) for row in rows]

    def mark_cloud_rpc_replied(self, request_id: str) -> bool:
        with self._connection() as conn:
            result = conn.execute(
                "UPDATE cloud_rpc_requests SET reply_sent=1,replied_at=? "
                "WHERE request_id=? AND reply_sent=0 AND reply_json IS NOT NULL",
                (_now(), request_id),
            )
            return result.rowcount == 1

    def pending_ai_jobs(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._connection() as conn:
            rows = conn.execute("SELECT * FROM ai_jobs WHERE status='pending' ORDER BY updated_at LIMIT ?",
                                (max(1, min(limit, 100)),)).fetchall()
            return [dict(r) for r in rows]

    def claim_ai_job(self, event_id: str) -> bool:
        with self._connection() as conn:
            result = conn.execute("UPDATE ai_jobs SET status='running',attempts=attempts+1,updated_at=? "
                                  "WHERE event_id=? AND status='pending'", (_now(), event_id))
            return result.rowcount == 1

    def finish_ai_job(self, event_id: str, result_event_id: str) -> bool:
        with self._connection() as conn:
            result = conn.execute("UPDATE ai_jobs SET status='done',result_event_id=?,updated_at=? "
                                  "WHERE event_id=? AND status='running'", (result_event_id, _now(), event_id))
            return result.rowcount == 1

    def reset_running_ai_jobs(self) -> None:
        """Recover interrupted inference. Result event ID remains deterministic."""
        with self._connection() as conn:
            conn.execute("UPDATE ai_jobs SET status='pending',updated_at=? WHERE status='running'", (_now(),))

    def event_exists(self, event_id: str) -> bool:
        with self._connection() as conn:
            return conn.execute("SELECT 1 FROM events WHERE event_id=?", (event_id,)).fetchone() is not None
