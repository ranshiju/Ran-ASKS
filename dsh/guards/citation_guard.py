"""citation-guard — 回答引用核验 guard。

借鉴 DSH 的 session log 不变量和 WikiGraph Batch 4 的 citation contract：
- 跟踪所有成功的 read_raw 调用，记录 locator
- 在 answer 决策时验证引用是否全部存在于已读来源
- 不阻断回答，只标记核验状态（verified/unverified/no_citations）
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import sys

from dsh.harness import ToolExecution, ToolExecutionResult

SCRIPTS = Path(__file__).resolve().parents[2] / ".scripts"
sys.path.insert(0, str(SCRIPTS))
import query_actions
import query_evidence


@dataclass
class CitationCheck:
    ok: bool = False
    status: str = ""           # verified | unverified | no_citations
    count: int = 0
    unverified: list[str] = field(default_factory=list)
    message: str = ""


class CitationGuard:
    """单独登记已读产物与成功读取的原文范围。"""

    def __init__(self):
        self.read_sources: list[str] = []
        self.products = {}

    def on_post_execute(self, exec_ctx: ToolExecution,
                        result: ToolExecutionResult):
        """read_raw 成功时记录已读 locator 及其可引用原件。"""
        if result.is_error or not result.content or result.content.startswith(("[ERROR", "ValueError:", "FileNotFoundError:", "PermissionError:")):
            return None
        product = query_evidence.product_from_read(exec_ctx.name, result.content)
        if product:
            self.products[product["id"]] = product
        if exec_ctx.name == "read_raw":
            if query_evidence.current().limited and "[raw source=" not in result.content:
                return None
            locator = exec_ctx.arguments.get("locator", "")
            for source in query_actions.raw_citation_sources(locator):
                if source and source not in self.read_sources:
                    self.read_sources.append(source)
        return None

    def check(self, citations: list[str]) -> CitationCheck:
        """验证回答引用是否全部存在于已读来源。"""
        if not citations:
            return CitationCheck(ok=False, status="no_citations",
                                 message="回答无引用")
        unverified = [c for c in citations if c not in self.read_sources and c not in self.products]
        if unverified:
            return CitationCheck(ok=False, status="unverified",
                                 unverified=unverified, count=len(citations),
                                 message=f"以下引用缺少已读记录: {unverified}")
        if any(c in self.products for c in citations):
            return CitationCheck(ok=True, status="product_read" if all(c in self.products for c in citations) else "mixed",
                                 count=len(citations), message="产物引用只核对已读版本")
        return CitationCheck(ok=True, status="verified", count=len(citations),
                             message=f"全部 {len(citations)} 条引用已核验")
