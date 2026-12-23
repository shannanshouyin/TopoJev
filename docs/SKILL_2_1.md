# TopoJev Skill2.1

Skill2.1 沿用 Skill2.0 的指令拆分、完成条件和动作预算，统一单视角 RGB-D 与全景的视觉证据编号。它不发起额外的模型请求。CR 仍是单独开关。

## 证据编号

- `obs:S` 表示第 S 次决策观察。`obs:S:vN` 表示这次观察里实际采集的第 N 个视角。每次主动转向后都会生成新的观察编号，即使智能体还在同一个节点。
- 模型应从 `task_representation.evidence_catalog` 中复制编号。每次观察的 `view_refs` 列出可引用的完整视角编号。单视角帧名 `obs0_v3` 与第 0 次全景上的 `v3` 都会在对应模式下解析为 `obs:0:v3`。全景短编号仅适用于当前全景，查看历史图像后需要完整编号。
- `exec:I` 表示已有的移动回执，不能单独证明已完成子任务。`inspect:S:node` 仅在返回图像后可用。不存在的视角、未来观察、尚未返回的检查结果仍会导致整次状态更新被拒绝。
- `task_state_updates.jsonl` 记录规范化的引用与校验结果。编号校验只确认引用有效，图像内容能否证明完成仍需由模型判断。开启 CR 时，复核视角沿用其原始全景图。

## 选择版本

单视角默认使用 Skill2.1，可用 `--skill-version 2.0` 选择旧版。全景沿用原配置的版本，启用新版时在 `configs/harness_ablation/` 下选择配置。

| 配置文件 | MV | CR |
| --- | --- | --- |
| `skill21_only.json` | 关 | 关 |
| `skill21_movement.json` | 开 | 关 |
| `skill21_review.json` | 关 | 开 |
| `skill21_review_movement.json` | 开 | 开 |

以下命令只预检同一组 100 条 R2R-CE val_unseen 任务，不调用模型。正式测试需移除 `--check-only`，会产生 API 费用。代码或配置变化后请使用新输出目录，运行协议会检查源码哈希及版本。

```bash
# 在 TopoJev 仓库根目录执行
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate rsi
bash scripts/run_single_rgbd.sh --skill-version 2.1 --output work/r2r_rgbd_sol62_skill21_001 --check-only
bash scripts/run_vln_features.sh --benchmark r2r --gpu 0 \
  --subset configs/subsets/harnessvln_r2r_rand100_ids.json \
  --harness-config configs/harness_ablation/skill21_movement.json \
  --output work/r2r_pano_sol62_skill21_001 --check-only
```
