# RxR-CE 全景模式下的 tryout 与 MV1.0

本模块提供独立的可选入口 `python -m vln_harness.rxr_tryout`。入口只接受 RxR、已开启的 MV1.0、30° 转向、关闭滑移和原生 tryout 开关。R2R 和原来的 RxR 入口不加载本控制器。新实验必须使用独立结果目录，启动时会将控制器源码哈希与选项写入评测协议。

## 执行规则

- 每个高层指令最多允许一次局部试探。包含回退路段的指令也共用一次机会。第一次前进碰撞时执行试探。
- 按环境种子和 episode ID 独立确定首次试探从左侧或右侧开始，依次检查相对原朝向的 90°、60°、30°、−30°、−60°、−90°，或上述顺序的镜像。每个方向执行一次前进。发生的移动和碰撞均保留。
- 当某次试探的实际三维位移达到 MV 的最小进展阈值（本实验 0.03 米）时，恢复原朝向并重试一次受阻前进。六次均未达到阈值时也尝试恢复原朝向。环境结束或动作预算耗尽时立即停止。
- 移动回执、阻塞检测、历史路径校验、图节点处理、抑制逻辑和停止判据仍交给现有 MV1.0。试探不调用模型，不访问评分目标、参考路径或导航网格。全部试探动作经过原有 `wrap_act`，进入步数、碰撞、路径长度和评分。
- 此实现采用双侧试探。本实验限制为每条高层指令一次，并以实际进展阈值排除微小抖动。

## 运行一个新的对照实验

在已配置好的项目根目录、激活 rsi 环境后执行。以 4 条诊断样本为例，先写入新目录并预检。确保已配置模型、RxR 数据和权重。

```bash
mkdir -p work/rxr_tryout_example
printf '%s\n' '["219","499","1324","3244"]' > work/rxr_tryout_example/ids.json
export PYTHONPATH="$PWD" LD_LIBRARY_PATH="$CONDA_PREFIX/lib:${LD_LIBRARY_PATH:-}"
export TOPOJEV_PROJECT_ROOT="$PWD" BENCHMARK_HARNESS_CONFIG="$PWD/configs/harness_features.json"
python -m vln_harness.rxr_tryout --benchmark rxr --languages en-US \
  --harness-config configs/harness_ablation/skill21_movement.json \
  --movement-validation on --mv-version 1.0 --experience-mode off \
  --completion-review off --gpu 0 --subset work/rxr_tryout_example/ids.json \
  --output work/rxr_tryout_example/results --check-only
```

去掉 `--check-only` 会发起实际模型请求。已有实验目录不得跨配置合并。可通过以下命令执行无需模型请求的测试。

```bash
python -m unittest vln_harness.rxr_tryout.test_tryout vln_harness.tests.test_adapters
```

## 日志

每条路线的 `tryout.jsonl` 仅在触发试探时生成。每条事件的 `collision_step` 是触发碰撞时的底层步号，`end_step` 是试探结束后的步号。两者之差为该次试探内部耗用的动作数。`shift_deg` 记录首次达到进展阈值的试探角度，不能据此判断航点或导航任务成功。可用 `execution_history.json` 的逐回合累计步数定位事件，再核对 `low_level.jsonl` 和 `result.json`。
