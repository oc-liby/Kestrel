# kt 优化执行报告

- 日期：2026-12-13
- 依据：主人「优化吧」及前几轮全面核查结论（批量建行、动词分层、next 默认一步、易用性四组）
- 起点：HEAD `0228cf1`（含系统性修复）
- 范围：只改 `kt` 门面、账本写入、安装入口、流程正文与命令表；**未动**授权体系（`constitution.md`）、证据标准与知识正文
- 交付：本地分阶段提交，不 push

## 0. 结果摘要

| 验收项 | 结果 |
|---|---|
| `make check`（6 条阻塞检查） | 6/6 PASS |
| 全量 unittest | 631 tests OK（优化前 555） |
| 覆盖率 | 84.8%（门槛 80，优化前 84.2%） |
| `make sync-check`（Claude Code + Codex） | 两端 PASS，26 个技能 |
| `make install` 可执行入口 | `~/.local/bin/kt` → 安装端 `pentest-flow/scripts/kt.py` |
| 命令单一源 | `meta/commands.yaml` 16 条，生成块一致 |
| 覆盖率门槛 | 只升不降（`.coveragerc` 未改） |

## 1. 批量建行：`kt test --from-json`

### 1.1 用法

```bash
kt test --from-json rows.json      # 文件
kt test --from-json -              # stdin
```

- 接受 JSON 数组、`{"items": [...]}`、单对象，或 JSONL（每行一条）。
- 每条字段：`row`（`new` 或 `#N`，缺省按 `new`）、`status`（必填）、`asset`、`port`、`service`、`endpoint`、`method`、`category`、`next`、`evidence`（字符串或字符串数组）、`note`、`skill`、`reopen`、`reason`、`resume`。
- 批量模式与单行参数互斥；`reopen`/`resume` 必须是布尔值；`skill="auto"` 与单行一致按类别推导。
- 上限 500 条；扫描导入仍走 `kt import`。

### 1.2 写入语义

- `record_test` 拆成 `_prepare_test`（锁外校验）+ `_apply_test_locked`（锁内状态机与事件构造）+ `record_test`（单条）。
- 新增 `record_tests`：同一把账本锁内顺序构造全部事件，只调用一次 `_append_payloads_unlocked` 与一次 `_commit_unlocked`；任一项失败整批不写，提交/渲染失败恢复整个事件流快照。
- 批内累计状态用 `events + 已构造事件` 重放；同一批第二项能看到第一项的新建行与状态变化。

### 1.3 设计核对发现并已修复的问题

| 问题 | 处置 |
|---|---|
| `replay_ledger` 按 seq 排序，无 seq 的新事件被排到最前，批内状态倒退 | `_event_order`：有 seq 按 seq，无 seq 的增量事件排最后 |
| 草稿事件可覆盖 `_append_payloads_unlocked` 的 `v/seq/ts/prev/via`，破坏哈希链与 via 度量 | 新增 `STAMP_FIELDS` 剥离；批量输入自带这些字段直接报错 |
| `stream_lock` 不可重入，锁内再取锁会死锁 | `record_tests` 锁内只做 `_read_events_unlocked`、纯内存构造、一次写入、一次提交、快照恢复；测试用 mock 锁函数断言无嵌套 |
| 同批多个 `row=new` 行号重复 | 每项后重放累计事件，行号连续（#1/#2/#3，next_id=4 有测试） |
| 覆盖用户已有的 `~/.local/bin/kt` | 只替换符号链接或本工具生成的 wrapper；其他普通文件拒绝覆盖并报错 |
| `kt test -h` 继承顶层分组帮助 | `KtArgumentParser` 只在 `prog == "kt"` 时追加分组表 |
| `kt check --stage skeleton` 被 argparse 拒绝，与 SKILL.md 不一致 | choices 增加 `skeleton`，补测试 |

### 1.4 测试

批量成功（行号、事件顺序、`via=kt`、pending）、JSONL/stdin、`items` 包装、部分失败整体回滚（不存在/已有事件流/空文件）、批内引用新建行、批内重开、冻结拒绝、盖章字段拒绝、非布尔 reopen、evidence 类型错误、上限、无嵌套取锁、提交失败恢复、重试只写一次、单行行为不变。

## 2. 动词分层与精简

- `kt --help` 分两组显示，解析行为与动词集合不变：
  - 日常：`new` `next` `test` `skill` `end` `check`
  - 进阶：`pause` `resume` `set-skill` `import` `plan` `focus` `manifest` `audit`
- `kt skill` 合并补旧行模式：`kt skill --set-row <#N> --skill <技能>`；`kt set-skill` 保留为兼容别名。两种模式参数严格互斥（`--set-row` 与 `--signal` 互斥；加载模式拒绝 `--skill`）。
- `meta/commands.yaml` 新增「批量写结果」条目，skill/set-skill 条目同步；`tools/gen_router.py` 重新生成 SKILL.md 命令块与路由生成物。

## 3. `kt next` 成为默认一步

- SKILL.md「挖掘循环」第 1 步明确「每轮开始先 `kt next`（只读；无待测项退出码 1）」；「账本工作台」与「用户说继续」同步呼应。
- `kt test`（单行与批量）文本模式在写入前打印：
  `下一步仍待测：N 项（写入前计数；写完用 kt next 查看）`
  `--json` 不打印；重试只打印一次；测试锁定数字与次数。
- 批量文本模式逐项输出行号/状态/警告/证据，末尾打印待测数。

## 4. 易用性

### 4.1 `make install` 生成 `~/.local/bin/kt`

- `tools/install_skills.py` 安装后从第一个含 `pentest-flow` 的目标创建入口：symlink 优先，失败退化为 `sh` wrapper；目标 `kt.py` 补可执行位。
- 幂等；`--bin-dir` 自定义目录，`--no-bin` 跳过；入口生成失败返回非零。
- 不覆盖非 Kestrel 的同名文件。
- README 补 PATH 说明；`tools/README.md` 补入口说明。

### 4.2 多 `Work/OC-*` 自动选择

- `resolve_work` 多个候选时选「最近活动」目录，活动时间取目录本身、`plan.md`、`evidence/ledger.jsonl` 三者的最大 mtime（仅目录 mtime 会漏掉编辑 plan/追加账本）。
- 选择结果打印到 stderr；stdout 的 `--json` 保持纯 JSON。
- 显式 `--work` 行为不变；无目录仍报错。

### 4.3 事件时间分布观察项

- `ledger.audit_time_distribution`：只统计记录型入口事件（`ENTRY_EVENT_KINDS` 去掉 `freeze`/`unfreeze`，排除 bootstrap 与不可解析 ts）。
- 命中条件：样本 ≥10、时间跨度 ≥30 分钟、≥80% 事件落在最后 10% 时长内；离群 ts 按中位数 90 天窗口剔除。命中输出 `WARN ledger.time.burst`，不阻塞。
- 接入：`kt check --stage end`、`kt end`、`kt audit --stage end`、`ledger deliver`（含 `ledger-report.md`）。观察项放在 warnings 最前，避免被文本输出前 20 条截断。
- 结构检查复用 `build_context` 已解析的事件流，不二次读取：事件流损坏时仍输出 `ledger.stream.parse` FAIL，不会整体退化为 error payload。
- 30 分钟最小跨度与 90 天离群窗口是防误报阈值（批量同秒写入、时钟异常/手工编辑 JSONL），已在测试中固定。

## 5. 验收命令与结果

```text
make check        # 6 项全 PASS（含入口一致性 16 条命令）
make test         # 631 tests OK
make coverage     # TOTAL 84.8%（门槛 80）
make install      # 26 个技能 → Claude Code / Codex；~/.local/bin/kt
make sync-check   # 两端 PASS
```

新增测试覆盖批量、帮助分组、skill 合并、安装入口、工作目录选择、时间分布与审计/交付接入、损坏事件流回归、提示数字与重试次数。

## 6. 未做项与边界

- 未改授权体系、证据标准、知识正文；未新增 `artifact-contract.yaml` 规则（时间分布作为 kt check 计算项接入，避免契约与生成物扩散）。
- 批量上限 500；更大规模扫描导入仍用 `kt import`。
- `kt skill --set-row` 与 `kt set-skill` 双入口并存，前者为推荐用法。
- pentest-flow 版本从 0.2.0 升至 0.3.0，安装清单与两端同步。
- 工具链既有行为：`gen_router.py` 先计算技能成本、后写回 SKILL.md，改动 SKILL.md 行数时需要运行两次才能收敛；本次未改生成器。
- 工作区原有的 `analysis/systemic-review-2026-12-13.md` 未提交改动不属于本次范围，未纳入提交。
