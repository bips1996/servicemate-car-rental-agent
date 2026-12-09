"""Small deterministic orchestration baseline with persisted task state."""
import json
from typing import Optional


def save_task(db, task_id: str, customer_id: str, state: dict) -> None:
    db.execute("""INSERT INTO tasks(task_id,customer_id,state_json) VALUES (?,?,?)
      ON CONFLICT(task_id) DO UPDATE SET state_json=excluded.state_json,
      updated_at=CURRENT_TIMESTAMP""", (task_id, customer_id, json.dumps(state, sort_keys=True)))
    db.commit()


def load_task(db, task_id: str, customer_id: str) -> Optional[dict]:
    row = db.execute("SELECT state_json FROM tasks WHERE task_id=? AND customer_id=?",
                     (task_id, customer_id)).fetchone()
    return json.loads(row["state_json"]) if row else None


def latest_open_detail_task(db, customer_id: str):
    """Return the newest task waiting for details, scoped to this customer."""
    rows = db.execute("SELECT task_id,state_json FROM tasks WHERE customer_id=? ORDER BY updated_at DESC",
                      (customer_id,)).fetchall()
    for row in rows:
        state = json.loads(row["state_json"])
        if state.get("status") == "awaiting_details":
            return row["task_id"], state
    return None, None


def latest_pending_task(db, customer_id: str):
    """Return the customer's newest awaiting-confirmation or awaiting-consent task."""
    rows = db.execute("SELECT task_id,state_json FROM tasks WHERE customer_id=? ORDER BY updated_at DESC",
                      (customer_id,)).fetchall()
    for row in rows:
        state = json.loads(row["state_json"])
        if state.get("status") in ("awaiting_confirmation", "awaiting_consent"):
            return row["task_id"], state
    return None, None
