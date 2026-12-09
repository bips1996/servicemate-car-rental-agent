#!/usr/bin/env python3
"""Measure model bypass for deterministic cancellation-fee questions."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from servicemate.llm import extract_with_model
from servicemate.router import simple_fee_query
from servicemate.service import handle_turn
from servicemate.store import connect, initialize, seed_demo
from servicemate.runlog import append_event


def main():
    text="What is the cancellation fee today?"
    session_date="2026-11-20"
    base=os.getenv("MODEL_A_BASE_URL",os.getenv("LLM_BASE_URL",""))
    model=os.getenv("MODEL_A_MODEL",os.getenv("LLM_MODEL",""))
    key=os.getenv("MODEL_A_API_KEY",os.getenv("LLM_API_KEY",""))
    if not base or not model:
        raise SystemExit("Set MODEL_A_BASE_URL and MODEL_A_MODEL")
    with tempfile.TemporaryDirectory() as tmp:
        db=connect(str(Path(tmp)/"eval.sqlite")); initialize(db); seed_demo(db)
        start=time.perf_counter()
        before,usage=extract_with_model(text,base_url=base,model=model,api_key=key,
            prompt_path=str(ROOT/"prompts/system_v3.txt"),log_path=str(ROOT/"data/final_run.jsonl"),
            case_id="OPT-01",run_id="optimization-v1",temperature=0.0)
        before_result=handle_turn(db,"C100",before,session_date,case_id="OPT-01",
            run_id="optimization-v1",log_path=str(ROOT/"data/final_run.jsonl"))
        before_ms=max(1,int((time.perf_counter()-start)*1000))

        start=time.perf_counter()
        if not simple_fee_query(text):
            raise SystemExit("Optimization fast-path did not recognize its fixed case")
        after={"intent":"fee","secondary_intents":[],"missing_fields":[],"out_of_scope":False}
        after_result=handle_turn(db,"C100",after,session_date,case_id="OPT-01",
            run_id="optimization-v1",log_path=str(ROOT/"data/final_run.jsonl"))
        after_ms=max(1,int((time.perf_counter()-start)*1000))
        equivalent=(before_result.get("status")==after_result.get("status") and
                    before_result.get("data")==after_result.get("data"))
        summary={"case_id":"OPT-01","model_id":model,"prompt":"system_v3",
            "before":{"input_tokens":usage["input_tokens"],"output_tokens":usage["output_tokens"],
                      "latency_ms":before_ms,"status":before_result["status"]},
            "after":{"input_tokens":0,"output_tokens":0,"latency_ms":after_ms,
                     "status":after_result["status"]},
            "quality_equivalent":equivalent,
            "input_tokens_saved":usage["input_tokens"],"output_tokens_saved":usage["output_tokens"],
            "latency_saved_ms":before_ms-after_ms,
            "scope":"clear cancellation-fee-only question; multi-intent/action requests bypass this route"}
        append_event(str(ROOT/"data/final_run.jsonl"),run_id="optimization-v1",case_id="OPT-01",
            event="optimization_compare",component="router",model_id=model,
            input_tokens=0,output_tokens=0,latency_ms=after_ms,
            result_code="quality_equal" if equivalent else "quality_changed")
        path=ROOT/"data/optimization_results.json"
        path.write_text(json.dumps(summary,indent=2),encoding="utf-8")
        print(json.dumps(summary,indent=2))
        if not equivalent:
            raise SystemExit(1)
        db.close()

if __name__=="__main__":
    main()
