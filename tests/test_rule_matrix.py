#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""契约规则矩阵：结构完整性、检测器冒烟、高风险规则正反例。

目的不是追求行覆盖率，而是防止「规则注册了但永远不触发」或
「触发条件被改坏后静默变成假 PASS」。
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_artifacts  # noqa: E402

CONTRACT = check_artifacts.load_contract(check_artifacts.CONTRACT_PATH)

LEDGER_HEADER = (
    "| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |\n"
    "|---|---|---|---|---|---|---|---|---|---|\n"
)
END_HEADER = "| # | 检查项 | 输出 | 状态 |\n|---|---|---|---|\n"


def make_ctx(tmp, plan="", findings=""):
    root = Path(tmp)
    (root / "evidence").mkdir(exist_ok=True)
    return check_artifacts.Context(
        contract=CONTRACT,
        root=root,
        plan=plan,
        findings=findings,
        stage="active",
        legacy=False,
    )


def ledger(rows):
    return "## 攻击面账本\n\n" + LEDGER_HEADER + "\n".join(rows) + "\n"


def end_check(rows):
    return "## 结束检查\n\n" + END_HEADER + "\n".join(rows) + "\n"


def ledger_row(status, evidence="evidence/x.txt", next_action="继续"):
    return (
        "| 1 | 10.0.0.5 | 80 | http | / | GET | info_disclosure "
        "| %s | %s | %s |" % (status, evidence, next_action)
    )


class ContractRulesTest(unittest.TestCase):
    def test_rules_are_well_formed(self):
        seen = set()
        for rule in CONTRACT["rules"]:
            rule_id = rule["id"]
            self.assertNotIn(rule_id, seen, "规则 id 重复: " + rule_id)
            seen.add(rule_id)
            self.assertIn(rule["detector"], check_artifacts.DETECTORS,
                          "未注册的 detector: " + rule["detector"])
            self.assertTrue(rule["stages"], rule_id)
            self.assertTrue(
                set(rule["stages"]) <= {"skeleton", "active", "end"}, rule_id
            )
            self.assertTrue(
                set(rule["severity"].values()) <= {"fail", "warn", "ignore"},
                rule_id,
            )
            self.assertTrue(
                any(value in ("fail", "warn")
                    for value in rule["severity"].values()),
                rule_id + " 在所有 stage 都不会报出",
            )
            table = (rule.get("params") or {}).get("table")
            if table:
                self.assertIn(table, CONTRACT["tables"], rule_id)

    def test_all_detectors_smoke(self):
        """用每条规则的真实参数调用 detector，空产物不应抛异常。"""
        with tempfile.TemporaryDirectory() as tmp:
            ctx = make_ctx(tmp)
            for rule in CONTRACT["rules"]:
                detector = check_artifacts.DETECTORS[rule["detector"]]
                with self.subTest(rule=rule["id"]):
                    result = detector(ctx, rule.get("params") or {})
                    self.assertIsInstance(list(result), list)


class HighRiskRuleTest(unittest.TestCase):
    """关键规则的正例/反例；只断言「报/不报」，不绑定文案。"""

    def test_file_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = make_ctx(tmp)
            self.assertTrue(
                check_artifacts.detect_file_exists(ctx, {"file": "plan.md"})
            )
            (ctx.root / "plan.md").write_text("# plan\n", encoding="utf-8")
            self.assertEqual(
                check_artifacts.detect_file_exists(ctx, {"file": "plan.md"}), []
            )

    def test_section_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            required = CONTRACT["plan"]["required_sections"]
            full = "\n".join(required) + "\n"
            ctx = make_ctx(tmp, plan=full)
            self.assertEqual(
                check_artifacts.detect_section_required(ctx, {}), []
            )
            broken = full.replace(required[0], "## 无关章节")
            ctx = make_ctx(tmp, plan=broken)
            self.assertTrue(
                check_artifacts.detect_section_required(ctx, {})
            )

    def test_table_status_enum(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = make_ctx(tmp, plan=ledger([ledger_row("untested")]))
            self.assertEqual(
                check_artifacts.detect_table_status_enum(
                    good, {"table": "attack_ledger"}
                ),
                [],
            )
            bad = make_ctx(tmp, plan=ledger([ledger_row("bogus")]))
            self.assertTrue(
                check_artifacts.detect_table_status_enum(
                    bad, {"table": "attack_ledger"}
                )
            )

    def test_table_evidence_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = make_ctx(tmp, plan=ledger([ledger_row("confirmed")]))
            self.assertEqual(
                check_artifacts.detect_table_evidence_path(
                    good, {"table": "attack_ledger"}
                ),
                [],
            )
            bad = make_ctx(
                tmp, plan=ledger([ledger_row("confirmed", evidence="x.txt")])
            )
            self.assertTrue(
                check_artifacts.detect_table_evidence_path(
                    bad, {"table": "attack_ledger"}
                )
            )

    def test_table_next_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = make_ctx(tmp, plan=ledger([ledger_row("untested")]))
            self.assertEqual(
                check_artifacts.detect_table_next_action(
                    good, {"table": "attack_ledger"}
                ),
                [],
            )
            bad = make_ctx(
                tmp, plan=ledger([ledger_row("untested", next_action="")])
            )
            self.assertTrue(
                check_artifacts.detect_table_next_action(
                    bad, {"table": "attack_ledger"}
                )
            )

    def test_findings_id_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = make_ctx(tmp, findings="## F-001: ok\n")
            self.assertEqual(
                check_artifacts.detect_findings_id_format(good, {}), []
            )
            bad = make_ctx(tmp, findings="## F1 bad\n")
            self.assertTrue(
                check_artifacts.detect_findings_id_format(bad, {})
            )

    def test_findings_evidence_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = make_ctx(tmp)
            ctx.findings = (
                "## F-001: demo\n\n"
                "- 状态：confirmed\n"
                "- 证据: evidence/missing.txt\n"
            )
            self.assertTrue(
                check_artifacts.detect_findings_evidence_exists(ctx, {})
            )
            (ctx.root / "evidence" / "missing.txt").write_text(
                "proof\n", encoding="utf-8"
            )
            self.assertEqual(
                check_artifacts.detect_findings_evidence_exists(ctx, {}), []
            )

    def test_end_check_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = [
                "| %d | x | y | PASS |" % n for n in range(1, 15)
            ]
            good = make_ctx(tmp, plan=end_check(rows))
            self.assertEqual(
                check_artifacts.detect_end_check_items(good, {}), []
            )
            bad = make_ctx(tmp, plan=end_check(rows[:-1]))
            self.assertTrue(
                check_artifacts.detect_end_check_items(bad, {})
            )

    def test_end_check_no_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            rows = ["| %d | x | y | PASS |" % n for n in range(1, 15)]
            good = make_ctx(tmp, plan=end_check(rows))
            self.assertEqual(
                check_artifacts.detect_end_check_no_fail(good, {}), []
            )
            rows[3] = "| 4 | x | y | FAIL |"
            bad = make_ctx(tmp, plan=end_check(rows))
            self.assertTrue(
                check_artifacts.detect_end_check_no_fail(bad, {})
            )

    def test_review_rounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = make_ctx(
                tmp,
                plan="## 复盘\n\n" + "\n".join(
                    "- 轮次 %d：证据/结论" % n for n in range(1, 6)
                ) + "\n",
            )
            self.assertEqual(
                check_artifacts.detect_review_rounds(good, {}), []
            )
            bad = make_ctx(tmp, plan="## 复盘\n\n- 轮次 1\n")
            self.assertTrue(
                check_artifacts.detect_review_rounds(bad, {})
            )

    def test_no_report_md(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = make_ctx(tmp)
            self.assertEqual(
                check_artifacts.detect_no_report_md(ctx, {}), []
            )
            (ctx.root / "report.md").write_text("x\n", encoding="utf-8")
            self.assertTrue(
                check_artifacts.detect_no_report_md(ctx, {})
            )

    def test_no_tmp_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = make_ctx(tmp)
            (good.root / "plan.md").write_text(
                "不要把结果写 /tmp/x\n", encoding="utf-8"
            )
            self.assertEqual(
                check_artifacts.detect_no_tmp_paths(good, {}), []
            )
            bad = make_ctx(tmp)
            (bad.root / "plan.md").write_text(
                "结果在 /tmp/x\n", encoding="utf-8"
            )
            self.assertTrue(
                check_artifacts.detect_no_tmp_paths(bad, {})
            )

    def test_version_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctx = make_ctx(tmp, plan="<!-- artifact_contract: 2 -->\n")
            (ctx.root / "roe.yaml").write_text(
                "contract_version: 1\n", encoding="utf-8"
            )
            self.assertTrue(
                check_artifacts.detect_version_conflict(ctx, {})
            )
            (ctx.root / "roe.yaml").write_text(
                "contract_version: 2\n", encoding="utf-8"
            )
            self.assertEqual(
                check_artifacts.detect_version_conflict(ctx, {}), []
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
