# Structured task representation

When the host enables `skill_mode=structured`, use its task_representation object
instead of requesting the full rule catalog. It contains the literal instruction
clauses, previous active clause, progress and endpoint assessments, available
observation/execution evidence IDs, and at most two instruction-bound constraints.

Update the active clause and progress using the current observation. Distinguish
plans from observed completion; neither waypoint arrival nor partial movement alone
settles whether a semantic event occurred. Revise previous assessments if necessary.
Use only supplied evidence IDs. A satisfied semantic clause needs observation
evidence, not just a commanded action or a reached waypoint. Goal status describes
the instructed endpoint and does not replace the benchmark's success measure.

The host's structured response schema includes task_state alongside action and
node_id. Supply both in the same decision; no separate reflection call is required.
Only use this schema when the host explicitly requests it. Otherwise preserve its
normal action schema. If a constraint does not apply, use none and follow the full
current instruction. An unmatched rule is not a reason to stop navigation.
