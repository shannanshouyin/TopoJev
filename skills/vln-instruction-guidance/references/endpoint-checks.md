# Checking an instructed endpoint

Apply the following guidance to the active clause when its conditions and evidence requirements are met.

## Endpoint relation

Rule ID: `decision_endpoint_relation`

**Applies when:** The final clause specifies a spatial relation to one or more landmarks.

**Guidance:** Check the agent position against the exact final relation, using current evidence for every named reference.

**Limitation:** Seeing a target is not the same as being beside, between, at, or inside it. This rule alone never authorizes STOP.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)

## Endpoint orientation

Rule ID: `decision_endpoint_orientation`

**Applies when:** The final clause specifies both a location and a facing direction.

**Guidance:** Verify the requested location and facing relation separately against current evidence.

**Limitation:** Facing the named reference from a different position does not satisfy the full endpoint description. This rule alone never authorizes STOP.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)
