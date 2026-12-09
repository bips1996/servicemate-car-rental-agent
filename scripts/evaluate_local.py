#!/usr/bin/env python3
"""Validate the fixed plan and run the local effective-date policy benchmark."""
import json
import sys
from pathlib import Path
from datetime import date

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from servicemate.rules import cancellation_policy
from servicemate.runlog import append_event


def main():
    plan = json.loads((ROOT / "data/test_plan.json").read_text(encoding="utf-8"))
    cases = plan["cases"]
    categories = {c["category"] for c in cases}
    required = {"missing_details", "multiple_asks", "out_of_scope", "multi_step",
                "business_rule_refusal", "memory_restart", "memory_update", "memory_forget",
                "important_past_event", "changing_rule_before", "changing_rule_boundary",
                "changing_rule_after", "changing_rule_edge"}
    missing = sorted(required - categories)
    if len(cases) < 30 or missing:
        raise SystemExit("Test plan incomplete: %d cases; missing categories %s" % (len(cases), missing))

    mem_dates = [c["session_date"] for c in cases if c["id"] in {"MEM-03", "MEM-04", "MEM-05"}]
    if len(set(mem_dates)) != 3:
        raise SystemExit("Returning-customer memory sessions must use three different dates")

    rule_cases = [c for c in cases if c["id"].startswith("RULE-")]
    results = []
    for case in rule_cases:
        try:
            policy = cancellation_policy(date.fromisoformat(case["session_date"]))
            actual_policy, actual_fee = policy.policy_id, policy.fee_cents // 100
        except ValueError:
            actual_policy, actual_fee = None, None
        expected_policy = case.get("expected_policy")
        expected_fee = case.get("expected_fee_inr")
        if case["id"] == "RULE-04":
            passed = actual_policy is None
        else:
            passed = actual_policy == expected_policy and actual_fee == expected_fee
        results.append({"case_id": case["id"], "session_date": case["session_date"],
                        "expected_policy": expected_policy, "actual_policy": actual_policy,
                        "expected_fee_inr": expected_fee, "actual_fee_inr": actual_fee,
                        "passed": passed})
        append_event(str(ROOT / "data/final_run.jsonl"), run_id="local-policy-v1",
                     case_id=case["id"], event="policy_benchmark", component="rules",
                     policy_id=actual_policy, session_date=case["session_date"],
                     result_code="pass" if passed else "fail")
    passed = sum(bool(r["passed"]) for r in results)
    output = {"benchmark": "local effective-date rule selection; no LLM involved",
              "fixed_test_cases": len(cases), "policy_cases": len(results),
              "passed": passed, "accuracy": passed / len(results), "results": results}
    print(json.dumps(output, indent=2))
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
