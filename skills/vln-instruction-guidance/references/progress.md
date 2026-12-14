# Tracking instruction progress

Apply the following guidance to the active clause when its conditions and evidence requirements are met.

## Intermediate landmark

Rule ID: `decision_intermediate_landmark`

**Applies when:** The active clause describes an intermediate landmark and the instruction explicitly continues beyond it.

**Guidance:** Use the landmark to confirm progress, then follow the remaining instructed transition rather than treating recognition as completion.

**Limitation:** Do not invent another destination when the landmark is actually the final target.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Exact instruction excerpt showing a later required transition. (Source: instruction.)

## Stair flight count

Rule ID: `decision_stair_flight_count`

**Applies when:** The active instruction specifies how many flights to traverse before another transition.

**Guidance:** Track completed flights and apply the following transition at the instructed flight boundary.

**Limitation:** Do not add another flight or stop at an earlier landing solely because a route is visible there.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)

## Distance scope

Rule ID: `decision_distance_scope`

**Applies when:** A distance or short-advance phrase applies to a particular segment between instruction events.

**Guidance:** Apply the distance cue from its stated starting event, and use actual progress and the next named transition to bound that segment.

**Limitation:** Do not apply the cue to the entire route or convert vague wording into a universal action count.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)

## Separate turn events

Rule ID: `decision_separate_turn_events`

**Applies when:** Successive turns are separated by a movement or room-transition event.

**Guidance:** Associate each turn with its own event and verify the intervening transition before executing the next turn.

**Limitation:** Do not combine successive turns at one location or infer progress from the turn commands alone.

**Required evidence:**

- Current view or recorded visual evidence relevant to this clause; not a goal label. (Source: observation.)
- Measured position or completed actions relevant to the current clause; not requested actions alone. (Source: execution_history.)
