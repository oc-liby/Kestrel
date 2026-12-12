# Kestrel 系统性修复执行报告

- 日期：2026-12-13
- 依据：`analysis/systemic-review-2026-12-13.md`（S1–S8、机制 A–D、优先级 P0–P3）
- 范围：入口替换、单一命令源、采纳度量、安装与演进机制；**未动**授权体系（`constitution.md`）、证据标准与知识正文
- 起点：HEAD `380cc7d`；本次分阶段本地提交，不 push

## 0. 结果摘要

| 验收项 | 结果 |
|---|---|
| `make check`（6 条阻塞检查） | 全 PASS |
| 全量 unittest | 555 tests OK（修复前 518） |
| 覆盖率 | 84.2%（门槛 80，修复前基线 83.9%） |
| `make sync-check`（Claude Code + Codex） | 两端 PASS，26 个技能 |
| 入口回放 | 首条入口事件 `skill_load via=kt`；`via=kt` 占比 100% |
| 默认语境 legacy 命令 | 0 条（`tools/check_entry_consistency.py` PASS；仅「高级/排查入口」段保留） |

结论：流程正文的默认动作已全部改为 `kt` 形式；`kt` 覆盖从新建到交付的完整闭包，错误与兜底不再回流底层；命令源、采纳度量、安装同步与提交清单四层机制已建立并有测试/CI 门禁。

## 1. P0：入口替换与闭包

### 1.1 流程正文命令替换（S1、S6）

`skills/pentest-flow/SKILL.md` 的默认动作全部改为 kt：

| 原位置/动作 | 原命令 | 现命令 |
|---|---|---|
| 编辑纪律 | `plan_edit.py` / `ledger.py add` / `import_scan.py --append` / `ledger.py skill` | `kt plan` / `kt test` / `kt import --append` / `kt skill` |
| 结束检查（产物节） | `check_artifacts.py` | `kt check --stage end` |
| 新目标 | `new_engagement.py`、`check_artifacts.py --stage skeleton` | `kt new`、`kt check --stage skeleton` |
| 已有目录/续战 | `check_artifacts.py --stage active`、`plan_edit` | `kt check --stage active`、`kt plan` |
| 技能加载纪律/门禁 | `ledger.py skill` | `kt skill` |
| 资产基线 | `import_scan.py --append` | `kt import --input ... --append` |
| 账本工作台 | `ledger.py focus/start/result/pause/resume/add/skill/set-skill` | `kt focus` / `kt test` / `kt pause` / `kt resume` / `kt set-skill` |
| 审计与交付 | `ledger.py audit/deliver`、`check_artifacts.py --stage end` | `kt audit` / `kt end --deliver [--freeze]` / `kt check --stage end` |
| 并行 | `import_scan.py --append` | `kt import --append` |
| 结束检查表 | `check_artifacts.py`、`evidence_manifest.py` | `kt check --stage end`、`kt manifest` |

原始底层命令集中保留在文末「高级/排查入口」小节，标题带「高级」「排查」，检查器据此豁免。

### 1.2 kt 闭包（S2、S8）

`kt.py` 从 5 个动词扩展到 14 个，覆盖流程全部强制动作：

- 新增：`skill`、`set-skill`、`pause`、`resume`、`import`、`plan`、`focus`、`manifest`、`audit`；
- `test` 新增 `--reopen --reason`（已结论行重开）与 `--resume`（暂停行恢复后写结果）；
- `end` 新增 `--freeze`，补全交付链路；
- 错误提示与兜底命令全部改为 kt 形式（`kt test --reopen`、`kt resume`、`kt skill`），不再打印 `ledger.py`；
- `record_test` 在账本锁内一次完成「重开/恢复 → 开始 → 结果」，失败整体回滚；
- `import_scan.py`、`plan_edit.py`、`evidence_manifest.py` 的 `main` 支持传入 `argv`，供 kt 复用实现层。

### 1.3 references 同步

`references/flow.md`、`tooling.md`、`end-checklist.md`、`execution-graph.md`、`README.md`、`tools/README.md`、`templates/plan.md` 的默认动作已同步；实现层脚本清单放入带「实现层」「排查」标记的小节。

## 2. P1：单一命令源与采纳度量

### 2.1 单一命令源（S1、S3）

- 新增 `meta/commands.yaml`：15 条「动作 → kt 命令」映射，含 `verb`、`summary`、`replaces`；`legacy` 段登记 6 个底层脚本；`diagnostics` 段登记 `skill_gap.py` / `ready_frontier.py`。
- `tools/gen_router.py` 新增命令块生成：从 `commands.yaml` 渲染 `SKILL.md` 的 `<!-- BEGIN/END GENERATED COMMANDS -->` 块；`--check` 覆盖。
- 新增 `tools/check_entry_consistency.py` 并接入 `make check`：
  - 默认语境出现 legacy 脚本命令 → FAIL；
  - 出现未注册的 `kt` 动词 → FAIL；
  - `SKILL.md` 命令块与 `commands.yaml` 不一致 → FAIL；
  - 标题含「高级/排查/实现层/底层/legacy/诊断」的小节豁免。
- 新增 `tests/test_entry_consistency.py`：证明流程正文的 kt 动词全部来自 `commands.yaml`，生成块与源一致，默认语境/豁免语境/未知动词的判据可测。

### 2.2 采纳度量（S5）

- 事件流写入统一在 `_append_payloads_unlocked` 盖章 `via`：`kt` / `ledger` / `import_scan` / `bootstrap`。旧事件无字段时按 `legacy` 统计，不计入 kt。
- `ledger.entry_via_stats()` 统计入口事件（row/status/pause/resume/skill_load/skill_set/freeze/unfreeze），bootstrap 迁移不计入。
- `meta/artifact-contract.yaml` 新增规则 `ledger.entry.via`（detector `ledger_entry_via`）：入口事件 ≥5 且 kt 占比 <80% 时 WARN，不阻塞；`kt check` 与 `kt end` 都生效。
- `kt audit` 文本与 `ledger.py audit --json` 增加「入口使用（via）」表；`deliver` 生成的 `ledger-report.md` 增加同名小节。
- 新增回放测试 `tests/test_entry_flow_replay.py`：`kt new → kt skill → kt import → kt test`，断言首条入口事件为 `skill_load via=kt`、占比 100%。

## 3. P2：安装与演进机制

### 3.1 安装与同步（S4）

- 新增 `tools/install_skills.py`：
  - `install`：镜像同步 26 个技能到 `~/.claude/skills` 与 `~/.codex/skills`（默认只这两端），写 `install-manifest.json`（技能、version、sha256、文件数）；
  - `check`：仓库清单过期、目标端缺清单/缺技能/多技能/版本漂移/实际内容漂移均非零退出；默认目标不存在时 SKIP（CI 无客户端目录），显式 `--target` 不存在时 FAIL。
- `Makefile` 新增 `make install` 与 `make sync-check`；`make check` 增加入口一致性检查（6 条）。
- `README.md` 安装说明改为 `make install` + `make sync-check`，并提示「运行中的会话需要新会话生效」。
- 新增 `tests/test_install_skills.py`：哈希忽略缓存、安装后校验通过、篡改/缺清单/缺目标失败、仓库清单时效。

### 3.2 版本与提交清单（S3、S7）

- `pentest-flow` frontmatter version 从 `0.1.0` 升到 `0.2.0`；manifest 记录 version + `content_sha256`。
- `install` 时若内容哈希变化但 version 未变，打印 WARN（不阻塞），把「版本策略」变成可见提醒。
- 新增 `CONTRIBUTING.md`：入口变更六步清单（commands.yaml → 生成 → legacy 降级 → 提交映射 → make install → 验收）；同一清单写入 `Makefile` 注释。
- `kt new` 输出当前技能版本，让版本在首次会话可见。

## 4. 举一反三：修复过程中发现的同类问题

1. **生成命令块的竖线转义**：`kt test <#N|new>` 等命令含 `|`，直接渲染会拆坏 Markdown 表格；生成器统一转义 `\|`。
2. **import_scan 的环境变量泄漏**：`main` 设置的 `KESTREL_VIA` 未恢复，同进程后续写入会被误标为 `import_scan`；改为 try/finally 恢复，并新增 via 回归测试。
3. **bootstrap 事件污染采纳率**：旧表迁移事件原本计入入口统计，会无端拉低 kt 占比；`entry_via_stats` 显式跳过 `bootstrap`。
4. **plan 模板仍教旧命令**：`templates/plan.md` 的「验证工具」由 `gen_artifacts.py` 硬编码生成，改为 `kt check --stage end` 并重新生成。
5. **执行图文档残留**：`execution-graph.md` 的汇合规则仍写 `import_scan.py`，改为 `kt import --append`。
6. **tools/README 的运行时实现段**：补默认入口 kt 示例，并把实现层小节改为可豁免的「实现层（排查用）」。
7. **README 关键节点与产物说明**：账本工作台、`workbench.md` 的生成者改为 kt。
8. **规则矩阵缺 mutator**：新增 `ledger.entry.via` 规则后，`test_every_rule_has_hit_and_silent_case` 要求每个 detector 有命中用例；补充 mutator 与阈值边界测试（80% 静默、低于才报、小样本静默）。
9. **工作台/启动门的补技能提示**：`require_skill_loaded` 与 `record_test` 的 WARN 仍指向 `ledger.py skill`，统一改为 `kt skill`。
10. **plan_edit 拒绝消息**：仍教 `ledger.py add/skill`，改为 `kt test / kt skill / kt import`。
11. **check_artifacts 的修复提示**：`RULE_HINTS` 中 6 条指向底层脚本，改为 kt 命令。
12. **安装清单可重复性**：清单不含时间戳、排除 `__pycache__`/`.pyc`，同一内容重复生成字节级一致（测试覆盖）。

## 5. 验收明细

### 5.1 命令与文档

```text
$ python3 tools/check_entry_consistency.py
PASS: 默认动作全部来自 meta/commands.yaml（15 条命令）

$ grep -n "new_engagement\|ledger\.py\|import_scan\|check_artifacts\|plan_edit\|evidence_manifest" skills/pentest-flow/SKILL.md
339-342（仅「## 高级/排查入口」小节）
```

### 5.2 检查与测试

```text
$ make check
gen_router --check        PASS
gen_graph --check         PASS
gen_artifacts --check     PASS
check_contracts --strict  PASS（26 skills）
check_data                PASS（2440 YAML）
check_entry_consistency   PASS（15 条命令）

$ python3 -m unittest discover -s tests -p "test_*.py"
Ran 555 tests ... OK

$ make coverage
TOTAL 84.2%（fail_under=80）
```

### 5.3 安装

```text
$ make sync-check
PASS: /root/.claude/skills
PASS: /root/.codex/skills
PASS: 仓库与目标端一致（26 个技能）
```

### 5.4 回放

`tests/test_entry_flow_replay.py` 的新会话回放：

- 首调用 `kt new`，事件流尚未创建（不存在预写）；
- `kt skill` ×2、`kt import --append`、`kt test`；
- 入口事件统计：`{"kt": N}`，`ratio = 1.0`；首条入口事件 `kind=skill_load, via=kt`。

## 6. 未做项与边界

- **未真实开战**：行为验收用脚本化回放证明路径已建立；报告要求的「首调用证据」在回放中可复现，但不替代下一次实战观察。
- **未动授权体系**：`constitution.md`、L* 分级、证据标准、知识正文未修改。
- **未升级其他 25 个技能版本**：其内容未变，manifest 哈希与 version 保持；下次内容变化时 install 会提示版本未更新。
- **旧交战的 via 历史**：升级前事件没有 `via`，统计为 `legacy`；`kt check` 可能给出低占比 WARN（不阻塞），已在 SKILL.md 说明按历史处理。
- **解冻/事件流修复仍在排查层**：`unfreeze`、`repair`、`render` 未收进 kt；它们不是日常流程动作。
- **kt 调用路径仍长**：本轮解决动词闭包与错误回流，但没有把 `kt` 安装进 PATH 或生成 shell alias（S8 的调用成本项）；首次调用仍需完整脚本路径。`kt --help` 已覆盖全部动词，可复制。
- **运行中会话不自动重读**：只提供「新会话生效」提示与 `kt new` 的版本输出；没有版本握手协议，已注入的正文会保持到压缩/交接。
- **DSH/OpenCode 安装**：按既有边界，`make install` 默认只同步 Claude Code 与 Codex；其他客户端用 `--target` 显式指定。
- **提交**：分阶段本地提交，未 push。
