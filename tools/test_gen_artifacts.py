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
        self.assertIn("artifact_contract: 2", text)

    def test_check_detects_tampering(self):
        path = self.root / gen_artifacts.SCHEMA_MD
        path.write_text(path.read_text(encoding="utf-8") + "tamper\n", encoding="utf-8")
        self.assertTrue(gen_artifacts.check_outputs(self.contract, self.root))

    def test_templates_generated_with_version_marker(self):
        plan = self.read(gen_artifacts.TEMPLATE_PLAN)
        roe = self.read(gen_artifacts.TEMPLATE_ROE)
        self.assertIn("<!-- artifact_contract: 2 -->", plan)
        self.assertIn("contract_version: 2", roe)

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
