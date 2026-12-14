# Transitions

Apply the following guidance to the active clause when its conditions and evidence requirements are met.

## Cross before turn

Rule ID: `decision_cross_before_turn`

**Applies when:** The active clause places a turn after crossing a doorway or exiting a room.

**Guidance:** Verify the instructed threshold has been crossed before taking the subsequent turn. Resolve the turn direction from the current instruction.

**Limitation:** Seeing the next landmark from the near side does not confirm crossing. Do not invent a turn direction.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)

## Stair landing transition

Rule ID: `decision_stair_landing_transition`

**Applies when:** A turn is explicitly tied to the top or bottom of a staircase.

**Guidance:** Use the current stair and landing evidence to verify the specified end has been reached before taking the turn.

**Limitation:** A visible landing or a fixed number of forward actions does not establish arrival at the stair endpoint.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)

## Entry not visibility

Rule ID: `decision_entry_not_visibility`

**Applies when:** The active clause requires entering a room or crossing its opening.

**Guidance:** Use visible threshold geometry and measured progress to distinguish being inside from merely seeing the destination through the opening.

**Limitation:** Recognition of interior features can identify a room without proving that entry has occurred.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)

## Pass before turn

Rule ID: `decision_pass_before_turn`

**Applies when:** The active clause places a turn after passing a named reference.

**Guidance:** Confirm passage beyond the reference before taking the later turn. Use current visual and movement evidence to distinguish approach, alongside, and passed.

**Limitation:** An earlier available turn does not satisfy the ordering constraint merely because the reference is visible.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)
