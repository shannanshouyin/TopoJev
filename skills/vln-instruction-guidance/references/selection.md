# Selecting a route or reference

Apply the following guidance to the active clause when its conditions and evidence requirements are met.

## Ordinal reference

Rule ID: `decision_ordinal_reference`

**Applies when:** The active clause selects an ordinal doorway relative to a named event or landmark.

**Guidance:** Establish the instructed counting origin and travel direction, then count eligible openings beyond that origin.

**Limitation:** Do not count openings before the specified origin or substitute a familiar-looking room for the ordinal constraint.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)

## Heading after reorientation

Rule ID: `decision_heading_after_reorientation`

**Applies when:** The instruction places a directional choice after reorientation.

**Guidance:** Complete the instructed reorientation, then interpret the following relative direction in the new heading.

**Limitation:** Do not resolve the later direction using the arrival heading or collapse the reversal and following turn into one action.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)

## Stairs as landmark

Rule ID: `decision_stairs_as_landmark`

**Applies when:** The active clause uses stairs as an approach or pass-by landmark without an instruction to climb or descend them.

**Guidance:** Follow the specified approach or pass-by relation; require an explicit level-change instruction before selecting the stairs as a traversal.

**Limitation:** The mere presence of stairs supplies no missing ascent or descent instruction.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)

## Relative side not turn

Rule ID: `decision_relative_side_not_turn`

**Applies when:** A side word describes the location of a landmark or passage rather than an immediate turn command.

**Guidance:** Identify the referenced object and use its stated relation to select the passage or establish orientation.

**Limitation:** Do not convert every left or right descriptor into an immediate rotation.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)

## Conjunctive landmarks

Rule ID: `decision_conjunctive_landmarks`

**Applies when:** Multiple features in the active clause jointly identify a destination or passage.

**Guidance:** Check the named features together before choosing the candidate; a shared feature alone cannot resolve competing candidates.

**Limitation:** Use only features named in the current instruction, not objects from a retrieved training example.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)

## Between passage

Rule ID: `decision_between_passage`

**Applies when:** The active clause requires travel between two references.

**Guidance:** Identify both references and the intervening passage before selecting a waypoint through that passage.

**Limitation:** Passing both references on the same side does not satisfy between; this rule supplies no specific furniture or direction.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)

## Approach not traverse

Rule ID: `decision_approach_not_traverse`

**Applies when:** The active clause requests an approach without explicitly asking for a crossing, level change, or interaction.

**Guidance:** Use the named landmark as an approach reference and check the next explicit instruction before adding a traversal or interaction.

**Limitation:** An approach verb alone supplies neither a precise stopping relation nor permission to pass through or operate the landmark.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)

## Onward not return

Rule ID: `decision_onward_not_return`

**Applies when:** After a crossing, the active clause calls for a different onward opening rather than a return.

**Guidance:** Identify the recently crossed opening from history and distinguish it from the next instructed passage.

**Limitation:** Do not reject backtracking when the actual instruction asks for it; an open door alone does not establish that it leads onward.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)
