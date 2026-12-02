"""Durable SQLite state, with one committed transaction per evaluation."""

import json
import sqlite3
from datetime import date, timedelta


class State:
    """Track observed batches, frozen recommendations and model outputs."""

    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS batches (
                day TEXT PRIMARY KEY,
                complete INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS papers (
                day TEXT REFERENCES batches(day),
                id TEXT,
                paper TEXT NOT NULL,
                PRIMARY KEY (day, id)
            );
            CREATE TABLE IF NOT EXISTS evaluations (
                id TEXT,
                signature TEXT,
                source TEXT,
                assessment TEXT NOT NULL,
                seconds REAL NOT NULL,
                PRIMARY KEY (id, signature, source)
            );
            CREATE TABLE IF NOT EXISTS recommendations (
                id TEXT PRIMARY KEY,
                day TEXT REFERENCES batches(day),
                recommendation TEXT NOT NULL
            );
        """)

    def ingest(self, papers, dates):
        observed = {day for day, in self.db.execute("SELECT day FROM batches")}
        combined = observed | dates
        if combined:
            day = date.fromisoformat(min(combined))
            while day.isoformat() < max(combined):
                if day.weekday() < 5 and day.isoformat() not in combined:
                    print(f"::warning::No snapshot for {day}. Check for "
                          "an arXiv closure or recover an RSS snapshot.",
                          flush=True)
                day += timedelta(days=1)

        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO batches(day) VALUES(?)",
                                [(day,) for day in sorted(dates)])
            for paper in papers:
                day, identifier = paper["day"], paper["id"]
                existing = self.db.execute(
                    "SELECT paper FROM papers WHERE day=? AND id=?",
                    (day, identifier)).fetchone()
                if existing:
                    prior = json.loads(existing[0])
                    if prior["kind"] == "new" or paper["kind"] != "new":
                        continue

                self.db.execute("INSERT OR REPLACE INTO papers VALUES(?,?,?)",
                                (day, identifier, json.dumps(paper)))
                self.db.execute("UPDATE batches SET complete=0 WHERE day=?",
                                (day,))

    def pending(self):
        return [day for day, in self.db.execute(
            "SELECT day FROM batches WHERE NOT complete ORDER BY day")]

    def batch(self, day):
        rows = self.db.execute("""
            SELECT paper FROM papers p WHERE day=?
            AND NOT EXISTS (
                SELECT 1 FROM papers prior JOIN batches b USING(day)
                WHERE prior.id=p.id AND prior.day<p.day AND b.complete
            )
            ORDER BY id
        """, (day,))
        return [json.loads(paper) for paper, in rows]

    def score(self, identifier, signature, source):
        row = self.db.execute("""
            SELECT assessment FROM evaluations
            WHERE id=? AND signature=? AND source=?
        """, (identifier, signature, source)).fetchone()
        return json.loads(row[0]) if row else None

    def save_score(self, identifier, signature, source, assessment, seconds):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO evaluations "
                            "VALUES(?,?,?,?,?)",
                            (identifier, signature, source,
                             json.dumps(assessment), seconds))

    def finish(self, day, records):
        with self.db:
            self.db.execute("DELETE FROM recommendations WHERE day=?", (day,))
            self.db.executemany(
                "INSERT OR IGNORE INTO recommendations VALUES(?,?,?)",
                [(entry["id"], day, json.dumps(entry)) for entry in records])
            self.db.execute("UPDATE batches SET complete=1 WHERE day=?",
                            (day,))

    def recommendations(self, cutoff):
        rows = self.db.execute("""
            SELECT recommendation FROM recommendations WHERE day>=?
            ORDER BY day DESC, rowid
        """, (cutoff,))
        return [json.loads(record) for record, in rows]
