#!/usr/bin/env python3
"""gen_router 的回归测试：生成幂等、preamble 幂等、依赖闭包。"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gen_router  # noqa: E402
import yaml  # noqa: E402


class GenRouterTest(unittest.TestCase):
    def test_routing_md_idempotent(self):
        routing = yaml.safe_load(gen_router.ROUTING_YAML.read_text(encoding="utf-8"))
        skills = gen_router.load_skills()
        a = gen_router.gen_routing_md(skills, routing)
        b = gen_router.gen_routing_md(skills, routing)
        self.assertEqual(a, b)

    def test_preamble_idempotent(self):
        text = "# Title\n\nbody\n"
        block = gen_router.gen_preamble("web-pentest")
        once = gen_router.apply_preamble(text, block)
        twice = gen_router.apply_preamble(once, block)
        self.assertEqual(once, twice)
        self.assertIn("BEGIN GENERATED PREAMBLE", once)

    def test_entry_has_no_preamble(self):
        self.assertIsNone(gen_router.gen_preamble("pentest-flow"))

    def test_minimal_set_rejects_unknown_skill(self):
        with self.assertRaises(SystemExit):
            gen_router.validate_minimal_set(
                {"minimal_set": [{"signal": "x", "load": ["no-such-skill"]}]},
                {"recon": {}},
            )

    def test_minimal_set_rejects_incomplete_item(self):
        with self.assertRaises(SystemExit):
            gen_router.validate_minimal_set(
                {"minimal_set": [{"signal": "x"}]}, {"recon": {}}
            )

    def test_minimal_set_accepts_known_skills(self):
        gen_router.validate_minimal_set(
            {"minimal_set": [{"signal": "x", "load": ["recon"]}]},
            {"recon": {}},
        )

    def test_closure_adds_requires_default(self):
        skills = {
            "pentest-flow": {"metadata": {"requires": []}},
            "pentest-tools": {"metadata": {"requires": ["pentest-flow"]}},
            "post-exploitation": {
                "metadata": {"requires": ["pentest-flow", "pentest-tools"]}
            },
        }
        self.assertEqual(
            gen_router.closure(["post-exploitation"], skills, "pentest-flow"),
            ["pentest-tools", "post-exploitation"],
        )

    def test_closure_does_not_reverse_data_edges(self):
        skills = {
            "pentest-flow": {"metadata": {"requires": []}},
            "producer": {
                "metadata": {
                    "requires": ["pentest-flow"],
                    "produces": ["asset_baseline"],
                }
            },
            "consumer": {
                "metadata": {
                    "requires": ["pentest-flow"],
                    "consumes": ["asset_baseline"],
                }
            },
        }
        self.assertEqual(
            gen_router.closure(["consumer"], skills, "pentest-flow"), ["consumer"]
        )

    def test_closure_missing_skill_raises(self):
        with self.assertRaises(SystemExit):
            gen_router.closure(["missing"], {}, None)

    def test_validate_data_fields_rejects_unknown(self):
        with self.assertRaises(SystemExit):
            gen_router.validate_data_fields(
                {"x": {"metadata": {"consumes": ["nope"]}}}
            )

    def test_router_json_includes_category_skills(self):
        routing = yaml.safe_load(
            gen_router.ROUTING_YAML.read_text(encoding="utf-8")
        )
        skills = gen_router.load_skills()
        costs = gen_router.skill_costs()
        data = json.loads(
            gen_router.gen_router_json(skills, routing, costs, "pentest-flow")
        )
        self.assertEqual(
            data["category_skills"]["auth_bypass"], "web-pentest"
        )
        self.assertIsNone(data["category_skills"]["other"])

    def test_category_skills_rejects_unknown_skill(self):
        with self.assertRaises(SystemExit):
            gen_router.validate_category_skills(
                {"category_skills": {"auth_bypass": "no-such-skill"}}, {}
            )
        routing = yaml.safe_load(
            gen_router.ROUTING_YAML.read_text(encoding="utf-8")
        )
        skills = gen_router.load_skills()
        costs = gen_router.skill_costs()
        first = gen_router.gen_router_json(skills, routing, costs, "pentest-flow")
        second = gen_router.gen_router_json(skills, routing, costs, "pentest-flow")
        self.assertEqual(first, second)
        data = json.loads(first)
        self.assertIn("web", data["closures"])
        self.assertEqual(
            data["skills"]["web-pentest"]["consumes"],
            ["asset_baseline", "deep_checklist"],
        )

    def test_minimal_set_outside_closure_raises(self):
        routing = {
            "entry": "pentest-flow",
            "closure_seeds": [
                {"key": "web", "signal": "S", "load": ["recon"]},
            ],
            "minimal_set": [{"signal": "S", "load": ["other"]}],
        }
        skills = {
            "pentest-flow": {"metadata": {"requires": []}},
            "recon": {"metadata": {"requires": ["pentest-flow"]}},
            "other": {"metadata": {"requires": ["pentest-flow"]}},
        }
        with self.assertRaises(SystemExit):
            gen_router.validate_minimal_set(routing, skills)


if __name__ == "__main__":
    unittest.main(verbosity=2)
