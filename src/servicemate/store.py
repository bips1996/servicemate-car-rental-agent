"""SQLite persistence and synthetic demonstration records."""
import sqlite3


def connect(path: str) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def initialize(db: sqlite3.Connection) -> None:
    db.executescript("""
    CREATE TABLE IF NOT EXISTS customers (
      customer_id TEXT PRIMARY KEY, display_name TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS vehicles (
      vehicle_id TEXT PRIMARY KEY, vehicle_class TEXT NOT NULL,
      location TEXT NOT NULL, available INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE IF NOT EXISTS reservations (
      reservation_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers,
      vehicle_id TEXT NOT NULL REFERENCES vehicles, pickup_date TEXT NOT NULL,
      return_date TEXT NOT NULL, status TEXT NOT NULL, created_key TEXT UNIQUE NOT NULL,
      cancellation_fee_cents INTEGER
    );
    CREATE TABLE IF NOT EXISTS tasks (
      task_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers,
      state_json TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS memories (
      customer_id TEXT NOT NULL REFERENCES customers, fact_key TEXT NOT NULL,
      fact_value TEXT NOT NULL, consented INTEGER NOT NULL,
      PRIMARY KEY(customer_id, fact_key)
    );
    """)
    db.commit()


def seed_demo(db: sqlite3.Connection) -> None:
    db.executemany("INSERT OR IGNORE INTO customers VALUES (?, ?)", [
        ("C100", "Asha Demo"), ("C200", "Ravi Demo")])
    db.executemany("INSERT OR IGNORE INTO vehicles VALUES (?, ?, ?, 1)", [
        ("V101", "compact", "Pune"), ("V102", "compact", "Pune"),
        ("V201", "SUV", "Mumbai")])
    db.commit()
