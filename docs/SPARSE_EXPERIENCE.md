# 首次决策与每次移动失败触发经验

2026-12-10 更新。四个任务 R2R、RxR、HM3D-v2、OVON 共用此实现。
`configs/harness_features.json` 和消融配置中的 `both.json`、`experience_only.json`
已切换到 `experience_mode: sparse`。移动校验开关仍独立控制。

```bash
--experience-mode sparse       # 新的框架事件触发
--experience-mode off          # 关闭经验
--movement-validation on       # 独立开启移动校验，也可以设为 off
```

触发逻辑：

1. 首次真正发送给 GPT 的导航决策前，本地检索并注入经验。
2. 每次 `move` 返回 `blocked` 或 `partial`，在下一次 GPT 导航决策前触发。
3. 关闭移动校验时，沿用控制器实际执行反馈；若没有 execution_status 且
   `target_residual_m > arrival_tolerance_m`，判定未到达并触发。这仅观察执行
   结果，不修改旧控制器，也不使用目标 GT 距离。
4. 为历史 STOP 节点回退途中某段移动失败，同样触发；仅因没有 STOP 步数而
   未执行 STOP、不涉及移动失败的情况不触发。

没有每个 episode 总次数上限，也没有冷却期。连续失败会连续触发。
同一次高层决策中的 inspect、格式纠正、网络重试不会重复创建触发事件，
但同一决策的后续 API 请求仍包含已加入的经验，这是正常的上下文开销。
正常成功移动后的下一次请求不会自动保留前一次注入的训练规则。
若任务已结束、预算耗尽或进入原生强制停止而没有下一次 GPT 决策，不额外
制造一次 API 请求来发送经验。

沿用原有指令关键词/BM25 检索，不增加新的模型或更换排序算法。每次至多
2 条完整规则，规则 JSON 合计不超过 1,200 字符（不是 token），另有少量说明。
相同指令与检索参数使用本 episode 缓存；缓存命中依然触发注入，不会因为
缓存而跳过任何一次失败事件。检索结果因此可能与首次相同，不承诺每次失败
都获得不同规则。没有命中时明确记录空结果，不编造经验。

新模式不要求模型输出 recall，不增加检索专用 GPT 请求，恢复两字段导航
输出：`action` 与 `node_id`。额外开销是被注入规则所占的输入 token。
返回规则不等于模型采纳规则，规则的适用条件仍需结合当前指令与实际观测判断。

记录与统计：

- `experience_queries.jsonl`：查询、缓存命中、返回的完整规则。
- `experience_injections.jsonl`：触发原因、移动失败判据、规则 ID、字符数。
- `context_*.json` 中的 `training_experience`：本决策准备发给 GPT 的经验。
- `experience_usage.json`、episode 结果和汇总包含 `automatic_triggers`、
  `database_searches`、`cache_hits`、`injected_contexts`、`injected_rules`、
  `injected_rule_characters`。其中 injected_contexts 指构建了非空规则上下文的
  高层决策数，不是服务端成功接收次数，也不是模型采纳次数。

`legacy` 仍是每次请求固定注入，`on_demand` 仍是旧的模型主动 recall，均保留
用于历史复现。旧模型主动模式的消融文件另存为
`model_on_demand_both.json` / `model_on_demand_experience_only.json`。
原始 V0 文件和旧实验部署不变，新协议必须使用新的实验输出目录。

本轮只进行针对触发、重复注入、请求次数和模式兼容性的本地验证，不运行真实
API 或导航评测。新服务器代码部署在
`/data/pjk/benchmarks/harness_sparse_20261210`，对应入口为
`run_vln_server.sh` 和 `run_objectnav_server.sh`，启动方式沿用各任务说明。
