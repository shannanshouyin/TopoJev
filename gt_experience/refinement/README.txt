GT decision-rule library v2 — 2026-12-11

Purpose
A small, English, TRAIN-derived library of instruction-interpretation priors.
This version removes concrete training routes, scene-specific objects/colors,
and unconditional stop/turn prescriptions from online rules. Physical failure
alone is not a semantic retrieval trigger. It is not a collision-recovery policy.

Method and honest scope
The complete existing 54,271-record JSONL was structurally scanned and grouped
by themes/search patterns. The assistant inspected representative source rules,
selected 30 supporting anchors, and authored 18 general abstractions. The build
is deterministic and exports the exact anchor texts and inherited TRAIN quotes.
This is SELECTIVE CURATION, not exhaustive semantic compression of all 54,271
rules and not a new external GPT API extraction over all training data.
No test instruction, result metric or test GT path is an input to build.py.
The old English library remains unchanged.

Files
library/experiences.json       18 rules, easy to read/share (English).
library/experiences.jsonl      Same rules, one per line.
library/provenance.json        Exact original rules and TRAIN evidence (OFFLINE).
library/manifest.json          Source/build hashes and explicit limitations.
library/distillation_audit.json Coverage and excluded-content report.
rule_specs.json                Reviewed abstraction specifications and anchor IDs.
build.py                       Reproducible standard-library-only builder.
retrieval.py                   DecisionLibrary, returns ZERO OR ONE rule.
validate.py / validation.json   Offline contract and negative-control checks.
offline_case_review.json        Illustrative old-vs-new retrieval cases, not rollouts.

Schema
id, problem_type, stage, condition, action, caveat, instruction_patterns,
required_evidence, required_conditions, schema_version, knowledge_type, scope,
authorizes_stop=false, excluded_triggers.
Stage is one of selection, transition, progress, goal_check. It must correspond
to the ACTUAL currently active instruction clause, not arbitrary full-route words.
Source quotations, source IDs and coordinates are not in online rule payloads.

Retrieval contract
Call DecisionLibrary(root).retrieve(request, evidence_catalog).
The caller must provide benchmark r2r/rxr, trigger=semantic_uncertainty, one
problem_type, stage, full instruction, an exact current_clause with clause_start,
an exact condition_quote, active_clause_confirmed=true, condition_confirmed=true,
and evidence_refs mapping required fact names to existing catalog keys.
Evidence catalog entries contain source (instruction/observation/execution_history)
and text. This catalog must come from harness records; do not let arbitrary model
arguments manufacture it. Instruction evidence is checked against the instruction.
The retriever checks reference existence/type, exact quote location, stage and
keyword guards. It CANNOT verify visual truth, actual progress, or the semantic
correctness of the caller's problem/condition declaration. Those remain explicit
caller responsibilities. Keyword matching alone is not sufficient applicability.
Missing evidence, unmatched conditions, unsupported problems or ObjectNav => empty.
Default visible rule budget is 1,400 JSON characters, at most ONE rule; no API.
No frequency, lexical similarity, or source success is treated as confidence.

Online integration status
This is an independent library + retrieval interface, NOT switched into either
existing R2R experiment. It cannot be loaded by gt_experience.retrieval.Library
(the legacy loader requires a different SQLite schema/corpus size). Do not simply
replace library_root with this directory. A future harness adapter must track the
active clause and supply grounded semantic problem/evidence metadata. Existing
logs lack those fields; no fake automatic recognition has been added. Continuing
the old sparse configuration still uses the old library and trigger policy.
Do not reintroduce unconditional first-step or every-physical-failure injection
when connecting this library. Do not feed all 18 rules into every model request.
No ObjectNav endpoint-rule transfer is claimed.

Reproduce (Python 3.7+)
python build.py --source /path/to/old/library --output /new/nonexistent/library
python validate.py
The packaged validate.py checks the adjacent packaged library. Positive contract
fixtures are synthetic, not verified navigation observations. A passing contract
check does not establish navigation improvement. No new navigation test was run.

中文说明
这是从旧库核读来源后整理的18条英文精选规则，不是把全部旧规则逐条重新送入API。
只保留可迁移的指令理解原则；来源文本单独保存，不能直接喂给导航模型。
检索按明确问题类型、当前指令片段和已有证据筛选，允许空结果，最多返回1条。
条件判断仍需上层提供真实的阶段和证据；该接口不会凭空知道智能体目前走到了哪一步。
此版本尚未替换在线harness，旧实验及旧库保持原样。禁止把本地契约检查当成效果消融。
