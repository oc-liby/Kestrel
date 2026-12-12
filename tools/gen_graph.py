#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""执行图生成器：从 meta/execution-graph.yaml 生成 MD/JSON 并校验。

用法：
  python tools/gen_graph.py            # 写入 generated MD/JSON
  python tools/gen_graph.py --check    # 只校验，不一致退出 1
  python tools/gen_graph.py --dry-run  # 列出将变更的文件

运行时脚本（ready_frontier.py）只读生成的 JSON，保持零依赖。
"""

import argparse
import json
import sys
import pathlib

try:
    import yaml
except ImportError:
    sys.exit("需要 PyYAML：pip install pyyaml（仅开发/CI 依赖）")

ROOT = pathlib.Path(__file__).resolve().parent.parent
GRAPH_YAML = ROOT / "meta" / "execution-graph.yaml"

EXPAND_ENUM = {"global", "per_port", "per_endpoint", "per_target"}
SERVICE_FILTER_ENUM = {"http"}
TABLE_IDS = {
    "asset_baseline",
    "attack_ledger",
    "deep_checklist",
    "hypothesis",
    "channel",
    "permission_ledger",
    "nodes",
    "edges",
}
TEST_ENUM = {
    "table_exists",
    "service_filled",
    "version_filled",
    "covers_open_ports",
    "any_http_port",
    "any_tls_port",
    "any_row",
    "any_confirmed",
    "any_confirmed_exec",
    "manual",
}
SOURCE_ENUM = {"plan", "env_map", "approvals"}
RATE_ENUM = {"max_rate_share", "scan_rate_share"}
RATE_WEIGHT_ENUM = {0.3, 0.5, 1.0}


def check_cycles(actions):
    """动作依赖图：A requires 事件 e，B emits e → A 依赖 B。"""
    producers = {}
    for action in actions:
        for event in action.get("emits") or []:
            producers.setdefault(event, []).append(action["id"])

    graph = {action["id"]: set() for action in actions}
    for action in actions:
        for event in action.get("requires") or []:
            for producer in producers.get(event, []):
                if producer != action["id"]:
                    graph[action["id"]].add(producer)

    color = {}
    errors = []

    def dfs(node):
        color[node] = 1
        for nxt in graph.get(node, ()):
            if color.get(nxt) == 1:
                return True
            if color.get(nxt) is None and dfs(nxt):
                return True
        color[node] = 2
        return False

    for node in graph:
        if color.get(node) is None and dfs(node):
            errors.append("动作依赖存在环")
            break
    return errors


def validate(data):
    """校验结构、引用与环；失败抛 SystemExit。"""
    errors = []
    if data.get("schema_version") != 1:
        errors.append("schema_version 必须为 1")

    conditions = data.get("conditions") or {}
    for name, cond in conditions.items():
        if not isinstance(cond, dict):
            errors.append("条件 %s 必须是映射" % name)
            continue
        if cond.get("test") not in TEST_ENUM:
            errors.append("条件 %s test 非法: %r" % (name, cond.get("test")))
        if cond.get("source") not in SOURCE_ENUM:
            errors.append("条件 %s source 非法: %r" % (name, cond.get("source")))
        if cond.get("table") and cond["table"] not in TABLE_IDS:
            errors.append("条件 %s table 非法: %r" % (name, cond.get("table")))

    actions = data.get("actions") or []
    if not actions:
        errors.append("actions 不能为空")

    ids = set()
    emits = {}
    for action in actions:
        aid = action.get("id")
        if not aid or not isinstance(aid, str):
            errors.append("动作缺 id")
            continue
        if aid in ids:
            errors.append("动作 id 重复: %s" % aid)
        ids.add(aid)
        if not action.get("label"):
            errors.append("%s 缺 label" % aid)
        if action.get("expand", "global") not in EXPAND_ENUM:
            errors.append("%s expand 非法: %s" % (aid, action.get("expand")))
        if (action.get("service_filter")
                and action["service_filter"] not in SERVICE_FILTER_ENUM):
            errors.append("%s service_filter 非法: %s"
                          % (aid, action["service_filter"]))
        if not action.get("parallel_group"):
            errors.append("%s 缺 parallel_group" % aid)
        if not isinstance(action.get("priority"), int):
            errors.append("%s priority 必须是整数" % aid)
        if action.get("rate") and action["rate"] not in RATE_ENUM:
            errors.append("%s rate 非法: %s" % (aid, action["rate"]))
        if "rate_weight" in action:
            weight = action["rate_weight"]
            if (not isinstance(weight, (int, float))
                    or isinstance(weight, bool)
                    or float(weight) not in RATE_WEIGHT_ENUM):
                errors.append(
                    "%s rate_weight 只允许 0.3 / 0.5 / 1.0: %r"
                    % (aid, weight))
            if not action.get("rate"):
                errors.append("%s 声明 rate_weight 但缺 rate" % aid)
        if action.get("approval") and action["approval"] != "constitution":
            errors.append("%s approval 只允许 constitution" % aid)
        gate = action.get("instance_gate")
        if gate:
            if gate not in conditions:
                errors.append("%s instance_gate 未定义: %s" % (aid, gate))
            if action.get("expand", "global") == "global":
                errors.append("%s instance_gate 只用于非 global 动作" % aid)
        done_when = action.get("done_when")
        if done_when and done_when not in conditions:
            errors.append("%s done_when 未定义: %s" % (aid, done_when))
        for event in action.get("emits") or []:
            emits.setdefault(event, []).append(aid)

    for action in actions:
        aid = action.get("id")
        for event in action.get("requires") or []:
            if event not in conditions and event not in emits:
                errors.append("%s requires 引用未定义: %s" % (aid, event))

    if not errors:
        errors.extend(check_cycles(actions))

    if errors:
        raise SystemExit("execution-graph.yaml 校验失败:\n- " + "\n- ".join(errors))


def gen_md(data):
    lines = [
        "<!-- DO NOT EDIT: generated by tools/gen_graph.py -->",
        "# 执行图（生成物）",
        "",
        "> 由 `tools/gen_graph.py` 从 `meta/execution-graph.yaml` 生成。修改源文件后运行：",
        "> `python tools/gen_graph.py && python tools/gen_graph.py --check`",
        "",
        "## 条件",
        "",
        "| 条件 | 来源 | 判定 |",
        "|---|---|---|",
    ]
    for name in sorted(data["conditions"]):
        cond = data["conditions"][name]
        lines.append("| `%s` | %s | %s |"
                     % (name, cond.get("source", ""), cond.get("test", "")))

    lines += [
        "",
        "## 动作图",
        "",
        "| 动作 | 前置 | 展开 | 可并行组 | 预算 | 权重 | 授权 | 完成条件 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for action in sorted(
        data["actions"], key=lambda item: (item.get("priority", 99), item["id"])
    ):
        requires = " + ".join("`%s`" % e for e in action.get("requires") or []) or "—"
        rate = {
            "max_rate_share": "max_rate 分片",
            "scan_rate_share": "scan_rate 分片",
        }.get(action.get("rate"), "—")
        weight = action.get("rate_weight", "—")
        approval = "宪法 §5" if action.get("approval") == "constitution" else "—"
        done_when = ("`%s`" % action["done_when"]) if action.get("done_when") else "—"
        expand = action.get("expand", "global")
        if action.get("service_filter"):
            expand += " / %s" % action["service_filter"]
        lines.append("| `%s` | %s | %s | %s | %s | %s | %s | %s |" % (
            action["id"],
            requires,
            expand,
            action.get("parallel_group", ""),
            rate,
            weight,
            approval,
            done_when,
        ))
    lines += [
        "",
        "> 「授权」列只表示该动作仍需走原授权流程，不代表自动放行；脚本不裁决授权。",
        "",
    ]
    return "\n".join(lines)


def gen_json(data):
    events = {}
    for action in data["actions"]:
        for event in action.get("emits") or []:
            events.setdefault(event, []).append(action["id"])
    payload = {
        "schema_version": data["schema_version"],
        "conditions": data["conditions"],
        "actions": [
            {
                "id": action["id"],
                "label": action.get("label", ""),
                "requires": action.get("requires") or [],
                "emits": action.get("emits") or [],
                "done_when": action.get("done_when"),
                "expand": action.get("expand", "global"),
                "service_filter": action.get("service_filter"),
                "instance_gate": action.get("instance_gate"),
                "parallel_group": action.get("parallel_group"),
                "priority": action.get("priority", 99),
                "rate": action.get("rate"),
                "rate_weight": action.get("rate_weight", 1.0),
                "approval": action.get("approval"),
            }
            for action in data["actions"]
        ],
        "events": events,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    data = yaml.safe_load(GRAPH_YAML.read_text(encoding="utf-8")) or {}
    validate(data)
    graph_md = gen_md(data)
    graph_json = gen_json(data)

    out_path = ROOT / data["output"]["file"]
    json_path = ROOT / data["output"]["json_file"]
    changes = []

    current = out_path.read_text(encoding="utf-8") if out_path.exists() else ""
    if current != graph_md:
        changes.append(out_path)
    current_json = json_path.read_text(encoding="utf-8") if json_path.exists() else ""
    if current_json != graph_json:
        changes.append(json_path)

    if args.check:
        if changes:
            print("FAIL: %d file(s) out of date" % len(changes))
            for path in changes:
                print("-", path.relative_to(ROOT))
            return 1
        print("PASS: execution-graph 生成物为最新")
        return 0

    if args.dry_run:
        print("将变更 %d 个文件：" % len(changes))
        for path in changes:
            print("-", path.relative_to(ROOT))
        return 0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(graph_md, encoding="utf-8", newline="\n")
    json_path.write_text(graph_json, encoding="utf-8", newline="\n")
    print("已生成: %s" % out_path.relative_to(ROOT))
    print("已生成: %s" % json_path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
