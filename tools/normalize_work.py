#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把历史 findings.md 的标题编号归一化为 ## F-001。

用法：
    python3 tools/normalize_work.py <Work 根> [--dry-run|--apply] [--backup-dir <dir>]

默认 dry-run；--apply 前逐文件备份。只换算编号，不改标题其余部分、正文与证据。
"""

import argparse
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

LEGACY_TITLE = re.compile(r"^##\s+F-?(\d+)(.*)$", re.M)
NORMALIZED_TITLE = re.compile(r"^##\s+F-\d{3,}\b", re.M)
ANY_F_TITLE = re.compile(r"^##\s+F.*$", re.M)


def normalize_findings(text):
    """返回 (新文本, [(行号, 旧行, 新行)])。"""
    changes = []

    def repl(match):
        old = match.group(0)
        if NORMALIZED_TITLE.match(old):
            return old
        lineno = text.count("\n", 0, match.start()) + 1
        new = "## F-%03d%s" % (int(match.group(1)), match.group(2))
        if new != old:
            changes.append((lineno, old, new))
        return new

    return LEGACY_TITLE.sub(repl, text), changes


def skipped_titles(text):
    """返回不符合任何标准写法的 ## F* 标题，供 WARN 输出。"""
    result = []
    for match in ANY_F_TITLE.finditer(text):
        line = match.group(0)
        if LEGACY_TITLE.match(line) or NORMALIZED_TITLE.match(line):
            continue
        lineno = text.count("\n", 0, match.start()) + 1
        result.append((lineno, line))
    return result


def normalize_work(root, apply=False, backup_dir=None):
    root = Path(root)
    files = sorted(root.glob("OC-*/findings.md"))
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stats = {"files": len(files), "changed_files": 0, "changed_lines": 0, "skipped": 0}
    for path in files:
        # newline="" 保留原文件行尾（LF/CRLF），避免迁移改变正文
        with open(path, "r", encoding="utf-8", newline="") as handle:
            text = handle.read()
        new_text, changes = normalize_findings(text)
        for lineno, line in skipped_titles(text):
            print("WARN: %s:%d 跳过非标准标题: %s" % (path, lineno, line))
            stats["skipped"] += 1
        if not changes:
            continue
        stats["changed_files"] += 1
        stats["changed_lines"] += len(changes)
        for lineno, old, new in changes:
            print("%s:%d\n  - %s\n  + %s" % (path, lineno, old, new))
        if apply:
            if backup_dir:
                backup = Path(backup_dir) / path.parent.name / "findings.md"
            else:
                backup = path.parent / (".normalize-backup-" + stamp) / "findings.md"
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(new_text)
    return stats


def main():
    parser = argparse.ArgumentParser(description="归一化历史 findings 标题编号")
    parser.add_argument("work_root")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true")
    group.add_argument("--apply", action="store_true")
    parser.add_argument("--backup-dir", default=None)
    args = parser.parse_args()
    root = Path(args.work_root)
    if not root.is_dir():
        print("工作根不存在: " + str(root))
        return 2
    stats = normalize_work(root, apply=args.apply, backup_dir=args.backup_dir)
    print(
        "扫描 %d 个 findings.md，变更 %d 个文件 / %d 行，跳过 %d 行"
        % (
            stats["files"],
            stats["changed_files"],
            stats["changed_lines"],
            stats["skipped"],
        )
    )
    if not args.apply:
        print("(dry-run，未写入；使用 --apply 执行)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
