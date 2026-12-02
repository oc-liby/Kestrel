#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档一致性测试：旧格式说法与工具路径。"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PENTEST = ROOT / "skills" / "pentest-flow"


def read(path):
    return path.read_text(encoding="utf-8")


class DocsConsistencyTest(unittest.TestCase):
    def test_no_legacy_12_item_wording(self):
        paths = [ROOT / "README.md", ROOT / "tools" / "README.md"]
        paths += sorted(PENTEST.rglob("*.md"))
        hits = []
        for path in paths:
            text = read(path)
            if "结束检查 12 条" in text or "结束检查记录不足 12" in text:
                hits.append(str(path))
        self.assertEqual(hits, [])

    def test_skill_points_to_installed_checker(self):
        text = read(PENTEST / "SKILL.md")
        self.assertIn("scripts/check_artifacts.py", text)
        self.assertNotIn("仓库工具，不随技能安装", text)

    def test_end_checklist_has_verification_subsection(self):
        self.assertIn(
            "### 验证工具",
            read(PENTEST / "references" / "end-checklist.md"),
        )

    def test_schema_is_referenced(self):
        self.assertIn("artifact-schema.md", read(PENTEST / "SKILL.md"))
        self.assertIn(
            "artifact-schema.md",
            read(PENTEST / "references" / "flow.md"),
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
