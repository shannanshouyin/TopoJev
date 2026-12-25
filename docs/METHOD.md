# Navigation in TopoJev

[Overview](../README.md) · [Evaluation](RESULTS.md) · [Setup](SETUP.md)

## A decision can span several rooms

The graph contains **visited nodes** at observed poses and **frontiers** proposed by the frozen waypoint predictor. Each frontier keeps a link to the visited node and view that produced it. The agent has a view *toward* the frontier. It has yet to observe the scene from that frontier.

| Action | Eligible target | Effect |
|---|---|---|
| `inspect` | Available visual memory | Retrieve historical observations without moving. |
| `move` | Active frontier | Follow the visited graph to its source and attempt the final approach. |
| `stop` | Visited node | Physically attempt the return path before stopping. |
| `turn` | A legal relative angle, single view only | Rotate in place and add an observation at the current location. |

The controller and camera move in Habitat. The evaluator uses reference paths and goal distances for scoring. The planner receives observations, graph information, instruction state and execution feedback.

## RouteSkills

RouteSkills keeps the full instruction visible and tracks progress through its clauses. At each decision, the [task representation](../benchmarks/task_representation.py) selects up to two of the 18 conditional rules using the active clause and its neighbors. For example, “turn left at the end of the hallway” requires evidence that the hallway has ended. Seeing a left turn alone is insufficient.

The planner returns the next action and an updated task state together. It can cite [observations, inspected views and movement receipts](../benchmarks/skill21.py) and revise its assessment when new evidence arrives. If an update cites an unavailable view, the agent keeps the previous state. A legal action can still proceed.

### Episode 655 · When to turn

![A trajectory that turns too early and one that reaches the white couch](../assets/hallway.png)

The instruction asks the agent to reach the end of the hallway before turning left. At the first junction the hallway clause is still open. The agent continues, takes a later turn and uses the couch as evidence for stopping. The orange trajectory shows the earlier turn taken with MV alone.

## Movement Validation

![Reached, partial and blocked routes with measured positions](../assets/movement.png)

The panoramic configuration uses a 0.35 m 3D arrival tolerance. Three consecutive forward actions with less than 0.03 m displacement each indicate a stall. A partial or blocked move leaves the unvisited target available for future reconsideration. Local retry suppression prevents the next decision from repeatedly selecting an ineffective approach.

### Episode 516 · A blocked approach

![The last three forward actions advance 1.5 cm each. A different frontier leads to the sofa](../assets/blocked.png)

The agent stalls 1.41 m short of its target. The last three forward actions each advance only 1.5 cm. The controller records the failed approach, and the agent selects another frontier. Its final navigation error is 1.54 m.

## From a panorama to one camera

| | Panoramic | Single view |
|---|---|---|
| R2R-CE observations | 12 views spaced 30° apart, 90° horizontal field of view | 640 × 480 RGB-D, 79° horizontal field of view |
| Acquiring context | Simultaneous panorama | One opening sweep, then up to three turns before a navigation decision |
| Waypoint prediction (WP) | Native panorama predictor | Aligned WP fuses current and co-located views |
| Movement Validation | 3D | Elevation-aware |

Aligned WP reprojects depth captured at the same position into calibrated view slots. It masks missing directions and combines the aligned prediction with the single-frame prediction. Moving resets the cache. After the opening sweep, new candidates stay within the current field of view. The two paths share frozen weights.

![Vertical and horizontal errors for two waypoint approaches on a staircase](../assets/elevation.png)

**Episode 232.** A climb can leave a small horizontal error and a large vertical discrepancy. Elevation-aware MV permits a horizontal arrival check on the final approach when the motion history supports a collision-free elevation change. It retains the 3D check for backtracking and stopping. [Implementation details](../benchmarks/movement_v2.py)
