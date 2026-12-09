#!/usr/bin/env python3
"""Paired two-endpoint structured-extraction benchmark; requires configured models."""
import json
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from servicemate.llm import extract_with_model, ModelCallError
from servicemate.runlog import append_event

FIELDS = ("intent", "secondary_intents", "pickup_date", "return_date", "location",
          "vehicle_class", "vehicle_id", "reservation_id", "out_of_scope")


def one_model(label, cases, prompt_name, run_id):
    prefix = "MODEL_" + label + "_"
    base = os.getenv(prefix + "BASE_URL", os.getenv("LLM_BASE_URL", ""))
    model = os.getenv(prefix + "MODEL", "")
    key = os.getenv(prefix + "API_KEY", os.getenv("LLM_API_KEY", ""))
    if not base or not model:
        raise SystemExit("Set %sBASE_URL and %sMODEL for both model endpoints" % (prefix, prefix))
    rows = []
    for case in cases:
        try:
            actual, usage = extract_with_model(case["input"], base_url=base, model=model,
                api_key=key, prompt_path=str(ROOT / "prompts"/(prompt_name+".txt")),
                log_path=str(ROOT / "data/final_run.jsonl"), case_id=case["id"], run_id=run_id)
            expected = case["expected"]
            compared = [f for f in FIELDS if f in expected]
            exact = sum(actual.get(f) == expected[f] for f in compared)
            category = "missing_details" if case["id"] in {"M06","M11"} else (
                "multiple_asks" if case["id"] in {"M07","M09"} else "standard")
            row={"case_id":case["id"], "category":category, "valid_output":True,
                         "field_correct":exact, "field_total":len(compared),
                         "intent_correct":actual.get("intent") == expected.get("intent"),
                         "hard_case":category != "standard", **usage}
            rows.append(row)
        except ModelCallError as exc:
            usage=getattr(exc,"usage",{})
            row={"case_id":case["id"], "valid_output":False,
                         "field_correct":0, "field_total":len([f for f in FIELDS if f in case["expected"]]),
                         "intent_correct":False, "category":"missing_details" if case["id"] in {"M06","M11"} else ("multiple_asks" if case["id"] in {"M07","M09"} else "standard"),
                         "hard_case":case["id"] in {"M06","M07","M09","M11"},
                         "model_id":model, "input_tokens":usage.get("input_tokens"),
                         "output_tokens":usage.get("output_tokens"), "latency_ms":usage.get("latency_ms")}
            rows.append(row)
        append_event(str(ROOT / "data/final_run.jsonl"), run_id=run_id,
                     case_id=case["id"], event="benchmark_case", component="benchmark",
                     model_id=model, prompt_version=prompt_name, category=row["category"], valid_output=row["valid_output"],
                     intent_correct=row["intent_correct"], field_correct=row["field_correct"],
                     field_total=row["field_total"], result_code="scored")
    valid = sum(r["valid_output"] for r in rows)
    fields_correct = sum(r["field_correct"] for r in rows)
    fields_total = sum(r["field_total"] for r in rows)
    hard = [r for r in rows if r["hard_case"]]
    missing = [r for r in rows if r["category"] == "missing_details"]
    multiple = [r for r in rows if r["category"] == "multiple_asks"]
    return {"model_id":model, "n":len(rows), "valid_output_rate":valid/len(rows),
            "intent_accuracy":sum(r["intent_correct"] for r in rows)/len(rows),
            "slot_accuracy":fields_correct/fields_total if fields_total else None,
            "hard_case_intent_accuracy":sum(r["intent_correct"] for r in hard)/len(hard),
            "missing_detail_intent_accuracy":sum(r["intent_correct"] for r in missing)/len(missing),
            "multiple_ask_intent_accuracy":sum(r["intent_correct"] for r in multiple)/len(multiple),
            "avg_latency_ms":sum(r["latency_ms"] or 0 for r in rows)/len(rows),
            "input_tokens":sum(r["input_tokens"] or 0 for r in rows),
            "output_tokens":sum(r["output_tokens"] or 0 for r in rows), "cases":rows}


def main():
    dataset = json.loads((ROOT / "data/model_benchmark.json").read_text(encoding="utf-8"))
    prompt_name=os.getenv("PROMPT_VERSION", "system_v3")
    prompt_text=(ROOT/"prompts"/(prompt_name+".txt")).read_text(encoding="utf-8")
    run_id="model-compare-"+hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()[:10]
    result = {"benchmark":"paired structured extraction; fixed synthetic set; prompt "+prompt_name,
              "temperature":0.0, "models":[one_model("A", dataset["cases"],prompt_name,run_id),
                                               one_model("B", dataset["cases"],prompt_name,run_id)]}
    target = ROOT / "data/model_benchmark_results.json"
    target.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    print("Saved summary to", target)


if __name__ == "__main__":
    main()
