# 仓库开发入口：本地与 CI 使用同一组命令
PYTHON ?= python3

# 本地存在 .venv 时优先使用其中的开发工具；CI 中直接用 PATH 里的命令
ifeq ($(wildcard .venv/bin/ruff),)
RUFF := ruff
COVERAGE := coverage
else
RUFF := .venv/bin/ruff
COVERAGE := .venv/bin/coverage
endif

# 入口变更的提交清单（详见 CONTRIBUTING.md）：
#   1) 改 meta/commands.yaml（动作 → kt 命令的唯一手写源）
#   2) python3 tools/gen_router.py（重新生成 SKILL.md 命令块）
#   3) 旧命令标 legacy 或删除；流程正文默认动作不再出现
#   4) 提交信息写「旧命令 → 新命令」映射
#   5) make install，更新 install-manifest.json
.PHONY: all test coverage lint check budget install sync-check

all: lint check test

test:
	$(PYTHON) -m unittest discover -s tests -p "test_*.py" -v

coverage:
	$(COVERAGE) run -m unittest discover -s tests -p "test_*.py"
	$(COVERAGE) report

lint:
	$(RUFF) check tools tests

# 6 条阻塞检查：生成物、契约/文档/索引、数据完整性、入口一致性
check:
	$(PYTHON) tools/gen_router.py --check
	$(PYTHON) tools/gen_graph.py --check
	$(PYTHON) tools/gen_artifacts.py --check
	$(PYTHON) tools/check_contracts.py --strict-refs
	$(PYTHON) tools/check_data.py --check
	$(PYTHON) tools/check_entry_consistency.py

# 内容策展预算：不阻塞日常提交，供夜间/手动运行
budget:
	$(PYTHON) tools/check_skill_budget.py

# 本地安装/同步：只装 Claude Code 与 Codex 两端
install:
	$(PYTHON) tools/install_skills.py install

# 两端一致性检查；漂移非零退出（不进 CI：CI 没有客户端技能目录）
sync-check:
	$(PYTHON) tools/install_skills.py check
