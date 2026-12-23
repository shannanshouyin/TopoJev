# TopoJev 单视角 RGB-D 模式

适用于 R2R-CE val_unseen。入口为 `scripts/run_single_rgbd.sh`。已有全景入口及其结果保持原样。默认组合为 V0、Skill2.1、MV，关闭 CR 和经验库，使用 TopoJev 的 `api.txt` 及原有 Responses 接口。每一次模型响应都由 `benchmarks/planner.py` 校验为 `gpt-6.2-sol`。

## 使用

默认保留 MV1.0 和 WP1.0。使用 `--mv-version 2.0` 和 `--wp-version 2.0` 可分别启用新版，详见 [MV2.0 与 WP2.0](../docs/MV2_WP2.md)。

在 WSL 中运行预检查。它只核对配置、任务清单和资源。

```bash
# 在 TopoJev 仓库根目录执行
source "$(conda info --base)/etc/profile.d/conda.sh"
conda activate rsi
bash scripts/run_single_rgbd.sh --output work/r2r_rgbd_sol62_skill21_001 --check-only
```

下面的命令会调用付费 API，默认使用与 V0+MV 一致的 100 个原生起始位姿。额外提供 `--subset 文件路径` 可选择其他 ID 清单。

```bash
bash scripts/run_single_rgbd.sh --output work/r2r_rgbd_sol62_skill21_001
```

- 通过 `--skill-version 2.0` 可选择旧版判定逻辑。请使用新输出目录。详见 [Skill2.1 说明](../docs/SKILL_2_1.md)。
- 增加 `--no-initial-scan` 可直接从单帧开始。
- `--max-turns 3` 是每次决定移动或停止前的转向上限。设为 0 可关闭主动转向。开局完整扫描时不重复提供转向。
- 对不同配置分别使用新输出目录。重复运行相同命令时跳过已完成的任务，未完成的记录归档到 `incomplete_attempts` 后从该任务起点重跑。
- 在输出目录创建 `PAUSE` 文件可在下一个 episode 前暂停。恢复前移走该文件。

## 观察和转向

模拟器仅注册一对同位置、同朝向的 RGB 和深度传感器。两者均为 640×480、水平视场角 79°。默认开局用 24 个左转 15° 的真实动作转一圈，以起始朝向为 0°，每隔 30° 记录一对 RGB-D，最后恢复起始朝向。模型在开局获得带朝向的 12 对图像。之后每次移动或主动转向仅获得一对当前图像。历史检查只能调取已保存的证据。

`turn` 是模型可选择的结构化动作。保留 Skill2.0 的 `task_state`，将 `node_id` 设为当前节点，`turn_degrees` 表示相对于当前朝向的角度。左转为正、右转为负，可选 ±60°、±90°、±120° 或 180°。其他动作该字段为 0。每次实际可用的角度列在 `legal_turn_degrees`，排除本轮已看过的朝向。模型在路口、开阔空间或线索不足时自主判断是否转向。转完保留新朝向，更新可见候选点并重新决策。每次转向都会消耗底层步数和一次后续决策请求。导航上限仍为 15 次移动或停止决策。没有引入额外的路口检测器。

图像目录中 RGB 为 JPEG，原始归一化深度按 0 到 10 米换算成 16 位毫米 PNG。模型同时接收原尺寸 RGB 和与之配准的灰度深度图，亮处近、暗处远、黑色无有效深度。仅航点网络内部会将输入缩放至其预训练尺寸。

两个版本均使用原 R2R 90° 全景航点预测器权重。WP1.0 在单视角阶段只输入当前帧，其余 11 个方向特征置零，候选提取前屏蔽超出 ±39.5° 的方向。历史观测产生的候选仍可保留。此适配没有重新训练，窄视角下的候选质量需要通过实验评估。

## 核验

- `turns.jsonl` 记录每次扫描与转向的位置、实测朝向、实际步数和帧数。
- `low_level.jsonl` 记录每一个底层动作。仅转动时路径长度不增加。
- `context_*.json` 记录当前观察及允许的角度，`decisions.jsonl` 记录模型动作，`images/obs_*/` 保存各次观察。
- `result.json` 和 `summary.json` 沿用原导航评分口径。查看 `status.json` 的 `turn_calls` 可单独统计主动转向次数，初始扫描不计入该字段。

从项目根目录、在 rsi 环境下执行离线测试。集成测试使用 GPU 和真实场景，决策由固定脚本产生。临时结果在测试结束后移除。

```bash
PYTHONPATH="$PWD" python -m unittest discover -s single_rgbd/tests
PYTHONPATH="$PWD" python single_rgbd/tests/smoke_single_rgbd.py
```
