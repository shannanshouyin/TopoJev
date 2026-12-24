# TopoJev · 全景与单视角 RGB-D 视觉语言导航

TopoJev 在连续环境中根据自然语言指令导航。V0 沿用 ETP-R1 的航点网络、在线拓扑图和底层控制器，由 `gpt-6.2-sol` 选择下一步动作。**两种模式共享 Skill2 和拓扑记忆机制，分别适配航点预测（WP）与移动校验（MV）。** 部分早期文档沿用项目旧名 TopoCompass。

[团队实验指南](docs/TEAM_EXPERIMENTS.md) · [部署与迁移](docs/ARCHITECTURE_AND_MIGRATION.md) · [单视角输入](single_rgbd/README.md) · [Skill2 实现](docs/SKILL_2_1.md) · [MV 与 WP 实现](docs/MV2_WP2.md)

## R2R-CE 主实验配置

| 模式 | 技术报告中的配置 | 每个位置可获得的观测 | 代码入口 |
|---|---|---|---|
| 全景 | **V0 + Skill2 + MV1.0 + WP1.0** | 12 个方向的 RGB-D，方向间隔 30°，单个相机水平视场角 90° | `panorama --skill 2.1 --mv 1.0` |
| 单视角 RGB-D（单目） | **V0 + Skill2 + MV2.0 + WP2.0** | 单台 640 × 480 RGB-D 相机，水平视场角 79°。开局原地扫描一周，移动后仅采集当前朝向，按需转向 | `single D` |

- **Skill2** 将指令拆成子任务，根据观察证据与执行回执维护进度。两组主实验都使用代码版本 **2.1**。它沿用 2.0 的任务分解与完成条件，统一了视角、历史观察和执行回执的证据编号。报告中合称 Skill2，复现实验时保留具体版本。
- **全景 WP1.0** 指 ETP-R1 原生全景航点预测器，全景入口无需传 WP 参数。单目消融中的 WP1.0 指同一网络的单帧适配，未观测方向特征置零，输出限制在当前视野内。两种输入方式应在表格中分别标明。
- 两组均关闭完成复核（CR）和经验检索。高层移动或停止决策上限为 15 次，最后一次强制停止。两组沿用相同的 R2R-CE 评分规则。

## 导航流程

1. **生成航点。** WP 根据真实观测预测候选方向与距离。系统将新候选和已访问位置加入在线拓扑图，保存候选所依据的来源图像。
2. **选择动作。** 模型结合指令、Skill2 进度、拓扑图与上一次执行反馈，选择 `inspect` 查看历史证据、`move` 前往候选航点或 `stop` 在已访问节点停止。单目模式还允许用 `turn` 主动观察路口，每次移动或停止前最多转向 3 次。
3. **执行与校验。** 控制器沿图中路径实际移动，MV 记录落点并判断到达、部分到达或受阻。下一次规划依据实际位置和执行回执更新。到达某个航点不代表完成导航任务，目标位置和参考轨迹只用于评测。

## 两种观测条件为何采用不同的 WP 和 MV

**WP 处理相机输入差异。** 全景观测与预训练网络的 12 方向输入一致，可以直接使用原生预测器。单视角的视场更窄，原地转向后才能看到相邻方向。WP2.0 按相机内参对齐同一位置采集的深度帧，在校准分支中屏蔽未观测方向，再与原始单帧预测等权融合。移动后清空缓存。除开局的真实环视外，每次新增的候选都限于当前视野。两个分支共享预训练权重，无需重新训练，也不额外生成几何航点。

**MV 处理移动结果的不确定性。** MV1.0 按实际三维位置与目标航点的距离校验移动，默认到达容差为 0.35 m。MV2.0 将水平和垂直误差分开，在无碰撞、持续升降且水平位置达标等条件下，允许修正预测航点的高度偏差。首次部分抵达时提示谨慎重试，明确受阻或短期重复失败时暂时限制同一路径的重试。回溯和停止仍执行三维校验。两种模式均可使用 MV2.0，均未启用移动前的深度风险评估。

### 选择配置的实验依据

在 R2R-CE v1-3 `val_unseen` 的[固定 100 条任务](configs/subsets/harnessvln_r2r_rand100_ids.json)上，以下各组使用相同的 episode ID、原生起始位姿、Skill2.1 和 `gpt-6.2-sol`。NE 单位为米，其余指标以百分数表示。

| 模式 | WP | MV | NE ↓ | OSR ↑ | SR ↑ | SPL ↑ | nDTW ↑ |
|---|---|---|---:|---:|---:|---:|---:|
| **全景主配置** | 原生 | 1.0 | 2.56 | 81 | 78 | 68.36 | 77.96 |
| 全景消融 | 原生 | 2.0 | 2.80 | 81 | 77 | 68.38 | 76.00 |
| 单目 A | 1.0 | 1.0 | 3.92 | 68 | 60 | 52.18 | 68.41 |
| 单目 B | 1.0 | 2.0 | 3.67 | 71 | 64 | 55.52 | 66.14 |
| 单目 C | 2.0 | 1.0 | 3.75 | 70 | 64 | 53.91 | 66.02 |
| **单目 D 主配置** | 2.0 | 2.0 | 3.92 | 73 | 65 | 56.18 | 66.39 |

- **全景保留 MV1.0。** 换用 MV2.0 后，SR 从 78% 降至 77%，SPL 仅增加 0.02 个百分点。当前样本没有显示升级带来一致收益。
- **单目采用 MV2.0 与 WP2.0。** 固定 WP1.0（A → B）或 WP2.0（C → D）时，升级 MV 分别使 SR 增加 4 和 1 个百分点。固定 MV1.0（A → C）或 MV2.0（B → D）时，升级 WP 也分别增加 4 和 1 个百分点。D 组的 SR 和 SPL 在单目四组中最高，B 组的 NE 最低。

这 100 条用于开发与配置选择。两组主配置同时改变了观测、航点适配和移动校验，组间差距不能单独归因于视场大小。评估模块影响时应固定观测模式和其他模块。与外部方法对比时还需核对起始朝向，详见[子集校验记录](configs/subsets/harnessvln_r2r_rand100_verification.json)。

## 复现两组主实验

首次部署请先完成下文的环境、数据和 API 配置。已有环境可在仓库根目录使用[统一入口](scripts/run_r2r_100.py)。以下命令只预检数据、权重与配置，不调用模型 API。

```bash
conda activate rsi
export LD_LIBRARY_PATH="$CONDA_PREFIX/lib:${LD_LIBRARY_PATH:-}"
python scripts/run_r2r_100.py panorama --skill 2.1 --mv 1.0
python scripts/run_r2r_100.py single D
```

**正式运行会向配置的 API 端点发送指令与图像并产生费用。** 按需选择一组执行，通用参数放在模式名前。

```bash
# 全景
python scripts/run_r2r_100.py --run --gpu 0 panorama --skill 2.1 --mv 1.0

# 单视角 RGB-D
python scripts/run_r2r_100.py --run --gpu 0 single D
```

默认输出目录分别为 `work/r2r100_panorama_skill2.1_mv1.0/` 和 `work/r2r100_single_d/`。核对 `harness_protocol.json` 中的配置和 `requested_subset.json` 中的 ID。以 `summary.json` 中 `complete=true` 且 `completed=expected=100` 为完成标准。历史版本、其他消融组合与断点续跑见[团队实验指南](docs/TEAM_EXPERIMENTS.md)。

## 环境

经过实际评测的组合：Linux x86_64、Python **3.7.12**、CMake **3.14.0**、PyTorch **1.9.1+cu111**、torchvision **0.10.1+cu111**、Habitat-Sim **0.1.7 headless**、Habitat-Lab **0.1.7**、NumPy **1.20.3**。

```bash
conda env create -f configs/environment-rsi.yml
conda activate rsi
bash scripts/install_python_dependencies.sh
bash scripts/install_cmake.sh
python scripts/check_environment.py
```

原生 Habitat-Sim 与 TensorFlow 库存在导入顺序约束。请通过现有 runner 入口运行，保持初始化顺序。检查脚本将第三方包放在独立进程中验证，再检查真实 V0 入口。

`configs/environment-rsi.yml` 固定实际使用的 conda 包，`configs/requirements-rsi.txt` 固定 pip 包；`configs/environment-recorded.yml` 是合并参考记录。使用独立的 `rsi` 环境。旧版依赖需要可访问对应下载源；当前版本在既有 rsi 环境验证过，尚未在一台全新机器重新完整安装。上游 `environment.yaml` 是原项目的 Python 3.6 环境，不用于本 V0 复现。

## 数据与权重

先按 [上游准备说明](docs/ETP-R1_UPSTREAM_README.md) 获取有权限使用的 Matterport3D 场景和 [ETP-R1 extra files](https://huggingface.co/datasets/cepillarskeira/ETP-R1-extra-files/tree/main)。场景、任务数据、权重不放入 Git 仓库。

关键路径：

```text
data/scene_datasets/mp3d/<scene>/<scene>.glb
data/datasets/R2R_VLNCE_v1-3_preprocessed_xlmr/val_unseen/val_unseen.json.gz
data/datasets/R2R_VLNCE_v1-3_preprocessed_xlmr/val_unseen/val_unseen_gt.json.gz
data/logs/checkpoints/release_r2r_grpo/store/ckpt.iter270.pth
pretrained/r2r_rxr_ce/mlm.sap_habitat_depth/store2/model_step_367500.pt
```

航点/深度编码器等配套资源也需按上游 extra files 布局放置。`scripts/check_assets.py` 检查配置与源码引用的关键资源。评测 checkpoint SHA256：

```text
8f90cebba7eefb9648054aa74e8c8664f23e643073ef033b99edfbe85c54f61c
```

首次启动会从此权重提取 CLIP 状态到 `work/gpt_vln/clip_checkpoint.pt`。同一仓库切换 checkpoint 时应重新生成对应缓存。并行启动前先用单个 worker 准备缓存，避免并发写入。

## API 与反向代理

复制 `api.example.txt` 为 `api.txt`，仅在本地填写密钥和 `base_url`（包含 `/v1`）。`api.txt` 被 Git 忽略。客户端访问 `<base_url>/responses`，不依赖 `/models`。现有解析器要求密钥以 `sk-` 开头。

客户端使用 `requests.Session()` 并保留 `HTTP_PROXY / HTTPS_PROXY / NO_PROXY` 等环境设置；若网关必须经本机反向代理访问，应按自己的网关配置这些变量。仓库不设置任何个人网关地址或代理端口。

每次请求最大输出 2048 token；模型返回名必须与指定模型一致，否则报错，防止网关静默换模型。请确认你的服务端提供 `gpt-6.2-sol` 这个模型名称；它是本实验网关验证过的标识，不能据此假设所有 API 服务都提供相同名称。

## 原始 V0 与 ETP-R1 基线复现

从仓库根目录执行，结果目录必须是新的。先单独跑一个 worker，完成资源/网关验证与缓存初始化：

```bash
python scripts/check_assets.py
python -m gpt_vln.runner --mode baseline --gpu 0 \
  --subset gpt_vln/subset20.json --output data/logs/baseline_check
```

复现两组固定子集对比（四个 worker，每个一个环境；按显存选择 GPU）：

```bash
python -m gpt_vln.benchmark --root data/logs/v0_comparison --gpus 0 1 2 3 --workers 4
python -m gpt_vln.report --root data/logs/v0_comparison --output data/logs/v0_comparison/export
```

仅跑 GPT，不重跑 ETP 对照：

```bash
python -m gpt_vln.runner --mode gpt --gpu 0 --model gpt-6.2-sol \
  --subset gpt_vln/subset20.json --output data/logs/v0_gpt_only
```

`benchmark` 固定使用 `gpt_vln/subset20.json`，不接受任意子集参数。全量测试或自定义子集请生成 manifest，再调用 `runner --subset`；多进程需将 IDs 分片且禁止重复。全量 manifest 可用：

```bash
python scripts/make_full_subset.py --output configs/val_unseen_all.local.json
# 以下命令会真正调用 API，按需要启动：
python -m gpt_vln.runner --mode gpt --gpu 0 \
  --subset configs/val_unseen_all.local.json --output data/logs/v0_full
```

原始 20 条固定子集种子 `20261202`，环境种子 `100`，`ALLOW_SLIDING=True`，`IL.back_algo=control`，高层最多 15 次动作。第 15 次强制停止；inspect 不消耗移动预算。原 ETP 在停止时可选择历史 STOP 概率最高的已访问节点；GPT 自行选择合法停止节点。

## 原始 V0 日志与历史 20 条结果

每个 episode 保存指标、真实低层轨迹、动作/执行反馈、上下文及图像引用、API 响应、token 和时间。API 日志不含 Authorization；图像 base64 替换为本地图像引用。日志仍包含任务图像和指令，因此默认不提交。

`results/v0_subset20/` 保存历史聚合与逐任务数值，`configs/v0_*_resolved.yaml` 保存实际配置快照（仅结果目录已改成相对路径）。GPT V0：SR 85%（17/20）、SPL 0.6330、nDTW 0.6523、NE 2.2244m；189 次 API，共 746,821 token，四 worker 墙钟 1,633.64 秒。小样本结果不能代表完整 Val-unseen。

总 token = 输入 + 输出；缓存输入和 reasoning token 分别属于输入/输出子项，不能再次相加。整组墙钟包括初始化，逐任务耗时之和在并行时重叠。原指标 `high_level_step` 从零计数，报告中的动作数为其加一。

## 可选功能与历史版本

- [完成复核（CR）](docs/COMPLETION_REVIEW.txt) 可通过 `--completion-review on|off` 单独控制。达到复核调用上限时保留原任务状态，仍可移动或观察。反复请求停止时在当前位置结束该条任务并记录 `completion_review_budget`。
- [GT 经验库](docs/GT_EXPERIENCE.md) 从训练集提取规则，完整经验库单独分发。[稀疏检索](docs/SPARSE_EXPERIENCE.md) 在首次导航决策及移动失败后的下一次决策触发，不增加检索专用 API 轮次。启用结构化 Skill2 时关闭经验检索。
- [R2R / RxR 扩展入口](docs/VLN_HARNESS_FEATURES.md) 和 [ObjectNav 扩展](docs/HARNESS_FEATURES.md) 支持按任务选择移动校验及经验检索。HM3D-v2 与 OVON 的独立环境、数据和 20 条任务示例见[其他基准指南](docs/BENCHMARKS.md)。
- [API 响应兼容说明](docs/API_RESPONSE_COMPATIBILITY_20261215.md) 记录了多消息 JSON 解析和有限格式重试。原始 V0 源码校验值见 [v0_source_hashes.json](configs/v0_source_hashes.json)，早期发布信息见[发布清单](docs/RELEASE_20261208.md)。

## 来源与许可

基于 [ETP-R1](https://github.com/Cepillar/ETP-R1)，上游提交 `1570c82c1a6acde9d7d55ad8b9d3f02682152b1f`。保留上游代码、配置及 MIT/第三方许可，详见 `LICENSE`、`licenses/` 和 [上游 README](docs/ETP-R1_UPSTREAM_README.md)。模型与数据的使用条件遵从各自提供方。
