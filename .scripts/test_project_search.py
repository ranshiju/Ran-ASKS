"""Offline project discovery regressions. All inputs and caches are synthetic."""

import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import project_search as ps
import query_actions as qa
import query_orchestrate as qo


class ProjectIndex(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        d = Path(temp.name)
        self.root = d / "projects"
        self.a = self.root / "申报" / "高效计算"
        self.b = self.root / "申报" / "材料探索"
        for path in (self.a, self.b):
            path.mkdir(parents=True)
        ctx = patch.multiple(ps, ROOT=self.root, CACHE=d / "cache")
        ctx.start()
        self.addCleanup(ctx.stop)
        self.src = self.a / "讨论.md"
        self.src.write_text("甲大学牵头，乙大学参与。\n林海负责量子计算。\n初稿名称：张量求解器")
        (self.b / "方案.txt").write_text("乙大学合作，研究量子计算。")

    def card(self):
        digest = hashlib.sha256(self.src.read_bytes()).hexdigest()
        fields = [
            {"name": n, "value": v, "source": "讨论.md", "sha256": digest}
            for n, v in [("lead", "甲大学"), ("draft_title", "张量求解器")]
        ]
        (self.a / ps.CARD).write_text(
            json.dumps({"aliases": ["压缩代号"], "fields": fields}, ensure_ascii=False)
        )

    def test_group_filter_and_version(self):
        self.card()
        r = ps.search("量子计算", lead="乙大学")
        self.assertEqual([x["project"] for x in r["candidates"]], ["projects/申报/材料探索"])
        self.assertEqual(r["excluded"][0]["lead"], ["甲大学"])
        self.assertEqual(r["candidates"][0]["lead_status"], "unknown")
        a = ps.search("压缩代号", lead="甲大学")["candidates"][0]
        self.assertEqual(a["lead_status"], "match")
        self.assertEqual(a["fields"][1]["name"], "draft_title")
        ref = a["fields"][1]["read_input"]["ref"]
        self.assertIn("张量求解器", ps.read(ref)["text"])
        self.src.write_text("新版本，乙大学牵头。")
        with self.assertRaisesRegex(ValueError, "stale"):
            ps.read(ref)
        r = ps.search("压缩代号", lead="乙大学")
        self.assertEqual(r["candidates"][0]["fields"], [])
        self.assertTrue(r["warnings"])

    def test_incremental_rename_delete_permissions(self):
        self.assertEqual(ps.search("林海")["index"]["changed"], 2)
        with patch.object(ps, "_bytes", side_effect=AssertionError("unchanged file re-read")):
            self.assertEqual(ps.search("林海")["index"]["changed"], 0)
        new = self.src.rename(self.b / "交接.md")
        r = ps.search("林海")
        self.assertEqual((r["index"]["changed"], r["index"]["removed"]), (1, 1))
        self.assertEqual(r["candidates"][0]["project"], "projects/申报/材料探索")
        ref = r["candidates"][0]["matches"][0]["read_input"]["ref"]
        new.chmod(0)
        with self.assertRaises((OSError, ValueError)):
            ps.read(ref)
        self.assertFalse(ps.search("林海")["candidates"])
        new.chmod(0o600)
        self.assertTrue(ps.search("林海")["candidates"])
        new.unlink()
        self.assertFalse(ps.search("林海")["candidates"])

    def test_no_escape_or_restricted_cache(self):
        outside = self.root.parent / "outside.md"
        outside.write_text("敏感内容")
        (self.a / "link.md").symlink_to(outside)
        (self.a / "loop").symlink_to(self.root)
        for sub in ("private", "raw", "temp", ".hidden"):
            (self.a / sub).mkdir()
            (self.a / sub / "secret.md").write_text("敏感内容")
        self.assertFalse(ps.search("敏感")["candidates"])
        with self.assertRaises(ValueError):
            ps.search("测试", scope="../")
        with self.assertRaises(ValueError):
            ps.read("../outside.md")
        with patch.object(ps.query_evidence, "current", return_value=SimpleNamespace(limited=True)):
            with self.assertRaisesRegex(ValueError, "restricted"):
                ps.search("林海")
            with self.assertRaisesRegex(ValueError, "restricted"):
                ps.read("untrusted")
        self.assertFalse(qa.execute("project_search", {"query": "林海"}, subproject="private")["ok"])

    def test_office_and_legacy(self):
        for name, entry in (("答辩.pptx", "ppt/slides/slide4.xml"), ("协议.docx", "word/document.xml")):
            with zipfile.ZipFile(self.b / name, "w") as z:
                z.writestr(entry, "<doc><p><r><t>多体</t></r><r><t>物理</t></r></p></doc>")
        (self.a / "历史档案.doc").write_bytes(b"legacy")
        self.assertEqual(ps.search("历史档案")["index"]["coverage"]["legacy_path_only"], 1)
        matches = ps.search("多体物理")["candidates"][0]["matches"]
        self.assertEqual(len(matches), 2)
        self.assertEqual({ps.read(**x["read_input"])["location"] for x in matches}, {"p1", "slide4-p1"})
        self.assertFalse(ps.search("多体", scope="申报/高效计算")["candidates"])

    def test_api_dispatch(self):
        result = qa.execute("project_search", {"query": "林海"})
        self.assertTrue(result["ok"], result.get("error"))
        self.assertIn("project_search", qo.STAGE_ACTIONS["start"])
        self.assertNotIn("project_read", qo.STAGE_ACTIONS["start"])
        session = qo.QuerySession(query="林海", stage="evidence", token_budget=10000)
        qo._remember_read_options(session, result["text"])
        self.assertTrue(session.read_options)
        option = next(iter(session.read_options.values()))
        self.assertEqual(option["action"], "project_read")
        read = qa.execute(option["action"], option["input"])
        self.assertIn("林海", read["text"])
        self.assertNotEqual(result["usage"], read["usage"])


if __name__ == "__main__":
    unittest.main()
