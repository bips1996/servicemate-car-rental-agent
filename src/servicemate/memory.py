"""Consent-based, customer-scoped synthetic preference memory."""
ALLOWED_KEYS = {"preferred_vehicle_class", "preferred_pickup_city", "important_past_event"}


def remember(db, customer_id: str, key: str, value: str, *, consent: bool) -> None:
    if not consent:
        raise ValueError("Explicit consent is required before saving a preference")
    if key not in ALLOWED_KEYS:
        raise ValueError("Unsupported memory key")
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise ValueError("Memory value must be a non-empty string of at most 160 characters")
    db.execute("""INSERT INTO memories VALUES (?,?,?,1)
      ON CONFLICT(customer_id,fact_key) DO UPDATE SET fact_value=excluded.fact_value, consented=1""",
      (customer_id, key, value))
    db.commit()


def recall(db, customer_id: str) -> dict[str, str]:
    return {r["fact_key"]: r["fact_value"] for r in db.execute(
        "SELECT fact_key,fact_value FROM memories WHERE customer_id=? AND consented=1 ORDER BY fact_key", (customer_id,))}


def forget(db, customer_id: str, key: str) -> None:
    if key not in ALLOWED_KEYS:
        raise ValueError("Unsupported memory key")
    db.execute("DELETE FROM memories WHERE customer_id=? AND fact_key=?", (customer_id, key))
    db.commit()
