#!/usr/bin/env python3
"""Project monthly local inference tokens and measured runtime from frozen benchmarks."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def main():
    bench=json.loads((ROOT/"data/model_benchmark_results.json").read_text(encoding="utf-8"))
    optimization=json.loads((ROOT/"data/optimization_results.json").read_text(encoding="utf-8"))
    model=next(m for m in bench["models"] if m["model_id"]=="llama3.2:3b")
    conversations_per_day=100
    model_turns_per_conversation=3
    days_per_month=30
    simple_fee_share=0.10
    monthly_calls=conversations_per_day*model_turns_per_conversation*days_per_month
    fee_calls=round(monthly_calls*simple_fee_share)
    in_avg=model["input_tokens"]/model["n"]
    out_avg=model["output_tokens"]/model["n"]
    fee=next(c for c in model["cases"] if c["case_id"]=="M03")
    before_in=round(in_avg*monthly_calls)
    before_out=round(out_avg*monthly_calls)
    after_in=before_in-fee_calls*fee["input_tokens"]
    after_out=before_out-fee_calls*fee["output_tokens"]
    mean_latency=model["avg_latency_ms"]
    direct_latency=optimization["after"]["latency_ms"]
    before_seconds=mean_latency*monthly_calls/1000
    after_seconds=(mean_latency*(monthly_calls-fee_calls)+direct_latency*fee_calls)/1000
    result={"model_id":model["model_id"],"workload_assumptions":{
        "conversations_per_day":conversations_per_day,
        "model_turns_per_conversation":model_turns_per_conversation,
        "days_per_month":days_per_month,"clear_fee_turn_share":simple_fee_share},
        "monthly_inference_calls_before":monthly_calls,"monthly_inference_calls_after":monthly_calls-fee_calls,
        "monthly_tokens_before":{"input":before_in,"output":before_out,"total":before_in+before_out},
        "monthly_tokens_after":{"input":after_in,"output":after_out,"total":after_in+after_out},
        "monthly_direct_model_charge_inr_before":0,
        "monthly_direct_model_charge_inr_after":0,
        "cost_assumption":"Local Ollama inference on already-owned hardware; no per-token API charge. Electricity, hardware depreciation, and setup time excluded.",
        "measured_model_latency_ms_per_call":mean_latency,
        "measured_fee_fast_path_latency_ms":direct_latency,
        "projected_model_time_hours_before":round(before_seconds/3600,3),
        "projected_model_time_hours_after":round(after_seconds/3600,3),
        "projected_model_time_saved_hours":round((before_seconds-after_seconds)/3600,3)}
    path=ROOT/"data/monthly_workload_estimate.json"
    path.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(json.dumps(result,indent=2))
    print("Saved estimate to",path)

if __name__=="__main__":
    main()
