"""Structured intent schema validation independent of any LLM provider."""
from datetime import date

INTENTS = {"availability", "booking", "cancellation", "fee", "out_of_scope", "unknown",
           "memory_remember", "memory_forget", "memory_recall"}
FIELDS = {"intent", "pickup_date", "return_date", "location", "vehicle_class",
          "vehicle_id", "reservation_id", "missing_fields", "out_of_scope", "secondary_intents",
          "memory_key", "memory_value", "memory_consent"}


class OutputValidationError(ValueError):
    pass


def validate_extraction(data):
    if not isinstance(data, dict):
        raise OutputValidationError("Model output must be a JSON object")
    extra = set(data) - FIELDS
    if extra:
        raise OutputValidationError("Unexpected fields: " + ", ".join(sorted(extra)))
    intent = data.get("intent")
    if intent not in INTENTS:
        raise OutputValidationError("intent is missing or unsupported")
    secondary = data.get("secondary_intents", [])
    if not isinstance(secondary, list) or not all(x in INTENTS for x in secondary):
        raise OutputValidationError("secondary_intents must be a list of supported intents")
    missing = data.get("missing_fields", [])
    if not isinstance(missing, list) or not all(isinstance(x, str) for x in missing):
        raise OutputValidationError("missing_fields must be a list of strings")
    for key in ("pickup_date", "return_date"):
        val = data.get(key)
        if val is not None:
            try:
                date.fromisoformat(val)
            except (TypeError, ValueError) as exc:
                raise OutputValidationError(key + " must use YYYY-MM-DD") from exc
    if data.get("pickup_date") and data.get("return_date"):
        if date.fromisoformat(data["return_date"]) <= date.fromisoformat(data["pickup_date"]):
            raise OutputValidationError("return_date must be after pickup_date")
    if "out_of_scope" in data and not isinstance(data["out_of_scope"], bool):
        raise OutputValidationError("out_of_scope must be boolean")
    if "memory_consent" in data and not isinstance(data["memory_consent"], bool):
        raise OutputValidationError("memory_consent must be boolean")
    return data
