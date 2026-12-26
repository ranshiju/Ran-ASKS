# 开源项目参考记录

> 本文件记录 ASKS 项目参考、借鉴或直接使用的开源项目。每次新增参考时须追加条目，不得遗漏。
> 面向公开仓库的英文摘要与许可证边界见
> `operations/engineering/open-source-assets/THIRD_PARTY_NOTICES.md`。

## 记录规范

- **项目名**：官方名称
- **类型**：`architecture` / `code` / `tool` / `api`
- **参考方式**：`直接依赖` / `架构借鉴` / `API 服务` / `工具内化` / `理念参考`
- **使用位置**：代码路径或模块名
- **参考内容**：具体借鉴了什么
- **首次引用**：日期
- **来源 URL**：官方仓库、项目主页或技术报告；无公开来源时明确记录
- **备注**：许可证、替代方案、是否仍需保留等

## 参考项目

| 项目名 | 类型 | 参考方式 | 使用位置 | 参考内容 | 首次引用 | 来源 URL | 备注 |
|--------|------|----------|----------|----------|----------|----------|------|
| QMD | `architecture` | 架构借鉴 | `.scripts/project_search.py` | 集合范围内先查词汇索引，再按定位读取 | 2026-12-23 | <https://github.com/tobi/qmd> | 未引入运行时、向量或重排模型 |
| Recoll | `architecture` | 理念参考 | `.scripts/project_search.py` | CJK 双字切分，保留两字姓名 | 2026-12-23 | <https://www.recoll.org/usermanual/usermanual.html#RCL.CONFIG.RECOLLCONF.CJKNGRAMLEN> | 独立实现，未复制代码 |
| ripgrep | `architecture` | 理念参考 | `.scripts/project_search.py` | 遍历时剪枝和排除隐藏项 | 2026-12-23 | <https://github.com/BurntSushi/ripgrep/blob/master/GUIDE.md> | 采用本库目录规则 |
| Code Review Graph (CRG) | `architecture` | 架构借鉴 | `operations/engineering/graph.yaml`, `.scripts/engineering_graph.py`, ADR-001 | 持久工程结构、最小上下文、两跳影响半径，以及 v2.3.9 的有界结果、完整性元数据、诚实空结果/失败、merge-base 变更集和直接/间接测试分级 | 2026-07-25 | <https://github.com/tirth8205/code-review-graph> | MIT；独立人工责任图实现，未复制代码，不引入 Tree-sitter/SQLite/MCP/watch runtime |
| DeepSeek Harness (DSH) | `architecture` | 架构借鉴 | `dsh/` | ToolRegistry + Hook 瀑布 + Session log + Guard chain 的 plugin 化设计；`Everything is a Plugin` 理念 | 2026-08-20 | <https://github.com/deepseek-ai/deepseek-harness> | MIT；纯 Python 适配，不依赖 Cordis 运行时 |
| MinerU | `api` | API 服务 | `.scripts/extractor.py` | PDF 结构化提取（Markdown 输出），论文摄入首选引擎 | 2026-07 | <https://github.com/opendatalab/MinerU> | MinerU Open Source License；需 API token；失败不静默回落 |
| BLSC OCR (GLM-4.6V) | `api` | API 服务 | `.scripts/extractor.py` | 视觉模型逐页 OCR，扫描版 PDF 回退引擎 | 2026-08-22 | 无公开仓库；内部 API 服务 | 复用 `.env` LLM endpoint；需 base64 图片 |
| Docling | `tool` | 直接依赖 | `.scripts/extractor.py` | 本地 PDF 提取引擎（独立 venv `.venv-docling`） | 2026-07 | <https://github.com/docling-project/docling> | MIT；论文 PDF 不自动回落，须显式 `--engine docling` |
| PyMuPDF (fitz) | `tool` | 直接依赖 | 2026-12-23 补充 `.scripts/project_search.py` 的 PDF 文本层读取， `.scripts/extractor.py`, `ingest_inbox.py`, `ingest_document.py`, `.scripts/visual_qa.py`, `.scripts/visual_to_editable_ppt.py` | PDF 文字层读取、页面渲染、元数据提取和矢量对象读取 | 2026-06 | <https://github.com/pymupdf/PyMuPDF> | AGPL-3.0；商业许可可选 |
| CodexInspiration | `code` | 工具内化 | `.scripts/extractor.py` | PDF 提取管道整体架构（四级级联、parse-meta 管理），从原项目复制并适配 | 2026-07 | 无公开仓库；个人工具 | 保留本地来源说明 |
| SQLite | `tool` | 直接依赖 | `.scripts/graph_lib.py`, `graph.db` | 图数据库存储引擎 | 2026-06 | <https://www.sqlite.org/> | Python 内置 `sqlite3` 接口；单文件数据库 |
| PyYAML | `tool` | 直接依赖 | 多处配置文件 | YAML 配置解析（`yaml.safe_load`） | 2026-06 | <https://github.com/yaml/pyyaml> | MIT |
| Semantica | `architecture` | 架构借鉴 | `operations/config/graph-schema.yaml`, `.scripts/graph_validate.py`, provenance 与 `temporal_facts` 机制 | 借鉴声明式图约束、可追溯记录和时间有效性，保留 ASKS 的单一图源与 Raw 证据边界 | 2026-08-23 | <https://github.com/semantica-agi/semantica> | MIT；借鉴范围见 ADR-005，不引入 RDF/OWL 运行时 |
| Beads | `architecture` | 架构借鉴 | `.scripts/workspace_state.py`, `operations/WORKSPACE.md` | 借鉴稳定任务 ID、状态转换、审计事件与可压缩投影思路 | 2026-09-07 | <https://github.com/gastownhall/beads> | MIT；未复制代码，不作为运行时依赖 |
| Scry | `architecture` | 架构借鉴 | `.scripts/workspace_state.py`, `operations/WORKSPACE.md` | 借鉴文件为权威、SQLite 可重建索引、适用范围与 supersedes 关系 | 2026-09-07 | <https://github.com/prmichaelsen/scry> | MIT；未复制代码，不作为运行时依赖 |
| Backlog.md | `architecture` | 架构借鉴 | `.scripts/workspace_state.py`, `operations/WORKSPACE.md` | 借鉴 Markdown 事项、明确完成结果和里程碑式组织 | 2026-09-07 | <https://github.com/MrLesk/Backlog.md> | MIT；未复制代码，不作为运行时依赖 |
| Graphiti | `architecture` | 架构借鉴 | `.scripts/workspace_state.py`, `operations/WORKSPACE.md` | 借鉴记忆的时间有效区间、失效和替代链 | 2026-09-07 | <https://github.com/getzep/graphiti> | Apache-2.0；未复制代码，不作为运行时依赖 |
| Basic Memory | `architecture` | 架构借鉴 | `.scripts/workspace_state.py`, `operations/WORKSPACE.md` | 借鉴 Markdown 与派生索引的一致性检查和 doctor 机制 | 2026-09-07 | <https://github.com/basicmachines-co/basic-memory> | AGPL-3.0；仅借鉴架构思想，未复制代码且不作为运行时依赖 |
| python-pptx | `tool` | 直接依赖 | `.scripts/visual_to_editable_ppt.py`, `projects/知识系统研究与建设/ASKS/manu/v9/figures/update_fig3_pptx.py` 及后续稿件版本 | 写入原生文本框、线段、自选图形、自由曲线和 Open XML PowerPoint 对象 | 2026-08-29 | <https://github.com/scanny/python-pptx> | MIT；复杂区域仍按工具契约允许可追踪位图 fallback |
| PPTAgent | `tool` | 直接依赖（隔离试验） | `temp/pptagent-cover-trial/`、`projects/科普与报告/2026-PRL-MPE报告/drafts/封面-PPTAgent试验-20260925/` | 用户授权的单页封面效果试验：宿主编写 HTML，上游 skill 渲染与转换可编辑 PPTX，外部视觉 API 审阅当前页；未接入正式 presentation renderer 或批准事务 | 2026-09-25 | <https://github.com/icip-cas/PPTAgent> | MIT；skill commit `833cda553b343be0e486a93b0b57cac962cdd566`，转换包固定 `pptagent==1.1.37`；依赖隔离在 temp，不注册全局 skill；效果和兼容性以试验回执为准 |

## 待定 / 远期参考

| 项目名 | 参考方式 | 说明 | 来源 URL | 状态 |
|--------|----------|------|----------|------|
| Hermes Agent | 理念参考 | 技能的使用、修订和可恢复归档，保护固定技能和定时任务依赖 | <https://github.com/NousResearch/hermes-agent/blob/e5ca00c84007fb111411de003ab027a8ce3b74f3/apps/docs/content/en/user-guide/features/curator.md#L36-L47> | 2026-12-25 自进化调研，未接入 |
| GEPA-Curator | 理念参考 | 区分任务、工具、环境与提示问题，对照可信的成功轨迹 | <https://github.com/gepa-ai/gepa/blob/a1c0d0339aaac1b547448c3b7f0aa7eab63ecc47/docs/docs/blog/posts/2026-12-08-gepa-curator/index.md#L118-L135> | 2026-12-25 自进化调研，未接入 |
| DSPy GEPA | 理念参考 | 候选修订与独立验证分开，比较多项目标 | <https://github.com/stanfordnlp/dspy/blob/b5fd90a8e23a8721e0e39a5fe16eb2bcdea5870b/dspy/teleprompt/gepa/gepa.py#L553-L562> | 2026-12-25 自进化调研，未接入 |
| OpenViking | 理念参考 | 区分地址、摘要、概览与全文，按需提高读取深度 | <https://github.com/volcengine/OpenViking/blob/bd001fc84791bf01958df7ca9d84850c6050e373/openviking/retrieve/context_assembler/tiers.py#L180-L230> | 2026-12-25 自进化调研，未接入 |
| Open Code Review | 工具候选 | 只评估 ASKS 自身工程代码的 delegation review；其确定性范围能力与工程元图重合，且默认排除测试文件，当前不形成第二个审查范围真理源 | <https://github.com/alibaba/open-code-review> | v1.12.7 已评估，暂不引入；仅在固定样本证明增量收益后试点 |
| Leiden | 理念参考 | 图社区检测（community detection），用于知识结构涌现分析 | <https://github.com/vtraag/leidenalg> | 远期，`projects/科研与论文/知识结构涌现/notes.md` |
| Cordis | 理念参考 | DSH 原版 TypeScript 运行时 | <https://github.com/cordiverse/cordis> | 已决策不接入（ADR-004），Python 适配层覆盖核心概念 |

---

**维护纪律**：每次新增对开源项目的依赖、借鉴或参考时，必须在本文件追加条目。建设任务中 agent 自主判断是否需要更新；使用任务中发现遗漏时提示用户补充。
