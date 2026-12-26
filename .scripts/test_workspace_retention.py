"""Synthetic fixtures. Real Trash is never called by tests."""

import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import workspace_retention as wr


class RetentionTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        root = Path(td.name).resolve() / "work"
        self.trash = Path(td.name).resolve() / "trash"
        ctx = patch.multiple(wr, ROOT=root, HOME=Path(td.name).resolve() / "receipts")
        ctx.start()
        self.addCleanup(ctx.stop)
        self.target = "temp/render/a.pdf"
        self.keep = "projects/A/outputs/a.pdf"
        self.note = "projects/A/final.md"
        for key in [self.target, self.keep, self.note]:
            p = root / key
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b"done" if key == self.note else b"export")
        wr.HOME.mkdir(mode=0o700)

    def plan(self):
        return wr.plan([(self.target, self.keep)], self.note, "closed")["plan"]

    def mature(self):
        data = wr.load_plan(self.plan())
        data["created"] = (datetime.now(UTC) - timedelta(days=31)).isoformat()
        ident = wr.digest(data)
        wr.write("plan-" + ident + ".json", data)
        return ident

    def test_inventory(self):
        first = wr.scan(1)
        self.assertEqual(first["duplicate_extra_bytes"], 6)
        self.assertEqual(wr.scan(1)["new_hashes"], 0)
        (wr.ROOT / self.keep).write_bytes(b"update")
        self.assertEqual(wr.scan(1)["duplicate_groups"], 0)

    def test_observation_and_tamper(self):
        ident = self.plan()
        self.assertEqual(wr.pending()["plans"][0]["state"], "observe")
        with self.assertRaisesRegex(ValueError, "30 days"):
            wr.trash(ident)
        path = wr.HOME / f"plan-{ident}.json"
        path.write_text(json.dumps({"items": []}))
        with self.assertRaises(ValueError):
            wr.trash(ident)

    def test_scope_and_change(self):
        ident = self.mature()
        (wr.ROOT / self.keep).write_text("changed")
        with self.assertRaises(ValueError):
            wr.trash(ident)
        with self.assertRaises(ValueError):
            wr.check_kind("temp/inputs/a.pdf", self.keep)
        for key in ("../file", "projects/../a", "raw/a", "temp/.data/file", "projects/private/file"):
            with self.assertRaises(ValueError):
                wr.safe_path(key)
        link = wr.ROOT / "temp/link"
        link.symlink_to(wr.ROOT / "projects/A")
        with self.assertRaises(ValueError):
            wr.safe_path("temp/link/final.md")
        with patch.object(wr, "_tracked", return_value={self.target}):
            (wr.ROOT / self.keep).write_bytes(b"export")
            with self.assertRaisesRegex(ValueError, "tracked"):
                self.plan()

    def test_trash_and_recovery(self):
        ident = self.mature()
        with patch.object(wr, "system_trash", side_effect=lambda p: p.rename(self.trash)):
            wr.trash(ident)
        self.assertEqual(wr.recover(ident)["recovered"], [self.target])
        self.assertEqual(self.trash.read_bytes(), (wr.ROOT / self.target).read_bytes())
        (wr.ROOT / self.target).write_bytes(b"user edit")
        with self.assertRaises(ValueError):
            wr.recover(ident)

    def test_font_cache_requires_config_and_magic(self):
        pairs = []
        for group in ("old", "retained"):
            folder = wr.ROOT / "temp" / group / "fontcache"
            folder.mkdir(parents=True)
            (folder.parent / "fonts.conf").write_text("<cachedir>" + str(folder) + "</cachedir>")
            f = folder / ("a" * 32 + "-le64.cache-9")
            f.write_bytes(b"fake")
            pairs.append(f.relative_to(wr.ROOT).as_posix())
        with self.assertRaisesRegex(ValueError, "cache header"):
            wr.plan([pairs], self.note, "rebuildable")
        for key in pairs:
            (wr.ROOT / key).write_bytes(bytes.fromhex("04fc02fc") + b"data")
        ident = wr.plan([pairs], self.note, "rebuildable")["plan"]
        with patch.object(wr, "system_trash", side_effect=lambda p: p.rename(self.trash)):
            wr.trash(ident)
        self.assertEqual(wr.recover(ident)["recovered"], [pairs[0]])

    def test_failure_is_closed(self):
        ident = self.mature()
        with patch.object(wr.sys, "platform", "unsupported"), self.assertRaises(ValueError):
            wr.trash(ident)
        self.assertTrue((wr.ROOT / self.target).exists())
        self.assertIn("interrupted", [p["state"] for p in wr.pending()["plans"]])


if __name__ == "__main__":
    unittest.main()
