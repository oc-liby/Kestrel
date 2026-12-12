#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""入口一致性测试：流程正文的默认动作只能来自 meta/commands.yaml。"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_entry_consistency as entry  # noqa: E402
import gen_router  # noqa: E402


def scan_text(text):
    """把一段 markdown 写成临时文件后走真实扫描路径。"""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "doc.md"
        path.write_text(text, encoding="utf-8")
        return entry.scan_document(path, gen_router.load_commands())


class EntryConsistencyTest(unittest.TestCase):
    def setUp(self):
        self.data = gen_router.load_commands(entry.COMMANDS_YAML)

    def test_repository_has_no_violation(self):
        self.assertEqual(entry.check(self.data), [])

    def test_commands_are_kt_only(self):
        for item in self.data["commands"]:
            self.assertTrue(
                item["command"].startswith("kt "),
                "默认命令必须以 kt 开头: " + item["id"])
            self.assertIn(item["verb"], entry.registered_verbs(self.data))

    def test_generated_block_matches_commands_yaml(self):
        self.assertEqual(entry.check_generated_block(self.data), [])

    def test_skill_md_kt_verbs_are_registered(self):
        text = entry.SKILL_MD.read_text(encoding="utf-8")
        verbs = set(entry.KT_CALL.findall(text))
        self.assertLessEqual(verbs, entry.registered_verbs(self.data) | {"help"})

    def test_legacy_in_default_context_rejected(self):
        problems = scan_text("## 日常\n\n跑 `ledger.py add` 入账\n")
        self.assertTrue(any("legacy 命令" in item for item in problems))

    def test_legacy_in_exempt_section_allowed(self):
        problems = scan_text(
            "## 高级/排查入口\n\n跑 `ledger.py repair` 诊断\n")
        self.assertEqual(problems, [])

    def test_legacy_in_subsection_of_exempt_allowed(self):
        problems = scan_text(
            "## 排查\n\n### 事件流修复\n\n跑 `ledger.py repair`\n")
        self.assertEqual(problems, [])

    def test_unknown_kt_verb_rejected(self):
        problems = scan_text("## 日常\n\n`kt bogus --x`\n")
        self.assertTrue(any("未注册的 kt 动词" in item for item in problems))

    def test_repo_scanned_docs_include_skill_and_readme(self):
        paths = {path.name for path in entry.iter_scan_files()}
        self.assertIn("SKILL.md", paths)
        self.assertIn("README.md", paths)


if __name__ == "__main__":
    unittest.main(verbosity=2)
