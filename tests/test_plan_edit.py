#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_edit.py 的回归测试。"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import plan_edit  # noqa: E402

PLAN = """# plan

## 攻击面账本

| # | 资产 | 端口 | 状态 |
|---|---|---|---|
| 1 | x | 80 | untested |

## 结束检查

| # | 检查项 | 输出 | 状态 |
|---|---|---|---|
| 1 | a | x | PASS |
| 2 | b | x | PASS |

## 复盘

- 轮次 1
"""


class PlanEditTest(unittest.TestCase):
    def write_plan(self, tmp, text=PLAN, newline="\n"):
        path = Path(tmp) / "plan.md"
        data = text.replace("\n", newline).encode("utf-8")
        path.write_bytes(data)
        return path

    def test_append_row_to_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_plan(tmp)
            new_text, lineno = plan_edit.append_row(
                path.read_text(encoding="utf-8"),
                "## 攻击面账本",
                "| 2 | y | 443 | untested |",
            )
            self.assertIn("| 2 | y | 443 | untested |", new_text)
            self.assertLess(
                new_text.index("| 2 | y | 443 | untested |"),
                new_text.index("## 结束检查"),
            )
            self.assertEqual(lineno, 8)

    def test_append_row_empty_table(self):
        text = "## 覆盖清单\n\n| 类别 | 状态 |\n|---|---|\n\n## 复盘\n"
        new_text, _ = plan_edit.append_row(
            text, "## 覆盖清单", "| sqli | negative |"
        )
        self.assertIn("| sqli | negative |\n\n## 复盘", new_text)

    def test_append_row_section_missing(self):
        with self.assertRaises(ValueError):
            plan_edit.append_row(PLAN, "## 不存在", "| 1 | x |")

    def test_set_row_end_check(self):
        new_text, lineno = plan_edit.set_row(
            PLAN, "## 结束检查", "2", "| 2 | b | x | FAIL |"
        )
        self.assertIn("| 2 | b | x | FAIL |", new_text)
        self.assertNotIn("| 2 | b | x | PASS |", new_text)
        self.assertEqual(lineno, 14)

    def test_set_row_key_missing(self):
        with self.assertRaises(ValueError):
            plan_edit.set_row(PLAN, "## 结束检查", "99", "| 99 | x |")

    def test_set_row_ambiguous_key(self):
        text = PLAN.replace(
            "| 1 | a | x | PASS |", "| 1 | a | x | PASS |\n| 1 | dup | x | PASS |"
        )
        with self.assertRaises(ValueError):
            plan_edit.set_row(text, "## 结束检查", "1", "| 1 | a | x | N/A |")

    def test_crlf_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_plan(tmp, newline="\r\n")
            with open(path, "r", encoding="utf-8", newline="") as handle:
                text = handle.read()
            new_text, _ = plan_edit.append_row(
                text,
                "## 攻击面账本",
                "| 2 | y | 443 | untested |",
            )
            self.assertIn("| 2 | y | 443 | untested |\r\n", new_text)
            self.assertNotIn("\n", new_text.replace("\r\n", ""))

    def test_plan_edit_reads_contract_sections(self):
        contract = plan_edit.load_contract()
        plan_edit.validate_section("## 攻击面账本", contract)
        with self.assertRaises(ValueError):
            plan_edit.validate_section("## 不存在", contract)

    def test_plan_edit_allows_existing_custom_section(self):
        contract = plan_edit.load_contract()
        plan_edit.validate_section(
            "## 不可逆写入判定", contract, {"## 不可逆写入判定"}
        )

    def test_other_sections_unchanged(self):
        new_text, _ = plan_edit.set_row(
            PLAN, "## 结束检查", "1", "| 1 | a | x | N/A |"
        )
        self.assertEqual(
            new_text[new_text.index("## 复盘"):],
            PLAN[PLAN.index("## 复盘"):],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
