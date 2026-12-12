#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""new_engagement.py 的回归测试。"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import new_engagement  # noqa: E402


class NewEngagementTest(unittest.TestCase):
    def test_normalize_target_strips_scheme_port_path(self):
        self.assertEqual(
            new_engagement.normalize_target("https://example.com:8443/a/b"),
            "example.com",
        )
        self.assertEqual(new_engagement.normalize_target("10.0.0.5"), "10.0.0.5")
        self.assertEqual(
            new_engagement.normalize_target("https://10.0.0.5:8443"),
            "10.0.0.5",
        )

    def test_create_engagement_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = new_engagement.create_engagement(
                "https://example.com:8443/a/b", Path(tmp)
            )
            self.assertEqual(work, Path(tmp) / "Work" / "OC-example.com")
            for name in ("roe.yaml", "plan.md", "findings.md"):
                self.assertTrue((work / name).is_file(), name)
            # workbench 是按需派生视图，不在骨架里预创建。
            self.assertFalse((work / "workbench.md").exists())
            for name in ("scripts", "src", "tokens"):
                self.assertTrue((work / "evidence" / name).is_dir(), name)
            # 空事件流会与「无流」混淆；骨架不预创建 ledger.jsonl。
            self.assertFalse((work / "evidence" / "ledger.jsonl").exists())
            text = (work / "plan.md").read_text(encoding="utf-8")
            for placeholder in ("{{TARGET}}", "{{DATE}}", "{{TIME}}"):
                self.assertNotIn(placeholder, text)
            self.assertIn("## 结束检查", text)
            self.assertIn("| 14 |", text)

    def test_existing_directory_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            new_engagement.create_engagement("10.0.0.5", Path(tmp))
            with self.assertRaises(new_engagement.EngagementExistsError):
                new_engagement.create_engagement("10.0.0.5", Path(tmp))

    def test_force_creates_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = new_engagement.create_engagement("10.0.0.5", Path(tmp))
            (work / "plan.md").write_text("旧内容\n", encoding="utf-8")
            (work / "evidence" / "ledger.jsonl").write_text(
                '{"seq": 1}\n', encoding="utf-8")
            (work / "evidence" / "ledger.lock").write_text("", encoding="utf-8")
            (work / "workbench.md").write_text(
                "# 工作台\n旧焦点 #1 /old\n", encoding="utf-8")
            new_engagement.create_engagement("10.0.0.5", Path(tmp), force=True)
            backups = list(work.glob(".new-engagement-backup-*"))
            self.assertEqual(len(backups), 1, backups)
            self.assertEqual(
                (backups[0] / "plan.md").read_text(encoding="utf-8"), "旧内容\n"
            )
            self.assertEqual(
                (backups[0] / "evidence" / "ledger.jsonl").read_text(
                    encoding="utf-8"),
                '{"seq": 1}\n',
            )
            # 重建后的活动账本必须是干净的，不能复活旧行/旧 freeze。
            self.assertFalse((work / "evidence" / "ledger.jsonl").exists())
            self.assertFalse((work / "evidence" / "ledger.lock").exists())
            # workbench 是派生视图，重建后不能保留旧焦点。
            self.assertFalse((work / "workbench.md").exists())
            self.assertEqual(
                (backups[0] / "workbench.md").read_text(encoding="utf-8"),
                "# 工作台\n旧焦点 #1 /old\n",
            )

    def test_new_engagement_writes_markers(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = new_engagement.create_engagement("10.0.0.5", Path(tmp))
            plan = (work / "plan.md").read_text(encoding="utf-8")
            roe = (work / "roe.yaml").read_text(encoding="utf-8")
            self.assertIn("<!-- artifact_contract: 3 -->", plan)
            self.assertIn("contract_version: 3", roe)

    def test_generated_plan_passes_skeleton(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = new_engagement.create_engagement("10.0.0.5", Path(tmp))
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "check_artifacts.py"),
                    "--skeleton",
                    str(work),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("SKELETON PASS", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
