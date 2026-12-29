# TopoJev · 无需额外训练的具身导航框架

**[项目主页](https://shannanshouyin.github.io/TopoJev/)** · [技术报告](https://shannanshouyin.github.io/TopoJev/#technical-report)（即将发布）

[English](../README.md) · [安装与运行](SETUP.md) · [方法与案例](METHOD.md) · [实验结果](RESULTS.md)

![TopoJev 全局节点选择、RouteSkills 与移动校验](../assets/overview.png)

TopoJev 把已访问位置和待探索航点组织成一张持续更新的拓扑图。多模态模型选择目标节点，控制器负责沿图移动。一次决策可以穿过多个已访问的位置。执行结束后，智能体根据实际落点继续规划。

- **Base** 是带有在线拓扑图、视觉记忆和全局节点选择的基础智能体。
- **RouteSkills** 根据指令进度选择检查条件。例如“穿过门，再左转”需要先确认是否已经过门。
- **Movement Validation（MV）** 根据实际位移和落点区分到达、部分到达与受阻。受阻后，智能体可以改选其他航点。

| 评测 | 观测 | 任务数 | SR ↑ | SPL ↑ |
|---|---|---:|---:|---:|
| R2R-CE 验证集未见场景 | 全景 | 1,839 | 69.77 | 58.77 |
| RxR-CE 未见场景验证集（美式英语） | 全景 | 1,223 | 67.21 | 53.09 |
| HM3D-v2 验证集 | 全景 | 1,000 | 83.90 | 43.50 |
| HM3D-OVON 未见场景验证集 | — | 3,000 | 65.47 | 46.17 |
| R2R-CE Native100 | 全景 | 100 | 78.00 | 68.36 |
| R2R-CE Native100 | 单视角 | 100 | 65.00 | 56.18 |

指标单位为百分数。OVON 汇总未记录相机配置。Native100 用于开发与配置选择，保留数据集原始起始位姿。全景每个位置使用 12 个方向的观测。单视角使用 640 × 480、79° 水平视场角的 RGB-D 相机，开局原地环视，移动后只接收前向画面，可主动转向。

完成[环境和数据准备](SETUP.md)后，在项目根目录执行下列预检。预检不请求模型。

```bash
conda activate rsi
export LD_LIBRARY_PATH="$CONDA_PREFIX/lib:${LD_LIBRARY_PATH:-}"
python scripts/evaluate.py panorama
python scripts/evaluate.py single
python scripts/evaluate.py panorama-v20 --full
```

按照[模型配置](SETUP.md#model-access)设置服务地址、模型名和密钥。正式运行时在对应命令末尾追加 `--run`。此操作会向服务商发送指令和图像，并可能产生费用。原始任务、权重、密钥和运行日志均由用户自行保管。
