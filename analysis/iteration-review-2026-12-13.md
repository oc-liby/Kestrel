# Kestrel 迭代评审：实战方向评估与冗余量化

- 评审日期：2026-12-13
- 评审范围：`4dde26e`（2026-12-04 20:13）→ `092a0f4`（2026-12-11 00:19），18 个提交，98 个文件，+9064 / -207 行
- 评审问题：作者体感「实战下越来越差」；本轮改动方向是否正确？冗余设计有多少？
- 方法：只读代码与 git 取证（`git show` / `grep -n` / `wc -l` / 逐文件通读），并交叉核对 2026-12-13 三路并行审计（账本体系、检查器链、跨文件重复源）的结果；其余方向（执行图、路由、流程增量、测试）以主审一手取证为准。
- 限制：`/root/OC` 下没有 `Work/OC-*` 实战产物，无法用实战日志直接复盘；结论基于流程文档与代码结构的成本分析。已核对 `~/.claude/skills` 安装目录与 HEAD 完全一致（ledger.py 1888 行、ready_frontier.py 599 行、skill_gap.py 257 行、check_artifacts.py 2283 行），可排除「安装版本漂移」这一外因。

---

## 0. 结论摘要

**方向判断：治理方向本身有价值，但主次颠倒了。**

这轮 +9064 行里，**实战知识增量约等于 0**：25 个技能的 `SKILL.md` 只各加了 2 行 `consumes/produces` 声明（共 50 行），没有新增任何 payload、技巧、工具链或漏洞方法；其余新增全部是流程、门禁、生成器、检查器与测试。作者用「更严的流程」去解决「实战体验变差」，边际收益为负——流程成本已经大于它防漏带来的收益。

八个细分方向的裁定（详见 §2）：

| 方向 | 对实战的净效应 | 裁定 |
|---|---|---|
| 账本行级模型（攻击面/状态/技能/证据） | 防重复打点、防漏测、可续战 | **增强，保留** |
| 事件流重放（`ledger.jsonl` 唯一真相源） | 每次记账必须过脚本，手改表被禁；脚本失败即动作阻塞 | **负担，收窄** |
| 哈希链 / 冻结 / 审计报告 / repair | 交付合规能力，默认流程多 4 道强制调用；freeze 不可逆 | **负担，移出默认流程** |
| 执行图（`execution-graph.yaml`） | 5 条硬依赖是有效纪律；用图+生成器表达属重复建设 | **规则保留，实现收窄** |
| 就绪前沿 + 限速分片 | 脚本只输出建议、不控制发包；误判会真阻断动作 | **负担，删运行时强制** |
| 技能依赖闭包 / `skill_gap` | `consumes/produces` 标注有信息价值；加载前强制跑脚本是多余门禁 | **标注保留，运行时调用删除** |
| 行级技能门禁（未加载不得 start） | 推荐技能有价值；阻断 start 把加载与动作准入耦合，且三处重复校验 | **降级为提示** |
| 检查器扩张 / 测试门禁 | 对实战零直接影响；对迭代是持续成本；新增测试 82% 在保护本轮治理代码 | **合并/停止扩张** |

**冗余规模：新增行中接近一半是「同一事实的第二种表达，或对第二种表达的检查」。**

- 新增 9064 行构成：运行时/检查脚本 4197 行（46%）、测试 2874 行（32%）、文档与生成物 1564 行（17%）、技能声明与配置约 200 行、README 等 21 行。
- Markdown 表解析有 **4 份独立实现**；账本读取有 **4 条路径（两份事件流解析 + 重放合成 + 直读表）、6 组重复校验事实**；路由信息有 **5 层真相源**；执行图规则有 **3 处文字 + 1 处实现**；产物契约有 **3 处表达**且已出现 v2/v3 漂移；`meta/skill.schema.json` **零消费者**。
- 同一条「技能加载」事实有 **6 道检查**；「证据存在」有 **5 道**；「结束」有 **5 道**。门禁叠门禁是实战变慢的直接机制。
- 逐行测试循环的固定命令数从基线的 **2 条增至 5 条**（+150%）；结束阶段从 **1 条增至 4 条**。一次 30 行的普通交战按文档要求会多出约 90 条脚本命令，每条都有失败面。

**3 个精简动作（按收益排序）**：① 账本降级为「表为主、事件为日志」；② 删除运行时调度门禁（`skill_gap` / `ready_frontier`），保留 5 条静态硬依赖；③ 合并检查器与索引（`make check` 10 → 4 条）。三条都不触碰授权体系（`constitution.md` / `roe.yaml`）。

---

## 1. 本轮改动的真实构成

### 1.1 提交节奏

| 日期 | 提交数 | 主题 |
|---|---|---|
| 2026-12-05 | 1 | SKILL.md 位置参数失败路径加固（`6e90a84`） |
| 2026-12-10 | 14 | 技能依赖声明、闭包生成、`skill_gap`、执行图、就绪前沿、REFERENCES 索引、账本工作台、事件流、审计报告、哈希链冻结 |
| 2026-12-11 | 3 | 事件流成为唯一真相源（`042bdd4`）、边界修复（`0a0b259`）、并发锁/repair/限速权重（`092a0f4`） |

12-10 一天 14 个提交，12-11 三个提交（2 个 fix + 1 个 feat）全部在收口前一天的改动；两个 fix 的正文均写明「评审/复核反馈」，没有一个是测试发现的。这是典型的「先加体系、再补漏洞」节奏，修复成本本身也说明体系复杂度已高。

### 1.2 新增行按目录

| 目录 | 新增 | 删除 | 说明 |
|---|---:|---:|---|
| `skills/pentest-flow/scripts/` | 3227 | 9 | ledger 1888、ready_frontier 599、skill_gap 257、check_artifacts +324 等 |
| `tests/` | 2874 | 67 | test_ledger 1023、test_ready_frontier 606、test_skill_gap 267 等 |
| `skills/*/references/` + `meta/` | 1564 | 2 | 生成物、INDEX、契约、文档 |
| `tools/` | 970 | 19 | 生成器与检查器 |
| 各技能 `SKILL.md` | 50 | 0 | 25 个技能各 +2 行 `consumes/produces` |
| `pentest-flow/SKILL.md` | 63 | 9 | 流程规则净增 54 行 |
| README / Makefile / .coveragerc | 21 | 0 | |

**关键事实：技能正文与知识库没有实质新增。** `git diff --numstat 4dde26e..HEAD -- skills/` 中，除 `scripts/`、`references/`、`SKILL.md` 外没有任何文件变化；25 个 `SKILL.md` 的改动全部是 frontmatter 两行依赖声明。20 个新增 `references/INDEX.md`（317 行）是目录索引，不是知识。

### 1.3 环境与门禁现状

- `~/.claude/skills` 下各脚本行数与仓库 HEAD 一致，不存在「仓库改了、客户端没装」的漂移。
- `.pre-commit-config.yaml` 只跑 ruff + YAML/JSON 语法检查，且本地未安装 hook；CI 也不调用 pre-commit。实际提交只靠作者手动 `make check`，生成物过期只能等 CI 发现。
- CI 在 Python 3.11/3.12 双版本跑 lint → check → test → coverage；coverage 只跑 3.12。
- `make check` 实测 10 条命令，约 3.8–4.7s（不同机器/负载）；其中 `check_data` 约 2.8–3.4s，占 72–75%，其余 9 条合计约 1.2s。
- SKILL.md 硬规则词频：不得 20→24、必须 31→36、禁止 1→2（合计 52→62）；按行计 39→48，新增 9 行硬规则，集中在开始测试、写结果、切换方向、结束四个高频动作上。SKILL 全文 310 行、约 6.7k tok。

---

## 2. 逐方向评估（含链条证据）

### 2.1 账本行级模型 —— 增强实战，保留

**机制**：`plan.md` 的 `## 攻击面账本` 逐行记录资产/端口/服务/接口/方法/类别/状态/技能/证据/下一步；状态枚举 7 个（`untested/testing/confirmed/candidate/negative/blocked/n/a`）。

**证据链**：
- 表定义与状态枚举：`meta/artifact-contract.yaml:42-120`（`tables.attack_ledger`，状态列与证据列约束）。
- 状态机：`skills/pentest-flow/scripts/ledger.py:65-75`（`ALLOWED_TRANSITIONS`，7 状态、10 条合法迁移）。
- 流程要求：`skills/pentest-flow/SKILL.md:263-269`（每个资产/端口/接口至少一行，测试后立即更新）。
- 引入提交：`7794e30`（账本工作台与行级技能门禁）。

**判断**：这是本轮唯一直接增强实战的方向。它解决的是 agent 真实痛点：重复扫同一接口、结论散落在对话里、交接丢失。建议保留，甚至应作为核心资产继续打磨。

**两个需要修的点**：
- `WIP_LIMIT = 2`（`ledger.py:64`）与 `SKILL.md:193`「同时 testing 不超过 2 行」在并行交战中过紧，建议降为提示。
- **`pause` 不改变状态**（见 §3.7），导致「离开 testing」与文档语义相反，WIP 名额被暂停行永久占用。

### 2.2 事件流重放 —— 流程负担，收窄

**机制**：`evidence/ledger.jsonl` 成为唯一真相源；`plan.md` 的账本/技能表只由 `render` 重放生成；`plan_edit.py` 拒绝写这两个章节；手改表会被 `check_artifacts` 的 ledger 规则判 FAIL。

**证据链**：
- 事件流路径与锁：`ledger.py:61-62`；写入：`ledger.py:240,321`；重放：`ledger.py:477,528,551`；8 类事件（`row/import/status/pause/resume/skill_load/skill_set/freeze`）。
- 禁写：`skills/pentest-flow/scripts/plan_edit.py:19,35`（`LEDGER_MANAGED_SECTIONS` 拒绝账本/技能章节）。
- 检查器联动：`check_artifacts.py:708-782`（5 条 `detect_ledger_*`）、`meta/artifact-contract.yaml:403-423`。
- 提交：`319d43c`（事件流与重放）、`042bdd4`（事件流成为唯一真相源）。

**判断**：负担。**记账是副产物，不应成为动作的前置条件。** 基线版本允许手工 Edit / `plan_edit` 一行完成入账；现在必须调用脚本、通过参数校验、等待重放。实战中 agent 最常见的失败是命令参数/路径/Python 环境错误，事件流把「记录失败」升级成「动作卡住」。

**量化**：
- `ledger.py` 共 **15 个子命令、45 个 argparse 参数**。
- 新接口入账 `add` 必填参数从基线的 2 个（`append-row --section/--row`）增至 5 个（work/asset/port/endpoint/category；`cmd_add:964-1000`）。
- 开始测试 `cmd_start:1003-1047` 有 9 类校验：冻结、行存在、已 testing、状态迁移、reopen/force 的 reason、重开依据、WIP 上限、技能已加载（`require_skill_loaded:690,1024`）。
- 写结果 `cmd_result:1084-1119`：状态迁移、证据、blocked 尝试说明、技能已加载（`1101`）。
- 暂停 `pause` 需要 4 个参数（work/row/reason/resume），且不改状态（§3.7）。
- **逐行循环命令数：基线 2 条（`plan_edit append-row` + `set-row`）→ HEAD 5 条（`ledger add` + `focus` + `start` + `result` + `ready_frontier`）；首次还要 `skill_gap` + `ledger skill` 2 条。**
- **结束阶段：基线 1 条（`check_artifacts`）→ HEAD 4 条（`audit --stage end` + `check_artifacts` + `freeze` + `report`）。**

**建议**：允许 `plan_edit` 写表；`ledger.py` 写表的同时追加事件作为审计日志；`render --check` 降级为诊断而非 FAIL 依据。

### 2.3 哈希链 / 冻结 / 审计报告 / repair —— 交付合规，移出默认流程

**机制**：事件行 `prev` 哈希链、`freeze` 冻结受保护章节、`audit --stage active/end`、`report` 生成 `evidence/ledger-report.md`、`repair` 截断末尾坏行。

**证据链**：
- `audit_hash_chain:1583`、`audit_freeze:1602`、`cmd_freeze:1271`、`cmd_report:1730`、`cmd_repair:1282`。
- 14 个 audit 函数：`ledger.py:1328-1643`，主审计入口调用见 `1668-1682`；共 **23 个 finding code**。
- 流程要求：`SKILL.md:208-211`（每轮 `audit --stage active`，结束 `audit --stage end`，用户确认后 `freeze`，交接 `report`）。
- 提交：`e4284ef`（审计与交接报告）、`2079592`（哈希链、冻结、检查器联动）、`092a0f4`（并发锁与 repair）。

**判断**：负担。这些能力服务的是**交付审计与多人接手**，不是「打真实目标」。把它们放进默认实战流程，等于要求每一场交战都产出审计交付物。

**额外的硬缺陷**：
- **`freeze` 不可逆且没有 `unfreeze`**：一旦写入 freeze 事件，所有写账本命令被拒绝，审计还会把 freeze 后的任何状态事件判 FAIL；误冻结只能删事件破坏哈希链或重建交战目录。
- **`repair` 只能截断文件末尾的单个坏行**；中间损坏要求「人工处理」，但没有重建哈希链的命令，实际不可执行。若 agent 回退手工编辑 JSONL，必须自行重算 `prev` 哈希，等于不可恢复。
- 并发锁的 Windows `msvcrt` 分支标了 `pragma: no cover`（0 测试），实战主力是 WSL/Windows，锁行为未经验证。

**建议**：改成 `ledger.py deliver` 或 `--audit-mode` 的可选子命令；默认流程只保留「事件日志存在」。

### 2.4 执行图 —— 规则增强，运行时实现负担

**机制**：`meta/execution-graph.yaml` 定义 10 个条件、若干动作（requires/emits/expand/rate_weight/priority）；`gen_graph.py` 生成 JSON/MD；`ready_frontier.py` 运行时按状态文件计算就绪集。

**证据链**：
- 契约：`meta/execution-graph.yaml`（conditions 与 actions）。
- 生成器：`tools/gen_graph.py`（304 行），生成物 `execution-graph.generated.json/md`。
- 手写解释：`skills/pentest-flow/references/execution-graph.md`（136 行）。
- 流程要求：`SKILL.md:213-219`（每次账本/假设/env-map 更新后运行；只执行就绪集）。
- 提交：`efeab94`（契约与生成器）、`229747d`（运行时与并行规则）、`4080f15`（判定修复）。

**判断**：5 条硬依赖本身是正确的实战纪律——基线→利用投递、假设→验证、凭据→横移、回连→OOB、通道→清理。其中基线→利用、端口覆盖、env-map 重画、敏感降速/排序在基线 `SKILL.md` 已有等价约束（现 `SKILL.md:174`、`136`），`flow.md` 也有阶段顺序；净新增的实质门禁主要是「假设→验证」与「凭据→横移」。把这些规则改写成 YAML + 生成器 + 运行时脚本，是**同一事实的第四种表达**，不是新能力。图与 SKILL 的语义也不一致：`exploit_deliver` 的硬前置是 `asset_baseline_complete + hypothesis_confirmed`，而 SKILL 的强制门禁只要求「加载 `exploitation` + 资产基线完成」；典型 Web 上传 getshell 路径通常不会先写假设表，按图执行会被卡在 `exploit_deliver`，必须先补假设行、跑就绪前沿、验证、再跑一次，至少多 2 次表编辑 + 2 次脚本。若 agent 无视图，这个硬前置等于不存在。规则文字至少 3 处（手写 `execution-graph.md`、生成 `generated.md`、`SKILL.md:213-233`），`ready_frontier.py` 再实现一次；段落级相似度约 0.56。

### 2.5 就绪前沿与限速分片 —— 伪门禁，负担

**机制**：`ready_frontier.py` 解析 `plan.md`/`env-map.md`/`roe.yaml`，输出就绪集、阻塞原因、并行组与「限速分配」；SKILL.md 要求每次更新后运行，并按输出执行。

**证据链**：
- 限速只是建议输出：`ready_frontier.py:397-438`（`build_rate_plan`）与 `528-567`（`format_text` 打印 `max_rate=3000 → xxx=1500（权重1.0）`）；脚本不编写任何扫描器参数，实际发包由 agent 自由执行。
- 流程要求：`SKILL.md:215-219`、`227-229`、`240`。
- RoE 已有全局速率：`SKILL.md:71`（`max_rate: 3000`、`scan_rate: 5000`）与 `176`（扫描默认 `-T4 --min-rate 5000` / `--max-rate 3000`）。
- 提交：`229747d`、`092a0f4`（新增 rate_weight 与敏感降权）。

**判断**：负担。脚本只给出建议，无法阻止、也无法验证 agent 是否按建议发包；这是「看起来严谨」的伪门禁。更严重的是**误判风险**：条件从自由格式 Markdown 表派生（`ready_frontier.py:111-360`），表头缺失或写法不规范就会判 blocked，而 SKILL.md:217 要求「只执行就绪集里的动作」——伪门禁会变成真阻塞。一个具体缺陷：`user_confirmed_end` 条件是 `test: manual`，`ready_frontier.py:463-478` 把 manual 一律放进 blocked——**清理动作永远不在就绪集**，与 `constitution.md` §12.1 的结束清理要求互斥。另一个是多条读取路径的漂移：`ledger.py` 以事件流为准，`check_artifacts` 有事件流时用事件重放，`ready_frontier` 始终直接读 `plan.md` 表，`skill_gap` 事件流优先、缺失时才回退表且自带**第二份事件流解析器**（不校验 seq/prev）；表与事件流一旦漂移，这些工具会给出互相矛盾的「就绪/失败」结论。还有，`dir_bruteforce` 与 `cve_match` 没有 `done_when`，`ready_frontier` 对 per_port 动作只能靠 `done_when` 或（仅 global）`emits` 推断完成——这两类动作每次运行都出现在就绪集，**就绪集永不收敛**，容易重复扫描/重复查 CVE，并长期占用限速权重。

### 2.6 技能依赖闭包与 `skill_gap` —— 标注增强，运行时负担

**机制**：26 个技能声明 `requires/consumes/produces`；`meta/routing.yaml` 定义信号闭包与数据生产者；`skill_gap.py` 在加载前检查「技能闭包是否完整、数据前置是否满足」。

**证据链**：
- 契约：`meta/routing.yaml:28-48`（closure_seeds）、`50-60`（data_producers）、`62+`（category_skills）。
- 运行时：`skill_gap.py:66`（`loaded_from_events`）、`91`（`data_present`）、`114`（`requires_closure`）、`133`（`compute`）。
- 流程要求：`SKILL.md:138-140`（加载前先跑，缺口为 0 才执行）。
- 提交：`3c78e62`（依赖声明与闭包）、`deafd70`（运行时缺口检查）。

**判断**：`consumes/produces` 标注有价值——它让「缺数据时先补数据」可被查询。但「加载任意技能前必须跑脚本」把知识组织变成了准入门禁，多一步且容易失败。数据缺口提示在 `check_artifacts` 的 `skills.consumes_present`（`artifact-contract.yaml` 新增规则）与 ledger audit 中已有事后检查，重复。

### 2.7 行级技能门禁 —— 推荐增强，阻断负担

**机制**：账本行 `add` 时按 `category_skills` 映射推荐技能；`start/result` 时要求该技能已在事件流中加载，否则拒绝。

**证据链**：
- `ledger.py:690`（`require_skill_loaded`）、`1024`（start）、`1101`（result）。
- `check_artifacts.py:728`（`detect_ledger_skill_required`）、`550`（`detect_skill_mandatory_loaded`）。
- 契约规则：`ledger.skill_required`（`artifact-contract.yaml:412-415`）。
- 流程要求：`SKILL.md:195-197`（账本行必须有技能，未加载不得开始测试）。
- 提交：`7794e30`、`042bdd4`。

**判断**：推荐技能是好的（防止 agent 用错方法论）；阻断 start 是坏的（探测阶段的接口往往先打再决定用哪个技能，强制先加载会拖慢节奏）。同一事实被 `ledger.start`、`ledger.audit`、`check_artifacts` 三处校验，重复。建议：`start` 只 WARN，结束时仍可检查（事后合规）。

### 2.8 检查器扩张 —— 仓库开发负担

**机制**：`make check` 串行跑 10 条命令：`gen_router --check`、`gen_graph --check`、`gen_artifacts --check`、`check_contracts --strict-refs`、`check_links`、`check_skill_args`、`reference_index --check`、`gen_reference_index --check`、`check_data --check`、`check_skill_budget`。

**证据链**：
- `Makefile:30-39`（10 条；基线 `4dde26e` 为 8 条，本轮净增 `gen_graph --check` 与 `gen_reference_index --check`）。
- 脚本规模：`gen_router.py` 381 行、`gen_graph.py` 304、`gen_artifacts.py` 334、`gen_reference_index.py` 156、`check_contracts.py` 322、`reference_index.py` 217、`check_skill_args.py` 147、`check_data.py` 137、`check_skill_budget.py` 108。
- 实测约 3.8–4.7s；`check_data` 约 2.8–3.4s（72–75%，解析 2440 个 CVE YAML）。
- **改一行技能正文的实际门禁链：12 步串行**（1 生成器 + 10 check + 1 test）；改一级 reference 13 步；改 >800 行文件的标题 15 步。

**判断**：对实战零直接影响，对迭代是持续成本。`references/INDEX.md` 的生成器与检查器（156 行 + 68 行测试）尤其低价值：索引与 `SKILL.md` 的 `## 目录`、references 目录结构本质重复。

**重要澄清（回应「tools 与 skills scripts 副本」）**：`tools/check_artifacts.py`、`tools/ledger.py`、`tools/ready_frontier.py`、`tools/skill_gap.py` 各约 500 字节，是 `runpy` 薄封装（转发到 `skills/pentest-flow/scripts/`），**不是副本**。这是正确的单一实现模式，不应误删。真正的重复在下面 §3。

**高边际 vs 低边际**（可直接用于合并决策）：
- 保留：`check_skill_args`（防 harness 替换污染 `$1/$@`）、`gen_artifacts`（契约生成物）、`check_contracts`（frontmatter/依赖图）。
- 合并/收窄：`gen_router --check` 与 `check_contracts` 对同一批 frontmatter 重复校验 6 类不变量（其中 3 类完全重复）；`check_skill_budget` 41 项硬编码上限只覆盖 5/26 个技能；`check_data` 全量解析与多数改动无关。

### 2.9 测试门禁 —— 合理，但与治理代码同比例扩张

**机制**：`tests/` 21 个 `test_*.py`、**6357 行**、405 个用例；本轮新增 2874 行（净 +2807，基线 3568 → 6375 含 README）；CI 双 Python 版本跑 lint → check → test → coverage，`fail_under = 72`。

**证据链**：
- `.coveragerc`（`fail_under = 72`，注释基线 73.0%）。
- `.github/workflows/ci.yml`（双版本矩阵、四阶段）。
- 新增测试：`test_ledger` 1023、`test_ready_frontier` 606、`test_skill_gap` 267、`test_check_contracts` 231、`test_execution_graph` 151、`test_gen_reference_index` 68、`test_check_artifacts` +372/-10、`test_gen_router` 等。
- 测试/源码比：0.66（全脚本 9613 行）/ 0.74（coverage 范围 8532 行）。
- 提交 `042bdd4` 正文：「新增约 40 个回归测试」。

**判断**：测试本身是资产。但本轮新增测试中约 **82%**（`1023+606+267+231+151+68 = 2346 / 2874`）在保护本轮新增的治理代码（账本、就绪前沿、技能缺口、契约、执行图），而不是实战技能。测试随负担同比例扩张，会锁定负担、阻碍后续精简。另有 **104 个用例 / 1365 行在测门禁自身**；`check_artifacts` 的旧 `lint` 死路径仍有测试覆盖（见 §3.7），形成了「测试给不执行的代码绿灯」的假保护。

---

## 3. 冗余清单与量化

### 3.1 重复检查逻辑

| 同一事实 | 检查位置 | 证据 |
|---|---|---|
| 账本状态/迁移 | ① `ledger.py` 命令内即时校验（`cmd_start:1003`、`cmd_result:1084`）② `ledger.py` 14 个审计函数/23 个 finding code（`1328-1643`，入口 `1668-1682`）③ `check_artifacts.py` 5 条 ledger 规则（`708-782`；契约 `artifact-contract.yaml:403-423`） | **3 套** |
| 技能是否已加载 | ① `require_skill_loaded`（`ledger.py:690`，调用点 `1024/1101`）② `detect_ledger_skill_required`（`check_artifacts.py:728`）③ `skill_gap.loaded_from_events`（`skill_gap.py:66`）④ `detect_skill_mandatory_loaded`（`check_artifacts.py:550`） | **4 处** |
| 证据存在性/真实性 | ① `cmd_result` 的 `evidence_check`（`ledger.py:1097`）② `audit_evidence`（`ledger.py:1391`）③ `detect_table_evidence_exists`（`check_artifacts.py:674`）④ `detect_findings_evidence_exists`（`1233`）⑤ `evidence_manifest --verify-findings`（`SKILL.md:281`） | **5 处** |
| Markdown 表解析 | ① `shared/md_table.py:11`（被 `skill_gap.py:21`、`ready_frontier.py:21` 直接 import，`ledger.py` 经 `skill_gap` 间接使用）② `check_artifacts.py:106` `parse_section_table`（与 shared 版相似度 0.9，逐字相同却未 import）③ `import_scan.py:174` `ledger_state` 内联分列（不处理 `\|` 转义）④ `plan_edit.py:98/159` `find_table`/`row_cells` | **4 份独立实现**；按 heading 定位另有 8 处（含 `ledger.py:547/624/1244`） |
| SKILL.md frontmatter 解析 | ① `gen_router.py:30` ② `check_contracts.py:28`（正则 + `yaml.safe_load`，逐字相同） | **2 份**；`meta/skill.schema.json` 定义了约束但**零消费者** |
| 账本读取路径 | ① `ledger.py` 事件流（`replay_ledger`/`replay_skills`）② `check_artifacts` 有事件流时重放合成表 ③ `ready_frontier` 始终直接读 `plan.md` 表 ④ `skill_gap` 自带第二份事件流解析（`skill_gap.py:66-88`，不校验 seq/prev），缺失时才回退表 | **4 条路径 / 2 份事件流解析** |
| 路由生成物结构 | `routing.generated.json` 没有 `mandatory` 字段（keys 为 category_skills/closures/data_producers/entry/schema_version/signals/skills），检查器只能解析 `routing.generated.md` 的 Markdown 表；所谓单一机器真相源在结构上落不了地 | 生成器缺输出 |
| 「下一步 3 个动作」排序 | ① `ready_frontier` 按 priority/risk ② `ledger.py next/focus` 按状态优先级（testing→untested→blocked→candidate）+ 行号 ③ `workbench.md` 取 `pending[:3]` ④ `SKILL.md:242` 规定的风险序 | **4 套生成器、语义不同** |
| 路由/强制门禁 | ① `meta/routing.yaml:8`（`mandatory`）② `routing.generated.md/json`（生成物）③ `SKILL.md:128-140`（手写门禁）④ `check_artifacts.py:490-502`（硬编码信号正则 + 解析生成物）⑤ `skill_gap.py:133`（运行时） | **5 层** |
| 执行图规则 | ① `meta/execution-graph.yaml` ② `execution-graph.generated.md/json` ③ `execution-graph.md`（手写 136 行）④ `SKILL.md:213-233` ⑤ `ready_frontier.py` 实现 | **3 处文字 + 1 处实现** |
| 产物契约 | ① `meta/artifact-contract.yaml`（449 行、58 规则）② `artifact-contract.json`（生成 25KB）③ `artifact-schema.md`（手写 217 行、74 行表格） | **3 处**；`SKILL.md:30` 称 schema 为准，检查器实际读 JSON |

### 3.2 check_artifacts 内部的双检查器（本轮审计新增发现）

`check_artifacts.py` 同时存在两套检查逻辑：

- `run_rules`（`check_artifacts.py:1653`）读 58 条契约规则，是 `main`（`2174`）唯一生产路径。
- `lint()`（`1697-2086`，约 390 行）是旧单体检查，只在 `--check-tmp`（`2228-2233`）时调用，且 main 只从结果中筛出「引用临时目录」一类消息，其余结论被丢弃。`tests/test_check_artifacts.py` 仍有 4 处直接调用 `lint`，测试覆盖的是生产不执行的路径。
- 7 组契约常量硬编码在 `check_artifacts.py:34-53`（`REQUIRED_SECTIONS` + 6 组状态/类别常量），与契约 YAML 重复；`REQUIRED_SECTIONS` 6 项与契约 `required_sections` 7 项不一致（少一项），且没有测试锁定常量与 YAML 的一致性。该漂移目前只影响 `lint` 死路径，不影响默认的 `run_rules` 路径，但仍是改契约必同步的隐性成本。

**影响**：同一批规则要修两处，漂移后 agent 收到的 FAIL 口径可能来自契约规则而文档描述的是旧检查器；旧路径的测试绿灯不保护实战。

### 3.3 门禁叠加（从动作到放行要过的关）

**一次「开始测试」**：
1. `skill_gap.py --signal ...`（加载前闭包检查，`SKILL.md:138-140`）
2. 读技能正文 + `references/INDEX.md`（`SKILL.md:146`）
3. `ledger.py skill --name ...`（技能加载记账，`SKILL.md:144`）
4. `ledger.py start --row ...`（技能已加载、WIP≤2、状态迁移、reason）
5. 事后 `check_artifacts --stage active` 仍会查 `ledger.skill_required`、`skills.mandatory_loaded`

**结束一次交战**：
1. `ledger.py audit --stage active`（每轮复盘）
2. `evidence_manifest.py`（证据索引）
3. `check_artifacts.py --stage end`
4. `ledger.py audit --stage end`
5. `ledger.py freeze`
6. `ledger.py report`
7. 用户确认

基线版本是「结束检查表 + `check_artifacts` + 用户确认」。这实际是 **4 层门禁叠加**：SKILL 硬条件 7 条 + `end-checklist` 14 项手工 grep + `check_artifacts` 58 条规则 + `ledger audit` 14 个审计函数（外加 freeze/report）。门禁叠加的直接代价是每个动作/每个阶段都多出脚本调用与失败重试。

### 3.4 模板 / 文档重复与漂移

- **执行图**：YAML 契约 → 生成物 → 手写 `execution-graph.md` → SKILL.md 章节，四处表达同一组硬依赖与排序规则；`expand` 语义在 `execution-graph.md:66-77` 与脚本实现各写一次。
- **路由**：`routing.yaml` → `routing.generated.md/json` → `SKILL.md:128-140` 手写门禁 → `check_artifacts` 信号正则。生成器能保证前两层一致，但**无法检查 SKILL.md 摘要与生成表是否漂移**。实测：SKILL.md 手写门禁 **8 个技能条目**，`routing.yaml:8` mandatory **9 个**，缺 `intranet-pentest-advanced`；只按 SKILL.md 执行的 agent 在内网/横移场景会漏加载，收尾被 FAIL。
- **契约**：`artifact-contract.yaml` → `artifact-contract.json` → `artifact-schema.md`。`SKILL.md:30` 说「产物格式以 artifact-schema.md 为准」，而 `check_artifacts` 实际读 JSON——两个权威。
- **已发生的漂移实例**：`SKILL.md:69` 与 `:106` 仍写 `artifact_contract: 2` / `contract_version: 2`，而 `templates/plan.md:1`、`templates/roe.yaml:1`、`artifact-schema.md:134`、`artifact-contract.yaml:3` 都已是 **v3**。契约升级提交 `2079592` 没有同步 SKILL.md 的回退/续战文案。实战中按 SKILL.md 回退指令新建的产物会被判为 legacy 宽松模式；按 SKILL.md 判据又会把存量 v3 产物误认成 v1 legacy。
- **索引**：20 个 `references/INDEX.md`（317 行）由 `gen_reference_index.py` 生成；同时每个 `SKILL.md` 有 `## 目录`，references 目录本身也是索引。三份目录，实战加载前被要求看其中两份（`SKILL.md:146`）。
- **workbench 双生成路径**：`new_engagement.py:19-38` 内联 `WORKBENCH_TEMPLATE` 生成无表头空骨架；`ledger.py:790` `render_workbench` 动态渲染带两张表头与技能建议。开局产物与 `focus --write` 后结构不同，存在解析歧义。
- **import_scan 双路径**：`--append` 走 `ledger.ingest_entries`（事件流 replay 去重、`re.fullmatch` 取号）；非 `--append` 走 `import_scan.py:174` `ledger_state`（自写解析、`isdigit` 取最大号、不支持 `\|` 转义）。同一份输入在预览与入账两条路径可能给出不同的 imported/skipped。

### 3.5 生成器与生成物矩阵

| 生成器 | 行数 | 生成物 | 对应检查 | 对应测试 |
|---|---:|---|---|---:|
| `tools/gen_router.py` | 381 | `routing.generated.md/json` | `--check` | 147 |
| `tools/gen_graph.py` | 304 | `execution-graph.generated.md/json` | `--check` | 151 |
| `tools/gen_artifacts.py` | 334 | `artifact-contract.json` | `--check` | 92 |
| `tools/gen_reference_index.py` | 156 | 20 个 `INDEX.md` | `--check` | 68 |
| 合计 | 1175 | 5 类生成物 | 4 条 `--check` | 458 |

上表未含 `tools/reference_index.py`（217 行）——它为 12 个 >800 行的 reference 文件生成/校验 `## 目录`，对应第 6 条 `--check`。按「生成器 + 检查」完整口径是 **5 个生成器、6 条 `--check`**。

另有 `tools/reference_index.py`（217 行）为 >800 行的 reference 文件生成/校验 `## 目录`——与 `gen_reference_index.py` 名字相近、概念重叠（都是「索引生成 + --check」），建议合并或改名区分。

### 3.6 双轨兜底（脚本不可用时的第二套逻辑）

`SKILL.md` 有 3 处明确要求 agent 在脚本不可用时手工执行另一套语义：

- `SKILL.md:69`：`new_engagement.py` 不可用时手工建目录并写 **v2** 标记（与 v3 漂移）。
- `SKILL.md:139`：`skill_gap.py` 不可用时查 `routing.generated.md` 的依赖闭包表。
- `SKILL.md:216`、`240`：`ready_frontier.py` 不可用时按 `execution-graph.md` 的依赖表手工判断。

双轨不是冗余本身，但**两套语义没有一致性检查**：脚本路径的规则在 `routing.yaml`/`execution-graph.yaml`，手工路径的规则在生成 MD 与手写 MD；一旦生成物或手写文档漂移，agent 会得到不同结论。这是把「可用性兜底」做成了「语义分叉」。

### 3.7 行为与语义缺陷（冗余之外，但直接影响实战）

1. **`pause` 不改变状态（高优先级）**：`cmd_pause:1049-1064` 只写 `pause` 事件；`replay_ledger` 对 pause 只改「下一步」文本（`ledger.py:513-520`），状态仍是 `testing`。而 `SKILL.md:192` 说「离开 testing 必须 pause」——按文档做，行并未离开 testing，继续占用 WIP≤2 名额；第 3 行开始必须 `--force --reason`，force 记录又被 audit 列为 WARN。**这是「按文档做也做错」的语义冲突。**
2. **`freeze` 不可逆、无 `unfreeze`**：误冻结只能删事件破坏哈希链或重建交战目录（`ledger.py:1271,1602`）。
3. **状态迁移双层口径不一致**：`ALLOWED_TRANSITIONS` 允许 `blocked/negative/confirmed/candidate → testing`，但 `cmd_start` 要求这四种状态必须 `--reopen --reason`；`check_artifacts` 的 `detect_ledger_status_transition` 只看迁移表，手工构造的事件在审计层合法、命令层非法。
4. **契约版本漂移**：SKILL.md v2 vs 契约/模板 v3（§3.4）。
5. **强制路由缺 intranet**：SKILL.md 8 条 vs routing.yaml 9 条（§3.4）。
6. **`meta/skill.schema.json` 零消费者**：定义了 required/version/layer/risk/load_mode 等约束，但全仓库没有脚本读取它；`check_contracts` 手写校验，缺 name pattern、description 长度、task_types、load_mode 校验。
7. **`findings.hash.verify` 是死规则**：`check_artifacts.py:1249-1252` 在 `ctx.hash_verify` 为假时直接返回空，而主入口 `2226` 行固定 `hash_verify=False`；该规则在 active/end 永不触发，findings 哈希只靠可选 CLI 开关校验，门禁清单与实际行为不一致。
8. **证据 sha256 三份近似实现且返回格式漂移**：`ledger.py:842` 返回裸 hex，`check_artifacts.py:2089` 与 `evidence_manifest.py:37` 返回带 `sha256:` 前缀；同一证据被三条路径分别哈希（ledger audit、check_artifacts `--verify-hashes`、evidence_manifest `--verify-findings`），任一口径变更都会让比对失败。
9. **`skill_gap` 自带第二份事件流解析器**：`skill_gap.py:66-88` 自行逐行 `json.loads` 只取 `skill_load`，不校验 `seq/prev`、不走 `ledger.replay_skills`；两套解析器对损坏事件流的报错与修复语义不同（GapError vs LedgerError/repair），而 `skill_gap` 是技能加载前置，坏行会直接卡住加载判定。
10. **数据前置判定两份实现**：`check_artifacts._data_present`（`607-627`）与 `skill_gap.data_present`（`skill_gap.py:91-111`）各自维护「消费数据→章节」映射；`skills.consumes_present`（`828-842`，active/end=warn）与 `skill_gap` 的 `data_gaps`（`169-182`）重复同一事实。
11. **更多双写/死配置**：`routing.yaml:62-94` 的 31 项 `category_skills` 与 `artifact-contract.yaml:123-128` 的 31 项 `ledger_categories` 各自维护，`check_contracts.py:238-245` 只做子集校验，无生成器保证相等；`artifact-contract.yaml:146-160` 的 14 项 `end_check.item_names` 与 `end-checklist.md:12-25` 的 14 项是两份无门禁的文本真相源；`routing.yaml:97-107` 的 `groups` 是零消费者死配置（生成物与运行时都不读）；`check_artifacts.py:65-69` 的 `SHELL_CATEGORY_PATTERN` 是第 8 组硬编码类别语义，直接决定是否强制 `exploitation/post-exploitation`。
12. **`ledger.py` 是流程单点**：`check_artifacts.py` 在模块级 `import ledger`，`import_scan.py` 也 `import ledger`；事件流中间一行损坏会让 `load_events` 抛错，`focus/next/audit/report` 等只读命令全部不可用，部分安装时连 `check_artifacts` 都跑不起来。而 SKILL 禁止手工编辑事件流，恢复路径自相矛盾。
13. **`workbench.md` 是未接线的第 4 个真相源**：`artifact-contract` 声明它是可选产物（`when: always`），`new_engagement.py` 生成静态空模板，SKILL 全篇没有出现 `workbench` 或 `focus --write`（`SKILL.md` 只写 `focus`），`check_artifacts` 也不检测它；其「下一步 3 个动作」是 `pending[:3]` 的行号序，不是 SKILL 规定的风险序。默认可不生成。

### 3.8 冗余总账（估算）

- 新增 9064 行中，**生成器 1175 + 生成物与手写重复文档（routing 约 480、execution-graph 约 424、contract JSON 25KB）+ 检查器 970 + 治理测试 2346 ≈ 5000+ 行**，接近新增总量 55%，属于「同一事实的第二种表达或对其的检查」。
- 真正新增的运行时行为约 2744 行（`ledger.py` 1888 + `ready_frontier.py` 599 + `skill_gap.py` 257），内部仍含 4 份表解析、4 条账本读取路径（两份事件流解析 + 重放合成 + 直读表）与 6 组重复校验事实。
- 此外还有 31 项类别枚举双写、14 项结束检查双文本、`routing.yaml` 的 `groups` 死配置、`findings.hash.verify` 死规则、证据 sha256 三份实现——这些不在生成器覆盖范围内，属于「改一处漏一处」的静默漂移面。
- 保守表述：**冗余设计约占本轮新增的一半**，且集中在治理层；实战层（技能知识）零增量。

---

## 4. 3 个精简动作（按收益排序）

> 边界：不动授权体系（`constitution.md`、`roe.yaml`、L0–L4 判定）；不动证据标准；不动技能正文。只优化执行路径。这与项目既有的「授权体系冻结」边界一致。

### 动作 1：账本降级为「表为主、事件为日志」（收益最高）

**改什么**：
1. `plan_edit.py` 恢复允许写 `## 攻击面账本` / `## 技能加载`（移除或放宽 `plan_edit.py:35` 的 `LEDGER_MANAGED_SECTIONS`）；`ledger.py` 写表时**同时**追加 `evidence/ledger.jsonl` 事件。
2. `ledger.py start/result` 保留证据真实文件与状态迁移校验；「技能未加载」「WIP>2」降为 WARN（`ledger.py:690,1024,1101`）。
3. 修复 `pause` 语义：pause 写入 `pause` 事件的同时，状态迁移为可恢复的「暂停」标记（或把 WIP 统计排除 paused 行），与 `SKILL.md:192` 对齐。
4. `freeze` / 哈希链审计 / `report` / `repair` 移出默认流程，收进 `ledger.py deliver`（或 `--audit-mode`）子命令；SKILL.md 对应段落（`:208-211`）改为「交付时可选」。`freeze` 增加 `unfreeze --reason` 或改为可重复冻结的交付快照。
5. `check_artifacts` 的 5 条 ledger 规则合并为 1 条：事件流存在则核对，缺失只 WARN；删除死路径 `lint()` 或明确标注仅测试使用。

**预期收益**：每个测试动作少 1 次脚本写入面；结束阶段少 4 次强制调用；手改表不再是 FAIL；「记录失败阻塞实战」与「暂停占 WIP」的主要路径消失。**保留**行级账本、状态枚举、证据校验——实战价值不动。

### 动作 2：删除运行时调度门禁，保留 5 条静态硬依赖（收益次之）

**改什么**：
1. 删除 SKILL.md 中「加载前必须跑 `skill_gap.py`」（`:138-140`）、「每次更新后跑 `ready_frontier.py`」（`:215-219`）、「并行前读限速分配」（`:227-233`）三处强制。
2. 把 5 条硬依赖（基线→利用投递、假设→验证、凭据→横移、回连→OOB、通道→清理）写死在「挖掘循环」一节；强制技能清单保留在 `routing.generated.md` 供查阅，作为结束检查的事后校验。
3. `ready_frontier.py`、`skill_gap.py` 保留为可选诊断工具；`ready_frontier.py` 的调用收窄到 **3 个关键节点**——利用投递前、横移前、清理前（这三处抢跑的代价最高），不再要求每次账本/假设/env-map 更新后运行；`execution-graph.yaml` 与生成物保留为文档。
4. 限速统一回 RoE 的 `max_rate` / `scan_rate`（`SKILL.md:71,176`），删除按权重分片的建议输出。

**预期收益**：每次「继续」少 1 次脚本（`:240`）；每次技能加载少 2 步（`skill_gap` + 如果动作 1 已做，`ledger skill` 记账也降级）；每次账本更新少 1 次；消除就绪前沿误判造成的真阻塞与三套读取路径的漂移。硬依赖的防抢跑价值由静态规则保留。

### 动作 3：合并检查器与索引，砍掉生成物—检查器自指链（收益第三）

**改什么**：
1. `make check` 10 条 → 4 条：`gen_router --check`（吸收 `check_data` 的引用校验）、`gen_artifacts --check`、`check_contracts`（吸收 `check_skill_args`、`check_skill_budget`）、`check_links`；`gen_graph --check` 与 `gen_reference_index --check` 并入各自生成器的默认行为或删除。
2. `gen_router` 与 `check_contracts` 合并重复的 6 类不变量校验（3 类完全重复）；统一 frontmatter 解析为一份实现；让 `meta/skill.schema.json` 真正成为校验源或删除。
3. `tools/reference_index.py` 与 `tools/gen_reference_index.py` 合一（当前 217 + 156 行两个实现）。
4. 20 个 `INDEX.md` 不再默认全量生成，只在 references 文件数 ≥5 的技能生成；`SKILL.md:146` 取消「加载前先看 INDEX」。
5. 修复 `SKILL.md:69/106` 的 v2 残留，并在 `check_contracts` 中加一条「SKILL.md 提到的契约版本 = 当前 contract_version」的检查；同步 SKILL.md 手写门禁与 `routing.yaml`（补 `intranet-pentest-advanced`）。
6. 统一 `check_artifacts` 的硬编码常量与契约 YAML（或删常量、只读契约），补齐 `REQUIRED_SECTIONS` 缺失项。
7. CI 侧把 lint+check 只在一个 Python 版本跑，测试保持 3.11/3.12 双版本，coverage 只跑 3.12（现状已如此）；减少一次全量门禁但不降低覆盖。

**预期收益**：维护者改一个字段的重跑步骤从 12 条降到 4-5 条；减少 5 类生成物的漂移面；加载前置少一份文档；跨技能一致性仍由 `check_contracts` 覆盖。

---

## 5. 明确保留、不要误删的部分

1. **授权体系**：`constitution.md`、`roe.yaml`、L0–L4 与逐次授权——冻结。
2. **行级账本模型**：`## 攻击面账本` 的列、7 状态枚举、每行技能/证据/下一步——实战核心。
3. **证据标准**：真实文件、原始响应、第二种独立信号、`confirmed` 不可伪造——实战质量核心。事件流 + sha256 绑定把证据从软口径变硬门禁，这部分方向正确。

   本轮值得保留的正面增量：`result` 对 `confirmed/negative/candidate` 强制真实证据文件并记录 sha256、状态迁移白名单防止 `untested` 直接跳 `confirmed`、`pause` 强制写原因/恢复点、`import_scan` 按资产+端口去重、`rate_weight` 与敏感目标降权——这些每次只多 1 条命令或 1 次文件读取，挡住的是真实事故，不应和仪式性门禁一起砍。
4. **`check_artifacts` 的产物规则**：58 条中除 5 条 ledger 规则外的结构/状态/证据规则，保留（可合并实现，不要删规则语义）。
5. **强制技能清单**：保留为结束检查的事后校验（`skills.mandatory_loaded`），不要改成加载前阻断。
6. **薄封装**：`tools/{check_artifacts,ledger,ready_frontier,skill_gap}.py` 是合理的单一实现入口，保留。
7. **测试**：保留现有测试；停止为治理代码新增同比例测试；清理 `lint` 死路径的假覆盖。

---

## 6. 反例与风险说明

- **如果 Kestrel 的目标用户需要交付审计**（多人接手、客户报告、合规留痕），事件流/冻结/report 有独立价值——应做成可选的 `deliver` 模式，而不是删除。这样「实战模式」与「交付模式」分离，互不拖累。
- **如果未来是多 agent 并行写同一账本**，并发锁（`stream_lock:151-176`）与事件流有意义；当前实战是单 agent 串行，锁属于预防性设计，且 Windows 分支未测试。
- **「实战变差」可能有其他原因**（目标难度、模型版本、网络环境）。本报告能证明的是「流程成本显著上升」与「实战知识零增量」，不能证明流程是唯一原因（缺少实战日志）。

---

## 附录 A：关键数字与计算方法

| 指标 | 数值 | 方法 |
|---|---:|---|
| 提交数 | 18 | `git rev-list --count 4dde26e..HEAD` |
| 变更规模 | 98 文件 +9064/-207 | `git diff --stat` |
| 新增脚本（运行时/检查） | 4197 行 | skills/scripts 3227 + tools 970 |
| 新增测试 | 2874 行 | `git diff --numstat -- tests/` |
| 测试总量 | 6357 行 / 21 个 test_*.py / 405 用例 | `wc -l tests/test_*.py`；`grep -c 'def test_'` |
| 新增文档/生成物 | 1564 行 | references + meta |
| 技能知识增量 | 0 | 25 个 SKILL.md 各 +2 行声明 |
| 契约规则 | 49 → 58（账本相关 9 → 15） | `grep -c '^  - id:'`；JSON rules 统计 |
| SKILL.md 行数 | 256 → 310 | `wc -l` |
| 硬规则词频 | 不得 20→24，必须 31→36，禁止 1→2 | `grep -o` |
| ledger.py | 1888 行、15 子命令、45 参数、8 类事件、7 状态/10 迁移、23 个 finding code | `wc -l` + `grep` |
| check_artifacts.py | 1959 → 2283 行 | `git show` vs `wc -l` |
| make check | 10 条（基线 8 条），实测约 3.8–4.7s | `Makefile:30-39`；计时 |
| 表解析实现 | 4 份 | 逐文件 grep |
| 测试/源码比 | 0.66 / 0.74（coverage 范围） | `wc -l` 比值 |
| 覆盖率门槛 | 72%（注释基线 73%） | `.coveragerc` |

## 附录 B：证据索引（文件:行）

- `skills/pentest-flow/SKILL.md`：32（编辑纪律）、48（结束检查）、59（交接双脚本）、69/106（v2 漂移）、128-140（手写路由门禁 + skill_gap）、144（ledger skill）、146（INDEX）、150-161（技能加载门禁）、188-211（账本工作台）、213-219（执行图）、221-233（并行限速）、235-244（继续）、263-269（账本）、279-283（结束）
- `skills/pentest-flow/scripts/ledger.py`：61-75（事件流/状态机）、151-176（锁）、240/321（写入）、477/528/551（重放/渲染）、690（技能门禁）、964/1003/1049/1084（add/start/pause/result）、1271/1282/1730（freeze/repair/report）、1328-1643（14 个 audit）、1583/1602（哈希链/冻结）、1767+（子命令）
- `skills/pentest-flow/scripts/check_artifacts.py`：42-53（硬编码常量）、106（表解析）、452（行读取）、502（强制清单）、550（信号门禁）、708-782（5 条 ledger 规则）、1653（run_rules）、1697-2086（lint 死路径）、2174（main）、2228-2233（--check-tmp）
- `skills/pentest-flow/scripts/ready_frontier.py`：111-360（解析/条件）、397-438（限速）、441（compute）、528（输出）
- `skills/pentest-flow/scripts/skill_gap.py`：21（共享表解析）、66/91/114/133（闭包与缺口）
- `skills/pentest-flow/scripts/import_scan.py`：29（import ledger）、174（表解析）、244（事件写入）
- `skills/pentest-flow/scripts/plan_edit.py`：19/35（拒绝账本/技能章节）、98/159（find_table/row_cells）
- `skills/pentest-flow/scripts/shared/md_table.py:11`（共享表解析）
- `meta/routing.yaml`：5/8/15/28/50/62（默认前置、强制、最小集、闭包、数据生产者、类别映射）
- `meta/artifact-contract.yaml`：3（v3）、42（tables）、182（rules）、403-423（ledger 规则）
- `meta/skill.schema.json`（零消费者）
- `meta/execution-graph.yaml`（conditions/actions）
- `Makefile:30-39`（10 条检查）
- `tools/gen_router.py` 381 行、`gen_graph.py` 304、`gen_artifacts.py` 334、`gen_reference_index.py` 156、`check_contracts.py` 322、`reference_index.py` 217、`check_skill_budget.py` 108
- `templates/plan.md:1`、`templates/roe.yaml:1`、`artifact-schema.md:134`（v3）
- `.coveragerc`（fail_under=72）
- 提交：`7794e30`（账本工作台）、`319d43c`（事件流）、`e4284ef`（审计报告）、`2079592`（哈希链冻结）、`042bdd4`（唯一真相源）、`092a0f4`（并发锁/repair/限速）、`3c78e62`（依赖声明）、`deafd70`（skill_gap）、`efeab94`（执行图）、`229747d`（就绪前沿）、`a04fe70`（INDEX）
