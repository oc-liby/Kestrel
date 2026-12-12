#!/usr/bin/env python3
"""check_contracts 的回归测试：frontmatter、跨技能引用、_shared 放行。"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_contracts as cc  # noqa: E402


def make_skill(root: Path, name: str, entry=False, requires="[pentest-flow]", triggers=True,
               references_skills=None):
    d = root / "skills" / name
    d.mkdir(parents=True)
    trig = '  triggers:\n    - "test signal"\n' if triggers else "  triggers: []\n"
    refs = ""
    if references_skills:
        refs = "  references_skills: [%s]\n" % ", ".join(references_skills)
    fm = (
        "---\n"
        f"name: {name}\n"
        "description: test skill for contracts\n"
        "metadata:\n"
        '  version: "0.1.0"\n'
        f"  entry: {'true' if entry else 'false'}\n"
        f"  requires: {requires}\n"
        f"{refs}"
        f"{trig}"
        '  layer: "skill"\n'
        '  risk: "low"\n'
        '  phase: "recon"\n'
        '  task_types: "pentest"\n'
        "---\n"
        f"# {name}\n"
    )
    (d / "SKILL.md").write_text(fm, encoding="utf-8")
    return d


class ContractsTest(unittest.TestCase):
    def run_check(self, build, strict=True):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build(root)
            skills = root / "skills"
            with mock.patch.object(cc, "SKILLS", skills):
                metas, issues = cc.collect()
                entry = cc.check_graph(metas, issues)
                refs = cc.scan_cross_refs(metas, entry)
                if strict and refs:
                    issues.extend("%s: 跨技能引用 %s" % (n, rel) for n, rel in refs)
                return issues, refs

    def test_missing_triggers_fails(self):
        def build(root):
            make_skill(root, "pentest-flow", entry=True, requires="[]")
            make_skill(root, "web", triggers=False)
        issues, _ = self.run_check(build)
        self.assertTrue([i for i in issues if "triggers" in i], issues)

    def test_cross_skill_reference_fails(self):
        def build(root):
            make_skill(root, "pentest-flow", entry=True, requires="[]")
            a = make_skill(root, "web")
            make_skill(root, "other")
            refs = a / "references"
            refs.mkdir()
            (refs / "note.md").write_text(
                "see `../../other/references/x.md`\n", encoding="utf-8"
            )
        issues, refs = self.run_check(build)
        self.assertTrue(refs, "应检出跨技能引用")
        self.assertTrue([i for i in issues if "跨技能引用" in i], issues)

    def test_references_skills_allows_cross_ref_without_load_prereq(self):
        """references_skills 是引用白名单，不进入 requires 加载闭包。"""
        def build(root):
            make_skill(root, "pentest-flow", entry=True, requires="[]")
            a = make_skill(root, "web", references_skills=["other"])
            make_skill(root, "other")
            refs = a / "references"
            refs.mkdir()
            (refs / "note.md").write_text(
                "see `../../other/references/x.md`\n", encoding="utf-8"
            )
        issues, refs = self.run_check(build)
        self.assertFalse(refs, refs)
        self.assertFalse([i for i in issues if "跨技能引用" in i], issues)

    def test_shared_reference_passes(self):
        def build(root):
            make_skill(root, "pentest-flow", entry=True, requires="[]")
            a = make_skill(root, "web")
            refs = a / "references"
            refs.mkdir()
            (refs / "note.md").write_text(
                "see `../../pentest-flow/references/_shared/web/x.md`\n", encoding="utf-8"
            )
        issues, refs = self.run_check(build)
        self.assertFalse(refs, refs)
        self.assertFalse([i for i in issues if "跨技能引用" in i], issues)


class DataGraphTest(unittest.TestCase):
    @staticmethod
    def metas(mapping):
        return {
            name: {"meta": {"requires": req, "consumes": cons, "produces": prod}}
            for name, (req, cons, prod) in mapping.items()
        }

    def test_unknown_artifact_fails(self):
        issues, _ = cc.check_data_graph(self.metas({"a": ([], ["nope"], [])}))
        self.assertTrue([i for i in issues if "非法值" in i], issues)

    def test_broken_consumes_fails(self):
        issues, _ = cc.check_data_graph(
            self.metas({"a": ([], ["asset_baseline"], [])})
        )
        self.assertTrue([i for i in issues if "断链" in i], issues)

    def test_lenient_turns_break_into_warning(self):
        issues, warnings = cc.check_data_graph(
            self.metas({"a": ([], ["asset_baseline"], [])}), lenient=True
        )
        self.assertFalse([i for i in issues if "断链" in i], issues)
        self.assertTrue([w for w in warnings if "断链" in w], warnings)

    def test_satisfied_consumes_passes(self):
        issues, warnings = cc.check_data_graph(
            self.metas({
                "a": ([], [], ["asset_baseline"]),
                "b": ([], ["asset_baseline"], []),
            })
        )
        self.assertEqual(issues, [])
        self.assertEqual(warnings, [])

    def test_closure_seeds_unknown_skill(self):
        issues = []
        cc.check_closure_seeds(
            {"closure_seeds": [{"key": "x", "load": ["nope"]}]},
            {"a": {}},
            issues,
        )
        self.assertTrue([i for i in issues if "技能不存在" in i], issues)

    def test_closure_seeds_duplicate_key(self):
        issues = []
        cc.check_closure_seeds(
            {"closure_seeds": [
                {"key": "x", "load": ["a"]},
                {"key": "x", "load": ["a"]},
            ]},
            {"a": {}},
            issues,
        )
        self.assertTrue([i for i in issues if "重复" in i], issues)

    def test_data_producers_unknown_artifact(self):
        issues = []
        cc.check_data_producers(
            {"data_producers": {"nope": "recon"}},
            {"recon": {"meta": {}, "requires": []}},
            issues,
        )
        self.assertTrue([i for i in issues if "键非法" in i], issues)

    def test_data_producers_unknown_skill(self):
        issues = []
        cc.check_data_producers(
            {"data_producers": {"asset_baseline": "ghost"}},
            {"recon": {"meta": {}, "requires": []}},
            issues,
        )
        self.assertTrue([i for i in issues if "技能不存在" in i], issues)

    def test_closure_empty_reported(self):
        issues = []
        cc.check_closure_seeds(
            {"closure_seeds": [
                {"key": "x", "signal": "S", "load": ["pentest-flow"]},
            ]},
            {"pentest-flow": {"meta": {"entry": True}, "requires": []}},
            issues,
        )
        self.assertTrue([i for i in issues if "闭包为空" in i], issues)


class DocChecksTest(unittest.TestCase):
    def test_source_ids_report_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sources = root / "skills" / "x" / "references" / "sources"
            sources.mkdir(parents=True)
            (sources / "INDEX.md").write_text(
                "| S01 | 来源 |\n|---|---|\n", encoding="utf-8")
            (root / "skills" / "x" / "SKILL.md").write_text(
                "# x\n见 [S01] 与 [S02]\n", encoding="utf-8")
            issues = cc.check_source_ids(root)
        self.assertEqual(issues, ["SKILL.md:S02"])

    def test_links_report_broken_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "skills" / "x"
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text(
                "见 `references/missing.md`\n", encoding="utf-8")
            broken = cc.check_links(root)
        self.assertEqual(broken, [("skills/x/SKILL.md", "references/missing.md")])


class GraphCycleTest(unittest.TestCase):
    def test_requires_cycle_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_skill(root, "pentest-flow", entry=True, requires="[]")
            make_skill(root, "a", requires="[pentest-flow, b]")
            make_skill(root, "b", requires="[pentest-flow, a]")
            with mock.patch.object(cc, "SKILLS", root / "skills"):
                metas, issues = cc.collect()
                cc.check_graph(metas, issues)
        self.assertTrue([i for i in issues if "环" in i], issues)


class CategorySkillsTest(unittest.TestCase):
    def test_unknown_category_fails(self):
        issues = []
        cc.check_category_skills(
            {"category_skills": {"nope": "a"}}, {"a": {}}, issues
        )
        self.assertTrue([i for i in issues if "类别未定义" in i], issues)

    def test_unknown_skill_fails(self):
        issues = []
        cc.check_category_skills(
            {"category_skills": {"auth_bypass": "nope"}}, {"a": {}}, issues
        )
        self.assertTrue([i for i in issues if "技能不存在" in i], issues)

    def test_valid_mapping_passes(self):
        issues = []
        cc.check_category_skills(
            {"category_skills": {"auth_bypass": "web-pentest", "other": None}},
            {"web-pentest": {}},
            issues,
        )
        self.assertEqual(issues, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
