# ServiceMate local benchmark report

**Group:** 132
**Variant:** V25 — car rental with changing rules
**Run date:** 2026-12-09 (local machine; Asia/Kolkata)
**Data:** synthetic customers, vehicles, reservations, and policy fixtures only

## Environment and method

The application runs on Python 3.9.6, SQLite, and Ollama 0.40.21 on macOS 27.0.1. Two locally installed Q4_K_M models were compared using the same targeted few-shot prompt (`prompts/system_v3.txt`), temperature 0, and 12 fixed synthetic extraction cases (`data/model_benchmark.json`). The model tags and Ollama IDs were `llama3.2:3b` (`a80c4f17acd5`) and `qwen3:4b` (`359d7dd4bcda`). Ollama reports 3.2B and 4.0B parameters respectively. The model benchmark records per-case latency and API-reported input/output tokens in `data/model_benchmark_results.json`.

This is a small local pilot, not a statistical or external-service evaluation. The measurements are from one machine, one run per case, and the Ollama model tags available at run time. Local hardware details and Prayogshala-specific measurements are not included, so these results describe only the measured local setup.

## Model comparison

| Model | Valid JSON | Intent accuracy | Slot accuracy | Hard-case intent | Mean latency | Input / output tokens |
|---|---:|---:|---:|---:|---:|---:|
| Llama 3.2 3B Q4_K_M | 12/12 (100%) | 12/12 (100%) | 44/47 (93.6%) | 4/4 (100%) | 713 ms | 5,480 / 714 |
| Qwen3 4B Q4_K_M | 12/12 (100%) | 11/12 (91.7%) | 45/47 (95.7%) | 4/4 (100%) | 1,612 ms | 5,603 / 1,103 |

For this pilot, Llama 3.2 3B is selected for the end-to-end demo because it had higher intent accuracy, lower mean latency, and lower token use. Qwen3 had one more correctly extracted slot. With only 12 cases, the differences are preliminary and do not establish general superiority.

## Prompt iteration

On the same 12 cases with Llama 3.2 3B, the zero-shot v1 prompt achieved 10/12 intents (83.3%) and 42/47 slots (89.4%), with 1,091 ms mean latency. Targeted few-shot v3 achieved 12/12 intents (100%) and 44/47 slots (93.6%), with 750 ms mean latency. It used more input tokens (5,480 vs 3,044) and fewer output tokens (714 vs 1,054). This supports v3 for this small fixed set; the result does not establish performance beyond it. Raw paired results are in `data/prompt_benchmark_results_system_v3.json`.

## Context and persistent memory

A four-case short-term context comparison measured structured slot state at 15/18 correct slots (83.3%) with valid output on all four cases. Full transcript context had 4/9 slots (44.4%) and valid output on 2/4. Last-turn-only had 1/18 slots (5.6%) and valid output on 3/4. Structured state preserved details best, though intent accuracy was only 2/4 in this four-case comparison. The application separately persists task slots in SQLite and merges them in code: each model turn excludes the prior raw transcript and keeps only the current English request plus required task data. An overlong current turn is rejected for shortening rather than silently truncated. See `data/short_term_memory_results.json`.

The long-term memory check used three fresh Python processes on three session dates. It verified persistence after restart, replacement of an updated fact, forgetting after restart, and customer isolation. These are functional checks, not model-accuracy measurements; results are in `data/long_term_memory_results.json`.

## Rules, safety, and end-to-end flow

The five policy checks passed: ₹500 before 2026-11-20, ₹800 on and after that effective date, correct boundary handling, and refusal when no policy history applies. These are synthetic V25 fixtures, not a real rental provider's terms.

A live local CLI flow was run with Llama 3.2 3B: it extracted a compact booking request, checked synthetic inventory, asked for confirmation, then on a separate `--confirm` invocation wrote and returned exactly one confirmed reservation. The transcript is intentionally not saved because it includes generated customer/reservation identifiers; aggregate model metadata is recorded in the workspace logs. A 32-check Python suite passed, including validation, ownership, confirmation, idempotency, restart continuation, policy changes, memory consent, and failure-safe responses.

The simple direct-tool baseline and the stateful stepwise flow were also compared on two booking cases: one available request and one request for a vehicle/location combination absent from the inventory. The baseline booked both requests because it did not validate the requested class and location before selecting a vehicle (1/2 expected outcomes); the stepwise flow returned the correct outcomes (2/2) and made no reservation for the unavailable request. The stepwise flow used two explicit tool actions on average versus one for the baseline, and added an availability quote before the write when an option existed. This small comparison is illustrative and limited to the two measured cases. Per-case results are in `data/booking_strategy_results.json`.

A response-quality review can assess task correctness, truthfulness about tool outcome, required policy and confirmation detail, and a clear next step on a 0–2 scale per criterion. No response-quality score is reported because this pilot did not include a scored output sample.

## Optimization and workload estimate

A clear fee-only request was routed directly to the rule table. In the measured Llama case this removed one model call: 448 input tokens and 50 output tokens, and reduced local latency from 585 ms to approximately 1 ms while returning the same answer and policy identifier.

A workload projection assumes 100 conversations/day, 3 model turns/conversation, 30 days/month, and 10% clear fee-only turns. Under those assumptions, model calls fall from 9,000 to 8,100/month and tokens from 4,645,500 to 4,197,300/month. The local-model direct charge is ₹0; electricity, hardware depreciation, and setup time are excluded. These are scenario estimates, not observed traffic or a hosted API cost estimate. See `data/optimization_results.json` and `data/monthly_workload_estimate.json`.

## Limitations

- Model and context evaluations use small fixed case sets and single runs, so results are descriptive rather than statistically conclusive.
- Measurements come from the local macOS setup and do not characterize other hardware or hosted model services.
- The workload projection depends on stated assumptions; it is not observed traffic.
- All policy values, customers, vehicles, reservations, and evaluation cases are synthetic fixtures.
