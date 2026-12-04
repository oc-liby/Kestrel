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


class ScanTest(unittest.TestCase):
    def test_detects_positional_and_arguments(self):
        text = "\n".join(
            ["a $1", "b $@", "c $ARGUMENTS", "d ${1}", "e ${2:-x}",
             "f ${@}", "g ${ARGUMENTS}"]
        )
        matches = [item[1] for item in check_skill_args.scan_text(text)]
        self.assertEqual(
            matches,
            ["$1", "$@", "$ARGUMENTS", "${1}", "${2:", "${@}", "${ARGUMENTS}"],
        )

    def test_ignores_safe_shell_text(self):
        text = (
            "awk '{print $1}' 会命中，但以下安全：\n"
            "cat${IFS}flag ${7*7} $? $# $EVID $50 $10\n"
            "sed 's#x$##'\n"
        )
        matches = [item[1] for item in check_skill_args.scan_text(text)]
        self.assertEqual(matches, ["$1"])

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
            self.assertEqual(issues[0]["line"], 2)
            self.assertIn("SKILL.md", issues[0]["file"])

    def test_main_json_fail_and_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_skill(tmp, "awk '{print $1}'\n")
            argv = ["check_skill_args.py", "--json", "--root", tmp]
            out = io.StringIO()
            with mock.patch.object(sys, "argv", argv):
                with contextlib.redirect_stdout(out):
                    self.assertEqual(check_skill_args.main(), 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["status"], "fail")

            make_skill(tmp, "safe text\n")
            out = io.StringIO()
            with mock.patch.object(sys, "argv", argv):
                with contextlib.redirect_stdout(out):
                    self.assertEqual(check_skill_args.main(), 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["status"], "pass")


if __name__ == "__main__":
    unittest.main(verbosity=2)
