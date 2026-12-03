#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""artifact-contract.yaml 的结构校验。"""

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


if __name__ == "__main__":
    unittest.main(verbosity=2)
