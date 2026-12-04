#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""reference_index.py 的回归测试。"""

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import reference_index  # noqa: E402


def make_ref(root, name, lines):
    path = Path(root) / "skills" / "x" / "references" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return path


def big_lines():
    lines = ["# big", "", "## A", "", "text"]
    lines += ["filler"] * 801
    lines += ["## B", "", "tail"]
    return lines


class HeadingTest(unittest.TestCase):
    def test_heading_lines_skips_fences(self):
        lines = ["## A", "```", "## NotHeading", "```", "### B"]
        self.assertEqual(
            reference_index.heading_lines(lines),
            [(1, 2, "A"), (5, 3, "B")],
        )

    def test_has_dir_only_scans_head(self):
        lines = ["# x"] + ["filler"] * 200 + ["## 目录"]
        self.assertFalse(reference_index.has_dir(lines))
        self.assertTrue(reference_index.has_dir(["## 目录"]))


class InsertTest(unittest.TestCase):
    def test_insert_dir_and_line_numbers(self):
        text = "\n".join(big_lines()) + "\n"
        new_text, changed = reference_index.insert_dir(text)
        self.assertTrue(changed)
        lines = new_text.splitlines()
        self.assertIn("## 目录", lines[:20])
        self.assertEqual(lines[9], "## A")
        self.assertIn("- L10 A", new_text)

    def test_existing_dir_not_changed(self):
        text = "# x\n\n## 目录\n\n- L3 A\n\n## A\n"
        new_text, changed = reference_index.insert_dir(text)
        self.assertFalse(changed)
        self.assertEqual(new_text, text)

    def test_no_heading_not_changed(self):
        new_text, changed = reference_index.insert_dir("# x\n\ntext\n")
        self.assertFalse(changed)
        self.assertEqual(new_text, "# x\n\ntext\n")


class CheckProcessTest(unittest.TestCase):
    def test_check_reports_only_big_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_ref(tmp, "big.md", big_lines())
            make_ref(tmp, "small.md", ["# small", "", "## A", "", "x"])
            issues = reference_index.check(tmp)
            self.assertEqual(len(issues), 1)
            self.assertIn("big.md", issues[0])

    def test_process_generates_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_ref(tmp, "big.md", big_lines())
            changed = reference_index.process(tmp)
            self.assertEqual(changed, [path])
            self.assertIn("## 目录", path.read_text(encoding="utf-8"))
            self.assertEqual(reference_index.check(tmp), [])

    def test_check_detects_stale_line_numbers(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_ref(tmp, "big.md", big_lines())
            reference_index.process(tmp)
            text = path.read_text(encoding="utf-8")
            # 在首个二级标题前插入一行，目录行号整体 +1
            path.write_text(
                text.replace("## A", "extra\n## A", 1),
                encoding="utf-8",
                newline="\n",
            )
            issues = reference_index.check(tmp)
            self.assertTrue([i for i in issues if "已过期" in i], issues)

    def test_check_detects_renamed_heading(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_ref(tmp, "big.md", big_lines())
            reference_index.process(tmp)
            text = path.read_text(encoding="utf-8")
            path.write_text(
                text.replace("## B", "## C", 1), encoding="utf-8", newline="\n"
            )
            issues = reference_index.check(tmp)
            self.assertTrue([i for i in issues if "已过期" in i], issues)

    def test_check_detects_missing_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_ref(tmp, "big.md", big_lines())
            reference_index.process(tmp)
            text = path.read_text(encoding="utf-8")
            path.write_text(
                text.replace("- L10 A\n", "", 1), encoding="utf-8", newline="\n"
            )
            issues = reference_index.check(tmp)
            self.assertTrue([i for i in issues if "已过期" in i], issues)

    def test_check_skips_manual_dir(self):
        """手工维护目录（有分组、无生成器说明）不参与时效校验。"""
        with tempfile.TemporaryDirectory() as tmp:
            manual = ["# big", "", "## 目录", "", "> 手工维护", "", "**分组**",
                      "- L10 A", ""] + big_lines()
            make_ref(tmp, "big.md", manual)
            self.assertEqual(reference_index.check(tmp), [])

    def test_dry_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_ref(tmp, "big.md", big_lines())
            before = path.read_text(encoding="utf-8")
            changed = reference_index.process(tmp, dry_run=True)
            self.assertEqual(len(changed), 1)
            self.assertEqual(path.read_text(encoding="utf-8"), before)

    def test_main_check_fails_then_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_ref(tmp, "big.md", big_lines())
            argv = ["reference_index.py", "--check", "--root", tmp]
            with mock.patch.object(sys, "argv", argv):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(reference_index.main(), 1)
            reference_index.process(tmp)
            with mock.patch.object(sys, "argv", argv):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(reference_index.main(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
