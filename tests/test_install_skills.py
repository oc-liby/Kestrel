#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安装机制测试：清单哈希、镜像同步与漂移检测。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import install_skills  # noqa: E402


def make_repo(tmp):
    skills = Path(tmp) / "skills"
    alpha = skills / "alpha"
    (alpha / "scripts").mkdir(parents=True)
    (alpha / "SKILL.md").write_text(
        '---\nname: alpha\nmetadata:\n  version: "1.0.0"\n---\nbody\n',
        encoding="utf-8")
    (alpha / "scripts" / "x.py").write_text("print(1)\n", encoding="utf-8")
    beta = skills / "beta"
    beta.mkdir(parents=True)
    (beta / "SKILL.md").write_text(
        '---\nname: beta\nmetadata:\n  version: "2.0.0"\n---\n',
        encoding="utf-8")
    return skills


class InstallSkillsTest(unittest.TestCase):
    def test_manifest_hash_ignores_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills = make_repo(tmp)
            first = install_skills.build_manifest(skills)
            cache = skills / "alpha" / "__pycache__"
            cache.mkdir()
            (cache / "x.pyc").write_bytes(b"cache")
            second = install_skills.build_manifest(skills)
        self.assertEqual(first, second)
        self.assertEqual(set(first["skills"]), {"alpha", "beta"})
        self.assertEqual(first["skills"]["alpha"]["version"], "1.0.0")
        self.assertEqual(first["skills"]["alpha"]["files"], 2)

    def test_install_then_check_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills = make_repo(tmp)
            target = Path(tmp) / "target"
            manifest = install_skills.build_manifest(skills)
            install_skills.install_target(
                target, manifest, None, skills_dir=skills)
            status, problems = install_skills.compare_target(
                target, manifest, explicit=True)
        self.assertEqual(status, "ok", problems)

    def test_tampered_target_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills = make_repo(tmp)
            target = Path(tmp) / "target"
            manifest = install_skills.build_manifest(skills)
            install_skills.install_target(
                target, manifest, None, skills_dir=skills)
            (target / "alpha" / "SKILL.md").write_text(
                "tampered\n", encoding="utf-8")
            status, problems = install_skills.compare_target(
                target, manifest, explicit=True)
        self.assertEqual(status, "fail")
        self.assertTrue(any("实际内容" in item for item in problems))

    def test_missing_manifest_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            skills = make_repo(tmp)
            target = Path(tmp) / "target"
            manifest = install_skills.build_manifest(skills)
            install_skills.install_target(
                target, manifest, None, skills_dir=skills)
            (target / install_skills.MANIFEST_NAME).unlink()
            status, problems = install_skills.compare_target(
                target, manifest, explicit=True)
        self.assertEqual(status, "fail")
        self.assertTrue(any("缺安装清单" in item for item in problems))

    def test_missing_default_target_is_skip(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = install_skills.build_manifest()
            status, problems = install_skills.compare_target(
                Path(tmp) / "nope", manifest, explicit=False)
        self.assertEqual(status, "skip")

    def test_missing_explicit_target_is_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = install_skills.build_manifest()
            status, _problems = install_skills.compare_target(
                Path(tmp) / "nope", manifest, explicit=True)
        self.assertEqual(status, "fail")

    def test_repository_manifest_is_current(self):
        """提交的 install-manifest.json 必须与仓库内容一致。"""
        path = ROOT / install_skills.MANIFEST_NAME
        self.assertTrue(path.is_file(), "缺少 install-manifest.json；make install")
        committed = json.loads(path.read_text(encoding="utf-8"))
        current = install_skills.build_manifest()
        self.assertEqual(committed["skills"], current["skills"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
