#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_contracts 内置断链检查的回归测试。"""
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_contracts as cc  # noqa: E402


class LinkTest(unittest.TestCase):
    def make_root(self, tmp, body_skill, body_ref):
        root = pathlib.Path(tmp)
        skills = root / "skills"
        (skills / "a" / "references").mkdir(parents=True)
        (skills / "a" / "SKILL.md").write_text(body_skill, encoding="utf-8")
        (skills / "a" / "references" / "n.md").write_text(
            body_ref, encoding="utf-8")
        shared = skills / "pentest-flow" / "references" / "_shared"
        shared.mkdir(parents=True)
        (shared / "x.md").write_text("x\n", encoding="utf-8")
        return root

    def test_shared_prefix_levels_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(
                tmp,
                "see `../pentest-flow/references/_shared/x.md`\n",
                "see `../../pentest-flow/references/_shared/x.md`\n",
            )
            self.assertEqual(cc.check_links(root), [])

    def test_wrong_shared_prefix_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp, "# ok\n", "see `references/_shared/x.md`\n")
            broken = cc.check_links(root)
        self.assertTrue(broken, broken)
        self.assertEqual(broken[0][1], "references/_shared/x.md")


if __name__ == "__main__":
    unittest.main(verbosity=2)
