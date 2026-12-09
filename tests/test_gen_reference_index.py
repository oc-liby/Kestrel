#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen_reference_index 的回归测试。"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_reference_index as gri  # noqa: E402


class IndexFilesTest(unittest.TestCase):
    def test_lists_md_files_and_skips_generated(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / "references"
            ref.mkdir()
            (ref / "a.md").write_text("# A 标题\n\n正文\n", encoding="utf-8")
            (ref / "b.generated.md").write_text("# B\n", encoding="utf-8")
            (ref / "INDEX.md").write_text("# 旧索引\n", encoding="utf-8")
            (ref / "note.txt").write_text("x", encoding="utf-8")
            files = gri.index_files(ref)
        self.assertEqual([item["name"] for item in files], ["a.md"])
        self.assertEqual(files[0]["title"], "A 标题")

    def test_dirs_count_recursively(self):
        with tempfile.TemporaryDirectory() as tmp:
            ref = Path(tmp) / "references"
            sub = ref / "sub"
            sub.mkdir(parents=True)
            (sub / "x.md").write_text("# X\n", encoding="utf-8")
            (sub / "y.md").write_text("# Y\n", encoding="utf-8")
            dirs = gri.index_dirs(ref)
        self.assertEqual(dirs, [("sub/", 2)])

    def test_render_has_table_and_counts(self):
        text = gri.render(
            "demo",
            [{"name": "a.md", "lines": 3, "title": "A", "tokens": 1200}],
            [("sub/", 2)],
        )
        self.assertIn("references 索引 — demo", text)
        self.assertIn("| `a.md` | 3 | A | 1.2k |", text)
        self.assertIn("| `sub/` | 2 |", text)

    def test_build_expected_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills = Path(tmp)
            ref = skills / "demo" / "references"
            ref.mkdir(parents=True)
            (ref / "a.md").write_text("# A\n", encoding="utf-8")
            first = gri.build_expected(skills)
            second = gri.build_expected(skills)
        self.assertEqual(first, second)
        self.assertIn(ref / "INDEX.md", first)

    def test_empty_references_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills = Path(tmp)
            (skills / "demo" / "references").mkdir(parents=True)
            expected = gri.build_expected(skills)
        self.assertEqual(expected, {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
