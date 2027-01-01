# TopoActNav · 基于全局拓扑动作空间的免训练具身导航框架

Jiankun Peng<sup>1,2</sup> · Yongheng Li<sup>3</sup> · Junjie Huang<sup>4</sup> · Shuangshuang Hu<sup>2</sup> · Junyu Luo<sup>5</sup> · Jiangyuan Mei<sup>5</sup> · Jiyong Tan<sup>5*</sup> · Jianyuan Guo<sup>1*</sup>

<sup>*</sup> 通讯作者

<sup>1</sup> City University of Hong Kong<br>
<sup>2</sup> University of Chinese Academy of Sciences<br>
<sup>3</sup> Yunnan University<br>
<sup>4</sup> Peking University<br>
<sup>5</sup> Shenzhen Intelligent Magic Cube Robot Co., Ltd.

**[项目主页](https://shannanshouyin.github.io/TopoJev/)** · [技术报告](https://shannanshouyin.github.io/TopoJev/#technical-report)（即将发布）

[English](../README.md) · [安装与运行](SETUP.md) · [方法与案例](METHOD.md) · [实验结果](RESULTS.md)

![模型选择视野外的前沿节点 g7，控制器执行四段路径](../assets/overview.png)

**走过一个岔路口后，智能体能否直接选择刚才看到的门口？** TopoActNav 将沿途发现的前沿节点保存在持续更新的拓扑图上。即使目标已经离开视野，冻结的多模态大语言模型仍可回看历史观测并选择它。

- **全局拓扑动作空间** 让模型可以选择此前发现、尚可到达的前沿节点，也可以指定一个已访问位置作为停靠点。
- **分层执行** 将目的地选择和具体移动分开。图中的一次 `move(g7)` 经过节点 1、2、3，控制器执行四段路径，中间无需再次调用模型。
- **RouteSkills** 从专家轨迹和指令中提炼出 18 项技能，依据当前指令进度激活至多两项。例如“穿过门，再左转”需要先确认是否已过门。
- **移动校验（MV）** 在每一段结束后检查实测位置。若未到达或遇到阻挡，智能体会中断当前路线，从实际落点重新规划。

| 评测 | 观测 | 任务数 | SR ↑ | SPL ↑ |
|---|---|---:|---:|---:|
| R2R-CE 验证集未见场景 | 全景 | 1,839 | 69.77 | 58.77 |
| RxR-CE 未见场景验证集（美式英语） | 全景 | 1,223 | 67.21 | 53.09 |
| HM3D-v2 验证集 | 全景 | 1,000 | 83.90 | 43.50 |
| HM3D-OVON 未见场景验证集 | 全景 | 3,000 | 65.47 | 46.17 |
| R2R-CE Native100 | 全景 | 100 | 78.00 | 68.36 |
| R2R-CE Native100 | 单视角 | 100 | 65.00 | 56.18 |

指标单位为百分数。Native100 用于开发与配置选择，保留数据集原始起始位姿。全景每个位置使用 12 个方向的观测。单视角使用 640 × 480、79° 水平视场角的 RGB-D 相机，开局原地环视，移动后只接收前向画面，可主动转向。

完成[环境和数据准备](SETUP.md)后，在项目根目录执行下列预检。预检不请求模型。

```bash
conda activate rsi
export LD_LIBRARY_PATH="$CONDA_PREFIX/lib:${LD_LIBRARY_PATH:-}"
python scripts/evaluate.py panorama
python scripts/evaluate.py single
python scripts/evaluate.py panorama-v20 --full
```

按照[模型配置](SETUP.md#model-access)设置服务地址、模型名和密钥。正式运行时在对应命令末尾追加 `--run`。此操作会向服务商发送指令和图像，并可能产生费用。原始任务、权重、密钥和运行日志均由用户自行保管。
