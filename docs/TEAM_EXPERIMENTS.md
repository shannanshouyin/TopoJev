# TopoJev 团队实验指南

TopoJev 是本仓库的项目名，部分历史目录和文档沿用 TopoCompass。本文面向在 Linux 或 WSL2 上复现 R2R-CE `val_unseen` 实验的组员。默认评测集为[固定的 100 条任务](../configs/subsets/harnessvln_r2r_rand100_ids.json)，保留数据集的原始起始位姿。

**已有环境的组员**可在仓库根目录运行以下命令。第一条 Python 命令检查单目 D 组，第二条检查全景主配置。两条命令均不调用 API。

```bash
conda activate rsi
python scripts/run_r2r_100.py single D
python scripts/run_r2r_100.py panorama --skill 2.1 --mv 1.0
```

## 1. 算法与实验设计

[主配置与消融结果](../README.md)统一使用 Skill2 作为方法名称，两组主实验均运行 Skill2.1。全景使用 MV1.0 和原生航点网络（报告中记作 WP1.0），单目 D 组使用 MV2.0 和 WP2.0。单目 A、B、H 组中的 WP1.0 特指单帧适配。交接结果时仍需记录代码版本和观测模式。

V0 使用 ETP-R1 的航点网络和在线拓扑图。模型结合导航指令、观测和执行回执，选择查看历史证据、前往候选航点或在已访问节点停止。控制器执行真实低层动作，按实际位置更新地图。结束后才用参考轨迹和目标距离评分。

| 输入模式 | 观测方式 | 可用动作与航点 |
|---|---|---|
| 单目 RGB-D | 单个机位同时采集 RGB 和深度，640×480，水平视场角 79°。开局执行 24 次 15° 原地转动，采集 12 对图像并恢复朝向 | 移动后每次只采集当前一帧。模型可用 `turn` 主动转向，每次移动或停止前最多 3 次。可选 WP1.0 或 WP2.0 |
| 全景 | 每个位置直接获得 12 个方向的观测，沿用原有 90° 相机设置 | 使用 `inspect`、`move`、`stop` 和原生全景航点网络。无需选择 WP 版本 |

两种模式都可以用 `inspect` 查看已保存的图像。单目扫描和转向计入底层动作，原地转动不增加路径长度。转向后的模型决策会消耗请求。比较观测成本时同时报告底层动作、请求量和耗时。

| 模块 | 历史版 | 新版 |
|---|---|---|
| [Skill](SKILL_2_1.md) | 2.0 维护子任务和完成状态 | 2.1 统一当次观察、视角、历史检查和执行回执的证据编号。仍需模型判断证据能否支持任务完成 |
| [移动校验 MV](MV2_WP2.md) | 1.0 按实际位置校验移动结果 | 2.0 在满足条件的无碰撞升降路径上修正预测航点高度误差，并抑制短期重复失败。回溯和 STOP 仍按三维位置校验 |
| [单目航点适配 WP](MV2_WP2.md) | 1.0 将未观测方向置零并限制可见视角 | 2.0 按相机内参对齐同一位置转向时采集的深度，屏蔽未观测方向，融合原单帧与校准预测。移动后清空同位置缓存 |

当前实现未加入基于深度几何的辅助航点生成或移动前的深度风险评估。所有团队预设均采用 V0、`gpt-6.2-sol`、15 次移动或停止决策，关闭 CR 和经验检索。

## 2. 首次部署

```bash
git clone https://github.com/shannanshouyin/TopoJev.git
cd TopoJev
git rev-parse HEAD
conda env create -f configs/environment-rsi.yml
conda activate rsi
bash scripts/install_python_dependencies.sh
bash scripts/install_cmake.sh
export LD_LIBRARY_PATH="$CONDA_PREFIX/lib:${LD_LIBRARY_PATH:-}"
python scripts/check_environment.py
```

环境基线为 Python 3.7、PyTorch 1.9.1 + CUDA 11.1、Habitat-Sim 0.1.7 headless、Habitat-Lab 0.1.7。正式评测需可用的 NVIDIA GPU。已安装 `rsi` 时可直接激活。旧版依赖需要相应下载源，根目录的上游 `environment.yaml` 对应其他环境。更多细节见[迁移说明](ARCHITECTURE_AND_MIGRATION.md)。

按[上游资源说明](ETP-R1_UPSTREAM_README.md)准备有权限使用的 MP3D 场景及 [ETP-R1 配套文件](https://huggingface.co/datasets/cepillarskeira/ETP-R1-extra-files/tree/main)。在仓库根目录放置或软链接以下资源，保留原有目录结构和场景配套文件。

```text
data/scene_datasets/mp3d/<scene>/<scene>.glb
data/datasets/R2R_VLNCE_v1-3_preprocessed_xlmr/val_unseen/val_unseen.json.gz
data/datasets/R2R_VLNCE_v1-3_preprocessed_xlmr/val_unseen/val_unseen_gt.json.gz
data/logs/checkpoints/release_r2r_grpo/store/ckpt.iter270.pth
data/ddppo-models/gibson-2plus-resnet50.pth
data/wp_pred/check_cwp_bestdist_hfov90
pretrained/r2r_rxr_ce/mlm.sap_habitat_depth/store2/model_step_367500.pt
```

```bash
python scripts/check_assets.py
umask 077
cp -n api.example.txt api.txt
```

在本机编辑 `api.txt`，把示例密钥和 `base_url` 替换为个人配置，保留双引号及路径末尾的 `/v1`。接口需支持 Responses API、图像输入与结构化 JSON 输出，返回的模型名称应为 `gpt-6.2-sol`。预检不验证 API 余额、模型路由或实际 GPU 推理。正式运行会把任务指令及图像发送至所配置的端点并产生费用。不要提交或分享 `api.txt`、接口原始回复和场景图像。

## 3. 如何分组运行

[团队入口](../scripts/run_r2r_100.py)默认只预检。通用参数 `--run`、`--gpu` 和 `--output` 放在模式名前。默认使用 GPU 0，按模式和配置自动分配独立的 `work/r2r100_*` 目录。每人领取一组即可。

| 组别 | Skill | MV | WP | 预检命令 | 可回答的问题 |
|---|---|---|---|---|---|
| H | 2.0 | 1.0 | 1.0 | `python scripts/run_r2r_100.py single H` | 旧版单目基线 |
| A | 2.1 | 1.0 | 1.0 | `python scripts/run_r2r_100.py single A` | 对 H 检查证据编号修复 |
| B | 2.1 | 2.0 | 1.0 | `python scripts/run_r2r_100.py single B` | 对 A 单独检查移动校验 |
| C | 2.1 | 1.0 | 2.0 | `python scripts/run_r2r_100.py single C` | 对 A 单独检查单目航点适配 |
| D | 2.1 | 2.0 | 2.0 | `python scripts/run_r2r_100.py single D` | 对 A 检查联合效果，对 B 和 C 检查增量 |

**正式运行会调用付费 API。** 下面是两组主实验命令，按分工选用。做全景消融时可分别切换 Skill 2.0 / 2.1 与 MV 1.0 / 2.0。

```bash
python scripts/run_r2r_100.py --run --gpu 0 single D
python scripts/run_r2r_100.py --run --gpu 0 panorama --skill 2.1 --mv 1.0
```

原始入口保留。单目还支持混用旧 Skill 和新版适配、关闭开局扫描或将主动转向次数设为 0。下面两条预检命令演示历史版本与混合配置。原始入口移除 `--check-only` 后即会正式评测，务必保留指定的 `--subset` 以限制全景评测范围。

```bash
ids=configs/subsets/harnessvln_r2r_rand100_ids.json
bash scripts/run_single_rgbd.sh --gpu 0 --subset "$ids" \
  --skill-version 2.0 --mv-version 2.0 --wp-version 1.0 \
  --max-turns 3 --output work/single_s20_m2_w1 --check-only
bash scripts/run_vln_features.sh --gpu 0 --benchmark r2r --subset "$ids" \
  --harness-config configs/harness_ablation/structured_skill_movement.json \
  --mv-version 1.0 --output work/panorama_s20_m1 --check-only
```

[单目说明](../single_rgbd/README.md)列出了 `--no-initial-scan` 和 `--max-turns` 的语义。全景可用 `skill21_movement.json` 切换到 Skill2.1。原版 `gpt_vln` 入口保持独立。

## 4. 续跑和交接结果

- 首次运行先让一个进程完成 CLIP 缓存提取。同一输出目录同时只运行一个进程。需要独立复测时指定新目录，例如 `--output work/d_repeat02`。
- 暂停 D 组可执行 `touch work/r2r100_single_d/PAUSE`，等待当前任务完成。恢复时移走该标记并重新执行原来的正式命令。保持机器和 WSL 运行，关闭 WSL 会终止其中的进程。
- 已有 `episodes/<id>/result.json` 的任务会跳过。单目自动归档未完成轨迹并从该任务起点重试。全景若报告 `Partial episode requires inspection/archive`，先检查日志，在进程退出后把对应未完成目录移到 `episodes/` 外归档，保留已计分目录。
- `harness_protocol.json` 会校验配置、源码与资源。版本、代码、任务清单或输出路径改变时用新目录。旧版算法可选，旧提交的未完成目录应使用原提交续跑。
- 单组进度按已写入的结果计数，例如 `find work/r2r100_single_d/episodes -name result.json | wc -l`。以 `summary.json` 中 `complete=true` 且 `completed=expected=100` 为完成标准。
- 交接时记录 Git 提交号、执行命令、模型名、`requested_subset.json`、`harness_protocol.json`、`summary.json` 和逐条指标。检查路径信息后仅在组内共享需要的文件。按 episode ID 配对，单独注明中断重试。固定的 100 条用于开发对比，正式泛化结论应另外验证。

| 需要核对的内容 | 输出位置 |
|---|---|
| 逐条评分 | `episodes/<id>/result.json` 的 `metrics`。NE 为 `distance_to_goal`，TL 为 `path_length`，单位为米。OSR、SR、SPL、nDTW、sDTW 对应 `oracle_success`、`success`、`spl`、`ndtw`、`sdtw`，乘 100 后报告百分数 |
| 证据编号与状态更新 | `task_state_updates.jsonl` |
| 移动状态、实际位置与残差 | `execution_history.json` 和 `movement_receipts.jsonl` |
| 单目扫描和主动转向 | `turns.jsonl`、`low_level.jsonl` |
| WP2.0 的帧来源、朝向与航点 | `waypoint_observations.jsonl` |

## 5. 离线回归

在仓库根目录的 `rsi` 环境中执行。以下检查不调用模型 API。

```bash
export PYTHONPATH="$PWD/benchmarks:$PWD"
python -m unittest discover -s benchmarks/tests
python -m unittest discover -s vln_harness/tests
python -m unittest discover -s single_rgbd/tests
```

如需验证传感器和真实转向，准备好场景、权重及本地配置后运行 `python single_rgbd/tests/smoke_single_rgbd.py --mv-version 2.0 --wp-version 2.0`。该测试使用固定动作，不能用作模型测评成绩。
