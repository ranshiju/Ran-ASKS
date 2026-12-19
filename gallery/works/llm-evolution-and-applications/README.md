# 大语言模型的演进与应用

从小车的运动记录出发，看大语言模型如何利用上下文、遵循指令并调用工具。再用“吉娃娃”的数学评测和单摆实验，讨论如何核验答案、积累证据，让模型与知识系统协同工作。

面向已学过 AI 通识课程的物理专业大一学生，共 17 页。

[阅读完整 PDF](lecture.pdf) · [下载带讲者备注的 PowerPoint](lecture.pptx) · [同一课程《基于 AI 的物理学研究新范式》](../ai-and-physics-research-paradigms/README.md)

## 代表页预览

小车记录和单摆计时为教学示例。第 7 页的四题对照是课堂推演。第 4、7、10 页在 PowerPoint 放映时单击揭示答案，PDF 展示完整内容。第 15 页可点击速度图返回第 5 页。

![第 1 页 · 从预测下一个词元到调用绘图工具](preview-01.webp)

![第 4 页 · 指令遵循能力与人类偏好对齐](preview-04.webp)

![第 5 页 · 工具调用能力与智能体决策](preview-05.webp)

![第 6 页 · 吉娃娃的模型压缩与工具增强推理](preview-06.webp)

![第 7 页 · 正确率提高了，原来答对的题还都对吗？](preview-07.webp)

![第 10 页 · 算对了周期差，就能写成“我们测得”吗？](preview-10.webp)

![第 11 页 · 上下文工程与检索增强生成](preview-11.webp)

![第 15 页 · 个人知识系统与终身学习](preview-15.webp)

![第 16 页 · 大语言模型与知识系统的协同演进](preview-16.webp)

![第 17 页 · 从模型能力到科学判断](preview-17.webp)

## 使用的 ASKS 功能

| 功能 | 在课件中的用途 |
| --- | --- |
| [演示文稿制作](../../../operations/PRESENTATION.md) | 用同一组小车记录区分指令遵循、工具调用与智能体决策。第 16 页用双线汇合图展示模型能力与外部知识系统怎样相互配合。 |
| [插图与图示](../../../operations/ILLUSTRATION.md) | 把封面纸页、输入表和可编辑的散点图组合起来，在第 6 页为“吉娃娃”绘制课堂插画并配上实测数据。 |
| [版式与导出](../../../operations/VISUAL_QA.md) | 核对 17 页 PDF 的正文和画幅，检查第 6 页模型链接及第 15 页速度图的返回目标。 |

## 制作类似课件的示例指令

> 请为已经使用过大语言模型的物理专业大一学生制作一份中文教学课件。先沿模型发展讲清续写、预训练和指令学习，再用同一组小车记录对比对话和 Agent 工具调用。用一个真实的开源模型展示调用工具前后的评测差异。设计一次让学生辨认模拟数据与实测证据的课堂互动，进而介绍知识系统如何保存出处和修订。用双线汇合图回顾模型能力与知识系统的演进，标出取回证据和保存订正的方向。最后把核对依据、检验工具和提出可检验的研究问题串成一条学习时间线。保留可编辑图表、讲者备注和来源，导出 PPTX 与 PDF。

## 作品与来源

冉仕举 · 首都师范大学物理与光电工程学院。作者与 ASKS 协作制作。

《人工智能导论 A》课程讲义。第 6 页的参数量和数学评测来自 Jiwawa1.2-3B 开源新闻稿。两组正确率比较同一成品模型在不同工具条件下的表现。第 13 页的图谱规模为 2026 年 12 月 13 日单个工作区的统计，扩散图例出自 Jay Alammar 的 The Illustrated Stable Diffusion。

[神经概率语言模型](https://www.jmlr.org/papers/v3/bengio03a.html) · [Transformer](https://arxiv.org/abs/1706.03762) · [GPT](https://cdn.openai.com/research-covers/language-unsupervised/language_understanding_paper.pdf) · [GPT-3](https://arxiv.org/abs/2005.14165) · [InstructGPT](https://arxiv.org/abs/2203.02155) · [RAG](https://arxiv.org/abs/2005.11401) · [RAGTruth](https://arxiv.org/abs/2401.00396) · [LongMemEval](https://arxiv.org/abs/2410.10813) · [The Illustrated Stable Diffusion](https://jalammar.github.io/illustrated-stable-diffusion/) · [量子态制备论文](https://doi.org/10.1103/6y5p-mp7q) · [Ran-ASKS](https://github.com/ranshiju/Ran-ASKS) · [吉娃娃模型](https://huggingface.co/Jiwawa/Jiwawa1.2-3B) · [中文技术博客](https://huggingface.co/spaces/Jiwawa/Jiwawa1.2-Blog-zh)

第 6 页的小狗为课堂插画。第 14 页的两件作品可在 Gallery 对照阅读，参见 [MPE 学术报告](../mpe-academic-talk/README.md)和 [MPE 科普展板](../mpe-science-poster/README.md)。

引用的图像、文献和作品保留各自权利，详见[作品使用说明](../../RIGHTS.md)。
