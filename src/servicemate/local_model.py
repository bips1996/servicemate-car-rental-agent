"""Offline deterministic extraction baseline (not an LLM)."""
import re


def extract(text):
    lower = text.lower()
    if any(phrase in lower for phrase in ("what do you remember", "remember about me", "do you remember")):
        return {"intent":"memory_recall", "secondary_intents":[], "missing_fields":[], "out_of_scope":False}
    if "forget" in lower:
        key = ("preferred_vehicle_class" if "vehicle" in lower or "car class" in lower else
               "preferred_pickup_city" if "city" in lower or "location" in lower else
               "important_past_event" if "event" in lower or "reservation" in lower else None)
        return {"intent":"memory_forget", "memory_key":key, "secondary_intents":[],
                "missing_fields":[], "out_of_scope":False}
    has_explicit_memory_request = "remember" in lower or "save my" in lower or "store my" in lower
    if "prefer" in lower and any(c in lower for c in ("compact", "suv", "sedan", "pune", "mumbai", "delhi")):
        klass = next((x for x in ("compact", "suv", "sedan") if x in lower), None)
        city = next((x.title() for x in ("pune", "mumbai", "delhi") if x in lower), None)
        key, value = (("preferred_vehicle_class", klass.upper() if klass == "suv" else klass)
                      if klass else ("preferred_pickup_city", city))
        return {"intent":"memory_remember", "memory_key":key, "memory_value":value,
                "memory_consent":has_explicit_memory_request, "secondary_intents":[],
                "missing_fields":[], "out_of_scope":False}
    if has_explicit_memory_request and any(x in lower for x in ("past event", "important event", "last reservation")):
        return {"intent":"memory_remember", "memory_key":"important_past_event", "memory_value":text[:160],
                "memory_consent":True, "secondary_intents":[], "missing_fields":[], "out_of_scope":False}
    dates = re.findall(r"\b20\d{2}-\d{2}-\d{2}\b", text)
    reservation = re.search(r"\bR(?:-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*|[A-Z0-9]*\d[A-Z0-9-]*)\b", text, re.I)
    vehicle = re.search(r"\bV\d+\b", text, re.I)
    has_fee = "fee" in lower
    has_availability = any(x in lower for x in ("available", "availability", "check car", "find a car")) or lower.startswith("find ")
    if any(x in lower for x in ("flight", "hotel", "train ticket")):
        intent = "out_of_scope"
    elif re.search(r"\bcancel(?:\s|$)", lower):
        intent = "cancellation"
    elif any(x in lower for x in ("book", "reserve", "rent me", "rent a", "need a rental", "need a car")):
        intent = "booking"
    elif has_availability:
        intent = "availability"
    elif has_fee:
        intent = "fee"
    else:
        intent = "unknown"
    vehicle_class = next((x for x in ("compact", "suv", "sedan") if x in lower), None)
    location = next((x.title() for x in ("pune", "mumbai", "delhi") if x in lower), None)
    return {
        "intent": intent,
        "pickup_date": dates[0] if dates else None,
        "return_date": dates[1] if len(dates) > 1 else None,
        "location": location,
        "vehicle_class": vehicle_class.upper() if vehicle_class == "suv" else vehicle_class,
        "vehicle_id": vehicle.group(0).upper() if vehicle else None,
        "reservation_id": reservation.group(0).upper() if reservation else None,
        "missing_fields": [],
        "out_of_scope": intent == "out_of_scope",
        "secondary_intents": ["fee"] if intent in ("availability", "cancellation") and has_fee else [],
    }
