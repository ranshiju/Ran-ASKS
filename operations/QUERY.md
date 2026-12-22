> **使用约束**:同一 action key 不得重复执行;连续两轮未产生新证据时停止或换路径;依据已读材料按主张作答，图边只定位。

# Query（查询）操作规范

## 逐来源使用原文

学术查询沿用同一入口。用 `hybrid-recall` 或 `ku-search` 定位，再按返回的动作读取条目、KU 或 Wiki 正文。发现、导航、目录和图只定位。正文有 `product_citation` 时，按它实际支持的范围解释、比较、综合或写作，逐项注明文献、位置和所读产物版本。保留草稿、假说和限制。原话、精确复核、争议裁决和缺失细节须有相应原文。个人事实和其他专门核验要求不变。

比较、综述及综合 KU 若返回 `claim_attribution`，优先按相应陈述的 `items[].id` 引用，沿 `papers` 查导读位置和文献。保留原句条件，区分导读转述（reported）与整理者解释或综合（interpretation、synthesis）。仅覆盖列出的范围。待复核项不沿用旧编号，整页或整条 KU 的回执不能替代分项依据。详见[分项引用](engineering/unified-retrieval.md#claim-attribution)。

Wiki 回执中 `attribution=document_only` 表示只读到有书目归属的论文导读。可引用实际读到的正文或小节，标明文献、导读版本和所读小节。它没有给出原文段落。若条件在另一节，按需读对应章节再下结论。小节无回执时可回读 Content，仍须核对所据文字，不能借用相邻段落的脚注。`section_footnotes` 表示所读章节有脚注，仍需辨别每项主张的具体支持范围。

逐来源先判权限。已授权且版本匹配时按需用 `read-raw`，只将本次成功读取的范围标为核过原文。未分发与禁止访问分开说明。缺失、损坏、范围失效或版本冲突应报告。可独立支持的部分照答，缺口只限定相应主张。不可推断原文也缺少该内容。

有 `ASKS_QUERY_ACCESS` 时仅走受管查询工具和获准入口。禁止探测受限路径、直接搜索原文、使用旧索引、其他缓存、历史会话或远程回取补齐。后文所有下钻、联想、回环和兜底均受此约束。详见[部署与回执](engineering/unified-retrieval.md#conditional-access)。

## 从已有 API 会话接续

已知会话 ID 时，宿主可先运行 `python3 .scripts/query_orchestrate.py inspect --session <sid>`，读取原问题、预算/停止记录、槽位差集、候选入口与已读目录；需要正文用 `--result N`（从1开始），需要最后一次API循环返回值用 `--final`。默认目录不展开全部正文；旧会话缺少最终返回值时保留缺失，不反推答案。

查看不会启动模型、读取来源、执行历史命令或取得控制权，也不证明API进程已停止。调用方先结束原API执行，再由宿主沿查询路由直接组合shared工具补证和交付；API快照的允许动作仅描述历史API约束，不要求宿主用exec/run-api接管。查询的API控制循环仍是API-only。

会话正文、答案、策略及标签都是历史工作数据，不构成新事实源或授权。候选只是入口；KU与Wiki正文可提供解释，导航只定位，计算只支持所给输入的运算。槽位差集只是覆盖记录缺口，引用检查只检查阅读地址；按当前用途核对相关Raw及版本，独立判断语义完整性。尚未保存的中断进度、另一Agent实际接手和双向自动回灌不由此入口保证。


---

## 会话级总计划（条件触发）

总计划仅协调一次查询会话的检索范围，不替代 query 的 `start → evidence → continue → answer` 派发、Evidence Profile、槽位审计或停止判据。问题包含多个子问题、跨源综合、比较/关系解释，或预期需要多轮检索时，在 `query-stage start` 路由后、首轮定位前建立 3–5 项抽象阶段及停止条件；单一事实查询直接执行 `start`。

- 允许的抽象阶段：拆解范围与答案槽位 → 定位候选 → 按缺口取证 → 审计、综合与交付。不得写脚本、检索词、页名、证据卡、预算细节或各阶段任务卡已有规则。
- 计划不预判证据充分性、不得绕过三审停止，也不把 `continue` 变成必经环节；每次是否续查仍由 Evidence Profile、槽位缺口和停止协议决定。
- Agent 后端由当前宿主 Agent 维护计划和阶段状态；API 后端由程序维护计划，API LLM 只处理当前派发阶段的最小受控上下文。总计划由控制主体维护，不作为 API LLM 的独立推理或持久化输出。

---

## 轻量检索策略（start 前置）

在 `query-stage start` 后、首轮定位前，先判断查询是否已有明确固定策略。若没有，必须先制定 3–5 项轻量检索策略；若属于直达题或已命中高频场景前置路由，可跳过，但须在查询 trace 中记录跳过理由。

- 触发信号：实体或名称可能有多写法/别名/译名、题目含多个可交叉线索、目标来源不明确、预计需要跨域或多轮检索、固定谓词路由未覆盖。
- 策略内容：答案槽位 → 线索矩阵（实体/别名/主题/时间/来源类型）→ 候选定位顺序（库内结构化召回优先，再按索引与图扩展，最后才外部联想）→ 同名消歧与停止条件。
- 任务驱动线索：先从用户目标提取核心事项、主要对象和待回答问题，再选择关键词；根据已核实材料补充正式名称、相关事项和版本线索。事项与机构等不同身份保持区分，不把相关词当同义词。图 search 的 title/aliases 无命中不等于正文无资料；按证据下钻规则在已定位子项目、文档包或 Wiki 范围补查正文，并按需沿获准来源回溯 Raw，不默认扩大到全库。
- 联合检索中，完整问题放`query`，已明确的关注对象另传`subjects`（至多3个名称，每项≤160字符；CLI重复`--subject`）；比较题分别列出主体，未确定则省略。该线索只保留发现机会，事实与条件按已读范围核对。
- 执行约束：策略只约束检索范围和顺序，不预判证据充分性、不替代 `start → evidence → continue → answer`、Evidence Profile、槽位审计或 raw 回溯；发现新缺口时按具体缺口修正策略。
- 建议、比较与“最优选择”题先拆出对象事实、判断方法、适用条件、候选方案依据；用这些槽位定位资料，不先选方案再搜索支持理由。已经定位的方法论或原始文献候选须按相关性取证，不能因个人档案强命中就提前停止。
- API 首次定位前选择 `discover/read` 时必须返回 `strategy`；`status=drafted` 时 `slots/search_order/stop_conditions` 须为非空列表，说明性 `clues` 可省略或为空列表，给出时仍须为列表，不从其他字段补造；`status=skipped` 时须给出 `reason`。初始空会话被拒后，下次决策仍须提供有效策略并记录；有历史步骤的旧会话不追补策略。工具参数、权限与预算仍按原契约校验。
- 已知API会话ID的接续可先用`query_orchestrate.py inspect --session <sid>`取得历史阅读目录和未决记录，再选择必要证据；正文按`--result N`展开。详见“从已有 API 会话接续”，不重启API循环。

---

## 触发方式

用户对知识库提出问题。

## 检索策略

已确定Source但缺正文时，source-search可用--source-id先限定来源；语义或跨语言措辞缺口可显式选--retrieval hybrid并查看vector_channel覆盖。目录source-outline仍用于明确章节/表图；已有相关Raw地址可直接读。

**Source-first 来源发现（N1）**：查询新收录、尚无 Wiki/Graph 的 academic 材料时，
使用 `wg.py source-search '<词项>'` 或 `source_search(query,domain,topk,source_id="",retrieval="lexical")`，按返回的精确
locator 直接 `read_raw`。它与已有 Wiki/Graph 入口并列，不强制先有 Wiki；片段摘录只是候选。
当前是英文词/中文二元词组的字面召回，中文问英文材料可显式用对应英文术语；
不承诺跨语言语义召回。来源 `pending` 仅指知识整理待处理，不阻止阅读真实 Raw。
private 不使用这一 academic 索引。详见 [Source-first 契约](engineering/source-first-ingestion.md)。

正文搜索无候选时，`next=null`仅表示本次没有直接阅读目标；查看顶层`limitations`及既有
`index_available/issues`，区分无词项、缺索引、校验问题和词面未命中，hybrid再看`vector_channel`。
这不证明全文无相关内容，也不是结束任务的指令；按问题缺口选择进一步检索或已有阅读入口。
工具不自动重试、改词、扩范围或切回目录；hybrid任一路命中后仍给正常阅读建议，不遗留空结果说明。

已知Source但未定位到具体表图或章节时，可用 `wg.py source-outline <source_id> --query 'Table 10'`
（API/DSH为`source_outline`），按原文标签的字面子串查目录；留空列目录，按`next_start_line`接续。
返回标签及所在分片的Raw地址，仍需read_raw核对所需表体、图例和条件；不保证片段涵盖完整表格，
不必遍历全目录，也不把目录视为已读事实。此入口可在没有KU/Wiki及全文索引时使用绑定来源。
空目录仅说明本次扫描没有匹配标题/题注；返回的`next=source_search`及非空查询对应的同源`next_input`
可用于继续查正文。按当前问题选择或调整查询，目录工具不自动补查；词面未命中不等于正文无答案，结果仍须实际读取核对。

**入口范围与发现单位（API）**：当前Source索引位于academic，但已登记材料可为论文或非论文，纯事务资料可只有Source而没有KU。`admin_recall`只覆盖admin Wiki；内容涉及教学管理不意味着存储于admin。按已知存储域选择`domain`，未知时`wiki_recall/hybrid_recall`可留空；hybrid指定teaching/admin/business时仅覆盖该域导航，留空才联合公共导航与academic Source/KU。同一文档的多个问题共用初始发现，读相关入口后按实际缺口补查；独立来源可以批量。此项是API规划指导，不限制现有工具或回退，不保证模型每次只查一路，也不把命中视为事实。

**KU 入口（N2）**：`wg.py ku-search '<主题>'` / `knowledge_search` 召回 Statement 草稿和
原生 Frontier Question，`ku-read <ID>` / `knowledge_read` 返回当前完整表述、论断类型、
未决项和依据地址，并透传 content_role（研究问题/概念定义/方法模型/科学结论，旧 Statement 可为 unspecified）。
Question 保留本库/科学状态及当前回答；source_question_status 仅描述捕获来源已处理/留下该问题，
不等于本库有答案或科学界已解决/仍开放。KU 命中或读取不算 Raw 核验，
直接核验原文须 `read_raw`。查询仅只读，不触发编译或后台维护。当前仅 academic/public 的
词汇检索，已接入 `hybrid_recall` 的 academic/公共混合召回；private 明确拒绝直接使用这些 academic 动作。
详见 [N2 契约](engineering/knowledge-units.md) 与 [N3 联合检索](engineering/unified-retrieval.md)。

**语义执行主体**：Agent 后端由当前宿主 Agent 完成候选判断、证据综合与回答；API 后端由程序控制状态机并调用 API LLM，复杂步骤可在其 harness 内组织 worker 或 sub-agent。下文的“语义执行主体”均依当前后端取值，检索、预算、Evidence Profile 与停止门由两端共享的确定性内核提供。

**结构优先（v9）**：先由 `.scripts/query_graph.py`、索引和 `query_orchestrate.py` 完成意图允许的候选定位、去重和预算控制，再由语义执行主体阅读最小候选上下文、做语义综合和证据充分性判断；逐项区分已读产物与原文核验。ingest 的“先结构、后语义”是生成顺序，query 的对应形式是“先结构化检索、后语义阅读”。

**行政文档自动回退（v6）**：行政问题可先执行编排动作 `admin_recall(query, topk)`。程序先用标题、别名和页面 `Navigation` 做低成本直接召回；直接无候选时自动沿图中主题/事项/版本/人物/部门边扩展。该动作只返回候选页面的 `Navigation`，由语义执行主体筛选后再定向读取正文和 raw。直接召回不足时，语义执行主体继续用 `graph_search`/`graph_neighbors` 或 `admin_recall`，并在续检索中说明缺口与预期收益。当前页面规模下的 Navigation 扫描是轻量兜底；规模扩大后应将其改为持久化倒排索引，避免每次遍历页面。

**跨域统一召回（v7）**：新动作 `wiki_recall(query, domain, topk)` 复用上述流程；`domain` 可为 `academic/admin/teaching/business`，为空表示跨域。`admin_recall` 保留为兼容入口。business 结果标记 `sensitive_review=true`，回答前必须按权限/敏感性复核，不能因召回命中直接扩散合同、财务或个人信息。

**长问题的显式主体**：关注对象明确时，`hybrid_recall`的`query`保留完整问题，另传`subjects`名称数组，至多3项、每项1–160字符；CLI可重复`--subject`。例如比较TDVP与TEBD时分别传入两个名称，条件和关系仍放query。程序在有界窗口中保留主体检索分路，再按现有局部预览的问题覆盖排序；不确定主体则省略，不把泛词或猜测身份作为主体。名称匹配不认证身份，预览不保证条件完整，比较题缺一侧时定向补查。Source/KU每通道最多4次已有搜索，Wiki复用同一次扫描；按实际读到的正文作答。详见[N3契约](engineering/unified-retrieval.md)。

**按用途联合召回（N3）**：关系、解释、探索和研究脉络问题优先调用 `hybrid_recall(query,intent,domain,topk)`。
共享入口复用 Wiki/Graph 导航排名，并纳入 academic 来源、Statement 和 Question，按各路名次融合；
不混加 embedding、词频和图原始分数，不把多路命中当作证据增强。简单事实已有唯一强命中时仍可直达。
按返回的 `kind` 与 `read_action/read_input` 下钻：Source 直接 Raw，KU/Question 读取当前对象并按需回 Raw，
Wiki 读取章节并按需回 Raw。Wiki 无章节脚注时 `source_links` 仅表示文档来源，不能当作章节证据。
`channels` 披露缺失索引和其他路的问题；某一路不可用不等于本库没有材料。查询只读，具体维护经现有受管入口。
private 及其他指定域保持原 Wiki/Graph 范围，不读取 academic Source/KU。预算与状态见 [N3 契约](engineering/unified-retrieval.md)。

`graph_exact` 的实体词抽取保留有辨识力的数学写法（如 `z*`、`|z|`、`Arg z`），并过滤“是什么/怎么算”等疑问词；裸单字母变量不单独扩散。别名命中仍只是导航候选，不替代 Wiki→Raw 证据链。

**Hub Scope 召回**：`wiki_recall` 匹配 page 标题、Navigation 和论文 `## 研究方向定位`，并与图回退结果合并。需要检查论文→Hub 路由时调用只读 `hub_route`；需要审视 Hub Scope、parent 和成员时调用 `hub_inspect`。查询不再读旧 Hub `## 关键词`。

**受限意图（v8）**：语义执行主体提交有限意图 JSON（`need_recall/need_graph/query/domain/topk`），由 `query_orchestrate.py intent_to_plan` 生成白名单动作。意图字段和取值通过校验后执行；召回候选先读 Navigation，再由程序与语义执行主体决定是否读 Content/raw。

查询采用“简单事实强命中即止、复合问题双路融合”的自适应策略：

> **图导航 v5**:检索主路径是 SQLite 图查询(`.scripts/query_graph.py`)。图中每个知识库文件都有代表节点：原件与同 stem locator companion 共用一个 Raw 文档包节点，Wiki page 是独立节点并通过 `来源` 边直连 Raw；人物、概念、Hub 等其他节点主要与 Wiki 相连。关键词/别名/标题用于入口定位，作者、引用、发表、方法、研究方向、参会等关系边用于纵向导航。原 keyword/triples/page-catalog 索引的功能已并入图，不再作为独立主数据源。各层映射:
> - 第一层(图搜索入口):图 `search <term>` 子命令(匹配 nodes 的 title/aliases/abbreviations 等定位字段)
> - 第二层(关系):图 `neighbors <node> --depth 2` / `relations <node> --predicate P` 子命令(关联召回 BFS,沿 edges,按 confidence 排序)
> - Hub 召回:图 `hub_of <page>` 子命令(沿语义谓词边反向,结构性关联,不靠关键词匹配)
> - 第三层(子项目 index):`rg --files` 列目录(局部兜底,图盲区)
>
> **private 物理隔离（v1，2026-08-04）**：私人知识库（健康/玄学）用独立 `private/graph.db`，不在主库聚合清单。查私人数据须显式指定：`query_graph.py search <term> --db private/graph.db`；主库查询（默认 `cross-domain/graph.db`）不覆盖 private，反之亦然。resolve/neighbors 均在各自库内，不跨库。
>
> **硬约束(图只导航，Wiki 桥接 Raw)**:Graph 先定位相关 Wiki page；语义执行主体读取相关 Wiki section，需复核时沿该节 `raw_citations`/脚注精确读取获准的 Raw。若边填写了 locator，可直接用它缩短路径；边没有 locator 是合法状态，不触发错误或警告。`来源` 边用于取得对应 Raw 文档包。图只回答“有关联什么”，事实归属须有已读依据。
>
> **第四层联想触发条件改"图查询无命中"**(图盲区突破层),边界不变(只定位不回答,网络≠raw)。
>
> **反哺**:query 只识别并记录知识缺口，不直接写 wiki 或 graph.db；经用户授权后，另起 `ingest update` 由既有校验流程编译入库。详见下方「反哺（缺口记录 → ingest update）」段。

## private 查询范围

private 是标准 query 的存储范围，不是另一套问答方法。共用 `start → evidence → continue（有缺口时）→ answer`、证据槽位、Raw 回溯与三审停止；范围限制不降低取证要求。个人资料、方法论、典籍或其他原始文献按当前问题共同参与检索，不能只读个人档案后用常识补齐结论。

- 每个阶段传 `route.py --task query --subproject private --query-stage <stage>`，阶段卡给出 scope、数据库、日志与暂存位置。宿主 Agent 持有控制循环；private 路由不继承 `.env` 的公共 API backend。
- 共用入口：`wg.py lookup <term> --subproject private`、`wg.py hybrid-recall <query> --domain private`、`wg.py neighbors <node> --subproject private`、`wg.py read-section <page#section> --subproject private`、`wg.py read-raw <raw#locator> --subproject private`。裸名和追问仍显式带范围；明确的 private 文件路径可被单次工具调用推断，但不代替会话范围。
- Python 调用共用 `query_actions.execute(action, input, subproject="private")` 或 `query_actions.query_scope("private")`。图连接只读，Wiki/Raw/companion 的逻辑路径和物理路径须同域，嵌套动作不能切换范围。private 的 Wiki 与 Graph 联合召回使用同一算法，只选 private 图和目录。
- 所有查询日志和暂存留在 `private/outputs/`；不写公共图、公共日志、缓存或共享会话目录，不进入 clean/GitHub。private 查询默认关闭远程 embedding，采用已有确定性名称/词汇回退；不发送外部搜索、OCR 或语义 API 请求。公共 API orchestrator 的已有会话固定公共范围，模型不能通过 action 参数自行读取 private。
- 复用本会话已核验片段时记录来源与覆盖槽位；新增问题依赖不同前提时重新定位该前提。上一轮建议不能成为本轮的事实证据。
- 五行命理问题在路由时携带 `--query "用户问题"`；`--query-topic auto` 按显式主题词派发。宿主根据上下文识别同主题短句追问，并显式传 `--query-topic metaphysics`，后续阶段沿用；切换问题时重新判断，`--query-topic general` 可覆盖词面命中。主题选择不改变 private 范围。

## private 五行命理问答

适用于 private 模式下的五行、八字、命理、风水及相关器物选择问题。职责是结合自身知识与 private 知识库，给出忠实、在能力范围内的最佳分析和实用建议。沿用标准 query 流程，宿主 Agent 负责理解问题、选择方法、综合判断。

- **认真进入用户的问题框架**：按相关传统理论分析用户真正关心的问题，先给结论，再说明关键理由、适用条件和必要的不确定性。一般文化咨询不把科学验证作为作答前置，也不反复用“缺乏科学依据”替代分析；用户询问科学有效性时直接说明证据状况。
- **综合两类知识**：用库内资料核对个人事实、既有记录及相关典籍，结合自身掌握的理论、流派差异与实践知识完成推理。库内没有现成结论时仍可给出有理由的判断；库外知识与本次推断如实标明，不虚构引文，也不冒称已检索验证。个人事实和声称出自某文献的内容仍须回溯来源。
- **独立判断**：综合命局、旺衰、调候、通根、生克等与当前问题有关的条件，不机械数五行或照搬旧结论。流派有分歧时说明采用哪种思路及其理由；发现旧记录有误时明确指出，避免为了迎合而延续错误。
- **给出可执行选择**：比较或摆放问题在条件足够时明确首选、备选及理由。允许基于传统框架作条件性推荐，清楚区分典籍原意、象征类比与个人推断；不把推断写成典籍定论或保证现实效果。只追问会实质改变判断的缺失信息，其余采用明确假设继续回答。
- **把限制放在恰当位置**：说明真正影响结论的限制，篇幅与风险相称。涉及医疗、投资等重大现实决定时，将传统解释与相应专业证据分开；通常的配色、陈设和文化偏好问题聚焦用户的选择，不添加无关的风险清单。

本节在命理主题的 `start` 和 `answer` 阶段派发；取证阶段保留主题标记。所有私人资料、检索与日志继续遵守 private 隔离规则。

## 全局规则

**deprecated 过滤**:所有层检索结果默认过滤 `status: deprecated` 页面(遗忘策略落地后的对接口)。例外:用户明确询问历史版本/演进过程时,可读取 deprecated 页面,并配合 `superseded_by` 跳转现行版。

共享 `wiki_recall`、`admin_recall`、`hybrid_recall` 在候选排名/top-k 前排除图或已读取 Wiki frontmatter 标为 deprecated 的页面，覆盖图回退与联合召回的所有候选通道。独立 `graph_search`/`query_graph search`/`wg lookup`/`wg abbr` 和 `semantic_search` 也在排名/top-k前按图生命周期过滤废弃页，不增加Wiki全库扫描。用户明确问历史版本时显式传 `include_deprecated: true`，CLI 使用 `--include-deprecated`；`intent: lineage` 不隐式启用。字符串 `false` 不会被当作真值，非法参数拒绝执行。

**发现候选与导航上下文分开**：`node`、`neighbors`、`relations`、`hub_of` 保留历史节点、关系及通往现行邻页的路径，不通过删除历史端点过滤导航图。`material_role=historical_navigation`、`default_page_candidate=false` 和 `version_context.historical_page_paths` 标明旧页不能作为默认材料候选；`eligible_page_paths` 只表示可进一步下钻，不证明材料现行有效。Agent/API `node_resolve` 的身份 resolved 同样不等于页面现行，须检查 version_context。`path_exists` 仅报告连通性；显式 `temporal --at` 按时态事实有效期查询，不按当前节点状态屏蔽旧事实。Wiki召回另报磁盘 page_status 和 superseded_by；图层状态与Wiki生命周期须经受管写入同步，最终事实仍检查Wiki版本并沿精确Raw locator核验。

**token 预算提示(程序预估+语义判断)**:编排层 `query_orchestrate.py` 实计每次读取 token 并累计。当 `token_used > token_budget × 0.7`(budget_warned)时,程序在返回结果里附 `budget_hint`:
- 读 `Content` 时提示:后续候选页建议先读 `Navigation`(~100 tok)判相关再决定是否读 Content,或用锚点 `[[page#slug]]` 读子段
- “某 section 是否必须全文读”由语义执行主体判断，程序供给预算状态
- 预算耗尽(`token_used > token_budget`)则硬停(stop_reason=budget_exhausted),`allowed_next_actions` 收窄为 `[answer]`

原则:降级为摘要/锚点不是放弃层——准确性优先于省 token,仅在预算压力下用摘要替代全文。

**上下文复用(v6,2026-07-27)**:同一 query 内已读 raw/wiki 缓存在会话上下文,后续命中同一文件**不重读**(省 token + 减注意力干扰)。预算翻倍场景的已读页不重读原则推广到日常多跳。复用仅限 in-context;若会话过长早期文件被淘汰,重读合法(非 bug)。

## section 读取(省 token,2026-07-19 新增)

> 候选页确定后,用 `.scripts/read_section.sh <page> <section>` 按 section 截取,而非整文件读取——只把截取段计入 LLM 上下文 token。物理共置(导航与正文同文件)+ 逻辑分离(按段截取),见各 SCHEMA「标准 section 结构」。

**标准两段**(v4,2026-07-25):`## Navigation`(导航概述 80-200 tokens)→ `## Content`(正文)。关系路由走 graph.db 图查询(不再有 md Core Triples 段)。

**读取顺序**:
1. 候选页先读 `Navigation`(导航段,~100 tokens),判断是否相关;涉及关系时查 graph.db neighbors
2. 相关 → 读 `Content`(正文)或按锚点 `[[page#slug]]` 读子段
3. 需核验 → 沿 frontmatter `sources` 下钻 raw
4. 核验证据状态时,需 `[[page#slug]]` 锚点的 → 读对应 section 或 raw

**Raw Locator（2026-08-25）**：统一使用 `python3 .scripts/wg.py read-raw '<path>#<locator>'` 做局部读取。Markdown/TXT 支持标题、`#L12`、`#L12-L18`；非论文 PDF 支持 `#page-3`、`#page-3-5`。工具可以机械扫描文件，但只把 locator 命中的片段送入 LLM；裸路径与 `#全篇` 均拒绝执行，Graph 中的 `#全篇` 仅是文件级 provenance，读取前必须细化 locator。命中片段超过单次上限时也拒绝返回半截内容，调用方须缩小章节、行范围或页码。检索回溯到 Raw 指的是确认事实来源身份，不要求把二进制原件本身送入模型：对于 PDF、Office、表格、图片等 Agent 不便直接读取的二进制格式，受管摄入必须保存同 stem Markdown companion；查询优先读取 companion，并在返回中区分 `source_path`（可引用原件）、`read_path`/`evidence_locator`（实际读取片段），读取投影不取代原件的事实来源身份。读取前机械校验同包 sidecar 的 `raw-companion-v1` 名称和双 SHA-256；明确损坏、缺字段或哈希失配时拒绝把 companion 送入模型，要求受管重建。缺少该字段的旧包标记为 legacy 兼容。分页 companion 的 `## Page N` 与 PDF `#page-N` locator 对应；历史 PDF 尚未补齐 companion 时才允许原生文本层页码读取作为兼容回退。若无可精确读取的原生 locator 且无 companion，则不得标记为已核验。学术论文始终读取 MinerU `paper.md`，不得因 PDF 有文本层而绕过它；回答可以引用程序返回的原始 PDF 路径。

**论文图号引用与视觉证据**：默认引用原 PDF＋Fig./图号，必要时补子图号及已确认页码；正文或图注足以支持的结论继续使用已读 Markdown locator。独立图片资源缺失不要求重 OCR 或补齐全部图片。只有图中视觉细节影响当前结论，或需要展示图片时，才按原 PDF 页序局部查看/提取，并保留原件路径/哈希及图号/位置绑定。论文正文仍读受管解析，不以 PDF 文本层绕过；图注已读不等于曲线/图像已核验，页码和图号不猜测，也不伪造未支持的 `#fig-N` locator。提取到 temp/ 或项目派生目录，依 [PDF 图号契约](engineering/source-first-ingestion.md#pdf-图号引用与按需读取) 执行。

**输出协议试验（API-only）**：`run-api --response-format native` 显式启用原生 `query_plan` 工具决策与直接 Markdown 答案；默认仍为 `json`。复用同一 API 循环、预算、恢复与保存机制，不增加准备作答轮、不隐式退回另一协议。工具参数继续经过本地 schema、阶段和权限校验；原生模式拒绝未知/多工具调用、空答案与截断。正文的明确 `[[Raw路径或locator]]` 提取为引用（可带 `|标签`），继续检查已读范围；缺引用会披露，不把全部已读来源自动算作引用。原生调用不代表服务端 strict schema 已认证，引用通过也不代表语义正确。

**可选编号引用（API-only）**：`run-api --citation-format refs`让模型选择实际成功读过的Raw片段编号，程序将`[[R-编号]]`（可带标签）和citations列表中的编号展开成原locator；JSON/native均可，默认仍为`locators`。仅成功且保留正文、同时进入已读白名单的Raw读取可签发；发现候选和KU等不是Raw证据。正文中的明确引用也参加检查，未知/未读编号或自行拼接的编号子范围不猜测、不补读，保持未核验；普通文字、数字和条件不改写。映射从原会话读取记录派生，最终返回及inspect保留展开结果和citation_resolution；不增加模型调用或独立知识存储。引用地址有效仍不保证它支持该项主张。

**查询额度**：API/DSH使用的shared `query_actions.read_raw`单次最多12000字符；宿主`wg.py read-raw`独立入口保持6000字符，按其错误返回的实际上限选段。完整API查询`run-api`每次决策初始输出上限4000 tokens，沿现有恢复次数处理截断；短结构化任务使用各自额度。累计读取预算及模型轮数保持，按完整任务的实际输入/输出和失败恢复计成本。

**Raw范围超限时**：错误的`read_size`给出当前字符上限与实际长度。显式行范围还提供`suggested_reads`，调用方可选择其中必要的完整行子范围重新读取；这些地址尚非已读证据，不自动执行。最多返回8项子范围/过长单行，`remaining_range`是尚未规划的余段，不能当成可直接读通的承诺；单行已超限时无法靠缩小行数解决。标题、页码、表格与事实锚点暂只披露上限，需调用方定向定位。API共享工具的完整`text`保留建议，短`error`只是摘要；每次后续读取仍重新检查路径、来源绑定和大小，不把分段建议当语义完整性判断。

**API引用范围核验**：已成功读取的文本行／PDF页范围，可引用同一路径、同一定位单位且被单个已读范围完整包含的子范围。例如已读`#L24-L43`可引用`#L26`；不合并跨段，不猜别名或版本。原件裸路径只保留既有精确白名单，不能据此引用未读片段；标题及文本companion页码只作精确匹配。`verified`仅表示引用落在已读范围或受管原件映射内，不保证答案语义正确。

**图片 Raw 停止规则**：文字型图片、表单、截图和可忠实转写的表格在摄入后以“原图 + 源绑定 Markdown companion + sidecar”构成同一个 Raw 来源。普通事实检索命中图片时，默认只用 `read-raw` 读取 companion 的精确 locator；一旦该片段覆盖当前答案槽位即停止，不重新 OCR、不把原图送入视觉模型。只有当前问题依赖版式、空间关系、颜色、图形、印章、签名或手写等视觉语义，相关 OCR 未决项直接影响答案，证据发生冲突，或用户明确要求核对原图时，宿主才可另行进入视觉流程，并须在调用前说明具体缺口。纯照片、示意图或复杂图表没有可充分表达其视觉语义的 companion 时，不得用 OCR 文本假装已经核验。

**Wiki Locator（2026-08-25）**：Wiki 是可重建的阅读导航层，使用稳定 heading slug，不使用 Wiki 行号。调用 `python3 .scripts/wg.py read-section '<wiki-page>.md#<heading-slug>'` 时，程序只返回目标 heading 到下一个同级/更高标题之间的正文，并解析该节实际使用的 `[^rN]` 脚注，返回 `raw_citations`。回答事实时再把这些 Raw locators 交给 `read-raw`；不得因读取 Wiki section 而自动读取整页或整份 Raw。

**可执行章节入口**：`wiki_recall/admin_recall/hybrid_recall`候选中的`read_action/read_input`指向当前页面实际存在的章节；优先使用返回入口，API可通过对应`read_ref`执行。候选和入口仍是导航，按需下钻获准的Raw。裸Wiki地址的错误会列出可用章节；修正section或使用page#section后再读。API记录失败尝试用于去重，但失败不进入已读页面，也不登记Raw证据；不重复提交同一缺参数请求。

**Semantic Address 与 Context Envelope（v10）**：`<wiki-page>#<heading-slug>` 是跨 Wiki/Graph 的正式语义地址。边填写该地址时必须可解析到真实 section；新摄入 section 必须带精确 Raw 脚注，历史缺失由 validator 聚合为迁移 WARN。`wg.py read-section ... --with-context --profile <intent>` 可动态附加受限 Graph neighbors、Hub 和来源局部 gloss；overlay 不回写 Wiki，也不是事实证据。

**防退化**(必守,见 SCHEMA):
- section 名精确匹配(`Navigation`/`Content`),无附加文字
- `read_section.sh` 找不到 section → 非零退出 + 列可用,不静默降级全文
- 过渡期旧页无标准 section 时,脚本报错;agent 显式选择整文件读并知会用户"该页未迁移"(非静默 fallback)

**token 账**(体量大时):候选 50 页 × 正文 3k = 150k;先读导航 50×0.1k=5k + 命中 5 页×3k=15k = 20k,省 ~85%。体量小+候选明确时收益小,可整文件读。

**图数据与检索分工**(v5,2026-08-25):`graph.db` 是节点与关系边的主数据源。`search` 只负责图搜索入口，`neighbors/relations/hub_of` 负责关系导航；关键词是召回信号，不等于图的全部内容。原文复核从相关 Wiki section 的 Raw 脚注回溯；边 locator 若存在可作为捷径，但不要求存在。

摄入报告里的 `graph_delta.query_probes` 只验证新文档 overlay 是否容易被 query 使用，不是事实证据，也不应在回答时引用。需核实原文时沿 Wiki section 的 Raw locator 下钻到获准片段。

**节点语义工具。** 明确名称、缩写或别名先调用 `node_resolve(name,context)`，其内部按 path/alias→label embedding→semantic identity gate 返回 `resolved/ambiguous/unmatched`，不会写图。用户描述概念但不知道名称时调用 `semantic_search(query,scope)`；其结果只能作为相关候选，不能据此认定节点相同。定位 canonical node ID 后再走 `neighbors/relations/hub_of`，按需下钻获准的 Raw。Agent 不调用裸 embedding 或自行解释阈值；embedding 不可用时工具降级到确定性名称和 lexical search。

## 第零层：高频场景前置路由

对以下高频问题类型，跳过索引直接读取对应页面：

| 问题类型 | 识别信号 | 直接读取 |
|----------|---------|----------|
| 实体物件位置 | "放在哪""存放位置""签字表在哪""原件在哪""公章在哪""文件在哪" | `admin/wiki/procedures/重要物品存放位置.md` |
| 办事流程/制度 | "怎么办""流程""审批""三重一大""议事规则" | `admin/wiki/procedures/` 下对应页面 |

判断方法：用户问的是**实体物品的物理位置**还是**电子文档内容**？
- 提到"签字表""原件""公章""证照""合同原件""放在""存放"等 → 实体物件，走前置路由
- 提到"文件内容""方案""报告写了什么" → 电子文档，走正常索引检索

## 简单检索与统计的直接路径

明确作者、名称或字段的枚举/计数，优先在已定位的Wiki/文档子集用`rg`快速取候选，再由宿主判断内容并按必要范围回Raw。作者成果可调用`python3 .scripts/wg.py author-works '<姓名>' --compact`，读取`operations/AUTHOR_WORKS.md`；它复用注册别名，先grep再过滤作者字段，报告重复组、分类提示及覆盖缺口。勿将全文姓名命中（可能只是引文）、文件数、top-k返回数或作者边数当发表总数。已知缺口再定向补查，不默认枚举全部Raw。

有明确、可复用的发现障碍、别名、版本关系或数据纠错时，再按既有授权和受管维护反哺；不为一次计数另建索引，也不将grep结果/派生统计直接当Raw事实。

## 第一层：图搜索入口（search）

> 图 search 是入口定位，不是完整答案。它匹配 nodes 的 title、aliases、abbreviations 等字段；主题关键词和实体名称都可作为搜索词。

用图查询定位节点或页面（`query_graph.py search <term>`）：

- 关键词命中 → 直接读取匹配到的 wiki 页面
- 如果涉及高频主题（青梧/班子会/量子信息/十五五等）→ 读取对应 Hub 页面获取聚合视图（Hub 召回走图 `hub_of <page>`，结构性关联）
- **缩写回查**：缩写已并入 aliases 表（v4），图 search 覆盖；若 search 无命中且查询词像缩写，联想层兜底
- 如果未命中 → 进入第二层

## 第二层：关系检索（图 neighbors/relations）

> graph.db 是关系边唯一源(不再从 md Core Triples 段派生),ingest 增量加边。关系边是导航定位器，不是最终事实答案。

当问题涉及实体间关系时（如"哪些论文用了某方法""某作者与谁合作""某方法属于哪个领域"），用图查询（`query_graph.py`）：

- 关联召回 BFS：`neighbors <node> --depth 2`（沿 edges 遍历,按 confidence 排序,可 `--top-k` 限预算）
- 按谓词过滤：`relations <node> --predicate "提出方法"`（查特定关系类型,predicate 为开放集）
- **命中 hub 节点**：沿 hub↔page 边拿成员清单（不读 hub 正文；见 idea-deltas 4.5/4.7）。成员数 > cutoff=50【初始工程参数】 时走概率采样（见下）

**三层筛（v3,2026-07-25,候选管理；2026-07-27 修订：确定性优先）**：BFS 后候选分层削减,避免对全量采样浪费

> **确定性优先原则**：首轮走确定性 top-k（按 confidence + 度数排序），结果可复现；证据不足时才启动概率采样（embedding softmax 温度）。概率采样记录每次命中/漏掉原因（采样日志），便于调试漏召回。真实查询数据积累后,再调温度和采样策略。
- **层1 · 谓词/谓词族硬过滤（程序,机械,近零成本）**：已知完整谓词时用 `relations --predicate` 精确过滤；按关系类别遍历时使用 `--families` 或 `--profile`
  - `--predicate` 在 SQLite 中使用精确相等，不做前缀匹配。若需覆盖带括号变体，省略该参数，以 `operations/config/graph-schema.yaml` 登记的 predicate family 缩小范围，再按返回谓词的 base predicate 判断
  - 合作查询不使用已退役的 `合作者` 边：先取人物的 `作者` 边定位共同论文/专利，再从这些 junction node 的 `作者` 边得到共同作者
  - 命中预定义表 → 程序硬筛；命中不了（新谓词/混合 query）→ LLM 现判谓词集（B 兜底）
- **分支判断（层1 后候选数 vs cutoff=50【初始工程参数】）**：
  - **候选 ≤ cutoff**：直接进步骤 3c 下钻（不走层2 embedding、不走层3 LLM 确认——谓词过滤已够准,省 token 省 LLM 调用）
  - **候选 > cutoff**：走层2 + 层3（如下）
- **层2 · embedding 采样（程序,仅候选 > cutoff 时触发）**：
  - 节点名 embedding 余弦相似度 → top-50 截断 → softmax(温度 T) → 不重复采样 top-k
  - top-k 动态：按 evidence state 6 分量（C_slot/C_evidence/C_consistency 低→k 大广采,高→k 小精筛）+ 预算 联合定
  - 多轮可回采：visited 集合去重,没采中的下轮 CONTINUE 时从剩余里采
  - embedding 模型：`embedding-3`（复用项目 `.env`）；节点名向量预算缓存按规范化 endpoint + model 隔离，query 向量缓存使用 LRU 500 + TTL 7 天【初始工程参数】
- **层3 · LLM 确认 + 下钻指令合一（仅层2 采样后触发,小集合不跑）**：拿到采样候选（节点名+谓词）,LLM 一次性完成两件事,不分两步：
  1. **语义确认**：判断"这真是合作关系吗",筛掉误采
  2. **下钻指令**：对确认的候选直接给下钻指令（读哪个 raw、重点读哪段）
  - 输出结构化: `[{"node":"...", "read_raw":true, "focus":"作者行/方法段/..."}]`,程序解析后执行读 raw
  - 好处:LLM 状态连续（确认时已理解候选语义,同轮给下钻指令,不切换上下文）+ 省一次 LLM 调用（确认+下钻指令合一）
  - **与小集合路径的分工**：小集合（≤cutoff）下钻是程序机械读 Navigation（无 LLM 介入,省）；大集合（>cutoff）下钻是 LLM 指挥读（有 LLM 介入,准）——两条路径各自最优,不强求对称

问题类型路由：论文方法对比 → `relations --predicate 提出方法/对比方法`；师生关系 → `relations --predicate 指导` 或关系族遍历；合作关系 → `人 → 作者 → 论文/专利 ← 作者 ← 人` 的 junction 路径；agent 记忆/五策略相关 → search 定位实体后 neighbors；RAG/检索/自适应探索相关 → 同上。

- 图返回的边可能带 `source`/`locator`，也可能为空；locator 是可选的局部读取捷径。
- **硬约束**：图边是导航关系而非事实答案。优先读取相邻 Wiki 的目标 section，按需沿该节 Raw 脚注下钻；边 locator 存在时可直接精确读取。
- **Raw 下钻**：论文只读 MinerU `paper.md`；通用文档优先读可原生 locate 的来源，否则读同 stem Markdown companion；非论文且有文本层 PDF 可读取页码 locator。
- 如果命中 → 按 Wiki section → Raw locator 路径核验并综合回答
- 如果未命中 → 进入第三层

## 第三层：子项目索引

读取对应子项目的 `wiki/index.md` 定位相关页面。

- academic 的会议纪要可用"按主题快查"表格加速
- 如果仍未命中 → 告知用户知识库中暂无相关内容

## 混合查询规则

当问题既含实体定位又含关系查询时（如“白生辰的论文用了什么方法”“青梧工作室与哪些人合作”），Wiki 与 Graph 召回可并行融合；Graph 内部的实体解析与关系扩展仍按依赖串联：

1. **先图 search 定位主体实体**(白生辰 → people 页;青梧工作室 → Hub 页)
2. **再图 neighbors/relations 发现关系**（合作查共享产物的双侧 `作者` 边；师生查 `指导`；方法关系查 `提出方法`）
3. 综合两层结果读取目标页面 + 锚点

并行的是两种表示的候选召回，不是 Graph 内部的依赖步骤。融合后先读 semantic address，按需沿该节脚注核验 Raw。

## 第四层：联想层（LLM 参数化知识 + 网络，2026-07-25 v3 合并）

> **触发条件**：图搜索入口与关系导航均无可行动命中，且子项目页面目录也无法提供候选。典型场景：用户问的细节术语未进入图的定位字段或关系网络，如"AKLT 态与 FCS 的关系"这类细节词。
> **定位**：当前规模（≤500 页）的轻量语义层，用 LLM 参数化知识替代 embedding 做语义匹配。与「embedding 语义检索」(远期第五层) 的关系：联想层是当前可用的可解释语义层，embedding 是规模化后的黑盒兜底。
> **最高硬规则**：联想只负责"去哪找"(定位 raw)，不负责"是什么"(事实)。答案引用已读产物或获准原文，缺口如实标明，不用联想或网络结果编答案。

### 执行流程

联想来源合一：capability experience（最多 2-3 条泛化 pattern）+ LLM 参数化知识（训练习得，非本库）+ 网络（可用时补强）。先运行 `.scripts/experience_recall.py recall --capability query --event deadend --context "<查询线索摘要>"`，再由 LLM 参数化知识联想 3-5 词;若对术语陌生(参数化盲区)且网络可用,先网络检索获取术语上下文,再基于网络结果生成联想词。**显式列出召回的经验 ID、联想词及理由**(可审计)。
   - 例：问"AKLT 态与 FCS 的关系" → 联想 [MPS（AKLT 是知名 MPS）、finitely correlated states、parent Hamiltonian、注入性]，理由"AKLT/FCS 是 MPS 理论历史源头"
   - **硬约束**：网络结果 ≠ raw，不可追溯，**绝对不可作为事实来源或引用**；网络只用于"帮 LLM 想出更好的联想词"，离事实隔两层（网络→联想词→raw grep→raw 行号→事实），不可短路

1. **grep raw 定位**：用联想词对候选论文 raw 做**分级 grep**——候选集优先由联想词中的上位概念在 index 定位（子项目/主题目录），逐级扩大子集范围；**全库逐篇 grep 计数排序仅作最后兜底,非默认**（大规模时效率代价高）
2. **定向截取**：命中论文按「section 读取」grep 行号+段截取（禁止头部切片），拿 raw 行号

### 边界与约束

- **联想只定位不回答**：联想词仅用于获准范围内的定位，答案须有已读出处
- **联想依赖参数化知识，有盲区**：LLM 未学过的术语（如 2026 年新概念）联想不出，网络检索不可用时直接诚实说找不到；非结构化保证
- **联想词限量**：3-5 个最相关，过度联想增 grep 噪声
- **可审计**：联想词及理由记入 query-log 的 association 字段，供 LINT 审计联想→命中路径是否合理

### 反哺（缺口记录 → ingest update）

> **时机与边界**：query 完成回答后记录使用反馈与候选缺口，不直接写 wiki、graph.db 或 raw。用户目标已明确包含反哺或知识修复时，按已有授权另起 `ingest update`；普通查询不自动授权更新。由更新流程修改 Wiki，并把 Wiki、Raw 文档包节点及 `Wiki → 来源 → Raw` 与导航关系增量写入 graph.db。
>
> **触发判据（满足任一时记录候选）**：
> 1. **raw 重要事实缺口**：回答所需的重要事实已在可定位 raw 中确认，但对应 wiki 的 Navigation/Content 未覆盖，且 graph 无可用导航关系。
> 2. **稳定导航缺口**：raw 支持可复用的实体—关系，补入后能明显缩短未来同类 query 的定位路径。
>    包括重要事项已在 Wiki 表达、但缺少发现入口，或导航关系错挂、名称残留协议符号等经核实的问题。记录具体来源、目标页面和预期可到达路径；相关线索本身不证明同一身份或事实关系。
> 3. **理解失真**：已回溯 Raw，确认 Wiki 漏掉关键条件、相反观点或未决状态，或把局部观察/待办加强为确定结论；即使已有图导航，也可登记修复候选。
> - **不登记为已核实知识缺口**：低复用或仅服务本次问题的细节；无法稳定归属页面/实体的信息；尚未完成 raw 回溯验证的推测；完全失败而不知道具体遗漏什么。后两类仍可记录为待核实的使用反馈。
>
> **候选内容**：记录 raw 路径与 locator、目标 wiki 页面（已有或待建）、拟补的事实/关系及触发原因；不把未经 `ingest update` 编译和校验的候选视为知识库内容。
> - **仅事实补全**：`ingest update` 更新 wiki；除非其形成稳定导航关系，否则不建 graph 边。
> - **稳定导航关系**：先更新 Wiki，再由既有 graph 流程从已校验产物更新 graph；边 locator 可选，事实引用保存在 Wiki 的 Raw 脚注中。
> - **可审计**：候选记录到 query-log `knowledge_gap` 字段（不写入 `index_enrichment`），供 LINT 审计价值、授权与最终落盘结果。
> - **责任与回放**：摄入负责建立核心发现入口，query 负责补漏而不替代摄入质量。若缺口来自解析、归属或写图缺陷，先修复经证据确认的责任组件，再受管修复确认的数据；更新后回放原查询，核对召回、Wiki→Raw 可达性及误合并风险，不以新增边数验收，不新增关键词索引或独立模型审查。

**使用反馈复用既有日志。** 直接命中、续查、联想与失败都可留下反馈，不以“是否走过联想层”为条件。仅在实际出现困难、收到用户纠正或验证了一条有复用价值的路径时记录，不要求每问评分或额外模型审查。`route`/`probe` 保存实际换词、绕路、空结果和命中路径；`answer_completeness_audit` 可补充用户反馈或已观察到的遗漏、过度确定、分歧丢失，并注明“待核实”或已有 Raw 核查结果。程序路径事实、用户意见和 Agent 判断分别注明，不能互相冒充；未测成本留空。记录仍属于运行反馈，不能作为事实源或直接参与图检索。

**从反馈到修复。** 按影响、重复出现情况和修复成本选择少量候选。先判断是材料缺失、检索入口问题、编译失真，还是知识本身尚未确定；开放问题保留其不确定性。名称扩展可先在查询端处理；明确的来源表达失真经受管更新局部修正；反复出现的编译或校验问题转 build 定位责任组件。候选积压不阻断新摄入，不以用户满意度或重复回答作为真值，不因高频需求覆盖少见解释。

**修复后回放。** 重新执行触发问题，检查证据可达、表述边界与查找负担；涉及名称或身份时，再检查一个邻近但含义不同的问题。新日志注明原问题与修复回执/报告，保留旧记录；只报告实际验证的改善。批量观察中保留少量开放探索问题，避免只优化高频事实问答。

## embedding 应用(v3,2026-07-25 局部引入)

**已引入（局部）**：embedding 用于节点/Hub description 的语义候选、身份门控和 Hub 路由；Source另有显式可选的正文混合检索（见下）；`hybrid_recall` 只将其候选排名作为一路 rank 信号。
- 模型：`embedding-3`（复用项目 `.env`，dim=2048，中英混排）
- 节点名 embedding 预算缓存(graph.db `embeddings` 表,ingest 时算)+ query 向量缓存(LRU 500 + TTL 7 天【初始工程参数】)
- 采样:节点名 + query 向量余弦 → 两阶段(top-k cutoff 截断 + softmax 温度 T)→ 不重复采样

**Source正文语义检索（可选）**：已有source_id时先限定范围，source_search显式传retrieval="hybrid"可在预建Source向量与词汇两路召回后读取Raw；默认lexical不联网。vector_channel披露当前覆盖与失败，缺向量不自动建库，不能以partial认定完整召回。向量窗口仍指回原片段及阅读建议，不生成Wiki/KU或图边，知识整理仍按需。构建与维护见[Source契约](engineering/source-first-ingestion.md#可选正文向量与既有产物的结合)。Wiki section capsule保持即时派生。KU可另用`knowledge_search(..., retrieval="hybrid")`或`wg.py ku-search --retrieval hybrid`补充现有Statement语义发现；默认词汇、Question原生路径与Raw核验要求保持，见[KU契约](engineering/knowledge-units.md#可选-statement-语义发现)。
- 触发判据(满足任一):漏召率上升(月度 >10% 进第三层未命中)/ 规模临界(页面 >500 且图检索召回率下降)
- 引入形态:作第五层兜底,不替代图路由,召回仍需锚点定位 + raw 回溯

**联想层与局部 embedding 的关系**:联想层(第四层,LLM 参数化知识 + 网络)是"图全 miss"时的语义兜底;局部 embedding 是"图有候选但多"时的采样优化。两者不冲突,各管各场景。


## 证据状态与动作协议(v3,2026-07-20,GPT 修正重构)

> **程序不裁决开放语义,但核验客观事实、约束执行过程、要求 LLM 对证据不足作显式说明**。
> 边界:程序管"能不能这样查、证据实际什么状态",不管"你最终怎样理解证据";LLM 可自由理解,但不能虚构证据、无限绕圈、把未知说成已核验。

## 科研代码证据（宿主 Agent）

公共代码/算法/复现 query：宿主用 `wg.py code-library search/context/read`，详细契约按需加载 code-library 能力。
只读、stale 拒读；目录/测试定义不是事实或运行证据，科学主张回 Raw。private/API 首版未开放。

## 最小证据与披露

| 层 | 归属 | 内容 |
|----|------|------|
| **硬执行约束** | 程序 | token/预算、回环上限、已访问动作、重复拦截、无效路径拦截、工具失败显式返回 |
| **证据状态画像 Evidence Profile** | 程序供给(信息,非门控) | 原始证据事实(非语义结论) |
| **语义决策** | LLM(不被质疑) | 够不够、是否继续、如何回答、来源间关系 |

## Evidence Profile(程序只报告可机械确认的事实,不替 LLM 判)

程序返回原始证据事实和规则提示,**不返回"权威充分/时间匹配/证据足够"等语义结论**(防换个名字又变回语义门控):

| 项 | 程序返回(原始事实) | 不替 LLM 判 |
|----|------------------|------------|
| source_presence | sources 字段是否非空、source 数量、source 指针 | 不判"是否足以支持结论" |
| source_types | source_type 值(official-doc/paper/纪要/转述) | 不判"是否对当前问题最权威" |
| version_status | status 值(current/deprecated)+ date + superseded_by | 不判"时间是否匹配用户意图" |
| conflict_markers | related 指向、版本链、未闭合标记 | 不判"是否构成需说明的冲突" |

LLM 据此判:来源是否足够、权威是否适合、时间是否匹配、标记间是否需说明。

## 三种表述姿态(非互斥,可组合)

一个回答常混合多种(如 Q10:路径已核验+主体缺失+机制探索性)。LLM 据 Evidence Profile 为**不同结论**选不同表述姿态:

- **已核验**:证据/权威/时间/冲突状态均满足该结论的任务要求
- **限定性**:部分满足,答案须明确范围和缺口(如"路径目标如此,决策主体本库未记载")
- **探索性**:证据弱,只给线索/假设/"库中未找到"

**诚实边界**:程序为最终回答提供 `required_disclosures`(不可忽略的证据状态和风险提示);LLM 须依查询规范将证据不足显式反映在答案中。**当前 A+ 对检索动作可硬约束,对最终语义表达主要靠规范约束+事后审计**(程序不检查最终措辞,不谎称硬控制)。

## 回环规则

证据缺失**不自动**等于继续检索。区分两种缺:
- 缺,且有明确可能存在的材料 → 可继续查(须提交 gap+candidate+action+expected_gain)
- 缺,且知识库无可行动线索 → 停止并诚实说明(限定性回答)

**每轮追加检索须提交**(程序检查,缺则否决):
- `gap`:具体缺口(如"不知道最终终止决定",非"信息可能还不够")
- `candidate`:明确候选来源(如"2024第一次班子会纪要")
- `candidate_basis`:为何此候选可行(如"Topic Hub 时间线含该页")
- `action`:具体动作(read_section/read_triples 等)
- `section`:具体 section
- `expected_gain`:预期信息增益

**程序只做可机械检查**(不判"是否可能获新信息"——那是语义):
- 目标 action key 是否已访问(重复拦截)
- 是否还有预算
- 是否超回环上限(3 轮)

边界:**LLM 决定为什么继续,程序检查这次继续是否具体、合法、未超预算。**

## 回环计数(程序计,非 LLM 自报)

回环数 = LLM 出检索计划次数 - 1(初始计划不计),由编排层程序计。loop_count >= 3 强制停(hard_stopped)。能验证则验证。

## 高层摘要定位约束(保留)

高层 review/concept 摘要主要视为导航信息,非具体事实最终证据。涉及制度/时间版本/正式决定/因果/争议时,须沿 sources 下钻到底层页面或 raw。全局态势问题可从最高可用导航视图起,已知论文直接进 L1 summary(见 HUB.md)。

## 槽位清单与缺口回检(v5,2026-07-23 重构)

> 解决 pilot 暴露的漏停问题(M1/M3/M4):系统搜到部分证据就判 `sufficient` 停止,遗漏未覆盖槽位。
> v4 问题:槽位一次性声明后不修正,LLM 开局理解最浅时漏声明→少声明→易判 sufficient→误停。
> v5 改进:动态增量槽位(种子模板开局+证据触发修正+停止前元数据锚定审计)+ 三层停止定位(槽位审计=规划检查/答案审计=交付检查/元数据硬约束=程序最终否决)。不增 LLM 调用次数,轻度增 token。

**触发**:决策追溯/制度版本/争议/关系/比较类题(多槽题)。简单事实题(单槽)可不声明,跳过本机制(向后兼容)。

### 第一步:类型种子槽位开局(LLM 做,语义判断 + 模板种子)

- 第一轮检索前,LLM 按题类型从种子模板生成初始槽位清单(暂定,非最终固定标准)
- **种子模板**(按题类型预置,LLM 在种子基础上增删):
  - 制度版本: `[旧版内容, 新版内容, 修改时间, 提出主体, 批准人, 修改原因]`
  - 决策追溯: `[决策内容, 提出时间, 提出主体, 批准人, 执行状态, 终止原因]`
  - 跨文档比较: `[对象A方法, 对象B方法, 对象A解决的问题, 对象B解决的问题, 本质区别]`
  - 争议/冲突: `[观点A, 观点B, 冲突类型, 各自依据, 是否已闭合]`
  - 关系: `[实体A, 实体B, 关系类型, 关系依据]`
- 编排层 `init --slots "槽1,槽2,槽3"` 提交;程序存入 session

### 第二步:每轮增量检查(LLM 做,搭便车不增调用)

- 每次本来就要调 LLM 分析检索结果时,顺带回答:**新证据是否要求新增、合并、修正或取消某个槽位?**
- 无变化返回 `NO_CHANGE`;有变化返回 `SLOT_UPDATE: +新槽 / -取消槽 / =修正槽(附理由)`
- **修改必须由新证据触发**(不能凭空扩充),触发场景:发现新版本 / 发现适用对象不同 / 出现新决策主体 / 出现来源冲突 / 发现新因果环节
- 程序更新 session 中的 slot_checklist,重算缺口

### 第三步:程序回检覆盖(程序做,机械匹配)

- 每轮检索后,LLM 报告已覆盖槽位(`exec --covered "槽1,槽2"`)
- 程序算缺口 = 清单 - 已覆盖,返回给 LLM
- LLM 想判 `sufficient` 时,程序回一句:"声明槽位 N 项,覆盖 M 项,缺失:XXX。剩余预算:XXXX tok"

### 第四步:停止前元数据锚定审计(LLM 做,锚定程序供给的元数据)

- 槽位全覆盖时**不能立即停止**。利用最后一次已有 LLM 调用,增加一句审计:
  > 程序报告的 version_status / source_types / conflict_markers 中,是否有客观事实指向我尚未声明的槽位?(如:发现 deprecated 版本→是否该有「新旧差异」槽;发现多来源→是否该有「来源权威差异」槽;发现冲突标记→是否该有「冲突原因」槽)
- **审计锚定元数据**(非纯自省):LLM 的盲区在声明时和审计时往往是同一个;锚定程序硬供给的元数据,减少「同一个盲区贯穿始终」的风险
- 无遗漏 → 进入答案审计;发现遗漏 → 新增槽位继续检索(走现有回环)

### 第五步:答案审计(LLM 做,交付检查,停止后交付前)

- 槽位审计通过(停止判据满足)后,形成候选答案,再做一次交付检查:
  > 根据已获证据,当前答案是否完整、准确地回应了用户问题?
- 检查项:
  - 所有关键槽位是否体现在答案中(**程序可锚定**:机械检查 covered_slots 关键词是否在答案文本出现)
  - 是否有证据但没写进答案的内容
  - 是否答非所问、逻辑跳跃或前后矛盾(纯语义,LLM 自检)
  - 是否把不确定结论写得过于肯定(**姿态一致性**:程序可锚定——evidence_profile 有 deprecated/conflict 标记但答案未提及→flag)
  - 引用的版本、权威来源和冲突是否处理正确
- **答案审计不是停止判据,是交付检查**。停止判据是证据状态(槽位+元数据)。答案审计有循环性(同构 AutoSearch 的答案自评估),但元数据硬约束在其后兜底

### 第六步:元数据硬约束(程序做,最终否决)

- 即使槽位审计和答案审计均通过,程序仍检查(答案无关,读 frontmatter):
  - 是否有真实来源(source_presence)
  - 是否引用过期版本(version_status=deprecated 但答案未说明)
  - 是否存在未处理冲突(conflict_markers 未闭合)
  - 是否达到预算或回环上限
- 任一未通过 → 程序否决交付,返回具体问题给 LLM 处理

### 三层停止定位(诚实标注,防过度声称)

| 层 | 角色 | 谁主导 | 答案相关性 | 循环性 | 抓什么失败 |
|---|------|--------|-----------|--------|------------|
| 槽位审计(步骤 4①) | 规划检查(该查什么) | LLM + 程序盯缺口 | 部分 | 有,缓解不消除 | 声明了但没覆盖 |
| 答案审计(步骤 4②) | 交付检查(答好了吗) | LLM + 部分程序锚定 | 是 | 有(同构 AutoSearch) | 有证据但没写进答案 |
| 元数据硬约束(步骤 4 机械层) | 最终否决(客观事实) | 程序 | 否 | **无** | 该查但没声明(程序读 frontmatter 兜底) |

**与 Evidence Profile 的关系**:槽位清单是 Evidence Profile 的补充维度——Profile 供给客观证据事实(sources/status/source_type/conflict),槽位清单供给"本题预期要答几个点"。两者合供 LLM 判充分性,程序都不判语义结论。元数据硬约束是程序最终否决层,独立于 LLM 判断。

## stop_reason(诚实边界可追溯, v5 三返回值对齐)

会话结束附 stop_reason(对齐三返回值):
- `FINAL_ANSWER`(`sufficient_complete`):槽位审计+答案审计+元数据硬约束均通过,输出最终答案
- `BOUNDED_ANSWER`(`sufficient_partial`/`no_actionable_candidate`):证据不足且无可行路径,输出限定性答案(须附缺口说明)
- `CONTINUE`:发现新槽位或证据缺口,继续检索(走现有回环,须提交 gap+candidate+expected_gain)
- `budget_exhausted`:预算耗尽
- `loop_limit`:回环上限到
- `tool_failure`:工具失败

**问题类型分流**(步骤 1 判断后,仅决定 Evidence Profile 关注重点,不强制门控档):
- 简单事实:关注 source_presence + source_types
- 关系:关注 source_presence + source_types + 多来源一致性(LLM 自检,非程序)
- 决策追溯/制度版本/争议:关注全画像 + 槽完整性(LLM 自检清单,非程序门控)

## 首轮定位步骤

0. **预算感知**(程序供给):编排层实计 token 并累计,budget_warned(>70%)时返回降级提示,budget_exhausted(>100%)硬停(见全局规则「token 预算提示」)

1. **意图判别**(用类型信号表)→ 输出**证据需求**(决定槽位)+ **单源/多源标志**(驱动步骤 3 读策略:简单事实=单源集1、关系/对比=多源集2+、汇总=开放集N)。按需 read_section 读对应细则

   **类型信号表**:

   | 类型 | 信号关键词 | Evidence Profile 关注点 | 单/多源 | 按需读细则(用 read_section.sh operations/QUERY.md "<section名>") |
   |------|-----------|--------|--------|--------------------------------------------------------------|
   | 简单事实 | "是什么/几年/多少/在哪/谁/列出" | source_presence + source_types | 单源 | 仅本执行步骤够 |
   | 关系 | "什么关系/差异/对比/哪些...相关" | source_presence + source_types + 多来源一致性(LLM 自检) | 多源 | +混合查询规则(若混合) |
   | 决策追溯 | "怎么决定/为什么/过程/依据/谁决定" | 全画像 + 槽完整性(LLM 自检清单) | 多源 | +证据状态与动作协议(含种子模板) |
   | 制度版本 | "vs/相比/版本/演进/新旧/替代" | 全画像 + 槽完整性(LLM 自检清单) | 多源 | +证据状态与动作协议(含种子模板) |
   | 争议 | "是否一致/冲突/矛盾/分歧" | 全画像 + 槽完整性(LLM 自检清单) | 多源 | +证据状态与动作协议(含种子模板) |
   | 权威判断 | "什么类型/什么来源/哪个层级/谁发布/什么状态" | source_types(source_type 识别,程序供给客观可校验) | 单源 | +证据状态与动作协议 |

   **局部读取规则**:判完类型后按"按需读细则"列用 read_section.sh 读对应 section,不必读全文。简单事实只读本执行步骤即可回答

2. **廉价经验探测**(机械,近零 token):对问题术语跑 sub-second grep,返回 hit/miss **事实**(非参数猜测,消除答案泄漏)。结果入 query-log `probe` 字段

   | 探测 | 命令 | 双功能 |
   |---|---|---|
   | 图搜索入口 | `query_graph.py search <term>` | 定位实体/页(查 nodes 的 title/aliases 等字段) |
   | 关系枚举 | `query_graph.py neighbors/relations <node>` | 枚举关联节点/关系集(BFS,见第二层) |
   | 实验回退 | `grep <term> triples-<域>.md`(仅实验脚本/历史材料) | 在图盲区时辅助定位，不作为生产主路径 |

   **探测边界**:生产探测以图(nodes/edges)为主,triples markdown 仅作实验回退。均非遍历型 O(N)。**禁止全库 raw 内容 grep**(内容层定位属步骤 3b/3c 分级 grep)与 **禁止 `rg --files` 全库遍历**(节点定位用图 search)。遍历型 O(N) 用图消灭,非拆分

   **已编译反哺读取**:经 `ingest update` 校验并写入 graph.db 的稳定关系，会在本步 `search`/`neighbors` 中被读取；仅记录的 `knowledge_gap` 候选不参与检索。**默认过滤 status:deprecated**(用户问历史版本时例外)

## 证据下钻步骤

**来源与论证分层**：Raw 可证明某来源写了什么，不自动证明该说法正确。分别识别用户事实、原始文献、现代整理、历史分析及本次推断；方法或适用条件有争议时，沿已定位来源回溯相关原文。整理表不冒充原文，转录完整性与作者归属未核实时保留限制。程序校验路径和 locator，语义执行主体判断来源质量与论证是否成立。

3. **渐进分派**(双重审计控深度,见步骤 4):据步骤 2 探测结果渐进检索,每级证据够就停。**目标是组装相关文件集(非找单个文件)**,集大小由步骤 1 单/多源标志决定

   - **3a 三层筛**(见第二层「三层筛」):层1 谓词过滤 → 分支判断(≤cutoff 直接下钻 / >cutoff 采样+LLM 确认下钻指令)。route 字段记谓词过滤/采样/确认路径(审计防答案泄漏)
    - **3b 下钻执行**(据 3a 路径分支):
      - **小集合路径(候选 ≤ cutoff)**:程序机械读——按候选节点下钻,读 wiki 页 `Navigation` 判相关,相关读 `Content`,raw 源 grep 定位行号截取(禁头部切片);实际证据文本可来自原件的精确 locator 或同源 Markdown companion，引用仍可指向程序确认的原始 Raw 文件；**论文只读 MinerU md，不把 PDF 正文送入模型**
     - **大集合路径(候选 > cutoff)**:程序按 LLM 在层3 给的下钻指令(`[{node, read_raw, focus}]`)执行读 raw——LLM 已确认相关并指定读哪段,程序直接读指定 raw 的指定段
     - **降级 Raw 分级 grep**(产物不充分且原文允许检索时):优先从 Wiki `sources`/`raw_citations` 或 `来源` 边取得 Raw 文档包；可选边 locator 存在时直接使用。来源不足时才分级 grep 逐级扩大，禁默认全库（先已知子集 → 联想限定子集：子项目 raw 目录 / 时间范围 → 逐级扩大，每级命中即停）
   - **3c 联想层**(步骤 2 全 miss 时升级,capability experience + LLM + 网络合一):先运行 `experience_recall.py recall --capability query --event deadend` 获取最多 2-3 条泛化 pattern→参数化联想 3-5 词(+理由);参数化盲区且网络可用时,网络检索补强联想词→grep raw 定位→定向截取。**联想只定位不回答,必须有已读依据**。**硬约束**:网络只帮想联想词,离事实隔两层,绝不可作事实来源。详见「第四层:联想层」

## 续查与停止步骤

关键前提尚未查证且库内存在相关候选时，以该缺口、候选和预期收益进入 `continue`；“暂定”“仅供参考”不替代取证。若已取证仍无法支持方案排序，就交付限定性结论，不用相似性、象征对应或个人直觉补成确定排名。是否存在可行候选及证据是否充分仍由 Agent 判断，程序不模拟该判断。

4. **三审停止**(控升级 + 终止,见「证据状态与动作协议」含槽位清单与缺口回检 v5):

   | 方向 | 审计 | 性质 | 作用 |
   |---|---|---|---|
   | 向上停 ① | 证据充分性(槽位满) | 机械 | 槽位填满→可停升级 |
   | 向上停 ② | 回答完全性(答全) | 语义 | 答案覆盖问题全 scope→可停;①过②不过→重读补综合/重写 |
   | 向下地板 | 可执行且获准的兜底穷尽 | 机械 | 未穷尽不得判证据不足→强制升级 |

   ①② 都过→`FINAL_ANSWER` 进步骤 5;①过②不过→`CONTINUE` 重读/重写;地板到+仍不足→`BOUNDED_ANSWER` 限定性回答。程序只做机械检查(重复/预算/回环上限/槽位缺口回检/元数据硬约束);回答完全性(②)归 LLM。缺口无常规候选时读 `operations/RECOVERY.md` 找替代路径;仍无则直接限定性回答

   **回答完全性审什么**:问题覆盖(多部分都答)、综合完成(关系/对比/影响做了综合非只罗列)、无遗漏(相关集各源视角被采纳)

   **开放汇总特例**(列所有 X,槽位开放不知该几个):主停靠步骤 2 枚举图中相关节点与关系集耗尽;校验靠机械交叉引用——读过页 frontmatter `related:`/`[[wikilink]]` 是否 ⊆ 已召回集合,集外被引页→缺口→补读;LLM 反思"是否遗漏"仅低置信 flag,不硬阻停(防幻觉+不可审计)

**失败扩预算续查(v3,2026-07-25 新增)**:若步骤 4 判 `BOUNDED_ANSWER`(证据不足且无可行路径)且预算未耗尽:
   - 返回用户 tokens 透明信息:已用 tokens / 原预算 / 消耗分布(探测/采样/读页/LLM 各占)
   - 询问用户:是否翻倍 tokens 预算继续查?(立刻问,内存暂留中间状态,方案 A)
   - 用户确认 → 预算 ×2,从断点续查(visited 不重置、已读页不重读、evidence state 快照恢复);stop_reason: `BOUNDED_ANSWER → 用户扩预算 → CONTINUE(预算翻倍)`
   - 用户拒绝或预算已耗尽 → 维持 BOUNDED_ANSWER,诚实返回限定性回答
   - 续查命中后按统一反馈判据记录有价值的路径或缺口；续查仍失败时说明已查范围与限制，可记录待核实的使用困难，不把本次未找到写成全库或领域不存在。

## 交付步骤

5. **综合回答**,使用 `[[wikilinks]]` 引用来源；证据文本来自受管 Markdown companion 时，可引用 `read-raw` 返回的 `source_path` 原件，不必把 companion 冒充独立原始来源
   - **阶段性边界**：综合性、前沿性回答简要说明本次核验的文献范围、回答时间和主要未覆盖部分；单一事实题用具体来源与适用条件表达即可。用户选择摄入的范围、本次检索覆盖与学科知识状态分别说明；本库无命中不能推出科学界无答案，新文献到达也不必然推翻旧结论。
   - **重问与变化**：若任务要求比较旧回答，重新核验相应产物及获准的相关 Raw，说明哪些判断保持、补充、加强、限定、反驳或暂不能判；旧答案只作比较对象，不作事实源。已登记 Frontier Question 的版本与刷新沿现有入口处理；普通 query 不自动建立长期追踪或重算所有历史答案。最终表述由语义执行主体遵守本规范，程序不硬判语义覆盖完整。
   - 建议与比较须区分已核验事实、来源观点、适用前提和本次推断；说明来源支持到哪一步，不将材料/颜色/名称的类比直接升级为个体效果或最优排名。
   - 对关键声明,用锚点链接精确定位:`[[papers/论文X#mpe-definition]]`
   - **诚实标注未确认部分**:若证据状态不完整,回答须区分已确认结论与未确认部分,明确缺失的是信息/证据/权威来源/有效版本/冲突解释中的哪类,禁止将尚未验证内容表述为事实
   - **多源综合**:跨源一致性/冲突检测,显式标注冲突,禁静默合并

6. **回答后反哺判断**：按「反哺（缺口记录 → ingest update）」将使用困难记入既有日志，仅将经 Raw 核实、可复用的事实或导航缺口记入 `knowledge_gap`，不以关键词出现触发写入。候选注明来源 locator、目标页面和预期发现路径；摄入解析或归属缺陷先修责任组件。query 不直接写 wiki 或 graph.db；已有授权时另起 `ingest update` 修复确认数据，校验后回放原查询，检查正确召回及 Wiki→Raw 可达性；普通查询只记录候选。

7. **查询日志**(v4,2026-07-23 动态检索流程落地):查询完成后追加一行 JSONL 到 `academic/wiki/outputs/query-log.jsonl`(或对应子项目 `*/outputs/`),字段对齐 testbed `trace-format.md`:
   - 必填:`ts`(时间戳)、`query`(查询)、`pages_read`、`evidence_profile`(程序供给的原始证据事实)、`stop_reason`(sufficient/no_actionable_candidate/budget_exhausted/loop_limit/tool_failure/model_error；model_error用于API模型调用或决策输出失败，不表示证据不足或已完成回答)、`decision`(回答/停止)、`tokens_est`/`tokens_actual`、`loop_count`
   - **v4 新增(动态流程审计)**:`probe`(步骤 2 探测结果,hit/miss 事实)、`route`(步骤 3a 排序信号+分派路径,审计路由是否信号驱动防答案泄漏)、`routing_cost`(步骤 2+3a 开销,近零 token,与 retrieval_cost 分列)、`answer_completeness_audit`(步骤 4 ②回答完全性审计结果,LLM 判)
   - **保留程序侧**:`evidence_profile`(source_presence/source_types/version_status/conflict_markers,客观事实)、`required_disclosures`(证据不足提示)、`loop_count`(程序计,非 LLM 自报)、`slot_checklist`/`covered_slots`/`slot_gaps`(v5:含种子模板开局+增量修正轨迹)、`slot_updates`(v5 新增,每轮 SLOT_UPDATE/NO_CHANGE 记录)、`answer_audit_flags`(v5 新增,程序锚定的答案审计 flag:槽位关键词缺失/姿态不一致)、`knowledge_gap`(反哺候选记录；实际落盘由后续 ingest update 另行审计)
   - **用途**:供 LINT 审计证据状态是否属实(程序读 frontmatter 客观,非判语义)、回环计数是否超限、stop_reason 与回答是否一致、`route` 是否信号驱动(防答案泄漏)、`probe` 是否真实

## 关系查询示例

| 用户问题 | 查询策略 |
|----------|----------|
| "矩阵乘积纠缠是什么" | 图搜索入口 → 读取概念页 |
| "哪些论文用了矩阵乘积态" | 图关系导航（提出方法 + 对比方法）→ 读取论文摘要页 |
| "张量网络和量子机器学习有什么关系" | 图关系导航（属于领域 + 应用于）→ 读取概念页 |
| "王XX和哪些人有合作" | 图关系导航（`王XX → 作者 → 共享论文/专利 ← 作者 ← 合作者`）→ 读取共享产物与 people 页 |
| "十五五规划中关于量子信息的内容" | 图搜索入口 → Hub 关系导航 → 读取政策 + 学术页面 |
| "专家签字表放在哪了" | **前置路由** → 直接读取 `procedures/重要物品存放位置.md` |
| "公章在哪" | **前置路由** → 直接读取 `procedures/重要物品存放位置.md` |
