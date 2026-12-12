#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_contracts 内置 SKILL.md 位置参数检查的回归测试。"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_contracts as cc  # noqa: E402


def make_skill(root, text, name="SKILL.md"):
    path = Path(root) / "skills" / "x" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


class ScanTest(unittest.TestCase):
    def test_detects_positional_and_arguments(self):
        text = "\n".join(
            ["a $1", "b $@", "c $ARGUMENTS", "d ${1}", "e ${2:-x}",
             "f ${@}", "g ${ARGUMENTS}"]
        )
        matches = [item[2] for item in cc.check_skill_args(
            self.root_with(text))[0:1]]
        # 每行只报第一个命中；逐行验证关键模式。
        self.assertEqual(matches, ["$1"])
        for line, expected in (("b $@", "$@"), ("c $ARGUMENTS", "$ARGUMENTS"),
                               ("d ${1}", "${1}"), ("f ${@}", "${@}"),
                               ("g ${ARGUMENTS}", "${ARGUMENTS}")):
            with tempfile.TemporaryDirectory() as tmp:
                make_skill(tmp, line)
                issues = cc.check_skill_args(tmp)
                self.assertEqual(issues[0][2], expected)

    def root_with(self, text):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        make_skill(tmp.name, text)
        return tmp.name

    def test_ignores_safe_shell_text(self):
        text = (
            "awk '{print $1}' 会命中，但以下安全：\n"
            "cat${IFS}flag ${7*7} $? $# $EVID $50 $10\n"
            "sed 's#x$##'\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            make_skill(tmp, text)
            issues = cc.check_skill_args(tmp)
        self.assertEqual([item[2] for item in issues], ["$1"])

    def test_detects_arguments_next_to_cjk(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill(tmp, "$ARGUMENTS后\n输入$ARGUMENTS用")
            issues = cc.check_skill_args(tmp)
        self.assertEqual([item[2] for item in issues], ["$ARGUMENTS", "$ARGUMENTS"])

    def test_only_skill_md_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill(tmp, "safe text\n")
            make_skill(tmp, "awk '{print $1}'\n", name="references/note.md")
            self.assertEqual(cc.check_skill_args(tmp), [])

    def test_reports_file_and_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill(tmp, "line one\nawk '{print $1}'\n")
            issues = cc.check_skill_args(tmp)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0][1], 2)
        self.assertIn("SKILL.md", issues[0][0])

    def test_missing_skills_dir_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            issues = cc.check_skill_args(tmp)
        self.assertEqual(len(issues), 1)
        self.assertIn("skills 目录不存在", issues[0][3])

    def test_undecodable_skill_reports_issue(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "skills" / "x" / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_bytes("中文".encode("gbk"))
            issues = cc.check_skill_args(tmp)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0][1], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
