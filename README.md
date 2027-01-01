<div align="center">

# TopoActNav

### A Training-Free Harness for Embodied Navigation with a Global Topological Action Space

Jiankun Peng<sup>1,2</sup> · Yongheng Li<sup>3</sup> · Junjie Huang<sup>4</sup> · Shuangshuang Hu<sup>2</sup> · Junyu Luo<sup>5</sup> · Jiangyuan Mei<sup>5</sup> · Jiyong Tan<sup>5*</sup> · Jianyuan Guo<sup>1*</sup>

<sup>*</sup> Corresponding authors

<sup>1</sup> City University of Hong Kong<br>
<sup>2</sup> University of Chinese Academy of Sciences<br>
<sup>3</sup> Yunnan University<br>
<sup>4</sup> Peking University<br>
<sup>5</sup> Shenzhen Intelligent Magic Cube Robot Co., Ltd.

**[Project website](https://shannanshouyin.github.io/TopoJev/)** · [Technical report](https://shannanshouyin.github.io/TopoJev/#technical-report) (coming soon)

[Quick start](#quick-start) · [Method](docs/METHOD.md) · [Results](docs/RESULTS.md) · [Installation](docs/SETUP.md) · [中文说明](docs/README.zh-CN.md)

</div>

![The model selects frontier g7 beyond the current view and the controller executes four segments](assets/overview.png)

**Can a navigation agent choose a doorway it passed several rooms ago?** TopoActNav keeps previously discovered frontiers in a global topological action space. A frozen multimodal model can inspect a stored view and choose a destination outside its current field of view. The route planner and controller can then cross several rooms without calling the model at intermediate nodes.

## How it works

![RGB-D sensing, topological memory, global node selection and hierarchical execution](assets/architecture.png)

1. **Global topological action space.** Local waypoint predictions add frontiers to the graph. A frontier can remain selectable after it leaves the camera view.
2. **Hierarchical execution.** For `move(g7)`, the planner finds a path through visited nodes 1, 2 and 3. The controller executes all four segments unless interrupted.
3. **RouteSkills.** Expert trajectories and instructions provide 18 reusable skills. The current instruction progress activates up to two of them. A turn after a doorway, for example, requires evidence that the agent has crossed it.
4. **Movement Validation (MV).** Each segment ends with a check of the measured position. An incomplete move interrupts the route so the model can replan from the actual endpoint.

The **panoramic** agent uses twelve RGB-D views per location. The **single-view** agent starts with a physical sweep, then sees one forward RGB-D frame after moving. It can turn in place to inspect a junction. [See the camera models and example trajectories](docs/METHOD.md).

## Results

| Benchmark | Observation | Episodes | SR ↑ | SPL ↑ |
|:--|:--|--:|--:|--:|
| R2R-CE · val unseen | Panoramic | 1,839 | **69.77** | **58.77** |
| RxR-CE · val unseen (en-US) | Panoramic | 1,223 | **67.21** | **53.09** |
| HM3D-v2 · validation | Panoramic | 1,000 | **83.90** | **43.50** |
| HM3D-OVON · val unseen | Panoramic | 3,000 | **65.47** | **46.17** |
| R2R-CE · Native100 | Panoramic | 100 | 78.00 | 68.36 |
| R2R-CE · Native100 | Single view | 100 | 65.00 | 56.18 |

SR and SPL are percentages. Native100 is a development subset of the full R2R-CE split. [Evaluation protocols and ablations](docs/RESULTS.md) · [Download aggregate scores](docs/results.csv)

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
