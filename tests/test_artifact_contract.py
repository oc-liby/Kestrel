#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""artifact-contract.yaml 的结构校验。"""

import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONTRACT = ROOT / "meta" / "artifact-contract.yaml"
sys.path.insert(0, str(ROOT / "skills" / "pentest-flow" / "scripts"))
import check_artifacts  # noqa: E402
STAGES = {"skeleton", "active", "end"}
SEVERITIES = {"ignore", "warn", "fail"}


def load_contract():
    return yaml.safe_load(CONTRACT.read_text(encoding="utf-8"))


class ContractStructureTest(unittest.TestCase):
    def setUp(self):
        self.contract = load_contract()
        self.rules = self.contract["rules"]
        self.rule_ids = [rule["id"] for rule in self.rules]

    def test_contract_parses(self):
        self.assertEqual(self.contract["contract_version"], 2)
        self.assertEqual(set(self.contract["stages"]), STAGES)

    def test_rule_ids_unique(self):
        self.assertEqual(len(self.rule_ids), len(set(self.rule_ids)))

    def test_rule_has_detector_and_stages(self):
        for rule in self.rules:
            self.assertTrue(rule.get("detector"), rule["id"])
            self.assertTrue(rule.get("stages"), rule["id"])
            self.assertTrue(set(rule["stages"]).issubset(STAGES), rule["id"])
            severity = rule.get("severity") or {}
            self.assertEqual(set(severity), set(rule["stages"]), rule["id"])
            for value in severity.values():
                self.assertIn(value, SEVERITIES, rule["id"])

    def test_rule_tables_exist(self):
        tables = set(self.contract["tables"])
        for rule in self.rules:
            table = (rule.get("params") or {}).get("table")
            if table:
                self.assertIn(table, tables, rule["id"])

    def test_legacy_overrides_reference_rules(self):
        for rule_id in self.contract["legacy"]["overrides"]:
            self.assertIn(rule_id, self.rule_ids)

    def test_template_placeholders_declared(self):
        self.assertEqual(
            self.contract["plan"]["template_placeholders"],
            ["{{TARGET}}", "{{DATE}}", "{{TIME}}"],
        )

    def test_detector_registry_covers_contract(self):
        contract_detectors = {rule["detector"] for rule in self.rules}
        self.assertEqual(contract_detectors, set(check_artifacts.DETECTORS))


PENTEST_REFERENCES = ROOT / "skills" / "pentest-flow" / "references"
END_CHECKLIST = PENTEST_REFERENCES / "end-checklist.md"
TEMPLATE_PLAN = PENTEST_REFERENCES / "templates" / "plan.md"


def numbered_table_names(text, expected=14):
    """提取编号表格行的第二列，按 1..expected 排序并校验编号完整。"""
    found = {}
    for line in text.splitlines():
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", s.strip("|"))]
        if len(cells) < 2 or not cells[0].isdigit():
            continue
        number = int(cells[0])
        if 1 <= number <= expected:
            found.setdefault(number, cells[1])
    pairs = sorted(found.items())
    return [name for _number, name in pairs]


class EndCheckNamesTest(unittest.TestCase):
    """契约 item_names 必须与 checklist、模板三处一致。"""

    def test_item_names_match_end_checklist(self):
        expected = load_contract()["end_check"]["item_names"]
        names = numbered_table_names(END_CHECKLIST.read_text(encoding="utf-8"))
        self.assertEqual(names, expected, "end-checklist.md 与契约 item_names 不一致")

    def test_template_prefills_item_names(self):
        expected = load_contract()["end_check"]["item_names"]
        text = TEMPLATE_PLAN.read_text(encoding="utf-8")
        section = text.split("## 结束检查", 1)[1]
        names = numbered_table_names(section)
        self.assertEqual(names, expected, "plan.md 模板与契约 item_names 不一致")


if __name__ == "__main__":
    unittest.main(verbosity=2)
