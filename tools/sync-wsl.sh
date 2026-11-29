#!/usr/bin/env bash
# 同步 skills/ 到 WSL 四端（在 WSL 内运行，不是 Windows Git Bash）
#
# 用法（从 Windows 调用）：
#   wsl -e bash -lc 'bash /mnt/c/Users/liuws/Desktop/DSH/Kestrel/tools/sync-wsl.sh'
#
# 做四件事：
#   1. 清源端 __pycache__（Windows 侧跑 Python 会生成，cp -a 会带进 WSL）
#   2. 逐个技能复制到四个客户端目录（保留目标端客户端自带技能，如 brainstorming）
#   3. 清目标端 __pycache__
#   4. diff 自检，任何一端有差异则退出码 1
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$(cd "$SCRIPT_DIR/../skills" && pwd)"
TARGETS=(
  /root/.claude/skills
  /root/.codex/skills
  /root/.config/opencode/skills
  /root/.dsh/skills
)

# 1) 清源端 pycache，避免把它复制进 WSL
find "$SRC" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true

# 2) 复制：只替换仓库里的技能目录，保留目标端其他技能
for d in "${TARGETS[@]}"; do
  if [ ! -d "$d" ]; then
    echo "MISS $d"
    exit 1
  fi
  for s in "$SRC"/*; do
    name=$(basename "$s")
    rm -rf "$d/$name"
    cp -a "$s" "$d/$name"
  done
  # 3) 清目标端 pycache
  find "$d" -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
done

# 4) 自检
fail=0
for d in "${TARGETS[@]}"; do
  diffs=0
  for s in "$SRC"/*; do
    n=$(basename "$s")
    diff -r "$s" "$d/$n" >/dev/null 2>&1 || diffs=$((diffs + 1))
  done
  echo "$d: 差异 $diffs | 技能数 $(ls "$d" | wc -l)"
  if [ "$diffs" -ne 0 ]; then
    fail=1
  fi
done

if [ "$fail" -ne 0 ]; then
  echo "FAIL: 存在差异，建议用 diff -r 定位"
  exit 1
fi
echo "PASS: 四端与仓库一致"
