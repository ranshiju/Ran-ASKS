"""Ordinary queries under different per-source permissions, without live services."""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import public_knowledge as pk
import query_actions as qa
import query_orchestrate as qo
import wg
from test_public_knowledge import selection


class QueryEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.manifest = self.root / "host.json"
        self.edition = self.root / "edition"
        self.raw = self.root / "academic/raw/a.md"
        self.raw.parent.mkdir(parents=True)
        self.raw.write_text("excluded\nalpha\nbeta\nexcluded\n")
        self.rule = dict(locator="academic/raw/a.md#L2-L3", sha256=sha256(self.raw.read_bytes()).hexdigest())
        data = selection()
        reviewed = pk.describe(data)["sha256"]
        pk.build(data, self.edition, reviewed)
        self.policy = dict(schema="query-access-v1", scope="test-reader/research",
                           edition=dict(directory=str(self.edition), sha256=reviewed))
        self.configure()
        for context in (patch.dict(os.environ, ASKS_QUERY_ACCESS=str(self.manifest)),
                        patch.object(qa, "_REPO", self.root), patch.object(wg, "REPO", self.root),
                        patch.object(qa.sl, "REPO", self.root), patch.object(qa.wl, "REPO", self.root),
                        patch.object(qo, "SESSIONS_DIR", self.root / "sessions")):
            context.start()
            self.addCleanup(context.stop)

    def configure(self, **fields):
        self.policy.update(fields)
        self.manifest.write_text(json.dumps(self.policy))

    def action(self, action, **kwargs):
        result = qa.execute(action, kwargs)
        self.assertTrue(result["ok"], result["error"])
        return json.loads(result["text"])

    def cli(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            wg.main(list(argv))
        return json.loads(out.getvalue())

    def product(self, entry="E1"):
        return self.action("knowledge_read", unit_id="edition:demo-1:" + entry)["product_citation"]

    def test_one_entry_without_raw_and_no_cache_probe(self):
        self.configure(raw={"L2": "restricted"})
        with patch("source_ingest.search", side_effect=AssertionError("source index")), \
                patch("source_ingest.outline", side_effect=AssertionError("source outline")), \
                patch("knowledge_store.search", side_effect=AssertionError("local units")), \
                patch.object(qa.sl, "resolve_path", side_effect=AssertionError("raw probe")), \
                patch.object(qa.evidence.Access, "_snapshot", side_effect=AssertionError("raw bytes")):
            recall = self.action("hybrid_recall", query="甲方法和乙方法", subjects=["甲方法", "乙方法"])
            self.assertEqual(recall["channels"]["source"]["status"], "restricted")
            self.assertEqual(len(recall["candidates"]), 2)
            self.assertFalse(any(c["evidence_read"] or "product_citation" in c for c in recall["candidates"]))
            self.assertEqual(self.product()["sources"][0]["raw"]["status"], "not_distributed")
            other = self.product("E2")["sources"][0]
            self.assertEqual(other["raw"], {"status": "restricted"})
            self.assertEqual(other["work"]["doi"], "10.1234/demo.2")
            self.assertFalse(qa.execute("source_search", {"query": "a", "retrieval": "hybrid"})["ok"])
            self.assertFalse(qa.execute("source_outline", {"source_id": "X"})["ok"])
            self.assertFalse(self.cli("read-raw", self.rule["locator"])["ok"])
            self.assertFalse(self.cli("read-section", "academic/raw/a.md", "alpha")["ok"])
            self.assertFalse(qa.execute("hybrid_recall", {"domain": "private", "query": "甲"})["ok"])
            self.assertNotIn('"available"', qa.execute("knowledge_read", {
                "unit_id": "edition:demo-1:E1", "raw": self.rule})["text"])

    def test_private_and_restricted_calls_do_not_initialize_vocabulary(self):
        from unittest.mock import Mock
        library = Mock()
        library.get_encoding.side_effect = AssertionError("unexpected vocabulary download")
        with patch.dict(sys.modules, tiktoken=library), patch.object(qa, "_ENC", None), \
                patch.object(qa, "_cached_encoder", side_effect=AssertionError("cache probe")):
            self.assertEqual(self.product()["sources"][0]["raw"]["status"], "not_distributed")
            os.environ.pop("ASKS_QUERY_ACCESS")
            with qa.query_scope("private"):
                self.assertGreater(qa._tok("short input"), 0)
            library.get_encoding.assert_not_called()

    def test_public_budget_with_empty_disabled_and_invalid_vocabulary(self):
        from unittest.mock import Mock
        import hashlib
        os.environ.pop("ASKS_QUERY_ACCESS")
        library = Mock()
        library.get_encoding.side_effect = AssertionError("unexpected vocabulary download")
        corrupt = self.root / "corrupt"
        corrupt.mkdir()
        path = corrupt / hashlib.sha1(qa._BPE_URL, usedforsecurity=False).hexdigest()
        path.write_bytes(b"truncated")
        self.addCleanup(qa._cached_encoder.cache_clear)
        with patch.dict(sys.modules, tiktoken=library), patch.object(qa, "_ENC", None):
            for directory in ("", str(self.root / "missing"), str(corrupt)):
                with self.subTest(directory=directory), patch.dict(os.environ, TIKTOKEN_CACHE_DIR=directory):
                    self.assertEqual(qa._tok(""), 0)
                    self.assertGreater(qa._tok("条件"), 0)
                    self.assertEqual(qa._tok("f" * 24), qa._tok("019a" * 6))
                    self.assertLess(qa._tok("a short example"), qa._tok("a short example 加上条件"))
            library.get_encoding.assert_not_called()
            self.assertEqual(path.read_bytes(), b"truncated")

    def test_public_budget_reuses_valid_cached_vocabulary(self):
        from unittest.mock import Mock
        import hashlib
        os.environ.pop("ASKS_QUERY_ACCESS")
        library = Mock()
        encoder = library.get_encoding.return_value
        encoder.encode_ordinary.return_value = [1, 2, 3]
        path = self.root / hashlib.sha1(qa._BPE_URL, usedforsecurity=False).hexdigest()
        path.write_bytes(b"synthetic vocabulary")
        self.addCleanup(qa._cached_encoder.cache_clear)
        with patch.dict(sys.modules, tiktoken=library), patch.object(qa, "_ENC", None), \
                patch.dict(os.environ, TIKTOKEN_CACHE_DIR=str(self.root)), \
                patch.object(qa, "_BPE_SHA256", sha256(path.read_bytes()).hexdigest()):
            self.assertEqual(qa._tok("example"), 3)
            self.assertEqual(qa._tok("条件"), 3)
            library.get_encoding.assert_called_once_with("o200k_base")

    def test_managed_pdf_reconnection_and_revocation(self):
        import source_ingest as si
        # Synthetic, fully local source and matching parsed text. Only ingestion writes the bundle.
        folder = self.root / "local-copy"
        folder.mkdir()
        original = folder / "paper.pdf"
        original.write_bytes(b"%PDF-synthetic-study-v2")
        text = folder / "paper.md"
        text.write_text("Private detail\nAllowed evidence\nOther detail\n")
        before = self.product()
        result = si.ingest(original, repo=self.root, reuse_parse=folder, knowledge_required=False)
        self.assertEqual(result["source_status"], "source_ready")
        locator = result["parse_path"] + "#L2"
        grant = dict(locator=locator, sha256=sha256(text.read_bytes()).hexdigest())
        self.assertEqual(before, self.product())
        self.assertFalse(self.cli("read-raw", locator)["ok"])
        self.configure(raw={"L1": grant})
        current = self.product()
        self.assertEqual(before["id"], current["id"])
        self.assertEqual(current["sources"][0]["raw"]["source_id"], result["source_id"])
        self.assertEqual(self.product("E2")["sources"][0]["raw"]["status"], "not_distributed")
        excerpt = self.cli("read-raw", locator)["result"]
        self.assertEqual(excerpt["text"], "Allowed evidence")
        self.assertEqual(excerpt["source_path"], result["source_path"])
        self.assertEqual(excerpt["read_path"], result["parse_path"])
        self.assertEqual(qa.raw_citation_sources(locator), [locator])
        self.assertFalse(self.cli("read-raw", result["source_path"] + "#page-1")["ok"])
        self.assertFalse(self.cli("read-raw", result["parse_path"] + "#L1-L2")["ok"])
        # An unchanged text digest must not conceal a broken original/receipt.
        with patch.object(si, "validate_binding", side_effect=ValueError("original hash mismatch")):
            self.assertEqual(self.product()["sources"][0]["raw"]["status"], "invalid_source")
            self.assertFalse(self.cli("read-raw", locator)["ok"])
        self.configure(raw={"L1": "restricted"})
        with patch.object(si, "binding_for_target", side_effect=AssertionError("revoked original probe")):
            self.assertEqual(self.product()["id"], before["id"])
            self.assertFalse(self.cli("read-raw", locator)["ok"])
            self.assertFalse(self.cli("source-search", "Private detail")["ok"])

    def test_footnote_access_is_per_range_and_snapshot_is_per_list(self):
        path = "academic/raw/a.md"
        self.configure(workspace_products=True, raw={path: self.rule})
        access = qa.evidence.current()
        spans = [path + suffix for suffix in ("#L1", "#L2", "#L3", "#L3-L4")]
        with patch.object(access, "_snapshot", wraps=access._snapshot) as snapshot:
            rows = access.references(self.root, spans)
            self.assertEqual(snapshot.call_count, 1)
            self.assertEqual([row["raw"]["status"] for row in rows],
                             ["restricted", "available", "available", "restricted"])
            for row in rows[1:3]:
                self.assertEqual(row["raw"]["read_input"]["locator"], row["location"])
            self.raw.write_text("replaced")
            denied = access.references(self.root, [spans[0]])
            self.assertEqual(denied[0]["raw"], {"status": "restricted"})
            self.assertEqual(snapshot.call_count, 1)
            changed = access.references(self.root, spans[1:3])
            self.assertEqual(snapshot.call_count, 2)
            self.assertTrue(all(i["raw"]["status"] == "version_mismatch" for i in changed))
            with self.assertRaisesRegex(ValueError, "version_mismatch"):
                access.read(self.root, spans[1], 100)
            self.assertEqual(snapshot.call_count, 3)

    def test_mixed_original_ranges_version_and_revocation(self):
        self.configure(raw={"L1": self.rule, "L2": "restricted"})
        c = self.product()
        self.assertEqual(c["sources"][0]["raw"]["status"], "available")
        self.assertEqual(self.product("E2")["sources"][0]["raw"]["status"], "restricted")
        self.assertEqual(self.cli("read-raw", self.rule["locator"])["result"]["text"], "alpha\nbeta")
        for locator in ["academic/raw/a.md", "academic/raw/a.md#L1", "academic/raw/a.md#L2-L4",
                        "academic/raw/../raw/a.md#L2", "private/raw/a.md#L2", "academic/raw/b.md#L2"]:
            self.assertFalse(qa.execute("read_raw", {"locator": locator})["ok"])
        self.raw.write_text("different version")
        self.assertEqual(self.product()["id"], c["id"])
        self.assertEqual(self.product()["sources"][0]["raw"]["status"], "version_mismatch")
        self.assertFalse(self.cli("read-raw", self.rule["locator"])["ok"])
        self.raw.unlink()
        self.assertEqual(self.product()["sources"][0]["raw"]["status"], "missing")
        self.raw.symlink_to(self.manifest)
        self.assertEqual(self.product()["sources"][0]["raw"]["status"], "invalid_source")
        self.assertFalse(qa.execute("read_raw", {"locator": self.rule["locator"]})["ok"])

    def test_invalid_manifest_and_changed_edition_fail_closed(self):
        self.configure(raw={"L1": dict(self.rule, locator="private/raw/a.md#L1")})
        self.assertFalse(self.cli("ku-search", "甲")["ok"])
        self.configure(raw={})
        (self.edition / "index.html").write_text("unreviewed")
        self.assertFalse(self.cli("ku-read", "edition:demo-1:E1")["ok"])
        self.manifest.write_text("null")
        self.assertFalse(self.cli("read-raw", self.rule["locator"])["ok"])

    def test_api_replay_retained_reads_and_history(self):
        for allowed in (False, True):
            self.configure(scope="test-reader/research", raw={"L1": self.rule} if allowed else {})
            session = qo.QuerySession(query="甲方法和乙方法", query_type="relation")
            ids = [self.product(key)["id"] for key in ("E1", "E2")]
            plan = [dict(action="knowledge_read", input={"unit_id": "edition:demo-1:" + key}) for key in ("E1", "E2")]
            if allowed:
                plan.append(dict(action="read_raw", input={"locator": self.rule["locator"]}))
            calls = iter([dict(decision="discover", strategy={"status": "skipped", "reason": "known subjects"},
                               plan=[dict(action="hybrid_recall", input={"query": session.query})]),
                          dict(decision="read", plan=plan),
                          dict(decision="answer", answer="只说明已收录的条件。", citations=ids + (
                              ["academic/raw/a.md#L2"] if allowed else []))])
            prompts = []
            def replay(prompt):
                prompts.append(prompt)
                return dict(status="ok", parsed=next(calls))
            outcome = qo._api_query_loop(session, replay, citation_format="refs")
            self.assertEqual(outcome["citation_check"]["status"], "mixed" if allowed else "product_read", outcome)
            self.assertEqual(set(outcome["product_catalog"]), set(ids))
            self.assertTrue(all(k in prompts[-1] for k in ids))
            self.assertEqual(session.read_sources, [self.rule["locator"]] if allowed else [])
            for invalid in ["K-invented", "academic/raw/a.md#L1", "academic/raw/a.md", "edition:demo-1:E1"]:
                self.assertFalse(qo._check_citations([invalid], session.read_sources, outcome["product_catalog"])["ok"])
            qo._save(session)
            self.assertEqual(qo._product_catalog(qo._load(session.session_id)), outcome["product_catalog"])
            self.configure(scope="different viewer")
            with self.assertRaises(ValueError):
                qo.inspect_session(session.session_id)
            with self.assertRaises(ValueError):
                qo._build_api_prompt(session, [], 4)

    def test_native_wiki_and_unit_with_workspace_permission(self):
        self.configure(workspace_products=True, raw={"academic/raw/a.md": "not_distributed"})
        page = self.root / "academic/wiki/papers/demo.md"
        page.parent.mkdir(parents=True)
        page.write_text("---\ntitle: Paper\nvenue: Journal\n---\n## Navigation\n\nLink[^1]\n\n"
                        "## Content\n\nExplanation[^1]\n\n## Sources\n\n[^1]: academic/raw/a.md#L2\n")
        address = "academic/wiki/papers/demo"
        with patch.object(qa.sl, "read_locator_text", side_effect=AssertionError("raw content")):
            preview = self.action("read_section", page=address, section="Navigation")
            self.assertNotIn("product_citation", preview)
            body = self.action("read_section", page=address, section="Content")
            c = body["product_citation"]
            self.assertEqual(c["bibliography"]["venue"], "Journal")
            self.assertEqual(c["sources"][0]["raw"]["status"], "not_distributed")
            page.write_text(page.read_text().replace("Explanation", "New explanation"))
            self.assertNotEqual(self.action("read_section", page=address, section="Content")["product_citation"]["id"], c["id"])
            record = dict(id="KU-X", title="unit", statement="text", status="draft", revision=3,
                          evidence=[{"locator": "academic/raw/a.md#L2"}])
            with patch("knowledge_store.read", return_value=record), \
                    patch("knowledge_store.evidence_status", side_effect=AssertionError("raw check")):
                ku = self.action("knowledge_read", unit_id=record["id"])
                self.assertEqual(ku["product_citation"]["revision"], 3)
                self.assertEqual(ku["product_citation"]["status"], "draft")

    def test_graphless_paper_read_keeps_document_attribution_separate(self):
        self.configure(workspace_products=True, raw={"academic/raw/a.md": "not_distributed"})
        page = self.root / "academic/wiki/papers/opaque.md"
        page.parent.mkdir(parents=True)
        header = ("---\ntitle: Different Title\nauthors: [Author]\ndate: 2023-01\nstatus: current\n"
                  "type: paper-summary\ndoi: 10.1234/demo.1\narxiv_id: 2101.12345v2\n"
                  "sources: [academic/raw/a.md]\n---\n")
        body = "## Navigation\n\nOverview\n\n## Content\n\nConditional findings.\n"
        page.write_text(header + body)
        with patch.object(qa.evidence.Access, "_snapshot", side_effect=AssertionError("raw probe")):
            result = self.action("hybrid_recall", query="Different Title", subjects=["Different Title"])
            hit = result["candidates"][0]
            self.assertEqual(hit["title"], "Different Title")
            self.assertEqual(hit["read_input"]["section"], "content")
            self.assertNotIn("product_citation", hit)
            data = self.action(hit["read_action"], **hit["read_input"])
            c = data["product_citation"]
            self.assertEqual(c["attribution"], "document_only")
            self.assertEqual(c["bibliography"]["arxiv_id"], "2101.12345v2")
            self.assertEqual(c["sources"], [{"location": "academic/raw/a.md", "raw": {"status": "not_distributed"}}])
            self.assertEqual(data["raw_citations"], [])
            self.assertFalse(qo._check_citations(["academic/raw/a.md"], [], {c["id"]: c})["ok"])
            for invalid in (header.replace("current", "deprecated"), header.replace("paper-summary", "review"),
                            header.replace("[Author]", "[]"), header.replace("academic/raw", "private/raw"),
                            header.replace("a.md]", "a.md, academic/raw/b.md]")):
                page.write_text(invalid + body)
                self.assertNotIn("product_citation", self.action(hit["read_action"], **hit["read_input"]))
            page.write_text(header + body + "Unknown reference[^missing]")
            self.assertNotIn("product_citation", self.action(hit["read_action"], **hit["read_input"]))

    def test_subsection_receipt_only_identifies_the_work_and_selected_text(self):
        page = "academic/wiki/papers/nested.md"
        target = self.root / page
        target.parent.mkdir(parents=True)
        header = ("---\ntype: paper-summary\nstatus: current\ntitle: Work\nauthors: [Author]\n"
                  "date: 2024\ndoi: 10.1234/demo.1\nsources: [academic/raw/a.md]\n---\n")
        body = ("## Navigation\nOverview[^lead]\n## Content\n### Setup\nConditions.\n"
                "### Results\n#### Cost\nPer step at fixed rank.\n## Sources\n[^lead]: academic/raw/a.md#L2")
        target.write_text(header + body)
        citations = []
        for permission in ("not_distributed", "restricted", self.rule):
            self.configure(workspace_products=True, raw={"academic/raw/a.md": permission})
            with self.subTest(permission=permission):
                data = self.action("read_section", page=page, section="Cost")
                receipt = data["product_citation"]
                self.assertEqual(receipt["attribution"], "document_only")
                self.assertEqual(receipt["address"], page + "#cost")
                self.assertEqual(receipt["bibliography"]["doi"], "10.1234/demo.1")
                self.assertEqual(receipt["sources"][0]["location"], "academic/raw/a.md")
                self.assertEqual(receipt["sources"][0]["raw"]["status"],
                                 permission if isinstance(permission, str) else "available")
                self.assertEqual(data["raw_citations"], [])
                self.assertNotIn("Conditions.", data["text"])
                self.assertEqual(qa.evidence.product_from_read("read_section", data), receipt)
                self.assertFalse(qo._check_citations([self.rule["locator"]], [], {receipt["id"]: receipt})["ok"])
                citations.append(receipt["id"])
        self.assertEqual(len(set(citations)), 1)
        self.assertEqual(self.cli("read-section", page + "#cost")["result"]["product_citation"]["id"], citations[0])
        self.configure(workspace_products=True, raw={})
        target.write_text(header.replace("academic/raw/", "raw/") + body)
        legacy = self.action("read_section", page=page, section="Cost")["product_citation"]
        self.assertEqual(legacy["sources"], [{"location": "academic/raw/a.md", "raw": {"status": "restricted"}}])
        target.write_text(header + body.replace("fixed rank", "fixed dimension"))
        self.assertNotEqual(self.action("read_section", page=page, section="Cost")["product_citation"]["id"], citations[0])

    def test_subsection_has_no_implicit_citation_across_boundaries(self):
        self.configure(workspace_products=True)
        page = "academic/wiki/papers/legacy.md"
        target = self.root / page
        target.parent.mkdir(parents=True)
        header = ("---\ntype: paper-summary\nstatus: current\ntitle: Work\nauthors: [A]\n"
                  "date: 2024\nsources: [academic/raw/a.md]\n---\n")
        body = "## Content\n### Result\nPer step.\n"
        for variant in (header.replace("a.md]", "a.md, academic/raw/b.md]") + body,
                        header.replace("academic/raw/a.md", "raw/../private/a.md") + body,
                        header.replace("[A]", "[]") + body, header.replace("current", "draft") + body,
                        header + body + "### Result\nAnother result.\n",
                        header + body + "## Content\nOther content.\n",
                        header + body.replace("## Content", "## Navigation"),
                        header + "## Content\n### References\n#### Result\nReference only.",
                        header + body + "Unknown[^missing]",
                        header + body + "### Other\nCited[^1]\n## Sources\n[^1]: academic/raw/a.md#L2"):
            with self.subTest(body=variant):
                target.write_text(variant)
                self.assertNotIn("product_citation", self.action("read_section", page=page, section="Result"))
        self.assertEqual(self.action("read_section", page=page, section="Other")["product_citation"]["attribution"],
                         "section_footnotes")

    def test_default_workspace_keeps_missing_distinct_and_rejects_product_as_raw(self):
        os.environ.pop("ASKS_QUERY_ACCESS")
        page = self.root / "academic/wiki/papers/demo.md"
        page.parent.mkdir(parents=True)
        page.write_text("## Content\n\nSummary[^1]\n\n## Sources\n\n[^1]: academic/raw/absent.md#L2\n")
        address = "academic/wiki/papers/demo.md"
        data = self.action("read_section", page=address, section="Content")
        self.assertEqual(data["product_citation"]["sources"][0]["raw"]["status"], "missing")
        self.assertFalse(qa.execute("read_raw", {"locator": address + "#L3"})["ok"])
        self.assertFalse(self.cli("read-raw", address + "#L3")["ok"])

    def test_dsh_product_read_and_denied_raw(self):
        from dsh.guards.citation_guard import CitationGuard
        from dsh.harness import ToolExecution, ToolExecutionResult
        from dsh.tools import _qa_call
        guard = CitationGuard()
        for action, args in [("knowledge_read", {"unit_id": "edition:demo-1:E1"}),
                             ("read_raw", {"locator": self.rule["locator"]})]:
            result = ToolExecutionResult(content=_qa_call(action, args))
            guard.on_post_execute(ToolExecution(name=action, arguments=args, agent_id="test"), result)
        self.assertEqual(guard.read_sources, [])
        self.assertEqual(guard.check([self.product()["id"]]).status, "product_read")


if __name__ == "__main__":
    unittest.main()
