#!/usr/bin/env python3
"""契约校验：frontmatter 必填字段、依赖图、跨技能引用方向。

用法：
  python tools/check_contracts.py            # 默认：frontmatter + 依赖图 FAIL，跨技能引用 WARN
  python tools/check_contracts.py --strict-refs  # 全下沉后 CI 使用：跨技能引用也 FAIL
"""
import argparse
import re
import sys
import pathlib
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("需要 PyYAML：pip install pyyaml（仅开发/CI 依赖）")

from _artifact_ids import ARTIFACT_IDS  # noqa: E402
from skill_meta import parse_frontmatter_text  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
PHASE_ENUM = {"flow", "recon", "vuln-discovery", "exploitation",
              "post-exploitation", "reporting", "cross-cutting"}
LAYER_ENUM = {"constitution", "flow", "skill", "knowledge"}
RISK_ENUM = {"none", "low", "medium", "high"}


def parse_frontmatter(path):
    """返回 (frontmatter dict | None, 错误信息 | None)。"""
    text = path.read_text(encoding="utf-8")
    return parse_frontmatter_text(text)


# --- 文档断链 / SKILL.md 位置参数 / 来源 ID 校验 -------------------------
# 原先由 check_links.py、check_skill_args.py、check_skill_budget.py 分别执行；
# 合并后仍保留全量 skills/**/*.md 扫描范围与逐项错误定位。

PRODUCT_NAMES = {
    "plan.md", "findings.md", "notes.md", "approvals.md", "cleanup.md",
    "challenges.md", "report.md", "env-map.md",
}
EXTERNAL_DOCS = {
    "CLAUDE.md", "AGENTS.md", ".github/copilot-instructions.md",
    "docs/README.md", "README.md", "SKILL.md",
}
ARG_PATTERNS = [
    re.compile(r"\$[1-9](?![0-9])"),
    re.compile(r"\$@"),
    re.compile(r"\$ARGUMENTS(?![A-Za-z0-9_])"),
    re.compile(r"\$\{[1-9](?:\}|:)"),
    re.compile(r"\$\{@\}"),
    re.compile(r"\$\{ARGUMENTS\}"),
]


def check_links(root):
    """扫描 skills/**/*.md 的相对 .md 引用，返回断链 (文件, 引用)。"""
    skills = Path(root) / "skills"
    if not skills.is_dir():
        return []
    skill_names = {p.name for p in skills.iterdir() if p.is_dir()}
    bad = []
    for md in sorted(skills.rglob("*.md")):
        try:
            text = md.read_text(encoding="utf-8")
        except OSError:
            continue
        refs = []
        for match in re.finditer(r"`([^`\n]+?\.md)`", text):
            refs.append(match.group(1).strip())
        for match in re.finditer(r"\]\(([^)\s]+?\.md)(?:#[^)]*)?\)", text):
            refs.append(match.group(1).strip())
        for rel in refs:
            if not rel or rel.startswith(("http", "/", "~")):
                continue
            if " " in rel or "*" in rel or "<" in rel or ">" in rel:
                continue
            if rel in EXTERNAL_DOCS or rel.split("/")[-1] in PRODUCT_NAMES:
                continue
            parts = rel.split("/")
            checkable = (
                rel.startswith(("../", "./"))
                or parts[0] in skill_names
                or parts[0] == "references"
            )
            if not checkable:
                continue
            target = (md.parent / rel).resolve()
            if not target.exists():
                bad.append((str(md.relative_to(root)), rel))
    return bad


def check_skill_args(root):
    """检查 skills/*/SKILL.md 中的 shell 位置参数占位符。"""
    skills = Path(root) / "skills"
    if not skills.is_dir():
        return [("skills", 0, "", "skills 目录不存在，检查未执行")]
    issues = []
    for path in sorted(skills.glob("*/SKILL.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            issues.append((str(path.relative_to(root)), 0, "", str(exc)))
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            for pattern in ARG_PATTERNS:
                match = pattern.search(line)
                if match:
                    issues.append((
                        str(path.relative_to(root)), lineno,
                        match.group(0), line.strip(),
                    ))
                    break
    return issues


def check_source_ids(root):
    """校验每个含 references/sources/*.md 的技能内 [Sxx] 引用。"""
    issues = []
    skills = Path(root) / "skills"
    if not skills.is_dir():
        return issues
    for skill_dir in sorted(p for p in skills.iterdir() if p.is_dir()):
        src_dir = skill_dir / "references" / "sources"
        if not src_dir.is_dir():
            continue
        known = set()
        for path in src_dir.glob("*.md"):
            known |= set(re.findall(
                r"\| (S\d{2}) \|", path.read_text(encoding="utf-8")))
        targets = [skill_dir / "SKILL.md"]
        refs_dir = skill_dir / "references"
        if refs_dir.is_dir():
            targets.extend(refs_dir.rglob("*.md"))
        for path in targets:
            if not path.is_file() or src_dir in path.parents:
                continue
            refs = set(re.findall(
                r"\[(S\d{2})\]", path.read_text(encoding="utf-8")))
            for ref in sorted(refs - known):
                issues.append("%s:%s" % (path.relative_to(skill_dir), ref))
    return issues


def check_reference_indexes(root):
    """校验大 reference 的 TOC 与各技能 references/INDEX.md 是否最新。"""
    import gen_reference_index
    import reference_index

    root = Path(root)
    issues = ["TOC: " + item for item in reference_index.check(root)]
    skills_dir = root / "skills"
    if not skills_dir.is_dir():
        return issues
    expected = gen_reference_index.build_expected(skills_dir)
    for path, text in expected.items():
        try:
            current = path.read_text(encoding="utf-8")
        except OSError:
            current = None
        if current != text:
            issues.append("INDEX: %s 不是最新" % path.relative_to(root))
    return issues


def collect():
    metas = {}
    issues = []
    for d in sorted(p for p in SKILLS.iterdir() if p.is_dir()):
        md = d / "SKILL.md"
        if not md.exists():
            issues.append("%s: 缺 SKILL.md" % d.name)
            continue
        fm, err = parse_frontmatter(md)
        if err:
            issues.append("%s: %s" % (d.name, err))
            continue
        name = fm.get("name")
        meta = fm.get("metadata") or {}
        if name != d.name:
            issues.append("%s: name=%r 与目录名不一致" % (d.name, name))
        if not re.fullmatch(r"\d+\.\d+\.\d+", str(meta.get("version", ""))):
            issues.append("%s: version 非法（应为 X.Y.Z）" % d.name)
        if not isinstance(meta.get("entry"), bool):
            issues.append("%s: entry 必须是布尔" % d.name)
        requires = meta.get("requires")
        if not isinstance(requires, list):
            issues.append("%s: requires 必须是列表" % d.name)
            requires = []
        references_skills = meta.get("references_skills") or []
        if not isinstance(references_skills, list):
            issues.append("%s: references_skills 必须是列表" % d.name)
            references_skills = []
        triggers = meta.get("triggers")
        if not isinstance(triggers, list):
            issues.append("%s: triggers 必须是列表" % d.name)
            triggers = []
        # 可选枚举校验
        phase = str(meta.get("phase", ""))
        for p in [x.strip() for x in phase.split(",") if x.strip()]:
            if p not in PHASE_ENUM:
                issues.append("%s: phase 非法值 %s" % (d.name, p))
        if "layer" in meta and meta["layer"] not in LAYER_ENUM:
            issues.append("%s: layer 非法值 %s" % (d.name, meta["layer"]))
        if "risk" in meta and meta["risk"] not in RISK_ENUM:
            issues.append("%s: risk 非法值 %s" % (d.name, meta["risk"]))
        metas[d.name] = {
            "meta": meta,
            "requires": requires,
            "references_skills": references_skills,
            "triggers": triggers,
            "text": md.read_text(encoding="utf-8"),
        }
    return metas, issues


def check_graph(metas, issues):
    entries = [n for n, v in metas.items() if v["meta"].get("entry") is True]
    if len(entries) != 1:
        issues.append("entry 必须唯一，当前: %s" % entries)
    entry = entries[0] if len(entries) == 1 else None

    for n, v in metas.items():
        if n == entry:
            continue
        if "pentest-flow" not in v["requires"]:
            issues.append("%s: requires 未包含 pentest-flow" % n)
        if not v["triggers"]:
            issues.append("%s: triggers 不能为空（非 entry）" % n)

    for n, v in metas.items():
        for r in v["requires"]:
            if r not in metas:
                issues.append("%s: requires 指向不存在的技能 %s" % (n, r))
        for r in v.get("references_skills") or []:
            if r not in metas:
                issues.append(
                    "%s: references_skills 指向不存在的技能 %s" % (n, r)
                )

    # 环检测（DFS 三色）
    color = {}

    def dfs(u):
        color[u] = 1
        for w in metas[u]["requires"]:
            if w not in metas:
                continue
            if color.get(w) == 1:
                return True
            if color.get(w) is None and dfs(w):
                return True
        color[u] = 2
        return False

    if any(color.get(u) is None and dfs(u) for u in metas):
        issues.append("requires 存在环")
    return entry


def check_data_graph(metas, lenient=False):
    """校验 consumes/produces 的词表与断链。

    断链默认 FAIL；lenient=True 时降级为 WARN（仅用于分批落地，CI 不启用）。
    """
    issues, warnings = [], []
    produced = set()
    for name, v in metas.items():
        meta = v["meta"]
        for field in ("consumes", "produces"):
            values = meta.get(field) or []
            if not isinstance(values, list):
                issues.append("%s: %s 必须是列表" % (name, field))
                continue
            for value in values:
                if not isinstance(value, str) or value not in ARTIFACT_IDS:
                    issues.append("%s: %s 非法值 %r" % (name, field, value))
        for value in meta.get("produces") or []:
            if isinstance(value, str) and value in ARTIFACT_IDS:
                produced.add(value)

    for name, v in metas.items():
        for value in v["meta"].get("consumes") or []:
            if not isinstance(value, str) or value not in ARTIFACT_IDS:
                continue
            if value not in produced:
                message = "consumes 断链: %s -> %s" % (name, value)
                (warnings if lenient else issues).append(message)
    return issues, warnings


def _requires_closure(names, metas, entry):
    """沿 requires 求闭包（依赖序，排除 entry）。

    存在性与环由 check_graph 负责；这里只用于闭包非空校验。
    """
    result, seen = [], set()

    def visit(name):
        if name in seen or name not in metas:
            return
        seen.add(name)
        for req in metas[name].get("requires") or []:
            visit(req)
        result.append(name)

    for name in names:
        visit(name)
    return [name for name in result if name != entry]


def check_data_producers(routing, metas, issues):
    """校验 data_producers：键在词表内、值指向存在的技能。"""
    for key, value in (routing.get("data_producers") or {}).items():
        if key not in ARTIFACT_IDS:
            issues.append("data_producers 键非法: %s" % key)
        if value not in metas:
            issues.append("data_producers[%s] 技能不存在: %s" % (key, value))


def check_closure_seeds(routing, metas, issues):
    """校验 closure_seeds：key 唯一、技能存在、闭包非空。"""
    entry = next(
        (n for n, v in metas.items()
         if (v.get("meta") or {}).get("entry") is True), None
    )
    seen = set()
    for item in routing.get("closure_seeds") or []:
        key = item.get("key")
        if not key:
            issues.append("closure_seeds 条目缺 key")
            continue
        if key in seen:
            issues.append("closure_seeds key 重复: %s" % key)
        seen.add(key)
        load = item.get("load") or []
        if not load:
            issues.append("closure_seeds[%s] load 为空" % key)
        for name in load:
            if name not in metas:
                issues.append("closure_seeds[%s] 技能不存在: %s" % (key, name))
        names = _requires_closure(load, metas, entry)
        if not names:
            issues.append("closure_seeds[%s] 闭包为空" % key)


def load_ledger_categories():
    """从契约源读取账本类别枚举。"""
    path = ROOT / "meta" / "artifact-contract.yaml"
    if not path.exists():
        return set()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return set(data.get("ledger_categories") or [])


def check_category_skills(routing, metas, issues):
    """校验 category_skills：类别在枚举内、技能存在。"""
    categories = load_ledger_categories()
    for category, skill in (routing.get("category_skills") or {}).items():
        if categories and category not in categories:
            issues.append("category_skills 类别未定义: %s" % category)
        if skill is not None and skill not in metas:
            issues.append("category_skills[%s] 技能不存在: %s" % (category, skill))


def scan_cross_refs(metas, entry):
    """非 entry 技能直接引用其他能力包 references/ 的数量与样例。

    白名单：_shared、本技能目录、entry（pentest-flow）。
    扫描范围：SKILL.md + 本技能 references/*.md（references 内的跨技能引用同样检查）。
    """
    hits = []
    for n, v in metas.items():
        if n == entry:
            continue
        texts = [v["text"]]
        refs_dir = SKILLS / n / "references"
        if refs_dir.is_dir():
            for f in refs_dir.rglob("*.md"):
                texts.append(f.read_text(encoding="utf-8"))
        for text in texts:
            for m in re.finditer(r"`([^`\n]+?\.md)`|\]\(([^)]+?\.md)\)", text):
                rel = m.group(1) or m.group(2)
                if not rel or rel.startswith(("http", "/", "~")):
                    continue
                if " " in rel or "*" in rel or "<" in rel:
                    continue
                if "_shared" in rel:
                    continue
                m2 = re.search(r"(?:\.\./)+(pentest-flow|[a-z0-9][a-z0-9-]*)/", rel)
                if not m2:
                    continue
                target = m2.group(1)
                allowed = set(v["requires"]) | set(v.get("references_skills") or [])
                if target in metas and target not in (n, entry) and target not in allowed:
                    hits.append((n, rel))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict-refs", action="store_true",
                    help="跨技能引用也计入 FAIL（全下沉后 CI 已启用）")
    ap.add_argument("--lenient-graph", action="store_true",
                    help="consumes 断链只 WARN（分批落地用，CI 不启用）")
    ap.add_argument("--skip-links", action="store_true",
                    help="跳过 skills/**/*.md 断链检查")
    ap.add_argument("--skip-skill-args", action="store_true",
                    help="跳过 SKILL.md 位置参数占位符检查")
    ap.add_argument("--skip-source-ids", action="store_true",
                    help="跳过 references/sources 的 [Sxx] 来源校验")
    ap.add_argument("--skip-reference-index", action="store_true",
                    help="跳过 TOC 与 references/INDEX.md 校验")
    args = ap.parse_args()

    metas, issues = collect()
    entry = check_graph(metas, issues)
    data_issues, data_warnings = check_data_graph(metas, args.lenient_graph)
    issues.extend(data_issues)
    for warning in data_warnings:
        print("WARN:", warning)
    routing_path = ROOT / "meta" / "routing.yaml"
    if routing_path.exists():
        routing = yaml.safe_load(routing_path.read_text(encoding="utf-8")) or {}
        check_closure_seeds(routing, metas, issues)
        check_category_skills(routing, metas, issues)
        check_data_producers(routing, metas, issues)
    refs = scan_cross_refs(metas, entry)

    if refs:
        if args.strict_refs:
            for n, rel in refs:
                issues.append("%s: 跨技能引用 %s" % (n, rel))
        else:
            print("WARN: %d 处跨技能直接引用（全下沉后应为 0；CI 使用 --strict-refs）" % len(refs))
            for n, rel in refs[:8]:
                print("  - %s -> %s" % (n, rel))

    if not args.skip_links:
        for file, rel in check_links(ROOT):
            issues.append("断链: %s -> %s" % (file, rel))
    if not args.skip_skill_args:
        for file, line, match, text in check_skill_args(ROOT):
            issues.append("SKILL 位置参数: %s:%s %s（%s）"
                          % (file, line, match, text[:80]))
    if not args.skip_source_ids:
        for item in check_source_ids(ROOT):
            issues.append("来源 ID 断链: " + item)
    if not args.skip_reference_index:
        for item in check_reference_indexes(ROOT):
            issues.append(item)

    if issues:
        print("FAIL: %d issue(s)" % len(issues))
        for i in issues:
            print("-", i)
        return 1
    print("PASS: %d skills, entry=%s, requires 无环" % (len(metas), entry))
    return 0


if __name__ == "__main__":
    sys.exit(main())
