#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""plan_edit.py 的回归测试。"""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def test_append_row_to_ledger_rejected(self):
        with self.assertRaises(ValueError):
            plan_edit.append_row(
                PLAN,
                "## 攻击面账本",
                "| 2 | y | 443 | untested |",
            )

    def test_append_row_to_contract_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_plan(tmp)
            new_text, lineno = plan_edit.append_row(
                path.read_text(encoding="utf-8"),
                "## 结束检查",
                "| 3 | c | x | PASS |",
            )
            self.assertIn("| 3 | c | x | PASS |", new_text)
            self.assertLess(
                new_text.index("| 3 | c | x | PASS |"),
                new_text.index("## 复盘"),
            )
            self.assertEqual(lineno, 15)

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
                "## 结束检查",
                "| 3 | c | x | PASS |",
            )
            self.assertIn("| 3 | c | x | PASS |\r\n", new_text)
            self.assertNotIn("\n", new_text.replace("\r\n", ""))

    def test_multiline_row_rejected(self):
        with self.assertRaises(ValueError):
            plan_edit.validate_row("| 3 | x\n| 99 | y |")

    def test_plan_edit_reads_contract_sections(self):
        contract = plan_edit.load_contract()
        plan_edit.validate_section("## 结束检查", contract)
        with self.assertRaises(ValueError):
            plan_edit.validate_section("## 攻击面账本", contract)
        with self.assertRaises(ValueError):
            plan_edit.validate_section("## 技能加载", contract)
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


class BatchEditTest(unittest.TestCase):
    def write_plan(self, tmp, newline="\n"):
        path = Path(tmp) / "plan.md"
        path.write_bytes(PLAN.replace("\n", newline).encode("utf-8"))
        return path

    def contract_and_sections(self):
        contract = plan_edit.load_contract()
        sections = {
            line.strip()
            for line in PLAN.splitlines()
            if line.strip().startswith("## ")
        }
        return contract, sections

    def test_parse_ops_accepts_list_and_wrapper(self):
        self.assertEqual(plan_edit.parse_ops("[]"), [])
        self.assertEqual(
            plan_edit.parse_ops('{"ops": [{"op": "append-row"}]}'),
            [{"op": "append-row"}],
        )

    def test_parse_ops_rejects_non_list(self):
        with self.assertRaises(ValueError):
            plan_edit.parse_ops('{"ops": 1}')
        with self.assertRaises(ValueError):
            plan_edit.parse_ops('"text"')

    def test_apply_ops_in_order(self):
        contract, sections = self.contract_and_sections()
        ops = [
            {
                "op": "append-row",
                "section": "## 结束检查",
                "row": "| 3 | c | x | PASS |",
            },
            {
                "op": "set-row",
                "section": "## 结束检查",
                "key": 2,
                "row": "| 2 | b | x | FAIL |",
            },
        ]
        new_text, results = plan_edit.apply_ops(PLAN, ops, contract, sections)
        self.assertIn("| 3 | c | x | PASS |", new_text)
        self.assertIn("| 2 | b | x | FAIL |", new_text)
        self.assertEqual([item[1] for item in results], ["append-row", "set-row"])

    def test_apply_ops_is_transactional(self):
        """第二条失败时函数抛出，调用方不应写入任何改动。"""
        contract, sections = self.contract_and_sections()
        ops = [
            {
                "op": "append-row",
                "section": "## 结束检查",
                "row": "| 3 | z | x | PASS |",
            },
            {
                "op": "append-row",
                "section": "## 不存在",
                "row": "| 4 | z |",
            },
        ]
        with self.assertRaises(ValueError):
            plan_edit.apply_ops(PLAN, ops, contract, sections)

    def test_apply_ops_rejects_bad_op(self):
        contract, sections = self.contract_and_sections()
        with self.assertRaises(ValueError):
            plan_edit.apply_ops(PLAN, [{"op": "drop", "section": "## 复盘",
                                        "row": "x"}], contract, sections)
        with self.assertRaises(ValueError):
            plan_edit.apply_ops(PLAN, [{"op": "set-row", "section": "## 复盘",
                                        "row": "x"}], contract, sections)

    def test_cli_batch_stdin(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_plan(tmp)
            ops = [
                {"op": "append-row", "section": "## 结束检查",
                 "row": "| 3 | c | x | PASS |"},
                {"op": "set-row", "section": "## 结束检查", "key": 1,
                 "row": "| 1 | a | x | FAIL |"},
            ]
            cmd = [sys.executable, str(SCRIPTS / "plan_edit.py"),
                   "batch", "--file", str(path)]
            result = subprocess.run(
                cmd, input=json.dumps(ops), text=True, encoding="utf-8",
                capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            text = path.read_text(encoding="utf-8")
            self.assertIn("| 3 | c | x | PASS |", text)
            self.assertIn("| 1 | a | x | FAIL |", text)

    def test_cli_batch_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_plan(tmp)
            before = path.read_text(encoding="utf-8")
            ops = [
                {"op": "append-row", "section": "## 结束检查",
                 "row": "| 3 | c | x | PASS |"},
                {"op": "append-row", "section": "## 不存在", "row": "| 4 | z |"},
            ]
            cmd = [sys.executable, str(SCRIPTS / "plan_edit.py"),
                   "batch", "--file", str(path)]
            result = subprocess.run(
                cmd, input=json.dumps(ops), text=True, encoding="utf-8",
                capture_output=True,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_main_batch_covers_cli_branch(self):
        """直接调用 main()，覆盖 batch 分支（subprocess 不计入覆盖率）。"""
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_plan(tmp)
            ops = [{"op": "set-row", "section": "## 结束检查", "key": 1,
                    "row": "| 1 | a | x | FAIL |"}]
            argv = ["plan_edit.py", "batch", "--file", str(path)]
            with mock.patch.object(sys, "argv", argv):
                with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(ops))):
                    with mock.patch("sys.stdout", new=io.StringIO()) as out:
                        code = plan_edit.main()
            self.assertEqual(code, 0)
            self.assertIn("共 1 条操作", out.getvalue())

    def test_main_batch_bad_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_plan(tmp)
            argv = ["plan_edit.py", "batch", "--file", str(path)]
            with mock.patch.object(sys, "argv", argv):
                with mock.patch.object(sys, "stdin", io.StringIO("{bad")):
                    with mock.patch("sys.stdout", new=io.StringIO()):
                        code = plan_edit.main()
            self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
