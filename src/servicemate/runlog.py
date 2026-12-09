"""Append-only JSONL event logging with a privacy-safe field allowlist."""
import json
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_FIELDS = {
    "run_id", "case_id", "event", "component", "model_id", "prompt_version",
    "input_tokens", "output_tokens", "latency_ms", "tool_name", "tool_status",
    "policy_id", "session_date", "result_code", "attempt", "framework_version",
    "category", "valid_output", "intent_correct", "field_correct", "field_total"
}


def append_event(path: str, **event) -> None:
    """Append one event; unknown fields are dropped to avoid logging user text or PII."""
    record = {k: v for k, v in event.items() if k in ALLOWED_FIELDS}
    record["timestamp_utc"] = datetime.now(timezone.utc).isoformat()
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
