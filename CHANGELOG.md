# Changelog

This log highlights important user-facing capabilities and behavior changes.
Minor fixes and internal adjustments are summarized together to keep it
readable. Frozen paper artifacts remain governed by their own versioned
manifests and checksums.

## [Unreleased]

## [0.36.0] - 2026-12-26

### Version decision / 版本判断

- MINOR: Add local project search, passage reading and workspace retention tools while preserving existing workflows and data formats.
- MINOR（中文）：新增本地项目检索、片段回读和工作区留存工具，兼容既有工作流程与数据格式。

### Highlights

- Find earlier work with `project-search` and reopen a matching passage with `project-read`. Check the file version before relying on a draft.
- Review workspace growth and plan the removal of redundant copies. The retention tool checks the retained copy and sends approved items to the system Trash.
- Ingestion now dispatches complete instructions by domain and stage. Failed graph writes release their database connection before snapshot recovery. Experience reports distinguish recommendations from confirmed outcomes.
- Public checkouts use dedicated Agent instructions. Local preferences and project records stay in the source workspace.

### 主要更新

- 用 `project-search` 查找以往的项目材料，用 `project-read` 回读对应片段，核对文件版本和依据。
- 新增工作区增量盘点和副本留存计划。核对保留副本后，可按清单将冗余文件移入系统回收站。
- 摄入按领域和阶段派发完整说明，写图失败时先释放数据库连接再恢复快照。经验报告区分推荐、采用和已确认的效果。
- 公开版使用独立的智能体指令，个人偏好和实际项目记录保留在本地。

## [0.35.1] - 2026-12-23

### Version decision / 版本判断

- PATCH: Update the bilingual overview and clarify citation and verification guidance. Commands and data formats are unchanged.
- PATCH（中文）：更新双语系统概览图，说明文献溯源与原文核验的区别。命令和数据格式保持不变。

### Highlights

- Follow two papers from reading to comparison in the new English and Chinese diagrams. The original diagram now accompanies the explanation of knowledge compilation.
- See what a guide can support without the original file and when you need permission to check a passage. The Chinese introduction and printable PDF use the same example.

### 主要更新

- 中英文 README 新增系统概览图，以两篇论文为例展示如何从阅读走向比较。原图移至知识编译原理部分。
- 说明未附原件时如何依据导读追溯文献，以及何时需要获准核对原文。中文介绍和 PDF 同步更新。

## [0.35.0] - 2026-12-22

### Version decision / 版本判断

- MINOR: Add claim-level attribution, impact checks and selective knowledge package editing while keeping existing query, intake and package reading commands compatible.
- MINOR（中文）：新增分项溯源、导读修订影响检查与知识包逐条选编，兼容已有查询、摄入和知识包阅读命令。

### Highlights

- Trace individual claims in comparisons, reviews and synthesized knowledge units to the sections and versions of paper guides they cite. After editing a guide, find the registered claims that need review.
- Follow references from a guide to the paper even without the original file. Academic queries check access for each source and identify which passages were actually verified.
- Select individual claims for a knowledge package. Review the public text and its references before building. Keep local review materials private and check redistribution rights separately.
- Track who hands off each meeting action and which evidence supports it. Resumed inbox reports keep both the initial observation and the latest check.

### 主要更新

- 比较页、综述和综合知识单元可逐项标明所引论文导读的小节与版本。导读修订后，可反查已登记且需要复核的陈述。
- 没有原件时，仍可从导读追溯到文献。学术查询逐篇判断原件访问权限，只将实际核读的段落标为已核验。
- 可从跨文档产物中逐条选编知识包，构建前核对公开文字与依据。审阅材料留在本地，传播权利仍需单独确认。
- 会议纪要按人员记录行动交接及其依据。收件箱续跑报告同时保留首次观察和最近一次复查结果。

## [0.34.1] - 2026-12-21

### Version decision / 版本判断

- PATCH: Fix offline token budgeting on fresh installations without changing query or ingestion commands.
- PATCH（中文）：修复新安装环境离线估算阅读预算时的联网问题，查询和摄入命令保持兼容。

### Highlights

- Query and organize knowledge offline on a fresh installation. With an empty, disabled or damaged vocabulary cache, ASKS estimates the reading budget locally. Estimates can differ from the model's token count.

### 主要更新

- 新安装环境可以离线查询和整理知识。分词器缓存缺失、停用或损坏时，系统在本地估算阅读预算。估算值与模型实际计数可能有差异。

## [0.34.0] - 2026-12-21

### Version decision / 版本判断

- MINOR: Add per-source access for academic queries, reviewed knowledge packages and grant application preparation while keeping existing query and intake commands compatible.
- MINOR（中文）：新增学术查询逐来源访问控制、经审阅的知识包和科研项目申报准备功能，兼容已有查询与摄入命令。

### Highlights

- Compare papers in one academic query even when only some originals are available. Cite the work and the version of the material you read. Reserve original verification for passages you actually checked.
- Verify and search a reviewed knowledge package locally. Readers can follow bibliographic references and connect permitted originals in their own workspace. Check redistribution rights before sharing a package.
- Preserve versioned arXiv identifiers and confirmed DOIs during paper intake. Check assumptions, the direction of comparisons and the distinction between per-step and total cost.
- Resume a grant application in its own folder. Review the supporting materials, then refine the title and core scientific questions.

### 主要更新

- 同一次学术查询可以比较原文可用性不同的论文。逐项注明文献和已读产物版本，只有实际核读的段落才标为已核对原文。
- 支持在本地校验、检索和对照经审阅的知识包。读者可以追溯文献，在自己的工作区接入获准使用的原件。分享前仍须审查内容和传播权利。
- 论文摄入保留带版本的 arXiv 编号和已确认的 DOI，加强对适用条件、比较方向、单步成本和总成本的检查。
- 科研项目申报可按目录接续，先梳理材料，再凝练题目和核心科学问题。

## [0.33.0] - 2026-12-19

### Version decision / 版本判断

- MINOR: Add per-file inbox routing, cleanup reports and slide outline review while keeping explicit domain selection and existing presentation projects compatible.
- MINOR（中文）：新增收件箱逐文件分域、清理结果复查与演示文稿标题审阅，兼容显式域选择和已有演示文稿项目。

### Highlights

- Route a mixed inbox by file path. Ambiguous files stay available for review. The final report lists what remains and why. Meeting notes with conflicting dates or session numbers no longer trigger version suggestions.
- Read slide titles in presentation order and compare rendered slides before and after an insertion. Slide tasks include the surrounding slides to help check transitions.
- Explore 20 Gallery works, including a new 28-slide lecture on AI in physics, the revised 17-slide language model lesson and the eleventh ASKS article on building knowledge across documents.

### 主要更新

- 同一收件箱可按路径为每份材料指定领域。归属不明的材料保留待核，收尾报告列明剩余项和原因。日期或场次不同的会议纪要不再提示为同一材料的版本。
- 可按放映顺序连读幻灯片标题，插页后对照原页画面，结合相邻页检查内容衔接。
- Gallery 增至 20 件作品，新增 28 页《基于 AI 的物理学研究新范式》和 ASKS 科普第 11 篇《让知识跨越文档》，《大语言模型的演进与应用》更新至 17 页。

## [0.32.0] - 2026-12-14

### Version decision / 版本判断

- MINOR: Add domain-wide graphs, recursive inbox ingestion and lesson-aware slide planning while preserving existing plan formats.
- MINOR（中文）：兼容新增单域关系全图、递归收件箱摄入和按整讲上下文备课，保留既有计划格式。

### Highlights

- Explore a knowledge domain in a searchable graph. Select a node to inspect its relationships and sources, or export a PNG and a JSON record of the graph.
- Organize the inbox in subfolders. ASKS distinguishes same-named files by path, matches PDF references within each folder, and reads saved MHT and MHTML articles offline with the office extra. Review PDF routing and select individual files for document ingestion.
- Plan teaching slides against the whole lesson. Each slide task shows the lesson outline, progress, time budget and adjacent material. Existing plans remain valid.
- Trace document dates to their evidence, reuse ambiguity decisions while the evidence stays unchanged, and check quotations in long documents. Manuscript guidance now asks what a result adds to prior work and how clearly the abstract conveys that contribution.
- Explore [The Evolution and Applications of Large Language Models](https://ranshiju.github.io/Ran-ASKS/works/llm-evolution-and-applications/index.html) in the Gallery. Download the 14-slide Chinese lesson as a PowerPoint with speaker notes or a PDF.

### 主要更新

- 按知识域浏览可搜索的关系全图。选中节点即可查看关系和来源，也可导出 PNG 图片和记录图中关系与来源的 JSON 文件。
- 收件箱支持按子目录整理材料，按路径区分同名文件，在 PDF 所在目录匹配参考文献。安装 office 可选依赖后，可离线读取 MHT 和 MHTML 网页存档。扫描时可核对 PDF 分类，将指定文件作为普通文档摄入。
- 教学课件的逐页任务会显示整讲提纲、进度、时间预算和相邻页材料。已有演示文稿计划可继续使用。
- 文档日期可回查依据，缩写证据不变时可复用歧义判断，长文档摄入加强逐字引文校验。论文诊断与摘要写作会核对相对前作的具体推进，以及摘要能否传达这项贡献。
- Gallery 新增[《大语言模型的演进与应用》](https://ranshiju.github.io/Ran-ASKS/works/llm-evolution-and-applications/index.html)，提供 14 页中文课件、带讲者备注的 PowerPoint 和 PDF。

## [0.31.0] - 2026-11-25

### Version decision / 版本判断

- MINOR: Add compatible workspace layouts and cloud upgrade workflows
- MINOR（中文）：兼容新增工作区布局选择和云盘升级流程

### Highlights

- Set up a local clone, a directly synchronized workspace or a checkpoint handoff. A local clone keeps its intermediate files in the workspace.
- Fast-forward a migrated cloud workspace on its updating computer, preserving local edits when an update conflicts. Receiving computers can rebuild their local entries.

### 主要更新

- 首次设置可选择单目录、云盘内直同步或云盘外交接包，普通 clone 的中间文件可留在工作区。
- 已迁移的直同步工作区由一台电脑快进升级。遇到覆盖本地修改的冲突时停止，其他电脑下载完成后重建入口。

## [0.30.0] - 2026-11-22

### Version decision / 版本判断

- MINOR: Add compatible source-backed author-work inventory and improve reusable academic presentation workflows
- MINOR（中文）：兼容新增有来源支持的作者成果检索，并完善可复用学术报告制作流程

### Highlights

- Add offline, source-backed author-work inventory and optional recounting of reviewed classifications, with explicit coverage and duplicate handling.
- Improve paper-to-PPT planning, essential-citation recovery, template reuse, scientific cover design and readable formula/example layouts. Add the 24-slide MixT report to Gallery with PPTX, PDF and representative previews.
- Resume same-source, uncommitted paper extraction failures using validated parse bundles; improve author evidence handling, scoped-name navigation and Frontier question selection without changing Agent/API control boundaries.

### 主要更新

- 新增离线、可回溯来源的作者成果检索及已审阅分类复算，明确覆盖范围与重复版本处理。
- 完善论文到PPT的主线规划、关键引文接续、模板复用、科学封面及公式实例排版；Gallery新增24页MixT报告，提供PPTX、PDF与代表页预览。
- 论文提取失败支持校验同源未提交事务与解析包后接续；改进作者证据、限定名称导航和Frontier问题选择，保持Agent/API控制边界。

## [0.29.0] - 2026-11-18

### Version decision / 版本判断

- MINOR: Add compatible engineering work contexts with bounded recovery and improve evidence-backed ingestion handoffs
- MINOR（中文）：兼容新增工程工作上下文与有界接续，并改进有证据支持的摄入交接

### Highlights

- Add resumable engineering workspaces for repairs, optimizations and observations, with bounded item/context discovery, scoped effective memories and managed key-history logging.
- Improve paper and meeting recovery handoffs, shared source-line coordinates, structural reading outlines and citation-support guidance while preserving Agent/API control and recovery budgets.
- Tighten local identity resolution and maintenance coverage, reuse source abbreviation evidence, and reduce redundant handoff payloads and engineering guidance reads. Keep semantic quality and overall cost claims separate from structural validation.

### 主要更新

- 新增可接续的修复、优化与观察工作区，支持有界事项/上下文发现、适用有效记忆及受管关键日志。
- 改进论文与会议恢复交接、共享原文行坐标、结构选读目录和引用支持指引，保留Agent/API控制边界及恢复预算。
- 改进局部身份解析与维护覆盖，复用来源缩写证据，减少重复交接数据与工程规范读取；语义质量、总体成本和结构验证分别表述。

## [0.28.2] - 2026-11-16

### Version decision / 版本判断

- PATCH: Limit Gallery cards to page views while preserving Visits collection and retained aggregates
- PATCH（中文）：Gallery仅展示浏览量，保留访问次数采集及已有汇总数据

### Highlights

- Show only cumulative, 7-day and 30-day page views in the Gallery; retain Visits collection, aggregate history and later lookup without changing the statistics schema.

### 主要更新

- Gallery仅展示累计、近7天和近30天浏览量；保留Visits采集、汇总历史和后续查询能力，不改变统计数据格式。

## [0.28.1] - 2026-11-15

### Version decision / 版本判断

- PATCH: Fix Gallery image loading with a lightweight display preview while retaining original artifacts and existing interfaces
- PATCH（中文）：修复Gallery图片加载，使用轻量展示预览并保留原始成品与既有接口

### Highlights

- Reduced MPE poster image transfer by about 93% on the Gallery home and detail pages with a lightweight WebP preview; retained full-resolution image and PDF access.
- Load the first detail image immediately and keep subsequent previews lazy-loaded. Wrap long download lists to preserve preview space. Audited all 16 works and retained the other already-compressed previews.

### 主要更新

- Gallery首页与详情页改用MPE海报轻量WebP预览，图片传输体积减少约93%，保留高清原图及PDF入口。
- 详情首图立即加载，后续预览延迟加载，较长下载按钮列表换行以保留预览空间；检查全部16件作品，保留其他已适当压缩的预览。

## [0.28.0] - 2026-11-15

### Version decision / 版本判断

- MINOR: Add optional evidence navigation and references, reusable presentation assets and cumulative Gallery analytics while preserving defaults and preview boundaries
- MINOR（中文）：兼容新增可选证据导航与编号引用、可复用PPT素材及Gallery累计统计，保留默认行为和预览边界

### Highlights

- Added optional whole-section Source navigation and retained-Raw reference identifiers for API answers, with consistent empty-result handoffs across lexical and hybrid search.
- Improved meeting domain/identity handling and transaction recovery, knowledge snapshot consistency and bounded API failure reporting. Preserved Agent/API control separation and existing defaults.
- Added reusable presentation assets and a repository-owned local-extension entry; private packages and live work remain outside the public template.
- Updated Gallery assets and bilingual README previews. Added cumulative views/visits with daily overlap replacement, an explicit starting date, gap disclosure and preservation of prior snapshots on refresh failures.
- Synchronized bilingual usage guidance and the Chinese introduction/PDF. Source-first/selective remains opt-in; complete semantic quality and net efficiency remain under evaluation.

### 主要更新

- 新增可选整节Source导航及API已读Raw编号引用，统一词汇与混合检索的空结果交接。
- 改进会议领域/身份处理和事务恢复、知识读取快照一致性及有界API失败报告；保留Agent/API控制分工和既有默认。
- 新增可复用PPT素材及仓库内通用本地扩展入口；私人功能包和实际工作实例继续隔离。
- 更新Gallery素材与双语README近期预览；增加按日替换重叠数据的累计浏览量/访问次数，标注起算日与缺期，刷新失败保留历史。
- 同步双语使用说明和中文介绍/PDF。Source-first/selective仍为显式预览，完整语义质量和净效率继续验证。

## [0.27.0] - 2026-11-13

### Version decision / 版本判断

- MINOR: Add explicit version-bound Source and Statement vector discovery and bounded reading recovery; clarify Agent-Native identity while preserving defaults and preview status
- MINOR（中文）：兼容新增绑定版本的Source与Statement向量发现及有界阅读恢复；统一Agent-Native定位，保留默认行为和预览状态

### Highlights

- Adopted the name Agent-Native Scientific Knowledge System and the principle “Interpret knowledge. Organize for use. Reason to solve.” Updated bilingual guidance and the Chinese introduction/PDF around artifact roles and current usage.
- Added explicit source-scoped hybrid retrieval and current-Statement semantic discovery, with selected-object vector builds, version-bound invalidation and visible coverage. Existing lexical defaults remain available.
- Improved source-context reading and bounded long-range expansion, and recovered a narrowly defined JSON line-comment tail locally while preserving evidence, schema and controller boundaries.
- Kept Source-first/selective in preview and disclosed remaining API semantic errors and unproven full-cost gains. Preserved macOS maintenance scope and frozen paper artifacts.

### 主要更新

- 将当前全称统一为 Agent-Native Scientific Knowledge System，以“Interpret knowledge. Organize for use. Reason to solve.”为核心观点，围绕产物角色和实际用法更新双语说明及中文介绍/PDF。
- 新增指定来源的混合检索和当前Statement的语义发现，支持选定对象向量构建、版本失效及覆盖披露；保留既有词汇默认。
- 改进原文上下文阅读、有界长范围补读，并在本地恢复限定形态的JSON行尾注，保持证据、schema和控制权边界。
- Source-first/selective继续作为预览，明确API语义错误与完整成本收益的待验收状态；保留macOS维护范围及冻结论文产物。

## [0.26.0] - 2026-11-12

### Version decision / 版本判断

- MINOR: Add opt-in selective knowledge compilation, source navigation, manuscript workflows and free Gallery analytics with public aggregate snapshots
- MINOR（中文）：兼容新增选择性知识编译、来源导航、论文写作能力与免费的Gallery公开汇总统计

### Highlights

- Added opt-in selective knowledge compilation with bounded evidence expansion, zero-delta reuse and resumable host/API tasks. Legacy intake remains the default; overall semantic quality and efficiency remain under evaluation.
- Improved purpose-based candidate discovery and long-query navigation, added source heading/table outlines, and hardened deterministic output recovery and versioned knowledge maintenance.
- Shipped repository-owned title, scientific-question, motivation and introduction workflows, with consistent project-path handling and persistent-work recovery.
- Added free Cloudflare Gallery analytics, public seven/thirty-day aggregate snapshots and daily refresh, social metadata, sitemap and visible deployment version. Public statistics contain no management credentials; missing data is labelled.
- Synchronized bilingual reader guidance and the Chinese introduction/PDF. macOS remains the maintained edition; frozen paper artifacts and existing tags are preserved.

### 主要更新

- 新增可选的选择性知识编译、有界补读、零新增复用及宿主/API任务接续；默认摄入仍为legacy，稳定语义质量与整体效率继续验证。
- 改进用途候选发现与长查询导航，新增原文章节/表图目录，完善确定性输出恢复及知识版本维护。
- 论文题名、核心科学问题、背景动机和引言能力随仓库交付，统一项目路径与持续工作恢复。
- Gallery接入免费Cloudflare统计，支持近7天/30天公开汇总、每日刷新、分享预览、站点目录及部署版本；管理凭据不进入网页，缺失数据明确标注。
- 同步双语读者说明和中文介绍/PDF；继续维护macOS版本，保留冻结论文产物及既有标签。

## [0.25.2] - 2026-11-06

### Version decision / 版本判断

- PATCH: Align repository maintenance, release verification and runtime CI with its macOS-only scope while retaining Agent-host portability
- PATCH（中文）：将仓库维护、发布验收和运行时 CI 对齐仅负责 macOS 的范围，保留跨智能体可移植交付要求

### Highlights

- Scoped the main repository's maintenance and release responsibility to macOS, and moved both release verification and runtime CI to macOS only.
- Preserved repository-owned skills, persistent-work portability and shared reliability fixes. Earlier Windows/Linux exploration is historical and does not create a support commitment or release gate here.
- Synchronized bilingual guidance, engineering contracts and the Chinese introduction PDF without changing the frozen paper artifacts or existing tags.

### 主要更新

- 明确主仓库仅负责 macOS 的维护与发布，发布校验和运行时 CI 均收敛到 macOS。
- 保留仓库内 skill、持续工作的可移植交付与共享可靠性修复；此前 Windows/Linux 探索归档，不构成本仓库的支持承诺或发布门槛。
- 同步双语说明、工程契约和中文介绍 PDF，冻结论文产物及既有标签保持。

## [0.25.1] - 2026-11-06

### Version decision / 版本判断

- PATCH: Fix platform CI decoding and LibreOffice discovery failures and supply token-budget test dependencies without changing Core requirements
- PATCH（中文）：修复平台 CI 发现的解码异常传播与 LibreOffice 查找问题，补齐 token 预算测试依赖，保持 Core 要求

### Highlights

- Fixed managed Python subprocess decoding so invalid stdout or stderr raises in the caller on Windows; nonzero exits retain decoded diagnostics and normalized newlines.
- Kept explicit and system LibreOffice discovery available when a user home cannot be resolved. Added analysis dependencies to platform CI for fixed token-budget regressions; Core requirements are unchanged.
- Synchronized reader guidance and the introduction PDF, preserving the immutable v0.25.0 tag and scoped platform-support claims.

### 主要更新

- 修复 Windows 受管 Python 子进程解码异常的传播，非法 stdout/stderr 向调用者报错，非零退出保留解码后的诊断并统一换行。
- 用户主目录不可解析时，显式与系统 LibreOffice 路径仍可发现；平台 CI 补齐固定 token 预算测试所需的 analysis 依赖，Core 要求保持。
- 同步读者说明与介绍 PDF，保留不可变的 v0.25.0 标签及按已测试流程界定的平台支持范围。

## [0.25.0] - 2026-11-06

### Version decision / 版本判断

- MINOR: Add compatible contribution evaluation, persistent citation and impact workflows, and portable work templates with platform hardening
- MINOR（中文）：新增兼容的论文贡献评估、持续引用与影响评价工作、可移植工作模板，并加强平台基础操作

### Highlights

- Added manuscript contribution classification and 1–10 importance scoring, separate evidence assessment and recommendations for scientific framing before substantive abstract or manuscript edits.
- Added persistent citing-paper discovery/import/export and a separate Raw-bound third-party impact workflow. Metadata and reading preferences are not treated as verified scientific impact.
- Shipped repository-owned writing skills and exact research initialization/recovery templates; fixed Core command discovery so numerical dependencies load only when needed. Installed environments and real user work remain excluded.
- Added shared platform locking, path and subprocess-encoding support with Windows/Linux/macOS CI. Improved intake failure details, bounded semantic-format recovery, source-footnote guidance and PPTX review signals; broad cross-platform certification is not claimed.
- Added the approved 11-slide Layer Edelstein Effect talk and synchronized bilingual guidance and the Chinese introduction PDF. Frozen paper artifacts are unchanged.

### 主要更新

- 新增论文贡献分类、1–10分重要性评分、独立证据强度评价，以及摘要或全文实质修改前的科学定位建议。
- 新增可持续的引用论文检索、导入与导出，及独立的 Raw 证据绑定第三方影响评价；元数据与阅读偏好不直接视为已核实的科学影响。
- 随仓库交付写作 skill 与精确批准的研究初始化、恢复模板；修复 Core 命令发现对数值依赖的提前加载，环境和真实工作实例仍排除。
- 新增共享文件锁、路径与子进程编码适配及三平台 CI；改进摄入失败详情、有界语义格式恢复、来源脚注指引和 PPTX 复核提示，不宣称全面跨平台认证。
- 新增已批准的11页 Layer Edelstein Effect 学术报告，同步中英文说明和中文介绍 PDF，冻结论文产物不变。

## [0.24.1] - 2026-11-05

### Version decision / 版本判断

- PATCH: Clarify user-selected ingestion and recovery models and correct configuration examples without changing runtime routing
- PATCH（中文）：明确摄入与兜底模型由用户选择，修正配置示例，不改变运行时路由

### Highlights

- Clarified that users choose the ingestion LLM and recovery subagent LLM; FlashX and EV are personal configuration examples, not required models or providers.
- Updated bilingual setup guidance and neutral environment examples so generation and proposition extraction inherit the selected ingestion model. Stage-specific overrides remain optional; runtime routing and recovery budgets are unchanged.
- Corrected the Chinese introduction and its PDF page to match the model-neutral explanation.

### 主要更新

- 明确由用户指定摄入 LLM 与兜底子 agent LLM；FlashX、EV 是个人配置示例，不要求使用特定型号或供应商。
- 更新双语配置说明与中立环境示例，生成和命题抽取继承所选摄入模型；细分阶段配置仍可选，运行时路由与恢复预算保持。
- 同步更正中文介绍及其 PDF 对应页面，采用模型无关的说明。

## [0.24.0] - 2026-11-05

### Version decision / 版本判断

- MINOR: Add compatible bibliography intake, complete long-document reading and bounded API recovery while preserving evidence and transaction contracts
- MINOR（中文）：新增兼容的书目接入、长文完整阅读与有界 API 恢复，保留证据与事务契约

### Highlights

- Added local RIS/BibTeX bibliography matching, bounded free publication lookup and managed updates for companions supplied with an already archived PDF. One matched local record is sufficient; formal publication metadata takes priority and dates need only the year.
- Added complete windowed reading and evidence-bound chapter planning for long documents, plus selective visual reading and source-bound reusable-slide selection for PPTX intake.
- Routed eligible API validation failures to configured recovery workers within existing budgets, with persistent failure and resume state. Full-document recovery-model review is not required, and Agent/API control loops remain independent.
- Removed label-length and wording heuristics from blocking semantic checks; legacy long-phrase observations are optional. Source/citation validation, relationship coverage and extraction warnings remain. Improved batch reconciliation, source-link maintenance and public reader/Gallery guidance.

### 主要更新

- 新增本地 RIS/BibTeX 匹配、免费在线发表信息查询，以及已归档 PDF 补交书目的受管更新。一份匹配记录即可，优先正式发表元信息，日期只要求年份。
- 长文支持完整分窗阅读与证据绑定的章节规划；PPTX 支持按需视觉识读与来源绑定的可复用页面选择。
- 符合条件的 API 校验失败由配置的恢复模型在原预算内处理，保留失败与续跑记录；不要求逐篇恢复模型全文复核，Agent/API 控制循环保持独立。
- 移除阻断语义检查中的名称长度与措辞猜测，旧长句观察改为可选；保留来源、引用、关系覆盖和提取告警。同步批次对账、来源链接维护及读者文档和 Gallery 使用指引。

## [0.23.0] - 2026-11-03

### Version decision / 版本判断

- MINOR: Add compatible meeting identity confirmation and scoped record recovery, reading improvements and host-Agent writing profiles; synchronize Gallery and reader documentation
- MINOR（中文）：新增兼容的会议姓名确认与记录局部恢复，改进阅读入口和宿主Agent写作规范，同步Gallery与读者文档

### Highlights

- Added managed meeting-name confirmation and bounded failed-record repair with source checks, exact merge scope and complete-draft recovery. Missing student files are treated separately from unresolved people; core decisions and tasks remain protected.
- Improved query reading entries and retained titles, failed-read tracking, source citation subspans and budgeted selection of explicitly requested KU sections.
- Added host-Agent academic-abstract and whole-manuscript writing profiles; synchronized bilingual READMEs, the Chinese introduction/PDF and Gallery navigation to current documentation.
- Reconciled prompt-audit coverage with registered tool names. Targeted checks support the mechanisms; no whole-ingestion speedup or large-corpus semantic-quality claim is made.

### 主要更新

- 新增受管会议姓名确认与失败记录局部修复，保留来源检查、明确合并范围和完整草稿续跑；区分无学生档案与身份未关联，核心决策和任务保持保护。
- 改进查询阅读入口与跨轮标题、失败读取记录、来源引用子片段，以及原预算内的KU显式章节选择。
- 新增宿主Agent学术摘要和整篇论文写作规范，同步双语README、中文说明/PDF及Gallery到当前系统文档的导航。
- 提示审计按实际注册工具名称核对覆盖；针对性检查支持机制，不宣称完整摄入提速或大语料语义质量收益。

## [0.22.2] - 2026-11-03

### Version decision / 版本判断

- PATCH: Make the existing Gallery easier to discover through bilingual README navigation and selected-work previews without changing public capabilities or APIs
- PATCH（中文）：通过双语README入口和精选作品预览提升既有Gallery的可见性，不改变公开功能或接口

### Highlights

- Made the Gallery prominent at the top of both READMEs with a clickable three-work preview, a linked heading and a direct browse link; complete works and capability notes remain on the independent site.

### 主要更新

- 在中英文 README 顶部增加醒目的 Gallery 展示区，提供可点击的三件作品预览、标题和直接入口；完整作品及功能说明集中在独立网站。

## [0.22.1] - 2026-11-03

### Version decision / 版本判断

- PATCH: Expand the existing Gallery with eleven article reading editions and usage documentation without changing public capabilities or scientific APIs
- PATCH（中文）：为既有Gallery增加十一篇科普文章阅读版及功能说明，不改变公开功能与科学接口

### Highlights

- Added PDF reading editions for all 11 completed ASKS popular-science articles, with full text and illustrations, page previews, section bookmarks and concise capability descriptions.

### 主要更新

- 收录 11 篇 ASKS 公众号科普文章阅读版，提供完整图文 PDF、页码预览、章节书签和简明功能说明。

## [0.22.0] - 2026-11-02

### Version decision / 版本判断

- MINOR: Adds backward-compatible explicit-target KU maintenance and a standalone curated Gallery with manual Pages deployment; existing ingestion and evidence contracts remain compatible.
- MINOR（中文）：新增兼容的KU定向维护与独立精选作品Gallery及手动Pages部署，既有摄入和来源证据契约保持兼容。

### Highlights

- Added directed KU maintenance: an explicit existing target and selected current-source spans form a bounded packet with complete old evidence. Source/version checks and history remain authoritative.
- Improved complete method-name recognition and focus-guided candidate admission to reduce unrelated compilation context. Automatic retrieval remains bounded and lexical; offline input reductions do not establish end-to-end speed or final semantic quality.
- Added the 12-slide MPE academic report with full PDF and PPTX downloads, selected slide previews and validated related-work links to the MPE science poster.
- Added a bilingual full academic CV exhibit with Chinese and English PDFs, labeled first-page previews and privacy-reviewed public copies. Multi-document previews remain accessible without JavaScript; source Word files and provenance stay local.
- Added an independent responsive Gallery with capability/type filters, search, individual artifact pages and a manual-only Pages workflow. Only selected works and their presentation assets are published; project sources and runtime records stay local. Repository READMEs keep a top Gallery entry.

### 主要更新

- 新增KU定向维护：显式指定已有目标与当前来源片段，在原预算内提供完整旧依据，继续核验来源、版本并保留历史。
- 改进完整方法名识别和focus引导的候选准入，减少无关编译上下文。自动召回仍是有界词汇检索，离线输入减少不等于端到端提速或最终语义质量验收。
- 收录 12 页 MPE 学术报告，提供完整 PDF、PPTX、代表页预览，以及经目录校验的科普展板关联入口。
- 收录中英文学术长简历，提供完整 PDF、标明页码的双语首页预览及经过信息清理的公开展示版；多文档预览无需 JavaScript 也可阅读，原始 Word 和来源记录保留在本地。
- 新增独立 Gallery 网站，支持功能与作品类型筛选、搜索和独立作品详情页，并提供仅手动触发的 Pages 工作流。仅公开选定作品及展示资产，项目原件与运行记录保留本地；仓库 README 保留顶部入口。

## [0.21.0] - 2026-11-01

### Version decision / 版本判断

- MINOR: Add opt-in Source-first ingestion, versioned draft Knowledge Units and purpose-aware unified retrieval while preserving default legacy ingestion and existing public contracts
- MINOR（中文）：新增显式 Source-first 摄入、版本化知识草稿和按用途联合检索，保持默认 legacy 摄入及既有公开契约

### Highlights

- Added opt-in Source-first ingestion for academic PDF/Markdown/text: preserve immutable originals and parse versions, index sources independently, resume interrupted work and explicitly choose source-only intake for transactional material. The default remains `legacy`.
- Added bounded Agent/API compilation of draft Knowledge Units, with source-bound statements, optional concept/method/finding roles, native Frontier questions, evidence attachment, versioned revision and deferred work. No fixed semantic-review loop or model training is required; task completion is not exhaustive coverage or scientific certification.
- Added purpose-aware artifacts and unified Source/KU/Question/Wiki/Graph discovery with bounded API evidence reading. Improved local relevance, excerpts and duplicate-update handling; preserved Raw verification and private isolation. Source/KU retrieval remains lexical, and end-to-end quality or latency gains are not claimed.

### 主要更新

- 新增 academic PDF/Markdown/TXT 的 Source-first 显式试用流程：保存不可变原件和解析版本，独立建立来源索引，支持恢复及纯事务材料的仅来源摄入。默认仍为 `legacy`。
- 新增 Agent/API 有界知识单元编译，支持来源绑定的知识草稿、可选概念/方法/发现角色、原生 Frontier 问题、补充依据、版本修订与暂缓处理。无需固定语义审核循环或模型训练；任务完成不等于全文覆盖或科学认证。
- 新增按用途区分产物要求及 Source/KU/Question/Wiki/Graph 联合发现，支持有界 API 取证读取。改进本地相关性、摘录与重复更新处理，保留 Raw 核验和 private 隔离。Source/KU 仍为词汇检索，不宣称端到端质量或耗时收益已验收。

## [0.20.1] - 2026-10-29

### Version decision / 版本判断

- PATCH: Add curated Gallery artwork and capability usage documentation without changing scientific functionality or public APIs
- PATCH（中文）：新增精选作品展示和功能使用说明，不改变科学功能与公开接口

### Highlights

- Added a curated Gallery with the final MPE science poster, full preview and A0 PDF, plus concise guides to the ASKS capabilities used. Exact-file publication keeps project sources and local provenance separate; artwork rights remain distinct from the code license.

### 主要更新

- 新增 Gallery 精选作品区，收录 MPE 科普展板的最终展示版、完整预览与 A0 PDF，以简短说明介绍实际使用的系统功能。按逐文件白名单发布，项目源文件与本地来源记录保持隔离，作品权利与代码许可证分开。

## [0.20.0] - 2026-10-28

### Version decision / 版本判断

- MINOR: Add compatible evidence-bound oral-exam scope design and offline complete-ingestion acceptance tooling while preserving legacy plans and managed ingestion contracts
- MINOR（中文）：新增兼容的证据绑定口试范围设计与完整摄入离线验收工具，保持历史方案和受管摄入契约

### Highlights

- Added evidence-bound oral-exam scope design connecting knowledge points, observable competencies and objectives. New plans validate coverage before confirmation; existing plans remain supported, and graph coverage does not establish student mastery.
- Added offline acceptance tooling for complete ingestion runs, binding saved outputs, source reviews, maintenance, continuous elapsed time and request usage. It checks evidence records, not scientific truth; the target of completing ingestion within 70% of a qualified baseline remains unverified.
- Preserved source-qualified propositions instead of merging them by embedding similarity, retained uncertainty and attribution, and improved bibliography handling, citation checks, local PDF text fallback and resumable intake. Semantic Compiler v2 remains an offline design direction, with no production activation or validated speedup claim.

### 主要更新

- 新增证据绑定的口试范围设计，连接知识点、可观察能力与考查目标。新方案确认前检查覆盖，旧方案继续兼容；图覆盖不代表学生已经掌握。
- 新增完整摄入的离线验收工具，绑定已保存产物、来源审阅、维护状态、连续耗时及请求用量。工具检查证据记录，不判断科学真伪；完整摄入耗时不超过合格基线70%的目标仍未验收。
- 命题保留来源条件，不按向量相似度合并；保留不确定性与归属，并改进书目处理、引用检查、本地PDF文本回退和摄入接续。Semantic Compiler v2仍为离线设计方向，本版未生产启用，也未验证其提速收益。

## [0.19.0] - 2026-10-26

### Version decision / 版本判断

- MINOR: Add backward-compatible bounded answer concurrency to public capture-paper while preserving ingestion validation and managed transactions
- MINOR（中文）：公开 capture-paper 新增向后兼容的有界回答并发，保持摄入校验与受管事务契约

### Highlights

- Reduced repeated embedding transport and deterministic name matching in ingestion and Hub maintenance. Frontier uses equivalent safe YAML parsing and bounded `capture-paper --answer-workers` concurrency; answers still validate independently and apply serially.
- Improved source reading, exact citation handling, workspace handoffs, and timing diagnostics across paper, meeting, and ordinary-document intake while preserving Agent/API controller separation, source evidence, validation, and rollback.
- The full ingestion time has not been verified to halve, and the target of 20 seconds per knowledge page after high-quality Markdown extraction has not been met. Output reuse and input-sharing experiments remain disabled pending quality and net-benefit evidence.

### 主要更新

- 摄入与 Hub 维护减少重复向量传输和确定性名称匹配；Frontier 使用等价的安全 YAML 解析，并为 `capture-paper --answer-workers` 增加有界并发。回答仍逐条校验、串行应用。
- 改进论文、会议和普通文档的来源读取、精确引用、工作区交接与耗时诊断，保持 Agent/API 控制循环、来源证据、校验和回滚边界。
- 尚未证实完整摄入时间减半，也未达到高质量 Markdown 提取后每知识页 20 秒。输出复用与输入共享实验仍未启用，须先验证质量与净收益。

## [0.18.0] - 2026-10-23

### Version decision / 版本判断

- MINOR: Add backward-compatible advisory review, bounded paper-to-poster composition and version-bound feedback with shared local visual materials; retain existing Agent/API contracts
- MINOR（中文）：新增向后兼容的建议型审阅、有限论文展板混排与版本绑定反馈，共用本地视觉材料并保持既有 Agent/API 契约

### Highlights

- Added preview, host-owned advisory review with independently versioned reader
  and argument reviewers, frozen text/image inputs, bounded feedback validation
  and recoverable reports. Advice neither approves an artifact nor establishes
  real-reader understanding; private inputs and implicit API fallback remain
  unsupported.
- Extended paper-to-poster collaboration with bounded editable text/graphics and
  frozen raster compositions, version-bound review decisions and rebuildable
  before/after comparisons. Existing layouts remain compatible; scientific,
  visual, user-acceptance and publication decisions remain separate.
- Shared local slide conversion and traceable overview/detail preparation across
  visual tools and advisory review, with optional PDF-native details and explicit
  per-image handoff/readability records. Material preparation calls no model;
  Agent viewing and API visual QA retain separate control loops.
- Improved editable-PowerPoint reconstruction, capability-registry consistency,
  source-bound meeting ingestion and engineering guidance. Public exports contain
  generic code and synthetic fixtures, not local knowledge or project artifacts.

### 主要更新

- 新增 preview 宿主子 Agent 建议型审阅：读者理解与论证结构角色独立版本化，冻结
  文本／图片输入，校验有界反馈并生成可恢复报告。建议不代表作品批准或真人理解
  效果；不支持 private 输入或隐式 API 回退。
- 扩展论文到科普展板协作：支持有限可编辑文字／图形与冻结位图混排，审阅取舍绑定
  实际版本，并可重建修改前后对比。旧布局保持兼容，科学、视觉、用户接受和公开
  许可继续分别判断。
- 视觉工具与审阅共用本地幻灯片转换及可追溯整图／局部材料准备，支持可选 PDF
  原生局部与逐图交接／可读性记录。准备材料不调用模型，Agent 看图与 API 视觉
  QA 保持独立控制循环。
- 改进可编辑 PowerPoint 重建、功能目录一致性、来源绑定会议摄入及工程指引。
  公开树只含通用代码和合成样例，不含本地知识或项目产物。

## [0.17.0] - 2026-10-15

### Version decision / 版本判断

- MINOR: Add backward-compatible public-science poster collaboration and shared illustration creation; retain explicit authorization and existing engine contracts
- MINOR（中文）：新增向后兼容的科普展板协作与共享插图能力，保持显式授权、既有绘图接口及事实隔离边界

### Highlights

- Added preview, evidence-bound public-science poster collaboration with explicit
  audience/plan/production/preview boundaries, motivation-first storytelling,
  visible-acronym checks and optional independent simulated-reader feedback.
  Native A1/A0 layouts remain bounded; mixed-raster draft compositions are not
  misrepresented as supported formal editable exports or approved publications.
- Added shared illustration briefs and local native SVG/HTML or explicitly
  authorized raster rendering for posters and mobile articles, reusing existing
  engines and preserving comic/storyboard compatibility and private isolation.
- Clarified macOS ownership and linked the independently maintained Windows
  version in both READMEs. Updated the introduction and printable PDF; preserved
  oral-exam fast-path availability in the public allowlist and tightened
  evidence/ingestion and interaction guidance without publishing personal data.

### 主要更新

- 新增 preview 科普展板协作：明确受众、方案、制作授权和实际预览边界，从动机组织
  故事，校验可见缩写，并可显式调用独立模拟读者。原生 A1/A0 渲染仍受限，不把混合
  位图讨论稿冒充正式可编辑导出或已获公开许可的成品。
- 新增共享插图 brief 与本地原生 SVG/HTML、显式授权位图制作，供展板和手机文章
  复用既有引擎，保留漫画/storyboard 兼容性和私有隔离，不隐式联网。
- 中英文 README 明确 macOS 开发归属并加入独立维护的 Windows 版本入口，同步
  介绍文档和打印 PDF；精确白名单保留公开口试快路径，并改进来源摄入及交互指引，
  不发布个人知识库或项目数据。

## [0.16.0] - 2026-10-13

### Version decision / 版本判断

- MINOR: Add backward-compatible preview scientific-code discovery, fixed local checks and calibrated raster digitization with evidence-preserving ingestion improvements
- MINOR（中文）：新增向后兼容的 preview 科研代码发现、固定本地检查与经标定的图片数据提取，并改进证据保持摄入

### Highlights

- Added preview scientific-code discovery and explicitly selected fixed-recipe
  local checks, with generic TT-matrix sources, test definitions and a synthetic
  public catalog. Local Raw citations and executed project records remain private;
  read-only discovery never executes code or certifies a paper reproduction.
- Added preview offline raster curve/scatter digitization with explicit panel
  calibration, bounded pixel processing, CSV/overlay provenance and mandatory
  result review. Extracted estimates are not original experimental samples.
- Strengthened evidence-bound ingestion, API candidate representation and precise
  recovery diagnostics while preserving independent Agent/API control loops.
  Construction now explicitly prioritizes quality and efficiency, with plans for
  complex changes and bounded engineering-document locators. Offline input-size
  comparisons do not establish provider billing or live-model quality gains.

### 主要更新

- 新增 preview 科研代码检索与显式选择的固定配方本地检查，公开通用 TT-matrix
  源码、测试定义和合成目录；本地 Raw 引用与项目实际运行记录不发布。只读检索
  不执行代码，也不认证论文复现。
- 新增 preview 离线图片曲线／散点提取：显式标定、有限像素处理、CSV／回绘与
  来源记录共同输出，结果仍须复核，不冒充原始实验采样点。
- 强化证据绑定摄入、API 候选表示和局部恢复诊断，保持 Agent/API 控制循环独立；
  建设明确以质量与效率为准，复杂变更先计划，工程指南精确读取保持有界。
  离线输入长度对照不代表实际账单或线上模型质量收益已获验证。

## [0.15.0] - 2026-10-10

### Version decision / 版本判断

- MINOR: Add backward-compatible preview oral-examination plans, explicit lifecycle, discussion-diagnostic dialogue and complete-transcript assessment
- MINOR（中文）：新增向后兼容的 preview 智能口试方案、显式生命周期、讨论诊断式互动与完整对话评估

### Highlights

- Added a preview intelligent oral-examination state with reusable, evidence-backed
  preparation plans, explicit start/pause/resume/end commands, isolated private
  records, complete transcripts, and separate Agent/API controllers.
- Made discussion-diagnostic dialogue the default for new plans: students may
  ask questions, examiners may correct or guide self-correction, and final
  assessment distinguishes independent understanding from learning after help.
  Confirmed legacy plans retain their original rules.
- Added a standalone `/oral help` guide and strengthened source-bound meeting
  identity corrections, unresolved-role handling, and transaction-footnote binding.
  API sharing remains explicitly authorized per call; model-quality acceptance
  still requires real trials and teacher review.

### 主要更新

- 新增 preview 智能口试状态：支持有知识库依据的可复用准备方案、显式开始／暂停／
  恢复／结束指令、私有隔离记录与完整对话，Agent 与 API 分别持有控制循环。
- 新方案默认采用讨论诊断式，允许学生提问、考官纠正和引导自纠；结束后基于完整
  对话区分独立理解与帮助后的学习变化，已确认的旧方案保留原规则。
- 新增独立 `/oral help` 使用帮助，并强化会议身份纠正的来源依据、未确认角色处理
  与事务脚注绑定。API 外发仍需逐次授权；模型质量仍需真实试用与教师验收。

## [0.14.0] - 2026-10-10

### Version decision / 版本判断

- MINOR: Add backward-compatible opt-in PDF extraction recovery, evidence-scoped Frontier answer history, and post-split Hub maintenance reconciliation
- MINOR（中文）：新增向后兼容的显式授权 PDF 提取恢复、按证据范围记录的 Frontier 回答历史与 Hub 分裂后维护对账

### Highlights

- Added an opt-in official PaddleOCR document-parsing fallback for public PDFs,
  with per-run upload authorization, resumable jobs, bounded network transfers,
  and retained extraction provenance; private material cannot use this backend.
- Added evidence-scoped Frontier answer history and refresh comparison, with
  source-first retrieval and exact Raw excerpts. Reference lists and ordinary
  expectations no longer masquerade as author-proposed future research.
- Closed post-split Hub maintenance handoffs through read-only membership and
  Scope-history reconciliation, preserving unrelated review actions and warnings.
- Hardened ingestion and navigation around source-bound paper evidence,
  incompatible graph-node identities, temporal provenance, and failure recovery.

### 主要更新

- 新增面向公开 PDF、显式启用的 PaddleOCR 官网文档解析回退，要求逐次上传授权，
  支持任务恢复、有界网络传输和提取来源记录；private 材料禁止使用该后端。
- 新增按证据范围记录的 Frontier 回答历史与刷新比较，优先读取问题来源并使用
  精确 Raw 摘录；过滤参考文献和普通预期，减少将它们误判为作者未来研究的情况。
- 通过只读核验成员迁移与 Scope 历史，闭合 Hub 分裂后的维护交接，同时保留其他
  待审动作和独立质量告警。
- 强化摄入与导航中的论文来源证据、不兼容图节点身份、时间来源及失败恢复边界。

## [0.13.0] - 2026-10-07

### Version decision / 版本判断

- MINOR: Add backward-compatible evidence-bound Agent paper workspaces and persistent concept-identity governance
- MINOR（中文）：新增向后兼容的证据绑定 Agent 论文工作区与持久概念身份治理

### Highlights

- Strengthened Agent-mode paper ingestion with a single versioned
  `BIBLIOGRAPHIC`/`WIKI`/`SLOTS` workspace, source-line evidence for every
  non-empty bibliographic field, adaptive paper reading, explicit semantic
  predicate roles, and transaction-bound validation and commit handoff.
- Added fail-closed inbox-classification evidence checks and persistent
  concept-identity distinctions that are applied before embedding-based
  resolution, preventing reviewed names from being merged again.

### 主要更新

- 强化 Agent 模式论文摄入：使用单一版本化的
  `BIBLIOGRAPHIC`／`WIKI`／`SLOTS` 工作区，要求每个非空书目字段绑定来源行证据，
  支持自适应论文阅读、显式语义谓词角色，以及与原事务绑定的校验和提交接力。
- 新增失败关闭的 inbox 分类引文检查，并持久保存概念身份区分，在 embedding
  身份解析前优先应用，避免已人工确认不同的名称再次被合并。

## [0.12.0] - 2026-10-04

### Version decision / 版本判断

- MINOR: Add reproducible installation, offline first-run diagnostics and demo, unified tests, explicit threat modeling, and immutable version tags
- MINOR（中文）：新增可复现安装、离线首次运行诊断与演示、统一测试、显式威胁模型和不可变版本标签

### Highlights

- Added a reproducible `uv`-locked Python package with the `ran-asks` command,
  offline first-run diagnostics, a synthetic evidence-trace demo, and unified
  profiled test suites.
- Added explicit prompt-injection and data-plane threat boundaries, evaluated
  provider profile examples, and frozen CI installation from the committed
  lockfile.
- Added declarative ingest transition enforcement, hash-bound final verification
  receipts with read-only status/next/verify commands, and an offline synthetic
  weak-model protocol governance exam.
- From `v0.12.0`, every published public-tree version receives an immutable
  annotated Git tag; pushing publishes the branch and tag atomically, while a
  GitHub Release remains a separate explicitly authorized action.

### 主要更新

- 新增由 `uv` 锁定的可复现 Python 包与 `ran-asks` 命令，并提供离线首次运行诊断、
  合成证据回溯演示和统一的分层测试入口。
- 新增显式的提示注入与数据平面威胁边界、经评估的服务商配置示例，以及基于已提交
  锁文件的冻结 CI 安装。
- 新增声明式摄入状态转换校验、带哈希绑定的最终复验回执与只读 status/next/verify
  命令，并加入离线合成的弱模型协议治理试卷。
- 自 `v0.12.0` 起，每个已发布的公开树版本都获得不可变 annotated Git 标签；推送时
  原子发布分支与标签，而 GitHub Release 仍是需要单独明确授权的动作。

## [0.11.0] - 2026-10-03

### Version decision / 版本判断

- MINOR: Add backward-compatible knowledge graph visualization, governed slide-library reuse, expanded presentation generation modes, and stronger evidence-bound meeting ingestion and maintenance recovery.
- MINOR（中文）：新增向后兼容的知识图可视化、受管幻灯片模板复用、扩展演示文稿生成模式，并强化证据绑定的会议摄入与维护恢复。

### Highlights

- Added bounded, source-aware knowledge graph visualization through
  `wg.py graph-visualize`, with topic, neighborhood, and relation filters plus
  local provenance output.
- Added governed reusable slide-template management through
  `wg.py slide-library`, distinguishing direct reuse from parameterized
  adaptation while preserving source and version receipts.
- Expanded native presentation production modes and strengthened
  evidence-bound meeting compilation, final-decision handling,
  student-guidance projection, people-page provenance, and recoverable
  maintenance publication.

### 主要更新

- 新增通过 `wg.py graph-visualize` 使用的有界、来源感知知识图可视化，支持主题、
  邻域和关系筛选，并输出本地 provenance。
- 新增通过 `wg.py slide-library` 使用的受管幻灯片模板管理，区分直接复用与参数化
  适配，同时保留来源和版本回执。
- 扩展原生演示文稿生产模式，并强化证据绑定的会议编译、最终决议处理、学生指导
  投影、人物页 provenance 与可恢复的维护发布。

## [0.10.0] - 2026-09-26

### Version decision / 版本判断

- MINOR: Add public governance for independent community downstreams, evaluated ecosystem status, generated-tree contribution round trips, and a downstream registration template.
- MINOR（中文）：新增独立社区下游治理、受评估的生态身份、生成式公开树贡献回灌流程和社区下游登记模板。

### Highlights

- Added public governance for independently maintained Community Downstreams,
  evaluated ASKS-Compatible status, later explicit Reference Distribution
  designation, and the contribution round trip required by the generated
  GitHub release tree.
- Added a non-normative downstream record template for exact upstream baseline,
  maintainer ownership, Core modifications, checks, domain evaluations, data
  boundaries, and upstream candidates without prematurely defining a plugin API.

### 主要更新

- 新增独立 Community Downstream、受评估的 ASKS-Compatible 身份、后续明确授予
  Reference Distribution 的公开治理规则，并固化生成式 GitHub 公开树所需的贡献
  回灌流程。
- 新增非规范性的社区下游登记模板，用于记录精确上游基线、维护责任、Core 修改、
  校验、领域评测、数据边界与上游候选，不提前定义插件 API。

## [0.9.3] - 2026-09-26

### Version decision / 版本判断

- PATCH: Add the pinned python-pptx dependency required by editable-presentation runtime imports during public function-registry validation.
- PATCH（中文）：补充公开功能注册表校验导入可编辑演示文稿工具所需的固定 python-pptx 依赖。

### Highlights

- Added the pinned python-pptx dependency required when the public runtime
  function registry imports editable-presentation tooling on a fresh CI runner.

### 主要更新

- 在 CI 固定依赖中补充 python-pptx，确保公开运行时功能注册表可在全新 runner
  中导入可编辑演示文稿工具。

## [0.9.2] - 2026-09-26

### Version decision / 版本判断

- PATCH: Complete the pinned GitHub Actions verification environment with NumPy and Pillow for runtime function-registry validation.
- PATCH（中文）：在 GitHub Actions 固定校验环境中补充 NumPy 与 Pillow，以支持运行时功能注册表校验。

### Highlights

- Completed the pinned GitHub Actions verification environment with NumPy and
  Pillow, matching the runtime imports exercised by the public function-registry
  validation.

### 主要更新

- 在 GitHub Actions 固定校验环境中补充 NumPy 与 Pillow，使其覆盖公开功能注册表
  运行时校验实际导入的依赖。

## [0.9.1] - 2026-09-26

### Version decision / 版本判断

- PATCH: Expose uncaught public-release regression tracebacks as machine-readable GitHub Actions error annotations for reliable CI diagnosis.
- PATCH（中文）：将公开发布回归中的未捕获异常输出为机器可读的 GitHub Actions 错误注解，便于可靠定位 CI 故障。

### Highlights

- GitHub Actions now emits uncaught public-release regression tracebacks as
  machine-readable error annotations, so CI failures remain diagnosable through
  the public Checks API even when raw logs are unavailable.

### 主要更新

- GitHub Actions 现在会把公开发布回归中的未捕获异常输出为机器可读的错误注解；
  即使原始日志不可用，也能通过公开 Checks API 定位 CI 故障。

## [0.9.0] - 2026-09-26

### Version decision / 版本判断

- MINOR: Add backward-compatible committed-snapshot publication with verifiable provenance, transactional installation, Git/GitHub delivery guards, CI verification, mechanical PDF health checks, and bilingual release notes.
- MINOR（中文）：新增向后兼容的已提交源快照发布流程，包括可验证来源记录、事务安装、Git与GitHub交付门禁、CI校验、PDF机械健康检查和双语更新日志。

### Highlights

- Added committed-source publication orchestration with release provenance,
  transactional clean-tree installation, explicit Git remote/branch guards,
  post-push remote commit confirmation, and a GitHub Actions release gate.
- Added mechanical PDF page, text, missing-glyph, and nonblank-render checks;
  release notes and semantic version rationales are now required in both
  English and Chinese.

### 主要更新

- 新增基于已提交源快照的公开发布编排，记录发布来源，事务性安装 clean 树，
  显式校验 Git 远端与分支，并在推送后确认远端提交；GitHub Actions 同步执行发布门禁。
- 新增 PDF 逐页、文本、缺字标记和非空渲染机械检查；更新日志和语义版本判断
  从本版本起必须同时提供英文与中文。

## [0.8.0] - 2026-09-26

### Version decision / 版本判断

- MINOR: Add backward-compatible persistent Agent task handoff, physically isolated private ingestion/query, reusable native-slide tooling, governed presentation artwork, and explicit provider API paths while preserving existing public and frozen-artifact contracts.
- MINOR（中文）：新增向后兼容的 Agent 持久任务接力、物理隔离的私有摄入与查询、可复用原生幻灯片工具、受管演示图稿和显式服务商 API 路径，同时保持既有公开契约与冻结论文产物边界。

### Highlights

- Added a persistent Agent task handoff that lets a later host inspect and
  advance prepared ingestion transactions without replaying source analysis or
  bypassing the original validators and commit boundary.
- Added physically isolated private ingestion and query workflows whose Raw,
  Wiki, graph, receipts, and indexes remain separate from the public domains;
  the public template includes the reusable implementation, never private data.
- Split native presentation handling into deterministic structure extraction,
  source-bound visual reading, reusable slide/component libraries, and
  governed editable artwork, while retaining explicit remote-call consent and
  review receipts.
- Unified provider API path configuration for chat and embedding endpoints and
  strengthened evidence-bound meeting compilation, duplicate detection,
  source locators, graph planning, and ingestion recovery.

### 主要更新

- 新增 Agent 持久任务接力，使后续宿主可检查并推进已准备的摄入事务，且不重放来源分析或绕过原校验与提交边界。
- 新增物理隔离的私有摄入与查询；私有 Raw、Wiki、图、回执和索引不进入公共域，公开模板只包含通用实现。
- 将原生演示文稿处理拆分为确定性结构提取、绑定来源的视觉识读、可复用幻灯片组件和受管可编辑图稿，并保留远程调用授权与复核回执。
- 统一 Chat 与 Embedding 服务商 API 路径配置，并强化证据绑定的会议编译、重复检测、来源定位、图计划和摄入恢复。

## [0.7.0] - 2026-09-23

### Version decision

- MINOR: Add compatible registered artifact workflows for template-driven CVs and native presentations, strengthen ingestion and engineering validation, and preserve existing evidence and frozen-artifact contracts.

### Highlights

- Added a template-driven, evidence-gated bilingual CV workspace function with
  dated immutable DOCX versions, version manifests, comparisons, and a fully
  anonymized public academic-CV template package.
- Added a canonical runtime function registry that keeps persistent states,
  user-facing functions, route capabilities, unified CLI bindings, and backend
  ownership aligned and mechanically validated.
- Added local native presentation authoring with persistent revisions,
  approval/locking boundaries, constrained layouts, deterministic delivery,
  and source-sensitivity inheritance.
- Hardened PDF extraction, ingestion recovery, graph validation, engineering
  impact analysis, and isolated private-knowledge maintenance while preserving
  the Raw evidence boundary and existing frozen paper artifacts.

## [0.6.0] - 2026-09-12

### Version decision

- MINOR: Add compatible chat file/text intake with original retention and native PPTX ingestion with source-bound slide review; preserve existing managed commits and frozen paper artifacts.

### Highlights

- Added chat-file and UTF-8 text intake through the existing inbox pipeline,
  preserving original files across success, duplicate handling, and recovery.
- Added native PPTX extraction and source-bound, full-slide host review before
  semantic generation, with atomic original/companion/provenance archiving.
- Bound meeting sources to final Raw paths after title changes; derive ordinary
  document dates from evidence and retain unknown dates instead of ingestion dates.
- Separated consent-gated image API transcription/review from the semantic
  backend, improved retry diagnostics and visual configuration, and expanded
  ingestion and source-integrity regression coverage. The editable-PPT model
  default changes independently; no reconstruction-quality improvement is claimed.
- Synchronized the English/Chinese guides and printable introduction; preserved
  the existing frozen paper artifacts and experimental boundaries.

## [0.5.0] - 2026-09-08

### Version decision

- MINOR: Add compatible reusable image OCR, reviewed image ingestion and managed source archiving; preserve existing ingestion contracts and frozen paper artifacts.

### Highlights

- Added reusable, consent-gated image OCR with source-bound receipts, paired
  original/Markdown Raw packages, and persistent extraction and review provenance.
- Added field-level risk review with separate Agent and human identities;
  unresolved critical fields block ingestion, while non-critical limitations
  remain visible without turning completed ingestion into a user task.
- Made image-source confidence conservative, preserved blank form fields, and
  deferred source cleanup until final validation and persisted completion;
  cleanup retries do not replay ingestion.
- Synchronized source identity, source-addressed reading, shared ingestion
  recovery, and engineering guidance with the current Agent/API boundaries.
- Updated both READMEs and the Chinese introduction with a dated PDF addendum;
  frozen paper artifacts retain their existing reproducibility boundaries.
- Added semantic version preparation with a recorded compatibility rationale,
  synchronized root and public changelogs, and a publication gate that rejects
  unchanged or decreasing versions, independently of tag/Release creation.
- Consolidated Hub routing and scope maintenance, unified 30-member capacity
  triggers, batched membership embeddings, and child-scope readiness checks.
- Preserved entity-origin lineage during re-ingestion, hardened proposition
  identity and sparse semantic recovery, and removed private-cache dependencies
  from public regression tests.

## [0.4.0] - 2026-09-04

### Highlights

- Added guarded, project-scoped comic image generation through registered
  remote models, including dry-run validation, explicit remote-call consent,
  output-path protection, atomic image writes, and audit receipts.
- Hardened agent-backed ingestion so typed continuation states survive the DSH
  subprocess boundary, resume reports retain graph and quality state, and
  non-blocking semantic warnings remain visible without blocking valid commits.
- Tightened source fidelity for meeting-like office documents, inferred dates,
  department metadata, and responsibility relations; speaking at a meeting is
  no longer treated as evidence of departmental ownership or responsibility.
- Added child-specific evidence gating for paper-to-Hub routing and durable,
  transaction-linked origins for Agent-confirmed route corrections.
### Documentation and compatibility

- Published the Chinese introduction as a native Markdown reading view with
  inline figures and made it the default README link. The PDF remains available
  for download and printing.
- Kept the public READMEs and Chinese introduction synchronized with the unified
  ingestion architecture, and extended the release gate to require the Markdown
  guide and its version-scope note on every GitHub update. Minor release-policy
  and validation details were updated accordingly.

## [0.3.0] - 2026-09-03

### Highlights

- Paper, meeting, and general-document ingestion now share one validated,
  transactional graph-compilation path. Updates are auditable and cannot leave
  partially written graph state.
- Meeting-minute ingestion now uses one bounded specialist to normalize the
  transcript, compile the Wiki page, and extract semantic relations together,
  with deterministic validation and resumable handoff.
- Semantic failures now use bounded recovery and per-request diagnostics
  instead of repeating entire ingestion jobs blindly.
- Per-source concept descriptions and provenance improve entity matching,
  evidence navigation, re-ingestion cleanup, and Hub maintenance without
  overwriting shared or historical knowledge.

### Other changes

- General reliability, test, and documentation improvements across PDF
  bibliography extraction, Hub lifecycle operations, hybrid retrieval, DSH
  guards, and public-release validation.

## [0.2.4] - 2026-09-02

### Highlights

- Added bounded API Worker ingestion with adaptive reasoning, resumable
  checkpoints, and parallel preparation followed by controlled commit.
- Expanded provenance, graph validation, DSH, visual QA, and editable
  presentation support for agent-driven knowledge maintenance.
- Improved PDF ingestion reliability, bibliographic consistency, author
  validation, batch reporting, and related robustness issues.

## [0.2.3] - 2026-09-01

- Replaced the Chinese introduction PDF with the corrected user-produced
  rendering without changing its documented version scope.

## [0.2.2] - 2026-09-01

- Added the dated Chinese project introduction and its version-scope note.
- Added arXiv and AI-agent citation guidance.

## [0.2.1] - 2026-08-31

- Published external audit artifact `1.1.0` for the post-arXiv manuscript while
  preserving the immutable `v0.2.0` artifact boundary.

## [0.2.0] - 2026-08-30

- Initial public Ran-ASKS release with the source-available engineering
  template and frozen paper artifact `1.0.0`.

[0.3.0]: https://github.com/ranshiju/Ran-ASKS/compare/v0.2.4...v0.3.0
[0.2.4]: https://github.com/ranshiju/Ran-ASKS/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/ranshiju/Ran-ASKS/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/ranshiju/Ran-ASKS/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/ranshiju/Ran-ASKS/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.2.0

[0.12.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.12.0

[0.13.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.13.0

[0.14.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.14.0

[0.15.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.15.0

[0.16.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.16.0

[0.17.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.17.0

[0.18.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.18.0

[0.19.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.19.0

[0.20.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.20.0

[0.20.1]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.20.1

[0.21.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.21.0

[0.22.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.22.0

[0.22.1]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.22.1

[0.22.2]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.22.2

[0.23.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.23.0

[0.24.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.24.0

[0.24.1]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.24.1

[0.25.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.25.0

[0.25.1]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.25.1

[0.25.2]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.25.2

[0.26.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.26.0

[0.27.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.27.0

[0.28.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.28.0

[0.28.1]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.28.1

[0.28.2]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.28.2

[0.29.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.29.0

[0.30.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.30.0

[0.31.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.31.0

[0.32.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.32.0

[0.33.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.33.0

[0.34.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.34.0

[0.34.1]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.34.1

[0.35.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.35.0

[0.35.1]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.35.1

[Unreleased]: https://github.com/ranshiju/Ran-ASKS/compare/v0.36.0...HEAD
[0.36.0]: https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.36.0
