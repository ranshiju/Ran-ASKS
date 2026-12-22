#!/usr/bin/env python3
"""ingest_inbox.py — inbox 统一摄入入口：确定性分流 + 双后端语义裁决。

扫描 inbox/ 下的文件，按扩展名+内容关键词分类，分发到对应摄入脚本：
  - PDF + 学术特征（Abstract/References/arXiv/DOI）→ ingest_paper.py
  - PDF 非学术 → ingest_document.py
  - .txt + 会议特征（会议/参会/元宝会议助手/时间戳）→ ingest_meeting.py
  - .txt 非会议 / .docx / .doc / .pptx / .md → ingest_document.py；会议速记保留 meeting source_kind

分类先由 Python 完成（pymupdf 前2页 + 关键词评分）。`--run` 遇到不确定
样本时，Agent backend 返回单个批量任务，API backend 调用受限分类器；高置信度文件
和 dry-run 都不触发语义裁决。

用法：
  python3 .scripts/ingest_inbox.py                    # 扫描+分类，打印分流表（dry run）
  python3 .scripts/ingest_inbox.py --run              # 扫描+分类+逐个分发执行
  python3 .scripts/ingest_inbox.py --file inbox/x.pdf # 单文件分类
  python3 .scripts/ingest_inbox.py --run --file inbox/x.pdf  # 单文件执行
  python3 .scripts/ingest_inbox.py --download URL1 URL2      # 下载 PDF 到 inbox/ 再处理
  python3 .scripts/ingest_inbox.py --download URL --run       # 下载并摄入
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
import shlex
import shutil
import subprocess
import sys
import urllib.parse
import unicodedata
import uuid
import inbox_source_policy
import bibliography_sidecar
import bibliography_update
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import ingest_common as ic
import agent_task
import inbox_state
import inbox_plan
from inbox_plan import classify_academic_document, read_document_preview
import ingest_user_assertions
import source_fingerprints as sf
import trash_util
INBOX = REPO / "inbox"


def call_json(*args, **kwargs):
    """API-only adapter kept patchable for classification tests."""
    from llm_structured import call_json as api_call_json
    return api_call_json(*args, **kwargs)


def classify_file_details(path: Path) -> dict:
    return inbox_plan.classify_source(path, preview_reader=read_document_preview)


def is_academic_pdf(path: Path) -> bool:
    return classify_file_details(path)["file_type"] == "paper"


def is_meeting_txt(path: Path) -> bool:
    return classify_file_details(path)["file_type"] == "meeting"


def classify_file(path: Path) -> str:
    """兼容入口：返回 'paper' / 'meeting' / 'document'。"""
    return classify_file_details(path)["file_type"]


def classification_review_schema(value) -> bool:
    if not isinstance(value, dict):
        return False
    if value.get("doc_type") not in {"paper", "meeting", "document", "ambiguous"}:
        return False
    if value.get("confidence") not in {"high", "medium", "low"}:
        return False
    reasons = value.get("reasons")
    evidence = value.get("evidence_quotes")
    return (isinstance(reasons, list) and 1 <= len(reasons) <= 4
            and all(isinstance(item, str) and item.strip() for item in reasons)
            and isinstance(evidence, list) and len(evidence) <= 4
            and all(isinstance(item, str) for item in evidence))


def review_low_confidence_classification(path: Path, decision: dict) -> dict:
    """用受限 API 分类器裁决不确定样本；不读知识库、不写任何持久层。"""
    if agent_task.ingest_backend() != "api":
        raise RuntimeError("Agent backend 不调用 API 分类器")
    allowed_types = ({"paper", "document"} if path.suffix.lower() == ".pdf"
                     else {"meeting", "document"})
    allowed = "|".join(sorted(allowed_types))
    prompt = f"""你是受程序约束的文档类型裁决组件。只判断来源类型，不生成 Wiki 或三元组。

[来源格式]
{path.suffix.lower()}

[程序判断]
type={decision['file_type']}
score={decision['score']}
threshold={decision['threshold']}
markers={json.dumps(decision['markers'], ensure_ascii=False)}

[有限正文]
{decision.get('review_text', '')}

[要求]
1. doc_type 只能为 {allowed}|ambiguous。
2. 只依据有限正文中的明确结构信号；不得用文件名或常识臆测。
3. 证据不足就返回 ambiguous，不要勉强同意程序。
4. evidence_quotes 只复制正文中的短原句，最多 4 条。
5. 只输出 JSON：
{{"doc_type":"...","confidence":"high|medium|low","reasons":["..."],"evidence_quotes":["..."]}}"""
    review_id = "classify-" + hashlib.sha256(str(path.resolve()).encode()).hexdigest()[:12]
    result = call_json(
        prompt, classification_review_schema, max_tokens=600, retries=1,
        operation="ingest_type_review", reasoning="fast", transaction_id=review_id,
        system="你是文档类型裁决组件，只输出符合契约的 JSON。",
    )
    if not result.get("ok"):
        return {"status": "review_error", "error": result.get("error", "API 分类复核失败"),
                "classification_transaction_id": review_id}
    review = dict(result.get("parsed") or {})
    if review.get("doc_type") not in allowed_types | {"ambiguous"}:
        return {
            "status": "review_error",
            "error": f"API 分类类型不适用于 {path.suffix.lower()}: {review.get('doc_type')}",
            "classification_transaction_id": review_id,
        }
    review["status"] = "ok"
    review["classification_transaction_id"] = review_id
    return review


def reconcile_classification(decision: dict, review: dict) -> tuple[str | None, str]:
    """用 API 或当前 Agent 的中高置信度结果裁决程序不确定样本。"""
    if review.get("status") != "ok":
        return None, f"分类复核失败: {review.get('error', 'unknown')}"
    api_type = review.get("doc_type")
    if api_type == "ambiguous":
        return None, "分类复核认为证据不足（ambiguous）"
    if review.get("confidence") == "low":
        return None, "分类复核置信度仍为 low"
    return str(api_type), ""


def _classification_result_template(pending: list[dict]) -> dict:
    """Build a schema-valid, fail-closed scaffold for the current batch."""
    return {
        "decisions": [{
            "file": item["file"],
            "doc_type": "ambiguous",
            "confidence": "low",
            "reasons": ["证据不足，需根据 review_text 裁决"],
            "evidence_quotes": [],
        } for item in pending],
    }


def _classification_task(pending: list[dict], args, issues: list | None = None) -> dict:
    identity = [
        {"file": item["file"], "sha256": hashlib.sha256(
            item["review_text"].encode("utf-8")
        ).hexdigest()}
        for item in pending
    ]
    digest = hashlib.sha256(
        json.dumps(identity, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()[:16]
    directory = REPO / "temp" / "inbox-classification"
    directory.mkdir(parents=True, exist_ok=True)
    input_path = directory / f"{digest}-input.json"
    output_path = directory / f"{digest}-result.json"
    input_path.write_text(json.dumps({
        "schema": "inbox-classification-input-v1",
        "items": pending,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    rerun = ["python3", ".scripts/ingest_inbox.py", "--run"]
    if args.subproject:
        rerun.extend(["--subproject", args.subproject])
    for path, domain in getattr(args, "subproject_for", []):
        rerun.extend(["--subproject-for", path, domain])
    if args.file:
        rerun.extend(["--file", args.file])
    if getattr(args, "ocr_result", None):
        rerun.extend(["--ocr-result", args.ocr_result])
    if getattr(args, "allow_remote_ppt", False):
        rerun.append("--allow-remote-ppt")
    if getattr(args, "allow_remote_ocr", False):
        rerun.append("--allow-remote-ocr")
    for override in getattr(args, "as_document", []):
        rerun.append("--as-document")
        if override:
            rerun.append(override)
    rerun.extend(["--classification-file", str(output_path.relative_to(REPO))])
    return agent_task.make_task(
        kind="inbox_classification",
        transaction_id=f"inbox-classification-{digest}",
        inputs=[{
            "name": "classification_candidates",
            "path": str(input_path.relative_to(REPO)),
            "role": "program_scored_bounded_source_text",
            "read": "full",
        }],
        outputs=[{
            "name": "classification_decisions",
            "path": str(output_path.relative_to(REPO)),
            "format": "inbox-classification-result-v1",
        }],
        protocol={
            "name": "inbox-classification-result-v1",
            "template": _classification_result_template(pending),
            "shape": {"decisions": [{
                "file": "input file",
                "doc_type": "allowed_types item or ambiguous",
                "confidence": "high|medium|low",
                "reasons": "1-4 strings",
                "evidence_quotes": "0-4 exact source quotes",
            }]},
            "evidence_rules": [
                "Copy short contiguous snippets from review_text.",
                "Whitespace and PDF word-internal hyphen line wraps are normalized.",
                "Do not repair OCR spelling, punctuation, or lexical content inside quotes.",
            ],
            "validator": "ingest_inbox.classification_review_schema",
        },
        issues=list(issues or []),
        commands={"resume": "INGEST_BACKEND=agent " + " ".join(
            shlex.quote(part) for part in rerun
        )},
    )


def _load_agent_classifications(path: Path) -> dict[str, dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    decisions = payload.get("decisions") if isinstance(payload, dict) else None
    if not isinstance(decisions, list):
        raise ValueError("classification result 缺少 decisions")
    result = {}
    for decision in decisions:
        file_name = str(decision.get("file") or "") if isinstance(decision, dict) else ""
        if not file_name or file_name in result or not classification_review_schema(decision):
            raise ValueError("classification decision 不符合 schema 或 file 重复")
        result[file_name] = {**decision, "status": "ok"}
    return result


def _validate_agent_classification(path: Path, decision: dict, review: dict) -> None:
    allowed_types = ({"paper", "document"} if path.suffix.lower() == ".pdf"
                     else {"meeting", "document"})
    if review.get("doc_type") not in allowed_types | {"ambiguous"}:
        raise ValueError(f"{path}: doc_type 不适用于来源格式")
    source = _normalized_evidence_text(decision.get("review_text", ""))
    invalid = [
        (index, quote)
        for index, quote in enumerate(review.get("evidence_quotes", []))
        if quote and _normalized_evidence_text(quote) not in source
    ]
    if invalid:
        details = "; ".join(
            f"evidence_quotes[{index}]={quote[:120]!r}" for index, quote in invalid
        )
        raise ValueError(f"{path}: 分类引文无法回溯 review_text: {details}")


def _normalized_evidence_text(value: str) -> str:
    """Normalize representation noise while preserving lexical evidence."""
    normalized = unicodedata.normalize("NFKC", str(value or ""))
    normalized = re.sub(r"(?<=\w)-[ \t]*\r?\n[ \t]*(?=\w)", "-", normalized)
    return " ".join(normalized.split())


def dispatch_command(file_type: str, rel_path: str, subproject: str,
                     document_type: str | None = None,
                     source_kind: str = "ordinary", *, ocr_result: str | None = None,
                     allow_remote_ocr: bool = False, allow_remote_ppt: bool = False) -> list[str]:
    """返回对应类型的分发命令；academic 文档必须已有显式分类。"""
    if file_type == "paper":
        return [sys.executable, str(REPO / ".scripts/ingest_paper.py"), "--pdf", rel_path]
    if file_type == "meeting":
        return [sys.executable, str(REPO / ".scripts/ingest_meeting.py"),
                "--txt", rel_path, "--subproject", subproject]
    if subproject == "academic" and not document_type:
        raise ValueError("classification_required: academic 文档缺少 document_type")
    command = [sys.executable, str(REPO / ".scripts/ingest_document.py"),
               "--file", rel_path, "--subproject", subproject,
               "--entrypoint", "inbox"]
    if document_type:
        command.extend(["--document-type", document_type])
    if source_kind != "ordinary":
        command.extend(["--source-kind", source_kind])
    if ocr_result:
        command.extend(["--ocr-result", ocr_result])
    if allow_remote_ppt:
        command.append("--allow-remote-ppt")
    if allow_remote_ocr:
        command.append("--allow-remote-ocr")
    return command


def dsi_tool(file_type: str, rel_path: str, subproject: str,
             document_type: str | None = None,
             source_kind: str = "ordinary", *, ocr_result: str | None = None,
             allow_remote_ocr: bool = False, allow_remote_ppt: bool = False) -> tuple[str, dict]:
    """返回 DSH ingest tool 名与参数，替代直接 subprocess dispatch。"""
    if file_type == "paper":
        return "ingest_paper_pdf", {"pdf": rel_path}
    if file_type == "meeting":
        return "ingest_meeting_txt", {"file": rel_path, "subproject": subproject}
    if subproject == "academic" and not document_type:
        raise ValueError("classification_required: academic 文档缺少 document_type")
    args = {"file": rel_path, "subproject": subproject, "entrypoint": "inbox"}
    if document_type:
        args["document_type"] = document_type
    if source_kind != "ordinary":
        args["source_kind"] = source_kind
    if ocr_result:
        args["ocr_result"] = ocr_result
    if allow_remote_ppt:
        args["allow_remote_ppt"] = True
    if allow_remote_ocr:
        args["allow_remote_ocr"] = True
    return "ingest_document_file", args


def _pipeline_script(file_type: str) -> str:
    return {
        "paper": "ingest_paper.py",
        "meeting": "ingest_meeting.py",
        "document": "ingest_document.py",
    }.get(file_type, "")


def _resume_tool_args(state: dict, *, ocr_result: str | None = None,
                      allow_remote_ocr: bool = False,
                      allow_remote_ppt: bool = False) -> tuple[str, dict]:
    tool = {
        "ingest_paper.py": "ingest_paper_resume",
        "ingest_meeting.py": "ingest_meeting_resume",
        "ingest_document.py": "ingest_document_resume",
    }.get(str(state.get("pipeline_script") or ""))
    if not tool:
        raise ValueError("same-source transaction has unsupported pipeline owner")
    args = {"txn": str(state.get("transaction_id") or "")}
    if tool == "ingest_document_resume":
        if ocr_result:
            args["ocr_result"] = ocr_result
        if allow_remote_ocr:
            args["allow_remote_ocr"] = True
        if allow_remote_ppt:
            args["allow_remote_ppt"] = True
    return tool, args


def scan_inbox(*, directories: list[Path] | None = None) -> list[Path]:
    """扫描 inbox/，仅在 facts-pending.md 含事实条目时纳入处理。"""
    sources, _ = inbox_plan.discover_sources(INBOX, REPO, directories=directories)
    return [p for p in sources
            if p != INBOX / "facts-pending.md" or inbox_plan.fact_entries(p)]


def download_pdfs(urls: list[str], verbose: bool = True) -> list[Path]:
    """下载 URL 列表到 inbox/，返回已下载文件路径。"""
    INBOX.mkdir(parents=True, exist_ok=True)
    downloaded = []
    for url in urls:
        parsed = urllib.parse.urlparse(url)
        name = Path(parsed.path).name
        if not name or not name.lower().endswith(".pdf"):
            # arxiv URL: https://arxiv.org/pdf/2401.12345 → 2401.12345.pdf
            m = re.search(r"(\d{4}\.\d{4,5})", url)
            name = f"{m.group(1)}.pdf" if m else f"downloaded-{len(downloaded)+1}.pdf"
        dest = INBOX / name
        # 下载前查重：arxiv ID 查图 + raw 目录，已存在则跳过
        arxiv_id = re.search(r"(\d{4}\.\d{4,5})", name)
        if arxiv_id and _already_ingested(arxiv_id.group(1)):
            if verbose:
                print(f"  ⊘ 跳过 {url}（arXiv:{arxiv_id.group(1)} 已在知识库）", flush=True)
            continue
        if verbose:
            print(f"  下载 {url} → inbox/{name}...", flush=True)
        result = subprocess.run(
            ["curl", "-sL", "-o", str(dest), url],
            capture_output=True, text=True,
        )
        if result.returncode == 0 and dest.stat().st_size > 1000:
            downloaded.append(dest)
            if verbose:
                print(f"  ✓ {dest.stat().st_size} bytes")
        elif verbose:
            print(f"  ✗ 下载失败: {result.stderr[:200]}", file=sys.stderr)
    return downloaded


def _already_ingested(arxiv_id: str) -> bool:
    """查 arxiv ID 是否已在知识库（图 alias + raw source.yaml）。"""
    # 1. 查图：alias 或 node path 含该 arxiv ID
    try:
        import graph_lib as gl
        conn = gl.connect(gl.graph_db_for("academic/wiki/papers/x"))
        hit = conn.execute(
            "SELECT 1 FROM aliases WHERE alias LIKE ? LIMIT 1",
            (f"%{arxiv_id}%",),
        ).fetchone()
        if hit:
            return True
        hit = conn.execute(
            "SELECT 1 FROM nodes WHERE path LIKE ? OR title LIKE ? LIMIT 1",
            (f"%{arxiv_id}%", f"%{arxiv_id}%"),
        ).fetchone()
        conn.close()
        if hit:
            return True
    except Exception:
        pass
    # 2. 查 raw 目录：source.yaml external_path 含该 arxiv ID
    raw_refs = REPO / "academic" / "raw" / "references"
    if raw_refs.exists():
        for d in raw_refs.iterdir():
            sy = d / "source.yaml"
            if sy.is_file() and arxiv_id in sy.read_text(encoding="utf-8"):
                return True
    return False


def _extract_last_json(stdout: str) -> dict:
    """从子进程 stdout 中提取最后一个工作流结果 JSON。

    graph_report 内的 Hub/page 对象也可能带 active/current 等 status；这里只
    接受摄入工作流状态，避免把领域对象误当作最终返回体。
    """
    if not stdout:
        return {}
    fallback = {}
    terminal = {}
    saw_status = False
    workflow_statuses = {
        "completed", "duplicate_found", "prepared", "agent_required", "failed",
        "type_mismatch", "classification_required", "bibliographic_review_required",
        "validation_error", "partial", "error",
    }
    decoder = json.JSONDecoder()
    cursor = 0
    while cursor < len(stdout):
        idx = stdout.find("{", cursor)
        if idx < 0:
            break
        try:
            obj, end = decoder.raw_decode(stdout[idx:])
        except json.JSONDecodeError:
            cursor = idx + 1
            continue
        cursor = idx + end
        if not isinstance(obj, dict):
            continue
        if fallback == {}:
            fallback = obj
        if "status" not in obj:
            continue
        saw_status = True
        if str(obj.get("status", "")).lower() in workflow_statuses:
            terminal = obj
    if terminal:
        return terminal
    return {} if saw_status else fallback


def _meeting_identity(stem: str) -> dict[str, str]:
    """Recognize explicit dates and session numbers without interpreting version numbers."""
    result = {}
    matched = re.search(r"(?<!\d)((?:19|20)\d{2})[-_.年 ]?(\d{1,2})[-_.月 ]?(\d{1,2})日?(?!\d)", stem)
    if matched:
        try:
            result["date"] = datetime(*map(int, matched.groups())).date().isoformat()
        except ValueError:
            pass
    for number, unit in re.findall(r"第\s*([0-9零一二三四五六七八九十百〇两]+)\s*([届次期场])", stem):
        result[unit] = number.lstrip("0") or "0"
    return result


def _relation_hints(classified):
    """分析分类后的文件列表，输出可能的版本/补充关系提示。

    启发式：同类(document/meeting) + 文件名相似或含版本关键词(盖章/扫描/补充/v2/版本)
    → 提示 agent 可能是同一材料的版本/补充，考虑用 --related-to 关联摄入。
    纯提示，不自动判定关系——最终决策由 agent 基于语义判断。
    """
    if len(classified) < 2:
        return []
    hints = []
    # 同类型文件两两比较
    by_type = {}
    for f, ftype, rel in classified:
        by_type.setdefault(ftype, []).append((f, ftype, rel))
    for ftype, items in by_type.items():
        if len(items) < 2:
            continue
        for i, (f_a, _, rel_a) in enumerate(items):
            name_a = f_a.stem.lower()
            identity_a = _meeting_identity(name_a)
            for f_b, _, rel_b in items[i+1:]:
                name_b = f_b.stem.lower()
                if ftype == "meeting" or re.search(r"会议|纪要|例会|委员会|会议录|minutes|meeting", name_a + " " + name_b):
                    identity_b = _meeting_identity(name_b)
                    if any(identity_a[k] != identity_b[k] for k in identity_a.keys() & identity_b.keys()):
                        continue
                # 文件名相似度（共同词比例）
                words_a = set(name_a.replace("_", " ").replace("-", " ").split())
                words_b = set(name_b.replace("_", " ").replace("-", " ").split())
                common = words_a & words_b
                if not common:
                    continue
                similarity = len(common) / max(len(words_a), len(words_b))
                # 版本关键词
                has_version_a = any(kw in name_a for kw in VERSION_KEYWORDS)
                has_version_b = any(kw in name_b for kw in VERSION_KEYWORDS)
                if similarity >= 0.5 or (has_version_a or has_version_b):
                    primary = f_b.name if has_version_a else f_a.name
                    secondary = f_a.name if has_version_a else f_b.name
                    hints.append(
                        f"  ⚡ '{primary}' 与 '{secondary}' 文件名相似({similarity:.0%})，"
                        f"可能是同一材料的版本/补充。"
                        f"建议先摄入主文档，再用 --related-to 关联摄入次文档。"
                    )
    return hints


VERSION_KEYWORDS = ("盖章", "扫描", "补充", "v2", "版本", "修订", "签字", "正式版")


def _is_version_file(path: Path) -> bool:
    """判断文件名是否含版本/补充关键词，此类文件应排在其主文档之后。"""
    name = path.stem.lower()
    return any(kw in name for kw in VERSION_KEYWORDS)


def _plan_ingest_order(classified):
    """为多文档摄入制定执行顺序：主文档优先，版本/补充靠后。

    规则：
    1. 含版本关键词（盖章/扫描/补充/v2 等）的文件优先级降为 1，其余为 0
    2. 同优先级内保持原有排序（字母序/时间序）
    3. 版本文件紧随其相似的主文档之后（通过文件名共同词匹配）
    """
    if len(classified) < 2:
        return classified, []
    scored = [(0 if not _is_version_file(item[0]) else 1, i, item)
              for i, item in enumerate(classified)]
    scored.sort(key=lambda t: (t[0], t[1]))
    ordered = [item for _, _, item in scored]
    # 记录哪些文件被重排了
    original_names = [f.name for f, _, _ in classified]
    ordered_names = [f.name for f, _, _ in ordered]
    reorder_notes = []
    if original_names != ordered_names:
        version_files = [f.name for f, _, _ in ordered if _is_version_file(f)]
        if version_files:
            reorder_notes.append(f"版本/补充文件排后: {', '.join(version_files)}")
    return ordered, reorder_notes


def _map_paper_batch_results(parsed: dict) -> list[dict]:
    """把 ingest_paper.py --inbox 的 items 映射为统一结果条目。"""
    results = []
    if not isinstance(parsed, dict):
        return results
    items = parsed.get("items")
    if not isinstance(items, list):
        return results
    for item in items:
        if not isinstance(item, dict):
            continue
        source = str(item.get("source", ""))
        source = Path(source).as_posix()
        fname = source.removeprefix("inbox/") if source.startswith("inbox/") else Path(source).name
        status = item.get("status", "")
        entry = {"file": fname, "type": "paper", "ok": False, "status": status or "unknown"}
        for key in ("source", "transaction_id", "paper_id", "raw_dir", "wiki_path",
                    "execution_backend", "state_ref", "runtime_status_ref", "next_action"):
            if item.get(key) is not None:
                entry[key] = item[key]
        if status == "completed":
            entry["ok"] = True
            for key in ("paper_id", "raw_dir", "wiki_path", "engine", "graph_report",
                        "transaction_id", "proposition_status", "proposition_details",
                        "bibliographic_worker", "workspace_worker", "relationship_worker",
                        "semantic_repair_worker", "execution_backend",
                        "quality_status", "quality_warnings", "quality_warning_history"):
                if item.get(key) is not None:
                    entry[key] = item[key]
        elif status == "duplicate_found":
            entry["ok"] = True
            for key in ("paper_id", "transaction_id"):
                if item.get(key) is not None:
                    entry[key] = item[key]
        elif status in {
            "partial", "failed", "prepared", "agent_required", "bibliographic_review_required",
            "validation_error", "classification_required",
        }:
            errors = item.get("errors") or []
            if isinstance(errors, list):
                entry["reason"] = (
                    errors[0] if errors else
                    "API 产物等待宿主 Agent 复核或修正"
                    if status == "agent_required" and item.get("execution_backend") == "api"
                    else status
                )
            else:
                entry["reason"] = str(errors)
            for key in (
                "transaction_id", "retryable", "next_action", "next_actions", "resume_from",
                "failure_signature", "bibliographic_review", "agent_task", "write_to",
                "workspace_worker", "execution_backend", "failure_disposition",
            ):
                if item.get(key) is not None:
                    entry[key] = item[key]
        else:
            entry["reason"] = str(item.get("errors") or status or "unknown")
        results.append(entry)
    return results


def _result_entry(file_name: str, file_type: str, parsed: dict, content: str = "") -> dict:
    status = str(parsed.get("status") or "unknown") if isinstance(parsed, dict) else "unknown"
    if status == "type_mismatch":
        errors = parsed.get("errors") or ["type_mismatch"]
        return {"file": file_name, "type": file_type, "ok": False, "skipped": True,
                "reason": errors[0], "status": status}
    if status in {"completed", "duplicate_found"}:
        entry = {"file": file_name, "type": file_type, "ok": True, "status": status}
        for key in (
            "paper_id", "admin_id", "raw_dir", "wiki_path", "engine",
            "graph_report", "transaction_id", "proposition_status",
            "proposition_details", "bibliographic_worker", "workspace_worker",
            "relationship_worker", "execution_backend",
            "semantic_repair_worker", "quality_status", "quality_warnings",
            "quality_warning_history",
            "entrypoint", "semantic_backend", "ocr_backend",
        ):
            if parsed.get(key) is not None:
                entry[key] = parsed[key]
        return entry
    if status == "classification_required":
        errors = parsed.get("errors") or ["需要显式分类"]
        return {"file": file_name, "type": file_type, "ok": False, "skipped": True,
                "status": status, "reason": errors[0]}
    pending_statuses = {
        "prepared", "agent_required", "partial", "bibliographic_review_required",
        "validation_error", "graph_ready",
    }
    if status in pending_statuses:
        errors = parsed.get("errors") or []
        review_error = (parsed.get("bibliographic_review") or {}).get("error", "")
        reason = (
            "Agent task prepared" if status == "prepared" else
            (
                errors[0] if errors else "API 产物等待宿主 Agent 复核或修正"
                if parsed.get("execution_backend") == "api"
                else "等待宿主 Agent 接管暂存任务"
            ) if status == "agent_required" else
            "部分完成" if status == "partial" else
            errors[0] if errors else review_error or status
        )
        entry = {"file": file_name, "type": file_type, "ok": False,
                 "status": status, "reason": reason}
        for key in (
            "transaction_id", "errors", "retryable", "next_action", "next_actions", "resume_from",
            "failure_signature", "bibliographic_review", "agent_task", "write_to",
            "failure_disposition", "workflow_status", "internal_status",
            "workspace_worker", "execution_backend",
            "entrypoint", "semantic_backend", "ocr_backend",
        ):
            if parsed.get(key) is not None:
                entry[key] = parsed[key]
        if parsed.get("schema") == agent_task.SCHEMA_VERSION:
            entry["agent_task"] = agent_task.payload({"agent_task": parsed})
        return entry
    diagnostic = parsed.get("errors") or parsed.get("error")
    if diagnostic:
        first = diagnostic[0] if isinstance(diagnostic, list) else diagnostic
        reason = (json.dumps(first, ensure_ascii=False) if isinstance(first, dict) else str(first))
    elif parsed:
        reason = str(parsed.get("message") or status)
    else:
        reason = content.splitlines()[0][:200] if content and content.splitlines() else status
    entry = {"file": file_name, "type": file_type, "ok": False,
             "status": status, "reason": reason}
    for key in ("errors", "error", "transaction_id", "retryable", "next_action",
                "resume_from", "failure_signature", "failure_disposition"):
        if parsed.get(key) is not None:
            entry[key] = parsed[key]
    return entry


def _write_json_atomic(path: Path, value: dict | list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.with_name(path.name + ".tmp")
    temp_path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temp_path.replace(path)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_inbox_file(value: str) -> Path:
    """Resolve a public --file argument and enforce the inbox boundary."""
    path = (REPO / value).resolve()
    try:
        path.relative_to(INBOX.resolve())
    except ValueError as exc:
        raise ValueError("--file 只接受 inbox/ 内文件；仓库外附件请使用 --import-file") from exc
    if not path.is_file():
        raise ValueError(f"文件不存在: {value}")
    if inbox_source_policy.is_retained(REPO, path):
        raise ValueError("受保护的对话原件请使用 --keep-source 复制摄入")
    return path


def stage_external_file(value: str, import_name: str = "") -> tuple[Path, dict]:
    """Copy one external attachment into inbox with a hash-bound intake receipt."""
    provided = Path(value).expanduser().absolute()
    source = provided.resolve()
    if not source.is_file():
        raise ValueError(f"外部附件不存在: {value}")
    try:
        source.relative_to(INBOX.resolve())
    except ValueError:
        pass
    else:
        raise ValueError("--import-file 用于 inbox/ 外附件；已有 inbox 文件请使用 --file")
    name = import_name.strip() or source.name
    if Path(name).name != name or inbox_plan.is_ignored_entry(Path(name)):
        raise ValueError("--import-name 必须是安全的单文件名")
    digest = _sha256_file(source)
    INBOX.mkdir(parents=True, exist_ok=True)
    target = INBOX / name
    action = "copied"
    if target.exists():
        if target.is_symlink():
            raise ValueError(f"受管 inbox 目标不得是符号链接: {target.name}")
        if target.is_file() and _sha256_file(target) == digest:
            action = "reused_exact"
        else:
            target = INBOX / f"{Path(name).stem}-{digest[:8]}{Path(name).suffix}"
            if target.exists():
                if target.is_symlink() or not target.is_file() or _sha256_file(target) != digest:
                    raise ValueError(f"受管 inbox 目标冲突: {target.name}")
            action = "reused_exact" if target.exists() else "copied_with_hash_suffix"
    companions = bibliography_sidecar.import_companions(provided, target)
    created = False
    try:
        if not target.exists():
            with target.open("xb") as handle:
                created = True
                with source.open("rb") as source_handle:
                    shutil.copyfileobj(source_handle, handle)
            shutil.copystat(source, target)
        if _sha256_file(target) != digest:
            raise ValueError("外部附件暂存后 SHA-256 不一致")
    except (OSError, ValueError):
        if created:
            target.unlink(missing_ok=True)
        for companion in companions:
            if companion["action"] == "copied":
                Path(companion["staged_path"]).unlink(missing_ok=True)
        raise
    receipt = {
        "schema": "inbox-intake-v1",
        "created_at": datetime.now().astimezone().isoformat(),
        "source_path": str(source),
        "source_name": source.name,
        "staged_path": str(target.relative_to(REPO)),
        "binary_sha256": digest,
        "action": action,
        "bibliography_sidecars": companions,
    }
    receipt_path = (
        REPO / "temp/inbox-intake"
        / f"{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}-{digest[:12]}.json"
    )
    try:
        _write_json_atomic(receipt_path, receipt)
    except OSError:
        if created:
            target.unlink(missing_ok=True)
        for companion in companions:
            if companion["action"] == "copied":
                Path(companion["staged_path"]).unlink(missing_ok=True)
        raise
    receipt["receipt_path"] = str(receipt_path.relative_to(REPO))
    return target, receipt


def stage_chat_input(*, source: str | None = None, content: bytes | None = None,
                     import_name: str = "") -> tuple[Path, dict]:
    """Create an exclusively owned inbox copy; only that copy may be cleaned up."""
    if (source is None) == (content is None):
        raise ValueError("provide exactly one chat attachment or pasted document")
    provided = Path(source).expanduser() if source is not None else None
    if provided is not None and provided.is_symlink():
        raise ValueError("对话附件原件不得是符号链接；请提供实际文件路径")
    original = provided.resolve() if provided is not None else None
    if original is not None and not original.is_file():
        raise ValueError(f"对话附件不存在: {source}")
    name = import_name or (original.name if original else "pasted-document.txt")
    if (Path(name).name != name or inbox_plan.is_ignored_entry(Path(name))
            or name == "facts-pending.md" or "\\" in name):
        raise ValueError("对话文档名必须是安全的普通文件名")
    if original is None:
        if Path(name).suffix.lower() not in {".txt", ".md"}:
            raise ValueError("粘贴正文只接受 .txt 或 .md 文件名")
        assert content is not None
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("粘贴正文必须是 UTF-8") from exc
        if not text.lstrip("\ufeff").strip():
            raise ValueError("粘贴正文不能为空")
        digest = hashlib.sha256(content).hexdigest()
    else:
        digest = _sha256_file(original)
        # Persist before any dispatch. Inbox originals remain protected on retry/scan.
        inbox_source_policy.retain_original(REPO, original)
    INBOX.mkdir(parents=True, exist_ok=True)
    target = INBOX / f"{Path(name).stem}-chat-{uuid.uuid4().hex[:12]}{Path(name).suffix}"
    created = False
    companions = []
    try:
        with target.open("xb") as handle:
            created = True
            if original is not None:
                with original.open("rb") as source_handle:
                    shutil.copyfileobj(source_handle, handle)
            else:
                handle.write(content)
        if original is not None:
            shutil.copystat(original, target)  # Preserve source timestamps used by existing date inference.
        if _sha256_file(target) != digest:
            raise ValueError("对话原文暂存后 SHA-256 不一致")
        if provided is not None:
            companions = bibliography_sidecar.import_companions(provided, target)
    except (OSError, ValueError):
        # Only our exclusively created copy is disposable; never touch an original.
        if created:
            target.unlink(missing_ok=True)
        raise
    receipt = {
        "schema": "inbox-intake-v1",
        "created_at": datetime.now().astimezone().isoformat(),
        "origin": "chat_attachment" if original is not None else "chat_text",
        "bibliography_sidecars": companions,
        "source_path": str(original) if original else None,
        "source_name": original.name if original else name,
        "staged_path": str(target.relative_to(REPO)),
        "binary_sha256": digest,
        "action": "copied" if original is not None else "saved_verbatim",
        "source_policy": "retain_original" if original is not None else "no_external_file",
        "cleanup_scope": "staged_copy_only",
    }
    receipt_path = REPO / "temp/inbox-intake" / f"{target.stem}.json"
    try:
        _write_json_atomic(receipt_path, receipt)
    except OSError:
        target.unlink(missing_ok=True)
        for companion in companions:
            if companion["action"] == "copied":
                Path(companion["staged_path"]).unlink(missing_ok=True)
        raise
    receipt["receipt_path"] = str(receipt_path.relative_to(REPO))
    return target, receipt


def resume_transaction(transaction_id: str, backend: str, *,
                       ocr_result: str = "", allow_remote_ocr: bool = False, allow_remote_ppt: bool = False) -> dict:
    """Resume one existing ingest transaction through the unified inbox boundary."""
    if not transaction_id or "/" in transaction_id or "\\" in transaction_id or ".." in transaction_id:
        raise ValueError("事务 ID 非法")
    state = inbox_state.load(transaction_id)
    if not state:
        raise ValueError(f"事务不存在: {transaction_id}")
    pipeline = state.get("pipeline_script") or ""
    tool_map = {
        "ingest_document.py": "ingest_document_resume",
        "ingest_meeting.py": "ingest_meeting_resume",
        "ingest_paper.py": "ingest_paper_resume",
    }
    if pipeline not in tool_map:
        raise ValueError(f"不支持通过 inbox 恢复的事务类型: {pipeline or 'unknown'}")
    if ocr_result or allow_remote_ocr:
        source = Path(str(state.get("source") or ""))
        if pipeline != "ingest_document.py" or source.suffix.lower() not in inbox_plan.IMAGE_SUFFIXES:
            raise ValueError("OCR 参数只适用于图片文档事务")
    tool_args = {"txn": transaction_id}
    if ocr_result:
        tool_args["ocr_result"] = ocr_result
    if allow_remote_ppt:
        if pipeline != "ingest_document.py" or Path(state.get("source", "")).suffix.lower() != ".pptx":
            raise ValueError("PPT 授权仅适用于 PPTX 文档事务")
        tool_args["allow_remote_ppt"] = True
    if allow_remote_ocr:
        tool_args["allow_remote_ocr"] = True
    if backend == "api":
        from dsh.agent_loop import IngestAgentLoop
        loop = IngestAgentLoop(mode="api")
        content = loop.execute(tool_map[pipeline], tool_args)
        parsed = loop.last_structured or _extract_last_json(content)
        log_dir = REPO / "temp/inbox-dsh"
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / f"{loop.session_log.session_id}.jsonl").write_text(
            loop.session_log.to_jsonl() + "\n", encoding="utf-8"
        )
    else:
        command = [sys.executable, str(REPO / ".scripts" / pipeline),
                   "--resume", transaction_id]
        if ocr_result:
            command.extend(["--ocr-result", ocr_result])
        if allow_remote_ppt:
            command.append("--allow-remote-ppt")
        if allow_remote_ocr:
            command.append("--allow-remote-ocr")
        completed = subprocess.run(
            command, cwd=REPO, text=True, capture_output=True, check=False,
        )
        parsed = _extract_last_json(completed.stdout)
    if not isinstance(parsed, dict):
        parsed = {"status": "failed", "errors": ["恢复命令未返回结构化结果"]}
    parsed.setdefault("transaction_id", transaction_id)
    parsed["entrypoint"] = "inbox"
    parsed["backend"] = backend
    parsed.setdefault("semantic_backend", state.get("semantic_backend", backend))
    parsed.setdefault("ocr_backend", state.get("ocr_backend"))
    return parsed


def _raw_duplicate_path(match: dict) -> Path:
    raw_value = Path(str(match.get("raw_path") or ""))
    if not raw_value.parts or raw_value.is_absolute():
        raise ValueError("fingerprint raw_path 必须是仓库相对路径")
    raw_path = (REPO / raw_value).resolve()
    try:
        relative = raw_path.relative_to(REPO.resolve())
    except ValueError as exc:
        raise ValueError("fingerprint raw_path 越出仓库") from exc
    if len(relative.parts) < 3 or relative.parts[1] != "raw":
        raise ValueError("fingerprint raw_path 不在受管 raw/ 目录")
    if not raw_path.is_file():
        raise ValueError("fingerprint 指向的 Raw 文件不存在")
    return raw_path


def cleanup_exact_duplicate(source: Path, match: dict) -> dict:
    """Reverify an exact duplicate, write a receipt, then move it to Trash."""
    expected_hash = str(match.get("binary_sha256") or "")
    if not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
        raise ValueError("fingerprint 缺少合法 binary_sha256")
    repo_root = REPO.resolve()
    source_path = source.resolve()
    try:
        source_relative = source_path.relative_to(repo_root)
    except ValueError as exc:
        raise ValueError("重复源文件越出仓库") from exc
    if len(source_relative.parts) < 2 or source_relative.parts[0] != "inbox":
        raise ValueError("重复源文件必须位于 inbox/")
    if not source_path.is_file():
        raise ValueError("重复源文件不存在")
    if inbox_source_policy.is_retained(REPO, source) or inbox_source_policy.is_retained(REPO, source_path):
        raise ValueError("受保护的对话原件不得作为重复项清理")
    raw_path = _raw_duplicate_path(match)
    source_hash = _sha256_file(source_path)
    raw_hash = _sha256_file(raw_path)
    if source_hash != expected_hash or raw_hash != expected_hash:
        raise ValueError("清理前 source/Raw SHA-256 复核不一致")

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "-", source.stem).strip("-") or "duplicate"
    receipt_path = REPO / "temp" / "inbox-duplicate-receipts" / (
        f"{timestamp}-{safe_stem}-{expected_hash[:12]}.json"
    )
    receipt = {
        "schema": "exact-duplicate-cleanup-v1",
        "status": "verified",
        "source": str(source_relative),
        "raw_path": str(raw_path.relative_to(repo_root)),
        "binary_sha256": expected_hash,
        "verified_at": datetime.now().isoformat(timespec="seconds"),
    }
    companions = bibliography_sidecar.duplicate_companion_status(source_path, raw_path)
    if companions["status"] == "unarchived":
        receipt.update(status="retained_bibliography", bibliography=companions)
        _write_json_atomic(receipt_path, receipt)
        return {"status": "retained_bibliography", "receipt_path": str(receipt_path.relative_to(REPO)),
                "bibliography": companions}
    if companions["status"] == "archived":
        for item in companions["files"]:
            inbox_source_policy.retain_original(REPO, source_path.parent / item["name"])
        receipt["bibliography"] = companions
    _write_json_atomic(receipt_path, receipt)
    try:
        if _sha256_file(source_path) != expected_hash or _sha256_file(raw_path) != expected_hash:
            raise ValueError("写入清理回执后 source/Raw 已变化")
        if source_path.suffix.lower() == ".pdf" and (
                {path.name for path in bibliography_sidecar.discover(
                    source_path, same_name_only=companions.get("discovery_scope") == "same-name")}
                != {item["name"] for item in companions["files"]}):
            raise ValueError("写入清理回执后书目文件集合已变化")
        for item in companions["files"]:
            path = source_path.parent / item["name"]
            if (path.is_symlink() or not path.is_file() or path.stat().st_size > bibliography_sidecar.MAX_FILE_BYTES
                    or _sha256_file(path) != item["sha256"]):
                raise ValueError("写入清理回执后书目文件已变化")
        trash_util.trash_path(source_path)
        if source_path.exists():
            raise RuntimeError("trash 返回后源文件仍存在")
    except Exception as exc:
        receipt["status"] = "failed"
        receipt["errors"] = [str(exc)]
        _write_json_atomic(receipt_path, receipt)
        raise RuntimeError(f"精确重复清理失败: {exc}") from exc
    receipt["status"] = "trashed"
    receipt["removed_directories"] = inbox_source_policy.prune_empty_directories(repo_root, source_path.parents)
    receipt["trashed_at"] = datetime.now().isoformat(timespec="seconds")
    _write_json_atomic(receipt_path, receipt)
    return {
        "status": "trashed",
        "receipt_path": str(receipt_path.relative_to(REPO)),
    }


def user_assertions_handoff(path: Path) -> dict:
    result = ingest_user_assertions.prepare_transaction(path=path, repo=REPO)
    count = result.get("fact_entries", inbox_plan.fact_entries(path))
    result.update({
        "file": path.name,
        "type": "user-assertions",
        "reason": (
            f"facts-pending.md 含 {count} 条用户申明事实；"
            "受管事务已准备，等待填写受限语义提案"
        ),
        "failure_disposition": {
            "category": "semantic_decision",
            "domain": "semantic",
            "disposition": "specialist_review",
            "retryable": False,
            "owner": "primary_agent",
            "next_action": result.get("next_action", "complete_agent_task"),
            "fingerprints": [result.get("transaction_id", "")],
        },
    })
    return result


def _report_counts(results: list[dict]) -> dict:
    pending_statuses = {
        "prepared", "agent_required", "partial", "bibliographic_review_required",
        "validation_error", "graph_ready",
    }
    return {
        "completed": sum(item.get("status") == "completed" for item in results),
        "duplicates": sum(item.get("status") == "duplicate_found" for item in results),
        "awaiting_agent": sum(
            item.get("status") in {"prepared", "agent_required"} for item in results
        ),
        "pending": sum(item.get("status") in pending_statuses for item in results),
        "degraded": sum(item.get("quality_status") == "degraded" for item in results),
        "failed": sum(
            item.get("status") in {"failed", "error", "unknown"}
            or (
                not item.get("ok")
                and not item.get("skipped")
                and item.get("status") not in pending_statuses
            )
            for item in results
        ),
        "skipped": sum(bool(item.get("skipped")) for item in results),
    }


def _safe_session_id(session_id: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", session_id).strip("-.") or "session"


def _auto_resolve_abbreviations(session_id: str) -> dict:
    """Resolve the bounded abbreviation backlog and emit typed Agent review."""
    base_before = ic.lightweight_abbr_resolve(REPO)
    todo_path = REPO / "cross-domain" / "abbreviation-todo.jsonl"
    errors = list(base_before.get("errors", []))
    resolver_report: dict = {
        "status": "completed", "resolved": [], "resolved_count": 0,
        "warning_count": 0, "candidates": [],
    }
    command = [
        sys.executable, str(REPO / ".scripts" / "resolve_abbreviations.py"),
        "--apply", "--todo", str(todo_path), "--json",
    ]
    try:
        result = subprocess.run(
            command, cwd=REPO, capture_output=True, text=True, timeout=120,
        )
        try:
            parsed = json.loads(result.stdout)
            if not isinstance(parsed, dict):
                raise ValueError("resolver JSON must be an object")
            resolver_report = parsed
        except (json.JSONDecodeError, ValueError) as exc:
            errors.append(f"abbreviation resolver invalid JSON: {exc}")
        if result.returncode != 0:
            detail = result.stderr.strip() or str(resolver_report.get("errors") or "")
            errors.append(f"abbreviation resolver exit {result.returncode}: {detail[:300]}")
    except subprocess.TimeoutExpired:
        errors.append("abbreviation resolver timed out after 120s")
    except OSError as exc:
        errors.append(f"abbreviation resolver failed: {exc}")

    base_after = ic.lightweight_abbr_resolve(REPO)
    errors.extend(base_after.get("errors", []))
    current_entries, current_errors = ic._read_abbreviation_todo(todo_path)
    errors.extend(current_errors)
    current_tokens = {
        str(entry.get("token") or entry.get("value") or "").strip()
        for entry in current_entries
        if str(entry.get("token") or entry.get("value") or "").strip()
    }
    candidates = [
        item for item in resolver_report.get("candidates", [])
        if str(item.get("token") or "").strip() in current_tokens
    ]
    from resolve_abbreviations import ambiguity_marker
    remaining_token_count = len(candidates)
    reused_tokens = {item["token"] for item in candidates if ambiguity_marker(REPO, item).is_file()}
    candidates = [item for item in candidates if item["token"] not in reused_tokens]
    review_file = ""
    decision_file = ""
    next_command = ""
    if candidates:
        review_path = (
            REPO / "temp" / "abbreviation-review" /
            f"{_safe_session_id(session_id)}.json"
        )
        decision_path = review_path.with_name(review_path.stem + "-decisions.json")
        decision_file = str(decision_path.relative_to(REPO))
        receipt_file = str(
            (REPO / "temp" / "inbox-maintenance" /
             f"{_safe_session_id(session_id)}.json").relative_to(REPO)
        )
        next_command = (
            "python3 .scripts/resolve_abbreviations.py "
            f"--apply-decisions {decision_file} "
            f"--maintenance-receipt {receipt_file} --json"
        )
        try:
            _write_json_atomic(review_path, {
                "schema": "abbreviation-review-v1",
                "session_id": session_id,
                "allowed_resolution_kinds": [
                    "alias_to_full_name", "canonical_name", "unit_or_standard",
                    "dataset_or_model", "ambiguous",
                ],
                "candidate_token_count": len(candidates),
                "candidate_occurrence_count": sum(
                    len(item.get("occurrences", [])) for item in candidates
                ),
                "candidates": candidates,
                "decision_file": decision_file,
                "decision_schema": {
                    "decisions": [{
                        "token": "candidate token",
                        "resolution_kind": "one allowed_resolution_kinds value",
                        "full_name": "required for alias_to_full_name",
                    }],
                },
                "next_command": next_command,
            })
            review_file = str(review_path.relative_to(REPO))
        except Exception as exc:
            errors.append(f"abbreviation review write failed: {exc}")

    summary = {
        "status": "error" if errors else "agent_required" if candidates else "completed",
        "alias_resolved": (
            int(base_before.get("resolved", 0)) + int(base_after.get("resolved", 0))
        ),
        "prop_resolved": int(resolver_report.get("resolved_count", 0)),
        "remaining": int(base_after.get("remaining", 0)),
        "remaining_tokens": remaining_token_count,
        "reused_ambiguous": len(reused_tokens),
        "remaining_occurrences": int(base_after.get("remaining", 0)),
        "warning_count": int(resolver_report.get("warning_count", len(candidates))),
    }
    if review_file:
        if reused_tokens:
            summary["reused_ambiguous_tokens"] = sorted(reused_tokens)
        summary.update({
            "review_file": review_file,
            "decision_file": decision_file,
            "next_command": next_command,
            "next_action": "agent_review_abbreviation_candidates",
        })
    if errors:
        summary["errors"] = errors
    return summary


def _hub_affected_nodes(results: list[dict]) -> list[str]:
    nodes = []
    for item in results:
        dynamics = ((item.get("graph_report") or {}).get("hub_dynamics") or {})
        nodes.extend(str(node) for node in dynamics.get("affected_nodes", []) if node)
    return list(dict.fromkeys(nodes))


def _hub_route_reviews(results: list[dict]) -> list[dict]:
    """Extract low-margin canonical routes for strong-agent review."""
    from hub_semantics import profile_evidence
    reviews = []
    for item in results:
        graph_report = item.get("graph_report") or {}
        current_route = graph_report.get("hub_scope_route_current") or {}
        if (current_route.get("decision") == "resolved"
                and current_route.get("reason") == "agent_confirmed_override"):
            continue
        route = graph_report.get("hub_scope_route") or {}
        if (route.get("decision") != "candidates"
                or route.get("reason") not in {
                    "scope_margin_too_small", "child_specificity_unsupported",
                }):
            continue
        canonical = [
            {
                key: candidate.get(key)
                for key in ("path", "title", "scope", "score", "canonical")
                if candidate.get(key) is not None
            }
            for candidate in route.get("candidates", [])
            if candidate.get("canonical")
        ]
        reviews.append({
            "file": item.get("file", ""),
            "wiki_path": item.get("wiki_path", ""),
            "transaction_id": item.get("transaction_id", ""),
            "decision": "agent_route_review_required",
            "reason": route.get("reason"),
            "top_score": route.get("top_score"),
            "margin": route.get("margin"),
            "profile": route.get("profile", {}),
            **profile_evidence(route.get("profile") or {}, root=REPO),
            "canonical_candidates": canonical,
            "apply_command_template": (
                "python3 .scripts/hub_semantics.py route-apply "
                f"--page '{item.get('wiki_path', '')}' "
                "--hub '<agent-selected-canonical-hub>' --agent-confirmed "
                f"--transaction-id '{item.get('transaction_id', '')}'"
            ),
        })
    return reviews


def _auto_create_hubs(session_id: str, results: list[dict] | None = None) -> dict:
    """摄入末期 Hub 检查：把新建与分裂候选交给主 Agent。

    调 hub_semantics auto-create --check，达标候选分别写文件供 agent 读取；
    不达标候选静默进 backlog，不向用户报告。
    """
    route_reviews = _hub_route_reviews(results or [])
    affected_nodes = _hub_affected_nodes(results or [])
    if results is not None and not affected_nodes and not route_reviews:
        return {
            "status": "no_action", "reason": "no_affected_nodes",
            "affected_node_count": 0,
        }
    command = [
        sys.executable, str(REPO / ".scripts" / "hub_semantics.py"),
        "auto-create", "--check",
    ]
    for node in affected_nodes:
        command.extend(["--node", node])
    if affected_nodes:
        try:
            result = subprocess.run(
                command,
                cwd=REPO, capture_output=True, text=True, timeout=120)
            if result.returncode != 0:
                return {"status": "error", "error": result.stderr[:300]}
            check = json.loads(result.stdout)
        except subprocess.TimeoutExpired:
            return {
                "status": "deferred",
                "reason": "timeout",
                "retryable": True,
                "timeout_seconds": 120,
                "affected_node_count": len(affected_nodes),
                "next_action": "retry_hub_maintenance",
            }
        except Exception as exc:
            return {"status": "error", "error": str(exc)}
    else:
        check = {"status": "no_action", "affected_node_count": 0}
    eligible = check.get("eligible", [])
    split_candidates = check.get("split_candidates", [])
    redistribution_candidates = check.get("redistribution_candidates", [])
    if (check.get("status") != "agent_required" and not route_reviews) or not (
            eligible or split_candidates or redistribution_candidates or route_reviews):
        return {
            "status": "no_action",
            "affected_node_count": check.get("affected_node_count", len(affected_nodes)),
            "backlog_count": check.get("backlog_count", 0),
            "split_backlog_count": check.get("split_backlog_count", 0),
        }
    summary = {
        "status": "agent_required",
        "affected_node_count": check.get("affected_node_count", len(affected_nodes)),
        "eligible_count": len(eligible),
        "split_count": len(split_candidates),
        "redistribution_count": len(redistribution_candidates),
        "route_review_count": len(route_reviews),
        "backlog_count": check.get("backlog_count", 0),
        "split_backlog_count": check.get("split_backlog_count", 0),
        "next_action": "agent_review_hub_routes_and_maintenance",
    }
    if route_reviews:
        route_dir = REPO / "temp" / "hub-route-review"
        route_dir.mkdir(parents=True, exist_ok=True)
        route_file = route_dir / f"{session_id}.json"
        _write_json_atomic(route_file, route_reviews)
        summary["route_review_file"] = str(route_file.relative_to(REPO))
    if eligible:
        hub_dir = REPO / "temp" / "hub-auto-create"
        hub_dir.mkdir(parents=True, exist_ok=True)
        candidates_file = hub_dir / f"{session_id}.json"
        candidates_file.write_text(
            json.dumps(eligible, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        summary["candidates_file"] = str(candidates_file.relative_to(REPO))
    if split_candidates:
        split_dir = REPO / "temp" / "hub-auto-split"
        split_dir.mkdir(parents=True, exist_ok=True)
        split_file = split_dir / f"{session_id}.json"
        split_file.write_text(
            json.dumps(split_candidates, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        summary["split_candidates_file"] = str(split_file.relative_to(REPO))
    if redistribution_candidates:
        redistribute_dir = REPO / "temp" / "hub-auto-redistribute"
        redistribute_dir.mkdir(parents=True, exist_ok=True)
        redistribute_file = redistribute_dir / f"{session_id}.json"
        redistribute_file.write_text(
            json.dumps(redistribution_candidates, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        summary["redistribution_candidates_file"] = str(
            redistribute_file.relative_to(REPO))
    return summary


def compact_maintenance(envelope: dict) -> dict:
    """Return the bounded maintenance handoff retained by inbox and DSH."""
    compact = {
        "status": envelope.get("status", "error"),
        "receipt_path": envelope.get("receipt_path", ""),
        "actions": envelope.get("actions", [])[:10],
        "errors": [str(error)[:300] for error in envelope.get("errors", [])[:10]],
    }
    for key in ("publication", "retryable", "next_action", "report_path", "reason", "pending_count"):
        if key in envelope:
            compact[key] = envelope[key]
    components = {}
    allowed = {
        "status", "alias_resolved", "prop_resolved", "remaining", "remaining_tokens",
        "remaining_occurrences", "warning_count", "reused_ambiguous",
        "review_file", "candidate_count", "built_count", "eligible_count", "split_count",
        "redistribution_count", "route_review_count", "candidates_file", "split_candidates_file",
        "redistribution_candidates_file", "next_action", "reason", "retryable",
        "route_review_file", "timeout_seconds", "affected_node_count",
        "pending_total", "backlog_count", "split_backlog_count",
    }
    for name, summary in envelope.get("components", {}).items():
        if not isinstance(summary, dict):
            continue
        components[name] = {
            key: value for key, value in summary.items()
            if key in allowed and value is not None
        }
        if name == "hubs":
            # These legacy backlog names count observations below the action
            # thresholds. Keep their meaning visible in the bounded handoff.
            if any(key in components[name] for key in ("backlog_count", "split_backlog_count")):
                components[name]["backlog_kind"] = "observation_only"
            if summary.get("status") == "no_action":
                for key in ("eligible_count", "split_count", "redistribution_count", "route_review_count"):
                    components[name].setdefault(key, 0)
        auto_built = summary.get("auto_built")
        if name == "people" and isinstance(auto_built, dict):
            components[name]["auto_built"] = {
                key: auto_built[key]
                for key in ("created", "skipped_existing", "skipped_conflict", "remaining")
                if auto_built.get(key) is not None
            }
    compact["components"] = components
    return compact


def _validate_people_artifacts(auto_built: dict) -> dict:
    artifacts = set()
    for detail in auto_built.get("details", []) if isinstance(auto_built, dict) else []:
        page_path = str(detail.get("page_path") or "").strip()
        if page_path:
            artifacts.add(page_path + ".md")
        for page in detail.get("updated_link_pages", []) or []:
            artifacts.add(str(page).removesuffix(".md") + ".md")
    if not artifacts:
        return {"status": "no_action", "files": []}
    command = [
        sys.executable, str(REPO / ".scripts" / "ingest_check.py"), "--graph",
        *sorted(artifacts),
    ]
    completed = subprocess.run(command, cwd=REPO, text=True, capture_output=True)
    return {
        "status": "completed" if completed.returncode == 0 else "error",
        "files": sorted(artifacts),
        "returncode": completed.returncode,
        "output": (completed.stdout or completed.stderr)[-4000:],
    }


def run_post_ingest_maintenance(results: list[dict], session_id: str) -> dict:
    """Run and persist the unified post-ingest maintenance transaction."""
    safe_session = _safe_session_id(session_id)
    receipt_path = REPO / "temp" / "inbox-maintenance" / f"{safe_session}.json"
    if not any(item.get("ok") and item.get("status") == "completed" for item in results):
        skipped = {"status": "skipped", "reason": "no_successful_files"}
        envelope = {
            "status": "skipped", "session_id": session_id, "actions": [], "errors": [],
            "receipt_path": str(receipt_path.relative_to(REPO)),
            "components": {
                "abbreviations": skipped, "people": skipped.copy(), "hubs": skipped.copy(),
            },
        }
        try:
            _write_json_atomic(receipt_path, envelope)
        except Exception as exc:
            envelope["status"] = "error"
            envelope["errors"].append(f"maintenance receipt write failed: {exc}")
        return envelope

    pending = [item for item in results if item.get("status") not in {
        "completed", "duplicate_found", "failed", "skipped",
    }]
    if pending:
        envelope = {
            "status": "deferred", "reason": "pending_batch_items",
            "pending_count": len(pending), "session_id": session_id,
            "receipt_path": str(receipt_path.relative_to(REPO)),
            "actions": [], "errors": [], "components": {},
        }
        _write_json_atomic(receipt_path, envelope)
        return envelope

    invalid_results = []
    for index, item in enumerate(results):
        if not (item.get("ok") and item.get("status") == "completed"):
            continue
        graph_report = item.get("graph_report")
        hub_dynamics = graph_report.get("hub_dynamics") if isinstance(graph_report, dict) else None
        if not isinstance(graph_report, dict) or not isinstance(hub_dynamics, dict) \
                or not isinstance(hub_dynamics.get("affected_nodes"), list) \
                or hub_dynamics.get("status") == "error":
            invalid_results.append({
                "index": index,
                "file": item.get("file", ""),
                "transaction_id": item.get("transaction_id", ""),
                "missing": "graph_report.hub_dynamics.affected_nodes",
            })
    if invalid_results:
        skipped = {"status": "skipped", "reason": "invalid_result_envelope"}
        envelope = {
            "status": "validation_error",
            "session_id": session_id,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "actions": [],
            "errors": [
                "completed maintenance trigger is missing the full graph_report envelope"
            ],
            "invalid_results": invalid_results,
            "receipt_path": str(receipt_path.relative_to(REPO)),
            "components": {
                "abbreviations": skipped,
                "people": skipped.copy(),
                "hubs": skipped.copy(),
            },
        }
        try:
            _write_json_atomic(receipt_path, envelope)
        except Exception as exc:
            envelope["status"] = "error"
            envelope["errors"].append(f"maintenance receipt write failed: {exc}")
        return envelope

    try:
        abbr_summary = _auto_resolve_abbreviations(session_id)
    except Exception as exc:
        abbr_summary = {"status": "error", "errors": [f"{type(exc).__name__}: {exc}"]}
    abbr_summary["scope"] = "global_backlog_after_ingest"
    try:
        people_summary = ic.detect_people_page_candidates(REPO)
        try:
            from build_people_pages import build_pending_people
            people_summary["auto_built"] = build_pending_people()
            people_summary["validation"] = _validate_people_artifacts(
                people_summary["auto_built"]
            )
            if people_summary["validation"]["status"] == "error":
                people_summary["status"] = "error"
                people_summary["errors"] = [
                    "post-maintenance people artifacts failed ingest_check --graph"
                ]
            else:
                people_summary.setdefault("status", "completed")
        except Exception as exc:
            people_summary["auto_built"] = {"error": str(exc)}
    except Exception as exc:
        people_summary = {"status": "error", "errors": [f"{type(exc).__name__}: {exc}"]}
    try:
        hub_summary = _auto_create_hubs(session_id, results)
    except Exception as exc:
        hub_summary = {"status": "error", "errors": [f"{type(exc).__name__}: {exc}"]}

    errors = []
    actions = []
    for name, summary in (
        ("abbreviations", abbr_summary), ("people", people_summary), ("hubs", hub_summary),
    ):
        if not isinstance(summary, dict):
            errors.append(f"{name}: invalid maintenance result")
            continue
        if summary.get("status") == "error" or summary.get("error"):
            component_errors = summary.get("errors") or [summary.get("error")]
            errors.extend(f"{name}: {error}" for error in component_errors if error)
        if summary.get("status") == "agent_required":
            action = {"component": name, "next_action": summary.get("next_action", "agent_review")}
            for key in (
                "review_file", "candidates_file", "split_candidates_file",
                "redistribution_candidates_file",
                "route_review_file",
                "decision_file", "next_command",
            ):
                if summary.get(key):
                    action[key] = summary[key]
            actions.append(action)

    auto_built = people_summary.get("auto_built", {}) if isinstance(people_summary, dict) else {}
    if isinstance(auto_built, dict) and auto_built.get("error"):
        errors.append(f"people: {auto_built['error']}")
    deferred = any(
        isinstance(summary, dict) and summary.get("status") == "deferred"
        for summary in (abbr_summary, people_summary, hub_summary)
    )
    envelope = {
        "status": (
            "error" if errors else "agent_required" if actions else
            "deferred" if deferred else "completed"
        ),
        "session_id": session_id,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "trigger_files": [ic.maintenance_trigger(item) for item in results],
        "actions": actions,
        "errors": errors,
        "receipt_path": str(receipt_path.relative_to(REPO)),
        "components": {
            "abbreviations": abbr_summary,
            "people": people_summary,
            "hubs": hub_summary,
        },
    }
    try:
        _write_json_atomic(receipt_path, envelope)
    except Exception as exc:
        envelope["status"] = "error"
        envelope["errors"].append(f"maintenance receipt write failed: {exc}")
    return envelope


def _reconcile_quality_after_maintenance(record: dict, maintenance: dict) -> None:
    """Keep warning history while deriving current quality from maintenance state."""
    current = [
        dict(warning) for warning in record.get("quality_warnings", [])
        if isinstance(warning, dict)
    ]
    history = [
        dict(warning) for warning in record.get("quality_warning_history", [])
        if isinstance(warning, dict)
    ]
    seen = {json.dumps(item, ensure_ascii=False, sort_keys=True) for item in history}
    for warning in current:
        key = json.dumps(warning, ensure_ascii=False, sort_keys=True)
        if key not in seen:
            history.append(warning)
            seen.add(key)
    abbreviations = (maintenance.get("components") or {}).get("abbreviations") or {}
    if (abbreviations.get("status") == "completed"
            and int(abbreviations.get("remaining_occurrences") or 0) == 0):
        current = [
            warning for warning in current
            if warning.get("issue") != "semantic_bare_abbreviation"
        ]
        record["semantic_warnings"] = [
            warning for warning in record.get("semantic_warnings", [])
            if not (isinstance(warning, dict) and warning.get("issue") == "bare_abbreviation")
        ]
    record["quality_warning_history"] = history
    record["quality_warnings"] = current
    record["quality_status"] = "degraded" if current else "complete"


def publish_maintenance_report(report_path: Path, report: dict, *,
                               state_overrides: dict | None = None,
                               repo: Path | None = None) -> bool:
    """Publish a shared maintenance report and bind its completed transactions."""
    import inbox_state
    repo = (repo or REPO).resolve()
    report_path = report_path.resolve()
    report_path.relative_to((repo / "cross-domain/ingest-reports").resolve())
    maintenance = report.get("maintenance") or {}
    updates = []
    report_rel = str(report_path.relative_to(repo))
    checkpoint_written = False
    receipt_path = None
    try:
        if maintenance.get("receipt_path"):
            receipt_path = (repo / maintenance["receipt_path"]).resolve()
            receipt_path.relative_to((repo / "temp/inbox-maintenance").resolve())
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            if not isinstance(receipt, dict):
                raise ValueError("maintenance receipt must be an object")
            maintenance = {
                **receipt,
                "receipt_path": str(receipt_path.relative_to(repo)),
                "report_path": report_rel,
            }
            linked = compact_maintenance({**maintenance, "publication": {"status": "completed"}})
            linked["report_path"] = report_rel
            for item in report.get("files", []):
                transaction_id = item.get("transaction_id")
                if item.get("status") != "completed" or not transaction_id:
                    continue
                state = (state_overrides or {}).get(transaction_id)
                if state is None:
                    state = inbox_state.load(transaction_id)
                if state is None or state.get("status") != "completed":
                    raise ValueError(f"completed maintenance transaction missing: {transaction_id}")
                state_page = str(state.get("wiki_path") or "").removesuffix(".md")
                item_page = str(item.get("wiki_path") or "").removesuffix(".md")
                if not state_page or state_page != item_page:
                    raise ValueError(f"maintenance transaction page mismatch: {transaction_id}")
                if "quality_warnings" in state:
                    item["quality_warnings"] = list(state["quality_warnings"])
                    item["quality_warning_history"] = list(state.get("quality_warning_history", []))
                _reconcile_quality_after_maintenance(item, maintenance)
                _reconcile_quality_after_maintenance(state, maintenance)
                state["maintenance"] = linked
                updates.append((transaction_id, state))
        report["degraded"] = _report_counts(report.get("files", []))["degraded"]
        report["maintenance"] = {
            **maintenance, "status": "deferred", "retryable": True,
            "next_action": "reconcile_maintenance_report", "report_path": report_rel,
            "publication": {"status": "pending"},
        }
        _write_json_atomic(report_path, report)
        checkpoint_written = True
        if receipt_path is not None:
            _write_json_atomic(receipt_path, {
                **maintenance, "publication": {"status": "pending"},
            })
        for transaction_id, state in updates:
            inbox_state.save(transaction_id, state)
        report["maintenance"] = {**maintenance, "publication": {"status": "completed"}}
        _write_json_atomic(report_path, report)
        if receipt_path is not None:
            _write_json_atomic(receipt_path, report["maintenance"])
        return True
    except (OSError, ValueError) as exc:
        report["maintenance"] = {
            **maintenance, "status": "error", "retryable": isinstance(exc, OSError),
            "errors": [*maintenance.get("errors", []), f"maintenance publication failed: {exc}"],
            "report_path": report_rel,
            "next_action": "reconcile_maintenance_report" if checkpoint_written else "repair_report_publication",
            "publication": {"status": "error", "report_persisted": checkpoint_written},
        }
        if checkpoint_written:
            try:
                _write_json_atomic(report_path, report)
            except OSError as persist_error:
                report["maintenance"]["errors"].append(f"publication error checkpoint: {persist_error}")
        return False


def _reconcile_split_handoffs(maintenance: dict) -> bool:
    import hub_semantics
    return _reconcile_hub_candidate_handoffs(
        maintenance, "split", hub_semantics.completed_split_resolution,
    )


def _reconcile_hub_candidate_handoffs(maintenance: dict, kind: str, resolve) -> bool:
    import hub_semantics
    hubs = (maintenance.get("components") or {}).get("hubs") or {}
    count_key = f"{kind}_count"
    if not hubs.get(count_key):
        return False
    split_path = hub_semantics._managed_artifact(
        str(hubs.get(f"{kind}_candidates_file") or ""),
        "temp/hub-auto-split" if kind == "split" else "temp/hub-auto-redistribute",
    )
    if split_path is None or not split_path.is_file():
        return False
    candidates = json.loads(split_path.read_text(encoding="utf-8"))
    if not isinstance(candidates, list) or not candidates or not all(
        isinstance(item, dict) for item in candidates
    ):
        return False
    graph_path = REPO / "cross-domain/graph.db"
    if not graph_path.is_file():
        return False
    changed = False
    remaining = 0
    conn = hub_semantics.gl.connect(graph_path, read_only=True)
    try:
        for candidate in candidates:
            resolution = resolve(conn, candidate)
            if resolution is None:
                remaining += 1
            else:
                if candidate.get("resolution") != resolution:
                    candidate["resolution"] = resolution
                    changed = True
    finally:
        conn.close()
    if changed:
        _write_json_atomic(split_path, candidates)
    if remaining != hubs.get(count_key):
        hubs[count_key] = remaining
        changed = True
    if changed:
        hub_semantics._finish_hub_route_action(maintenance, int(hubs.get("route_review_count") or 0))
    return changed


def recheck_inbox_remaining(repo: Path, report: dict) -> None:
    """Preserve the first whole-inbox observation even across repeated resumes."""
    if not isinstance(report.get("inbox_remaining"), dict):
        return
    report.setdefault("initial_inbox_remaining", report["inbox_remaining"])
    report["inbox_remaining"] = inbox_source_policy.remaining_summary(repo, report["files"])
    report["inbox_remaining_checked_at"] = datetime.now().astimezone().isoformat()


def reconcile_maintenance_report(report_path: Path, *, check_remaining: bool = False) -> dict:
    """Repair one historical report using only recorded transaction decisions."""
    import inbox_state
    import hub_semantics
    report_path = report_path.resolve()
    report_path.relative_to((REPO / "cross-domain/ingest-reports").resolve())
    report = json.loads(report_path.read_text(encoding="utf-8"))
    receipt_rel = (report.get("maintenance") or {}).get("receipt_path")
    if receipt_rel:
        receipt_path = (REPO / receipt_rel).resolve()
        receipt_path.relative_to((REPO / "temp/inbox-maintenance").resolve())
        report["maintenance"] = json.loads(receipt_path.read_text(encoding="utf-8"))
    if check_remaining:
        if not isinstance(report.get("inbox_remaining"), dict):
            raise ValueError("expected a whole-inbox report with an original scan")
        recheck_inbox_remaining(REPO, report)
    if not publish_maintenance_report(report_path, report):
        return _compact_summary(report, report_path)
    for item in report.get("files", []):
        if item.get("status") != "completed" or not item.get("transaction_id"):
            continue
        state = inbox_state.load(item["transaction_id"])
        if state is None:
            continue
        for correction in state.get("route_corrections", []):
            if correction.get("kind") == "agent_confirmed_hub_route":
                closed_report = hub_semantics._close_route_review_handoff(state, correction)
                if closed_report and (closed_report.get("maintenance") or {}).get("publication", {}).get("status") == "error":
                    return _compact_summary(closed_report, report_path)
        inbox_state.save(item["transaction_id"], state)
    repaired = json.loads(report_path.read_text(encoding="utf-8"))
    try:
        maintenance = repaired.get("maintenance") or {}
        split_changed = _reconcile_split_handoffs(maintenance)
        redistribution_changed = _reconcile_hub_candidate_handoffs(
            maintenance, "redistribution", hub_semantics.completed_redistribution_resolution,
        )
        if split_changed or redistribution_changed:
            receipt_path = hub_semantics._managed_artifact(
                str(repaired["maintenance"].get("receipt_path") or ""), "temp/inbox-maintenance",
            )
            if receipt_path is not None and receipt_path.is_file():
                _write_json_atomic(receipt_path, repaired["maintenance"])
    except (OSError, ValueError) as exc:
        maintenance = repaired.get("maintenance") or {}
        repaired["maintenance"] = {
            **maintenance, "status": "error", "retryable": isinstance(exc, OSError),
            "errors": [*maintenance.get("errors", []), f"Hub handoff reconciliation failed: {exc}"],
            "next_action": "reconcile_maintenance_report",
            "publication": {"status": "error", "report_persisted": True},
        }
        try:
            _write_json_atomic(report_path, repaired)
        except OSError:
            repaired["maintenance"]["publication"]["report_persisted"] = False
        return _compact_summary(repaired, report_path)
    publish_maintenance_report(report_path, repaired)
    return _compact_summary(repaired, report_path)


def _compact_summary(report: dict, report_path: Path) -> dict:
    """构造给 Agent 的稳定小结果；完整逐文件诊断只保留在 report。"""
    item_statuses = {item.get("status") for item in report["files"]}
    if "failed" in item_statuses or "error" in item_statuses:
        status = "failed"
    elif "validation_error" in item_statuses:
        status = "validation_error"
    elif "bibliographic_review_required" in item_statuses:
        status = "bibliographic_review_required"
    elif "classification_required" in item_statuses:
        status = "classification_required"
    elif "prepared" in item_statuses:
        status = "prepared"
    elif "agent_required" in item_statuses:
        status = "agent_required"
    elif "partial" in item_statuses or report["skipped"]:
        status = "partial"
    elif item_statuses == {"duplicate_found"}:
        status = "duplicate_found"
    else:
        status = "completed"
    files = []
    for item in report["files"]:
        compact = {"file": item.get("file"), "status": item.get("status", "unknown")}
        for key in (
            "quality_status", "reason", "transaction_id", "retryable", "subproject", "resume_command",
            "next_action", "resume_from", "failure_signature", "failure_domain", "bibliographic_worker",
            "relationship_worker", "semantic_repair_worker", "failure_disposition",
            "fact_entries", "write_to", "manifest_path", "apply_command", "cleanup",
            "agent_task", "workflow_status", "internal_status", "raw_dir", "wiki_path",
            "receipt_path", "bibliography_update", "artifacts", "next_actions",
        ):
            if item.get(key) is not None:
                compact[key] = item[key]
        warnings = item.get("quality_warnings") or []
        compact["quality_warning_count"] = len(warnings)
        if warnings:
            compact["quality_warnings"] = [
                {key: str(warning[key])[:240] for key in ("issue", "detail", "mention", "reason") if key in warning}
                if isinstance(warning, dict) else {"detail": str(warning)[:240]}
                for warning in warnings[:5]
            ]
        history = item.get("quality_warning_history") or []
        compact["quality_warning_history_count"] = len(history)
        files.append(inbox_state.output_payload(item, compact))
    batch = inbox_state.batch_output_payload(
        items=files,
        status=status,
        phase="commit" if status in {"completed", "duplicate_found", "failed"} else "prepare",
    )
    compact = {
        **batch,
        "status": status,
        "file_status": status,
        "backend": report.get("backend"),
        "intake": report.get("intake"),
        "total": report["total"],
        "completed": report["completed"],
        "duplicates": report.get("duplicates", 0),
        "awaiting_agent": report.get("awaiting_agent", 0),
        "pending": report.get("pending", 0),
        "degraded": _report_counts(report["files"])["degraded"],
        "failed": report["failed"],
        "skipped": report["skipped"],
        "report_path": str(report_path.relative_to(REPO)),
        "files": files,
    }
    compact["artifact_refs"] = {"report": compact["report_path"]}
    for key in ("removed_directories", "removed_metadata", "inbox_remaining",
                "initial_inbox_remaining", "inbox_remaining_checked_at"):
        if report.get(key):
            compact[key] = report[key]
    if report.get("maintenance"):
        compact["maintenance"] = compact_maintenance(report["maintenance"])
    return compact


def run_source_profile(args):
    """Explicit shared source transaction, before either legacy semantic backend."""
    import source_ingest as si
    if args.subproject != "academic":
        raise ValueError("source-first currently supports academic only")
    unsupported = (args.stdin, args.import_name, args.download, args.classification_file,
                   args.ocr_result, args.allow_remote_ocr, args.allow_remote_ppt,
                   args.document_type, getattr(args, "as_document", False), args.reconcile_maintenance_report)
    if any(unsupported) or sum(bool(x) for x in (args.file, args.import_file, args.resume)) != 1:
        raise ValueError("source-first requires exactly one --file/--import-file/--resume; legacy semantic options are unsupported")
    if args.resume and args.keep_source:
        raise ValueError("--keep-source applies to file reception, not resume")
    knowledge = getattr(args, "knowledge", "skip")
    focus = getattr(args, "focus", "")
    strategy = getattr(args, "strategy", "survey")
    if focus and knowledge not in {"agent", "api"}:
        raise ValueError("--focus requires --knowledge agent|api")
    if strategy != "survey" and knowledge not in {"agent", "api"}:
        raise ValueError("--strategy selective requires --knowledge agent|api")
    if not args.run:
        return {"profile": "source-first", "status": "dry_run", "input": args.file or args.import_file or args.resume,
                "writes": False, "next": "repeat with --run"}
    options = {"repo": REPO, "reuse_parse": args.reuse_parse, "refresh_parse": args.refresh_parse,
               "allow_paddleocr": args.allow_paddleocr,
               "knowledge_required": False if knowledge == "none" else (True if knowledge in {"agent", "api"} else None)}
    if args.resume:
        result = si.resume(args.resume, **options)
        items = [result]
    else:
        result = si.ingest_many([args.file or args.import_file], **options)
        items = result["files"]
    if knowledge in {"agent", "api"}:
        for item in items:
            if item.get("source_status") != "source_ready":
                continue
            try:
                if knowledge == "agent":
                    from knowledge_compile import prepare
                    compiled = prepare(item["source_id"], repo=REPO, focus=focus, strategy=strategy)
                else:
                    from knowledge_compile_api import run
                    compiled = run(item["source_id"], repo=REPO, focus=focus, strategy=strategy)
                item["knowledge"] = compiled
                item["knowledge_status"] = compiled["status"]
                item["knowledge_run"] = compiled["job_id"]
                item["semantic_llm_calls"] = compiled.get("new_model_calls", 0)
                if compiled["status"] == "failed":
                    item["knowledge_error"] = compiled.get("error") or "knowledge compilation failed"
                elif any(op.get("status") == "failed" for op in compiled.get("results", {}).values()):
                    item["knowledge_error"] = "部分知识操作失败；已保存结果及具体错误见 knowledge.results"
            except Exception as exc:
                item["knowledge"] = {"status": "failed", "error": str(exc)[:700]}
                item["knowledge_status"] = "failed"
                # The source receipt may refer to an older successful job. It
                # must not become the identity of this failed invocation.
                item["knowledge_run"] = None
                item["knowledge_error"] = str(exc)[:700] or type(exc).__name__
    if "files" in result and len(items) == 1:
        for key in ("knowledge_status", "knowledge_run", "knowledge_error"):
            if key in items[0]:
                result[key] = items[0][key]
    return result


def _output_view(payload: dict, view: str = "compat") -> dict:
    """Drop only an exact duplicate list at the CLI presentation boundary."""
    if (view == "agent" and payload.get("schema") == "ingest-result-v1"
            and isinstance(payload.get("items"), list)
            and payload.get("files") == payload["items"]):
        return {key: value for key, value in payload.items() if key != "files"}
    return payload


def main():
    ap = argparse.ArgumentParser(description="inbox 统一摄入入口：确定性分流 + 双后端语义复核")
    ap.add_argument("--output-view", choices=("compat", "agent"), default="compat",
                    help="agent 仅省略与 items 完全相同的 files 副本；持久报告保持完整")
    ap.add_argument("--stdin", action="store_true", help="从 stdin 原样保存 UTF-8 文档正文后摄入")
    ap.add_argument("--keep-source", action="store_true", help="复制对话附件摄入；原件永久保留，包括 inbox 内原件")
    ap.add_argument("--file", help="指定单个文件（不扫描 inbox 全部）")
    ap.add_argument("--import-file", help="受管暂存一个 inbox/ 外附件后摄入")
    ap.add_argument("--import-name", default="", help="外部附件进入 inbox 时使用的安全文件名")
    ap.add_argument("--resume", help="经统一入口恢复既有摄入事务")
    ap.add_argument("--run", action="store_true", help="实际执行分发（默认 dry run）")
    ap.add_argument("--profile", choices=("legacy", "source-first"), default="legacy")
    ap.add_argument("--knowledge", choices=("skip", "none", "agent", "api"), default="skip",
                    help="source-first: skip 暂缓；none 纯事务仅存来源；agent/api 整理可复用知识")
    ap.add_argument("--focus", default="", help="source-first agent/api: 本次知识整理用途，原样传给知识任务")
    ap.add_argument("--strategy", choices=("survey", "selective"), default="survey")
    ap.add_argument("--reuse-parse", type=Path, help="source-first: 同原件 PDF+Markdown 解析目录")
    ap.add_argument("--refresh-parse", action="store_true")
    ap.add_argument("--allow-paddleocr", action="store_true")
    ap.add_argument("--subproject",
                    choices=["academic", "admin", "teaching", "business"],
                    help="显式指定会议和文档的存储域，缺省逐项判断")
    ap.add_argument("--subproject-for", nargs=2, action="append", default=[],
                    metavar=("inbox/PATH", "DOMAIN"), help="整箱指定单项域，可重复使用")
    ap.add_argument("--as-document", action="append", nargs="?", const="", default=[],
                    metavar="inbox/PDF", help="单文件按非学术域文档接收。批次中可重复指定要覆盖的 PDF 路径")
    ap.add_argument("--document-type",
                    choices=["editorial", "academic-reference", "conference-summary"],
                    help="单个 academic 非论文文档的显式子类型；须与 --file 同用")
    ap.add_argument("--download", nargs="+", metavar="URL",
                    help="下载 PDF URL 到 inbox/ 再处理")
    ap.add_argument("--classification-file", default="",
                    help="Agent backend 的 temp/ 分类裁决 JSON")
    ap.add_argument("--ocr-result", help="单图片已有 OCR JSON 回执，校验后复用")
    ap.add_argument("--allow-remote-ppt", action="store_true", help="显式授权单个PPTX的API内容识读")
    ap.add_argument("--allow-remote-ocr", action="store_true", help="显式授权单图片上传 OCR API")
    ap.add_argument("--reconcile-maintenance-report", type=Path,
                    help="修复指定历史摄入报告的维护关联并重放已有裁决（不重摄入）")
    ap.add_argument("--check-remaining", action="store_true",
                    help="对账时只读复查整箱剩余项，保留初次扫描")
    args = ap.parse_args()
    if args.check_remaining and not args.reconcile_maintenance_report:
        ap.error("--check-remaining requires --reconcile-maintenance-report")
    per_file = {}
    if args.subproject_for and (args.profile != "legacy" or args.resume or args.download or args.file
                                or args.stdin or args.import_file or args.reconcile_maintenance_report):
        ap.error("--subproject-for 仅用于普通整箱扫描")
    for path, domain in args.subproject_for:
        if domain not in inbox_plan.SUBPROJECTS or path in per_file:
            ap.error("--subproject-for 需要唯一的 inbox 路径和有效公共域")
        per_file[path] = domain
    if args.profile == "source-first":
        args.subproject = args.subproject or "academic"
        try:
            result = run_source_profile(args)
        except Exception as exc:
            result = {"profile": "source-first", "status": "failed", "error": str(exc)[:700]}
        print(json.dumps(_output_view(result, args.output_view), ensure_ascii=False))
        if (result.get("status") not in {"source_ready", "dry_run"}
                or result.get("error") or result.get("knowledge_error")):
            raise SystemExit(1)
        return
    if args.reuse_parse or args.refresh_parse or args.allow_paddleocr or args.knowledge != "skip" or args.focus or args.strategy != "survey":
        ap.error("source parser options require --profile source-first")
    backend = agent_task.ingest_backend()
    if args.resume:
        if not args.run:
            ap.error("--resume 必须与 --run 同用")
        if (args.file or args.import_file or args.import_name or args.download or args.stdin or args.keep_source
                or args.classification_file or args.document_type or args.as_document
                or args.reconcile_maintenance_report):
            ap.error("--resume 不得与新摄入、分类或维护参数组合")
        print(f"ingest backend={backend}", file=sys.stderr, flush=True)
        try:
            result = resume_transaction(
                args.resume, backend,
                ocr_result=args.ocr_result or "",
                allow_remote_ocr=args.allow_remote_ocr,
                allow_remote_ppt=args.allow_remote_ppt,
            )
        except (OSError, ValueError) as exc:
            result = {"status": "validation_error", "errors": [str(exc)],
                      "transaction_id": args.resume, "entrypoint": "inbox",
                      "backend": backend}
        state = inbox_state.load(args.resume) or {
            "status": result.get("status", "validation_error"),
            "transaction_id": args.resume,
        }
        result = inbox_state.output_payload(state, result)
        print(json.dumps(_output_view(result, args.output_view), ensure_ascii=False, separators=(",", ":")))
        if result.get("status") in {"failed", "validation_error", "backend_mismatch"}:
            raise SystemExit(1)
        return
    if sum(bool(value) for value in (args.file, args.import_file, args.stdin, args.download)) > 1:
        ap.error("--file、--import-file、--stdin、--download 只能使用一个")
    if args.keep_source and not (args.file or args.import_file):
        ap.error("--keep-source 必须与 --file 或 --import-file 同用")
    if (args.stdin or args.keep_source) and not args.run:
        ap.error("对话暂存必须与 --run 同用")
    if args.import_name and not (args.import_file or args.stdin or (args.file and args.keep_source)):
        ap.error("--import-name 只能用于附件复制或粘贴正文")
    if args.import_file and not args.run:
        ap.error("--import-file 必须与 --run 同用")
    ocr_options = {}
    if args.allow_remote_ppt:
        selected_file = args.file or args.import_file or ""
        if not selected_file or Path(selected_file).suffix.lower() != ".pptx":
            ap.error("PPT 授权只用于 --file/--import-file 指定的单个 PPTX")
        ocr_options["allow_remote_ppt"] = True
    if args.ocr_result or args.allow_remote_ocr:
        selected_file = args.file or args.import_file or ""
        if not selected_file or Path(selected_file).suffix.lower() not in inbox_plan.IMAGE_SUFFIXES:
            ap.error("OCR 参数只用于 --file/--import-file 指定的单张图片")
        if args.ocr_result:
            ocr_options["ocr_result"] = args.ocr_result
        if args.allow_remote_ocr:
            ocr_options["allow_remote_ocr"] = True
    if args.reconcile_maintenance_report:
        if (args.run or args.file or args.import_file or args.download or args.stdin or args.keep_source
                or args.classification_file or args.document_type or args.as_document):
            ap.error("--reconcile-maintenance-report 不得与摄入操作组合")
        try:
            result = reconcile_maintenance_report(REPO / args.reconcile_maintenance_report,
                                                  check_remaining=args.check_remaining)
        except (OSError, ValueError) as exc:
            print(json.dumps({"status": "validation_error", "errors": [str(exc)]}, ensure_ascii=False))
            raise SystemExit(1)
        print(json.dumps(_output_view(result, args.output_view), ensure_ascii=False))
        return
    single_document = args.as_document == [""]
    batch_documents = set(args.as_document) if not single_document else set()
    if batch_documents and ("" in batch_documents or args.file or args.import_file or args.stdin or args.download
                            or any(per_file.get(path, args.subproject) in (None, "academic")
                                   for path in batch_documents)):
        ap.error("带路径的 --as-document 仅用于非学术域的整批扫描")
    if single_document:
        selected_pdf = args.file or args.import_file or ""
        if (args.subproject in (None, "academic") or not selected_pdf or Path(selected_pdf).suffix.lower() != ".pdf"
                or args.download or args.stdin or (args.import_name and Path(args.import_name).suffix.lower() != ".pdf")):
            ap.error("--as-document 仅用于 --file/--import-file 指定的单个非学术域 PDF")
    if args.document_type and (args.subproject not in (None, "academic") or not (args.file or args.import_file or args.stdin)):
        ap.error("--document-type 仅用于单文件 academic 文档")
    if args.run:
        print(f"ingest backend={backend}", file=sys.stderr, flush=True)
    supplied_classifications = {}
    if args.classification_file:
        classification_path = (REPO / args.classification_file).resolve()
        try:
            classification_path.relative_to((REPO / "temp" / "inbox-classification").resolve())
            supplied_classifications = _load_agent_classifications(classification_path)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(json.dumps({
                "status": "validation_error",
                "errors": [f"Agent 分类裁决无效: {exc}"],
            }, ensure_ascii=False, indent=2))
            raise SystemExit(1)

    # 下载模式
    intake_receipt = None
    scanned_directories = None
    if args.download:
        files = download_pdfs(args.download, verbose=not args.run)
        if not files:
            print("无文件下载成功", file=sys.stderr)
            sys.exit(1)
    elif args.stdin or args.keep_source or args.import_file:
        try:
            if args.stdin:
                content = sys.stdin.buffer.read()
                staged, intake_receipt = stage_chat_input(content=content, import_name=args.import_name)
            elif args.keep_source:
                staged, intake_receipt = stage_chat_input(
                    source=args.import_file or str(REPO / args.file), import_name=args.import_name)
            else:
                staged, intake_receipt = stage_external_file(args.import_file, args.import_name)
        except (OSError, ValueError) as exc:
            print(json.dumps({"status": "validation_error", "errors": [str(exc)]},
                             ensure_ascii=False))
            raise SystemExit(1)
        files = [staged]
        args.file = str(staged.relative_to(REPO))  # Classification resumes only this staged input.
    elif args.file:
        try:
            files = [_resolve_inbox_file(args.file)]
        except ValueError as exc:
            print(json.dumps({"status": "validation_error", "errors": [str(exc)]},
                             ensure_ascii=False))
            raise SystemExit(1)
    else:
        scanned_directories = [] if args.run else None
        files = scan_inbox(directories=scanned_directories)

    if per_file:
        eligible = {f.relative_to(REPO).as_posix() for f in files if f != INBOX / "facts-pending.md"
                    and f.suffix.lower() in inbox_plan.DOCUMENT_SUFFIXES | inbox_plan.MEETING_SUFFIXES | inbox_plan.PAPER_SUFFIXES}
        if missing := per_file.keys() - eligible:
            ap.error("--subproject-for 路径须为本批可分发文件：" + ", ".join(sorted(missing)))
    if batch_documents:
        available = {f.relative_to(REPO).as_posix() for f in files if f.suffix.lower() == ".pdf"}
        missing = batch_documents - available
        if missing:
            ap.error("--as-document 路径须是本批发现的 PDF：" + ", ".join(sorted(missing)))
    if not files:
        if args.run:
            result = inbox_state.batch_output_payload(items=[], status="completed", phase="commit")
            if scanned_directories is not None:
                result.update(inbox_source_policy.cleanup_scanned_inbox(REPO, scanned_directories))
                result["inbox_remaining"] = inbox_source_policy.remaining_summary(REPO, [])
            print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        else:
            print("inbox/ 无待摄入文件")
        return

    # 分类；--run 的 stdout 留给最终紧凑摘要。
    if not args.run:
        print(f"{'文件':<40} {'类型':<10} {'分发':<20}")
        print("-" * 75)
    classified = []
    academic_document_types: dict[str, str | None] = {}
    classification_details: dict[str, dict] = {}
    classification_reviews: dict[str, dict] = {}
    classification_blocks: dict[str, str] = {}
    classification_pending: list[dict] = []
    used_classifications: set[str] = set()
    fingerprint_matches: dict[str, dict] = {}
    fingerprint_index_error = ""
    fingerprint_db = REPO / "cross-domain/source-fingerprints.db"
    try:
        sf.ensure_index(
            db_path=fingerprint_db,
            roots=tuple(
                REPO / domain / "raw"
                for domain in ("academic", "admin", "teaching", "business")
            ),
            repo=REPO,
        )
    except Exception as exc:
        fingerprint_index_error = str(exc)
    for f in files:
        rel = f.relative_to(REPO).as_posix()
        if f == INBOX / "facts-pending.md":
            decision = inbox_plan.classify(f, inbox=INBOX)
            classification_details[rel] = {
                "file_type": "user-assertions",
                **decision,
            }
            if not args.run:
                print(f"{rel.removeprefix('inbox/'):<40} {'user-assertions':<24} {'agent handoff':<20}")
            classified.append((f, "user-assertions", rel))
            continue
        if not fingerprint_index_error:
            try:
                match = sf.lookup_exact(f, db_path=fingerprint_db, repo=REPO)
            except Exception as exc:
                fingerprint_index_error = str(exc)
                match = None
            if match:
                fingerprint_matches[rel] = match
        if (f.suffix.lower() not in (inbox_plan.DOCUMENT_SUFFIXES | inbox_plan.MEETING_SUFFIXES |
                                     inbox_plan.PAPER_SUFFIXES) and rel not in fingerprint_matches):
            classified.append((f, "unsupported", rel))
            if not args.run:
                print(f"{rel.removeprefix('inbox/'):<40} {'unsupported':<24} 保留原件，当前格式缺少摄入器")
            continue
        decision = classify_file_details(f)
        ftype = decision["file_type"]
        if args.document_type or single_document or rel in batch_documents:
            decision = {
                **decision,
                "program_file_type": ftype,
                "file_type": "document",
                "needs_api_review": False,
                **({"explicit_document_type": args.document_type} if args.document_type else {"as_document": True}),
            }
            ftype = "document"
        classification_details[rel] = {
            key: value for key, value in decision.items() if key != "review_text"
        }
        if args.run and decision.get("needs_api_review") and rel not in fingerprint_matches:
            if backend == "api":
                review = review_low_confidence_classification(f, decision)
            elif rel in supplied_classifications:
                review = supplied_classifications[rel]
                try:
                    _validate_agent_classification(f, decision, review)
                except ValueError as exc:
                    review = {"status": "review_error", "error": str(exc)}
                used_classifications.add(rel)
            else:
                allowed = ["document", "paper"] if f.suffix.lower() == ".pdf" else ["document", "meeting"]
                classification_pending.append({
                    "file": rel,
                    "extension": f.suffix.lower(),
                    "allowed_types": allowed,
                    "program": {key: value for key, value in decision.items() if key != "review_text"},
                    "review_text": decision.get("review_text", ""),
                })
                review = None
            if review is None:
                classified.append((f, ftype, rel))
                continue
            classification_reviews[rel] = review
            resolved_type, reason = reconcile_classification(decision, review)
            if resolved_type is None:
                classification_blocks[rel] = reason
            else:
                ftype = resolved_type
        requested = per_file.get(rel, args.subproject)
        if ftype == "paper":
            if rel in per_file and requested != "academic":
                ap.error(f"{rel} 已分类为论文，非论文 PDF 请同时指定 --as-document {rel}")
            domain, document_type = "academic", None
            origin = "paper"
        else:
            domain, document_type = inbox_plan.document_route(
                f, decision, domain=requested, document_type=args.document_type)
            origin = ("file" if rel in per_file else "explicit" if requested or args.document_type
                      else "strong_signal" if domain else "unresolved")
        classification_details[rel].update(subproject=domain, subproject_source=origin)
        if ftype == "document" and domain == "academic":
            academic_document_types[rel] = document_type
            classification_details[rel]["document_type"] = document_type
            classification_details[rel]["document_type_source"] = (
                "explicit" if args.document_type else "strong_signal" if document_type else "unresolved"
            )
        script = {"paper": "ingest_paper.py", "meeting": "ingest_meeting.py",
                  "document": "ingest_document.py"}[ftype]
        if not args.run:
            display_type = (f"document:{document_type}" if document_type else
                            "classification_required" if not domain or (ftype == "document" and domain == "academic")
                            else ftype)
            if decision.get("needs_api_review"):
                display_type = f"{display_type}?({decision['score']}/{decision['threshold']})"
            if rel in fingerprint_matches:
                display_type = "duplicate:sha256"
            print(f"{rel.removeprefix('inbox/'):<40} {display_type:<24} {script:<20} {domain or '待定'}")
        classified.append((f, ftype, rel))

    unused_classifications = sorted(set(supplied_classifications) - used_classifications)
    if unused_classifications:
        print(json.dumps({
            "status": "validation_error",
            "errors": ["分类裁决包含非本次待裁决文件: " + ", ".join(unused_classifications)],
        }, ensure_ascii=False, indent=2))
        raise SystemExit(1)
    if args.run and classification_pending:
        task = _classification_task(classification_pending, args)
        result = inbox_state.output_payload({"status": "prepared"}, {
            "status": "prepared",
            "agent_task": task,
            "intake": intake_receipt,
            "total": len(files),
        })
        print(json.dumps(_output_view(result, args.output_view), ensure_ascii=False, indent=2))
        return

    if not args.run:
        print(f"\n共 {len(classified)} 个文件。加 --run 执行分发。")
        # 关联提示：帮助 agent 识别版本/补充关系，制定关联摄入计划
        hints = _relation_hints(classified)
        if hints:
            print("\n--- 关联提示（供 agent 制定摄入计划）---")
            for hint in hints:
                print(hint)
        if fingerprint_matches:
            print("\n--- 精确重复（不会进入提取/API）---")
            for rel, match in fingerprint_matches.items():
                print(f"{rel} -> {match['raw_path']}")
        return

    # 多文档计划：主文档优先，版本/补充靠后（改进 3）
    classified, plan_notes = _plan_ingest_order(classified)

    # API 使用 DSH adapter；当前 Agent 直接调用确定性脚本入口。
    loop = None
    agent_events = []
    if backend == "api":
        from dsh.agent_loop import IngestAgentLoop
        loop = IngestAgentLoop(mode="api")
        session_id = loop.session_log.session_id
    else:
        session_id = "agent-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")

    def audit(event: str, payload: dict) -> None:
        if loop is not None:
            loop.session_log.append(event, payload)
        else:
            agent_events.append({"event": event, "payload": payload})

    results = []
    tool_outputs = []
    for f, ftype, rel in classified:
        file_name = rel.removeprefix("inbox/")
        match = fingerprint_matches.get(rel)
        if not match:
            continue
        try:
            supplement = bibliography_update.recover_pending(REPO, match["raw_path"])
            if supplement and supplement["status"] != "completed":
                cleanup = {"status": "retained_bibliography", "reason": supplement.get("reason", "")}
            else:
                cleanup = cleanup_exact_duplicate(f, match)
            if cleanup["status"] == "retained_bibliography" and (supplement is None or supplement["status"] == "completed"):
                recovered = supplement
                supplement = bibliography_update.run(REPO, f, match["raw_path"])
                if recovered is not None:
                    supplement["recovered_transaction_id"] = recovered["transaction_id"]
                if supplement["status"] == "completed":
                    cleanup = cleanup_exact_duplicate(f, match)
            retained = cleanup["status"] == "retained_bibliography"
            entry = {
                "file": file_name,
                "type": ftype,
                "ok": not retained,
                "status": "bibliographic_review_required" if retained else "duplicate_found",
                "reason": ("PDF 已入库，但伴随书目尚未完成受管归档；已保留 PDF 和书目，需走已有论文增补流程"
                           if retained else "binary_sha256 exact match; source moved to recoverable Trash"),
                "raw_path": match["raw_path"],
                "binary_sha256": match["binary_sha256"],
                "cleanup": cleanup,
            }
            if supplement is not None:
                entry["bibliography_update"] = supplement
                if supplement["status"] == "completed":
                    entry["reason"] = "书目受管增补完成；已复核归档原件并处理重复 PDF"
            if retained:
                entry.update(retryable=False, next_action="resolve_bibliography_update_diagnostics")
                if supplement:
                    entry["reason"] = supplement.get("reason", entry["reason"])
                    entry["status"] = supplement["status"] if supplement["status"] != "completed" else "bibliographic_review_required"
                    for key in ("transaction_id", "apply_command", "retryable", "failure_domain", "next_action"):
                        if key in supplement: entry[key] = supplement[key]
                    if supplement.get("failure_disposition"):
                        entry["telemetry"] = {"current_failure": supplement["failure_disposition"]}
                    if supplement.get("plan"):
                        entry.update(state_ref=None, runtime_status_ref=None,
                                     artifacts={"bibliography_plan": supplement["plan"]})
                    if supplement.get("apply_command"):
                        entry["next_actions"] = {"resume": supplement["apply_command"]}
        except (OSError, RuntimeError, ValueError) as exc:
            entry = {
                "file": file_name,
                "type": ftype,
                "ok": False,
                "status": "failed",
                "reason": str(exc),
                "raw_path": match.get("raw_path", ""),
                "binary_sha256": match.get("binary_sha256", ""),
                "exact_duplicate": True,
            }
        results.append(entry)
        audit("ingest/duplicate_cleanup", entry)
    classified = [item for item in classified if item[2] not in fingerprint_matches]
    resume_matches = {}
    resumable_classified = []
    for f, ftype, rel in classified:
        file_name = rel.removeprefix("inbox/")
        pipeline = _pipeline_script(ftype)
        if not pipeline or ftype == "user-assertions":
            resumable_classified.append((f, ftype, rel))
            continue
        try:
            match = inbox_state.find_resumable_transaction(
                rel, pipeline, semantic_backend=backend,
            )
        except ValueError as exc:
            entry = {
                "file": file_name, "type": ftype, "ok": False,
                "status": "validation_error", "reason": str(exc),
                "next_action": "resolve_ambiguous_same_source_transactions",
            }
            results.append(entry)
            audit("ingest/skip", {
                "file": rel, "status": "validation_error", "reason": str(exc),
            })
            continue
        if match:
            resume_matches[rel] = match
        resumable_classified.append((f, ftype, rel))
    classified = resumable_classified
    paper_batch = (backend == "api" and not args.file and len(classified) > 1 and
                   not classification_blocks and
                   not resume_matches and
                   all(ftype == "paper" for _, ftype, _ in classified))
    if paper_batch:
        assert loop is not None
        content = loop.execute("ingest_paper_inbox", {"files": [rel for _, _, rel in classified]})
        tool_outputs.append({"tool": "ingest_paper_inbox", "output": content})
        parsed = loop.last_structured or _extract_last_json(content)
        batch_results = _map_paper_batch_results(parsed)
        results.extend(batch_results)
        if not batch_results:
            reason = "批量入口未返回 items"
            if isinstance(parsed, dict):
                reason = str(parsed.get("errors") or parsed.get("status") or reason)
            results.append({"file": "inbox paper batch", "type": "paper", "ok": False,
                            "status": "failed", "reason": reason})
    else:
        for f, ftype, rel in classified:
            file_name = rel.removeprefix("inbox/")
            if ftype == "unsupported":
                results.append({"file": file_name, "type": ftype, "ok": False, "skipped": True,
                                "status": "validation_error", "reason": "当前格式缺少摄入器，已保留原件",
                                "next_action": "provide_supported_source_format"})
                continue
            if ftype == "user-assertions":
                count = inbox_plan.fact_entries(f)
                if count:
                    entry = user_assertions_handoff(f)
                else:
                    entry = {
                        "file": file_name,
                        "type": ftype,
                        "ok": True,
                        "skipped": True,
                        "status": "completed",
                        "reason": "facts-pending.md 无事实条目",
                        "fact_entries": 0,
                    }
                results.append(entry)
                audit("ingest/handoff", {
                    "file": rel,
                    "status": entry["status"],
                    "reason": entry["reason"],
                    "next_action": entry.get("next_action", ""),
                })
                continue
            if rel in classification_blocks:
                review = classification_reviews.get(rel, {})
                entry = {
                    "file": file_name,
                    "type": ftype,
                    "ok": False,
                    "skipped": True,
                    "status": "classification_required",
                    "reason": classification_blocks[rel],
                    "program_classification": classification_details.get(rel, {}),
                    "api_classification": review,
                }
                results.append(entry)
                audit("ingest/skip", {
                    "file": rel,
                    "status": "classification_required",
                    "reason": entry["reason"],
                    "program_classification": entry["program_classification"],
                    "api_classification": review,
                })
                continue
            document_type = academic_document_types.get(rel)
            resume_state = resume_matches.get(rel)
            domain = classification_details[rel]["subproject"]
            if resume_state:
                domain = resume_state.get("subproject") or domain
                classification_details[rel].update(subproject=domain, subproject_source="transaction")
            elif not domain:
                results.append({
                    "file": file_name, "type": ftype, "ok": False, "skipped": True,
                    "status": "classification_required",
                    "reason": "无法唯一确定所属域，请按文件指定 academic、admin、teaching 或 business。",
                    "next_action": "rerun_with_subproject",
                    "resume_command": f"python3 .scripts/ingest_inbox.py --run --file {shlex.quote(rel)} --subproject <domain>",
                })
                continue
            if not resume_state and ftype == "document" and domain == "academic" and not document_type:
                resume_command = (
                    "python3 .scripts/ingest_inbox.py --run "
                    f"--file {shlex.quote(rel)} --subproject academic "
                    "--document-type <editorial|academic-reference|conference-summary>"
                )
                entry = {
                    "file": file_name,
                    "type": ftype,
                    "ok": False,
                    "skipped": True,
                    "status": "classification_required",
                    "reason": (
                        "academic 非论文文档缺少强分类信号；请显式选择 editorial、"
                        "academic-reference 或 conference-summary"
                    ),
                    "allowed_document_types": [
                        "editorial", "academic-reference", "conference-summary",
                    ],
                    "next_action": "rerun_with_document_type",
                    "resume_command": resume_command,
                }
                results.append(entry)
                audit("ingest/skip", {
                    "file": rel,
                    "status": "classification_required",
                    "reason": entry["reason"],
                })
                continue
            source_kind = classification_details.get(rel, {}).get("source_kind", "ordinary")
            runtime_ref = (f"temp/inbox-state/{resume_state['transaction_id']}.status.md"
                           if resume_state else "")
            print(f"ingest file={rel} phase=processing" +
                  (f" runtime_status_ref={runtime_ref}" if runtime_ref else ""),
                  file=sys.stderr, flush=True)
            if backend == "api":
                assert loop is not None
                if resume_state:
                    tool_name, tool_args = _resume_tool_args(resume_state, **ocr_options)
                else:
                    tool_name, tool_args = dsi_tool(
                        ftype, rel, domain, document_type=document_type,
                        source_kind=source_kind,
                        **ocr_options,
                    )
                content = loop.execute(tool_name, tool_args)
                parsed = loop.last_structured or _extract_last_json(content)
                tool_outputs.append({"file": file_name, "tool": tool_name, "output": content})
            else:
                if resume_state:
                    command = [
                        sys.executable,
                        str(REPO / ".scripts" / resume_state["pipeline_script"]),
                        "--resume", resume_state["transaction_id"],
                    ]
                    if ocr_options.get("ocr_result"):
                        command.extend(["--ocr-result", ocr_options["ocr_result"]])
                    if ocr_options.get("allow_remote_ppt"):
                        command.append("--allow-remote-ppt")
                    if ocr_options.get("allow_remote_ocr"):
                        command.append("--allow-remote-ocr")
                else:
                    command = dispatch_command(
                        ftype, rel, domain, document_type=document_type,
                        source_kind=source_kind,
                        **ocr_options,
                    )
                completed = subprocess.run(
                    command, cwd=REPO, text=True, capture_output=True, check=False,
                )
                content = completed.stdout
                parsed = _extract_last_json(content)
                tool_outputs.append({
                    "file": file_name,
                    "command": [str(part) for part in command],
                    "returncode": completed.returncode,
                    "stderr": completed.stderr[-2000:],
                })
            result_entry = _result_entry(file_name, ftype, parsed, content)
            result_entry["subproject"] = domain
            if resume_state:
                result_entry["resumed_transaction"] = resume_state["transaction_id"]
            print(f"ingest file={rel} status={result_entry.get('status', 'unknown')}" +
                  (f" runtime_status_ref={result_entry['runtime_status_ref']}"
                   if result_entry.get("runtime_status_ref") else ""),
                  file=sys.stderr, flush=True)
            results.append(result_entry)
            audit("ingest/result", {
                "file": rel, "status": results[-1]["status"],
                "transaction_id": results[-1].get("transaction_id", ""),
            })

    dsh_log = None
    agent_log = None
    if loop is not None:
        dsh_dir = REPO / "temp" / "inbox-dsh"
        dsh_dir.mkdir(parents=True, exist_ok=True)
        dsh_log = dsh_dir / f"{session_id}.jsonl"
        dsh_log.write_text(loop.session_log.to_jsonl() + "\n", encoding="utf-8")
    else:
        agent_dir = REPO / "temp" / "inbox-agent"
        agent_dir.mkdir(parents=True, exist_ok=True)
        agent_log = agent_dir / f"{session_id}.jsonl"
        agent_log.write_text("\n".join(
            json.dumps(item, ensure_ascii=False) for item in agent_events
        ) + ("\n" if agent_events else ""), encoding="utf-8")

    # 只有本次真正摄入成功才扫描全局 backlog。分类闸门/全失败必须快速返回。
    maintenance = run_post_ingest_maintenance(results, session_id)

    # 摄入报告持久化：复盘用（引擎选择、逐文件状态、建图统计）
    report_dir = REPO / "cross-domain" / "ingest-reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_time = datetime.now()
    report_path = report_dir / f"{report_time.strftime('%Y%m%d-%H%M%S')}.json"
    counts = _report_counts(results)
    report = {
        "timestamp": report_time.strftime("%Y-%m-%d %H:%M:%S"),
        "session_id": session_id,
        "entrypoint": "inbox",
        "backend": backend,
        "semantic_backend": backend,
        "dsh_log": str(dsh_log.relative_to(REPO)) if dsh_log else "",
        "agent_log": str(agent_log.relative_to(REPO)) if agent_log else "",
        "total": len(results),
        **counts,
        "files": results,
        "classification_decisions": classification_details,
        "classification_reviews": classification_reviews,
        "fingerprint_matches": fingerprint_matches,
        "fingerprint_index_error": fingerprint_index_error,
        "plan_notes": plan_notes,
        "intake": intake_receipt,
        "tool_outputs": tool_outputs,
        "maintenance": maintenance,
    }
    if scanned_directories is not None and any(r.get("status") in {"completed", "duplicate_found"} for r in results):
        report.update(inbox_source_policy.cleanup_scanned_inbox(REPO, scanned_directories))
    if scanned_directories is not None:
        report["inbox_remaining"] = inbox_source_policy.remaining_summary(REPO, results)
    publish_maintenance_report(report_path, report)
    compact = _compact_summary(report, report_path)
    print(json.dumps(_output_view(compact, args.output_view), ensure_ascii=False, separators=(",", ":")))
    if report["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
