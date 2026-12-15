# TopoCompass：模块原理、代码结构与新设备迁移说明

更新日期：2026-12-15。本文对应 **skill2.0 + 进度复核 revision 2 + API 客户端解析/有限重试修复** 的最新发布代码。

本说明可用于项目交接、GitHub 发布及迁移到新 Linux GPU 设备。本文的路径和命令均从解压后的仓库根目录执行；新实验使用新的结果目录。

## 1. 当前项目做什么

TopoCompass 保留 ETP-R1 的在线拓扑图、RGB-D 航点预测、全景编码和连续环境执行基础，将高层导航与停止决策交给 GPT API。可选模块包括训练 GT 经验检索、skill1.0、skill2.0、移动结果校验和子任务进度复核。

**当前 GPT harness 是免训练的推理/评测链路**：不会在本地训练 GPT，也不会通过评测更新 ETP 权重。训练 GT 经验提取是 API 驱动的数据处理，不是模型参数训练。仓库保留 ETP-R1 上游训练代码；若新设备需要进行 ETP 微调或其他训练，另见 `docs/ETP-R1_UPSTREAM_README.md`，需要额外准备训练集、训练配置及计算资源。本文启动命令只执行检查或评测。

支持范围：

| 功能 | R2R / RxR | HM3D-v2 / OVON |
|---|---|---|
| GPT 高层决策、拓扑导航 | 支持 | 支持 ObjectNav 任务适配 |
| 移动结果校验 | 支持，保留各自原生动作参数 | 支持 |
| 训练 GT 经验：legacy / on_demand / sparse | 支持 | 支持作为可选先验，效果需独立评测 |
| skill1.0 / skill2.0 | 支持指令导航 | 当前不支持 |
| 子任务进度复核 | 支持，要求 skill2.0 | 当前不支持 |

RxR 的非英语指令可保留状态跟踪，但当前 skill2.0 的词法匹配主要针对英语，不能据此声称多语言规则匹配同样有效。LHPR 历史分支保留用于追溯，当前没有将其作为已验证的推荐运行流程。

## 2. 总体执行链路

```mermaid
flowchart TD
    A[任务指令与 Habitat RGB-D 观察] --> B[ETP 航点生成、全景编码]
    B --> C[在线拓扑图、访问历史、候选航点]
    C --> D[构建 GPT 上下文]
    E[可选 GT 经验或 skill 表征] --> D
    D --> F[GPT 导航决策与可选进度更新]
    F --> G{进度复核开关及触发条件}
    G -->|无需复核或通过| H[执行合法动作]
    G -->|未通过| I[保留进度并反馈重规划]
    I --> F
    H --> J[原生控制或可选移动校验]
    J --> A
    J --> K[动作反馈、日志、token 与耗时]
```

主要动作：

- `move`：选择合法 frontier，先沿已访问图路径回走，再前往候选航点。
- `inspect`：读取已存储的历史观察，不会凭空获得未访问位置的相机视图。单次高层决策最多两次观察查询。
- `stop`：选择合法已访问节点；若不是当前位置，执行器尝试实际返回后停止。
- `recall`：仅历史 `on_demand` 经验模式开放，不是所有实验都存在的动作。

候选 frontier 的关联图片来自其被发现时的来源位置，不等于候选位置本身的观察。评测 GT 目标、目标距离、成功标签和参考轨迹用于计分，不进入导航或复核 GPT 的输入。

## 3. V0：基础版本

V0 不注入经验/skill，不启用移动校验和进度复核。GPT 接收完整指令、当前全景、在线图、合法节点和历史执行反馈，输出 `action` 与 `node_id`。

应区分两个入口：

| 入口 | 用途 | 重要区别 |
|---|---|---|
| `gpt_vln/` | 保留原始 V0 与 ETP baseline 评测 | 使用原始 API 客户端和原始异常处理 |
| `vln_harness/` + `off.json` | 在共享 harness 下关闭所有新增功能 | 使用最新共享客户端；不等于历史 V0 的源码逐字复现 |

最新版 API 兼容修复在 `benchmarks/planner.py`。**没有修改历史 `gpt_vln/planner.py`**。后续做新的消融对比，建议所有组合统一通过共享 harness 运行；复现历史 V0 则使用原始入口及其记录的环境、配置与权重，并注明不同实验的来源。

## 4. GT 经验库及触发方式

经验库由 R2R 与英语 RxR 的训练指令、训练 GT 几何及动作信息提取，冻结版包含 30,815 条训练指令来源、54,271 条规则。这里的训练先验不等于实测失败恢复案例。在线检索不会把全部 JSONL/SQLite 交给 GPT。

| 模式 | 检索/注入方式 |
|---|---|
| `off` | 关闭训练经验 |
| `legacy` | 按指令本地选取规则，在后续每次导航请求固定注入 |
| `on_demand` | GPT 主动选择 `recall`；不调用就不会检索。历史实验出现过完全不触发的情况 |
| `sparse` | 首次 GPT 导航决策，以及每次移动失败后的下一次导航决策，由程序自动检索和注入 |

本地使用 SQLite FTS5/BM25，最多返回 3 条、约 4,200 字符的记录预算。`sparse` 没有每个 episode 的触发次数上限，也不需要额外的检索专用 GPT 请求。失败状态依据执行反馈判断，不由 GPT 自报成功与否决定。即使关闭移动校验，原生控制适配仍可记录移动结果用于经验触发，但不会执行校验模式的路线中止和图更新保护。

`on_demand` 区分 `training_prior` 与 `episode_memory` 两层；单次决策最多两次 recall。检索本身在本地完成，但返回文本进入 GPT 上下文后仍计入输入 token。skill 模式与训练经验模式在当前配置校验中互斥：开启 skill 时必须 `experience_mode=off`。

## 5. skill1.0：完整规则上下文

运行配置为 `skill_mode=full`。`benchmarks/skill_guidance.py` 从 `skills/vln-instruction-guidance/` 的规则资料构建提示，每次导航请求附带全部 18 条条件规则及证据要求。

- GPT 在正常导航决策中判断规则适用性。
- 不调用训练经验库，不额外调用一次 GPT 来“读取 skill”。
- 输出仍为 `action`、`node_id`，没有 skill2.0 的显式任务状态。
- “18 条都已加载”不代表能够从动作日志证明每条规则的实际作用。

实验的 full 模式采用完整规则注入，与 `SKILL.md` 面向通用代理所描述的渐进式文件读取方式有区别。规则内容与来源记录分别位于 `references/*.md` 和 `references/provenance.json`。

## 6. skill2.0：条件约束与持续任务状态

运行配置为 `skill_mode=structured`，核心代码 `benchmarks/task_representation.py`。

### 6.1 指令如何分段

代码按句末标点、分号以及 `then` / `and then` 等文本边界切分，生成 `c0`、`c1` 等稳定编号及原文位置。不会任意按每个 `and` 切分，也没有额外的 GPT 任务分解调用。这是文本分段，不保证每段恰好对应一个语义原子动作。

### 6.2 当前阶段如何确定

初始阶段为第一段。之后由导航 GPT 在正常动作响应中提出 `active_clause_id` 和进度更新，程序验证编号、状态类型和证据引用后接受。当前帧构造上下文时使用上一次已接受的阶段，GPT 可结合新观察修正它，包括向前推进或回退。移动到达本身不会自动推进指令阶段。

### 6.3 每步最多两条约束如何选

18 条规则被表征为带 `condition`、`completion_evidence`、`avoid` 的条件约束：

1. 针对当前段进行预定义英语词法模式匹配。
2. 跨门后转向等 5 类顺序关系规则可同时查看相邻段。
3. 终点类规则仅在最后一段作为候选；中间地标规则排除最后一段。
4. 按命中的规则所含模式数量降序排列，再按规则 ID 确定性排序，取前两条。
5. 没有匹配项时可以是零条，不强行凑满两条。

这不是基于 GT、奖励或置信度学习的选择器；词法命中只产生适用候选，是否满足条件仍需要结合当前指令与观察判断。

### 6.4 状态与证据

导航响应的简化示例（具体编号须存在于当前任务）：

```json
{
  "action": "move",
  "node_id": "g7",
  "task_state": {
    "active_clause_id": "c1",
    "clause_updates": [
      {"clause_id": "c0", "status": "satisfied", "evidence_refs": ["obs:3"]}
    ],
    "goal_status": "unconfirmed",
    "goal_evidence_refs": []
  }
}
```

每次最多提交 4 项段落更新；状态为 `pending/satisfied/uncertain`，终点判断为 `unconfirmed/supported/contradicted`。证据编号包括 `obs:<step>`、`inspect:<step>:<node>`、`exec:<index>`。声称完成须含观察证据，不能仅凭执行回执。

不开进度复核时，这一层只验证结构和引用，不能证明视觉判断正确。任务状态在 episode 内持续保留并写入日志，**不是 Habitat 中途状态的可恢复快照**。

## 7. 移动结果校验

开关为 `movement_validation`，可独立开启或关闭。共享算法位于 `benchmarks/movement.py`，VLN 适配位于 `vln_harness/control.py` 和 `environment.py`。

- 根据真实当前位置和目标位置执行转向、前进；R2R/RxR 使用各自原生动作步幅与转角。
- 默认距航点的三维欧氏距离不超过 **0.35 m**，判定 `reached`。
- 连续 **3 次前进**的实际位移均小于 **0.03 m**，判定 `blocked`。
- 指令序列结束仍未到达、动作预算耗尽等，记录为 `partial` 或相应中止原因。
- 一段路线失败即中止后续路线段，回传实际落点、距离残差和行走距离。
- 图的前驱使用实际确认到达的节点；失败 frontier 保留，按目的地与接近位置抑制立即重复尝试。
- 返回历史节点执行 STOP 时也检查到达情况。

移动校验只确认物理执行，不确认“该航点是否满足语言指令”。**0.35 m 是航点到达容差，不能与 R2R 的 3 m 任务成功阈值混淆。**

## 8. 进度复核：独立开关，当前 revision 2

开关为 `completion_review`；要求 `skill_mode=structured`、训练经验关闭，仅支持 R2R/RxR。参考 Three-Step Nav 的 Look Backward 思路独立实现，不是该方法的完整复现，具体出处见 `docs/COMPLETION_REVIEW.txt`。

### 8.1 四类触发条件

1. 原待完成/不确定的段落首次声明为 `satisfied`。
2. `active_clause_id` 向后推进，包括未显式标记前段完成的跳转。
3. 当前终点判断首次从非 supported 变为 `supported`。
4. 每次 GPT 提出的 STOP。

普通移动或观察、移动失败本身不必然触发；一次回答中的多个声明合并为一次复核请求。

### 8.2 复核输入及输出

使用额外的一次 GPT 请求，提供完整指令、最近一次已接受的状态、提议的状态与动作、当前画面、子任务开始画面、引用的历史画面以及最近执行记录。最多 8 张不同图片、最近 8 条执行记录。历史节点 STOP 会补充该节点实际保存的画面。

每项声明返回 `accept/reject/uncertain` 和证据引用。只有所有声明都接受，才提交整份新状态并放行动作。拒绝或不确定则保留原状态、暂不执行动作，反馈给原导航 GPT 重新规划。复核不生成替代路线，也不读取评测 GT。

### 8.3 有限预算与耗尽行为

每次高层决策最多 2 次复核和 2 次反馈重规划。预算耗尽后：

- 合法 move/inspect 可以执行，但丢弃该动作携带的未复核状态更新，保留最近已接受的进度。
- 如仍提出 STOP，则在当前位置结束该 episode，记录 `completion_review_budget`，按实际落点正常计分，随后处理下一条任务。
- 下一导航步获得新观察后复核预算重置；inspect 不重置本次高层决策预算。

这里的预算终止不是“复核认可已经完成任务”，也不会自动计成功。高层导航预算用尽或无 frontier 的原生强制终止仍在复核之外。对历史 STOP 节点的认可只涉及该位置语义，不保证后续返回运动一定成功。

## 9. API 客户端与故障边界

共享客户端 `benchmarks/planner.py` 使用 Responses API、图像输入及 JSON Schema，要求响应模型名为 `gpt-6.2-sol`。这是当前网关的模型标识，换服务商需要确认实际可用名称，不能静默切换模型来完成同一实验。

2026-12-15 的修复仅改客户端：

- 优先读取 assistant 的 `final_answer` 消息；没有明确 final 时读取无 phase 的 assistant 消息。
- 只在同一消息内拼接文本片段，不把 commentary 与 final 的 JSON 拼在一起。
- 被选中的多个 JSON 若一致则去重；若冲突或不合法，则拒绝并有限重试。
- final 不合法时不退回 commentary 猜测动作。
- 格式/未完成响应最多尝试 3 次（初次 + 两次重试，等待 1、2 秒），每次都记录用量。
- 原有网络异常、408/425/429/5xx 等待重试机制保留。
- 模型不匹配、401/403、普通 400 等仍会使 worker 退出；格式重试耗尽也会退出。

**不要认为最新版本能自动消化所有网关错误。** 即使 HTTP 400 的文本写着“暂不可用”，当前仍按不可重试 HTTP 错误处理。导航/复核逻辑没有因为这次解析修复而改变。客户端测试使用故障响应的脱敏消息与 mock，不需要付费 API。

## 10. 代码结构与阅读顺序

```text
TopoCompass/
├── gpt_vln/                    原始 V0、ETP baseline、原始 API 客户端
├── vln_harness/
│   ├── runner.py               R2R/RxR 主循环、动作执行与计分
│   ├── protocol.py             数据选择、资源/版本记录、汇总
│   ├── environment.py          Habitat 环境注册与反馈适配
│   └── control.py              原生控制与移动校验衔接
├── benchmarks/
│   ├── planner.py              最新共享 API 客户端、响应解析与重试
│   ├── decision.py             move/inspect/recall 与复核调度
│   ├── experience.py           GT/skill 模式和上下文整合
│   ├── skill_guidance.py       skill1.0 提示构造
│   ├── task_representation.py  skill2.0 段落、约束及状态
│   ├── completion_review.py    进度复核与预算处理
│   ├── movement.py             真实位移校验与失败目的地抑制
│   ├── graph.py / memory.py    图维护、观察与历史证据
│   ├── harness_config.py       开关与实验协议冻结
│   ├── run_benchmark.py        ObjectNav 主入口
│   ├── simulator.py            ObjectNav 仿真适配
│   ├── geometry_backend.py     ETP 几何推理子进程接口
│   ├── evaluation*.py/json     ObjectNav 计分与阈值
│   └── tests/                 离线回归与响应故障样例
├── gt_experience/              训练 GT 提取、本地检索、历史失败集评测
├── skills/vln-instruction-guidance/  skill1.0 文本与来源记录
├── v0_full/                    历史 V0 全量协调器和持久化 worker
├── vlnce_baselines/            保留的 ETP-R1 模型、trainer 与控制基础
├── habitat_extensions/        任务传感器、指标和环境扩展
├── run_r2r/、run_rxr/          上游训练/评测配置
├── configs/
│   ├── harness_ablation/      各消融组合
│   ├── subsets/               固定 episode 编号与来源
│   ├── environment-rsi.yml    主导航环境
│   └── environments/          ObjectNav/后端环境记录
├── scripts/                   可迁移启动、检查与子集准备脚本
├── docs/                      模块说明、历史记录与本文
├── results/                   随代码保留的历史小样本数值结果
├── api.example.txt            API 配置模板，不含真实密钥
└── README.md                  安装入口与基础用法
```

推荐阅读顺序：`runner.py → decision.py → experience.py → planner.py`；再按需要阅读 `task_representation.py / completion_review.py / movement.py`。`v0_full/` 的历史准备/协调命令依赖当时的私有运行文件，不作为新设备默认入口。

## 11. 消融配置一览

以下文件均在 `configs/harness_ablation/`，必须显式指定，避免启动脚本默认选择 `harness_features.json`（开启移动校验与 sparse 经验）。

| 实验组合 | 配置文件 | 经验模式 | skill | 移动校验 | 进度复核 |
|---|---|---|---|---|---|
| 共享 harness 全关闭 | `off.json` | off | off | 关 | 关 |
| V0 + GT | `experience_only.json` | sparse | off | 关 | 关 |
| V0 + GT + 移动校验 | `both.json` | sparse | off | 开 | 关 |
| V0 + 移动校验 | `movement_only.json` | off | off | 开 | 关 |
| V0 + skill1.0 | `skill_only.json` | off | full | 关 | 关 |
| V0 + skill1.0 + 移动校验 | `skill_movement.json` | off | full | 开 | 关 |
| V0 + skill2.0 | `structured_skill_only.json` | off | structured | 关 | 关 |
| V0 + skill2.0 + 移动校验 | `structured_skill_movement.json` | off | structured | 开 | 关 |
| V0 + skill2.0 + 进度复核 | `structured_skill_review.json` | off | structured | 关 | 开 |
| V0 + skill2.0 + 移动校验 + 进度复核 | `structured_skill_review_movement.json` | off | structured | 开 | 开 |

`--movement-validation on|off`、`--completion-review on|off`、`--experience-mode ...` 可覆盖对应 JSON 项。skill 模式从 JSON 读取。没有把 skill 与训练 GT 经验同时启用的受支持组合。

## 12. 新设备迁移：环境、数据、权重

### 12.1 主环境

已运行过的基准环境：Linux x86_64、Python **3.7.12**、CMake **3.14.0**、PyTorch **1.9.1+cu111**、torchvision **0.10.1+cu111**、Habitat-Sim **0.1.7 headless**、Habitat-Lab **0.1.7**。新机器须检查 NVIDIA 驱动、GPU 架构与旧 PyTorch/CUDA 二进制的兼容性；旧环境不保证直接支持任意新 GPU。该包不是 ARM/Go2 板卡部署包。

```bash
# 在解压后的 TopoCompass 根目录执行
conda env create -f configs/environment-rsi.yml
conda activate rsi
bash scripts/install_python_dependencies.sh
bash scripts/install_cmake.sh
python scripts/check_environment.py
```

依赖记录和安装脚本已包含，但没有在另一台全新机器重建验证；旧包下载源、驱动兼容和系统库差异可能需要处理。上游 `environment.yaml` 是旧训练环境记录，不要替代上面的主环境文件。不要在无明确原因时升级 Python/PyTorch/Habitat 后继续同一结果目录。

### 12.2 必须单独迁移的资源

压缩包不含数据集、权重、完整经验数据库、API 密钥或实验原始日志。仅复制代码不能直接跑起来。

R2R 核心布局：

```text
data/scene_datasets/mp3d/<scene>/<scene>.glb
# 同时保留场景配套文件及目录结构
data/datasets/R2R_VLNCE_v1-3_preprocessed_xlmr/val_unseen/val_unseen.json.gz
data/datasets/R2R_VLNCE_v1-3_preprocessed_xlmr/val_unseen/val_unseen_gt.json.gz
data/logs/checkpoints/release_r2r_grpo/store/ckpt.iter270.pth
data/wp_pred/check_cwp_bestdist_hfov90
data/ddppo-models/gibson-2plus-resnet50.pth
pretrained/r2r_rxr_ce/mlm.sap_habitat_depth/store2/model_step_367500.pt
```

还须保留上游 extra-files 的全部相关资源及配置中引用的词表等。仓库中的 `bert_config/` 已随代码包含。R2R 主 checkpoint 的已记录 SHA256 为：

```text
8f90cebba7eefb9648054aa74e8c8664f23e643073ef033b99edfbe85c54f61c
```

RxR 另需 RxR guide 任务/GT、`release_rxr_grpo/store/ckpt.iter1320.pth` 和 `data/wp_pred/check_cwp_bestdist_hfov63` 等原生资源。直接参照 `run_rxr/iter_train.yaml` 及数据检查输出补齐。

GT 经验模式还需 `manifest.json`、`experiences.jsonl`、`experience.sqlite` 三个完整文件。JSONL 约 32.45 MiB，SQLite 约 107.30 MiB；只下载 JSONL 不足以在线检索。默认目录 `data/logs/gt_english_v1_20261206/library/`，也可在复制出的实验 JSON 中指定 `library_root`。已有库可直接迁移，无需再次付费提取。skill1.0/2.0 与进度复核实验不依赖这个完整数据库。

资源复制示例（按实际目录替换变量；会传输大文件）：

```bash
# 在新机器执行。目标必须先设为解压后的仓库绝对路径。
export TOPOCOMPASS_PROJECT_ROOT=/absolute/path/to/TopoCompass
export OLD_HOST=user@old-server
export OLD_PROJECT=/absolute/path/to/old/ETP-R1
mkdir -p "$TOPOCOMPASS_PROJECT_ROOT/data" "$TOPOCOMPASS_PROJECT_ROOT/pretrained"
rsync -aP "$OLD_HOST:$OLD_PROJECT/data/scene_datasets/" "$TOPOCOMPASS_PROJECT_ROOT/data/scene_datasets/"
rsync -aP "$OLD_HOST:$OLD_PROJECT/data/datasets/" "$TOPOCOMPASS_PROJECT_ROOT/data/datasets/"
rsync -aP "$OLD_HOST:$OLD_PROJECT/data/wp_pred/" "$TOPOCOMPASS_PROJECT_ROOT/data/wp_pred/"
rsync -aP "$OLD_HOST:$OLD_PROJECT/data/ddppo-models/" "$TOPOCOMPASS_PROJECT_ROOT/data/ddppo-models/"
rsync -aP "$OLD_HOST:$OLD_PROJECT/data/logs/checkpoints/" "$TOPOCOMPASS_PROJECT_ROOT/data/logs/checkpoints/"
rsync -aP "$OLD_HOST:$OLD_PROJECT/pretrained/" "$TOPOCOMPASS_PROJECT_ROOT/pretrained/"
```

上述例子复制整个数据目录，可根据目标实验只选择必需子目录。若原路径是软链接，先检查链接目标；`rsync -a` 保留软链接，远端目标可能无法在新机解析。经验库另行复制，不要复制整个日志目录来替代资源整理。

### 12.3 API 与网络

```bash
cp api.example.txt api.txt
# 在本机编辑 api.txt，填写有效密钥及带 /v1 的 base_url
chmod 600 api.txt
```

共享客户端从 `TOPOCOMPASS_PROJECT_ROOT/api.txt` 读取配置，密钥解析目前要求 `sk-` 前缀。它继承 HTTP_PROXY/HTTPS_PROXY/NO_PROXY；发布脚本没有硬编码旧服务器的本地代理。

原服务使用内网网关，新设备必须实际具备访问路径。旧机器上的 `127.0.0.1:17897` 不能直接复制后视为仍可用：它在新机器上指向新机器自身。通过 VPN 直连网关时，应按实际网络设置代理例外。HTTP 403“用户已被封禁”、数据库错误及上游超时是此前已观察到的服务问题，代码迁移本身不会修复这些错误。

## 13. 在新设备运行同一批 R2R 100 条

```bash
conda activate rsi
cd /absolute/path/to/TopoCompass
export TOPOCOMPASS_PROJECT_ROOT="$PWD"
export VLN_PYTHON="$CONDA_PREFIX/bin/python"

python scripts/check_assets.py

# 新的目录；仅检查资源和协议，不执行导航或调用 GPT
bash scripts/run_vln_features.sh --benchmark r2r --gpu 0 \
  --subset configs/subsets/harnessvln_r2r_rand100_ids.json \
  --harness-config configs/harness_ablation/structured_skill_review_movement.json \
  --output "$PWD/work/r2r_skill2_review_run001" --check-only

# 正式运行：会调用 API。与上一条使用完全相同的目录、配置和代码。
bash scripts/run_vln_features.sh --benchmark r2r --gpu 0 \
  --subset configs/subsets/harnessvln_r2r_rand100_ids.json \
  --harness-config configs/harness_ablation/structured_skill_review_movement.json \
  --output "$PWD/work/r2r_skill2_review_run001"
```

换消融组合时，同时更换 `--harness-config` 和输出目录。例如 `structured_skill_only.json` 配合 `work/r2r_skill2_only_run001`。明确指定配置即可，不必重复设置相同的 CLI 开关。

固定 100 条 ID 来源与核对记录在 `configs/subsets/`。**这里只沿用该 ID 集合，保留本项目原生起始位置/朝向，不是 HarnessVLN/Open-Nav 完整起始姿态协议的复现。** 不要把不同起始姿态的结果当作完全相同测试设置。

RxR 示例：将 benchmark 改为 `rxr` 并使用与其数据匹配的子集；不要传 R2R 的 100-ID 文件。省略 `--subset` 会选择对应 split/language 的全量任务，`--languages en-US` 可限制语言；这可能是大规模付费评测，应在明确要跑全量时使用。

VLN 发布启动脚本不自动选卡、不自动排队、不自动后台运行。`--gpu` 指定设备；原服务器的显存等待器属于运行管理脚本，没有混入本发布包。需要长期运行时可在自己管理的 tmux 会话或作业系统中启动。原队列使用 8 GiB 空闲显存作为启动门槛，这不是适用于所有硬件的显存保证。

## 14. HM3D-v2 / OVON 的额外迁移

这两个任务需要独立的 `ovon` 仿真环境（Habitat-Sim 0.2.3）和 `etp_backend` 旧模型环境（0.1.7），不要在主环境内覆盖 Habitat 版本。

```bash
conda create -n ovon --file configs/environments/ovon_conda_explicit.txt
conda run -n ovon python -m pip install -r configs/environments/ovon-pip-extra.txt
conda create -n etp_backend --clone rsi
export ETP_BACKEND_PYTHON="$(conda run -n etp_backend python -c 'import sys; print(sys.executable)')"
export OBJECTNAV_PYTHON="$(conda run -n ovon python -c 'import sys; print(sys.executable)')"
export BENCHMARK_DATA_ROOT=/absolute/path/to/benchmarks
export BENCHMARK_RUN_ROOT="$BENCHMARK_DATA_ROOT/runs/hm3d_v2_new20"

# 从已取得的官方任务文件重建固定 20 条，不调用 API
python scripts/prepare_benchmark_subset.py --benchmark hm3d_v2 \
  --data-root "$BENCHMARK_DATA_ROOT" --run-root "$BENCHMARK_RUN_ROOT"

# 选择 ObjectNav 支持的配置，例如只开移动校验
export BENCHMARK_HARNESS_CONFIG="$TOPOCOMPASS_PROJECT_ROOT/configs/harness_ablation/movement_only.json"
bash scripts/run_objectnav_features.sh hm3d_v2 "$BENCHMARK_RUN_ROOT" 0
```

OVON 将 benchmark 换为 `ovon`，使用独立输出目录。数据布局、CLIP 缓存准备和更多命令见 `docs/BENCHMARKS.md`。固定 pilot 汇总目前按 20 条设计，不应把这些脚本当作任意全量 ObjectNav 调度器。

成功阈值：R2R/RxR 保留终点测地距离 **≤3 m**；当前 HM3D-v2/OVON 为显式 STOP 且到目标 viewpoint 的测地距离 **<1 m**。历史 OVON 小试曾使用 <0.25 m，不能与当前协议结果混合。

## 15. 日志、恢复与实验一致性

| 文件 | 用途 |
|---|---|
| `requested_subset.json` | 本轮实际选择的 episode 与数据来源 |
| `harness_protocol.json`、`config.yaml` | 代码/资源哈希与运行配置 |
| `episodes/<id>/result.json` | 完整 episode 指标、token、耗时 |
| `episodes/<id>/api/*.json` | 每次 API 响应、错误、消息解析及重试记录 |
| `usage.json`、`usage_by_kind.json` | 总用量及 navigation/completion_review 分类 |
| `context_*.json`、`execution_history.json` | 决策输入与真实执行反馈 |
| `task_state.json`、`task_state_updates.jsonl` | skill2.0 状态及更新 |
| `completion_reviews.jsonl`、`completion_review_stats.json` | 复核判断、降级与预算终止 |
| `summary.json` | 汇总指标与成本；运行中可能落后于逐条 result 文件 |
| `sessions.jsonl` | 各次运行进程的墙钟时间 |
| `incomplete_attempts/` | 归档中断任务，保留其已消耗用量 |

同一代码/配置下重启可跳过已完成结果，包含成功和失败的完整 episode。中途出错的 episode 不算完成，重新运行前应归档其整个目录到 `incomplete_attempts/<唯一尝试编号>/<episode_id>/`，保留原始响应和用量。只对尚无 `result.json` 的中断目录操作，且须先确保 worker 已退出。

**更新代码或改变协议后，应新建结果目录并对整批使用同一版本，不复制旧版完成结果。** 本轮此前所有“旧版 13 条复用”“解析修复前结果”等都不应作为最新版 100 条的最终结果。迁移后新跑一轮最清晰；不要手动篡改协议哈希来强行续旧目录。

`PAUSE` 文件可阻止下一个 episode 开始，但不是立即中断当前 API 或恢复仿真状态的机制。原生启动器不保证进程退出后自动重启。使用了额外 supervisor 时也必须检查其真实状态，不能仅依据旧状态文件判断任务仍运行。

计费统计：总 token = input + output；cached input 和 reasoning 是子项，不能再次相加。中断、格式重试和网络错误后已经产生的 token 都要计入总开销；缺失用量不能视为零。进程运行时间、API 等待时间与包含停机的日历总耗时应分开报告。

## 16. 离线验证、发布与进一步开发

在有现成依赖的环境中，从根目录执行：

```bash
PYTHONPATH="$PWD/benchmarks:$PWD" python -m unittest discover -s benchmarks/tests -p 'test_*.py'
PYTHONPATH="$PWD/benchmarks:$PWD" python -m unittest discover -s vln_harness/tests -p 'test_*.py'
```

最近一次代码修改后，上述测试分别通过 51 与 11 项，共 62 项；这是离线兼容性检查，不是另一轮导航效果验证。打包时另行校验发布文件与冻结部署一致、ZIP 完整性以及文件 SHA256，不重复发起付费测试。

上传 GitHub 时，解压后把 `TopoCompass/` **里面的内容**放到仓库根目录，保留 `.gitignore`、LICENSE、第三方许可、环境配置和文档。压缩包不含 `.git` 历史、凭据、缓存、模型、完整数据和原始评测日志。完整经验库独立迁移，不上传到代码仓库。

`RELEASE_MANIFEST.json` 是本次压缩包文件级校验清单。`configs/release_files_sha256.json` 等带历史含义的清单用于追溯，不能当作本次所有文件的最新哈希。新开发改动使用新的代码版本与结果目录；论文报告明确列出任务子集、起始姿态、模型路由、开关、阈值、异常与成本统计口径。

已有文档索引：

- `README.md`：主环境、V0 入口与基础依赖。
- `docs/STRUCTURED_SKILL.txt`：skill2.0 状态与约束。
- `docs/COMPLETION_REVIEW.txt`：当前复核 revision 2 的具体执行顺序。
- `docs/API_RESPONSE_COMPATIBILITY_20261215.md`：最新 API 修复范围。
- `docs/VLN_HARNESS_FEATURES.md`：R2R/RxR 原生差异、子集与恢复约束。
- `docs/HARNESS_FEATURES.md`、`docs/BENCHMARKS.md`：ObjectNav 适配。
- `docs/SPARSE_EXPERIENCE.md`、`docs/GT_EXPERIENCE.md`：经验检索与完整数据库迁移。
- `docs/ETP-R1_UPSTREAM_README.md`：原 ETP-R1 的训练/数据准备说明。
