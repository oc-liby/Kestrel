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

.PHONY: all test coverage lint check budget

all: lint check test

test:
	$(PYTHON) -m unittest discover -s tests -p "test_*.py" -v

coverage:
	$(COVERAGE) run -m unittest discover -s tests -p "test_*.py"
	$(COVERAGE) report

lint:
	$(RUFF) check tools tests

# 5 条阻塞检查：生成物、契约/文档/索引、数据完整性
check:
	$(PYTHON) tools/gen_router.py --check
	$(PYTHON) tools/gen_graph.py --check
	$(PYTHON) tools/gen_artifacts.py --check
	$(PYTHON) tools/check_contracts.py --strict-refs
	$(PYTHON) tools/check_data.py --check

# 内容策展预算：不阻塞日常提交，供夜间/手动运行
budget:
	$(PYTHON) tools/check_skill_budget.py
