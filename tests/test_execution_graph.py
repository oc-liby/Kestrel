#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gen_graph 的回归测试：结构校验、引用、环、生成幂等。"""

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_graph  # noqa: E402
import yaml  # noqa: E402


def base_graph():
    return {
        "schema_version": 1,
        "conditions": {"c": {"source": "plan", "test": "table_exists"}},
        "actions": [
            {
                "id": "a",
                "label": "A",
                "requires": [],
                "emits": ["e"],
                "expand": "global",
                "parallel_group": "none",
                "priority": 0,
            },
            {
                "id": "b",
                "label": "B",
                "requires": ["e"],
                "emits": [],
                "expand": "per_port",
                "parallel_group": "none",
                "priority": 1,
            },
        ],
    }


class ValidateTest(unittest.TestCase):
    def test_real_graph_valid(self):
        data = yaml.safe_load(gen_graph.GRAPH_YAML.read_text(encoding="utf-8"))
        gen_graph.validate(data)

    def test_duplicate_id_fails(self):
        data = base_graph()
        data["actions"][1]["id"] = "a"
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_unknown_requires_fails(self):
        data = base_graph()
        data["actions"][1]["requires"] = ["nope"]
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_bad_expand_fails(self):
        data = base_graph()
        data["actions"][1]["expand"] = "per_file"
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_unknown_done_when_fails(self):
        data = base_graph()
        data["actions"][0]["done_when"] = "nope"
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_cycle_fails(self):
        data = base_graph()
        data["actions"][0]["requires"] = ["e2"]
        data["actions"][0]["emits"] = ["e1"]
        data["actions"][1]["requires"] = ["e1"]
        data["actions"][1]["emits"] = ["e2"]
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_approval_other_than_constitution_fails(self):
        data = base_graph()
        data["actions"][0]["approval"] = "auto"
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_bad_service_filter_fails(self):
        data = base_graph()
        data["actions"][1]["service_filter"] = "ftp"
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_unknown_condition_table_fails(self):
        data = base_graph()
        data["conditions"]["c"]["table"] = "nope"
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_bad_rate_weight_fails(self):
        data = base_graph()
        data["actions"][1]["rate"] = "max_rate_share"
        data["actions"][1]["rate_weight"] = 0.4
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_rate_weight_without_rate_fails(self):
        data = base_graph()
        data["actions"][1]["rate_weight"] = 0.5
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_json_includes_rate_weight(self):
        data = base_graph()
        data["actions"][1]["rate"] = "max_rate_share"
        data["actions"][1]["rate_weight"] = 0.5
        payload = json.loads(gen_graph.gen_json(data))
        self.assertEqual(payload["actions"][1]["rate_weight"], 0.5)


class GenerateTest(unittest.TestCase):
    def test_generation_idempotent(self):
        data = base_graph()
        self.assertEqual(gen_graph.gen_md(data), gen_graph.gen_md(data))
        self.assertEqual(gen_graph.gen_json(data), gen_graph.gen_json(data))

    def test_json_events_mapping(self):
        payload = json.loads(gen_graph.gen_json(base_graph()))
        self.assertEqual(payload["events"], {"e": ["a"]})
        self.assertEqual(payload["actions"][1]["requires"], ["e"])

    def test_json_includes_service_filter(self):
        data = base_graph()
        data["actions"][1]["service_filter"] = "http"
        payload = json.loads(gen_graph.gen_json(data))
        self.assertEqual(payload["actions"][1]["service_filter"], "http")

    def test_json_includes_instance_gate(self):
        data = base_graph()
        data["actions"][1]["instance_gate"] = "c"
        payload = json.loads(gen_graph.gen_json(data))
        self.assertEqual(payload["actions"][1]["instance_gate"], "c")

    def test_instance_gate_requires_defined_condition(self):
        data = base_graph()
        data["actions"][1]["instance_gate"] = "missing"
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_instance_gate_rejects_global_action(self):
        data = base_graph()
        data["actions"][0]["instance_gate"] = "c"
        with self.assertRaises(SystemExit):
            gen_graph.validate(data)

    def test_real_graph_has_instance_gates(self):
        data = json.loads(
            (ROOT / "skills/pentest-flow/references/"
             "execution-graph.generated.json").read_text(encoding="utf-8")
        )
        gates = {
            action["id"]: action.get("instance_gate")
            for action in data["actions"]
        }
        self.assertEqual(gates["exploit_deliver"], "hypothesis_confirmed")
        self.assertEqual(gates["lateral_move"], "permission_ledger")

    def test_md_lists_actions(self):
        text = gen_graph.gen_md(base_graph())
        self.assertIn("`a`", text)
        self.assertIn("`b`", text)

    def test_validate_does_not_mutate(self):
        data = base_graph()
        before = copy.deepcopy(data)
        gen_graph.validate(data)
        self.assertEqual(data, before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
