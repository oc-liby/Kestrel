#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""evidence_manifest.py 的回归测试。

使用标准库 unittest：
    python tests/test_evidence_manifest.py -v
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import evidence_manifest  # noqa: E402


def make_work(tmp, files=None):
    """构造最小交战目录：evidence/src、evidence/scripts 与指定文件。"""
    work = Path(tmp) / "Work" / "OC-192.0.2.10"
    (work / "evidence" / "src").mkdir(parents=True)
    (work / "evidence" / "scripts").mkdir(parents=True)
    for rel, content in (files or {}).items():
        path = work / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            # 固定 LF：避免 Windows 默认转换 CRLF 让大小/哈希断言随平台漂移
            path.write_text(content, encoding="utf-8", newline="\n")
    return work


def run_cli(work, *args):
    cmd = [sys.executable, str(SCRIPTS / "evidence_manifest.py"), str(work)]
    cmd.extend(args)
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")


class ManifestBuildTest(unittest.TestCase):
    def test_entries_sorted_and_hashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(
                tmp,
                {
                    "evidence/src/b.txt": "b\n",
                    "evidence/src/a.txt": "a\n",
                },
            )
            manifest = evidence_manifest.build_manifest(work)
            paths = [entry["path"] for entry in manifest["entries"]]
            self.assertEqual(paths, ["evidence/src/a.txt", "evidence/src/b.txt"])
            self.assertEqual(manifest["entries"][0]["size"], 2)
            self.assertTrue(
                manifest["entries"][0]["sha256"].startswith("sha256:")
            )

    def test_manifest_excludes_ledger_runtime_files(self):
        """账本事件流/锁/报告是运行产物，不是交战证据。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(
                tmp,
                {
                    "evidence/src/a.txt": "a\n",
                    "evidence/ledger.jsonl": "{}\n",
                    "evidence/ledger.lock": "",
                    "evidence/ledger-report.md": "# report\n",
                    "evidence/ledger.jsonl.bak-20260101": "{}\n",
                },
            )
            manifest = evidence_manifest.build_manifest(work)
        paths = [entry["path"] for entry in manifest["entries"]]
        self.assertEqual(paths, ["evidence/src/a.txt"])

    def test_manifest_excludes_itself(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            evidence_manifest.write_manifest(
                work, evidence_manifest.build_manifest(work)
            )
            manifest = evidence_manifest.build_manifest(work)
            paths = [entry["path"] for entry in manifest["entries"]]
            self.assertNotIn(evidence_manifest.MANIFEST_REL, paths)

    def test_empty_evidence_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            manifest = evidence_manifest.build_manifest(work)
            self.assertEqual(manifest["entries"], [])

    def test_binary_file_hashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/blob.bin": b"\x00\xff\x10"})
            manifest = evidence_manifest.build_manifest(work)
            self.assertEqual(manifest["entries"][0]["size"], 3)
            self.assertEqual(len(manifest["entries"][0]["sha256"]), 71)

    def test_symlink_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/real.txt": "real\n"})
            link = work / "evidence/src/link.txt"
            try:
                os.symlink(work / "evidence/src/real.txt", link)
            except (OSError, NotImplementedError):
                self.skipTest("当前平台不允许创建符号链接")
            manifest = evidence_manifest.build_manifest(work)
            paths = [entry["path"] for entry in manifest["entries"]]
            self.assertIn("evidence/src/real.txt", paths)
            self.assertNotIn("evidence/src/link.txt", paths)


class ManifestCheckTest(unittest.TestCase):
    def test_check_passes_after_generate(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            evidence_manifest.write_manifest(
                work, evidence_manifest.build_manifest(work)
            )
            self.assertEqual(evidence_manifest.check_manifest(work), [])

    def test_check_requires_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            issues = evidence_manifest.check_manifest(work)
            self.assertTrue(any("先运行" in issue for issue in issues), issues)

    def test_check_detects_missing_new_and_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(
                tmp,
                {
                    "evidence/src/a.txt": "a\n",
                    "evidence/src/gone.txt": "x\n",
                },
            )
            evidence_manifest.write_manifest(
                work, evidence_manifest.build_manifest(work)
            )
            (work / "evidence/src/gone.txt").unlink()
            (work / "evidence/src/new.txt").write_text("n\n", encoding="utf-8")
            (work / "evidence/src/a.txt").write_text("b\n", encoding="utf-8")
            issues = evidence_manifest.check_manifest(work)
            joined = "\n".join(issues)
            self.assertIn("已不存在", joined)
            self.assertIn("新增未登记", joined)
            self.assertIn("已变化", joined)

    def test_old_manifest_with_ledger_files_is_compatible(self):
        """旧清单登记了 ledger 自身文件时，新版本不报“已不存在”。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            manifest = evidence_manifest.build_manifest(work)
            manifest["entries"].append({
                "path": "evidence/ledger.jsonl",
                "size": 0,
                "sha256": "sha256:" + "0" * 64,
            })
            evidence_manifest.write_manifest(work, manifest)
            self.assertEqual(evidence_manifest.check_manifest(work), [])


class VerifyFindingsTest(unittest.TestCase):
    def test_missing_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "findings.md").write_text(
                "## F-001: demo\n\n- 证据: evidence/src/missing.txt\n",
                encoding="utf-8",
            )
            issues = evidence_manifest.verify_findings(work)
            self.assertTrue(any("不存在" in issue for issue in issues), issues)

    def test_reference_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            (work / "findings.md").write_text(
                "## F-001: demo\n\n- 证据: evidence/src/a.txt\n",
                encoding="utf-8",
            )
            self.assertEqual(evidence_manifest.verify_findings(work), [])

    def test_ledger_runtime_file_cannot_be_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/ledger.jsonl": "{}\n"})
            (work / "findings.md").write_text(
                "## F-001: demo\n\n- 证据: evidence/ledger.jsonl\n",
                encoding="utf-8",
            )
            issues = evidence_manifest.verify_findings(work)
        self.assertTrue(any("不能作为证据" in issue for issue in issues), issues)

    def test_unregistered_reference_when_manifest_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            (work / "findings.md").write_text(
                "## F-001: demo\n\n- 证据: evidence/src/a.txt\n",
                encoding="utf-8",
            )
            evidence_manifest.write_manifest(
                work, evidence_manifest.build_manifest(work)
            )
            (work / "evidence/src/later.txt").write_text("l\n", encoding="utf-8")
            (work / "findings.md").write_text(
                "## F-001: demo\n\n- 证据: evidence/src/later.txt\n",
                encoding="utf-8",
            )
            issues = evidence_manifest.verify_findings(work)
            self.assertTrue(any("未登记" in issue for issue in issues), issues)

    def test_hash_line_checked(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            digest = evidence_manifest.sha256_file(work / "evidence/src/a.txt")
            (work / "findings.md").write_text(
                "## F-001: demo\n\n- 证据哈希：%s（evidence/src/a.txt）\n"
                % digest,
                encoding="utf-8",
            )
            self.assertEqual(evidence_manifest.verify_findings(work), [])
            (work / "evidence/src/a.txt").write_text("b\n", encoding="utf-8")
            issues = evidence_manifest.verify_findings(work)
            self.assertTrue(any("证据哈希行不一致" in issue for issue in issues), issues)

    def test_manifest_hash_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            evidence_manifest.write_manifest(
                work, evidence_manifest.build_manifest(work)
            )
            (work / "evidence/src/a.txt").write_text("b\n", encoding="utf-8")
            (work / "findings.md").write_text(
                "## F-001: demo\n\n- 证据: evidence/src/a.txt\n",
                encoding="utf-8",
            )
            issues = evidence_manifest.verify_findings(work)
            self.assertTrue(
                any("与清单哈希不一致" in issue for issue in issues), issues
            )

    def test_hash_line_vs_manifest_mismatch(self):
        """哈希行与实际文件一致，但清单仍是旧值时也要报出来。"""
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            evidence_manifest.write_manifest(
                work, evidence_manifest.build_manifest(work)
            )
            (work / "evidence/src/a.txt").write_text("b\n", encoding="utf-8")
            digest = evidence_manifest.sha256_file(work / "evidence/src/a.txt")
            (work / "findings.md").write_text(
                "## F-001: demo\n\n- 证据哈希：%s（evidence/src/a.txt）\n"
                % digest,
                encoding="utf-8",
            )
            issues = evidence_manifest.verify_findings(work)
            self.assertTrue(
                any("证据哈希行与清单不一致" in issue for issue in issues), issues
            )

    def test_wildcard_reference_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "findings.md").write_text(
                "## F-001: demo\n\n- 证据: evidence/src/*.txt\n",
                encoding="utf-8",
            )
            self.assertEqual(evidence_manifest.verify_findings(work), [])

    def test_template_placeholder_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "findings.md").write_text(
                "# findings\n\n<!-- - 证据：evidence/... -->\n",
                encoding="utf-8",
            )
            self.assertEqual(evidence_manifest.verify_findings(work), [])


class CliTest(unittest.TestCase):
    def test_generate_and_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            result = run_cli(work)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("已写入", result.stdout)
            self.assertTrue((work / evidence_manifest.MANIFEST_REL).is_file())
            result = run_cli(work, "--check")
            self.assertEqual(result.returncode, 0, result.stdout)

    def test_check_fails_after_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            run_cli(work)
            (work / "evidence/src/a.txt").write_text("b\n", encoding="utf-8")
            result = run_cli(work, "--check")
            self.assertEqual(result.returncode, 1)
            self.assertIn("FAIL", result.stdout)

    def test_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            run_cli(work)
            result = run_cli(work, "--check", "--json")
            payload = json.loads(result.stdout)
            self.assertEqual(payload["status"], "pass")
            self.assertEqual(payload["commands"], ["check"])
            self.assertEqual(payload["files"], 1)

    def test_missing_work_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_cli(Path(tmp) / "nope")
            self.assertEqual(result.returncode, 2)
            self.assertIn("工作目录不存在", result.stdout)

    def test_missing_evidence_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "Work" / "OC-demo"
            work.mkdir(parents=True)
            result = run_cli(work)
            self.assertEqual(result.returncode, 2)
            self.assertIn("evidence/ 目录不存在", result.stdout)


class MainTest(unittest.TestCase):
    """直接调用 main()，覆盖 CLI 分支（subprocess 不计入覆盖率统计）。"""

    def call_main(self, work, *args):
        out = io.StringIO()
        argv = ["evidence_manifest.py", str(work), *args]
        with mock.patch.object(sys, "argv", argv):
            with contextlib.redirect_stdout(out):
                code = evidence_manifest.main()
        return code, out.getvalue()

    def test_generate_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            code, out = self.call_main(work)
            self.assertEqual(code, 0)
            self.assertIn("已写入", out)

    def test_check_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            self.call_main(work)
            code, out = self.call_main(work, "--check", "--json")
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["status"], "pass")
            self.assertEqual(payload["commands"], ["check"])

    def test_check_and_verify_combined_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            self.call_main(work)
            (work / "findings.md").write_text(
                "## F-001: x\n\n- 证据: evidence/src/missing.txt\n",
                encoding="utf-8",
            )
            code, out = self.call_main(work, "--check", "--verify-findings", "--json")
            self.assertEqual(code, 1)
            payload = json.loads(out)
            self.assertEqual(payload["commands"], ["check", "verify-findings"])
            self.assertEqual(payload["status"], "fail")

    def test_verify_findings_fail_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            (work / "findings.md").write_text(
                "## F-001: x\n\n- 证据: evidence/src/missing.txt\n",
                encoding="utf-8",
            )
            code, out = self.call_main(work, "--verify-findings")
            self.assertEqual(code, 1)
            self.assertIn("不存在", out)

    def test_bad_work_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self.call_main(Path(tmp) / "nope")
            self.assertEqual(code, 2)
            self.assertIn("工作目录不存在", out)

    def test_bad_evidence_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "Work" / "OC-demo"
            work.mkdir(parents=True)
            code, out = self.call_main(work)
            self.assertEqual(code, 2)
            self.assertIn("evidence/ 目录不存在", out)

    def test_corrupt_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, {"evidence/src/a.txt": "a\n"})
            path = work / "evidence" / "manifest.json"
            path.write_text("{bad", encoding="utf-8")
            code, out = self.call_main(work, "--check")
            self.assertEqual(code, 1)
            self.assertIn("不可解析", out)
            path.write_text("[]", encoding="utf-8")
            code, out = self.call_main(work, "--check")
            self.assertEqual(code, 1)
            self.assertIn("不可解析", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
