# MV2.0 与单视角 WP2.0

两个开关独立。历史配置使用 MV1.0 和 WP1.0。全景入口只需要选择 MV 版本，单视角默认 Skill2.1。代码或配置变化后使用新输出目录，历史运行协议包含源码哈希。

## 预检

以下示例使用同一组 100 个 R2R-CE val_unseen ID。保留 `--check-only` 只检查资源和协议。移除后会调用付费 API。

```bash
# 在 TopoActNav 仓库根目录执行
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate rsi

bash scripts/run_single_rgbd.sh --skill-version 2.1 --mv-version 2.0 --wp-version 2.0 \
  --output work/r2r_rgbd_skill21_mv2_wp2_001 --check-only

bash scripts/run_vln_features.sh --benchmark r2r --gpu 0 \
  --subset configs/subsets/harnessvln_r2r_rand100_ids.json \
  --harness-config configs/harness_ablation/skill21_movement.json \
  --mv-version 2.0 --output work/r2r_pano_skill21_mv2_001 --check-only
```

单视角的两个版本参数可以分别改为 `1.0`。全景仅测 V0 + MV 时，使用 `configs/harness_ablation/movement_only.json`。MV 版本也可写成配置字段 `"mv_version": "2.0"`，需要同时启用 `movement_validation`。协议文件 `harness_protocol.json` 保存版本选择。

## MV2.0

- 保留原始动作、实际三维位置、三维残差和评分。执行器沿用 0.35 m 到达容差、0.03 m 最小进度和 3 步停滞阈值。没有移动前的深度风险评估。
- 只在最后一段前往预测航点、原判断为命令执行结束后仍未到达时检查高度变化。要求整条路线无碰撞，至少两次前进，有水平进展，终点水平误差达标，候选高度与来源节点相差不超过 0.10 m，且与最后一段出发点的高差不超过原到达容差。
- 净升降至少为最小进度，且占累计绝对升降的 80% 以上。最大单步升降不超过底层步长加最小进度，净升降不超过累计水平移动量加最小进度。这些是可复核的保守启发式条件。满足条件时记录 `reached / elevation_progress`。这只表示对预测航点的移动已完成。回溯已访问节点和 STOP 保留三维校验。
- 回执包含水平残差、垂直残差、实际升降、最后一段的水平进度比例和运动方向。每段有独立回执。第一次数值偏差或部分前进给出 `discouraged_move_ids`，仍允许选择。遇到受阻或同一接近位置和目标在 6 次决策内重复失败，之后 3 次移动决策禁止从附近重试。位置匹配半径 0.75 m，目标匹配半径 0.50 m，均使用三维距离。移动成功后清除相近目标的失败记录。
- 复查 `execution_history.json` 和每次决策的 `context_*.json`。实际移动状态与任务的语义完成度分别处理。

## WP2.0

- 保留 640×480、79° HFOV 单相机和开局真实扫描。开局 12 帧直接沿用原网络。移动后清空缓存，原地转向将同位置真实深度帧按相机朝向重新对齐。模型仍然只接收当前采集的 RGB-D 或显式请求的历史帧。
- 按针孔相机内参把测量值重投影到原网络 90° 方形深度输入。只使用观测过的射线，优先选更正对的源相机。未覆盖像素填零，未观测方向不参与注意力键值计算。虚拟槽位只用于神经网络内部计算。
- 用同一组预训练权重分别处理原始单帧输入和校准上下文，等权混合方向距离概率。若原网络已有距离至少 1.5 m 的峰，优先保留其中最远的一个，同距离选择分数最高者。之后沿用原网络的非极大值抑制和 5 个候选上限。当前视窗外不会新增候选，过去发现的拓扑节点仍可使用。没有几何辅助航点生成或额外 API 调用。每个单帧增加一次单图深度编码和预测头计算。
- `waypoint_observations.jsonl` 记录真实帧来源、对齐角度、有效槽位、候选方向和距离。单帧的有效像素比例按槽位统计。角度以逆时针为正，槽位按 30° 递增。没有任何有效深度的单帧不会插入新候选。

## 离线回归

```bash
export PYTHONPATH="$PWD/benchmarks:$PWD"
python -m unittest discover -s benchmarks/tests
python -m unittest discover -s vln_harness/tests
python -m unittest discover -s single_rgbd/tests
python single_rgbd/tests/smoke_single_rgbd.py --mv-version 2.0 --wp-version 2.0
```

最后一条使用 GPU 和真实场景，但动作由固定脚本给出。定位和停止仍需正式导航实验评估。

## 实现时的离线核对结果

对 Skill2.0 + MV1.0 的历史动作逐段回放，保留既有路线及碰撞记录。单视角 100 条原有 174 次移动未抵达，26 次符合新升降条件。全景 1,839 条原有 1,979 次未抵达，1,032 次符合新条件。已发生碰撞的路线没有被宽松判定为到达。未验证这些变更对后续模型选择的影响。

使用历史 100 条开局扫描，将 12 个朝向分别作为独立单帧，无转向历史。以 Habitat 导航网格离线模拟转角量化、前进及滑动，估算可达性。模型运行时不读取导航网格或目标坐标。1,200 个朝向中，至少有一个可达候选的数量从 1,090 增至 1,119。至少有一个 1.5 米及以上可达候选的数量从 280 变为 278。这些朝向参与了方案选择，结果仅用作开发诊断。它们不能代表独立测评、转向融合收益或最终 SR、SPL。
