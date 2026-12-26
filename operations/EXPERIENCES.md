# Capability Experiences（轻量经验层）

## 定位与优先级

Experience 是跨能力的轻量策略提示层，服务于 `query / ingest / write / build` 的决策点。它不是事实源、不是 playbook 替代品，也不能覆盖操作规范、Schema、raw 红线、graph 边界或回归要求。

优先级固定为：用户与 AGENTS → playbook → 操作规范 → experience。playbook 命中时仅在条目明确允许补充策略时调用。未命中时，按当前歧义或失败情况选择经验。

## 调用契约

统一入口：

```bash
python3 .scripts/experience_recall.py recall \
  --capability query|ingest|write|build \
  --context '<当前决策点摘要>' \
  --event start|deadend|ambiguity|retry|failure|planning|implementation|evidence|impact|revision
```

约束：

- `recall` 只读取 `memory/experiences/<capability>.md`，不扫描 raw、wiki、graph.db。
- 不调用 LLM、embedding、网络或另一个 experience 工具。
- 每次最多返回 3 条 pattern；无命中直接返回空。
- playbook 命中且未显式允许经验补充时，返回 `skipped_reason=playbook_priority`。
- 经验只用于缩小决策空间；采纳与否由当前能力规范和 agent 判断决定。

## 触发点

- **query**：start 制定轻量检索策略、常规结构化检索全 miss、跨语言/别名/同名消歧。
- **ingest**：解析失败或重试、Schema/来源类型判断不确定、疑似重复摄入。
- **write**：起草/修改前的文体与结构选择、常见修订策略。
- **build**：impact 分析、最小回归选择、历史故障模式判断。

禁止在常规步骤已明确、证据已充分或仅为了“多找一点”时调用，避免拖慢任务。

## Pattern 格式与预算

每个能力文件使用一个 YAML fenced block，字段固定：

```yaml
patterns:
  - id: stable-slug
    triggers: [泛化触发词]
    events: [start|deadend|ambiguity|retry|failure|planning|implementation|evidence|impact|revision]
    advice: 一条可执行策略
    boundaries: 不适用条件与硬边界
    failure_cases: 何时该放弃该经验
    source_trace: 蒸馏来源标识
    status: experimental|stable|deprecated
```

每个能力文件预算 4–6KB，超过预算必须淘汰。不得存完整案例、个人事实、合同/财务信息、raw 原文或可稳定写入 playbook 的确定性规则。

## 审计与生命周期

触发召回时，调用方在已有任务日志中合并本任务的反馈。每个 ID 每次任务只计一次，不新建日志，不另调模型打分。按能力、域分别核对。私域记录和汇总仅留在私域。

- `experience_offered` 取召回结果中的同名数组，`experience_used` 只列实际采用的 ID。未采纳记空数组。调用未命中或被 playbook 跳过时两者均为空，可沿用返回的原因。没有调用或历史记录缺失时省略两项。
- `experience_outcome` 可选。仅在用户纠正、结果核实或回放对照能判断影响时，按已采用的 ID 记录 `helped` 或 `hurt`，在原审计字段保留依据。未核实的使用单独计数，不按成功计算。召回会返回 `failure_cases`，遇到相应情况检查边界，必要时放弃该策略。
- 每条记录示例：`{"experience_offered":["alias","topic"],"experience_used":["alias"],"experience_outcome":{"alias":"helped"}}`。这里只示意字段关系，真实记录使用能力文件中的 ID。

LINT 可对已有的同域任务日志运行只读统计。无反馈的旧记录计入 `unobserved`。不合规行记为 `invalid` 并非零退出，先查记录格式。命令仅从标准输入逐行读取 JSONL，输出计数与 ID。

```bash
python3 .scripts/experience_recall.py summary < academic/wiki/outputs/query-log.jsonl
```

优先复查有反例、已由规范覆盖或与当前权限冲突的经验。对照同类成功任务，区分策略、工具、资料与权限因素。选择保留、精简、合并、升格或退役后，用原问题和独立相邻问题回放。低频、未记录和单次成功都不足以自动决定去留。已升格的原经验标记为 deprecated，保留一个 LINT 周期。统计不改写经验、日志或权限。

## 与既有联想经验的关系

`memory/association-experiences.md` 是 query 联想层的历史专用形态。新任务统一使用 `memory/experiences/query.md`；旧文件仅在迁移审计完成前保留兼容。
