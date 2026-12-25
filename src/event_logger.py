"""SQLite persistence: one run, zero or more independent detected events."""
from dataclasses import asdict
from datetime import datetime, timezone
import json
import sqlite3
from pathlib import Path
from .detection import DetectedEvent

SCHEMA="""
CREATE TABLE IF NOT EXISTS runs (
 id INTEGER PRIMARY KEY, created_utc TEXT NOT NULL, scenario TEXT NOT NULL,
 configuration_json TEXT NOT NULL, voltage_clip_pct REAL NOT NULL,
 current_clip_pct REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY, run_id INTEGER NOT NULL REFERENCES runs(id),
 kind TEXT NOT NULL, phase TEXT NOT NULL, detected_s REAL NOT NULL,
 estimated_start_s REAL NOT NULL, estimated_end_s REAL, duration_s REAL NOT NULL,
 extreme_value REAL NOT NULL, nominal_value REAL NOT NULL, unit TEXT NOT NULL,
 deviation_percent REAL, severity TEXT NOT NULL, recovery_status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_run_kind ON events(run_id,kind);
"""

class EventLog:
    def __init__(self,path="data/events.sqlite3"):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self._connect() as c:
            c.executescript(SCHEMA)

    def _connect(self):
        c=sqlite3.connect(self.path)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        return c

    def save(self,scenario,configuration,events: tuple[DetectedEvent,...],voltage_clip_pct,current_clip_pct):
        keys=list(DetectedEvent.__dataclass_fields__)
        sql=f"INSERT INTO events (run_id,{','.join(keys)}) VALUES ({','.join('?' for _ in range(len(keys)+1))})"
        with self._connect() as c:
            cur=c.execute("INSERT INTO runs(created_utc,scenario,configuration_json,voltage_clip_pct,current_clip_pct) VALUES (?,?,?,?,?)",
                (datetime.now(timezone.utc).isoformat(),scenario,json.dumps(configuration,allow_nan=False),
                 float(voltage_clip_pct),float(current_clip_pct)))
            run_id=cur.lastrowid
            c.executemany(sql,[(run_id,*(asdict(e)[k] for k in keys)) for e in events])
        return run_id

    def history(self,kind=None,phase=None,run_id=None):
        sql="SELECT e.*,r.created_utc,r.scenario FROM events e JOIN runs r ON e.run_id=r.id WHERE 1=1"
        params=[]
        for field,value in (("kind",kind),("phase",phase),("run_id",run_id)):
            if value is not None:
                sql+=f" AND e.{field}=?"; params.append(value)
        with self._connect() as c:
            return [dict(row) for row in c.execute(sql+" ORDER BY e.id DESC",params)]

    def runs(self):
        with self._connect() as c:
            return [dict(row) for row in c.execute("SELECT * FROM runs ORDER BY id DESC")]
