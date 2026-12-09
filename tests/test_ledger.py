#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ledger.py 的回归测试（PR1：表为真相）。"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import ledger  # noqa: E402

PLAN = """# 测试计划

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|

## 技能加载

| 技能 | 时间 | 触发信号 | 依据 |
|---|---|---|---|
| pentest-flow | 10:00 | 开始 | 主流程 |
| web-pentest | 10:01 | HTTP | 强制 |

## 深度清单

| 方向 | 清单项 | 状态 | 证据/说明 |
|---|---|---|---|
"""

PLAN_NO_WEB = PLAN.replace("| web-pentest | 10:01 | HTTP | 强制 |\n", "")

ROUTING = {
    "entry": "pentest-flow",
    "skills": {
        "pentest-flow": {
            "requires": [], "consumes": [], "produces": [],
            "cost": {"tokens": 100},
        },
        "web-pentest": {
            "requires": ["pentest-flow"],
            "consumes": ["asset_baseline", "deep_checklist"],
            "produces": [], "cost": {"tokens": 100},
        },
    },
    "closures": {},
    "signals": {},
    "data_producers": {
        "asset_baseline": "recon",
        "deep_checklist": "vuln-discovery",
    },
    "category_skills": {
        "auth_bypass": "web-pentest",
        "recon": "recon",
    },
}

CONTRACT = {
    "ledger_categories": [
        "auth_bypass", "authz", "file_upload", "file_parse",
        "business_logic", "rce", "recon", "other",
    ],
    "category_aliases": {
        "auth": "auth_bypass",
        "upload": "file_upload",
        "file": "file_parse",
        "business": "business_logic",
    },
}


def make_work(tmp, plan=PLAN):
    work = Path(tmp)
    (work / "plan.md").write_text(plan, encoding="utf-8")
    (work / "evidence" / "src").mkdir(parents=True)
    (work / "evidence" / "src" / "x.txt").write_text("proof\n", encoding="utf-8")
    return work


def run(work, *args):
    with tempfile.TemporaryDirectory() as meta:
        routing_path = Path(meta) / "routing.json"
        routing_path.write_text(json.dumps(ROUTING), encoding="utf-8")
        contract_path = Path(meta) / "contract.json"
        contract_path.write_text(json.dumps(CONTRACT), encoding="utf-8")
        with mock.patch.object(ledger, "ROUTING_JSON", routing_path), \
                mock.patch.object(ledger, "CONTRACT_JSON", contract_path):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = ledger.main(list(args) + ["--work", str(work)])
            return code, out.getvalue(), err.getvalue()


def add_auth(work, endpoint="/login", category="auth"):
    return run(
        work, "add", "--asset", "t", "--port", "80", "--service", "ERP",
        "--endpoint", endpoint, "--method", "POST", "--category", category,
    )


def ledger_rows(work):
    text = (work / "plan.md").read_text(encoding="utf-8")
    header, rows = ledger.parse_ledger(text)
    return header, ledger.rows_as_dicts(header, rows)


class AddTest(unittest.TestCase):
    def test_alias_normalized_and_id_assigned(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, out, _ = add_auth(work)
            header, rows = ledger_rows(work)
        self.assertEqual(code, 0, out)
        self.assertIn("技能", header)
        self.assertIn("记录时间", header)
        self.assertEqual(rows[0]["#"], "1")
        self.assertEqual(rows[0]["类别"], "auth_bypass")
        self.assertEqual(rows[0]["技能"], "web-pentest")
        self.assertEqual(rows[0]["状态"], "untested")

    def test_unknown_category_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, _, err = add_auth(work, category="nope")
        self.assertEqual(code, 1)
        self.assertIn("类别非法", err)

    def test_old_table_upgraded(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            header, _rows = ledger_rows(work)
        for column in ledger.OPTIONAL_COLUMNS:
            self.assertIn(column, header)


class StartTest(unittest.TestCase):
    def test_start_requires_loaded_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=PLAN_NO_WEB)
            add_auth(work)
            code, _, err = run(work, "start", "--row", "#1")
        self.assertEqual(code, 1)
        self.assertIn("未加载", err)

    def test_start_sets_testing(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            code, out, _ = run(work, "start", "--row", "#1")
            _header, rows = ledger_rows(work)
        self.assertEqual(code, 0, out)
        self.assertEqual(rows[0]["状态"], "testing")

    def test_wip_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            for endpoint in ("/a", "/b", "/c"):
                add_auth(work, endpoint=endpoint)
            run(work, "start", "--row", "#1")
            run(work, "start", "--row", "#2")
            code, _, err = run(work, "start", "--row", "#3")
            forced, _, _ = run(work, "start", "--row", "#3", "--force")
        self.assertEqual(code, 1)
        self.assertIn("WIP", err)
        self.assertEqual(forced, 0)


class PauseTest(unittest.TestCase):
    def test_pause_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, _, _ = run(
                work, "pause", "--row", "#1",
                "--reason", "发现更高价值线索", "--resume", "回来测边界",
            )
            _header, rows = ledger_rows(work)
            self.assertEqual(code, 0)
            self.assertTrue(rows[0]["下一步"].startswith("暂停："))
            code, _, _ = run(work, "resume", "--row", "#1")
            _header, rows = ledger_rows(work)
        self.assertEqual(code, 0)
        self.assertEqual(rows[0]["下一步"], "回来测边界")


class ResultTest(unittest.TestCase):
    def test_confirmed_requires_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, _, err = run(work, "result", "--row", "#1", "--status", "confirmed")
        self.assertEqual(code, 1)
        self.assertIn("必须提供 --evidence", err)

    def test_missing_evidence_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, _, err = run(
                work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/src/missing.txt",
            )
        self.assertEqual(code, 1)
        self.assertIn("不存在", err)

    def test_directory_evidence_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, _, err = run(
                work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/src",
            )
        self.assertEqual(code, 1)
        self.assertIn("目录", err)

    def test_blocked_requires_attempt_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, _, err = run(work, "result", "--row", "#1", "--status", "blocked")
            self.assertEqual(code, 1)
            code, _, _ = run(
                work, "result", "--row", "#1", "--status", "blocked",
                "--note", "已尝试默认口令与注入",
            )
        self.assertEqual(code, 0)

    def test_result_updates_status_and_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, out, _ = run(
                work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/src/x.txt", "--note", "白名单拒绝",
            )
            _header, rows = ledger_rows(work)
        self.assertEqual(code, 0, out)
        self.assertEqual(rows[0]["状态"], "negative")
        self.assertIn("evidence/src/x.txt", rows[0]["证据"])
        self.assertEqual(rows[0]["下一步"], "白名单拒绝")


class FocusTest(unittest.TestCase):
    def test_next_orders_testing_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work, endpoint="/a")
            add_auth(work, endpoint="/b")
            run(work, "start", "--row", "#2")
            code, out, _ = run(work, "next")
        self.assertEqual(code, 0)
        self.assertIn("#2", out.splitlines()[1])

    def test_focus_write_creates_workbench(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, _, _ = run(work, "focus", "--write")
            text = (work / "workbench.md").read_text(encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertIn("焦点", text)
        self.assertIn("#1", text)
        self.assertIn("服务完成度", text)


class SkillTest(unittest.TestCase):
    def test_skill_appends_loading_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=PLAN_NO_WEB)
            code, out, _ = run(
                work, "skill", "--name", "web-pentest", "--signal", "HTTP 响应",
            )
            text = (work / "plan.md").read_text(encoding="utf-8")
        self.assertEqual(code, 0, out)
        self.assertIn("| web-pentest |", text)

    def test_existing_skill_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, out, _ = run(
                work, "skill", "--name", "web-pentest", "--signal", "HTTP",
            )
        self.assertEqual(code, 0)
        self.assertIn("已加载", out)


class EventStreamTest(unittest.TestCase):
    def test_writes_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            run(work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/src/x.txt")
            events = ledger.load_events(work)
        kinds = [event["kind"] for event in events]
        self.assertIn("row", kinds)
        self.assertEqual(kinds.count("status"), 2)

    def test_render_check_passes_after_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            code, out, _ = run(work, "render", "--check")
        self.assertEqual(code, 0, out)

    def test_manual_edit_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            text = (work / "plan.md").read_text(encoding="utf-8")
            text = text.replace(
                "| 1 | t | 80 | ERP | /login | POST | auth_bypass | untested |",
                "| 1 | t | 80 | ERP | /login | POST | auth_bypass | confirmed |",
            )
            (work / "plan.md").write_text(text, encoding="utf-8")
            code, out, _ = run(work, "render", "--check")
        self.assertEqual(code, 1)
        self.assertIn("不一致", out)

    def test_render_rebuilds_from_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            text = (work / "plan.md").read_text(encoding="utf-8")
            start = text.index("## 攻击面账本")
            end = text.index("## 技能加载")
            text = text[:start] + (
                "## 攻击面账本\n\n"
                "| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |\n"
                "|---|---|---|---|---|---|---|---|---|---|\n\n"
            ) + text[end:]
            (work / "plan.md").write_text(text, encoding="utf-8")
            code, _, _ = run(work, "render")
            _header, rows = ledger_rows(work)
        self.assertEqual(code, 0)
        self.assertEqual(rows[0]["#"], "1")
        self.assertEqual(rows[0]["接口/参数"], "/login")

    def test_import_creates_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, out, _ = run(work, "import")
            events = ledger.load_events(work)
        self.assertEqual(code, 0, out)
        self.assertTrue(events)
        self.assertTrue(all(event["kind"] == "skill_load" for event in events))


class AuditTest(unittest.TestCase):
    def test_active_warns_testing(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, out, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 0, out)
        self.assertIn("ledger.testing.active", out)

    def test_end_fails_testing(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertEqual(code, 1)
        self.assertIn("ledger.testing.zero", out)

    def test_skill_order_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            events = [
                {
                    "v": 1, "seq": 1, "kind": "row", "row": "#1",
                    "data": {
                        "资产": "t", "端口": "80", "服务": "s",
                        "接口/参数": "/x", "方法": "GET", "类别": "auth_bypass",
                    },
                    "status": "testing", "skill": "web-pentest", "note": "待测",
                },
                {
                    "v": 1, "seq": 2, "kind": "status", "row": "#1",
                    "from": "untested", "to": "testing", "skills": ["web-pentest"],
                },
            ]
            ledger.event_path(work).write_text(
                "\n".join(json.dumps(event, ensure_ascii=False) for event in events) + "\n",
                encoding="utf-8",
            )
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertEqual(code, 1)
        self.assertIn("ledger.skill.order", out)

    def test_evidence_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            run(work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/src/x.txt")
            (work / "evidence" / "src" / "x.txt").write_text(
                "tampered\n", encoding="utf-8")
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertEqual(code, 1)
        self.assertIn("ledger.evidence.hash", out)

    def test_report_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            code, out, _ = run(work, "report")
            report = (work / "evidence" / "ledger-report.md").read_text(encoding="utf-8")
        self.assertEqual(code, 0, out)
        self.assertIn("# 账本审计报告", report)
        self.assertIn("## 时间线", report)
        self.assertIn("## 审计结果", report)

    def test_orphan_evidence_warned(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            code, out, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 0, out)
        self.assertIn("ledger.evidence.orphan", out)


class FreezeAndChainTest(unittest.TestCase):
    def test_freeze_blocks_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            code, _, _ = run(work, "freeze")
            self.assertEqual(code, 0)
            code, _, err = add_auth(work, endpoint="/x")
        self.assertEqual(code, 1)
        self.assertIn("已冻结", err)

    def test_freeze_detects_manual_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "freeze")
            text = (work / "plan.md").read_text(encoding="utf-8")
            text = text.replace("| untested |", "| confirmed |", 1)
            (work / "plan.md").write_text(text, encoding="utf-8")
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertEqual(code, 1)
        self.assertIn("ledger.freeze.intact", out)

    def test_hash_chain_detects_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            path = ledger.event_path(work)
            lines = path.read_text(encoding="utf-8").splitlines()
            del lines[len(lines) // 2]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            code, out, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 1)
        self.assertIn("ledger.hash.chain", out)

    def test_chain_valid_after_commands(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            run(work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/src/x.txt")
            code, out, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ledger.hash.chain", out)


LEGACY_PLAN = """<!-- artifact_contract: 2 -->
# 旧交战计划

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | t | 80 | s | /x | GET | auth_bypass | negative | evidence/src/x.txt | 完成 |

## 技能加载

| 技能 | 时间 | 触发信号 | 依据 |
|---|---|---|---|
| web-pentest | 10:00 | HTTP | 强制 |

## 深度清单

| 方向 | 清单项 | 状态 | 证据/说明 |
|---|---|---|---|
"""


class LegacyImportTest(unittest.TestCase):
    def test_import_legacy_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=LEGACY_PLAN)
            code, out, _ = run(work, "import")
            self.assertEqual(code, 0, out)
            events = ledger.load_events(work)
            self.assertEqual(events[0]["kind"], "import")
            self.assertEqual(events[-1]["kind"], "skill_load")
            code, out, _ = run(work, "render", "--check")
            self.assertEqual(code, 0, out)
            code, out, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ledger.hash.chain", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
