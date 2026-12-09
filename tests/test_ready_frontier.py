#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ready_frontier.py 的回归测试。"""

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
import ready_frontier  # noqa: E402

GRAPH = {
    "schema_version": 1,
    "conditions": {
        "asset_baseline_complete": {
            "source": "plan", "table": "asset_baseline", "test": "covers_open_ports",
        },
        "service_identified": {
            "source": "plan", "table": "asset_baseline", "test": "service_filled",
        },
        "endpoint_found": {
            "source": "plan", "table": "attack_ledger", "test": "any_row",
        },
        "hypothesis_confirmed": {
            "source": "plan", "table": "hypothesis", "test": "any_confirmed",
        },
        "permission_ledger": {
            "source": "plan", "table": "permission_ledger", "test": "any_confirmed",
        },
        "user_confirmed_end": {"source": "plan", "test": "manual"},
    },
    "actions": [
        {
            "id": "port_scan", "label": "全端口扫描", "requires": [],
            "emits": ["ports_found"], "done_when": "asset_baseline_complete",
            "expand": "global", "parallel_group": "none", "priority": 0,
        },
        {
            "id": "service_fingerprint", "label": "服务识别",
            "requires": ["asset_baseline_complete"],
            "emits": ["service_identified"], "expand": "per_port",
            "parallel_group": "per_port", "rate": "max_rate_share", "priority": 0,
        },
        {
            "id": "http_probe", "label": "HTTP 指纹",
            "requires": ["service_identified"],
            "emits": ["http_confirmed"], "expand": "per_endpoint",
            "parallel_group": "per_endpoint", "priority": 1,
        },
        {
            "id": "exploit_deliver", "label": "利用投递",
            "requires": ["hypothesis_confirmed"],
            "emits": ["shell_obtained"], "expand": "per_endpoint",
            "parallel_group": "none", "priority": 1, "approval": "constitution",
        },
        {
            "id": "lateral_move", "label": "横向移动",
            "requires": ["permission_ledger"],
            "emits": ["new_host_access"], "expand": "per_target",
            "parallel_group": "per_target", "priority": 2,
        },
        {
            "id": "cleanup", "label": "清理", "requires": ["user_confirmed_end"],
            "emits": [], "expand": "global", "parallel_group": "none", "priority": 9,
        },
    ],
}

PLAN = """# 交战计划

## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | http | nginx 1.24 | demo | evidence/src/80.html |
| 22 | ssh | OpenSSH 8.9 | - | evidence/src/nmap.txt |

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | t | 80 | http | /login | POST | auth_bypass | untested | - | 测认证 |
| 2 | t | 22 | ssh | - | - | default_credential | confirmed | evidence/src/22.txt | 无 |

## 假设

| # | 来源 | 攻击面 | 漏洞类 | 身份路径 | 可观察信号 | 验证方法 | 预期证据 | 状态 | 结论 |
|---|---|---|---|---|---|---|---|---|---|
| H-01 | 账本 #1 | /login | auth_bypass | 无 | 登录 | 测试 | 响应 | untested | - |

## 权限账本

| # | 身份/凭据 | 类型 | 来源 | 可达范围 | 当前层 | 权限 | 证据 | 状态 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | svc | 口令 | /login | /24 | host | user | evidence/src/login.txt | confirmed | 复用 |
"""

ENV_MAP = """# 环境地图

## 边

| ID | 从 → 到 | 类型 | 条件 | 状态 | 证据 |
|---|---|---|---|---|---|
| E-01 | N-01 → N-02 | network | 同网段 | untested | - |
| E-02 | N-02 → N-03 | network | 已通 | confirmed | evidence/src/e2 |
"""

ROE = """engagement:
  target: "t"
  max_rate: 3000
  scan_rate: 5000
"""


def make_work(tmp, plan=PLAN, env_map=ENV_MAP, roe=ROE):
    work = Path(tmp)
    (work / "plan.md").write_text(plan, encoding="utf-8")
    (work / "env-map.md").write_text(env_map, encoding="utf-8")
    (work / "roe.yaml").write_text(roe, encoding="utf-8")
    return work


class ComputeTest(unittest.TestCase):
    def test_ready_blocked_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = ready_frontier.compute(GRAPH, work)
        self.assertIn("port_scan", result["completed"])
        actions = {item["action"] for item in result["ready"]}
        self.assertIn("service_fingerprint", actions)
        self.assertIn("http_probe", actions)
        blocked = {item["action"]: item for item in result["blocked"]}
        self.assertIn("hypothesis_confirmed", blocked["exploit_deliver"]["missing"])
        self.assertIn("user_confirmed_end", blocked["cleanup"]["manual"])

    def test_per_port_expands_pending_ledger_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = ready_frontier.compute(GRAPH, work)
        targets = [
            item["target"] for item in result["ready"]
            if item["action"] == "service_fingerprint"
        ]
        self.assertEqual(targets, ["80"])

    def test_per_endpoint_expands_pending_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = ready_frontier.compute(GRAPH, work)
        targets = [
            item["target"] for item in result["ready"]
            if item["action"] == "http_probe"
        ]
        self.assertEqual(len(targets), 1)
        self.assertIn("#1", targets[0])

    def test_per_target_expands_untested_edges(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = ready_frontier.compute(GRAPH, work)
        targets = [
            item["target"] for item in result["ready"]
            if item["action"] == "lateral_move"
        ]
        self.assertEqual(len(targets), 1)
        self.assertIn("E-01", targets[0])

    def test_group_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = ready_frontier.compute(GRAPH, work, group="per_endpoint")
        actions = {item["action"] for item in result["ready"]}
        self.assertEqual(actions, {"http_probe"})

    def test_rate_plan_splits_budget(self):
        plan = PLAN.replace(
            "| 2 | t | 22 | ssh | - | - | default_credential | confirmed | evidence/src/22.txt | 无 |",
            "| 2 | t | 22 | ssh | - | - | default_credential | untested | - | 测 SSH |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(GRAPH, work)
        fingerprints = [
            item for item in result["ready"]
            if item["action"] == "service_fingerprint"
        ]
        self.assertEqual(len(fingerprints), 2)
        self.assertEqual(result["rate_plan"]["max_rate"]["tasks"], 2)
        self.assertEqual(result["rate_plan"]["max_rate"]["per_task"], 1500)

    def test_approval_marked_but_not_blocking(self):
        plan = PLAN.replace(
            "| H-01 | 账本 #1 | /login | auth_bypass | 无 | 登录 | 测试 | 响应 | untested | - |",
            "| H-01 | 账本 #1 | /login | auth_bypass | 无 | 登录 | 测试 | 响应 | confirmed | P-01 |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(GRAPH, work)
        exploit = [
            item for item in result["ready"]
            if item["action"] == "exploit_deliver"
        ]
        self.assertTrue(exploit)
        self.assertEqual(exploit[0]["approval"], "constitution")

    def test_missing_plan_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ready_frontier.FrontierError):
                ready_frontier.compute(GRAPH, Path(tmp))


class MainTest(unittest.TestCase):
    def run_main(self, args, graph=GRAPH):
        with tempfile.TemporaryDirectory() as tmp:
            graph_path = Path(tmp) / "execution-graph.generated.json"
            graph_path.write_text(
                json.dumps(graph, ensure_ascii=False), encoding="utf-8"
            )
            with mock.patch.object(ready_frontier, "GRAPH_JSON", graph_path):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    code = ready_frontier.main(args)
                return code, out.getvalue()

    def test_ready_exit_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, output = self.run_main(["--work", str(work)])
        self.assertEqual(code, 0)
        self.assertIn("就绪", output)

    def test_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, output = self.run_main(["--work", str(work), "--json"])
        self.assertEqual(code, 0)
        data = json.loads(output)
        self.assertIn("ready", data)
        self.assertIn("rate_plan", data)

    def test_all_blocked_exit_one(self):
        graph = {
            "schema_version": 1,
            "conditions": {"user_confirmed_end": {"source": "plan", "test": "manual"}},
            "actions": [{
                "id": "cleanup", "label": "清理", "requires": ["user_confirmed_end"],
                "emits": [], "expand": "global", "parallel_group": "none",
                "priority": 9,
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, _ = self.run_main(["--work", str(work)], graph=graph)
        self.assertEqual(code, 1)

    def test_missing_plan_exit_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _ = self.run_main(["--work", tmp])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
