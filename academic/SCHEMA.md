# academic/ — 页面类型与摄入规范

> 摄入前先读 `operations/INGEST.md`。模板和惯例见 `operations/` 下对应文件。

---

## Raw 目录与论文包

| 目录 | 存什么 | 说明 |
|------|--------|------|
| `raw/works/papers/` | 自己的论文包 | 每篇一个 `<paper-id>/` 目录 |
| `raw/works/books/` | 专著、教材 | 保留原件及受管文本层 |
| `raw/works/patents/` | 专利及证书 | 证书类 PDF 原样归档 |
| `raw/works/software/` | 软著(md + 证书 PDF) | 同上 |
| `raw/works/editorials/` | 自有专题导言、editorial、观点文章 | 非论文通用文档类型为 `editorial` |
| `raw/works/proceedings/` | 会议书、会议卷 | |
| `raw/references/` | 他人参考论文包 | 与自己成果隔离；每篇一个 `<paper-id>/` 目录 |
| `raw/reference-documents/` | 学术参考文档（非论文） | 报告、说明、资料汇编等；类型为 `academic-reference`，不得与他人论文混放 |
| `raw/conferences/` | 学术会议事务记录与会议纪要 | 类型为 `conference-summary`；人工整理稿保持 `official-doc/high`，语音转写另按来源降级 |
| `raw/sources/S-<24hex>/` | 显式 source-first 原件与版本化解析 | 与书目脱钩，受管 source 事务写入，不要求 Wiki/Graph 前置产物 |

Source-first 的 `academic/sources/S-*.json` 保存来源/解析/接收日志及待办回执，
`academic/sources/index.sqlite` 是可重建的全文检索投影，不是事实关系图。
S-ID 表示不可变文件字节版本；同字节复用，不同版本不自动合并。
`source_ready` 与旧 `completed` 分开，当前 title 来自未核验文件名；
`knowledge_policy=optional|source_only` 记录整理意图，显式 `--knowledge none` 的新来源
为 `knowledge_status=not_required`，仍可检索；默认 skip 暂缓执行，不等于没有知识。
纯事务文档不要求 KU，混合材料按复用价值选择；既有知识不会被 none 撤销。
详见 [Source-first 契约](../operations/engineering/source-first-ingestion.md)。下述论文包命名和 Wiki schema 继续适用于旧路径。

**论文包命名**：每篇论文使用 `<paper-id>/` 目录，包含规范化的 `paper.pdf`、MinerU 文本层 `paper.md`、锁定书目的 `source.yaml` 与提取元数据。`paper-id` 采用稳定的 `author-year-slug`；Wiki `sources` 指向包内 `paper.md`。

## KU 与原生 Question（N2）

`knowledge/units/KU-<24hex>.md` 保存 `knowledge-unit-v1` Statement：frontmatter 包含稳定 ID、
title、revision、`status=draft`、`origin_kind`、`claim_mode`、可选 `content_role`、evidence、unresolved 及变更回执，
正文保存一个完整可复用定义、方法或结论及必要条件。Statement 的 content_role 可为
`concept_definition/method_model/scientific_finding/unspecified`，旧记录读取为 unspecified，不强制回填。
`knowledge/history/<KU-ID>/<revision>.md` 保留旧版；
`knowledge/index.sqlite` 仅为可重建词汇索引。完整来源哈希、解析版本、精确 Raw 行和片段哈希由程序生成。
修订保留 ID，重新评估支持片段；哈希校验不证明科学结论正确。

Question 继续使用 `frontier/questions/Q-*.md`，当前回答/认识状态/历史以原生记录为准。
读取角色固定为 `research_question`；可选 `source_question_status=addressed/left_open/unspecified`
仅描述捕获来源中的问题处境，不改变 `kb_state/scientific_state`。四类用途按价值选择，无逐篇配额。
KU 接口统一读取，不在 knowledge 目录另建 Question 副本。KU 是来源约束下的解释性产物，
不替代 Raw，不向 `graph.db` 写未经对应图流程处理的关系。命令与协议见
[N2 契约](../operations/engineering/knowledge-units.md)。


## 页面类型

| 页面类型 | type 值 | 存储位置 | 说明 |
|----------|---------|----------|------|
| 概念页 | `concept` | `wiki/concepts/` | 方法论、理论框架、核心概念 |
| 论文摘要 | `paper-summary` | `wiki/papers/` | 每篇摄入论文一页（模板见 `operations/templates/paper-summary.md`） |
| 人物 | `people` | `wiki/authors/` | 研究者、团队成员、参会者、被提及者（目录名 historical 保留） |
| 对比分析 | `comparison` | `wiki/comparisons/` | 方法对比、模型对比 |
| 文献综述 | `review` | `wiki/reviews/` | 按主题组织的综述 |
| 审稿写作指南 | `review-guide` | `wiki/review-guides/` | 审稿意见范文、风格指南、审稿模板 |
| 网页资料 | `web-reference` | `wiki/web-references/` | 网页来源的学术参考资料 |
| 专题导言 | `editorial` | `wiki/editorials/` | 对应新摄入 `raw/works/editorials/`；仅强信号可自动分类 |
| 学术参考文档 | `academic-reference` | `wiki/references/` | 对应新摄入 `raw/reference-documents/`，不表示论文摘要 |
| 会议纪要 | `conference-summary` | `wiki/conferences/` | 学术会议、研讨会记录（命名见 `operations/shared-conventions.md`） |
| 研究讨论 | `discussion` | `wiki/discussions/` | 已归档的学术讨论整理稿 |
| 科研项目 | `research-project` | `wiki/<项目目录>/` | 科研项目协议书、任务书、工作计划、项目总览（按项目建子目录，如 `wiki/中科大科研项目/`） |

`academic` 非论文摄入不得回退到 `admin`。自动分类接受专题导言、特邀编辑、本期专题等强 editorial 信号，以及文件名同时含会议实体词与信息整理、记录、总结、议程、通知、安排等事务记录词的 `conference-summary` 强信号；其余文档返回 `classification_required`，由调用方显式选择 `editorial`、`academic-reference` 或 `conference-summary` 后再进入事务。存量误存 Raw 保持原位，只能通过单独迁移计划调整 Wiki/图归属。


### 学术报告 PPT

学术报告使用 `academic-reference`，原件与同名忠实 Markdown 存入受管 `raw/reference-documents/`。Wiki 组织题目、报告人/单位、主会议、报告日期/地点、主题摘要和页码导航；未知字段留空，会议宣传页另记“提及活动”。不要按文件扩展名视为论文或会议纪要，不把报告日期充当源文件日期。新摄入视觉识读经独立 API，宿主消费文字；模板收藏在报告归档后另行执行。

### people 页定位

people 页是**人物节点**，page 即节点（不分两个）。核心功能是「人→论文/关系」入口。普通页保持轻量导航；用于成果评价的重点人物可增加经来源核实的资历摘要，仍由 Raw 承担事实依据，不建立第二套独立人物事实库。

**建 page 条件**：与知识库用户（张明远）共同署名过至少一篇论文的人物，必须建立极简 people page；这是用户科研网络的一级人物，不受论文数量限制。其他人物只有在有个人属性信息需写入（师生关系、研究方向、单位、昵称反查等）时才建 people page，否则仅建 entity 节点（无页，靠知识边连网络）。

**跨域统一（2026-08-25）**：人物在 graph 中是跨域实体，**people 页统一归 `academic/wiki/authors/`，不按来源域分**。来源为 admin（人事新闻、政策提及）的人物也建在 academic 下；对应 Wiki/profile 页通过 `来源` 边直连 Raw 文档包，人物、引用等导航关系主要连接 Wiki page，不在 admin 域另建独立 people 节点（避免同一人裂为两个节点需事后 merge）。admin 的 `profile` 类型仅用于纯行政档案摘要（简历、聘书），作为资料页而非人物图节点。

**人≠作者角色**：people 可为论文作者、参会者、被提及者。无 people page 时仅 entity 节点，等积累属性信息后再升级建 page。


**无 page 人物治理**：无 page 人物在 graph.db 中保留为 `type: entity, entity_subtype: person`，只允许来自作者行、参与者行或明确人物关系；偶然提及不建人物节点。`person-entity` 活跃软上限为 2000，1600 触发治理预警，达到 2000 后低优先级候选进入 `cross-domain/outputs/people-pending.yaml`；共同作者、用户明确要求或明确高价值关系不阻断。`citation-only` 不计入人物数量。

**两种深度共存**（深度由来源决定，不强求统一）：
- **论文 people 页**（references 论文涉及的高频人物）：极简指针。信息从论文作者行直接提取，不深挖师生/职称/同名核实。每页含：frontmatter(name/institution/papers/related) + Navigation(一句话定位+论文簇) + Content(基本信息表+收录论文)；关系边在 graph.db(作者/就读/所属)。末尾标注「检索辅助定位，未做独立核实」。
- **纪要 people 页**（会议纪要涉及的团队成员）：含师生关系/研究进展，有纪要 raw 支撑，可较深。
- **重点人物资历页**（用户指定或 paper-impact 筛选需要）：记录稳定身份标识、研究方向、来源可核实的机构与任职、奖项、院士、学会 Fellow，注明事实日期和来源。先经受管摄入归档官方资料，再在巩固阶段创建/补充同一 people 页。可使用 `impact_profile` frontmatter 供 paper-impact 复用，字段协议见 `operations/PAPER_IMPACT.md`；正文事实仍须精确 Raw 脚注。没有可靠依据的字段留空，不因建页补造荣誉。

**人物画像（Hub 导航信号）**：People page 可有一节 `## 人物画像`，只写一句可 locate 的语义定位。研究人员写“研究对象 + 问题 + 方法”，行政人员写“职责 + 服务范围”，学生写“学习/研究阶段 + 关注方向”，其他人员按其实际角色写与导航有关的活动范围。人物画像不以“从事研究”为硬门槛；但只有存在该节的 People page 才直接参与 Hub 动力学。没有页面的 `entity_subtype: person` 和没有人物画像的页面均静默不参与，不产生 ERROR/WARN，也不得用姓名 embedding 代替。

**同名核实原则**：people 页服务于检索路标，同名不深究——路标写错大不了多读两篇 raw 验证，不伤事实层。区分不了的合并并标 `confidence: medium`，不纠结。事实层始终靠 raw 回溯，people 页本身不承担事实声明。

上述宽松原则仅适用于普通检索路标。用于身份资历和申报表述时，须用稳定 ID/ORCID、机构主页及论文身份消歧；无法确认同一人的资历不能合并或用于排序事实。普通导航页的“未独立核实”内容不自动成为已验证资历。

**建设时机**：共同作者（与张明远共同署名至少一篇）全部建页；非共同作者仍按个人属性、研究网络重要性或用户明确要求决定。批量建时用极简指针，单个页面只从论文作者行提取，不补充未经 raw 支撑的履历。

> **目录名 historical**：物理目录仍为 `wiki/authors/`（历史命名），type 值已改为 `people`。后续可按需重命名目录。

**编码/巩固产物归属**:写入分两阶段——
- **编码阶段**产出来源摘要页(paper-summary/政策摘要/会议纪要等),忠实于 raw,不跨文档抽象;
- **巩固阶段**产出概念页/作者页/对比页 + index/graph.db 边/Topic Hub,提炼抽象形成知识网络。详见 `operations/INGEST.md`「创建模式 — 执行步骤」。

## Frontmatter 模板

```yaml
---
title: "页面标题"
type: concept | paper-summary | people | comparison | review | review-guide | conference-summary | discussion | research-project
sources:
  - academic/raw/references/<paper-id>/paper.md
source_type: official-doc | speech-recognition | ocr | web | discussion
date: YYYY-MM-DD          # 会议纪要自动从路径提取
authors: ["作者A", "作者B"]   # (2026-07-23 新增) 完整作者列表,从 raw 作者行忠实提取(见 INGEST),review/group/专利类页面可省略
doi: "10.1234/example"     # paper-summary 可选，仅回填已核定论文自身标识
arxiv_id: "2101.12345v2"  # 可选，保留来源给出的版本，未知不补
confidence: high | medium | low
# (v4,2026-07-25 主数据化) tags/keywords/aliases/abbreviations 字段已删:
#   tags/keywords → 功能被 graph.db 邻接节点覆盖
#   aliases/abbreviations → 并入 graph.db aliases 表(ingest 时 graph_ingest 层1机械抽取自动补)
created: YYYY-MM-DD
updated: YYYY-MM-DD
status: current | deprecated | active | completed | draft   # 默认 current;版本演进时旧版标 deprecated(配合 superseded_by);项目/会议沿用 active|completed
superseded_by: "[[新版页面]]"   # 仅 status: deprecated 时填,指向替代页面
related:
  - "[[concepts/相关概念]]"
  - "[[authors/相关作者]]"
  - "[[conferences/相关会议]]"
---
```

## status 与 version 演进取值规则

`status` 标记页面版本状态,支持版本演进管理(更新策略三级分级落地):

| status | 含义 | 适用场景 |
|--------|------|---------|
| `current` | 现行版本(默认) | 所有页面默认值 |
| `active` | 进行中 | 科研项目/会议纪要(项目状态) |
| `completed` | 已完成 | 科研项目结题(项目状态) |
| `draft` | 草稿 | 未定稿页面 |
| `deprecated` | 已废止 | 版本演进时旧版标记,配合 `superseded_by` 指向新版 |

**版本演进处理**(详见 `operations/INGEST.md` 冲突处理分支):新旧内容都合法时(如政策更新、论文修订),旧页标 `deprecated` + 填 `superseded_by`,新建 current 页,Hub 时间线串联。`deprecated` ≠ 删除(与遗忘策略一致,降级非删除,保留可追溯)。

## source_type 与 confidence 取值规则

`source_type` 标记 raw 来源类型，`confidence` 反映**来源可靠性**（非 LLM 主观自信度），两者协同：

| source_type | 来源示例 | 默认 confidence |
|-------------|---------|----------------|
| `official-doc` | .pdf/.docx/.doc 正式文档、论文、政策文件 | high |
| `speech-recognition` | .txt 语音识别纪要（会议、讨论录音转写） | medium |
| `ocr` | 图片 OCR 提取文本 | medium |
| `web` | 网页资料 | medium（默认）；官方/权威站点→high，论坛/自媒体→low |
| `discussion` | 与 AI 协作讨论的整理稿 | medium |
| `user-assertion` | 用户申明事实（"添加事实：X" 累积到 `cross-domain/raw/facts/user-assertions.md`，见 `operations/INBOX.md`） | medium |

**speech-recognition 来源的特殊处理：**

- 默认 `confidence: medium`，关键实体（人名/术语/数字）需交叉验证才升 high
- 语音识别常见错误：人名同音字（张岩→张延）、术语错（纠缠熵→纠缠商）、断句错
- Lint 时与 `wiki/authors/` 交叉核对纪要提到的人名，不匹配的标记可疑
- graph.db 中来自 SR 来源的边 `is_sr=1`，Query 时向用户说明"此关系来自语音识别纪要，专有名词可能有误"

**判定规则：** sources 字段含 `.txt` 且文件位于 `conferences/` 或 `discussions/` 目录 → `source_type: speech-recognition`。

**web 来源 confidence 分层（按来源权威性，非内容准确性）：**

- `high`：官方机构站点（政府 .gov、学校 .edu）、期刊/出版社官网、权威学术数据库（arXiv、DOI 解析页）、官方文档与 API 文档
- `medium`：默认；知名媒体、行业站点、二次转述但原始来源可追溯
- `low`：论坛、自媒体（公众号、知乎专栏、博客）、匿名或不可追溯来源

判定的是**来源可靠性**：公众号解读即使内容准确，来源仍 medium/low；真正 high 的是原始官方页面。confidence 影响查询时的信息姿态（high 可直接陈述，medium 须注明来源，low 须提示"据自媒体，待核实"）。raw md 头部字段规范见 `operations/shared-conventions.md`「网页资料 raw 格式」。

---

## PDF 论文提取层

论文摄入统一以 `paper.md` 作为可定位文本层，以同包 `paper.pdf` 作为原始凭据。inbox PDF 由 `ingest_paper.py` 在事务暂存区调用 `.scripts/extractor.py`，校验通过后把 `paper.pdf`、`paper.md`、`source.yaml` 和提取元数据一起提交到最终论文包。已归档论文的语义重编译走 `re_ingest.py`，复用现有 `paper.md`。

默认提取使用 MinerU；配置可用时允许回落 BLSC OCR。Docling/PyMuPDF 属显式低档选择，需通过 `--engine` 指定。提取器记录实际引擎和质量状态，摄入器在落位前检查 `paper.pdf` 与 `paper.md` 齐备。对已归档同源论文重新提取属于 Raw 红线的受管例外，须保留原位置并记录日志。

论文 `sources` 使用仓库相对路径：本人论文为 `academic/raw/works/papers/<paper-id>/paper.md`，他人论文为 `academic/raw/references/<paper-id>/paper.md`。`synology://` 仅用于确实跨项目的来源。

---

## 标准 section 结构

> wiki 内容页正文统一 section 结构,支持 **section-level retrieval**(只把指定段送入 LLM 上下文以省 token,而非整文件读取)。工具:`.scripts/read_section.sh <page> <section>`;查询规则见 `operations/QUERY.md`「section 读取」。设计原则:**物理共置 + 逻辑分离**——导航与正文同文件(单一事实源,防漂移),LLM 用脚本按段截取(只把截取段计入上下文 token)。
>
> **术语说明(命名理由)**:导航段命名 `## Navigation` 而非 `## Abstract`,是为消除与页面类型 `paper-summary`/`meeting-summary`(整页忠实摘要)的摘要歧义——Navigation 是页面内导航段(供省 token 的 section retrieval 读取),paper-summary 是整页类型,两者是段 vs 页关系。中文描述用导航概述不用导航摘要,同理。

### 两个标准 section(顺序固定,所有内容页必备)

| section | 用途 | 预算 |
|---------|------|------|
| `## Navigation` | 导航概述:页面解决什么问题 / 核心结论(2-4 句),自足但不承担证明责任 | 80-200 tokens |
| `## Content` | 正文,原有内容(子标题降为 `###`,如 `### 一、问题与动机`) | - |

> `sources` 不另设段,留 frontmatter(已有字段,单一事实源,防双份漂移)。

### 防退化规则(必守)

1. section 名精确匹配(`Navigation` / `Content`,大小写敏感,标题无附加文字)
2. 同级 `##` section 不重名
3. 代码块内禁止写 `##` 标题(避免 `read_section.sh` 误解析)
4. `read_section.sh` 找不到 section → 非零退出 + 列出可用 section,不静默降级全文
5. 截取失败绝不 fallback 整文件读取(否则 section retrieval 失效,退回"全文豪华套餐")

## 关键声明锚点

正文关键声明可加锚点标记 `{:#<slug>}`,支持段落级精确引用(`[[page#slug]]`),是证据保持与可回溯原则的落地手段。

- **语法**:声明行末尾加 `{:#kebab-case-slug}`,如 `## 一、TT 分解研究 {:#wang-qianran}`、`### 1.1 代码优化 {:#code-optimization}`
- **slug 规则**:kebab-case 英文,语义化(人名/术语/方法名),不与页面文件名重复(页面本身已可引用)
- **何时加**:关键结论/核心方法/重要数字/需被其他页面精确回溯的声明。非每段必加,按回溯价值选加
- **查询使用**:`[[papers/foo#self-attention]]` 锚点引用只取锚点所在段,支持 section retrieval 级省 token
- **现状**:全库已用 370 个锚点(academic/wiki/conferences、admin/wiki/meetings 等),惯例稳定

## graph.db 边写作约束（v4，2026-07-25 主数据化）

- 只保留导航级关系(提出 / 解决 / 对比于 / 属于 / 引用 / 采用方法 等谓词,见 graph.db edges)
- 不塞整页所有事实(实验数字 / 细节结论 / 限制条件留 `## Content`)
- 边只在 graph.db(主数据化,不再有 md Core Triples 段);ingest 时 graph_ingest 增量加边,graph_dump 人读

**学术建边核心导航判据**：graph 只提取核心导航，不存内容。导航关系（进图）回答谁/什么/在哪/属于什么/涉及什么；事实内容（留 `## Content`）回答怎么样/为什么/多少/什么逻辑。关系进图、数值不进图（对比关系有导航价值时只建导航边，如 `论文→对比方法→VMC`，数值留 wiki）。

**进图（核心导航）**：作者、期刊、单位、研究方向 Hub，以及有明确语义关系的概念/方法节点。

**不进图（留 wiki Content）**：实验数值、方法技术细节、证明逻辑、对比数值、背景叙述

**数量提示**：概念边数量只用于人工检查是否堆砌，不触发 Hub 归属、分裂或摄入阻断。

## 研究方向定位与 Hub Scope

论文 Wiki 必须有 `## 研究方向定位`，只写一句「研究对象 + 核心问题 + 方法或场景」，并引用 MinerU `paper.md` 的精确 locator。该句是程序路由信号，不写 Hub 名或分类结论。

active 研究方向 Hub 以稳定 path、简短 title 和必填 `## Scope` 定义身份。程序对 direction profile 与 Scope 做 embedding 候选召回；top-1 同时通过 threshold 和 margin 才建 `论文 Wiki → 主要研究 → Hub`，边 locator 指向研究方向定位句。歧义或 embedding 不可用时只返回候选，不写边、不报摄入 ERROR/WARN。

Hub 同时是 keyword、proposition、People page 等普通节点形成的可重叠动态群落。keyword 使用 `title + description`，proposition 使用 canonical statement，People 使用可 locate 的人物画像。程序结合 Scope 相似性、同类成员原型与图邻接 affinity，幂等维护 `普通节点 → 聚类于 → Hub` 派生边；一个节点可属于多个 Hub。新加入和保留使用不同阈值以防抖动，embedding 不可用时保留旧边。

概念/方法仍用 `研究基础`/`核心方法`/`对比方法` 等明确谓词连论文；套不上时不建事实边，不用「研究关键词」兜底。arXiv 方向只初始化根 Scope，不永久定义成员。新摄入不写 Hub seeds、`## 关键词` 或 catch-all 队列。未归类、歧义和动力学候选都是正常状态，不产生摄入 ERROR/WARN。Hub create/split/merge 只由主 Agent 确认，详见 `operations/HUB.md`。


## 关系级元数据

每条三元组可带**行内方括号 edge confidence** + 花括号来源元数据。两层正交:

```
- 主体 → 谓词 → 客体 [可追溯|推断|存疑] [SR] {authority: ...; temporal: ...}（来源：raw 路径#段落）
```

- **edge confidence(方括号,关系性质,2026-07-25 v3 重构)**:关系如何产生——`[可追溯]`(单篇 raw 直述,来源精确到段落,默认)/`[推断]`(跨篇推断或 LLM 拼接,含反哺产物)/`[存疑]`(低置信待审,失败显性化)。**独立判断,不继承页面级 confidence**(页面级 confidence 是来源可靠性 high/medium/low,边级是关系性质,正交两维)。摄入提取默认 `[可追溯]`,推断时显式标 `[推断]`。
- **[SR] 标记**:来自 `source_type: speech-recognition` 来源的三元组,与 edge confidence 共存(格式:`[可追溯] [SR]`)。从 authority 自动派生(替代手工标),不丢。
- **authority**(花括号):关系来源权威性(同 `source_type` 取值)
- **temporal**(花括号):关系时间有效性(current / deprecated / version:年份)

**默认继承**(减少标注量):花括号不标时从页面 frontmatter 继承:
- authority = 页面 `source_type`(用于 [SR] 派生)
- temporal = 页面 `status`
- **edge confidence 不继承**(独立判断,默认 `[可追溯]`)

**命题的确定程度**：上述 confidence 不是命题为真的概率。原文明确表达的猜想或预期可以作为 `[可追溯]` 的来源陈述，但完整命题与 Wiki 正文须保留“作者猜想/预期”、适用条件和否定，不得改成确定事实。谓词仍表达关系类型，不拼接“或许/应该/大概”作为确定性等级；这些词须按原文区分推测、规范要求和数值近似。原文无依据或模型自身未能核实，不等于作者提出了一个猜想。

**显式标注时机**:edge confidence 在关系为推断/存疑时显式标(默认可追溯可省);花括号仅在关系与页面级不一致时标。

**主数据化**(v4,2026-07-25):graph.db 是边唯一源(不再从 md Core Triples 段派生);edge confidence 存图 edges 表 `confidence` 字段;`[SR]` 从页面 source_type 派生。ingest 时 `graph_ingest.py` 增量加边,`graph_dump.py` 人读,`graph_build.py` 已废弃删除。

**与 Evidence Profile 的协同**:source_types/version_status/conflict_markers 可从关系级元数据判定(精度高于页面级推断);多来源一致性由 LLM 自检(非程序判定)。
edge confidence 为答案姿态提供信号:`[可追溯]` 可说"据论文X第Y段",`[推断]` 须说"综合X、Z推断"。

### 正文迁移(渐进)

现有页面的 `## 一、问题与动机` 等**二级中文编号 section 降为三级**(`### 一、...`),统一包裹在 `## Content` 内。渐进迁移:新摄入页启用;旧页按需(测试床涉及页优先)。过渡期 `read_section.sh` 遇旧页无标准 section 时报错退出(不静默 fallback);agent 看到报错后可显式选择整文件读取并知会用户"该页未迁移"。**脚本层防退化与 agent 层显式决策分离**。
