#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""入口一致性检查：流程正文默认动作只能来自 meta/commands.yaml。

检查三类问题：
  1. legacy 脚本命令（ledger.py / new_engagement.py / import_scan.py /
     check_artifacts.py / plan_edit.py / evidence_manifest.py）出现在
     非豁免小节 —— 即流程正文的默认动作。
  2. 文档里出现未在 commands.yaml 注册的 kt 动词。
  3. SKILL.md 的生成命令块与 commands.yaml 渲染结果不一致。

豁免：小节标题（任一级）含「高级」「排查」「实现层」「底层」「legacy」
「诊断」时，允许出现实现层命令；`tools/` 前缀的仓库封装不在此列。

用法：
    python tools/check_entry_consistency.py
    python tools/check_entry_consistency.py --json

退出码：0 = 一致；1 = 发现违规；2 = 源文件缺失/结构错误。
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMMANDS_YAML = ROOT / "meta" / "commands.yaml"
SKILL_MD = ROOT / "skills" / "pentest-flow" / "SKILL.md"

sys.path.insert(0, str(ROOT / "tools"))
import gen_router  # noqa: E402

BEGIN_COMMANDS = gen_router.BEGIN_COMMANDS
END_COMMANDS = gen_router.END_COMMANDS

EXEMPT_TITLE_WORDS = (
    "高级", "排查", "实现层", "底层", "legacy", "诊断",
)

SCAN_FILES = [
    SKILL_MD,
    ROOT / "README.md",
    ROOT / "tools" / "README.md",
]
SCAN_DIRS = [
    ROOT / "skills" / "pentest-flow" / "references",
]

HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
KT_CALL = re.compile(r"(?<![\w./-])kt\s+([a-z][a-z0-9-]*)")


def iter_scan_files():
    seen = set()
    for path in SCAN_FILES:
        if path.is_file() and path not in seen:
            seen.add(path)
            yield path
    for directory in SCAN_DIRS:
        if not directory.is_dir():
            continue
        for path in sorted(directory.rglob("*.md")):
            if path in seen:
                continue
            seen.add(path)
            yield path


def section_exempt(title_path):
    return any(
        word.lower() in title.lower()
        for title in title_path
        for word in EXEMPT_TITLE_WORDS
    )


def legacy_patterns(data):
    return [
        (item["id"], re.compile(
            r"(?<![\w./-])(?:scripts/)?%s" % re.escape(item["pattern"])))
        for item in data.get("legacy") or []
    ]


def registered_verbs(data):
    return {item["verb"] for item in data.get("commands") or []}


def display_path(path):
    try:
        return str(Path(path).relative_to(ROOT))
    except ValueError:
        return str(path)


def scan_document(path, data):
    """返回违规列表；按标题维护豁免状态。"""
    problems = []
    patterns = legacy_patterns(data)
    verbs = registered_verbs(data)
    title_path = []
    text = path.read_text(encoding="utf-8")
    for lineno, line in enumerate(text.splitlines(), 1):
        match = HEADING.match(line)
        if match:
            level = len(match.group(1))
            title_path = title_path[: level - 1] + [match.group(2).strip()]
            continue
        if section_exempt(title_path):
            continue
        for name, pattern in patterns:
            if pattern.search(line):
                problems.append(
                    "%s:%d 默认语境出现 legacy 命令 %s：%s"
                    % (display_path(path), lineno, name, line.strip()))
        for call in KT_CALL.finditer(line):
            verb = call.group(1)
            if verb not in verbs and verb != "help":
                problems.append(
                    "%s:%d 未注册的 kt 动词 %r（先写入 meta/commands.yaml）"
                    % (display_path(path), lineno, verb))
    return problems


def check_generated_block(data):
    """SKILL.md 生成命令块必须与 commands.yaml 渲染结果一致。"""
    text = SKILL_MD.read_text(encoding="utf-8")
    if BEGIN_COMMANDS not in text or END_COMMANDS not in text:
        return ["SKILL.md 缺少生成命令块 marker"]
    block = text.split(BEGIN_COMMANDS, 1)[1].split(END_COMMANDS, 1)[0]
    expected = gen_router.gen_commands_block(data)
    expected_body = expected.split(BEGIN_COMMANDS, 1)[1].split(
        END_COMMANDS, 1)[0]
    if block.strip() != expected_body.strip():
        return ["SKILL.md 命令块与 meta/commands.yaml 不一致；运行 "
                "python3 tools/gen_router.py 重新生成"]
    return []


def check(data, docs=None):
    problems = []
    verbs = registered_verbs(data)
    if not verbs:
        return ["commands.yaml 没有注册任何动词"]
    problems += check_generated_block(data)
    for path in (docs if docs is not None else iter_scan_files()):
        problems += scan_document(Path(path), data)
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not COMMANDS_YAML.is_file():
        print("ERROR: 缺少 meta/commands.yaml")
        return 2
    try:
        data = gen_router.load_commands(COMMANDS_YAML)
    except SystemExit as exc:
        print("ERROR: " + str(exc))
        return 2
    problems = check(data)
    if args.json:
        print(json.dumps({
            "ok": not problems,
            "problems": problems,
            "commands": len(data.get("commands") or []),
        }, ensure_ascii=False, indent=2))
    else:
        if problems:
            print("FAIL: %d 条入口一致性问题" % len(problems))
            for item in problems:
                print("- " + item)
        else:
            print("PASS: 默认动作全部来自 meta/commands.yaml（%d 条命令）"
                  % len(data.get("commands") or []))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
