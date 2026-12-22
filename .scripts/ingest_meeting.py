#!/usr/bin/env python3
"""ingest_meeting.py — 代码驱动的会议纪要摄入编排器。

3.3 由一个 Meeting Compiler specialist 单次完成转写纠错决策、wiki 编译与语义槽抽取；
3.2 仅准备确定性人物候选，其余步骤全纯代码。
流程: 3.1 dedup_check → 3.2 candidate_preprocess → 3.3 compile_meeting → 3.4 validate_wiki →
3.5 fill_semantics → 3.6 validate_semantics → 落位 →
3.7 update_graph → 3.8 validate_graph → 3.9 student guidance projection → 3.10 finalize_tail
修复循环: wiki/语义槽硬错误回同一个 compiler 定向重写；warning 走 3.6b 局部修复。
状态: temp/inbox-state/<txn-id>.json，可从任意步骤恢复。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / ".scripts"))
import agent_task
import inbox_state
import trash_util
import ingest_common as ic
import ingest_pipeline
from ingest_check import STATUS_ENUM_BY_DOMAIN
import recovery_policy as rp
import source_fingerprints as sf
import student_guidance_projection as sgp
from meeting_compiler_repair import evidence_candidates, inspect_output as inspect_meeting_output
import wiki_locator as wl
from meeting_compiler_contract import (
    CURRENT_ACTION_EVIDENCE,
    MEETING_IR_DELIMITER,
    PREPROCESS_DELIMITER,
    PROTOCOL_VERSION as MEETING_COMPILER_PROTOCOL,
    WIKI_CONTENT_CONTRACT,
    apply_transcript_replacements,
    meeting_ir_record_contract,
    meeting_ir_template,
    parse_proposal_detailed,
    task_context_hash,
    validate_meeting_ir,
)
from ingest_common import (validate_meta, extract_year_from_meta,
                           has_type_mismatch, has_year_mismatch,
                           progress, set_progress_file, set_progress_log_path)


ingest_mode = agent_task.ingest_backend

TEMP_EXTRACT = REPO / "temp" / "inbox-extract"
NON_BLOCKING_ISSUES = ("bare_abbreviation", "descriptive_phrase")
RECOVERY_LIMITS = rp.normalize_limits({
    "wiki_revision": 1,
    "semantic_revision": 1,
    "deterministic_repair": 1,
    "subagent": 1,
})
PIPELINE_PLAN_AGENT = [
    {"step": "判断重复 + 候选准备", "needs_agent": False,
     "desc": "dedup(公共 Raw 指纹精确匹配) → speech_entity_resolver 只生成确定性人物候选，不修改原文"},
    {"step": "会议编译", "needs_agent": True,
     "desc": "当前宿主 Agent 执行 Meeting Compiler 任务，读取原文、证据目录和人物候选，一次输出 PREPROCESS + WIKI + MEETING_IR"},
    {"step": "更新 Graph + 学生指导投影 + 收尾", "needs_agent": False,
     "desc": "validate→落位→graph_ingest 建边→validate_graph→既有学生记录幂等更新→finalize_tail(log/index/派生同步)+清理，--resume 一次调用完成"},
]

PIPELINE_PLAN_API = [
    {"step": "摄入会议纪要（代码+API 全自动）", "needs_agent": False,
     "desc": "精确指纹 dedup→候选准备→Meeting Compiler(API 单次语义编译)→validate→落位→统一 IR/建图→图校验→学生指导投影→收尾+清理"},
]

def pipeline_plan_for(mode: str) -> list[dict]:
    """按摄入后端模式返回对应流水线 plan。"""
    return {"agent": PIPELINE_PLAN_AGENT, "api": PIPELINE_PLAN_API}.get(mode, PIPELINE_PLAN_AGENT)
KNOWN_SECTIONS = {"参会者", "三元组"}


# ===== 工具函数 =====

def run(command: list[str]) -> str:
    return ic.run(command, REPO)


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\u4e00-\u9fff]+", "-", text).strip("-")
    return text[:60] if text else "untitled"


def extract_meeting_date(filename: str) -> str:
    """从文件名提取有效 YYYY-MM-DD、YYYYMMDD 或 MMDD，返回紧凑日期。"""
    stem = Path(filename).stem
    for pattern, date_format in (
        (r"^(\d{4}-\d{2}-\d{2})(?:[-_]|$)", "%Y-%m-%d"),
        (r"^(\d{8})(?:[-_]|$)", "%Y%m%d"),
        (r"^(\d{4})(?:[-_]|$)", "%m%d"),
    ):
        match = re.match(pattern, stem)
        if match:
            date_value = match.group(1)
            try:
                datetime.strptime(
                    "2000" + date_value if date_format == "%m%d" else date_value,
                    "%Y%m%d" if date_format == "%m%d" else date_format,
                )
            except ValueError:
                return ""
            return date_value.replace("-", "")
    return ""


def meeting_date_context(date_str: str, *, today: str | None = None) -> dict:
    """Return the committed date plus an explicit provenance marker."""
    today_value = today or datetime.now().strftime("%Y-%m-%d")
    current_year = today_value[:4]
    if re.fullmatch(r"\d{8}", date_str):
        return {
            "date": f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}",
            "storage_year": date_str[:4],
            "date_inferred": False,
            "date_basis": "filename_yyyymmdd",
        }
    if re.fullmatch(r"\d{4}", date_str):
        return {
            "date": f"{current_year}-{date_str[:2]}-{date_str[2:]}",
            "storage_year": current_year,
            "date_inferred": True,
            "date_basis": "filename_mmdd_plus_ingest_year",
        }
    return {
        "date": today_value,
        "storage_year": current_year,
        "date_inferred": True,
        "date_basis": "ingest_date",
    }


def generate_meeting_id(filename: str, title: str) -> str:
    """生成 meeting-id：MMDD-title-slug。"""
    date_part = extract_meeting_date(filename)[-4:]
    if not date_part:
        date_part = datetime.now().strftime("%m%d")
    slug = slugify(title)[:40] if title else slugify(Path(filename).stem)[:40]
    return f"{date_part}-{slug}"


def _fallback_meeting_title(corrected_text: str, filename: str) -> str:
    """裸日期文件名没有 `#` 标题时，从修正文本首句提取短主题，避免 MMDD-MMDD。"""
    for raw_line in corrected_text.splitlines():
        line = re.sub(r"^\ufeff", "", raw_line).strip()
        if not line or line.startswith("元宝会议助手"):
            continue
        line = re.sub(r"^(本次会议主要讨论了|本次会议主要讨论|会议主要讨论了|会议主要讨论)",
                      "", line).strip("，。；;：: ")
        if line:
            line = re.split(r"[，。；;]", line, 1)[0].strip()
            return line[:60]
    return Path(filename).stem


# 会议纪要存储路径按来源域区分：
#   academic → academic/raw/conferences/<year>/ + academic/wiki/conferences/
#   admin    → admin/raw/meetings/<year>/        + admin/wiki/meetings/
#   business → business/raw/conferences/<year>/  + business/wiki/conferences/
MEETING_DOMAINS = {
    "academic": {"raw_sub": "conferences", "wiki_sub": "conferences", "log": "academic/wiki/log.md", "index": "academic/wiki/index.md", "type": "conference-summary", "status": "current"},
    "admin":    {"raw_sub": "meetings",    "wiki_sub": "meetings",    "log": "admin/wiki/log.md",    "index": "admin/wiki/index.md", "type": "meeting-summary", "status": "draft"},
    "business": {"raw_sub": "conferences", "wiki_sub": "conferences", "log": "business/wiki/log.md", "index": "business/wiki/index.md", "type": "meeting-summary", "status": "draft"},
}


def meeting_domain(state: dict) -> tuple[str, dict]:
    """One domain contract for generation, validation and final publication."""
    path_domain = str(state.get("wiki_path") or "").split("/", 1)[0]
    domain = state.get("subproject") or path_domain or "academic"
    if domain not in MEETING_DOMAINS:
        raise ValueError(f"不支持的会议来源域: {domain}")
    cfg = MEETING_DOMAINS[domain]
    expected = {"wiki_path": f"{domain}/wiki/{cfg['wiki_sub']}/",
                "raw_dir": f"{domain}/raw/{cfg['raw_sub']}/"}
    for key, prefix in expected.items():
        if state.get(key) and not str(state[key]).startswith(prefix):
            raise ValueError(f"会议来源域与 {key} 冲突: {domain}")
    for key, expected_path in (("log_path", cfg["log"]), ("index_path", cfg["index"])):
        if state.get(key) and state[key] != expected_path:
            raise ValueError(f"会议来源域与 {key} 冲突: {domain}")
    return domain, cfg


def meeting_paths(subproject: str, meeting_id: str, year: str) -> dict:
    """按来源域返回会议的 raw_dir / wiki_path / log / index 路径。"""
    _, cfg = meeting_domain({"subproject": subproject})
    return {
        "raw_dir": f"{subproject}/raw/{cfg['raw_sub']}/{year}/{meeting_id}",
        "wiki_path": f"{subproject}/wiki/{cfg['wiki_sub']}/{meeting_id}",
        "log": cfg["log"],
        "index": cfg["index"],
    }


def ensure_unique_meeting_id(meeting_id: str, subproject: str = "academic") -> str:
    """冲突自动消歧：加 -2, -3..."""
    base = meeting_id
    _, cfg = meeting_domain({"subproject": subproject})
    wiki_dir = REPO / subproject / "wiki" / cfg["wiki_sub"]
    n = 1
    while (wiki_dir / f"{meeting_id}.md").exists():
        n += 1
        meeting_id = f"{base}-{n}"
    return meeting_id


# ===== 3.1 dedup_check =====

def step_dedup_check(state: dict) -> tuple[bool, str]:
    """仅以 Raw 源文件的二进制指纹确认重复。"""
    state.pop("dedup_result", None)
    state.pop("dedup_title", None)
    source_path = REPO / state["source"]
    try:
        sf.ensure_index(
            db_path=REPO / "cross-domain/source-fingerprints.db",
            roots=tuple(
                REPO / domain / "raw"
                for domain in ("academic", "admin", "teaching", "business")
            ),
            repo=REPO,
        )
        fingerprint_match = sf.lookup_exact(
            source_path,
            db_path=REPO / "cross-domain/source-fingerprints.db",
            repo=REPO,
        )
    except Exception as exc:
        fingerprint_match = None
        state.setdefault("quality_warnings", []).append({
            "issue": "fingerprint_index_unavailable", "detail": str(exc),
        })
    if fingerprint_match:
        state["source_fingerprint"] = {
            key: fingerprint_match[key]
            for key in ("binary_sha256", "size_bytes")
        }
        state["dedup_result"] = [{
            "path": fingerprint_match["raw_path"],
            "binary_sha256": fingerprint_match["binary_sha256"],
        }]
        return True, f"源文件 SHA-256 已存在: {fingerprint_match['raw_path']}"
    return False, ""


# ===== 3.2 preprocess =====

def step_preprocess(state: dict) -> tuple[bool, str]:
    """Build deterministic entity candidates; semantic correction belongs to one compiler."""
    extract_dir = REPO / state["extract_dir"]
    extract_dir.mkdir(parents=True, exist_ok=True)
    source_path = REPO / state["source"]
    candidate_path = extract_dir / "entity-candidates.json"
    run([sys.executable, str(REPO / ".scripts/speech_entity_resolver.py"),
                  str(source_path),
                  "--output", str(candidate_path.relative_to(REPO))])
    if not candidate_path.is_file():
        return False, "speech_entity_resolver 未生成 entity-candidates.json"
    state["entity_candidates"] = str(candidate_path.relative_to(REPO))
    try:
        sgp.prepare_candidate_catalog(state, REPO)
    except (OSError, ValueError) as exc:
        return False, f"学生指导候选目录生成失败: {exc}"
    return True, ""


def build_agent_meeting_wiki_slots_prompt(source_text: str, entity_candidates: str,
                                        meeting_id: str, date_str: str,
                                        sources_path: str, full_date: str, today: str,
                                        errors: list[str] | None = None,
                                        student_candidates: str = "{}",
                                        subproject: str = "academic") -> str:
    """Build the API prompt; record meanings also feed the separate Agent task."""
    _, domain_cfg = meeting_domain({"subproject": subproject})
    error_section = ""
    if errors:
        error_section = "\n\n[上次输出的问题（请修正）]\n" + "\n".join(f"- {e}" for e in errors)
    return f"""你是受限的 Meeting Compiler 语义执行单元。请在同一上下文中一次性完成：
1. 判断必要的转写/人物纠错；
2. 编译会议叙事性 wiki 草稿；
3. 抽取带证据绑定的结构化 MEETING_IR。

[编译顺序与任务终态]
开头自动摘要和待办清单只是候选。先通读逐时讨论并按同一事项核对最终状态，再填写正文和结构化记录，最后交叉检查 decisions 与 tasks；tasks 不是开头待办清单的转抄。
{CURRENT_ACTION_EVIDENCE}

[会议纪要原文，只读事实源]
{source_text}

[程序提供的人物候选目录；exact 项优先复用，review 项必须结合原文判断]
{entity_candidates}{error_section}

[已有学生研究记录目录；person_updates 只能使用其中的 student_key]
{student_candidates}

[会议 ID] {meeting_id}
[日期] {full_date}
[sources 路径] {sources_path}（frontmatter sources 字段必须精确使用此值，不得编造或用 memory:// 等占位）
[今日日期] {today}（created、updated 字段使用此值）

[要求]
1. PREPROCESS 只列必要、证据明确的 exact replacements；original 必须是原文中的连续原串，replacement 不得含换行。没有可靠纠错就返回空数组。不要输出整份改写后的原文。
2. entity_resolutions 逐项记录本轮采用的人物判断，status 只能是 resolved/unchanged/unresolved；证据不足必须 unresolved。身份与角色分别取证：人物身份匹配不证明参会或负责。未解析人物仍保留明确的参会、汇报与责任任务，person/assignee 为空串、label/person_label/assignee_label 保留原称呼，不创建或猜测全局人物身份。任务执行者未明确时 assignee、assignee_label 同为空。叙事正文同样区分不同原称呼及其来源，不把待确认身份写成同一人。
3. Wiki 和 MEETING_IR 必须基于同一组纠错与实体判断，禁止使用相互矛盾的人名或术语。
4. 撰写 {domain_cfg['type']} 类型 wiki 页面，来源域为 {subproject}，含 frontmatter 和正文。
5. frontmatter 必须包含: title, type: {domain_cfg['type']}, sources（值为上方给定的 sources 路径）, source_type: speech-recognition, date（值为上方给定的日期）, confidence: low, status: {domain_cfg['status']}, created（今日日期）, updated（今日日期）。type/status/sources 由程序绑定，表示本次摄入的页面约定。
6. 正文结构: # 标题 → ## Navigation（2-4 句）→ ## Content。{WIKI_CONTENT_CONTRACT}
7. Wiki 简写、纠错、去口语化，但忠实于原文，不编造。区分纪要记载的行为与自动会议助手的解释或推测；后者注明来源和不确定性，Wiki 与 IR 使用相同证据强度。
8. 原文每个非空行前有程序分配的 [sNNNN] evidence_id。MEETING_IR 每个事实必须引用至少一个真实 evidence_id；不得编造路径、行号或 evidence_id。
9. 议题保留有来源依据的学术概念名。英文全称和缩写仅在原文明确给出时使用；原文只有缩写且含义未确认时保留原称呼，不为双语格式猜测或补造全称、替换缩写。决策只保留会议结束时仍有效的最终判断。先提出后被纠正、否决或替换的方案只能作为 Wiki 背景，不得与最终结论压成同一 decision；尚未确定的选择进入待办并明确“待确认”。待办保留可执行动作，不把决策和待办压缩成关键词。
10. attendees/reports/decisions/tasks/topics 各自独占对应事实。relations 只容纳议题间的涉及/紧密相关于或人物间的指导/师从/受指导于，不得重复参会、汇报、决策、待办或会议议题，不得使用“本会议”等指代词。
11. person_updates 只提取目录中已有学生的明确研究进展、下一步、阻塞、决定、里程碑或方向变化。person 必须精确复制 student_key，person_label 必须与目录一致；不提取出席信息、能力或态度评价、个人隐私、未明确归属的任务和推测性内容。
12. 会议纪要主要用于学术灵感与构思，抽取密度宜低，只保留能支持发现、到达和后续行动的核心导航事实。
13. 严格按 META → PREPROCESS → WIKI → MEETING_IR 的顺序输出，不要增加其他产物或解释文字。

MEETING_IR 是一个合法 JSON 对象，字段必须恰为：
- protocol_version: "{MEETING_COMPILER_PROTOCOL}"
- attendees: [{{"person":"canonical entity 路径","label":"姓名","evidence_ids":["s0001"]}}]
- topics: [{{"label":"规范议题","predicate":"讨论|涉及|规划","evidence_ids":["s0002"]}}]
- reports: [{{"person":"canonical entity 路径","person_label":"姓名","topic":"规范议题","evidence_ids":["s0003"]}}]
- decisions: [{{"text":"完整决策或学术判断","evidence_ids":["s0004"]}}]
- tasks: [{{"text":"完整待办","assignee":"canonical entity 路径","assignee_label":"姓名","evidence_ids":["s0005"]}}]
- relations: [{{"subject":"规范概念或人物路径","predicate":"涉及|紧密相关于|指导|师从|受指导于","object":"规范概念或人物路径","evidence_ids":["s0006"]}}]
- person_updates: [{{"person":"学生目录中的 student_key","person_label":"学生姓名","kind":"progress|next_step|blocker|decision|milestone|topic_change","text":"可独立理解的更新","evidence_ids":["s0007"]}}]
没有内容的数组返回 []。
完整记录契约：{json.dumps(meeting_ir_record_contract(), ensure_ascii=False)}

[输出格式]
PREPROCESS 中仅放一个合法 JSON 对象，之后直接接 <<<WIKI>>>；不添加 <<</PREPROCESS>>> 结束标签。
<<<META>>>
doc_date: <会议日期，从纪要内容提取；有什么提什么，如 2024-03 或 2024-03-15>
title: <会议标题>
doc_type: meeting
<<</META>>>
{PREPROCESS_DELIMITER}
{{"protocol_version":"{MEETING_COMPILER_PROTOCOL}","transcript_replacements":[{{"original":"原文精确片段","replacement":"纠正后片段","reason":"原文或人物候选依据"}}],"entity_resolutions":[{{"mention":"原文称呼","canonical":"entity 路径或规范姓名；unresolved 时为空串","status":"resolved|unchanged|unresolved","reason":"判断依据"}}]}}
<<<WIKI>>>
（完整 wiki markdown 草稿，含 frontmatter、Navigation 与 Content）
{MEETING_IR_DELIMITER}
（一个合法 MEETING_IR JSON 对象）"""


def build_evidence_catalog(source_text: str) -> list[dict]:
    """Assign stable IDs to non-empty Raw lines without changing the source."""
    return [
        {"evidence_id": f"s{line_number:04d}", "line": line_number, "text": line.strip()}
        for line_number, line in enumerate(source_text.splitlines(), start=1)
        if line.strip()
    ]


def _write_evidence_catalog(state: dict, source_text: str) -> tuple[list[dict], Path]:
    catalog = build_evidence_catalog(source_text)
    path = REPO / state["extract_dir"] / "evidence-catalog.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    state["evidence_catalog"] = str(path.relative_to(REPO))
    return catalog, path


def _annotated_evidence_text(catalog: list[dict]) -> str:
    return "\n".join(f"[{row['evidence_id']}] {row['text']}" for row in catalog)


def compile_meeting_slots(meeting_ir: dict) -> str:
    """Compile typed IR to the legacy semantic grammar consumed by graph_ingest."""
    lines = ["参会者:"]
    lines.extend(row["person"] for row in meeting_ir["attendees"] if row["person"].strip())
    lines.append("汇报者:")
    lines.extend(f"{row['person']} | {row['topic']}" for row in meeting_ir["reports"] if row["person"].strip())
    lines.append("决策:")
    lines.extend(row["text"] for row in meeting_ir["decisions"])
    lines.append("待办:")
    lines.extend(f"{row['text']} | {row['assignee']}" for row in meeting_ir["tasks"] if row["assignee"].strip())
    lines.append("三元组:")
    lines.extend(
        f"本会议 | {row['predicate']} | {row['label']}"
        for row in meeting_ir["topics"]
    )
    lines.extend(
        f"{row['subject']} | {row['predicate']} | {row['object']}"
        for row in meeting_ir["relations"]
    )
    return "\n".join(lines) + "\n"


def _wiki_person_link(person: str, label: str) -> str:
    if not person.strip():
        return f"{label}（身份待确认）"
    target = person.split("/wiki/", 1)[-1] if "/wiki/" in person else person
    return f"[[{target}|{label}]]"


def _evidence_refs(row: dict) -> str:
    return "".join(f"[^meeting-{item}]" for item in row["evidence_ids"])


def _wiki_task(row: dict) -> str:
    owner = (_wiki_person_link(row["assignee"], row["assignee_label"])
             if row["assignee"].strip() or row["assignee_label"].strip() else "责任人未明确")
    return f"{owner}：{row['text']}"


# Only explicit meeting markers are citations. Preserve code, links and ordinary prose.
_BODY_CITATION = re.compile(
    r"(?P<literal>`+[^`\n]*`+|!?\[[^\]\n]*\]\([^\n)]*\)|\[\[[^\n]*?\]\])"
    r"|(?<![\\!])\[(?P<single>\^meeting-[^]\n]*|s\d{4}(?:[-–]s\d{4})?)\]"
    r"|（(?P<group>s\d{4}(?:[-–]s\d{4})?(?:[、,，] *s\d{4}(?:[-–]s\d{4})?)*)）"
)


def _bind_body_citations(body: str, lines: dict[str, int]) -> tuple[str, dict[str, str]]:
    """Bind body-only references and previously rendered footnotes on every projection."""
    refs = {}

    def bind(value):
        first, sep, last = value.removeprefix("^meeting-").replace("–", "-").partition("-")
        if first not in lines or (sep and (last not in lines or lines[last] < lines[first])):
            raise ValueError(f"invalid or unbound meeting citation: {value[:60]}")
        key = first + ("-" + last if last else "")
        refs[key] = f"L{lines[first]}" + (f"-L{lines[last]}" if last else "")
        return f"[^meeting-{key}]"

    def render(match):
        if match["literal"]:
            return match[0]
        if match["group"]:
            return "".join(bind(key) for key in re.split(r"[、,，] *", match["group"]))
        return bind(match["single"])

    result = []
    fence = ""
    for line in body.splitlines(keepends=True):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker or fence:
            if not fence:
                fence = marker[1]
            elif marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = ""
            result.append(line)
            continue
        if re.match(r"^\s*\[\^meeting-[^]]+\]:", line):
            raise ValueError("meeting footnote definitions are generated from the evidence catalog")
        result.append(_BODY_CITATION.sub(render, line))
    return "".join(result), refs


def compile_meeting_navigation(markdown: str, meeting_ir: dict, *,
                               raw_source: str, date: str,
                               catalog: list[dict]) -> str:
    """Project typed meeting facts into a cited, human-scannable Wiki block."""
    frontmatter, body = _meeting_frontmatter(markdown)
    frontmatter["compiler_protocol"] = MEETING_COMPILER_PROTOCOL
    body = re.sub(
        r"\n?<!-- meeting-navigation:start -->.*?<!-- meeting-navigation:end -->\n?",
        "\n", body, flags=re.S,
    )
    attendee_links = [
        _wiki_person_link(row["person"], row["label"])
        for row in meeting_ir["attendees"]
    ]
    participant_line = f"> {date}"
    if attendee_links:
        participant_line += " · 参会者：" + "、".join(attendee_links)
    h1 = re.search(r"(?m)^#\s+.+$", body)
    if h1:
        tail = body[h1.end():]
        tail = re.sub(r"\A\s*\n>[^\n]*", "", tail, count=1)
        body = body[:h1.end()] + "\n\n" + participant_line + tail

    sections: list[str] = ["<!-- meeting-navigation:start -->", "### 会议导航"]
    counts = [f"{label} {len(meeting_ir[key])} 条" for key, label in (
        ("attendees", "参会"), ("reports", "汇报"), ("tasks", "待办"),
    ) if meeting_ir[key]]
    if counts:
        sections.extend(["", "已提取记录：" + " · ".join(counts) + "。"])
    structured = [
        ("参会者", meeting_ir["attendees"],
         lambda row: _wiki_person_link(row["person"], row["label"])),
        ("核心议题", meeting_ir["topics"],
         lambda row: f"{row['predicate']}：{row['label']}"),
        ("汇报", meeting_ir["reports"],
         lambda row: f"{_wiki_person_link(row['person'], row['person_label'])}：{row['topic']}"),
        ("决策", meeting_ir["decisions"], lambda row: row["text"]),
        ("待办事项", meeting_ir["tasks"], _wiki_task),
        ("相关关系", meeting_ir["relations"],
         lambda row: f"{row['subject']} · {row['predicate']} · {row['object']}"),
        ("学生指导更新", meeting_ir["person_updates"],
         lambda row: (
             f"{row['person_label']}·{sgp.KIND_LABELS[row['kind']]}：{row['text']}"
         )),
    ]
    lines = {row["evidence_id"]: row["line"] for row in catalog}
    body, citations = _bind_body_citations(body, lines)
    for heading, rows, render in structured:
        if not rows:
            continue
        sections.extend(["", f"#### {heading}"])
        for row in rows:
            sections.append(f"- {render(row)}{_evidence_refs(row)}")
            for key in row["evidence_ids"]:
                citations[key] = f"L{lines[key]}"
    if citations:
        sections.append("")
        for key, locator in citations.items():
            sections.append(f"[^meeting-{key}]: {raw_source}#{locator}")
    sections.append("<!-- meeting-navigation:end -->")
    body = body.rstrip() + "\n\n" + "\n".join(sections) + "\n"
    header = yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).rstrip("\n")
    return f"---\n{header}\n---\n{body.lstrip()}"


# ===== 3.3 write_wiki + evidence-bound meeting IR =====


def _load_entity_candidates(state: dict) -> tuple[dict, str]:
    candidate_relative = state.get("entity_candidates") or state.get("entity_resolution", "")
    if not candidate_relative:
        return {}, ""
    candidate_path = REPO / candidate_relative
    if not candidate_path.is_file():
        return {}, ""
    try:
        return json.loads(candidate_path.read_text(encoding="utf-8")), ""
    except (OSError, json.JSONDecodeError):
        return {}, "entity candidate catalog 解析失败"


def _compiler_request(state: dict, source_text: str, entity_candidates: dict, *,
                      host_agent: bool, extra_errors: list[str] | None = None
                      ) -> tuple[str, str]:
    date_str = state.get("date_str", "")
    today = datetime.now().strftime("%Y-%m-%d")
    date_context = meeting_date_context(date_str, today=today)
    state.update(date_context)
    full_date = date_context["date"]
    sources_path = f"{state['raw_dir']}/{state['source_filename']}"
    errors = []
    for key in ("wiki_errors", "slots_errors", "compiler_errors"):
        for error in state.get(key, []) or []:
            if str(error) not in errors:
                errors.append(str(error))
    for error in extra_errors or []:
        if str(error) not in errors:
            errors.append(str(error))
    catalog, catalog_path = _write_evidence_catalog(state, source_text)
    guidance_catalog = sgp.load_candidate_catalog(state, REPO)
    source_context = _annotated_evidence_text(catalog)
    if host_agent:
        source_context = (
            f"请使用读取工具完整读取仓库内 `{state['source']}` 与 "
            f"`{catalog_path.relative_to(REPO)}` 一次。"
            "原文是事实源，目录提供 evidence_id；不要修改这些文件。"
        )
    prompt = build_agent_meeting_wiki_slots_prompt(
        source_context,
        json.dumps(entity_candidates, ensure_ascii=False, sort_keys=True),
        state["meeting_id"], date_str, sources_path, full_date, today,
        errors or None,
        json.dumps(guidance_catalog, ensure_ascii=False, sort_keys=True),
        subproject=meeting_domain(state)[0],
    )
    context_hash = task_context_hash(
        source_text,
        entity_candidates,
        meeting_id=state["meeting_id"],
        target_source_path=sources_path,
        errors=errors,
        guidance_candidates=guidance_catalog,
    )
    return prompt, context_hash


def prepare_meeting_agent_task(state: dict, source_text: str, entity_candidates: dict,
                               output_path: Path, errors: list[str], *,
                               handoff_reason: str | None = None) -> dict:
    """Expose the shared Meeting Compiler contract without an Agent prompt."""
    sources_path = f"{state['raw_dir']}/{state['source_filename']}"
    guidance_catalog = sgp.load_candidate_catalog(state, REPO)
    context_hash = task_context_hash(
        source_text, entity_candidates, meeting_id=state["meeting_id"],
        target_source_path=sources_path, errors=errors,
        guidance_candidates=guidance_catalog,
    )
    _catalog, catalog_path = _write_evidence_catalog(state, source_text)
    inputs = [{
        "name": "meeting_transcript", "path": state["source"],
        "role": "authoritative_source", "read": "full",
    }, {
        "name": "evidence_catalog", "path": str(catalog_path.relative_to(REPO)),
        "role": "deterministic_raw_line_handles", "read": "full",
    }]
    candidate_path = state.get("entity_candidates") or state.get("entity_resolution")
    if candidate_path:
        inputs.append({
            "name": "entity_candidates", "path": candidate_path,
            "role": "deterministic_candidate_catalog",
        })
    guidance_path = state.get("student_guidance_candidates")
    if guidance_path:
        inputs.append({
            "name": "student_guidance_candidates", "path": guidance_path,
            "role": "exact_existing_student_record_catalog", "read": "full",
        })
    compiler_trace = dict(state.get("meeting_compiler") or {})
    if handoff_reason:
        attempts = state.get("meeting_compiler_attempts") or []
        latest = attempts[-1] if attempts else {}
        artifact_ref = latest.get("output_artifact")
        if artifact_ref:
            artifact = REPO / artifact_ref
            expected = REPO / state["extract_dir"] / f"compiler-attempt-{len(attempts)}.json"
            if (artifact.resolve() == expected.resolve() and artifact.is_file()
                    and hashlib.sha256(artifact.read_bytes()).hexdigest() == latest.get("artifact_sha256")):
                inputs.append({
                    "name": "failed_compiler_output", "path": artifact_ref,
                    "role": "untrusted_candidate_and_diagnostics_not_fact_source",
                    "sha256": latest["artifact_sha256"],
                })
    ir_template = meeting_ir_template()
    title = state["meeting_id"].split("-", 1)[-1]
    frontmatter = {
        "title": title, "type": meeting_domain(state)[1]["type"],
        "sources": [sources_path], "source_type": "speech-recognition",
        "date": state.get("date"), "confidence": "low", "status": meeting_domain(state)[1]["status"],
        "created": datetime.now().date().isoformat(),
        "updated": datetime.now().date().isoformat(),
    }
    output_template = "\n".join([
        "<<<META>>>",
        f"doc_date: {state.get('date') or ''}",
        f"title: {title}",
        "doc_type: meeting", "<<</META>>>", PREPROCESS_DELIMITER,
        json.dumps({
            "protocol_version": MEETING_COMPILER_PROTOCOL,
            "transcript_replacements": [], "entity_resolutions": [],
        }, ensure_ascii=False),
        "<<<WIKI>>>", "---",
        yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).rstrip(),
        "---", f"# {title}", "", "## Navigation", "", "## Content", "",
        MEETING_IR_DELIMITER, json.dumps(ir_template, ensure_ascii=False), "",
    ])
    task = agent_task.prepare(
        state,
        kind="ingest_meeting",
        transaction_id=state["transaction_id"],
        inputs=inputs,
        outputs=[{
            "name": "meeting_compiler_output",
            "path": str(output_path.relative_to(REPO)),
            "format": MEETING_COMPILER_PROTOCOL,
        }],
        protocol={
            "name": MEETING_COMPILER_PROTOCOL,
            "template": output_template,
            "template_usage": "Fill Wiki and evidence-bound IR from the declared inputs; update the inferred META title when supported; leave record arrays empty only when the source has no supported records.",
            "order": ["META", "PREPROCESS", "WIKI", "MEETING_IR"],
            "delimiters": {
                "meta": ["<<<META>>>", "<<</META>>>"],
                "preprocess": PREPROCESS_DELIMITER,
                "wiki": "<<<WIKI>>>",
                "meeting_ir": MEETING_IR_DELIMITER,
            },
            "preprocess_schema": {
                "protocol_version": MEETING_COMPILER_PROTOCOL,
                "transcript_replacements": ["original", "replacement", "reason"],
                "entity_resolutions": ["mention", "canonical", "status", "reason"],
            },
            "meta": {"fields": ["doc_date", "title", "doc_type"], "doc_type": "meeting"},
            "wiki": {
                "required_sections": ["Navigation", "Content"],
                "frontmatter": frontmatter,
                "title_binding": "same as META.title; template title is the current inferred title",
                "content": WIKI_CONTENT_CONTRACT,
                "source_binding": "program binds final Raw path after META; cite only this transaction source or existing verified sources",
            },
            "meeting_ir": {
                "protocol_version": MEETING_COMPILER_PROTOCOL,
                "fields": list(ir_template),
                "sections": [field for field in ir_template if field != "protocol_version"],
                "template": ir_template,
                "evidence": "every item references evidence_catalog IDs",
                "term_provenance": "preserve source terms; English full names and acronyms require explicit source support; never guess an expansion",
                "records": meeting_ir_record_contract(),
                "topic_predicates": ["讨论", "涉及", "规划"],
                "relation_predicates": ["涉及", "紧密相关于", "指导", "师从", "受指导于"],
                "identity": "identity and role require separate evidence; unresolved identity retains source label; tasks with no stated owner have both assignee fields empty; only resolved roles enter Graph",
                "person_updates": {
                    "student_identity": "person must equal student_guidance_candidates.student_key",
                    "kinds": sorted(sgp.GUIDANCE_KINDS),
                    "exclude": ["attendance_only", "ability_or_attitude_evaluation", "privacy", "inference"],
                },
            },
            "validator": "meeting compiler parser plus Wiki/semantic/graph validators",
        },
        issues=errors,
        commands={
            "resume": f"python3 .scripts/ingest_meeting.py --resume {state['transaction_id']}",
        },
        context={
            "meeting_id": state["meeting_id"],
            "subproject": state.get("subproject", "academic"),
            "date": state.get("date") or None,
            "date_inferred": bool(state.get("date_inferred")),
            "target_source_path": sources_path,
            "context_hash": context_hash,
            **({"handoff_reason": handoff_reason,
                "compiler_diagnostic": compiler_trace.get("diagnostic_summary", {})}
               if handoff_reason else {}),
            "repair_evidence_candidates": evidence_candidates(
                [*errors, *((state.get("meeting_compiler") or {}).get("diagnostic_summary") or {}).get("issues", [])],
                _catalog,
            ),
            "spec_locator": "operations/INGEST.md",
        },
    )
    state["meeting_compiler"] = ({**compiler_trace,
        "protocol_version": MEETING_COMPILER_PROTOCOL,
        "status": "agent_required", "reason": handoff_reason,
        "context_hash": context_hash,
    } if handoff_reason else {
        "protocol_version": MEETING_COMPILER_PROTOCOL,
        "status": "prepared",
        "reason": "current_agent_task",
        "context_hash": context_hash,
        "model_calls": 0,
    })
    return task


def run_api_meeting_compiler(task_fields: dict):
    """Run the API-only Meeting Compiler adapter behind a patchable seam."""
    from dsh.meeting_compiler_agent import MeetingCompilerAgent, MeetingCompilerTask

    return MeetingCompilerAgent(MeetingCompilerTask(**task_fields)).run()


def _compiler_retry_context(state: dict, input_hash: str) -> dict:
    attempts = state.get("meeting_compiler_attempts") or []
    if not attempts or not attempts[-1].get("output_artifact"):
        return {}
    latest = attempts[-1]
    if latest.get("input_hash") != input_hash:
        return {}
    expected = REPO / state["extract_dir"] / f"compiler-attempt-{len(attempts)}.json"
    artifact = REPO / latest["output_artifact"]
    if artifact.resolve() != expected.resolve():
        raise ValueError("compiler retry artifact does not match latest transaction attempt")
    encoded = artifact.read_bytes()
    if hashlib.sha256(encoded).hexdigest() != latest.get("artifact_sha256"):
        raise ValueError("compiler retry artifact hash mismatch")
    payload = json.loads(encoded)
    if (payload.get("transaction_id") != state.get("transaction_id", "")
            or payload.get("attempt") != len(attempts)
            or payload.get("input_hash") != input_hash):
        raise ValueError("compiler retry artifact identity mismatch")
    return {"previous_output": payload.get("assembled_output") or payload["response_text"],
            "previous_diagnostic": payload["diagnostic"]}


def _compiler_diagnostic_summary(diagnostic: dict) -> dict:
    """Keep bounded parser diagnostics after extract cleanup, without source excerpts."""
    summary = {}
    truncated = False
    for key, limit in (
        ("kind", 64), ("stage", 64), ("segment", 64), ("error_type", 64),
        ("message", 300), ("coordinate_space", 200),
    ):
        value = diagnostic.get(key)
        if isinstance(value, str):
            summary[key] = value[:limit]
            truncated |= len(value) > limit
    for key in ("line", "column", "position"):
        value = diagnostic.get(key)
        if type(value) is int and value >= 0:
            summary[key] = value
    issues = diagnostic.get("issues")
    if isinstance(issues, list):
        summary["issue_count"] = len(issues)
        summary["issues"] = [item[:300] for item in issues[:12] if isinstance(item, str)]
        truncated |= len(issues) > 12 or any(
            not isinstance(item, str) or len(item) > 300 for item in issues[:12]
        )
    if truncated:
        summary["truncated"] = True
    known = ("MEETING_IR.exact_closing_marker", "MEETING_IR.duplicate_evidence_ids")
    for name in known:
        if name in diagnostic.get("normalizations", []):
            summary.setdefault("normalizations", []).append(name)
    count = diagnostic.get("duplicate_evidence_count")
    if type(count) is int and count > 0:
        summary["duplicate_evidence_count"] = count
    return summary


def _record_compiler_output(state: dict, result, trace: dict, input_hash: str) -> None:
    attempts = state.setdefault("meeting_compiler_attempts", [])
    summary = _compiler_diagnostic_summary(getattr(result, "diagnostic", {}))
    if summary:
        trace["diagnostic_summary"] = summary
    attempts.append(trace)
    if not hasattr(result, "response_text"):
        return
    artifact = REPO / state["extract_dir"] / f"compiler-attempt-{len(attempts)}.json"
    payload = {
        "transaction_id": state.get("transaction_id", ""), "attempt": len(attempts),
        "input_hash": input_hash, "context_hash": trace["context_hash"],
        "status": result.status, "reason": result.reason,
        "response_text": result.response_text, "diagnostic": result.diagnostic,
    }
    if getattr(result, "assembled_output", ""):
        payload["assembled_output"] = result.assembled_output
    if getattr(result, "repair_request", None):
        payload["repair_request"] = result.repair_request
    encoded = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    artifact.write_bytes(encoded)
    artifact.chmod(0o600)
    trace.update({"output_artifact": str(artifact.relative_to(REPO)),
                  "artifact_sha256": hashlib.sha256(encoded).hexdigest(),
                  "input_hash": input_hash})


def step_prepare_unified_handoff(state: dict, errors: list[str],
                                 handoff_reason: str = "wiki_revision_budget_exhausted"
                                 ) -> tuple[bool, str]:
    """Keep exhausted compiler recovery on the full Meeting Compiler protocol."""
    source_path = REPO / state["source"]
    try:
        source_text = source_path.read_text(encoding="utf-8")
    except OSError as exc:
        return False, f"会议原文读取失败: {exc}"
    entity_candidates, candidate_error = _load_entity_candidates(state)
    if candidate_error:
        return False, candidate_error
    agent_output = REPO / state["extract_dir"] / "agent-meeting-compiler.txt"
    state["_awaiting_agent_wiki_slots"] = True
    state["compiler_errors"] = list(dict.fromkeys(str(error) for error in errors))
    prepare_meeting_agent_task(
        state, source_text, entity_candidates, agent_output,
        state["compiler_errors"], handoff_reason=handoff_reason,
    )
    return True, ""


def _meeting_frontmatter(markdown: str) -> tuple[dict, str]:
    """Parse only the YAML header; never interpret or rewrite meeting body text."""
    match = re.match(r"\A---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?=\r?\n|\Z)", markdown, re.S)
    if not match:
        raise ValueError("frontmatter 格式错误")
    try:
        frontmatter = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        raise ValueError(f"frontmatter YAML 无效: {exc}") from exc
    if not isinstance(frontmatter, dict):
        raise ValueError("frontmatter 必须是 YAML mapping")
    return frontmatter, markdown[match.end():]


def bind_meeting_source(markdown: str, source_path: str, *, previous_sources: tuple[str, ...] = ()) -> str:
    """Bind the program-owned canonical Raw path regardless of proposal YAML style."""
    frontmatter, body = _meeting_frontmatter(markdown)
    def rebind_footnote(match: re.Match) -> str:
        locator = wl.normalize_raw_footnote_locator(match.group(2))
        previous, fragment = wl.raw_locator.split_locator(locator)
        if previous in previous_sources and re.fullmatch(r"L\d+(?:-L?\d+)?", fragment):
            return match.group(1) + source_path + "#" + fragment
        return match.group(0)

    body = re.sub(r"(?m)^(\[\^[^\]\n]+\]:[ \t]+)([^\n]+)$", rebind_footnote, body)
    frontmatter["sources"] = [source_path]
    header = yaml.safe_dump(frontmatter, allow_unicode=True, sort_keys=False).rstrip("\n")
    return f"---\n{header}\n---{body}"


def step_write_wiki(state: dict) -> tuple[bool, str]:
    """Run or consume the one-shot Meeting Compiler proposal."""
    try:
        subproject, domain_cfg = meeting_domain(state)
    except ValueError as exc:
        return False, str(exc)
    extract_dir = REPO / state["extract_dir"]
    extract_dir.mkdir(parents=True, exist_ok=True)
    source_path = REPO / state["source"]
    source_text = source_path.read_text(encoding="utf-8")
    agent_output = extract_dir / "agent-meeting-compiler.txt"
    resumed_compiler = state.pop("_awaiting_agent_wiki_slots", False)
    entity_candidates, candidate_error = _load_entity_candidates(state)
    if candidate_error:
        return False, candidate_error
    try:
        guidance_catalog = sgp.load_candidate_catalog(state, REPO)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return False, f"学生指导候选目录读取失败: {exc}"
    # 生成 meeting-id（仅首次）
    if "meeting_id" not in state:
        title = ""
        m = re.search(r"^#\s+(.+)", source_text, re.M)
        if m:
            title = m.group(1).strip()
        if not title:
            title = _fallback_meeting_title(source_text, state["source_filename"])
        base_id = generate_meeting_id(state["source_filename"], title)
        meeting_id = ensure_unique_meeting_id(base_id, subproject)
        state["meeting_id"] = meeting_id
        state["meeting_id_source"] = "source_heading" if m else "source_fallback"
        date_context = meeting_date_context(state.get("date_str", ""))
        state.update(date_context)
        mp = meeting_paths(subproject, meeting_id, date_context["storage_year"])
        state["raw_dir"] = mp["raw_dir"]
        state["wiki_path"] = mp["wiki_path"]
        state["log_path"] = mp["log"]
        state["index_path"] = mp["index"]
    sources_path = f"{state['raw_dir']}/{state['source_filename']}"
    errors = list(state.get("wiki_errors", []) or [])
    errors.extend(state.get("slots_errors", []) or [])
    errors.extend(state.get("compiler_errors", []) or [])
    if not resumed_compiler and ingest_mode() == "agent":
        state["_awaiting_agent_wiki_slots"] = True
        prepare_meeting_agent_task(state, source_text, entity_candidates, agent_output, errors)
        return False, "Agent task prepared"
    prompt, context_hash = _compiler_request(
        state, source_text, entity_candidates, host_agent=False,
    )
    if resumed_compiler:
        if not agent_output.is_file():
            state["_awaiting_agent_wiki_slots"] = True
            agent_task.reopen(
                state, [f"缺少暂存产物: {agent_output.relative_to(REPO)}"],
            )
            return False, f"agent 输出尚未写入: {agent_output.relative_to(REPO)}"
        proposal, parse_error, diagnostic = inspect_meeting_output(
            agent_output.read_text(encoding="utf-8"), source_text=source_text,
            evidence_catalog=build_evidence_catalog(source_text), guidance_catalog=guidance_catalog,
        )
        if proposal is None:
            state["_awaiting_agent_wiki_slots"] = True
            agent_task.reopen(state, [parse_error, json.dumps(diagnostic, ensure_ascii=False)])
            return False, parse_error
        state["meeting_compiler"] = {
            "protocol_version": MEETING_COMPILER_PROTOCOL,
            "status": "compiled",
            "reason": "host_agent_output_validated",
            "context_hash": context_hash,
            "model_calls": 0,
            "diagnostic_summary": _compiler_diagnostic_summary(diagnostic),
        }
    else:
        input_hash = task_context_hash(
            source_text, entity_candidates, meeting_id="", target_source_path="",
            guidance_candidates=guidance_catalog,
        )
        try:
            retry_context = _compiler_retry_context(state, input_hash) if errors else {}
        except (OSError, ValueError) as exc:
            return False, f"Meeting Compiler 重试上下文读取失败: {exc}"
        result = run_api_meeting_compiler({
            "transaction_id": state.get("transaction_id", ""),
            "source_path": state["source"],
            "meeting_id": state["meeting_id"],
            "target_source_path": sources_path,
            "context_hash": context_hash,
            "prompt": prompt,
            "errors": tuple(errors),
            "source_text": source_text,
            "evidence_catalog": build_evidence_catalog(source_text),
            "guidance_catalog": guidance_catalog,
            **retry_context,
        })
        compiler_trace = result.trace() | {"context_hash": context_hash}
        state["meeting_compiler"] = compiler_trace
        try:
            _record_compiler_output(state, result, compiler_trace, input_hash)
        except OSError as exc:
            return False, f"Meeting Compiler 产出暂存失败: {exc}"
        if result.status == "agent_required":
            prepared, error = step_prepare_unified_handoff(
                state, [result.reason], "host_agent_required",
            )
            if not prepared:
                return False, error
            return False, "需要宿主 Agent 接管 Meeting Compiler 任务"
        if result.status != "compiled" or result.proposal is None:
            if result.status == "rejected":
                state["compiler_errors"] = [str(result.reason)]
            return False, f"Meeting Compiler 失败: {result.reason}"
        proposal = result.proposal
    # META 交叉校验
    meta = proposal.get("meta") or {}
    if meta:
        expected_year = "" if state.get("date_inferred") else state.get("storage_year", "")
        mismatches = validate_meta(meta, {"doc_type": "meeting", "year": expected_year})
        if has_type_mismatch(mismatches):
            state["type_mismatch"] = True
            state["meta_mismatches"] = mismatches
            state["meta_info"] = meta
            return False, f"doc_type 不一致（程序=meeting, LLM={meta.get('doc_type', '')}），跳过待 agent 判断"
        if has_year_mismatch(mismatches):
            state["meta_year_ignored"] = {
                "authoritative_year": expected_year,
                "compiler_year": extract_year_from_meta(meta),
                "reason": "explicit_filename_year_is_authoritative",
            }
        compiler_title = str(meta.get("title") or "").strip()
        if compiler_title and state.get("meeting_id_source") != "compiler_meta":
            previous_id = state["meeting_id"]
            final_id = ensure_unique_meeting_id(
                generate_meeting_id(state["source_filename"], compiler_title), subproject,
            )
            state["meeting_id"] = final_id
            state["meeting_id_source"] = "compiler_meta"
            state["meeting_id_rebased_from"] = previous_id
            mp = meeting_paths(subproject, final_id, state["storage_year"])
            state["raw_dir"] = mp["raw_dir"]
            state["wiki_path"] = mp["wiki_path"]
            state["log_path"] = mp["log"]
            state["index_path"] = mp["index"]
    preprocess = proposal["preprocess"]
    try:
        corrected_text = apply_transcript_replacements(
            source_text, preprocess["transcript_replacements"]
        )
    except ValueError as exc:
        return False, f"Meeting Compiler PREPROCESS 无法安全应用: {exc}"
    wiki_content = proposal["wiki_markdown"]
    wiki_content = re.sub(
        r"(?m)^date:\s*.*$", f"date: {state['date']}", wiki_content, count=1,
    )
    wiki_content = re.sub(r"(?m)^date_inferred:\s*.*\n?", "", wiki_content)
    if state.get("date_inferred"):
        wiki_content = re.sub(
            r"(?m)^(date:\s*.*)$", r"\1\ndate_inferred: true", wiki_content, count=1,
        )
    # Canonical ID may have changed after META; bind YAML, not one list spelling.
    correct_source = f"{state['raw_dir']}/{state['source_filename']}"
    previous_sources = [sources_path]
    if state.get("meeting_id_rebased_from"):
        previous_paths = meeting_paths(subproject, state["meeting_id_rebased_from"], state["storage_year"])
        previous_sources.append(f"{previous_paths['raw_dir']}/{state['source_filename']}")
    try:
        wiki_content = bind_meeting_source(wiki_content, correct_source, previous_sources=tuple(previous_sources))
        # Domain metadata is owned by the intake request, not semantic generation.
        fm, body = _meeting_frontmatter(wiki_content)
        fm.update(type=domain_cfg["type"], status=domain_cfg["status"])
        wiki_content = "---\n" + yaml.safe_dump(fm, allow_unicode=True, sort_keys=False) + "---\n" + body
    except ValueError as exc:
        return False, str(exc)
    meeting_ir = proposal.get("meeting_ir")
    if meeting_ir is not None:
        catalog, _catalog_path = _write_evidence_catalog(state, source_text)
        ir_errors = validate_meeting_ir(
            meeting_ir, {row["evidence_id"] for row in catalog},
            evidence_catalog=catalog,
        )
        ir_errors.extend(sgp.validate_person_updates(
            meeting_ir.get("person_updates"), guidance_catalog,
        ))
        if ir_errors:
            state["compiler_errors"] = ir_errors
            return False, "Meeting Compiler MEETING_IR 证据或 schema 校验失败: " + "; ".join(ir_errors[:5])
        try:
            wiki_content = compile_meeting_navigation(
                wiki_content, meeting_ir, raw_source=correct_source,
                date=state["date"], catalog=catalog,
            )
        except (KeyError, ValueError) as exc:
            return False, f"MEETING_IR 投影失败: {exc}"
        slots_content = compile_meeting_slots(meeting_ir)
        meeting_ir_path = extract_dir / "meeting-ir.json"
        meeting_ir_path.write_text(
            json.dumps(meeting_ir, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
        )
        state["meeting_ir"] = str(meeting_ir_path.relative_to(REPO))
        state["meeting_ir_content"] = meeting_ir
    else:
        # Only old in-flight meeting-compiler-v1 tasks may take this compatibility path.
        slots_content = proposal["semantic_slots"]
    corrected_path = extract_dir / "corrected.txt"
    corrected_path.write_text(corrected_text, encoding="utf-8")
    resolution = dict(entity_candidates)
    resolution.update({
        "protocol_version": MEETING_COMPILER_PROTOCOL,
        "compiler_context_hash": context_hash,
        "compiler_entity_resolutions": preprocess["entity_resolutions"],
        "compiler_transcript_replacements": preprocess["transcript_replacements"],
    })
    unresolved = [
        row for row in preprocess["entity_resolutions"]
        if row.get("status") == "unresolved"
    ]
    existing_warnings = [
        warning for warning in state.get("quality_warnings", [])
        if warning.get("issue") != "meeting_entity_unresolved"
    ]
    existing_warnings.extend({
        "issue": "meeting_entity_unresolved",
        "mention": str(row.get("mention") or ""),
        "reason": str(row.get("reason") or ""),
    } for row in unresolved)
    state["quality_warnings"] = existing_warnings
    if unresolved:
        state["quality_status"] = "degraded"
    resolution_path = extract_dir / "entity-resolution.json"
    resolution_path.write_text(
        json.dumps(resolution, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (extract_dir / "wiki.md").write_text(wiki_content, encoding="utf-8")
    state["corrected_path"] = str(corrected_path.relative_to(REPO))
    state["entity_resolution"] = str(resolution_path.relative_to(REPO))
    state["wiki_content"] = wiki_content
    state["slots_content"] = slots_content
    state["semantic_worker"] = "meeting-compiler-agent" if resumed_compiler else "meeting-compiler-api"
    if resumed_compiler:
        agent_task.mark_consumed(state)
    return True, ""


# ===== 3.4 validate_wiki =====

def step_validate_wiki(state: dict) -> list[str]:
    """校验 wiki 结构：frontmatter 必填字段 + 段落。"""
    wiki = state.get("wiki_content", "")
    errors = []
    if not wiki.startswith("---"):
        errors.append("缺少 frontmatter 起始 ---")
        return errors
    try:
        fm, _body = _meeting_frontmatter(wiki)
    except ValueError as exc:
        return [str(exc)]
    required = ["title", "type", "sources", "source_type", "date"]
    for field in required:
        if field not in fm:
            errors.append(f"frontmatter 缺字段: {field}")
    try:
        domain, domain_cfg = meeting_domain(state)
        if fm.get("type") != domain_cfg["type"]:
            errors.append(f"type 应为 {domain_cfg['type']}（域: {domain}）")
        if "status" in fm and fm["status"] not in STATUS_ENUM_BY_DOMAIN[domain]:
            errors.append(f"status 不适用于 {domain}: {fm['status']}")
    except ValueError as exc:
        errors.append(str(exc))
    if not state.get("raw_dir") or not state.get("source_filename"):
        errors.append("sources 缺少事务最终 Raw 路径，不能校验来源绑定")
    else:
        expected = f"{state['raw_dir']}/{state['source_filename']}"
        actual = fm.get("sources")
        if isinstance(actual, str):
            actual = [actual]
        if actual != [expected]:
            errors.append(f"sources 必须精确绑定最终 Raw 路径: {expected}")
    if "## Navigation" not in wiki:
        errors.append("缺少 ## Navigation 段")
    if "## Content" not in wiki:
        errors.append("缺少 ## Content 段")
    meeting_ir = state.get("meeting_ir_content")
    if meeting_ir is not None:
        if fm.get("compiler_protocol") != MEETING_COMPILER_PROTOCOL:
            errors.append(f"compiler_protocol 应为 {MEETING_COMPILER_PROTOCOL}")
        if "### 会议导航" not in wiki:
            errors.append("缺少程序生成的 ### 会议导航 段")
        expected_values = [
            *(row["person"] or row["label"] for row in meeting_ir["attendees"]),
            *(row["label"] for row in meeting_ir["topics"]),
            *(row["topic"] for row in meeting_ir["reports"]),
            *(row["text"] for row in meeting_ir["decisions"]),
            *(row["text"] for row in meeting_ir["tasks"]),
            *(row["text"] for row in meeting_ir["person_updates"]),
        ]
        for value in expected_values:
            visible = value.split("/wiki/", 1)[-1] if "/wiki/" in value else value
            if visible not in wiki:
                errors.append(f"MEETING_IR 项未投影到 Wiki: {value}")
        wiki_path = REPO / state["extract_dir"] / "wiki.md"
        if wiki_path.is_file() and state.get("raw_dir") and state.get("source_filename"):
            raw_path = f"{state['raw_dir']}/{state['source_filename']}"
            locator_errors = wl.validate_wiki_page(
                wiki_path,
                raw_overrides={raw_path: REPO / state["source"]},
                require_citations=True,
            )
            errors.extend(f"会议导航来源无效: {error}" for error in locator_errors)
    return errors


# ===== 3.3b write_slots =====

def step_write_slots(state: dict) -> tuple[bool, str]:
    """Consume slots emitted by the same Meeting Compiler invocation."""
    if state.get("slots_content"):
        return True, ""
    return False, "Meeting Compiler 未产出 <<<SLOTS>>> 段"


# ===== 3.5 fill_semantics =====

def normalize_slots(text: str) -> str:
    """归一化语义槽格式。"""
    lines = text.splitlines()
    result = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        result.append(stripped)
    return "\n".join(result) + "\n"


# step_fill_semantics → ic.step_fill_semantics(state, REPO, normalize_slots)


# ===== 3.6 validate_semantics =====

def is_clearly_descriptive(obj: str) -> bool:
    if len(obj) <= 8:
        return False
    return bool(re.search(r'[\u3002,\uff0c\uff1b;]', obj))


def _meeting_allowed_predicates() -> set[str]:
    """会议域合法谓词集（含 predicate_tiers.yaml 登记的）。"""
    allowed = {"参会", "讨论", "涉及", "汇报", "规划", "决策",
               "指导", "师从", "受指导于", "待办"}
    try:
        import yaml
        tiers = yaml.safe_load((REPO / ".scripts/predicate_tiers.yaml").read_text(encoding="utf-8"))
        for pred_name in (tiers.get("predicates") or {}):
            allowed.add(pred_name)
    except Exception:
        pass
    return allowed


def step_validate_semantics(state: dict) -> tuple[list[str], list[dict]]:
    """校验语义槽合法性（委托 ingest_common）。"""
    return ic.validate_semantics(state, REPO, _meeting_allowed_predicates())


def step_repair_slots(state: dict, warnings: list[dict]) -> tuple[bool, str]:
    """3.6b：机械修复优先，剩余问题最多一次结构化 Worker。"""
    return ic.repair_slots(
        state, REPO, warnings, step_validate_semantics,
        non_blocking_issues=NON_BLOCKING_ISSUES,
    )


# ===== 落位（委托 ingest_common）=====

FINALIZE_CONFIG = {
    "doc_id_key": "meeting_id",
    "manifest_files": lambda state: [state["source_filename"], "corrected.txt", "entity-resolution.json"],
    "copy_source": True,
}


def _fingerprint_artifact(state: dict, repo: Path) -> dict:
    source_path = repo / state["raw_dir"] / state["source_filename"]
    return {
        "source_path": source_path,
        "text_path": source_path,
        "source_kind": source_path.suffix.lower().lstrip("."),
    }


FINALIZE_TAIL_CONFIG = {
    "doc_id_key": "meeting_id",
    "get_log_path": lambda state, REPO: REPO / state.get("log_path", "academic/wiki/log.md"),
    "get_index_path": lambda state, REPO: REPO / state.get("index_path", "academic/wiki/index.md"),
    "index_section": "## 会议",
    "entry_prefix": "conferences/",
    "fingerprint_artifact": _fingerprint_artifact,
    "build_log_entry": lambda ctx: (
        "\n## [" + ctx["today"] + "] ingest | ingest_meeting.py 摄入 " + ctx["doc_id"] + "\n"
        "- **来源与归档**：inbox 会议纪要经 speech_entity_resolver 纠错后落位至 `"
        + ctx["state"].get("raw_dir", "") + "/`。\n"
        "- **来源页**：新建 `" + meeting_domain(ctx["state"])[1]["wiki_sub"] + "/"
        + ctx["page_name"] + ".md`（" + meeting_domain(ctx["state"])[1]["type"] + "），" + ctx["title"] + "。\n"
        "- **图谱巩固**：增量写入 " + str(ctx["edges"]) + " 条边"
        + ("，catch-all 关键词 " + str(ctx["report"].get("catch_all_keywords_added", 0)) + " 个"
           if ctx["report"].get("catch_all_keywords_added") else "") + "。\n"
        "- **学生指导投影**：提取 "
        + str((ctx["state"].get("student_guidance_report") or {}).get("update_count", 0))
        + " 条更新，写入 "
        + str(len((ctx["state"].get("student_guidance_report") or {}).get("updated_records", [])))
        + " 个已有学生档案。\n"
        "- **验证**：`ingest_check --graph` PASS（ERROR=0）。\n"
    ),
}


def step_finalize(state: dict) -> tuple[bool, str]:
    return ic.step_finalize(state, REPO, FINALIZE_CONFIG)


def step_update_graph(state: dict) -> tuple[bool, str]:
    return ic.step_update_graph(state, REPO)


def step_validate_graph(state: dict) -> list[str]:
    return ic.step_validate_graph(state, REPO)


def step_post_commit_projection(state: dict) -> tuple[bool, str]:
    return sgp.apply_projection(state, REPO)


def step_finalize_tail(state: dict) -> tuple[bool, str]:
    try:
        _, cfg = meeting_domain(state)
    except ValueError as exc:
        return False, str(exc)
    config = {**FINALIZE_TAIL_CONFIG, "entry_prefix": cfg["wiki_sub"] + "/",
              "get_log_path": lambda _state, repo: repo / cfg["log"],
              "get_index_path": lambda _state, repo: repo / cfg["index"]}
    return ic.step_finalize_tail(state, REPO, config)

# ===== 主编排循环 =====



MEETING_SPEC = {
    "script_name": "ingest_meeting.py",
    "preprocess_label": "speech_entity_resolver 人物候选准备",
    "unified_semantic_worker": True,
    "completion_label_key": "meeting_id",
    "cleanup_after": "validate_graph",
    "rollback_fn": None,
    "finalize_tail_failure": "warn",
    "recovery_limits": RECOVERY_LIMITS,
    "non_blocking_issues": NON_BLOCKING_ISSUES,
    "normalize_slots": normalize_slots,
    "steps": {
        "dedup_check": step_dedup_check,
        "preprocess": step_preprocess,
        "write_wiki": step_write_wiki,
        "validate_wiki": step_validate_wiki,
        "write_slots": step_write_slots,
        "validate_semantics": step_validate_semantics,
        "repair_slots": step_repair_slots,
        "prepare_unified_handoff": step_prepare_unified_handoff,
        "finalize": step_finalize,
        "update_graph": step_update_graph,
        "validate_graph": step_validate_graph,
        "post_commit_projection": step_post_commit_projection,
        "finalize_tail": step_finalize_tail,
    },
}


def run_pipeline(state: dict) -> dict:
    # This runs only on a new invocation, never in the failed provider loop.
    trace = state.get("meeting_compiler") or {}
    failure = inbox_state.classify_failure(state) or {}
    if (state.get("status") == "failed" and not state.get("resume_from")
            and trace.get("status") == "escalated"
            and failure.get("category") == "api_network_transient"
            and not state.get("graph_report")
            and not (state.get("raw_dir") and (REPO / state["raw_dir"]).exists())):
        if ingest_mode() == "api":
            if not rp.consume(state, "infrastructure", RECOVERY_LIMITS,
                              detail="explicit meeting transport resume"):
                inbox_state.save(state["transaction_id"], state)
                return state
        inbox_state.transition(state, "write_wiki", reason="explicit_meeting_transport_resume",
                               allowed_targets={"write_wiki"})
        state["errors"] = []
        inbox_state.save(state["transaction_id"], state)
    return ingest_pipeline.run_pipeline(state, MEETING_SPEC, progress)

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--txt", help="inbox/ 下的会议纪要 .txt 文件路径")
    parser.add_argument("--subproject", default="academic",
                        choices=["academic", "admin", "business"],
                        help="会议来源域（决定存储路径）：academic(默认)/admin/business")
    parser.add_argument("--resume", help="恢复已有事务 ID")
    parser.add_argument("--verbose", action="store_true", help="进度打印到 stdout")
    args = parser.parse_args()
    is_resume = bool(args.resume)
    if args.resume:
        state = inbox_state.load(args.resume)
        if not state:
            raise SystemExit(f"ERROR: 事务不存在: {args.resume}")
    elif args.txt:
        txt_path = (REPO / args.txt).resolve()
        if not txt_path.is_file():
            raise SystemExit(f"ERROR: 文件不存在: {args.txt}")
        txn_id = datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "-" + slugify(txt_path.stem)[:20]
        state = {
            "transaction_id": txn_id,
            "status": "dedup_check",
            "source": str(txt_path.relative_to(REPO)),
            "source_filename": txt_path.name,
            "date_str": extract_meeting_date(txt_path.name),
            "subproject": args.subproject,
            "extract_dir": f"temp/inbox-extract/{txn_id}",
            "retry_count": 0,
            "errors": [],
        }
    else:
        parser.error("需要 --txt 或 --resume")
    if not args.verbose:
        import os
        os.makedirs("temp/inbox-state", exist_ok=True)
        log_path = f"temp/inbox-state/{state['transaction_id']}.log"
        set_progress_file(open(log_path, "a", encoding="utf-8"))
        set_progress_log_path(log_path)
        progress(f"ingest_meeting.py 日志: {log_path}")
    try:
        state = run_pipeline(state)
    except Exception as exc:
        state["status"] = "failed"
        state["errors"] = [f"未预期异常: {type(exc).__name__}: {exc}"]
        inbox_state.save(state["transaction_id"], state)
    if is_resume:
        maintenance = ic.run_resume_post_maintenance(state)
        if maintenance is not None:
            state["maintenance"] = maintenance
            inbox_state.save(state["transaction_id"], state)
    if state["status"] == "completed":
        payload = {
            "status": "completed",
            "meeting_id": state.get("meeting_id"),
            "raw_dir": state.get("raw_dir"),
            "wiki_path": state.get("wiki_path"),
            "graph_report": state.get("graph_report"),
            "transaction_id": state["transaction_id"],
            "quality_status": state.get("quality_status") or (
                "degraded" if state.get("quality_warnings") else "complete"
            ),
            "quality_warnings": state.get("quality_warnings", []),
            "quality_warning_history": state.get("quality_warning_history", []),
        }
        if state.get("maintenance") is not None:
            payload["maintenance"] = state["maintenance"]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    elif state["status"] == "duplicate_found":
        print(json.dumps({
            "status": "duplicate_found",
            "dedup_result": state.get("dedup_result"),
            "transaction_id": state["transaction_id"],
        }, ensure_ascii=False, indent=2))
    elif agent_task.is_prepared(state):
        print(json.dumps(agent_task.payload(state), ensure_ascii=False, indent=2))
    elif state["status"] == "agent_required":
        print(json.dumps(inbox_state.output_payload(state, {
            "status": "agent_required",
            "message": "API 自动流程需要外部 Meeting Compiler 修正",
            "prompt": state.get("agent_prompt", ""),
            "write_to": state.get("agent_write_to", ""),
            "pipeline_plan": pipeline_plan_for(ingest_mode()),
            "transaction_id": state["transaction_id"],
        }), ensure_ascii=False, indent=2))
    else:
        print(json.dumps(inbox_state.output_payload(state, {
            "status": state["status"],
            "errors": state.get("errors", []),
            "transaction_id": state["transaction_id"],
        }), ensure_ascii=False, indent=2))
        log_path = ic.get_progress_log_path()
        if log_path:
            print(f"日志: {log_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
