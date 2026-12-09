# ServiceMate design notes (local prototype)

## Architecture

```mermaid
flowchart LR
  U[Customer] --> UI[src/servicemate/cli.py]
  UI --> R[src/servicemate/router.py<br/>clear fee lookup fast path]
  R -->|other requests| X[src/servicemate/llm.py<br/>local Ollama JSON extraction]
  X --> V[src/servicemate/schema.py<br/>structured checks]
  V --> C[src/servicemate/service.py<br/>conversation and action controller]
  C --> R[src/servicemate/rules.py<br/>effective-date selector]
  C --> T[src/servicemate/tools.py<br/>availability / booking / cancellation]
  T --> DB[(SQLite<br/>customers, vehicles, reservations)]
  C --> S[(SQLite tasks<br/>pending confirmation / restart state)]
  M[src/servicemate/memory.py<br/>consented customer facts] --> DB
  F[src/servicemate/local_model.py<br/>offline fallback parser] --> V
  C --> L[src/servicemate/runlog.py<br/>PII-filtered JSONL]
```

The primary local path uses an Ollama model to produce structured JSON; invalid or unavailable model output can fall back to the narrow deterministic parser, which does not call an LLM. SQLite keeps authoritative state outside the model. `service.py` validates structured intent, selects tools, saves pending confirmation state, and only reports an action after the database write succeeds. The simple fee-only route bypasses the model and reads the effective-dated rule directly.

## Context and state budget

The local model prompt uses a 3,000-token context budget with 400 tokens reserved for the response. The planned allocation is up to 700 tokens for system instructions, up to 1,900 tokens for the current English turn, and no raw transcript history in the model prompt. Each turn cuts the prior raw transcript and keeps only task slots, pending confirmation, and consented long-term facts in SQLite, merged by code. Overlong current turns are rejected with a request to split or shorten them. The character guard allows 5,700 English characters as an approximate upper bound; actual prompt-token counts are recorded from the inference response. The pilot prompts stayed below 500 input tokens. This English heuristic must be rechecked on the final Prayogshala workload.

## Orchestration choices

| Request | Pattern | Reason |
|---|---|---|
| Ask the cancellation fee | Direct workflow | A date lookup selects one policy; no planning loop is needed. |
| Ask for vehicle availability | Tool-routed workflow | One validated query returns inventory. |
| Book a car | Agent-style multi-step workflow | Availability, offer, confirmation, booking, and state verification are dependent steps. |
| Cancel a reservation | Agent-style multi-step workflow | Ownership check, date-valid fee disclosure, confirmation, cancellation, and verification are required. |
| Request a flight | Direct refusal | It is outside the service domain and must not invoke rental tools. |

## V25 rule fixture

The code uses synthetic fee versions: ₹500 effective from 2026-01-01 and ₹800 effective from 2026-11-20, inclusive. The session date determines the cancellation fee. No source-company policy was provided, so these values are fixtures for demonstrating effective-dated selection and must be labeled synthetic in the report.

## Current limitations to close before submission

- Repeat the local model comparison in BITS Prayogshala and report the environment-specific measurements.
- Capture required screenshots and demo video, and complete the individual contribution evidence from actual team work.
- Validate the group-number calculation with the method supplied by the course; the assignment brief only provides the group-to-variant table.
