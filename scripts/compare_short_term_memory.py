#!/usr/bin/env python3
"""Compare full transcript, one-turn window, and compact slot-state context."""
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from servicemate.llm import extract_with_model, ModelCallError
from servicemate.runlog import append_event

FIELDS=("intent","secondary_intents","pickup_date","return_date","location","vehicle_class","reservation_id")

def main():
    base=os.getenv("MODEL_A_BASE_URL",os.getenv("LLM_BASE_URL",""))
    model=os.getenv("MODEL_A_MODEL",os.getenv("LLM_MODEL",""))
    key=os.getenv("MODEL_A_API_KEY",os.getenv("LLM_API_KEY",""))
    if not base or not model: raise SystemExit("Set MODEL_A_BASE_URL and MODEL_A_MODEL")
    cases=json.loads((ROOT/"data/short_term_memory_cases.json").read_text(encoding="utf-8"))["cases"]
    run_id="short-memory-v2-"+hashlib.sha256(model.encode("utf-8")).hexdigest()[:8]
    results=[]
    for method,field in (("full_transcript","full_transcript"),("last_turn_window","last_turn"),("structured_slot_state","slot_state")):
        rows=[]
        for case in cases:
            try:
                actual,usage=extract_with_model(case[field],base_url=base,model=model,api_key=key,
                    prompt_path=str(ROOT/"prompts/system_v3.txt"),log_path=str(ROOT/"data/final_run.jsonl"),
                    case_id=case["id"],run_id=run_id)
                expected=case["expected"]
                compared=[f for f in FIELDS if f in expected]
                correct=sum(actual.get(f)==expected[f] for f in compared)
                row={"case_id":case["id"],"valid":True,"intent_correct":actual.get("intent")==expected.get("intent"),
                     "field_correct":correct,"field_total":len(compared),**usage}
            except ModelCallError as exc:
                usage=getattr(exc,"usage",{})
                expected=case["expected"]
                row={"case_id":case["id"],"valid":False,"intent_correct":False,"field_correct":0,
                     "field_total":len([f for f in FIELDS if f in expected]),"model_id":model,
                     "input_tokens":usage.get("input_tokens"),"output_tokens":usage.get("output_tokens"),
                     "latency_ms":usage.get("latency_ms")}
            rows.append(row)
            append_event(str(ROOT/"data/final_run.jsonl"),run_id=run_id,case_id=case["id"],
                event="memory_strategy_case",component="memory_benchmark",model_id=model,
                prompt_version=method,valid_output=row["valid"],intent_correct=row["intent_correct"],
                field_correct=row["field_correct"],field_total=row["field_total"],result_code="scored")
        fields_total=sum(r["field_total"] for r in rows)
        results.append({"strategy":method,"valid_output_rate":sum(r["valid"] for r in rows)/len(rows),
            "intent_accuracy":sum(r["intent_correct"] for r in rows)/len(rows),
            "slot_accuracy":sum(r["field_correct"] for r in rows)/fields_total,
            "input_tokens":sum(r["input_tokens"] or 0 for r in rows),
            "output_tokens":sum(r["output_tokens"] or 0 for r in rows),
            "avg_latency_ms":sum(r["latency_ms"] or 0 for r in rows)/len(rows),"cases":rows})
    summary={"benchmark":"first-session short-term context strategies","model_id":model,
             "prompt":"system_v3","n":len(cases),"strategies":results}
    out=ROOT/"data/short_term_memory_results.json"
    out.write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2)); print("Saved to",out)

if __name__=="__main__": main()
