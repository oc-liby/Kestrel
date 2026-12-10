# tools

仓库开发 / CI 工具，不随技能安装；交战运行时工具在 `skills/pentest-flow/scripts/`，随技能安装。

## check_artifacts.py（薄封装）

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

## skill_gap.py（薄封装）

运行时实现在 `skills/pentest-flow/scripts/skill_gap.py`。给定闭包信号或技能名，
对照 `routing.generated.json` 与 `Work/OC-<target>/plan.md` 计算缺哪些技能、
哪些数据前置未具备。只读，不修改产物。

```bash
python3 tools/skill_gap.py --signal web --work Work/OC-<target>
python3 tools/skill_gap.py --skill exploitation --work Work/OC-<target>
python3 tools/skill_gap.py --signal web --work Work/OC-<target> --json
```

退出码：`0` = 无缺口，`1` = 有缺口，`2` = 参数/文件错误。

## ledger.py（薄封装）

运行时实现在 `skills/pentest-flow/scripts/ledger.py`。账本工作台：行级技能门禁、
WIP/暂停控制、焦点与下一步。`evidence/ledger.jsonl` 事件流是唯一真相源；`plan.md` 的账本/技能表由重放生成。

```bash
python3 tools/ledger.py add --work Work/OC-<target> --asset ... --port ... \
  --endpoint ... --category auth_bypass
python3 tools/ledger.py start --work Work/OC-<target> --row '#1'
python3 tools/ledger.py pause --work Work/OC-<target> --row '#1' \
  --reason "..." --resume "..."
python3 tools/ledger.py result --work Work/OC-<target> --row '#1' \
  --status negative --evidence evidence/src/x.txt --note "..."
python3 tools/ledger.py skill --work Work/OC-<target> \
  --name web-pentest --signal "HTTP 响应"
python3 tools/ledger.py focus --work Work/OC-<target> --write
python3 tools/ledger.py next --work Work/OC-<target>
python3 tools/ledger.py render --work Work/OC-<target> --check
python3 tools/ledger.py import --work Work/OC-<target>
```

账本与技能加载由 `evidence/ledger.jsonl` 重放生成；`render --check` 检测表与事件流不一致。写入使用跨进程锁（`evidence/ledger.lock`）串行化；`repair` 诊断事件流，`repair --fix` 只截断文件末尾的单个坏行（先备份）。
`import` 用于把旧产物表初始化为事件流。

```bash
python3 tools/ledger.py audit --work Work/OC-<target> --stage active
python3 tools/ledger.py audit --work Work/OC-<target> --stage end --json
python3 tools/ledger.py report --work Work/OC-<target>
python3 tools/ledger.py freeze --work Work/OC-<target>
```

`audit` 检查 testing/untested 清零、技能加载时序、证据存在与哈希、事件哈希链、
freeze 完整性、孤儿证据、覆盖清单一致性、假设 testing、findings 证据；`report` 生成
`evidence/ledger-report.md`；`freeze` 在用户确认结束后冻结受保护章节，之后拒绝写账本。
退出码：`0` = 无 FAIL，`1` = 有 FAIL。

退出码：`0` = 成功，`1` = 校验拒绝，`2` = 参数/文件错误。

## ready_frontier.py（薄封装）

运行时实现在 `skills/pentest-flow/scripts/ready_frontier.py`。读取
`execution-graph.generated.json`、`plan.md`、`env-map.md` 与 `roe.yaml`，输出就绪/阻塞/
已完成动作、实例展开与速率分片。只读，不修改产物。

```bash
python3 tools/ready_frontier.py --work Work/OC-<target>
python3 tools/ready_frontier.py --work Work/OC-<target> --json
python3 tools/ready_frontier.py --work Work/OC-<target> --group per_endpoint
```

退出码：`0` = 有就绪动作，`1` = 无就绪动作，`2` = 参数/文件错误。
授权判定不在这里：`approval` 只标注「仍需宪法 §5 流程」。

## new_engagement.py

生成 `Work/OC-<target>/` 骨架。运行时实现在 `skills/pentest-flow/scripts/new_engagement.py`，随技能安装。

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

## plan_edit.py

按 `##` 章节更新 `plan.md` 的表格。运行时实现在 `skills/pentest-flow/scripts/plan_edit.py`，随技能安装。

```bash
python3 skills/pentest-flow/scripts/plan_edit.py append-row \
  --section "## 攻击面账本" --row "| 16 | ... |" --file Work/OC-<target>/plan.md
python3 skills/pentest-flow/scripts/plan_edit.py set-row \
  --section "## 结束检查" --key 5 --row "| 5 | ... | PASS |" --file Work/OC-<target>/plan.md
```

只操作章节内第一张表，保留原行尾；章节/表格/行不存在或 key 多义时退出 1。

## check_skill_budget.py

检查 `skills/ai-mcp-security` 与 `skills/post-exploitation` 新增参考文件的行数预算，并校验 `[Sxx]` 来源 ID 是否有断链。

```bash
python tools/check_skill_budget.py
```

退出码：`0` = PASS，`1` = 超预算或文件缺失。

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

校验 26 个技能 frontmatter 的必填字段、`entry` 唯一、`requires` 无环且指向存在、`consumes`/`produces` 词表与断链、`closure_seeds` 闭包非空、`minimal_set` 落在闭包内、`data_producers` 键值合法；跨技能直接引用按 `requires` 声明放行，其余在 `--strict-refs` 下 FAIL（CI 已启用）。分批落地时 `--lenient-graph` 可把断链降级为 WARN，CI 不使用。

```bash
python tools/check_contracts.py
python tools/check_contracts.py --strict-refs   # P2 后
```

## check_links.py

扫描 `skills/**/*.md` 中的相对 `.md` 引用（反引号与 Markdown 链接），输出断链；跳过 URL、通配符、产物名与外部示例。

```bash
python tools/check_links.py
```

## check_skill_args.py

检查 `skills/*/SKILL.md` 中的 shell 位置参数占位符（`$1`–`$9`、`$@`、`$ARGUMENTS` 及其 `${...}` 变体）。技能加载时这些写法会被用户传入的 args 替换，污染示例命令；`references/**` 按需读取，不检查。

```bash
python tools/check_skill_args.py
python tools/check_skill_args.py --json
```

命中时改写成等价且不含占位符的写法（如 `tr -s ' ' | cut -d' ' -f1-3`），或把含参数的示例移到 `references/`。仓库缺少 `skills/` 目录、或文件无法读取/不是 UTF-8 时同样以非零退出，错误项会出现在 `--json` 的 `issues` 中（`kind` 为 `root`/`io`/`decode`）。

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

## query_cve.py

离线查询 CVE（零依赖，读 JSON 索引）。技能内实现在 `skills/cve-triage/scripts/query_cve.py`，仓库内 `tools/query_cve.py` 是薄封装。

```bash
python tools/query_cve.py --component 9router --version 0.5.0
python tools/query_cve.py --component openwebui --version 0.5.0 --json
python tools/query_cve.py --cve CVE-2025-55182
python tools/query_cve.py --list-components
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
make check      # 生成物 / 契约 / 链接 / 数据校验
```

## 常见误读

- `routing.generated.md` 的实际路径是 `skills/pentest-flow/references/routing.generated.md`（由 `meta/routing.yaml` 的 `output.file` 指定），不在 `meta/` 下。
- `android-pentest`、`ctf-crypto`、`exploitation` 等技能的正文是路由层，详细内容在 `skills/pentest-flow/references/_shared/`；它们没有本地 `references/` 目录是正常的，不是断链。

## 开发 / CI 依赖

- `tools/check_data.py`（P0 新增）需要 **PyYAML** 解析 CVE YAML；只在开发/CI 运行。
- 运行时脚本（技能内 `new_engagement.py`、`check_artifacts.py`、`plan_edit.py`，仓库 `check_skill_budget.py`）只用标准库，保持零依赖。