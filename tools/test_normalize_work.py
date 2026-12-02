#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""normalize_work.py 的回归测试。"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import normalize_work  # noqa: E402


class NormalizeFindingsTest(unittest.TestCase):
    def test_bare_f1_converted(self):
        new_text, changes = normalize_work.normalize_findings("## F1\n")
        self.assertEqual(new_text, "## F-001\n")
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0][1], "## F1")

    def test_f12_and_suffix_preserved(self):
        new_text, _ = normalize_work.normalize_findings("## F12 标题\n## F1. 标题\n")
        self.assertIn("## F-012 标题", new_text)
        self.assertIn("## F-001. 标题", new_text)

    def test_f01_converted(self):
        new_text, _ = normalize_work.normalize_findings("## F-01 标题\n## F-02 标题\n")
        self.assertIn("## F-001 标题", new_text)
        self.assertIn("## F-002 标题", new_text)

    def test_f1_with_dash_converted(self):
        new_text, _ = normalize_work.normalize_findings("## F-1 标题\n")
        self.assertIn("## F-001 标题", new_text)

    def test_four_digit_unchanged(self):
        text = "## F-0001 标题\n## F-0015 标题\n"
        new_text, changes = normalize_work.normalize_findings(text)
        self.assertEqual(new_text, text)
        self.assertEqual(changes, [])

    def test_crlf_preserved(self):
        text = "## F1 标题\r\n正文\r\n"
        new_text, _ = normalize_work.normalize_findings(text)
        self.assertEqual(new_text, "## F-001 标题\r\n正文\r\n")

    def test_already_normalized_unchanged(self):
        text = "## F-001 标题\n## F-abc\n"
        new_text, changes = normalize_work.normalize_findings(text)
        self.assertEqual(new_text, text)
        self.assertEqual(changes, [])
        skipped = normalize_work.skipped_titles(text)
        self.assertEqual(len(skipped), 1, skipped)

    def test_idempotent(self):
        once, _ = normalize_work.normalize_findings("## F1\n## F12 x\n")
        twice, changes = normalize_work.normalize_findings(once)
        self.assertEqual(twice, once)
        self.assertEqual(changes, [])

    def test_body_and_evidence_unchanged(self):
        text = "## F1 标题\n- 状态：confirmed\n- 证据：evidence/x.txt\n正文\n"
        new_text, _ = normalize_work.normalize_findings(text)
        self.assertEqual(new_text.replace("## F-001", "## F1"), text)


class NormalizeWorkDirTest(unittest.TestCase):
    def make_work(self, tmp):
        work = Path(tmp) / "OC-test"
        work.mkdir()
        findings = work / "findings.md"
        findings.write_text("## F1 标题\n- 证据：evidence/x.txt\n", encoding="utf-8")
        return work, findings

    def test_dry_run_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            _work, findings = self.make_work(tmp)
            normalize_work.normalize_work(Path(tmp), apply=False)
            self.assertEqual(
                findings.read_text(encoding="utf-8"),
                "## F1 标题\n- 证据：evidence/x.txt\n",
            )

    def test_apply_preserves_crlf(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "OC-test"
            work.mkdir()
            findings = work / "findings.md"
            findings.write_bytes(b"## F1 title\r\nbody\r\n")
            normalize_work.normalize_work(Path(tmp), apply=True)
            data = findings.read_bytes()
            self.assertIn(b"## F-001 title\r\nbody\r\n", data)

    def test_apply_creates_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            work, findings = self.make_work(tmp)
            normalize_work.normalize_work(Path(tmp), apply=True)
            self.assertEqual(
                findings.read_text(encoding="utf-8"),
                "## F-001 标题\n- 证据：evidence/x.txt\n",
            )
            backups = list(work.glob(".normalize-backup-*/findings.md"))
            self.assertEqual(len(backups), 1, backups)
            self.assertEqual(
                backups[0].read_text(encoding="utf-8"),
                "## F1 标题\n- 证据：evidence/x.txt\n",
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
