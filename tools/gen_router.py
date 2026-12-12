#!/usr/bin/env python3
"""路由生成器：从技能 frontmatter + meta/routing.yaml 生成路由表与前置声明。

用法：
  python tools/gen_router.py            # 写入 routing.generated.md + 各技能 preamble
  python tools/gen_router.py --check    # 只校验，不一致退出 1
  python tools/gen_router.py --dry-run  # 列出将变更的文件
"""
import argparse
import json
import re
import sys
import pathlib

try:
    import yaml
except ImportError:
    sys.exit("需要 PyYAML：pip install pyyaml（仅开发/CI 依赖）")

from _artifact_ids import ARTIFACT_IDS  # noqa: E402
from skill_meta import read_frontmatter as _read_frontmatter  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"
ROUTING_YAML = ROOT / "meta" / "routing.yaml"
COMMANDS_YAML = ROOT / "meta" / "commands.yaml"

BEGIN = "<!-- BEGIN GENERATED PREAMBLE -->"
END = "<!-- END GENERATED PREAMBLE -->"
BEGIN_GATES = "<!-- BEGIN GENERATED GATES -->"
END_GATES = "<!-- END GENERATED GATES -->"
BEGIN_COMMANDS = "<!-- BEGIN GENERATED COMMANDS -->"
END_COMMANDS = "<!-- END GENERATED COMMANDS -->"


def read_frontmatter(path):
    try:
        return _read_frontmatter(path)
    except ValueError as exc:
        raise SystemExit("%s: %s" % (path, exc))


def load_skills():
    skills = {}
    for d in sorted(p for p in SKILLS.iterdir() if p.is_dir()):
        md = d / "SKILL.md"
        if md.exists():
            skills[d.name] = read_frontmatter(md)
    return skills


def phase_key(name, meta, phase_order):
    phases = [x.strip() for x in str(meta.get("metadata", {}).get("phase", "")).split(",") if x.strip()]
    order = len(phase_order)
    for p in phases:
        if p in phase_order:
            order = min(order, phase_order.index(p))
    return (order, name)


def skill_costs():
    """SKILL.md 的行数与粗估 tokens（中文 1 字≈1，其余 4 字符≈1）。"""
    costs = {}
    for d in sorted(p for p in SKILLS.iterdir() if p.is_dir()):
        md = d / "SKILL.md"
        if not md.exists():
            continue
        text = md.read_text(encoding="utf-8")
        cjk = len(re.findall(r"[一-鿿]", text))
        tokens = cjk + (len(text) - cjk) // 4
        costs[d.name] = (len(text.splitlines()), max(1, tokens))
    return costs


def validate_data_fields(skills):
    """校验 consumes/produces 是列表且在词表内；断链由 check_contracts 负责。"""
    for name, fm in skills.items():
        meta = fm.get("metadata", {})
        for field in ("consumes", "produces"):
            values = meta.get(field) or []
            if not isinstance(values, list):
                raise SystemExit("%s: %s 必须是列表" % (name, field))
            for value in values:
                if value not in ARTIFACT_IDS:
                    raise SystemExit("%s: %s 非法值 %s" % (name, field, value))


def closure(seed_load, skills, entry=None):
    """closure_seeds 的 load 是权威集合；
    只补每个技能的 requires 默认前置（如 pentest-tools），
    不沿 consumes/produces 反向推导，避免多生产者导致闭包膨胀。"""
    result = []
    seen = set()

    def visit(name):
        if name in seen:
            return
        if name not in skills:
            raise SystemExit("closure 技能不存在: %s" % name)
        seen.add(name)
        for req in skills[name].get("metadata", {}).get("requires") or []:
            visit(req)
        result.append(name)

    for name in seed_load:
        visit(name)
    if entry:
        result = [name for name in result if name != entry]
    return result


def gen_closure_md(skills, routing, costs, entry=None):
    """生成 routing.generated.md 的「依赖闭包」小节。"""
    seeds = routing.get("closure_seeds") or []
    if not seeds:
        return []
    lines = [
        "",
        "## 依赖闭包（信号 → 加载包）",
        "",
        "| 信号 | 加载包（依赖序） | 数据前置 | 可并行 | ~tok |",
        "|---|---|---|---|---|",
    ]
    for item in seeds:
        if not item.get("key") or not item.get("signal") or not item.get("load"):
            raise SystemExit("closure_seeds 条目缺 key/signal/load")
        names = closure(item["load"], skills, entry)
        tokens = sum(costs.get(name, (0, 0))[1] for name in names)
        consumes = sorted({
            data
            for name in names
            for data in skills[name].get("metadata", {}).get("consumes") or []
        })
        load_text = " → ".join("`%s`" % name for name in names)
        lines.append("| %s | %s | %s | %s | %.1fk |" % (
            item["signal"],
            load_text,
            "、".join(consumes) if consumes else "—",
            item.get("parallel", "—"),
            tokens / 1000.0,
        ))
    return lines


def gen_router_json(skills, routing, costs, entry):
    """生成 routing.generated.json：运行时脚本零依赖读取。"""
    closures = {}
    for item in routing.get("closure_seeds") or []:
        if not item.get("key"):
            raise SystemExit("closure_seeds 条目缺 key")
        closures[item["key"]] = closure(item["load"], skills, entry)
    data = {
        "schema_version": 1,
        "entry": entry,
        "skills": {},
        "closures": closures,
        "signals": {
            item["key"]: item.get("signal", item["key"])
            for item in routing.get("closure_seeds") or []
            if item.get("key")
        },
        "data_producers": routing.get("data_producers") or {},
        "category_skills": routing.get("category_skills") or {},
    }
    for name in sorted(skills):
        meta = skills[name].get("metadata", {})
        cost = costs.get(name, (0, 0))
        data["skills"][name] = {
            "requires": meta.get("requires") or [],
            "consumes": meta.get("consumes") or [],
            "produces": meta.get("produces") or [],
            "phase": meta.get("phase", ""),
            "cost": {"lines": cost[0], "tokens": cost[1]},
        }
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def validate_category_skills(routing, skills):
    """类别映射的技能必须存在，避免生成幽灵技能。"""
    for category, skill in (routing.get("category_skills") or {}).items():
        if skill is not None and skill not in skills:
            raise SystemExit("category_skills[%s] 技能不存在: %s" % (category, skill))


def gen_routing_md(skills, routing, costs=None):
    validate_data_fields(skills)
    validate_category_skills(routing, skills)
    mandatory = routing["mandatory"]
    phase_order = routing["phase_order"]
    entry = routing["entry"]
    costs = costs if costs is not None else skill_costs()

    lines = [
        "<!-- DO NOT EDIT: generated by tools/gen_router.py -->",
        "# 技能路由（生成物）",
        "",
        "> 本文件由 `tools/gen_router.py` 生成。修改技能 frontmatter 后运行：",
        "> `python tools/gen_router.py && python tools/gen_router.py --check`",
        "",
        "## 强制门禁（缺行不得进入对应阶段）",
        "",
        "| 观察到的信号 | 加载 | 依据 |",
        "|---|---|---|",
    ]
    for name in mandatory:
        if name not in skills:
            raise SystemExit("mandatory 技能不存在: %s" % name)
        meta = skills[name].get("metadata", {})
        trig = meta.get("triggers") or []
        if not trig:
            raise SystemExit("mandatory 技能缺 triggers: %s" % name)
        signal = trig[0]
        basis = trig[1] if len(trig) > 1 else "—"
        lines.append("| %s | `%s` | %s |" % (signal, name, basis))

    lines += [
        "",
        "## 建议加载（信号出现才加载）",
        "",
        "**加载前先判断缺口**：已加载技能正文能否支撑当前动作？能则不加载知识型技能。已加载的直接复用，不重复记行。",
        "",
        "| 观察到的信号 / 当前动作 | 加载 |",
        "|---|---|",
    ]
    rest = [n for n in skills if n != entry and n not in mandatory]
    rest.sort(key=lambda n: phase_key(n, skills[n], phase_order))
    for name in rest:
        trig = skills[name].get("metadata", {}).get("triggers") or []
        signal = "；".join(trig)
        lines.append("| %s | `%s` |" % (signal, name))

    lines += gen_closure_md(skills, routing, costs, entry)
    lines += [
        "",
        "## 技能清单（%d）" % len(skills),
        "",
        "| 技能 | 版本 | 前置 | 引用白名单 | 阶段 | SKILL.md（行 / ~tok） |",
        "|---|---|---|---|---|---|",
    ]
    ordered = [entry] + [n for n in mandatory if n != entry] + rest
    for name in ordered:
        meta = skills[name].get("metadata", {})
        req = ", ".join(meta.get("requires") or []) or "—"
        refs = ", ".join(meta.get("references_skills") or []) or "—"
        cost = costs.get(name, (0, 0))
        lines.append("| %s | %s | %s | %s | %s | %d / ~%d |"
                     % (name, meta.get("version", "?"), req, refs,
                        meta.get("phase", "?"), cost[0], cost[1]))
    lines.append("")
    return "\n".join(lines)


def gen_preamble(name):
    if name == "pentest-flow":
        return None
    return (
        BEGIN + "\n"
        "> **前置**：本技能不构成授权依据。首次加载先读\n"
        "> `../pentest-flow/references/constitution.md` §1–§8；产物写入 `Work/OC-<target>/`。\n"
        "> 路由与门禁见 `../pentest-flow/SKILL.md`。\n"
        + END
    )


def gen_gates(routing, skills):
    """把 routing.yaml 的 mandatory 列表渲染进 entry SKILL.md。

    手写门禁曾与 routing.mandatory 漂移（8 vs 9，缺 intranet）；
    生成块让「信号 → 强制技能」只有一份源。
    """
    lines = [BEGIN_GATES]
    entry = routing.get("entry")
    for index, name in enumerate(routing.get("mandatory") or [], 1):
        if name not in skills:
            raise SystemExit("mandatory 技能不存在: %s" % name)
        if name == entry:
            continue
        triggers = skills[name].get("metadata", {}).get("triggers") or []
        if not triggers:
            raise SystemExit("mandatory 技能缺 triggers: %s" % name)
        lines.append(
            "%d. %s → 必须先加载 `%s`。" % (index, triggers[0], name)
        )
    lines.append(END_GATES)
    return "\n".join(lines)


def apply_gates(text, block):
    """替换 entry SKILL.md 的生成门禁块；缺 marker 视为布局漂移。"""
    if not block:
        return text
    pattern = re.escape(BEGIN_GATES) + r".*?" + re.escape(END_GATES)
    if BEGIN_GATES not in text or END_GATES not in text:
        raise SystemExit("entry SKILL.md 缺少生成门禁 marker: %s/%s"
                         % (BEGIN_GATES, END_GATES))
    new_text = re.sub(pattern, block, text, flags=re.S)
    if new_text == text and block not in text:
        # BEGIN/END marker 顺序错乱或残缺时，re.sub 不会命中；不能静默放行。
        raise SystemExit("entry SKILL.md 的生成门禁块无法替换（marker 不完整）")
    return new_text


def load_commands(path=None):
    """读取单一命令源并做结构校验；坏条目在生成期就失败。"""
    path = pathlib.Path(path or COMMANDS_YAML)
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = data.get("commands") or []
    if not entries:
        raise SystemExit("commands.yaml 没有 commands")
    seen = set()
    for item in entries:
        for field in ("id", "action", "verb", "command", "summary"):
            if not item.get(field):
                raise SystemExit("commands.yaml 条目缺 %s: %r" % (field, item))
        if item["id"] in seen:
            raise SystemExit("commands.yaml id 重复: " + item["id"])
        seen.add(item["id"])
        if not str(item["command"]).startswith("kt "):
            raise SystemExit(
                "commands.yaml 默认命令必须以 kt 开头: " + item["id"])
    return data


def gen_commands_block(data):
    """把 commands.yaml 渲染成 SKILL.md 的「统一入口」命令块。"""
    if not data:
        return None
    lines = [
        BEGIN_COMMANDS,
        "> 本表由 `meta/commands.yaml` 生成（`tools/gen_router.py`），不要手改。",
        "",
        "| 动作 | 默认命令 | 说明 |",
        "|---|---|---|",
    ]
    for item in data.get("commands") or []:
        lines.append("| %s | `%s` | %s |" % (
            item["action"],
            str(item["command"]).replace("|", "\\|"),
            str(item["summary"]).replace("|", "\\|")))
    lines.append(END_COMMANDS)
    return "\n".join(lines)


def apply_commands(text, block):
    """替换 entry SKILL.md 的生成命令块；缺 marker 视为布局漂移。"""
    if not block:
        return text
    if BEGIN_COMMANDS not in text or END_COMMANDS not in text:
        raise SystemExit(
            "entry SKILL.md 缺少生成命令 marker: %s/%s"
            % (BEGIN_COMMANDS, END_COMMANDS))
    pattern = re.escape(BEGIN_COMMANDS) + r".*?" + re.escape(END_COMMANDS)
    new_text = re.sub(pattern, lambda _match: block, text, flags=re.S)
    if new_text == text and block not in text:
        raise SystemExit(
            "entry SKILL.md 的生成命令块无法替换（marker 不完整）")
    return new_text


def apply_preamble(text, block):
    if not block:
        return text
    if BEGIN in text:
        return re.sub(re.escape(BEGIN) + r".*?" + re.escape(END), block, text, flags=re.S)
    # 插入到第一个一级标题之后
    m = re.search(r"(?m)^# .*$", text)
    if m:
        return text[:m.end()] + "\n\n" + block + text[m.end():]
    return text.rstrip() + "\n\n" + block + "\n"


def main():
    # Windows 控制台默认 GBK，统一按 UTF-8 输出，避免中文乱码
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    routing = yaml.safe_load(ROUTING_YAML.read_text(encoding="utf-8"))
    skills = load_skills()
    costs = skill_costs()
    commands_data = load_commands()
    commands_block = gen_commands_block(commands_data)
    routing_md = gen_routing_md(skills, routing, costs)
    routing_json = gen_router_json(skills, routing, costs, routing["entry"])

    out_path = ROOT / routing["output"]["file"]
    json_path = ROOT / routing["output"]["json_file"]
    changes = []

    current = out_path.read_text(encoding="utf-8") if out_path.exists() else ""
    if current != routing_md:
        changes.append(out_path)
    current_json = json_path.read_text(encoding="utf-8") if json_path.exists() else ""
    if current_json != routing_json:
        changes.append(json_path)

    preambles = {}
    entry = routing["entry"]
    gates = gen_gates(routing, skills)
    for name in skills:
        md = SKILLS / name / "SKILL.md"
        text = md.read_text(encoding="utf-8")
        if name == entry:
            new = apply_gates(text, gates)
            new = apply_commands(new, commands_block)
        else:
            new = apply_preamble(text, gen_preamble(name))
        if new != text:
            preambles[md] = new
            changes.append(md)

    if args.check:
        if changes:
            print("FAIL: %d file(s) out of date" % len(changes))
            for p in changes:
                print("-", p.relative_to(ROOT))
            return 1
        print("PASS: routing.generated.md / routing.generated.json 与 preambles 均为最新")
        return 0

    if args.dry_run:
        print("将变更 %d 个文件：" % len(changes))
        for p in changes:
            print("-", p.relative_to(ROOT))
        return 0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(routing_md, encoding="utf-8", newline="\n")
    json_path.write_text(routing_json, encoding="utf-8", newline="\n")
    for md, text in preambles.items():
        md.write_text(text, encoding="utf-8", newline="\n")
    print("已生成: %s" % out_path.relative_to(ROOT))
    print("已生成: %s" % json_path.relative_to(ROOT))
    print("已更新 preamble: %d 个技能" % len(preambles))
    return 0


if __name__ == "__main__":
    sys.exit(main())
