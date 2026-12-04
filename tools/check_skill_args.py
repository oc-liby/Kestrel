#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""检查 SKILL.md 中的 shell 位置参数占位符。

技能加载时，harness 会把用户传入的 args 替换进 `$1`、`$@`、
`$ARGUMENTS` 等占位符；技能正文里的 shell 示例若含这些写法，
会被污染成真实参数（例如 awk '{print $1,$2}' 变成 awk '{print <args>}'）。

本工具只扫描 `skills/*/SKILL.md`（加载时经过替换的文本）；
`references/**` 是按需读取，不经过替换，不检查。

用法：
    python tools/check_skill_args.py
    python tools/check_skill_args.py --json

退出码：0 = PASS，1 = 命中。
"""

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / "skills"

# 只匹配位置参数/ARGUMENTS；避开 ${IFS}、${7*7}、$?、$EVID 等。
PATTERNS = [
    re.compile(r"\$[1-9](?![0-9])"),
    re.compile(r"\$@"),
    re.compile(r"\$ARGUMENTS\b"),
    re.compile(r"\$\{[1-9](?:\}|:)"),
    re.compile(r"\$\{@\}"),
    re.compile(r"\$\{ARGUMENTS\}"),
]

HINT = (
    "技能加载会把位置参数替换成用户传入的 args；改用等价写法"
    "（如 tr+cut 替代 awk '$1'），或把含参数的示例移到 references/"
)


def iter_skills(root):
    return sorted(Path(root).glob("skills/*/SKILL.md"))


def scan_text(text):
    hits = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for pattern in PATTERNS:
            match = pattern.search(line)
            if match:
                hits.append((lineno, match.group(0), line.strip()))
                break
    return hits


def check(root):
    issues = []
    for path in iter_skills(root):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            issues.append({"file": str(path), "line": 0, "match": "", "text": str(exc)})
            continue
        for lineno, match, line in scan_text(text):
            issues.append(
                {
                    "file": str(path.relative_to(root)),
                    "line": lineno,
                    "match": match,
                    "text": line[:160],
                }
            )
    return issues


def main():
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    parser = argparse.ArgumentParser(
        description="检查 SKILL.md 中会被技能加载替换的位置参数"
    )
    parser.add_argument("--json", action="store_true", help="机器可读输出")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args()

    issues = check(args.root)
    if args.json:
        payload = {
            "status": "fail" if issues else "pass",
            "issues": issues,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1 if issues else 0
    if issues:
        print("FAIL: %d 处位置参数占位符" % len(issues))
        for item in issues:
            print("- %s:%d %s" % (item["file"], item["line"], item["match"]))
            print("  " + item["text"])
        print("提示: " + HINT)
        return 1
    print("PASS: SKILL.md 无位置参数占位符")
    return 0


if __name__ == "__main__":
    sys.exit(main())
