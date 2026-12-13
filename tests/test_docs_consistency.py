#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档一致性测试：旧格式说法与工具路径。"""

import re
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

    def test_skill_has_no_full_web_category_copy(self):
        text = read(PENTEST / "SKILL.md")
        self.assertNotIn("request_smuggling", text)

    def test_end_checklist_has_14_numbered_rows(self):
        text = read(PENTEST / "references" / "end-checklist.md")
        numbers = [
            int(match.group(1))
            for match in re.finditer(r"(?m)^\| (\d+) \|", text)
        ]
        self.assertEqual(sorted(numbers), list(range(1, 15)))

    def test_ci_runs_contract_generation_check(self):
        # CI 统一调用 make check；具体检查命令由 Makefile 维护
        self.assertIn("make check", read(ROOT / ".github" / "workflows" / "ci.yml"))
        self.assertIn("gen_artifacts.py --check", read(ROOT / "Makefile"))

    def test_skill_mentions_stage_skeleton(self):
        self.assertIn("--stage skeleton", read(PENTEST / "SKILL.md"))

    def test_skill_mining_loop_starts_with_next(self):
        text = read(PENTEST / "SKILL.md")
        section = text.split("## 挖掘循环", 1)[1].split("\n## ", 1)[0]
        self.assertIn("kt next", section)

    def test_channel_retention_rule_present(self):
        constitution = read(PENTEST / "references" / "constitution.md")
        self.assertIn("12.1 执行通道保留", constitution)
        self.assertIn("用户明确", constitution)
        post = read(ROOT / "skills" / "post-exploitation" / "SKILL.md")
        self.assertIn("§12.1", post)

    def test_skill_resume_legacy_guidance(self):
        text = read(PENTEST / "SKILL.md")
        self.assertIn("不自动升级", text)
        self.assertIn("--stage active", text)

    def test_skill_gates_match_generated_routing(self):
        """SKILL.md 的生成门禁块必须与 routing.generated.md 的强制门禁一致。"""
        skill = read(PENTEST / "SKILL.md")
        begin = "<!-- BEGIN GENERATED GATES -->"
        end = "<!-- END GENERATED GATES -->"
        self.assertIn(begin, skill)
        block = skill.split(begin, 1)[1].split(end, 1)[0]
        gates = re.findall(r"`([a-z0-9][a-z0-9-]*)`", block)

        routing = read(PENTEST / "references" / "routing.generated.md")
        section = routing.split("## 强制门禁", 1)[1].split("\n## ", 1)[0]
        mandatory = re.findall(r"\|\s*`([a-z0-9][a-z0-9-]*)`\s*\|", section)
        self.assertEqual(gates, mandatory)

    def test_skill_contract_version_is_current(self):
        text = read(PENTEST / "SKILL.md")
        self.assertNotIn("artifact_contract: 2", text)
        self.assertNotIn("contract_version: 2", text)
        self.assertIn("artifact_contract: 3", text)
        self.assertIn("contract_version: 3", text)

    def test_skill_points_to_runtime_contract(self):
        text = read(PENTEST / "SKILL.md")
        self.assertIn("artifact-contract.json", text)
        self.assertIn("artifact-contract.yaml", text)

    def test_documented_tools_commands_exist(self):
        """README 中 `python tools/<x>.py` 必须指向真实文件。"""
        missing = []
        for path in (ROOT / "README.md", ROOT / "tools" / "README.md"):
            text = read(path)
            for match in re.finditer(r"python3? tools/([A-Za-z0-9_]+\.py)", text):
                target = ROOT / "tools" / match.group(1)
                if not target.is_file():
                    missing.append("%s -> %s" % (path.name, match.group(1)))
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
