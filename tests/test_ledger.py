#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ledger.py 的回归测试（事件流是唯一真相源）。"""

import contextlib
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

## 结束检查

| # | 检查项 | 输出 | 状态 |
|---|---|---|---|
| 12 | 用户确认 | 已确认 | PASS |
"""

PLAN_NO_WEB = PLAN.replace("| web-pentest | 10:01 | HTTP | 强制 |\n", "")
PLAN_NO_CONFIRM = PLAN.split("## 结束检查", 1)[0]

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
            forced, _, _ = run(
                work, "start", "--row", "#3", "--force", "--reason", "并发验证需要")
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

    def test_pause_releases_wip_slot(self):
        """暂停行不占 WIP：pause 后可再 start 两行。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            for endpoint in ("/a", "/b", "/c"):
                add_auth(work, endpoint)
            self.assertEqual(run(work, "start", "--row", "#1")[0], 0)
            self.assertEqual(
                run(work, "pause", "--row", "#1",
                    "--reason", "切走", "--resume", "回来")[0], 0)
            self.assertEqual(run(work, "start", "--row", "#2")[0], 0)
            code, _, err = run(work, "start", "--row", "#3")
        self.assertEqual(code, 0, err)

    def test_resume_respects_wip_limit(self):
        """暂停释放名额后，恢复不能把活动 testing 推到 3 行。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            for endpoint in ("/a", "/b", "/c"):
                add_auth(work, endpoint)
            run(work, "start", "--row", "#1")
            run(work, "pause", "--row", "#1",
                "--reason", "切走", "--resume", "回来")
            self.assertEqual(run(work, "start", "--row", "#2")[0], 0)
            self.assertEqual(run(work, "start", "--row", "#3")[0], 0)
            code, _, err = run(work, "resume", "--row", "#1")
            events = ledger.load_events(work)
            rows = ledger.replay_ledger(events)
        self.assertEqual(code, 1)
        self.assertIn("WIP", err)
        self.assertEqual(len(ledger.testing_rows(rows)), 2)

    def test_paused_row_must_resume_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            run(work, "pause", "--row", "#1",
                "--reason", "切走", "--resume", "回来")
            code, _, err = run(work, "start", "--row", "#1")
            self.assertEqual(code, 1)
            self.assertIn("先 resume", err)
            code, _, err = run(
                work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/src/x.txt",
            )
            self.assertEqual(code, 1)
            self.assertIn("已暂停", err)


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


class IngestTest(unittest.TestCase):
    ENTRIES = [{
        "asset": "10.0.0.5", "port": "8080", "service": "nginx",
        "endpoint": "/admin", "method": "GET", "category": "web",
        "evidence": "evidence/src/x.txt", "next": "Web 17 类测试",
    }]

    def test_ingest_survives_later_ledger_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = ledger.ingest_entries(work, self.ENTRIES)
            add_auth(work)
            _header, rows = ledger_rows(work)
            ports = [row["端口"] for row in rows]
            ids = [row["#"] for row in rows]
        self.assertEqual(len(result["imported"]), 1)
        self.assertEqual(ids, ["1", "2"])
        self.assertIn("8080", ports)
        self.assertIn("80", ports)

    def test_ingest_dedupes_by_asset_port(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            first = ledger.ingest_entries(work, self.ENTRIES)
            second = ledger.ingest_entries(work, self.ENTRIES)
        self.assertEqual(len(first["imported"]), 1)
        self.assertEqual(second["skipped"], 1)
        self.assertEqual(second["imported"], [])

    def test_ingest_render_failure_rolls_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            ledger.ingest_entries(work, self.ENTRIES)
            path = ledger.event_path(work)
            before = path.read_text(encoding="utf-8")
            extra = dict(self.ENTRIES[0], port="9090")
            with mock.patch.object(
                ledger, "write_plan", side_effect=OSError("boom")
            ):
                with self.assertRaises(OSError):
                    ledger.ingest_entries(work, [extra])
            after = path.read_text(encoding="utf-8")
        self.assertEqual(after, before)

    def test_ingest_rejects_reused_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            ledger.ingest_entries(work, self.ENTRIES)
            with self.assertRaises(ledger.LedgerError):
                ledger.ingest_entries(
                    work, [dict(self.ENTRIES[0], port="9090")], start=1)


class SkillGateEventTest(unittest.TestCase):
    def test_manual_skill_row_cannot_bypass_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=PLAN_NO_WEB)
            add_auth(work)
            text = (work / "plan.md").read_text(encoding="utf-8")
            (work / "plan.md").write_text(
                text.replace(
                    "| pentest-flow | 10:00 | 开始 | 主流程 |",
                    "| pentest-flow | 10:00 | 开始 | 主流程 |\n"
                    "| web-pentest | 10:01 | HTTP | 手工补记 |",
                ),
                encoding="utf-8",
            )
            code, _, err = run(work, "start", "--row", "#1")
        self.assertEqual(code, 1)
        self.assertIn("未加载", err)


class EvidenceBoundaryTest(unittest.TestCase):
    def test_path_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            (work.parent / "secret.txt").write_text("secret\n", encoding="utf-8")
            code, _, err = run(
                work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/../../secret.txt",
            )
            events = ledger.load_events(work)
        self.assertEqual(code, 1)
        self.assertIn("越界", err)
        self.assertFalse(any(
            event.get("evidence") for event in events
            if event.get("kind") == "status"))

    def test_ledger_runtime_file_rejected_as_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "evidence" / "ledger.jsonl").write_text(
                "{}\n", encoding="utf-8")
            with self.assertRaises(ledger.LedgerError) as ctx:
                ledger.evidence_check(
                    str(work), ["evidence/ledger.jsonl"])
        self.assertIn("不能作为证据", str(ctx.exception))


class StartReasonTest(unittest.TestCase):
    def test_force_requires_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            for endpoint in ("/a", "/b", "/c"):
                add_auth(work, endpoint=endpoint)
            run(work, "start", "--row", "#1")
            run(work, "start", "--row", "#2")
            code, _, err = run(work, "start", "--row", "#3", "--force")
        self.assertEqual(code, 1)
        self.assertIn("--reason", err)

    def test_force_reason_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            for endpoint in ("/a", "/b", "/c"):
                add_auth(work, endpoint=endpoint)
            run(work, "start", "--row", "#1")
            run(work, "start", "--row", "#2")
            code, _, _ = run(
                work, "start", "--row", "#3", "--force",
                "--reason", "并发验证需要")
            events = ledger.load_events(work)
            forced = [event for event in events if event.get("force")]
        self.assertEqual(code, 0)
        self.assertEqual(len(forced), 1)
        self.assertEqual(forced[0]["reason"], "并发验证需要")

    def test_reopen_requires_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            run(work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/src/x.txt")
            code, _, err = run(work, "start", "--row", "#1", "--reopen")
        self.assertEqual(code, 1)
        self.assertIn("--reason", err)


class BlockedNoteTest(unittest.TestCase):
    def test_negative_phrasing_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, _, err = run(
                work, "result", "--row", "#1", "--status", "blocked",
                "--note", "未尝试任何方法",
            )
        self.assertEqual(code, 1)
        self.assertIn("blocked", err)

    def test_blocked_with_evidence_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, _, _ = run(
                work, "result", "--row", "#1", "--status", "blocked",
                "--evidence", "evidence/src/x.txt",
            )
            _header, rows = ledger_rows(work)
        self.assertEqual(code, 0)
        self.assertEqual(rows[0]["状态"], "blocked")


class ViaTest(unittest.TestCase):
    """入口标记：区分 kt 门面与 ledger 直写，bootstrap 不计入采纳。"""

    def meta_patch(self):
        meta = tempfile.TemporaryDirectory()
        self.addCleanup(meta.cleanup)
        routing_path = Path(meta.name) / "routing.json"
        routing_path.write_text(json.dumps(ROUTING), encoding="utf-8")
        contract_path = Path(meta.name) / "contract.json"
        contract_path.write_text(json.dumps(CONTRACT), encoding="utf-8")
        return (
            mock.patch.object(ledger, "ROUTING_JSON", routing_path),
            mock.patch.object(ledger, "CONTRACT_JSON", contract_path),
        )

    def test_ledger_direct_write_marks_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            events = ledger.load_events(work)
        fresh = [
            event for event in events
            if event.get("kind") == "row" and not event.get("imported")
        ]
        self.assertEqual(len(fresh), 1)
        self.assertEqual(fresh[0]["via"], "ledger")

    def test_record_test_marks_kt(self):
        rx, cx = self.meta_patch()
        with rx, cx, tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            ledger.record_test(
                work, row_id=None,
                add={"asset": "t", "port": "80", "endpoint": "/x",
                     "category": "auth"},
                status="negative",
                evidence=["evidence/src/x.txt"], via="kt")
            events = ledger.load_events(work)
        fresh = [event for event in events if not event.get("imported")]
        self.assertTrue(fresh)
        self.assertTrue(all(event.get("via") == "kt" for event in fresh))
        stats = ledger.entry_via_stats(events)
        self.assertEqual(stats["counts"], {"kt": len(fresh)})
        self.assertEqual(stats["ratio"], 1.0)

    def test_bootstrap_not_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            events = ledger.plan_events(
                (work / "plan.md").read_text(encoding="utf-8"))
            stats = ledger.entry_via_stats(events)
        self.assertEqual(stats["total"], 0)
        self.assertIsNone(stats["ratio"])

    def test_format_via_table(self):
        lines = ledger.format_via_table({
            "counts": {"kt": 8, "ledger": 2},
            "total": 10, "kt": 8, "ratio": 0.8,
        })
        text = "\n".join(lines)
        self.assertIn("| kt | 8 |", text)
        self.assertIn("kt 占比 80%", text)


class ReadOnlyAuditTest(unittest.TestCase):
    def test_audit_does_not_bootstrap_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, _, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 0)
        self.assertFalse(ledger.event_path(work).exists())

    def test_focus_does_not_bootstrap_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, _, _ = run(work, "focus")
        self.assertEqual(code, 0)
        self.assertFalse(ledger.event_path(work).exists())


class LegacyEndAuditTest(unittest.TestCase):
    def test_import_then_end_audit_has_no_evidence_or_skill_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=LEGACY_PLAN)
            run(work, "import")
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertNotIn("ledger.evidence.exists", out)
        self.assertNotIn("ledger.skill.required", out)

    def test_imported_dash_evidence_is_not_checked(self):
        plan = LEGACY_PLAN.replace("evidence/src/x.txt", "-")
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            run(work, "import")
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertNotIn("ledger.evidence.exists", out)

    def test_set_skill_fills_imported_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=LEGACY_PLAN)
            run(work, "import")
            code, out, _ = run(work, "audit", "--stage", "end")
            self.assertIn("ledger.skill.imported", out)
            code, out, _ = run(
                work, "set-skill", "--row", "#1", "--skill", "web-pentest")
            _header, rows = ledger_rows(work)
        self.assertEqual(code, 0, out)
        self.assertEqual(rows[0]["技能"], "web-pentest")


class HashChainStrictTest(unittest.TestCase):
    def test_removed_event_without_prev_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            run(work, "pause", "--row", "#1",
                "--reason", "切换", "--resume", "回来")
            path = ledger.event_path(work)
            events = [
                json.loads(line) for line in
                path.read_text(encoding="utf-8").splitlines() if line.strip()
            ]
            del events[1]
            events[-1].pop("prev", None)
            path.write_text(
                "\n".join(json.dumps(e, ensure_ascii=False) for e in events) + "\n",
                encoding="utf-8",
            )
            code, out, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 1)
        self.assertTrue(
            "ledger.hash.seq" in out or "ledger.hash.chain" in out, out)


class UsageErrorTest(unittest.TestCase):
    def test_unknown_skill_name_exit_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, _, err = run(
                work, "add", "--asset", "t", "--port", "80", "--service", "s",
                "--endpoint", "/x", "--method", "GET", "--category",
                "auth_bypass", "--skill", "no-such-skill",
            )
        self.assertEqual(code, 2)
        self.assertIn("技能不存在", err)
        self.assertNotIn("Traceback", err)

    def test_skill_command_unknown_name_exit_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, _, err = run(
                work, "skill", "--name", "no-such-skill", "--signal", "x")
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", err)


class NewlineInjectionTest(unittest.TestCase):
    def test_newline_is_flattened(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work, endpoint="/a\n| 99 | evil")
            _header, rows = ledger_rows(work)
        self.assertEqual(len(rows), 1)
        self.assertIn("/a", rows[0]["接口/参数"])
        self.assertNotIn("\n", rows[0]["接口/参数"])


class ActiveStageTest(unittest.TestCase):
    def test_active_demotes_skill_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            events = [
                {
                    "v": 1, "seq": 1, "prev": "", "kind": "row", "row": "#1",
                    "data": {
                        "资产": "t", "端口": "80", "服务": "s",
                        "接口/参数": "/x", "方法": "GET", "类别": "auth_bypass",
                    },
                    "status": "testing", "skill": "web-pentest", "note": "待测",
                },
                {
                    "v": 1, "seq": 2, "prev": "", "kind": "status", "row": "#1",
                    "from": "untested", "to": "testing", "skills": ["web-pentest"],
                },
            ]
            events[1]["prev"] = ledger.event_hash(events[0])
            ledger.event_path(work).write_text(
                "\n".join(json.dumps(event, ensure_ascii=False) for event in events) + "\n",
                encoding="utf-8",
            )
            code, out, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 0)
        self.assertIn("[WARN] ledger.skill.order", out)


class FindingsAuditTest(unittest.TestCase):
    def test_findings_path_traversal_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "findings.md").write_text(
                "## F-001 标题 — confirmed\n"
                "- 证据：evidence/../../secret.txt\n",
                encoding="utf-8",
            )
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertEqual(code, 1)
        self.assertIn("证据越界", out)

    def test_findings_missing_evidence_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "findings.md").write_text(
                "## F-001 标题 — confirmed\n"
                "- 证据：evidence/src/missing.txt\n",
                encoding="utf-8",
            )
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertEqual(code, 1)
        self.assertIn("证据不存在", out)

    def test_findings_ledger_runtime_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "findings.md").write_text(
                "## F-001 标题 — confirmed\n"
                "- 证据：evidence/ledger.jsonl\n",
                encoding="utf-8",
            )
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertEqual(code, 1)
        self.assertIn("不能作为证据", out)

    def test_blocked_contract_marker_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            code, _, err = run(
                work, "result", "--row", "#1", "--status", "blocked",
                "--note", "被 WAF 拒绝",
            )
        self.assertEqual(code, 0, err)


class BrokenStreamTest(unittest.TestCase):
    def test_invalid_seq_is_business_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            ledger.event_path(work).write_text(
                '{"seq": null}\n', encoding="utf-8")
            code, _, err = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 1)
        self.assertIn("seq 非正整数", err)
        self.assertNotIn("Traceback", err)

    def test_non_utf8_stream_is_business_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            ledger.event_path(work).write_bytes(b"\xff\xfe\x00")
            code, _, err = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 1)
        self.assertIn("读取失败", err)
        self.assertNotIn("Traceback", err)


class RenderCheckTest(unittest.TestCase):
    def test_render_check_detects_deleted_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            text = (work / "plan.md").read_text(encoding="utf-8")
            start = text.index("## 攻击面账本")
            end = text.index("## 技能加载")
            text = text[:start] + "## 攻击面账本\n\n" + text[end:]
            (work / "plan.md").write_text(text, encoding="utf-8")
            code, out, _ = run(work, "render", "--check")
        self.assertEqual(code, 1)
        self.assertIn("缺少表格", out)

    def test_failed_add_does_not_create_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, _, _ = add_auth(work, category="nope")
            self.assertEqual(code, 1)
            self.assertFalse(ledger.event_path(work).exists())


class ConcurrencyTest(unittest.TestCase):
    def add_process(self, work, port):
        script = SCRIPTS / "ledger.py"
        return subprocess.Popen(
            [sys.executable, str(script), "add", "--work", str(work),
             "--asset", "t", "--port", str(port), "--service", "http",
             "--endpoint", "/", "--method", "GET",
             "--category", "auth_bypass"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def test_concurrent_add_serializes_ids_and_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            procs = [self.add_process(work, port)
                     for port in ("8081", "8082", "8083", "8084")]
            codes = [proc.wait(timeout=30) for proc in procs]
            self.assertEqual(codes, [0, 0, 0, 0])
            events = ledger.load_events(work)
            rows = ledger.replay_ledger(events)
            ids = sorted(row["#"] for row in rows)
            seqs = [event["seq"] for event in events]
            code, out, _ = run(work, "audit", "--stage", "active")
            text = (work / "plan.md").read_text(encoding="utf-8")
        self.assertEqual(ids, ["1", "2", "3", "4"])
        self.assertEqual(seqs, list(range(1, len(events) + 1)))
        self.assertNotIn("ledger.hash.chain", out)
        self.assertNotIn("ledger.hash.seq", out)
        for port in ("8081", "8082", "8083", "8084"):
            self.assertIn(port, text)

    def test_concurrent_start_only_one_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            script = SCRIPTS / "ledger.py"
            procs = [
                subprocess.Popen(
                    [sys.executable, str(script), "start",
                     "--work", str(work), "--row", "#1"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                for _ in range(2)
            ]
            codes = sorted(proc.wait(timeout=30) for proc in procs)
            events = ledger.load_events(work)
            started = [
                event for event in events
                if event.get("kind") == "status"
                and event.get("to") == "testing"
            ]
        self.assertEqual(codes, [0, 1])
        self.assertEqual(len(started), 1)


class RepairTest(unittest.TestCase):
    def test_repair_reports_clean_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            code, out, _ = run(work, "repair")
        self.assertEqual(code, 0)
        self.assertIn("未发现损坏", out)

    def test_repair_truncates_trailing_half_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            path = ledger.event_path(work)
            text = path.read_text(encoding="utf-8")
            path.write_text(text[:-8], encoding="utf-8")
            code, out, _ = run(work, "repair")
            self.assertEqual(code, 1)
            self.assertIn("JSON 解析失败", out)
            code, out, _ = run(work, "repair", "--fix")
            self.assertEqual(code, 0, out)
            self.assertIn("已截断", out)
            backups = list((work / "evidence").glob("ledger.jsonl.bak-*"))
            self.assertEqual(len(backups), 1)
            code, out, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ledger.hash.chain", out)

    def test_repair_refuses_middle_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            path = ledger.event_path(work)
            lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
            corrupted = lines[0] + "{bad\n" + "".join(lines[1:])
            path.write_text(corrupted, encoding="utf-8")
            code, out, _ = run(work, "repair", "--fix")
            after = path.read_text(encoding="utf-8")
        self.assertEqual(code, 1)
        self.assertIn("拒绝自动修复", out)
        self.assertEqual(after, corrupted)

    def test_lock_file_not_reported_as_orphan(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            code, out, _ = run(work, "audit", "--stage", "active")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ledger.lock", out)


class ContractConsistencyTest(unittest.TestCase):
    def test_blocked_markers_match_contract(self):
        contract = ledger.load_json(ledger.CONTRACT_JSON)
        expected = contract["tables"]["attack_ledger"]["blocked_markers"]
        self.assertEqual(list(ledger.BLOCKED_MARKERS), expected)

    def test_missing_contract_file_is_usage_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ledger.LedgerUsageError):
                ledger.load_json(Path(tmp) / "missing.json")

    def test_other_category_terminal_row_exempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, out, err = run(
                work, "add", "--asset", "t", "--port", "80", "--service", "s",
                "--endpoint", "/x", "--method", "GET", "--category", "other",
            )
            self.assertEqual(code, 0, err)
            run(work, "start", "--row", "#1")
            run(work, "result", "--row", "#1", "--status", "confirmed",
                "--evidence", "evidence/src/x.txt")
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ledger.skill.required", out)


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


class DeliverTest(unittest.TestCase):
    def test_deliver_fails_without_writing_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)  # 仍为 untested，结束审计应 FAIL
            code, out, _ = run(work, "deliver")
            report_exists = (work / "evidence" / "ledger-report.md").exists()
        self.assertEqual(code, 1)
        self.assertIn("DELIVER FAIL", out)
        self.assertFalse(report_exists)

    def test_deliver_with_freeze_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            with mock.patch.object(ledger, "run_audit", return_value=[]):
                code, out, _ = run(work, "deliver", "--freeze")
            report = work / "evidence" / "ledger-report.md"
            self.assertEqual(code, 0, out)
            self.assertTrue(report.is_file())
            self.assertTrue(ledger.is_frozen(ledger.load_events(work)))

    def test_deliver_freeze_report_uses_rendered_plan(self):
        """freeze 会重排账本列；报告必须用重排后的 plan 审计。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            run(work, "start", "--row", "#1")
            run(work, "result", "--row", "#1", "--status", "negative",
                "--evidence", "evidence/src/x.txt")
            (work / "findings.md").write_text("# findings\n", encoding="utf-8")
            code, out, _ = run(work, "deliver", "--freeze")
            report_text = (work / "evidence" / "ledger-report.md").read_text(
                encoding="utf-8")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ledger.freeze.intact", report_text)
        self.assertIn("DELIVER PASS", out)


class EscapingTest(unittest.TestCase):
    def test_escape_cell_idempotent(self):
        once = ledger.escape_cell("nginx|x")
        self.assertEqual(once, "nginx\\|x")
        self.assertEqual(ledger.escape_cell(once), once)

    def test_parse_table_keeps_escaped_pipe_in_one_cell(self):
        text = (
            "## 攻击面账本\n"
            "| # | 接口/参数 | 状态 |\n"
            "|---|---|---|\n"
            "| 1 | /a\\|b | untested |\n"
        )
        header, rows = ledger.parse_table(text, "## 攻击面账本")
        self.assertEqual(header, ["#", "接口/参数", "状态"])
        self.assertEqual(rows, [["1", "/a\\|b", "untested"]])


class AtomicWriteTest(unittest.TestCase):
    def test_render_failure_rolls_back_event(self):
        """表渲染失败时回滚事件，避免事件已写、表未更新的半状态。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            path = ledger.event_path(work)
            before = path.read_text(encoding="utf-8")
            with mock.patch.object(
                ledger, "write_plan", side_effect=OSError("boom")
            ):
                code, _, err = add_auth(work, endpoint="/rollback")
            after = path.read_text(encoding="utf-8")
        self.assertEqual(code, 2, err)
        self.assertEqual(after, before)


class FreezeAndChainTest(unittest.TestCase):
    def test_freeze_requires_user_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=PLAN_NO_CONFIRM)
            code, _, err = run(work, "freeze")
        self.assertEqual(code, 1)
        self.assertIn("用户确认", err)

    def test_refreeze_after_unfreeze_is_audited(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "findings.md").write_text("# findings\n", encoding="utf-8")
            self.assertEqual(run(work, "freeze")[0], 0)
            self.assertEqual(
                run(work, "unfreeze", "--reason", "复核后修正")[0], 0)
            with open(work / "plan.md", "a", encoding="utf-8") as handle:
                handle.write(
                    "\n## 假设\n\n"
                    "| # | 来源 | 攻击面 | 漏洞类 | 身份路径 | 可观察信号 | 验证方法 | 预期证据 | 状态 | 结论 |\n"
                    "|---|---|---|---|---|---|---|---|---|---|\n"
                    "| H-01 | 账本 #1 | /x | rce | 无 | 回显 | 测试 | evidence/src/x.txt | confirmed | 已确认 |\n"
                )
            self.assertEqual(run(work, "freeze")[0], 0)
            code, out, _ = run(work, "audit", "--stage", "end")
        self.assertIn("ledger.freeze.history", out)
        self.assertIn("ledger.freeze.unfrozen.history", out)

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

    def test_unfreeze_allows_writes_and_is_audited(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_auth(work)
            self.assertEqual(run(work, "freeze")[0], 0)
            code, out, _ = run(work, "unfreeze", "--reason", "误冻结，继续测试")
            self.assertEqual(code, 0, out)
            code, _, err = add_auth(work, endpoint="/after-unfreeze")
            self.assertEqual(code, 0, err)
            _code, out, _ = run(work, "audit", "--stage", "end")
        self.assertIn("ledger.freeze.unfrozen", out)

    def test_unfreeze_requires_frozen_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, _, err = run(work, "unfreeze", "--reason", "noop")
        self.assertEqual(code, 1)
        self.assertIn("未冻结", err)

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
