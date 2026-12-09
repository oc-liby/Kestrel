# 仓库开发入口：本地与 CI 使用同一组命令
PYTHON ?= python3

# 本地存在 .venv 时优先使用其中的开发工具；CI 中直接用 PATH 里的命令
ifeq ($(wildcard .venv/bin/ruff),)
RUFF := ruff
COVERAGE := coverage
PRECOMMIT := pre-commit
else
RUFF := .venv/bin/ruff
COVERAGE := .venv/bin/coverage
PRECOMMIT := .venv/bin/pre-commit
endif

.PHONY: all test coverage lint check hooks

all: lint check test

test:
	$(PYTHON) -m unittest discover -s tests -p "test_*.py" -v

coverage:
	$(COVERAGE) run -m unittest discover -s tests -p "test_*.py"
	$(COVERAGE) report

lint:
	$(RUFF) check tools tests

check:
	$(PYTHON) tools/gen_router.py --check
	$(PYTHON) tools/gen_graph.py --check
	$(PYTHON) tools/gen_artifacts.py --check
	$(PYTHON) tools/check_contracts.py --strict-refs
	$(PYTHON) tools/check_links.py
	$(PYTHON) tools/check_skill_args.py
	$(PYTHON) tools/reference_index.py --check
	$(PYTHON) tools/gen_reference_index.py --check
	$(PYTHON) tools/check_data.py --check
	$(PYTHON) tools/check_skill_budget.py

hooks:
	$(PRECOMMIT) run --all-files
