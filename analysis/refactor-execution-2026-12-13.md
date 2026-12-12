# Kestrel 重构执行报告

- 执行日期：2026-12-13
- 基线：`pre-refactor-2026-12-13`（= `092a0f4`）
- 代码 HEAD：`01f0721`（本地 master，未 push；其后仅报告同步提交）
- 范围：治理层与工具链；授权体系（`constitution.md` / `roe.yaml` / L0–L4）、证据标准、知识正文未改
- 依据：`analysis/iteration-review-2026-12-13.md`、`analysis/refactor-assessment-2026-12-13.md`，并经六路只读审计对抗复核

---

## 0. 结论：方向对不对、冗余有多少

**方向：治理方向有价值，但主次颠倒。** 最近 18 个提交的 +9064 行里，技能知识增量约为 0；新增主要是流程、门禁、生成器、检查器与测试。行级账本、证据纪律、规则引擎是资产；事件流/冻结/审计/就绪前沿/技能缺口被做成默认强制流程后，脚本调用与失败面超过了它们防漏的收益。

**冗余：按新增行宽口径约 55%，按高风险口径集中在 6 处**：4 份 Markdown 表解析、2 份 frontmatter 解析、3 套证据/哈希、4 条账本读取路径、6 层路由表达、检查器 540 行死路径。机械生成物（契约 JSON/schema/模板）不是冗余，不能删。

**本次重构的取舍**：保留授权、行级账本、证据标准、57 条规则与 `_shared` 知识根；删除死路径与重复实现；把 `skill_gap`/`ready_frontier` 降为可选诊断；把审计/冻结/报告收进 `deliver`；修掉「按文档做反而错」的语义漂移。没有把「表」升为唯一真相，也没有强制 27/29 个无事件流的真实交战迁移。

---

## 1. 提交序列

| 提交 | 内容 |
|---|---|
| `0a30198` | 阶段 0：保护网（编码链、真实模板端到端、七类强制信号） |
| `1363d47` | 阶段 1：8 类语义漂移；门禁改为生成块 |
| `13181f1` | 账本产品精简：pause、unfreeze、deliver、原子写与回滚 |
| `55f9db1` | 阶段 2：删 lint 死路径；统一表解析/frontmatter/证据入口 |
| `605085f` | 阶段 3：工具链与入口收敛，`make check` 10→5 |
| `2d936a9` | 知识层低风险：手工索引与行数漂移 |
| `e751a42` | 实例级门禁提示、ingest 回滚、文档同步 |
| `e55ff54` | 交付模式/文档检查测试、实例匹配硬化、执行报告 |
| `0f00ac1` | 删除不可达的 findings.hash.verify，规则矩阵 57/57 |
| `ef2e762` | manifest 忽略账本运行文件测试；覆盖率基线更新 |
| `82012cc` | 交接/复盘/执行图去掉强制诊断表述 |
| `9b22c0e` | shell 类别词边界硬化；合并检查器容忍无 skills 目录 |
| `a1680fc` | 报告同步到代码提交 |
| `aebff1d` | evidence 清单排除账本备份文件 |
| `775fb09` | 报告补 plan_edit 并发锁残留风险 |
| `fd0519d` | 报告补 confirm-end 授权边界说明 |
| `32024a6` | 报告记录未删手工索引的取舍 |
| `cf731e8` | 报告同步代码 HEAD 与提交表 |
| `39589ac` | 落实交付/证据评审的 7 条缺陷 |
| `2212e82` | 报告记录交付评审修复与冻结确认前提 |
| `f625aa9` | 审计拒绝旧事件把账本运行文件当证据 |
| `65eac54` | 补 --check-tmp 可见性与哈希入口拒绝账本文件测试 |
| `b9718c4` | env-map/attack-path 的 blocked 措辞兼容「尝试失败」 |
| `38b5518` | 报告同步测试数/覆盖率与提交表 |
| `0828484` | shell 判定支持英文 Command Execution 标题 |
| `81e7e65` | CI pip cache、shell 门禁口径、gen_router marker 门禁 |
| `62fcde3` | 覆盖 ingest_entries 渲染失败回滚 |
| `6153f71` | 报告记录工具链评审 4 条结论 |
| `01f0721` | 否定式 shell 标题、blocked 组合措辞、resume WIP、findings 证据、force workbench |
| `6a53a79` | 报告记录测试评审 5 条修复与最终覆盖率 |
| 本文件 | 最终收口：验收数字、第四路状态与提交表补全 |

合计 30 个提交（相对基线 tag）。阶段 4（CI 收敛）并入 `605085f`；阶段 3「拆大文件」按“优先删和合”原则跳过，未改变任何 CLI 入口。

---

## 2. 阶段 0：保护网

- 新增 `tests/test_encode.py`：13 种变换、链式顺序、wrap、CLI、未知变换。
- 新增 `tests/test_engagement_e2e.py`：`new_engagement` 真实模板 → skeleton/active/end CLI 全链路；JSON 输出；`ledger deliver --freeze`；`report.md` 拒绝。
- 补 k8s / ai / cve 三类强制技能信号测试（原只覆盖 4 类）。
- 补文档命令存在性、来源 ID、断链、实例门禁、暂停 WIP、unfreeze、deliver、原子回滚、证据越界测试。
- 基线数字：405 用例、覆盖率 81.0%、`make check` 10 条约 4.9 秒、0 tag。
- 打 tag `pre-refactor-2026-12-13`，所有后续阶段可整体回滚。

## 3. 阶段 1：修语义漂移

1. `SKILL.md` v2→v3（新建与续战两处）；契约权威改为运行时 `artifact-contract.json`，YAML 为唯一手写源。
2. 手写强制门禁改为 `gen_router` 生成块，`routing.yaml` 的 9 个 mandatory 自动进入 `SKILL.md`，消除 8 vs 9 漂移（缺 `intranet-pentest-advanced`）。
3. `ready_frontier` 的 manual 条件单列「待人工确认」，不再伪阻塞 `cleanup`；新增显式 `--confirm-end`（仅用户确认结束后使用）。
4. `shell_obtained` 改为账本/通道判定/findings 多来源；用词边界匹配，`source` 不再因含 `rce` 误报，`deserialization` 计入。
5. 空事件流与无流同义：`new_engagement` 不再预创建空 `ledger.jsonl`；`skill_gap` 空文件回退技能表，非空流但无 `skill_load` 时以事件流为准。
6. `--check-tmp` 抽为独立 WARN 扫描，输出不再被 `main` 过滤。
7. `requires`/`references_skills` 语义拆分：`requires` 只表示加载前置，引用白名单单列；`rapid-checklist` 不再要求先加载 6 个技能。
8. 删除零消费者的 `meta/skill.schema.json`；强制门禁生成物缺失时 fail-closed。

## 4. 阶段 1.5：账本产品精简

- `pause` 行用 `_paused` 投影标记，不占 WIP；暂停行必须 `resume` 后才能 `start`/`result`。
- 新增 `unfreeze --reason`；审计把「已解冻」记为 WARN，不再只有不可逆 `freeze`。
- 新增 `deliver [--freeze]`：结束审计 →（可选）冻结 → 报告，一次完成；审计 FAIL 时不生成报告。
- 事件流与 `plan.md` 改为临时文件 + `fsync` + `os.replace`；表渲染失败时回滚事件；`ingest_entries` 同样回滚。
- `SKILL.md` 把 audit/freeze/report 改为交付/交接模式，不再每轮强制。
- 调用面变化：逐行循环去掉每次 `ready_frontier`（改为高风险节点可选）；加载前 `skill_gap` 改为可选；结束阶段从 `audit + check_artifacts + freeze + report` 降为 `deliver [--freeze]` + `check_artifacts`。

## 5. 阶段 2：删死路径、统一入口

- 迁移 34 个旧 `lint` 用例到 `run_rules`，删除 `lint`/`lint_skeleton`/`check_v3_tables`/`check_env_map` 与死常量；`check_artifacts.py` 2283→1753 行（−530）。
- 补回旧路径独有语义：`has_k8s` 的权限账本「当前层」触发、env-map 空状态与 negative 证据、K8s 假设/权限表真实表头。
- 删除运行时不可达的 `findings.hash.verify` 规则（`--verify-hashes` 是独立入口），规则矩阵恢复 57/57 全量覆盖。
- 表解析统一到 `shared/md_table.py`（`check_artifacts`/`import_scan`/`plan_edit` 共用）；`escape_cell` 幂等，修复 `\|` 双重转义；`import_scan` 预览与账本同为 13 列。
- frontmatter 解析统一到 `tools/skill_meta.py`，保留两侧错误呈现与退出码。
- 证据/哈希统一到 `shared/evidence.py`：一个哈希实现、一种前缀格式（兼容裸 hex）、一个忽略清单；`evidence_manifest` 不再登记 `ledger.jsonl`/锁/报告；stamp/verify/manifest 全部走 `evidence/` 边界校验，拒绝 `..` 与绝对路径。
- 删除 `default_requires`、`groups`、`minimal_set`；`routing.generated.md` 增加 `references_skills` 列。
- workbench 移出默认骨架，只保留 `ledger focus --write` 一个生成路径。

## 6. 阶段 3：工具链与入口收敛

- 删除 4 个零自动化消费者的薄封装：`tools/ledger.py`、`ready_frontier.py`、`skill_gap.py`、`query_cve.py`；只保留有子进程测试的 `tools/check_artifacts.py`。
- `check_contracts --strict-refs` 吸收断链、SKILL 位置参数、`[Sxx]` 来源、TOC、references INDEX 五类检查，保留全量 `skills/**/*.md` 扫描，并把 `SKILL.md` 中 `references/...` 的断链纳入检查（原 `check_links` 会跳过）；提供 `--skip-*` 单独跳过。
- `check_skill_budget` 移出阻塞门禁，改为 `make budget` + 每周 CI 巡检；`[Sxx]` 仍在日常检查中。这是**有意的门禁降级**：行数预算属于内容策展，超限不会阻塞 push/PR；如果仍要把它当门禁，应加回 `make check` 或增加 push/PR job。
- 删除零执行的 `.pre-commit-config.yaml` 与依赖。
- `make check` 10→5 条：`gen_router`、`gen_graph`、`gen_artifacts`、`check_contracts`、`check_data`。
- CI：`lint`/`check` 只在 3.12；3.11 跑全量 test，3.12 由 coverage 跑测试（不再重复）；加 `concurrency`、`timeout-minutes`、pip cache。
- 覆盖率门槛 72→80（基线 83.9%，语句口径；omit 的三个脚本为 214 语句，计入后约 80.7%）。

## 7. 阶段 6：知识层低风险整理

- 三个手工分类索引：intranet 补 playbook 12；web 补 24/25；tools 索引未改动（其 04 重复是文件覆盖两类，不是坏链）。**未按原计划删除这三个索引**：审计发现它们被 11 个文件引用 30 次，且承担人工导航；删除会先产生断链。改为补齐缺漏，后续若要删应先用生成索引替代。
- 行数漂移：intranet 整合文件 2315→2466；k8s 手法库 808→826；`_shared/README` 同步。
- 重新生成受影响的 references INDEX；未删除任何知识正文、未合并 secknowledge 副本。

---

## 8. 验收结果

| 指标 | 重构前 | 重构后 |
|---|---:|---:|
| 单元测试 | 405 | 476 |
| 覆盖率（语句） | 81.0% | 83.9% |
| 覆盖率门槛 | 72 | 80 |
| `make check` 条数 | 10 | 5 |
| `make check` 耗时 | 约 4.9 s | 3.4–3.6 s |
| `make check` 结果 | PASS | PASS |
| `check_artifacts.py` | 2283 行 | 1753 行 |
| 运行时脚本合计 | 6106 行 | 5830 行（另 shared/evidence 90 行、exec_signal 82 行） |
| tools 脚本 | 17 个/2443 行 | 12 个/2328 行 |
| 相对基线 diff | — | 76 文件 +4164/−1943（代码净 −282，测试 +1052，报告 +1451） |
| 死路径 | lint 约 540 行 | 0 |
| 表解析实现 | 4 份 | 1 份（shared） |
| frontmatter 解析 | 2 份 | 1 份（skill_meta） |
| 证据/哈希实现 | 3 套/2 格式 | 1 套（兼容两种格式） |

复现命令：

```bash
cd /root/OC/Kestrel
make check
python3 -m unittest discover -s tests -p "test_*.py"
.venv/bin/coverage run -m unittest discover -s tests -p "test_*.py"
.venv/bin/coverage report
git diff --stat pre-refactor-2026-12-13..HEAD
```

**最终收口轮（2026-12-13，代码 HEAD `01f0721`）**：

- `make check`：exit 0，5 条命令，耗时 **3.4–3.6 s**。
- 全量 unittest：**476 用例，OK**，耗时约 7.0 s；连续 3 次全量通过（6.9–7.6 s）。
- coverage：**83.9%**（5403 语句 / 872 缺失），门槛 80 通过。
- git：**30 个提交**，76 文件，**+4164 / −1943**（代码净 −282，测试 +1052，报告 +1451）。

**真实 legacy 交战只读回放**（`/root/DSH/Work`，仅聚合计数，不引用目标内容）：
29 个目录全部可解析、0 崩溃；27 个 legacy、2 个事件流；`--stage active` 下
15 个 PASS、14 个 FAIL，共 33 条 fail、1887 条 warn。33 条 fail 中 29 条是
`structure.section.required`（历史产物缺契约章节），3 条 `findings.evidence.exists`、
1 条 `findings.confirmed.evidence`。结论：兼容层能解析历史产物，但**内容缺口仍会 FAIL**；
是否把 legacy 的 `structure.section.required` 降为 WARN 需要 owner 决策（降级会掩盖
真实的章节缺失，本次未擅自放宽）。

---

## 8.1 对抗评审与修复

重构完成后启动四路只读对抗评审（运行时、测试、工具链、证据边界），并要求每路给出可复现失败场景。三路在时限内返回结构化结论，共 16 条缺陷（15 条已修，1 条为有意门禁降级）；第四路（变异测试）未在时限内形成结构化结论，已按 owner 要求停止等待，其检查项（confirm-end 泛化、instance_gate 生成链、`--check-tmp`、ingest 回滚）已由测试评审覆盖，并已补齐对应回归测试。以下为三路已确认缺陷及修复：

1. **high｜`deliver --freeze` 用冻结前的陈旧 plan 生成报告**：freeze 会重排账本列，报告却用旧 plan 审计，产生假 `ledger.freeze.intact` FAIL。修复：冻结后重读 `plan.md`；补 10 列 legacy 账本端到端用例。
2. **medium｜`deliver --freeze` 不校验用户确认**：结束检查第 12 项为「待」也能冻结。修复：`append_freeze_event` 要求第 12 项 PASS；`freeze` 与 `deliver --freeze` 共用该检查。
3. **medium｜解冻→修改→再冻结后审计干净 PASS**：修复：`audit_freeze` 报告解冻历史与前后 freeze 的受保护 section 差异（WARN）。
4. **medium｜`new_engagement --force` 旧事件流复活/旧 freeze 锁死新交战**：修复：备份后清理活动 `ledger.jsonl`/`ledger.lock`/`ledger-report.md`/`manifest.json`。
5. **low｜旧 manifest 把账本运行文件报「已不存在」**：修复：差异比较忽略 `IGNORE_RELS` 与账本备份条目。
6. **low｜不同工具对「账本文件能否作证据」口径相反**：修复：`shared/evidence.is_ignored` 统一，ledger/check_artifacts/manifest 都明确拒绝。
7. **low｜findings 正文提到 RCE 就误判 shell**：修复：只取标题与状态/类别字段，补中文执行类关键词与否定词。

说明：`deliver` 只做账本审计，结构门禁仍由 `check_artifacts --stage end` 负责（已在 SKILL.md 写明），避免在 `ledger.py` 内反向依赖检查器。`freeze` 现在要求结束检查第 12 项 PASS；历史交战若没有这一行，需要先补结束检查再冻结。

工具链评审另发现 4 条，其中 3 条已修：

1. **blocker｜CI `cache: pip` 找不到依赖文件**：仓库只有 `requirements-dev.txt`，`actions/setup-python` 默认找 `requirements.txt`/`pyproject.toml`，所有 job 会在 Set up Python 阶段失败。修复：显式 `cache-dependency-path: requirements-dev.txt`。
2. **medium｜强制技能门禁只读账本 RCE 类别**：按文档用 findings+通道判定记录 shell 时，`post-exploitation` 不被要求加载，而 `ready_frontier` 认为已获得 shell。修复：shell 判定抽到 `shared/exec_signal.py`，`check_artifacts` 的强制技能、通道判定、`has_exec` 与 `ready_frontier` 共用多来源判定。
3. **low｜`gen_router` 缺 END 门禁 marker 时可被一次生成绕过**：修复：BEGIN/END 必须同时存在，且替换必须生效；补回归测试。
4. **medium｜行数预算不再是阻塞门禁**：这是有意降级（`make budget` + 每周巡检），非缺陷；若仍要阻塞，应加回 `make check` 或 push/PR job。`[Sxx]` 来源校验仍在日常阻塞门禁内。

测试/运行时评审另发现 5 条，全部修复：

1. **high｜否定式执行标题被当成 shell**：`SSRF（无命令执行）` / `no command execution` 会触发 `check_artifacts` 的 7 条结束 FAIL。修复：`shared/exec_signal` 增加「无/没有/失败/不可/不能/no/without」等否定短语；补 check_artifacts end 回归用例。
2. **medium｜blocked 组合措辞误判**：`已尝试 smbclient，未尝试分块传输` 被当成无尝试。修复：先剔除「未尝试…」分句再匹配正标记；补 env-map 组合用例。
3. **medium｜`resume` 绕过 WIP**：暂停释放名额后可恢复出 3 条活动 testing。修复：`cmd_resume` 与 `append_event_checked` 的 resume 分支复核 WIP；补 pause→start×2→resume 用例。
4. **low｜ledger 交付审计未拒绝账本运行文件作为 findings 证据**：`deliver PASS` 与 `check_artifacts FAIL` 冲突。修复：`audit_findings` 走 `is_ignored`；补用例。
5. **low｜`new_engagement --force` 残留旧 workbench**：重建后仍显示旧焦点。修复：备份后删除活动 workbench；补用例。

---

## 9. 未做项与残留风险

1. **实例级门禁只做提示，不自动阻塞。** `exploit_deliver`/`lateral_move` 的全局条件仍可能被单个 confirmed 假设/凭据满足；输出会标 `[本实例缺 confirmed 依据]`，但不会把该实例移出就绪集。彻底修复需要按端点/边 join 假设与权限账本，属于下一轮。
2. **`--confirm-end` 不是授权凭证。** 它只把 `user_confirmed_end` 的 manual 条件视为满足；是否真的已获用户确认仍由 agent 按 SKILL/宪法执行。不要把它当成自动放行清理的开关。
3. **per_port 动作不收敛。** `dir_bruteforce`/`cve_match` 没有可靠 `done_when`，会反复出现在就绪集；当前只作为可选诊断，不进入默认强制流程。
4. **legacy/table 与事件唯一写路径仍是双轨。** 读层兼容 v1/v2/历史列与带备注状态；写层仍只允许事件流写账本/技能表。没有把表改成可编辑（会破坏哈希链/审计），也没有强制无流交战迁移。
5. **Windows `msvcrt` 锁仍未实机验证；** CI 仅 Ubuntu。
6. **知识层重复未删除**：secknowledge 33 个副本、intranet 整合文件、Web 三套入口仍保留正文；只修了索引与行数，删除需逐篇确认独有内容。
7. **`check_skill_budget` 的行数预算不阻塞日常提交**，只在每周巡检；`[Sxx]` 已日常检查，行数漂移最多延迟一周发现。
8. **真实交战只做了只读回放，未做 before/after 命令数对比。** 29 个目录 0 崩溃，但 14 个在 active 阶段仍有 FAIL；实战命令数与失败率的变化需要在真实交战目录完整复测。
9. **`ready_frontier` 仍是可选诊断**，SKILL/README 已改为「高风险节点或不确定前置时运行」；如果后续决定整删，需同时删除执行图生成链与 43 个用例。
10. **`plan_edit` 与 `ledger` 仍不共享锁。** `ledger` 写事件流后会重写 `plan.md`，`plan_edit` 编辑非账本章节时不加同一把锁；并发写同一文件仍可能互相覆盖。当前实战是单 agent 串行，风险低，但多 agent 并行前应统一锁或让 `plan_edit` 走账本门面。

## 10. 后续建议（按收益）

1. 用一份真实 legacy 交战做只读回放，记录 `check_artifacts` 的 FAIL/WARN 变化与命令数，验证「兼容层」是否足够。
2. 若要进一步减脚本：把 `reference_index.py`/`gen_reference_index.py` 合为 `tools/references.py`（TOC+INDEX 双模式），并给 `build_index`/`check_data`/`check_skill_budget` 补最小测试后移出 omit。
3. 知识层按「独有内容清单」先并后删 secknowledge 副本；不要按目录数量做大合并。
4. 如果事件流只在交付模式使用，考虑把 `ledger.jsonl` 的创建/迁移也改成显式 `ledger init`，进一步消除空流歧义。
