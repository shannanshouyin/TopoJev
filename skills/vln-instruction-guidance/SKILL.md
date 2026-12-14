---
name: vln-instruction-guidance
description: Provide instruction interpretation and execution guidance for R2R/RxR vision-and-language navigation when a current route clause is ambiguous about transitions, landmark selection, progress, or endpoint relations. Use with current observations and execution history; physical movement failure alone does not justify applying a rule. Not an ObjectNav goal policy.
---

# VLN instruction guidance

Use this skill to resolve interpretation questions in the active navigation
instruction. It contains 18 conditional rules organized into four groups:
transitions, selection, progress, and endpoint checks. Select guidance using
the current instruction clause, observations, and measured execution history.

## Apply only to a grounded current question

Identify the current clause and the event or relation that is uncertain. Use
current observations and measured execution history to check progress; a requested
move is not proof it occurred. If the active clause or a rule's applicability is
unclear, gather evidence using the host's existing observation/inspection tools
when available. Otherwise retain the uncertainty and do not force a rule match.

Choose the relevant reference below. Read only the needed section, apply one
useful rule when its condition holds, and apply none when there is no match.
Do not infer a semantic question solely from a blocked or partial move. Such
receipts belong to the host's movement verification and replanning process.

## Structured host mode

When the harness explicitly supplies `task_representation`, follow
[the task-state interface](references/task-state.md). It binds skill constraints
to the current instruction and carries evidence-linked progress across decisions.

## Reference routing

- [Transitions](references/transitions.md): crossing before a turn; landing-linked
  turns; entering versus seeing a room; passing a landmark before a turn.
- [Selection](references/selection.md): ordinal counting origin; heading after
  reorientation; stairs as landmarks; relative side versus turn commands; joint
  landmark constraints; between-passages; approach versus traversal; onward doors.
- [Progress](references/progress.md): intermediate landmarks; stair-flight counts;
  segment-specific distance; successive turns separated by a transition.
- [Endpoint checks](references/endpoint-checks.md): final spatial relations and
  explicit facing requirements. Use only for the instruction's actual final clause.

## Navigation constraints

Ground all object identities, directions and route events in the CURRENT
instruction and observations. A rule supplies a checking procedure, not a new
landmark, waypoint, action direction or unseen route. Keep stated caveats and
required evidence when using a rule.

A matching rule never authorizes STOP by itself. Check the instruction's endpoint
against current evidence. Do not query evaluation goals, ground-truth paths,
success metrics, or training endpoints to decide what to do. Explicit facing
requirements are instruction constraints, not a change to the benchmark scorer.

Keep the host's legal action/node constraints, budgets and output schema. This
skill does not add tools or actions. If the host expects action JSON, return that
schema without extra explanations or rule fields. Optional rule-ID logging belongs
to the host adapter, not an unsolicited action-schema change.

## Runtime boundary and provenance

This folder is a skill resource. A standalone GPT API does not discover or read
it automatically: the harness must explicitly provide its content or expose a
file-reading mechanism. Existing sparse/recall modes are not modified by installing
this skill. Do not claim the 18 rules are active in a run unless its actual request
payload confirms loading. Do not automatically inject all references every turn.
No evaluation or external API call is needed merely to read this skill.

Rule sources and construction records are available in
[provenance.json](references/provenance.json) for reproducibility. Keep these
records outside navigation decision prompts.
