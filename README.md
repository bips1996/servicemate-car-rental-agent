# ServiceMate — Group 132, V25

Car-rental service assistant prototype for the Conversational AI group assignment.

**Assigned variant:** V25 — Car rental with changing rules (Group 132).

## Current status

This local prototype uses Python's standard library, SQLite, and an OpenAI-compatible adapter to local Ollama models. It demonstrates dated cancellation rules, customer-scoped reservation tools, explicit confirmation, duplicate protection, consent-scoped memory, safe fallback, and a deterministic offline extraction baseline. All booking fixtures and policy amounts are synthetic.

## Run

Requires Python 3.9 or newer.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m servicemate.cli --db data/servicemate.sqlite --seed --session-date 2026-11-20 --text "What is the cancellation fee?"
```

All sample people, vehicles, reservations, and policy amounts are synthetic assignment fixtures. `data/` contains local run summaries and privacy-filtered logs; see `docs/benchmark_report.md` for measured results and limits.

For the no-key local model setup, install Ollama, download `llama3.2:3b` (or `qwen3:4b`), and start its local server. On the current Mac installation, the executable is `/Applications/Ollama.app/Contents/Resources/ollama`; on other systems use the Ollama command installed for that platform. Set `LLM_BASE_URL=http://127.0.0.1:11434`, `LLM_MODEL=llama3.2:3b`, and `LLM_API_KEY=ollama`, then add `--llm` to the CLI command. A booking produces a confirmation-required response first. Re-run with `--confirm` and the same text to commit the pending booking. Model comparisons use the fixed cases in `data/model_benchmark.json` and `scripts/compare_models.py`; zero-shot vs few-shot prompt comparison uses `scripts/compare_prompts.py`. The selected prompt is `prompts/system_v3.txt`. Benchmark scripts write summaries and append metadata without logging user text or customer IDs.

## Reproduce the local evaluation

```sh
PYTHONPYCACHEPREFIX=/private/tmp/servicemate-pycache python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 scripts/evaluate_local.py
PYTHONPATH=src python3 scripts/compare_booking_strategies.py
PYTHONPATH=src MODEL_A_BASE_URL=http://127.0.0.1:11434 MODEL_A_MODEL=qwen3:4b MODEL_A_API_KEY=ollama MODEL_B_BASE_URL=http://127.0.0.1:11434 MODEL_B_MODEL=llama3.2:3b MODEL_B_API_KEY=ollama python3 scripts/compare_models.py
PYTHONPATH=src MODEL_A_BASE_URL=http://127.0.0.1:11434 MODEL_A_MODEL=llama3.2:3b MODEL_A_API_KEY=ollama MODEL_B_BASE_URL=http://127.0.0.1:11434 MODEL_B_MODEL=llama3.2:3b MODEL_B_API_KEY=ollama python3 scripts/compare_prompts.py
```

The last command compares prompt variants against one model. Short-term context, long-term memory, optimization, workload estimate, and deterministic extraction have separate scripts under `scripts/`. See `docs/benchmark_report.md` for measured local results and limitations.

## V25 policy fixture

For reproducible boundary tests, this prototype defines a synthetic policy change effective **2026-11-20**: cancellation fee is ₹500 before that date and ₹800 on or after that date. This is an assignment fixture, not a real rental company's policy. `rules.py` selects a policy using the explicit session date.

## Repository map

- `src/servicemate/rules.py`: effective-dated rule lookup.
- `src/servicemate/store.py`: SQLite schema and seed data.
- `src/servicemate/tools.py`: validated read/write tools, confirmation, and idempotency.
- `src/servicemate/service.py`: tool orchestration, persisted task state, confirmation, and business checks.
- `src/servicemate/llm.py`: Ollama-compatible JSON structured extraction adapter.
- `src/servicemate/schema.py`: structured output and date/business validation.
- `src/servicemate/memory.py`: synthetic customer memory with consent, update, and forget operations.
- `src/servicemate/cli.py`: local demonstration entry point.
- `tests/`: policy boundary and tool safety checks.
- `data/test_plan.json`: 31 fixed synthetic evaluation cases spanning the required categories.
- `data/model_benchmark.json`: fixed paired model and prompting benchmark cases.
- `scripts/`: local rule benchmark and two-model / two-prompt benchmark runners.
- `data/final_local_run.jsonl`: privacy-filtered model-backed booking and confirmation demonstration.
- `prompts/system_v1.txt` and `system_v3.txt`: baseline and selected targeted few-shot prompt.

## Before final submission

The local pilot is complete, but the assignment's final evaluation must still be repeated in BITS Prayogshala. Record model identifiers, versions, settings, token counts, latency, tool calls, and outcomes there. Also add verified individual contribution evidence, required screenshots, and a demo video before final submission. The course brief deadline shown in the supplied document is 2026-11-28; confirm whether a late submission or extension is available.
