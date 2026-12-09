#!/usr/bin/env python3
"""Compare zero-shot and few-shot prompt variants on the same cases with MODEL_A."""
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


def evaluate(prompt_name, cases, base, model, key, run_id):
    rows=[]
    prompt_path=ROOT / "prompts" / (prompt_name + ".txt")
    for case in cases:
        expected=case["expected"]
        try:
            actual, usage=extract_with_model(case["input"], base_url=base, model=model, api_key=key,
                prompt_path=str(prompt_path), log_path=str(ROOT / "data/final_run.jsonl"),
                case_id=case["id"], run_id=run_id)
            compared=[f for f in FIELDS if f in expected]
            category="missing_details" if case["id"] in {"M06","M11"} else (
                "multiple_asks" if case["id"] in {"M07","M09"} else "standard")
            row={"case_id":case["id"], "category":category, "valid":True,
                "intent_correct":actual.get("intent")==expected.get("intent"),
                "slot_correct":sum(actual.get(f)==expected[f] for f in compared),
                "slot_total":len(compared), **usage}
            rows.append(row)
        except ModelCallError as exc:
            usage=getattr(exc,"usage",{})
            category="missing_details" if case["id"] in {"M06","M11"} else (
                "multiple_asks" if case["id"] in {"M07","M09"} else "standard")
            row={"case_id":case["id"], "category":category, "valid":False, "intent_correct":False,
                         "slot_correct":0, "slot_total":len([f for f in FIELDS if f in expected]),
                         "model_id":model, "input_tokens":usage.get("input_tokens"),
                         "output_tokens":usage.get("output_tokens"),"latency_ms":usage.get("latency_ms")}
            rows.append(row)
        append_event(str(ROOT / "data/final_run.jsonl"), run_id=run_id,
                     case_id=case["id"], event="benchmark_case", component="benchmark",
                     model_id=model, prompt_version=prompt_name, valid_output=row["valid"],
                     intent_correct=row["intent_correct"], field_correct=row["slot_correct"],
                     field_total=row["slot_total"], result_code="scored")
    missing=[r for r in rows if r["category"]=="missing_details"]
    multiple=[r for r in rows if r["category"]=="multiple_asks"]
    return {"prompt":prompt_name, "valid_output_rate":sum(r["valid"] for r in rows)/len(rows),
            "intent_accuracy":sum(r["intent_correct"] for r in rows)/len(rows),
            "missing_detail_intent_accuracy":sum(r["intent_correct"] for r in missing)/len(missing),
            "multiple_ask_intent_accuracy":sum(r["intent_correct"] for r in multiple)/len(multiple),
            "slot_accuracy":sum(r["slot_correct"] for r in rows)/sum(r["slot_total"] for r in rows),
            "avg_latency_ms":sum(r["latency_ms"] or 0 for r in rows)/len(rows),
            "input_tokens":sum(r["input_tokens"] or 0 for r in rows),
            "output_tokens":sum(r["output_tokens"] or 0 for r in rows), "cases":rows}


def main():
    base=os.getenv("MODEL_A_BASE_URL", os.getenv("LLM_BASE_URL", ""))
    model=os.getenv("MODEL_A_MODEL", os.getenv("LLM_MODEL", ""))
    key=os.getenv("MODEL_A_API_KEY", os.getenv("LLM_API_KEY", ""))
    if not base or not model:
        raise SystemExit("Set MODEL_A_BASE_URL and MODEL_A_MODEL")
    cases=json.loads((ROOT/"data/model_benchmark.json").read_text(encoding="utf-8"))["cases"]
    second_prompt=os.getenv("PROMPT_B", "system_v2")
    prompt_material=(ROOT/"prompts/system_v1.txt").read_text(encoding="utf-8") + \
                    (ROOT/"prompts"/(second_prompt+".txt")).read_text(encoding="utf-8")
    run_id="prompt-compare-"+hashlib.sha256(prompt_material.encode("utf-8")).hexdigest()[:10]
    result={"benchmark":"zero-shot vs few-shot, paired fixed cases, temperature 0.0", "model_id":model,
            "approaches":[evaluate("system_v1",cases,base,model,key,run_id),
                          evaluate(second_prompt,cases,base,model,key,run_id)]}
    path=ROOT/("data/prompt_benchmark_results_"+second_prompt+".json")
    path.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))
    print("Saved summary to",path)


if __name__ == "__main__":
    main()
