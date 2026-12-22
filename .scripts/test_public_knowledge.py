"""Non-production fixtures for independent knowledge editions."""
from copy import deepcopy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

import public_knowledge as pk

def selection():
    return dict(schema=pk.SCHEMA, edition="demo-1", title="Methods", rights="Synthetic examples",
                works=[dict(id="L1", authors=["A. Reader"], title="First study", venue="Notes",
                            year="2021", version="version 2", doi="", arxiv="2101.12345v2"),
                       dict(id="L2", authors=["B. Reader"], title="Second study", venue="Journal",
                            year="2022", version="published", doi="10.1234/demo.2", arxiv="")],
                entries=[dict(id="E1", title="甲方法", body="只有条件甲成立。", topics=["算法"],
                              kind="statement", role="conjecture", citations=[dict(work="L1", location="图 3")]),
                         dict(id="E2", title="乙方法", body="Can two methods agree?", topics=["算法"],
                              kind="question", role="open", citations=[dict(work="L2", location="整篇")])])


class TestEditions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.dest = self.root / "edition"
        self.data = selection()
        self.approved = pk.describe(self.data)["sha256"]

    def build(self):
        return pk.build(self.data, self.dest, self.approved)

    def test_reader_without_repo_or_raw(self):
        self.build()
        for name in ("public_knowledge.py", "public_knowledge_reader.html"):
            shutil.copyfile(Path(__file__).with_name(name), self.root / name)
        for action, args, n in (("search", ["2101.12345v2"], 1), ("search", ["miss"], 0),
                                ("read", ["E1"], 1), ("compare", ["E1", "E2"], 2),
                                ("related", ["E2"], 1), ("search", ["算法 Reader"], 2)):
            raw = subprocess.check_output([sys.executable, "-I", "-S", "public_knowledge.py",
                                           action, "edition", *args], cwd=self.root)
            result = json.loads(raw)
            self.assertEqual(result["total"], n)
            self.assertEqual(result["raw_checked"], False)
            self.assertEqual(len(result["works"]), n)
        self.assertFalse(list(self.root.rglob("raw")))
        self.assertEqual(pk.load_edition(self.dest), self.data)

    def test_inventory_is_local_and_does_not_publish(self):
        papers = self.root / "academic/wiki/papers"
        papers.mkdir(parents=True)
        bundle = self.root / "academic/raw/references/first"
        bundle.mkdir(parents=True)
        (bundle / "paper.md").write_text("Title\nDOI: 10.1000/demo\n## References\nDOI: 10.2222/no\n")
        (bundle / "source.yaml").write_text("external_path: LOCALONLY\nbibliographic:\n  doi: 10.1111/other\n  year: '2021'\n")
        meta = "---\ntitle: Study\ntype: paper-summary\nstatus: current\ndate: 2022\nsources:\n- academic/raw/references/first/paper.md\n---\n"
        (papers / "a.md").write_text(meta)
        (papers / "b.md").write_text(meta.replace("first/", "missing/"))
        (papers / "c.md").write_text(meta.replace("first/", "../../private/"))
        (papers / "d.md").write_text(meta.replace("current", "deprecated"))
        report = pk.inventory(self.root)
        self.assertEqual(report["count"], 3)
        self.assertEqual(report["identified_candidates"], 1)
        for k in ("year_differs", "conflicting_doi", "invalid_source", "unresolved_source"):
            self.assertEqual(report["flags"][k], 1)
        self.assertNotIn("LOCALONLY", str(report))
        self.assertNotIn("10.2222", str(report))
        with self.assertRaises(ValueError):
            pk.validate(report)

    def test_draft_is_scoped_and_never_auto_approved(self):
        papers = self.root / "academic/wiki/papers"
        papers.mkdir(parents=True)
        meta = "---\ntitle: Study\ntype: paper-summary\nstatus: current\ndate: 2022\nauthors: [Researcher]\nvenue: Journal\n---\n"
        (papers / "a.md").write_text(meta + "## Navigation\nA summary.[^r1]\n## Sources\n[^r1]: raw/private\n")
        (papers / "b.md").write_text(meta + "## Navigation\nOTHER\n")
        candidate = pk.draft(["a"], self.root)
        self.assertEqual(candidate["selection"]["entries"][0]["body"], "A summary.")
        self.assertNotIn("OTHER", str(candidate))
        self.assertNotIn("raw/private", str(candidate))
        with self.assertRaises(ValueError):
            pk.draft(["../a"], self.root)
        with self.assertRaises(ValueError):
            pk.validate(candidate["selection"])

    def test_review_keeps_conditions_private_and_respects_product_access(self):
        papers = self.root / "academic/wiki/papers"
        papers.mkdir(parents=True)
        page = papers / "a.md"
        page.write_text("---\ntitle: Study\ntype: paper-summary\nstatus: current\ndate: 2022\n"
                        "authors: [Researcher]\nvenue: Journal\ndoi: 10.1234/demo\n"
                        "sources: [academic/raw/a/paper.md]\n---\n## Navigation\nOverview.[^1]\n"
                        "## Content\n### Cost\nOnly per step at fixed rank, Table 3.[^1]\n"
                        "## Sources\n[^1]: academic/raw/a/paper.md#L1\n")
        policy = self.root / "access.json"
        config = dict(schema="query-access-v1", scope="editor", workspace_products=True)
        policy.write_text(json.dumps(config))
        with patch.dict(os.environ, ASKS_QUERY_ACCESS=str(policy)), \
                patch.object(pk, "read_bytes", wraps=pk.read_bytes) as reads, \
                patch.object(Path, "resolve", autospec=True, side_effect=Path.resolve) as resolve:
            candidate = pk.draft(["a"], self.root)
            reads.assert_called_once_with(page)
            self.assertFalse(any("raw" in args[0].parts for args, _ in resolve.call_args_list))
            row = candidate["bindings"][0]
            self.assertIn("wiki_only", row["flags"])
            self.assertEqual(row["page_sha256"], pk.digest(page.read_bytes()))
            review = row["content_review"]
            self.assertEqual(review["status"], "included")
            self.assertIn("fixed rank, Table 3", review["text"])
            self.assertNotIn("## Sources", review["text"])
            self.assertEqual(review["read_input"]["page"], "academic/wiki/papers/a.md")
            selection = candidate["selection"]
            self.assertEqual(selection["works"][0]["doi"], "10.1234/demo")
            self.assertEqual(selection["entries"][0]["body"], "Overview.")
            self.assertNotIn("fixed rank", str(selection))
            self.assertNotIn("academic/", str(selection))
            self.assertNotIn("content_review", str(pk.inventory(self.root)))
            with self.assertRaisesRegex(ValueError, "restricted"):
                pk.draft(["a"], self.root, pdf=True)
            config["workspace_products"] = False
            policy.write_text(json.dumps(config))
            with self.assertRaisesRegex(ValueError, "restricted"):
                pk.draft(["a"], self.root)

    def test_editorial_context_never_silently_truncates_or_chooses_duplicate_content(self):
        for status, text in (("missing", "## Navigation\nIntro"),
                             ("empty", "## Content\n### Title\n"),
                             ("ambiguous", "## Content\nOne\n## Content\nTwo"),
                             ("read_required", "## Content\n" + "x" * 12001 + "\nOnly at fixed cost.")):
            with self.subTest(status=status):
                _, review = pk._editorial_context("a", text)
                self.assertEqual(review["status"], status)
                self.assertNotIn("text", review)
                if status == "read_required":
                    self.assertEqual(review["read_input"]["section"], "content")

    def test_forbidden_fields_and_unsafe_text(self):
        for value in ("academic/raw/file.md", "private/notes", "synology://abc", "admin/a", "/home/example",
                      "![image](x)", "a@host.test", "</script><script>1", "file:///tmp/x", "#L88"):
            bad = deepcopy(self.data)
            bad["entries"][0]["body"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                pk.validate(bad)
        for field in ("source_mentions", "original_question", "evidence", "auth_token", "source_path"):
            bad = deepcopy(self.data)
            bad["entries"][0][field] = "private"
            with self.assertRaises(ValueError):
                pk.validate(bad)
        with self.assertRaises(ValueError):
            pk.decode(b'{"nested":{"id":1,"id":2}}')

    def test_citation_integrity(self):
        for fn in (lambda x: x["entries"][0].update(citations=[]),
                   lambda x: x["entries"][0]["citations"][0].update(work="missing"),
                   lambda x: x["entries"][0].update(id="E2"),
                   lambda x: x["works"][0].update(authors=[]),
                   lambda x: x["works"][0].update(doi="10.1234/demo.2"),
                   lambda x: x["works"][0].update(version=""),
                   lambda x: x.update(rights=""), lambda x: x["entries"].pop()):
            bad = deepcopy(self.data)
            fn(bad)
            with self.assertRaises(ValueError):
                pk.validate(bad)
        with self.assertRaises(ValueError):
            pk.query(self.data, "read", ["missing"])

    def test_export_local_identifiers_and_paths_are_not_public_fields(self):
        for value in (r"academic\wiki\papers\notes.md", r"C:\research\a.md",
                      "来源S-" + "a" * 24, "P-" + "c" * 24 + "的版本",
                      "内部Ｋ－" + "0" * 24, "来源academic/raw/work.pdf"):
            with self.subTest(value=value):
                data = deepcopy(self.data)
                data["entries"][0]["body"] = value
                with self.assertRaises(ValueError):
                    pk.build(data, self.dest, pk.digest(pk.encode(data)))
                self.assertFalse(self.dest.exists())
        data = deepcopy(self.data)
        data["entries"][0]["body"] = "Reference:\nThe conventional K-12 example."
        self.assertEqual(pk.validate_export(data), data)

    def test_changed_input_and_immutable_build(self):
        self.data["entries"][0]["body"] += "edited"
        with self.assertRaises(ValueError):
            self.build()
        self.assertFalse(self.dest.exists())
        self.data = selection()
        self.build()
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(set(p.name for p in self.dest.iterdir()), pk.FILES)
        self.assertEqual(pk.load_edition(self.dest), self.data)
        with self.assertRaises(ValueError):
            pk.build(self.data, self.root / "raw/demo", self.approved)
        self.assertFalse((self.root / "raw").exists())

    def test_modified_files_and_symlinks(self):
        self.build()
        for name in pk.FILES | {"log.txt"}:
            path = self.dest / name
            old = path.read_bytes() if path.exists() else None
            path.write_bytes(b"interference")
            with self.assertRaises(ValueError):
                pk.load_edition(self.dest)
            if old:
                path.write_bytes(old)
            else:
                path.unlink()
        path = self.dest / "library.json"
        path.rename(self.root / "elsewhere")
        path.symlink_to(self.root / "elsewhere")
        with self.assertRaises(ValueError):
            pk.load_edition(self.dest)

    def extended(self):
        data = selection()
        data.update(schema=pk.V2, questions=[{"entry": "E1", "question": "甲方法是什么？"}],
                    relations=[dict(entry="E1", predicate="核心方法", concept="MPS"),
                               dict(entry="E2", predicate="对比方法", concept="MPS")])
        return data

    def test_strict_question_coverage(self):
        data = pk.validate(self.extended())
        hit = pk.query(data, "ask", ["甲方法是什么?"])
        self.assertEqual(hit["answer_status"], "answered")
        self.assertEqual(hit["answer"], data["entries"][0]["body"])
        self.assertEqual(hit["works"][0]["id"], "L1")
        self.assertFalse(hit["raw_checked"])
        for term, state in [("甲方法是否没有条件", "related_only"), ("zxzz", "not_covered")]:
            response = pk.query(data, "ask", [term])
            self.assertIsNone(response["answer"])
            self.assertEqual(response["answer_status"], state)
        concept = pk.query(data, "concept", ["mps"])
        self.assertEqual([r["predicate"] for r in concept["relations"]], ["核心方法", "对比方法"])
        self.assertEqual(len(concept["works"]), 2)

    def test_reject_dangling_and_ambiguous_answers(self):
        for group, key, value in [("questions", "entry", "E2"), ("questions", "entry", "absent"),
                                  ("relations", "predicate", "证明"), ("relations", "entry", "removed"),
                                  ("relations", "concept", "private/file")]:
            data = self.extended()
            data[group][0][key] = value
            with self.assertRaises(ValueError):
                pk.validate(data)
        data = self.extended()
        data["questions"].append({"entry": "E1", "question": "甲方法是什么?"})
        with self.assertRaises(ValueError):
            pk.validate(data)

    def test_isolated_v2(self):
        data = self.extended()
        pk.build(data, self.dest, pk.describe(data)["sha256"])
        for name in ("public_knowledge.py", "public_knowledge_reader.html", "public_knowledge_explore.js"):
            shutil.copyfile(Path(__file__).with_name(name), self.root / name)
        out = subprocess.check_output([sys.executable, "-I", "-S", "public_knowledge.py", "ask",
                                       "edition", "甲方法是什么"], cwd=self.root)
        self.assertEqual(json.loads(out)["answer_status"], "answered")
        self.assertIn("知识问答", (self.dest / "index.html").read_text())

    def test_pdf_candidates_and_reference_boundary(self):
        page = ("arXiv:2401.12345v3  [cs.AI]  11 May 2024\nDOI: 10.1000/example\n"
                "See also DOI: 10.1234/other\nReferences\nhttps://doi.org/10.1234/no")
        ids = pk.first_page_ids(page, {"subject": "DOI: 10.1000/meta", "title": "10.1234/no"})
        self.assertEqual({i[1] for i in ids}, {"2401.12345v3", "10.1000/example", "10.1000/meta"})
        self.assertEqual(pk.first_page_ids("Related articles\nDOI: 10.1234/other", {}), [])

    def test_local_server_is_memory_only(self):
        self.build()
        with pk.preview_server(pk.load_edition(self.dest), 0) as server:
            self.assertEqual(server.server_address[0], "127.0.0.1")
            th = threading.Thread(target=server.serve_forever, daemon=True)
            th.start()
            try:
                self.dest.rename(self.root / "detached")
                url = "http://127.0.0.1:" + str(server.server_port)
                with urlopen(url + "/api/compare?id=E1&id=E2", timeout=3) as res:
                    self.assertEqual(json.load(res)["total"], 2)
                with urlopen(url + "/api/search?q=10.1234", timeout=3) as res:
                    self.assertEqual(json.load(res)["works"][0]["id"], "L2")
                for path in ("/api/read?id=missing", "/api/read", "/other", "/../elsewhere"):
                    with self.assertRaises(HTTPError):
                        urlopen(url + path, timeout=3)
            finally:
                server.shutdown()
                th.join()


if __name__ == "__main__":
    unittest.main()
