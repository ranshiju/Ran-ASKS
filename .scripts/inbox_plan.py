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
            "review_text": "",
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


def classify(path: Path, *, inbox: Path | None = None) -> dict:
    suffix = path.suffix.lower()
    if path == (inbox or REPO / "inbox") / "facts-pending.md":
        return {
            "kind": "user-assertions", "subproject": "cross-domain", "mode": "update",
            "content": "other", "source_kind": "ordinary", "requires_review": False,
            "reason": "累积型用户申明事实，只有存在条目时才归档。",
            "fact_entries": fact_entries(path),
        }
    if suffix in PAPER_SUFFIXES:
        decision = classify_pdf(path)
        if decision["file_type"] == "document":
            return {"kind": "document", "subproject": None, "mode": "create",
                    "content": "other", "source_kind": "ordinary", "requires_review": True,
                    "reason": "按文档接收，需确认所属域。", "markers": decision["markers"]}
        return {
            "kind": "paper-pdf", "subproject": "academic", "mode": "create",
            "content": "paper", "source_kind": "ordinary", "requires_review": decision["needs_api_review"],
            "reason": "PDF 命中学术特征，临界分数须在执行时复核。", "markers": decision["markers"],
            "proposed_id": slugify(path.stem),
        }
    if suffix in MEETING_SUFFIXES:
        return {
            "kind": "text", "subproject": None, "mode": "create", "content": "other",
            "source_kind": "ordinary", "requires_review": True,
            "reason": "普通文本无法仅凭文件名判定是否为会议纪要或所属子项目。",
        }
    if suffix in DOCUMENT_SUFFIXES:
        return {
            "kind": "document", "subproject": None, "mode": "create", "content": "other",
            "source_kind": "ordinary", "requires_review": True,
            "reason": "需从内容判断子项目和页面类型。",
        }
    return {
        "kind": "unknown", "subproject": None, "mode": None, "content": None,
        "source_kind": None, "requires_review": True, "reason": "不支持的文件类型。",
    }


def discover_sources(inbox: Path, repo: Path) -> tuple[list[Path], list[Path]]:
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
