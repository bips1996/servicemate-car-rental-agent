"""Database-backed tools with ownership, confirmation, and duplicate checks."""
from datetime import date
from .rules import cancellation_policy


class ToolError(Exception):
    pass


def check_availability(db, customer_id: str, vehicle_class: str, location: str,
                       pickup_date: str, return_date: str) -> list[dict]:
    if not db.execute("SELECT 1 FROM customers WHERE customer_id=?", (customer_id,)).fetchone():
        raise ToolError("Unknown customer")
    try:
        start, end = date.fromisoformat(pickup_date), date.fromisoformat(return_date)
    except ValueError as exc:
        raise ToolError("Dates must use YYYY-MM-DD") from exc
    if end <= start:
        raise ToolError("Return date must be after pickup date")
    rows = db.execute("""SELECT v.vehicle_id FROM vehicles v
      WHERE v.vehicle_class=? AND v.location=? AND v.available=1
      AND NOT EXISTS (SELECT 1 FROM reservations r WHERE r.vehicle_id=v.vehicle_id
        AND r.status='confirmed' AND r.pickup_date < ? AND r.return_date > ?)
      ORDER BY v.vehicle_id""", (vehicle_class, location, return_date, pickup_date)).fetchall()
    return [dict(r) for r in rows]


def create_reservation(db, *, customer_id: str, vehicle_id: str, pickup_date: str,
                       return_date: str, confirmed: bool, idempotency_key: str) -> dict:
    if not confirmed:
        raise ToolError("Customer confirmation is required before booking")
    if not idempotency_key.strip():
        raise ToolError("An idempotency key is required")
    existing = db.execute("SELECT * FROM reservations WHERE created_key=?", (idempotency_key,)).fetchone()
    if existing:
        if existing["customer_id"] != customer_id:
            raise ToolError("Idempotency key belongs to another customer")
        if (existing["vehicle_id"] != vehicle_id or existing["pickup_date"] != pickup_date or
                existing["return_date"] != return_date):
            raise ToolError("Idempotency key was already used for a different booking")
        return {**dict(existing), "duplicate": True}
    available = check_availability(db, customer_id,
        db.execute("SELECT vehicle_class FROM vehicles WHERE vehicle_id=?", (vehicle_id,)).fetchone()[0]
        if db.execute("SELECT 1 FROM vehicles WHERE vehicle_id=?", (vehicle_id,)).fetchone() else "",
        db.execute("SELECT location FROM vehicles WHERE vehicle_id=?", (vehicle_id,)).fetchone()[0]
        if db.execute("SELECT 1 FROM vehicles WHERE vehicle_id=?", (vehicle_id,)).fetchone() else "",
        pickup_date, return_date)
    if not any(v["vehicle_id"] == vehicle_id for v in available):
        raise ToolError("Vehicle is unknown or unavailable for those dates")
    rid = "R" + idempotency_key.replace("-", "")[:12].upper()
    db.execute("""INSERT INTO reservations(reservation_id,customer_id,vehicle_id,pickup_date,
      return_date,status,created_key) VALUES (?,?,?,?,?,'confirmed',?)""",
      (rid, customer_id, vehicle_id, pickup_date, return_date, idempotency_key))
    db.commit()
    return dict(db.execute("SELECT * FROM reservations WHERE reservation_id=?", (rid,)).fetchone())


def cancel_reservation(db, *, customer_id: str, reservation_id: str, confirmed: bool,
                       session_date: date) -> dict:
    row = db.execute("SELECT * FROM reservations WHERE reservation_id=?", (reservation_id,)).fetchone()
    if not row or row["customer_id"] != customer_id:
        raise ToolError("Reservation not found for this customer")
    if row["status"] == "cancelled":
        return {**dict(row), "duplicate": True}
    if not confirmed:
        raise ToolError("Customer confirmation is required before cancellation")
    policy = cancellation_policy(session_date)
    db.execute("UPDATE reservations SET status='cancelled', cancellation_fee_cents=? WHERE reservation_id=?",
               (policy.fee_cents, reservation_id))
    db.commit()
    result = dict(db.execute("SELECT * FROM reservations WHERE reservation_id=?", (reservation_id,)).fetchone())
    result["policy_id"] = policy.policy_id
    return result
