#!/usr/bin/env python3
"""Read-only inbox routing-plan regression."""
import importlib.util
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("inbox_plan.py")
spec = importlib.util.spec_from_file_location("inbox_plan", SCRIPT)
module = importlib.util.module_from_spec(spec)
assert spec.loader is not None
spec.loader.exec_module(module)


def make_pdf(path, producer="pdfTeX-1.40"):
    import fitz
    with fitz.open() as pdf:
        pdf.new_page()
        pdf.set_metadata({"producer": producer})
        pdf.save(path)


def test_pdf_plan_matches_dispatch_and_skips_mixed_batch():
    import ingest_inbox
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for i, (producer, kind) in enumerate([
                ("macOS Quartz PDFContext", "document"), ("LaTeX", "paper"), ("Textile", "document")]):
            path = root / f"{i}.pdf"
            make_pdf(path, producer)
            plan = module.classify(path)
            assert (plan["kind"] == "paper-pdf") == (kind == "paper")
            assert ingest_inbox.classify_file_details(path)["file_type"] == kind
        from unittest.mock import patch
        with patch.object(module, "REPO", root.parent):
            assert not module.build_plan(root)["routing"]["batch_eligible"]


def test_one_pdf_is_create_not_batch():
    with tempfile.TemporaryDirectory() as directory:
        inbox = Path(directory) / "inbox"
        inbox.mkdir()
        make_pdf(inbox / "Paper Title.pdf")
        old_repo = module.REPO
        module.REPO = Path(directory)
        try:
            plan = module.build_plan(inbox)
        finally:
            module.REPO = old_repo
        assert plan["routing"] == {
            "batch_eligible": False,
            "batch_reason": "不满足至少三份同类 academic paper 文件；逐项使用 create。",
            "default_mode": "create",
        }
        assert plan["items"][0]["subproject"] == "academic"
        assert plan["items"][0]["proposed_id"] == "paper-title"


def test_three_pdfs_are_batch_eligible():
    with tempfile.TemporaryDirectory() as directory:
        inbox = Path(directory) / "inbox"
        inbox.mkdir()
        for number in range(3):
            make_pdf(inbox / f"paper-{number}.pdf")
        old_repo = module.REPO
        module.REPO = Path(directory)
        try:
            plan = module.build_plan(inbox)
        finally:
            module.REPO = old_repo
        assert plan["routing"]["batch_eligible"]
        assert plan["routing"]["default_mode"] == "batch"


def test_empty_facts_pending_is_not_a_fact_ingest():
    with tempfile.TemporaryDirectory() as directory:
        inbox = Path(directory) / "inbox"
        inbox.mkdir()
        facts = inbox / "facts-pending.md"
        facts.write_text("# pending\n", encoding="utf-8")
        old_repo = module.REPO
        module.REPO = Path(directory)
        try:
            plan = module.build_plan(inbox)
        finally:
            module.REPO = old_repo
        assert plan["items"][0]["fact_entries"] == 0


def test_hidden_control_and_system_entries_are_not_planned():
    with tempfile.TemporaryDirectory() as directory:
        inbox = Path(directory) / "inbox"
        inbox.mkdir()
        (inbox / ".gitkeep").write_text("", encoding="utf-8")
        (inbox / ".DS_Store").write_bytes(b"metadata")
        (inbox / ".temporary-upload").write_bytes(b"partial")
        (inbox / "paper.pdf").write_bytes(b"pdf")
        old_repo = module.REPO
        module.REPO = Path(directory)
        try:
            plan = module.build_plan(inbox)
        finally:
            module.REPO = old_repo
        assert [item["path"] for item in plan["items"]] == ["inbox/paper.pdf"]
        assert plan["routing"]["batch_eligible"] is False


def test_recursive_plan_execution_and_paper_selection_agree():
    from unittest.mock import patch
    import ingest_inbox
    import ingest_paper
    import inbox_source_policy

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        inbox = root / "inbox"
        (root / "system-tools").mkdir()
        names = ["facts-pending.md", "a/shared.pdf", "a/shared.bib", "b/deeper/shared.pdf",
                 "b/deeper/facts-pending.md", "b/deeper/supplement.mhtml", "b/protected.md",
                 "b/.hidden/data.md", "b/@eaDir/thumbnail.jpg", "b/#recycle/old.pdf",
                 "source-retention/internal.json", "c/library.ris", "c/.hidden.pdf"]
        for name in names:
            path = inbox / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"fixture")
        (inbox / "a/loop").symlink_to(inbox, target_is_directory=True)
        (inbox / "c/link.pdf").symlink_to(inbox / "a/shared.pdf")
        inbox_source_policy.retain_original(root, inbox / "b/protected.md")
        expected = {"a/shared.pdf", "b/deeper/shared.pdf", "b/deeper/facts-pending.md",
                    "b/deeper/supplement.mhtml", "c/library.ris"}
        with patch.object(module, "REPO", root), patch.object(ingest_inbox, "REPO", root), \
                patch.object(ingest_inbox, "INBOX", inbox), patch.object(ingest_paper, "REPO", root):
            plan = module.build_plan(inbox)
            items = {row["path"].removeprefix("inbox/"): row for row in plan["items"]}
            assert set(items) == expected | {"facts-pending.md"}
            assert items["a/shared.pdf"]["bibliography_sidecars"] == ["inbox/a/shared.bib"]
            assert items["b/deeper/shared.pdf"]["bibliography_sidecars"] == []
            assert items["b/deeper/facts-pending.md"]["kind"] == "document"
            assert items["b/deeper/supplement.mhtml"]["kind"] == "document"
            assert plan["retained_sources"] == ["inbox/b/protected.md"]
            assert {p.relative_to(inbox).as_posix() for p in ingest_inbox.scan_inbox()} == expected
            assert ingest_paper.inbox_pdf_paths() == [inbox / "a/shared.pdf", inbox / "b/deeper/shared.pdf"]


def test_committee_minutes_from_docx_body_and_conflicting_titles():
    from zipfile import ZipFile
    import ingest_inbox
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "第5期.docx"
        with ZipFile(path, "w") as doc:
            doc.writestr("word/document.xml", """<w:document xmlns:w="urn:word"><w:body>
                <w:p><w:r><w:t>物理系第十二届学术</w:t><w:t>（学位）委员会</w:t></w:r></w:p>
                <w:p><w:r><w:t>第5次会议纪要</w:t></w:r></w:p></w:body></w:document>""")
        plan = module.classify(path)
        assert plan["subproject"] == "admin" and not plan["requires_review"]
        assert plan["source_kind"] == "ordinary"
        assert module.document_route(path, ingest_inbox.classify_file_details(path)) == ("admin", None)
        path = path.rename(path.with_name("课程教学大纲.docx"))
        assert module.classify(path)["requires_review"] and module.classify(path)["subproject"] is None
        path.write_bytes(b"invalid docx")
        assert module.read_document_preview(path) == ""
        path = path.with_name("院务会会议速记.md")
        path.write_text("会议转写 主持人发言 书记讲话", encoding="utf-8")
        assert module.classify(path)["source_kind"] == "meeting"


def main():
    test_committee_minutes_from_docx_body_and_conflicting_titles()
    test_pdf_plan_matches_dispatch_and_skips_mixed_batch()
    test_recursive_plan_execution_and_paper_selection_agree()
    test_one_pdf_is_create_not_batch()
    test_three_pdfs_are_batch_eligible()
    test_empty_facts_pending_is_not_a_fact_ingest()
    test_hidden_control_and_system_entries_are_not_planned()
    print("inbox plan regression: PASS")


if __name__ == "__main__":
    main()
