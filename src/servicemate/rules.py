"""Effective-dated business rules for the V25 changing-rules challenge."""
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class CancellationPolicy:
    effective_from: date
    fee_cents: int
    policy_id: str


POLICIES = (
    CancellationPolicy(date(2026, 1, 1), 50_000, "cancel-2026-v1"),
    CancellationPolicy(date(2026, 11, 20), 80_000, "cancel-2026-v2"),
)


def cancellation_policy(session_date: date) -> CancellationPolicy:
    """Return the latest policy effective on session_date; reject dates before coverage."""
    eligible = [p for p in POLICIES if p.effective_from <= session_date]
    if not eligible:
        raise ValueError(f"No cancellation policy is defined for {session_date.isoformat()}")
    return max(eligible, key=lambda p: p.effective_from)
