# Kestrel 全项目重构评估

- 评估日期：2026-12-13
- 评估范围：全仓库（110 个提交，HEAD `092a0f4`），不限于近期 diff；26 个技能、17 个 tools、21 个测试文件、4 份契约、359 个 references 文件。
- 方法：8 路并行只读审计（运行时账本、检查器/契约、工具/CI、路由/调度、技能知识、测试、全项目真相源、基线数字复核）＋ 高风险判定对抗验证 ＋ 主审一手复核（`grep -n`、`wc -l`、`git diff --numstat`、`make check`、`unittest discover`、只读 `--check` 命令）。
- 只读边界：未修改任何代码、契约、技能或测试；仅新增本报告。授权体系（`references/constitution.md`、`roe.yaml`、L0–L4）与证据标准不在重构范围内。
- 与既有评估的关系：`analysis/iteration-review-2026-12-13.md` 已评估最近 18 个提交（`4dde26e..092a0f4`，98 文件，+9064/−207）。本报告在其之上做全项目扩展与校验；**纠正了它的若干断言**（见附录 A），不复述其逐提交分析。
- 限制：`/root/OC` 下没有 `Work/OC-*`；环境 `/root/DSH/Work` 有 29 个交战目录，本报告只做聚合采用率统计（§2.7），未逐条审计内容；Windows/WSL 并发锁未实机验证；知识层删除建议必须逐篇确认无独有内容，不能按文件数直接删。

**目录**：[0. 结论摘要](#0-结论摘要) · [1. 全项目全貌](#1-全项目全貌) · [2. 单一真相源审计](#2-单一真相源审计) · [3. 模块边界与脚本职责](#3-模块边界与脚本职责) · [4. 技能目录与知识资产](#4-技能目录与知识资产) · [5. 测试结构](#5-测试结构) · [6. 判定清单](#6-判定清单) · [7. 分阶段重构路线图](#7-分阶段重构路线图) · [8. 反例、风险与不确定性](#8-反例风险与不确定性) · [附录 A](#附录-a既有评估断言校验表) · [附录 B](#附录-b关键证据索引) · [附录 C](#附录-c审计覆盖与方法)

---

## 0. 结论摘要

**总判断：全项目的主要成本不是「代码行数多」，而是「同一事实有多份实现，且部分实现语义不同」。** 授权体系、行级账本模型、证据纪律和 6.4 万行技能知识是资产；真正的重构对象是治理层的真相源分裂、工具层的生成/检查双实现、检查器的 540 行死路径，以及知识层的三处集中副本。

**但真实交战数据给出了更重要的约束**：`/root/DSH/Work` 29 个交战目录中，24 个没有契约版本标记、27 个没有事件流、`workbench.md` 只有 2 个、`manifest.json`/`ledger-report.md` 为 0、65% 的账本列数不是契约的 10 列或渲染的 13 列、15.5% 的状态列带自由文本。**治理层并没有被实战普遍采纳；继续收紧门禁只会让 agent 与检查器互相对抗。** 因此第一优先级是「兼容与归一」，不是「统一到事件流」。

**两条轨道必须分开：**

- **轨道 A｜兼容与纯重构（不改外部行为）**：先把 legacy 的版本/列/状态归一，legacy 模式默认 WARN；再修漂移 → 迁测试并删死路径 → 统一解析/取证入口 → 拆大模块 → 收敛 CI。
- **轨道 B｜产品精简（改变行为，需 owner 决策）**：把 `skill_gap`/`ready_frontier` 从强制门禁降为可选诊断；把 `freeze`/`audit`/`report` 收进交付模式。**不要按基线把「表」升为唯一真相**——它与 `plan_edit` 禁写、整表重写、哈希链/时序审计冲突；但也**不要强制「事件唯一写路径」**——27/29 真实交战没有事件流。正确目标是**双模式**：legacy/table（默认可编辑、读层归一、事件可选）+ 新交战 opt-in event（事件唯一写路径、表投影、严格审计），两者共用一个 `read_state` 归并层。

**六个最高收益动作（按顺序）：**

1. **兼容与归一（新增第一优先）**：读层识别 v1/v2/v3、10/13/历史列数与「状态 + 自由文本」，legacy 默认 WARN；事件流 opt-in，不强制 27/29 无流交战迁移；`workbench`/`manifest`/`ledger-report` 移出默认流程。
2. **修 8 处语义漂移**：`SKILL.md` v2→v3、手写门禁补 `intranet-pentest-advanced`、`manual` 条件不再当 blocked、`shell_obtained` 多来源一致、空事件流统一按「无流」、`--check-tmp` 输出不再被过滤、`requires` 语义拆分、契约权威指向 `artifact-contract.json`。
3. **迁移并删除 `check_artifacts` 旧检查路径**：`lint`/`lint_skeleton`/`check_v3_tables`/`check_env_map` 合计 540 行/417 语句，仅 `--check-tmp` 可达且唯一独有输出被 `main` 丢弃；34 个测试用例锁住它（K8s/env-map/通道三组 22 个需先迁移，ArtifactFormatTest 12 个按价值保留/迁移）。**迁移时必须补 `has_k8s` 对权限账本「当前层」的触发**（旧 `check_v3_tables:214-223` 有、新 `condition_met:879-890` 没有），否则删除会丢语义。
4. **统一 4 个解析/读取入口**：Markdown 表解析 4→1（`shared/md_table.py`）；frontmatter 解析 2→1；账本读取抽共享 `read_state` 归并层（**保留**三态/纯函数接口，不统一成单一 `load_ledger_state`）；证据/哈希 3 套→1 套（统一 `sha256:` 格式与 `evidence/` 忽略清单）。
5. **拆两个大文件**：`check_artifacts.py` 2283 行按探测域拆同级模块并保留完整入口重导出（模块名避开 `ledger`）；`ledger.py` 1888 行先小步解耦 `skill_gap`，再拆 store/view/audit/CLI。
6. **收敛路由与门禁**：`SKILL.md` 只保留生成 marker 块 + 5 条硬依赖；`ready_frontier` 降级为可选诊断或整删（产品决策）；`skill_gap` 先解耦为共享库 + 可选静态闭包查询，不能按叶子脚本直接删。

**关键量化：**

| 指标 | 数值 | 说明 |
|---|---:|---|
| 仓库文件 / 代码契约测试行 | 3,136 / 16,738 | 排除 `.venv`/`.git`；含 tools、运行时脚本、契约、测试 |
| 技能知识 | 约 6.4 万行（Markdown 352 文件 64,165 行；references 下 md/yaml 合计 64,199 行） | 359 个 references 文件；其中 `_shared` 49 文件/10,950 行 |
| 安装体积 | 17 MB | cve-triage 11 MB（65%），2,440 个 CVE YAML |
| 技能 | 26 个 | SKILL.md 合计 3,486 行；19 个技能引用 `_shared` 共 200 次 |
| 测试 | 405 用例 / 6,357 行 / 7.3–8.5 秒 | 全量通过；治理层与实战资产约 49:51 |
| 覆盖率 | 既有 `.coverage` 快照 81.0%（2026-12-11），门槛 72；未在本次只读中重跑 | omit 了 388 行无单测脚本；计入后约 75.6% |
| `make check` | 10 条 / 5.6–6.7 秒 | `check_data` 占 74% |
| 检查器 | 2,283 行 / 58 规则 / 47 detector | 旧路径 540 行/417 语句 |
| 账本 | 1,888 行 / 15 子命令 / 45 参数 | 4 条账本读取路径、2 份事件解析、3 套空流语义 |
| 真相源 | 4–6 层表达 | 路由 6 份、账本 4 读、表解析 4 份、证据 3 套 |
| 真实交战抽样 | 29 个目录：24 无版本标记、27 无事件流、workbench 2、manifest/report 0 | §2.7；治理层未普及，兼容优先 |

---

## 1. 全项目全貌

### 1.1 资产构成

Kestrel 不是单一程序，而是四类资产叠在一起：

| 层 | 位置 | 规模 | 作用 |
|---|---|---|---|
| 契约层 | `meta/*.yaml`、`meta/skill.schema.json` | 768 行 | 产物结构、路由、执行图、frontmatter 约束 |
| 构建/检查层 | `tools/*.py` | 2,443 行 / 17 个脚本 | 生成器、检查器、薄封装、数据索引 |
| 运行时层 | `skills/pentest-flow/scripts/`、`skills/cve-triage/scripts/`、`skills/ai-mcp-security/scripts/` | 6,384 + 786 行 | 账本、检查器、扫描导入、技能缺口、就绪前沿 |
| 提示词/知识层 | 26 个 `SKILL.md`、359 个 references、2,628 个 data 文件 | 3,486 + 64,199 行、17 MB | 入口卡、共享知识、CVE/指纹数据 |

测试（6,357 行）横跨四层，按被测模块平铺 21 个文件。

### 1.2 分层与依赖方向

```text
meta/*.yaml  ──生成──▶  references/*.generated.{json,md}  ──读取──▶  运行时脚本
     │                         │                                      │
     │                         └── templates / INDEX.md ◀──gen_*──────┘
     │
     └── check_contracts / gen_* / check_data（构建期）

SKILL.md（运行时提示词）──指向──▶ generated 表 / references / 脚本
README（人类教程）──描述──▶ 工作流与产物（不是规范源）
```

**现状基本方向是对的**：`meta/artifact-contract.yaml` 是唯一手写契约源，`gen_artifacts` 生成 JSON/MD/模板/checklist；`routing.yaml` + frontmatter 生成路由表；`execution-graph.yaml` 生成执行图 JSON/MD。生成物由 `--check` 保证与源一致，`gen_artifacts --check`、`gen_router --check`、`gen_graph --check`、`gen_reference_index --check` 均 PASS。

**但运行时层存在倒置依赖**：`ledger.py` 把 `skill_gap.py` 当作通用工具层（`read_text`/`parse_table`/`cell`/`column`/`compute`），而 `check_artifacts`/`import_scan` 又依赖 `ledger`，形成「账本核心 → 调度门禁 → shared」的链。`skill_gap` 因此不是可删叶子，而是账本、扫描导入、结束检查的共同依赖。

### 1.3 健康且应保留的部分

1. **授权体系**：`references/constitution.md`、`roe.yaml`、L0–L4 逐次授权——冻结，不动。
2. **行级账本模型**：`## 攻击面账本` 的列、7 状态、每行技能/证据/下一步；`ledger.py:65-75` 的 10 条合法迁移。实战价值最高。
3. **证据纪律**：真实文件、原始响应、第二种独立信号、`confirmed` 不可伪造；哈希链/冻结是可选交付能力，不应删除语义。
4. **规则引擎**：`run_rules` + 58 条契约规则 + 47 个 detector；`test_rule_matrix.py` 覆盖 57/58 条规则，是重构时的保护网。
5. **共享知识根**：`skills/pentest-flow/references/_shared/` 49 文件/10,950 行，11 个域，19 个技能引用 200 次；`SKILL.md` 入口卡 + `_shared` 正文是合理的 hub-and-spoke 结构。
6. **实用检查器**：`check_skill_args`（防 harness 替换 `$1/$@`）、`check_links`（0 断链）、`check_data`（2,440 CVE YAML 完整性）、`check_contracts` 的图/环/跨技能引用校验。
7. **薄封装模式本身**：`tools/check_artifacts.py` 等用 `runpy` 转发到技能内实现，避免双实现；问题只是 4/5 个封装没有自动化消费者（见 §3.3）。

### 1.4 重构 vs 精简：两条轨道

**在两条轨道之前，先做「轨道 0：兼容与归一」**：读层识别 v1/v2/v3、10/13/历史列数与「状态 + 自由文本」；legacy 模式默认 WARN；事件流 opt-in；workbench/manifest/ledger-report 移出默认流程。它改变默认行为（legacy 不再 FAIL），需要 owner 确认，但这是 29 个真实交战（93% legacy、93% 无事件流）的现实要求。

| 维度 | 轨道 A：纯重构 | 轨道 B：产品精简 |
|---|---|---|
| 外部行为 | 不变 | 改变（命令、门禁、默认流程） |
| 典型动作 | 删死代码、统一解析、拆模块、修漂移、CI 收敛 | 门禁降为可选、账本交付模式、删除执行图运行时 |
| 风险 | 低–中；可逐文件回滚 | 中–高；影响 README 承诺与实战节奏 |
| 需要谁决策 | 维护者 | owner（产品取舍） |
| 本报告建议 | 先做，全部纳入 | 后做，逐项确认 |

基线把两类混在一起（例如「删除运行时调度门禁」既是重构也是产品变更）。分开后，测试锁定面、回滚点和验收标准都会清晰很多。

---

## 2. 单一真相源审计

### 2.1 三层真相模型

不是所有重复都同等有害。建议把仓库中的「真相」分成四类：

| 类型 | 例子 | 漂移风险 | 处置 |
|---|---|---|---|
| **规范源**（唯一手写） | `meta/*.yaml`、`constitution.md`、`roe.yaml` | 低（应唯一） | 只保留一份，其余引用 |
| **机械生成物** | `artifact-contract.json`、`routing.generated.*`、模板、INDEX | 低（`--check` 同步） | 允许存在；必须随技能分发；减少数量而非禁止 |
| **运行时提示词** | `SKILL.md` 的硬门禁、5 条硬依赖、交接规则 | 中（人手改） | 只保留「不能跳过」的 guardrail；细节指向生成物；加一致性测试 |
| **人类文档** | `README.md`、`tools/README.md` | 中（易过期） | 教程定位；命令示例用测试校验；不承担规范 |

基线把「生成物」和「手写重复」都算成「多处表达」，导致对契约层过度批评、对真正的手写漂移估计不足。复核后的结论是：**契约三件套（YAML → JSON/schema.md/模板）是机械同步，不是三份手写真相源；真正的契约漂移在 `SKILL.md` 的 v2 文本。**

### 2.2 全项目真相矩阵

| 事实 | 现有表达/实现 | 实际消费者 | 权威建议 | 主要风险 |
|---|---|---|---|---|
| 产物结构/状态枚举 | `artifact-contract.yaml`（449 行）；`artifact-contract.json`（1,311 行）；`artifact-schema.md`（217 行，生成）；`check_artifacts.py:34-72` 常量 | 检查器读 JSON；`plan_edit`/`ledger` 读 JSON；agent 读 schema.md | YAML 为源，JSON 为运行时；schema.md 补全枚举 | `SKILL.md:30` 把 schema.md 称「唯一权威」，但它不渲染类别枚举 |
| 账本状态 | 事件流 `evidence/ledger.jsonl`；`plan.md` 表；`check_artifacts` 重放 + `status_absent` 读表；`ready_frontier` 只读表；`skill_gap` 只读事件；`import_scan` 预览读表 | 5 个脚本 | 抽共享状态归并层（`read_state` 返回 events/rows/source/error），各消费者保留三态语义；`ready_frontier` 加表/事件一致性前置 | 4 条读取路径；空流/损坏流/缺 plan 三态；append/render 非原子 |
| 技能加载状态 | `skill_load` 事件；`## 技能加载` 表；`skill_gap` 事件优先；`check_artifacts` 读表 | 3 个脚本 | 同一条读取入口；空流视同无流 | 新交战空 `ledger.jsonl` 让 `skill_gap` 忽略技能表 |
| 路由/强制门禁 | `routing.yaml:8`（9 个）；26 个 frontmatter triggers；`routing.generated.md/json`；`SKILL.md:128-140`（8 个）；`check_artifacts.py:483-594` 硬编码信号；`skill_gap` 闭包 | 生成器、检查器、agent | `routing.yaml` + generated JSON/MD 三层；SKILL.md 只留生成块/指针 | 8 vs 9；check_artifacts 另一套触发时机；生成物缺失时 fail-open |
| 执行依赖/5 条硬依赖 | `execution-graph.yaml`（17 条件/13 动作）；generated JSON/MD；手写 `execution-graph.md`（4 条）；`SKILL.md:213-219`（5 条）；`ready_frontier` 实现 | `ready_frontier`、agent | 若保留：实例级条件 + 一份手写硬依赖；若删：5 条硬依赖保留在 `execution-graph.md` | YAML 只编码 3/5；manual 死锁；全局条件×实例展开跨目标放行 |
| `requires` 语义 | `skill.schema.json:29-34`：引用白名单，不表示加载前置；`routing.yaml:5`：默认前置；`gen_router.py:83-104`/`skill_gap.py:114-130`：闭包边 | 生成器、门禁 | 拆成 `references_skills`（白名单）与 `requires_load`（前置）或明确单一语义 | `rapid-checklist` 为引用 6 个技能而被要求先加载 7 个 |
| 证据存在/哈希 | `ledger.evidence_check`/`audit_evidence`（裸 hex）；`check_artifacts` 表规则/findings 规则/`stamp_hashes`/`verify_hashes`（`sha256:`）；`evidence_manifest`（`sha256:`，扫描全部 evidence） | 4 个脚本 | 一个 `shared/evidence.py`；统一格式与忽略清单 | 3 套实现、至少 4 个独立调用面、2 种格式；manifest 把 ledger 自身文件登记为证据 |
| 类别枚举/分类映射 | `artifact-contract.yaml` 的 `web_categories`(17)/`ledger_categories`(31)/`category_aliases`；`routing.yaml` 的 `category_skills`(31)；`check_artifacts` 常量；`ledger.normalize_category` | 检查器、账本 | 契约枚举为源；routing 只做映射；校验键集合相等 | 常量只在死路径；`category_skills` 键与枚举无双向校验 |
| 产物 ID/数据生产者 | `tools/_artifact_ids.py`（9 个）；`routing.yaml data_producers`（9 键）；frontmatter `produces` | `gen_router`/`check_contracts` | 从 `data_producers` 派生 ID 集合；校验与 `produces` 一致 | 新增产物只改一处不会报错；findings 有 12 个生产者却只记 1 个 |
| 结束检查项 | 契约 `end_check.item_names`；`end-checklist.md`；`templates/plan.md`；`check_artifacts.END_CHECK_ITEMS`（死路径） | 检查器/agent | 契约生成 checklist/模板；测试守住三方一致 | 模板/清单已被测试锁定；死常量随 lint 删除 |
| 索引/目录 | 20 个生成 `references/INDEX.md`；5 个手写 INDEX（3 个 ai 子目录 + 2 个 data）；3 个手工分类索引；`SKILL.md` 的 `## 目录` 指令 | agent | 生成嵌套/分域 INDEX；删手工分类索引；`## 目录` 只指大 reference | 生成 INDEX 几乎无消费者；手工索引已漂移（web 23/25、intranet 2315/2466、k8s 808/826） |
| 文档命令/版本 | `SKILL.md`、`tools/README`、`README` 与 argparse/契约版本 | agent/维护者 | CLI 是命令真相；文档示例加测试 | v2 回退指令；`plan_edit` 示例编辑禁区；`query_cve` 指向未安装路径；`ledger` 示例缺 `--work`/`--signal` |

### 2.3 基线 9 类重复的复核结果

| 基线断言 | 复核 | 修正/说明 |
|---|---|---|
| Markdown 表解析 4 份 | **成立（需限定范围）** | 仓库范围 4 份：`shared/md_table.py:11`、`check_artifacts.py:106`、`import_scan.py:174`、`plan_edit.py:98/159`。本轮新增运行时（`ledger`/`ready_frontier`/`skill_gap`）实际只用 `shared` 一份；另外 3 份在检查器/导入/编辑脚本。另有转义/列数不一致：`import_scan` 预览 10 列 vs 账本 13 列。 |
| 账本状态校验 3 套 | **partial** | 迁移表只有 1 张（`ledger.ALLOWED_TRANSITIONS`，`ledger.py:66-77`），被命令层、审计层、检查器三层复用；真正的重复是 4 条读取路径（`ledger`、`check_artifacts`、`ready_frontier`、`import_scan` 预览；`skill_gap` 双读）。 |
| 技能是否加载 4 处 | **成立** | `ledger.require_skill_loaded`、`check_artifacts.detect_ledger_skill_required`、`skill_gap.loaded_from_events`、`check_artifacts.detect_skill_mandatory_loaded`；另有空流三语义。 |
| 证据存在 5 处 | **成立** | `ledger.evidence_check`/`audit_evidence`、`check_artifacts` 表规则/findings 规则、`evidence_manifest.verify_findings`；哈希实现 3 份、格式 2 种。 |
| 账本读取 3 套语义 | **partial（数量成立，但不能统一为同义入口）** | 4–5 处读取各有语义：`check_artifacts` 需三态（无流/空流/有流）+ legacy/`ledger_source`；`import_scan` 预览是纯函数并容忍缺 `plan.md`；`skill_gap` 有流时读事件；`ready_frontier` 始终读表且无一致性前置。对抗验证 refuted 了「统一调 `load_ledger_state`」；应抽共享归并层并保留各接口语义。 |
| 路由 5 层 | **成立，偏低** | 实为 6 份：routing.yaml、frontmatter triggers、generated md、generated json、SKILL.md 手写、check_artifacts 硬编码信号；`skill_gap` 再算一次闭包。 |
| 执行图 3 处文字 + 1 处实现 | **成立且更严重** | 实际 17 条件/13 动作（基线说 10 个条件不准确）；5 条硬依赖只编码 3 条；`execution-graph.md:61` 说 manual 只显示，代码却判 blocked。 |
| 产物契约 3 处表达 | **部分不成立** | `artifact-schema.md` 是 `gen_artifacts` 生成物（首行 DO NOT EDIT，`--check` PASS），不是手写真相源；真实漂移在 `SKILL.md:30` 的权威指向与 v2 文本。 |
| frontmatter 解析 2 份 | **成立** | `gen_router.py:30-37` 与 `check_contracts.py:28-38` 逐字相同；`meta/skill.schema.json` 零消费者，且把 `produces` 写成 `provides`、缺 `consumes/produces`。 |

### 2.4 新发现的高危语义矛盾

这些不是「重复」，而是「同一事实在不同实现里结论相反」，应优先修：

1. **`requires` 一词三义**：schema 说是跨技能引用白名单（`meta/skill.schema.json:29-34`），`routing.yaml:5` 说是默认前置，`gen_router.closure`/`skill_gap.requires_closure` 当加载闭包用。后果：`rapid-checklist` 为引用 6 个技能而声明 `requires` 6 项，`skill_gap --skill rapid-checklist` 会要求先加载 7 个技能（约 7.2k tok）才能用 1.0k 的清单。
2. **空事件流三套语义**：`new_engagement.py:81` 创建空 `evidence/ledger.jsonl`；`ledger.load_ledger_state` 空流回退表；`check_artifacts.build_context` 空流视同无流；`skill_gap.loaded_from_events` 只要文件存在就返回 `[]`，不回退表。新交战按 SKILL.md 先跑 `skill_gap` 时，`## 技能加载` 表会被忽略。
3. **`manual` 条件死锁**：`execution-graph.md:61` 说 manual 条件只显示、不判定；`ready_frontier.py:216-217` 返回 `None`，`:467-476` 把 `None` 放进 blocked；`cleanup` 只依赖 `user_confirmed_end`（manual），因此永远不就绪；`tests/test_ready_frontier.py:142` 还把这一行为固化为预期。
4. **全局条件 × 实例展开**：条件值都是全局布尔（`ready_frontier.py:213-241`），`exploit_deliver`/`lateral_move` 却按未测端点/未测边逐实例展开（`:386-390`）。任一条假设 confirmed 会让所有未测端点的利用投递进入就绪集；任一条凭据 confirmed 会解锁所有未测边。
5. **`shell_obtained` 文档与实现不一致**：`execution-graph.md:40` 规定写入 findings + 通道判定；`execution-graph.yaml:20` 只在 `plan.md` 攻击面账本找 confirmed 的 RCE/webshell 类别（`ready_frontier.py:147-159`）。按文档记录 shell 后，`channel_decision`、`env_map_redraw`、`lateral_move` 仍全部 blocked。
6. **v2 回退创建 legacy 产物**：`SKILL.md:69/106` 仍教人写 `artifact_contract: 2`；`check_artifacts.py:383` 判 `declared < 3 and ledger_events is None` 为 legacy；契约/模板已是 v3。按 SKILL.md 回退新建的交战会被降级审计，按 SKILL.md 判据又会把 v3 存量误认成 v1。
7. **`--check-tmp` 的独有输出被丢弃**：`lint` 扫描 `/tmp` 较新文件时输出「临时目录有较新文件」（`check_artifacts.py:2052-2082`），`main` 只保留含「引用临时目录」的消息（`:2228-2233`），所以 `--check-tmp` 的独有功能永远不可见，只剩与 `detect_no_tmp_paths` 重复的检查。
8. **契约权威指向生成物**：`SKILL.md:30` 说以 `artifact-schema.md` 为准，但 schema.md 不渲染 `web_categories`/`ledger_categories`/`category_aliases`/`blocked_markers`（grep 命中 0），也未收录通道判定表列、env-map 元数据表、attack-path 最高控制权表；检查器实际读 `artifact-contract.json`，RoE 模板字段则硬编码在 `gen_artifacts.py:230-248`。
9. **append 事件与 render 表非原子**：`ledger.py:321-366` 先追加事件、再 `_commit_unlocked` 重写整表；两步之间失败或表被旧备份覆盖，会出现「事件已 confirmed、表仍 untested」，`ready_frontier` 会继续展开该行。
10. **强制门禁 fail-open**：`check_artifacts.load_mandatory_skills` 解析 `routing.generated.md`，失败返回空列表，调用处直接 return（`:502-515,559-561`）；生成物缺失/格式变化会让强制技能检查静默失效。
11. **workbench 与路由 `groups` 未接线**：契约把 `workbench.md` 声明为 `required: false, when: always`（`artifact-contract.yaml:18`），但 SKILL 只写 `focus`、`check_artifacts` 不检测，`new_engagement` 与 `ledger.render_workbench` 生成两种结构；`routing.yaml:97-107` 的 `groups` 没有生成器/运行时消费者。
12. **表格单元格双重转义**：`shared/md_table.parse_table` 按 `(?<!\\)\|` 切分但**不反转义**，单元格保留 `\|`（`md_table.py:31`）；`ledger.escape_cell` 又把每个 `|` 转成 `\|`（`ledger.py:619-644`），因此含 `|` 的接口/参数/证据在事件与表之间往返会从 `nginx\|x` 变成 `nginx\\|x`，逐轮累积反斜杠。修复应让 `escape_cell` 幂等（只转义未转义的 `|`），或让 `parse_table` 反转义。
13. **`evidence_manifest` 证据路径越界**：`EVIDENCE_PAT` 允许 `..`（`evidence_manifest.py:31`），`verify_findings` 直接 `work / rel` 且没有 `resolve/relative_to(evidence)` 校验（`:184-214`）；无 manifest 时会把 `evidence/../../etc/passwd` 当作存在证据。哈希行的 `rel` 更无 `evidence/` 前缀限制，绝对路径可覆盖 `work`。应与 `ledger.evidence_path` 共用边界校验。

### 2.5 真相源归属建议

| 事实 | 归属 | 备注 |
|---|---|---|
| 产物结构、状态枚举、类别枚举、结束检查项 | `meta/artifact-contract.yaml` | 运行时只读 `artifact-contract.json`；schema.md 补全枚举或取消「唯一权威」表述 |
| 路由、强制门禁、闭包种子 | `meta/routing.yaml` | 生成 JSON/MD；SKILL.md 只留生成 marker 块 + 5 条硬依赖；`minimal_set` 并入 `closure_seeds` |
| 执行依赖 | 若保留图：`meta/execution-graph.yaml` 且条件实例化；若不保留：`execution-graph.md` 一份手写 5 条硬依赖 | 不能维持「YAML 3 条 + 手写 4 条 + SKILL.md 5 条」 |
| 技能元数据 | `SKILL.md` frontmatter；`meta/skill.schema.json` 或代码校验 | 先拆 `requires` 语义；schema 补 `consumes/produces`，删除 `provides` |
| 账本状态 | 双模式：legacy/table（默认可编辑、读层归一）+ event（事件唯一写路径、表投影） | 一个 `read_state(source/error)`；legacy 默认 WARN；event 模式严格；append/render 原子化 |
| 证据/哈希 | `shared/evidence.py` | 一个格式、一个忽略清单、三处调用 |
| 文档 | `SKILL.md`=运行时提示词；`README`=教程；`tools/README`=工具手册 | 命令示例加测试；版本/门禁加一致性测试 |

### 2.6 生成器覆盖不到的提示词层漂移

生成器能保证「源 → 生成物」一致，但保证不了「手写提示词 → 源」一致。以下漂移都不在 `--check` 覆盖内：

- **契约版本**：`SKILL.md:69/106` 仍写 v2，全文 0 处 v3；运行时 `check_artifacts.py:383` 以 `declared < 3` 判 legacy，按 SKILL 新建的产物会被静默降级。
- **强制清单**：`routing.yaml:8` 9 个，`SKILL.md:128-136` 手写 8 个，缺 `intranet-pentest-advanced`；没有测试比较两者。
- **账本命令示例**：`SKILL.md:190-211` 的 12 行/13 条 `ledger` 示例省略了所有子命令必填的 `--work`，两处 `ledger.py skill` 还省略必填 `--signal`；照抄会直接 argparse 报错。`ledger.py import`（旧表迁移唯一入口）全文未出现。
- **复盘编号**：`SKILL.md:261` 写扩展 X1–X7、核对 A–G；`review-audit.md:11-38` 实际定义 X1–X10、A–I，摘要少 3 个扩展来源与 2 个核对项。
- **产物清单**：契约 `products` 12 项含 `workbench.md`；宪法 §12 无 workbench；README 产物清单缺 `challenges.md`、含 workbench/ledger-report；`check_artifacts` 不检查 workbench/notes/topology/challenges。`workbench.md` 在契约里 `when: always`，但 SKILL 只写 `focus`、不写 `workbench --write`。
- **规范副本**：证据标准句有 5 份副本（SKILL、constitution、recon、vuln-discovery、tls-attacks）；授权等级在 9 个非 entry 技能中重述 18 处；`handoff.md:3-21` 声称「本文不重复」却复制了 1M/70%/230k 与六步交接。
- **来源编号**：`ai-mcp-security/references/sources/INDEX.md:8` 已登记 S42，`SKILL.md:76/151` 仍写 S01–S41。
- **生成头**：`routing.generated.md`、`execution-graph.generated.md`、`artifact-schema.md` 的再生成命令指向未随技能安装的 `tools/*.py`；运行时 agent 无法执行。

这些不是「多写了几行」，而是同一规范在多处手写、且没有任何测试守住。修复方式不是继续加字符串测试，而是把 SKILL.md 收敛为「动作 + 指针」，用语义不变量测试替代 `assertIn/assertNotIn`。

### 2.7 真实交战采用率（只读抽样）

为避免只凭代码推断，本报告对环境中 `/root/DSH/Work` 下的 **29 个交战目录**做了只读聚合统计（仅计数，不引用目标、凭据或 findings 内容）：

| 维度 | 实测 | 含义 |
|---|---|---|
| 契约版本 | 无标记 **24**、v2 **3**、v3 **2** | 93% 处于 legacy（无标记或 v2）；v3 strict 检查器会把绝大多数真实产物判为 legacy/不合规 |
| 事件流 | 有 `ledger.jsonl` **2/29**（均非空、链完整） | 事件流不是实战默认；27/29 只有 `plan.md` 表 |
| 交付物采用 | `findings.md` **29/29**、`cleanup.md` 26、`env-map.md` 19、`approvals.md` 19、`attack-path.md` 16 | 真实交付核心是 findings/plan/cleanup/env-map |
| 治理视图采用 | `workbench.md` **2/29**、`evidence/manifest.json` **0/29**、`ledger-report.md` **0/29** | 派生工作台/清单/交付报告几乎未被使用 |
| 账本列数 | 10 列 **8**、13 列 **2**、其他 **19**（4–8 列） | 契约 10 列/渲染 13 列只覆盖 34%；65% 是历史列结构 |
| 状态枚举 | 690 行中 **583（84.5%）**严格命中 7 枚举；15.5% 为 `confirmed（...）`、`**confirmed**`、`高优先级`、`中` 等自由文本 | 严格 enum 会把大量带说明的真实行判 FAIL；需要「状态 + 备注」归一 |
| 日期 | 无标记交战的 `plan.md` mtime 最晚到 **2026-12-13** | 无标记不是纯历史遗留；是否新建需看创建时间，只读无法完全确认 |

**这组数据改变了重构的优先级判断：**

1. **治理层与实战产物脱节是最大问题，而不是「门禁不够严」。** 事件流、workbench、manifest、ledger-report 的真实采用率是 0–7%；findings/plan/cleanup 才是实际交付。继续加严 v3/事件流/工作台，只会让 agent 与检查器互相对抗。
2. **兼容优先于统一。** 93% 处于 legacy（24 无标记 + 3 v2）、65% 账本列数不是 10/13、15.5% 状态带自由文本；读层必须做版本/列/状态归一，legacy 模式默认 WARN 而非 FAIL。
3. **事件流应是 opt-in，而不是唯一写路径。** 基线「表为主、事件为日志」在真实数据上方向更接近；但「表是唯一真相」也不对——正确目标是**双模式**：legacy/table 模式（默认可编辑、读层归一、事件可选）+ 新交战 event 模式（事件唯一写路径、表投影、严格审计）。两者共用一个 `read_state` 归并层，而不是互相否定。
4. **workbench/report/manifest 应从默认流程移出。** 采用率 0–7%，保留为显式命令即可；不要在每个交战里要求生成。
5. **v2→v3 只是表面。** 真正的问题是「契约版本标记、表结构、状态写法、事件流」四套约定都没有被真实工作采纳；只改 SKILL.md 的 v2→v3 不会让 24 个无标记交战变成合规。

**限制**：该抽样来自 `/root/DSH/Work`，不是仓库内数据；只做聚合，未逐条审计内容；不同时间/模型/目标会影响采用率，不能当作因果证明。但它足以否定「现有治理约定已被实战普遍采纳」这一假设。

---

## 3. 模块边界与脚本职责

### 3.1 运行时账本链

| 脚本 | 行数 | 职责 | 判定 | 关键问题 |
|---|---:|---|---|---|
| `ledger.py` | 1,888 | 事件存储/锁、状态机、重放/渲染、审计、报告、15 子命令 | **拆分** | 反向依赖 `skill_gap`；写命令重复读流 3–4 次；audit 与契约检查器两套规则 ID；pause/freeze 语义缺陷 |
| `check_artifacts.py` | 2,283 | 产物契约检查 + ledger 重放桥接 | **先删旧路径再拆** | 旧路径 540 行（lint 约 390）；常量只在死路径漂移；Web 判定 3 份；`--check-tmp` 输出被吞 |
| `plan_edit.py` | 311 | 非账本章节的表行编辑/batch | **保留** | 与 `ledger` 不共享锁，并发覆盖风险；README 示例编辑禁区 |
| `import_scan.py` | 351 | nmap/httpx 解析、去重、预览/入账 | **合并** | 预览自写 `ledger_state`；输出 10 列 vs 账本 13 列；转义不一致 |
| `evidence_manifest.py` | 298 | evidence 清单与 findings 引用核对 | **合并/修边界** | 扫描全部 evidence，把 ledger/lock/report 当证据；哈希格式与 ledger 不同；证据/哈希路径未做 `evidence/` 边界校验，`..`/绝对路径可越界 |
| `new_engagement.py` | 119 | 创建交战骨架 | **保留** | 创建空 `ledger.jsonl` 制造空流歧义；内联 workbench 与 `ledger.render_workbench` 双模板 |
| `shared/md_table.py` | 54 | 表解析共享实现 | **保留并扩展** | 只有 `skill_gap`/`ready_frontier` 直接用；其余 3 份未 import |
| `shared/encode.py` | 222 | L2 编码 transforms | **保留，补测试** | 119 语句 0% 覆盖，却被 ai-mcp-security 文档调用 |

**依赖方向问题**：`ledger.py:46` 直接 `import skill_gap`，复用其 `read_text/parse_table/cell/column`，并在 `cmd_skill` 调 `skill_gap.compute`。这使「调度门禁」成为账本核心的依赖；基线动作 2 若按脚本粒度删 `skill_gap`，会连带破坏 `ledger`、`import_scan`、`check_artifacts`。对抗验证的结论是 **uncertain**：这条依赖真实、单向、无循环（`skill_gap.py:21` 只依赖 `shared.md_table`，不 import `ledger`），不构成硬性分层违规；因此正确顺序是先做小步解耦——把表格/文本 helper 改为直接 `from shared.md_table import ...`、`read_text` 本地化、`compute` 函数内延迟导入——再决定 `skill_gap` 的去留，不宜直接按行数硬拆。

**拆分建议**：`ledger.py` 先切 store（`152-259` 锁与读写、`392-474` 诊断修复）与 view（`262-318` 事件构造、`477-560` 重放、`563-672` 表工具、`675-839` 查询/工作台），保留 `ledger.py` 作为命令/审计门面；审计（`1314-1708`）暂留，因为 `check_artifacts` 直接复用 `replay_ledger`/`replay_skills`。在依赖未切断前按行数硬拆，会把 `_commit_unlocked` 的存储-渲染耦合一起搬走，收益低。

### 3.2 检查器与契约链

| 对象 | 规模 | 判定 | 说明 |
|---|---:|---|---|
| `run_rules` + 58 规则/47 detector | 1,501 函数语句 | **保留** | 结构清晰；`test_rule_matrix.py` 覆盖 57/58（仅 `findings.hash.verify` 不可达） |
| `lint`/`lint_skeleton`/`check_v3_tables`/`check_env_map` | 540 行/417 语句 | **删除（先迁测试）** | 仅 `--check-tmp` 可达；唯一独有输出被 main 过滤；K8s/env-map/通道三组共 22 个用例只在 lint 侧（另 12 个 ArtifactFormatTest 用例按需保留） |
| 硬编码常量 8 组 | `check_artifacts.py:34-72` | **随 lint 删除大部分；主路径 `FINDINGS_ID_PATTERN` 改读契约** | 7/8 与 YAML 一致；`REQUIRED_SECTIONS` 6 vs 7 只在死路径；`LEGACY_FINDINGS_ID_PATTERN` 零使用；但 `FINDINGS_ID_PATTERN` 仍被主路径 detector 使用，是 `contract.findings.id_pattern` 的硬编码副本 |
| `check_contracts` + `gen_router` | 322+381 行 | **合并纯函数，保留 CLI** | frontmatter 解析重复；词表/category_skills/minimal_set 部分重叠，且各有独有校验（check_contracts 有全量 requires 存在性/环检测/跨引用，gen_router 有 minimal_set/生成）；entry 真相源不同（frontmatter vs routing.yaml） |
| `artifact-schema.md`/`artifact-contract.json`/templates | 生成物 | **保留，减少权威表述冲突** | 都由 `gen_artifacts` 从 YAML 生成；schema.md 不渲染类别枚举 |
| `meta/skill.schema.json` | 61 行 | **接线或删除（二选一）** | 零消费者；26/26 当前可通过；`provides` 与实际 `produces` 不符，缺 `consumes/produces` |

`check_artifacts` 的拆分应以「先删旧路径」为前提，否则两套实现会被一起搬进新模块。拆分后入口要重导出 28 个名字（`build_context`/`load_contract`/`CONTRACT_PATH`/`Finding`/`format_findings`/`main`/`ledger`/`stamp_hashes`/`verify_hashes`/`DETECTORS`/`Context`/`run_rules` + 全部 detector），兼容测试的 111 处 `check_artifacts.*` 引用；新模块名不能叫 `ledger`（与既有 `ledger.py` 冲突）；不要用包内相对导入，因为 `tools/check_artifacts.py` 用 `runpy.run_path` 执行入口。

**规则 id 与实现错位**：`table.attack_ledger.category_required` 实际检查的是 `web_coverage`（`params.table=web_coverage`）；`params.categories_from` 未被 detector 读取，实际硬编码 `contract["web_categories"]`；`permission_ledger` 有 `evidence_path` 但没有 `evidence_exists`；`detect_end_check_items` 报错文案硬编码「14 项」。这些应在改规则时一并修正。

### 3.3 工具、生成器与 CI 链

17 个 tools 的实际分类：

| 类别 | 脚本 | 判定 |
|---|---|---|
| 生成器 | `gen_router`、`gen_graph`、`gen_artifacts`、`gen_reference_index` | 保留；`gen_router` 还改写 25 个 SKILL.md preamble，需明确生成边界 |
| 检查器 | `check_contracts`、`check_data`、`check_links`、`check_skill_args` | 保留/合并；`check_skill_budget` 降为策展/夜间 |
| 索引 | `reference_index`（>800 行文件 TOC）、`gen_reference_index`（技能级 INDEX） | 合并共享 plumbing 为一个 `tools/references.py` 的 `toc`/`index` 子命令；**不要合并输出** |
| 数据 | `build_index`（CVE 索引）、`query_cve`（薄封装） | `build_index` 与 `check_data` 合并内部解析；`query_cve` 保留运行时，删仓库封装 |
| 薄封装 | `check_artifacts`、`ledger`、`ready_frontier`、`skill_gap`、`query_cve` | 仅 `check_artifacts` 有子进程测试消费者；其余 4 个零消费者，删除或合并为一个 dispatcher |

**关键数字**：`make check` 10 条，实测 5.6–6.7 秒；`check_data` 4.93 秒占 73.8%，其余 9 条约 1.75 秒。合并收益在维护面与失败定位，不在速度。基线「10→4」有两个误配：`check_data` 不含引用校验，应由 `check_contracts` 吸收引用/链接/参数检查；`reference_index` 与 `gen_reference_index` 输出不同，不能合成一个产物。可行目标是 **10→5/6 条**：

1. `gen_router --check`
2. `gen_graph --check`
3. `gen_artifacts --check`
4. `check_contracts --strict-refs`（吸收 `check_links`、`check_skill_args`、`[Sxx]` 来源校验）
5. `gen_reference_index --check`（或 `tools/references.py index --check`）
6. `check_data --check`（吸收 `build_index` 内部解析）

`check_skill_budget` 的 41 项行数上限只覆盖 5/26 个技能，属于策展工具，移到夜间/手动目标，不占阻塞门禁。

**CI**：双 Python 矩阵只对 `test` 有意义；`lint`/`check`/`coverage` 放 3.12 单 job。加 `concurrency`、`timeout-minutes`、pip cache。`pre-commit` 配置当前零执行（无 hook、CI 不调用），要么接进 CI，要么删除，不能维持「配置存在但不运行」。

**生成物策略**：README 的安装方式是 `cp -a skills/. ~/.claude/skills/`，运行时读 `artifact-contract.json`、`routing.generated.json`、`execution-graph.generated.json`、模板，所以这些生成物必须入仓随技能分发，不能改成「安装时生成」。唯一无消费者的是 `execution-graph.generated.md`；可停止生成或降级为 CI artifact。`test_docs_consistency.py:58-61` 断言 Makefile 含 `gen_artifacts.py --check`，把工具布局变成测试契约，应改为断言 CI 执行 `make check`。

### 3.4 路由、调度与执行图链

| 层 | 位置 | 消费者 | 问题 |
|---|---|---|---|
| 1 | `meta/routing.yaml:8` mandatory 9 | `gen_router` | 唯一结构化源，但不含信号映射 |
| 2 | 26 个 `SKILL.md` frontmatter triggers/requires | `gen_router`/`check_contracts` | `requires` 语义过载 |
| 3 | `routing.generated.md` | agent、`check_artifacts` | 检查器用正则解析 Markdown，不用 JSON |
| 4 | `routing.generated.json` | `skill_gap`、`ledger` | 无 `mandatory` 字段 |
| 5 | `SKILL.md:128-140` 手写门禁 | agent | 8 个，缺 `intranet-pentest-advanced`；无自动比对 |
| 6 | `check_artifacts.py:483-594` 硬编码信号 | 检查器 | 自建 WEB/INTRANET/AI/K8S 正则与 required 映射，触发时机与生成表不同 |

**执行图**：`meta/execution-graph.yaml` 实为 17 条件/13 动作（基线「10 个条件」是误计）；5 条硬依赖只编码 3 条（「回连→OOB」无对应条件/动作，「通道→清理」的 cleanup 只要求 `user_confirmed_end`）。`approval_granted`、`asset_baseline_started`、`tls_confirmed` 无 `requires` 引用；`exploit_failed`、`hypothesis_negative`、`new_host_access`、`permission_added`、`tls_confirmed` 发射后无消费者。`generated.json` 的 `events` 映射 `ready_frontier` 从不读取；`generated.md` 无加载路径。

**闭包**：5 个 `closure_seeds` 只覆盖 8/26 个技能；`cve-triage`、`exploitation` 不在任何信号闭包中，17/26 个技能无法由 `--signal` 触达；4/5 个闭包消费闭包外技能产出的数据（intranet 需要 post 的 channel/env_map/permission_ledger，k8s 需要 findings/env_map，shell 需要 findings，ai 需要 asset_baseline），`skill_gap` 会 `missing=[]` 但 `data_gaps` 非空并 exit 1，与 SKILL.md「缺口为 0 才执行」形成死锁。

**执行类判定两套**：`check_artifacts` 的 `SHELL_CATEGORY_PATTERN` 含 `deserialization`（`check_artifacts.py:64-68`）；`ready_frontier` 的 `EXEC_KEYWORDS` 不含，却含 contract 未定义的 `shell`/`web_shell`/`os_command`（`ready_frontier.py:130-143`）。同一行「已确认反序列化」会被检查器要求通道判定，却不会在就绪前沿产生 `shell_obtained`。`gen_graph.py:24-42` 的 `TEST_ENUM`/`TABLE_IDS`/`EXPAND_ENUM` 又是 `ready_frontier` 实现的第二份枚举；新增条件会在运行时静默退化为 `None`。

**限速**：`build_rate_plan` 只在文本/JSON 输出，仓库内没有扫描器或代码消费 `rate_plan`；`rate_weight` 只服务于这段打印。它是建议，不是门禁；SKILL.md 要求「并行前先读」属于可降级的流程负担。

### 3.5 建议的目标边界

```text
meta/*.yaml
  ├─ gen_router / gen_graph / gen_artifacts ─▶ generated JSON/MD + templates + INDEX
  └─ check_contracts / check_data / check_links ─▶ 构建期一致性
                                │
runtime scripts ──只读 generated JSON──▶ 产物
  ├─ shared/md_table.py（唯一表解析）
  ├─ shared/frontmatter.py（唯一 frontmatter 解析）
  ├─ shared/evidence.py（唯一证据/哈希）
  ├─ ledger.py（store/view/audit 门面）
  ├─ check_artifacts.py（run_rules + detectors 门面）
  └─ import_scan / plan_edit / new_engagement / evidence_manifest
SKILL.md ──只写动作规则与 5 条硬依赖，细节指向 generated/references──▶ agent
```

---

## 4. 技能目录与知识资产

### 4.1 26 个技能不是 26 份重复知识

实测结构是：

- **26 个入口卡**：`SKILL.md` 合计 3,486 行，均值 134 行；负责触发、路由、少量自包含流程。
- **共享知识根**：`skills/pentest-flow/references/_shared/` 49 文件/10,950 行，11 个域（web 3,258、intranet 2,305、k8s 1,498、android 1,203、crypto 739、misc 747 等）。
- **技能自有 references**：其余 310 个文件，多数是独占内容。
- **数据包**：`cve-triage/data` 2,440 YAML/11 MB；`recon/data` 168 指纹；`ai-mcp-security/data` 13 文件。

19 个技能通过相对路径引用 `_shared` 共 200 次；`README:70` 因此要求「26 个技能模块必须整体安装」。这是合理的 hub-and-spoke，不是「26 份重复」。

**内容重复检测**：全库仅 1 组完全相同的文件（`CLAUDE-RED-LICENSE.md` 4 份，属许可证归属），说明大部分知识是独有的。真正的重复集中在三处（见 4.2）。

### 4.2 三处集中知识副本

| 集群 | 重复规模 | 证据 | 建议 |
|---|---:|---|---|
| `secknowledge-skill` 33/35 个 reference | 8,965 行 AI + 1,726 行 Web | 逐文件长行集合包含率 86.8%–98.9%；仅 `ctf-src-routing.md`、`web-sqli-fushuling-one-pass.md` 独有；`ai-app-prompt.md:3` 自述「拆自 ai-app-app.md」 | 把独有章节并入 `ai-mcp-security`/`web-security-advanced` 规范源，再把 33 个副本改为指针；删除前逐篇确认无独有内容 |
| `intranet-pentest-advanced` 整合文件 | 2,466 行，100% 包含 playbook 01–11（2,193 行） | `06-intranet-and-host-operations-integrated.md` 内嵌 Source 01–11；playbook-12（437 行）未纳入；无生成器；唯一消费者是 `rapid-checklist` | 以逐篇 playbook 为源；若要单文件，由生成器拼接并纳入 12；否则删除整合文件 |
| Web 三套入口 | `_shared/web` 3,258 行 + `web-security-advanced` 25 篇 playbook 4,145 行 + secknowledge Web 1,726 行 | `web-playbook-index.md` 手工索引只有 23 条，缺 24/25；SKILL.md 声称 25 篇 | 按攻击类选一份权威正文；其余只做索引；删手工分类索引，改生成索引加类别列 |

这三处是知识层真正值得做的「合并/删除」，优先级低于治理层，但收益明确；**不要按技能目录数量去做大合并**。

### 4.3 索引、生成物与手写物边界

- 25 个 `INDEX.md`：20 个由 `gen_reference_index` 生成；3 个 ai 子目录手写；2 个 data 手写。
- 5 个手写 INDEX 不在 `gen_reference_index`/`check_data` 的校验范围：`cve-triage/data/aig-vuln/INDEX.md` 声明 2,440 条/142 组件当前与机器索引一致，但无 CI 保证；`ai-mcp-security/references/sources/INDEX.md:8` 已登记 S42，`SKILL.md:76/151` 仍写 S01–S41。
- 生成头（`routing.generated.md`、`execution-graph.generated.md`、`artifact-schema.md`、`INDEX.md`）的再生成命令指向未随技能安装的 `tools/*.py`；运行时 agent 无法执行。应改为「构建期生成、勿手改」，并对关键生成物做存在/版本自检（缺失时 fail-closed）。
- `tools/README.md:273` 称 exploitation 无本地 references，实际已有 `references/ysoserial-wrapper.md`；`check_skill_budget` 说明只提 ai-mcp/post-exploitation，实际还检查 k8s/tls/shared host。
- 3 个手工分类索引：`intranet-playbook-index.md`（只列 01–11，缺 12）、`tools-reference-index.md`（条目与文件编号有重复/缺漏）、`web-playbook-index.md`（23/25）；intranet/k8s SKILL.md 里的行数声明（2,315 vs 2,466；808 vs 826）也已漂移。
- 20 个生成 INDEX 只被 `pentest-flow/SKILL.md:146` 泛泛提到；手工索引反而被引用 9 次。
- `_shared` 在 `pentest-flow/references/INDEX.md` 只折叠成「49 个 .md」一行，没有域级导航。
- 基线「每个 SKILL.md 有 `## 目录`」不成立：0/26 个 SKILL.md 有该章节；`## 目录` 只存在于 13 个 >800 行 reference，由 `reference_index.py` 校验。SKILL.md 的指令应改为「打开大 reference 前看它的 `## 目录`」。

**建议**：扩展 `gen_reference_index` 覆盖 `_shared` 的 11 个域和嵌套目录；删 3 个手工分类索引；SKILL.md 中的「N 行/N 篇」改为生成或删除具体数字。

### 4.4 frontmatter 与元数据

- `meta/skill.schema.json` 零消费者；26/26 当前通过，说明它抓不到一个现存问题，因为它是「旧形状」的 schema：定义 `provides`，仓库实际用 `produces`；未定义 `consumes/produces/task_types/target_types/technologies/vulnerability_classes/tooling/protocols/requires_target/load_mode`。**建议删除**；未来需要 schema 时按实际字段重建并接入 `check_contracts`。
- 8 个扩展字段零机器消费者；`requires_target` 在 hackerone 正文被描述为「无预设扫描目标」的护栏，但没有代码执行这句声明。
- `requires` 过载（见 2.4）。
- `rapid-checklist` 的 `requires: 6` 是为跨技能引用而写，却被闭包当作加载前置；应改为 `pentest-flow` 或拆分语义。
- `reporting` 写 `findings.md` 却 `produces: []`；`k8s-container` 同时 `consumes/produces env_map`；`data_producers` 把 12 个 findings 生产者压成 1 个。这些是数据图的真实漂移。

### 4.5 技能合并/保留判定

| 技能 | 判定 | 理由 |
|---|---|---|
| `android-pentest` | 合并进 `client-reverse`（保留触发词） | 76 行、7 篇全在 `_shared/android`；5 步流程与 client-reverse 前 3 步重复 |
| `ctf-crypto` | 合并进 `crypto-toolkit`（保留触发词） | 64 行、6 行攻击路由表与 crypto-toolkit 的 CTF 路由同构，正文全在 `_shared/crypto` |
| `vuln-discovery` | 保留 | `deep_checklist` 的唯一生成点，79 行路由卡是必要的 |
| `reporting` | 保留 | 96 行自包含报告流程，无 references 是设计选择 |
| `waf-bypass` | 保留 | 155 行内联技巧，内容独有 |
| `recon` | 保留 | 139 行 + 168 指纹数据，是资产基线入口 |
| 其余 | 默认保留 | 26 个技能是入口卡，不是重复知识；合并会改变路由触发语义 |

### 4.6 安装与体积

`skills/` 17 MB，`cve-triage` 11 MB（65%），2,445 文件；`cve-index.json` 504 KB 是运行时真正读取的索引，`index.json`（8 KB）是另一份手工/计数索引，`query_cve.py:18` 并不读它。保留离线承诺即可；不建议现在外置 11 MB 数据。`check_skill_budget` 的 41 项上限只覆盖 5/26 个技能，`secknowledge`（约 117k tok）、`redteam-playbooks`（约 61.5k tok）完全不在预算内。

---

## 5. 测试结构

### 5.1 基座健康，资源分配需调整

- 21 个 `test_*.py`、6,357 行、405 用例；全量 7.3–8.5 秒；逐个单文件运行 21/21 通过；临时文件都在 `tempfile` 内，未写仓库。
- **治理层 3,121 行/214 用例（49.1%/52.8%）**；实战资产 3,236 行/191 用例。**全量接近 1:1**，不是基线所说的 82%——82% 是「本轮新增测试」的口径；复核算术后为 **78.6%–97.2%**（六文件新增 2,258/2,874=78.6%；把检查器测试计入 2,794/2,874=97.2%），原 81.6% 的算式误用了 `test_check_contracts` 的总行 231 而非新增 143。
- 测试/源码行比 6,357/8,827 = 0.72。

### 5.2 锁定负担

| 锁定对象 | 规模 | 影响 |
|---|---:|---|
| `lint` 旧路径 | 4 个测试类、34 用例、297 行（33 例直接走 lint） | 为约 42% 的死代码提供覆盖率绿灯；删 lint 前必须把 K8s（10 例）、env-map（6 例）、通道（6 例）迁到 `run_rules` |
| 基线动作 1「表为主」 | 8 个用例会失败或反转 | `plan_edit` 拒绝写账本、start 技能门禁、WIP 上限、手改检测、render 重建/删表检测、手工技能表、`skill_gap` 事件覆盖表 |
| 基线动作 2 | 仅 `rate_plan` 2 个断言冲突 | 若保留 `ready_frontier` 为可选诊断，测试无需删；若整删，`test_ready_frontier` 26 例 + `test_execution_graph` 17 例需移除 |
| 基线动作 3 | Makefile 文本断言、`DETECTORS` 集合、`item_names` 三方一致 | 后两者是保护性守卫，应改为生成校验；Makefile 断言应改为「CI 执行 make check」 |
| `import_scan` 10 列预览 | `test_import_scan` 锁定 10 列常量与 `build_rows` 格式 | 统一为 13 列会反转测试；应保留 10 列兼容或同步改断言 |
| 文档排版/版本 | `test_docs_consistency` 强制 14 条编号行、schema.md 引用位置；`test_artifact_contract.py:30-31` 把 `contract_version == 3` 写死 | 升版/调整文档切分时会先失败；应改为「SKILL 版本 = contract_version」「SKILL 门禁 ⊆ routing.mandatory」「命令示例可被 argparse 解析」等语义不变量 |

**关键结论**：如果新交战采用 opt-in event 模式（事件唯一写路径、表投影），基线动作 1 的 8 个测试反转可以避免；legacy/table 模式则保留表可编辑并按兼容层改测试。测试锁定面本身也是选择方案的一个依据。

### 5.3 覆盖率与死路径

- `.coverage` 快照（2026-12-11）TOTAL 81.0%（5,534 语句/1,054 缺失），`fail_under = 72`，落后 9 个百分点；本次只读未重跑，删除 lint 后覆盖率会变化。门槛 72 对当前代码已失去约束力：删除约 500 条语句对应的测试仍会绿。
- `omit` 了 `build_index`/`check_data`/`check_skill_budget` 共 388 行无单测脚本；计入后总覆盖率约 75.6%，更接近门槛。
- `shared/encode.py` 119 语句 0.0% 覆盖，却是 `ai-mcp-security` 文档指定的编码链工具（13 种 transform、chain、wrap）；没有 `test_encode.py`。
- `ai-mcp-security/scripts`（594 行）不在 coverage source 与 ruff 范围；`ruff check tools tests` 只覆盖 8,800 行，未覆盖技能运行时 6,576 行。
- `check_artifacts.main` 的 `--stamp-hashes`/`--verify-hashes`/`--check-tmp` 分支未覆盖；`query_cve` 53.4%、`gen_reference_index` 59.8%、`gen_graph` 67.4%、`gen_router` 71.1%、`check_contracts` 72.9%。

### 5.4 覆盖缺口

1. **强制技能检测器**支持 7 类信号，测试只覆盖 recon/web/shell/intranet 4 类；k8s/ai/cve 分支未执行。
2. **没有 SKILL.md 手写门禁 vs `routing.generated.md` 的一致性测试**，所以 `intranet-pentest-advanced` 缺失不会被 CI 发现。
3. **没有「真实模板 → active/end」端到端测试**；`new_engagement` 只测到 `--skeleton`，`check_artifacts` 全用手写 fixture。
4. **Windows `msvcrt` 锁分支**约 12 行、`pragma: no cover`，CI 只有 ubuntu；实战主力是 WSL/Windows。
5. **CLI `main` 入口系统性缺测**：测试多直接导入库函数；`query_cve`/`new_engagement`/`gen_reference_index`/`gen_graph`/`gen_router`/`check_contracts` 的 main 分支覆盖低。
6. **`tests/fixtures/` 不存在**，但 `tests/README.md:16` 有约定；攻击面账本 fixture 在 6 个文件重复 22 处。

### 5.5 目标测试结构与迁移顺序

```text
tests/
  contracts/     契约形状、规则矩阵、结束检查三方一致、schema
  generators/    gen_router/gen_graph/gen_artifacts/gen_reference_index 幂等与 --check
  runtime/       ledger core、check_artifacts detectors、import_scan、plan_edit、evidence
  cli/           main 冒烟（退出码/JSON/错误分支）、端到端 new_engagement→end
  docs/          命令示例、版本/门禁一致性、链接
```

迁移顺序：

1. **先加保护**：`test_encode.py`（13 种 transform/chain/CLI）、真实模板→end 端到端、7 类强制信号、SKILL.md 门禁 == routing.generated 门禁、Windows 锁手工验证。
2. **再迁 lint 用例**：K8s/env-map/通道 fixture 改走 `build_context + run_rules`，确认规则引擎 PASS 后，再删除 lint 与不再适用的旧用例（三组 22 个先迁；ArtifactFormatTest 12 个按价值保留/迁移）。
3. **再改账本用例**：若新交战选 event 模式（事件唯一写路径），8 个反转用例无需改；legacy/table 模式保留表编辑，按兼容层改测试。
4. **拆大文件**：`test_check_artifacts` 1774 行拆成 lint 迁移/规则引擎/CLI 三个文件；`test_ledger` 按 core/gates、stream/audit、deliver/freeze 拆。
5. **调门槛**：补 omit 脚本测试后，`fail_under` 提到 78–80；按 tools/运行时分层设门槛，避免生成器低覆盖被账本高覆盖平均。

---

## 6. 判定清单

### 6.1 保留（KEEP）

| 编号 | 对象 | 理由 | 证据/备注 |
|---|---|---|---|
| K1 | 授权体系 `constitution.md`/`roe.yaml`/L0–L4 | 冻结边界；所有重构不得触碰 | `references/constitution.md`；`roe.yaml` |
| K2 | 行级账本模型、7 状态、证据/下一步列 | 实战核心资产 | `ledger.py:65-75`；`artifact-contract.yaml:42-58` |
| K3 | `_shared` 知识根 + 26 入口卡 | 49 文件/10,950 行，19 技能引用 200 次；内容基本独有 | `_shared/README.md`；`pentest-flow/SKILL.md:52` |
| K4 | 契约 YAML + 机械生成物（JSON/MD/模板） | 单一手写源，`--check` 同步；必须随技能分发 | `gen_artifacts.py:21-24,253-266`；`Makefile:32` |
| K5 | `run_rules` + 58 规则/47 detector | 结构清晰；`test_rule_matrix` 覆盖 57/58 | `check_artifacts.py:1653-1677`；`test_rule_matrix.py` |
| K6 | `check_skill_args`/`check_links`/`check_data` | 防 harness 替换、断链、CVE 数据损坏 | `tools/check_skill_args.py`；`check_links.py`；`check_data.py` |
| K7 | `check_contracts` 的图/环/跨技能引用校验 | 跨技能一致性核心 | `check_contracts.py:86-122,248-278` |
| K8 | `shared/encode.py` | 实战 payload 编码链；需补测试 | `shared/encode.py`；`ai-mcp-security/SKILL.md:89` |
| K9 | `tools/check_artifacts.py` 薄封装 | 有子进程测试消费者 | `test_check_artifacts.py:528-543` |
| K10 | `test_rule_matrix.py`、ledger 核心/import/plan/evidence 测试 | 保护实战资产 | 见 §5 |
| K11 | 双 Python 测试矩阵（3.11/3.12） | 只对 test 有价值 | `.github/workflows/ci.yml` |

### 6.2 合并（MERGE）

| 编号 | 对象 | 合并到 | 理由 | 证据 |
|---|---|---|---|---|
| M1 | 4 份 Markdown 表解析 | `shared/md_table.py` | 转义/列数口径不一；对抗验证 confirmed。统一切分/取列，保留 `plan_edit.find_table` 的索引定位职责，不强行替换为 `parse_table` | `md_table.py:11`；`check_artifacts.py:106`；`import_scan.py:174`；`plan_edit.py:98/159` |
| M2 | 2 份 frontmatter 解析 + 部分重叠校验 | `tools/skill_meta.py`（只抽纯函数） | 解析正则相同但错误处理不同（受控 issues vs SystemExit）；校验是「部分重叠 + 互有独有」；对抗验证 confirmed（带修正）：保留两侧 wrapper/CLI/退出码与测试导入签名，不合并 CLI | `gen_router.py:30-37`；`check_contracts.py:28-38` |
| M3 | 账本多读取实现 | 共享 `read_state` 归并层（保留三态/纯函数接口） | 对抗验证 **refuted** 了「统一调 `load_ledger_state`」：空流/损坏流/缺 plan/纯函数预览语义会被破坏；真实问题是缺共享层与 `ready_frontier` 缺一致性前置 | `ledger.py:563-573`；`check_artifacts.py:361-392`；`ready_frontier.py:244-333`；`import_scan.py:174-206` |
| M4 | 3 套证据/哈希实现（至少 4 个独立调用面） | `shared/evidence.py` | 格式 2 种、忽略清单不一致；对抗验证 confirmed；补 `evidence/../` 与哈希行绝对路径边界 | `ledger.py:861-890,1391-1420`；`check_artifacts.py:674-706,2089-2171`；`evidence_manifest.py:31,184-214` |
| M5 | 引用提取/技能文档读取（5 个工具） | `read_skill_docs` + `check_links.extract_refs` | 同一批 md 被读 5 次 | `check_links.py:27-33`；`check_contracts.py:248-278` |
| M6 | `build_index` + `check_data` 的 CVE 解析 | `tools/cve_data.py` | 2,440 YAML 解析两遍 | `build_index.py:35-60`；`check_data.py:29-72` |
| M7 | `reference_index` + `gen_reference_index` 的共享 plumbing | `tools/references.py` 的 `toc`/`index` 子命令 | token 估算第 3 份；输出不同，**不要合并产物** | `gen_router.py:56-67`；`gen_reference_index.py:24-27` |
| M8 | `routing.yaml` 的 `minimal_set` | `closure_seeds` | 5 个信号集合完全相同 | `routing.yaml:28-47` |
| M9 | `_artifact_ids.ARTIFACT_IDS` | 从 `routing.yaml data_producers` 派生 | 9 个键重复；无双向校验 | `_artifact_ids.py:8-18`；`routing.yaml:50-59` |
| M10 | `make check` 10 条 | 5–6 条 | 只保护 4 类事实；check_data 74% 耗时 | `Makefile:30-39` |
| M11 | 5 个薄封装 | 保留 `check_artifacts`，其余删除或合成一个 dispatcher | 4/5 零自动化消费者 | `tools/*.py`；`tooling.md:127` |

### 6.3 拆分（SPLIT）

| 编号 | 对象 | 拆分方式 | 理由 | 证据 |
|---|---|---|---|---|
| S1 | `check_artifacts.py` 2,283 行 | 先删 lint 并迁移语义，再抽 helpers/context，按 structure/tables/findings/`ledger_rules`/skills/artifacts/hash/cli 拆同级模块；入口重导出 28 个名字（`build_context`/`load_contract`/`CONTRACT_PATH`/`Finding`/`format_findings`/`main`/`ledger`/`stamp_hashes`/`verify_hashes`/`DETECTORS`/`Context`/`run_rules` + 全部 detector） | 旧路径 540 行不能一起搬；模块名不能叫 `ledger`（与既有 `ledger.py` 冲突）；`runpy` 下包内相对导入失败 | `check_artifacts.py:1697-2086`；`tools/check_artifacts.py` runpy；tests 111 处引用 |
| S2 | `ledger.py` 1,888 行 | 先切 ledger→skill_gap 依赖，再拆 store/view/audit/CLI | 存储-渲染耦合、审计被 check_artifacts 复用 | `ledger.py:46,252-259,1314-1708` |
| S3 | `test_check_artifacts.py` 1,774 行 | lint 迁移/规则引擎/CLI 三个文件 | 34 个 lint 用例与规则测试混在一起 | `test_check_artifacts.py:97-554` |
| S4 | `test_ledger.py` 1,023 行 | core/gates、stream/audit、deliver/freeze | 28 个测试类平铺 | `test_ledger.py` |
| S5 | `check_skill_budget` | `[Sxx]` 来源校验并入 `check_contracts`；行数预算降为策展/夜间 | 41 项只覆盖 5/26 技能 | `check_skill_budget.py:14-19,43` |
| S6 | `SKILL.md` 310 行 | 只留动作规则 + 5 条硬依赖 + 指针；规范细节移 references/generated | 当前同时承担提示词与规范摘要，漂移源 | `SKILL.md:128-140,213-244` |

### 6.4 删除（DELETE）

| 编号 | 对象 | 删除条件 | 理由 | 证据 |
|---|---|---|---|---|
| D1 | `lint`/`lint_skeleton`/`check_v3_tables`/`check_env_map`（540 行/417 语句） | 三步：①`--check-tmp` 的 tmp 扫描抽成独立 detector（它是公开文档化 CLI，不是死代码）；②迁移 K8s/env-map/通道 22 个用例到 `run_rules`，并补 `has_k8s` 对权限账本「当前层」的触发；③删旧路径 | 仅 `--check-tmp` 可达；唯一独有输出被丢弃；对抗验证 refuted/带修正 | `check_artifacts.py:1697-2086,2228-2233`；`check_v3_tables:214-223`；`condition_met:879-890` |
| D2 | 34 个 lint 测试用例/297 行（其中三组 22 个需先迁移，ArtifactFormat 12 个按价值保留/迁移） | 随 D1 | 为死代码提供覆盖率绿灯 | `test_check_artifacts.py:97-554` |
| D3 | 4 个零消费者薄封装（`ledger`/`ready_frontier`/`skill_gap`/`query_cve`） | 确认无人工工作流依赖；或合成 dispatcher | Makefile/CI/测试均不调用，但 `tools/README` 仍把它们当命令入口；删除需同步文档，或保留一个 `tools/skill_tool.py <name>` | `tools/*.py`；`tooling.md:127` |
| D4 | `routing.yaml default_requires` | 无消费者 | 只有声明没有代码 | `routing.yaml:5` |
| D5 | `routing.yaml minimal_set` | 并入 `closure_seeds` | 5 个集合逐项相同 | `routing.yaml:28-47` |
| D6 | 死条件/死事件：`approval_granted`、`asset_baseline_started`、`tls_confirmed`；5 个无消费 emits | 或实现消费者 | 纯维护面 | `execution-graph.yaml:12,15,24,52,90,106,133` |
| D7 | `findings.hash.verify` 规则与 detector | 或接 `--verify-hashes` 开关 | main 固定 `hash_verify=False`，运行时不可达 | `check_artifacts.py:1249-1252,2226`；`artifact-contract.yaml:368-372` |
| D8 | `LEGACY_FINDINGS_ID_PATTERN` + 8 个死常量 | 随 D1 | 零使用/只在死路径 | `check_artifacts.py:34-72` |
| D9 | `execution-graph.generated.md` | 或降级 CI artifact | 无运行时/正文消费者 | `ready_frontier.py:24,580` 读 JSON；`gen_reference_index.py:43` 排除 `.generated.` |
| D10 | `pre-commit` 配置 | 或接进 CI | 零执行；与 make lint/check 重叠 | `.pre-commit-config.yaml`；`.git/hooks` |
| D11 | `append_event`、`create=True` 分支、`markers` 形参 | 直接删 | 无调用/无传值 | `ledger.py:240-249,563-573,101-106` |
| D12 | 3 个 `*-skill.md` + 3 个 `*-openai.yaml` 第二技能身份 | 或移到 dist/ | 仓库零消费者；被 INDEX 收录 | `intranet/.../intranet-pentest-playbook-skill.md` 等 |
| D13 | `meta/skill.schema.json` | 推荐删除；未来需要时按实际字段（`consumes/produces/task_types/...`）重建 | 零消费者；26/26 当前可通过说明它抓不到现存问题；`provides` 与实际 `produces` 不符 | `meta/skill.schema.json` |

### 6.5 需产品决策（非纯重构）

| 编号 | 决策 | 推荐 | 影响 |
|---|---|---|---|
| P1 | `skill_gap`/`ready_frontier` 是否强制 | 降为可选诊断；保留 5 条静态硬依赖；README/SKILL.md/handoff 同步改 | 改变「按需加载」体验；减少每轮/每次加载的脚本调用 |
| P2 | 账本写模型 | **双模式**：legacy/table 默认可编辑 + 读层归一；新交战 opt-in event（事件唯一写路径、表投影）；`freeze`/`audit`/`report` 仅 event/deliver 模式 | 兼容 27/29 无事件流真实交战；避免 8 个测试反转；不强制迁移 |
| P3 | `ready_frontier` 去留 | 若保留：只做 `--hard-deps-only` 诊断，修 manual/实例化；若删：整删脚本+生成链+43 个用例 | 删除会减少 599 行与 17 条件/13 动作的维护面，但失去就绪诊断；「全局条件 × 实例动作」是设计级错位，修复成本接近重写，若不需要就绪诊断，删除更彻底 |
| P4 | `make check` 是否夜间拆分 | 5–6 条阻塞 + `check_skill_budget` 夜间 | 维护面 vs 数据完整性；5 秒成本可接受，优先合并而非删检查 |
| P5 | 技能合并 | 只建议 `android→client-reverse`、`ctf-crypto→crypto-toolkit`；其余保留 | 改变触发词与安装结构；需逐技能验收 |
| P6 | CVE 数据外置 | 暂不外置；保留 11 MB 离线承诺 | 体积 vs 离线可用性 |

### 6.6 对抗验证结论

对 8 条高风险判定各派一个独立验证员，要求「尝试推翻」。8 条全部返回：

| 判定 | 验证结论 | 采纳后的修正 |
|---|---|---|
| 账本 4 条读取路径统一到 `load_ledger_state` | **refuted** | 不统一为单入口；抽 `read_state(work, allow_missing, tolerate_broken)` 返回 `source/error`，保留三态/纯函数/缺 plan 语义；`ready_frontier` 加一致性前置 |
| 事件流解析两份、空流三语义 | **confirmed** | 先让 `skill_gap` 对空文件回退表（低风险），再统一读取+seq/prev 校验；保留退出码契约 |
| ledger→`skill_gap` 拆分 | **uncertain** | 依赖单向、无循环，不是硬性分层违规；先小步解耦（直接 import `shared`、`compute` 延迟导入），再拆 store/view，审计/CLI 暂留 |
| Markdown 表解析 4 份 | **confirmed** | 统一 `shared/md_table` 的切分/取列；保留 `plan_edit.find_table` 的索引定位，不强行替换；不要在 `md_table` 再加第三份账本列常量 |
| 证据/哈希 3 套 | **confirmed** | 抽 `shared/evidence.py`，至少 4 个调用面；统一裸 hex/`sha256:` 与证据忽略清单；补 `evidence/../` 与哈希行绝对路径的边界校验 |
| `lint` 旧路径删除 | **confirmed** | 三步：①`--check-tmp` 的 tmp 扫描抽成独立 detector；②迁移 K8s/env-map/通道 22 个用例并补 `has_k8s` 权限账本「当前层」；③删旧路径 |
| `check_contracts`/`gen_router` 合并 | **confirmed（带修正）** | 只抽纯函数到 `tools/skill_meta.py`；保留两侧 wrapper/CLI/退出码与测试导入签名；校验是「部分重叠 + 互有独有」 |
| `check_artifacts` 拆分 | **refuted（带修正）** | 方向成立但不能整体成立：先迁语义/测试、`--check-tmp` 改 opt-in detector；拆分模块名避开 `ledger`，入口重导出完整 API（28 个名字）；与基线动作 3 无前置依赖 |

**验证带来的最重要修正**：①账本读取「统一入口」被推翻——`check_artifacts` 的三态/legacy、`import_scan` 的纯函数预览、缺 `plan.md` 审计不是冗余，而是对外语义；②`check_artifacts` 拆分不能叫 `ledger` 模块、不能只重导出 3 个名字；③删 lint 会丢 `has_k8s` 对权限账本「当前层」的语义；④`--check-tmp` 是公开 CLI，不是「零消费者死代码」。这些修正已写入 M3/S1/D1 与阶段 1/2。

---

## 7. 分阶段重构路线图

> 原则：先建立保护网，再删死代码，再统一真相源，最后才动运行时语义。每个阶段独立可回滚；阶段之间用 `make check` + 全量测试 + golden 输出验收。

### 阶段 0｜保护网与基线（1–2 天）

- **目标**：让后续每个改动都有可对比的「之前/之后」。
- **动作**：
  1. 打基线 tag（当前仓库 0 tag）：`pre-refactor-2026-12-13`。
  2. 为 `ledger render/replay`、`check_artifacts run_rules`、`import_scan` 去重、`routing` 闭包生成 golden 输出（临时目录快照）。
  3. 新增保护测试：`test_encode.py`、真实模板→end 端到端、7 类强制信号、SKILL.md 门禁 == generated 门禁。
  4. 记录当前 `make check`/`unittest`/`coverage` 数字。
- **风险**：golden 快照可能包含环境相关字段（时间/路径）；只比较稳定字段。
- **验证**：新增测试全绿；golden 可在 HEAD 重现。
- **回滚**：删除新增测试/tag，无生产代码变化。

### 阶段 0.5｜兼容与归一（1–2 天，需 owner 确认默认行为）

- **目标**：让 29 个真实交战（93% legacy、93% 无事件流）不被新检查器误伤；把「严格」限定在 opt-in event/v3 模式。
- **动作**：
  1. 读层识别契约版本（无标记/v2/v3）、账本列数（10/13/历史 4–8 列）、状态列「枚举 + 自由文本」；提供 `normalize_status`/`normalize_headers`。
  2. legacy 模式默认 WARN（结构缺失、列不符、状态带备注不再 FAIL）；v3/event 模式保持严格。
  3. 事件流 opt-in：`new_engagement` 不强制创建/使用事件流；27/29 无流交战不要求迁移；`skill_gap`/`ready_frontier` 在无流时按表且只提示。
  4. `workbench`/`manifest`/`ledger-report` 移出默认流程，保留显式命令。
  5. 用 29 个真实交战做只读回放，记录 legacy 模式下的 FAIL/WARN 数量变化；建立「真实产物回归样本」。
- **风险**：legacy 放宽会掩盖真实问题；需要在报告中区分「格式 legacy」与「证据缺失」；默认行为改变需 owner 确认。
- **验证**：29 个真实交战回放不崩溃；legacy FAIL 数显著下降且证据缺失仍报；v3/event 样本仍严格；`make test` 全绿。
- **回滚**：`--legacy-warn`/配置开关；默认严格模式可一键恢复；文档单文件回滚。

### 阶段 1｜修漂移与死配置（2–3 天）

- **目标**：消除「按文档做会得到相反结论」的高危矛盾，不改变正常路径行为。
- **动作**：
  1. `SKILL.md:69/106` v2→v3；更新回退/续战文案。
  2. `SKILL.md:128-140` 补 `intranet-pentest-advanced`；加一致性测试。
  3. `ready_frontier` manual 条件改为「显示但不 blocked」或实现显式 `--confirm-end`；同步 `execution-graph.md:61` 与 `test_ready_frontier.py:142`。
  4. `shell_obtained` 改为账本/通道/findings 多来源 OR，或改文档；`env_map_updated` 加「取得 shell 后」条件。
  5. 空事件流统一按「无流」：`new_engagement` 不创建空文件，或 `skill_gap` 空文件回退表。
  6. `--check-tmp` 改写为独立 detector，输出走 warnings；删 `lint` 调用。
  7. `requires` 语义拆分或明确；`rapid-checklist` 先降为 `pentest-flow`。
  8. `skill.schema.json` 决策：接线（补 `consumes/produces`、删 `provides`）或删除。
- **风险**：v2→v3 会让旧产物从 legacy 变 strict；需要 `--allow-legacy` 兜底。manual 语义改变会影响 `cleanup` 就绪。
- **验证**：`make check` + 全量测试；新增门禁一致性测试；用 v2/v3 样例产物验证。
- **回滚**：按文件 `git revert`；保留 `--allow-legacy` 兼容。

### 阶段 2｜死路径与重复解析（3–5 天）

- **目标**：删 540 行死路径，统一 4 个解析/读取入口。
- **动作**：
  1. 迁移 K8s/env-map/通道测试到 `run_rules`，补 `has_k8s` 对权限账本「当前层」的触发；把 `--check-tmp` 的 /tmp 较新文件扫描改为独立 warning/detector 并更新 `tools/README`；删 `lint`/`lint_skeleton`/`check_v3_tables`/`check_env_map` 与不再适用的旧用例（先迁 22 个）；删 8 个死常量。
  2. `check_artifacts` 改用 `shared/md_table.py`；`import_scan` 预览保留 `ledger_state(plan_text)` 纯函数签名，只复用共享解析/取号规则，并加 preview vs `--append` 的一致性测试；`plan_edit` 复用 `md_table` 切分；`ready_frontier` 增加只读 `reconcile(work)`（表 vs 事件流差异），无流按表、有流不一致时报错或用重放行，不改成读事件流。
  3. 抽 `tools/skill_meta.py`（frontmatter/词表/闭包校验），`gen_router`/`check_contracts` 共用。
  4. 抽 `shared/evidence.py`（统一哈希 `sha256:`、忽略清单）；`evidence_manifest` 排除 ledger 自身文件。
  5. `build_index`/`check_data` 合并内部解析；`reference_index`/`gen_reference_index` 合并 plumbing。
  6. `_artifact_ids` 从 `data_producers` 派生；`minimal_set` 并入 `closure_seeds`；删 `default_requires`。
- **风险**：解析器统一会改变边界行为（转义、列数、空表）；需要 golden/规则矩阵。
- **验证**：`test_rule_matrix` 57/58、golden 输出、`make check`、全量测试；对含 `\|` 的表格做专门用例。
- **回滚**：按模块回滚；保留旧解析器的兼容 shim 一个版本。

### 阶段 3｜拆大模块（3–5 天）

- **目标**：把 2,283 行/1,888 行拆成可维护的同级模块，CLI 不变。
- **动作**：
  1. `check_artifacts` 拆 structure/tables/findings/ledger/skills/artifacts/hash/cli；入口重导出 `DETECTORS/Context/run_rules`；保持 `runpy.run_path` 兼容。
  2. `ledger` 先切 `skill_gap` 依赖（共享 helper 下沉），再拆 store/view/audit/CLI；保留 `ledger.py` 门面。
  3. 拆 `test_check_artifacts`/`test_ledger`；提取 `tests/fixtures/` 公共 plan 片段。
- **风险**：`runpy` 下相对导入陷阱；测试 111 处引用 `check_artifacts.*`；拆分可能引入循环依赖。
- **验证**：CLI 端到端（所有子命令/参数）、`test_rule_matrix`、golden、覆盖率按模块统计。
- **回滚**：单文件/单模块 `git revert`；保留入口 shim。

### 阶段 4｜构建/CI 收敛（2–3 天）

- **目标**：`make check` 10→5/6，CI 只跑必要的组合。
- **动作**：
  1. 合并 `check_links`/`check_skill_args`/`[Sxx]` 到 `check_contracts`；`check_skill_budget` 移夜间。
  2. `make check` 目标 6 条；`check_data` 保留阻塞（5 秒可接受）。
  3. CI：`test` 双版本，`lint`/`check`/`coverage` 仅 3.12；加 cache/concurrency/timeout。
  4. `pre-commit` 接 CI 或删除。
  5. 覆盖率门槛 72→78–80；补 omit 脚本测试；`ai-mcp-security/scripts` 纳入 lint/coverage。
- **风险**：合并检查会隐藏失败定位；保持子命令可单独运行。
- **验证**：CI 绿；`make check` 时间与失败信息；覆盖率报告。
- **回滚**：Makefile/CI 单文件回滚。

### 阶段 5｜产品精简（owner 决策，3–5 天）

- **目标**：降低实战流程成本，不改授权/证据标准。
- **动作**：
  1. `skill_gap`/`ready_frontier` 从 SKILL.md/handoff/README 的「必须」改为「可选诊断」；保留 5 条硬依赖文字；`skill_gap` 先解耦再降级。
  2. 账本：双模式——legacy/table 默认可编辑 + 读层归一；新交战 opt-in event（事件唯一写路径、表投影）；CLI 减少必填参数；`freeze`/`audit`/`report` 仅 event/deliver；pause 状态修复。
  3. `ready_frontier` 若保留，只做 3 个关键节点（利用投递前、横移前、清理前）的硬依赖诊断；删除 rate_plan/risk 排序。
  4. README/设计原则同步：把「按需加载完整闭包」改为「按信号 + 静态依赖；闭包查询为可选」。
- **风险**：改变 README 承诺与用户预期；`cleanup`/`freeze` 语义变化；需要真实交战 dogfood。
- **验证**：用一份样例交战走「开始→逐行→继续→结束→交付」，统计命令数/失败次数；对比重构前。
- **回滚**：保留 `--legacy-flow`/`--audit-mode` 开关一个版本；文档同步回滚。

### 阶段 6｜知识层整理（持续，低优先）

- **目标**：消除三处集中副本，改善导航；默认保留知识本体。
- **动作**：
  1. secknowledge 33 个副本：逐篇确认独有章节→并入规范源→改指针；保留 2 篇独有。
  2. intranet 整合文件：以 playbook 01–12 为源生成或删除；修 SKILL.md 行数/篇数。
  3. Web 三套入口：按攻击类选权威源；删手工分类索引；生成索引加类别列。
  4. `_shared` 生成域级 INDEX；`SKILL.md` 的 `## 目录` 指令改为「大 reference 的目录」。
  5. 合并 android→client-reverse、ctf-crypto→crypto-toolkit（保留触发词）。
  6. frontmatter 扩展字段逐项接线或删除；`requires_target` 要么实现要么移除。
- **风险**：知识删除不可逆；必须以「独有内容清单」为依据，先合并再删。
- **验证**：`check_links` 0 断链、`check_contracts --strict-refs`、技能加载 smoke（每个 SKILL.md 的引用可解析）。
- **回滚**：知识文件用 git 历史恢复；技能合并保留独立触发词。

---

## 8. 反例、风险与不确定性

1. **「55% 冗余」不能直接当删除目标**。基线按宽口径估算新增行约 55% 是「同一事实的第二种表达或对其检查」；复核后按新增行去重为 5,016/9,064=**55.3%**（稳健区间 51.8%–57.1%），原推导 59.5% 存在生成器总行/新增行重复计数。更重要的是把「机械生成物（低风险）」与「手写重复/独立实现（高风险）」分开；真正需要优先消除的是后者：4 份表解析、2 份 frontmatter、3 套证据、4 条账本读取、6 份路由表达。把生成物也当冗余删掉，会破坏 `cp -a` 安装与运行时读取。
2. **单一真相都不成立：要双模式**。把表升为唯一真相会破坏 event 模式的哈希链/审计；强制「事件唯一写路径」则与 27/29 真实交战无事件流冲突。推荐 legacy/table 模式（默认可编辑、读层归一、WARN）＋ opt-in event 模式（事件唯一写路径、表投影、严格审计）；两者共用一个 `read_state`。
3. **不要把账本读取统一成 `load_ledger_state`**。对抗验证已 refuted 这个简化：`check_artifacts` 需要「无流/空流/有流」三态来保持 legacy 与 `--json ledger_source`，损坏流要产出 `ledger.stream.parse` 而非崩溃，缺 `plan.md` 仍要报 `structure.plan.exists`；`import_scan` 预览是纯函数并容忍缺 `plan.md`；把 `skill_gap` 反向接到 `ledger` 还会形成双向依赖。正确做法是抽 `read_state(work, allow_missing, tolerate_broken)` 并保留各消费者语义。
4. **薄封装不是都该保留**。基线说薄封装是正确模式、不应误删；复核发现只有 `check_artifacts` 有子进程测试消费者，其余 4 个零消费者。保留模式正确，但应按实际使用删除或合并 dispatcher；删除前确认人工工作流。
5. **知识层删除风险最高**。secknowledge 33/35、intranet 整合文件看起来是副本，但包含率不是 100%（86.8%–98.9%），可能存在独有段落；必须逐篇比对独有内容，先并入规范源再删。
6. **Windows 锁未验证**。`ledger.stream_lock` 的 `msvcrt` 分支约 12 行、`pragma: no cover`，CI 仅 ubuntu；实战主力是 WSL/Windows。并发锁的行为不能只靠 POSIX 测试推断。
7. **README 是产品承诺**。「按需加载完整闭包」「账本可重放」「freeze 后冻结」都是 README 的核心卖点；把门禁/账本降级是产品变更，不是纯重构。需要 owner 明确，并同步 README/设计原则。
8. **没有真实交战日志**。本报告能证明「流程成本与语义矛盾」，不能证明它们就是「实战变差」的唯一原因；目标难度、模型版本、网络环境都可能影响。建议阶段 5 用一份真实样例交战做 before/after 度量。
9. **无 git tag/分支保护**。当前仓库 0 tag，重构回滚点只能靠 commit hash；阶段 0 必须先打 tag，并按阶段分支。
10. **生成物必须入仓**。`cp -a skills/.` 是安装方式，运行时读 `artifact-contract.json`/`routing.generated.json`/`execution-graph.generated.json`/模板；不能把这些改成「安装时生成」，除非同时改安装脚本与所有客户端文档。
11. **`meta/skill.schema.json` 不是「一接就灵」**。26/26 当前可通过，但它建模的是旧形状（`provides` vs `produces`，缺 `consumes/produces`）；先修 schema/字段语义，再决定是否引入 `jsonschema` 开发依赖。

---

## 附录 A：既有评估断言校验表

> 说明：`confirmed` = 复核成立；`partial` = 方向成立但数字/口径需修正；`refuted` = 不成立或结论相反。

| 基线断言 | 复核 | 实测/修正 |
|---|---|---|
| 18 提交、98 文件、+9064/−207 | **confirmed** | `git rev-list --count 4dde26e..HEAD` = 18；`git diff --numstat` 合计 98/9064/207 |
| §1.2 references+meta 记为 1564 | **refuted** | 实际 **1859**（references 1585 + meta 274）；分项和应为 scripts 3227 + tests 2874 + references/meta 1859 + tools 970 + 26 SKILL 113 + 其他 21 = 9064；scripts 删除应为 65，不是 9 |
| 新增约 55% 冗余 | **partial（数值成立，算法需重写）** | 原分项相加实为 5,395/9,064=59.5%，且四个生成器用了 HEAD 总行（1,175）而非新增（613），与检查器 970 重复计数；按新增行去重后 5,016/9,064=**55.3%**，稳健区间 51.8%–57.1%。结论成立，但应拆分「机械生成物（低风险）」与「手写/独立实现重复（高风险）」 |
| 3 个精简动作 | **partial** | 动作 1「表为主」与完整性设计冲突（refuted，建议改为双模式：legacy/table + opt-in event）；动作 2 方向成立但 `skill_gap` 不能按叶子删（需先解耦），`ready_frontier` 可整删；动作 3 的 10→4 有两个误配，目标应为 10→5/6 |
| 表解析 4 份 | **confirmed** | 4 份；另有转义/列数不一致（import_scan 10 列 vs 账本 13 列） |
| 账本状态校验 3 套 | **partial** | 迁移表只有 1 张（`ledger.ALLOWED_TRANSITIONS`），被命令层、审计层、检查器三层复用；真正重复的是 4 条读取路径 |
| 技能加载 4 处 | **confirmed** | 4 处 + 空流三语义 |
| 证据存在 5 处 | **confirmed** | 5 处；哈希实现 3 份、格式 2 种；manifest 把 ledger 自身文件当证据 |
| 账本读取 3 套语义 | **partial** | 实际 4 条（ledger、check_artifacts、ready_frontier、import_scan；skill_gap 双读） |
| 路由 5 层 | **partial** | 实为 6 份表达（含 check_artifacts 硬编码信号） |
| 执行图 3 处文字 + 1 处实现 | **confirmed/更严重** | 17 条件/13 动作（基线说 10 个条件不准确）；5 条硬依赖只编码 3 条；manual 条件死锁 |
| 产物契约 3 处表达 | **partial/refuted** | schema.md 是生成物，不是手写；真实漂移在 SKILL.md:30 的权威指向与 v2 文本 |
| `meta/skill.schema.json` 零消费者 | **confirmed** | 零消费者；26/26 可通过；`provides` vs `produces`、缺 `consumes/produces`；`requires` 语义与 schema 注释矛盾 |
| SKILL.md 手写门禁 8 vs routing 9（缺 intranet） | **confirmed** | 实测 9 vs 8，缺 `intranet-pentest-advanced` |
| v2/v3 漂移 | **confirmed** | SKILL.md:69/106 写 v2；契约/模板 v3；`check_artifacts.py:383` 判 v2 无流为 legacy |
| pause 不改状态 | **confirmed** | `cmd_pause` 只写事件；replay 只改「下一步」；WIP 仍计 testing |
| freeze 不可逆 | **confirmed** | 无 unfreeze 事件/命令；误冻结只能改 JSONL/重建 |
| 测试 82% 在治理代码 | **partial** | 指「本轮新增测试」成立；原 81.6% 算式把 `test_check_contracts` 总行 231 当新增，实际新增 143；按六文件新增为 2,258/2,874=**78.6%**，把检查器测试计入为 2,794/2,874=**97.2%**；全量治理/实战约 49:51；lint 死路径 34 用例/297 行 |
| 测试 6357 行/405 用例 | **confirmed** | 实测 6,357 行/405 用例；全量 7.3–8.5 秒 |
| make check 10 条约 4.66 秒 | **partial** | 条数 10 confirmed；实测 5.6–6.7 秒（环境差异）；check_data 占 74% |
| 覆盖率门槛 72% | **confirmed** | 实测 81.0%；omit 388 行；计入后约 75.6% |
| ledger.py 1888 行/15 子命令/45 参数 | **confirmed** | 实测一致；另有 4 条读取路径、2 份事件解析、3 套空流语义 |
| check_artifacts.py 2283 行，lint 约 390 行 | **partial** | 2283 confirmed；旧路径合计 540 行/417 语句（lint 390 + check_v3_tables 97 + check_env_map 38 + lint_skeleton 15） |
| 薄封装应保留、不应误删 | **partial** | 模式正确，但仅 `check_artifacts` 有自动化消费者；其余 4 个零消费者 |
| reference_index 与 gen_reference_index 应合并 | **partial** | 输出不同（文件内 TOC vs 技能级 INDEX）；应合并共享 plumbing 并改名，而非合并产物 |
| `artifact-schema.md` 手写 | **refuted** | 首行 DO NOT EDIT，`gen_artifacts` 生成，`--check` PASS |
| 每个 SKILL.md 有 `## 目录` | **refuted** | 0/26 个 SKILL.md 有该章节；`## 目录` 只在 13 个 >800 行 reference |
| 执行图 10 个条件 | **refuted** | 17 个条件/13 个动作；可能是把 10 种 test 语义误记为条件数 |
| check_skill_budget 108 行 | **refuted** | 实为 136 行；41 项上限覆盖 5 个技能目录成立 |
| 技能知识零增量 | **confirmed** | 25 个非 entry SKILL.md 各 +2/−0；新增 references 只有 20 个 INDEX（317 行）与 execution-graph 文档；无 payload/工具链/漏洞方法增量 |
| workbench 契约 `when: always` 但未接线 | **confirmed/new** | `artifact-contract.yaml:18` 声明；SKILL 只写 `focus`，`check_artifacts` 不检测；`new_engagement` 与 `ledger.render_workbench` 两种结构 |
| `routing.yaml groups` 有消费者 | **refuted** | `routing.yaml:97-107` 的 `groups` 无生成器/运行时读取；`gen_router.py:147-170` 不输出 |
| `routing.generated.json` 含 mandatory | **refuted** | JSON 无 `mandatory` 键；`check_artifacts.py:502-518` 只能解析 Markdown 表 |

---

## 附录 B：关键证据索引

### 运行时/账本

- `skills/pentest-flow/scripts/ledger.py:46`（import skill_gap）、`:152-259`（锁/存储）、`:252-259`（整表重写）、`:321-366`（append 后 render）、`:477-560`（replay/render）、`:563-573`（load_ledger_state）、`:690`（require_skill_loaded）、`:1049-1064`（pause）、`:1271`（freeze）、`:1328-1708`（审计）、`:1765-1884`（CLI）。
- `skills/pentest-flow/scripts/skill_gap.py:66-88`（事件读取）、`:114-130`（requires 闭包）、`:161-163`（空流）、`:171-187`（data_gaps）。
- `skills/pentest-flow/scripts/import_scan.py:174-206`（预览表解析）、`:223-241`（10 列）、`:244-246`（append 走 ledger）。
- `skills/pentest-flow/scripts/plan_edit.py:35,52-57`（禁写账本/技能章节）、`:98-160`（表解析）。
- `skills/pentest-flow/scripts/evidence_manifest.py:37-75`（哈希/manifest 全量扫描）、`:174`（verify_findings）。
- `skills/pentest-flow/scripts/new_engagement.py:81`（创建空 ledger.jsonl）、`:19-38`（内联 workbench）。

### 检查器/契约

- `skills/pentest-flow/scripts/check_artifacts.py:34-72`（常量）、`:106-141`（表解析）、`:181-317`（旧检查）、`:483-594`（硬编码信号/强制门禁）、`:550-594`（7 类信号）、`:674-782`（证据/账本规则）、`:1249-1252`（hash 规则）、`:1653-1677`（run_rules）、`:1697-2086`（lint 390 行）、`:2089-2171`（hash 实现）、`:2174-2280`（main/`--check-tmp` 过滤）。
- `meta/artifact-contract.yaml:3`（v3）、`:25-32`（required_sections 7）、`:42-58`（attack_ledger）、`:137-140`（findings）、`:368-372`（hash.verify）。
- `meta/skill.schema.json:29-38`（requires 注释/provides）。
- `tools/gen_artifacts.py:21-24,253-266`（生成 JSON/schema/模板）。
- `skills/pentest-flow/references/artifact-schema.md:1`（DO NOT EDIT）。
- `skills/pentest-flow/SKILL.md:30`（schema.md 权威）、`:69/106`（v2）、`:128-140`（8 个门禁）、`:213-244`（5 条硬依赖/门禁调用）。

### 路由/调度

- `meta/routing.yaml:5`（default_requires）、`:8`（mandatory 9）、`:28-47`（minimal_set 与 closure_seeds 重复）、`:50-59`（data_producers）。
- `meta/execution-graph.yaml:8-25`（17 条件）、`:25`（user_confirmed_end manual）、`:29-145`（13 动作）、`:139-145`（cleanup）。
- `skills/pentest-flow/scripts/ready_frontier.py:147-159`（shell 判定）、`:176-210`（资产覆盖/HTTP）、`:213-241`（全局条件）、`:386-390`（实例展开）、`:401-438`（rate_plan）、`:467-476`（manual→blocked）、`:493-497`（实例就绪）。
- `skills/pentest-flow/references/execution-graph.md:18-27`（4 条硬依赖）、`:40`（shell 写入位置）、`:61`（manual 只显示）。
- `tests/test_ready_frontier.py:142`（manual blocked 断言）。

### 工具/CI

- `Makefile:30-39`（10 条 check）。
- `.github/workflows/ci.yml:13-37`（双版本矩阵）。
- `.coveragerc:8-24`（omit/门槛）。
- `tools/gen_router.py:30-37,83-104,207-237,291-312,354-361`（解析/闭包/路由/preamble/--check）。
- `tools/check_contracts.py:28-38,86-122,125-153,185-278`（解析/图/闭包/引用）。
- `tools/check_data.py:29-105`（CVE 解析）；`tools/build_index.py:35-60`。
- `tools/reference_index.py:26-48,138-174`；`tools/gen_reference_index.py:24-64`。
- `tools/check_skill_budget.py:14-19,43`（5/26 技能）。
- `tools/_artifact_ids.py:8-18`（9 个 ID）。

### 测试

- `tests/test_check_artifacts.py:97-145,237-303,340-382,417-554`（4 个 lint 测试类/34 用例）、`:1164`（mutator）、`:1469-1495`（规则矩阵）。
- `tests/test_ledger.py:180-196`（pause 只断言文本）、`:724-779`（并发 fcntl）。
- `tests/test_plan_edit.py:47`（禁写账本）。
- `tests/test_skill_gap.py:117-139`（事件覆盖表）。
- `tests/test_docs_consistency.py:39-61`（文档锁定）。
- `tests/test_artifact_contract.py:64-67,94-103`（DETECTORS/item_names 一致性）。

### 技能/知识

- `skills/pentest-flow/references/_shared/README.md`（共享知识根规则）；`_shared/` 49 文件/10,950 行。
- `skills/secknowledge-skill/references/ai-app-prompt.md:3`（拆自 ai-app-app）；`skills/ai-mcp-security/references/ai-app-security.md:3-4`（同源合并）。
- `skills/intranet-pentest-advanced/references/06-intranet-and-host-operations-integrated.md:3,181-198`（内嵌 playbook 01–11）。
- `skills/web-security-advanced/references/web-playbook-index.md`（23/25）；`web-playbook-24/25` 存在。
- `skills/k8s-container/SKILL.md:32`（808 vs 826）；`skills/intranet-pentest-advanced/SKILL.md:92`（2315 vs 2466）。
- `skills/rapid-checklist/SKILL.md:7`（requires 6）；`skills/reporting/SKILL.md:9`（produces 空）；`skills/k8s-container/SKILL.md:8-9`（env_map 双肩）。
- `meta/skill.schema.json`（零消费者）；`skills/*/SKILL.md` frontmatter（8 个字段零消费）。

---

## 附录 C：审计覆盖与方法

### C.1 覆盖的子系统

| 子系统 | 覆盖方式 | 主要输出 |
|---|---|---|
| 运行时账本 | 逐函数 AST/行号、调用链、死代码 | 12 条 findings |
| 检查器/契约 | 规则矩阵、lint 路径、契约消费 | 12 条 findings |
| 工具/CI | 17 脚本矩阵、计时、覆盖率 | 12 条 findings |
| 路由/调度 | 6 层表达、闭包、执行图语义 | 12 条 findings |
| 技能知识 | 26 SKILL.md、359 references、重复检测 | 12 条 findings |
| 测试 | 21 文件/405 用例、锁定面、覆盖缺口 | 12 条 findings |
| 全项目真相源 | 全仓 grep/矩阵、文档漂移 | 见附录 A/§2 |
| 基线数字 | git diff、行数、计时、覆盖率 | 见附录 A |
| 真实交战采用率 | `/root/DSH/Work` 29 个目录的只读聚合 | §2.7 |

8 路 survey 共返回 96 条 findings（每路 12 条）；从中按「high 严重度 + delete/merge/split」排序取前 8 条做对抗验证（每条一个独立验证员，尝试推翻而不是确认）。验证结论与主审采纳情况见 §6 的「对抗验证」标注。

### C.2 复现命令（只读）

```bash
# 规模
wc -l tools/*.py skills/pentest-flow/scripts/*.py tests/test_*.py meta/*
git diff --numstat 4dde26e..HEAD | awk '{a+=$1;d+=$2;f++} END{print f,a,d}'

# 门禁/测试
make check
python3 -m unittest discover -s tests -p "test_*.py"
.venv/bin/coverage report

# 生成物一致性
python3 tools/gen_router.py --check
python3 tools/gen_graph.py --check
python3 tools/gen_artifacts.py --check
python3 tools/gen_reference_index.py --check
python3 tools/check_contracts.py --strict-refs
python3 tools/check_links.py
python3 tools/check_data.py --check

# 关键计数
grep -c '^  - id:' meta/artifact-contract.yaml          # 规则
grep -c 'def test_' tests/test_*.py                    # 用例
grep -n 'add_parser' skills/pentest-flow/scripts/ledger.py | wc -l
grep -rn 'def test_' tests/test_check_artifacts.py | wc -l
```

### C.3 不确定性

- 没有 `Work/OC-*` 实战产物，无法量化「命令数/失败次数」的真实变化；建议阶段 5 用样例交战做 before/after。
- Windows `msvcrt` 锁未实机验证；CI 仅 ubuntu。
- 知识层重复率基于长行集合包含率，非逐段语义比对；删除前需人工确认独有章节。
- `make check`/测试耗时随环境波动（本次 5.6–6.7 秒/7.3–8.5 秒）。
- 部分 findings 依赖子代理的静态阅读；主审已对关键行号做抽样复核，但未逐行重读 2,283 行检查器。

---

*报告完。除本文件外，仓库未做任何修改。*
