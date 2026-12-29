<div align="center">

# TopoJev

### A Training-Free Agent Harness for Embodied Navigation via Jev-Inspired Node Selection

Jiankun Peng · Yongheng Li · Junjie Huang · Shuangshuang Hu · Jiyong Tan · Jianyuan Guo

**[Project website](https://shannanshouyin.github.io/TopoJev/)** · [Technical report](https://shannanshouyin.github.io/TopoJev/#technical-report) (coming soon)

[Quick start](#quick-start) · [Method](docs/METHOD.md) · [Results](docs/RESULTS.md) · [Installation](docs/SETUP.md) · [中文说明](docs/README.zh-CN.md)

</div>

![An instruction, a global graph with a selected frontier, and the evidence used to check the move](assets/overview.png)

**TopoJev lets a multimodal language model navigate by selecting a node on a growing map.** A single decision can send the agent back through several visited rooms to explore a different doorway. A controller executes the route and reports where the agent actually arrived. The model and visual encoders stay frozen.

## How it works

![From RGB-D observations through topological memory and RouteSkills to route execution and measured feedback](assets/architecture.png)

1. **Global node selection.** The agent builds a graph of visited locations and unexplored waypoints. It can inspect stored views, move to a frontier or return to a visited node to stop.
2. **RouteSkills.** The agent tracks instruction progress and checks the current clause against visual evidence. For “go through the doorway, then turn left,” the crossing must happen before the turn.
3. **Movement Validation (MV).** The controller measures displacement and reports whether it reached the target, stopped short or became blocked. The next decision starts at the measured pose.

The **panoramic** agent uses twelve RGB-D views per location. The **single-view** agent starts with a physical sweep, then sees one forward RGB-D frame after moving. It can turn in place to inspect a junction. [See the camera models and example trajectories](docs/METHOD.md).

## Results

| Benchmark | Observation | Episodes | SR ↑ | SPL ↑ |
|:--|:--|--:|--:|--:|
| R2R-CE · val unseen | Panoramic | 1,839 | **69.77** | **58.77** |
| RxR-CE · val unseen (en-US) | Panoramic | 1,223 | **67.21** | **53.09** |
| HM3D-v2 · validation | Panoramic | 1,000 | **83.90** | **43.50** |
| HM3D-OVON · val unseen | — | 3,000 | **65.47** | **46.17** |
| R2R-CE · Native100 | Panoramic | 100 | 78.00 | 68.36 |
| R2R-CE · Native100 | Single view | 100 | 65.00 | 56.18 |

SR and SPL are percentages. Native100 is a development subset of the full R2R-CE split. The OVON summary omits the camera configuration. [Evaluation protocols and ablations](docs/RESULTS.md) · [Download aggregate scores](docs/results.csv)

## Quick start

Follow the [installation and asset guide](docs/SETUP.md) to prepare Habitat, licensed scenes and frozen checkpoints. From the repository root, validate one configuration without an API key or GPU inference.

```bash
conda activate rsi
export LD_LIBRARY_PATH="$CONDA_PREFIX/lib:${LD_LIBRARY_PATH:-}"
python scripts/evaluate.py panorama
python scripts/evaluate.py single
```

After [configuring the model endpoint](docs/SETUP.md#model-access), start an evaluation with the same preset and `--run`. **This sends instructions and images to the configured provider and may incur charges.**

```bash
python scripts/evaluate.py panorama --gpu 0 --run
```

The default run writes a protocol, per-episode records and a summary under `work/panorama-100/`. See [all presets](docs/SETUP.md#evaluation-presets) for full splits, ablations, RxR-CE and custom episode lists.

## Code map

| Component | Entry points |
|:--|:--|
| Episode selection and evaluation | [Launcher](scripts/evaluate.py) · [Protocol](vln_harness/protocol.py) · [Rollout](vln_harness/runner.py) |
| Graph and visual memory | [Graph](benchmarks/graph.py) · [Memory](gpt_vln/memory.py) · [Node selection](benchmarks/decision.py) |
| RouteSkills | [Rules](skills/vln-instruction-guidance/) · [Progress tracking](benchmarks/task_representation.py) · [Evidence references](benchmarks/skill21.py) |
| Movement Validation | [Controller](vln_harness/control.py) · [3D](benchmarks/movement.py) · [Elevation-aware](benchmarks/movement_v2.py) |
| Single-view RGB-D | [Camera](single_rgbd/camera.py) · [Waypoints](single_rgbd/waypoints.py) · [Active turns](single_rgbd/navigation.py) |
| Object-goal navigation | [Setup and protocols](docs/BENCHMARKS.md) · [Runner](benchmarks/run_benchmark.py) |

## Attribution and license

The implementation builds on Habitat, VLN-CE and existing waypoint, mapping and visual-encoder components. See the [MIT license](LICENSE) and [third-party notices](licenses/). Datasets, pretrained weights and model access are provided separately under their respective terms.
