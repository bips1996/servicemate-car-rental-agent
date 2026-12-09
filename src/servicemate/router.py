"""Narrow deterministic fast path for unambiguous cancellation-fee questions."""
import re


def simple_fee_query(text):
    lower = text.lower()
    if not re.search(r"\bcancellation fee\b", lower):
        return False
    action_or_context = ("reservation", "booking", "book ", "available", "availability",
                         "car in", "pickup", "return date", "cancel r-")
    action_word = re.search(r"\b(find|check|book|reserve|cancel)\b", lower)
    return not action_word and not any(term in lower for term in action_or_context)
