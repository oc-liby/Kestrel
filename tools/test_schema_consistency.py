#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""artifact-schema.md 与 check_artifacts 常量的一致性测试。

schema 的 JSON 块是机器可读部分；本测试保证它不会与校验器漂移。
"""

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = ROOT / "skills/pentest-flow/references/artifact-schema.md"
sys.path.insert(
    0,
    str(ROOT / "skills" / "pentest-flow" / "scripts"),
)
import check_artifacts  # noqa: E402


def load_schema_json():
    text = SCHEMA.read_text(encoding="utf-8")
    match = re.search(r"```json\s*\n(.*?)\n```", text, re.S)
    if not match:
        raise AssertionError("artifact-schema.md 缺少 ```json 块")
    return json.loads(match.group(1))


class SchemaConsistencyTest(unittest.TestCase):
    def setUp(self):
        self.schema = load_schema_json()

    def test_required_sections_match(self):
        self.assertEqual(
            set(self.schema["plan_required_sections"]),
            set(check_artifacts.REQUIRED_SECTIONS),
        )

    def test_all_sections_contains_required(self):
        self.assertTrue(
            set(self.schema["plan_required_sections"]).issubset(
                set(self.schema["plan_all_sections"])
            )
        )

    def test_status_enums_match(self):
        expected = {
            "attack_ledger": check_artifacts.LEDGER_STATUSES,
            "deep_checklist": check_artifacts.CHECK_STATUSES,
            "web_coverage": check_artifacts.WEB_STATUSES,
            "hypothesis": {"untested", "testing", "confirmed", "negative", "blocked"},
            "env_map": check_artifacts.LEDGER_STATUSES,
            "attack_path": {"confirmed", "candidate", "blocked", "n/a"},
        }
        for key, values in expected.items():
            self.assertEqual(set(self.schema["status_enums"][key]), set(values), key)

    def test_env_map_target_enum_matches(self):
        self.assertEqual(
            set(self.schema["status_enums"]["env_map_target"]),
            set(check_artifacts.ENV_MAP_TARGET_STATUSES),
        )

    def test_end_check_items_match(self):
        self.assertEqual(self.schema["end_check_items"], check_artifacts.END_CHECK_ITEMS)
        self.assertEqual(check_artifacts.END_CHECK_ITEMS, 14)

    def test_findings_pattern_match(self):
        self.assertEqual(
            self.schema["findings_id_pattern"],
            check_artifacts.FINDINGS_ID_PATTERN.pattern,
        )
        pattern = self.schema["findings_id_pattern"]
        self.assertTrue(re.search(pattern, "## F-001 标题", re.M))
        self.assertFalse(re.search(pattern, "## F1 标题", re.M))


if __name__ == "__main__":
    unittest.main(verbosity=2)
