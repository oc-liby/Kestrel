#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""skill_gap.py 的回归测试。"""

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
import skill_gap  # noqa: E402

ROUTING = {
    "schema_version": 1,
    "entry": "pentest-flow",
    "skills": {
        "pentest-flow": {
            "requires": [], "consumes": [], "produces": [],
            "cost": {"tokens": 5600},
        },
        "recon": {
            "requires": ["pentest-flow"], "consumes": [],
            "produces": ["asset_baseline"], "cost": {"tokens": 2000},
        },
        "vuln-discovery": {
            "requires": ["pentest-flow"], "consumes": ["asset_baseline"],
            "produces": ["deep_checklist"], "cost": {"tokens": 900},
        },
        "web-pentest": {
            "requires": ["pentest-flow"],
            "consumes": ["asset_baseline", "deep_checklist"],
            "produces": ["findings"], "cost": {"tokens": 2300},
        },
        "post-exploitation": {
            "requires": ["pentest-flow"], "consumes": ["findings"],
            "produces": ["channel"], "cost": {"tokens": 2100},
        },
    },
    "closures": {
        "web": ["recon", "vuln-discovery", "web-pentest"],
        "shell": ["post-exploitation"],
    },
    "signals": {
        "web": "Web 目标（HTTP/HTTPS 响应）",
        "shell": "拿到 exec/shell",
    },
    "data_producers": {
        "asset_baseline": "recon",
        "deep_checklist": "vuln-discovery",
    },
}

PLAN_BASE = """# 交战计划

## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | http | nginx 1.24 | demo | evidence/src/80.html |

## 技能加载

| 技能 | 时间 | 触发信号 | 依据 |
|---|---|---|---|
| pentest-flow | 10:00 | 开始 | 主流程 |
| recon | 10:01 | 目标 | 强制 |

## 深度清单

| 方向 | 清单项 | 状态 | 证据/说明 |
|---|---|---|---|
"""


def make_work(tmp, plan=PLAN_BASE, findings="", env_map=None):
    work = Path(tmp)
    (work / "plan.md").write_text(plan, encoding="utf-8")
    (work / "findings.md").write_text(findings, encoding="utf-8")
    if env_map is not None:
        (work / "env-map.md").write_text(env_map, encoding="utf-8")
    return work


class ComputeTest(unittest.TestCase):
    def test_signal_reports_missing_skills_and_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = skill_gap.compute(ROUTING, work, signal="web")
        self.assertEqual(result["missing"], ["vuln-discovery", "web-pentest"])
        # 只检查闭包内“已加载”技能的数据前置；recon 无 consumes。
        self.assertEqual(result["data_gaps"], [])
        self.assertEqual(result["next"], "vuln-discovery")
        self.assertEqual(result["tokens"], 3200)

    def test_loaded_skill_missing_data_reported(self):
        plan = PLAN_BASE.replace(
            "| recon | 10:01 | 目标 | 强制 |\n",
            "| recon | 10:01 | 目标 | 强制 |\n"
            "| vuln-discovery | 10:02 | 清单 | 强制 |\n"
            "| web-pentest | 10:03 | HTTP | 强制 |\n",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = skill_gap.compute(ROUTING, work, signal="web")
        self.assertEqual(result["missing"], [])
        self.assertEqual(
            result["data_gaps"],
            [{"data": "deep_checklist", "producer": "vuln-discovery"}],
        )

    def test_event_stream_overrides_manual_skill_table(self):
        plan = PLAN_BASE.replace(
            "| recon | 10:01 | 目标 | 强制 |\n",
            "| recon | 10:01 | 目标 | 强制 |\n"
            "| vuln-discovery | 10:02 | 清单 | 强制 |\n"
            "| web-pentest | 10:03 | HTTP | 强制 |\n",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            events = [
                {"v": 1, "seq": 1, "prev": "", "kind": "skill_load",
                 "skill": "pentest-flow", "time": "10:00"},
                {"v": 1, "seq": 2, "prev": "x", "kind": "skill_load",
                 "skill": "recon", "time": "10:01"},
            ]
            (work / "evidence").mkdir()
            (work / "evidence" / "ledger.jsonl").write_text(
                "".join(json.dumps(e, ensure_ascii=False) + "\n"
                        for e in events),
                encoding="utf-8",
            )
            result = skill_gap.compute(ROUTING, work, signal="web")
        self.assertEqual(result["missing"], ["vuln-discovery", "web-pentest"])

    def test_empty_stream_falls_back_to_skill_table(self):
        """空 ledger.jsonl 与无流同义，不能忽略 ## 技能加载 表。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "evidence").mkdir()
            (work / "evidence" / "ledger.jsonl").write_text("", encoding="utf-8")
            result = skill_gap.compute(ROUTING, work, signal="web")
        self.assertEqual(result["loaded"], ["pentest-flow", "recon"])
        self.assertEqual(result["missing"], ["vuln-discovery", "web-pentest"])

    def test_nonempty_stream_without_skill_load_is_authoritative(self):
        """有事件流但没有 skill_load 时，不回退可手改的技能表。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "evidence").mkdir()
            (work / "evidence" / "ledger.jsonl").write_text(
                json.dumps({"v": 1, "seq": 1, "kind": "row", "row": "#1"}) + "\n",
                encoding="utf-8",
            )
            result = skill_gap.compute(ROUTING, work, signal="web")
        self.assertEqual(result["loaded"], [])
        self.assertEqual(
            result["missing"], ["recon", "vuln-discovery", "web-pentest"]
        )

    def test_broken_stream_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "evidence").mkdir()
            (work / "evidence" / "ledger.jsonl").write_text(
                "{bad\n", encoding="utf-8")
            with self.assertRaises(skill_gap.GapError):
                skill_gap.compute(ROUTING, work, signal="web")

    def test_signal_ready_has_no_gap(self):
        plan = PLAN_BASE.replace(
            "| 方向 | 清单项 | 状态 | 证据/说明 |\n|---|---|---|---|\n",
            "| 方向 | 清单项 | 状态 | 证据/说明 |\n|---|---|---|---|\n"
            "| 认证 | A1 登录编码 | done | evidence/src/login.txt |\n",
        ).replace(
            "| recon | 10:01 | 目标 | 强制 |\n",
            "| recon | 10:01 | 目标 | 强制 |\n"
            "| vuln-discovery | 10:02 | 清单 | 强制 |\n"
            "| web-pentest | 10:03 | HTTP | 强制 |\n",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = skill_gap.compute(ROUTING, work, signal="web")
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["data_gaps"], [])
        self.assertIsNone(result["next"])
        self.assertEqual(result["tokens"], 0)

    def test_unknown_signal_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            with self.assertRaises(skill_gap.GapError):
                skill_gap.compute(ROUTING, work, signal="nope")

    def test_unknown_skill_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            with self.assertRaises(skill_gap.GapError):
                skill_gap.compute(ROUTING, work, skill="nope")

    def test_skill_closure_only_follows_requires(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = skill_gap.compute(ROUTING, work, skill="web-pentest")
        self.assertEqual(result["closure"], ["web-pentest"])

    def test_shell_reports_findings_gap(self):
        plan = PLAN_BASE.replace(
            "| recon | 10:01 | 目标 | 强制 |\n",
            "| recon | 10:01 | 目标 | 强制 |\n"
            "| post-exploitation | 10:05 | shell | 强制 |\n",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = skill_gap.compute(ROUTING, work, signal="shell")
        self.assertEqual(result["missing"], [])
        self.assertEqual(
            result["data_gaps"],
            [{"data": "findings", "producer": "—"}],
        )

    def test_findings_present_clears_gap(self):
        plan = PLAN_BASE.replace(
            "| recon | 10:01 | 目标 | 强制 |\n",
            "| recon | 10:01 | 目标 | 强制 |\n"
            "| post-exploitation | 10:05 | shell | 强制 |\n",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan, findings="## F-001 RCE — confirmed\n")
            result = skill_gap.compute(ROUTING, work, signal="shell")
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["data_gaps"], [])

    def test_missing_plan_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(skill_gap.GapError):
                skill_gap.compute(ROUTING, Path(tmp), signal="web")


class MainTest(unittest.TestCase):
    def run_main(self, args, routing=ROUTING):
        with tempfile.TemporaryDirectory() as tmp:
            routing_path = Path(tmp) / "routing.generated.json"
            routing_path.write_text(
                json.dumps(routing, ensure_ascii=False), encoding="utf-8"
            )
            with mock.patch.object(skill_gap, "ROUTING_JSON", routing_path):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = skill_gap.main(args)
                return code, out.getvalue()

    def test_json_output_and_exit_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, output = self.run_main(
                ["--signal", "web", "--work", str(work), "--json"]
            )
        self.assertEqual(code, 1)
        data = json.loads(output)
        self.assertEqual(data["missing"], ["vuln-discovery", "web-pentest"])

    def test_unknown_signal_exit_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, _ = self.run_main(["--signal", "nope", "--work", str(work)])
        self.assertEqual(code, 2)

    def test_ready_exit_zero(self):
        plan = PLAN_BASE.replace(
            "| 方向 | 清单项 | 状态 | 证据/说明 |\n|---|---|---|---|\n",
            "| 方向 | 清单项 | 状态 | 证据/说明 |\n|---|---|---|---|\n"
            "| 认证 | A1 登录编码 | done | evidence/src/login.txt |\n",
        ).replace(
            "| recon | 10:01 | 目标 | 强制 |\n",
            "| recon | 10:01 | 目标 | 强制 |\n"
            "| vuln-discovery | 10:02 | 清单 | 强制 |\n"
            "| web-pentest | 10:03 | HTTP | 强制 |\n",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            code, _ = self.run_main(["--signal", "web", "--work", str(work)])
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
