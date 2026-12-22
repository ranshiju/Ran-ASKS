"""Isolated end-to-end tests for reviewed spans. No external sources or services."""
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import artifact_usage
import claim_attribution as ca
from dsh.guards.citation_guard import CitationGuard
import knowledge_store as ks
import public_knowledge as pk
import query_actions as qa
import query_orchestrate as qo
import wg


class Claims(unittest.TestCase):
    page = "academic/wiki/comparisons/methods.md"
    ku = "KU-" + "a" * 24

    def setUp(self):
        stack = self.stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(TemporaryDirectory())).resolve()
        self.policy = self.root / "policy.json"
        self.configure()
        stack.enter_context(patch.dict(os.environ, ASKS_QUERY_ACCESS=str(self.policy)))
        for module, attr in [(qa, "_REPO"), (qa.sl, "REPO"), (qa.wl, "REPO"), (wg, "REPO")]:
            stack.enter_context(patch.object(module, attr, self.root))
        self.target = self.root / self.page
        self.target.parent.mkdir(parents=True)
        self.target.write_text("---\ntitle: Demo\ntype: comparison\nstatus: current\n---\n"
                               "## Content\n### Models\nA needs x.\nB needs y.\n"
                               "### Discussion\nThese may differ.\n### Other\nUnreviewed.\n")
        self.facts = {}
        for key in ("a", "b"):
            page = f"academic/wiki/papers/{key}.md"
            p = self.root / page
            p.parent.mkdir(exist_ok=True)
            p.write_text(f"---\ntitle: Paper {key}\ntype: paper-summary\nstatus: current\n"
                         f"authors: [Author]\ndate: 2020\nsources: [academic/raw/{key}.md]\n---\n"
                         f"## Content\n### Method\nStudy {key}.\n### Aside\nUnaffected.\n")
            c = qa.read_wiki_data(page, "method")["product_citation"]
            self.facts[key] = {c["address"]: c["id"]}
        self.a = self.root / "academic/wiki/papers/a.md"
        self.patch = {
            "first": dict(role="reported", excerpt="A needs x.", papers=self.facts["a"]),
            "second": dict(role="reported", excerpt="B needs y.", papers=self.facts["b"]),
            "joint": dict(role="synthesis", excerpt="These may differ.", papers={**self.facts["a"], **self.facts["b"]})}

    def configure(self, workspace=True, **raw):
        self.policy.write_text(json.dumps(dict(schema="query-access-v1", scope="test",
                                               workspace_products=workspace, raw=raw)))

    def cli(self, action, target, delta=None, digest=None):
        out = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(delta))), redirect_stdout(out):
            wg.main(["knowledge", "attribution-" + action, target] +
                    (["--reviewed-sha256", digest] if digest else []))
        return json.loads(out.getvalue())

    def apply(self, target, delta):
        plan = self.cli("plan", target, delta)
        self.assertTrue(plan["ok"], plan)
        done = self.cli("apply", target, delta, plan["result"]["reviewed_sha256"])
        self.assertTrue(done["ok"], done)
        return done["result"]

    def read(self, section="content"):
        return qa.read_wiki_data(self.page, section)

    def ids(self, data):
        return {r["key"]: r.get("id") for r in data["claim_attribution"]["items"]}

    def test_no_raw_or_graph_and_scoped_receipts(self):
        with patch.object(qa.evidence.Access, "_snapshot", side_effect=AssertionError("Raw")), \
                patch.object(qa, "_connect", side_effect=AssertionError("Graph")):
            self.assertNotIn("product_citation", self.read())
            self.apply(self.page, self.patch)
            with patch.object(ca, "_paper", wraps=ca._paper) as lookup:
                data = self.read()
                self.assertEqual(lookup.call_count, 2)
            ids = self.ids(data)
            self.assertEqual(len(set(ids.values())), 3)
            self.assertNotIn(None, ids.values())
            self.assertNotIn("product_citation", data)
            self.assertEqual(self.ids(self.read("discussion")), {"joint": ids["joint"]})
            self.assertNotIn("claim_attribution", self.read("other"))
            self.assertNotIn("A needs", ca._path(self.root, self.page).read_text())
            self.assertEqual(data["raw_citations"], [])
            products = qa.evidence.products_from_read("wiki_context", {"wiki": data})
            self.assertEqual(len(products), 3)
            joint = next(c for c in products if c["id"] == ids["joint"])
            self.assertEqual(joint["excerpt"], "These may differ.")
            self.assertEqual(joint["role"], "synthesis")
            self.assertEqual(len(joint["sources"]), 2)
            self.assertTrue(all(s["bibliography"]["authors"] == ["Author"] for s in joint["sources"]))

    def test_change_review_rebind_and_removal(self):
        self.apply(self.page, self.patch)
        before = self.ids(self.read())
        self.a.write_text(self.a.read_text().replace("Unaffected", "Unrelated"))
        self.assertEqual(self.ids(self.read()), before)
        self.a.write_text(self.a.read_text().replace("Study a", "Revised"))
        stale = self.read()
        self.assertEqual(self.ids(stale), dict(first=None, second=before["second"], joint=None))
        self.assertEqual([p["id"] for p in qa.evidence.products_from_read("read_section", stale)], [before["second"]])
        self.assertFalse(self.cli("plan", self.page, self.patch)["ok"])
        updated = qa.read_wiki_data("academic/wiki/papers/a.md", "method")["product_citation"]
        self.apply(self.page, {"first": dict(self.patch["first"], papers={updated["address"]: updated["id"]})})
        new_ids = self.ids(self.read())
        self.assertTrue(new_ids["first"])
        self.assertNotEqual(new_ids["first"], before["first"])
        self.assertIsNone(new_ids["joint"])
        self.apply(self.page, {"joint": None})
        self.assertNotIn("joint", self.ids(self.read()))
        self.a.unlink()
        self.assertEqual(self.ids(self.read()), dict(first=None, second=before["second"]))

    def test_controlled_mixed_access_and_revocation(self):
        import hashlib
        self.apply(self.page, self.patch)
        baseline = self.ids(self.read())
        raw = self.root / "academic/raw/a.md"
        raw.parent.mkdir()
        raw.write_text("approved\nother\n")
        rule = dict(locator="academic/raw/a.md#L1-L1", sha256=hashlib.sha256(raw.read_bytes()).hexdigest())
        for status in ("available", "version_mismatch", "restricted"):
            self.configure(**{"academic/raw/a.md": rule if status != "restricted" else "restricted"})
            data = self.read()
            self.assertEqual(self.ids(data), baseline)
            papers = {p["address"]: p for p in data["claim_attribution"]["papers"].values()}
            self.assertEqual(papers[next(iter(self.facts["a"]))]["sources"][0]["raw"]["status"], status)
            self.assertEqual(papers[next(iter(self.facts["b"]))]["sources"][0]["raw"]["status"], "restricted")
            raw.write_text("changed\n")
        self.configure(workspace=False)
        self.assertFalse(self.cli("check", self.page)["ok"])
        self.assertFalse(self.cli("plan", self.page, self.patch)["ok"])
        self.assertFalse(qa.execute("read_section", dict(page=self.page, section="content"))["ok"])

    def test_cas_and_guard(self):
        p = self.cli("plan", self.page, self.patch)["result"]
        self.assertFalse(ca._path(self.root, self.page).exists())
        self.assertFalse(self.cli("apply", self.page, self.patch, "f" * 64)["ok"])
        self.apply(self.page, {"first": self.patch["first"]})
        self.assertFalse(self.cli("apply", self.page, self.patch, p["reviewed_sha256"])["ok"])
        data = self.read()
        cid = self.ids(data)["first"]
        guard = CitationGuard()
        text = json.dumps(data)
        self.assertEqual(artifact_usage.for_action("read_section", content=text)["role"], "knowledge")
        self.assertEqual(qa.evidence.products_from_read("hybrid_recall", data), [])
        result = dict(action="read_section", ok=True, text=text)
        session = SimpleNamespace(retained_results=[result])
        self.assertIn(cid, qo._product_catalog(session))
        result["ok"] = False
        self.assertFalse(qo._product_catalog(session))
        ctx = SimpleNamespace(name="read_section")
        guard.on_post_execute(ctx, SimpleNamespace(content=text, is_error=True))
        self.assertFalse(guard.check([cid]).ok)
        guard.on_post_execute(ctx, SimpleNamespace(content=text, is_error=False))
        self.assertEqual(guard.check([cid]).status, "product_read")
        self.assertFalse(guard.read_sources)
        self.assertFalse(guard.check(list(self.facts["a"].values())).ok)
        tampered = deepcopy(data)
        papers = tampered["claim_attribution"]["papers"]
        papers[next(iter(papers))]["bibliography"]["title"] = "Different"
        self.assertFalse(qa.evidence.products_from_read("read_section", tampered))
        data["text"] = data["text"].replace("needs", "lacks")
        self.assertEqual(qa.evidence.products_from_read("read_section", data), [])

    def test_dependency_compare_and_swap_and_atomic_failure(self):
        delta = {"first": self.patch["first"]}
        plan = self.cli("plan", self.page, delta)["result"]
        self.target.write_text(self.target.read_text().replace("Unreviewed", "Different"))
        self.assertFalse(self.cli("apply", self.page, delta, plan["reviewed_sha256"])["ok"])
        self.apply(self.page, delta)
        self.assertFalse(self.cli("plan", self.page, {"duplicate": delta["first"]})["ok"])
        add = {"second": self.patch["second"]}
        digest = self.cli("plan", self.page, add)["result"]["reviewed_sha256"]
        with patch.object(ks.os, "replace", side_effect=OSError("interrupted")):
            self.assertFalse(self.cli("apply", self.page, add, digest)["ok"])
        self.assertEqual(set(self.ids(self.read())), {"first"})
        self.a.write_text(self.a.read_text().replace("### Aside", "### Method"))
        self.assertIsNone(self.ids(self.read())["first"])

    def test_target_and_input_safety(self):
        for target in ["private/wiki/comparisons/x.md", "academic/wiki/comparisons/../x.md",
                       "academic/wiki/papers/a.md", "Q-test"]:
            self.assertFalse(self.cli("plan", target, self.patch)["ok"])
        with self.assertRaises(ValueError):
            ca.parse_json('{"x": 1, "x": 2}')
        for changes in (dict(papers={"private/wiki/papers/q.md#method": "K-" + "0" * 24}),
                        dict(role="synthesis"), dict(excerpt="needs"), dict(role="verified"),
                        dict(excerpt="Other"), dict(excerpt=""), dict(papers={})):
            self.assertFalse(self.cli("plan", self.page, {"first": dict(self.patch["first"], **changes)})["ok"])
        self.apply(self.page, self.patch)
        path = ca._path(self.root, self.page)
        saved = path.read_bytes()
        self.a.unlink()
        self.a.symlink_to(self.root / "academic/wiki/papers/b.md")
        self.assertIsNone(self.ids(self.read())["first"])
        path.write_text("{}")
        self.assertEqual(self.read()["claim_attribution"]["status"], "needs_review")
        path.unlink()
        path.symlink_to(self.target)
        self.assertFalse(self.cli("plan", self.page, self.patch)["ok"])
        path.unlink()
        path.write_bytes(saved)
        self.target.write_text(self.target.read_text().replace("B needs y.", "B needs y.\nB needs y."))
        self.assertIsNone(self.ids(self.read())["second"])

    def impact(self, *pages):
        args = ["knowledge", "attribution-impact", pages[0]]
        for page in pages[1:]:
            args.extend(("--paper", page))
        out = io.StringIO()
        with patch("sys.stdin", None), redirect_stdout(out):
            wg.main(args)
        return json.loads(out.getvalue())

    def test_reverse_lookup_does_not_read_targets_or_originals(self):
        self.apply(self.page, self.patch)
        review = self.page.replace("/comparisons/", "/reviews/")
        (self.root / review).parent.mkdir()
        (self.root / review).write_text(self.target.read_text().replace("type: comparison", "type: review"))
        self.apply(review, self.patch)
        a = "academic/wiki/papers/a.md"
        b = "academic/wiki/papers/b.md"
        before = {p: p.read_bytes() for p in (self.root / ca.DIRECTORY).iterdir()}
        self.target.unlink()
        (self.root / review).unlink()
        self.a.write_text(self.a.read_text().replace("Study a", "Revised"))
        with patch.object(qa.evidence.Access, "references", side_effect=AssertionError("raw status")), \
                patch.object(qa, "read_wiki_data", side_effect=AssertionError("target")), \
                patch.object(ks, "read", side_effect=AssertionError("KU")), \
                patch.object(qa.wl, "parse_wiki_text", wraps=qa.wl.parse_wiki_text) as parser:
            result = self.impact(a, a, b)["result"]
            self.assertTrue(result["complete"])
            self.assertEqual(parser.call_count, 2)
            self.assertEqual(result["matched_claims"], 6)
            self.assertEqual(result["needs_review"], 4)
            self.assertEqual(result["review_targets"], [self.page, review])
            self.assertEqual({i["key"] for i in result["items"] if i["issues"]}, {"first", "joint"})
            self.assertFalse(qa.evidence.products_from_read("read_section", result))
            self.assertNotIn("K-", json.dumps(result))
            self.assertEqual(self.impact(a)["result"]["matched_claims"], 4)
            parser.reset_mock()
            other = self.impact("academic/wiki/papers/another.md")["result"]
            self.assertEqual(other["matched_claims"], 0)
            parser.assert_not_called()
        self.assertEqual(before, {p: p.read_bytes() for p in (self.root / ca.DIRECTORY).iterdir()})

    def test_reverse_lookup_respects_exact_section_and_distinct_versions(self):
        a = "academic/wiki/papers/a.md"
        c = qa.read_wiki_data(a, "aside")["product_citation"]
        delta = deepcopy(self.patch)
        delta["joint"]["papers"] = {c["address"]: c["id"], **self.facts["b"]}
        self.apply(self.page, delta)
        self.a.write_text(self.a.read_text().replace("Unaffected", "New wording"))
        with patch.object(qa.wl, "parse_wiki_text", wraps=qa.wl.parse_wiki_text) as parser:
            result = self.impact(a)["result"]
            self.assertEqual(parser.call_count, 1)
        self.assertEqual(result["sections_checked"], 2)
        self.assertEqual([r["key"] for r in result["items"] if r["issues"]], ["joint"])
        self.assertEqual(self.ids(self.read())["joint"], None)
        self.a.write_text(self.a.read_text().replace("Paper a", "Different paper title"))
        self.assertEqual(self.impact(a)["result"]["needs_review"], 2)
        self.a.unlink()
        self.assertTrue(all(i["issues"][0]["reason"] == "paper_unavailable" for i in self.impact(a)["result"]["items"]))
        self.a.symlink_to(self.root / "academic/wiki/papers/b.md")
        self.assertTrue(all(i["issues"][0]["reason"] == "paper_unavailable" for i in self.impact(a)["result"]["items"]))

    def test_reverse_lookup_rejects_unsafe_or_partial_inputs(self):
        a = "academic/wiki/papers/a.md"
        self.assertEqual(self.impact(a)["result"]["registrations_checked"], 0)
        self.assertFalse((self.root / ca.DIRECTORY).exists())
        self.apply(self.page, self.patch)
        for bad in ("private/wiki/papers/a.md", "academic/wiki/papers/../a.md", self.page, a + "#method"):
            self.assertFalse(self.impact(bad)["ok"])
        directory = self.root / ca.DIRECTORY
        (directory / "broken.json").write_text("{")
        (directory / "wrong.json").write_bytes(ca._path(self.root, self.page).read_bytes())
        (directory / "link.json").symlink_to(self.policy)
        output = self.impact(a)
        self.assertEqual(output["status"], "partial")
        self.assertFalse(output["result"]["complete"])
        self.assertEqual(len(output["result"]["errors"]), 3)
        self.assertEqual(output["result"]["matched_claims"], 2)
        self.configure(workspace=False)
        with patch.object(Path, "iterdir", side_effect=AssertionError("unauthorized directory probe")):
            self.assertFalse(self.impact(a)["ok"])

    def edit(self, selectors):
        draft = pk.claim_draft(selectors, self.root)
        data = draft["selection"]
        data.update(edition="local-test", title="Local trial", rights="Internal review only")
        for w in data["works"]:
            w.update(version="2020", venue="Test journal")
        for i, entry in enumerate(data["entries"]):
            entry.update(title="Method " + str(i), body="Scope of the new explanation " + str(i))
        return draft

    def test_edition_claims_checked_again_at_build_and_offline(self):
        self.apply(self.page, self.patch)
        with patch.object(qa.evidence.Access, "references", side_effect=AssertionError("raw")), \
                patch.object(qa, "_connect", side_effect=AssertionError("graph")), \
                patch.object(qa.wl, "parse_wiki_text", wraps=qa.wl.parse_wiki_text) as parser:
            draft = self.edit([self.page + "::" + k for k in self.patch])
            self.assertEqual(parser.call_count, 3)  # One target and two shared papers.
        data, digest = pk.check_claims(draft, self.root)
        self.assertEqual([e["role"] for e in data["entries"]], ["summary", "summary", "synthesis"])
        self.assertEqual([len(e["citations"]) for e in data["entries"]], [1, 1, 2])
        out = self.root / "standalone"
        pk.build_claims(draft, out, digest, self.root)
        self.assertEqual(pk.load_edition(out), data)
        for f in out.iterdir():
            for token in ("A needs x", "academic/", "bindings", "selector", "These may differ."):
                self.assertNotIn(token, f.read_text())
        self.a.write_text(self.a.read_text().replace("Study a", "Revised a"))
        with self.assertRaisesRegex(ValueError, "needs review"):
            pk.build_claims(draft, self.root / "stale", digest, self.root)
        self.assertFalse((self.root / "stale").exists())
        self.assertEqual(pk.load_edition(out), data)
        self.edit([self.page + "::second"])

    def test_edited_inner_selection_cannot_skip_dependency_review(self):
        self.apply(self.page, self.patch)
        draft = self.edit([self.page + "::joint"])
        inner = draft["selection"]
        self.assertEqual(inner["schema"], pk.LOCAL_SELECTION)
        output = self.root / "unreviewed"
        with self.assertRaisesRegex(ValueError, "complete draft"):
            pk.build(inner, output, pk.digest(pk.encode(inner)))
        self.assertFalse(output.exists())
        data, reviewed = pk.check_claims(draft, self.root)
        self.assertEqual(data["schema"], pk.V2)
        self.assertEqual(inner["schema"], pk.LOCAL_SELECTION)
        legacy = deepcopy(draft)
        legacy["selection"]["schema"] = pk.V2
        self.assertEqual(pk.check_claims(legacy, self.root)[0], data)
        item = next(iter(draft["bindings"].values()))
        for secret in (item["binding"], next(iter(self.facts["a"].values())) + "的解读"):
            modified = deepcopy(draft)
            modified["selection"]["entries"][0]["body"] = secret
            with self.assertRaises(ValueError):
                pk.build_claims(modified, output, reviewed, self.root)
        self.assertFalse(output.exists())

    def test_edition_rejects_mismatches_and_editorial_leaks(self):
        self.apply(self.page, self.patch)
        selectors = [self.page + "::" + key for key in self.patch]
        blank = pk.claim_draft(selectors, self.root)
        self.assertTrue(all(not e["body"] for e in blank["selection"]["entries"]))
        with self.assertRaises(ValueError):
            pk.check_claims(blank, self.root)
        draft = self.edit(selectors)
        _, digest = pk.check_claims(draft, self.root)
        for field in ("role", "citations", "works", "receipt", "binding", "identifier"):
            edited = deepcopy(draft)
            data = edited["selection"]
            a, b, joint = data["entries"]
            if field == "role":
                joint["role"] = "author_claim"
            elif field == "citations":
                a["citations"], b["citations"] = b["citations"], a["citations"]
            elif field == "works":
                data["works"][0]["title"] = "Different paper"
            elif field == "receipt":
                a["body"] = next(iter(self.facts["a"].values()))
            elif field == "identifier":
                joint["id"] = "unknown"
            else:
                edited["bindings"][joint["id"]]["excerpt"] = "Modified text"
            with self.subTest(field=field), self.assertRaises(ValueError):
                pk.check_claims(edited, self.root)
        draft["selection"]["entries"][0]["body"] += " Another clause."
        with self.assertRaisesRegex(ValueError, "digest"):
            pk.build_claims(draft, self.root / "stale", digest, self.root)
        for bad in (["private/wiki/reviews/a.md::first"], [self.page + "::unknown"], selectors * 2):
            with self.assertRaises(ValueError):
                pk.claim_draft(bad, self.root)
        self.configure(workspace=False)
        with patch.object(ca, "_load", side_effect=AssertionError("unauthorized read")), self.assertRaises(ValueError):
            pk.claim_draft(selectors, self.root)

    def test_edition_ku_draft_retains_limits_without_copying_private_notes(self):
        record = dict(schema="knowledge-unit-v1", id=self.ku, origin_kind="synthesis",
                      statement="A needs x.\nB needs y.\nThese may differ.", title="Question",
                      kind="statement", status="draft", claim_mode="interpretation", revision=3,
                      evidence=[dict(locator="academic/raw/a.md#L1-L2")], unresolved=["internal caveat"])
        path = ks.unit_path(self.root, self.ku)
        path.parent.mkdir(parents=True)
        path.write_text(ks.render(record))
        self.apply(self.ku, self.patch)
        draft = self.edit([self.ku + "::joint"])
        public, reviewed = pk.check_claims(draft, self.root)
        body = public["entries"][0]["body"]
        self.assertIn("草稿", body)
        self.assertIn("未核实", body)
        self.assertNotIn("internal caveat", str(public))
        path.write_text(ks.render(dict(record, revision=4)))
        with self.assertRaises(ValueError):
            pk.build_claims(draft, self.root / "old", reviewed, self.root)

    def test_ku_condition_and_review_page(self):
        review = self.page.replace("/comparisons/", "/reviews/")
        (self.root / review).parent.mkdir()
        (self.root / review).write_text(self.target.read_text().replace("type: comparison", "type: review"))
        self.apply(review, self.patch)
        self.assertEqual(len(self.ids(qa.read_wiki_data(review, "models"))), 2)
        record = dict(schema="knowledge-unit-v1", id=self.ku, origin_kind="synthesis",
                      statement="A needs x.\nB needs y.\nThese may differ.", title="Question",
                      kind="statement", status="draft", claim_mode="interpretation", revision=3,
                      evidence=[dict(locator="academic/raw/a.md#L1-L2")], unresolved=["bounds"])
        path = ks.unit_path(self.root, self.ku)
        path.parent.mkdir(parents=True)
        path.write_text(ks.render(record))
        self.apply(self.ku, self.patch)
        def read():
            return json.loads(qa.knowledge_read(self.ku)[0])
        data = read()
        self.assertEqual(len(qa.evidence.products_from_read("knowledge_read", data)), 4)
        self.assertEqual(data["unresolved"], ["bounds"])
        before = self.ids(data)
        self.a.write_text(self.a.read_text().replace("Paper a", "Changed"))
        self.assertEqual(self.ids(read()), dict(first=None, second=before["second"], joint=None))
        path.write_text(ks.render(dict(record, unresolved=["new condition"])))
        self.assertEqual(list(self.ids(read()).values()), [None] * 3)
        path.write_text(ks.render(dict(record, status="rejected")))
        self.assertNotIn("claim_attribution", read())
        self.assertFalse(self.cli("check", self.ku)["ok"])


if __name__ == "__main__":
    unittest.main()
