# tools

仓库开发 / CI 工具，不随技能安装；交战运行时工具在 `skills/pentest-flow/scripts/`，随技能安装。

## check_artifacts.py（仓库封装）

运行时实现在 `skills/pentest-flow/scripts/check_artifacts.py`；本文件只做参数转发，供仓库与 CI 使用。

结束前静态格式检查，帮助发现 `plan.md` / `findings.md` 的结构问题。

**它不是结束门禁。** 结束条件以 `plan.md` 的 `## 结束检查` 表和用户确认为准；
本工具不能替代证据审计，也不能证明测试质量。

```bash
# Kali / Linux
python3 tools/check_artifacts.py Work/OC-<target>

# Windows
python tools/check_artifacts.py Work/OC-<target>

# 开局骨架检查（只查章节、表头、文件与证据目录）
python3 tools/check_artifacts.py --stage skeleton Work/OC-<target>

# 中途检查（内容未完成 WARN，格式错误 FAIL）
python3 tools/check_artifacts.py --stage active Work/OC-<target>

# 历史产物审计（按 v1 legacy overrides 降级）
python3 tools/check_artifacts.py --allow-legacy Work/OC-<target>

# 额外扫描本机 /tmp、/var/tmp、/dev/shm 中比 roe.yaml 更新的文件（默认关闭）
python tools/check_artifacts.py --check-tmp Work/OC-<target>
```

检查项：必需章节、账本状态、深度清单、技能加载（表存在且非空，信号命中的强制技能必须有行）、
17 类 Web 覆盖清单、5 轮复盘、
结束检查 14 项（1–14，含状态列）、findings `## F-001` 编号、`/tmp` 引用、`report.md`、
`confirmed` 证据路径及文件存在性。它不检查证据内容真实性。

退出码：`0` = 结构 PASS，`1` = FAIL，`2` = 参数错误。

## 运行时实现（实现层，排查用）

交战环境的默认入口是 `scripts/kt.py`：

```bash
python3 skills/pentest-flow/scripts/kt.py new <target>
python3 skills/pentest-flow/scripts/kt.py test new --status negative --evidence evidence/src/x.txt ...
python3 skills/pentest-flow/scripts/kt.py check --stage active
```

账本、技能缺口、就绪前沿与 CVE 查询的实现在技能目录，随技能安装；仓库不保留薄封装。`make install` 会把安装端入口暴露为 `~/.local/bin/kt`。以下命令是实现层，日常流程正文不直接使用（`kt` 是它们的闭包）：

```bash
python3 skills/pentest-flow/scripts/ledger.py add --work Work/OC-<target> ...
python3 skills/pentest-flow/scripts/skill_gap.py --signal web --work Work/OC-<target>
python3 skills/pentest-flow/scripts/ready_frontier.py --work Work/OC-<target>
python3 skills/cve-triage/scripts/query_cve.py --component openwebui --version 0.5.0
```

`skill_gap.py` 与 `ready_frontier.py` 是可选诊断，不进入默认强制流程；
`ledger.py` 的审计/冻结/报告已收进 `deliver` 交付模式。删除仓库薄封装后，
只剩 `tools/check_artifacts.py` 一个 runpy 转发壳（有子进程测试消费者）。

## new_engagement.py（实现层）

`kt new` 的实现层：生成 `Work/OC-<target>/` 骨架，随技能安装。

```bash
python3 skills/pentest-flow/scripts/new_engagement.py <target> [--cwd <dir>] [--force]
```

已存在目标目录时默认拒绝；`--force` 覆盖前备份到 `.new-engagement-backup-<timestamp>/`。

## gen_artifacts.py

从唯一契约源 `meta/artifact-contract.yaml` 生成 `artifact-contract.json`、`artifact-schema.md` 与 `references/templates/*`。`--check` 进 CI，生成物不一致即失败。

```bash
python tools/gen_artifacts.py
python tools/gen_artifacts.py --check
python tools/gen_artifacts.py --dry-run
```

## plan_edit.py（实现层）

`kt plan` 的实现层：按 `##` 章节更新 `plan.md` 的表格，随技能安装。

```bash
python3 skills/pentest-flow/scripts/plan_edit.py append-row \
  --section "## 攻击面账本" --row "| 16 | ... |" --file Work/OC-<target>/plan.md
python3 skills/pentest-flow/scripts/plan_edit.py set-row \
  --section "## 结束检查" --key 5 --row "| 5 | ... | PASS |" --file Work/OC-<target>/plan.md
```

只操作章节内第一张表，保留原行尾；章节/表格/行不存在或 key 多义时退出 1。

## check_skill_budget.py

检查 `skills/ai-mcp-security`、`skills/post-exploitation`、`skills/k8s-container`、
`skills/tls-attacks` 与 `_shared/host`、`_shared/post` 参考文件的行数预算。属于内容策展工具，
不阻塞日常提交，也不在 `make check` 中；`[Sxx]` 来源校验已并入
`check_contracts.py`，日常 CI 仍会检查来源断链。

```bash
make budget
# 等价于 python tools/check_skill_budget.py
```

退出码：`0` = PASS，`1` = 超预算或文件缺失。CI 每周巡检会运行一次。

## gen_router.py

从技能 frontmatter + `meta/routing.yaml` 生成 `skills/pentest-flow/references/routing.generated.md`、`routing.generated.json`（运行时脚本零依赖读取）与各技能前置声明；`--check` 用于 CI。

```bash
python tools/gen_router.py            # 生成/更新
python tools/gen_router.py --check    # CI：不一致则退出 1
python tools/gen_router.py --dry-run  # 列出将变更的文件
```

## gen_graph.py

从 `meta/execution-graph.yaml` 生成 `skills/pentest-flow/references/execution-graph.generated.md`
与 `.json`（运行时 `ready_frontier.py` 零依赖读取）。校验动作 id 唯一、`requires` 引用存在、
`expand`/`rate`/`approval` 枚举合法、动作依赖无环。

```bash
python tools/gen_graph.py
python tools/gen_graph.py --check
python tools/gen_graph.py --dry-run
```

## check_contracts.py

校验 26 个技能 frontmatter 的必填字段、`entry` 唯一、`requires` 无环且指向存在、`references_skills` 指向存在、`consumes`/`produces` 词表与断链、`closure_seeds` 闭包非空、`data_producers` 键值合法；跨技能直接引用按 `requires`/`references_skills` 声明放行，其余在 `--strict-refs` 下 FAIL（CI 已启用）。同时执行断链、SKILL 位置参数、来源 ID、TOC 与 references/INDEX 校验。分批落地时 `--lenient-graph` 可把断链降级为 WARN，CI 不使用。

```bash
python tools/check_contracts.py
python tools/check_contracts.py --strict-refs   # P2 后
```

## check_contracts 内置的文档检查

`check_contracts.py --strict-refs` 现在同时执行：

- `skills/**/*.md` 相对 `.md` 引用断链检查（原 `check_links.py`）；
- `skills/*/SKILL.md` 的 shell 位置参数占位符检查（原 `check_skill_args.py`）；
- 每个含 `references/sources/*.md` 技能的 `[Sxx]` 来源断链检查；
- 大 reference 的 `## 目录`（TOC）与 `references/INDEX.md` 时效检查。

失败信息带 `断链:` / `SKILL 位置参数:` / `来源 ID 断链:` / `TOC:` / `INDEX:` 前缀，便于定位。
如需单独跳过某一类，使用 `--skip-links`、`--skip-skill-args`、`--skip-source-ids`、
`--skip-reference-index`。

```bash
python tools/check_contracts.py --strict-refs
```

## reference_index.py

为超过 800 行的参考文件生成/校验 `## 目录`（含行号），让「先看目录再按 offset 读取」的规则可执行；已有目录的文件不修改。

```bash
python tools/reference_index.py            # 为缺失目录的大文件生成
python tools/reference_index.py --check    # CI：缺失即失败
python tools/reference_index.py --dry-run  # 只列出将处理的文件
```

## gen_reference_index.py

为每个技能生成 `references/INDEX.md`：一级 `.md` 文件的行数、首个标题与粗估 token，
以及子目录的 `.md` 文件数。生成物进 CI；不手改。

```bash
python tools/gen_reference_index.py
python tools/gen_reference_index.py --check
python tools/gen_reference_index.py --dry-run
```

## build_index.py

从 CVE YAML 生成 `skills/cve-triage/data/aig-vuln/cve-index.json`（含组件/版本/规则）；`--check` 用于 CI。

```bash
python tools/build_index.py
python tools/build_index.py --check
```

## query_cve（运行时脚本）

离线查询 CVE（零依赖，读 JSON 索引）。实现随技能安装：

```bash
python3 skills/cve-triage/scripts/query_cve.py --component 9router --version 0.5.0
python3 skills/cve-triage/scripts/query_cve.py --component openwebui --version 0.5.0 --json
python3 skills/cve-triage/scripts/query_cve.py --cve CVE-2025-55182
python3 skills/cve-triage/scripts/query_cve.py --list-components
```

## check_data.py

校验 2440 个 CVE YAML 可解析、组件内 CVE 唯一、`index.json` 计数一致、`cve-index.json` 内容最新、`THIRD_PARTY_NOTICES.md` 覆盖全部数据集。它复用同一遍解析完成索引内容比对，`make check` 因此不再单独运行 `build_index.py --check`（该命令仍可手动使用）。

```bash
python tools/check_data.py --check
```


## 测试

回归测试位于仓库根 `tests/`（与 `tools/` 分离），使用标准库 unittest：

```bash
python3 -m unittest discover -s tests -p "test_*.py" -v
```

单文件运行：`python3 tests/test_query_cve.py -v`。

仓库根提供统一入口（本地与 CI 共用）：

```bash
make test       # 全量单元测试
make coverage   # 覆盖率 + 门槛检查
make lint       # ruff
make check      # 生成物 / 契约 / 文档 / 索引 / 数据 / 入口一致性校验（6 条）
make budget     # 内容策展行数预算（夜间/手动）
```

## 常见误读

- `routing.generated.md` 的实际路径是 `skills/pentest-flow/references/routing.generated.md`（由 `meta/routing.yaml` 的 `output.file` 指定），不在 `meta/` 下。
- `android-pentest`、`ctf-crypto`、`exploitation` 等技能的正文是路由层，详细内容在 `skills/pentest-flow/references/_shared/`；它们没有本地 `references/` 目录是正常的，不是断链。

## 开发 / CI 依赖

- `tools/check_data.py`（P0 新增）需要 **PyYAML** 解析 CVE YAML；只在开发/CI 运行。
- 运行时脚本（技能内实现层与仓库 `check_skill_budget.py`）只用标准库，保持零依赖；默认入口 `kt.py` 同样是标准库实现。
