#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""kt.py 门面测试：动词、自动入账、WARN 不阻塞、回滚兜底与端到端。"""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import check_artifacts  # noqa: E402
import kt  # noqa: E402
import ledger  # noqa: E402
import new_engagement  # noqa: E402

CATEGORIES = [
    "sqli", "xss", "csrf", "idor", "auth_bypass", "file_upload",
    "path_traversal", "ssrf", "xxe", "ssti", "deserialization",
    "request_smuggling", "race_condition", "info_disclosure",
    "business_logic", "default_credential", "cve",
]


def run_main(argv):
    """调用 kt.main，捕获输出与 argparse 的 SystemExit。"""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = kt.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def ledger_main(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ledger.main(argv)
    return code, out.getvalue(), err.getvalue()


def install_skills(work, names):
    """在骨架的技能加载表里预置技能；首次写入时由事件流导入。"""
    if not names:
        return
    plan = (work / "plan.md").read_text(encoding="utf-8")
    marker = "| 技能 | 时间 | 触发信号 | 依据 |\n|---|---|---|---|\n"
    rows = "".join("| %s | 10:00 | 测试 | 手动 |\n" % name for name in names)
    plan = plan.replace(marker, marker + rows, 1)
    (work / "plan.md").write_text(plan, encoding="utf-8")


def make_work(tmp, skills=("pentest-flow", "web-pentest")):
    work = new_engagement.create_engagement("10.0.0.5", Path(tmp))
    (work / "evidence" / "src").mkdir(parents=True, exist_ok=True)
    (work / "evidence" / "src" / "x.txt").write_text(
        "proof\n", encoding="utf-8")
    install_skills(work, skills)
    return work


def ledger_rows(work):
    text = (work / "plan.md").read_text(encoding="utf-8")
    header, rows = ledger.parse_ledger(text)
    return ledger.rows_as_dicts(header, rows)


def add_row(work, endpoint="/login", category="sqli"):
    return ledger_main([
        "add", "--work", str(work), "--asset", "10.0.0.5",
        "--port", "80", "--service", "http", "--endpoint", endpoint,
        "--method", "GET", "--category", category,
    ])


def filled_sections():
    coverage = "\n".join(
        "| %s | negative |" % name for name in CATEGORIES)
    end_rows = "\n".join(
        "| %d | item | ok | PASS |" % i for i in range(1, 15))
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


def fill_engagement(work):
    template = (work / "plan.md").read_text(encoding="utf-8")
    head = template.split("## 资产基线", 1)[0]
    (work / "plan.md").write_text(
        head + filled_sections(), encoding="utf-8")
    (work / "findings.md").write_text(
        "# findings\n\n"
        "## F-001 弱口令 — confirmed\n"
        "- 证据：evidence/src/x.txt\n"
        "- 状态：confirmed\n",
        encoding="utf-8",
    )
    (work / "evidence" / "src" / "x.txt").write_text(
        "proof\n", encoding="utf-8")


def filled_work(tmp):
    work = make_work(tmp)
    fill_engagement(work)
    return work


class ParserTest(unittest.TestCase):
    def test_all_verbs_present(self):
        parser = kt.build_parser()
        actions = [
            action for action in parser._actions
            if action.dest == "command"
        ]
        self.assertEqual(len(actions), 1)
        self.assertEqual(
            set(actions[0].choices),
            {
                "new", "next", "test", "pause", "resume", "skill",
                "set-skill", "import", "plan", "focus", "manifest",
                "audit", "end", "check",
            })

    def test_unknown_verb_exits_2(self):
        code, _out, _err = run_main(["bogus"])
        self.assertEqual(code, 2)

    def test_help_groups_daily_and_advanced(self):
        code, out, _err = run_main(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("日常", out)
        self.assertIn("进阶", out)
        daily = out.split("日常", 1)[1].split("进阶", 1)[0]
        for verb in ("new", "next", "test", "skill", "end", "check"):
            self.assertIn(verb, daily)
        advanced = out.split("进阶", 1)[1]
        for verb in (
                "pause", "resume", "set-skill", "import", "plan",
                "focus", "manifest", "audit"):
            self.assertIn(verb, advanced)

    def test_subcommand_help_has_no_group_table(self):
        code, out, _err = run_main(["test", "--help"])
        self.assertEqual(code, 0)
        self.assertNotIn("日常（每次交战的主路径）", out)
        self.assertIn("--from-json", out)


class ResolveWorkTest(unittest.TestCase):
    def chdir(self, path):
        old = os.getcwd()
        os.chdir(path)
        self.addCleanup(os.chdir, old)

    def test_explicit_missing_plan_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _out, err = run_main(["check", "--work", tmp])
        self.assertEqual(code, 2)
        self.assertIn("缺 plan.md", err)

    def test_no_work_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.chdir(tmp)
            code, _out, err = run_main(["check"])
        self.assertEqual(code, 2)
        self.assertIn("未找到交战目录", err)

    def test_multiple_work_picks_most_recent(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_work(Path(tmp) / "a")
            make_work(Path(tmp) / "b")
            # make_work 把 OC-* 建在 a/Work 与 b/Work，这里改成同一 Work。
            root = Path(tmp)
            (root / "Work").mkdir()
            os.rename(root / "a" / "Work" / "OC-10.0.0.5",
                      root / "Work" / "OC-a")
            os.rename(root / "b" / "Work" / "OC-10.0.0.5",
                      root / "Work" / "OC-b")
            # 显式错开目录与 plan.md mtime，避免临时目录创建顺序的不确定性。
            old = 1_700_000_000
            for name, stamp in (("OC-a", old), ("OC-b", old + 60)):
                work = root / "Work" / name
                os.utime(work, (stamp, stamp))
                os.utime(work / "plan.md", (stamp, stamp))
            self.chdir(root)
            code, out, err = run_main(["next", "--json"])
            payload = json.loads(out)
        self.assertEqual(code, 1)  # 无待测项：next 约定返回 1
        self.assertEqual(payload["work"], str(root / "Work" / "OC-b"))
        self.assertIn("自动选择", err)
        self.assertIn("OC-b", err)
        self.assertTrue(out.strip().startswith("{"))

    def test_auto_single_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            self.chdir(tmp)
            code, out, err = run_main(["next", "--json"])
        self.assertNotEqual(code, 2, err)
        self.assertEqual(json.loads(out)["work"], str(work))

    def test_from_subdirectory_finds_ancestor_work(self):
        # 工作会话 cd 进 evidence/src 后跑 kt：应沿祖先链找到交战目录。
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            self.chdir(work / "evidence" / "src")
            code, out, err = run_main(["next", "--json"])
        self.assertNotEqual(code, 2, err)
        self.assertEqual(json.loads(out)["work"], str(work))
        self.assertNotIn("未找到交战目录", err)

    def test_from_work_directory_finds_candidates(self):
        # cwd 恰好是 Work 目录本身时也能找到 OC-* 候选。
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            self.chdir(work.parent)
            code, out, err = run_main(["next", "--json"])
        self.assertNotEqual(code, 2, err)
        self.assertEqual(json.loads(out)["work"], str(work))

    def test_no_work_error_names_cwd(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.chdir(tmp)
            code, _out, err = run_main(["check"])
        self.assertEqual(code, 2)
        self.assertIn("未找到交战目录", err)
        self.assertIn(tmp, err)


class NewCommandTest(unittest.TestCase):
    def test_new_creates_skeleton_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run_main(
                ["new", "https://10.0.0.5:8443/a", "--cwd", tmp, "--json"])
            payload = json.loads(out)
            work = Path(payload["work"])
            self.assertEqual(code, 0, err)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["target"], "10.0.0.5")
            self.assertTrue((work / "plan.md").is_file())
            self.assertFalse((work / "evidence" / "ledger.jsonl").exists())

    def test_new_existing_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_main(["new", "10.0.0.5", "--cwd", tmp])
            code, _out, err = run_main(["new", "10.0.0.5", "--cwd", tmp])
        self.assertEqual(code, 1)
        self.assertIn("已存在", err)

    def test_new_force_creates_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_main(["new", "10.0.0.5", "--cwd", tmp])
            code, _out, _err = run_main(
                ["new", "10.0.0.5", "--cwd", tmp, "--force"])
            work = Path(tmp) / "Work" / "OC-10.0.0.5"
            backups = list(work.glob(".new-engagement-backup-*"))
        self.assertEqual(code, 0)
        self.assertEqual(len(backups), 1)


class NextCommandTest(unittest.TestCase):
    def test_next_empty_exit_1(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, out, _err = run_main(
                ["next", "--work", str(work), "--json"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["items"], [])

    def test_next_lists_skill_and_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_row(work, category="web")
            code, out, _err = run_main(
                ["next", "--work", str(work), "--json"])
            payload = json.loads(out)
        self.assertEqual(code, 0)
        item = payload["items"][0]
        self.assertEqual(item["skill"], "web-pentest")
        self.assertTrue(item["skill_loaded"])
        self.assertTrue(item["references"])
        for ref in item["references"]:
            self.assertTrue(Path(ref["file"]).is_file())
            self.assertGreater(ref["line"], 0)
            self.assertTrue(ref["section"])

    def test_next_text_lists_pending(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_row(work, category="sqli")
            code, out, _err = run_main(["next", "--work", str(work)])
        self.assertEqual(code, 0)
        self.assertIn("下一步 1 个", out)
        self.assertIn("web-pentest", out)

    def test_next_other_category_has_no_refs(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            add_row(work, category="other")
            code, out, _err = run_main(
                ["next", "--work", str(work), "--json"])
            payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["items"][0]["references"], [])
        self.assertEqual(payload["items"][0]["skill"], "")


class TestCommandTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = make_work(self.tmp.name)

    def test_new_row_one_step(self):
        code, out, err = run_main([
            "test", "new", "--status", "confirmed",
            "--evidence", "evidence/src/x.txt",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        rows = ledger_rows(self.work)
        events = ledger.load_events(self.work)
        self.assertEqual(code, 0, err)
        self.assertTrue(payload["created"])
        self.assertEqual(payload["row"], "#1")
        self.assertEqual(payload["skill"], "web-pentest")
        self.assertEqual(rows[0]["状态"], "confirmed")
        self.assertEqual(
            [event["kind"] for event in events],
            ["skill_load", "skill_load", "row", "status", "status"])

    def test_numbered_missing_row_auto_adds(self):
        code, out, err = run_main([
            "test", "#9", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/a", "--category", "sqli",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertTrue(payload["created"])
        self.assertEqual(payload["row"], "#1")
        self.assertTrue(any(
            "请求的 #9" in item for item in payload["warnings"]))
        self.assertEqual(ledger_rows(self.work)[0]["状态"], "negative")

    def test_missing_add_fields_exit_2(self):
        code, out, err = run_main([
            "test", "new", "--status", "n/a",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        self.assertEqual(code, 2, err)
        self.assertFalse(payload["ok"])
        self.assertIn("--asset", payload["error"])
        self.assertFalse(
            (self.work / "evidence" / "ledger.jsonl").exists())

    def test_existing_untested_row_one_step(self):
        add_row(self.work)
        code, out, err = run_main([
            "test", "#1", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertFalse(payload["created"])
        self.assertEqual(payload["row"], "#1")
        self.assertEqual(ledger_rows(self.work)[0]["状态"], "negative")

    def test_existing_testing_row_writes_result_only(self):
        add_row(self.work)
        self.assertEqual(
            ledger_main(["start", "--work", str(self.work), "--row", "#1"])[0],
            0)
        code, out, err = run_main([
            "test", "#1", "--status", "blocked",
            "--evidence", "evidence/src/x.txt",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        events = ledger.load_events(self.work)
        self.assertEqual(code, 0, err)
        self.assertTrue(any(
            "已在 testing" in item for item in payload["warnings"]))
        self.assertEqual(ledger_rows(self.work)[0]["状态"], "blocked")
        # 不再写一次 untested→testing：最后两条状态事件是 ledger start + kt result。
        self.assertEqual(
            [(event["from"], event["to"]) for event in events
             if event["kind"] == "status"],
            [("untested", "testing"), ("testing", "blocked")])

    def test_evidence_missing_no_half_write(self):
        code, out, err = run_main([
            "test", "new", "--status", "confirmed",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        self.assertEqual(code, 1, err)
        self.assertFalse(payload["ok"])
        self.assertIn("--evidence", payload["error"])
        self.assertFalse(
            (self.work / "evidence" / "ledger.jsonl").exists())
        self.assertEqual(ledger_rows(self.work), [])

    def test_blocked_attempt_note_allowed(self):
        code, out, err = run_main([
            "test", "new", "--status", "blocked",
            "--note", "已尝试 WAF 拦截，换编码再试",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--work", str(self.work), "--json",
        ])
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["status"], "blocked")
        self.assertEqual(ledger_rows(self.work)[0]["状态"], "blocked")

    def test_blocked_without_attempt_rejected(self):
        code, _out, err = run_main([
            "test", "new", "--status", "blocked",
            "--note", "不知道",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--work", str(self.work),
        ])
        self.assertEqual(code, 1)
        self.assertIn("已尝试", err)

    def test_unloaded_skill_warns_but_writes(self):
        work = make_work(Path(self.tmp.name) / "noskill", skills=())
        code, out, err = run_main([
            "test", "new", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--work", str(work), "--json",
        ])
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertTrue(any(
            "未加载" in item for item in payload["warnings"]))
        self.assertEqual(ledger_rows(work)[0]["状态"], "negative")
        result = ledger.load_ledger_state(work)
        items = ledger.run_audit(
            result[0], result[1], result[2], result[3], "end")
        self.assertIn(
            "ledger.skill.order",
            [item["code"] for item in items if item["level"] == "fail"])

    def test_wip_limit_warns_and_forces(self):
        for endpoint in ("/a", "/b", "/c"):
            add_row(self.work, endpoint=endpoint)
        for row in ("#1", "#2"):
            self.assertEqual(
                ledger_main([
                    "start", "--work", str(self.work), "--row", row])[0],
                0)
        code, out, err = run_main([
            "test", "#3", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        events = ledger.load_events(self.work)
        self.assertEqual(code, 0, err)
        self.assertTrue(any(
            "WIP" in item for item in payload["warnings"]))
        self.assertTrue(any(event.get("force") for event in events))
        result = ledger.load_ledger_state(self.work)
        items = ledger.run_audit(
            result[0], result[1], result[2], result[3], "active")
        self.assertIn(
            "ledger.force.used", [item["code"] for item in items])

    def test_concluded_row_exit_1_with_fallback(self):
        run_main([
            "test", "new", "--status", "confirmed",
            "--evidence", "evidence/src/x.txt",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--work", str(self.work),
        ])
        before = (self.work / "evidence" / "ledger.jsonl").read_text(
            encoding="utf-8")
        code, _out, err = run_main([
            "test", "#1", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--work", str(self.work),
        ])
        after = (self.work / "evidence" / "ledger.jsonl").read_text(
            encoding="utf-8")
        self.assertEqual(code, 1)
        self.assertIn("已结论", err)
        self.assertIn("--reopen", err)
        self.assertEqual(before, after)

    def test_paused_row_exit_1_with_resume_fallback(self):
        add_row(self.work)
        ledger_main(["start", "--work", str(self.work), "--row", "#1"])
        ledger_main([
            "pause", "--work", str(self.work), "--row", "#1",
            "--reason", "切走", "--resume", "回来"])
        code, _out, err = run_main([
            "test", "#1", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--work", str(self.work),
        ])
        self.assertEqual(code, 1)
        self.assertIn("已暂停", err)
        self.assertIn("resume", err)

    def test_explicit_skill_on_new_row(self):
        code, out, err = run_main([
            "test", "new", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--skill", "exploitation",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["skill"], "exploitation")
        self.assertEqual(ledger_rows(self.work)[0]["技能"], "exploitation")

    def test_explicit_skill_ignored_on_existing_row(self):
        add_row(self.work)
        code, out, err = run_main([
            "test", "#1", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--skill", "exploitation",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertTrue(any(
            "忽略 --skill" in item for item in payload["warnings"]))
        self.assertEqual(ledger_rows(self.work)[0]["技能"], "web-pentest")

    def test_unknown_skill_exit_2(self):
        code, _out, err = run_main([
            "test", "new", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--skill", "not-a-skill",
            "--work", str(self.work),
        ])
        self.assertEqual(code, 2)
        self.assertIn("技能不存在", err)

    def test_unknown_category_exit_1(self):
        code, _out, err = run_main([
            "test", "new", "--status", "n/a",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "nope",
            "--work", str(self.work),
        ])
        self.assertEqual(code, 1)
        self.assertIn("类别非法", err)

    def test_write_failure_retries_then_fallback(self):
        with mock.patch.object(
                ledger, "record_test",
                side_effect=[OSError("boom"), OSError("boom2")]) as patched:
            code, _out, err = run_main([
                "test", "new", "--status", "negative",
                "--evidence", "evidence/src/x.txt",
                "--asset", "10.0.0.5", "--port", "80",
                "--endpoint", "/login", "--category", "sqli",
                "--work", str(self.work),
            ])
        self.assertEqual(code, 2)
        self.assertEqual(patched.call_count, 2)
        self.assertIn("重试后仍失败", err)
        # 兜底只打印 kt 命令，不再把 agent 送回底层脚本。
        self.assertIn("kt.py test", err)
        self.assertNotIn("ledger.py", err)
        self.assertFalse(
            (self.work / "evidence" / "ledger.jsonl").exists())

    def test_write_failure_retry_then_success(self):
        real = ledger.record_test
        calls = {"n": 0}

        def flaky(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("transient")
            return real(*args, **kwargs)

        with mock.patch.object(ledger, "record_test", side_effect=flaky):
            code, out, err = run_main([
                "test", "new", "--status", "negative",
                "--evidence", "evidence/src/x.txt",
                "--asset", "10.0.0.5", "--port", "80",
                "--endpoint", "/login", "--category", "sqli",
                "--work", str(self.work), "--json",
            ])
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertEqual(calls["n"], 2)
        self.assertTrue(any(
            "已自动重试一次" in item for item in payload["warnings"]))
        self.assertEqual(ledger_rows(self.work)[0]["状态"], "negative")

    def test_commit_failure_rolls_back_events(self):
        with mock.patch.object(
                ledger, "_commit_unlocked", side_effect=OSError("disk")):
            code, _out, err = run_main([
                "test", "new", "--status", "negative",
                "--evidence", "evidence/src/x.txt",
                "--asset", "10.0.0.5", "--port", "80",
                "--endpoint", "/login", "--category", "sqli",
                "--work", str(self.work),
            ])
        self.assertEqual(code, 2)
        self.assertIn("重试后仍失败", err)
        self.assertFalse(
            (self.work / "evidence" / "ledger.jsonl").exists())
        self.assertEqual(ledger_rows(self.work), [])

    def test_json_error_payload(self):
        code, out, _err = run_main([
            "test", "new", "--status", "confirmed",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        self.assertEqual(code, 1)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["code"], 1)
        self.assertTrue(payload["fallback"])

    def test_text_prints_pending_hint_before_write(self):
        add_row(self.work)
        code, out, err = run_main([
            "test", "#1", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--work", str(self.work),
        ])
        self.assertEqual(code, 0, err)
        self.assertIn("下一步仍待测：1 项", out)
        self.assertIn("待测：0 项", out)
        # --json 输出保持纯 JSON，不夹带提示行。
        add_row(self.work, endpoint="/two")
        code, out, err = run_main([
            "test", "#2", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--work", str(self.work), "--json",
        ])
        self.assertEqual(code, 0, err)
        self.assertNotIn("下一步仍待测", out)
        json.loads(out)

    def test_pending_hint_printed_once_on_retry(self):
        real = ledger.record_test
        calls = {"n": 0}

        def flaky(*args, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("transient")
            return real(*args, **kwargs)

        with mock.patch.object(ledger, "record_test", side_effect=flaky):
            code, out, err = run_main([
                "test", "new", "--status", "negative",
                "--evidence", "evidence/src/x.txt",
                "--asset", "10.0.0.5", "--port", "80",
                "--endpoint", "/login", "--category", "sqli",
                "--work", str(self.work),
            ])
        self.assertEqual(code, 0, err)
        self.assertEqual(out.count("下一步仍待测"), 1)


class BatchTestCommandTest(unittest.TestCase):
    """kt test --from-json：单锁一次写入、整批回滚与 via=kt。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = make_work(self.tmp.name)

    def write_batch(self, items, name="rows.json"):
        path = Path(self.tmp.name) / name
        path.write_text(
            json.dumps(items, ensure_ascii=False), encoding="utf-8")
        return path

    def run_batch(self, path, *extra):
        return run_main([
            "test", "--from-json", str(path), "--work", str(self.work),
            *extra])

    def row(self, endpoint="/a", status="negative", **extra):
        item = {
            "status": status,
            "evidence": "evidence/src/x.txt",
            "asset": "10.0.0.5",
            "port": "80",
            "endpoint": endpoint,
            "category": "sqli",
        }
        item.update(extra)
        return item

    def test_batch_new_rows_single_write(self):
        path = self.write_batch([
            self.row("/a", note="done A"),
            self.row("/b", status="blocked", note="已尝试 WAF",
                     port="81", category="xss", evidence=[]),
        ])
        code, out, err = self.run_batch(path, "--json")
        payload = json.loads(out)
        rows = ledger_rows(self.work)
        events = ledger.load_events(self.work)
        fresh = [e for e in events if not e.get("imported")]
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["created"], 2)
        self.assertEqual(
            [item["row"] for item in payload["items"]], ["#1", "#2"])
        self.assertEqual(
            [row["状态"] for row in rows], ["negative", "blocked"])
        # blocked 仍待处理；negative 是终态，不计入待测。
        self.assertEqual(payload["pending"], 1)
        self.assertEqual(
            [e["kind"] for e in fresh],
            ["row", "status", "status", "row", "status", "status"])
        self.assertTrue(all(e.get("via") == "kt" for e in fresh))

    def test_batch_jsonl_from_stdin(self):
        lines = "\n".join([
            json.dumps(self.row("/a")),
            json.dumps(self.row("/b", port="81")),
        ]) + "\n"
        with mock.patch.object(sys, "stdin", io.StringIO(lines)):
            code, out, err = run_main([
                "test", "--from-json", "-", "--work", str(self.work),
                "--json"])
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertEqual(
            [item["row"] for item in payload["items"]], ["#1", "#2"])

    def test_batch_items_wrapper(self):
        path = self.write_batch({"items": [self.row("/a")]})
        code, out, err = self.run_batch(path, "--json")
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["items"][0]["row"], "#1")

    def test_batch_partial_failure_does_not_write(self):
        bad = self.row("/b", port="81")
        bad.pop("asset")
        path = self.write_batch([self.row("/a"), bad])
        code, out, err = self.run_batch(path, "--json")
        payload = json.loads(out)
        self.assertEqual(code, 2, err)
        self.assertIn("第 2 项", payload["error"])
        self.assertFalse(
            (self.work / "evidence" / "ledger.jsonl").exists())
        self.assertEqual(ledger_rows(self.work), [])

    def test_batch_lock_failure_keeps_stream(self):
        add_row(self.work)
        run_main([
            "test", "#1", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--work", str(self.work), "--json",
        ])
        before = (self.work / "evidence" / "ledger.jsonl").read_text(
            encoding="utf-8")
        path = self.write_batch([
            self.row("/new"),
            {"row": "#1", "status": "negative",
             "evidence": "evidence/src/x.txt"},
        ])
        code, out, err = self.run_batch(path, "--json")
        payload = json.loads(out)
        after = (self.work / "evidence" / "ledger.jsonl").read_text(
            encoding="utf-8")
        self.assertEqual(code, 1, err)
        self.assertIn("第 2 项", payload["error"])
        self.assertIn("已结论", payload["error"])
        self.assertEqual(before, after)
        self.assertEqual(len(ledger_rows(self.work)), 1)

    def test_batch_second_item_sees_first_created_row(self):
        path = self.write_batch([
            self.row("/a"),
            {"row": "#1", "status": "negative",
             "evidence": "evidence/src/x.txt",
             "reopen": True, "reason": "批内重开"},
        ])
        code, out, err = self.run_batch(path, "--json")
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertEqual(
            [item["row"] for item in payload["items"]], ["#1", "#1"])
        self.assertTrue(any(
            "重开" in warning
            for warning in payload["items"][1]["warnings"]))

    def test_batch_rejects_single_row_flags(self):
        path = self.write_batch([self.row("/a")])
        code, _out, err = run_main([
            "test", "--from-json", str(path), "--status", "negative",
            "--work", str(self.work)])
        self.assertEqual(code, 2)
        self.assertIn("不能混用", err)

    def test_batch_empty_rejected(self):
        path = self.write_batch([])
        code, out, err = self.run_batch(path, "--json")
        payload = json.loads(out)
        self.assertEqual(code, 2, err)
        self.assertIn("非空数组", payload["error"])

    def test_batch_missing_file_exit_2(self):
        code, _out, err = run_main([
            "test", "--from-json", str(Path(self.tmp.name) / "nope.json"),
            "--work", str(self.work)])
        self.assertEqual(code, 2)
        self.assertIn("读取批量文件失败", err)

    def test_batch_text_prints_pending_hint(self):
        path = self.write_batch([self.row("/a")])
        code, out, _err = self.run_batch(path)
        self.assertEqual(code, 0)
        self.assertIn("下一步仍待测：0 项", out)
        self.assertIn("待测：0 项", out)

    def test_batch_rejects_forged_stamp_field(self):
        path = self.write_batch([self.row("/a", via="bootstrap")])
        code, out, err = self.run_batch(path, "--json")
        payload = json.loads(out)
        self.assertEqual(code, 2, err)
        self.assertIn("盖章字段", payload["error"])
        self.assertFalse(
            (self.work / "evidence" / "ledger.jsonl").exists())

    def test_batch_retry_writes_once(self):
        path = self.write_batch([self.row("/a")])
        real = ledger._commit_unlocked
        calls = {"n": 0}

        def flaky(work):
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("disk")
            return real(work)

        with mock.patch.object(
                ledger, "_commit_unlocked", side_effect=flaky):
            code, out, err = self.run_batch(path, "--json")
        payload = json.loads(out)
        fresh = [
            event for event in ledger.load_events(self.work)
            if not event.get("imported")
        ]
        self.assertEqual(code, 0, err)
        self.assertEqual(calls["n"], 2)
        self.assertTrue(any(
            "已自动重试一次" in warning
            for warning in payload["warnings"]))
        # 重试只写一次：一行 = row + 两个 status，没有翻倍。
        self.assertEqual(len(fresh), 3)

    def test_batch_empty_stdin_rejected(self):
        with mock.patch.object(sys, "stdin", io.StringIO("")):
            code, out, err = run_main([
                "test", "--from-json", "-", "--work", str(self.work),
                "--json"])
        payload = json.loads(out)
        self.assertEqual(code, 2, err)
        self.assertIn("非空数组", payload["error"])

    def test_single_mode_requires_row_and_status(self):
        code, _out, err = run_main(["test", "--work", str(self.work)])
        self.assertEqual(code, 2)
        self.assertIn("缺少 row", err)
        code, _out, err = run_main([
            "test", "new", "--work", str(self.work)])
        self.assertEqual(code, 2)
        self.assertIn("缺少 --status", err)


class BoundaryCommandTest(unittest.TestCase):
    """kt 闭包：边界动作留在入口内，事件带 via=kt。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.work = make_work(self.tmp.name)

    def test_skill_records_load(self):
        code, _out, err = run_main([
            "skill", "exploitation", "--signal", "准备 RCE 验证",
            "--work", str(self.work), "--json",
        ])
        events = ledger.load_events(self.work)
        manual = [
            event for event in events
            if event.get("kind") == "skill_load"
            and event.get("skill") == "exploitation"
            and not event.get("imported")
        ]
        self.assertEqual(code, 0, err)
        self.assertEqual(len(manual), 1)
        self.assertEqual(manual[0]["via"], "kt")

    def test_skill_set_row_merges_old_row(self):
        add_row(self.work, endpoint="/old", category="other")
        code, out, err = run_main([
            "skill", "--set-row", "#1", "--skill", "web-pentest",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        rows = ledger_rows(self.work)
        events = ledger.load_events(self.work)
        sets = [e for e in events if e.get("kind") == "skill_set"]
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["skill"], "web-pentest")
        self.assertEqual(rows[0]["技能"], "web-pentest")
        self.assertEqual(len(sets), 1)
        self.assertEqual(sets[0]["via"], "kt")

    def test_skill_set_row_requires_skill(self):
        add_row(self.work, endpoint="/old", category="other")
        code, _out, err = run_main([
            "skill", "--set-row", "#1", "--work", str(self.work)])
        self.assertEqual(code, 2)
        self.assertIn("--skill", err)

    def test_skill_load_requires_signal(self):
        code, _out, err = run_main([
            "skill", "web-pentest", "--work", str(self.work)])
        self.assertEqual(code, 2)
        self.assertIn("--signal", err)

    def test_skill_set_row_rejects_signal(self):
        code, _out, err = run_main([
            "skill", "--set-row", "#1", "--skill", "web-pentest",
            "--signal", "x", "--work", str(self.work)])
        self.assertEqual(code, 2)
        self.assertIn("互斥", err)

    def test_skill_load_rejects_set_skill_flag(self):
        code, _out, err = run_main([
            "skill", "web-pentest", "--signal", "x",
            "--skill", "exploitation", "--work", str(self.work)])
        self.assertEqual(code, 2)
        self.assertIn("--set-row", err)

    def test_skill_set_row_rejects_conflicting_names(self):
        code, _out, err = run_main([
            "skill", "web-pentest", "--set-row", "#1",
            "--skill", "exploitation", "--work", str(self.work)])
        self.assertEqual(code, 2)
        self.assertIn("不一致", err)

    def test_pause_then_resume(self):
        add_row(self.work)
        ledger_main(["start", "--work", str(self.work), "--row", "#1"])
        code, out, _err = run_main([
            "pause", "#1", "--reason", "先切走",
            "--resume", "回来复测", "--work", str(self.work),
        ])
        self.assertEqual(code, 0)
        self.assertIn("已暂停", out)
        code, out, _err = run_main([
            "resume", "#1", "--work", str(self.work)])
        self.assertEqual(code, 0)
        self.assertIn("已恢复", out)

    def test_test_reopen_concluded_row(self):
        run_main([
            "test", "new", "--status", "confirmed",
            "--evidence", "evidence/src/x.txt",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--work", str(self.work),
        ])
        code, out, err = run_main([
            "test", "#1", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--reopen", "--reason", "补充第二种信号后复测",
            "--work", str(self.work), "--json",
        ])
        events = ledger.load_events(self.work)
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["status"], "negative")
        self.assertEqual(ledger_rows(self.work)[0]["状态"], "negative")
        self.assertTrue(any(
            event.get("kind") == "status"
            and event.get("from") == "confirmed"
            and event.get("reason") for event in events))

    def test_reopen_without_reason_rejected(self):
        run_main([
            "test", "new", "--status", "confirmed",
            "--evidence", "evidence/src/x.txt",
            "--asset", "10.0.0.5", "--port", "80",
            "--endpoint", "/login", "--category", "sqli",
            "--work", str(self.work),
        ])
        code, _out, err = run_main([
            "test", "#1", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--reopen", "--work", str(self.work),
        ])
        self.assertEqual(code, 1)
        self.assertIn("--reason", err)
        self.assertEqual(ledger_rows(self.work)[0]["状态"], "confirmed")

    def test_test_resume_paused_row(self):
        add_row(self.work)
        ledger_main(["start", "--work", str(self.work), "--row", "#1"])
        ledger_main([
            "pause", "--work", str(self.work), "--row", "#1",
            "--reason", "切走", "--resume", "回来",
        ])
        code, _out, err = run_main([
            "test", "#1", "--status", "negative",
            "--evidence", "evidence/src/x.txt",
            "--resume", "--work", str(self.work),
        ])
        self.assertEqual(code, 0, err)
        self.assertEqual(ledger_rows(self.work)[0]["状态"], "negative")

    def test_import_append_writes_via_kt(self):
        scan = self.work / "evidence" / "src" / "httpx.jsonl"
        scan.write_text(
            '{"url": "http://10.0.0.5/admin", "webserver": "nginx"}\n',
            encoding="utf-8")
        code, out, err = run_main([
            "import", "--input", str(scan), "--append",
            "--work", str(self.work), "--json",
        ])
        payload = json.loads(out)
        events = ledger.load_events(self.work)
        row_events = [
            event for event in events
            if event.get("kind") == "row" and not event.get("imported")
        ]
        self.assertEqual(code, 0, err)
        self.assertTrue(payload["appended"])
        self.assertEqual(payload["imported"], 1)
        self.assertEqual(len(row_events), 1)
        self.assertEqual(row_events[0]["via"], "kt")
        self.assertEqual(ledger_rows(self.work)[0]["端口"], "80")

    def test_import_preview_does_not_write(self):
        scan = self.work / "evidence" / "src" / "httpx.jsonl"
        scan.write_text(
            '{"url": "http://10.0.0.5/admin"}\n', encoding="utf-8")
        code, _out, err = run_main([
            "import", "--input", str(scan), "--work", str(self.work),
        ])
        self.assertEqual(code, 0, err)
        self.assertFalse(
            (self.work / "evidence" / "ledger.jsonl").exists())

    def test_import_from_subdir_with_work_relative_input(self):
        # 复现 d44：cwd 在 evidence/src（会话目录被 cd 改过），
        # --input 写交战目录相对路径、不传 --work，仍应成功。
        scan = self.work / "evidence" / "src" / "httpx.jsonl"
        scan.write_text(
            '{"url": "http://10.0.0.5/admin", "webserver": "nginx"}\n',
            encoding="utf-8")
        old = os.getcwd()
        os.chdir(self.work / "evidence" / "src")
        self.addCleanup(os.chdir, old)
        code, out, err = run_main([
            "import", "--input", "evidence/src/httpx.jsonl",
            "--append", "--json",
        ])
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertTrue(payload["appended"])
        self.assertEqual(payload["imported"], 1)
        self.assertEqual(ledger_rows(self.work)[0]["端口"], "80")

    def test_plan_append_row(self):
        code, out, err = run_main([
            "plan", "append-row", "--section", "## 深度清单",
            "--row", "| 认证 | A1 登录编码 | todo | 待测 |",
            "--work", str(self.work),
        ])
        text = (self.work / "plan.md").read_text(encoding="utf-8")
        self.assertEqual(code, 0, err)
        self.assertIn("A1 登录编码", text)
        self.assertIn("OK", out)

    def test_plan_rejects_ledger_section(self):
        code, out, _err = run_main([
            "plan", "append-row", "--section", "## 攻击面账本",
            "--row", "| 1 | x | 80 | http | / | GET | sqli | untested | - | - |",
            "--work", str(self.work),
        ])
        self.assertEqual(code, 1)
        self.assertIn("事件流管理", out)

    def test_manifest_generates_file(self):
        code, out, err = run_main([
            "manifest", "--work", str(self.work), "--json"])
        payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["status"], "pass")
        self.assertTrue(
            (self.work / "evidence" / "manifest.json").is_file())

    def test_audit_shows_via_table(self):
        add_row(self.work)
        code, out, _err = run_main([
            "audit", "--work", str(self.work)])
        self.assertIn(code, (0, 1))
        self.assertIn("入口使用", out)
        self.assertIn("kt", out)

    def test_focus_outputs_workbench(self):
        add_row(self.work)
        code, out, _err = run_main([
            "focus", "--work", str(self.work)])
        self.assertEqual(code, 0)
        self.assertIn("待测", out)

    def test_new_prints_skill_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, _err = run_main([
                "new", "10.0.0.9", "--cwd", tmp, "--json"])
        payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["skill"], "pentest-flow")
        self.assertTrue(payload["skill_version"])


class CheckCommandTest(unittest.TestCase):
    def test_non_strict_zero_strict_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "report.md").write_text("x\n", encoding="utf-8")
            code, out, _err = run_main([
                "check", "--stage", "active", "--work", str(work)])
            strict, _out2, _err2 = run_main([
                "check", "--stage", "active", "--strict",
                "--work", str(work)])
        self.assertEqual(code, 0)
        self.assertIn("FAIL", out)
        self.assertEqual(strict, 1)

    def test_json_reports_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "report.md").write_text("x\n", encoding="utf-8")
            code, out, _err = run_main([
                "check", "--stage", "active", "--work", str(work),
                "--json"])
            payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["status"], "fail")
        self.assertTrue(payload["fails"])
        self.assertIn(
            "products.no_report_md",
            [item["rule_id"] for item in payload["fails"]])

    def test_active_pass_on_filled_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = filled_work(tmp)
            code, out, err = run_main([
                "check", "--stage", "active", "--work", str(work),
                "--json"])
            payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["fails"], [])

    def test_skeleton_stage_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, out, err = run_main([
                "check", "--stage", "skeleton", "--work", str(work)])
        self.assertEqual(code, 0, err)
        self.assertIn("CHECK skeleton: 0 fail", out)

    def test_end_stage_includes_time_burst_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            burst = [ledger.finding(
                "warn", "ledger.time.burst", "10/10 条入口事件集中在最后 10%")]
            with mock.patch.object(
                    ledger, "audit_time_distribution",
                    return_value=burst):
                _code, out, _err = run_main([
                    "check", "--stage", "end", "--work", str(work),
                    "--json"])
            payload = json.loads(out)
        self.assertIn(
            "ledger.time.burst",
            [item["rule_id"] for item in payload["warnings"]])

    def test_active_stage_skips_time_burst(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            with mock.patch.object(
                    ledger, "audit_time_distribution") as patched:
                run_main([
                    "check", "--stage", "active", "--work", str(work)])
        patched.assert_not_called()

    def test_end_stage_survives_broken_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "evidence" / "ledger.jsonl").write_text(
                '{"seq": null}\n', encoding="utf-8")
            code, out, err = run_main([
                "check", "--stage", "end", "--work", str(work),
                "--json"])
            payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertFalse(payload["ok"])
        self.assertIn(
            "ledger.stream.parse",
            [item["rule_id"] for item in payload["fails"]])

    def test_end_stage_survives_missing_ledger_section(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            plan_path = work / "plan.md"
            plan = plan_path.read_text(encoding="utf-8")
            plan_path.write_text(
                plan.replace("## 攻击面账本", "## 攻击面账本X"),
                encoding="utf-8")
            code, out, err = run_main([
                "check", "--stage", "end", "--work", str(work),
                "--json"])
            payload = json.loads(out)
        self.assertEqual(code, 0, err)
        self.assertIn(
            "structure.section.required",
            [item["rule_id"] for item in payload["fails"]])

    def test_time_burst_not_truncated_in_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            burst = [ledger.finding(
                "warn", "ledger.time.burst", "记录集中在收尾")]
            filler = [
                check_artifacts.Finding("x.filler", "warn", "f")
                for _ in range(25)
            ]
            with mock.patch.object(
                    check_artifacts, "run_rules",
                    return_value=([], filler)), \
                    mock.patch.object(
                        ledger, "audit_time_distribution",
                        return_value=burst):
                code, out, _err = run_main([
                    "check", "--stage", "end", "--work", str(work)])
        self.assertEqual(code, 0)
        self.assertIn("ledger.time.burst", out)
        self.assertIn("CHECK end: 0 fail, 26 warn", out)

    def test_time_burst_warns_do_not_change_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            burst = [ledger.finding(
                "warn", "ledger.time.burst", "记录集中在收尾")]
            with mock.patch.object(
                    check_artifacts, "run_rules",
                    return_value=([], [])), \
                    mock.patch.object(
                        ledger, "audit_time_distribution",
                        return_value=burst):
                code, out, _err = run_main([
                    "check", "--stage", "end", "--strict",
                    "--work", str(work), "--json"])
            payload = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(payload["summary"], {"fail": 0, "warn": 1})
        self.assertEqual(
            payload["warnings"][0]["rule_id"], "ledger.time.burst")
        self.assertTrue(payload["warnings"][0]["hint"])


class EndCommandTest(unittest.TestCase):
    def test_end_default_fails_on_skeleton(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, out, _err = run_main([
                "end", "--work", str(work), "--json"])
            payload = json.loads(out)
            self.assertFalse(
                (work / "evidence" / "ledger-report.md").exists())
        self.assertEqual(code, 1)
        self.assertFalse(payload["ok"])
        self.assertIsNone(payload["deliver"])
        self.assertTrue(payload["structure"]["fails"])

    def test_end_deliver_passes_on_filled_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = filled_work(tmp)
            code, out, err = run_main([
                "end", "--deliver", "--work", str(work), "--json"])
            payload = json.loads(out)
            report = work / "evidence" / "ledger-report.md"
            self.assertTrue(report.is_file())
        self.assertEqual(code, 0, err)
        self.assertTrue(payload["ok"])
        self.assertTrue(payload["deliver"]["ok"])
        self.assertIn("DELIVER PASS", payload["deliver"]["output"])
        self.assertTrue(payload["structure"]["ok"])

    def test_end_text_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = filled_work(tmp)
            code, out, err = run_main(["end", "--work", str(work)])
        self.assertEqual(code, 0, err)
        self.assertIn("END PASS", out)

    def test_end_includes_time_burst_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = filled_work(tmp)
            burst = [ledger.finding(
                "warn", "ledger.time.burst", "记录集中在收尾")]
            with mock.patch.object(
                    ledger, "audit_time_distribution",
                    return_value=burst):
                code, out, err = run_main(["end", "--work", str(work)])
        self.assertEqual(code, 0, err)
        self.assertIn("ledger.time.burst", out)


class ReferenceIndexTest(unittest.TestCase):
    def test_web_sections_are_real(self):
        refs = kt.reference_index("web", "web-pentest")
        self.assertTrue(refs)
        for ref in refs:
            self.assertTrue(Path(ref["file"]).is_file())
            self.assertGreater(ref["line"], 0)
            self.assertTrue(ref["section"])

    def test_unknown_category_empty(self):
        self.assertEqual(kt.reference_index("other", "web-pentest"), [])


class EndToEndTest(unittest.TestCase):
    def test_new_test_next_end_deliver(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, _out, err = run_main(["new", "10.0.0.5", "--cwd", tmp])
            self.assertEqual(code, 0, err)
            work = Path(tmp) / "Work" / "OC-10.0.0.5"
            fill_engagement(work)

            for endpoint, category, status, extra in (
                ("/login", "sqli", "negative",
                 ["--evidence", "evidence/src/x.txt"]),
                ("/api", "info_disclosure", "negative",
                 ["--evidence", "evidence/src/x.txt"]),
                ("/misc", "other", "n/a", []),
            ):
                code, out, err = run_main([
                    "test", "new", "--status", status,
                    "--asset", "10.0.0.5", "--port", "80",
                    "--endpoint", endpoint, "--category", category,
                    "--work", str(work), "--json",
                ] + extra)
                self.assertEqual(code, 0, err)
                self.assertTrue(json.loads(out)["ok"])

            next_code, next_out, _err = run_main([
                "next", "--work", str(work), "--json"])
            self.assertEqual(next_code, 1)
            self.assertEqual(json.loads(next_out)["items"], [])

            end_code, end_out, end_err = run_main([
                "end", "--deliver", "--work", str(work), "--json"])
            payload = json.loads(end_out)
            self.assertEqual(end_code, 0, end_err)
            self.assertTrue(payload["ok"])
            self.assertEqual(len(ledger_rows(work)), 4)
            self.assertTrue(
                (work / "evidence" / "ledger-report.md").is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
