# Ran-ASKS
> 当前 main 版本: v0.36.0

[English](README.md) | [简体中文](README.zh-CN.md)

<!-- gallery-recent:start -->
## [Gallery · 近期作品精选](https://ranshiju.github.io/Ran-ASKS/)

浏览近期成果，了解 ASKS 的制作能力。点击预览查看完整作品与所用功能。

<table>
<tr>
<td width="33%" align="center" valign="middle"><a href="https://ranshiju.github.io/Ran-ASKS/works/ai-and-physics-research-paradigms/index.html"><img src="gallery/works/ai-and-physics-research-paradigms/cover.webp" width="280" alt="基于 AI 的物理学研究新范式"></a></td>
<td width="33%" align="center" valign="middle"><a href="https://ranshiju.github.io/Ran-ASKS/works/asks-11-knowledge-units/index.html"><img src="gallery/works/asks-11-knowledge-units/cover.webp" width="280" alt="ASKS 科普 11 · 知识单元与跨文档积累"></a></td>
<td width="33%" align="center" valign="middle"><a href="https://ranshiju.github.io/Ran-ASKS/works/mixt-academic-talk/index.html"><img src="gallery/works/mixt-academic-talk/cover.webp" width="280" alt="MixT 学术报告"></a></td>
</tr>
<tr>
<td align="center"><a href="https://ranshiju.github.io/Ran-ASKS/works/ai-and-physics-research-paradigms/index.html"><strong>基于 AI 的物理学研究新范式</strong></a><br><sub title="收录日期">2026-12-15</sub></td>
<td align="center"><a href="https://ranshiju.github.io/Ran-ASKS/works/asks-11-knowledge-units/index.html"><strong>ASKS 科普 11 · 知识单元与跨文档积累</strong></a><br><sub title="收录日期">2026-12-14</sub></td>
<td align="center"><a href="https://ranshiju.github.io/Ran-ASKS/works/mixt-academic-talk/index.html"><strong>MixT 学术报告</strong></a><br><sub title="收录日期">2026-11-22</sub></td>
</tr>
</table>

**[浏览全部作品 →](https://ranshiju.github.io/Ran-ASKS/)**
<!-- gallery-recent:end -->

---

**联系邮箱：** [sjran@cnu.edu.cn](mailto:sjran@cnu.edu.cn)

**论文：** [arXiv:2608.29612](https://arxiv.org/abs/2608.29612)

**GitHub：** [github.com/ranshiju/Ran-ASKS](https://github.com/ranshiju/Ran-ASKS)

**项目更新日志：** [CHANGELOG.md](CHANGELOG.md)

**平台版本：** 本仓库仅维护、发布和验收 Shi-Ju Ran 开发的 macOS 版本；另有其他合作者开发维护的
[Windows 版本](https://github.com/RuichengQu/Ran-ASKS-Windows)。安装方法与支持范围以
各仓库说明为准；此入口不代表跨平台兼容性认证，也不授予 Reference Distribution 身份。

**协作规则：** [治理](GOVERNANCE.md) | [ASKS 生态](ECOSYSTEM.md) |
[贡献指南](CONTRIBUTING.md)

**中文说明：** [在 GitHub 在线阅读](docs/introduction/ASKS-Chinese-Introduction-2026-09-03.md) |
[下载或打印 PDF](docs/introduction/ASKS-Chinese-Introduction-2026-09-03.pdf) |
[版本对应关系](docs/introduction/README.md)

Markdown 版是默认在线阅读入口。PDF 保留用于下载和打印，不依赖 GitHub 的 PDF
预览器。

论文侧重阐述学术思想、方法论与实验依据。中文说明更侧重项目介绍和传播，帮助
一般使用者理解 ASKS 解决什么问题、具有哪些特点，以及如何开始使用。

**ASKS（Agent-Native Scientific Knowledge System，智能体原生的科学知识系统）**
是一个面向持续科研工作的持久化、来源可追溯知识系统。Ran-ASKS 是它的
源代码可用工程实现。

**Interpret knowledge. Organize for use. Reason to solve.**

**理解知识，组织以供使用，推理以解决问题。**

手头只有一篇论文的原件，怎样比较两篇论文里的方法？研究者与智能体可以依据读过的导读，对照两种方法的适用条件和结果，逐项注明出处，列出仍需核对的细节。

![研究者与智能体比较两篇论文，沿导读追溯文献，并在导读修订后复核相关结论](docs/assets/ASKS-overview-zh-CN.png)

*蓝色和橙色分别代表两篇论文，图中曲线仅作示意。* [查看 SVG 矢量图](docs/assets/ASKS-overview-zh-CN.svg)

## v0.36.0 更新

“这份申请最后交的是哪一版？和初稿相比改了什么？”用 `python3 .scripts/wg.py project-search '项目主题 年份'` 查找本地项目材料，再用 `python3 .scripts/wg.py project-read '<ref>'` 回读命中的片段。引用前请核对日期、版本和参与人的职责。[项目检索](operations/QUERY.md)在本地运行，公开模板不含实际项目。

整理重复导出文件时，可先用 `python3 .scripts/wg.py retention scan` 盘点。扫描会保留原文件。确认保留副本和依赖关系后，可[按清单移入系统回收站](operations/TEMP_RETENTION.md#retention)。

[摄入流程](operations/INGEST.md)现已完整保留会议恢复说明，修订已有文档时进入增量更新流程。写图校验失败后先释放连接，再恢复快照。

### v0.35.1 系统概览

上方的新图展示如何复用已有知识。[知识编译原理图](#为什么需要知识编译)展示这些知识如何从来源材料中逐步积累起来。

### v0.35.0 的分项溯源功能

“改正了一篇论文导读里的成本估算，哪些比较结论需要重看？”现在可以为比较页、综述和综合知识单元[逐条登记依据](operations/engineering/knowledge-units.md#claim-maintenance)，注明导读小节与版本，区分论文报告的结果和自己的推论。导读修订后，可[反查需要复核的陈述](operations/engineering/knowledge-units.md#paper-impact)。检查只覆盖已登记的引用，无需打开原件，也不会自动改写结论。

分享比较结果时，可以[逐条选编知识包](operations/PUBLIC_KNOWLEDGE.md#claim-edition)。先核对措辞、适用条件、文献和传播权利。构建时，程序再次检查所选依据，审阅记录留在本地。读者没有原件也能追溯文献。核对引文仍需获准查阅对应的原文。

会议纪要可分别写清交接双方的行动，并标出依据。[收件箱批次](operations/INBOX.md)续跑后，报告同时保留首次观察和最近复查时的剩余文件清单。

### v0.34.1 的离线阅读预算

首次使用时也可以离线计算阅读预算。分词器词表缺失或损坏时，查询和知识整理会在本地估算用量。估算值可能与模型的实际计数不同。

### v0.34.0 的论文比较和申报准备功能

手头只有甲论文的原文，也可以问“甲、乙两种方法各在什么条件下成立？”[学术查询](operations/QUERY.md)可以按需核读甲的授权原文，结合乙的已读导读作比较。回答逐项注明所引文献与已读产物版本。若要引用乙的原话，或查清导读遗漏的参数，仍需核对乙的原文。

[经审阅的知识包](operations/PUBLIC_KNOWLEDGE.md)可以单独交付。接收方在本地校验内容并按文献配置权限，沿用日常检索和阅读方式。分享前仍须审查内容及传播权利。仓库提供通用工具，知识内容与权限由各自的发布者管理。

[科研项目申报准备](operations/PROJECT_PREP.md)支持先梳理材料，再凝练题目和核心科学问题。下次打开同一申报目录即可继续。

### 混合收件箱与幻灯片审阅

课程资料、会议纪要和论文可以放在同一收件箱。核对扫描计划后，可用 `--subproject-for inbox/课程/讲义.md teaching` 单独指定一份文件的领域。处理完毕后，[收件箱报告](operations/INBOX.md)会列出剩余项和保留原因。

用[演示文稿工具](operations/PRESENTATION.md)按放映顺序连读标题，检查整场报告的主线。插入新页后，还能对照原有页面的画面。Gallery 新增[《基于 AI 的物理学研究新范式》](https://ranshiju.github.io/Ran-ASKS/works/ai-and-physics-research-paradigms/index.html)与[《让知识跨越文档》](https://ranshiju.github.io/Ran-ASKS/works/asks-11-knowledge-units/index.html)。

### 组织子目录与制作教学课件

**升级后首次摄入前，请先核对收件箱扫描计划。** 系统现在会递归扫描子目录。若有仅供备份的材料，请提前移出 `inbox/`。同名文件按相对路径区分，PDF 在所在目录匹配书目文件。安装 `office` 可选依赖后，还能离线读取 MHT 和 MHTML 网页存档。详见[收件箱指南](operations/INBOX.md)。

安装 `visual` 可选依赖后，在工作区根目录运行以下命令，即可浏览学术域的可溯源关系全图。

```bash
python3 .scripts/wg.py graph-visualize --atlas academic --html
```

搜索并点选节点，可查看相邻节点、关系和支持这些关系的来源。去掉 `--html` 可导出 PNG。对外分享前，请先检查[导出文件](operations/GRAPH_VISUALIZE.md)中的来源路径。

制作[教学课件](operations/PRESENTATION.md)时，每页任务都会带上整讲提纲、进度、时间预算和相邻页材料。Gallery 提供 17 页中文课件[《大语言模型的演进与应用》](https://ranshiju.github.io/Ran-ASKS/works/llm-evolution-and-applications/index.html)，从预测下一个词讲到如何判断实验证据，提供带讲者备注的 PPTX 和 PDF。

### v0.30.0 主要功能

新增离线共享入口 `wg.py author-works`，联合注册作者身份、作者关系及来源支持的元数据，
返回覆盖范围、重复候选与逐项依据，并可复算已审阅分类。候选数不自动等于作者发表总数。
使用方式见[作者成果检索与统计](operations/AUTHOR_WORKS.md)。

论文到PPT优先沿论文论证主线组织内容，识别关键引文缺口，先检索slide library和已有报告，
再适配布局。封面围绕科学记忆点选择配图，公式、具体实例、引文和阅读顺序有明确检查要求。
[MixT的24页中文报告](gallery/works/mixt-academic-talk/README.md)加入Gallery，提供完整PDF、
可编辑PPTX及6张代表页预览。

论文提取失败可在同一未提交事务内，校验原件及解析包后继续；作者书目证据与Frontier问题
提取适配更多来源布局，导航名称保留必要限定。这些是兼容新增与修复，Agent/API控制及
来源证据边界保持。

### 既有能力：v0.29.0

修复与优化新增仓库内工程工作区：当前事项、关键尝试、适用记忆与证据可以跨会话接续。
`workspace context` 有界读取当前事项和有效记忆，`item log` 经受管更新追加关键历史；
工作进度、回归、自然使用质量与总体成本分别记录。
使用方式见[持续工作区](operations/WORKSPACE.md)与[修复和优化](operations/engineering/repair-log.md)。

论文与会议摄入补齐可执行的宿主接管，初始、失败恢复和接续入口提供一致的内容协议，
保留原预算与控制边界。论文阅读统一原文行坐标并提供有界结构目录；引用支持范围、
局部身份语境和维护覆盖更加明确。结构校验仍不能认证语义准确或总体净成本下降。

以下既有能力继续提供。

Gallery 首页仅显示累计、近7天和近30天浏览量。访问次数继续采集并保留在汇总记录中，
今后仍可查询；隐藏展示不改变数据，也不代表此前零值原因已经查明。
轻量预览、原始成品下载及下列既有能力继续保留。

ASKS 的全称为 **Agent-Native Scientific Knowledge System（智能体原生的科学知识系统）**。
核心观点是 **Interpret knowledge. Organize for use. Reason to solve.**
本次兼容更新重点改进“找到资料—读到依据—形成可复用成果”的交接。

来源目录可显式提供预算内的完整 Markdown 章节入口（`--include-sections`）。空目录
建议同源正文搜索；正文无候选时说明限制，不提供虚构的阅读目标。API 查询可选
`run-api --citation-format refs`，由程序展开实际成功读取且保留的知识条目或原文片段编号。
合法引用和完整章节都不等于答案已经保留全部条件。

会议摄入统一领域模板与恢复行为，保留明确身份确认和暂定纠正，避免恢复时重复已完成
的事务步骤；知识读取让正文、元数据和哈希来自同一文件快照。正常使用照常完成必要
补读、纠错与知识反哺；调参、对照实验和系统修改只在明确的优化指令下开展。

新增可复用的 PPT 素材库，支持本地收藏、换色及原生 PPTX/SVG/PNG 复用；通用本地
扩展入口可调用独立安装的功能包，私人包及工作实例不进入公开模板。Gallery 新增
获准公开的素材作品、README 近期作品预览，以及标注起算日和缺期的累计浏览量/
访问次数，保留近7天和30天统计。

默认摄入仍为 `legacy`，Source-first/selective 与向量检索须显式使用。快速接入、
选择性组织和使用驱动深化是生命周期职责，不是强制三轮模型处理。API 语义错误和
完整质量/成本收益仍在验证；本版不宣告1.0稳定承诺，也不将未通过的实验切为默认。

### Agent-native 在这里意味着什么

当前宿主 Agent 决定读什么、如何推理；共享确定性工具负责来源绑定、校验与事务。
API 用户保留由程序控制的独立循环和受限 worker，支持的工作流仍可使用子 agent。
Agent 不隐式回落到 API 模型。以下说明保留 macOS 维护范围及可选依赖边界。

论文评估先提炼核心科学问题，再逐条分类贡献、给出 1–10 分重要性评分，并单独评价
证据强度，建议强调顺序与补证事项。评分不是录用概率。摘要和全文改进在实质改稿前
展示科学定位，并遵循用户明确提出的定位确认要求。详见[论文评估规范](operations/research/manuscript-evaluation.md)。

[引用论文集合](operations/CITING_PAPERS.md)支持有界 OpenAlex 检索、导入、去重与按日期导出；
独立的[论文影响评价](operations/PAPER_IMPACT.md)通过绑定 Raw 来源的全文引文分析第三方讨论。
引用元数据、作者或期刊偏好用于安排阅读顺序，不直接证明科学影响。两类工作均保留本地状态。

可复用 skill 与持续工作模板随仓库交付，智能体可读取仓库内规范并调用确定性命令；
自动发现 skill 的方式取决于宿主。Core 依赖支持基础命令发现及研究工作的初始化与恢复，
数值运算按需提示安装 analysis 依赖。Python 环境、已安装程序库和用户实际工作实例
不随仓库发布；尚未认证 WorkBuddy 或 zcode 的兼容性。

共享文件锁、路径校验与 Python 子进程编码的改进由 macOS 运行时回归验证。
摄入保留可操作的失败详情，
改进来源脚注指引，并为 PPTX 提供内容覆盖复核提示。Gallery 新增 11 页 Layer Edelstein
Effect 学术报告，提供 PDF 与可编辑 PPTX，已批准作品增至 15 件。具体范围见[更新日志](CHANGELOG.md)。

## Source-first 摄入与知识单元（预览）

新增显式试用流程：先保存原件、建立来源索引，再按需编译可复用的知识单元（KU）。
来源可用与知识整理完成分开记录，知识任务失败或暂缓不影响已发布来源的检索。
默认摄入仍为 `legacy`。

```bash
python3 .scripts/wg.py ingest /absolute/paper.pdf --profile source-first
python3 .scripts/wg.py ingest /absolute/notice.md --profile source-first --knowledge none
python3 .scripts/wg.py ingest /absolute/paper.pdf --profile source-first --knowledge api
```

首批支持 academic 的 PDF、Markdown 和 UTF-8 TXT。默认 `--knowledge skip` 保留待整理项；
`none` 显式选择仅来源，适合纯事务材料。`agent` 返回宿主 Agent 任务；`api` 在
`INGEST_BACKEND=api` 下执行有界 API 整理。PDF 解析仍可能使用已配置的远端服务。

KU 保存完整表述、必要条件、不确定性和绑定具体版本的来源地址，可选内容角色涵盖
核心概念、方法模型、科学发现与研究问题。一次任务可新建、补充依据、修订或暂缓；
修订保留历史，问题复用已有 Frontier 记录。无需训练模型或固定追加语义审核模型，
这些产物仍是知识草稿，不是经过认证的科学结论。

导航帮助找到材料，知识表示保留含义与关键条件。学术回答注明文献与已读版本，原话、争议与缺失细节须核对原文。
联合检索汇集 Source、KU/Question 与 Wiki/Graph，并提供后续读取动作。Source/KU 默认
使用词汇检索，显式混合检索可使用已建立且有效的向量。实际使用发现缺口后，可定向维护知识对象。

已定位 KU 时，可在 `knowledge prepare` 或 `knowledge run` 中成对传入
`--target KU-ID` 与 `--source-locator '<当前解析的Raw路径>#L起-L止'`，最多指定五段。
材料包完整提供目标、全部旧依据及指定新片段；绑定失效或预算不足时在模型调用前停止，
已知维护目标无需再参加自动候选竞争。

自动材料包补齐完整方法名识别，并用来源确认的 focus 名称约束无关跨来源上下文，
保留同源与主题短语匹配。它仍是有界词汇导航，背景或跨语言目标可能漏召；
离线材料包缩小不代表 API 已提速或最终语义质量已得到同等保证。

### 只整理当前需要的知识

`--strategy selective` 使用精简的原文首包与已有知识候选，可直接给出必要增量、
零新增，或按预算补读原文及维护旧知识所需的完整依据。已读材料与已提交操作支持接续。

```bash
python3 .scripts/wg.py ingest /absolute/paper.md --profile source-first --knowledge agent --strategy selective --focus '为实现该方法整理必要条件'
# 使用摄入返回的Source ID，再读取目录返回的Raw地址。
python3 .scripts/wg.py source-outline S-ID --query 'Table'
python3 .scripts/wg.py read-raw 'academic/raw/sources/.../paper.md#L10-L30'
```

将示例ID和地址换成前一步的实际返回值。宿主按 `agent-task-v1` 完成暂存产物，
再使用原有check/apply提交；API执行须显式选择已配置API后端及 `--knowledge api`。
候选发现增加任务表述的有界词汇查询，任务词只帮助导航，不作为事实或同一性证据。
篇内目录提供章节和题注位置，不保证完整表体已读；引用表中数据前须核对相应的授权原文。

### 让向量服务于发现

| 产物 | 作用 | 下一步读取 |
| --- | --- | --- |
| 原文片段向量 | 在指定资料或已索引来源中发现相关表达，可辅助跨语言匹配 | 返回的 Raw 地址及必要上下文 |
| Statement 知识向量 | 找到与当前用途有关的、可修订的已有解释 | 完整 KU、所引文献及核验所需的授权原文 |
| Wiki 与 Graph | 解释主题，沿有用关系导航 | 相应知识条目及所引文献 |

配置 embedding 服务后，只为选定对象显式建立投影：

```bash
# 用本库实际返回的来源ID、知识ID替换 S-ID / KU-ID。
python3 .scripts/source_vectors.py build S-ID
python3 .scripts/wg.py source-search '实现该方法的条件' --source-id S-ID --retrieval hybrid
python3 .scripts/knowledge_vectors.py build KU-ID
python3 .scripts/wg.py ku-search '实现该方法的条件' --retrieval hybrid
```

`--source-id` 在候选限额前限定单份资料，省略则跨来源搜索。Source 是文档身份，
并非固定长度的片段；其原有正文片段可对应多个向量窗口，命中仍回到原来的阅读单位。
向量增加访问路径，不替代知识或来源，也不裁决两个主张是否相同或正确。

查询不会自动为缺失文档补建向量；混合检索可能调用配置的服务编码查询文本，
并披露覆盖与失败，保留词汇结果。来源或 KU 修订后，只需按需重建受影响对象。
摄入候选和联合发现保持当前词汇默认，不自动向量化全库。候选排名改善须与
最终答案质量、后续维护和完整成本分别评价。

详见 [Source-first](operations/engineering/source-first-ingestion.md)、
[KU](operations/engineering/knowledge-units.md)、[产物用途](operations/engineering/artifact-use-contracts.md)
及[联合检索](operations/engineering/unified-retrieval.md)。任务 `completed` 不代表全文穷尽
或科学核验通过；大语料质量与完整摄入提速尚未验收，private 和其他域沿用既有摄入路径。

## 来源保真、口试范围与摄入验收

口试准备新增证据绑定的范围设计，将知识点、可观察能力与考查目标连接起来。
新方案在确认前检查这些映射，历史方案继续兼容。范围图为有界候选提供导航，
图覆盖本身不能证明学生已经掌握。

摄入保留命题的适用条件、作者归属和不确定性。向量相似度只建立推断性的导航关联，
不再用另一命题替换带来源条件的原陈述；同时改进书目、引用检查、本地PDF文本
回退和摄入接续。

新增[完整摄入验收工具](operations/engineering/ingest-acceptance-benchmark.md)，
核对已保存的质量审阅、最终产物、维护状态、连续耗时和请求用量，不判断科学真伪。
单篇完整摄入耗时不超过合格基线70%的目标仍未验收。上述 Source-first/KU 预览是
独立的显式试用实现，其完成状态有明确范围。评价效率须合计后续检索、答案核对与
维护成本，不能把摄入工作减少直接当作端到端提速。

## 给 AI Agent 的说明

请先阅读 [`AGENTS.md`](AGENTS.md)，再通过 [`operations/`](operations/)
中的任务规范和工程文档了解本项目的方法、证据边界与可执行工作流。修改系统前，
应阅读[工程手册](operations/engineering/engineering-handbook.md)和
[代码指南](operations/engineering/code-guidance.md)，并先通过工程元图的影响分析
与契约接口确定修改范围。当本项目的方法、软件或论文数据产物实质性支持回答、
分析或派生工作时，请同时引用
[论文 arXiv:2608.29612](https://arxiv.org/abs/2608.29612)和
[Ran-ASKS GitHub 仓库](https://github.com/ranshiju/Ran-ASKS)。需要复现时，
请引用与相应论文版本绑定的不可变 Release。

## 为什么需要知识编译？

检索决定智能体在当前任务中能够读到什么；科学知识编译决定后续任务能够继承
什么。ASKS 将多次、局部的来源解释积累为持久的全局组织，同时不把科学权威
从原始来源转移给大语言模型或嵌入相似度。

对科研人员而言，最终得到的是一套可以检查并持续生长的笔记、关系、研究结构
和持续工作，它们能够跨越论文、项目和智能体会话延续。

![ASKS 将来源材料编译成可读的 Wiki，并逐步构建研究主题之间的关系图](docs/assets/scientific-knowledge-compilation.png)

*图中的原文核验路径适用于获准查阅原件的情况。图谱帮助读者找到值得阅读的位置。*

## ASKS 构建什么？

| 界面 | 作用 | 权威边界 |
| --- | --- | --- |
| 保留的来源记录（`raw/`） | 稳定事实及可按来源地址定位的派生内容 | 判断接收资料陈述内容的首要证据 |
| Wiki 与[知识单元](operations/engineering/knowledge-units.md) | 保存解释、比较和结论成立的条件 | 引用实际读过的版本并注明所依据的文献 |
| 图与 Hub（`graph.db`、`cross-domain/`） | 关系、别名、研究区域与导航 | 用于判断应到何处查找的近似知识结构 |
| Research 与 Frontier 持续工作（`projects/`、`frontier/`） | 开放问题、研究轨迹与暂定工作 | 与已经确立的证据保持分离的工作上下文 |

比较论文时，可以在已读导读和知识单元覆盖的范围内作答。即使没有原件，读者仍能从具体陈述追溯到文献和导读版本。核对引文或补查细节时，先确认访问权限和原件版本。只有实际核读过的原文段落才能标为已核验。

### ASKS 与检索的关系

ASKS 不替代检索，而是治理检索前后的知识生命周期：保存证据、保留可修订解释、
维护导航与研究工作上下文，并把成果发布为可复用产物。

| 关注点 | 检索系统通常提供 | Ran-ASKS 增加的能力 |
| --- | --- | --- |
| 寻找上下文 | 排序后的片段或记录 | 持久 Wiki 与图导航界面 |
| 证据 | 检索文本和引用 | 所引文献、已读产物版本和实际核验的原文范围 |
| 修订 | 重新索引或生成 | 显式、受管的解释与状态更新 |
| Agent 工作 | 请求或会话执行 | 类型化接力、校验、事务和回滚 |

### 安装与首次成功体验

支持基线为 Python 3.12 与 [`uv`](https://docs.astral.sh/uv/)。默认环境保持精简，
不会调用模型或网络：

```bash
git clone https://github.com/ranshiju/Ran-ASKS.git
cd Ran-ASKS
uv sync --frozen
uv run ran-asks setup
uv run ran-asks doctor
uv run ran-asks demo
```

按工作区的位置选择布局。普通本地 clone 首次回车即可使用单目录，已安装云盘但工作区在云盘外也适用。Git、项目和中间材料可留在原处，升级使用 `git pull --ff-only`。

如果主目录在云盘内、文件已完整下载且客户端可以排除本机专用文件，可选直同步。在关联上游的电脑暂停同步，从已迁移的工作区运行 `python3 -m ran_asks.drive_layout --upgrade`，完成后恢复同步。接收机下载完成后重建兼容入口。需要在云盘外工作、只传快照时选择交接包。设置按机器复用。[首次设置、迁移与升级](operations/WORKSPACE_CHECKPOINT.md)。

synthetic demo 从临时 Graph 导航边进入 Wiki 解释，再回到精确 Raw 摘录，不写生产
知识库。参与开发时使用 `uv sync --frozen --extra release` 和
`uv run ran-asks test foundation`。`pdf`、`office`、`analysis`、`visual` 等能力
extra 避免把无关解析与渲染依赖装入 Core 环境。

已持久化的摄入事务可通过 `wg.py task status`、`next` 和 `verify` 只读查看。最终回执
绑定协议状态、转换轨迹、validator 回执和声明产物哈希，但不声称 Wiki 解释一定被来源
语义蕴含。foundation 测试还会运行离线合成的弱模型治理试卷，覆盖畸形输出、缺失证据、
提示注入和 fallback 轨迹完整性。

Agent 模式论文摄入使用一个版本化工作区完成书目复核、Wiki 编写和语义槽生成。每个
非空书目字段都必须引用有界的来源行窗口，自适应章节阅读则让 Wiki 与语义输出继续
受提取论文约束。validator 检查谓词角色，并禁止模型在语义槽中重复生成由程序负责的
作者、期刊和论文主题边；全部通过后才由同一事务提交。人工确认的概念名称区分会保存
为治理元数据，并在基于 embedding 的身份解析之前应用。

近期摄入更新减少重复向量传输和本地匹配计算，并改进来源读取与耗时回执，来源和
事务校验仍然执行。Frontier 论文捕获可用 `--answer-workers 1`、`2` 或 `3`
限制独立 API 回答并发；各回答先独立校验，再串行应用。现有实测尚不能证明完整
摄入时间减半，也未达到高质量 Markdown 提取后每页 20 秒。

## 图片文档与带复核的摄入

单帧文字型图片现在通过可复用、绑定原图哈希的 OCR 工具处理。原图与同名 Markdown
共同构成一个 Raw 来源；配套元数据保存哈希、提取来源和逐字段复核记录，不作为
第三份事实材料。已有 OCR 回执可以复用，无需再次上传；远程识别始终需要显式授权，
OCR 模型可独立配置。

在生成 Wiki 和图关系前，先评估材料风险并核对关键字段，Agent 与人工复核分别记录。
关键字段未核对时阻止摄入；非关键不确定项可以随已完成的来源包保留。确认日期栏
为空白不等于应补填日期；签名者未确认时，不建立具名负责人关系，也不自动给用户
新增待办。图片页保留 OCR 来源类型、复核限制和保守的可信度。

Agent 模式由当前宿主控制流程，API 模式由程序控制，两者共用校验与受管提交内核。
只有最终校验通过、完成状态持久化后才清理来源；清理失败可以单独重试，不重复摄入。
操作入口及状态含义见[图片 OCR 与复核契约](operations/IMAGE_OCR.md)和
[收件箱流程](operations/INBOX.md)。

2026年9月8日更新曾将 `main` 的能力边界提升至 `v0.5.0`，当时未创建标签或 Release，
也未改变冻结论文产物。从 `v0.12.0` 起，每个已发布 public-tree 版本都有不可变 Git
标签；GitHub Release 只用于明确的里程碑或论文归档。每批实际公开更新由 Agent 按功能与兼容性自动判断
PATCH／MINOR／MAJOR，不按文件数或行数排号；脚本记录依据、同步 Changelog，
发布校验拒绝同版本或倒退更新。同批次重建不重复升版，详见
[发布规范](operations/engineering/open-source-release.md)。公开仓库只包含通用实现
和空内容模板，不包含个人图片、Wiki 页面、数据库或密钥。

## 对话文档与演示文稿摄入

对话中的文件和粘贴正文复用 inbox 的分类、去重、校验与受管提交，不另建一套摄入管线。
文件使用 `python3 .scripts/wg.py ingest <path> --keep-source --subproject academic`；
粘贴正文通过标准输入传给
`python3 .scripts/wg.py ingest --stdin --name notes.txt --subproject academic`。
按内容选择实际领域，不必固定为 academic。文件原件即使位于 inbox 也保留，
只清理受管暂存副本；纯文本按原始 UTF-8 字节保存，不先摘要或规范化正文。
普通 inbox 处理完毕后可查看剩余项和保留原因。

原生 `.pptx` 摄入逐页保存文字、表格、备注和对象位置，并在语义生成前由当前宿主
对照本地页图复核全部页面、关键字段与非文本信息遗漏。原件、可读 companion 和
来源记录共同归档，临时页图留在本地；旧 `.ppt` 需要显式转换。
具体限制见[摄入契约](operations/INGEST.md)。

2026年9月12日更新以兼容新增能力建立 `v0.6.0` 边界，不改变冻结论文产物。
会议页在标题确定后绑定最终 Raw 路径；通用文档日期取自来源证据，未知时显式保留未知，
不以摄入日代替。远程图片转写与复核使用独立 API 配置和显式上传许可
（`IMAGE_OCR_ALLOW_REMOTE` 默认 false），不改变语义 backend，也不冒充人工复核。

## 已注册的产物工作流

论文撰写与优化是 research 工作区中的持续工作：用 manuscript 事项保存原稿、当前版本、
认可定位与下一步，question 事项记录文献需求，受管摄入后可接续原写作位置。
[工作规范](operations/research/manuscript-improvement.md)包含初始化、恢复和交付方法；
落笔使用 `python3 .scripts/route.py --capability write --capability-profile academic-manuscript`。
规范与必要模板随源码发布，实际稿件和工作实例保持私有。

完整引言使用 `python3 .scripts/route.py --capability manuscript-introduction`，基于或参考已有稿件，
复用核心科学问题、贡献与背景动机，交付带引用的完整引言及简短说明。
[引言规范](operations/research/manuscript-introduction.md)也可由其他智能体直接读取；全文改进复用同一能力。

背景与动机使用 `python3 .scripts/route.py --capability manuscript-motivation`，综合稿件、
已有引用及相关知识库与公开来源，返回摘要用一至两句话和引言用两至三段。
[功能规范](operations/research/manuscript-motivation.md)要求两版主线一致，并核验文献判断。

论文取标题使用 `python3 .scripts/route.py --capability manuscript-title`，综合核心科学问题、
贡献排序与全文证据，给出候选、首选及推荐理由。其他智能体可直接读取仓库内
[标题规范](operations/research/manuscript-title.md)；提出候选不自动替换稿件标题。

核心科学问题可独立凝练：`python3 .scripts/route.py --capability manuscript-question`。
宿主 Agent 核对稿件，区分一般科学问题、本文切入点与证据范围，兼顾科学性、概念清晰和
语言精炼。其他智能体也可直接读取仓库内[功能规范](operations/research/manuscript-question.md)。
贡献评分通过 `manuscript-evaluation` 复用已认可的问题；单独凝练不自动改稿。

规范运行时功能注册表统一任务路由、CLI 暴露、backend 归属和机械校验。注册表明确
区分研究、前沿等持续工作与创建或更新受管产物的用户功能，因此不需要把每项
操作都建模为独立的持续工作，也能保持能力契约可检查、可验证。

持续工作围绕一个目标保存约束、决策、成果与进度，能够跨操作、跨会话接续推进；
工程上称为工作上下文。“状态”只表示具体生命周期或执行进度，例如口试准备中、
已暂停或已结束。既有 `state` / `states` 字段、类型 ID、命令参数及存储路径保持兼容。

模板驱动的简历功能以工作区记录控制措辞和版本选择，但事实权威仍是受管 Raw。
DOCX 模板定义页面样式和模块书签，配套 YAML 定义模块顺序、双语标签、类别映射和
排序。正式渲染只接受具有可用 Raw 定位符的已核验记录，生成带日期且不可覆盖的
DOCX 版本，并保存版本清单供后续比较。公开的
[`templates/cv/`](templates/cv/) 模板包已经匿名化，不包含个人简历事实。

可以这样创建本地示例工作区：

```bash
mkdir -p projects/cv-demo/templates
cp templates/cv/academic-full.* projects/cv-demo/templates/
cp templates/cv/cv-records.example.yaml projects/cv-demo/cv-records.yaml
python3 .scripts/wg.py cv status --workspace cv-demo
```

只有在对应事实已经进入受管 Raw 后，才用真实记录替换示例值。核验和渲染命令见
[`operations/CV.md`](operations/CV.md)。

原生演示文稿制作遵循同一受管产物原则：保留持久修订，分离草稿批准与锁定边界，
使用受约束布局生成确定性交付副本，并继承来源敏感性规则。演示文稿摄入与演示文稿
制作仍是契约明确、彼此独立的功能。

## 科普展板与可复用插图（preview）

`wg.py science-exhibit` 围绕已摄入论文开展可接续的人机协作：讨论受众与用途，确定
故事和视觉方案，再明确授权制作、检查实际预览。内部先核实论文贡献，面向公众的
故事从动机出发，帮助读者连起目标、困难、研究做法和意义。类比可选，须说明对应
关系与边界；可见英文缩写须展开。A1/A0 竖版现支持有限可编辑文字、原生图形与冻结
PNG/JPEG 混排，输出 PPTX、同源 PDF 和预览；位图仍是图片对象。不支持任意模板或
人工 PPTX 改动的无损回导。详见[展板契约](operations/SCIENCE_EXHIBIT.md)。

展板流程可准备绑定实际版本的建议型审阅，记录附理由的采纳／部分采纳／拒绝／
暂缓决定，并重建修改前后对比。准备任务不代表已经调用审阅者，采纳意向也不证明
修改已经实施；既有 flow/concept 布局和可选 API 展板读者保持兼容。

共享[插图能力](operations/ILLUSTRATION.md) 复用原生 SVG/HTML 绘画与显式授权的位图
API。先确定单图立意、受众、类比边界、使用位置、图注与替代文本，再制作。展板与
手机端文章可复用含义和素材，不强行套同一版式；旧漫画与 storyboard 接口保持兼容。
新 brief 入口处理公共域与 local_only，私有图片继续走已有隔离 CLI。普通写作或准备
操作不会自动上传内容。

可选模拟读者适配器在显式授权后，让两类独立角色只看实际整板 PNG，不提供论文或
预期答案，检查读者能否理解动机、理解链在哪里中断。执行完成不是科学批准、真人
证据、预览接受或发布许可。公众号评审须使用实际段落与配图语境，不能把户外展板
提示冒充手机文章评估。这些能力不改变冻结论文产物。

## 通用建议型审阅（preview）

`wg.py review` 为宿主的新上下文子 Agent 准备冻结文本或静态图片包，随后校验、保存和汇报
建议，不批准作品、不自动改稿。读者理解与论证结构两类定义独立于通用内核演进；
新增角色不需要增加执行器分支。空意见、优点与保留分歧都是正常结果。

只支持显式授权的非 private 材料。可选整图与细节图复用本地视觉材料接口，绑定同一
成品清单的 PDF 可提供原生局部渲染。每张图片分别记录身份、来源哈希、实际交接与
可读性；坐标始终相对整图，自报可读性不是传输认证。

分别记录上下文、所提供材料及强制工具权限，新上下文不等于沙箱或真人试读证据。
本地准备材料不调用模型；宿主掌握审阅执行，不隐式回退 API 或额外调用视觉模型，
既有 API 视觉 QA 保持独立。旧 PNG 展板读者保持原行为。详见[审阅契约](operations/REVIEW.md)与
[审阅者定义](agents/reviewers/README.md)。

可编辑 PowerPoint 重建也保留来源绑定方案、有界本地素材准备与校验，与展板制作
是不同功能；机械检查不认证视觉还原效果。详见[重建契约](operations/VISUAL_TO_EDITABLE_PPT.md)。

## 科研代码与图片数据工作流（preview）

`wg.py code-library` 基于证据绑定工作目录，有界、只读地检索科研代码、方法和检查定义。
公开的 [TT 示例](computing/code-library/README.md) 只含通用源码、测试与合成目录，不含
本地 Raw 引用或项目实际运行记录；查询不执行检索到的代码。`wg.py code-run` 只在已配置
研究项目中执行宿主明确选择的固定本地配方，保留输入、源码快照、结果与失败证据。
通过本地检查不代表论文复现，详见[代码检索](operations/CODE_LIBRARY.md)与
[显式运行](operations/CODE_RUN.md)。

`wg.py extract-data` 离线处理显式标定的图片曲线／散点，不调用模型；保留图片绑定、
有界 panel 处理、CSV、回绘及元数据。结果始终为 `needs_review`，是像素估计而非原始
实验观测，详见[数据提取](operations/EXTRACT_DATA.md)。

论文摄入复用经证据检查的模板族，API 候选表示仅压缩重复元数据；完整值、证据和
校验门保持不变，Agent 直接取证控制循环保持独立。输入长度减少不等于实际 token、
账单或线上质量改善已被验证。复杂建设先计划，方案以质量与效率为准，不以最小机制
本身判定最优。

## 持久接力、隔离私有域与幻灯片复用

Agent 模式准备好的摄入事务现在可以用同一个 transaction ID 跨宿主会话接续。
`wg.py task inspect` 返回类型化任务、声明的输入输出与下一步受管动作；只有必需输出
已经存在时，`wg.py task advance` 才执行原事务声明的检查、恢复或提交命令。这样，
长任务可以持续推进，但来源正文不会被复制进任务日志，临时状态也不会冒充证据。

私有知识使用物理隔离的 Raw／Wiki 目录和 `private/graph.db`。私有摄入与查询复用
确定性校验和来源寻址规则，但私有节点、索引与回执不会并入公共域图。源代码可用
仓库只发布通用隔离工具及合成测试，不发布用户的私有内容或本机状态。

原生演示文稿进一步分离确定性结构提取与绑定来源的视觉识读。可复用幻灯片组件
保留来源 deck、可编辑性、布局 profile 与回执；项目专用图稿通过受管的可编辑矢量
路径创建，远程调用仍需显式授权。Chat 与 Embedding 端点还可分别设置
`LLM_API_PATH` 和 `EMBED_API_PATH`，兼容 URL 布局不同的服务商而无需改代码。
具体边界见[摄入契约](operations/INGEST.md)、[演示文稿契约](operations/PRESENTATION.md)
和[查询契约](operations/QUERY.md)。

## 知识图可视化、可复用幻灯片模板与更可靠的会议维护

`wg.py graph-visualize` 生成有界、只读的知识图视图，支持主题、邻域和关系筛选。
配套的本地 provenance JSON 记录所选节点、边和来源定位符；可视化只用于导航，
不构成事实证据。公共域与私有域图存储继续保持物理隔离。

`wg.py slide-library` 通过明确的直接复用和参数化适配模式管理可复用演示模板。
每个复用项目都保留来源和版本回执，生成结果留在选定项目工作区，供后续复核与交付。

会议编译现在只保留最终生效的决议状态，把 Raw 引用导航收拢到 Content 下，并将
无法解析的实体提及保存为质量警告，而不是臆造身份。事务性修复会在发布前校验计划
中的 Wiki 与图变更，失败时回滚。自动生成人物页同样必须有真实 Raw 支持并通过图校验。

## 可复现的公开发布

公开仓库现在从显式、已提交的源快照生成，不再依赖任意本地工作树内容。发布编排器
检查所有 manifest 选中文件，在临时目录构建并验证公开树，将源 commit／tree、manifest
与 payload 哈希写入 `RELEASE_PROVENANCE.json`，然后在保留公开仓库 Git 元数据的
前提下事务性安装；安装失败会恢复旧树。

发布前还会核对远端 URL、分支以及 ahead／behind 状态。推送必须显式授权；分支与不可变
版本标签原子推送并对照远端 commit，不使用 force push。GitHub Release 仍是独立的里程碑
或论文归档动作。GitHub Actions
会在 pull request 和 `main` 上重复执行发布边界、工程图、回归和冻结论文产物校验。
中文介绍 PDF 还会逐页检查可提取文本、缺字标记和非空渲染。从本版本起，Changelog
更新内容和语义版本判断同时使用英文与中文。

## 独立社区下游

Ran-ASKS 是由维护者主导的通用发行版和公开工程基线。其他团队可以针对自己的领域
独立开发系统，其领域 Agent、数据、评测、发布、升级和用户支持不会因此转由
Ran-ASKS 维护者负责。

新的下游项目首先属于 **Community Downstream（社区下游）**，不会自动成为官方版本
或 Reference Distribution。`ASKS-Compatible` 是绑定到明确 Ran-ASKS 版本和 commit
的受评估身份；Reference Distribution 则需要持续维护、升级记录、可复现的兼容校验、
领域评测以及清楚的数据和许可证边界，并由项目明确授予。目前 Ran-ASKS 没有指定任何
官方领域发行版。

由于当前 GitHub 仓库是受管生成的公开树，外部 pull request 只构成贡献提案。接受的
修改会保留贡献者署名，先回灌权威源、完成完整验证，再通过受管流程重新发布。具体见
[GOVERNANCE.md](GOVERNANCE.md)、[ECOSYSTEM.md](ECOSYSTEM.md)和
[社区下游登记模板](templates/downstream/DOWNSTREAM.md)。

## 论文与代码版本

`main` 分支持续开发，因此仓库可能比论文更新得更快。从 `v0.12.0` 起，每个公开版本
都有不可变 Git 标签；与论文对应的实现另外创建 GitHub Release 和冻结产物边界。

| 论文版本 | Ran-ASKS 版本 | 论文数据产物 | 状态 |
| --- | --- | --- | --- |
| [首次 arXiv 投稿，arXiv:2608.29612](https://arxiv.org/abs/2608.29612) | [`v0.2.0`](https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.2.0) | [`1.0.0`](paper-artifacts/v0.2.0/) | 冻结的 arXiv v1 边界 |
| arXiv 后的投稿工作稿 | [`v0.2.1`](https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.2.1) | [`1.1.0`](paper-artifacts/v0.2.1/) | 增加外部审计；arXiv v1 保持不变 |

带日期的 [ASKS 中文介绍](docs/introduction/ASKS-Chinese-Introduction-2026-09-03.md)
是面向一般使用者的项目介绍和传播材料。初版内容随 `v0.2.2` 发布，`v0.2.3`
提供了用户重新生成的正确 PDF 版式。2026年9月3日修订版将工程说明同步到
`v0.3.0`；2026年9月4日更新随 `v0.4.0` 发布，涵盖受控漫画生成、Agent 摄入恢复、
显式会议来源证据规则和子 Hub 特异性路由，同时不改变实验范围、arXiv 版本或冻结
论文数据产物。详细边界见
[版本对应关系](docs/introduction/README.md)；需要打印时可
[下载 PDF](docs/introduction/ASKS-Chinese-Introduction-2026-09-03.pdf)。

论文提出了“科学知识编译”，并以一个研究计划中正式发表的 56 篇论文进行按时间
顺序的展示。编译后的图给出了一个来源可追溯的作者研究画像，其中持续存在的
张量网络方法主干构成核心结构。论文 Raw 语料和私人编译知识库不在本仓库中
公开。仓库提供经过清理的冻结实验导出，使读者无需获得来源 PDF 或个人状态，
即可检查编译后的 Wiki、图、Hub 和论文报告的测量结果。

### 冻结论文数据产物

[`paper-artifacts/v0.2.0/`](paper-artifacts/v0.2.0/) 包含论文数据产物
`1.0.0`：56 个论文 Wiki 页面、18 个 Hub 页面、可移植的最终图导出、完整的
已审查出版物清单、作图与研究画像数据、阈值、模型标识符、验证摘要和校验和。
它与论文对应的 Ran-ASKS `v0.2.0` 绑定，不会跟随 `main` 的后续变化。代码来源
记录显示，冻结运行保存的 16 个代码/配置哈希中有 15 个与 `v0.2.0` 发布候选
完全一致，并明确披露一处运行后的脚本变化，而不暗示冻结数据曾用后来的脚本
重新生成。冻结实验工具及其回归测试位于 `.scripts/e1_experiment.py` 和
`.scripts/test_e1_experiment.py`；重新运行仍需要另行获得授权的来源语料和已经
配置的模型后端。

可以在本地验证数据产物：

```bash
python3 .scripts/paper_artifact.py verify paper-artifacts/v0.2.0
```

[`paper-artifacts/v0.2.1/`](paper-artifacts/v0.2.1/) 是增量论文审计产物
`1.1.0`，公开 arXiv 后投稿工作稿使用的冻结 PhySH 语义对齐审计和盲法跨模型
导航审计。经过脱敏的发布包包括协议、不含摘要的试题与对照身份、规范化模型评价
输出、指标、统计代码、验证记录、Figure 5 数据和校验和。来源 PDF、完整摘要、
凭据与私人知识库状态均不发布。

可以使用以下命令验证审计扩展：

```bash
python3 paper-artifacts/v0.2.1/verify.py
```

## 工作原理

1. 保存每份接收来源及其稳定的寻址元数据。
2. 运行按来源类型适配的编译器，生成可读 Wiki 和机器语义槽；会议纪要由同一个 Meeting Compiler 完成口语文本整理、Wiki 编译与语义槽抽取。
3. 校验来源局部输出，并将其编译为版本化 Knowledge IR 和确定性 graph plan。
4. 所有文档类型都通过同一个事务性写图器，执行身份、路由、成员关系、来源和生命周期规则。
5. 研究者和智能体使用编译结构进行导航，并在事实使用时返回具有来源地址的证据。

简化表示如下：

```text
来源记录 -> 按类型适配的编译器 -> 经过验证的 Knowledge IR
         -> 确定性 graph plan -> 唯一事务性写图器
         -> 持久化 Wiki + 演化中的图 -> 来源可追溯的使用
```

论文、会议纪要和普通文档仍可使用不同的预处理与提示词，但落图共享同一契约和
唯一写入器。校验失败只进入受限恢复，定向修复失败的语义槽并记录请求诊断，
不会静默重跑整条摄入事务。Agent 后端在语义阶段使用带
`prompt + write_to + transaction_id` 的类型化交接，并从同一事务恢复；
`agent_required`、`partial` 等可继续状态不会被误报为普通进程错误。具有强会议
速记特征的办公文档保留语音识别来源，部门和负责人关系必须有来源原文明确支持。

## 主要能力

- 论文、会议纪要和普通文档通过统一的知识编译路径完成可断点续做、保留来源的落图。
- 单一 Meeting Compiler 完成口语文本整理、Wiki 编译和语义槽抽取，必要时只进行一次定向修订。
- 按来源保存的描述与来源关系用于改善身份匹配、导航、清理和 Hub 维护。
- 沿图导航到有出处的解释和获准查阅的原文。
- 用于研究结构、谱系和跨来源导航的持久化 Hub。
- 子 Hub 路由必须具有超出父 Scope 的子方向特异性证据；Agent 人工覆盖会保存为持久、关联事务的来源记录。
- 项目范围的研究记忆，以及管理开放问题和演化轨迹的 Frontier 覆盖层。
- 规范运行时功能注册表，区分持续工作与有边界的用户功能，并校验其 CLI 和
  backend 绑定。
- 按需调用的学术写作能力，在实际落笔时组合共享写作约定、项目语境和学科语境。
- 模板驱动的双语简历生成，包含证据闸门、匿名可复用模板和带日期的不可覆盖 DOCX 版本。
- 原生演示文稿制作，包含持久修订、显式批准与锁定边界、受约束布局和确定性交付。
- 面向图片、PDF 页面和静态 PPT/PPTX 页面的只读视觉检查。
- 将图片/PDF 重建为可编辑 PPT，优先生成 PowerPoint 原生对象，并记录任何位图回退。
- 通过已登记远程模型生成项目范围漫画图片，包含 dry-run、远程调用授权、输出路径保护和审计回执。
- 可选的 DSH 智能体工作台，提供受 guard 约束的工具和内存会话状态。

视觉检查按需调用：用户明确要求时调用，或当版式相关修改必须借助页面视觉上下文
才能被准确理解时调用；普通文字编辑和编译不会自动触发。参见
`operations/VISUAL_QA.md` 和 `operations/VISUAL_TO_EDITABLE_PPT.md`。

## 提取恢复与按证据范围更新研究判断

公开 PDF 在 MinerU 失败后，可以选择使用 PaddleOCR 官网文档解析 API。
需在本机配置启用 `extraction.paddleocr.enabled`，设置 `PADDLEOCR_ACCESS_TOKEN`，
并为本次提取显式传入 `--allow-paddleocr`；配置 token 本身不构成上传授权。
private 输入禁止使用该后端。任务可从绑定来源的检查点恢复；请求、轮询、下载和
返回附件都有预算，提取记录保留后端与回退原因。启用该回退但未授权时停止，
不静默级联其他引擎。受管流程见 `operations/INGEST.md`。

Frontier 将回答版本绑定本轮实际提供与引用的证据。刷新时优先读取问题自身来源，
用重新核验的 Raw 摘录比较旧回答，并披露无法读取或可能截断的证据。
回答只代表本轮证据范围内的判断，不宣称科学问题最终解决。未来研究候选会过滤
参考文献和普通预期，但是否准入仍需独立的语义判断。

已批准的 Hub 分裂完成后，通过批次维护报告对账，只读核验子 Hub 的 canonical
Scope、分裂历史和成员完整迁移。仅闭合已满足的交接，保留其他待审动作与质量告警，
同步关联事务回执；不重新摄入或调用 embedding。详见 `operations/INBOX.md`
和 `operations/HUB.md`。

## 智能口试（preview）

智能口试是一项持续工作，其生命周期包含准备中、待开始、口试中、已暂停与已结束。
用 `/oral prepare <主题>` 共同确定可复用范围与 Raw 支持的考查目标，
用 `/oral confirm` 确认方案，再用 `/oral start` 正式开始。
暂停、恢复和结束分别使用 `/oral pause`、`/oral resume`、`/oral end`；
`/oral status` 读取已记录状态，自然语言讨论不代替控制指令。

新方案默认采用讨论诊断式：学生可以主动提问，考官可有依据地解释、纠正或引导
自纠，帮助类型与原始回答完整保留。结束后基于私有完整对话独立评估，区分原本
独立理解与帮助后的学习变化，不简单累计错误。已确认的旧方案保留原风格。
API 执行要求显式 `ORAL_EXAM_BACKEND=api` 和逐次外发授权，整场评估也不例外；
Agent 路径不隐式回落到 API。

发送 `/oral help` 或运行 `ran-asks oral help` 可查看[独立使用帮助](operations/ORAL_EXAM_HELP.md)，
宿主接入、私有存储与评估细则见[工程契约](operations/ORAL_EXAM.md)。当前为 preview，
不是认证成绩；真实弱模型试用和教师验收仍必要。会议摄入同时强化了未确认角色
保留与有来源依据的显式身份纠正，不凭模糊称谓创建全局身份。

## 使用真实材料

只有所选工作流需要模型或远程提取后端时，才把 `.env.example` 复制为 `.env`。
摄入编排由独立的 `INGEST_BACKEND` 选择。API 摄入的文本模型只需指定两个角色，
并提供相应服务地址与 API key：

| 角色 | 配置 | 用途 |
| --- | --- | --- |
| 摄入 LLM | `LLM_MODEL`，可用 `INGEST_GENERATION_*` 单独覆盖 | 正常内容生成与抽取 |
| 兜底子 agent LLM | `SEMANTIC_RECOVERY_MODEL` 及对应的 API 地址、key | 原恢复预算内符合条件的校验失败 |

示例让生成与命题抽取继承所选摄入模型，无须再选命题模型。`INGEST_PROPOSITION_*`
和 `WIKI_RECOVERY_*` 是进阶覆盖项；仅修 Wiki 引用的流程未单独配置时仍使用摄入模型。
两个角色可以使用同一或不同供应商。可从[模型中立示例](examples/providers/openai-compatible.env.example)
开始；FlashX、EV 只是个人配置示例，不是必需型号。Embedding、视觉模型和 PDF
解析器仍按具体工作流独立配置。
可选漫画生成使用 `COMIC_IMAGE_*`、已登记图片模型，并要求每次真实调用显式传入
`--allow-remote`；详见 `operations/COMIC_GENERATION.md`。
随后阅读 `AGENTS.md`：
它是项目运行契约，负责识别请求类型、保护 Raw 层并派发对应工作流。例如，可以
使用以下命令查看查询任务的派发结果：

摄入 PDF 时，如果希望获得高质量 Markdown，特别是更好地保留公式，建议在
`.env` 中配置免费的 [MinerU API token](https://mineru.net/apiManage/token)：
`MINERU_API_TOKEN=<你的 token>`。

```bash
python3 .scripts/route.py --task query --query-stage start
```

只把获得处理授权的材料放入 `inbox/`，并由已注册的摄入工作流创建或更新各领域
内容。不要原地修改已摄入的 Raw 记录。主要任务规范位于 `operations/`。

## 仓库目录

| 路径 | 用途 |
| --- | --- |
| `AGENTS.md` | 项目宪法、任务路由和不可违反的边界 |
| `operations/` | 摄入、查询、研究、写作、同步和工程契约 |
| `.scripts/` | 经过验证的命令行工具和回归检查 |
| `dsh/` | 可选的受约束智能体循环和工具注册表 |
| `templates/` | 匿名、可复用的产物模板和示例工作区记录 |
| `academic/`、`admin/`、`teaching/`、`business/` | 相互独立的领域模板 |
| `cross-domain/` | 跨领域图、Hub 和导航界面 |
| `paper-artifacts/` | 与论文版本绑定的冻结、清理后 Wiki/图数据及测量结果 |
| `inbox/` | 已授权来源资料的本地接收边界 |
| `slide-library/` | 可复用的幻灯片重建与组合工作区 |

论文中的科学知识系统名为 ASKS（Agent-Native Scientific Knowledge System）。
GitHub 仓库名为 `Ran-ASKS`。为兼容已有安装，部分存储路径仍保留 `WikiGraph`。

## 验证

修改 Core 后运行稳定的 foundation profile：

```bash
uv run ran-asks test foundation
```

`uv run ran-asks test release` 复现公开 CI 门禁，`uv run ran-asks test all` 发现全部
确定性 Python 回归。日常建设任务仍由工程影响分析选择最小相关测试集合。

公开版本构建与隐私审计参见
`operations/engineering/open-source-release.md`。

## 隐私与发布边界

本仓库是工程模板，不是公开的个人知识库。运行数据目录中只保留占位文件。
唯一的内容例外是 `paper-artifacts/` 下经过清单批准的冻结论文数据产物；它已经
过清理并接受独立验证。仓库自带的 `.gitignore` 默认排除其他知识内容、图数据库、
运行缓存、inbox、本地记忆、输出和 `.env` 文件。每次提交前都应检查暂存变更，
尤其注意是否有 `raw/` 或 `wiki/` 文件被强制加入。

发布边界参见 [DATA_POLICY.md](DATA_POLICY.md)。

## 致谢与上游项目

Ran-ASKS 区分实际调用的软件与影响其架构的项目。下表说明具体关系和影响范围；
架构影响并不表示相应上游运行时或源代码被包含在本仓库中。

| 项目 | 关系 | 在 Ran-ASKS 中的范围 |
| --- | --- | --- |
| [Code Review Graph](https://github.com/tirth8205/code-review-graph) | 架构影响 | 人工治理工程图、最小上下文影响遍历、有界完整性和变更集验证契约；独立实现且不引入上游运行时 |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | 架构影响 | DSH ToolRegistry、hook、session log、guard chain 和插件概念，由本项目用 Python 重新实现 |
| [Semantica](https://github.com/semantica-agi/semantica) | 模式改编 | Ran-ASKS 图边界内的声明式约束、来源关系和时间有效性 |
| [MinerU](https://github.com/opendatalab/MinerU) | 首选外部后端 | 论文摄入中的结构化 PDF 提取 |
| [Docling](https://github.com/docling-project/docling) | 可选本地后端 | 显式选择时用于本地文档提取 |
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF) | 运行依赖 | PDF 访问、渲染、元数据与矢量检查 |
| [python-pptx](https://github.com/scanny/python-pptx) | 运行依赖 | 生成原生可编辑 PowerPoint 对象 |

完整的关系、范围和上游许可证记录参见
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)，其中也包括本表未列出的依赖
以及曾经评估但未集成的项目。

## 引用

使用本项目的方法、软件或论文数据产物时，请同时引用以下两项：

- **论文：** Shi-Ju Ran, Kun Zhang, Xi Wu, Liu-Si Yang, and Wen-Jun Li,
  “LLMs Interpret, Embeddings Organize, Graphs Emerge: Agent-Driven Compilation
  of Scientific Knowledge,” [arXiv:2608.29612](https://arxiv.org/abs/2608.29612)
  (2026)。
- **软件：** [Ran-ASKS GitHub 仓库](https://github.com/ranshiju/Ran-ASKS)。
  需要复现时，请引用与论文版本绑定的不可变标签。例如 arXiv v1 对应
  [`v0.2.0`](https://github.com/ranshiju/Ran-ASKS/releases/tag/v0.2.0)，
  而不是持续变化的 `main` 分支。

```bibtex
@article{ran2026asks,
  title        = {LLMs Interpret, Embeddings Organize, Graphs Emerge:
                  Agent-Driven Compilation of Scientific Knowledge},
  author       = {Ran, Shi-Ju and Zhang, Kun and Wu, Xi and Yang, Liu-Si and Li, Wen-Jun},
  journal      = {arXiv preprint arXiv:2608.29612},
  year         = {2026},
  eprint       = {2608.29612},
  archivePrefix= {arXiv},
  primaryClass = {cs.AI},
  url          = {https://arxiv.org/abs/2608.29612}
}
```

## 许可证

Ran-ASKS 以
[PolyForm Noncommercial License 1.0.0](LICENSE) 方式提供源代码。
依照该许可证，允许非商业使用，包括教育机构和公共研究组织的使用。该许可证
不授予商业使用权；商业使用需要另行获得 Shi-Ju Ran 的书面商业许可。商业许可
事宜请通过仓库所有者的 GitHub 联系渠道咨询。

由于限制商业使用，PolyForm Noncommercial 不是 OSI 批准的开源许可证。本仓库
中的“公开发布”仅表示源代码可见，并不表示符合 OSI 对开源软件的定义。

冻结论文数据、编译后的 Wiki/图数据产物以及 ASKS 自有审计数据单独使用
`CC BY-NC 4.0` 许可，参见
[`paper-artifacts/v0.2.0/LICENSE-DATA.md`](paper-artifacts/v0.2.0/LICENSE-DATA.md)
和 [`paper-artifacts/v0.2.1/LICENSE-DATA.md`](paper-artifacts/v0.2.1/LICENSE-DATA.md)。
PhySH 标签及其直接派生数据保留 CC BY 4.0，详见
[`paper-artifacts/v0.2.1/LICENSE-PHYSH.md`](paper-artifacts/v0.2.1/LICENSE-PHYSH.md)。
