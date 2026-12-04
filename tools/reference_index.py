#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为大 reference 文件生成/校验 ## 目录。

用法：
    python tools/reference_index.py            # 为 >800 行且缺目录的文件生成目录
    python tools/reference_index.py --check    # CI：缺失即失败
    python tools/reference_index.py --dry-run  # 只列出将处理的文件

目录只列二级标题；二级标题不足 5 个时连三级标题一起列。已有目录的文件
不修改（包括手工维护的目录）；代码块内的标题不参与生成。
"""

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIN_LINES = 800
HEAD_SCAN = 120
DIR_HEADING = "## 目录"
HEADING_PAT = re.compile(r"^(#{2,3})\s+(.+?)\s*$")


def iter_refs(root):
    return sorted(Path(root).glob("skills/**/references/**/*.md"))


def has_dir(lines):
    return any(line.strip() == DIR_HEADING for line in lines[:HEAD_SCAN])


def heading_lines(lines):
    """提取非代码块中的二/三级标题，返回 (行号, 级别, 标题)。"""
    result = []
    in_fence = False
    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = HEADING_PAT.match(stripped)
        if match:
            result.append((lineno, len(match.group(1)), match.group(2)))
    return result


def select_headings(headings):
    """目录选择规则：优先二级标题；不足 5 个时纳入三级标题。"""
    selected = [item for item in headings if item[1] == 2]
    if len(selected) < 5:
        selected = headings
    return selected


def build_block(lines, leading_blank=False):
    """构建目录块；offset 是插入后原行号需要下移的行数。"""
    headings = heading_lines(lines)
    selected = select_headings(headings)
    if not selected:
        return [], 0
    prefix = 1 if leading_blank else 0
    # 前置空行 + 标题 + 空行 + 说明 + 空行 + N 条 + 末尾空行
    offset = len(selected) + 5 + prefix
    block = [""] if leading_blank else []
    block += [
        DIR_HEADING,
        "",
        "> 目录由 tools/reference_index.py 生成；行号基于本文件。",
        "",
    ]
    block += [
        "- L%d %s" % (lineno + offset, title)
        for lineno, _level, title in selected
    ]
    block.append("")
    return block, offset


def insert_dir(text):
    """返回 (新文本, 是否改动)。已有目录或无法定位首个二级标题时不改。"""
    lines = text.splitlines()
    if has_dir(lines):
        return text, False
    headings = heading_lines(lines)
    first = next((item for item in headings if item[1] == 2), None)
    if first is None:
        return text, False
    index = first[0] - 1
    leading_blank = index > 0 and lines[index - 1].strip() != ""
    block, _offset = build_block(lines, leading_blank)
    if not block:
        return text, False
    new_lines = lines[:index] + block + lines[index:]
    new_text = "\n".join(new_lines)
    if text.endswith("\n"):
        new_text += "\n"
    return new_text, True


DIR_ITEM_PAT = re.compile(r"^-\s+L(\d+)\s+(.+?)\s*$")
GENERATED_NOTE = "目录由 tools/reference_index.py 生成"


def parse_dir_block(lines):
    """返回 (start, end, entries, generated)；无目录返回 None。

    generated=False 表示手工维护的目录（可能带分组、不同说明），
    由人工负责时效，校验时跳过。
    """
    start = next(
        (i for i, line in enumerate(lines) if line.strip() == DIR_HEADING), None
    )
    if start is None:
        return None
    end = start + 1
    entries = []
    generated = False
    while end < len(lines):
        stripped = lines[end].strip()
        if GENERATED_NOTE in stripped:
            generated = True
        match = DIR_ITEM_PAT.match(stripped)
        if match:
            entries.append((int(match.group(1)), match.group(2)))
            end += 1
            continue
        if not stripped or stripped.startswith(">"):
            end += 1
            continue
        break
    return start, end, entries, generated


def check(root):
    root = Path(root)
    issues = []
    for path in iter_refs(root):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            issues.append("%s: 读取失败 %s" % (path, exc))
            continue
        lines = text.splitlines()
        if len(lines) <= MIN_LINES:
            continue
        block = parse_dir_block(lines)
        if block is None:
            issues.append(
                "%s: %d 行，缺 %s"
                % (path.relative_to(root), len(lines), DIR_HEADING)
            )
            continue
        start, _end, entries, generated = block
        if not generated:
            # 手工维护的目录（含分组/自定义说明）不参与时效校验
            continue
        # 目录标题自身不参与下一版目录；其余标题的行号已包含目录块偏移，
        # 因此现有目录条目应与其当前行号完全一致。
        headings = [item for item in heading_lines(lines) if item[0] - 1 != start]
        expected = [(item[0], item[2]) for item in select_headings(headings)]
        if entries != expected:
            issues.append(
                "%s: %s 已过期（条目 %d，期望 %d）；删除该节后运行 "
                "python tools/reference_index.py"
                % (path.relative_to(root), DIR_HEADING, len(entries), len(expected))
            )
    return issues


def process(root, dry_run=False):
    root = Path(root)
    changed = []
    for path in iter_refs(root):
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        if len(lines) <= MIN_LINES or has_dir(lines):
            continue
        new_text, did = insert_dir(text)
        if not did:
            continue
        changed.append(path)
        if not dry_run:
            path.write_text(new_text, encoding="utf-8", newline="\n")
    return changed


def main():
    parser = argparse.ArgumentParser(description="生成/校验大 reference 的 ## 目录")
    parser.add_argument("--check", action="store_true", help="只校验，缺失即失败")
    parser.add_argument("--dry-run", action="store_true", help="只列出将处理的文件")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args()

    if args.check:
        issues = check(args.root)
        if issues:
            print("FAIL: %d file(s) 缺目录" % len(issues))
            for issue in issues:
                print("- " + issue)
            return 1
        print("PASS: 所有 >%d 行 reference 均有 ## 目录" % MIN_LINES)
        return 0

    changed = process(args.root, dry_run=args.dry_run)
    prefix = "将处理" if args.dry_run else "已生成目录"
    print("%s: %d file(s)" % (prefix, len(changed)))
    for path in changed:
        print("- " + str(path.relative_to(Path(args.root))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
