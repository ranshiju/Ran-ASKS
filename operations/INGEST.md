# Ingest（摄入）操作规范

## Source-first 显式入口（N1/N2）

公共 academic PDF/MD/TXT 可以显式用 `wg.py ingest <file> --profile source-first`。
该 profile 以受管保存原件、哈希绑定解析和来源全文索引为独立完成条件，返回
`source_ready` 和独立的知识状态，不使用下文旧 Wiki/Graph 多阶段完成标准。
来源可直接经 `wg.py source-search` → `read-raw` 使用。默认 `--knowledge skip`，
新来源登记 pending，但本次暂不执行；纯事务材料可显式 `--knowledge none`，
持久选择 `source_only/not_required`，零分类/知识模型调用，恢复时保留意图。
不按“非论文”一律跳过知识；混合材料只整理可复用部分，允许零 KU。
显式 `--knowledge agent|api` 可在来源发布后准备宿主任务或同步运行有界 KU 整理。
可加 `--focus '本次用途；相关章节名'`，文件和 S-ID 恢复均传给原知识任务并沿用其幂等身份；
legacy/none/skip 携带非空 focus 明确拒绝。focus 不保证完整供料，须看 coverage 与未决项。
none 不抹除已执行知识结果；以后可显式 prepare/run 开启整理。
来源与知识状态分开，KU 的失败/未决项不回滚来源。Statement 保存为带依据的草稿，
显式整理失败返回 knowledge_error、入口非零与 wg ok=false；prepared/仅范围未决的 partial
保持可续做，knowledge.unresolved/results 提供原因，completed 仅指本次知识任务。
Question 写原生 Frontier；不要求 Wiki/Graph 或执行全库维护。
默认入口仍为 legacy；首次上下文预热和 Raw/private 边界不变。
完整命令、恢复和局限见 [Source-first 契约](engineering/source-first-ingestion.md)。
PDF 默认引用原件及图号，必要时补子图号/已确认页码；独立图片为可复用的派生资源，不要求每篇全部提取。
资源缺失保留记录，文字整理不因此自动变成未完成；需要视觉信息或展示时再按该契约局部读取/提取。
KU 新建/局部更新、查询与 Agent/API 边界见 [N2 契约](engineering/knowledge-units.md)。
已定位所需 Raw 时，可用 `wg.py knowledge prepare|run S-ID --source-locator '<当前解析#行范围>'`
完整装入所选证据，不必依靠 focus 重新猜选片；调用方先比对旧知识，无增量可零操作复用，
维护已知对象再加 target。该路径沿原预算、绑定与提交校验，超限拒绝，不认证语义充分性。


---

## 上下文首次预热

当前对话上下文第一次执行公共域摄入指令时，在参数判断后调用 `route.py --task ingest ... --context-warmup --format json`。程序从工程元图的 `ingest.context_warmup` 契约机械生成 `ingest-context-warmup-v1`：只包含本次范围、受管入口、控制循环、状态机、公共红线、完成条件和一次性回执，不展开本文件、SCHEMA 或脚本源码。同一上下文的后续摄入、batch item、stage 切换与 resume 复用已有认知，不重复预热；上下文压缩后无法确认回执时允许低成本重跑。回执只存在于对话上下文，不落盘为跨上下文状态，也不替代实际事务的 `agent-task-v1`、validator 或 commit receipt。private 有独立隔离契约，不进入该预热。

---

## 跨 Agent 的持久任务闭环

公共域摄入返回持久化的 `prepared + agent-task-v1` 后，事务 ID 是不同宿主 Agent 之间唯一的接力点。宿主不需要猜论文、会议或通用文档的内部阶段，统一执行：

```bash
python3 .scripts/wg.py task inspect <transaction-id>
# 只写 inspect 返回的 task.outputs 中声明的暂存产物
python3 .scripts/wg.py task advance <transaction-id>
# 任意已持久化摄入事务都可只读查询
python3 .scripts/wg.py task status <transaction-id>
python3 .scripts/wg.py task next <transaction-id>
python3 .scripts/wg.py task verify <transaction-id>
```

- `inspect` 返回 `agent-task-control-v1`、公开 workflow 状态、缺失输出和下一动作；大型 `context` 值只返回类型、字节数与 SHA-256，原事务内容不改写。需要正文或完整上下文时读取 `task.inputs` 或执行任务声明的 `read`，不得把紧凑回执当事实材料。
- `advance` 在 required output 缺失时停止。任务同时声明 `check` 与 `commit` 时固定先检查，只有检查明确返回 `ready_to_commit` 才提交；其他任务只执行其声明的 `resume` 或 `commit`。所有 action 不经 shell，只能调用仓库 `.scripts/` 下的受管 Python 入口。
- 终态任务返回 `next_action=none`，不因事务清理了暂存输出而重新要求生成。validator、preflight、提交、回滚和内容类型的 typed schema 仍由原摄入器负责；统一的是宿主控制循环，不是把不同内容协议降为一种自由文本格式。

Source-first 的宿主知识任务也可将 KJ-ID 传给 `task inspect/status/next/advance/run`，沿原 knowledge
check/apply 校验和保存；无需先创建 Wiki 或复制一份 inbox 状态。部分完成时保留已保存知识与未决项，
提示 review_partial；完成后重复推进不重做。API 知识任务只在通用 status/next 展示，不隐式交给宿主执行。
`task verify` 的摄入最终回执校验不适用于 KJ；知识任务使用其 Delta 校验与依据读取。
- 此入口只接续已经写入 `temp/inbox-state/` 的任务。摄入入口直接返回、尚未建立持久事务的分类裁决继续按该入口自己的批次协议处理，不得伪造 transaction ID。
- `status` 返回稳定的 `ingest-operation-view-v1`，`next` 只投影下一动作，二者不要求事务含 `agent-task-v1`；`verify` 重算终态 `verification-receipt-v1`，复核状态、转换轨迹、validator 回执哈希和已声明最终产物。三者只读，不执行任务 action，也不修补状态。

---

## 会话级总计划（条件触发）

总计划仅协调一次摄入会话的阶段，不替代下文创建/更新/批量模式、三阶段任务卡或其工具约束。满足任一条件时，在首次路由后、开始执行前建立 3–5 项抽象计划：多个文件、混合文件类型、跨子项目归类、批量摄入，或可能进入更新/冲突分支。单篇且归属、模式明确时直接进入当前任务卡。

- 允许的抽象阶段：分流与范围确认 → 编码 → 巩固 → 校验、回执与清理；按实际范围省略阶段，不得细化为命令、字段或工具清单。
- 每个 create stage 仍须完成、落盘并重新路由后才能推进；总计划不能合并或跳过 stage，也不能自动扩大到计划外文件或修复。
- Agent 可在会话中维护计划和完成状态；`INGEST_BACKEND=api` 时，API 只处理当前任务卡规定的证据卡/受控语义槽。计划由编排层提供，不作为 API 输出、证据或落盘产物。

---

## 摄入操作类型

| 模式 | 触发条件 | 核心行为 |
|------|----------|----------|
| 创建 (create) | raw/ 中新文件，log.md 无记录 | 新建 wiki 页面，级联创建关联页面 |
| 更新 (update) | raw/ 中文件被新版替代，log.md 有旧记录 | 读取已有页面，增量覆盖，保留人工标注 |

---

> **使用约束**:先读规则再操作;wiki 声明可溯 raw;绝不修改 `raw/`(例外:同源重提需 log 记录)。


## 创建模式 — 执行步骤

> **两阶段设计**:写入拆为**编码(Encoding)**与**巩固(Consolidation)**两个显式阶段,对应人类记忆的编码/巩固机制(Wu 2025)。编码产出忠实摘要,巩固产出抽象知识与关系网络。两阶段可分离执行——巩固允许延迟批量,解决跨多篇累积压缩缺口。

### 阶段一:编码(Encoding)— 忠实提取,不加工

通用文档的 Agent task 与 API 单独/合并 Wiki prompt 共用 `ingest_document.py` 的 `document_wiki_generation_rules`：域合法状态值来自现有 validator，状态由来源语义判断，拟修订且未确认生效的材料标为 `draft`。事实正文直接使用提取文本的 `<RAW#Lx>`，Sources 与脚注定义由程序编译；引用规则交接不完整时修正交接，不放宽证据校验。

纯图片使用 `image_ocr.py` 的源绑定转写契约（`operations/IMAGE_OCR.md`）：默认独立视觉 API 转写并复核，宿主只读文字结果，
远程识别和复核须逐次或项目配置显式授权；无授权、失败或关键项未决只交接文字行动任务，不自动让宿主看图。已有回执只在原图 SHA-256 与文本哈希通过后消费，普通恢复不重复付费复核。
`ingest_document.py` 保留原图并生成 Markdown locator companion，两者经既有 manifest/validator/commit 同事务归档。
原图与转写属于同一 Raw 来源；配对、哈希、OCR 模型/时间及待复核状态保存在同事务的 `<原图文件名>.source.json`，
不插入 Markdown 正文、不改变引用行号，也不作为第三份事实材料。来源日志指向最终 sidecar，提交前验证其完整性。
OCR 不推测手写签名身份、不填补表单空日期；临时回执不是事实源，识别待核对警告保留到质量报告。
图片须提供源绑定风险评估及逐字段复核记录；关键字段未核对时停止，Agent/人工身份分别记录。
Wiki 确定性写入 `source_type: ocr`、复核状态与正文限制，不将图片默认视为 official-doc/high。
复核限制不等于摄入失败：原件空白可核对为 verified，非关键未决项可随 completed 来源保留，不自动要求用户补填；关键项仍按风险闸门阻断。状态和交付用语以 `operations/IMAGE_OCR.md`「状态解释与交付表述」为准。

产出:来源摘要页(paper-summary / 政策摘要等),忠于 raw,不做跨文档抽象。

### 长文动态颗粒度（综述、书籍、长政策）

证据笔记给出摘要、物理行号与逐字引文，章节和总览分别提交页面与语义槽。单行三元组字符串数组可无损转成现有语义槽文本，再经原页面及关系校验。缺少引文、错引和超长笔记返回各自的问题。过长表格行须改引有界、能支持主张的来源位置。

默认仍是“一份 raw → 一张来源页”，不因字数直接拆页。通用文档入口自动调用 `long_document_plan.py` 与 `long_document_ingest.py`，无需手动编排章节事务。

```bash
# 学术书籍/参考长文，保留原件；Agent 返回当前窗口任务，按 task 的 resume 续做。
python3 .scripts/wg.py ingest inbox/<书籍.pdf> --keep-source --subproject academic --document-type academic-reference
# 只读检查已归档或事务内暂存文本的颗粒度。
python3 .scripts/long_document_plan.py <仓库内 Markdown/TXT 路径>
```

- **范围与分类**：支持通用文档路径的长 PDF、Markdown、TXT、Word；会议、图片、表格和 PPTX 保留各自专用契约。PDF 多章书签只证明书籍结构，不推断所属域；指定 academic 时归为 academic-reference。未命中书签结构的书籍可显式传 document-type。论文路径仍使用论文的书目与阅读协议；作为参考文档摄入的长综述走本流程。
- **候选触发**：原文达到 `8000` 字符，或至少有 `4` 个同层主标题，仅触发结构发现。自动章节评审须同时达到现有字符阈值且有至少两个实质章节；低于阈值的文档即使标题较多，也沿用完整上下文的单页生成。无可拆章节但超过 `30000` 字符时仍分窗完整阅读，最终可保留单页。已建立 long_document 的事务继续原流程，不因阈值判断改变而重置预算或丢弃缓存。支持多 H1、H2 等同层标题及纯文本“第 N 章 / Chapter N”；单个 H1 作为全书标题。
- **提取与定位**：有原生文本和多章书签的 PDF 可本地提取；发现未映射公式字符时优先现有版面解析器，解析器不可用才降级使用带告警的原生文本。保留每页标记、书签对应标题和页码—物理行号映射；普通文本中的井号转义，避免误判公式为标题。可见内容无文本层或大量替换字符时交回既有解析路径。不能映射的控制字符写成显式 unmapped 标记，页码和限制进入同源 sidecar 与质量报告；不猜补公式。原件、companion、来源 sidecar 仍经同一受管事务归档。
- **完整阅读**：共享规划器把前置材料与全部章节分为至多 `12000` 字符的窗口（含 RAW 行号），超长单行按字符偏移分窗但不重编号。Agent 逐个接收 `agent-task-v1`；API adapter 才调用模型。每份证据卡包含有 RAW handle 的摘要和逐字引文，validator 校验输入范围、原行和引文；章节前提、比较基准、限制与译本身份须保留。暂存卡片只辅助编译，所有 Wiki 事实引用最终 Raw。
- **合成与恢复**：证据卡最多 `2200` 字符，每组最多 8 张，超预算继续分组汇总；总览保持完整章节地图。输入哈希绑定源文件、提取文本、域、类型及协议，合法产物恢复时复用；源变化拒绝复用。每个 API 产物最多两次生成，预算持久化，耗尽后交接原产物修复；Agent 不消耗模型重试预算、不隐式回落 API。
- **确认条件**：章节生成同时给出是否发布及独立问题/证据/导航收益理由。只有至少两个章节获确认才拆页；其他章节保留 Raw 入口。程序不按长度或词频判定语义独立性，也不声称结构校验能证明语义准确。
- **产物形态**：一张总览来源页和最多一层章节来源页，共享同一份 Raw；章节页使用原始行号引用，总览提供全书章节地图。不递归创建节级页面。
- **关键词预算**：总览 `3–8` 个、章节各 `2–5` 个；密度、词频只用于产生候选，优先定义/结论与查询导航价值，不能为凑数建边。
- **提交与回滚**：各页复用同一 Wiki/证据/语义 validator。manifest 声明所有章节页的目标、大小和 SHA-256，路径限制在总览同目录；目标冲突拒绝整包，文件落位失败撤销本次所有页面与 Raw。Graph bundle 在同一写锁内逐页执行既有 IR/compiler 与 page/graph validator，失败在锁内恢复快照，再撤销本次文件；终态回执包含所有章节页哈希。
- **质量解释**：窗口全部处理只证明流程覆盖；引用合法只证明可定位，不能证明结论完整准确。公式/图表若仍有未映射或版式限制，须明确报告，针对原 PDF 复核后才能作精确论据。

## 会议纪要预处理

> **双后端执行**（2026-09-03）：inbox 下的会议纪要 `.txt` 由 `ingest_meeting.py` 提供共享状态机。去重、候选召回、证据目录、IR/Wiki/Graph 投影、校验、落位和落图均为确定性步骤；Meeting Compiler 语义执行单元在同一上下文中完成转写纠错决策、Wiki 正文草稿和 evidence-bound typed meeting IR。Agent 后端由当前宿主 Agent 完成该任务，API 后端由程序通过 DSH 调用 API LLM。`.docx/.doc/.pptx/.md` 仍由 `ingest_document.py` 提取，但文件名或正文同时满足强会议速记标记时，inbox 必须显式传入 `source_kind=meeting`，保留 `speech-recognition` 来源语义。

会议来源只有在二进制 SHA-256 与受管 Raw 源实体精确一致时才直接判为 `duplicate_found`。日期、标题、参会人或既有目录只能帮助定位相关会议，不能证明来源重复；同日多场会议和同一会议的分段文件只要字节不同，就继续完成编译、校验与落位，结果不得依赖 inbox 文件名排序。

**正文证据与角色。** 正文直接写清结论、适用条件和分歧。关键判断后可用 `[s0001]` 或 `[s0001–s0003]` 引用本次会议证据，使用目录中实际存在的编号。投影时正文和导航共用脚注定义，程序从目录取行号，重新投影时恢复已有正文引用。不要手写 `meeting-` 脚注定义。缺失编号或倒序范围须回查来源。共同执行时逐人保留共同动作。交接时分别写交出人和接收人的行动与前置条件。单独阅读每条关系引用时应能解释两端怎样相连，证据不足则保留独立议题及待核说明。

**编译归一。** 当前协议的单条 `evidence_ids` 输入最多 16 项。仅在本次证据目录齐备且各项都已绑定时，按出现顺序合并完全相同的重复编号，诊断记录 `duplicate_evidence_count`。未绑定、超限或格式错误仍须修订。保留来源、角色及全部记录的完整校验。受管修订文件直接经过严格校验。

**领域契约（shared）**：`MEETING_DOMAINS` 统一决定目录、类型、默认状态和日志/索引。academic 为 `conferences / conference-summary / current`，admin 为 `meetings / meeting-summary / draft`，business 为 `conferences / meeting-summary / draft`。API prompt 与 Agent 模板消费同一配置；新编译产物的 type/status 由程序绑定，validator 仍核对目标域及其合法状态。显式 subproject 与已有路径冲突在模型调用前拒绝，未知域不得静默落到 academic。

若 sources 是 `.txt` 会议纪要（`conferences/`、`discussions/` 或会议目录，`source_type: speech-recognition`），执行以下闭环：

1. **Raw 不可修改**：原始 ASR 文本是事实源。`corrected.txt`、`entity-resolution.json`、Wiki 和 semantic 都是可重建派生物，先写事务临时目录；任何纠错不得覆盖 Raw。
2. **程序只准备候选**：`speech_entity_resolver.py <raw.txt> --output <entity-candidates.json>` 从 `graph.db` 的 people、aliases 和人物关系生成 exact/review 候选，不使用 `--apply` 提前形成最终纠错文本。可用 `--candidate-file` 缩小本次局部召回；索引按人物知识指纹增量刷新。
3. **一个 specialist 一次理解全文**：程序先把 Raw 非空行编成稳定的 `sNNNN` evidence catalog，并列出 `projects/教学与学生指导/学生指导/students/` 中已有研究记录；`dsh/meeting_compiler_agent.py` 接收只读原文、证据目录、人物候选、学生记录候选、程序生成的 meeting ID/目标 sources 和 validator 错误，在同一上下文中返回 `meeting-compiler-v3`：
   - `<<<PREPROCESS>>>`：仅包含原文精确片段替换和人物 resolved/unchanged/unresolved 决策；证据不足必须 unresolved。
   - `<<<WIKI>>>`：当前领域类型的 Wiki 草稿，Navigation 和 Content 保留研究问题、关键观察、方法限制与未决矛盾，不重复结构化清单；来源限制简明表述，不挤占研究背景。
   - `<<<MEETING_IR>>>`：顶层固定 `protocol_version: meeting-compiler-v3`，以及参会者、议题、汇报、决策、待办、受限扩展关系和 `person_updates`；每项必须引用 evidence ID。学术术语保留原文有依据的名称，不为双语格式猜测英文全称或替换缩写；topics/reports/relations 的大写缩写须可在该项引用的原文中定位，常规摄入与受管修复共用此校验。`person_updates` 只能指向候选目录中的已有学生记录，类别限进展、下一步、阻塞、决定、里程碑与方向变化。
   - shared parser 允许 MEETING_IR 的完整 JSON 对象后出现一个精确 `<<</MEETING_IR>>>` 与空白，先去该结束标记再去标准 JSON fence，记录有界 `normalizations` 后执行原校验。第二对象、尾文、重复/错误标记、截断和非法 schema 仍拒绝；PREPROCESS 保持严格，不接受尾部结束标签。
   - Agent task 的 `protocol.template` 提供可由共享 parser 解析的完整语法骨架：META 使用逐行 `key: value`，PREPROCESS/MEETING_IR 使用 JSON，Wiki 含当前 frontmatter 与必需标题。`meeting_ir.fields/template` 与 validator 共用字段定义；Agent 根据原文填充叙事与有证据的记录，不能把空骨架当作语义完成，不通过静默补字段容忍非法输出。
4. **程序编译派生物**：所有 replacement 必须命中原文，格式合法且 original == replacement 的记录不执行替换，仍保留原提议；其余按一次非级联替换生成 staged `corrected.txt`，无变化记录不参与实际替换的重叠判定。候选目录与 specialist 决策合并为 `entity-resolution.json`。程序从同一 MEETING_IR 确定性生成 `## Content` 内的 `### 会议导航`、`学生指导更新` 证据块与 semantic slots，使默认 `read-section #content` 能直接返回精确 Raw 引用。人物未解析不删除角色事实：attendees/reports 的 person、tasks 的 assignee 使用空串，原称呼与明确动作仍带证据投影到 Wiki，仅已解析人物角色进入 Graph，不以网名创建全局身份。该留空规则不适用于 relations；重要但身份未关联的关系以原称呼、归属及 Raw 引用保留在正文，关系端点仍须完整。概念保持全局可解析，决策和待办生成页面作用域 proposition/task，不进入全局 keyword 池；`decisions` 只允许最终仍有效的决定，禁止把已否定提案与后续纠正合并成同一决策。正文同样连接前述质疑/方案与后续澄清、更正或撤回，保留未决分歧及来源强度，不将较晚的自述或助手解释自动视为证实。重叠实际替换、重复原串、无命中、无证据、相互冲突的决策或协议不完整均拒绝，不静默降级。
5. **产物与导航校验**：MEETING_IR、Wiki、semantic、knowledge IR 和 graph plan 逐层校验集合一致；typed Meeting Compiler 核心语义边必须 100% 具备 Wiki section locator，并经脚注抵达精确 Raw 行号。可解析协议先一次汇总独立的结构、来源编号/术语和学生目录问题；API 的既有一次修订预算中，仅有具体 IR 记录问题时可只返回记录补丁（最多 16 条），程序按完整草稿与原记录哈希限定范围，保留会议正文及未点名记录，合并后重新执行原校验。仅可选关系和目录中无对应档案的学生更新投影可经程序逐条允许后带理由撤去；已有学生的键错误须纠正，核心决策/任务等不能删除。无学生档案不等于人物身份不明，会议事实仍由正文与 Raw 保留，不自动新建档案。旧提议、实际补丁与合并产物分开留存，中断仍保留完整基线供续跑；其他错误使用原完整协议恢复，首次编译不增加调用，失败不新增重试循环。Agent 获得相同汇总问题并继续原任务；warning 继续走局部确定性修复。
诊断针对 unsupported acronym 问题还可附少量逐字命中的 evidence ID 候选（每项最多三处）；这些只定位术语，不认证人物、动作或关系支持，不自动替换原 evidence。Agent 与 API 修复均须按上下文判断，原 validator、补丁范围与次数保持。

6. **后端与恢复**：`INGEST_BACKEND=agent` 时脚本返回 `prepared + agent-task-v1`，当前宿主直接读取任务列出的原文、候选和协议，写入同一暂存输出后执行 resume；校验失败只更新原任务的 issues。`INGEST_BACKEND=api` 时程序通过 DSH 调用一次 Meeting Compiler；rejected、协议解析失败保留 trace，在既有修订预算耗尽后返回 `prepared + agent-task-v1` 交给宿主；任务列出当前诊断、仍存在且 hash 绑定的末次失败产物与完整 resume 命令，保持原 backend、尝试记录和恢复预算。两端共用同一事务与 validator，不把长原文复制进任务清单。文件名中的有效 `YYYY-MM-DD` 或 `YYYYMMDD` 是权威日期，先验证日历合法性，不将年份前缀误读为 `MMDD`；仅 `MMDD` 或无有效日期时才允许用摄入年推断，并在事务与 Wiki 中写 `date_inferred`。Compiler 提供非空 title 后，程序在落位前重算最终 meeting ID、Raw/Wiki 路径和 sources。
7. **统一落图**：校验后的 semantic 经 `knowledge-ir-v1` → 绑定 IR SHA-256 的 `graph-plan-v1` → 唯一 writer `graph_ingest.py`。Meeting Compiler 不写 Raw、Wiki 或 `graph.db`，也不自报 IR 的确定性字段。
8. **学生记录同事务投影**：Raw/Wiki 落位与 Graph 校验通过后，同一 ingest transaction 必须执行 `student_guidance_projection.py`。它只幂等更新已匹配的学生页 `## 会议更新` 受管块，同步 `notes/status.md` 的最新进展、下一步和日期。投影失败时整体状态不得进入 `completed`；保留原 transaction ID 从 `post_commit_projection` 幂等恢复，不重跑知识库提交。未匹配人物不自动建档，出席、能力/态度评价、隐私和推测内容不投影。
9. **置信与回溯**：会议人物关系继续按 speech-recognition 来源处理；Wiki `sources` 始终指向原始 Raw，不指向 corrected。无法唯一解析的人物/实体不强行绑定，作为 `meeting_entity_unresolved` 质量告警进入事务与报告。导航质量以可到达、关系类型正确、IR/Wiki/Graph 一致和精确 Raw locator 覆盖为硬门，不以固定新节点比例代替语义判断。事实回答必须回溯 Raw，学生记录仍是项目进度视图，不能替代 Raw/Wiki/Graph 或把纠错审计、DSH session log 当事实源。

原先 unresolved 的称呼由用户澄清时，先经 user-assertions 事务归档原话及人物页，再在完整投影修复中传 `--identity-corrections-file`；文件为记录数组，每项含 `mention/canonical/label/source/quote`，可选 `certainty: confirmed|tentative`，source 必须是归档申明的 `#fact-*` locator，quote 逐字绑定原称呼与规范姓名，Wiki 必须引用该 locator，人物页必须有该申明来源。语境称呼不自动设为全库别名；修复同步原事务内容快照并刷新提交校验回执，具体命令见「更新模式」及工程 code-guidance。

已有历史 `corrected.md` 保留不动、不回填、不删除，也不作为新流程输入。人物页/别名变化只影响下一次候选召回；历史会议仅在明确重摄入或受管身份/投影修复时更新。

1. 读取 `raw/` 中的新文档，理解核心内容
2. **读取对应子项目的 `SCHEMA.md`**（页面类型 + Frontmatter）
3. 在对应 `wiki/` 子目录创建来源摘要页
   - **用骨架脚本生成**:`.scripts/wiki_skeleton.py --page <wiki路径>` 生成 frontmatter+section 骨架(论文类从 paper.md 自动提取 title/authors/sources;确定性字段程序填,语义槽标 `<-- LLM 填 -->`)。LLM 复制骨架后只填语义内容(venue/related/Navigation正文/Content正文),不手写 frontmatter 结构和 section 标题(防格式手写错误)
   - **行政 Navigation 生成约束**：行政页的 Navigation 面向 query，不是正文摘要；用 2–4 句、约 80–150 tokens 说明文档/事项类型、核心主题/问题类型、用户可能使用的同义词/简称；来源明确时补关键人物/部门、时间/状态和关联文档。只能依据 raw，不得新增事实或复制正文。LLM 可先按结构化槽位生成(kind/topics/query_terms/actors/status/related)，再合成为自然语言；`ingest_check.py` 只读检查长度和主题/查询表达提示，不合格时仅定向返修 Navigation。
   - **标准 section 结构**(见各 SCHEMA「标准 section 结构」,2026-07-19):正文按 `## Navigation`(导航概述 2-4 句,80-200 tokens)/ `## Content`(正文,原 `## 中文编号` section 降为 `###`)组织
   - **section 标题必须独立成行**:Navigation 段文本末尾不得接 `## Content` 标题——二者必须分行,否则 ingest_check 漏检 Content 段(heredoc/手写易犯);`sources` 留 frontmatter。编码阶段先写 Navigation+Content,语义槽(`<<<SLOTS>>>` 分隔符)留巩固阶段产出
   - **重要断言加锚点**：对页面中每个关键声明（方法定义、实验结果、政策条款、决策结论等），在其后添加 `{:#<slug>}` 锚点，使后续引用可精确到段落级别
   - 锚点 slug 命名：简短英文或拼音，如 `{:#mpe-definition}` `{:#budget-2026}`
   - **来源标记（必填）**：根据 sources 字段判定并填写 `source_type`，并按来源类型设默认 `confidence`（取值规则见 `academic/SCHEMA.md`「source_type 与 confidence 取值规则」）：
     - sources 含 `.txt` 且位于 `conferences/` 或 `discussions/` → `source_type: speech-recognition`，`confidence: medium`
    - 正式文档（.pdf/.docx/.doc）→ 默认 `source_type: official-doc`，`confidence: high`；强会议速记标记命中的文档例外为 `speech-recognition`、`confidence: medium`
    - 普通非正式文本默认 discussion/medium；图片 OCR 有实际核对项时 medium，否则 low，复核状态与来源可靠性分别记录
   - **作者提取（论文类必填,2026-07-23 新增）**：`paper-summary` 页从 raw 论文标题下方作者行**忠实提取全部作者**，填入 frontmatter `authors` 字段：
     - 逐个提取，不省略、不跳过；去掉上标/脚注符号（*,†,‡,§）与机构编号
     - 保留姓名原始写法（如 `Z. Y. Xie`、`Guifré Vidal`），不臆测不补全
     - **禁止跨论文串号**：只读本篇 raw 的作者行，不从 related 指向的其他论文复制作者列表（批量摄入时尤其注意）
     - review/group/专利/综述类页面无标准作者行时可省略 `authors` 字段
   - 正文 `> **作者**: ...` 行与 frontmatter `authors` 必须一致
   - **长论文证据核对**。遇到异常下标，阅读副本会尝试用同篇 PDF 文本核对，原文行号保留。未对齐的段落可能缺字，涉及数字、公式、适用范围时回看原件。按正文引用和附录候选核对实验条件、对照组和限制，脚注定位到支持陈述的正文。不能只引章节标题，也不能将首页正文里的学科用语当作刊名。
   - **本地书目伴随文件优先**：可将 `paper.pdf` 与同名 `paper.ris`/`paper.bib` 一起提供；无同名文件或同名未命中时，同目录共享多记录书目库也可逐篇精确匹配。单份 RIS 或 BibTeX 即可，新事务先校验本地正式记录，同名匹配成功后停止读取共享书目库，也不再寻找第二份文件或做外部交叉验证，零网络、零书目 LLM；期刊/会议正式记录优先于 arXiv，同篇核心字段及发表类型一致时可合并缺失的 DOI/卷期页码，保留逐字段来源；非空矛盾正式记录暂停待核验，未命中/解析失败才进入免费网络查询。本地记录标记为来源自述而非出版社认证，PDF 版本不据此升级。原始书目文件随受管文档包归档，重摄入只复用已归档回执及原件。外部/对话 PDF 导入只自动带入同名伴随文件，共享书目库需明确置于 inbox；孤立 RIS/BIB 不作为论文正文摄入。 本地冲突修正后可 resume 原事务，先复验源/包哈希并复用提取结果；已有 PDF 附带新书目时，统一入口先走 shared 受管增补：保留原件与旧来源历史，限定更新书目和本页机械图关系，全部验证后才清理重复 PDF；新记录可更正已锁定的旧描述字段，旧回执归档而不再作为新记录接受门槛，明确正式 DOI 身份矛盾或事务漂移才阻断。该路径零 HTTP/OCR/LLM，不重生成科学正文；已准备增补遇明确临时写入故障最多自动重试一次，环境失败与书目待核验分别报告，旧事务恢复后继续处理当前新书目。恢复细则见 INBOX 的论文伴随书目节。
   - **免费正式发表书目优先**：新 PDF 事务本地书目未可靠命中后，以 DOI/arXiv 线索查询免费 Crossref/arXiv 服务，或以题名检索并核对题名与作者；未命中时可在原四请求上限内查询一次免费 Semantic Scholar bulk，仅接受有明确会议类型与 DBLP conf 标识的无 DOI 正式会议记录。若S2候选只够身份发现，可在同一四请求预算内经固定NeurIPS官方页面及实际导出入口取回BibTeX，并独立核验正式版本元信息。公开服务 429 保留未决且不自动重试；经确定性核验的正式期刊/会议书目优先于预印本。外部回执随暂存 `source.yaml` 经原事务归档，不直接写 Raw；正式年优先纸本/卷期年，在线日期单列保留，PDF 内容版本不据此升级。成功后 Agent/API 均不再裁决书目；未可靠命中时保持原证据流程，不宣称未发表。旧 re-ingest 只复用已归档外部回执。详见工程指南 §2.1c.1。
   - **论文书目近端证据**：没有已核验外部正式书目时，PDF 第一页同时出现 `received` 与 `published`，frontmatter `date` 取 published year；APS DOI `10.1103/<journal>.<volume>.<article>` 由程序确定性补齐 venue。`ingest_check.py` 会对 source.yaml 的 published/DOI 与结构化 layout venue 候选逐项做精确规范化一致性校验；Wiki venue 不匹配任何可信候选时才报 ERROR，旧 provider 留下的截断标量不得否决同一 Raw layout block 中的完整精确值。

3.5 **冲突检测（增量触发,2026-07-19 新增）**：编码后、巩固前,判定新内容是否与已有 wiki 冲突(更新策略三级分级入口)
   - 读取新页面 frontmatter 的 `related` 字段指向的已有 wiki(通常 2-5 个),与本次编码提取的实体/数字/结论做增量比对
   - **不做全量扫描**(成本 O(n),仅读 related 指向页面,成本可控)
   - 判定 5 信号:① 数字矛盾(指标/数据不一致) ② 时间标记(新旧文件日期) ③ 实体相同结论不同 + 有 raw 证据 ④ 实体相同结论不同 + 无 raw 证据 ⑤ 新增视角无矛盾
   - 无冲突(信号 ⑤ 或无信号) → 继续步骤 4 正常巩固
   - 有冲突(信号 ①②③④) → 转入「冲突处理分支」,按三级分级处理后再继续巩固

### 阶段二:巩固(Consolidation)— 提炼抽象,跨文档

产出:必要的概念/作者/对比页、index 与 graph.db 导航边；仅在有清晰稳定 Scope 时维护 Topic Hub。

**Source Wiki / Synthesis Wiki（逻辑角色）**：papers、会议和单文档摘要是 source-local 页面，回答“该来源说了什么”；reviews、comparisons、concepts 等跨来源页面是 synthesis 页面，回答“知识库如何综合理解”。两者不另建物理数据库，也不复制 Graph 关系。`graph_metrics.py consolidation --json` 只根据多来源复用与 Hub 累积产生 `PROMOTE_CONCEPT`、`PROMOTE_PROPOSITION`、`CREATE_REVIEW` 候选，必须由 Agent 审核后另行创建或更新。

已修订或移除曾被引用的学术导读时，可在事务完成后用 `wg.py knowledge attribution-impact <原导读路径>` [定位待复核陈述](engineering/knowledge-units.md#paper-impact)。批量变更合并检查。只按显式依赖提示，语义复核与后续修订独立处理，不阻塞摄入。

3.5 **语义原型路由 + 拒绝判断（v5,2026-07-27）**：判断本篇文档的信息行为，选 Schema 包（见 `cross-domain/SCHEMA.md` 语义原型段）
   - **多标签**：一篇文档可同时命中多个原型（会议纪要=事件+规范+任务）
   - **拒绝判断**：无法归类时输出 `type: unknown`，建立 Raw 文档包节点；若已有对应 Wiki 页，则建立 `Wiki → 来源 → Raw` 直连边。不强行提取关系或 Hub 归属
   - **query 侧**：命中 unknown 文档时仍返回图里已有的最相关连通信息（拒绝判断 ≠ 拒绝提供已有信息）

4. **识别派生节点 + 查图核对 + 两轴分类**（v3，2026-07-25 图模型）— 先识别判定，再分类落地，不混识别与创建
   - **A1 识别候选派生节点**（只列清单，不判断）：从本篇 wiki 内容中列出所有候选东西（人名/方法名/概念/项目/机构等），不做"值不值页"判断
   - **A2 查图核对**（只读，新增）：对每个候选跑 `.scripts/query_graph.py search <name>` + `neighbors <name>`，核对图里是否已有规范名/对应页
     - 查到规范名 → 后续语义槽裸名用规范名（对齐页 title/aliases，提高 graph_ingest resolve 命中率）
     - 查不到 → 起新名（概念惯用名，带语义）
     - **实体校验**（纪要 author）：首次出现人名先查图核对，避免为同一人建重复页或误判身份（研究生 vs 合作者），判断不准时标 `confidence: low` 或留空待用户确认
   - **A3 两轴矩阵分类**（替原单三档）：
     - **轴1（页面维度）**：值单独成页→建/更页（page 节点）；不值单独成页→entity（若值节点，命名且会复现的概念）或丢弃（描述性短语）
     - **轴2（聚合维度）**：只在已有 Hub Scope 路由明确时连 Hub；新 Hub 由独立维护任务中的主 Agent 决定
     - 两轴独立：页面/概念节点可不属于任何 Hub
     - **裸名须带语义**：命名实体（人/物/概念/方法名），禁描述性短语当 object（如"赵宇科研态度(...)"不当节点）；裸名禁用 `/ \ [ ] { } | < >` 转义字符
5. **级联创建**（轴1=值页的候选落地）：根据内容类型触发关联页面（见下方"级联创建策略"）
   - **people 页两种深度**（定位见 `academic/SCHEMA.md`「people 页定位」）：
     - **纪要 people 页**（深挖）：如该人物在纪要中使用了昵称/英文 ID（如 researcher_a），填入 `nickname` 字段支持昵称反查；识别 `师生`、`合作者` 关系（谁指导谁、谁与谁合作），填入 `role`/`collaboration`/`advisor` 字段
     - **论文 people 页**（极简指针）：与张明远共同署名过至少一篇论文的作者全部建页；信息从论文作者行直接提取（name/institution/papers），不深挖师生/职称/同名核实，末尾标注"检索辅助定位，未做独立核实"
     - **重点人物资历页**：用户明确要求或 paper-impact 初筛需要时，在同一 `academic/wiki/authors/` 人物页补充经受管 Raw 支撑的奖项、院成员、学会 Fellow、任职和机构。稳定身份、事实日期与历史任期须核实，不能沿用普通导航页的宽松同名合并规则；`impact_profile` 复用协议见 `operations/PAPER_IMPACT.md`。创建前核对已有实体，暂存页先走 `graph_ingest --plan-only --validate-page`，发布后受管建图并通过 `ingest_check --graph`。
6. 更新 `wiki/index.md`，添加新条目（确保描述行包含核心关键词，信息密度足够搜索命中）
7. **（已移除，2026-07-25）**：原关键词索引维护步骤已删除——`keywords` 字段已去(功能被图邻接节点覆盖),`tags` 字段已去(功能被 hub↔page 边覆盖)。检索入口改走图 search(title/aliases),主题归属改走步骤 9 hub↔page 边。原 `keyword-index*.md` 已删除（融进 graph.db）。
8. **建边（graph.db 主数据化，2026-07-25 v4）**：边只在 graph.db（不再写 md `## Core Triples` 段）。LLM 产临时结构化片段 → 程序入库
   - **统一 IR/plan（2026-09-03）**：paper、meeting、document 可继续使用不同语义任务与槽协议，但入图前一律编译为 `knowledge-ir-v1`，并生成绑定该 IR SHA-256 的 `graph-plan-v1`。常规摄入把两者写入 `temp/inbox-state/<txn>-knowledge-ir.json` 和 `<txn>-graph-plan.json`。Agent task 或 API Worker 也可提交 `--knowledge-ir` 提案，但 page/profile、确定性 metadata、canonical 标记、locator 与 Raw 结构关系均由程序依据已落盘 Wiki 重编译；未通过校验时在打开数据库前停止。
   - **Wiki 桥接 Raw（v13,2026-08-25）**：弱 LLM 输出短格式 `主体|谓词|客体`，并为 keyword 提供 `概念名|一句文档局部说明`；不负责猜 locator、作者、期刊或日期。Wiki 页的事实段用脚注引用程序提供的 Raw handles；Graph 建立 `Wiki → 来源 → Raw 文档包` 直连边，程序再从 Wiki section 脚注为局部概念说明选择 Raw locator。其他人物、概念、Hub 等节点主要与 Wiki 相连。知识边可在 `edges.source` 写 Wiki section 或 Raw locator，也可留空；Wiki 脚注才是事实回溯 Raw 的主契约。`edge_evidence` 仅为历史兼容，不再由新摄入写入或作为校验要求；`edge_origins` 只记页面贡献 lineage。
   - **论文方向标签自动丢弃（v4,2026-07-25）**：论文语义槽中的方向谓词（`研究关键词`/`主要研究`/`涉及` 等）被 `graph_ingest` 自动过滤（`retired_semantic_tags_ignored`），不建边。论文方向只由 Hub Scope 路由（`hub_semantics.route_paper`）决定：论文 `## 研究方向定位` 句 vs active Hub `## Scope`，cosine ≥ 0.5（`ROUTE_FLOOR`）即写 `论文→主要研究→Hub`。
   - **通用文档 graph 巩固（v8,2026-09-01）**：通用文档页的语义槽统一三元组格式（`主体|谓词|客体`），keywords 由代码从三元组提取（kw 谓词的 object），不单独列主题段。谓词按域配置（`DOMAIN_CONFIG`）：行政 kw 谓词 `涉及/讨论/形成决策/推动/申请事项/适用对象`；教学 kw 谓词 `涉及/讨论/涵盖/考核`；商业 kw 谓词 `涉及/讨论/分析/规划`。程序校验并补来源、解析节点、去重；keyword 上限 15，导航关系上限 8。代码驱动摄入见 `ingest_document.py`（`--subproject academic|admin|teaching|business`）；其中 academic 必须显式分类为 `editorial|academic-reference|conference-summary`，不确定时返回 `classification_required`，agent 零监控。
   - **上下文复用（v6,2026-07-27）**：即时巩固时 raw/wiki 已在会话上下文（编码阶段已读），产 triples 直接引用证据段，**不重读 raw**；仅延迟巩固（跨会话，raw 已淘汰）需重读。复用仅限 in-context；若会话过长早期 raw 被淘汰，重读合法（非 bug）
   - **文档内共指**：LLM 读全文后统一指代（"张教授"和"张明远"是否同人），再产 triples；不逐段独立处理名字
   - **subject/object 裸名遵循步骤 4 A3 两轴判据**：值页的用页 title/aliases 对齐（提高 resolve 命中）；不值页的用带语义概念惯用名；描述性短语禁当 object
   - **程序入库**（`.scripts/graph_ingest.py --page <path> --triples <临时文件>`）：resolve 裸名→页path + 去双向冗余 + 去重复边 + alias 自动识别（层1机械抽取 title括注/wikilink显示名）+ INSERT 知识边
   - **resolve 归一化匹配（`graph_lib.resolve_bare_name`，2026-08-03 新增第5层）**：精确匹配（title→alias→suffix→suffix-prefix）miss 后，按缩写+去标点中英文做归一化比对。解决同一概念不同写法（如 `矩阵乘积态（MPS）`/`矩阵乘积态(MPS / matrix product state)`/裸缩写 `MPS`）碎片化为多节点的问题。仅对唯一节点匹配，多候选返回 None 避免歧义。派生概念（如 `正定MPS`）不误匹配。
   - **keyword 别名主动同步（`sync_keyword_aliases.py`，2026-08-03）**：每次摄入前扫描 entity 节点，按缩写+去标点名分组，同组多节点→取边数最多的为规范名，其余写入 `aliases` 表（幂等）。别名表是 `resolve_bare_name` 第 2 步的数据源——主动维护使 LLM 写不同写法时 resolve 直接命中规范名，不建碎片节点。独立入口 `python3 .scripts/sync_keyword_aliases.py --apply` 可手动全库同步。
   - **多形态 alias 即时拆解（`graph_lib.decompose_name_to_aliases`，2026-08-10）**：建实体节点时即时把拼接概念名（如「矩阵乘积态matrix product state(MPS)」）拆为缩写、中文、英文全称多形态 alias 并注册到 `aliases` 表，使 resolver 输入任一形态（缩写/英文全称/中文）都能命中同一节点。与 `sync_keyword_aliases`（事后全库补建）互补——前者摄入时即时覆盖，后者定期扫漏。
   - **命题裸缩写消解（`resolve_abbreviations.py`，2026-08-06）**：命题 path/title 中的概念须用 keyword id 表示。裸缩写双层校验（均限本知识库，不上网）：①图层 `resolve_bare_name` 查 alias 表 + keyword 节点，命中则已建立关联；②raw 层 `extract_abbreviations` 提取命题源页 raw 关键段的缩写定义。两层均 miss → warning（知识库内无全称可溯，需人工判断是否新建概念）。`--list` 列出待消解项，`--apply` 批量消解 raw 有定义的缩写（建 keyword 节点 + 更新命题 path + 建包含边）。待办 occurrence 按 warning 的 `field=subject|object` 绑定真实端点，页面自身的 canonical path 仅作内部 ID，不进入缩写待办；去重键包含 page/field/端点/token/locator。非阻断后置：摄入照常跑完，agent 看 warning 后定期批量处理。
   - **可选边定位**：知识边的 `source`/locator 可使用 `wiki/page#heading-slug` 或 Raw locator，也可为空；不得因缺失而报错或告警。事实下钻优先读相邻 Wiki section，再沿该节脚注精确读取 Raw。Markdown/TXT Raw 使用标题、不可变行范围，或事实块同行/紧随其后的 Kramdown 显式 ID（如 `{: #fact-example-20260905}`）；`read-raw` 只返回该锚点绑定的事实块。文本型 PDF 可使用页码范围；论文一律使用 MinerU `paper.md`。`#全篇` 仅是旧式文件级 provenance，不是可向 LLM 返回全文的读取指令。结构性 `包含/相似` 属程序派生，confidence=`推断`。
   - **稀疏导航连通性**：Graph 只保存检索导航关键边。命题中被确定性匹配的概念不得因“保证可达”被自动提升为 `论文→研究关键词→概念`；论文经 proposition/`包含` 已可导航。未直连概念只进摄入报告 `navigation_connectivity_candidates`，不写事实边。
   - **无 page 人物**：程序仅将作者/通讯作者/参会/指导/师从/所属/任职于等人物关系产生的无页 entity 标记 `entity_subtype: person`；数量由 `.scripts/person_entity_audit.py` 审计，软上限 2000、预警线 1600。高影响人物由 `ingest_common.detect_people_page_candidates` 在每次 ingest/query 后自动检测，达标者写入 `cross-domain/people-pending.jsonl`（标准：≥6 篇论文作者 / ≥4 篇通讯作者 / ≥3 次会议提及 / ≥2 种人物关系类别，排除所属/任职与占位符）。达标者由 `build_people_pages.py` 自动建来源感知的检索辅助页并迁移 graph node path：仅使用相关论文/会议 Wiki 已绑定且真实存在的 Raw sources，会议型人物使用 `speech-recognition/low`，不写成论文作者；没有 Raw 来源时不建页。程序同步 `Wiki → 来源 → Raw` 边、规范化相关 Wiki 人物链接，并对全部新增/重链页面运行 `ingest_check --graph`；ERROR 使 maintenance 失败。无法 ASCII 化的姓名使用基于完整姓名的稳定哈希 slug，已有目标文件必须先核对 frontmatter `title`，标题不一致或缺失时按 slug 冲突跳过留待人工。
   - **Hub 页**：通过语义三元组建立 hub↔page 边（谓词由页面与 hub 名的语义关系定，如`涉及`/`主要研究`）
   - 关系类型见下方「通用图边约束」及按域派发的关系规则
   - **edge confidence**：每条带 `[可追溯]/[推断]/[存疑]`（默认 `[可追溯]`，推断显式标）；`[SR]` 标记从本页 `source_type` 派生
   - **师生关系**是直接语义边（`导师 → 指导 → 学生`）；合作关系走 junction node 模式（不存派生合作边，见下方关系类型表注）。边 locator 可选，事实回溯走相关 Wiki 脚注

8.5 **引文提取(论文类)**:从 raw paper.md 的 References 段提取引文,建 citation-only 节点(含标题) + 引用边,让引用网络不因被引端未摄入而断链
   - **提取策略:LLM 写模板,代码提取**(语义-确定性分离)。`extract_citations.py` 内置 venue 锚点表 + 姓氏边界正则,机械提取 author/year/venue/title,零 LLM 成本。期刊名是有限集合,作为确定性锚点;标题靠"venue 锚点定位 + 姓氏边界(2+字母词)分隔作者列表与标题"提取
   - **标题规范**:有标题的记录标题(PRL 短式引文源中无标题的留空占位,不硬猜)。标题存 nodes.title 字段(裸名仍是 path 主键)
   - **未命中分类**(失败显式化,记 `.scripts/citation-templates/unmatched.log`):
     - `no-title-in-source`:venue 命中且找到作者边界但无标题文本(PRL 短式,源本无标题,终态)
     - `template-gap`:venue 命中但作者边界未找到(有标题但提取失败,可回补)
     - `no-anchor`:无 venue 但 author/year 在(节点建好,title 占位)
     - `unparsable`:author/year 全缺(当场 LLM 兜底填属性,模板扩展留建设期)
   - **命令**:
     - 机械模式(推荐):`extract_citations.py mechanical <paper.md> > citations.json` → `graph_ingest.py ingest --page <page> --citations citations.json`(全自动建边+补title,零LLM)
     - prefill 模式(复杂格式):`extract_citations.py prefill <paper.md>` → LLM 填 JSON → `graph_ingest.py ingest --triples <JSON>`
     - 回补:`extract_citations.py backfill-titles`(全库扫描,补已有引文节点的空 title)
   - **跨论文补全**:摄入时若引文节点已存在且 title 为空,而本次提取有 title,自动补全(`--citations` 模式内置)。`backfill-titles` 全库扫描也能跨论文补全(论文A无标题、论文B有标题→取B的)
   - `graph_ingest.py ingest --triples <JSON>` 入库:引文节点自动建(entity),引用边+发表于边入库
   - **auto-merge**:若该论文此前作为引文节点存在,ingest 时自动吸收(步骤 8 的 graph_ingest 已内置)
   - **膨胀控制**:只建被本库论文引用的引文节点,不凭空建;引文节点 source 指向引文列表路径(非 raw)

9. **Topic Hub 维护**：普通 ingest 只向已有 canonical Scope 的 Hub 路由，不自动创建、改写 Scope、分裂或合并。代码可报告候选、代表成员与 route probes；主 Agent 在独立 Hub 任务中确认 title、Scope、parent 和写入意图。详见 `operations/HUB.md`。
   - **更外层导航视图(L3)提示**：若巩固时发现某主题 L2 review 已达 HUB.md「更外层导航视图(L3)触发与生成」的触发信号(导航成本超预算/候选集过大/单页过长/层内成稳定簇)，向用户建议建更外层导航视图(地图非综述，只存路由指针)

### 收尾

10. 追加 `wiki/log.md`，记录本次操作
11. **即时校验(确定性壳)**：对本次摄入/修改的每个 wiki 文件运行 `.scripts/ingest_check.py <file1> [file2 ...]`(只读,不修改文件)。只校验**确定性结构**(frontmatter 必填+枚举、路径/type 一致、标准 section、wikilink 悬空、来源存在/配对/locator、日期、status/superseded_by 一致),不查语义(语义正确性仍由 LLM 把关)
    - **ERROR 阻断提交**：有 ERROR 须按报告定向修复后复检,全过才继续步骤 12。典型 ERROR:缺 `source_type`(Q9 教训)、枚举非法、`status:deprecated` 无 `superseded_by`、`##` section 重名、新页(created ≥ 2026-07-19)缺 `## Navigation`/`## Content`、正文残留 `RAW#Lx`、形如 `[^r13]6>` 的残缺 Raw 脚注或已用脚注无法精确回读 Raw。图校验为绿色不能替代 Wiki→Raw 完整性校验
    - **WARN 不阻断**：旧页缺标准 section(渐进迁移)、语义槽缺失(可能延迟巩固)、悬空 wikilink、sources 路径不存在、覆盖度锚点缺失(v6,见下)、未认可的提取引擎(v8,见下)——建议修,不卡流程
    - **提取引擎检查(v8,2026-10-10)**：默认认可 MinerU；仅当 `preferred: paddleocr` 的引擎记录同时包含 `source: paddleocr_official_api`、`model: PaddleOCR-VL-1.6`、`task: doc_parsing`、公开 PDF 上传授权、输入/请求 SHA-256、job ID、正页数和 fallback reason 时认可备用完整解析。不豁免 BLSC、Docling、PyMuPDF 或缺失溯源的 PaddleOCR；不压制其他 WARN。无 `parse_meta.yaml` 的非 PDF source 不触发。
    - **覆盖度锚点检查(v6,2026-07-27)**：ingest_check 对 paper-summary 类自动检查 raw 锚点(标题共同词/作者集合),缺失报 WARN。标题和作者优先使用相邻 source.yaml 中 `review.locked=true` 的 bibliographic.title/authors；锁定项不可用时才回退 paper.md 首个 H1/机械作者提取，避免把出版社包装 H1 或 affiliation 碎片算作论文书目。此检查是脚本检查(零 LLM token),非全读;语义级覆盖判断由 LLM 在上下文内复用 raw 完成(见 step 8 上下文复用),不二次读 raw
    - **来源/图联动检查**：默认检查来源实体、PDF/Markdown 配对、符号链接和已填写 locator；追加 `--graph` 后，检查 `sources` 对应的 Raw 文档包节点及 `Wiki → 来源 → Raw` 直连边，并继续检查论文作者集合/venue/方向 Hub 冲突与占位符元数据节点。知识边 locator 不要求填写；方向边必须指向唯一且自洽的 Hub path。
    - **附带发现上报**：执行任一指令时附带发现的 WARN(含本次校验及顺路看到的结构缺陷)，指令末向用户提示修复建议(只提示,不自动扩面修复)，不静默压到 LINT 周期。趁文件在上下文内修复成本最低；LINT 仍负责未被附带发现的全库积压
    - **分工边界**：即时 check 只保本次摄入**局部事务正确**;全库健康(孤立页/重复概念/长期未更新/过期政策/Hub 超预算)仍由离线 `LINT` 操作负责,勿每次摄入全库体检
12. **派生同步（v4，2026-07-25 主数据化）**：边已在步骤 8 增量入库，无需重建
    - **不再有图重建步骤**：graph.db 是边唯一源，步骤 8 增量加边即完成；原 `graph_build.py --build --apply` 全量重建已废弃
    - **不再有全局 triples / keyword-index**：`triples*.md`/`keyword-index*.md` 已删（融进 graph.db），`rebuild_triples.py` 废弃
    - page-catalog.md 仍由 `ingest_build.py --catalog` 派生（frontmatter 节点列表，人可读视图，不涉及边）
    - **待补清单更新**：跑 `.scripts/graph_ingest_status.py --write` 更新 `cross-domain/ingest-pending.md`（标记历史遗留未进图的 md；本次 ingest 的页自动从清单移除。新摄入文件走标准流程直接进图，不进此清单）
    - **统一后置维护（inbox/直接 resume）**：至少一个文件真正 `completed` 后运行 `ingest_inbox.run_post_ingest_maintenance()`；缩写待办按精确 token 原子去重，Raw 内已有定义的自动消解，其余生成类型化 Agent task；人物页继续代码生成；Hub 新建与稳定超限分裂也生成受限任务。完整回执进 `temp/inbox-maintenance/`，紧凑结果分别保留 `file_status` 与 `maintenance.status`，维护失败不得伪装成文件摄入失败或被静默吞掉。维护完成后，`quality_warning_history` 保留曾发生的去重审计记录，`quality_warnings` 只列当前未解决项，`quality_status` 仅由当前项派生。

13. **自检**：检查本次创建的页面中所有 `[[wikilinks]]` 指向的页面是否存在，缺失的立即补充(步骤 11 已程序化覆盖悬空检测,此步作为语义复核：确认悬空是真缺失而非跨域别名)

14. **可疑确认（按风险排序，v5,2026-07-27 修订）**：摄入末尾，对可疑项按风险排序后找用户确认（非平均审查所有项）：
   - **高风险（立即确认）**：模型最不确定的（confidence=[存疑]）× 连接重要节点最多 × 一旦错误影响范围最大
   - **中风险（批量确认）**：待核实别名/人名（corrected.md aliases 块 `status: pending`）、关系待核实的（如"杨老师"指代不明）
   - **低风险（保留待观察）**：标了 `[存疑]` 但低频/低影响的术语
   - 对话内按风险分级列给用户确认/驳回，不引入新工具
   - 用户确认的别名 → 写入 `graph.db` aliases 表（status=confirmed,resolved_name/evidence/confirmed_date 记审计）;不再写 people-aliases.yaml(已删)
   - 回填：别名确认后扫描历史 wiki 参与者行，将裸名替换为 wikilink 并补建参会边

### 巩固模式:即时 vs 延迟

| 模式 | 触发 | 执行范围 | 适用场景 |
|------|------|---------|---------|
| **即时巩固**(默认,现状行为) | 高显著性文档(命中 ≥2 条显著性信号) | 阶段一+阶段二一次完成 | 引入新方法/新作者/新关系的核心文档 |
| **延迟巩固** | 低/中显著性,或需跨多篇累积 | 仅阶段一(编码);阶段二留给后续批量 | 边缘实体、待多篇积累后再抽象的概念 |

**延迟巩固机制**:
- Ingest 时若选延迟巩固,只做步骤 1-3(编码),跳过 4-9
- 在 `log.md` 记录 `consolidation: pending`,标注待巩固原因(如"需跨多篇累积""边缘实体")
- 后续可通过 **Scan 操作** 或手动触发批量巩固:对多个 `pending` 文档一次性执行阶段二,实现跨多篇累积压缩。累积压缩的层级生长(更外层导航视图 L3)触发规则见 `operations/HUB.md`「更外层导航视图(L3)触发与生成」
- 延迟巩固期间,该文档仅有 primary summary,可被检索但无级联关联——符合"遗忘是降级非删除"(低显著性不级联,但 raw+summary 保留)

**显著性判定信号**(决定即时/延迟,详见 `thesis.md` 写入策略):① 新方法/框架 ② 新作者/机构 ③ 新关系(三元组) ④ 新数据/实验 ⑤ 新数字/指标。命中 ≥2 → 即时巩固;命中 ≤1 → 延迟巩固。

---


## 批量摄入子流程

> 触发：一次性摄入 ≥3 篇同类文档（如批量补文献）。核心策略：默认延迟巩固 + 编码最小读取 + 分级详略，摊薄单篇开销。这是「巩固模式:即时 vs 延迟」的场景化落地，不替代单篇即时巩固。

### 编码阶段最小读取

**提取成功即质量保证**：MinerU/docling 返回 `✅ 写入 paper.md` 时输出质量已由引擎保证。检测只做三件事（~100 tok）：文件存在 + size 合理（>5KB）+ 标题行正确（`grep -m1 "^# "` 非乱码，如不是"References"/乱码碎片）。**不读全文验证质量**——raw 读取仅服务于 wiki 编码所需的定向段（abstract + method + results），不为"确认没乱码"额外读。

论文结构规整，编码时不读全文（60-90KB），只读关键段送入上下文：
- Abstract（核心贡献一句话）
- Method 关键段（方法定义/框架）
- Results 表（主要数字）

**必须按 section 定向截取，禁止头部切片**：

**用脚本截取**:`.scripts/read_paper.py <paper.md路径> [sections...]`
- 默认截 6 段(abstract/introduction/method/results/discussion/conclusions),模糊匹配标题写法(罗马数字/编号/中英文)
- 识别二至六级 Markdown 标题；短父节合并实际层级子节及罗马数字父节下的字母子节，保留原始行号，避免同名附录取代主文。API 长文上下文在原有总预算内补入明确概率、充分条件与适用范围的完整来源行，并保留预算内可完整容纳的首段摘要；这些只是取证候选，不替代逐项条件核对。
- 一次调用替代多次 grep+sed,省工具调用;报告命中/未命中(防漏读)。`A B S T R A C T`、`C O N C L U S I O N S` 等全大写单字母间隔标题仅在折叠后命中已知 section 名时参与匹配，输出仍保留原始标题和行位置。Abstract 无 `##` 时只接受可机械识别的 preamble 摘要边界；没有边界即报告 missing，不得把标题、作者或机构地址冒充摘要
- stderr 输出诊断(命中哪些/未命中哪些/合计 token),stdout 只输出 section 正文
- **禁止 `sed -n '1,Np'` 头部切片冒充定向读取**——头部切片靠"论文核心前装"运气,长综述(如 RMP/AIP 综述,正文数百节)会漏掉方法/结果段,产生无 raw 证据的论断(违反可追溯原则)

section retrieval 思想用于 raw 上——只把关键段计入上下文 token,非整文件读取。跳过 Related Work / References / Appendix。
未命中的 section(如无独立 Discussion 段)是正常的,不补读——不同论文结构不同,不必凑齐。

**缩写提取（v2,2026-07-23 新增）**：读关键段时同步提取缩写配对，写入 frontmatter `abbreviations` 字段（`abbr: TNR` + `full: "Tensor Network Renormalization"`）。
- **规则**：只提取 raw 关键段（Abstract/Method/Results）里出现的缩写，不扫全文——与 wiki summary 同源，可追溯到 LLM 实际读的内容
- **机械提取**：`.scripts/extract_abbreviations.py <page> --apply`（括号注解型 `Full Name (ABBR)` + 中文 `全称（ABBR）`，首字母验证+出现≥2次过滤噪音）
- **无缩写不强加**：raw 关键段无明确缩写定义（如纯中文综述/专利）则 `abbreviations: []`，不编造
- **原文拼写错误纠错**：全称从 raw 提取后,对照已知纠错表(`.scripts/extract_abbreviations.py` 的 `RAW_TYPO_FIXES`)纠正 full 字段为正确拼写,同时用 `raw_form` 字段标注原文错误形式(可追溯)。仅纠正确认的常见 typo,不做通用拼写检查(学术术语不在通用词典)
- **缩写并入 aliases（v4，2026-07-25 主数据化）**：缩写（abbreviation）是别名的一种，并入 graph.db `aliases` 表。ingest 时 `graph_ingest.py` 层1机械抽取 title 括注/wikilink 显示名自动识别 alias（含缩写），碰撞记冲突不覆盖。查询走 `query_graph.py search`（查 title + aliases 表）。不再有 frontmatter `abbreviations` 字段，不再有 `abbreviations-index.md` 派生索引

### 分级详略（按威胁度）

对标文献按与 KR Wiki 框架的重合度（威胁度，见 `projects/知识系统研究与建设/kr-wiki-paper/notes/status.md` 排序）分级：
- **高威胁**（维度重合）：详写「六、关联」对比表 + 完整差异化分析
- **低威胁**（维度正交）：只留 Core Triple 对比关系 + 一句差异化，不写完整对比表

非对标文献（用户研究方向参考）按常规三段，不强制对比表。

### 默认延迟巩固

批量场景默认走延迟巩固（见上「巩固模式」）：先只编码（Navigation + Content，语义槽留空待巩固），triples/索引/对比表留批量巩固。`log.md` 标 `consolidation: pending`，标注待巩固原因。

### 批量巩固

N 篇编码完成后一次性执行巩固阶段（步骤 4-10）：
- triples 批量归位（可跑 `rebuild --apply`，2026-07-22 已解阻）
- `index` 批量更新（keyword-index 已废，融进 graph.db）
- 对比表按分级详略补写
- `ingest_check` 批量校验（不省）

仍走标准校验（步骤 11-13 不省），确定性壳不因批量而降级。

## 更新模式 — 执行步骤

**旧 Excel/Word 仅缺证据载体**：已有 `.xls/.xlsx/.doc/.docx` 原件且 Wiki 正文无需事实修正时，使用 `INGEST_BACKEND=agent python3 .scripts/ingest_document.py --repair-companion --file <公共域 Raw 原件> --wiki-path <已有同域 Wiki> --subproject <domain>`。程序只补均缺失的同 stem Markdown 和来源 sidecar；宿主按 `agent-task-v1` 从真实提取补精确脚注，不改正文、sources 或既有引用，再沿任务 `--resume` 校验提交。重新提取、原件/旧页/暂存哈希、`raw-companion-v1` 双哈希和 `ingest_check` 共用既有确定性内核；异常回滚新增 Raw、Wiki 和日志，完成后幂等恢复。语义不变，不重建 Graph；仍做局部自检及必要的派生目录同步。已有 companion/sidecar 冲突或事实需要修改时拒绝这一窄路径，走相应受管重建或普通更新，不为单一样本绕过校验。

1. 读取新版文件（局部纠错则读取既有 Raw），对比已有 wiki 页面，找出增量变化。**若新旧版存在结论冲突**(数字矛盾或结论不一致),按「冲突处理分支」三级分级判定——版本演进则旧页标 deprecated+superseded_by 新建页,事实错误则直接修正(旧版若仍有参考价值可保留 deprecated 副本)
2. 更新 wiki 页面受影响的主体内容（摘要、数据、结论等），局部修订不要求重写整页
3. **保留**：人工手动添加的 `related` 链接、`tags`、注释、Query 产生的分析段落
4. 更新 Frontmatter 中的 `updated` 日期和 `sources` 路径
   - 同时更新页面内锚点：新增声明的锚点，删除已移除声明对应的锚点
5. 如需删除新版已不存在的内容，在该段落后标注 `~~(旧版内容，新版已移除)~~`
6. **核心导航维护**：按核心导航判据复核本次变化涉及的发现入口，同创建模式步骤 8 更新图关系；不恢复已删除的关键词索引
7. **三元组维护**：同创建模式步骤 8，更新涉及的三元组（新增关系、删除过时关系）；[SR] 标记随 source_type 自动应用，不可移除
8. **Topic Hub 维护**：同创建模式步骤 9，更新涉及主题的 Hub 页摘要和导航
9. 追加 `wiki/log.md`，记录 `update | base_name (旧版本 → 新版本)`
10. **收尾校验同创建模式步骤 11-13**：`ingest_check`（不省）→ `ingest_build` 派生同步 → 自检。更新同样改了 frontmatter/triples/section，确定性壳不因更新而降级

已完成会议事务若发现人物被错误解析，或 Wiki/MEETING_IR 投影保留了被后文推翻的旧结论，使用 `repair_meeting_identity.py` 依据原 Raw、evidence-bound MEETING_IR 和既有学生候选目录执行 `plan-only → apply`。身份修复提交 exact mention、canonical entity 与学生更新；投影修复提交位于 `temp/meeting-repair/` 的 Wiki draft，以及完整 IR 或只精确替换一个旧决策的 `meeting-ir-repair-patch-v1`。该入口先验证 evidence、IR/Wiki 与回滚式 Graph plan，应用时事务化更新会议 Wiki、`entity-resolution.json`、MEETING_IR、semantic、Knowledge IR、Graph plan、Graph 来源边、学生指导投影与 `conflict-fix` 日志，最终执行 `ingest_check --graph`；失败恢复备份。不得直接手改 Raw 目录中的派生文件或裸改数据库。对于旧 compiler 将多个姓名写法合并为 `甲/乙` 的待办，仅当整串不在原文且每个成员均逐字存在时允许按成员核验；归档的用户确认必须明确包含完整合并串及确认姓名。重复、重叠或缺失成员拒绝，逐个原文写法保存解析结果，不猜全局别名。

会议类型按目标域校验：academic 使用 `conference-summary`，admin/business 使用 `meeting-summary`；不得为通过修复预检将行政或商业会议改成学术类型。两种会议类型的“本会议”主体均归一到当前 Wiki 路径，其他来源、IR、图与事务检查保持适用。

---

### 用户确认会议姓名：统一准备与提交

用户补充姓名时，优先使用 `repair_meeting_identity.py --prepare-confirmation`。宿主将用户原话和明确映射写入 JSON；程序不猜姓名或人物页身份。输入格式：

```json
{
  "schema": "meeting-identity-confirmation-v1",
  "date": "2026-11-03",
  "statement": "用户的完整确认原话",
  "corrections": [
    {"mention": "原文写法", "label": "确认姓名", "canonical": "academic/wiki/authors/explicit-person-id"}
  ]
}
```

`mention` 必须选择该会议已有的一条 compiler identity decision，且逐字绑定 Raw；历史 `甲/乙` 合并项按上述规则核验。接受 1–16 项、每项一个不同的显式人物页，人物页不存在时生成带日期、来源及事实引用的完整草稿；已有页须为同名 people 页。跨条目合并身份等复杂修订继续使用原投影修复入口。

每项还可提供 `statement`（完整原话中的逐字摘录，包含该人物姓名）、`certainty`（默认 `confirmed`，推测须显式 `tentative`）与 `nickname`（仅明确确认且可全局复用的单一原称呼，不接受 `甲/乙` 组合）。人物页只投影本人的短断言/摘录，完整多人原话在该确认第一条 Raw 事实中保存一次。显式 nickname 经受管图 writer 进入 alias；同一 alias 指向多人的情况退出自动精确匹配，情境称呼不全局化。

`tentative` 保留原称呼与 unresolved 状态，候选人物另存；参会/汇报/责任端点不生成确定人物边，不因事务 completed 升级身份置信。对已解析身份撤回确定性时，如涉及显式关系或该人物学生投影则要求专门投影修复，不能自动丢弃事实。旧姓名确认段和历史原话保留，新限定追加并引用；宿主复核当前叙事是否仍过度确定。

```bash
python3 .scripts/repair_meeting_identity.py --transaction-id <已完成会议事务> --prepare-confirmation temp/confirmation-input.json
# 按返回的 agent-task-v1 复核 bundle/wiki.md，再执行返回的 next_command：
python3 .scripts/repair_meeting_identity.py --transaction-id <同一事务> --apply-confirmation temp/meeting-repair/<bundle>
```

prepare 只生成受管暂存材料：事实提案、人物页、引用、IR、姓名映射与 Wiki 草稿。宿主复核局部姓名修改，仅对明确确认的项移除已取代的“身份待确认”正文，tentative 保留限定，保留历史原话、其他未决信息与来源限制；只编辑任务声明的 Wiki 草稿。程序生成文件与准备时的会议输入绑定哈希，失配时拒绝提交。`agent-task-v1` 交回当前宿主，不调用 DSH 或 API LLM。

apply 先检查字段、日期、IR 与引用，再依次复用用户事实归档、会议修复及原批报告对账。缺字段等错误在 Raw/Graph 写入前返回；后续阶段保留原事务的提交后校验和回滚。归档成功但会议修复失败时返回 `confirmation_archived=true`；会议成功但报告失败时返回 `meeting_repaired=true`。重新执行同一 apply 命令只续跑剩余阶段，已完成会议须重新核对既有内容回执。用户事实已成功归档后不因下游失败回删。

多份确认共享用户事实档案，按 **prepare → 复核 → apply → 下一份 prepare** 推进。旧包仅因另一事务尾部追加而过期时，可显式执行 `--refresh-confirmation temp/meeting-repair/<bundle>`，然后继续原 apply。刷新要求旧 Raw 前缀字节、pending、所有目标 Wiki 及会议输入哈希保持，待归档事实 ID 尚未存在；保留宿主草稿并记录原快照历史。旧包无前缀长度、已有归档回执或任一输入/目标被修改时拒绝，不能通过刷新绕过并发保护。

暂存事实只使用该 bundle 下的 `facts-pending.md`，不消费普通 inbox。stdout 返回计数、验证状态、报告及回执路径；详细资料留在原事务报告。此入口减少手工拼接，不放宽最终校验，也不新增语义模型调用；原始转写和历史 corrected 派生物不重写。

## 冲突处理分支

检测到冲突时(创建模式步骤 3.5 或更新模式),按三级分级处理。

| 冲突类型 | 触发信号 | 处理 |
|---------|---------|------|
| **事实错误** | 数字矛盾 / 实体相同结论不同 + 有 raw 证据 | 修 wiki 改正(基于 raw 证据),记 log.md 标 `conflict-fix`,updated 推进 |
| **版本演进** | 时间标记(新旧文件) + 新旧都合法(如政策更新、论文修订) | 旧 wiki 标 `status: deprecated` + 填 `superseded_by` 指向新版;新建 current 页;Hub 时间线串联新旧版 |
| **视角补充** | 实体相同结论不同 + 无 raw 证据 / 新增视角无矛盾 | 不改已有 wiki,建对比页(comparison)保留多视角,两边 `related` 互指;不强制合并 |

**判定流程**:
1. 先看是否有 raw 证据支撑新旧结论——有则事实错误,无则视角补充
2. 新旧若都合法(时间标记 + 内容不矛盾只演进)→ 版本演进
3. 数字/数据矛盾 → 事实错误(以 raw 为准)

**与遗忘策略协同**:版本演进中"旧 wiki 标 deprecated"= 遗忘策略的软遗忘(降级非删除,保留可追溯)。更新与遗忘在版本演进场景下是同一动作两面。

冲突更新时若文件重命名,id 机制(远期)保证关系不断;当前用 wikilink,重命名需手动同步引用。

## 级联创建策略

Ingest 时，除来源摘要页外，还应触发的级联页面。

### academic 论文摄入

论文正文应当能独立解释核心主张。将研究对象、关键做法、适用条件与对应结果写在一起，保留作者归属，区分原文结果、他人工作与本库综合。性能比较须交代指标、基准与实验设置，复杂度须说明固定量、单步或总成本。撰写时从单独阅读本节的角度检查关键符号与前提，必要时指向本页已有解释。对有助读者找回结果、且在该版本核过的定理号、公式号、章节和图表编号，随主张保留。保留精确脚注供获准复核。无需增加固定栏目或独立审阅轮次。锁定书目中已核定的 DOI 与 arXiv 编号由程序回填到 Wiki，版本后缀随原记录保留。没有标识时不猜测。旧导读的文献级归属只供查询，新增摄入仍须通过正文脚注检查。

一篇论文摄入时，除 `paper-summary` 页面外，还应触发：

| 级联页面 | type | 触发条件 |
|----------|------|----------|
| 概念页 | `concept` | 论文提出的新方法/框架 → `wiki/concepts/` |
| 人物页 | `people` | 与张明远共同署名至少一篇论文的作者 → `wiki/authors/` 极简检索指针；纪要中需记录个人属性/师生/合作关系的人物也建页；其他人物默认只建 entity 节点 |
| 对比分析 | `comparison` | 多篇论文使用同一方法时可合并 → `wiki/comparisons/` |

一篇论文平均产生 3-5 个 wiki 页面，形成知识网络。

---

## 通用图边约束

从摄入内容中提取结构化关系，使用以下关系类型：

| 关系类型 | 含义 | 示例 |
|----------|------|------|
| `任职于` | 作者任职于某机构 | 作者Z → 任职于 → 首都师范大学 |
| `就读`/`所属` | 人就读于/所属某机构（指向 entity 机构节点） | 方大智 → 就读 → 首都师范大学 |
| `来源` | Wiki page → Raw 文档包节点（原件与同 stem locator companion 共用一个节点） | cnu-ran-shiju → 来源 → 个人简历(raw) |
| `主讲` | 人 → 课程节点 | 张明远 → 主讲 → 电动力学 |
| `依据` | 政策/决策依据某文件 | 决策A → 依据 → 政策文件B |
| `前置` | 教学页面/知识点有前置依赖；teaching `prerequisites` 确定性编译使用此规范谓词 | 量子纠缠 → 前置 → 量子态 |
| `应用于` | 某方法应用于某场景 | 张量网络 → 应用于 → 模型压缩 |

只建能脱离上下文独立成立的原子边；派生或间接关系由图遍历推出。graph.db 只保存导航级关联，数值、证明、步骤与背景叙述留在 wiki `Content`；每条边必须能回溯其 raw 或 wiki 证据。

页面主体指代由写图器统一处理，不依赖 Worker 自觉：document 域的 `本文件`/`本文档`、论文的 `本论文`、会议的 `本会议` 在 semantic、`--triples-json`、`--triples-file` 和直接 IR 通道使用同一归一与残留拒绝规则。teaching `prerequisites` 只接受已摄入同一图的 `[[topics/...]]` topic，并与 semantic 中重复的 `前置` 边去重。

## 学术图边关系

| 关系类型 | 含义 | 示例 |
|----------|------|------|
| `提出方法` | 论文/作者提出某方法/框架 | 论文X → 提出方法 → 矩阵乘积纠缠 |
| `对比方法` | 论文对比了某方法 | 论文A → 对比方法 → 矩阵乘积态 |
| `属于领域` | 概念/方法属于某研究领域 | 矩阵乘积纠缠 → 属于领域 → 量子多体 |
| `发表于` | 论文/专利发表于期刊或会议（指向 entity venue 节点） | 论文X → 发表于 → PRB |
| `作者` | 人是论文/专利的作者(含通讯) | 张明远 → 作者 → MixT专利 |
| `引用` | 论文引用某论文/概念 | 论文X → 引用 → 论文Y |
| `主要研究` | 论文到 research-direction Hub 的导航关系；程序只用可定位的 `## 研究方向定位` 句与 active Hub `## Scope` 匹配后生成。LLM 不选择方向谓词，也不在语义槽中输出论文级方向/标签边 | 论文X → 主要研究 → 强关联电子系统 |
| `研究基础` | 论文建立在某研究点之上 | 论文X → 研究基础 → kagome反铁磁体 |
| `核心方法` | 论文用的关键方法 | 论文X → 核心方法 → iPEPS |
| `核心创新点` | 论文的新发现/贡献 | 论文X → 核心创新点 → 价键晶体VBC |
| `局限性` | 论文识别的局限/不足 | 论文X → 局限性 → 仅考虑最近邻相互作用 |
| `未来展望` | 论文提出的展望/扩展方向 | 论文X → 未来展望 → 可扩展至长程相互作用 |


> **论文→概念谓词**：仅写能准确表达关系且有 Raw 支持的谓词，如 `研究基础`/`核心方法`/`对比方法`。套不上时省略该边，不用通用「研究关键词」兜底。
>
> **谓词集动态扩充聚合裁剪机制**：集本身允许动态扩充、聚合、裁剪（不是封闭死集），但走受控闭环：
> - **日常 ingest**：LLM 按参考集归类，不擅自造新谓词
> - **扩充触发**：某个明确关系在多文档中反复出现 → 提议提升为正式谓词（标注理由+典型实例）→ 加入集
> - **裁剪**：同义/近义谓词合并（靠 `base_predicate()` 前缀匹配）、低频长期无用裁剪回退为兜底
> - **闭环**：不擅自改，走「提议→（开发期）用户确认→加入/回退」
>
> **数量上限（软上限，WARN 不阻断）**：
> - 研究方向：由程序比较可 locate 的研究方向定位句与 Hub Scope
> - 概念边数量只作信息密度提示，不决定 Hub 归属或分裂
> - 超出时 LINT/ingest_check 提示检查是否在堆砌
>
> **概念节点写法（统一格式）**：概念名尽量写为「中文英文(缩写)」，使节点本身语义明确：
> - ✅ `密度矩阵重整化群density matrix renormalization group(DMRG)`
> - ✅ `连续矩阵乘积态continuous matrix product state(CMPS)`
> - ✅ `检索增强生成retrieval-augmented generation(RAG)`
> - ✅ `量子计算quantum computing`  # 无公认缩写则不写括号
> - ✅ `纠缠熵`  # 无对应英文则只写中文
> - ✅ `Born machine`  # 无对应中文则只写英文
> - ❌ `DMRG` / `CMPS`  # 裸缩写 embedding 语义弱，易误匹配方向
> - 规则：有中文+英文+缩写三者时写「中文英文(缩写)」；无公认缩写则写「中文英文」不写括号；无对应中文则只写英文；无对应英文则只写中文
> - 缩写须按论文原文展开为全称，不得自行编造缩写或全称（2026-08-10）
> - 程序侧：裸缩写依次查图 alias 与 Raw 中的 `Full Name (ABBR)` 定义；只有两者都无法消解时保留非阻断 WARN。

> **junction node 模式**:合作关系**不存派生边**。两人合作 = 共享论文/专利 → 论文/专利本身是 junction node → 各存一条 `人 → 作者 → 论文` 原子边,合作在查询时从"共享论文的作者边"推出(图遍历 BFS 一步即得)。派生合作边(如 `A → 合作者 → B`)已弃用,不抽取。师生/指导关系是**直接语义关系**(非共享产物派生),保留直接边；边 locator 可选，事实依据保留在相关 Wiki section 的 Raw 脚注。

> **枢纽节点与原子边规则**：junction 模式从「合作」推广到一切「因某产物才搭上关系」的实体——**只建能独立成立、脱离上下文仍可独立指代的原子三元组边；派生/间接关系不建边，靠图遍历推出**。论文/专利是典型枢纽：作者、方法、概念都因这篇论文产生关系，各只和论文连，不彼此连。具体：
> - **论文枢纽**：论文节点先建且为中心。`人 → 作者 → 论文`、`论文 → 发表于 → 期刊`、`论文 → 提出方法 → 概念` 是原子边（各自独立成立）。
> - **单位只和人连，不连论文**：`人 → 就读/所属 → 单位` 是原子边（「方大智就读于首师大」独立成立）；`单位 → ? → 论文` 是派生（经人这座桥，两跳遍历即得），不建。
> - **人不连期刊**：`人 → ? → 期刊` 是 `人→论文→期刊` 的派生合并，不建边；查「某人发在哪些期刊」走两跳遍历。
> - **判断标准**：这条边脱离上下文还能不能独立指代、独立成句。能 → 建边；它的成立必须借助第三个实体才有意义 → 不建，让那个实体当枢纽。
> - 此规则与反哺体系正交：默认走遍历；仅当遍历路径过长（三跳以上才答得出）时，反哺物化一条 shortcut 边。
> 
> **学术方向 Hub（Scope 路由）**：论文 Wiki 是摄入子图的枢纽。建边分两类：
> - `论文 Wiki → 主要研究 → Hub`：程序只读可 locate 的 `## 研究方向定位` 一句，与 active Hub 的 canonical `## Scope` 比较。top-1 同时通过 threshold 与 margin 才写边，并把该句 locator 写到边上。
> - `论文 Wiki → 核心方法/研究基础/对比方法等 → 概念节点`：只在关系有明确 Raw 支持时保留。不再产生通用 `研究关键词` 谓词。
>
> **Hub 动力学（派生导航）**：Hub 同时是 keyword、proposition、People page 等普通节点的可重叠动态群落。图融合完成后，程序只对本页一跳内的有效类型化 profile 做局部刷新，结合 Scope、同类成员原型与图邻接 affinity，幂等维护 `普通节点 → 聚类于 → Hub`。People page 只有存在可 locate `## 人物画像` 时参与；研究人员、行政人员、学生等按各自角色写画像，无 page 的 person entity 不参与。embedding 不可用时保留旧 membership。
>
> Hub 身份只由稳定 path、简短 title 和一句 Scope 定义。arXiv 方向只初始化根 Scope。新摄入不写 seeds、Hub `## 关键词` 或 catch-all 队列，也不由概念数量自动分裂。未归类、歧义、旧 Hub 无 Scope 和 new/split/merge candidate 都是 soft state，不产生摄入 ERROR/WARN。普通 membership 可由程序自动更新；摄入末期达标候选簇（cohesion≥0.6 且 members≥4）自动触发 agent 生成定义并 create_hub，不达标候选静默进 backlog；split/merge 仍由主 Agent 确认。详见 `operations/HUB.md`。

## 会议图边关系

| 关系类型 | 含义 | 示例 |
|----------|------|------|
| `参会` | 会议纪要 → 参会者 people 节点（仅对有 people page 的建边；`is_sr=1`，`confidence=[可追溯]`；时间靠会议节点 date 字段派生，不进谓词括号） | 0723会议 → 参会 → cnu-wu-xi |

会议人物必须复用 `entity-resolution.json` 的 resolved 结果；会议边带 `speech-recognition` 来源所派生的 `[SR]`，不得重复抽取或臆测参与者。

**会议与通用文档的概念导航**：会议、行政、教学和商业文档可保留 `讨论`/`涉及`/`汇报`/`规划` 等明确语义边，但新摄入不将其 object 同步到任何 Hub，不调用论文方向 embedding，也不写未归类队列。是否建 Hub 由独立的 Hub 维护任务根据查询效用和清晰 Scope 判断，不从词数自动涌现。

## 简历摄入

简历信息密度高且已是结构化文本，**不建 wiki 摘要页**（raw 直接充当 wiki）：
>   - **高质量提取**：从 docx 提取为同目录 `个人简历.md`（类比论文 `paper.md`），忠实结构化不摘要
>   - **Raw 文档包节点**：简历原件与同 stem Markdown companion 合并为一个 `raw` 类型节点；原件路径和 companion 路径都作为该节点 alias
>   - **Wiki–Raw 直连**：people page 作为 Wiki 节点，通过 `来源` 边指向简历 Raw 文档包；其他人物/机构/课程关系主要连接 people page。关系边 locator 可选
>   - **提取内容**：①教育经历→`指导`/`就读` 边 ②学术职务→`所属` 边 ③课程→`主讲` 边 ④人才培养→`指导` 边 ⑤学术专著+学术论文→按引文方式（citation-only 节点 + `发表于` + `作者` 边）⑥邀请报告+基金项目→信息放 people page 正文，仅在有明确关系时建概念边
>   - **版本控制**：简历更新时重摄入，diff 新旧边（git diff 可读）；不建版本快照文件
> 
## 核心导航判据

**文档关键发现入口。** 摄入时结合文档目的，识别用户再次查找材料时会使用的核心事项、关键决策或变更、主要对象，选择少量有 Raw 支持且具有复用价值的导航关系。Navigation 应保留这些事项的自然查询表达，语义槽通过本页到事项或实体的关系形成发现入口；重要性由文档主旨、决策与任务作用判断，不以词频或名词数量代替。事项与机构、方案与实施对象分别表达，相关不等于同义，不为召回便利互设别名。没有独立导航价值的细节留在 Content，不强制凑足主题数、创建 Hub 或让每个概念与页面直连。

Agent task 与 API prompt 共用本节原则，语义执行者负责选择，程序负责协议解析、页面归属、身份解析和事务写入。完整三列行的成对尖括号可作为协议包装解析；残留包装、未归属的页面指代必须在 IR/Graph 提交前返回定向问题，命题正文中的数学比较符保留。三元组以数学定界外的两个竖线分字段；成对 `$...$`、`\(...\)`、Unicode `⟨...⟩` 与 `|...⟩` 内竖线保留为内容。无明确定界的额外字段不猜测恢复，公式正确性仍由语义执行者负责。验收已选导航关系的正确归属与可到达性，不以写入边数替代质量判断。

命题标识与程序派生包含边中的短缩写，仅复用本页已确认概念所明确携带的缩写；全库唯一短 alias 不构成当前语境身份依据。既有完整名称的唯一精确匹配仍可提供稀疏导航，同一局部缩写对应多概念时不猜选，不新增语义模型或把未匹配片段变成新概念。Raw 与完整命题 title 保留原文。

**编译以查询可用性为目标。** 忠实于来源，按回答质量、证据可达性与编译、查找、核查、纠错总成本决定整理深度。可保留来源分歧、开放问题、多种解释和不妨碍使用的粗略表示；名称不同、局部重复或聚类边界不清本身不触发新修复流程。仅对可复现的遗漏、误导或额外查询负担做预期收益值得成本的定向改善。可注明“会上提出”“待验证”“存在分歧”并链接来源，不要求逐条新增分类、置信分数或审查。不得将猜想、待办或局部观察加强为确定结论；Raw 回溯用于纠错，不能替代来源忠实性。既有 schema、事务与安全写入约束不变。

graph 只提取核心导航，不存内容。判据是「回答定位问题还是内容问题」：
> - **导航关系**（进图）：回答谁/什么/在哪/属于什么/涉及什么——作者、期刊、单位、研究方向、keyword（方法/概念/局限/展望）
> - **事实内容**（留 wiki `## Content`）：回答怎么样/为什么/多少/什么逻辑——实验数值、方法技术细节、证明逻辑、对比数值、背景叙述
> - **关系进图、数值不进图**：对比关系有导航价值时只建导航边（如 `论文→对比方法→VMC`），数值留 wiki
> - 此判据是 graph「关键关联子集非全集」哲学（见 AGENTS.md 知识图谱层）在学术建边的落地

## 节点类型

ingest 确定派生节点时，按类型建节点，建边规则统一（不因类型改变「只建原子边」原则）：

| 节点类型 | type 值 | 是否有页 | 说明 |
|----------|---------|---------|------|
| 人物 | `people` | 有个人属性信息才建 page（page 即节点，不分两个）；否则为 `entity` + `entity_subtype: person` | 替代原 `author`。人≠作者角色，可为参会者/被提及者。有 people page 时 page 直接挂 people 节点；`citation-only` 不计入人物数量 |
| 会议纪要 | `conference-summary` | 有 page（page 即节点） | 会议 wiki 节点，参会人通过 `参会` 边连接 people 节点；无 people page 的参会人暂不入图（裸名保留在 wiki 参与者行，未来建 page 后补边） |
| Raw 文档包 | `raw` | 有节点（无页，是结构节点） | 原件与同 stem locator companion 共用一个节点，各文件路径作为 alias；对应 Wiki page 通过 `来源` 边直接指向它 |
| 课程 | `entity` | 无页 | 课程节点（如电动力学/数学物理方法），通过 `主讲` 边连接 people 节点 |
| 论文/专利 | `paper-summary` 等 | 有 page（page 即节点） | 摄入中心枢纽，所有因它产生的关系挂它 |
| 期刊/会议场所 | `entity` | 有节点，无独立正文 | 具体期刊（如 PRB）各为一个 entity 节点，靠 `发表于` 语义边逆遍历聚合 |
| 单位/机构 | `entity` | 有节点，无独立正文 | 具体单位（如首都师范大学）各为一个 entity 节点，靠 `就读`/`所属` 语义边逆遍历聚合 |
| 研究方向聚合 | `topic-hub` | 有 page | 稳定 path + 简短 title + 必填 `## Scope` 定义身份；普通节点以可重建 `聚类于` 边形成可重叠动态群落，论文方向关系仍用可 locate 定位句；create/split/merge 须由主 Agent 确认 |
| 命题(proposition) | `entity`（`entity_subtype: proposition`） | 无页 | 命题谓词（核心创新点/局限性/未来展望）的 object——论断性陈述，作为节点入图而非阻断修复。ID 用 `extract_descriptive_id`（把内嵌概念名替换为各自 keyword ID；图里已有 keyword 的裸缩写经 abbr_map 同样替换为 id，保留命题结构）；全名作 title+alias。通过「包含」边连它论述的概念 |
| 概念 | `entity`（历史存储子类仍为 `entity_subtype: keyword`） | 无页 | 明确关系（如研究基础/核心方法/对比方法）的名词性 object。节点 ID 是简短明确的词或短语；同名异义用稳定消歧 ID，不再另建「研究关键词」层 |
| 主题聚合 | `topic-hub` | 有 page | 通用导航层，用语义谓词边聚合派生页；研究方向是其子类（见上） |
| 时间线聚合 | `timeline-summary` | 有 page | 行政时间线等，用 hub↔page 边聚合 |
| 概念/方法 | `concept`/`entity` | concept 有页；无页时 entity | 知识节点，靠语义边连网络 |

> **venue / institution 聚合机制（2026-07-27 改）**：venue 和 institution 不再是 hub，统一为 entity 节点。成员关系靠语义边（`发表于`/`就读`/`所属`）逆遍历聚合。hub 的三原则（度数上限/分裂）不适用于 venue/institution——它们是有限集合，靠谓词区分角色，不需要 hub 机制。
> 
> **研究方向 Hub（`hub_subtype: research-direction`）**：详细契约以 `operations/HUB.md` 为准。根 Hub 可由 `arxiv-directions.yaml` 初始化，但页落位后 `## Scope` 是唯一语义真理源；seeds 和旧 `## 关键词` 不参与路由。
> **hub 分类独立原则**：期刊与单位是不同维度，各自独立 type，不混入同一 hub。一篇论文的 `发表于` 指向具体期刊节点（如 PRB），不是指向「期刊」这个总 hub。

> **entity_subtype 二分（2026-08-05 proposition 改革）**：`entity` 节点按 `entity_subtype` 分两类，判据是 trigger 词的有无（脚本只看形式，不调 LLM）：
> - `keyword`（存储兼容名，业务语义为「概念」）：指代一个可独立指代的实体/方法/概念/度量/数据集。ID = `extract_keyword_id`（取简短明确形式）。概念谓词（研究基础/核心方法/对比方法）的 object 归此类，但不同步进 Hub。
> - `proposition`（命题/论断性）：表达「关于某概念的一个论断」。ID = `extract_descriptive_id`，通过「包含」边连它论述的概念节点。
> - **判据三路（`_is_proposition_slot`）**：①命题谓词的 object 直接判 proposition（谓词本身是强信号，跳长度门槛）②结构性谓词（`包含`）的 subject 判 proposition（包含边 subject 按定义是命题）③其他回退 `is_descriptive_phrase`（trigger+长度门槛兜底，仅服务自由边）。这让 22 字短命题不被长度门槛误拦
> - **两类节点正交**：keyword 是图的端点（被引用），proposition 是 reification 节点（把"论文提出X"从边升级为节点，使论断可去重、可追溯）。proposition 可在没有唯一精确概念匹配时独立保留；这不是错误或 warning

## 描述性短语校验

**局部修补。** 同轮汇总可独立检查的问题，只修相关产物；非阻断项保留告警并继续，机械问题由程序处理。论文书目集中反馈与逐轮诊断见工程指南 §2.1c。

LLM 产出的 concept 端点须是**裸名带语义**（可独立指代的实体名/概念名）；命题谓词的 object 则保留完整 proposition。两者由谓词角色区分，不能由 backend prompt 临时改变。

**端点与关系检查（`graph_ingest.py add_knowledge_edges` + `ingest_paper.py step_validate_semantics`）**：
- 名称形态不是质量错误：实时摄入不再因名称长度、标点或含“基于/表示”等词产生 `descriptive_phrase`。writer 也不据此猜测 proposition；命题/决策/待办沿用明确的关系角色，同批已声明命题在其他关系中保持其身份，不因输入顺序降为概念。
- `bare_abbreviation`：含英文缩写（≥2 连续大写字母）但无括号释义 → **非阻断型**（2026-08-06 语义改革）。warning 语义从「含裸缩写字符串」改为「含无法 resolve 到 keyword 的缩写」：slot 校验期与融合期双层复查（公共判定 `bare_tokens_resolvable`，2026-08-20），缩写能 resolve 到图里已有 keyword 节点/alias → 移除 warning（已建立关联，slot 校验期即不产生，避免无谓 handoff）；resolve miss → 保留 warning，交后置 `resolve_abbreviations.py` 双层校验（图层 resolve + raw 层提取）。不再进 3.6b LLM 修复。 原文自动全称提取以 YAML sources 定位唯一受管文本 Raw，不按 slug 扫库；首字母比较忽略缩写连字符但保留原 token，仍要求全称匹配及重复出现，冲突全称弃权。后置类型化决策与候选提取共用完整 token 语法，支持带连字符及小写前缀的已提取缩写；提交仍须 fullmatch 且精确命中当前待办，非法标点、空格和重复决策拒绝。proposition 节点的 alias 不参与 resolve（非概念端点，`build_name_index` 与 `_ensure_entity_node` 双重排除），避免其 decompose 拆出的句内片段（如`MPS`）与概念 alias 冲突造成歧义误报（2026-08-13）。自由边检查 subject/object 的真实语义端点，跳过 canonical page path subject；结构性 `包含/相似` 与命题正文由各自上游角色审计，不重复生成待办。翻译对照全称词豁免（`is_bare_abbreviation`，2026-08-13）：obj 含中文且某 token 重复出现≥2次（如「XX模型XX model」）时，该 token 是中英对照的全称词（模型符号）非缩写，不报——避免把符号化模型名误判为裸缩写
- `citation_fragment`：MinerU 把参考文献条目误建为实体（如 `2019;1:538–550.-2019`）。`is_citation_fragment` 检测「年份;」+「:页码」格式，跳过建节点不连边（2026-08-02 新增）
- `duplicate_line`：完全相同的三角组行。`normalize_slots` 机械去重（首条保留）；`step_validate_semantics` 兜底检出残留重复并再次机械清理。该路径固定为零 LLM 调用。

**结构化范围**：图只记录有独立导航或检索价值且证据明确的关系；其余结论与细节完整保留在 Wiki/Raw，不逐句建节点、不为凑结构拆分术语。概念名称可长、可含标点或“基于”等修饰词；它们不能替代对原文证据与明确关系角色的判断。历史 `is_descriptive_phrase` 仅保留作旧指标/实验兼容，不用于新摄入告警、节点定型或质量验收；旧报告和存量图不自动改写。来源、引用、非法谓词、重复和身份歧义仍按各自规则检查。

**Paper semantic contract（`paper-semantic-v3`，pipeline v13）**：API 的独立 slots prompt 与 Agent 的 combined prompt 都由 `build_paper_semantic_contract()` 注入同一份规则；Agent task v4 另以结构化字段直接暴露同一作用域边界，不再仅给出无主语区分的全量已登记谓词。`研究基础/核心方法/对比方法` 指向可复用 concept；`核心创新点/局限性/未来展望` 指向完整 proposition；概念间关系两端均为独立 concept，且关系链至少有一个端点经论文级概念谓词锚定。`主要研究/涉及/应用于/探索/属于/研究关键词` 等由 Graph 编译退役的论文级方向或标签谓词在语义校验期阻断，避免 Worker 产出通过校验后又被静默丢弃。`概念说明` 以每行第一个 `|` 分隔概念名与说明，说明正文中的 LaTeX 数学竖线保持原样。旧式“叙述节点 + 两条拆分边 + 一条自由边”不再由 prompt 生成；proposition 到既有概念的稀疏包含边继续由程序确定性编译。

**漏标题的有限格式恢复（shared，2026-11-06）**：标准输出仍包含独立成行的 `三元组:`、`概念说明:`。若仅有一个显式三元组区，其中完整三列关系之后连续出现双字段说明，且说明名称逐字、无重复地覆盖此前由“本论文”的概念谓词声明的全部概念，解析器可在内存恢复概念说明分区。每条描述须超过12个非空白字符并包含句内标点，以排除短关系词；这只是保守格式判据，不认证语义。存在额外/缺失概念、占位值、交错关系、多竖线、重复分区或已有概念说明标题时，不执行此恢复，继续原校验。缺标题且含数学竖线的说明无法可靠分字段，须显式补标题；有标题时仍按第一个竖线分割并保留数学正文。恢复不改暂存原文、不生成关系或调用模型；`semantic_slot_diagnostics.format_repairs` 记录规则、原行号、数量和 `source_modified=false`，后续解析、IR、预检与提交共享同一结果，仍检查证据及内容合法性。Agent/API 路径使用同一实现。

**局部修补 Worker（`semantic-patch-v1`，2026-09-02）**：`bare_abbreviation`/`descriptive_phrase` 非阻断，不调用 LLM；`duplicate_line` 由程序删除重复行并保留首条。只有仍存在其他非机械阻断 warning 时，程序才把整批问题编号为稳定 issue catalog，调用一次 `ingest_semantic_fill`（`retries=0`）。Worker 只能逐个 issue ID 返回最多 4 条完整三元组或 abstain，不能输出完整 Wiki/语义槽、source locator、路径、作者或 venue。程序按 `field` 局部应用并全量复验；同一协议版本、语义文本和 issue catalog 计算 `input_hash`，schema 合格的决策缓存到 `temp/inbox-state/<txn>-semantic-patch-decision.json`，resume 不重复调用。失败直接转 agent 修事务草稿，不走第二模型链。

**Bounded SemanticRecoveryAgent**：仅当确定性清理和上述单次 Worker 后仍有可定位的阻断语义问题时启动。它只读取事务内 staged semantic/Wiki/source 摘要，最多 3 turns、2 次工具调用，重复 `tool+arguments` 立即停止；只返回 `semantic-patch-v1` Proposal，不拥有 Raw/Wiki/Graph/commit 写权限。程序把 Proposal 应用于 staged semantic 后执行完整 validator，失败即恢复原文并进入 decision escalation。API timeout、429、403、schema/空输出和代码异常由程序分类处理，不进入 Agent reasoning retry。

**ghost hub 兜底**：hub 合并删 `.md` 后若 graph.db 节点残留（ghost hub），`cleanup_ghost_hubs` 在每次 `graph_ingest ingest` 前自动清扫（删节点 + 关联边）。独立入口 `graph_ingest.py cleanup-ghosts` 可手动全库清扫。

## 文档子图与主图融合

每次摄入先在内存建立一个 `GraphDelta`，再与主图融合。`GraphDelta` 不是新数据库、事实层或审计档案，进程结束即消失；Raw、Wiki、`graph.db` 仍是唯一三层结构。

**第一步：建立文档子图。** 程序收集 Wiki anchor、同词干 Raw 文档包、`Wiki → 来源 → Raw` 骨架，以及机械边、LLM 提供的少量短三元组和 keyword 局部说明。Worker 只写基于当前文档的一句说明；程序从已校验 Wiki section 脚注机械绑定最贴近的 Raw locator，无 locator 的说明不进入 GraphDelta。完全重复边机械去重。只有不能安全写入的结构问题属于硬错误：缺 Wiki anchor、空端点/空谓词、自环、或已有本地 Raw source 却无法形成 Raw 文档包。弱 LLM 不负责遍历主图、选择 merge 目标、生成 locator、计算图指标或生成检查报告。

**第二步：连接并融合主图。** 程序先按精确 path 和唯一 title/alias/suffix 生成 attach plan；普通概念 surface mention 只解析到 entity，纯引用标题保留 page/entity 双类型，纯人物角色允许 people/page/entity。人物端点由共享 Knowledge IR 的关系角色判定，与 writer 使用同一映射，不把“汇报”的议题端点当作人物。类型过滤同样适用于唯一名称快路径，先排除不兼容类型再判断唯一性；只有程序明确标记的 canonical endpoint 可以按 ID 直接复用。完整双语名再分解为中文、英文、缩写：中文/英文完整名称精确命中的 node ID 并集唯一时复用，完整名称冲突直接 ambiguous；缩写只在完整名称均未命中时兜底。其余轻微名称变体只有在存在代码化名称信号，并同时通过 label embedding、当前局部说明与既有 `title+description` 的 semantic embedding、唯一 top 候选和分差门时才复用。精确名称出现多候选且无法消歧时 `abstain_ambiguous`，跳过该边且不创建同名碰撞节点；没有精确名称碰撞、只是 semantic gate 未过时用 `keep_local_ambiguous` 保留本地 keyword、原始边和 gloss。融合前在内存 overlay 上运行小型 query probes：Wiki anchor 能否定位、Raw 能否一跳到达、边界节点能否在两跳内回到 Wiki、名称候选负担多大。探针用于观察查询效果，未满分不阻断摄入。

**名称占用保护。** 普通知识或非 scoped 命题计划本地新建时，原文 ID 若已被非 entity 占用，attach plan 记录 `abstain_incompatible_type` 并跳过涉及它的整条关系，不改写旧节点类型。writer 编译出的 keyword/proposition 简短 ID 若被非 entity 占用，则回退到经计划检查的原文名称。检查由共享确定性内核执行，不新增模型调用；Raw/Wiki 中的原始内容仍保留，跳过的图关系可从 attach plan 回查。

**节点身份模型。** `nodes.path` 是稳定 canonical node ID；`title` 是首选显示名；`aliases(alias,node_path)` 是多对多确定性名称入口，同一 alias 可指向多个节点并在查询上下文中消歧；`node_glosses` 保存每个来源页的一句话局部说明及其 Raw locator；`nodes.description` 是由合格 gloss 初始化、用于区分近名异义和 semantic embedding 的主导航说明，不是独立事实证据。后续摄入追加局部 gloss，不盲目覆盖已有非空主描述。title/description 改进不自动改 path，merge 后旧 path 可作为 alias 指向保留节点。

**同名异义边界。** 程序已经持有的 node ID 与 Raw/LLM 抽取的 surface mention 必须显式区分：只有端点带 `subject_is_canonical` / `object_is_canonical` 时才按 path 直接复用；普通 mention 即使字符串恰等于既有 `nodes.path`，仍须同时检查同名 title/alias 候选并结合上下文与 description 消歧。同名异义节点使用 `名称（简短义项）` 作为不同 path、共享基础名称 alias，且 description 必填；上下文不足时软 abstain 并跳过该歧义边，不猜测、不创建同名碰撞节点、不报摄入 ERROR/WARN。

实际写入在 SQLite `SAVEPOINT` 中完成；写入器异常，或融合后缺 Wiki anchor、Raw 节点、`Wiki → 来源 → Raw` 骨架时，整段融合回滚。`graph_delta.validation_receipt` 使用 `graph-delta-v1` / `graph-delta-validator-v1`，内容寻址绑定 delta 与 attach plan，并记录前置检查、后置条件和 SAVEPOINT 状态。`savepoint=released` 只证明局部融合已经验证并释放保存点；`outer_commit_required=true` 表示调用方仍须完成外层 SQLite commit，不能把该回执解释为数据库已经持久提交。报告中的 `graph_delta` 只描述本次事务的 attach plan、query probes 和融合结果，不是答案证据。

子图和主图质量只看代码/LLM 执行 query 是否稳定：anchor 命中、Raw 到达成本、边界路径成功率、同名候选负担，以及弱 LLM 的歧义/放弃率。不得用图密度、平均度、全连通、聚类系数或 locator 覆盖率作为摄入质量门。

## 稀疏命题与节点编译（2026-08-25）

命题谓词（核心创新点/局限性/未来展望）的 object 是论断性陈述，改革后作为 **proposition 节点**入图，不再阻断。这里描述的是进入 `GraphDelta` 前的语义编译，以及 attach plan 确定后的节点写入细节：

**不确定结论**：来源明确的猜想、预期与条件性结论可以保留，正文及完整 proposition 必须保留作者归属、论断强度、否定和适用条件。谓词继续表达贡献/限制/展望等关系角色，不扩增“或许基于”“大概应用于”等谓词；中心猜想仍可属于核心创新点，不一律转为未来展望。例如 `本论文 | 未来展望 | 作者预期该方法可能适用于其他架构，本文尚未验证`，须有对应来源支持。“应该”须区分规范要求与理论预期，“大概”须区分数值近似与推测，不能机械映射为概率等级。摄入模型自身的犹疑或原文不支持的关系应留待核实或省略，不得靠加“可能”补救错误关系、漏失条件或凭空猜测。edge confidence 描述关系来源性质，不是命题真值概率；直接转述原文猜想也可以是“可追溯”。

**相似命题保留**：`_align_propositions` 的 cosine ≥ 0.9 仅为异文命题生成“推断”的导航关联，任何高分都不得用已有命题替换本次命题全文；完全相同文本不建自环，仍走 `GraphDelta` 精确复用。这样保留语气、条件、否定和数量上的差异。writer 在同批关系中保留命题端点类型；同一命题再作为关联端点时，不得降为 keyword 或进入 concept_map，关系顺序不改变其身份。该规则不自动恢复历史误合并，也不证明模型生成的命题已忠于来源。

**语义槽覆盖恢复（v9）**：先统一 SLOTS 外层与 `三元组:` section 契约；正文仅含完整裸三元组时，程序确定性移除协议尾标记、补入 `三元组:` 后再校验，不调用 Worker。覆盖率只统计该 section 中可解析的 Worker 关系，不计 Wiki frontmatter 确定性生成的作者、期刊等边；混合格式、缺 section 或不可解析行须返回结构化诊断，不得静默计为零。格式与结构校验通过后仍少于 4 条时最多定向重抽一次 semantic slots，重抽 prompt 同时给出准确计数和上一版槽内容，不回到 Wiki 生成阶段，且两次结果只保留三元组更多的一版。第二次仍少于 4 条时允许提交，但必须记录 `graph_semantic_coverage_sparse` 并把 `quality_status` 降为 degraded。

**子图构建（`step_extract_propositions`，纯数据变换，零 DB/零 LLM）**：3.6b 校验通过后、落位前，收集所有命题谓词的 object（经 `_split_on_comma` 拆分），只登记命题数量和 `execution_mode: deterministic`。不改写 semantic，不拆原子三元组，不产生谓词候选，也不因没有概念链接标记 degraded；真实调用数仍只从 ExecutionEvent 统计。

**稀疏包含边**：完整命题始终保留。`add_knowledge_edges` 只把 proposition 链到两类已存在或已确认概念：①本页 `研究基础/核心方法/对比方法` 等概念槽，并复用 `decompose_name_to_aliases` 的中文、英文、缩写；②主图中唯一精确 title/alias 命中的 keyword/concept。ASCII 匹配使用词边界。同一 surface 多目标、无匹配或 embedding 不可用都静默跳过；代码绝不从命题片段新建 concept 节点。

**节点编译（`add_knowledge_edges`）**：遵守 `GraphDelta` 已生成的 attach plan，两遍扫描——第一遍建 `concept_map`（概念全名→keyword_id，供 proposition path 替换内嵌概念）；第二遍复用确定目标或建本地节点：
- trigger 路径 → proposition 节点：path = `extract_descriptive_id`（替换内嵌已有概念为 ID；`abbr_map` 把图里已有 keyword 的纯缩写 alias→node_path 一并替换，使命题 path 引用规范 keyword 节点），全名作 title+alias，`subtype='proposition'`
- 否则 → keyword 节点：path = `extract_keyword_id`（取最短形式），`subtype='keyword'`
- **传递包含**（第二层，代码匹配）：建节点循环后扫描每个新建 keyword 全名是否含 `concept_map` 里其他概念全名（非自身），命中建 `concept | 包含 | subconcept`。确定性、零 LLM 成本，递归有界（长度单调下降）
- **命题包含**：按上一段的稀疏候选建立 `proposition | 包含 | concept`，结构边标为 `推断` 并记录页面 lineage；重复摄入幂等
- **proposition 不被概念 resolve 命中**：归一化匹配会因 abbr 相同误匹配（概念 `矩阵乘积态...(MPS)` abbr=MPS 误命中命题 title 含 (MPS)），故 resolve 命中后查 subtype，proposition 目标 discard 继续建 keyword
- **确定性元数据 subtype**：GraphDelta 锁定的 person/venue/institution endpoint 在新建或复用时必须写入对应 `entity_subtype`；不得让期刊、会议或人物节点以空/keyword subtype 进入普通 Hub membership。

**命题级去重**：描述性 ID 天然让"不同论文提出同一命题"合并到同一节点（两篇都证 ANTN 超越 MPS → 同一 `证明ANTN超越MPS`），措辞不同的命题保持分离。这是把"知识涌现"从概念层（一维）扩展到论断层（二维）。

**Claim Promotion Policy**：单篇摄入产生的 proposition 默认是 source-local 导航论断，不因长度、embedding 分数或单次 query 自动晋升。只有被至少两个来源页复用，或后续由 Agent 确认为比较轴、冲突对象、Hub 核心结构时，才进入 promotion 候选。现阶段保留 source-local proposition 以兼容精确查询，不批量删除历史节点；`graph_metrics.py consolidation` 只读报告生命周期候选。

## graph.db 边格式（v4，2026-07-25 主数据化）

> **架构切换**：边只在 graph.db（不再写 md `## Core Triples` 段）。md 存节点属性，graph.db 存边。LLM/语义 sub-agent 只产类型化语义提案；`knowledge_ir.py` 统一编译并校验 IR，`graph_ingest.py` 生成 hash-bound plan 后作为唯一核心 writer 入库。论文版本、补充材料和翻译等 Raw 结构边也走同一 IR/plan/外层 SQLite commit，不再由类型管线旁路直写。图是人读用 `graph_dump.py`，查询用 `query_graph.py`。

> **edge confidence**：每条边带 `[可追溯]/[推断]/[存疑]`（关系性质，默认 `[可追溯]`，推断显式标）。与页面级 `confidence`（来源可靠性）正交。`[SR]` 标记由 `source_type=speech-recognition` 派生。详见 `academic/SCHEMA.md`「关系级元数据」。
>
> **边与来源**：`edges` 只保留一条 `(subject, predicate, object)` 语义边。`edges.source` 是可选 locator，可指向 Wiki section 或 Raw 片段，也可为空；事实引用保存在 Wiki section 的 Raw 脚注中。`edge_evidence` 仅保留作历史数据兼容，不是新写入路径、必填字段或审计对象。
>
> **节点 lineage**：页面实际使用的 entity 写入 `node_origins`；只有当前摄入新建的 entity 才进入 `managed_nodes`。`node_glosses` 另存逐来源 description + Raw locator；主 gloss 用于初始化 `nodes.description`。re-ingest 精确撤销本页 gloss，必要时从剩余来源提升替代主 gloss。节点 UPSERT 必须使用 `ON CONFLICT DO UPDATE`，不得用 `INSERT OR REPLACE` 触发外键级联清空 lineage。

```json
// LLM 产临时片段示例（ingest 时产，不入 md）
[
  {"subject": "张明远", "predicate": "指导(硕士,2022-2025)", "object": "王晓晨",
   "confidence": "可追溯", "source": "cross-domain/raw/facts/user-assertions.md#fact-luying-edu", "is_sr": false},
  {"subject": "苏刚", "predicate": "作者", "object": "MixT 专利",
   "confidence": "可追溯", "source": "academic/raw/works/patents/2026-mixt-patent.pdf", "is_sr": false}
]
```

入库后 `graph_dump.py` 输出可读：
```
  张明远 --指导(硕士,2022-2025)--> 王晓晨 [可追溯]  src: facts#fact-luying-edu
  苏刚 --作者--> MixT 专利 [可追溯]  src: patents/2026-mixt-patent.pdf
```

## 引文节点(citation-only)

论文数量庞大,未摄入论文也建节点(信息极简),让引用网络不因被引端未摄入而断链:

- **citation-only entity 节点**:无 wiki 页,无 raw,仅引文列表信息(标题/作者/期刊/年份)
- **命名**:`<first-author>-<year>`(如 `Vidal-2007`),与 references 命名一致
- **标题**:有标题的存 nodes.title(PRL 短式源无标题的留空占位)。`backfill-titles` 可从 source 回溯重提取
- **放 entity venue 节点**:靠 `发表于` 边连 venue(如 PRB/PRL),与已摄入论文连法一致
- **引用边**:已摄入论文 → `引用` → citation-only 节点,引用网络完整
- **提取**:`.scripts/extract_citations.py` 机械提取(venue 锚点+姓氏边界,覆盖常见格式);复杂格式走 prefill(LLM 补)。未命中按四类分类记日志

## auto-merge:引文节点自动吸收

摄入一篇论文(已建 page 节点)时,若该论文此前作为 citation-only entity 节点存在(被其他论文引用过),自动吸收:

- `graph_ingest.py ingest` 在 `upsert_page_node` 后自动检测:entity 节点的 path/title 是否匹配本页 title/alias/paper-id
- 匹配则 `merge_nodes`:迁移引用边(指向新 page 节点)+ 加 alias + 去重 + 删引文节点
- **用户无感**:摄入了引文,引文节点自动被吸收,引用网络不断
- 检测维度:page title / registered aliases / paper-id(路径最后一段)


## 通用来源标记

- **source_type 必填**：所有新建页面必须按来源类型填写 `source_type`（取值见各子项目 SCHEMA.md），`confidence` 按来源类型取默认值，不再凭 LLM 主观判断
- **[SR] 标记不可丢**：来自 `speech-recognition` 来源的三元组，`[SR]` 标记在更新模式下也必须保留，不可移除
- **[SR] 与 edge confidence 共存**:格式 `主体 → 谓词 → 客体 [可追溯] [SR] {authority; temporal}（来源：raw 路径#段落）`。edge confidence 在前(关系性质),[SR] 在后(来源类型),来源指针精确到段落。两者正交不互斥

## 会议来源与 SR 约束

- **昵称反查**：people 页的 `nickname` 字段用于从纪要中的昵称/英文 ID 反查人物，创建/更新 people 页时务必检查并填写
- **关系链完整**：摄入涉及多人互动的纪要时，提取师生/合作者关系，保持知识图谱的人物关系链完整
- **人名校验**：纪要中首次出现的人名先与 `wiki/authors/` 权威实体表核对——避免重复建档或身份误判。详细同音字/变体校验见 `LINT.md` 的 SR 交叉验证检查项

## 表格型清单与台账

以重复记录和共同字段为主体的清单、台账适用以下原则；按内容判断，不仅凭文件扩展名。其他材料沿用原有规则。

- **Raw 保真**：保留原件；需要忠实 Markdown 作为可读事实层时，与原件经受管事务共同归档，保留记录定位和原始差异，不静默补全、纠错或去重。已有稳定原生 locator 的文本无需另建 Markdown。
- **Wiki 帮助理解**：根据资料用途组织汇总、字段说明、统计口径和重要异常；统计使用工具计算，结论可追溯到 Raw，未确认的口径明确说明。上下文不全或无法核验计算时，说明限制，不把局部样本当全表统计。
- **Graph 帮助发现与到达**：围绕用户可能的查询，借助 Wiki 建立有证据支持的导航入口，再由 Wiki 引向 Raw；不默认将每条记录、每个字段都图化。
- 根据材料和检索需要决定页面粒度、汇总内容与导航关系，遵守现有 schema 和摄入事务。

## 演示文稿（PPTX）

- 原生 PPTX 按 presentation.xml 页序提取文本、列表、表格、对象位置与独立演讲者备注，隐藏页保留；`## 幻灯片 N` 和物理行号支持精确回溯。原生提取不支持的信息显式标记，不猜数据。
- 原件是最终核对依据；同名 Markdown 为忠实可读 companion。原件、companion、source.json 同一受管事务归档并复验哈希；页图/PDF 只在 temp 缓存，回执不作独立事实源。
- 原生提取后由当前语义 backend 按每页主要信息判别。Agent 接收纯文字 `pptx_intake` 任务；API backend 用一次文本规划调用生成同一 `pptx-intake-plan-v1`。计划逐页记录 `native|visual`、具体理由、主题与查阅用途；图片面积、字数和对象数量只作线索，不作为自动语义判据。
- 只有主要信息由图片或无法原生读取的复杂图形承载，且原生内容不足以理解主题时，才对该页调用独立 `pptx_visual` API。装饰、背景、校徽、次要或重复配图不触发；整页扫描虽形似背景仍可选为主要信息。原生文字已表达主要内容的页面标记 `visual_status: not_required`，不冒称视觉已核验；全为 native 的文稿无需渲染或视觉API配置。
- 视觉识读以导航为目标，简述主要图像的主题、图意、关键关系、查阅用途；不逐字转录全部文字或抄录所有数字。精确数据需要时回原页核对，不猜补。图片补充明确标记“API视觉识读、非完整转录”，备注与投影文字分开；主要主题或关键关系无法理解才列关键未决项并阻断，其他限制进入 companion、sidecar 和告警。
- `--allow-remote-ppt` 只授权选定来源中计划标为 visual 的页面上传与显式失败重试；Agent/API 语义 backend 保持原模式。既有图片OCR授权不自动扩展到PPT。选中页无许可、配置缺失或失败返回纯文字 `pptx_api_action`，不打开宿主图像、不回落DSH、不上传native页。
- 新 `pptx-selective-review-v1` / `pptx-source-v3` 保存实际规划后端、源绑定计划、每页判别与真实视觉回执；程序复验原件/原生文字/结构、计划及选中页图像哈希。仅visual页要求API回执；`fail/not_checked`不能冒充完成。旧全页API或宿主回执仅保留历史兼容，不改标API或人工批准。已完成且依赖一致的识读复用缓存。
- 静态渲染复用 visual_qa 与本地 LibreOffice；页数与原始页序不一致阻断，不能将错位图像绑定。动画、视频、任意嵌入对象重建不在保真承诺内。API 看图用于摄入保真，不是自动执行用户最终的 PPT形式检查、证据核查或引用脱敏。
- 学术报告采用 academic-reference / ordinary。Wiki 保存报告题目、报告人/单位、主会议、报告日期/地点、主题摘要、主要内容与页码导航。未明确字段留空；报告日期、会议起止日期和源文件日期分开；附带活动宣传不能替代主会议。报告内容以“该报告展示/提出”表述，不自动认证科学结论。
- PPTX 的源文件日期仅从原文件名或 inbox 来源目录中的明确日期提取；没有则保持未知。封面报告日期、文献发布日期及附带活动日期只作正文事实，不填入程序的来源日期字段。
- Wiki突出报告/方案主题、主要内容、版本和原页入口；图只保留必要的主题与已有实体导航，不为每页建节点。日常查询先用 companion 和 Wiki，到原PPT页核对；需要精确信息时再按范围取证。
- 摄入同时主动比较既有PPT library，按具体复用任务筛选0至5个有新增价值的代表页，不凑数、不收整套近似版式。页面选择、用途、新增价值和 direct/adaptable profile 随同一计划完成，不额外调用视觉API评判版式。direct保留可直接复用的内容，adaptable按明确文字/图片槽位生成可填充模板；原件及其他固定对象保持完整，不把截图宣称为可编辑模板。
- 模板是独立派生产物：来源与Wiki/Graph完成校验后，通过 `slide_library` 的原生页提取、`slide_reuse`分类候选和原子收藏发布；按来源/页码/profile及精确复用结构查重，近似版式由语义执行者择优。保存来源页码、用途、限制、槽位与容量；收藏失败只记质量警告，不回滚有效来源。合法候选保留在 `temp/pptx-library/<txn>/`，可由模板库入口继续处理。详见 PRESENTATION和SLIDE_LIBRARY。

## 通用 raw 路径约束

- raw 是事实层：摄入只从已归档 raw 读取，`sources` 必须记录相对 raw 路径；不得把 inbox 或派生文件写入正式 `sources`。
- 不修改 raw；解析、纠错和 wiki/图写入均为派生产物。外部引用的 raw 不得随意移动或改名。
- **Raw Locator 契约（2026-08-25）**：原始 raw 能稳定局部读取时直接使用原件，不创建副本。Markdown/TXT/YAML/JSON/CSV 支持标题或行范围 locator；有文本层 PDF 支持页码 locator。读取工具只把命中片段交给 LLM。
- **Excel 列定位**：忠实 Markdown 的 `R行号: JSON数组` 支持 `#table:<工作表名>:<列字母列表>:R<起行>-R<止行>`，例如 `#table:savedrecs:AI,AV:R2-R154`；工作表名含冒号等特殊字符时使用百分号编码。`wg.py read-raw` 返回指定原始列名和各行原值，不执行统计、不改写 Raw；整列仍超限时缩小行范围，不放宽片段上限。
- **论文 PDF 例外（硬约束）**：学术论文 PDF 无论是否有文本层，都必须经专用完整文档解析生成高质量 `paper.md`；默认 MinerU，只有启用且授权的 PaddleOCR 官网 PaddleOCR-VL-1.6 `doc_parsing` API 可作备用。论文 locator、wiki `sources` 与事实读取统一指向 `paper.md`。PDF 原件同时保留在 raw，只作为原始凭据，不替代论文 Markdown 读取层。
- **Companion 标准读取接口**：PDF、DOCX/DOC、PPTX、XLS/XLSX、文字图片等 Agent 不便直接读取的受支持二进制文档，摄入时都把忠实提取文本保存为 `<原文件 stem>.md`，与原件及 `<原文件名>.source.json` 一起原子落到同一 Raw 目录。原件是事实源与最终核对依据；companion 是 Query 默认读取的可重建投影，不是摘要、Wiki 或第二份来源。sidecar 的 `raw-companion-v1` 必须绑定原件/companion 名称与 SHA-256，并记录生成器、版本、生成时间、locator scheme、投影方法与限制。
- **Wiki Page Locator 契约**：新摄入的论文和通用文档页按自然主题分节；heading slug 是可重建导航地址，不用 Wiki 行号。事实段落/列表项先使用程序提供的完整 `RAW#Lx` handle，再由共享编译器单遍精确转换为 `[^rN]`，页末 `## Sources` 定义为 `[^rN]: raw/path#Lx-Ly`；不得按升序逐个替换行号，避免 `L13` 吞掉 `L136` 前缀。API 长文档必须在裁剪前为完整 `doc.md` 绑定原始行号，缩减时按完整行保留 handle，不得对裁剪结果重新编号。机械校验闭环包括：heading slug 页内唯一、引用脚注均有定义、Raw locator 可精确读取且非空、正文无残留 handle、无残缺脚注片段；不新增 claim card、覆盖率评分或全库迁移告警。
- `temp/inbox-extract/.../doc.md` 只是事务暂存输入；二进制来源的 manifest 必须同时提交原件、同 stem Markdown 和来源 sidecar，不能只留下临时文件。提交前重新验证三者绑定；任一哈希变化即阻断。
- 具体目录、命名和预处理工具只读本子项目 SCHEMA 与按域派发的补充规则。

## private 领域（物理隔离，v1，2026-08-04）

私人知识库（健康/玄学）物理隔离于主库，规则：

- **独立 graph.db**：`private/graph.db` 是 private 边唯一源；主库 `cross-domain/graph.db` 不含 private 边。
- **不进聚合**：private 不在 `graph_lib.SUBPROJECTS`（主聚合清单），`SYNC` 不扫描 private，`_sync-state.md` 不记录。
- **双向隔离**：
  - private 的 ingest/query 仅操作 `private/graph.db`：`graph_ingest.py ingest --page private/wiki/... --db private/graph.db`（不传 `--db` 时按 page 路径自动选 private 库）；`query_graph.py search <term> --db private/graph.db`。
  - 主库的 ingest/query 默认连 `cross-domain/graph.db`，不读 private。
- **路由**：`route.py --task ingest --subproject private --content other ...` 派发 `private/SCHEMA.md`（论文 PDF 仍走 `ingest_paper.py`，但 private 不含论文类型）。
- **raw 路径**：sources 写完整路径 `private/raw/{health,metaphysics}/<file>`（与主库「完整域前缀路径」一致）。
- **校验**：`ingest_check.py` 按 `private/` 前缀选 private 库做图一致性校验；private 页 type 用 `private/SCHEMA.md` 枚举（`health-record`/`health-knowledge`/`metaphysics-profile`/`metaphysics-knowledge` 等）。
- **resolve 不跨库**：裸名解析仅在 `private/graph.db` 内匹配，主库实体不会污染 private resolve，反之亦然。
- **共享内核硬边界（2026-09-14）**：显式 `--db` 不能覆盖 private/public 隔离；页面与 Raw 来源的域、物理路径必须一致。暂存 Wiki、Raw override、semantic/IR/triples 输入和 IR/Graph plan 输出也必须留在 private，禁止借用共享 `temp/`；路径穿越或符号链接跨域直接拒绝。
- **衍生状态隔离**：`graph_ingest` 的图作用域及 `node_semantics`/`hub_semantics` 的连接作用域决定 embedding 缓存；private 使用所选 private 图同目录下的 `embeddings.db`，缩写消解只处理该目录的 `abbreviation-todo.jsonl`。不得回落到公共缓存或公共队列。
- **历史缓存不是安全起点**：若旧公共缓存已包含 private 文本，先用 `private_maintenance.py --quarantine-public-cache` 的 hash-gated 维护流程完整备份至 private 并清空公共衍生缓存；不要只改未来路由而保留历史泄漏项。两个域后续分别重建。
- **不是物理论文模板**：private 按自身页面类型与内容组织，不套 arXiv 物理方向、`research-direction` 或 catch-all 研究 Hub。旧 research Hub 创建器仅允许 academic；当前自动 membership refresh 只对 academic 启用，private 的领域 Hub 仍需按本域契约显式建设。
- **不发布**：private 的 Raw、Wiki、图、缓存、暂存、备份与日志均不进入 clean/GitHub；发布入口对 private 路径执行独立于 manifest 的硬拒绝。不要把 private 暂存物复制到已允许发布的工程资产中。

### private 新增口述、PDF 与图片（Agent 本地事务）

`.scripts/private_ingest.py` 提供 private 新建入口，不借用公共 inbox 或 `ingest_document.py` 的公共域事务。
先将用户原话保存为 `private/outputs/` 内的 Markdown 输入；PDF 或图片原件也暂存于该域。
带可读文本层的 PDF 使用 `--document`，prepare 在 private workspace 生成分页文字供宿主编码，并将原件与同 stem Markdown companion 作为一个哈希绑定 Raw 包提交。原件仍是 `official-doc` 事实源，companion 只是忠实读取投影，不是摘要或第二份来源；Wiki 事实脚注继续引用最终 PDF 的 `#page-N` locator，查询时由 locator 层优先映射到 companion 的对应分页。没有可用文本层的扫描 PDF 必须先进入受审核的本地 OCR 流程，不得静默按空文本摄入。
图片由宿主 Agent 显式转写与复核，使用 `image_ocr.make_receipt/validate_receipt` 的共享协议，回执保存在 private。
不得通过独立 OCR CLI 的共享 `temp/` 默认输出泄漏 private 内容。

```bash
python3 .scripts/private_ingest.py prepare \
  --page private/wiki/health/example --title 示例记录 --page-type health-record \
  --date YYYY-MM-DD --assertion private/outputs/input.md \
  --image private/outputs/image.jpg --ocr private/outputs/image-ocr.json
python3 .scripts/private_ingest.py prepare \
  --page private/wiki/health/example-pdf --title PDF记录 --page-type health-record \
  --date YYYY-MM-DD --document private/outputs/example.pdf
python3 .scripts/private_ingest.py commit --txn <transaction-id>
```

纯口述省略 `--image/--ocr`；PDF 与 `--assertion` 是独立来源模式。prepare 生成哈希绑定来源包、Wiki 骨架、语义槽和 `agent-task-v1`；
宿主只完成候选 Wiki 与语义槽。commit 持有 private 图写锁，独占创建 Raw，运行共享结构、locator 和图校验，
一起提交原话，或二进制原件、同名 companion、必要的 source sidecar，以及 Wiki、图和 private 日志；普通异常补偿回滚，既有 Raw 不覆盖。
图片非关键未决项保留限制，关键未决项阻断。事务使用本地 embedding 禁用上下文，不调用外部 OCR、embedding 或语义 API。
所有产物及图锁保留在 private；公共图/缓存/队列哈希必须不变。成功重复提交返回既有回执；历史已完成的 PDF 事务缺少 companion 或绑定 sidecar 时，重复 commit 仅在归档 PDF 哈希与原事务分页提取逐字一致后幂等补齐，并更新 private 回执和日志，不重写 Wiki 或图；
若进程强制终止留下 `committing`，须先检查 private 状态和备份，入口不自动覆盖或猜测恢复。
此入口仅支持新建；已有 Wiki 的重摄入继续使用 `private_reingest.py`。

纯文本来源可在 prepare 时显式传 `--source-type web|official-doc|user-assertion`；省略时保留 `user-assertion` 默认值，图片包固定为 `ocr`，不接受此覆盖。网页或古籍转录先在 private 暂存保真文本并保留来源 URL、读取时间及可用版本号，不把查询报告或摘要充作原文。来源类型在 prepare 时绑定，候选 Wiki 不得改写；后续校验与提交保持同一私有事务边界。


## 学术 raw 目录路径(own/others 分离)

摄入论文前,先判断归属:

- **自己论文/专著/专利/软著** → `academic/raw/works/<type>/`(papers/books/patents/software/editorials/proceedings)
- **他人参考论文** → `academic/raw/references/`
- **学术非论文文档** → 参考文档 `academic/raw/reference-documents/`；自有专题导言 `academic/raw/works/editorials/`；会议事务记录 `academic/raw/conferences/`

两者分离管理。PDF 与 md 同名同位存放(命名规则与完整目录结构见 `academic/SCHEMA.md`)。frontmatter 的 `sources` 字段必须记录完整相对路径,如:
- `raw/works/papers/2024-luying-entanglement-prl.md`
- `raw/references/pink-2025-episodic-memory.md`

**PDF 提取**:调用**内置** `.scripts/extractor.py`。MinerU 为默认引擎，客户端按错误类型分阶段重试，terminal 的认证/配额/输入错误不重试；中断后用绑定输入与请求哈希的 checkpoint 复用原 batch，不重复提交。已接收任务若无错误码且明确提示稍后重试，仅创建一个替代 batch 并在 checkpoint 保留旧 batch 历史；替代任务仍失败即终止，旧版同类 `remote_failed` checkpoint 可按此规则恢复。启用 `extraction.paddleocr.enabled` 后自动链仅为 MinerU → 已授权的 PaddleOCR 官网 API → 显式失败，不继续 BLSC/docling/pymupdf。公开学术论文受管摄入给本次提取传递 `--allow-paddleocr`，单独运行 extractor 须显式给此标记；它不授权保密材料或 private，不接受批量授权。提取产物是完整文档包：`paper.md`、Markdown 实际引用的 `images/`、allowlist sidecar 与 `parse_meta.yaml`；未引用图片不归档。PaddleOCR 不伪造 MinerU sidecar 或引擎标记。inbox 流程用 `inbox-artifact-manifest-v2` 记录嵌套 POSIX 路径、role、bytes、SHA-256，`inbox_finalize.py` 在 source/staging/receipt 三处复验后原子落位。两种解析的暂存 checkpoint 均可恢复；已完成且输入哈希一致的文档包不会因后续书目/Wiki/Graph 失败而重新 OCR。`--external-pdf` 用于 inbox 摄入的临时区提取；仅 synology:// 远程源等特殊场景另议。

> **分工边界**:`.scripts/extractor.py` 专处理**学术论文 PDF**(MinerU 默认+重试,产出 `<papers-dir>/<paper-id>/`);会议纪要 `.txt` 由 `ingest_meeting.py` 代码驱动摄入;学术非论文及行政/教学/商业文档(`.docx`/`.doc`/`.pptx`/`.txt`/`.pdf`)由 `ingest_document.py` 代码驱动摄入(`--subproject academic|admin|teaching|business`),内部用 textutil/pandoc 提取文本。academic 必须带 `--document-type editorial|academic-reference|conference-summary`，缺失时在事务与预处理前停止。

### raw 被外部调用约束

本项目的 raw/ 文件(自己论文 PDF、会议纪要)可能被其他项目引用为共用产物。遵循"raw 默认对外可引用"原则(不单独建 shared/ 目录):

- **被外部引用的 raw 文件不随意移动/改名**——一旦外部项目引用,本项目的移动/改名会导致断链
- 重命名/迁移 raw 文件前,需检查是否有外部引用(可由 LINT 或全局搜索协议路径定位)
- 确需迁移时,在 log.md 标注迁移记录,保留旧路径别名或更新外部引用

### 来源路径协议(synology://)与 .project/config.yaml

- 论文 sources 用相对路径:自己论文 `academic/raw/works/papers/<paper-id>/paper.md`,他人论文 `academic/raw/references/<paper-id>/paper.md`
- 指向 SynologyDrive **跨项目**文件时才用 `synology://` 协议(如 `synology://其他项目/...`),由 `.project/config.yaml` 的 `synology_roots` 解析为绝对路径(换机器只改 config,不改 sources)
- 本项目内部文件用相对路径(如 `raw/works/papers/...`)
- sources 字段:本项目内部文件用完整相对路径;仅跨项目共用产物用 `synology://`

## 重要约束

- 每次摄入 1-2 个文件为宜，批量不宜超过 3 个
- 新文件首次摄入触发约 3-10 个页面更新
- 绝对不要修改 `raw/` 中的任何文件
- 所有 wiki 页面的声明必须可追溯到 `raw/` 中的来源
- raw/ 支持用户自建任意嵌套子目录，Scan 和 Ingest 均递归处理所有层级
- sources 字段:本项目内部文件用完整相对路径(含用户自建子目录),如 `raw/policies/2025年度/XX办法.pdf`;论文用 `academic/raw/works/papers/<paper-id>/paper.md`(自己)或 `academic/raw/references/<paper-id>/paper.md`(他人);仅跨项目共用产物用 `synology://` 协议路径
- 论文页面模板见 `operations/templates/paper-summary.md`

---

## Raw 文档包节点与 Wiki 直连（2026-08-25）

- **文件都有图中代表**：进入知识库的 Raw 文件和 Wiki page 都对应图节点；其他人物、概念、Hub 等对象可为页面节点或无页实体节点。
- **Raw 文档包**：原件与同目录同 stem 的 locator companion 共同对应一个 `raw` 节点；例如 `paper.pdf` 与 MinerU `paper.md` 是一个 Raw 文档包，两个文件路径都解析到该节点。
- **Wiki 直连 Raw**：每个 Wiki page 按 frontmatter `sources` 建 `Wiki → 来源 → Raw` 边。一个 Wiki 可有多个 Raw 来源，一个 Raw 也可被多个 Wiki 使用。
- **locator 分层**：Markdown/TXT 原件使用标题或不可变行范围；二进制来源默认由同目录 Markdown companion 提供 locator。分页 companion 可把 PDF `page-N` 映射到 `## Page N`，表格使用工作表/原始行列 locator，其他提取文本使用行或标题 locator。论文 PDF 必须使用受认可完整解析生成的 `paper.md`，新摄入同时生成 `paper.pdf.source.json` 的双哈希绑定。历史 PDF 缺少 companion 时可暂用原生页码读取；外部 `synology://` 路径在当前机器不可访问时单独报告，不视为 Raw 缺失。
- **边 locator 可选**：`edges.source` 可记录 Wiki section 或 Raw locator，但不强制；只校验已填写 locator 是否可解析。Wiki section 的脚注负责事实回溯 Raw。
- **存量对齐**：`edge_evidence` 与旧 `事实支撑` 边只作为迁移兼容输入，不再新增，也不参与完整性审计；`graph_repair.py --raw-links-only --apply` 同时补齐所有 Wiki/Raw 文档文件节点、同 stem aliases 与 `Wiki → 来源 → Raw` 直连。
- **查询过滤**：`raw` 类型节点在一般语义候选中可默认过滤；需要来源时沿 Wiki 的 `来源` 边显式取得 Raw 文档包。

## 重新摄入已入库论文（re-ingest）

> 管道版本升级后，重新摄入已入库论文以对齐最新版本。raw 不可变（红线），只重生 wiki + 清旧图边 + 重建。

- **触发**：影响 wiki/图边输出的建设变更（skeleton 模板/建边逻辑/prompt 调整）后，bump `CURRENT_PIPELINE_VERSION`（`graph_lib.py`），再跑 re-ingest。纯改名/重构不 bump，不触发。
- **版本戳机制**：`graph_ingest.py` 的 `upsert_page_node` 写入 `ingest_version` 到 page 节点。`re_ingest.py --outdated` 查 `ingest_version < CURRENT_PIPELINE_VERSION` 的 page 节点，精确触发落后论文；版本升级只标记存量为 outdated，不自动执行 re-ingest。
- **清旧边与 lineage**：`graph_ingest.py ingest --clean` 删除本页直接边，并按 `edge_origins(origin_page, edge_id, source)` 撤销本页贡献的概念间/命题间派生边；同一语义边仍有其他页面 origin 时保留。节点侧先撤销本页 `node_origins` 与 `node_glosses`；若被撤销的是主 gloss，仅在主描述仍等于该 gloss 时从剩余来源提升替代项，无剩余项才清空。仅删除同时满足 managed、无剩余 origin、无关系边、无时态事实的 entity，并同步清 alias；历史未标 managed 的节点一律保留。历史 `edge_evidence`/Raw source 仅用于兼容回收旧边，不再由新摄入生成。raw 不变。
- **调用**：

```bash
python3 .scripts/re_ingest.py --outdated --dry-run # 预览落后清单
python3 .scripts/re_ingest.py --outdated            # 仅 re-ingest 落后版本
python3 .scripts/re_ingest.py --raw <path>          # 单篇
python3 .scripts/re_ingest.py --manifest            # 全量（忽略版本）
```

- **边界**：raw 全程不动；wiki 覆盖前备份旧版至 `temp/inbox-state/<txn>-wiki-old.md`；不重跑 MinerU（raw 已有 paper.md）。
- **报告变更**：`resolve_miss` 已改名为 `nodes_created`（新建节点计数，非缺陷）；`textually_unsupported_candidates` 属过滤器正常拦截、非缺陷、默认不报。两者均不报附带发现。

## index.md 格式

```markdown
# 子项目索引
> 最后更新：YYYY-MM-DD

## 概念 / 政策 / 课程
- [[wiki/concepts/xxx|XXX]] — 一句话摘要
- ...

## 论文 / 文件 / 课时
- ...
```

每条一行，控制在 1-2K token 以内。

## log.md 格式

```markdown
# 操作日志

## [YYYY-MM-DD] ingest | base_name
- 创建/更新了哪些页面
- 值得注意的发现
- **token 成本**:`.scripts/count_tokens.py` 实计(读取 raw 段 + 规范 + 生成 wiki),避免字节估算

## [YYYY-MM-DD] update | base_name (旧版本 → 新版本)
- 更新了哪些页面
- 变化的摘要
- 保留的人工标注
```

仅追加，不修改历史条目。ingest 表示首次创建，update 表示版本更新。

### 论文引用格式的机械修正

论文 Wiki 物化时，若正文裸 Raw 行 locator 与页面已有脚注定义完全相同，程序复用该脚注 ID 修正引用表示，不重写事实文本、不重抽语义槽、不增加模型调用。未定义、残缺或有歧义的地址以及代码、链接中的地址保持不变，继续交原 validator 阻断或进入既有修复流程。此修正只证明引用表示合法，不证明引文语义支持陈述。

### 受限结构化输出契约（v9）

**Agent 论文交接与验收（2026-10-12）**：`paper-agent-workspace-task-v9` 保持原产物协议，书目 task 直接列出共享 schema 的合法枚举及空字段的 `ambiguous` 状态；schema 失败按字段返回实际非法值、合法集合与局部修复范围。语义协议直接声明独立成行的 `三元组:`、`概念说明:` 标题、pipe 字段格式与可解析示例；Wiki 协议给出 `[^r1]: raw/path.md#Lx[-Ly]` 脚注示例，并与 API adapter 共享定义、符号、条件和比较基准逐项回溯的要求。结构校验不替代事实核对。`agent-paper-reading-v4` 为全文和章节提供原始来源行号，长文一次读取已明确需要的多个章节，再按具体证据缺口补读；非连续子节不得重编号，证据预算与覆盖责任不变，协议一次读取复用。`--agent-commit` 返回状态、质量问题、Graph 与维护摘要、完整 state/report 地址；详细 Graph 计划和 validator 哈希仍在原事务中，按需读取，不重复展开大型 JSON。API 预算与事实证据门不变。 初始任务、旧任务read和失败接管共用同一Wiki/语义协议；API接管保留原书目schema、backend和锁定scope，单项/batch/inbox给可执行read/check/commit入口。L行坐标统一沿用source_locator的splitlines语义，控制分隔字符不再导致读取/校验错位。长文task提供有界目录和原始范围（仅导航、截断显式），综述按目录与作者主题选择补读，不把IMRaD别名命中当覆盖充分。

结构化语义任务按后端进入不同 adapter。Query 由 `QUERY_BACKEND=agent|api` 控制，ingest 由 `INGEST_BACKEND=agent|api` 控制，均默认 `agent`。Agent 后端通过 `agent-task-v1` 或其专用 workspace 把受限任务交给当前宿主 Agent；程序物化并校验结果。API 后端通过 `.scripts/llm_structured.py` 调用外部 `LLM_MODEL`，复杂任务可由 DSH、worker 或 sub-agent 组织执行。两后端共用 schema、证据、状态机、机械编译器和提交边界；语义执行主体负责语义质量，确定性内核独立决定结果能否提交。

**API 受限任务模型分工**：claims 固定使用主 `LLM_MODEL`；候选关键词选择和可机械判定的格式修复可分别配置完整的 `INGEST_KEYWORD_*`、`INGEST_REPAIR_*` 专用 API（如 MiniMax-M3）。专用调用失败或 Schema 不合格时回退主 API；主 API 仍失败时写 pending，并输出 `agent_fallback_required` 的最小交接包，由当前 Agent 基于证据卡、既有候选词与失败草稿兜底，禁止重读全文 raw。Agent 将 `{claims, uncertain, selected, keyword_uncertain}` 写为仓库内 JSON，传给 `api_ingest.py --agent-draft`（仅证据卡受限场景），程序重新执行同一证据/Schema 校验；通过后才允许页面/图校验闭环，不能直接提交。专用配置缺任一 base/key/model 时完全忽略，保持主模型原行为。草稿只保留控制回执；真实 API 调用、恢复尝试、模型和 provider token 统一从 ExecutionEvent 审计。

**弱模型纯 API 路径**：`INGEST_BACKEND=api` 时，`ingest_paper.py` 在 `paper.md` 生成后通过一次 `ingest_paper_workspace` `call_text()` 调用完成书目裁决、Wiki 与语义槽，不再依次调用独立的书目、Wiki、slots Worker。输入包含 candidate-id 目录、带稳定 Raw 行号的有界论文上下文、页面骨架和版本化语义契约；论文上下文统一走 `ingest_common.build_source_context(kind="paper", force_reduced=True)`：不超过普通文本阈值 40k chars 的短论文保留全文，超长论文才按 `CONTEXT_PROFILES["paper"]` 定向抽取 Abstract/Introduction/Method/Results/Discussion/Conclusions，摘要预算 22k chars、单段上限 6k。`read_paper` 命中 `method` 父段后继续吸收同号相关子节（Problem Formulation/Training/Inference）。输出虽一次生成，仍分别物化为 `bibliographic-review.json`、`wiki.md`、`semantic.txt`，逐项经过原 schema、证据、语义与事务校验后才可落盘入库。事务结果分别报告 standalone `bibliographic_worker` 与实际合并调用 `workspace_worker`；API 恢复耗尽时明确交给当前宿主 Agent，不伪称 sub-agent。`api_ingest.py` 是早期证据卡编排器，只保留给需证据卡约束的受限场景。

**论文确定性 META**：新论文的 Wiki prompt 不再要求 `<<<META>>>`。LLM 只能在 candidate-id 边界内裁决 title/authors/date/venue，书目锁定后 paper-id、Raw/Wiki 路径、Wiki frontmatter 和确定性图边由程序编译；LLM 另写语义正文与受限语义槽。旧事务若仍携带 META，只进入 `legacy_meta_audit`，不得覆盖 locked bibliography 或迁移路径。会议纪要与通用文档的既有 META 交叉校验暂时保留。

**API 论文证据上下文与协议**：原文不超过 40k 字符时仍保留全文；超长论文采用 22k 字符有界上下文，标题、省略标记与 Raw 行 handle 均计入预算。标准章节部分命中或全部缺失时，确定性补充正文前、中、后分散窗口，不把非标准结构强判为缺失内容。补充窗口在可识别的参考文献或致谢/数据可用性边界之前取材；章节片段同样截去可识别的参考文献。保留原文整行，尾部整行超出初始份额但仍在总预算内时重新分配头尾预算，不截断后伪造证据。API 输入为 `<raw/path.md#Lx>`；Worker 自行分配 `[^rN]` 并把实际提供的地址逐字写入 Sources。合并与独立书目 prompt 的 `candidate-id-v2` 未决模板和合法枚举均由运行时代码生成，模板自身通过 schema；与 Agent 的 `evidence-bibliography-v1` 保持各自边界。

**API Wiki 局部恢复与观测**：Wiki 校验失败时，仅在既有一次 `wiki_revision` 预算内，经 `ingest_wiki_repair` 请求 `paper-wiki-patch-v1`，不再清空 Wiki 和 slots 后整页重写。程序给出唯一可定位的失败脚注定义、占位行或失败正文范围，拒绝未知/重叠目标、frontmatter、章节边界及未提供的 Raw 地址；不能安全定位或补丁复验失败则交接原 workspace。补丁写回前核对原文与 Wiki 未在调用期间变化。引用表示修复保留原 slots；事实正文改变时使旧 slots 失效、只重抽 slots，并同步 workspace 相应段，已锁定书目与其他章节保持不变。`telemetry.api_ingest` / 返回的 `api_telemetry` 记录实际源与选段字符数、命中/缺失章节、显示的 Raw 行范围、首末各阶段校验结果和补丁结果；逐轮 `validation_history` 留在事务内。以上只记录机械执行，不评价推理或把结构 PASS 当作事实蕴含证明；常规路径仍只有一次合并调用，真实请求计数仍以 canonical ExecutionEvent 为准。

**Frontier 后置触发（2026-10-09）**：论文事实写入、图校验与常规收尾后，`finalize_tail` 非阻断调用 `frontier.py capture-paper`，显式继承事务 backend 并传递原 `transaction_id`。Agent 只确定性捕获，回答保持 pending，由宿主按需执行既有 Frontier 任务；API 才可自动尝试一次库内回答，不能被独立 `QUERY_BACKEND` 配置改道。程序只捕获作者明示问题，按句子/枚举拆分；指代依赖句保留同一有界原文段落，单篇最多 3 条，不新增模型改写。回答优先读取问题来源，最多 5 个摘录；来源摘录最多 4000 字符，一般召回最多 1000 字符，预算截断显式披露，API prompt 不再二次裁掉已选来源。支持性结论仍须引用包内 Raw locator；失败保留 pending，不阻断事实摄入，`scientific_state` 不随库内回答自动更新。

**PDF 确定性书目预提取**：3.1 在调用 MinerU/LLM 前用 PyMuPDF 一次读取 PDF metadata、前两页文本与 layout blocks。每个布局块保留 page、bbox、相对位置和原文；title 下、Abstract 上的姓名块产生作者候选，机构/邮箱块单列排除，不能混入作者。日期候选区分 `published`、`published_online`、`accepted`、`received`、`revised`、`preprint`，正式发表证据优先但冲突不自动裁决；venue 接受近端页眉/页脚、`metadata.subject` 可识别完整期刊引文、DOI 形态与 ACM Reference format。结果全部是 candidate-only，不以布局启发式取代 Agent 对异构版式的证据复核。

**论文书目预审门（paper-agent-workspace-v1）**：3.2 在 `paper.md` 已生成、`persist_bibliographic_metadata()` 之前，由程序把 PDF metadata、前两页布局候选、标题邻域与发表证据行编成稳定候选目录。API adapter 继续使用 `candidate-id-v2`；Agent 使用 `evidence-bibliography-v1`，task 不暴露候选目录，而是从哈希绑定输入直接提取，每个非空字段提交 `source + Lx[-Ly] + quote`。quote 必须逐字复制并保留 Unicode/变音符；title/venue 按已有共享 validator 的排版与空白归一规则验证值在 quote 中连续出现，普通 PDF 换行可归一为空格，不截短完整题名；缺字或被无关文本隔开的片段仍标为未决，不补字或跳过内容拼接。作者姓名仍须逐字出现在引文中。Agent task 同时携带由运行时代码生成、可直接通过 schema 的完整严格模板；所有空字段均保留空 evidence 与 `ambiguous` 状态；空 DOI/arXiv 若省略或把 evidence 写成 null/空对象，由程序在严格校验前规范化为 canonical empty evidence，非空字段不容错。程序先核验 quote 确在对应输入窗口且包含字段值，再把两种协议编译为同一规范化 review，共享 schema、完整作者、IR、Graph preflight 与事务提交。候选在 Agent 路径只服务确定性 fast path、去重和冲突诊断，不构成事实白名单。`bibliographic-candidate-provider-v8` 在作者解析前排除 affiliation/email 行，给日期候选绑定 kind，并从布局证据生成 DOI 候选、保留含冒号限定段的期刊名；原始 PDF/`paper.md` 不改写。workspace 同时绑定 paper.md、PDF、前两页文本与完整提取文档包哈希；图片或 sidecar 改变同样阻断 resume/commit。书目失败阻断下游，Wiki 失败保留已验证书目，slots 失败保留已验证书目与 Wiki；旧 Agent `candidate-id-v2` workspace 只做在途兼容。

**模板族与 API 输入表示**：复用现有 ACM 首页 self-citation 定位器，支持独立或同行 marker 与解析标签。完整逐人作者仅在 PDF 前部布局块与 Markdown 的 DOI、完整有序名单均一致时补充，且只添加现有候选尚缺的姓名；缺少 PDF 证据、OCR 分歧、截断、正文引用或题名冲突均不补充，不纠改 Raw，也不放宽自动锁定。API 提示词统一声明全部条目为 `candidate_only`，仅省略重复 `provider/authority/providers` 元数据并紧凑序列化；保留所有可选 ID、值、证据、日期 kind 和排除机构信息，完整目录仍保存于原事务，Agent 直接取证契约不变。效率验证区分输入字符/字节、实际模型 token/账单和线上错误率，不由前者推断后两者；不建立逐刊注册表或新增模型调用。

**中文命题证据定位（pipeline v14）**：`wiki_locator` 不再把连续中文整句视为一个必须逐字命中的 token，而是用确定性 CJK bigram 覆盖率比较已引用的小节，并在该节的 Raw citations 中复用同一评分。这样轻微改写的 proposition 会落到实际陈述它的正文小节；完全相同短语仍保持最高权重，平分时继续按既有层级与行序稳定决胜。

**Agent 首页书目证据与 Graph 单写者（2026-09-06）**：Agent workspace 把暂存 `paper.pdf` 的 `pages:1-2` 作为第一个有界输入，要求 Agent 直接核对完整作者、标题和 venue；程序另生成带页码的 `first-two-pages.txt` 作为可逐行验证的备用，并允许 `paper.md` 定位。PDF、备用文本、`paper.md` 与完整 artifact bundle 均绑定哈希；Agent 提取必须通过 `source/locator/quote` 核验，不再复述候选 ID。并发只用于提取、Wiki、语义和 IR 等暂存工作；所有 `graph_ingest ingest`（含 `--plan-only`）在打开 live graph 前取得按数据库隔离的跨进程 writer lock，逐篇串行 preflight/commit 并保持各自原子性，不把独立论文捆成一个全有全无事务。

**近标题关系复核（relation-id-v1，2026-09-02）**：标题高度相似但没有 DOI/arXiv 时只标候选，不得在 3.1 直接判重复。管线先完成 MinerU、normalized-text 与 locked bibliography 去重；仍未决时，title/authors/year 完全一致可由程序零调用判为 `version`，其余至多调用一次 Worker。Worker 只能从程序目录选择目标 ID 与 `version|unrelated|ambiguous`，不能返回 `duplicate`、自由路径或 locator，也不能删除 Raw、写 Wiki 或建边。裁决以输入哈希缓存到 `temp/inbox-state/<txn>-relationship-decision.json`；只有程序在后续事务阶段有提交权。

**Inbox 论文语义槽治理**：`ingest_paper.py` 的登记谓词为优先清单，而非封闭枚举。格式合格的未登记短谓词记录到 `cross-domain/predicate-candidates.jsonl`；`.scripts/predicate_governance.py` 依 `.scripts/predicate-governance.yaml` 自动归一别名、聚合页面/来源/主体一致性，并写出观察期或正式注册表。正式注册只扩展摄入提示与校验允许集；反向关系与研究方向 tier 不自动推断。语义槽仅可写 wiki 明确陈述且原文支持的关系，不得从“关联/构造/表示”推导“基于”等方向边；“局限性”只记录作者明示的限制或近似代价，研究对象、模型维度、实验设置和适用场景不得误标。图写入前的 keyword 去重以中英文/缩写规范化为先：同一语义包内已有唯一规范名称时，程序把对应裸缩写确定性改写为该名称；存在多个候选时保留原值和 warning。任一语言精确相同只能触发同一性核验，另一语言冲突或候选不唯一时不得自动合并或再用 embedding 覆盖；仅无冲突的剩余项可用 embedding 后备匹配。概念谓词（如 `核心方法`、`研究基础`、`对比方法`、兼容输入中的 `研究关键词`）的客体按谓词角色定型为 concept，不再由描述性短语启发式改判 proposition。结构性语义错误早停并要求修正后 `--resume`，恢复提交前必复验；非阻断 warning 不增加调用，但在正常校验和 resume 复验中都必须持久化到 `semantic_warnings`/`quality_warnings` 并派生 `quality_status`。机械重复零调用修复，其余阻断项只走一次缓存的 `semantic-patch-v1`。

**普通文档 API Wiki 引用恢复（2026-11-04）**：普通短单页文档的脚注错误在原一次 `wiki_revision` 内先尝试局部补丁。`wiki_patch.py` 与论文共享纯目标定位和 `paper-wiki-patch-v1` 校验；文档只开放脚注定义，提供完整有界来源和精确 Raw handle，不改正文或语义槽。源/Wiki 漂移、越界地址、模型弃答或原 validator 复验失败均拒绝候选；已写入候选但复验失败时还原草稿，转入原交接，不追加全文重写。不适用的结构、正文、长文或会议错误继续既有流程。Agent backend 保持原 task/validator，不调用此 API hook。

**API 模型选择**：用户指定摄入 LLM（`LLM_MODEL`，可用 `INGEST_GENERATION_*` 覆盖）与兜底子 agent LLM（`SEMANTIC_RECOVERY_*`），并提供各自 API 地址和 key。具体型号与供应商由用户选择；命题抽取默认继承摄入模型，独立命题模型和 Wiki 引用专用模型属于可选进阶覆盖。FlashX/EV 仅记录维护者个人试用配置，不是系统默认要求。兜底只处理现有恢复边界内的校验失败，仍受原预算和提交校验约束。

**Wiki 专用模型路由**：`ingest_wiki_repair` 优先完整 `WIKI_RECOVERY_API_BASE/API_KEY/MODEL`；缺配置时沿用 `INGEST_GENERATION`/主模型，完整专用配置失败不隐式回退。维护者个人在2026-11-04的两例故障注入中选择引用修复沿用摄入模型；该试验不规定其他用户的模型选择，也不证明自然失败恢复率或端到端净收益。

**Typed RecoveryPolicy**：恢复动作按 `infrastructure`、`output_transport`、`wiki_revision`、`semantic_revision`、`deterministic_repair`、`subagent` 独立计数，限额表示首轮之后允许的恢复次数。`llm_structured` 处理同次调用的前两类恢复；pipeline 收到 API 失败即停止，DSH 不重跑整个摄入子进程。会议入口在新一次显式 resume 时，可对未提交且 compiler escalated 的网络运输故障消费原事务剩余 infrastructure 预算（默认一次），经已登记的 failed→write_wiki 转换持久化恢复；保留既有 attempts 与语义预算，耗尽仍停止，认证或未知错误不重试。切到 Agent 时交还原任务，不隐式调用 API。图已写入但图校验失败、且无回滚或 clean 重建分支时，保留 resume_from=validate_graph，修复后只复验，不重放 Raw/图提交。validator、commit 前复验、resume 复验、写图后校验和 LINT 仍完整执行，不计入恢复预算。旧事务的 `wiki_retry/slots_retry` 仅一次性迁移为阶段恢复次数，不能用来推算模型调用数。

**事务状态与失败处置**：`temp/inbox-state/<txn>.json` 采用同目录临时文件、文件 `fsync`、原子替换和目录同步持久化；未知状态拒绝写入。前向推进与非线性恢复都必须命中 `inbox_state.py` 的声明式转换图，持久化时会再次复验，内存中的 pending transition 不能授权跳级；pipeline 使用 `advance()` 记录转换原因。`completed` 与 `duplicate_found` 自动生成 `verification-receipt-v1`，绑定稳定事务状态、转换轨迹、validator 回执哈希和已声明最终产物哈希；产物缺失、变化或回执不匹配时只读复验失败。该回执证明协议状态与产物绑定，不证明 Wiki 陈述被 Raw 语义蕴含，事实仍须回溯 Raw。终态单篇、论文 batch item 与统一 inbox 报告共用 `failure_disposition`（category/domain/disposition/retryable/owner/next_action/fingerprints）；API DSH 优先消费该结构化对象，只有旧输出缺失时才做兼容文本分类。`python3 .scripts/inbox_state.py --summary` 只读汇总有效事务的状态、降级、恢复次数及其关联的 canonical ExecutionEvent，不写事务，不把 SessionLog 当调用计数。

**分阶段文档 API 恢复（2026-11-04）**：每个长文/章节处理单元保持最多两次语义生成，首次用 `INGEST_GENERATION`；候选校验失败后第二次 `ingest_long_document_repair` 复用 `SEMANTIC_RECOVERY` 模型配置，传递原失败候选和完整 issues，专用配置失败不隐式切回主模型。缺配置时沿用生成模型。client 报告传输/配置失败后外层不重跑该单元，失败状态跨 resume 保留。证据校验汇总可独立检查的字段、长度、逐字引文和缺失引用行，额外字段不得遮蔽引文错误；原逐字证据门不放宽。缓存的已验证单元不重做，预算耗尽仍保留同一暂存任务交接。当前小样本仅证实首个失败单元可恢复，未证明全文免宿主。

**API 专项修复与候选评测（2026-11-04）**：语义恢复器复用 `SEMANTIC_RECOVERY_*` 专用配置；未完整配置时沿用主模型，完整专用配置失败后结束本次专项恢复，不隐式退回主模型重复调用。修复器累计每次响应 history 中的全部请求与 token，发起下一请求前检查请求次数和时间余额，timeout 不超过剩余时间；token 在响应后结算，不能据此承诺单请求绝不超额。短上下文在摘录预算内完整交付，长文本支持英文/数字子词定位，未匹配明确报告。受管提交仍由原 validator 决定；主 Agent 交接与有限预算保留，尚未扩展为任意 Wiki/书目修复。候选评测分别记录正确修复、正确 abstain、未解决项和全部成本；合成试卷的字面答案得分不代替事实核验或生产提交验收。维护者个人试用采用 FlashX 生成、EV 恢复；其他用户通过上述配置自主指定两类模型。普通文档负责人证据错误仅在对象唯一定位时开放谓词替换，按角色证据问题交接并保持主体/客体不变；不预填替代谓词，无替代证据则弃答。论文级旧方向/标签关系仅在完整三元组唯一匹配时开放谓词修复，允许值来自原 validator；主体/客体不变，不自动删除或改成命题，无语义等价的合法关系则弃答。

**低频运行状态**：每次事务状态持久化时覆盖写 `temp/inbox-state/<txn>.status.md`，内容固定为 transaction、signal、stage、updated_at、最近事件、建议检查秒数及详细 state/log locator，保持在 1 KB 内；它是 `temp/` 运行提示，不是事实源。`running` 默认 `next_check_after_seconds=60`，主 Agent 采用工具支持的长等待，仅在 yield 后且达到该间隔时读取，不连续短轮询或读取完整日志；`attention`/进程非零退出时立即读取一次，语义接管先取得原事务的结构化 task 及 issues/commands，其他故障按 locator 定向查看必要的 state 或日志尾部；`done` 不再轮询。API 兼容 `agent_required` 只表示交接宿主，不从状态名推断重试次数或预算耗尽；具体校验错误优先进入摘要。MinerU 等子流程的终止失败随事务错误进入该快照，内部自动恢复成功的瞬时错误不升级为 attention，避免无行动价值的噪声。

**弱模型协议试卷**：`python3 dsh/weak_model_governance_eval.py --validate` 离线运行版本化合成 case，直接调用生产 JSON parser、typed proposal schema、Knowledge IR validator、只读 specialist 工具注册和 fallback 轨迹逻辑。它不访问网络，不写持久状态，不读取用户材料，也不自动修改模型路由。通过只说明畸形输出、缺证据、提示注入和静默 fallback 等协议风险被预期拒绝或隔离；真实模型的任务语义质量仍由各 specialist 的显式 eval 评估。

**单次调用结果（ingest-result-v1）**：共享摄入入口、单篇结果与 batch item 都返回 `schema/invocation_status/workflow_status/terminal/committed/state_ref/runtime_status_ref/artifact_refs/next_actions`。`invocation_status=ok` 或进程退出码 0 只表示本次调用正常产生协议产物；只有 `workflow_status=completed` 且 `committed=true` 表示本事务完成了新知识提交，`duplicate_found` 是已闭合但未产生新提交的终态。`awaiting_agent` 的产物是 `agent-task-v1`，`ready_to_commit` 的产物是已验证 workspace/receipt。batch 顶层四态与 counts 只能从 item envelope 确定性派生并验证总数守恒，不能用图节点、边数或独立手工计数推断成功数。

**模型目录**：provider 当前可选模型记录在 `operations/config/llm-models.yaml`，仅用于选择与审计，不是运行时白名单；模型上下线不得阻断未使用该模型的摄入。

**统一源类型上下文（v12）**：论文和通用文档继续使用 `ingest_common.CONTEXT_PROFILES` 选择全文或定向摘要；`paper` 用 `read_paper` section，`document` 用 Markdown 标题抽取。会议纪要通过事务内完整 `.txt` 与行级 evidence catalog 一次读取，在同一上下文中完成预处理、Wiki 正文和 typed MEETING_IR，长文件读取由脚本直接传路径/文本，不用 shell 切片；导航块与 semantic slots 随后由程序从 IR 投影。API 通用文档未进入章节评审且正文不超过 30,000 字符时，由一次受限 Worker 同时产出 Wiki 与候选三元组；进入章节评审或更长的文档使用完整分窗适配；Agent backend 只返回输入定位、输出协议和 validator。行政文档的 `department` 仅在 Raw 逐字出现完整部门名称时保留；负责人关系还须同一证据片段明确出现“负责人/负责”等职责措辞，校长讲话、主讲或发言身份不得推断为负责人。所有产物分别经过程序校验；Agent 错误回到原任务，API 语义硬错误至多定向重写一次，耗尽后转兼容 `agent_required`。

**API Worker 成本轨迹**：`temp/llm-events/YYYY-MM-DD.jsonl` 是唯一 API 调用计数源。每次真实 HTTP 请求立即写一条 `execution-event-v1` / `llm_api_call`，用 `call_id` 关联同一逻辑调用的恢复尝试，并记录 `transaction_id`、operation、model、provider usage、latency、恢复类别以及 input/output hash 与长度。Agent task 与配置错误可留控制事件，但不计为 API 请求。事务中的 `bibliographic_worker`、`relationship_worker`、`semantic_repair_worker` 只说明 `api_called/cache_hit/skipped/skip_reason` 控制决策；日志不保存正文。

**明确摄入的统一入口（2026-09-11）**：用户给出“摄入”命令时，无论附件位于 inbox、仓库其他目录还是外部绝对路径，都先走 `python3 .scripts/wg.py ingest <文件> --subproject <域>`。inbox 内文件直接进入 `ingest_inbox.py --file`；其他路径只由 `--import-file` 受管复制进 inbox、复核 SHA-256 并生成 `inbox-intake-v1` 回执，之后共享分类、prepare、validator、IR/Graph 计划、commit 与 rollback。外部接入层不是第二套摄入管线，`ingest_document.py` 的 direct entrypoint 只保留内部/兼容调用。OCR 或复核 Agent task 完成后使用 `wg.py ingest --resume <transaction-id>` 恢复原事务。

**通用文档语义槽早停**：Wiki/Raw 落位前严格解析 `三元组:` section；非空槽中的每条关系必须是 `主体 | 谓词 | 客体` 三字段。Markdown 列表符和全角 pipe 可机械归一化；自然语言箭头、旧式 `行政主题/行政关系` 或非空但解析为零条关系均硬失败，禁止等到图编译空跑后才发现。

**对话文档摄入（shared）**：附件/文件路径使用 `wg.py ingest <path> --keep-source --subproject <domain>`，纯粘贴正文使用 `wg.py ingest --stdin --name <title.txt|title.md> --subproject <domain>`；先受管暂存，再复用同一分类、去重、Agent/API adapter 与事务，不创建第二套提交管线。原始正文按 UTF-8 字节保存，不混入对话指令或预先摘要；文件原件即使位于 inbox 也不删除。原件保留标记、回执和恢复边界以 `operations/INBOX.md`「对话提交文档：同管线，保留原件」为准；普通 inbox 待处理项的清理规则不变。

**会议角色与责任边界（shared）**：人物身份与角色分别取证。明确的出席名单、发言或互动支持参会；被提及、身份匹配、被布置会后任务均不单独支持参会，点名未回应也不能确认缺席。汇报者、指派者、执行者与协作对象按原文区分；自动会议助手的解释或推测保留归属及不确定性。MEETING_IR v3 允许有依据的 task 在执行者未明确时以空 `assignee` 和空 `assignee_label` 保留，Wiki 显示“责任人未明确”；有原称呼但身份尚未关联时保留 `assignee_label`、仅空 `assignee`。未知责任任务不生成虚构人物责任边，动作与来源仍可从 Wiki 到达。该契约由 API prompt 与 Agent manifest 共用；字段/来源校验不代替语义判断，不增加全篇二次审查或模型调用。

**会议最终来源绑定（shared）**：Meeting Compiler META 确定最终标题后，程序重算 meeting-id 与 Raw/Wiki 目录，再由 `bind_meeting_source` 解析 YAML frontmatter，将 `sources` 统一回填为唯一的 `raw_dir/source_filename`。支持标量、行内/多行列表及省略该程序字段的草稿，不改变 Wiki 正文；无效 YAML 或非 mapping header 返回校验错误。`step_validate_wiki` 拒绝缺少事务路径、旧目录、占位或多余来源，Agent/API 共用该确定性边界。提交前检查目标路径绑定，落盘后用 `ingest_check --graph` 验证真实来源地址。已完成事务不因代码修复自动重跑；历史错链须依据真实 Raw 单独修复 Wiki 与图导航，不改 Raw，也不以暂存状态替代事实依据。

**不确定类型裁决**：`ingest_inbox.py` 先由程序输出类型、分数、阈值和命中标记。PDF 学术分数 1/2/3、TXT 会议分数 1/2 视为不确定；`--run` 时 Agent backend 把全部低置信样本合并成一个 `agent-task-v1`，当前宿主写回受限分类结果后继续，API backend 才调用 fast 档分类器。高置信度和 dry-run 不触发语义裁决；`ambiguous`、`low` 或裁决失败均在建立摄入事务前返回 `classification_required`。程序初判与 backend 裁决写入完整摄入报告。

**用户申明与精确重复**：非空 `inbox/facts-pending.md` 由统一入口识别为 `user-assertions`，`--run` 经 `.scripts/ingest_user_assertions.py --prepare` 返回哈希绑定的 `prepared + agent-task-v1` proposal workspace。当前宿主只提交目标 Wiki 内容与逐 fact-ID 关系提案；`--apply` 统一完成 Raw 追加、Wiki 更新、副本 Graph 增量编译（保留既有语义边）、`ingest_check --graph`、pending 清理和 receipt，失败补偿回滚，不允许 Agent 手工跨层写入。源指纹精确重复须在受管 Raw 路径和 inbox/Raw 双方 SHA-256 复核一致后，写 `temp/inbox-duplicate-receipts/` 并移入可恢复废纸篓；近似重复、路径越界或哈希变化均不得自动清理。报告分别统计 `duplicates`、`awaiting_agent`、`pending` 与真实 `failed`，Agent task 不触发失败退出码。

**通用文档来源日期**：`ingest_document.py` 的 `date` 表示来源文档日期，Agent/API 共用确定性解析：依次读取原始文件名、主文明确标注为申报/申请/整理/编制/成文/签发/发布/更新的日期、`inbox/` 内由近到远的子文件夹名。文件名和文件夹名支持点、横线、下划线分隔的完整日期、紧凑 `YYYYMMDD` 和中文年月日，并校验日历合法性；正文日期同时校验数字边界，不得将 `2026-09-067` 等截断成合法日期；不读取 inbox 外祖先目录、文件时间戳或摄入日。嵌套来源的原始相对路径、文件名和文件夹名存入 `<原文件名>.source.json`，在暂存区生成后经 manifest 与原件一起原子落位 Raw，不能仅用 temp 事务作证据。页面 ID 使用同一日期结果；正文明确日期优先于目录日期。附件或附录标题之后的日期仅归属于附属材料。申报书和申请书的独立日期行回退限于前 40 行。事务的 `source_date_evidence` 记录判据，正文日期附物理行号及引文。`conference-summary` 正文中的会议举办日期仍只作事件事实；缺少来源日期证据时由程序输出 `date: null` + `date_status: unknown`，即使模型草稿完全没有 `date` 键也必须补齐；保留 `created/updated` 为摄入时间，ID 使用 `undated-<slug>`。这一显式未知值通过 Schema/`ingest_check` 校验，但不得据此生成时态事实。通用文档语义协议仍仅含 `<<<WIKI>>>` 与 `<<<SLOTS>>>`，来源日期不交给 LLM；已完成事务不会自动迁移。

普通非会议文档在上述证据缺失时，只接受正文独立日期行作为兜底，不再匹配项目起讫、会议时间或叙述中任意出现的日期。独立中文年月行如“2025年3月  日”保留 `date: '2025-03'` 的月精度，不补造具体日。已完成页面的确认错误按更新模式局部修正，保留 Raw 和稳定页面 ID，使用 `graph_ingest.py ingest --metadata-only --validate-page` 同步既有图节点，校验并重建派生目录、追加更新日志；旧 ID 的日期前缀不作为版本证据，历史事务不改写。

**通用文档同名与重复**：标题匹配和文件名相同只形成候选；只有重新读取 Raw 原件并确认 SHA-256 完全相同，才能返回 `duplicate_found`。共享流程优先查派生指纹索引，再在对应 Raw 类型目录内定向检查同名文件（含独立子目录），不以文本归一化哈希代替原件身份。同名异文或任一 companion/来源 sidecar 冲突时，完整 Raw 包分配到 `<raw-type-dir>/<document-id>/`，目录已存在则用数字后缀避让，不改原文件名；路径在事务中持久化供重试复用，Wiki sources、locator、manifest 和回滚均指向同一分配目录，经原 finalizer 原子提交且不覆盖旧文件。

**源指纹索引维护**：`cross-domain/source-fingerprints.db` 与 `private/source-fingerprints.db` 是按域物理隔离、可由 Raw 重建的派生缓存，不是事实源。公共 paper/meeting/document 在 Raw 与 Graph 校验通过后的共享收尾登记原始源实体；private create 只在私有提交边界更新私有索引。每次前置查重先按路径、大小和 mtime 增量协调，只为新增或变化项读取内容并计算 SHA-256，同时删除悬空记录；全量 `rebuild` 在算完全部记录后单事务替换。缓存失败记录 `fingerprint_register_failed`，不修改 Raw，也不回滚已验证的事实提交；normalized-text hash 只形成二次候选，不能独立确认重复。

**双后端摄入执行层**：`INGEST_BACKEND=agent` 时，`ingest_inbox.py --run` 直接分发到底层确定性脚本并写 `temp/inbox-agent/` 审计；遇到语义工作返回 `prepared + agent-task-v1`，由当前宿主完成后继续原事务。`INGEST_BACKEND=api` 时才经 `dsh/agent_loop.py:IngestAgentLoop`、`ToolRegistry` 与 `IngestGuard` 分发，并写 `temp/inbox-dsh/` session log。两端共享底层 `ingest_*` 状态机、路径白名单、schema、validator 和提交/回滚，不共享控制循环；DSH 不直接写 Raw、Wiki 或 `graph.db`。新分发前按 source path、SHA-256、pipeline owner 与已锁定 backend 查找在途事务：唯一匹配自动 resume，多条匹配停止并要求消歧，禁止同源重复创建。事务分别持久化 `semantic_backend`、视觉路由 `image_backend` 与实际 `ocr_backend`；图片默认独立 API 转写和复核，无授权、失败或关键项未决只返回文字行动任务，显式 `IMAGE_OCR_BACKEND=agent` 才交给宿主看图。resume 必须保持原 semantic backend，不得为完成 OCR 另起 Agent backend 事务。

**语义暂存恢复**：共享 `validate_semantics` 每次从 `semantic_path` 读取最新暂存产物并立即同步 `slots_content`；机械缩写修复再同步二者。文档职责证据校验和后续消费使用本次验证文本，不复用旧缓存。修正暂存语义文件后直接恢复同一事务，不手工编辑事务 JSON；非法或缺失产物仍阻断，不能绕过原 validator/commit。

**API DSH 执行约束**（2026-09-06）：
- **结构化错误分类**：`_ingest_call` 优先解析 stdout/stderr 的终态 JSON（显式类别、顶层 status、结构化 errors），缺失时才用窄关键词兜底；普通 PDF 文件名不得把书目/语义校验失败误分为提取失败。最终类别嵌入 `[ERROR category=<类别> script=<脚本> code=<退出码>]`，供 DSH 层决策。
- **单次派发与错误交接**：`IngestAgentLoop._execute` 对每个已获准的 tool action 只派发一次。`api_timeout` 等类别继续进入结构化结果和 session log，供恢复/运维判断，但 DSH 不重跑整个摄入子进程；API 基础设施与输出传输恢复只在 `llm_structured` 的 typed budget 内发生。
- **控制流保持**：子进程非零退出码不等于业务失败；只要 stdout/stderr 含合法顶层 `agent_required`、`partial`、`graph_ready`、`classification_required` 等可继续终态，DSH 就原样返回，不添加 `[ERROR]`。只有缺少合法控制流终态时才进入错误分类。
- **多文档摄入计划**：`ingest_inbox.py --run` 对多个文件先调 `_plan_ingest_order`，含版本/补充关键词（盖章/扫描/补充/v2/版本/修订/签字/正式版）的文件排后，主文档优先。API 记入 DSH session log，Agent 记入 `temp/inbox-agent/`。
- **全 PDF 批量捷径**（2026-08-24）：仅 API backend 在多个文件全部为论文 PDF 时，经 `dsh/ingest_tools.py:ingest_paper_inbox` 调用 `ingest_paper.py --inbox` 两阶段批量入口；Agent backend 逐项推进确定性准备并接收显式 task。两端完成后都运行统一维护与摄入报告。
- **紧凑 stdout + 完整报告**：`ingest_inbox.py --run` 不回显底层完整 stdout/Hub candidates，只输出单个紧凑 JSON（状态、计数、逐文件终态、`report_path`）。`cross-domain/ingest-reports/YYYYMMDD-HHMMSS.json` 保存时间戳、session ID、程序分类/API 边界复核、摄入计划、完整底层输出、逐文件状态/引擎/graph_report，并分别记录 completed/duplicates/awaiting_agent/pending/failed/skipped，供复盘，不替代 raw/wiki/graph.db 事实源。
- **占位内容硬门**：论文 `## 研究方向定位` 与 `## Content` 不得只有脚注或格式标记，也不得包含“待巩固/待补充/TBD/unknown”等明确占位陈述。该门只检查可机械确认的空产物和占位符，不声称判断引文是否语义支持陈述；证据一致性仍由语义执行主体负责，并继续经过原 locator validator。

**报告质量口径**：共享维护调和当前质量后、发布 pending 检查点前，从逐项 `quality_status` 重算 `degraded`；紧凑输出同样派生当前降级数。逐项 `quality_warning_count` 和 `quality_warning_history_count` 显式保留零值；历史告警只用于审计，不计入当前未解决告警。历史报告误计数通过 `--reconcile-maintenance-report` 修正，不重摄入或增加模型调用。

**阶段依赖与成本边界**：阶段 1 的摘要、Navigation 和 Content 需要语义生成；阶段 2 的关系抽取、别名判断和 hub 归属需要语义生成，但只读取阶段 1 产物及增量相关页；阶段 3 的日志、索引、`ingest_check.py` 和图状态检查优先使用确定性脚本，不重复调用 LLM。`route.py` 会在每次 ingest 派发时显示当前后端；非默认 `api` 模式必须看到提示后才继续。普通 `api` 论文路径的目标是正常摄入 `Agent token=0`；不完整草稿降级进入 pending 队列，不阻塞已验证的确定性产物。两后端的语义产物均须通过 schema、证据和确定性检查才可进入 wiki/graph。

**API 推理档位**：`.scripts/llm_structured.py` 按操作采用内部 `fast` / `standard` / `deep` / `xdeep` 档位。类型复核、候选选择与格式修复默认 `fast`；普通文档和论文的 Wiki/语义槽首次生成默认 `standard`；确定性校验只有在发现证据、Raw locator、核心内容或关系语义错误时才把一次定向重试升到 `deep`，结构/格式错误不升档。输出 `max_tokens` 与重试预算由调用方独立控制，不与推理档位绑定。当前 GLM-5.3-Flash endpoint 已验证 `reasoning_effort` 接受 `low/high`、拒绝 `medium`，故 `fast/standard` 映射 `low`，`deep/xdeep` 映射 `high`；其他 provider 必须先探测再配置。事件日志记录选择原因、错误类别、实际 effort、reasoning token 和耗时。

### 增量与派生状态（v9）

摄入默认按影响范围处理，不因一个新文件重读或重写全库。`.scripts/ingest_plan.py` 只读 raw 指纹，输出非破坏性的 `changed_raw`、`removed_raw` 和候选 `affected_wiki_pages`；它不调用 LLM、不写 wiki/graph。确认正常摄入后，才可用 `--write-state` 保存 `cross-domain/ingest-state.json` 的指纹状态。指纹仅用于发现变化，不能替代 `ingest_check.py`。

API 语义草稿的 `provenance` 记录 source/schema/rule/prompt/model 版本。版本或来源变化只表示结果可能过期：先生成局部重放清单并比较，不得自动覆盖人工内容。确定性节点、机械边、alias 和索引可重建；摘要、关键词和语义边须经受限输出、证据校验和正常编译流程；raw 和人工维护内容不得被重建覆盖。

建议调用顺序：

```bash
python3 .scripts/ingest_plan.py --raw-root academic/raw --wiki-root academic/wiki
# 确认影响范围后执行正常 stage 1→2→3
python3 .scripts/ingest_plan.py --raw-root academic/raw --wiki-root academic/wiki --write-state
```

这里的“先结构、后语义”专指 ingest：程序先做指纹、骨架、元数据、机械边和候选范围，LLM 只填受限语义槽；query 中对应为“先用图/索引缩小候选，再读 Navigation/Content/raw”。会议纪要读取 raw 的开头结构化小结后，时间线仅在需印证术语/参会者时按需 `grep` 局部片段；以 raw 和 `entity-resolution.json` 直接产出 wiki，`sources` 指向 raw，并在 wiki 内完成简写、纠错和去口语化。人物解析的 resolved 结果同时供参与者行与建边复用，不重复提取；历史 `corrected.md` 保留供回溯，不回填、不删除，也不作为新流程输入。
