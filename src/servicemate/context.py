"""Context budget policy for this English-only assignment prototype."""
CONTEXT_BUDGET_TOKENS = 3000
REPLY_RESERVE_TOKENS = 400
SYSTEM_PROMPT_BUDGET_TOKENS = 700
CURRENT_TURN_BUDGET_TOKENS = CONTEXT_BUDGET_TOKENS - REPLY_RESERVE_TOKENS - SYSTEM_PROMPT_BUDGET_TOKENS
# A conservative input guard for English text; actual prompt token counts are measured
# from the inference response and recorded in JSONL. State/history stays in SQLite.
MAX_USER_CHARS = CURRENT_TURN_BUDGET_TOKENS * 3


def within_input_guard(text):
    return isinstance(text, str) and len(text) <= MAX_USER_CHARS
