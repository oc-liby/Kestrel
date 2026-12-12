#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_artifacts 通道判定触发的回归 fixture。

使用标准库 unittest，不依赖 pytest：
    python tests/test_check_artifacts.py -v
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(
    0,
    str(
        Path(__file__).resolve().parent.parent
        / "skills"
        / "pentest-flow"
        / "scripts"
    ),
)
import check_artifacts  # noqa: E402


def build_plan(category: str, with_channel: bool) -> str:
    """生成一份最小 plan.md，只用于验证通道判定触发。"""
    channel = ""
    if with_channel:
        channel = """## 通道判定

| S 级 | 位置 | 下一动作 T 级 | decision | fallback | cleanup_status |
|---|---|---|---|---|---|
| S0 | 容器 | T0 | 直接执行 | 无 | n/a |

"""
    return f"""<!-- artifact_contract: 3 -->
## 资产基线
| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | app | 1.0 | demo | evidence/x.txt |

## 攻击面账本
| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 10.0.0.5 | 80 | app | /x | GET | {category} | confirmed | evidence/x.txt | - |

## 技能加载
| 技能 | 时间 | 触发信号 | 依据 |
|---|---|---|---|
| pentest-flow | 10:00 | 开始 | 主流程 |

## 深度清单
| 方向 | 清单项 | 状态 | 证据/说明 |
|---|---|---|---|
| 基础 | S1 | done | evidence/x.txt |

## 覆盖清单
| 类别 | 状态 |
|---|---|
| sqli | negative |

{channel}## 复盘
- 轮次 1：账本 #1 有证据
- 轮次 2：清单 S1 完成
- 轮次 3：证据已落盘
- 轮次 4：negative 有理由
- 轮次 5：无新方向

## 结束检查
| # | 检查项 | 输出 | 状态 |
|---|---|---|---|
| 1 | a | x | PASS |
| 2 | b | x | PASS |
| 3 | c | x | PASS |
| 4 | d | x | PASS |
| 5 | e | x | PASS |
| 6 | f | x | PASS |
| 7 | g | x | PASS |
| 8 | h | x | PASS |
| 9 | i | x | PASS |
| 10 | j | x | PASS |
| 11 | k | x | PASS |
| 12 | l | x | PASS |
| 13 | m | x | PASS |
| 14 | n | x | PASS |
"""


class ChannelDecisionTriggerTest(unittest.TestCase):
    """验证检查器只在执行类 confirmed 行上要求通道判定表。"""

    def findings_for(self, category: str, with_channel: bool = False):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "roe.yaml").write_text(
                'engagement:\n  target: "10.0.0.5"\n', encoding="utf-8"
            )
            (work / "findings.md").write_text("# findings\n", encoding="utf-8")
            (work / "evidence").mkdir()
            (work / "evidence" / "x.txt").write_text("proof\n", encoding="utf-8")
            (work / "plan.md").write_text(
                build_plan(category, with_channel), encoding="utf-8"
            )
            ctx = check_artifacts.build_context(str(work), stage="active")
            fails, warnings = check_artifacts.run_rules(ctx)
            return fails + warnings

    def assert_no_channel_issue(self, category: str) -> None:
        hits = [
            f for f in self.findings_for(category)
            if f.rule_id == "structure.channel_required"
        ]
        self.assertFalse(hits, f"{category} 不应触发通道判定: {hits}")

    def assert_channel_required(self, category: str) -> None:
        hits = [
            f for f in self.findings_for(category)
            if f.rule_id == "structure.channel_required"
        ]
        self.assertTrue(hits, f"{category} 应触发通道判定")

    def test_source_does_not_trigger(self) -> None:
        """source 含 rce 子串，但不应被当成 RCE。"""
        self.assert_no_channel_issue("source")

    def test_resource_does_not_trigger(self) -> None:
        """resource 含 rce 子串，但不应被当成 RCE。"""
        self.assert_no_channel_issue("resource")

    def test_rce_requires_channel_table(self) -> None:
        self.assert_channel_required("rce")

    def test_webshell_requires_channel_table(self) -> None:
        self.assert_channel_required("webshell")

    def test_cmd_injection_requires_channel_table(self) -> None:
        self.assert_channel_required("cmd_injection")

    def test_rce_with_channel_table_passes(self) -> None:
        hits = [
            f for f in self.findings_for("rce", with_channel=True)
            if f.rule_id == "structure.channel_required"
        ]
        self.assertFalse(hits, f"有通道判定表时不应再报: {hits}")


def build_k8s_plan(with_hyp=True, with_perm=True, hyp_conclusion="进路径 P-01"):
    """K8s 交战最小 plan：技能加载含 k8s-container，权限账本当前层 pod。"""
    hyp = ""
    if with_hyp:
        hyp = f"""## 假设
| # | 来源 | 攻击面 | 漏洞类 | 身份路径 | 可观察信号 | 验证方法 | 预期证据 | 状态 | 结论 |
|---|---|---|---|---|---|---|---|---|---|
| H-01 | 账本 #1 | 80 /x | rce | 无→pod | 回显 | id | evidence/x.txt | confirmed | {hyp_conclusion} |

"""
    perm = ""
    if with_perm:
        perm = """## 权限账本
| # | 身份/凭据 | 类型 | 来源 | 可达范围 | 当前层 | 权限 | 证据 | 状态 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | sa | token | sa 挂载 | ns | pod | list | evidence/x.txt | confirmed | - |

"""
    return f"""<!-- artifact_contract: 3 -->
## 资产基线
| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | app | 1.0 | demo | evidence/x.txt |

## 攻击面账本
| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 10.0.0.5 | 80 | app | /x | GET | rce | confirmed | evidence/x.txt | - |

## 技能加载
| 技能 | 时间 | 触发信号 | 依据 |
|---|---|---|---|
| pentest-flow | 10:00 | 开始 | 主流程 |
| k8s-container | 10:01 | 6443 | 强制 |

{hyp}{perm}## 深度清单
| 方向 | 清单项 | 状态 | 证据/说明 |
|---|---|---|---|
| 基础 | S1 | done | evidence/x.txt |

## 覆盖清单
| 类别 | 状态 |
|---|---|
| sqli | negative |

## 通道判定
| S 级 | 位置 | 下一动作 T 级 | decision | fallback | cleanup_status |
|---|---|---|---|---|---|
| S0 | 容器 | T0 | 直接执行 | 无 | n/a |

## 复盘
- 轮次 1：账本 #1 有证据
- 轮次 2：清单 S1 完成
- 轮次 3：证据已落盘
- 轮次 4：negative 有理由
- 轮次 5：无新方向

## 结束检查
| # | 检查项 | 输出 | 状态 |
|---|---|---|---|
| 1 | a | x | PASS |
| 2 | b | x | PASS |
| 3 | c | x | PASS |
| 4 | d | x | PASS |
| 5 | e | x | PASS |
| 6 | f | x | PASS |
| 7 | g | x | PASS |
| 8 | h | x | PASS |
| 9 | i | x | PASS |
| 10 | j | x | PASS |
| 11 | k | x | PASS |
| 12 | l | x | PASS |
| 13 | m | x | PASS |
| 14 | n | x | PASS |
"""


def build_attack_path(with_evidence=True, blocked=False):
    evidence = "evidence/x.txt" if with_evidence else "-"
    status = "blocked" if blocked else "confirmed"
    note = "已尝试 3 条" if blocked else "-"
    return f"""## 路径

| # | 入口 | 中间节点 | 目标 | 所需权限/凭据 | 证据 | 状态 | 影响 |
|---|---|---|---|---|---|---|---|
| P-01 | 80 /x（账本 #1） | pod → SA | cluster-admin | 权限 #1 | {evidence} | {status} | 全集群 |
| P-02 | 6443 匿名 | - | kubelet | 无 | evidence/x.txt | n/a | {note} |
"""


class K8sEngagementTest(unittest.TestCase):
    """K8s 交战：假设 / 权限账本 / attack-path / cleanup 强制。"""

    def issues_for(self, plan=None, attack_path=None, cleanup=True):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "roe.yaml").write_text(
                'engagement:\n  target: "10.0.0.5"\ngoal: {highest_control: cluster-admin}\n',
                encoding="utf-8",
            )
            (work / "findings.md").write_text("# findings\n", encoding="utf-8")
            (work / "evidence").mkdir()
            (work / "evidence" / "x.txt").write_text("proof\n", encoding="utf-8")
            (work / "plan.md").write_text(plan or build_k8s_plan(), encoding="utf-8")
            if attack_path is not None:
                (work / "attack-path.md").write_text(attack_path, encoding="utf-8")
            if cleanup:
                (work / "cleanup.md").write_text("# cleanup\n", encoding="utf-8")
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warnings = check_artifacts.run_rules(ctx)
            return fails, warnings

    @staticmethod
    def messages(findings):
        return [finding.message for finding in findings]

    def test_full_k8s_passes(self) -> None:
        fails, _ = self.issues_for(attack_path=build_attack_path())
        self.assertFalse(
            [m for m in self.messages(fails) if "K8s 交战" in m], fails
        )

    def test_missing_hypothesis_fails(self) -> None:
        fails, _ = self.issues_for(
            plan=build_k8s_plan(with_hyp=False),
            attack_path=build_attack_path(),
        )
        self.assertTrue([m for m in self.messages(fails) if "假设" in m], fails)

    def test_missing_permission_ledger_fails(self) -> None:
        fails, _ = self.issues_for(
            plan=build_k8s_plan(with_perm=False),
            attack_path=build_attack_path(),
        )
        self.assertTrue(
            [m for m in self.messages(fails) if "权限账本" in m], fails
        )

    def test_missing_attack_path_fails(self) -> None:
        fails, _ = self.issues_for(attack_path=None)
        self.assertTrue(
            [m for m in self.messages(fails) if "attack-path.md" in m], fails
        )

    def test_missing_cleanup_fails(self) -> None:
        fails, _ = self.issues_for(
            attack_path=build_attack_path(), cleanup=False
        )
        self.assertTrue(
            [m for m in self.messages(fails) if "cleanup.md" in m], fails
        )

    def test_old_product_warns_only(self) -> None:
        fails, warnings = self.issues_for(
            plan=build_plan("rce", with_channel=True),
            attack_path=None,
        )
        self.assertFalse(
            [m for m in self.messages(fails) if "K8s 交战" in m], fails
        )
        # 非 K8s 产物不应触发 K8s 强制；条件章节缺失仍按普通规则提示。
        self.assertFalse(
            [m for m in self.messages(warnings) if "K8s 交战" in m], warnings
        )

    def test_permission_blocked_without_attempt_fails(self) -> None:
        plan = build_k8s_plan().replace(
            "| 1 | sa | token | sa 挂载 | ns | pod | list | evidence/x.txt | confirmed | - |",
            "| 1 | sa | token | sa 挂载 | ns | pod | list | - | blocked | - |",
        )
        fails, _ = self.issues_for(
            plan=plan, attack_path=build_attack_path()
        )
        self.assertTrue(
            [m for m in self.messages(fails) if "blocked 但无" in m], fails
        )

    def test_attack_path_without_evidence_fails(self) -> None:
        fails, _ = self.issues_for(
            attack_path=build_attack_path(with_evidence=False)
        )
        self.assertTrue([m for m in self.messages(fails) if "无证据" in m], fails)

    def test_attack_path_blocked_without_attempt_fails(self) -> None:
        fails, _ = self.issues_for(attack_path=build_attack_path(blocked=True))
        self.assertTrue(
            [m for m in self.messages(fails) if "blocked 但无" in m], fails
        )

    def test_hypothesis_heading_without_table_fails(self) -> None:
        """只有标题没有表头，不算 K8s 假设表。"""
        plan = build_k8s_plan(with_hyp=False).replace(
            "## 深度清单", "## 假设\n\n## 深度清单"
        )
        fails, _ = self.issues_for(
            plan=plan, attack_path=build_attack_path()
        )
        self.assertTrue(
            [m for m in self.messages(fails) if "假设 表" in m], fails
        )

    def test_hypothesis_path_ref_missing_fails(self) -> None:
        plan = build_k8s_plan(hyp_conclusion="进路径 P-99")
        fails, _ = self.issues_for(
            plan=plan, attack_path=build_attack_path()
        )
        self.assertTrue([m for m in self.messages(fails) if "P-99" in m], fails)


def build_env_map(node_status="confirmed", edge_status="confirmed",
                  target_status="untested", with_evidence=True):
    """生成最小 env-map.md，用于格式检查回归。"""
    evidence = "`evidence/x.txt`" if with_evidence else "-"
    return f"""# 环境心智地图 — OC-test

## 元数据

| 项 | 值 |
|---|---|
| 当前节点 | N-01 |
| 当前权限 | user |
| 当前通道 | S0 |

## 节点

| ID | 类型 | 地址 | 归属 | 版本/指纹 | 权限 | 凭据 | 状态 | 证据 |
|---|---|---|---|---|---|---|---|---|
| N-01 | app | 10.0.0.5:80 | target | demo 1.0 | anonymous | - | {node_status} | {evidence} |

## 边

| ID | 从 → 到 | 类型 | 条件 | 状态 | 证据 |
|---|---|---|---|---|---|
| E-01 | N-01 → N-02 | network | 双网卡 | {edge_status} | {evidence} |

## 目标

| ID | 目标 | 位置 | 通向它的边 | 状态 |
|---|---|---|---|---|
| G-01 | host SSH | N-02 | E-01 | {target_status} |
"""


class EnvMapFormatTest(unittest.TestCase):
    """env-map.md 可选格式检查：存在才校验，不存在按 has_exec 判定。"""

    def findings_for(self, env_map=None, category="rce", with_channel=True):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "roe.yaml").write_text(
                'engagement:\n  target: "10.0.0.5"\n', encoding="utf-8"
            )
            (work / "findings.md").write_text("# findings\n", encoding="utf-8")
            (work / "evidence").mkdir()
            (work / "evidence" / "x.txt").write_text("proof\n", encoding="utf-8")
            (work / "plan.md").write_text(
                build_plan(category, with_channel=with_channel), encoding="utf-8"
            )
            if env_map is not None:
                (work / "env-map.md").write_text(env_map, encoding="utf-8")
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warnings = check_artifacts.run_rules(ctx)
            return [
                finding for finding in fails + warnings
                if finding.rule_id == "structure.env_map.tables"
            ]

    @staticmethod
    def messages(findings):
        return [finding.message for finding in findings]

    def test_missing_env_map_fails_with_exec(self) -> None:
        """已有执行能力时 env-map 是强制产物。"""
        hits = self.findings_for()
        self.assertTrue(
            [m for m in self.messages(hits) if "缺少 env-map.md" in m], hits
        )

    def test_missing_env_map_passes_without_exec(self) -> None:
        self.assertEqual(
            self.findings_for(category="source", with_channel=False), []
        )

    def test_valid_env_map_passes(self) -> None:
        self.assertEqual(self.findings_for(build_env_map()), [])

    def test_missing_node_table_fails(self) -> None:
        text = build_env_map().replace("## 节点", "## 节点X")
        hits = self.findings_for(text)
        self.assertTrue(
            [m for m in self.messages(hits) if "## 节点" in m], hits
        )

    def test_invalid_status_fails(self) -> None:
        hits = self.findings_for(build_env_map(node_status="open"))
        self.assertTrue([m for m in self.messages(hits) if "状态非法" in m], hits)

    def test_confirmed_without_evidence_fails(self) -> None:
        hits = self.findings_for(build_env_map(with_evidence=False))
        self.assertTrue([m for m in self.messages(hits) if "无证据" in m], hits)

    def test_negative_without_evidence_fails(self) -> None:
        hits = self.findings_for(
            build_env_map(node_status="negative", with_evidence=False)
        )
        self.assertTrue([m for m in self.messages(hits) if "无证据" in m], hits)

    def test_empty_status_fails(self) -> None:
        hits = self.findings_for(build_env_map(node_status=""))
        self.assertTrue([m for m in self.messages(hits) if "状态为空" in m], hits)

    def test_blocked_without_attempt_fails(self) -> None:
        hits = self.findings_for(build_env_map(edge_status="blocked"))
        self.assertTrue(
            [m for m in self.messages(hits) if "blocked 但无已尝试" in m], hits
        )

    def test_blocked_attempt_wording(self) -> None:
        attempted = build_env_map(edge_status="blocked").replace(
            "| blocked | `evidence/x.txt` |", "| blocked | 尝试失败 |"
        )
        self.assertFalse(
            [m for m in self.messages(self.findings_for(attempted))
             if "blocked 但无已尝试" in m]
        )
        not_attempted = build_env_map(edge_status="blocked").replace(
            "| blocked | `evidence/x.txt` |", "| blocked | 未尝试 |"
        )
        self.assertTrue(
            [m for m in self.messages(self.findings_for(not_attempted))
             if "blocked 但无已尝试" in m]
        )
        combined = build_env_map(edge_status="blocked").replace(
            "| blocked | `evidence/x.txt` |",
            "| blocked | 已尝试 smbclient，未尝试分块传输 |",
        )
        self.assertFalse(
            [m for m in self.messages(self.findings_for(combined))
             if "blocked 但无已尝试" in m]
        )


def build_skeleton_plan() -> str:
    """空骨架 plan：章节与表头齐全，内容为空。"""
    rows = "\n".join(f"| {i} | - | - |  |" for i in range(1, 15))
    return f"""## 资产基线
| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|

## 攻击面账本
| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|

## 技能加载
| 技能 | 时间 | 触发信号 | 依据 |
|---|---|---|---|

## 深度清单
| 方向 | 清单项 | 状态 | 证据/说明 |
|---|---|---|---|

## 覆盖清单
| 类别 | 状态 |
|---|---|

## 复盘

## 结束检查
| # | 检查项 | 输出 | 状态 |
|---|---|---|---|
{rows}
"""


class ArtifactFormatTest(unittest.TestCase):
    """产物格式：findings 编号、结束检查 14 项、骨架/历史模式。"""

    def findings_for(self, findings_text, plan=None, stage="end", legacy=False):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "roe.yaml").write_text(
                'engagement:\n  target: "10.0.0.5"\n', encoding="utf-8"
            )
            (work / "findings.md").write_text(findings_text, encoding="utf-8")
            (work / "evidence").mkdir()
            (work / "evidence" / "x.txt").write_text("proof\n", encoding="utf-8")
            (work / "plan.md").write_text(
                plan or build_plan("rce", with_channel=True), encoding="utf-8"
            )
            ctx = check_artifacts.build_context(
                str(work), stage=stage, legacy=legacy
            )
            return check_artifacts.run_rules(ctx)

    @staticmethod
    def rule_ids(findings):
        return {finding.rule_id for finding in findings}

    def test_findings_requires_f_dash_format(self) -> None:
        fails, _ = self.findings_for(
            "## F1 未授权访问\n- 状态：confirmed\n- 证据：evidence/x.txt\n"
        )
        self.assertIn("findings.id.format", self.rule_ids(fails))

    def test_end_check_empty_status_fails(self) -> None:
        plan = build_plan("rce", with_channel=True).replace(
            "| 5 | e | x | PASS |", "| 5 | e | x |  |"
        )
        fails, _ = self.findings_for("# findings\n", plan=plan)
        self.assertIn("end_check.status_filled", self.rule_ids(fails))

    def test_findings_bare_f1_format(self) -> None:
        fails, _ = self.findings_for(
            "## F1\n- 状态：confirmed\n- 证据：evidence/x.txt\n"
        )
        self.assertIn("findings.id.format", self.rule_ids(fails))

    def test_f01_requires_padding(self) -> None:
        fails, _ = self.findings_for(
            "## F-01 标题\n- 状态：confirmed\n- 证据：evidence/x.txt\n"
        )
        self.assertIn("findings.id.format", self.rule_ids(fails))

    def test_allow_legacy_downgrades_findings_format(self) -> None:
        fails, warnings = self.findings_for(
            "## F1 未授权访问\n- 状态：confirmed\n- 证据：evidence/x.txt\n",
            legacy=True,
        )
        self.assertNotIn("findings.id.format", self.rule_ids(fails))
        self.assertIn("findings.id.format", self.rule_ids(warnings))

    def test_end_check_requires_14_items(self) -> None:
        plan = build_plan("rce", with_channel=True)
        plan = plan.replace("| 13 | m | x | PASS |\n", "").replace(
            "| 14 | n | x | PASS |\n", ""
        )
        fails, _ = self.findings_for("# findings\n", plan=plan)
        self.assertIn("end_check.items", self.rule_ids(fails))

    def test_end_check_ignores_verification_subsection(self) -> None:
        plan = build_plan("rce", with_channel=True) + "\n### 验证工具\n\nFAIL: 示例\n"
        fails, _ = self.findings_for("# findings\n", plan=plan)
        self.assertNotIn("end_check.no_fail", self.rule_ids(fails))

    def test_end_check_escaped_pipe_keeps_status_column(self) -> None:
        """输出列的 `\\|` 不应拆列，状态列仍可解析。"""
        plan = build_plan("rce", with_channel=True).replace(
            "| 2 | b | x | PASS |",
            "| 2 | b | grep -nE '\\| *(untested) *\\|' plan.md 无输出 | PASS |",
        )
        fails, _ = self.findings_for("# findings\n", plan=plan)
        self.assertNotIn("end_check.status_filled", self.rule_ids(fails))
        self.assertNotIn("end_check.status_enum", self.rule_ids(fails))

    def test_empty_channel_placeholder_does_not_trigger_has_exec(self) -> None:
        """模板预置的空通道表不应让 has_exec 恒真。"""
        plan = build_plan("source", with_channel=False).replace(
            "## 复盘",
            "## 通道判定\n\n"
            "| S 级 | 位置 | 下一动作 T 级 | decision | fallback | cleanup_status |\n"
            "|---|---|---|---|---|---|\n\n"
            "## 复盘",
        )
        fails, warnings = self.findings_for("# findings\n", plan=plan)
        self.assertNotIn(
            "structure.channel_required", self.rule_ids(fails + warnings)
        )

    def test_skeleton_accepts_empty_template(self) -> None:
        fails, warnings = self.findings_for(
            "# findings\n", plan=build_skeleton_plan(), stage="skeleton"
        )
        self.assertEqual(fails, [])
        # 骨架阶段允许“技能加载表为空”等 WARN，不阻塞生成。
        self.assertTrue(
            all(finding.severity == "warn" for finding in warnings), warnings
        )

    def test_wrapper_forwards_arguments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "roe.yaml").write_text(
                'engagement:\n  target: "10.0.0.5"\n', encoding="utf-8"
            )
            (work / "findings.md").write_text("# findings\n", encoding="utf-8")
            (work / "evidence").mkdir()
            (work / "plan.md").write_text(build_skeleton_plan(), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(
                        Path(__file__).resolve().parent.parent
                        / "tools"
                        / "check_artifacts.py"
                    ),
                    "--skeleton",
                    str(work),
                ],
                capture_output=True,
                # Windows 控制台默认 GBK，子进程输出含中文时需显式按 UTF-8 解码。
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("SKELETON PASS", result.stdout)


def build_active_plan():
    rows = "\n".join(f"| {i} | - | - |  |" for i in range(1, 15))
    categories = ["sqli", "xss", "csrf", "idor", "auth_bypass", "file_upload",
                  "path_traversal", "ssrf", "xxe", "ssti", "deserialization",
                  "request_smuggling", "race_condition", "info_disclosure",
                  "business_logic", "default_credential", "cve"]
    cov = "\n".join(f"| {c} | |" for c in categories)
    return f"""<!-- artifact_contract: 3 -->

## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | http | demo 1.0 | demo | evidence/src/x.txt |

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | untested | evidence/src/x.txt | 测试登录 |

## 深度清单

| 方向 | 清单项 | 状态 | 证据/说明 |
|---|---|---|---|
| 认证 | A1 | done | evidence/src/x.txt |

## 覆盖清单

| 类别 | 状态 |
|---|---|
{cov}

## 技能加载

| 技能 | 时间 | 触发信号 | 依据 |
|---|---|---|---|
| pentest-flow | 10:00 | 开始 | 主流程 |

## 复盘

## 结束检查

| # | 检查项 | 输出 | 状态 |
|---|---|---|---|
{rows}
"""


class ContractFrameworkTest(unittest.TestCase):
    def make_work(self, tmp, plan_text, findings_text="# findings\n"):
        work = Path(tmp)
        (work / "roe.yaml").write_text(
            'contract_version: 3\nengagement:\n  target: "10.0.0.5"\n',
            encoding="utf-8",
        )
        (work / "plan.md").write_text(plan_text, encoding="utf-8")
        (work / "findings.md").write_text(findings_text, encoding="utf-8")
        (work / "evidence").mkdir()
        return work

    def test_missing_contract_exits_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(SystemExit) as ctx:
                with contextlib.redirect_stdout(io.StringIO()):
                    check_artifacts.load_contract(Path(tmp) / "missing.json")
            self.assertEqual(ctx.exception.code, 2)

    def test_skeleton_stage_ignores_content_rules(self):
        plan = "<!-- artifact_contract: 3 -->\n\n" + build_skeleton_plan()
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            ctx = check_artifacts.build_context(str(work), stage="skeleton")
            fails, _warns = check_artifacts.run_rules(ctx)
            self.assertEqual(fails, [])

    def test_active_stage_warns_pending_not_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, build_active_plan())
            ctx = check_artifacts.build_context(str(work), stage="active")
            fails, warns = check_artifacts.run_rules(ctx)
            warn_ids = {f.rule_id for f in warns}
            fail_ids = {f.rule_id for f in fails}
            self.assertIn("table.attack_ledger.pending", warn_ids)
            self.assertIn("table.web_coverage.status_filled", warn_ids)
            self.assertNotIn("table.attack_ledger.pending", fail_ids)
            self.assertNotIn("table.web_coverage.status_filled", fail_ids)

    def test_status_enum_still_fails_in_active(self):
        plan = build_active_plan().replace(
            "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | untested |",
            "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | open |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            ctx = check_artifacts.build_context(str(work), stage="active")
            fails, _warns = check_artifacts.run_rules(ctx)
            self.assertIn(
                "table.attack_ledger.status_enum", {f.rule_id for f in fails}
            )

    def test_output_carries_rule_id(self):
        finding = check_artifacts.Finding("table.x", "fail", "message")
        self.assertEqual(
            check_artifacts.format_findings([finding]), ["- [table.x] message"]
        )

    def test_v1_product_gets_legacy_warn_only(self):
        plan = build_active_plan().replace("<!-- artifact_contract: 3 -->\n\n", "")
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            ctx = check_artifacts.build_context(str(work), stage="active")
            fails, warns = check_artifacts.run_rules(ctx)
            self.assertIn("legacy.version", {f.rule_id for f in warns})
            messages = [f.message for f in fails + warns]
            self.assertFalse([m for m in messages if "旧 RoE" in m or "旧产物" in m])

    def test_goal_string_not_warned(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, build_active_plan())
            (work / "roe.yaml").write_text(
                'contract_version: 3\nengagement:\n  target: "10.0.0.5"\ngoal: "RCE"\n',
                encoding="utf-8",
            )
            ctx = check_artifacts.build_context(str(work), stage="active")
            fails, warns = check_artifacts.run_rules(ctx)
            messages = [f.message for f in fails + warns]
            self.assertFalse([m for m in messages if "goal" in m.lower()])

    def test_findings_id_unique(self):
        findings = (
            "## F-001 标题 — confirmed\n- 证据：evidence/src/x.txt\n\n"
            "## F-001 重复 — confirmed\n- 证据：evidence/src/x.txt\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, build_active_plan(), findings)
            ctx = check_artifacts.build_context(str(work), stage="active")
            fails, warns = check_artifacts.run_rules(ctx)
            self.assertIn("findings.id.unique", {f.rule_id for f in fails + warns})

    def test_k8s_requires_artifacts_only_when_has_k8s(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, build_active_plan())
            ctx = check_artifacts.build_context(str(work), stage="active")
            fails, warns = check_artifacts.run_rules(ctx)
            self.assertNotIn("structure.k8s.artifacts", {f.rule_id for f in fails + warns})

        plan = build_active_plan().replace(
            "| pentest-flow | 10:00 | 开始 | 主流程 |",
            "| pentest-flow | 10:00 | 开始 | 主流程 |\n| k8s-container | 10:01 | 6443 | 强制 |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            ctx = check_artifacts.build_context(str(work), stage="active")
            fails, warns = check_artifacts.run_rules(ctx)
            self.assertIn("structure.k8s.artifacts", {f.rule_id for f in fails + warns})

    def test_permission_layer_pod_triggers_has_k8s(self):
        """权限账本当前层为 pod 时，即使技能表漏 k8s-container 也算 K8s 交战。"""
        plan = build_active_plan() + (
            "\n## 权限账本\n\n"
            "| # | 身份/凭据 | 类型 | 来源 | 可达范围 | 当前层 | 权限 | 证据 | 状态 | 下一步 |\n"
            "|---|---|---|---|---|---|---|---|---|---|\n"
            "| 1 | sa | token | mount | ns | pod | list | evidence/src/x.txt | confirmed | - |\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            ctx = check_artifacts.build_context(str(work), stage="active")
            _fails, warns = check_artifacts.run_rules(ctx)
        self.assertIn("structure.k8s.artifacts", {w.rule_id for w in warns})

    def test_check_tmp_warning_is_visible(self):
        """--check-tmp 的独有告警不能被 main 过滤。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, build_active_plan())
            argv = ["check_artifacts.py", "--check-tmp", "--json", str(work)]
            out = io.StringIO()
            with mock.patch.object(sys, "argv", argv), \
                 mock.patch.object(
                     check_artifacts, "run_rules", return_value=([], [])), \
                 mock.patch.object(
                     check_artifacts, "scan_tmp_files",
                     return_value=["临时目录有较新文件: /tmp/x"]):
                with contextlib.redirect_stdout(out):
                    code = check_artifacts.main()
        self.assertEqual(code, 0)
        payload = json.loads(out.getvalue())
        self.assertIn(
            "products.tmp.scan",
            {item["rule_id"] for item in payload["warnings"]},
        )

    def test_findings_shell_triggers_channel_and_mandatory(self):
        """findings+通道判定记录 shell 时，与 ready_frontier 口径一致。"""
        findings = (
            "## F-001 Command Execution — confirmed\n"
            "- 状态：confirmed\n"
            "- 证据：evidence/src/x.txt\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, build_active_plan(), findings)
            ctx = check_artifacts.build_context(str(work), stage="active")
            fails, warns = check_artifacts.run_rules(ctx)
        messages = [item.message for item in fails + warns]
        self.assertTrue(
            [m for m in messages if "post-exploitation" in m], messages
        )
        self.assertTrue(
            [m for m in messages if "exploitation" in m], messages
        )
        self.assertIn(
            "structure.channel_required",
            {item.rule_id for item in fails + warns},
        )

    def test_active_pending_review_is_warn(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, build_active_plan())
            ctx = check_artifacts.build_context(str(work), stage="active")
            _fails, warns = check_artifacts.run_rules(ctx)
            self.assertIn("review.rounds", {f.rule_id for f in warns})
            ctx_end = check_artifacts.build_context(str(work), stage="end")
            fails_end, _warns_end = check_artifacts.run_rules(ctx_end)
            self.assertIn("review.rounds", {f.rule_id for f in fails_end})


BASE_PLAN = """<!-- artifact_contract: 3 -->
# 交战计划 — 10.0.0.5

## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | http | demo 1.0 | demo | evidence/src/x.txt |

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |

## 深度清单

| 方向 | 清单项 | 状态 | 证据/说明 |
|---|---|---|---|
| 认证 | A1 | done | evidence/src/x.txt |

## 覆盖清单

| 类别 | 状态 |
|---|---|
| sqli | negative |
| xss | negative |
| csrf | negative |
| idor | negative |
| auth_bypass | negative |
| file_upload | negative |
| path_traversal | negative |
| ssrf | negative |
| xxe | negative |
| ssti | negative |
| deserialization | negative |
| request_smuggling | negative |
| race_condition | negative |
| info_disclosure | negative |
| business_logic | negative |
| default_credential | negative |
| cve | negative |

## 假设

| # | 来源 | 攻击面 | 漏洞类 | 身份路径 | 可观察信号 | 验证方法 | 预期证据 | 状态 | 结论 |
|---|---|---|---|---|---|---|---|---|---|
| H-01 | 账本 #1 | 80 /x | 认证 | 无 | 回显 | id | evidence/src/x.txt | untested | - |

## 技能加载

| 技能 | 时间 | 触发信号 | 依据 |
|---|---|---|---|
| pentest-flow | 10:00 | 开始 | 主流程 |
| recon | 10:00 | 目标确定 | 强制 |
| vuln-discovery | 10:01 | 深度清单 | 强制 |
| web-pentest | 10:01 | Web 响应 | 强制 |

## 复盘

- 轮次 1：[扩展-X1 JS] /x ｜ [核对-A 资产] 账本 #1 → 通过
- 轮次 2：[扩展-X2 源码] /x ｜ [核对-B 接口] 账本 #1 → 通过
- 轮次 3：[扩展-X3 文档] /x ｜ [核对-C 类别] 账本 #1 → 通过
- 轮次 4：[扩展-X4 同类] /x ｜ [核对-D negative] 账本 #1 → 通过
- 轮次 5：[扩展-X5 版本] /x ｜ [核对-E blocked] 账本 #1 → 通过

## 结束检查

| # | 检查项 | 输出 | 状态 |
|---|---|---|---|
| 1 | - | - | PASS |
| 2 | - | - | PASS |
| 3 | - | - | PASS |
| 4 | - | - | PASS |
| 5 | - | - | PASS |
| 6 | - | - | PASS |
| 7 | - | - | PASS |
| 8 | - | - | PASS |
| 9 | - | - | PASS |
| 10 | - | - | PASS |
| 11 | - | - | PASS |
| 12 | - | - | PASS |
| 13 | - | - | PASS |
| 14 | - | - | PASS |

### 验证工具

（结束前运行 `scripts/check_artifacts.py <Work/OC-target>`，把命令与输出贴在这里。）

## 下一步 3 个动作
"""

BASE_FINDINGS = """# findings

## F-001 标题 — confirmed

- 目标：10.0.0.5
- 路径/参数：/x
- 风险：信息
- 请求：`GET /x`
- 响应：`200`
- 证据：evidence/src/x.txt
- 状态：confirmed
"""

BASE_ROE = 'contract_version: 3\nengagement:\n  target: "10.0.0.5"\n'


def _read(work, name):
    return (work / name).read_text(encoding="utf-8")


def _write(work, name, text):
    (work / name).write_text(text, encoding="utf-8")


def _replace_plan(work, old, new):
    plan = _read(work, "plan.md")
    if old not in plan:
        raise AssertionError("mutation target not found: %r" % old[:60])
    _write(work, "plan.md", plan.replace(old, new, 1))


def _clear_plan_table(work, heading):
    """清空指定章节的表格数据行，保留表头与分隔线。"""
    lines = _read(work, "plan.md").splitlines()
    out, in_section, table_lines = [], False, 0
    for line in lines:
        if line.strip() == heading:
            in_section, table_lines = True, 0
            out.append(line)
            continue
        if in_section and line.startswith("## "):
            in_section = False
        if in_section and line.startswith("|"):
            table_lines += 1
            if table_lines <= 2:
                out.append(line)
            continue
        out.append(line)
    _write(work, "plan.md", "\n".join(out) + "\n")


def _insert_permission(work, row):
    table = """## 权限账本

| # | 身份/凭据 | 类型 | 来源 | 可达范围 | 当前层 | 权限 | 证据 | 状态 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
%s

## 技能加载""" % row
    _replace_plan(work, "## 技能加载", table)


def _set_status(work, table, value):
    if table == "attack_ledger":
        _replace_plan(
            work,
            "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |",
            "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | %s | evidence/src/x.txt | - |" % value,
        )
    elif table == "deep_checklist":
        _replace_plan(
            work,
            "| 认证 | A1 | done | evidence/src/x.txt |",
            "| 认证 | A1 | %s | evidence/src/x.txt |" % value,
        )
    elif table == "web_coverage":
        _replace_plan(work, "| sqli | negative |", "| sqli | %s |" % value)
    elif table == "hypothesis":
        row = "| H-01 | 账本 #1 | /x | rce | 无 | 回显 | id | evidence/src/x.txt | %s | - |" % value
        _replace_plan(
            work,
            "| # | 来源 | 攻击面 | 漏洞类 | 身份路径 | 可观察信号 | 验证方法 | 预期证据 | 状态 | 结论 |\n|---|---|---|---|---|---|---|---|---|---|",
            "| # | 来源 | 攻击面 | 漏洞类 | 身份路径 | 可观察信号 | 验证方法 | 预期证据 | 状态 | 结论 |\n|---|---|---|---|---|---|---|---|---|---|\n" + row,
        )
    elif table == "permission_ledger":
        _insert_permission(
            work,
            "| 1 | x | token | - | ns | pod | list | evidence/src/x.txt | %s | - |" % value,
        )
    else:
        raise AssertionError("unsupported status table: " + table)


def _set_ledger_evidence(work, evidence):
    _replace_plan(
        work,
        "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |",
        "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | %s | - |" % evidence,
    )


def _set_permission_evidence(work, evidence):
    _insert_permission(
        work,
        "| 1 | x | token | - | ns | pod | list | %s | confirmed | - |" % evidence,
    )


def _set_ledger_blocked(work):
    _replace_plan(
        work,
        "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |",
        "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | blocked | - | - |",
    )


def _set_permission_blocked(work):
    _insert_permission(
        work,
        "| 1 | x | token | - | ns | pod | list | - | blocked | - |",
    )


def _set_ledger_category(work, category):
    _replace_plan(
        work,
        "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |",
        "| 1 | 10.0.0.5 | 80 | http | /x | GET | %s | confirmed | evidence/src/x.txt | - |" % category,
    )


def _write_attack_path(work, with_ref):
    row = "| P-01 | 80 /x（账本 #99） | - | cluster | - | evidence/src/x.txt | confirmed | x |"
    text = "## 路径\n\n| # | 入口 | 中间节点 | 目标 | 所需权限/凭据 | 证据 | 状态 | 影响 |\n|---|---|---|---|---|---|---|---|\n" + row + "\n"
    _write(work, "attack-path.md", text)


def _add_hypothesis(work, conclusion):
    row = "| H-01 | 账本 #1 | /x | rce | 无 | 回显 | id | evidence/src/x.txt | confirmed | %s |" % conclusion
    _replace_plan(
        work,
        "| # | 来源 | 攻击面 | 漏洞类 | 身份路径 | 可观察信号 | 验证方法 | 预期证据 | 状态 | 结论 |\n|---|---|---|---|---|---|---|---|---|---|",
        "| # | 来源 | 攻击面 | 漏洞类 | 身份路径 | 可观察信号 | 验证方法 | 预期证据 | 状态 | 结论 |\n|---|---|---|---|---|---|---|---|---|---|\n" + row,
    )


def _set_review(work, text):
    plan = _read(work, "plan.md")
    start = plan.index("## 复盘")
    end = plan.index("## 结束检查")
    _write(work, "plan.md", plan[:start] + "## 复盘\n\n" + text + "\n\n" + plan[end:])


def mutate(work, rule):
    detector = rule["detector"]
    params = rule.get("params") or {}
    if detector == "file_exists":
        path = work / params["file"]
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
    elif detector == "section_required":
        _replace_plan(work, "## 资产基线\n", "## 资料基线\n")
    elif detector == "section_conditional":
        _replace_plan(work, "## 假设\n", "## 假说\n")
    elif detector == "table_header":
        _replace_plan(
            work,
            "| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |",
            "| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 |",
        )
    elif detector == "table_nonempty":
        _clear_plan_table(work, "## 技能加载")
    elif detector == "skill_consumes_present":
        plan = _read(work, "plan.md")
        plan = plan.replace(
            "## 深度清单\n\n| 方向 | 清单项 | 状态 | 证据/说明 |\n"
            "|---|---|---|---|\n| 认证 | A1 | done | evidence/src/x.txt |\n\n",
            "",
        )
        _write(work, "plan.md", plan)
    elif detector == "skill_mandatory_loaded":
        _replace_plan(work, "| web-pentest | 10:01 | Web 响应 | 强制 |\n", "")
    elif detector == "conditional_section_nonempty":
        _replace_plan(
            work,
            "| H-01 | 账本 #1 | 80 /x | 认证 | 无 | 回显 | id | evidence/src/x.txt | untested | - |\n",
            "",
        )
    elif detector == "table_status_enum":
        _set_status(work, params["table"], "bogus")
    elif detector == "table_status_filled":
        _set_status(work, "web_coverage", "")
    elif detector == "table_pending":
        _set_status(
            work,
            params["table"],
            "untested" if params["table"] == "attack_ledger" else "todo",
        )
    elif detector == "table_evidence_path":
        if params["table"] == "permission_ledger":
            _set_permission_evidence(work, "405")
        else:
            _set_ledger_evidence(work, "405")
    elif detector == "table_blocked_attempts":
        if params["table"] == "permission_ledger":
            _set_permission_blocked(work)
        else:
            _set_ledger_blocked(work)
    elif detector == "table_next_action":
        _set_status(work, "attack_ledger", "untested")
    elif detector == "table_category_required":
        _replace_plan(work, "| sqli | negative |\n", "")
    elif detector == "table_cross_ref":
        _write_attack_path(work, True)
    elif detector == "hypothesis_conclusion_ref":
        _add_hypothesis(work, "P-99")
    elif detector == "channel_required":
        _set_ledger_category(work, "RCE")
    elif detector == "channel_retention":
        table = """## 通道判定

| S 级 | 位置 | 下一动作 T 级 | decision | fallback | cleanup_status |
|---|---|---|---|---|---|
| S0 | 容器 | T0 | 直接执行 | 无 | cleaned |

## 技能加载"""
        _replace_plan(work, "## 技能加载", table)
        _replace_plan(work, "| 12 | - | - | PASS |", "| 12 | - | - | 待 |")
    elif detector == "k8s_artifacts":
        _replace_plan(
            work,
            "| pentest-flow | 10:00 | 开始 | 主流程 |",
            "| pentest-flow | 10:00 | 开始 | 主流程 |\n| k8s-container | 10:01 | 6443 | 强制 |",
        )
    elif detector == "attack_path_table":
        _set_ledger_category(work, "RCE")
    elif detector == "env_map_tables":
        _set_ledger_category(work, "RCE")
    elif detector == "asset_baseline_coverage":
        _replace_plan(
            work,
            "| 80 | http | demo 1.0 | demo | evidence/src/x.txt |",
            "| 80 | http | demo 1.0 | demo | evidence/src/x.txt |\n| 81 | http | demo | demo | evidence/src/x.txt |",
        )
    elif detector == "findings_id_format":
        _write(work, "findings.md", BASE_FINDINGS.replace("## F-001", "## F1"))
    elif detector == "findings_id_unique":
        _write(work, "findings.md", BASE_FINDINGS + "\n## F-001 重复 — confirmed\n- 证据：evidence/src/x.txt\n")
    elif detector == "findings_confirmed_evidence":
        _write(work, "findings.md", BASE_FINDINGS.replace("- 证据：evidence/src/x.txt\n", ""))
    elif detector == "findings_evidence_exists":
        _write(work, "findings.md", BASE_FINDINGS.replace("evidence/src/x.txt", "evidence/src/missing.txt"))
    elif detector == "end_check_table":
        _replace_plan(work, "## 结束检查", "## 结束检查X")
    elif detector == "end_check_items":
        _replace_plan(work, "| 14 | - | - | PASS |\n", "")
    elif detector == "end_check_status_enum":
        _replace_plan(work, "| 1 | - | - | PASS |", "| 1 | - | - | DONE |")
    elif detector == "end_check_status_filled":
        _replace_plan(work, "| 1 | - | - | PASS |", "| 1 | - | - |  |")
    elif detector == "end_check_no_fail":
        _replace_plan(work, "| 1 | - | - | PASS |", "| 1 | - | - | FAIL |")
    elif detector == "review_rounds":
        _set_review(work, "")
    elif detector == "review_structure":
        _set_review(
            work,
            "\n".join(
                "- 轮次 %d：[扩展-X1 JS] 无 ｜ [核对-A 资产] 无" % i
                for i in range(1, 6)
            ),
        )
    elif detector == "review_path_refs":
        _set_review(
            work,
            BASE_PLAN.split("## 复盘\n\n", 1)[1].split("\n\n## 结束检查", 1)[0]
            + "\n- 轮次 6：[扩展-X1 JS] /admin ｜ [核对-A 资产] #1 → 通过",
        )
    elif detector == "no_report_md":
        _write(work, "report.md", "# report\n")
    elif detector == "no_tmp_paths":
        plan = _read(work, "plan.md")
        _write(work, "plan.md", plan + "\n- /tmp/evil\n")
    elif detector == "legacy_version":
        _replace_plan(work, "<!-- artifact_contract: 3 -->\n", "")
    elif detector == "version_conflict":
        _write(
            work,
            "roe.yaml",
            BASE_ROE.replace("contract_version: 3", "contract_version: 1"),
        )
    elif detector == "table_evidence_exists":
        if rule.get("params", {}).get("table") == "asset_baseline":
            _replace_plan(
                work,
                "| 80 | http | demo 1.0 | demo | evidence/src/x.txt |",
                "| 80 | http | demo 1.0 | demo | 会话探测输出 |",
            )
        else:
            _replace_plan(
                work,
                "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |",
                "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/missing.txt | - |",
            )
    elif detector == "ledger_status_absent":
        _replace_plan(
            work,
            "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |",
            "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | testing | evidence/src/x.txt | - |",
        )
    elif detector == "ledger_stream_parse":
        _write(work, "evidence/ledger.jsonl", "{bad json}\n")
    elif detector == "ledger_skill_required":
        event = {
            "v": 1, "seq": 1, "prev": "", "kind": "row", "row": "#9",
            "status": "confirmed", "skill": "", "data": {},
        }
        _write(work, "evidence/ledger.jsonl",
               json.dumps(event, ensure_ascii=False) + "\n")
    elif detector == "ledger_status_transition":
        events = [
            {"v": 1, "seq": 1, "prev": "", "kind": "row", "row": "#9",
             "status": "untested", "skill": "recon", "data": {}},
            {"v": 1, "seq": 2, "prev": "x", "kind": "status", "row": "#9",
             "from": "untested", "to": "confirmed", "skills": []},
        ]
        _write(work, "evidence/ledger.jsonl",
               "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events))
    elif detector == "ledger_skill_load_order":
        events = [
            {"v": 1, "seq": 1, "prev": "", "kind": "row", "row": "#9",
             "status": "untested", "skill": "web-pentest", "data": {}},
            {"v": 1, "seq": 2, "prev": "x", "kind": "status", "row": "#9",
             "from": "untested", "to": "testing",
             "skills": ["web-pentest"]},
        ]
        _write(work, "evidence/ledger.jsonl",
               "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events))
    elif detector == "ledger_entry_via":
        # 6 条全部由 ledger 直写，kt 占比 0%，触发入口采纳 WARN。
        events = [
            {"v": 1, "seq": index, "prev": "" if index == 1 else "x",
             "kind": "row", "row": "#9", "status": "untested",
             "skill": "recon", "data": {}, "via": "ledger"}
            for index in range(1, 7)
        ]
        _write(work, "evidence/ledger.jsonl",
               "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events))
    elif detector == "findings_evidence_required":
        _write(
            work,
            "findings.md",
            BASE_FINDINGS.replace("- 证据：evidence/src/x.txt\n", ""),
        )
    else:
        raise AssertionError("no mutator for detector: " + detector)


class LegacyAndRegressionTest(unittest.TestCase):
    def make_work(self, tmp, plan_text):
        work = Path(tmp)
        (work / "evidence" / "src").mkdir(parents=True)
        (work / "evidence" / "src" / "x.txt").write_text("proof\n", encoding="utf-8")
        _write(work, "plan.md", plan_text)
        _write(work, "findings.md", BASE_FINDINGS)
        _write(work, "roe.yaml", BASE_ROE)
        return work

    def test_missing_column_does_not_cascade(self):
        plan = BASE_PLAN.replace(
            "| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |",
            "| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 下一步 |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warns = check_artifacts.run_rules(ctx)
            ids = {finding.rule_id for finding in fails + warns}
            self.assertIn("structure.table.header", ids)
            self.assertNotIn("table.attack_ledger.evidence_path", ids)
            self.assertNotIn("table.attack_ledger.blocked_attempts", ids)

    def test_non_web_target_skips_category_required(self):
        plan = BASE_PLAN.replace(
            "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |",
            "| 1 | 10.0.0.5 | 80 | ssh | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |",
        ).replace("| sqli | negative |\n", "")
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warns = check_artifacts.run_rules(ctx)
            ids = {finding.rule_id for finding in fails + warns}
            self.assertNotIn("table.attack_ledger.category_required", ids)

    def test_legacy_historical_end_has_no_fail(self):
        plan = BASE_PLAN.replace("<!-- artifact_contract: 3 -->\n", "")
        old_permission = """## 权限账本

| # | 身份 | 权限 | 当前层 | 状态 |
|---|---|---|---|---|
| 1 | x | user | host | confirmed |

## 技能加载"""
        plan = plan.replace("## 技能加载", old_permission, 1)
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warns = check_artifacts.run_rules(ctx)
            ids = {finding.rule_id for finding in fails + warns}
            self.assertIn("legacy.version", ids)
            self.assertEqual(fails, [])


class LedgerStreamPriorityTest(unittest.TestCase):
    """事件流存在时，可手改的表不得影响账本/技能门禁判定。"""

    def make_work(self, tmp):
        work = Path(tmp)
        (work / "evidence" / "src").mkdir(parents=True)
        (work / "evidence" / "src" / "x.txt").write_text("proof\n", encoding="utf-8")
        _write(work, "plan.md", BASE_PLAN)
        _write(work, "findings.md", BASE_FINDINGS)
        _write(work, "roe.yaml", BASE_ROE)
        return work

    def test_event_stream_overrides_editable_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            event = {
                "v": 1, "seq": 1, "prev": "", "kind": "row", "row": "#9",
                "status": "testing", "skill": "web-pentest", "data": {},
            }
            _write(work, "evidence/ledger.jsonl",
                   json.dumps(event, ensure_ascii=False) + "\n")
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warns = check_artifacts.run_rules(ctx)
            ids = {finding.rule_id for finding in fails + warns}
        self.assertIn("ledger.status_absent", ids)
        self.assertIn("table.attack_ledger.pending", ids)

    def test_manual_skill_table_does_not_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            event = {
                "v": 1, "seq": 1, "prev": "", "kind": "skill_load",
                "skill": "pentest-flow", "time": "10:00",
                "signal": "开始", "basis": "主流程",
            }
            _write(work, "evidence/ledger.jsonl",
                   json.dumps(event, ensure_ascii=False) + "\n")
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warns = check_artifacts.run_rules(ctx)
            messages = [finding.message for finding in fails + warns]
        self.assertTrue(
            any("recon" in message for message in messages),
            messages,
        )


    def test_other_category_skips_skill_required(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            event = {
                "v": 1, "seq": 1, "prev": "", "kind": "row", "row": "#9",
                "status": "confirmed", "skill": "",
                "data": {"类别": "other"},
            }
            _write(work, "evidence/ledger.jsonl",
                   json.dumps(event, ensure_ascii=False) + "\n")
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warns = check_artifacts.run_rules(ctx)
            ids = {finding.rule_id for finding in fails + warns}
        self.assertNotIn("ledger.skill_required", ids)


class EmptyStreamAndFindingsTest(unittest.TestCase):
    """空事件流回退表、v2 import 占位证据豁免、findings 状态口径。"""

    def make_work(self, tmp, plan=BASE_PLAN):
        work = Path(tmp)
        (work / "evidence" / "src").mkdir(parents=True)
        (work / "evidence" / "src" / "x.txt").write_text("proof\n", encoding="utf-8")
        _write(work, "plan.md", plan)
        _write(work, "findings.md", BASE_FINDINGS)
        _write(work, "roe.yaml", BASE_ROE)
        return work

    def test_empty_stream_falls_back_to_table(self):
        plan = BASE_PLAN.replace(
            "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed | evidence/src/x.txt | - |",
            "| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | testing | evidence/src/x.txt | - |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            _write(work, "evidence/ledger.jsonl", "")
            ctx = check_artifacts.build_context(str(work), stage="end")
            self.assertIsNone(ctx.ledger_events)
            fails, warns = check_artifacts.run_rules(ctx)
            ids = {finding.rule_id for finding in fails + warns}
        self.assertIn("ledger.status_absent", ids)

    def test_v2_with_empty_stream_is_legacy(self):
        plan = BASE_PLAN.replace("artifact_contract: 3", "artifact_contract: 2")
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            _write(work, "evidence/ledger.jsonl", "")
            ctx = check_artifacts.build_context(str(work), stage="end")
        self.assertTrue(ctx.legacy)
        self.assertIsNone(ctx.ledger_events)

    def test_v2_import_dash_evidence_not_failed(self):
        plan = BASE_PLAN.replace(
            "artifact_contract: 3", "artifact_contract: 2"
        ).replace(
            "| confirmed | evidence/src/x.txt | - |",
            "| confirmed | - | - |",
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp, plan)
            ledger = check_artifacts.ledger
            ledger.bootstrap_events(work, plan)
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warns = check_artifacts.run_rules(ctx)
            ids = {finding.rule_id for finding in fails + warns}
        self.assertNotIn("table.attack_ledger.evidence_path", ids)
        self.assertNotIn("table.attack_ledger.evidence_exists", ids)

    def test_confirmed_title_attempt_text_does_not_rescue(self):
        findings = (
            "## F-001 标题 — confirmed\n"
            "- 证据：见会话\n"
            "- 备注：已尝试但无输出\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            _write(work, "findings.md", findings)
            ctx = check_artifacts.build_context(str(work), stage="end")
            issues = check_artifacts.detect_findings_evidence_required(ctx, {})
        self.assertTrue(issues)

    def test_blocked_title_accepts_contract_marker(self):
        findings = (
            "## F-001 标题 — blocked\n"
            "- 备注：被 WAF 拒绝\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            _write(work, "findings.md", findings)
            ctx = check_artifacts.build_context(str(work), stage="end")
            issues = check_artifacts.detect_findings_evidence_required(ctx, {})
        self.assertEqual(issues, [])

    def test_status_line_confirmed_requires_evidence(self):
        findings = (
            "## F-001 标题\n"
            "- 状态：confirmed\n"
            "- 备注：已尝试但无输出\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            _write(work, "findings.md", findings)
            ctx = check_artifacts.build_context(str(work), stage="end")
            issues = check_artifacts.detect_findings_evidence_required(ctx, {})
        self.assertTrue(issues)

    def test_broken_stream_reports_parse_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            _write(work, "evidence/ledger.jsonl", '{"seq": null}\n')
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warns = check_artifacts.run_rules(ctx)
            ids = {finding.rule_id for finding in fails + warns}
        self.assertIn("ledger.stream.parse", ids)


class EvidenceValidationTest(unittest.TestCase):
    """证据边界：目录、通配符、越界、非 ASCII、占位文本都必须被识别。"""

    ROW = ("| 1 | 10.0.0.5 | 80 | http | /x | GET | 认证 | confirmed "
           "| evidence/src/x.txt | - |")

    def make_work(self, tmp):
        work = Path(tmp)
        (work / "evidence" / "src").mkdir(parents=True)
        (work / "evidence" / "src" / "x.txt").write_text("proof\n", encoding="utf-8")
        (work / "evidence" / "my file.txt").write_text("proof\n", encoding="utf-8")
        _write(work, "plan.md", BASE_PLAN)
        _write(work, "findings.md", BASE_FINDINGS)
        _write(work, "roe.yaml", BASE_ROE)
        return work

    def replace_evidence(self, work, value):
        _replace_plan(
            work,
            "| evidence/src/x.txt | - |",
            "| %s | - |" % value,
        )

    def ledger_issues(self, work):
        ctx = check_artifacts.build_context(str(work), stage="end")
        return check_artifacts.detect_table_evidence_exists(
            ctx, {"table": "attack_ledger"})

    def test_path_traversal_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            (work.parent / "secret.txt").write_text("secret\n", encoding="utf-8")
            self.replace_evidence(work, "evidence/../../secret.txt")
            issues = self.ledger_issues(work)
        self.assertTrue(any("越界" in issue for issue in issues), issues)
    def test_directory_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            self.replace_evidence(work, "evidence/src")
            issues = self.ledger_issues(work)
        self.assertTrue(any("目录" in issue for issue in issues), issues)

    def test_wildcard_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            self.replace_evidence(work, "evidence/*.txt")
            issues = self.ledger_issues(work)
        self.assertTrue(any("通配符" in issue for issue in issues), issues)

    def test_non_ascii_missing_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            self.replace_evidence(work, "evidence/证据-不存在.txt")
            issues = self.ledger_issues(work)
        self.assertTrue(any("不存在" in issue for issue in issues), issues)

    def test_path_with_space_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            self.replace_evidence(work, "evidence/my file.txt")
            issues = self.ledger_issues(work)
        self.assertEqual(issues, [])

    def test_findings_placeholder_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            _write(work, "findings.md",
                   BASE_FINDINGS.replace(
                       "- 证据：evidence/src/x.txt", "- 证据：见会话"))
            ctx = check_artifacts.build_context(str(work), stage="end")
            issues = check_artifacts.detect_findings_evidence_required(ctx, {})
        self.assertTrue(issues)

    def test_findings_non_ascii_missing_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            _write(work, "findings.md",
                   BASE_FINDINGS.replace(
                       "evidence/src/x.txt", "evidence/证据-不存在.txt"))
            ctx = check_artifacts.build_context(str(work), stage="end")
            issues = check_artifacts.detect_findings_evidence_exists(ctx, {})
        self.assertTrue(any("不存在" in issue for issue in issues), issues)


class RuleMatrixTest(unittest.TestCase):
    def test_every_rule_has_hit_and_silent_case(self):
        contract = check_artifacts.load_contract(check_artifacts.CONTRACT_PATH)
        for rule in contract["rules"]:
            if "end" in rule["stages"]:
                stage = "end"
            elif "active" in rule["stages"]:
                stage = "active"
            else:
                stage = "skeleton"
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                (work / "evidence" / "src").mkdir(parents=True)
                (work / "evidence" / "src" / "x.txt").write_text("proof\n", encoding="utf-8")
                _write(work, "plan.md", BASE_PLAN)
                _write(work, "findings.md", BASE_FINDINGS)
                _write(work, "roe.yaml", BASE_ROE)
                ctx = check_artifacts.build_context(str(work), stage=stage)
                fails, warns = check_artifacts.run_rules(ctx)
                ids = {finding.rule_id for finding in fails + warns}
                self.assertNotIn(rule["id"], ids, "base should pass: " + rule["id"])
                mutate(work, rule)
                ctx = check_artifacts.build_context(str(work), stage=stage)
                fails, warns = check_artifacts.run_rules(ctx)
                ids = {finding.rule_id for finding in fails + warns}
                self.assertIn(rule["id"], ids, "mutation should hit: " + rule["id"])


class MandatorySkillLoadedTest(unittest.TestCase):
    """强制技能覆盖：信号命中但 ## 技能加载 缺行时应报错。"""

    LEDGER_HEADER = (
        "## 攻击面账本\n"
        "| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |\n"
        "|---|---|---|---|---|---|---|---|---|---|\n"
    )
    SKILL_HEADER = (
        "## 技能加载\n"
        "| 技能 | 时间 | 触发信号 | 依据 |\n"
        "|---|---|---|---|\n"
    )

    def issues_for(self, skill_rows, ledger_row, env_map=""):
        plan = build_skeleton_plan()
        plan = plan.replace(self.LEDGER_HEADER, self.LEDGER_HEADER + ledger_row + "\n", 1)
        plan = plan.replace(self.SKILL_HEADER, self.SKILL_HEADER + skill_rows + "\n", 1)
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "plan.md").write_text(plan, encoding="utf-8")
            if env_map:
                (work / "env-map.md").write_text(env_map, encoding="utf-8")
            ctx = check_artifacts.build_context(str(work), stage="end")
            return list(check_artifacts.detect_skill_mandatory_loaded(ctx, {}))

    def test_web_signal_requires_web_skills(self):
        issues = self.issues_for(
            "| pentest-flow | 10:00 | 开始 | 主流程 |",
            "| 1 | 10.0.0.5 | 80 | http | / | GET | info_disclosure | confirmed | evidence/x.txt | - |",
        )
        joined = "\n".join(issues)
        self.assertIn("web-pentest", joined)
        self.assertIn("vuln-discovery", joined)
        self.assertIn("recon", joined)

    def test_loaded_web_skills_satisfied(self):
        issues = self.issues_for(
            "\n".join([
                "| pentest-flow | 10:00 | 开始 | 主流程 |",
                "| recon | 10:01 | 目标确定 | 强制 |",
                "| vuln-discovery | 10:02 | 深度清单 | 强制 |",
                "| web-pentest | 10:03 | Web 响应 | 强制 |",
            ]),
            "| 1 | 10.0.0.5 | 80 | http | / | GET | info_disclosure | confirmed | evidence/x.txt | - |",
        )
        self.assertFalse(
            [i for i in issues if any(s in i for s in ("web-pentest", "vuln-discovery", "recon"))],
            issues,
        )

    def test_shell_signal_requires_exploitation_and_post(self):
        issues = self.issues_for(
            "| pentest-flow | 10:00 | 开始 | 主流程 |",
            "| 1 | 10.0.0.5 | 22 | ssh | - | SSH | rce | confirmed | evidence/x.txt | - |",
        )
        joined = "\n".join(issues)
        self.assertIn("exploitation", joined)
        self.assertIn("post-exploitation", joined)

    def test_intranet_signal_requires_intranet_skill(self):
        issues = self.issues_for(
            "| pentest-flow | 10:00 | 开始 | 主流程 |",
            "| 1 | 10.0.0.5 | 445 | smb | - | SMB | default_credential | confirmed | evidence/x.txt | - |",
        )
        self.assertTrue([i for i in issues if "intranet-pentest-advanced" in i], issues)

    def test_loaded_intranet_skill_satisfied(self):
        issues = self.issues_for(
            "\n".join([
                "| pentest-flow | 10:00 | 开始 | 主流程 |",
                "| intranet-pentest-advanced | 10:05 | SMB 445 | 强制 |",
            ]),
            "| 1 | 10.0.0.5 | 445 | smb | - | SMB | default_credential | confirmed | evidence/x.txt | - |",
            env_map="## 目标\n\n| 目标 | 状态 | 证据 |\n|---|---|---|\n| 内网横向 | untested | - |\n",
        )
        self.assertFalse([i for i in issues if "intranet-pentest-advanced" in i], issues)

    def test_k8s_signal_requires_k8s_skill(self):
        issues = self.issues_for(
            "| pentest-flow | 10:00 | 开始 | 主流程 |",
            "| 1 | 10.0.0.5 | 6443 | k8s | /api | GET | k8s | confirmed | evidence/x.txt | - |",
        )
        self.assertTrue([i for i in issues if "k8s-container" in i], issues)

    def test_ai_signal_requires_ai_skill(self):
        issues = self.issues_for(
            "| pentest-flow | 10:00 | 开始 | 主流程 |",
            "| 1 | 10.0.0.5 | 8000 | mcp | /mcp | POST | ai | confirmed | evidence/x.txt | - |",
        )
        self.assertTrue([i for i in issues if "ai-mcp-security" in i], issues)

    def test_cve_category_requires_cve_skill(self):
        issues = self.issues_for(
            "| pentest-flow | 10:00 | 开始 | 主流程 |",
            "| 1 | 10.0.0.5 | 22 | ssh | - | SSH | cve | confirmed | evidence/x.txt | - |",
        )
        self.assertTrue([i for i in issues if "cve-triage" in i], issues)

    def test_missing_generated_routing_fails_closed(self):
        plan = build_skeleton_plan()
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "plan.md").write_text(plan, encoding="utf-8")
            missing = work / "missing-routing.md"
            with mock.patch.object(
                check_artifacts, "ROUTING_GENERATED", missing
            ):
                ctx = check_artifacts.build_context(str(work), stage="end")
                issues = list(
                    check_artifacts.detect_skill_mandatory_loaded(ctx, {})
                )
        self.assertTrue([i for i in issues if "生成物缺失" in i], issues)


class ConditionalSectionNonemptyTest(unittest.TestCase):
    """条件命中时，模板预置的 ## 假设 / ## 权限账本 空表必须填写。"""

    PERM_EMPTY = """## 权限账本

| # | 身份/凭据 | 类型 | 来源 | 可达范围 | 当前层 | 权限 | 证据 | 状态 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|

## 技能加载"""

    def issues_for(self, plan, with_tokens=False):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "evidence" / "src").mkdir(parents=True)
            (work / "evidence" / "src" / "x.txt").write_text("proof\n", encoding="utf-8")
            if with_tokens:
                (work / "evidence" / "tokens").mkdir(parents=True)
                (work / "evidence" / "tokens" / "t.txt").write_text("secret\n", encoding="utf-8")
            (work / "plan.md").write_text(plan, encoding="utf-8")
            (work / "findings.md").write_text(BASE_FINDINGS, encoding="utf-8")
            (work / "roe.yaml").write_text(BASE_ROE, encoding="utf-8")
            ctx = check_artifacts.build_context(str(work), stage="end")
            fails, warns = check_artifacts.run_rules(ctx)
            return [
                finding.message
                for finding in fails + warns
                if finding.rule_id == "table.conditional_section.nonempty"
            ]

    def test_empty_hypothesis_flagged(self):
        plan = BASE_PLAN.replace(
            "| H-01 | 账本 #1 | 80 /x | 认证 | 无 | 回显 | id | evidence/src/x.txt | untested | - |\n",
            "",
        )
        issues = self.issues_for(plan)
        self.assertTrue([i for i in issues if "## 假设" in i], issues)

    def test_filled_hypothesis_passes(self):
        self.assertFalse(
            [i for i in self.issues_for(BASE_PLAN) if "## 假设" in i]
        )

    def test_empty_permission_ledger_flagged_when_identity_present(self):
        plan = BASE_PLAN.replace("## 技能加载", self.PERM_EMPTY, 1)
        issues = self.issues_for(plan, with_tokens=True)
        self.assertTrue([i for i in issues if "## 权限账本" in i], issues)


class JsonOutputTest(unittest.TestCase):
    """--json 应保持退出码语义，并输出稳定的机器可读字段。"""

    SCRIPT = (
        Path(__file__).resolve().parent.parent
        / "skills"
        / "pentest-flow"
        / "scripts"
        / "check_artifacts.py"
    )

    def make_work(self, tmp):
        work = Path(tmp)
        (work / "roe.yaml").write_text(
            'engagement:\n  target: "10.0.0.5"\n', encoding="utf-8"
        )
        (work / "findings.md").write_text("# findings\n", encoding="utf-8")
        (work / "evidence").mkdir()
        (work / "evidence" / "x.txt").write_text("proof\n", encoding="utf-8")
        (work / "plan.md").write_text(
            build_plan("info_disclosure", False), encoding="utf-8"
        )
        return work

    def run_cli(self, work, *args):
        cmd = [sys.executable, str(self.SCRIPT), *args, str(work)]
        return subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8"
        )

    def test_json_pass_keeps_exit_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            result = self.run_cli(work, "--stage", "skeleton", "--json")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["status"], "pass")
            self.assertEqual(payload["stage"], "skeleton")
            self.assertEqual(payload["fails"], [])

    def test_json_fail_has_rule_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            (work / "plan.md").unlink()
            result = self.run_cli(work, "--stage", "skeleton", "--json")
            self.assertEqual(result.returncode, 1)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["status"], "fail")
            rule_ids = {item["rule_id"] for item in payload["fails"]}
            self.assertIn("structure.plan.exists", rule_ids)
            hints = {
                item["hint"]
                for item in payload["fails"]
                if item["rule_id"] == "structure.plan.exists"
            }
            self.assertTrue(any(hints), "JSON 结果应带可操作 hint")

    def test_text_output_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            result = self.run_cli(work, "--stage", "skeleton")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("SKELETON PASS", result.stdout)

    def call_main(self, work, *args):
        """直接调用 main()，覆盖 JSON 分支（subprocess 不计入覆盖率）。"""
        out = io.StringIO()
        argv = ["check_artifacts.py", *args, str(work)]
        with mock.patch.object(sys, "argv", argv):
            with contextlib.redirect_stdout(out):
                code = check_artifacts.main()
        return code, out.getvalue()

    def test_json_main_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            code, out = self.call_main(work, "--stage", "skeleton", "--json")
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["status"], "pass")
            self.assertEqual(payload["warnings"], [])

    def test_json_main_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_work(tmp)
            (work / "plan.md").unlink()
            code, out = self.call_main(work, "--stage", "skeleton", "--json")
            self.assertEqual(code, 1)
            payload = json.loads(out)
            self.assertEqual(payload["status"], "fail")
            self.assertTrue(payload["fails"])


class ConsumesPresentTest(unittest.TestCase):
    def make_consumes_work(self, tmp, skills, findings=""):
        work = Path(tmp)
        plan = build_plan("info", with_channel=False)
        extra = "".join("| %s | 10:01 | 信号 | 强制 |\n" % name for name in skills)
        plan = plan.replace(
            "| pentest-flow | 10:00 | 开始 | 主流程 |\n",
            "| pentest-flow | 10:00 | 开始 | 主流程 |\n" + extra,
        )
        (work / "plan.md").write_text(plan, encoding="utf-8")
        (work / "findings.md").write_text(findings, encoding="utf-8")
        (work / "evidence").mkdir(exist_ok=True)
        return work

    def messages(self, work):
        ctx = check_artifacts.build_context(str(work), stage="active")
        return check_artifacts.detect_skill_consumes_present(ctx, {})

    def test_missing_deep_checklist_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_consumes_work(tmp, ["web-pentest"])
            plan = (work / "plan.md").read_text(encoding="utf-8")
            plan = plan.replace(
                "## 深度清单\n| 方向 | 清单项 | 状态 | 证据/说明 |\n"
                "|---|---|---|---|\n| 基础 | S1 | done | evidence/x.txt |\n\n",
                "",
            )
            (work / "plan.md").write_text(plan, encoding="utf-8")
            messages = self.messages(work)
        self.assertTrue(
            any("web-pentest" in m and "deep_checklist" in m for m in messages),
            messages,
        )

    def test_present_data_no_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_consumes_work(tmp, ["web-pentest"])
            messages = self.messages(work)
        self.assertEqual(messages, [])

    def test_missing_findings_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_consumes_work(tmp, ["post-exploitation"])
            messages = self.messages(work)
        self.assertTrue(any("findings" in m for m in messages), messages)

    def test_findings_clears_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = self.make_consumes_work(
                tmp, ["post-exploitation"], findings="## F-001 RCE — confirmed\n"
            )
            messages = self.messages(work)
        self.assertEqual(messages, [])


class EntryViaThresholdTest(unittest.TestCase):
    """入口采纳 WARN 的阈值边界：80% 不报，低于才报。"""

    def ctx_for(self, events):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        work = Path(tmp.name)
        (work / "evidence" / "src").mkdir(parents=True)
        (work / "evidence" / "src" / "x.txt").write_text(
            "proof\n", encoding="utf-8")
        _write(work, "plan.md", BASE_PLAN)
        _write(work, "findings.md", BASE_FINDINGS)
        _write(work, "roe.yaml", BASE_ROE)
        _write(
            work, "evidence/ledger.jsonl",
            "".join(
                json.dumps(event, ensure_ascii=False) + "\n"
                for event in events))
        return check_artifacts.build_context(str(work), stage="end")

    @staticmethod
    def events(vias):
        return [
            {"v": 1, "seq": index, "prev": "", "kind": "row",
             "row": "#9", "status": "untested", "skill": "recon",
             "data": {}, "via": via}
            for index, via in enumerate(vias, 1)
        ]

    def test_ratio_at_threshold_silent(self):
        ctx = self.ctx_for(self.events(
            ["kt", "kt", "kt", "kt", "ledger"]))
        issues = check_artifacts.detect_ledger_entry_via(
            ctx, {"threshold": 0.8, "min_events": 5})
        self.assertEqual(issues, [])

    def test_ratio_below_threshold_warns(self):
        ctx = self.ctx_for(self.events(
            ["kt", "ledger", "ledger", "ledger", "ledger"]))
        issues = check_artifacts.detect_ledger_entry_via(
            ctx, {"threshold": 0.8, "min_events": 5})
        self.assertTrue(any("kt 入口占比" in item for item in issues))

    def test_small_sample_silent(self):
        ctx = self.ctx_for(self.events(["ledger", "ledger"]))
        issues = check_artifacts.detect_ledger_entry_via(
            ctx, {"threshold": 0.8, "min_events": 5})
        self.assertEqual(issues, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
