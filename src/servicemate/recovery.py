"""Fail-closed extraction recovery: one local parser fallback, then ask to rephrase."""
from .llm import ModelCallError
from .local_model import extract
from .schema import validate_extraction, OutputValidationError


def extract_with_recovery(text, model_call):
    try:
        result, usage = model_call(text)
        return result, "model", usage
    except ModelCallError:
        fallback = extract(text)
        try:
            validate_extraction(fallback)
        except OutputValidationError:
            return None, "rephrase", None
        if fallback.get("intent") == "unknown":
            return None, "rephrase", None
        return fallback, "local_fallback", None
