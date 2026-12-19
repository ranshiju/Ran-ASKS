# API 绘图规范（漫画、插画与头像）

> 通用 Agent 绘图工具：从受控模型目录选择远程图片生成模型，将漫画图片与可审计记录写入明确的 `outputs/`。它不是事实源，也不修改文章、知识库或图数据库。

## 使用边界

新增上层创作入口见 `operations/ILLUSTRATION.md`：先确定一图一意、受众、类比对应与边界，再编写提示词并制作。它复用本 API 引擎与原生绘画，不替换旧 CLI、storyboard、DSH 或私有隔离路径；本文件继续描述位图生成内核。

- 适用于研究写作、公众号文章、教学材料、行政宣传材料及明确要求生成插画、头像的任务。
- 语义工作由 Agent 完成：确定单图知识点、分镜、构图和事实约束。
- 程序完成机械工作：模型白名单、路径校验、API 请求、图片验证、原子落盘和 receipt。
- 图片中的科学结构、文字、箭头、数字和单位必须人工复核；生成成功不等于内容正确。

## 模型目录

候选模型登记在 `operations/config/llm-models.yaml` 的 `image_generation.candidates`。候选默认均为 `probe_status: pending`，只有实际探测并记录 endpoint、请求兼容性、成本和效果后才能设为默认模型。

列出候选不联网：

```bash
python3 .scripts/comic_generation.py models
```

## API 配置

工具读取仓库根 `.env`，也接受同名进程环境变量；进程环境优先。同文件 `${NAME}` 引用会展开。

```text
COMIC_IMAGE_API_BASE=${LLM_API_BASE}
COMIC_IMAGE_API_KEY=${LLM_API_KEY}
COMIC_IMAGE_MODEL=GLM-CogView3-Flash
COMIC_IMAGE_ENDPOINT=/v1/images/generations
COMIC_IMAGE_RESPONSE_FORMAT=b64_json
```

- `COMIC_IMAGE_MODEL` 可省略，调用时显式传 `--model`。
- endpoint 默认采用 HTTPS OpenAI-compatible `/v1/images/generations`；API POST 不跟随重定向。
- 不同供应商的附加请求字段用 `--parameters` 或 storyboard 的 `parameters` 传递。
- API key 不得出现在命令行、storyboard、manifest、receipt 或日志中。

## 单图生成

先用 dry-run 检查模型、路径和参数；dry-run 不联网、不写文件：

```bash
python3 .scripts/comic_generation.py generate \
  --output-root projects/科普与报告/asks-ai-agent/outputs \
  --article-id 00-introduction \
  --asset-id cover \
  --model GLM-CogView3-Flash \
  --size 1344x768 \
  --prompt '清爽的知识科普漫画；画面只表达一个主题……' \
  --dry-run
```

真实调用必须额外传 `--allow-remote`。该参数明确授权把 Prompt 发给远程供应商：

```bash
python3 .scripts/comic_generation.py generate ... --allow-remote
```

一般任务也可使用显式输出根：

```bash
python3 .scripts/comic_generation.py generate \
  --output-root teaching/outputs \
  --article-id agent-intro \
  --asset-id panel-01 \
  --model GLM-CogView3-Flash \
  --prompt '……' \
  --allow-remote
```

输出根必须是仓库内已经存在、且目录名为 `outputs` 的目录；`raw/`、`wiki/`、`inbox/` 和 `.research-memory/` 下路径一律拒绝。私有域仅允许真实的 `private/outputs`，不能使用其他 private 子目录。输入提示词路径、输出目录、图片与记录路径均禁止软链接。

### 私有头像

私有任务由宿主 Agent 直接执行 CLI，不进入 DSH 会话。先将用户明确选定的绘图描述保存到 `private/outputs/` 内 UTF-8 文件，再调用：

```bash
python3 .scripts/comic_generation.py generate \
  --output-root private/outputs \
  --article-id avatar-demo \
  --asset-id avatar-v1 \
  --model GLM-CogView3-Flash \
  --size 1024x1024 \
  --prompt-file private/outputs/avatar-prompt.txt \
  --allow-remote
```

`--prompt-file` 与 `--prompt` 二选一；文件必须位于当前选定的输出根内，不能把 private 文件作为公共绘图输入。`--dry-run` 可替代 `--allow-remote` 做本地预检。内联 `--prompt` 的隐私范围由调用方负责匹配输出根。

只向 API 发送绘图提示词与指定的模型参数，不自动附加出生、住宅或知识库上下文。图片、完整提示词、manifest 和成功/失败 receipt 全部留在 `private/outputs`，沿用 private 的 clean/GitHub 排除规则；禁止复制到公共目录或发布。DSH 工具维持公共域边界，不接受 private 输出；不要先把私有提示词送入 DSH 再依赖执行阶段拒绝。

模型名须与服务商授权目录一致；目录登记不代表账户已有调用权限。API 返回失败时保留失败 receipt 并报告错误，不自动换模型；一次出图成功也不代表成本或所有尺寸已验证，不据此自动设置默认模型。

## 批量分镜

storyboard 必须是仓库内的 YAML/JSON 源文件，不能来自 `outputs/`、`.research-memory/` 或受保护事实目录：

```yaml
version: 1
article_id: 00-introduction
style: >-
  清爽的编辑类知识漫画，明确线条，简化背景，手机端缩小后仍清楚，无水印。
assets:
  - id: cover
    size: 1344x768
    prompt: 用一个人与 AI 助手协作的场景提出“什么是 AI Agent”。
  - id: panel-01
    prompt: 用单幅漫画表现聊天机器人只回答问题，而 Agent 会调用工具完成任务。
```

```bash
python3 .scripts/comic_generation.py batch \
  --output-root projects/科普与报告/asks-ai-agent/outputs \
  --storyboard projects/科普与报告/asks-ai-agent/notes/storyboard-example.yaml \
  --model GLM-CogView3-Flash \
  --dry-run
```

真实批量调用同样需要 `--allow-remote`。批量任务逐图提交；中途失败会保留已完成图片并显式退出，不自动切换模型掩盖风格变化。

## 输出与审核

输出位于 `<output-root>/<article-id>/images/`：

```text
images/
  cover.png
  panel-01.png
  manifest.json
  prompts.jsonl
  receipts/
    <run-id>.json
```

- `manifest.json` 记录成功产物、模型、哈希、耗时和 `review_status: pending`。
- `prompts.jsonl` 保存生成时的完整 Prompt，便于复现和编辑。
- receipt 不保存 API key、Authorization、base64 图片、远程临时 URL或完整供应商响应。
- 已存在图片默认拒绝覆盖；确需替换时显式传 `--overwrite`，旧版本应先由人工归档。
- 定稿前可另行调用 `visual_qa.py` 做布局与可读性质检，但视觉 QA 不能判断科学事实真伪。

## API 后端 DSH 工具接口

API 后端需要绘图能力时，由 DSH harness 显式加载：

```python
from dsh.comic_tools import build_comic_tools

for tool in build_comic_tools():
    registry.register(tool)
```

接口包含 `comic_models`、`comic_generate` 和 `comic_batch`。API base、endpoint 和 key 不在工具 schema 中，Agent 无法通过一次工具调用将现有密钥改发到其他地址。该工具集不得注册进 `query_actions`、CitationGuard 事实查询链或只读 `VisualAgentLoop`。

## 最小验证

```bash
python3 .scripts/test_comic_generation.py
python3 .scripts/engineering_graph.py validate
```
