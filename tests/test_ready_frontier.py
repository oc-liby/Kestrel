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
        # 基线中的服务/版本都已识别，不再重复推荐服务识别。
        self.assertNotIn("service_fingerprint", actions)
        self.assertIn("http_probe", actions)
        blocked = {item["action"]: item for item in result["blocked"]}
        self.assertIn("hypothesis_confirmed", blocked["exploit_deliver"]["missing"])
        manual = {item["action"]: item for item in result["manual"]}
        self.assertIn("user_confirmed_end", manual["cleanup"]["manual"])
        self.assertNotIn("cleanup", blocked)

    def per_port_graph(self):
        return {
            "schema_version": 1,
            "conditions": {
                "ports_found": {
                    "source": "plan", "table": "asset_baseline",
                    "test": "table_exists",
                },
            },
            "actions": [{
                "id": "service_fingerprint", "label": "服务识别",
                "requires": ["ports_found"],
                "emits": ["service_identified", "version_known"],
                "expand": "per_port", "parallel_group": "per_port",
                "rate": "max_rate_share", "priority": 0,
            }],
        }

    def test_per_port_includes_unidentified_baseline_port(self):
        plan = """# P

## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 |  |  |  | e |
| 22 | ssh |  | - | e |

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | t | 22 | ssh | - | - | service | untested | - | 识别 |
"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(self.per_port_graph(), work)
        targets = [item["target"] for item in result["ready"]]
        # 80 未识别必须出现；22 版本为空仍需复核。
        self.assertEqual(sorted(targets), ["22", "80"])

    def test_per_port_filters_fully_identified_ports(self):
        plan = """# P

## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | http | nginx 1.24 | demo | e |
| 22 | ssh | OpenSSH 8.9 | - | e |
"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(self.per_port_graph(), work)
        self.assertEqual(result["ready"], [])

    def test_real_graph_filters_completed_ports(self):
        graph_path = (
            SCRIPTS.parent / "references" / "execution-graph.generated.json")
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        plan = """# P

## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 |  |  |  | e |
| 8080 | http | nginx 1.2 | demo | e |
| 22 | ssh | OpenSSH 9 | - | e |

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | t | 22 | ssh | - | - | service | untested | - | 识别 |
"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(graph, work)
        fingerprints = [
            item["target"] for item in result["ready"]
            if item["action"] == "service_fingerprint"
        ]
        probes = [
            item["target"] for item in result["ready"]
            if item["action"] == "http_probe"
        ]
        self.assertEqual(fingerprints, ["80"])
        self.assertEqual(probes, ["80"])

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
            "| 80 | http | nginx 1.24 | demo | evidence/src/80.html |",
            "| 80 |  |  | demo | evidence/src/80.html |",
        ).replace(
            "| 22 | ssh | OpenSSH 8.9 | - | evidence/src/nmap.txt |",
            "| 22 |  |  | - | evidence/src/nmap.txt |",
        ).replace(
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

    def test_covers_open_ports_requires_ledger_superset(self):
        plan = """# P

## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | http | nginx | t | e |
| 22 | ssh | openssh | - | e |

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | t | 80 | http | / | GET | info | untested | - | x |
"""
        self.assertFalse(ready_frontier.covers_open_ports(plan))
        full = plan + "| 2 | t | 22 | ssh | - | - | info | untested | - | y |\n"
        self.assertTrue(ready_frontier.covers_open_ports(full))

    def test_confirmed_exec_accepts_command_injection(self):
        plan = """# P

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | t | 80 | http | /ping | GET | command_injection | confirmed | evidence/x | - |
"""
        self.assertTrue(ready_frontier.any_confirmed_exec(plan))
        self.assertFalse(
            ready_frontier.any_confirmed_exec(
                plan.replace("command_injection", "auth_bypass")
            )
        )

    def test_completed_instances_disappear(self):
        plan = PLAN.replace(
            "| 1 | t | 80 | http | /login | POST | auth_bypass | untested | - | 测认证 |",
            "| 1 | t | 80 | http | /login | POST | auth_bypass | confirmed | evidence/src/a | - |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(GRAPH, work)
        actions = [item["action"] for item in result["ready"]]
        self.assertNotIn("service_fingerprint", actions)
        self.assertNotIn("http_probe", actions)
        self.assertIn("lateral_move", actions)

    def test_per_target_without_untested_edges_not_ready(self):
        env_map = ENV_MAP.replace(
            "| E-01 | N-01 → N-02 | network | 同网段 | untested | - |",
            "| E-01 | N-01 → N-02 | network | 同网段 | confirmed | evidence/src/e1 |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, env_map=env_map)
            result = ready_frontier.compute(GRAPH, work)
        actions = [item["action"] for item in result["ready"]]
        self.assertNotIn("lateral_move", actions)

    def test_service_filter_limits_http_ports(self):
        plan = PLAN.replace(
            "| 2 | t | 22 | ssh | - | - | default_credential | confirmed | evidence/src/22.txt | 无 |",
            "| 2 | t | 22 | ssh | - | - | default_credential | untested | - | 测口令 |",
        )
        graph = {
            "schema_version": 1,
            "conditions": {
                "http_confirmed": {
                    "source": "plan", "table": "asset_baseline",
                    "test": "any_http_port",
                },
            },
            "actions": [{
                "id": "dir_bruteforce", "label": "目录爆破",
                "requires": ["http_confirmed"], "emits": [],
                "expand": "per_port", "service_filter": "http",
                "parallel_group": "per_port", "priority": 2,
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(graph, work)
        targets = [item["target"] for item in result["ready"]]
        self.assertEqual(targets, ["80"])

    def test_global_action_completes_by_emits(self):
        graph = {
            "schema_version": 1,
            "conditions": {
                "e1": {
                    "source": "plan", "table": "asset_baseline",
                    "test": "table_exists",
                },
            },
            "actions": [{
                "id": "prep", "label": "准备", "requires": [],
                "emits": ["e1"], "expand": "global",
                "parallel_group": "none", "priority": 0,
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = ready_frontier.compute(graph, work)
        self.assertIn("prep", result["completed"])
        self.assertEqual(result["ready"], [])

    def test_placeholder_values_are_not_treated_as_identified(self):
        plan = """# P

## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | unknown | - | - | e |
| 22 | unknown | - | unknown | e |
"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(self.per_port_graph(), work)
        targets = [item["target"] for item in result["ready"]]
        self.assertEqual(sorted(targets), ["22", "80"])

    def test_dir_bruteforce_not_completed_by_any_endpoint(self):
        plan = PLAN.replace(
            "| 1 | t | 80 | http | /login | POST | auth_bypass | untested | - | 测认证 |",
            "| 1 | t | 80 | http | /a | GET | auth_bypass | confirmed | evidence/src/a | - |",
        )
        graph = {
            "schema_version": 1,
            "conditions": {
                "http_confirmed": {
                    "source": "plan", "table": "asset_baseline",
                    "test": "any_http_port",
                },
            },
            "actions": [{
                "id": "dir_bruteforce", "label": "目录爆破",
                "requires": ["http_confirmed"], "emits": ["endpoint_found"],
                "expand": "per_port", "service_filter": "http",
                "parallel_group": "per_port", "priority": 2,
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(graph, work)
        targets = [item["target"] for item in result["ready"]]
        self.assertEqual(targets, ["80"])

    def test_rate_weights_split_budget(self):
        graph = {
            "schema_version": 1,
            "conditions": {
                "ports_found": {
                    "source": "plan", "table": "asset_baseline",
                    "test": "table_exists",
                },
            },
            "actions": [
                {
                    "id": "a", "label": "A", "requires": ["ports_found"],
                    "emits": [], "expand": "global", "parallel_group": "none",
                    "rate": "scan_rate_share", "rate_weight": 1.0, "priority": 1,
                },
                {
                    "id": "b", "label": "B", "requires": ["ports_found"],
                    "emits": [], "expand": "global", "parallel_group": "none",
                    "rate": "scan_rate_share", "rate_weight": 0.3, "priority": 2,
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = ready_frontier.compute(graph, work)
        plan = result["rate_plan"]["scan_rate"]
        self.assertEqual(
            [share["limit"] for share in plan["shares"]], [3800, 1100])

    def test_sensitive_target_downsamples_active_tasks(self):
        plan = PLAN.replace(
            "| 80 | http | nginx 1.24 | demo | evidence/src/80.html |",
            "| 80 | http | cloudflare | demo | evidence/src/80.html |",
        )
        graph = {
            "schema_version": 1,
            "conditions": {
                "ports_found": {
                    "source": "plan", "table": "asset_baseline",
                    "test": "table_exists",
                },
            },
            "actions": [
                {
                    "id": "a", "label": "A", "requires": ["ports_found"],
                    "emits": [], "expand": "global", "parallel_group": "none",
                    "rate": "scan_rate_share", "rate_weight": 1.0, "priority": 1,
                },
                {
                    "id": "b", "label": "B", "requires": ["ports_found"],
                    "emits": [], "expand": "global", "parallel_group": "none",
                    "rate": "scan_rate_share", "rate_weight": 0.3, "priority": 2,
                },
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(graph, work)
            text = ready_frontier.format_text(result)
        self.assertTrue(result["sensitive"])
        self.assertEqual(
            [share["weight"] for share in result["rate_plan"]["scan_rate"]["shares"]],
            [0.5, 0.3],
        )
        self.assertIn("敏感目标：是", text)
        self.assertIn("权重0.5", text)

    def test_risk_order_within_priority(self):
        plan = PLAN.replace(
            "| 1 | t | 80 | http | /login | POST | auth_bypass | untested | - | 测认证 |",
            "| 1 | t | 80 | http | /rce | POST | rce | untested | - | 测RCE |\n"
            "| 2 | t | 80 | http | /auth | POST | auth_bypass | untested | - | 测认证 |",
        )
        graph = {
            "schema_version": 1,
            "conditions": {
                "hypothesis_created": {
                    "source": "plan", "table": "hypothesis", "test": "any_row",
                },
            },
            "actions": [{
                "id": "verify", "label": "验证",
                "requires": ["hypothesis_created"], "emits": [],
                "expand": "per_endpoint", "parallel_group": "per_endpoint",
                "priority": 3,
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=plan)
            result = ready_frontier.compute(graph, work)
        targets = [item["target"] for item in result["ready"]]
        self.assertIn("/rce", targets[0])

    def test_format_text_shows_groups(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            result = ready_frontier.compute(GRAPH, work)
            text = ready_frontier.format_text(result)
        self.assertIn("并行组：", text)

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

    def test_shell_obtained_from_channel_or_findings(self):
        """shell_obtained 不只看账本类别：通道表实填或 findings confirmed 也算。"""
        channel_plan = (
            "## 通道判定\n\n"
            "| S 级 | 位置 | 下一动作 T 级 | decision | fallback | cleanup_status |\n"
            "|---|---|---|---|---|---|\n"
            "| S0 | 容器 | T0 | 直接执行 | 无 | retained |\n"
        )
        self.assertTrue(ready_frontier.any_confirmed_exec({"plan": channel_plan}))
        self.assertTrue(
            ready_frontier.any_confirmed_exec(
                {"plan": "", "findings": "## F-001 RCE — confirmed\n- 证据：x\n"}
            )
        )
        self.assertFalse(
            ready_frontier.any_confirmed_exec(
                {"plan": "", "findings": "## F-001 信息泄露 — candidate\n- 证据：x\n"}
            )
        )

    def test_shell_detection_uses_word_boundary(self):
        """source 含 rce 子串不算 shell；deserialization 是执行类。"""
        source_plan = (
            "## 攻击面账本\n\n"
            "| # | 类别 | 状态 |\n|---|---|---|\n"
            "| 1 | source | confirmed |\n"
        )
        deser_plan = (
            "## 攻击面账本\n\n"
            "| # | 类别 | 状态 |\n|---|---|---|\n"
            "| 1 | deserialization | confirmed |\n"
        )
        self.assertFalse(ready_frontier.any_confirmed_exec({"plan": source_plan}))
        self.assertTrue(ready_frontier.any_confirmed_exec({"plan": deser_plan}))
        custom_plan = source_plan.replace("| source |", "| my_shell |")
        self.assertFalse(ready_frontier.any_confirmed_exec({"plan": custom_plan}))

    def test_shell_findings_negation_not_counted(self):
        findings = (
            "## F-001 未获得 shell — confirmed\n"
            "- 已尝试 RCE，但未成功\n"
        )
        self.assertFalse(
            ready_frontier.any_confirmed_exec({"plan": "", "findings": findings})
        )

    def test_shell_findings_negated_execution_phrase(self):
        for title in (
            "## F-001 SSRF（无命令执行） — confirmed",
            "## F-001 SSRF (no command execution) — confirmed",
        ):
            findings = title + "\n- 状态：confirmed\n"
            self.assertFalse(
                ready_frontier.any_confirmed_exec(
                    {"plan": "", "findings": findings}),
                title,
            )

    def test_shell_findings_ignores_body_mentions(self):
        """正文提到 RCE 不构成执行能力；中文类别标题可以。"""
        body_mention = (
            "## F-001 反射型 XSS — confirmed\n"
            "- 状态：confirmed\n"
            "- 备注：未发现 RCE\n"
        )
        chinese_exec = (
            "## F-004 命令注入 — confirmed\n"
            "- 状态：confirmed\n"
            "- 证据：evidence/src/x.txt\n"
        )
        english_exec = (
            "## F-005 Command Execution — confirmed\n"
            "- 状态：confirmed\n"
        )
        self.assertFalse(
            ready_frontier.any_confirmed_exec(
                {"plan": "", "findings": body_mention})
        )
        self.assertTrue(
            ready_frontier.any_confirmed_exec(
                {"plan": "", "findings": chinese_exec})
        )
        self.assertTrue(
            ready_frontier.any_confirmed_exec(
                {"plan": "", "findings": english_exec})
        )

    def test_instance_gate_marks_uncovered_endpoint(self):
        """全局假设 confirmed 时，未覆盖的端点仍就绪但标注需确认。"""
        graph = {
            "schema_version": 1,
            "conditions": {
                "hypothesis_confirmed": {
                    "source": "plan", "table": "hypothesis", "test": "any_confirmed",
                },
            },
            "actions": [{
                "id": "exploit_deliver", "label": "利用投递",
                "requires": ["hypothesis_confirmed"],
                "emits": ["shell_obtained"], "expand": "per_endpoint",
                "instance_gate": "hypothesis_confirmed",
                "parallel_group": "none", "priority": 1,
            }],
        }
        matched_plan = PLAN.replace(
            "| H-01 | 账本 #1 | /login | auth_bypass | 无 | 登录 | 测试 | 响应 | untested | - |",
            "| H-01 | 账本 #1 | /login | auth_bypass | 无 | 登录 | 测试 | 响应 | confirmed | - |",
        )
        other_plan = matched_plan.replace(
            "| /login | auth_bypass |", "| /other | auth_bypass |"
        ).replace("| 账本 #1 |", "| 账本 #2 |")
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=matched_plan)
            matched = ready_frontier.compute(graph, work)
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan=other_plan)
            unmatched = ready_frontier.compute(graph, work)
        self.assertTrue(all(item["instance_matched"] for item in matched["ready"]))
        self.assertTrue(unmatched["ready"])
        self.assertTrue(
            all(not item["instance_matched"] for item in unmatched["ready"])
        )
        self.assertTrue(
            all("warning" in item for item in unmatched["ready"])
        )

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

    def test_confirm_end_unlocks_manual_action(self):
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
            code, output = self.run_main(
                ["--work", str(work), "--confirm-end", "--json"], graph=graph
            )
        self.assertEqual(code, 0)
        data = json.loads(output)
        self.assertEqual([item["action"] for item in data["ready"]], ["cleanup"])

    def test_missing_plan_exit_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _ = self.run_main(["--work", tmp])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
