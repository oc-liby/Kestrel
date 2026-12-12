#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""真实模板 → skeleton/active/end 的端到端测试。

目的：保护「new_engagement 生成的模板 + 正常填写」能通过契约检查，
而不是只用手写 fixture 测 detector。模板、契约、检查器三者任一漂移都会失败。
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
CHECKER = SCRIPTS / "check_artifacts.py"
sys.path.insert(0, str(SCRIPTS))
import new_engagement  # noqa: E402

CATEGORIES = [
    "sqli", "xss", "csrf", "idor", "auth_bypass", "file_upload",
    "path_traversal", "ssrf", "xxe", "ssti", "deserialization",
    "request_smuggling", "race_condition", "info_disclosure",
    "business_logic", "default_credential", "cve",
]


def filled_sections() -> str:
    """在模板头部之后追加一份完整、可结束的产物内容。"""
    coverage = "\n".join("| %s | negative |" % name for name in CATEGORIES)
    end_rows = "\n".join("| %d | item | ok | PASS |" % i for i in range(1, 15))
    return f"""## 资产基线

| 端口 | 服务 | 版本 | 标题/技术栈 | 证据 |
|---|---|---|---|---|
| 80 | http | nginx 1.24 | demo | evidence/src/x.txt |

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 | 技能 | 记录时间 | 更新时间 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 10.0.0.5 | 80 | http | /login | POST | auth_bypass | confirmed | evidence/src/x.txt | - | web-pentest | 10:00 | 10:05 |

## 深度清单

| 方向 | 清单项 | 状态 | 证据/说明 |
|---|---|---|---|
| 认证 | A1 | done | evidence/src/x.txt |

## 覆盖清单

| 类别 | 状态 |
|---|---|
{coverage}

## 假设

| # | 来源 | 攻击面 | 漏洞类 | 身份路径 | 可观察信号 | 验证方法 | 预期证据 | 状态 | 结论 |
|---|---|---|---|---|---|---|---|---|---|
| H-01 | 账本 #1 | /login | auth_bypass | 无 | 登录响应 | 复测 | evidence/src/x.txt | confirmed | 弱口令 |

## 技能加载

| 技能 | 时间 | 触发信号 | 依据 |
|---|---|---|---|
| pentest-flow | 10:00 | 开始 | 主流程 |
| recon | 10:01 | 目标确定 | 强制 |
| web-pentest | 10:02 | HTTP | 强制 |
| vuln-discovery | 10:03 | 接口面 | 强制 |

## 复盘

- 轮次 1：[扩展-X5 版本指纹] 复核 #1 的 nginx 1.24 → [核对-A 资产] evidence/src/x.txt 已覆盖
- 轮次 2：[扩展-X1 JS/前端] 查看 #1 的 /login 脚本 → [核对-B 接口] /login 已入账
- 轮次 3：[扩展-X7 响应线索] 比对 #1 的错误页 header → [核对-C 类别] auth_bypass 已覆盖
- 轮次 4：[扩展-X2 源码/备份] 检查 #1 的备份路径 → [核对-D negative] 无独有发现
- 轮次 5：[扩展-X6 凭据] 复核 #1 的会话 token → [核对-E blocked] 无阻塞项

## 结束检查

| # | 检查项 | 输出 | 状态 |
|---|---|---|---|
{end_rows}

## 下一步 3 个动作
"""


def run_checker(work: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CHECKER), *args, str(work)],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )


class EngagementEndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.work = new_engagement.create_engagement("10.0.0.5", Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def fill_engagement(self):
        template = (self.work / "plan.md").read_text(encoding="utf-8")
        head = template.split("## 资产基线", 1)[0]
        (self.work / "plan.md").write_text(
            head + filled_sections(), encoding="utf-8"
        )
        (self.work / "findings.md").write_text(
            "# findings\n\n"
            "## F-001 弱口令 — confirmed\n"
            "- 证据：evidence/src/x.txt\n"
            "- 状态：confirmed\n",
            encoding="utf-8",
        )
        (self.work / "evidence" / "src" / "x.txt").write_text(
            "proof\n", encoding="utf-8"
        )

    def test_template_passes_skeleton(self):
        result = run_checker(self.work, "--stage", "skeleton")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("SKELETON PASS", result.stdout)

    def test_filled_template_passes_active_and_end(self):
        self.fill_engagement()
        for stage in ("active", "end"):
            result = run_checker(self.work, "--stage", stage)
            self.assertEqual(
                result.returncode, 0,
                "stage=%s\n%s%s" % (stage, result.stdout, result.stderr),
            )
            self.assertIn("STRUCTURE PASS", result.stdout)

    def test_json_end_reports_no_fails(self):
        self.fill_engagement()
        result = run_checker(self.work, "--stage", "end", "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["fails"], [])
        self.assertEqual(payload["ledger_source"], "table")

    def test_ledger_deliver_on_filled_template(self):
        """真实模板产物可直接走交付模式：审计 → 冻结 → 报告。"""
        self.fill_engagement()
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPTS / "ledger.py"),
                "deliver",
                "--work", str(self.work),
                "--freeze",
            ],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("DELIVER PASS", result.stdout)
        self.assertTrue((self.work / "evidence" / "ledger-report.md").is_file())

    def test_negated_execution_title_does_not_trigger_shell_gate(self):
        """「无命令执行」的 confirmed 发现不应被当成已获得 shell。"""
        self.fill_engagement()
        (self.work / "findings.md").write_text(
            "# findings\n\n"
            "## F-001 SSRF（无命令执行） — confirmed\n"
            "- 证据：evidence/src/x.txt\n"
            "- 状态：confirmed\n",
            encoding="utf-8",
        )
        result = run_checker(self.work, "--stage", "end")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_report_md_is_rejected(self):
        self.fill_engagement()
        (self.work / "report.md").write_text("# forbidden\n", encoding="utf-8")
        result = run_checker(self.work, "--stage", "end")
        self.assertEqual(result.returncode, 1)
        self.assertIn("products.no_report_md", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
