#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安装机制测试：清单哈希、镜像同步与漂移检测。"""

import argparse
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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


def make_kt_target(tmp):
    """最小安装目标：只含 pentest-flow/scripts/kt.py。"""
    target = Path(tmp) / "target"
    scripts = target / "pentest-flow" / "scripts"
    scripts.mkdir(parents=True)
    script = scripts / "kt.py"
    script.write_text(
        "#!/usr/bin/env python3\nprint('kt')\n", encoding="utf-8")
    return target, script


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


class KtEntryTest(unittest.TestCase):
    """make install 生成的 ~/.local/bin/kt 入口。"""

    def test_link_creates_symlink_and_marks_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            target, script = make_kt_target(tmp)
            entry = install_skills.link_kt(target, Path(tmp) / "bin")
            self.assertTrue(entry.is_symlink())
            self.assertEqual(entry.resolve(), script.resolve())
            self.assertTrue(os.access(script, os.X_OK))
            self.assertTrue(os.access(entry, os.X_OK))

    def test_link_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            target, script = make_kt_target(tmp)
            bin_dir = Path(tmp) / "bin"
            first = install_skills.link_kt(target, bin_dir)
            second = install_skills.link_kt(target, bin_dir)
            entries = list(bin_dir.iterdir())
            is_symlink = second.is_symlink()
            resolved = second.resolve()
            expected = script.resolve()
        self.assertEqual(first, second)
        self.assertTrue(is_symlink)
        self.assertEqual(resolved, expected)
        self.assertEqual(entries, [second])

    def test_link_falls_back_to_wrapper(self):
        with tempfile.TemporaryDirectory() as tmp:
            target, script = make_kt_target(tmp)
            with mock.patch.object(
                    install_skills.Path, "symlink_to",
                    side_effect=OSError("no symlink")):
                entry = install_skills.link_kt(target, Path(tmp) / "bin")
            text = entry.read_text(encoding="utf-8")
            executable = os.access(entry, os.X_OK)
            target_path = str(script.resolve())
        self.assertFalse(entry.is_symlink())
        self.assertIn("#!/bin/sh", text)
        self.assertIn("exec python3", text)
        self.assertIn(target_path, text)
        self.assertTrue(executable)

    def test_link_skips_target_without_pentest_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "target"
            target.mkdir()
            entry = install_skills.link_kt(target, Path(tmp) / "bin")
            exists = (Path(tmp) / "bin" / "kt").exists()
        self.assertIsNone(entry)
        self.assertFalse(exists)

    def test_install_bin_uses_first_target_with_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty"
            empty.mkdir()
            target, script = make_kt_target(tmp)
            entry = install_skills.install_bin(
                [empty, target], Path(tmp) / "bin")
            resolved = entry.resolve()
            expected = script.resolve()
        self.assertEqual(resolved, expected)

    def test_install_bin_none_when_all_targets_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty"
            empty.mkdir()
            entry = install_skills.install_bin(
                [empty], Path(tmp) / "bin")
        self.assertIsNone(entry)

    def test_link_replaces_stale_wrapper(self):
        with tempfile.TemporaryDirectory() as tmp:
            target, script = make_kt_target(tmp)
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            stale = bin_dir / "kt"
            stale.write_text(
                '#!/bin/sh\nexec python3 /old/kt.py "$@"\n',
                encoding="utf-8")
            entry = install_skills.link_kt(target, bin_dir)
            resolved = entry.resolve()
            expected = script.resolve()
        self.assertEqual(resolved, expected)

    def test_link_refuses_foreign_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            target, _script = make_kt_target(tmp)
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            foreign = bin_dir / "kt"
            foreign.write_text("old\n", encoding="utf-8")
            with self.assertRaises(OSError) as ctx:
                install_skills.link_kt(target, bin_dir)
            text = foreign.read_text(encoding="utf-8")
        self.assertIn("非 Kestrel 入口", str(ctx.exception))
        self.assertEqual(text, "old\n")

    def test_cmd_install_bin_failure_returns_one(self):
        manifest = {"schema_version": 1, "generator": "x", "skills": {}}
        with tempfile.TemporaryDirectory() as tmp:
            args = argparse.Namespace(
                target=[str(Path(tmp) / "skill-target")],
                bin_dir=str(Path(tmp) / "bin"), no_bin=False)
            with mock.patch.object(
                    install_skills, "build_manifest", return_value=manifest), \
                    mock.patch.object(install_skills, "write_manifest"), \
                    mock.patch.object(
                        install_skills, "install_target",
                        return_value=Path(tmp) / "target"), \
                    mock.patch.object(
                        install_skills, "install_bin",
                        side_effect=OSError("denied")):
                code = install_skills.cmd_install(args)
        self.assertEqual(code, 1)

    def test_cmd_install_no_bin_skips_entry(self):
        manifest = {"schema_version": 1, "generator": "x", "skills": {}}
        with tempfile.TemporaryDirectory() as tmp:
            args = argparse.Namespace(
                target=[str(Path(tmp) / "skill-target")],
                bin_dir=str(Path(tmp) / "bin"), no_bin=True)
            with mock.patch.object(
                    install_skills, "build_manifest", return_value=manifest), \
                    mock.patch.object(install_skills, "write_manifest"), \
                    mock.patch.object(
                        install_skills, "install_target",
                        return_value=Path(tmp) / "target"), \
                    mock.patch.object(install_skills, "install_bin") as linked:
                code = install_skills.cmd_install(args)
        self.assertEqual(code, 0)
        linked.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
