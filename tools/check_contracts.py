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

try:
    import yaml
except ImportError:
    sys.exit("需要 PyYAML：pip install pyyaml（仅开发/CI 依赖）")

from _artifact_ids import ARTIFACT_IDS  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
PHASE_ENUM = {"flow", "recon", "vuln-discovery", "exploitation",
              "post-exploitation", "reporting", "cross-cutting"}
LAYER_ENUM = {"constitution", "flow", "skill", "knowledge"}
RISK_ENUM = {"none", "low", "medium", "high"}


def parse_frontmatter(path):
    """返回 (frontmatter dict | None, 错误信息 | None)。"""
    text = path.read_text(encoding="utf-8")
    m = re.match(r"(?s)^---\n(.*?)\n---\n", text)
    if not m:
        return None, "无 frontmatter"
    try:
        return yaml.safe_load(m.group(1)) or {}, None
    except yaml.YAMLError as e:
        return None, "frontmatter 解析失败: %s" % str(e)[:120]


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

    存在性与环由 check_graph 负责；这里只用于闭包非空与 minimal_set 校验。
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
    """校验 closure_seeds（key 唯一、技能存在、闭包非空）
    与 minimal_set（加载集合必须落在对应信号的闭包内）。"""
    entry = next(
        (n for n, v in metas.items()
         if (v.get("meta") or {}).get("entry") is True), None
    )
    seen = set()
    seeds_by_signal = {}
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
        if item.get("signal"):
            allowed = set(names)
            if entry:
                allowed.add(entry)
            seeds_by_signal[item["signal"]] = allowed

    for item in routing.get("minimal_set") or []:
        allowed = seeds_by_signal.get(item.get("signal"))
        if allowed is None:
            continue
        extra = set(item.get("load") or []) - allowed
        if extra:
            issues.append(
                "minimal_set[%s] 不在闭包内: %s"
                % (item.get("signal"), ", ".join(sorted(extra)))
            )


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

    if issues:
        print("FAIL: %d issue(s)" % len(issues))
        for i in issues:
            print("-", i)
        return 1
    print("PASS: %d skills, entry=%s, requires 无环" % (len(metas), entry))
    return 0


if __name__ == "__main__":
    sys.exit(main())
