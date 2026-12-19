#!/usr/bin/env python3
"""Produce a read-only, machine-readable inbox intake plan.

The plan is deliberately conservative: it records what is known from filenames and
contents without moving, extracting, or deleting any inbox file.  An executor must
use this plan rather than infer a create/batch route from an unfiltered directory.
"""
from __future__ import annotations

import argparse
import json
import inbox_source_policy
import bibliography_sidecar
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from source_locator import IMAGE_SUFFIXES

REPO = Path(__file__).resolve().parent.parent
SUBPROJECTS = ("academic", "admin", "teaching", "business")
PAPER_SUFFIXES = {".pdf"}
MEETING_SUFFIXES = {".txt"}
DOCUMENT_SUFFIXES = {".mht", ".mhtml", ".md", ".doc", ".docx", ".xls", ".xlsx", ".pptx"} | IMAGE_SUFFIXES
IGNORED_ENTRY_NAMES = frozenset({".gitkeep", ".DS_Store"})


def is_ignored_entry(path: Path) -> bool:
    """Return whether an inbox entry is control/system metadata, not user content."""
    return (path.name in IGNORED_ENTRY_NAMES or path.name.startswith(".")
            or (path.name == "source-retention" and path.is_dir()
                and (path.parent.parent / "system-tools").is_dir()))


def slugify(value: str) -> str:
    value = value.lower().replace("’", "").replace("'", "")
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "unclassified-document"


def fact_entries(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines()
               if re.match(r"^- \[\d{4}-\d{2}-\d{2}\]", line))


ACADEMIC_PDF_PATTERNS = (
    ("abstract", r"\bAbstract\b|摘要"),
    ("references", r"\bReferences\b|参考文献"),
    ("arxiv", r"arxiv[:\s]?\d{4}\.\d{4,5}|\b\d{4}\.\d{4,5}\b"),
    ("doi", r"\bDOI\b|doi\.org"),
    ("keywords", r"\bKeywords\b|关键词"),
    ("introduction", r"\bIntroduction\b|引言|\d+\.\s+Introduction"),
    ("affiliation", r"[Uu]niversity|[Ii]nstitute|[Dd]epartment|[Ll]aboratory"),
    ("citation", r"\[\d+\]|\([A-Z]\w+\s+et\s+al\."),
    ("latex", r"\$.*?\$"),
    ("journal", r"PACS|Phys\.\s*Rev|Rev\.\s*Mod\.\s*Phys"),
)

def read_pdf_text(path: Path, max_pages: int = 2) -> str:
    """用 pymupdf 读 PDF 纯文本（不调 LLM）。

    短篇 PDF（≤6 页）自动读全部页，避免末页参考文献漏读导致误分类。
    """
    try:
        import fitz
        with fitz.open(path) as doc:
            total = len(doc)
            pages = total if total <= 6 else min(max_pages, total)
            return "".join(doc[i].get_text() for i in range(pages))
    except Exception:
        return ""


def _text_quality(text: str) -> float:
    """检测文本提取质量：可打印字母/数字/空格占比。乱码文本该值极低。"""
    if not text:
        return 0.0
    good = sum(1 for c in text if c.isprintable() and (c.isalnum() or c.isspace()))
    return good / len(text)


def _is_academic_by_metadata(path: Path) -> bool:
    """文本提取失败或乱码时，回退查 PDF 元数据判断是否学术论文。

    dvips/TeX/LaTeX 等生成器是强学术信号（几乎只用于论文/书籍排版）。
    """
    try:
        import fitz
        with fitz.open(path) as doc:
            metadata = doc.metadata or {}
        creator = (metadata.get("creator") or "").lower()
        producer = (metadata.get("producer") or "").lower()
        markers = ("dvips", "tex", "latex", "pdftex", "xetex", "xelatex", "luatex", "luahbtex", "lualatex", "miktex")
        pattern = r"(?<![a-z])(?:" + "|".join(markers) + r")(?![a-z])"
        return any(re.search(pattern, field) for field in (creator, producer))
    except Exception:
        return False


def classify_pdf(path: Path) -> dict:
    from long_document_plan import pdf_profile
    if pdf_profile(path).get("book_structure"):
        return {"file_type": "document", "score": None, "threshold": None,
                "markers": ["pdf_chapter_structure"], "confidence": "high",
                "needs_api_review": False, "review_text": "", "source_kind": "ordinary"}
    text = read_pdf_text(path, max_pages=2)
    quality = _text_quality(text)
    if not text or len(text) < 200 or quality < 0.5:
        metadata_hit = _is_academic_by_metadata(path)
        return {
            "file_type": "paper" if metadata_hit else "document",
            "score": 3 if metadata_hit else 0,
            "threshold": 3,
            "markers": ["academic_pdf_metadata"] if metadata_hit else [],
            "confidence": "high" if metadata_hit else "unreviewable",
            "needs_api_review": False,
            "review_text": text[:8000],
            "source_kind": "ordinary",
        }
    markers = [name for name, pattern in ACADEMIC_PDF_PATTERNS if re.search(pattern, text, re.I)]
    score = len(markers)
    return {
        "file_type": "paper" if score >= 3 else "document",
        "score": score,
        "threshold": 3,
        "markers": markers,
        "confidence": "low" if score in {1, 2, 3} else "high",
        "needs_api_review": score in {1, 2, 3},
        "review_text": text[:8000],
        "source_kind": "ordinary",
    }


ACADEMIC_EDITORIAL_MARKERS = (
    "专题导言", "特邀编辑", "本期专题", "编者按", "guest editorial", "guest editor",
)
ACADEMIC_CONFERENCE_NAME_RE = re.compile(
    r"会议|研讨会|论坛|年会|conference|workshop|symposium", re.I,
)
ACADEMIC_CONFERENCE_RECORD_MARKERS = (
    "信息整理", "会议信息", "会议记录", "会议总结", "会议议程", "会议通知",
    "会议安排", "参会信息", "资料汇总", "日程安排", "会务", "meeting record",
    "conference notes",
)

MEETING_TXT_PATTERNS = (
    ("meeting", r"会议"), ("attendee", r"参会"), ("minutes", r"纪要"),
    ("assistant", r"元宝会议助手|腾讯会议|飞书"),
    ("timestamp", r"\(\d{2}:\d{2}\)"), ("report", r"汇报"),
    ("discussion", r"讨论"),
)

MEETING_TRANSCRIPT_NAME_RE = re.compile(r"会议|部署会|工作会|座谈会|研讨会|交流会")
TRANSCRIPT_NAME_RE = re.compile(r"速记|逐字稿|转写")
MEETING_TRANSCRIPT_BODY_PATTERNS = (
    ("body_transcript", r"速记|逐字稿|会议转写"),
    ("body_meeting", r"会议|参会|主持"),
    ("body_speaker", r"校长讲话|书记讲话|院长讲话|主任讲话|\b发言\b|汇报"),
)

def _matched_markers(text: str, patterns: tuple[tuple[str, str], ...]) -> list[str]:
    return [name for name, pattern in patterns if re.search(pattern, text, re.IGNORECASE)]


def read_document_preview(path: Path, max_chars: int = 8000) -> str:
    """Read enough local document text to classify its source kind without an API call."""
    suffix = path.suffix.lower()
    try:
        if suffix in {".txt", ".md"}:
            with path.open(encoding="utf-8") as handle:
                return handle.read(max_chars)
        if suffix == ".docx":
            from xml.etree import ElementTree
            from zipfile import BadZipFile, ZipFile
            try:
                with ZipFile(path) as doc:
                    with doc.open("word/document.xml") as stream:
                        # The classification preview needs only the opening paragraphs.
                        parser = ElementTree.XMLPullParser(events=("end",))
                        parser.feed(stream.read(256 * 1024))
                        lines = []
                        for _, node in parser.read_events():
                            if node.tag.endswith("}p"):
                                lines.append("".join(t.text or "" for t in node.iter() if t.tag.endswith("}t")))
                        return "\n".join(lines)[:max_chars]
            except (BadZipFile, KeyError, ElementTree.ParseError, RuntimeError):
                return ""
        if suffix == ".doc":
            result = subprocess.run(
                ["textutil", "-convert", "txt", "-stdout", str(path)],
                capture_output=True, text=True, timeout=30,
            )
            return result.stdout[:max_chars] if result.returncode == 0 else ""
        if suffix == ".pptx":
            result = subprocess.run(
                ["pandoc", "-t", "plain", str(path)],
                capture_output=True, text=True, timeout=30,
            )
            return result.stdout[:max_chars] if result.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError, UnicodeError):
        pass
    return ""


def meeting_transcript_markers(path: Path, text: str) -> list[str]:
    """Return only strong, auditable transcript markers."""
    name = path.stem
    markers = _matched_markers(text, MEETING_TRANSCRIPT_BODY_PATTERNS)
    name_meeting = bool(MEETING_TRANSCRIPT_NAME_RE.search(name))
    name_transcript = bool(TRANSCRIPT_NAME_RE.search(name))
    if name_meeting:
        markers.append("filename_meeting")
    if name_transcript:
        markers.append("filename_transcript")
    strong = (
        name_meeting and name_transcript
        or name_transcript and "body_meeting" in markers
        or {"body_transcript", "body_meeting", "body_speaker"} <= set(markers)
    )
    return list(dict.fromkeys(markers)) if strong else []


def classify_source(path: Path, *, preview_reader=read_document_preview) -> dict:
    """返回程序类型、得分、命中标记及是否需要 API 裁决。"""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return classify_pdf(path)
    if suffix == ".txt":
        text = preview_reader(path)
        markers = _matched_markers(text, MEETING_TXT_PATTERNS)
        score = len(markers)
        return {
            "file_type": "meeting" if score >= 2 else "document",
            "score": score,
            "threshold": 2,
            "markers": markers,
            "confidence": "low" if score in {1, 2} else "high",
            "needs_api_review": bool(text) and score in {1, 2},
            "review_text": text,
            "source_kind": "meeting" if score >= 2 else "ordinary",
        }
    text = preview_reader(path)
    if suffix in {".docx", ".doc", ".pptx", ".md"}:
        transcript_markers = meeting_transcript_markers(path, text)
        if transcript_markers:
            return {
                "file_type": "document",
                "score": len(transcript_markers),
                "threshold": 2,
                "markers": transcript_markers,
                "confidence": "high",
                "needs_api_review": False,
                "review_text": text,
                "source_kind": "meeting",
            }
    return {
        "file_type": "document", "score": None, "threshold": None,
        "markers": [f"extension:{suffix or 'none'}"], "confidence": "high",
        "needs_api_review": False, "review_text": text, "source_kind": "ordinary",
    }


def classify_academic_document(path: Path, decision: dict | None = None) -> str | None:
    """只用强信号自动识别 academic 非论文文档；不确定时要求人工分类。"""
    text = path.stem
    suffix = path.suffix.lower()
    if decision is not None:
        if "pdf_chapter_structure" in decision.get("markers", ()):
            return "academic-reference"
        text += "\n" + decision.get("review_text", "")
    elif suffix == ".pdf":
        from long_document_plan import pdf_profile
        if pdf_profile(path).get("book_structure"):
            return "academic-reference"
        text += "\n" + read_pdf_text(path, max_pages=3)
    elif suffix in {".txt", ".md"}:
        try:
            text += "\n" + path.read_text(encoding="utf-8")[:20000]
        except (OSError, UnicodeError):
            pass
    lowered = text.lower()
    if any(marker in lowered for marker in ACADEMIC_EDITORIAL_MARKERS):
        return "editorial"
    if re.search(r"\beditorial\b", lowered):
        return "editorial"
    conference_title = path.stem
    heading = re.search(r"^#\s+(.+)$", text, re.M)
    if heading:
        conference_title += "\n" + heading.group(1)
    conference_title = conference_title.lower()
    if (ACADEMIC_CONFERENCE_NAME_RE.search(conference_title)
            and any(marker in conference_title for marker in ACADEMIC_CONFERENCE_RECORD_MARKERS)):
        return "conference-summary"
    return None


def document_route(path: Path, decision: dict, *, domain: str | None = None,
                   document_type: str | None = None) -> tuple[str | None, str | None]:
    """Use explicit choices first. Only unambiguous title signals can select a domain."""
    if domain and domain != "academic":
        return domain, None
    academic = document_type or classify_academic_document(path, decision)
    if domain or document_type:
        return "academic", academic
    # Restrict institutional signals to the filename and opening header, not agenda topics.
    header = "\n".join(line.strip() for line in decision.get("review_text", "")[:500].splitlines()
                       if line.strip())
    title = path.stem + "\n" + "\n".join(header.splitlines()[:5])
    matches = {"academic"} if academic else set()
    if (re.search(r"党政联席会|党委会|校长办公会|院长办公会|系务会|院务会|"
                  r"(?:学术|学位|教学|职称)(?:[（(]学位[）)])?(?:评定)?委员会", title)
            and re.search(r"纪要|会议记录|会议决议|会议速记|议事规则", title)):
        matches.add("admin")
    if re.search(r"课程教学大纲|课程教案|课程授课计划|课程考核方案|课程教学设计", title):
        matches.add("teaching")
    if re.search(r"商业计划书|产品销售合同|客户报价单|商务合作协议", title):
        matches.add("business")
    if len(matches) != 1:
        return None, None
    return matches.pop(), academic


def classify(path: Path, *, inbox: Path | None = None) -> dict:
    suffix = path.suffix.lower()
    if path == (inbox or REPO / "inbox") / "facts-pending.md":
        return {
            "kind": "user-assertions", "subproject": "cross-domain", "mode": "update",
            "content": "other", "source_kind": "ordinary", "requires_review": False,
            "reason": "累积型用户申明事实，只有存在条目时才归档。",
            "fact_entries": fact_entries(path),
        }
    if suffix in PAPER_SUFFIXES | MEETING_SUFFIXES | DOCUMENT_SUFFIXES:
        decision = classify_source(path)
        if decision["file_type"] == "paper":
            return {
                "kind": "paper-pdf", "subproject": "academic", "mode": "create",
                "content": "paper", "source_kind": "ordinary", "requires_review": decision["needs_api_review"],
                "reason": "PDF 命中学术特征，临界分数须在执行时复核。", "markers": decision["markers"],
                "proposed_id": slugify(path.stem),
            }
        domain, subtype = document_route(path, decision)
        return {
            "kind": "text" if suffix in MEETING_SUFFIXES else "document",
            "subproject": domain, "mode": "create", "content": "other",
            "source_kind": decision["source_kind"], "markers": decision["markers"],
            "requires_review": decision["needs_api_review"] or not domain,
            "reason": f"标题或文档结构指向 {domain}。" if domain else "所属域待确认。",
            **({"document_type": subtype} if subtype else {}),
        }
    return {
        "kind": "unknown", "subproject": None, "mode": None, "content": None,
        "source_kind": None, "requires_review": True, "reason": "不支持的文件类型。",
    }


def discover_sources(inbox: Path, repo: Path, *,
                     directories: list[Path] | None = None) -> tuple[list[Path], list[Path]]:
    """Enumerate regular sources and protected originals in stable directory order."""
    sources = []
    retained = []

    def visit(directory: Path) -> None:
        entries = sorted(directory.iterdir(), key=lambda p: (p.name.casefold(), p.name))
        sidecars = bibliography_sidecar.associated_paths(directory, entries)
        for path in entries:
            if path.is_symlink() or is_ignored_entry(path):
                continue
            if path.is_dir():
                if path.name not in {"@eaDir", "#recycle"}:
                    visit(path)
                    if directories is not None:
                        directories.append(path)
            elif path.is_file():
                if inbox_source_policy.is_retained(repo, path):
                    retained.append(path)
                elif path not in sidecars:
                    sources.append(path)

    if inbox.is_dir() and not inbox.is_symlink():
        visit(inbox)
    return sources, retained


def build_plan(inbox: Path) -> dict:
    items = []
    sources, retained = discover_sources(inbox, REPO)
    for path in sources:
        details = classify(path, inbox=inbox)
        if path.suffix.lower() == ".pdf":
            details["bibliography_sidecars"] = [str(p.relative_to(REPO))
                                                for p in bibliography_sidecar.discover(path)]
        items.append({"path": str(path.relative_to(REPO)), "size_bytes": path.stat().st_size, **details})
    ordinary = [item for item in items if item["kind"] != "user-assertions"]
    batch_candidates = [item for item in ordinary if item["subproject"] == "academic" and item["content"] == "paper" and not item["requires_review"]]
    batch_eligible = len(ordinary) >= 3 and len(batch_candidates) == len(ordinary)
    return {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "inbox": str(inbox.relative_to(REPO)),
        "items": items,
        "retained_sources": [str(path.relative_to(REPO)) for path in retained],
        "routing": {
            "batch_eligible": batch_eligible,
            "batch_reason": "至少三份同类 academic paper 文件" if batch_eligible else "不满足至少三份同类 academic paper 文件；逐项使用 create。",
            "default_mode": "batch" if batch_eligible else "create",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inbox", default="inbox", help="仓库内收件箱目录")
    parser.add_argument("--output", help="写入 JSON；省略时输出 stdout")
    args = parser.parse_args()
    inbox = (REPO / args.inbox).resolve()
    if REPO not in inbox.parents and inbox != REPO:
        raise SystemExit("ERROR: --inbox 必须位于仓库内")
    plan = build_plan(inbox)
    output = json.dumps(plan, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        target = (REPO / args.output).resolve()
        if REPO not in target.parents:
            raise SystemExit("ERROR: --output 必须位于仓库内")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(output, encoding="utf-8")
    else:
        print(output, end="")


if __name__ == "__main__":
    main()
