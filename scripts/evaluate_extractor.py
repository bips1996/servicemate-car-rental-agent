#!/usr/bin/env python3
"""Score the deterministic local extraction baseline on frozen structured cases."""
import json
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from servicemate.local_model import extract
from servicemate.schema import validate_extraction, OutputValidationError
from servicemate.runlog import append_event

def main():
    cases=json.loads((ROOT/"data/model_benchmark.json").read_text(encoding="utf-8"))["cases"]
    results=[]
    for case in cases:
        expected=case["expected"]
        actual=extract(case["input"])
        try:
            validate_extraction(actual)
            valid=True
        except OutputValidationError:
            valid=False
        fields=list(expected)
        correct=sum(actual.get(f)==expected[f] for f in fields)
        category="missing_details" if case["id"] in {"M06","M11"} else (
            "multiple_asks" if case["id"] in {"M07","M09"} else "standard")
        results.append({"case_id":case["id"],"category":category,"valid":valid,
            "intent_correct":actual.get("intent")==expected.get("intent"),
            "fields_correct":correct,"fields_total":len(fields),
            "actual":actual,"expected":expected})
        append_event(str(ROOT/"data/final_run.jsonl"), run_id="local-parser-v1",
            case_id=case["id"], event="benchmark_case", component="local_parser",
            model_id="deterministic-parser", category=category, valid_output=valid,
            intent_correct=actual.get("intent")==expected.get("intent"),
            field_correct=correct, field_total=len(fields), result_code="scored")
    total_fields=sum(r["fields_total"] for r in results)
    summary={"benchmark":"deterministic offline parser; not an LLM",
        "n":len(results),"valid_output_rate":sum(r["valid"] for r in results)/len(results),
        "intent_accuracy":sum(r["intent_correct"] for r in results)/len(results),
        "field_accuracy":sum(r["fields_correct"] for r in results)/total_fields,
        "missing_detail_intent_accuracy":sum(r["intent_correct"] for r in results if r["category"]=="missing_details")/2,
        "multiple_ask_intent_accuracy":sum(r["intent_correct"] for r in results if r["category"]=="multiple_asks")/2,
        "results":results}
    out=ROOT/"data/local_extractor_benchmark_results.json"
    out.write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))
    print("Saved summary to",out)

if __name__=="__main__":
    main()
