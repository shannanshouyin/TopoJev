# API response compatibility fix — 2026-12-15

Only benchmarks/planner.py runtime code changes relative to completion-review r2.
Navigation, movement checks, skill2.0, completion-review verdicts/prompts/budgets,
scoring and model settings are unchanged (hashes in the accompanying JSON).

Select assistant final_answer messages when present; otherwise select unphased
assistant messages. Join output_text parts within each message, never across
messages. Identical selected JSON objects are deduplicated. Conflicting answers,
missing final output, malformed JSON and schema-validation failures are rejected.
A malformed final message never falls back to commentary. Existing validators
still apply; no action is fabricated or repaired by substring extraction.

Response format/completion failures allow three failed attempts at most per
logical request (initial attempt plus two retries, delays 1 and 2 seconds).
The identical payload is resent. All attempts retain response logs and usage.
Existing network/408/425/429/5xx waiting behavior is unchanged. Model mismatch
and other HTTP errors, including 401/403, still fail immediately. Exhausting
format retries still propagates an operational error: this patch does not add
an episode-skip policy or modify navigation/review behavior.

The new evaluation starts with zero imported results and uses one frozen version
for all 100 episode IDs. Historical results remain separate.
