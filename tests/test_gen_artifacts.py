#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen_artifacts.py 的回归测试。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_artifacts  # noqa: E402

CONTRACT = ROOT / "meta" / "artifact-contract.yaml"


def make_root(tmp):
    (Path(tmp) / "skills" / "pentest-flow" / "references").mkdir(parents=True)
    return Path(tmp)


class GenArtifactsTest(unittest.TestCase):
    def setUp(self):
        self.contract = gen_artifacts.load_contract(CONTRACT)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = make_root(self.tmp.name)
        gen_artifacts.write_outputs(self.contract, self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def read(self, rel):
        return (self.root / rel).read_text(encoding="utf-8")

    def test_generated_json_matches_yaml(self):
        data = json.loads(self.read(gen_artifacts.CONTRACT_JSON))
        self.assertEqual(data["rules"], self.contract["rules"])
        self.assertEqual(data["tables"], self.contract["tables"])
        self.assertEqual(data["plan"], self.contract["plan"])

    def test_generated_schema_has_do_not_edit(self):
        self.assertIn("DO NOT EDIT", self.read(gen_artifacts.SCHEMA_MD).splitlines()[0])

    def test_generated_schema_contains_sections_and_enums(self):
        text = self.read(gen_artifacts.SCHEMA_MD)
        for section in self.contract["plan"]["required_sections"]:
            self.assertIn(section, text)
        for table in self.contract["tables"].values():
            for status in table.get("statuses", []):
                self.assertIn(status, text)
        self.assertIn("artifact_contract: 3", text)
        # 类别枚举/别名必须出现在只读摘要里，否则只读 schema 的 agent
        # 拿不到检查器实际使用的写入枚举。
        self.assertIn("## 类别枚举", text)
        for category in self.contract["web_categories"]:
            self.assertIn("`%s`" % category, text)
        for old, new in self.contract["category_aliases"].items():
            self.assertIn("| `%s` | `%s` |" % (old, new), text)

    def test_check_detects_tampering(self):
        path = self.root / gen_artifacts.SCHEMA_MD
        path.write_text(path.read_text(encoding="utf-8") + "tamper\n", encoding="utf-8")
        self.assertTrue(gen_artifacts.check_outputs(self.contract, self.root))

    def test_templates_generated_with_version_marker(self):
        plan = self.read(gen_artifacts.TEMPLATE_PLAN)
        roe = self.read(gen_artifacts.TEMPLATE_ROE)
        self.assertIn("<!-- artifact_contract: 3 -->", plan)
        self.assertIn("contract_version: 3", roe)

    def test_template_prefills_conditional_sections(self):
        """条件章节预置表头，避免 agent 临场自创格式。"""
        plan = self.read(gen_artifacts.TEMPLATE_PLAN)
        for heading in ("## 假设", "## 权限账本", "## 通道判定", "## 环境图摘要"):
            self.assertIn(heading, plan)
        self.assertIn("| S 级 | 位置 | 下一动作 T 级 |", plan)

    def test_template_prefills_end_check_item_names(self):
        plan = self.read(gen_artifacts.TEMPLATE_PLAN)
        self.assertIn("| 1 | 资产基线完成 |", plan)
        self.assertIn("| 14 | 环境图完整 |", plan)
        self.assertNotIn("| 1 | - |", plan)

    def test_generation_idempotent(self):
        before = {
            rel: (self.root / rel).read_bytes()
            for rel in (gen_artifacts.CONTRACT_JSON, gen_artifacts.SCHEMA_MD)
        }
        gen_artifacts.write_outputs(self.contract, self.root)
        after = {
            rel: (self.root / rel).read_bytes()
            for rel in (gen_artifacts.CONTRACT_JSON, gen_artifacts.SCHEMA_MD)
        }
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main(verbosity=2)
