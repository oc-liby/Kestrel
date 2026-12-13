#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""安装/同步 Kestrel 技能，并校验仓库与客户端技能目录一致。

用法：
    python tools/install_skills.py install [--target DIR ...]
    python tools/install_skills.py check [--target DIR ...] [--json]
    python tools/install_skills.py manifest [--json]

默认目标只有 Claude Code 与 Codex：
    ~/.claude/skills
    ~/.codex/skills

清单 install-manifest.json 同时写入仓库根与每个目标端技能根，记录每个
技能的 frontmatter version 与 content_sha256（排除 __pycache__/.pyc）。
`check` 用于 make sync-check：仓库清单过期、目标端缺清单、技能内容漂移
都会非零退出；默认目标不存在时按 SKIP 处理（CI 无安装环境），显式
--target 不存在时按 FAIL 处理。
"""

import argparse
import hashlib
import json
import re
import shlex
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
MANIFEST_NAME = "install-manifest.json"
DEFAULT_TARGETS = (
    Path.home() / ".claude" / "skills",
    Path.home() / ".codex" / "skills",
)
# 安装端统一入口；install 成功后暴露到 ~/.local/bin/kt。
KT_REL = Path("pentest-flow") / "scripts" / "kt.py"
IGNORE_NAMES = {"__pycache__", ".DS_Store"}
IGNORE_SUFFIXES = {".pyc", ".pyo"}
COPY_IGNORE = ("__pycache__", ".DS_Store", "*.pyc", "*.pyo")
SCHEMA_VERSION = 1


def skill_dirs(root=SKILLS_DIR):
    return sorted(
        path for path in Path(root).iterdir()
        if path.is_dir() and (path / "SKILL.md").is_file()
    )


def skill_version(skill_dir):
    """读取 SKILL.md frontmatter metadata.version。"""
    path = Path(skill_dir) / "SKILL.md"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    in_meta = False
    for line in lines:
        if line.strip() == "metadata:":
            in_meta = True
            continue
        if not in_meta:
            continue
        match = re.match(r"\s+version:\s*[\"']?([^\"'\s]+)", line)
        if match:
            return match.group(1)
        if line and not line.startswith(" "):
            break
    return ""


def iter_skill_files(skill_dir):
    """稳定顺序列出技能内文件，跳过缓存文件。"""
    root = Path(skill_dir)
    files = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in IGNORE_NAMES for part in path.parts):
            continue
        if path.suffix in IGNORE_SUFFIXES:
            continue
        files.append(path)
    return files


def content_hash(skill_dir):
    """技能目录内容哈希：相对路径 + 字节，稳定排序。"""
    root = Path(skill_dir)
    digest = hashlib.sha256()
    files = iter_skill_files(root)
    for path in files:
        rel = path.relative_to(root).as_posix()
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
    return digest.hexdigest()


def build_manifest(skills_dir=SKILLS_DIR):
    skills = {}
    for directory in skill_dirs(skills_dir):
        skills[directory.name] = {
            "version": skill_version(directory) or "unknown",
            "sha256": content_hash(directory),
            "files": len(iter_skill_files(directory)),
        }
    return {
        "schema_version": SCHEMA_VERSION,
        "generator": "tools/install_skills.py",
        "skills": skills,
    }


def write_manifest(path, manifest):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8", newline="\n")
    return path


def load_manifest(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def copy_skill(source, target_skill):
    """镜像复制：先删除旧目录，避免旧文件残留成幽灵内容。"""
    if target_skill.exists():
        shutil.rmtree(target_skill)
    shutil.copytree(
        source, target_skill,
        ignore=shutil.ignore_patterns(*COPY_IGNORE))


def install_target(target, repo_manifest, previous, skills_dir=SKILLS_DIR):
    target = Path(target).expanduser()
    target.mkdir(parents=True, exist_ok=True)
    for name in repo_manifest["skills"]:
        source = Path(skills_dir) / name
        old_entry = (previous or {}).get("skills", {}).get(name)
        new_entry = repo_manifest["skills"][name]
        if (old_entry and old_entry.get("sha256") != new_entry["sha256"]
                and old_entry.get("version") == new_entry.get("version")):
            print("WARN: %s 内容已变化但 version 未更新（%s）"
                  % (name, new_entry.get("version")))
        copy_skill(source, target / name)
    # 仓库已删除的旧技能：只在旧清单有记录时清理，避免误删用户自装技能。
    for name in (previous or {}).get("skills", {}):
        if name not in repo_manifest["skills"]:
            stale = target / name
            if stale.is_dir():
                shutil.rmtree(stale)
                print("已移除旧技能: %s" % stale)
    write_manifest(target / MANIFEST_NAME, repo_manifest)
    return target


def ensure_executable(path):
    """补可执行位；入口链接依赖目标脚本本身可执行。"""
    path = Path(path)
    path.chmod(path.stat().st_mode | 0o111)


def is_kt_wrapper(path):
    """已有 kt 是否本工具生成的 wrapper；避免覆盖用户自己的入口。"""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return False
    return text.startswith("#!/bin/sh") and "kt.py" in text


def link_kt(target, bin_dir=None):
    """把安装端的 kt.py 暴露为 bin_dir/kt，返回入口路径或 None。

    symlink 优先；文件系统不支持或权限不足时退化为 sh wrapper。
    安装目标没有 pentest-flow 时返回 None（例如自定义技能集）。
    已有符号链接可直接替换；已有普通文件只认本工具生成的 wrapper，
    其他文件拒绝覆盖并报错（用户可换 --bin-dir 或手工移走）。
    """
    script = (Path(target).expanduser() / KT_REL).resolve()
    if not script.is_file():
        return None
    ensure_executable(script)
    if bin_dir is None:
        return script
    bin_dir = Path(bin_dir).expanduser()
    bin_dir.mkdir(parents=True, exist_ok=True)
    entry = bin_dir / "kt"
    if entry.is_symlink():
        if entry.resolve() == script:
            return entry
        entry.unlink()
    elif entry.exists():
        if entry.is_dir():
            raise OSError("入口路径是目录: %s" % entry)
        if not is_kt_wrapper(entry):
            raise OSError(
                "已存在非 Kestrel 入口: %s；请先移走或换 --bin-dir"
                % entry)
        entry.unlink()
    try:
        entry.symlink_to(script)
    except OSError:
        # Windows / 无符号链接权限：写最小 wrapper，仍指向安装端脚本。
        entry.write_text(
            "#!/bin/sh\nexec python3 %s \"$@\"\n" % shlex.quote(str(script)),
            encoding="utf-8", newline="\n")
        entry.chmod(0o755)
    return entry


def install_bin(targets, bin_dir):
    """从第一个含 pentest-flow 的安装目标生成 kt 入口；无匹配返回 None。"""
    for target in targets:
        entry = link_kt(target, bin_dir)
        if entry is not None:
            return entry
    return None


def compare_target(target, repo_manifest, explicit):
    """返回 (status, problems)；status: ok/skip/fail。"""
    target = Path(target).expanduser()
    label = str(target)
    if not target.is_dir():
        if explicit:
            return "fail", ["目标不存在: " + label]
        return "skip", ["目标不存在（跳过）: " + label]
    problems = []
    target_manifest = load_manifest(target / MANIFEST_NAME)
    if target_manifest is None:
        problems.append("缺安装清单: %s" % (target / MANIFEST_NAME))
    else:
        target_skills = target_manifest.get("skills") or {}
        repo_skills = repo_manifest["skills"]
        for name in sorted(set(repo_skills) - set(target_skills)):
            problems.append("目标端缺技能: %s" % name)
        for name in sorted(set(target_skills) - set(repo_skills)):
            problems.append("目标端有仓库没有的技能: %s" % name)
        for name in sorted(set(repo_skills) & set(target_skills)):
            expected = repo_skills[name]
            actual = target_skills[name]
            if expected.get("version") != actual.get("version"):
                problems.append("%s 版本漂移: 仓库 %s / 目标 %s" % (
                    name, expected.get("version"), actual.get("version")))
            if expected.get("sha256") != actual.get("sha256"):
                problems.append("%s 清单哈希漂移" % name)
    for name in sorted(repo_manifest["skills"]):
        directory = target / name
        if not directory.is_dir():
            problems.append("目标端技能目录缺失: %s" % name)
            continue
        actual_hash = content_hash(directory)
        if actual_hash != repo_manifest["skills"][name]["sha256"]:
            problems.append("%s 实际内容与仓库不一致" % name)
    return ("fail", problems) if problems else ("ok", [])


def cmd_install(args):
    repo_manifest = build_manifest()
    write_manifest(ROOT / MANIFEST_NAME, repo_manifest)
    targets = [Path(item) for item in args.target] or list(DEFAULT_TARGETS)
    installed_targets = []
    for target in targets:
        previous = load_manifest(Path(target).expanduser() / MANIFEST_NAME)
        installed = install_target(target, repo_manifest, previous)
        installed_targets.append(installed)
        print("已安装 %d 个技能 → %s" % (
            len(repo_manifest["skills"]), installed))
    print("清单: %s" % (ROOT / MANIFEST_NAME))
    if not args.no_bin:
        bin_dir = (
            Path(args.bin_dir).expanduser() if args.bin_dir
            else Path.home() / ".local" / "bin")
        try:
            entry = install_bin(installed_targets, bin_dir)
        except OSError as exc:
            print("ERROR: 无法生成 %s: %s" % (bin_dir / "kt", exc))
            return 1
        if entry is None:
            print("WARN: 安装目标缺 %s，未生成 %s/kt" % (KT_REL, bin_dir))
        else:
            print("可执行入口: %s（若不在 PATH，加入 %s）" % (entry, bin_dir))
    return 0


def cmd_check(args):
    repo_manifest = build_manifest()
    repo_file = load_manifest(ROOT / MANIFEST_NAME)
    problems = []
    if repo_file is None:
        problems.append("仓库缺 %s；先运行 make install" % MANIFEST_NAME)
    elif repo_file.get("skills") != repo_manifest["skills"]:
        problems.append("仓库内容已变化但清单未更新；运行 make install")
    explicit_targets = bool(args.target)
    targets = [Path(item) for item in args.target] or list(DEFAULT_TARGETS)
    for target in targets:
        status, target_problems = compare_target(
            target, repo_manifest, explicit=explicit_targets)
        if status == "skip":
            print("SKIP: " + "; ".join(target_problems))
            continue
        if status == "fail":
            problems.extend("%s: %s" % (Path(target), item)
                            for item in target_problems)
        else:
            print("PASS: %s" % Path(target))
    if args.json:
        print(json.dumps({
            "ok": not problems,
            "skills": len(repo_manifest["skills"]),
            "problems": problems,
        }, ensure_ascii=False, indent=2, sort_keys=True))
    elif problems:
        print("FAIL: %d 条漂移" % len(problems))
        for item in problems:
            print("- " + item)
    else:
        print("PASS: 仓库与目标端一致（%d 个技能）"
              % len(repo_manifest["skills"]))
    return 1 if problems else 0


def cmd_manifest(args):
    manifest = build_manifest()
    if args.json:
        print(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        for name, item in sorted(manifest["skills"].items()):
            print("%-28s %-8s %s" % (
                name, item["version"], item["sha256"][:12]))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        description="安装/同步 Kestrel 技能并校验两端一致")
    sub = parser.add_subparsers(dest="command", required=True)
    install = sub.add_parser("install", help="同步技能并写安装清单")
    install.add_argument("--target", action="append", default=[],
                         help="技能目录；可重复，默认 Claude Code 与 Codex")
    install.add_argument(
        "--bin-dir", default=None,
        help="kt 可执行入口目录（默认 ~/.local/bin）")
    install.add_argument(
        "--no-bin", action="store_true",
        help="不生成 ~/.local/bin/kt")
    install.set_defaults(func=cmd_install)
    check = sub.add_parser("check", help="校验仓库与目标端一致")
    check.add_argument("--target", action="append", default=[],
                       help="技能目录；可重复，默认 Claude Code 与 Codex")
    check.add_argument("--json", action="store_true")
    check.set_defaults(func=cmd_check)
    manifest = sub.add_parser("manifest", help="输出仓库技能清单")
    manifest.add_argument("--json", action="store_true")
    manifest.set_defaults(func=cmd_manifest)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
