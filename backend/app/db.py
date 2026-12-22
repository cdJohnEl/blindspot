"""SQLite persistence: one JSON document per audit."""
import json
import sqlite3
import threading
from pathlib import Path

GOLDEN_DIR = Path(__file__).parent / "data" / "golden"


class Store:
    def __init__(self, path: str):
        self.lock = threading.Lock()
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.execute("CREATE TABLE IF NOT EXISTS audits (run_id TEXT PRIMARY KEY, created_at TEXT, cached INTEGER, doc TEXT)")
        self.con.commit()

    def save(self, doc: dict) -> None:
        with self.lock:
            self.con.execute("INSERT OR REPLACE INTO audits VALUES (?,?,?,?)", (doc["run_id"], doc["created_at"], int(doc.get("cached", False)), json.dumps(doc)))
            self.con.commit()

    def get(self, run_id: str) -> dict | None:
        with self.lock:
            row = self.con.execute("SELECT doc FROM audits WHERE run_id=?", (run_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self, limit: int = 30) -> list[dict]:
        with self.lock:
            rows = self.con.execute("SELECT doc FROM audits ORDER BY cached DESC, created_at DESC LIMIT ?", (limit,)).fetchall()
        docs = (json.loads(r[0]) for r in rows)
        return [{k: d.get(k) for k in ("run_id", "created_at", "cached", "status")} | {
            "target": {k: d["target"].get(k) for k in ("id", "name", "engine", "domain")}, "summary": d.get("summary"), "config": d["config"]} for d in docs]

    def seed_golden(self) -> int:
        files = sorted(GOLDEN_DIR.glob("aud_*.json"))
        for f in files:
            self.save(json.loads(f.read_text()))
        return len(files)
