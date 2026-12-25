# Evaluation and ablations

[Overview](../README.md) · [Aggregate CSV](results.csv) · [Commands](SETUP.md#evaluation-presets)

**Base** is the TopoJev agent with global node selection, an online graph and visual memory. In the panoramic ablations we independently enable RouteSkills and Movement Validation (MV). The model identifier used for the reported high-level decisions was `gpt-6.2-sol`.

NE is final geodesic error in meters. OSR measures whether the trajectory ever entered the success region. SR measures final success. SPL weights success by path efficiency. nDTW measures agreement with the reference trajectory. All except NE are percentages.

## R2R-CE

We use the original start poses in R2R-CE v1-3. [Native100](../configs/subsets/harnessvln_r2r_rand100_ids.json) covers 10 scenes and shares episode IDs with the HarnessVLN sample. All 100 initial headings differ from the released Open-Nav sample. See the [pose verification](../configs/subsets/harnessvln_r2r_rand100_verification.json). Native100 informed configuration selection and is included in the full validation split.

### Panoramic agent

| Split | Configuration | NE ↓ | OSR ↑ | SR ↑ | SPL ↑ | nDTW ↑ |
|:--|:--|--:|--:|--:|--:|--:|
| Native100 | Base | 3.20 | 79.00 | 74.00 | 63.60 | 73.69 |
| Native100 | Base + RouteSkills | 2.92 | 81.00 | 76.00 | 65.38 | 76.07 |
| Native100 | Base + MV | 2.63 | **82.00** | 75.00 | 64.38 | 75.47 |
| Native100 | **TopoJev** | **2.56** | 81.00 | **78.00** | **68.36** | **77.96** |
| Full 1,839 | Base | 3.48 | **75.58** | 68.62 | 56.66 | 69.73 |
| Full 1,839 | **TopoJev** | **3.32** | 75.37 | **69.77** | **58.77** | **71.54** |

On the full split, the combined agent succeeds in 1,283 episodes compared with 1,262 for Base. Across matched episodes, 185 failures become successes and 164 successes become failures. Native100 and the full split are separate runs. Earlier Base and RouteSkills-only runs can also differ in implementation details.

### Single-view RGB-D

All four runs use RouteSkills and the same Native100 IDs. Single-frame WP adapts the frozen predictor to the forward view. Aligned WP also uses observations acquired at the same location.

| Preset | WP | MV | NE ↓ | OSR ↑ | SR ↑ | SPL ↑ | nDTW ↑ |
|:--|:--|:--|--:|--:|--:|--:|--:|
| A | Single frame | 3D | 3.92 | 68 | 60 | 52.18 | **68.41** |
| B | Single frame | Elevation-aware | **3.67** | 71 | 64 | 55.52 | 66.14 |
| C | Aligned | 3D | 3.75 | 70 | 64 | 53.91 | 66.02 |
| **D** | Aligned | Elevation-aware | 3.92 | **73** | **65** | **56.18** | 66.39 |

![Paired changes on the same 100 episodes after adding RouteSkills, enabling MV or adapting MV for a single camera](../assets/paired.png)

Each cell represents one episode. With aligned WP, elevation-aware MV gains 17 successes and loses 16. The net change of one percentage point hides substantial differences across routes. [Example trajectories](METHOD.md)

## RxR-CE and ObjectNav

| Evaluation | Episodes | NE ↓ | OSR ↑ | SR ↑ | SPL ↑ | nDTW ↑ |
|:--|--:|--:|--:|--:|--:|--:|
| RxR-CE · early panoramic Base | 100 | 4.45 | 71.00 | 68.00 | 52.04 | 66.97 |
| HM3D-v2 · panoramic | 1,000 | 1.22 | 86.90 | 83.90 | 43.50 | — |

RxR-CE uses [100 US English guide instructions](../configs/subsets/rxr_en_us_100_ids.json). For the report's paired comparison with HarnessVLN, NE uses the 97 episodes with finite distances for both systems. Using all 100 TopoJev distances gives 4.35 m. The remaining metrics use 100 episodes. The optional collision-recovery experiment has a separate protocol.

HM3D-v2 uses 36 validation scenes and requires an explicit stop less than 1 m from a valid goal viewpoint. Category checks replace route clauses. The distributed [ObjectNav pilot manifests](BENCHMARKS.md) cover 20 cases per task. The full HM3D-v2 score above is a separate run. We do not report a full HM3D-OVON score.
