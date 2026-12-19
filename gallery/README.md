# Gallery · 精选作品

精选成品拥有独立的 Gallery 网站，按功能和作品类型浏览，并可搜索主题。每件作品的详情页展示完整成品、所用功能、下载入口与一条制作类似作品的示例指令。

**网站入口：[Gallery · 精选作品](https://ranshiju.github.io/Ran-ASKS/)。** 以下链接也可直接在仓库内查看，网站发布由手动 Gallery Pages 工作流完成。

| 作品 | 形式 | 使用功能 |
| --- | --- | --- |
| [基于 AI 的物理学研究新范式](works/ai-and-physics-research-paradigms/README.md) | 28 页中文教学课件 · PPTX / PDF | 演示文稿制作 · 插图与图示 · 版式与导出 |
| [大语言模型的演进与应用](works/llm-evolution-and-applications/README.md) | 17 页中文教学课件 · PPTX / PDF | 演示文稿制作 · 插图与图示 · 版式与导出 |
| [MixT 学术报告](works/mixt-academic-talk/README.md) | 24页中文学术报告 · PPTX / PDF | 演示文稿制作 · 模板复用 · 插图与图示 · 版式与导出 |
| [PPT 素材库](works/presentation-assets/README.md) | 四项素材 · PNG / SVG / PPTX / ZIP | PPT 素材制作与复用 |
| [MPE 科普展板](works/mpe-science-poster/README.md) | A0 科普海报 | 科普展板 · 插图与图示 · 理解试读 · 版式与导出 |
| [MPE 学术报告](works/mpe-academic-talk/README.md) | 12 页学术报告 · PPTX / PDF | 演示文稿制作 · 版式与导出 |
| [层 Edelstein 效应学术报告](works/layer-edelstein-academic-talk/README.md) | 11 页英文学术报告 · PPTX / PDF | 演示文稿制作 · 版式与导出 |
| [中英文学术长简历](works/bilingual-academic-cv/README.md) | 中文 / English · 完整长简历 PDF | 简历制作与维护 |

## ASKS 科普文章

本栏收录 ASKS 总介绍与“通过 ASKS 智能知识系统看 AI Agent”系列第 1—11 篇。每篇提供完整 PDF、标明页码的预览和制作时使用的功能说明。原文保留创作时的系统版本背景。

| 作品 | 形式 | 使用功能 |
| --- | --- | --- |
| [ASKS 总介绍](works/asks-introduction/README.md) | 16 页图文 PDF | 科普写作 · 版式与导出 |
| [ASKS 科普 01 · 对话式使用](works/asks-01-conversation-as-interface/README.md) | 9 页图文 PDF | 科普写作 · 漫画配图 · 版式与导出 |
| [ASKS 科普 02 · 知识漂移](works/asks-02-knowledge-drift/README.md) | 7 页图文 PDF | 科普写作 · 漫画配图 · 版式与导出 |
| [ASKS 科普 03 · Wiki 与共同理解](works/asks-03-agent-needs-wiki/README.md) | 9 页图文 PDF | 科普写作 · 漫画配图 · 版式与导出 |
| [ASKS 科普 04 · Token、大模型与智能体](works/asks-04-tokens-llms-agents/README.md) | 10 页图文 PDF | 科普写作 · 漫画配图 · 版式与导出 |
| [ASKS 科普 05 · 提示词与工作规则](works/asks-05-prompts-as-work-rules/README.md) | 10 页图文 PDF | 科普写作 · 漫画配图 · 版式与导出 |
| [ASKS 科普 06 · Agent 开发协作](works/asks-06-agent-development-collaboration/README.md) | 13 页图文 PDF | 科普写作 · 漫画配图 · 版式与导出 |
| [ASKS 科普 07 · ASKS 初次使用](works/asks-07-asks-first-use/README.md) | 10 页图文 PDF | 科普写作 · 漫画配图 · 版式与导出 |
| [ASKS 科普 08 · 工具与能力注册](works/asks-08-agent-tool-registry/README.md) | 10 页图文 PDF | 科普写作 · 漫画配图 · 版式与导出 |
| [ASKS 科普 09 · 持续工作](works/asks-09-persistent-work/README.md) | 10 页图文 PDF | 科普写作 · 漫画配图 · 版式与导出 |
| [ASKS 科普 10 · Graph 与知识关系](works/asks-10-graph-model/README.md) | 9 页图文 PDF | 科普写作 · 漫画配图 · 插图与图示 · 版式与导出 |
| [ASKS 科普 11 · 知识单元与跨文档积累](works/asks-11-knowledge-units/README.md) | 11 页图文 PDF | 科普写作 · 漫画配图 · 插图与图示 · 版式与导出 |

## 从作品开始使用

1. 打开作品详情，阅读完整成品、适用读者与所用功能说明。
2. 按页面示例指令准备自己的论文或素材，提出具体制作目标。
3. 使用[当前系统说明](https://github.com/ranshiju/Ran-ASKS/blob/main/README.zh-CN.md)和[更新日志](../CHANGELOG.md)核对现有能力；科普文章保留创作时的版本背景，不作为最新接口说明。

当前摄入支持一份匹配的 RIS/BibTeX 书目、长文分窗阅读及按失败触发的 API 恢复；使用方法见[摄入规范](../operations/INGEST.md)。

现有 20 件精选作品，提供完整成品与下载。作品原稿、制作过程和本地来源记录不进入公开包。

## 本地预览

GitHub 中英文 README 的“近期作品精选”直接复用本目录的封面和元数据，最新收录优先、兼顾作品类型。新增作品后运行 `python3 .scripts/gallery_site.py --sync-readme-preview`，发布前用 `--check-readme-preview` 检查同步状态；两者均不执行线上发布。

在仓库根目录运行：

```bash
python3 .scripts/gallery_site.py
python3 -m http.server 8765 --bind 127.0.0.1 --directory temp/gallery-site
```

打开 <http://localhost:8765/>。也可以直接打开生成的 `temp/gallery-site/index.html`，作品阅读和下载不依赖网络服务。

[新增作品与网站维护](../operations/GALLERY.md) · [作品使用说明](RIGHTS.md)

**English:** An independent static gallery for selected ASKS works, with capability/type filters, search, artifact pages and downloads. Website: <https://ranshiju.github.io/Ran-ASKS/>. Publication uses the manual Gallery Pages workflow; the repository links above also remain available for reading and downloads.
