#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_skill_args.py 的回归测试。"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_skill_args  # noqa: E402


def make_skill(root, text, name="SKILL.md"):
    path = Path(root) / "skills" / "x" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def run_main(argv):
    out = io.StringIO()
    with mock.patch.object(sys, "argv", argv):
        with contextlib.redirect_stdout(out):
            code = check_skill_args.main()
    return code, out.getvalue()


class ScanTest(unittest.TestCase):
    def test_detects_positional_and_arguments(self):
        text = "\n".join(
            ["a $1", "b $@", "c $ARGUMENTS", "d ${1}", "e ${2:-x}",
             "f ${@}", "g ${ARGUMENTS}"]
        )
        matches = [item[1] for item in check_skill_args.scan_text(text)]
        self.assertEqual(matches[:4], ["$1", "$@", "$ARGUMENTS", "${1}"])
        # ${2:-x} 的具体截断位置属于实现细节，只锁定「命中」。
        self.assertTrue(matches[4].startswith("${2"))
        self.assertEqual(matches[5:], ["${@}", "${ARGUMENTS}"])

    def test_ignores_safe_shell_text(self):
        text = (
            "awk '{print $1}' 会命中，但以下安全：\n"
            "cat${IFS}flag ${7*7} $? $# $EVID $50 $10\n"
            "sed 's#x$##'\n"
        )
        matches = [item[1] for item in check_skill_args.scan_text(text)]
        self.assertEqual(matches, ["$1"])

    def test_detects_arguments_next_to_cjk(self):
        # bash 变量名只接受 ASCII；中文紧邻时 arg 仍会被替换污染。
        matches = [
            item[1]
            for item in check_skill_args.scan_text("$ARGUMENTS后\n输入$ARGUMENTS用")
        ]
        self.assertEqual(matches, ["$ARGUMENTS", "$ARGUMENTS"])

    def test_ifs9_regression(self):
        # d9bf759 的真实触发场景：cat${IFS}$9
        matches = [item[1] for item in check_skill_args.scan_text("cat${IFS}$9\n")]
        self.assertEqual(matches, ["$9"])

    def test_only_skill_md_scanned(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill(tmp, "safe text\n")
            make_skill(
                tmp,
                "awk '{print $1}'\n",
                name="references/note.md",
            )
            self.assertEqual(check_skill_args.check(tmp), [])

    def test_check_reports_file_and_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill(tmp, "line one\nawk '{print $1}'\n")
            issues = check_skill_args.check(tmp)
            self.assertEqual(len(issues), 1)
            self.assertEqual(issues[0]["kind"], "placeholder")
            self.assertEqual(issues[0]["line"], 2)
            self.assertIn("SKILL.md", issues[0]["file"])


class MainTest(unittest.TestCase):
    def test_main_json_fail_and_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill(tmp, "awk '{print $1}'\n")
            argv = ["check_skill_args.py", "--json", "--root", tmp]
            code, out = run_main(argv)
            self.assertEqual(code, 1)
            payload = json.loads(out)
            self.assertEqual(payload["status"], "fail")

            make_skill(tmp, "safe text\n")
            code, out = run_main(argv)
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["status"], "pass")

    def test_plain_output_includes_location_and_hint(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill(tmp, "line one\nawk '{print $1}'\n")
            code, out = run_main(["check_skill_args.py", "--root", tmp])
            self.assertEqual(code, 1)
            self.assertIn("SKILL.md:2", out)
            self.assertIn("提示:", out)

    def test_missing_root_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = str(Path(tmp) / "missing")
            code, out = run_main(["check_skill_args.py", "--json", "--root", missing])
            self.assertEqual(code, 1)
            payload = json.loads(out)
            self.assertEqual(payload["status"], "fail")
            self.assertEqual(payload["issues"][0]["kind"], "root")

            code, out = run_main(["check_skill_args.py", "--root", missing])
            self.assertEqual(code, 1)
            self.assertIn("skills 目录不存在", out)

    def test_undecodable_skill_reports_issue(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "skills" / "x" / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_bytes("中文".encode("gbk"))

            issues = check_skill_args.check(tmp)
            self.assertEqual(len(issues), 1)
            self.assertEqual(issues[0]["kind"], "decode")

            code, out = run_main(["check_skill_args.py", "--json", "--root", tmp])
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["issues"][0]["kind"], "decode")


if __name__ == "__main__":
    unittest.main(verbosity=2)
