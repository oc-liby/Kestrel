# Kestrel 系统性检查：为什么改进没有被采纳

- 日期：2026-12-13
- 范围：只读分析，不改代码
- 触发：kt 门面就绪并同步后，实战会话仍以底层命令为主路径
- 对照基线：`analysis/iteration-review-2026-12-13.md`、`analysis/refactor-assessment-2026-12-13.md`、`analysis/refactor-execution-2026-12-13.md`（三份报告均写于 kt 提交之前，未覆盖本次问题）
- 检查对象：HEAD `380cc7d`（含 kt 门面）；两个 kt 就绪后的真实会话日志与产物

> **版本说明（06:52 复审补充）**：本报告第 0–7 节分析的是失败发生时点 HEAD `380cc7d`（05:51）。06:52 仓库已推进到 `0228cf1`，落地了本报告建议的命令单一源、kt 覆盖闭包、via 度量与安装同步（`analysis/systemic-fix-2026-12-13.md`）。第 8 节是对当前 HEAD 的复审：三条主根因在结构上已修复，但仍有 5 个开放回路会让「不采纳」复发。读当前状态请直接看第 8 节。

## 0. 结论摘要

先给事实，再给判断。

**事实一：Claude Code 端确实同步了，且实战会话读到了 kt。**
`skills/pentest-flow/SKILL.md` 与 `~/.claude/skills/pentest-flow/SKILL.md` 的 mtime 与内容完全一致（均为 2026-12-13 05:47:43，`diff` 无差异）。实战会话 362 在 06:19:22 调用 `Skill(pentest-flow)`，注入正文 15069 字符，包含第 190 行「## 日常用 kt（推荐入口）」整节。agent 不是没看到 kt。

**事实二：Codex 端在 06:40 前没有同步；现已由 assistant 于 06:40 修复，两端一致。**
修复前 `~/.codex/skills/pentest-flow/SKILL.md` 停在 2026-12-11 00:20（24073 字节），不含 kt 章节，`scripts/` 没有 `kt.py`，账本契约仍写 v2；Claude 端是 05:47 的新版。这正是「你说同步 2 端了」与实际不符的直接原因。修复后实测：仓库、`~/.claude`、`~/.codex` 三处的 `SKILL.md`（27484 字节）、`scripts/kt.py`（25195 字节/694 行）、`scripts/ledger.py`（87875 字节/2289 行）的 mtime 与内容完全一致。
**但 06:40 的修复是手工补同步，不是机制修复（06:52 的 `1d4d4df` 已补机制，见 8.1）。** 当时安装仍靠 `cp -a`（README.md:48），Makefile 没有 install/sync 目标，26 个技能的 frontmatter 版本全是 `0.1.0`，没有清单/校验和。下一次改进仍会漏端，所以「同步漏端」保留为系统性问题 S4；06:52 之后该项已由 `make install`/`sync-check` + manifest 修复，但 25 个技能的版本号仍未随内容更新。

**事实三：kt 在实战中被使用了，但只被当作「批量写结果」工具，没有成为流程入口。**
会话 362 中 `kt.py` 出现在 4 个 Bash 调用块里（共 22 条 `kt test` 命令），全部是 `kt test`；`kt new`、`kt next`、`kt end`、`kt check` 一次都没用。同一会话中 `ledger.py` 7 个调用块、`plan_edit.py` 11 个编辑块、`import_scan.py` 3 个调用块、手工 `Edit plan.md` 2 次。另一个在 kt 就绪后 13 分钟开始的实战会话（对照会话）也是同一模式：`new_engagement.py` 起步，`ledger.py skill` 记账，`kt test` 5 个调用块，`plan_edit` 3 个编辑块。

**判断：根因不是「文档没写清楚」，而是三条结构性机制同时失效。**

1. **流程正文的命令没有被替换。** kt 只是在 190 行增加了一张「推荐入口」表；正文 32/69/146/161/217/259/308 行的第一可执行命令仍是 `plan_edit.py`/`new_engagement.py`/`ledger.py`/`import_scan.py`/`check_artifacts.py`。agent 按流程正文执行，推荐表不进入执行路径。流程正文有替代命令的 kt 动词（new/next/end/check）因此全部被忽略。
2. **入口覆盖与流程强制动作错位，且错误路径回流底层。** kt 的 5 个动词不覆盖技能加载、入账、扫描导入、计划表编辑、重开/暂停/恢复；每次碰到边界，kt 打印的是 `ledger.py` 命令（日志第 1249 行、第 569 行；kt.py:77-105），agent 因此学到「底层命令才是完整解」。
3. **采纳不可观测，验收标准错位。** 42 个 `test_kt.py` 用例只证功能正确，`test_engagement_e2e.py` 不涉及 kt；CI 只跑仓库检查与单测；事件流没有入口字段（实测 `ledger.jsonl` 首行无 `via`/`source`）。于是「测试全绿」与「实战不用 kt」可以同时成立，系统既发现不了偏离，也无法验收下一次改进。

这三条之外，还有一条独立的高严重度缺陷：**安装/发布没有机制**（S4），它直接造成 Codex 端漏同步，也会让未来任何改进在某个客户端静默缺席。

### 0.1 复审更新：06:52 的修复与仍开放的五条回路

06:52 的 `0228cf1` 已落地本报告 P0/P1 的大部分：`meta/commands.yaml` 成为唯一命令源（15 条命令）、`kt` 扩展到 14 个动词、流程正文默认命令全部改为 `kt`、错误与兜底只回 `kt`、事件带 `via`、`make install`/`sync-check` 覆盖两端。三条主根因在结构上已修复（详见第 8 节）。

但复审发现，闭环仍缺五处，任何一处都能让下一次「更好设计」再次不被采纳：

1. **结束门禁没有触发点**：`kt end` 不被调用就没有任何代价；会话 362 全程 0 次 `kt end`/`kt check`/`kt audit`，最后被用户中断，系统没有任何机制发现「没跑结束检查」。
2. **结束证明可伪造**：`check_artifacts.py:1146-1200` 只检查结束检查表有 1–14 项、状态合法/非空/无 FAIL，不校验这些命令真的执行过；没有 attestation。
3. **plan/手工 Edit 是最大旁路且不可见**：`plan_edit.py` 不写事件（grep 无 `via`/`event`），`kt plan` 只转发（`kt.py:637-647`）；`via` 只统计账本事件（`ledger.py:72-75`）。会话 362 有 11 个 `plan_edit` 编辑块，是最高频写入，但 via 表完全看不到。
4. **无事件流可整体绕过**：`ledger.py:1512-1520` 的 `render --check` 在没有事件流时打印 `LEGACY` 并返回 0；`check_artifacts` 在 `ledger_events is None` 时跳过相关规则（`check_artifacts.py:605/637/651`）。v3 交战可以只手工编辑 `plan.md` 账本表、不写任何事件，`via` 的 `total=0` 触发 `min_events` 跳过，所有入口门禁失效。
5. **via 算不出方案承诺的指标**：`kt new` 不写事件（`new_engagement.py:71-72` 明确不预创建 `ledger.jsonl`；`cmd_new` 只建骨架），`row` 事件没有 `action` 字段（`ledger.py:1006/1269`），无法区分 `kt test new` 与 `kt import`。因此「首条命令是 kt」「new/skill/import/result 覆盖 4/4」无法从 via 表计算，只能读会话日志。

另有两项次要遗留：SKILL.md:336-343 的「高级/排查入口」仍列出底层命令（检查器豁免，但深读时是回流点）；25 个技能版本仍是 0.1.0（`install_skills.py:147-149` 只 WARN，不阻断）。

下面按证据展开。

## 1. 事实基线：时间线与工具使用

### 1.1 时间线（本地时间，UTC+8）

| 时间 | 事件 | 证据 |
|---|---|---|
| 12-13 05:46 | kt.py 与 `ledger.record_test` 完成 | 提交 `380cc7d`；`skills/pentest-flow/scripts/kt.py` mtime 05:46 |
| 05:47 | 同步到 `~/.claude/skills` | 两端 SKILL.md mtime 05:47:43，`diff` 相同 |
| 06:19:22 | 会话 362 加载 `pentest-flow` | 日志第 26 行 `Skill`（0-based，下同） |
| 06:19:28 | 用 `new_engagement.py` 建骨架 | 日志第 44 行 |
| 06:19:33 | 用 `ledger.py skill` 记 `recon` | 日志第 66 行；事件 `basis: 手动` |
| 06:19:34 | 开始全端口扫描 | 日志第 71 行 |
| 06:25:41 | 查 `ledger.py add --help` | 日志第 532 行 |
| 06:25:46 | 用 `ledger.py add` 批量入账 | 日志第 537 行 |
| 06:26:00 | 第一次 `kt test`（批量写已有行结果） | 日志第 564 行；结果第 565 行 |
| 06:26:10 | 用 `plan_edit.py append-row` 写深度清单 | 日志第 582 行 |
| 06:34:27 | 继续 `kt test` | 日志第 983 行 |
| 06:36:31 | `kt test` 遇「已结论行」报错，提示改用 `ledger.py start --reopen` | 日志第 1248 行；结果第 1249 行 |
| 06:36:33 | 按提示改用 `ledger.py` 重开 #4 | 日志第 1258 行 |
| 06:36:35/37 | `plan_edit.py append-row` 写「下一步 3 个动作」 | 日志第 1262/1266 行 |
| 06:36:39 | 最后一步：手工 `Edit plan.md` | 日志第 1275 行 |
| 06:40 | assistant 补同步 Codex 端 | 两端三文件 mtime/内容现已一致（本次核查） |

### 1.2 工具使用对比（会话 362，共 191 次 tool_use）

| 工具 | 次数 | 说明 |
|---|---:|---|
| `kt.py` | 4 个 Bash 块（22 条命令） | 全部为 `kt test`，无 new/next/end/check |
| `ledger.py` | 7 | `skill` 3、`add` 1、`result` 1，其余为 `--help`/兜底 |
| `plan_edit.py` | 11 | `append-row`/`set-row`，含多次失败重试 |
| `import_scan.py` | 3 | 扫描入账 |
| 手工 `Edit` | 19（含非 plan 文件） | 其中 `plan.md` 2 次（06:34、06:36） |

### 1.3 对照会话（kt 就绪后 13 分钟开始）

| 工具 | 次数 |
|---|---:|
| `kt.py` | 5 个 Bash 块（均 `test`，含 `test new`） |
| `new_engagement.py` | 1 |
| `ledger.py skill` | 3 |
| `ledger.py add` | 1 |
| `plan_edit.py` | 3 |
| `import_scan.py` | 4 |

两个独立会话、不同目标、同一技能版本，行为结构一致：先用底层命令建骨架与记账，kt 只在写结果时出现。这不是单次偶然。

## 2. 设计路径 vs 实际路径

### 2.1 SKILL.md 流程正文给出的命令（按行号）

| 行 | 章节 | 正文给出的命令 |
|---|---|---|
| 32 | 编辑纪律 | `plan_edit.py`、`ledger.py add`、`import_scan.py --append`、`ledger.py skill` |
| 48 | 产物 | `check_artifacts.py` |
| 52 | 定位技能脚本 | 首次提到 `scripts/kt.py`（列举为「日常入口」，无命令示例） |
| 69 | 新目标 | `new_engagement.py <target>` |
| 106 | 已有目录 | `check_artifacts.py --stage active` |
| 142 | 技能路由 | `skill_gap.py`（可选） |
| 146 | 加载纪律 | `ledger.py skill --name ...` |
| 161 | 技能加载门禁 | `ledger.py skill` |
| 174 | 资产基线 | `import_scan.py --append` |
| 190-206 | 日常用 kt | `kt new/next/test/end/check` |
| 212-219 | 账本工作台 | `ledger.py focus/start/result/pause/add/skill/set-skill` |
| 232-236 | 审计与交付 | `ledger.py audit/deliver/unfreeze` |
| 241 | 执行图 | `ready_frontier.py`（可选） |
| 259 | 并行 | `import_scan.py --append` |
| 268 | 继续 | `ready_frontier.py`（可选） |
| 308 | 结束检查表 | `check_artifacts.py`、`evidence_manifest.py` |

**关键观察：在 kt 章节（190 行）之前，流程正文已经给出了 8 组可执行的底层命令；kt 章节之后，正文继续给出 6 组底层命令。** agent 不需要读完整篇就能开始行动，而它开始行动时用的必然是前面这些命令。

### 2.2 实际路径与设计路径的偏离点

| # | 设计期望（SKILL.md） | 实际动作（日志） | 直接诱因 |
|---|---|---|---|
| 1 | 新建用 `kt new`（190 行） | `new_engagement.py`（44 行） | 「新目标」69 行先给出 `new_engagement.py`，且是步骤 1 |
| 2 | 技能加载用 kt（190 行推荐） | `ledger.py skill`（66/155/573 行） | 「加载纪律」146 行与门禁 161 行明确写 `ledger.py skill`；kt 没有 skill 动词 |
| 3 | 入账用 `kt test new`（198 行） | `ledger.py add`（537 行） | 「编辑纪律」32 行明确写「入账用 `ledger.py add`」；agent 先查了 `ledger.py add --help` |
| 4 | 下一步用 `kt next`（197 行） | 未使用；靠读 plan.md 与 `ready_frontier` | 「用户说继续」262-275 行未提 `kt next` |
| 5 | 结束用 `kt end/check`（199-200 行） | 未到结束阶段；结束检查表 308 行写 `check_artifacts.py` | 正文有替代命令 |
| 6 | 写结果用 `kt test`（198 行） | 用了 `kt test`（564/983/992/1248 行） | 这是唯一没有被流程正文直接替代的动作，因此被采用 |
| 7 | kt 覆盖所有日常动作（192 行「日常只记 5 个动词」） | 遇已结论行，kt 打印 `ledger.py start --reopen`；遇未加载技能，WARN 建议 `ledger.py skill` | kt 的错误路径主动把 agent 送回底层（kt.py:77-105；日志第 1249、569 行） |

**偏离点 7 是自我强化的：** agent 每次用 kt 碰到边界，kt 都打印底层命令；agent 因此学到「底层命令才是完整解」，下一次更倾向直接用底层。

## 3. 与已有三份报告的关系

三份报告分别完成于 04:02、04:24、05:00，kt 提交 `380cc7d` 在 05:51——它们不可能覆盖 kt 本身。本报告不重复它们的结论，只说明边界：

- **已覆盖、本报告不再展开**：流程成本与门禁叠加过高（`iteration-review:11-37`、`:105-116`）；治理层在 29 个真实交战中采用率 0–7%，应兼容优先/双模式（`refactor-assessment:201-223`）；删减/合并路线已落地并验收（`refactor-execution:119-162`），但执行报告自己承认没有 before/after 命令数对比（`:197-208`）。
- **本报告的增量**：文档加载顺序与模型执行路径（第 2 节）、推荐入口与流程正文的权威冲突（S1）、调用级采纳度（S5）、安装/演进机制（S4/S7）。这些是三份报告没有回答的「为什么同一份 SKILL.md 里的新入口仍不被执行」。
- **需要修正的旧结论**：`iteration-review:331-340` 的动作 1 建议「`plan_edit` 恢复允许写账本表、`ledger` 降级」；这与 46 分钟后 kt 的「统一入口」方向相反。这说明入口策略没有单一决策源，不能把「让底层更好用」与「收敛到上层入口」同时当作方向。

## 4. 系统性问题清单（按严重度排序）

### S1（致命）：同一动作多套权威，流程正文的命令优先于推荐入口

**证据**

- `SKILL.md:32`：编辑纪律写「入账用 `ledger.py add`，扫描导入用 `import_scan.py --append`，技能加载用 `ledger.py skill`」——这是「纪律」，措辞强度高于「推荐」。
- `SKILL.md:69`：新目标步骤 1 是 `new_engagement.py <target>`。
- `SKILL.md:146`、`:161`：加载纪律与技能加载门禁两次写 `ledger.py skill`。
- `SKILL.md:212-219`：账本工作台把 `focus/start/result/pause/add/skill/set-skill` 写成流程动作。
- `SKILL.md:308`：结束检查表写 `check_artifacts.py`/`evidence_manifest.py`。
- `SKILL.md:190-206`：kt 只是「推荐入口」，且没有覆盖上述任何强制动作中的 skill/add/reopen/import。
- 实测：会话 362 的 `new_engagement.py`、`ledger.py skill`、`ledger.py add`、`import_scan.py` 全部按正文执行；kt 只在 `test` 上被采用。

**机制**：文档有三层权威——流程正文（怎么做）、推荐表（可以怎么做）、references（细节）。同一动作在流程正文里已经有一条可执行命令时，agent 不会再去别处找「推荐入口」。推荐表不是执行路径。

**影响**：任何新入口只要不替换流程正文的第一条命令，就不会被采用；这与文档写得多清楚无关。

### S2（致命）：kt 的动词覆盖与流程强制动作错位，错误路径回流底层

**证据**

- `kt.py:5-11` 与 `build_parser`（`:612-662`）只有 5 个动词：new/next/test/end/check。
- 流程强制动作中，kt 没有对应动词的有：技能加载（`SKILL.md:146/161`）、新行入账（`:32/:217`）、扫描导入（`:174/:259`）、计划表编辑（`:32/:188`）、已结论行重开、暂停/恢复（`:212-219/:226`）、审计/交付（`:232-236`）。
- `kt.py:77-105`：`KtError` 携带「可复制的兜底命令」，打印的是 `ledger.py` 命令；日志第 1249 行是实例（`kt test` 遇已结论行 → 提示 `ledger.py start --reopen`）；`kt test` 的 WARN 也建议补 `ledger.py skill`（日志第 569 行）。
- 会话 362：kt 4 次全是 `test`；ledger 7 次、plan_edit 11 次、import_scan 3 次、手工 Edit plan.md 2 次。
- 对照会话：kt 5 次全是 `test`；new_engagement 1 次、ledger skill 3 次、plan_edit 3 次、import_scan 4 次。

**机制**：入口的价值取决于它覆盖「流程实际要做的事」的比例。kt 只覆盖最干净的一个动作（写结果），其余动作仍必须走底层；而底层命令一旦被使用，就同时暴露了全部能力。kt 的错误提示进一步把「完整解」指向底层。

**影响**：agent 学会「kt 是 test 的快捷方式，ledger 才是完整工具」；新入口被降格为局部工具，无法成为主路径。

### S3（高）：演进方式是「加一节」，不是「换路径」；没有废弃/迁移/删除

**证据**

- `git show 380cc7d -- skills/pentest-flow/SKILL.md`：只改 3 处——52 行加一句「日常入口 `scripts/kt.py`」、190-206 行新增「日常用 kt」、208 行加一句「日常优先用上一节 `kt`」。
- 流程正文的强制命令一处未改：69 行仍是 `new_engagement.py`，146/161 行仍是 `ledger.py skill`，217 行仍是 `ledger.py add`，259 行仍是 `import_scan.py`，308 行仍是 `check_artifacts.py`。
- 提交信息写「底层命令降为排查入口」，与实际改动范围不符；没有旧→新映射，没有 deprecation 警告，旧命令仍完整可用且仍在正文更前的位置。
- 旧报告 `iteration-review:331-340` 建议「让 plan_edit 直接写账本表」，与 kt 的「统一入口」方向相反，两者相隔 46 分钟。

**机制**：当前演进流程只要求「新增功能 + 测试通过」，不要求「替换流程正文命令 + 降级旧命令 + 更新安装」。因此每次改进都是「在旧路径旁边再加一条新路」，而旧路更宽、更靠前、被正文指挥。

**影响**：改进越多，入口越多，agent 的选择越依赖正文顺序；「加得越多越没人用」会反复发生。

### S4（高）：安装/发布没有机制，靠手工 `cp -a`；版本不随内容变化

**证据**

- `README.md:48`：安装方式只有 `cp -a skills/. ~/.claude/skills/`。
- `Makefile`（15/17/20/24/28/36 行）只有 `all/test/coverage/lint/check/budget`，没有 install/sync/deploy。
- 26 个 `SKILL.md` 的 `version:` 全是 `0.1.0`（grep 统计），不随内容变化。
- 没有安装清单、sha256 或两端一致性检查；06:40 前的 Codex 端停在 12-11 00:20（24073 字节、无 kt.py、契约 v2），Claude 端是 05:47 新版。
- 06:40 已由 assistant 手工补同步，三处文件 mtime/内容一致；但机制未变。

**机制**：同步是「人记得就做」的动作，不是发布流程的一部分；版本号不携带内容信息，所以「哪端旧了」无法被自动发现。

**影响**：任何改进都可能在某一端静默缺席；用户看到的「同步了」不可验证。本次是 Codex 端，下次可能是 Claude 端或某个已开会话。

### S5（高）：采纳不可观测，验收标准是仓库自洽而非行为改变

**证据**

- `tests/test_kt.py`：42 个用例（`grep -c "def test_"`），覆盖功能正确性、回滚、WARN、strict、JSON、端到端；没有、也无法直接测试「agent 是否使用 kt」。
- `tests/test_engagement_e2e.py`：无 `kt` 引用。
- `.github/workflows/ci.yml:34-54`：只跑 lint、`make check`、单测、覆盖率、预算；不检查安装目录、真实会话或入口使用。
- `check_artifacts.py:264-273`：有 `skills.mandatory_loaded`、`ledger.skill_load_order`，但没有「命令来源/入口」规则；`check_artifacts.py:1514` 对应的是技能加载顺序检测。
- `ledger.py:1686`（`audit_skill_order`）、`:1883`（`ledger.force.used`）、`:2014`（规则表）只覆盖技能顺序与强制写入，没有 direct-edit/入口规则。
- 实测事件流首行无 `via`/`source` 字段；无法从事件区分「kt 写入」与「ledger 直接写入」。

**机制**：系统的验收对象是「仓库内部一致性」——生成物、契约、单测。它不观测「一次真实会话的命令序列」。于是「42 个测试全绿」被当成「改进完成」，而实战行为没有变化。

**影响**：偏离无法发现，改进无法验收，下一次评审继续基于代码而不是行为，形成闭环失败。

### S6（中）：文档按主题组织，不按执行顺序；agent 只读正文与 `--help`

**证据**

- `SKILL.md` 337 行混合流程规则、命令、契约指针、授权指针；kt 节在 190 行，前面已有 8 组底层命令（见 2.1）。
- 会话 362 只 `Read` 了 `constitution.md`（第 237 行，offset 16/limit 125）和若干 evidence 文件；没有读 `references/flow.md`、`tooling.md`、`end-checklist.md`。
- `references/flow.md:5-6` 教 `new_engagement.py`/`plan_edit.py`；`tooling.md:118-127` 教底层脚本；`end-checklist.md:29` 教 `check_artifacts.py`；三处均无 kt。
- `references/INDEX.md` 无 kt；`routing.generated.md` 无 kt。

**机制**：agent 的默认策略是「读主文档 + 按需 `--help`」，不是「通读 references」。主文档的章节顺序就是它的执行顺序；按主题组织的知识库会被当作流程手册使用。

**影响**：即使 references 写对了，也影响不到主路径；主文档的每一处旧命令都是实际指令。

### S7（中）：技能正文一次性注入，运行中的更新不会重读

**证据**

- 会话 362 在 06:19 注入的正文含 kt（说明本次没问题），但注入发生在 `Skill(pentest-flow)` 调用时，正文会一直留在上下文直到压缩/交接。
- 系统没有「技能版本/变更提示」机制；`SKILL.md` 的 frontmatter `version` 固定 0.1.0，agent 无法知道文档已更新。
- 05:46 前启动的会话不会看到 kt；05:47 后启动的会话会看到，但不会重读后续更新。

**机制**：改进的发布对象是「文件」，而实际执行的是「会话启动时注入的正文」。两者之间没有版本握手。

**影响**：同步完成不等于正在运行的会话用上新版；发布后需要新会话才生效，这一点没有任何提示。

### S8（低-中）：kt 的调用成本与定位

**证据**

- kt 不在 PATH，需要完整路径 `python3 ~/.claude/skills/pentest-flow/scripts/kt.py`（会话中即如此）；没有 shell alias 或安装入口。
- `kt.py:5-11` 的说明只列 5 个动词；遇到未覆盖动作没有「继续用 kt」的路径（见 S2）。
- `kt test` 的 `--status` 是 argparse 必填（`:628-646`），与直接 `ledger.py result` 相比没有明显输入优势；优势在「一步完成多事件」，但 agent 只在大批量写入时感知到。

**机制**：入口的默认性不仅靠文档，也靠调用摩擦。kt 的摩擦高于底层命令（路径长、动词少、边界多），只有在「批量」场景才划算。

**影响**：即使没有 S1/S2，kt 也更适合作为批处理工具，而不是每一步的默认入口。

## 5. 根因分析：三条主链 + 一条独立缺陷

把上述问题归并，得到三条互相强化的主链。

### 根因 1：文档权威层次失序——「推荐」打不过「流程正文」

S1 + S6 是同一件事的两面：文档有三层权威，但只有流程正文被当作执行指令。kt 被放在「推荐入口」层，而同一动作在流程正文层已有命令。agent 的阅读顺序是线性的，它抓到的是 32/69/146/161/217/259/308 行的命令，不是 190 行的表。**这不是模型不听话，而是文档结构告诉它「先做这些」。**

### 根因 2：入口覆盖不闭合——碰到边界就回流底层

S2 + S8：kt 只覆盖流程动作的一个子集，且错误提示把用户送回 `ledger.py`。一个入口如果不能覆盖「从建骨架到结束」的完整闭环，它就不是入口，只是某个动作的快捷方式。agent 一旦在边界处学会底层命令，就会在边界之外也倾向底层。

### 根因 3：演进与验收只面向「仓库」，不面向「行为」

S3 + S5 + S7：新增入口的提交只要求「加代码 + 加测试 + 加一节文档」；验收只看单测与 `make check`；没有调用级采纳指标，也没有「替换旧路径」的强制步骤。于是每次改进都变成「并存」而不是「替换」，而并存的结果总是旧路径赢——因为旧路径在正文里更靠前、覆盖更全。

### 独立缺陷：安装/发布机制缺失（S4）

S4 不参与上面三条链，但它是「同步 2 端」失效的直接原因，且会让任何改进在某一端静默缺席。它必须与三条根因一起修，否则修好的入口也到不了 Codex 端。

## 6. 结构性方案

### 6.1 核心原则

**流程正文里的每一条可执行命令，必须来自单一的「动作→命令」源；旧入口在流程正文中消失，只能存在于「高级/排查」层。** 不是把文档写得更清楚，而是让「写旧命令」在结构上不可能、在 CI 上不通过。

### 6.2 机制 A：文档权威层次——单一命令源 + 生成流程正文

**做什么**

1. 新建 `meta/commands.yaml`（唯一手写源），每个流程动作一条：`id`、`command`（kt 形式）、`stage`、`legacy`（布尔，仅高级/排查）、`replaces`（旧命令）。
2. 扩展现有 `tools/gen_router.py`（它已经在生成 SKILL.md 的门禁块，见 `gen_router.py:27-30/263-295`），增加「命令块」生成：SKILL.md 流程正文中的命令由 `commands.yaml` 渲染，不再手写。
3. `references/flow.md`、`tooling.md`、`end-checklist.md` 只保留「何时/为什么」，删除裸命令；需要示例时指向 `kt --help` 或 `commands.yaml` 的 id。
4. CI 增加 `tools/check_entry_consistency.py`：扫描 `SKILL.md`、`references/*.md`、`README.md` 中的 `scripts/*.py` 与 `ledger.py <sub>` 命令；凡出现在流程正文而未在 `commands.yaml` 注册、或注册为 `legacy` 的 → FAIL。生成物与源不一致 → FAIL（复用 `--check` 模式）。

**对应问题**：S1、S3、S6。

**为什么是结构性**：它改变的是「文档怎么产生」，不是「文档写什么」。以后新增入口必须修改 `commands.yaml` 并重新生成，旧命令在流程正文中无法手写存在。

### 6.3 机制 B：命令单一入口——kt 覆盖闭包，错误路径不回流

**做什么**

1. 把 kt 扩成流程动作的完整闭包（可以仍是少量动词，内部子命令化）：
   - `kt skill`：技能加载记账（替代 `ledger.py skill`）；
   - `kt test --reopen/--pause/--resume`：覆盖已结论行、暂停、恢复（替代日志第 1249 行的回流）；
   - `kt import`：扫描导入（替代 `import_scan.py --append`）；
   - `kt plan`：非账本表的计划表编辑（或明确 `plan_edit.py` 为唯一非账本工具，但只在「高级」层出现）；
   - `kt end/check`：已有，补上 `--deliver` 的完整链路。
2. kt 的所有 WARN/错误/兜底只打印 kt 命令；底层命令只在 `kt --help-advanced` 或文档「排查」附录出现。`kt.py:77-105` 的 `fallback` 改为 kt 形式。
3. 保留 `ledger.py` 作为实现层与高级入口，但流程正文不再出现它；`ledger.py` 的直接调用在事件流中标记 `via: "ledger"`（见机制 C）。

**对应问题**：S2、S8，并减少 S1 的诱因。

**为什么是结构性**：它改变的是「入口的边界」——不再有「kt 管一半、ledger 管另一半」的裂缝。agent 在任何流程动作上都能留在 kt 内，底层只在排查时出现。

### 6.4 机制 C：采纳反馈回路——事件带 via，审计看入口

**做什么**

1. 在 `ledger.record_test`（`ledger.py:1027`）与所有写入事件处增加 `via` 字段：kt 写入为 `"kt"`，ledger 命令直接写入为 `"ledger"`，`plan_edit`/`import_scan` 写入为各自名字。字段是元数据，不改变事件语义与状态机。
2. `kt check` 与 `check_artifacts.py --stage end` 增加一条 WARN（不阻塞）：本次交战 `via=kt` 的事件占比低于阈值（例如 80%）时，提示「存在绕过入口的直接写入」，并列出动作分布。
3. `ledger.py audit` 增加入口使用表（按 via 分组计数），交给交付/复盘；不新增必跑命令。
4. 发布验收改为「行为验收」：新增/替换入口的提交，除单测外必须给出一次真实或回放会话的「首调用」证据（首条命令是否为 kt、入口占比），作为 PR/提交说明的一部分。

**对应问题**：S5、S7。

**为什么是结构性**：它让「采纳」从人的观察变成事件流里的可查询事实；下一次改进是否生效，不需要再靠人肉发现。

### 6.5 机制 D：演进与废弃机制——入口变更的强制清单 + 安装清单

**做什么**

1. 入口变更提交必须同时满足（写进 `CONTRIBUTING`/Makefile 的 `check`）：
   - 更新 `meta/commands.yaml`；
   - 重新生成 SKILL.md 命令块（`--check` 通过）；
   - 旧命令标 `legacy` 或删除，且流程正文不再出现；
   - 提交信息给出「旧命令 → 新命令」映射；
   - 更新安装 manifest。
2. 安装机制：新增 `make install`（或 `tools/install_skills.py`）把 `skills/` 同步到 `~/.claude/skills` 与 `~/.codex/skills`，写 `install-manifest.json`（技能名、version、sha256、目标端）；`make sync-check` 比对两端与仓库，任何漂移非零退出。
3. 版本策略：frontmatter `version` 改为随内容变化的语义版本或内容哈希；manifest 记录哈希，安装/检查时据此判断是否需要更新。
4. 文档发布说明增加「运行中会话需新会话生效」的提示；`kt new` 或首次 `kt test` 时打印当前技能版本与 manifest 状态，让版本可见。

**对应问题**：S3、S4、S7。

**为什么是结构性**：它把「替换旧入口」变成提交门禁，把「两端一致」变成可执行检查；不再依赖人记得同步。

### 6.6 优先级

| 优先级 | 动作 | 对应问题 | 工作量 | 为什么先做 |
|---|---|---|---|---|
| **P0** | 把流程正文 32/69/146/161/212-219/259/308 行的第一命令替换为 kt 形式；kt 补 `skill`/`--reopen/--pause/--resume`/`import`，错误提示只回 kt | S1、S2 | M | 这是直接决定下一次会话首条命令的改动；不做，后面都是空转 |
| **P1** | `meta/commands.yaml` + `gen_router.py` 命令块生成 + `check_entry_consistency.py` CI 门禁 | S1、S3、S6 | M | 把 P0 的替换固定下来，防止下一节又手写旧命令 |
| **P1** | `via` 字段 + `kt check`/`check_artifacts --stage end` 入口 WARN + audit 入口表 | S5 | S-M | 让采纳可观测；成本低、不改业务语义 |
| **P2** | `make install` + `install-manifest.json` + `make sync-check`；README 改安装方式 | S4 | S-M | 修「同步漏端」的机制，不再手工 cp |
| **P2** | 入口变更提交清单（commands.yaml/生成物/legacy/映射）+ 版本策略 | S3、S4、S7 | S | 把「加一节」变成「换路径」的强制流程 |
| **P3** | 行为验收（首调用/采纳率）写入发布流程；运行中会话的版本提示 | S5、S7 | S | 需要前几项提供数据，最后落地 |

### 6.7 验收标准（可测）

> 本节是 `380cc7d` 时点的验收；其中 1–4 已在 06:52 的修复中基本落地，复审验收见 8.5。

1. `grep` 流程正文（`SKILL.md` 1-337 行）中不再出现 `new_engagement.py`、`ledger.py add/skill/start/result`、`import_scan.py`、`check_artifacts.py` 作为「默认动作」；它们只出现在「高级/排查」标记下。
2. 新开会话的首个流程动作是 `kt new`，技能加载是 `kt skill`，写结果是 `kt test`；事件流 `via=kt` 占比 ≥ 80%（用真实回放或一次实战验证）。
3. CI 在「新增入口但未替换流程正文命令」的提交上失败；`commands.yaml` 与生成物 `--check` 一致。
4. `make sync-check` 在两端任一漂移时非零退出；安装 manifest 的 sha256 与仓库一致。
5. 42 个 `test_kt.py` 仍全绿，且新增 1 个「流程正文命令都来自 commands.yaml」的测试。

### 6.8 Owner 决策点

> 决策点 1–4 已在 06:52 的修复中部分落地；复审后真正需要拍板的是 8.6 的三项。

1. **是否接受「kt 为日常唯一入口」**：这意味着 `ledger.py`、`plan_edit.py`、`import_scan.py`、`new_engagement.py` 从流程正文消失，只在排查/高级模式出现。若否，S1/S2 无法根治。
2. **`plan_edit.py` 的定位**：它是「非账本表编辑」的独立工具，还是也收进 `kt plan`？前者需要明确它不在流程正文出现；后者能保证单一入口，但 kt 会变大。
3. **是否接受事件流新增 `via` 字段**：这是向后兼容的元数据，但会改变事件格式；不接受的替代方案是只能靠会话日志做人工审计（不可持续）。
4. **是否接受 `make install` + manifest + `sync-check`**：安装目标只有 Claude Code 与 Codex，符合既有边界；但需要维护 manifest 与两端路径。
5. **是否把「行为验收」纳入发布**：这会改变「测试全绿即完成」的验收文化；需要 owner 明确「下一次实战首调用」是发布门槛，还是仅作为观察指标。

## 7. 结论

> 本节是对 `380cc7d` 时点的结论；06:52 的修复已解决三条主根因，当前仍开放的问题与复审方案见第 8 节。

kt 没有被用上，不是因为文档没写、也不是因为 Claude 端没同步，而是因为：

1. **它没有替换流程正文的命令**——agent 按正文执行，推荐表不在执行路径上；
2. **它不覆盖流程的高频强制动作**——碰到边界就被 kt 自己送回 `ledger.py`；
3. **系统看不见「没用上」**——测试只证功能，CI 只看仓库，事件流没有入口字段；
4. **安装靠手工**——Codex 端漏同步就是机制缺失的直接证据（06:40 已手工修复，但机制仍在）。

前三项是「改进不被采纳」的通用机制；第四项是「同步两端」不可验证的原因。修法不是再补一节文档，而是：**单一命令源 + 流程正文生成 + 入口覆盖闭包 + 事件级采纳度量 + 安装/废弃门禁**。其中 P0 的两件事（替换流程正文命令、kt 补边界动词）应当先做，否则后续机制没有可固定的对象。

## 8. 修复后复审（HEAD `0228cf1`，06:52）

### 8.1 已落地的修复（结构上已修）

| 原问题 | 当前实现 | 证据 |
|---|---|---|
| S1 流程正文命令优先于推荐入口 | 默认动作全部改为 `kt`；命令表由 `meta/commands.yaml` 生成 | `SKILL.md:190-214`；`meta/commands.yaml`；`check_entry_consistency.py` PASS 15 条 |
| S2 kt 覆盖不闭合、错误回流 | kt 扩展到 14 个动词；错误/兜底只打印 kt 命令 | `kt.py:827-958`（parser）；`SKILL.md:217`；`systemic-fix:1.2` |
| S3 只加一节、旧命令未废弃 | `commands.yaml` 的 `legacy` 白名单 + CI 一致性检查；默认语境 0 条底层命令 | `meta/commands.yaml` 的 `legacy` 段；`SKILL.md:336-343` 仅保留「高级/排查」 |
| S4 安装无机制 | `make install`/`make sync-check` + `install_skills.py` + manifest/sha256 | `Makefile:47-52`；`tools/install_skills.py`；`sync-check` 两端 PASS |
| S5 采纳不可观测 | 事件带 `via`；`kt audit` 输出入口表；`check_artifacts` 有 `ledger.entry.via` WARN | `ledger.py:68-75`、`:1951-1971`；`check_artifacts.py` 的 `detect_ledger_entry_via` |
| S6 references 不同源 | flow/tooling/end-checklist/README 默认动作同步为 kt | `systemic-fix:1.3`、`5.1` |

修复报告自身的验收：555 个测试、84.2% 覆盖率、`make check` 6 条全 PASS、两端 `sync-check` PASS（`systemic-fix:6-10`）。**S1/S2/S3/S4/S6 已修复；S5 只做到「可观测但不阻断」；S7 只做到「提示新会话生效」；S8（调用成本）未修。**

### 8.2 仍开放的五条回路

#### T1（高）：结束门禁没有触发点——不跑 `kt end` 就零成本

**证据**

- 会话 362 全程 0 次 `kt end`、0 次 `kt check`、0 次 `kt audit`；会话最后被用户中断，不是按结束检查收尾（日志第 1275 行是手工 Edit，之后无工具调用）。
- `kt end` 只在被调用时运行 `run_rules(work, "end")`（`kt.py:767-788`）；没有任何 hook、交付前命令或会话后评估器强制它执行。
- 文档写「结束前运行 `kt audit --stage end`，有 FAIL 不得结束」（`SKILL.md:232`），但这是对 agent 的嘱咐，不是系统触发。

**机制**：所有门禁都是「自选执行」——调用后才生效，不调用则零成本。这与「推荐入口」的问题同构：把强制寄托在 agent 的选择上。

**后果**：下一次会话仍可能跳过 `kt end` 直接交付；届时即使 `kt end` 能发现所有问题，也没有机会运行。

#### T2（高）：结束证明可伪造——检查表只查状态，不查执行

**证据**

- `check_artifacts.py:1146-1200` 的结束检查规则只校验：1–14 项齐全（`end_check.items`）、状态在枚举内（`end_check.status_enum`）、状态非空（`end_check.status_filled`）、无 FAIL（`end_check.no_fail`）。
- 不校验「输出」列是否来自真实命令，不校验 `kt end`/`kt check` 是否执行过，也不校验 `### 验证工具` 的内容与事件流一致。
- 没有 attestation：`ledger.py:443` 的 `protected_sha256` 只用于 freeze，不用于结束证明。

**机制**：结束检查是「文档表格 + 人/agent 填状态」，不是「机器验证的执行记录」。agent 可以手写 14 行 PASS 而从未运行任何命令。

**后果**：结束门禁可被绕过；「结束检查全 PASS」不能作为交付可信度的证据。

#### T3（高）：`plan_edit`/手工 Edit 是最大旁路，且 via 完全看不到

**证据**

- `plan_edit.py` 全文没有 `via`/`event`/`ledger` 写入（只 `reject_ledger_section`，见 `plan_edit.py:54/64/150/168`）；`kt plan` 只是转发 `plan_edit.main`（`kt.py:637-647`）。
- `via` 只统计 `row/status/pause/resume/skill_load/skill_set/freeze/unfreeze`（`ledger.py:72-75`），不包含 plan 编辑。
- 会话 362 有 11 个 `plan_edit` 编辑块（深度清单、假设、权限账本、资产基线、覆盖清单、下一步），是实际最高频的写入；这些在 via 表里全部不可见。
- 手工 `Edit plan.md`（日志第 1275 行）同样无事件。

**机制**：采纳度量只覆盖「账本事件」，不覆盖「计划表写入」。一个 agent 可以 100% 用 `plan_edit`/手工 Edit 完成所有计划维护，同时 via 表显示 100% kt（因为账本事件都来自 kt）——指标会给出假阳性。

**后果**：`via` 的 WARN 与「kt 占比 ≥80%」不能证明 agent 走了入口；真正的旁路（计划表）不在统计内。

#### T4（高）：无事件流可整体绕过所有 via 门禁

**证据**

- `ledger.py:1512-1520`：`render --check` 在没有事件流时打印 `LEGACY: 无事件流，跳过一致性检查` 并返回 0。
- `check_artifacts.py:605/637/651`：`ctx.ledger_events is None` 时，`detect_ledger_status_transition`、`detect_ledger_skill_load_order` 等直接返回空。
- `detect_ledger_entry_via` 同样在 `ledger_events is None` 时返回空；`entry_via_stats` 的 `total=0` 使 `min_events=5` 直接跳过。
- `new_engagement.py:71-72` 明确不预创建 `evidence/ledger.jsonl`；首次写入时才创建。

**机制**：系统允许「v3 交战 + 手工维护 plan.md 账本表 + 不写事件流」。这种交战没有任何事件，所有 entry/via/skill-order 规则都不适用，门禁全部静默通过。

**后果**：入口采纳的门禁可以被「不用账本」整体绕过；这与「事件流是唯一写路径」的设计目标矛盾。

#### T5（高）：via 算不出方案承诺的指标

**证据**

- `kt new` 只创建骨架，不写事件（`kt.py:350-370`；`new_engagement.py:71-72` 不预创建 `ledger.jsonl`）。因此「首条流程命令是 `kt new`」无法从事件流得出。
- `row` 事件没有 `action` 字段（`ledger.py:1006/1269`），无法区分 `kt test new`、`kt import --append` 与旧表迁移。
- 「kt 动词覆盖 new/skill/import/result 4/4」需要知道每条命令的 verb，但事件只记录 `kind`，不记录 verb。

**机制**：事件模型是为账本状态设计的，不是为「入口行为」设计的；`via` 只能回答「这条账本事件来自哪个入口」，不能回答「会话的第一步是什么、用了哪些动词」。

**后果**：修复报告里的「首调用 `kt new`」「4/4 覆盖」只能靠脚本化回放（`tests/test_entry_flow_replay.py`）证明工具链可用，不能证明真实会话；验收仍缺数据源。

### 8.3 次要遗留

- **T6（中）**：`SKILL.md:336-343` 的「高级/排查入口」仍列出 `ledger.py add/start/result/pause/resume/skill/set-skill` 等底层命令。检查器因标题豁免，但 agent 深读时仍会看到完整底层解；这是潜在的边界回流点（本次会话发生在该段存在之前，不能作为实证）。
- **T7（低-中）**：25 个技能的 `version` 仍是 0.1.0，只有 pentest-flow 升到 0.2.0；`install_skills.py:147-149` 对「内容变化但版本未更新」只打印 WARN，不阻断。版本仍不能可靠指示内容。

### 8.4 复审后的方案：只补五条回路，不重复已落地机制

已落地的命令源、kt 闭包、via、安装机制不再重做。P0 四件事：

1. **结束契约闭环（T1+T2）**：`kt end` 内联 `ledger audit --stage end`（或强制先 `kt audit`）；`kt check --stage end` 默认 strict；结束成功后在 `plan.md` 写入 attestation（事件流 seq/末条哈希、structure 结果、via 统计），`check_artifacts --stage end` 校验 attestation 与当前事件流一致；手工填 PASS 但无 attestation → FAIL。
2. **旁路留痕（T3）**：`kt plan`/`plan_edit` 写 `plan.revision` 事件（section + row hash），纳入 `via` 统计；`kt end` 要求 `ledger render --check` PASS（表-流一致）。手工 Edit 无法拦截，但账本章节的手工改动会被 render 一致性检查发现；非账本章节至少要有 revision 事件。
3. **无事件流门禁（T4）**：v3 交战的账本表有行但 `evidence/ledger.jsonl` 不存在 → `kt end` FAIL；`render --check` 对 v3 无事件流改为 FAIL（当前是 LEGACY 跳过）；`entry_via_stats` 在 total=0 且 v3 时不再静默跳过。
4. **会话后评估器（T1+T5）**：新增只读工具解析会话日志（Claude/Codex 的 JSONL 或脱敏副本），输出首条流程命令、kt/ledger/plan_edit/import_scan 次数、kt 动词覆盖、旁路清单；发布验收用一次真实或脱敏回放，`via` 表只作辅助证据。评估器不进入 agent 每步流程，只在会话后运行。

P1（不阻塞）：

5. `via` 补 `action`/`verb` 字段；`kt new` 写一条 `bootstrap`/`session_start` 事件，让首条命令可计算；`row` 事件区分 `test new`/`import`。
6. 版本 0.2.0 全面 bump，`install_skills.py` 对「内容变化但版本未更新」改为 FAIL（或 make check 阻断）。
7. 把 `SKILL.md:336-343` 的高级命令移到 `references/advanced.md`（默认不加载），SKILL 只留「排查入口见 advanced」一行。

**明确砍掉**（基于复审反证）：

- `bin/kt`：会话 362 的 kt 调用是自己构造绝对路径成功的，调用成本不是主因；且 bin/kt 与安装清单的内容哈希会互相冲突。
- `kt next` 表格化：现有 canonical 格式是有序列表，改成表格会造成格式分裂。
- 更侵入的正文 marker 生成：`commands.yaml` 的生成块已覆盖默认命令位，不需要为每个命令位加 marker。

### 8.5 复审验收标准

1. **结束**：手工把 14 项填 PASS 但没有 attestation → `kt end`/`check_artifacts --stage end` FAIL；不跑 `kt end` 的会话由会话后评估器标记。
2. **旁路**：只用 `plan_edit` 维护计划表、账本事件全部来自 kt → 评估器显示 plan 旁路次数与 via 表分离；`render --check` 能发现账本表被手改。
3. **无事件流**：v3 交战只手工编辑 plan.md、不建 `ledger.jsonl` → `kt end` FAIL，不再 LEGACY 跳过。
4. **指标**：评估器能输出首条流程命令、kt 动词覆盖（new/skill/import/test/plan/end）、底层直调次数；下一次实战按此验收，而不是只看 `via` 占比。
5. **回归**：现有 555 测试与 `make check` 全绿；新增的「不跑/伪造/无流/旁路」四类夹具测试必须先红后绿。

### 8.6 复审结论

06:52 的修复是对的：它把「推荐入口」升级为「命令源 + 闭包 + 安装 + 度量」的协议，三条主根因在结构上已解决，且没有碰授权体系。修复报告对边界的说明（未真实开战、未升级其他技能版本、未解决调用路径）也诚实。

但复审暴露的是同一类问题的更深一层：**门禁是自选的、证明是可伪造的、旁路是不可见的**。这不是 kt 的缺陷，而是「所有强制都依赖 agent 主动执行」的系统性风险。只要结束检查可以在没跑命令的情况下被填成 PASS，只要不建事件流就能让所有 via 规则静默通过，下一次「更好设计」仍可能重复同样的结局。

因此，当前最该做的不是再加一个入口，而是给结束与采纳各加一个**不可绕过、不可伪造、会话后可验证**的锚点：`kt end` 的 attestation、v3 的事件流门禁、以及会话后的只读评估器。这三件事决定这套入口协议是「真的闭环」还是「又一层更好但没人用的机制」。

### 8.7 后续更新（同日 kt 优化）

本节的 T1–T7 与 8.4 方案是 06:52 时点的判断。同日落地的 kt 优化（`analysis/kt-optimization-2026-12-13.md`，提交 `ebba728`/`6f66052`/`b2492d8`）处理了其中与日常易用性直接相关的部分，并改变了 8.4 的一个结论：

- 批量写账本：`kt test --from-json`（数组/JSONL/stdin，单锁一次写入，失败整批回滚）；`kt test` 文本模式写入前提示待测数。
- `kt --help` 分「日常/进阶」；`kt skill --set-row` 合并旧行补技能（`kt set-skill` 保留兼容）。
- `make install` 生成 `~/.local/bin/kt`；8.4「明确砍掉 bin/kt」的结论被主人决策覆盖。
- 多 `Work/OC-*` 自动选择最近活动目录；`kt check --stage skeleton` 修复。
- 结束检查新增事件时间分布 WARN（check/end/audit/deliver），不阻塞。
- pentest-flow 升至 0.3.0；验收 631 tests、84.8% 覆盖率、`make check` 6/6、`sync-check` 两端 PASS。

T1/T2/T3/T4/T5（结束 attestation、plan 旁路留痕、无事件流门禁、会话后评估器）不在本次范围，仍是开放项。

## 附录：证据索引

### 运行时与文档

- `skills/pentest-flow/SKILL.md`：32、52、69、106、142、146、161、174、190-206、212-219、232-236、241、259、268、308
- `skills/pentest-flow/scripts/kt.py`：5-11（五动词）、77-105（兜底命令）、612-662（parser）
- `skills/pentest-flow/scripts/ledger.py`：1027（`record_test`）、1686（`audit_skill_order`）、1883（`force.used`）、2014（规则表）
- `skills/pentest-flow/scripts/check_artifacts.py`：264-273（技能加载规则）、1514（加载顺序检测）
- `skills/pentest-flow/references/flow.md`：5-6；`tooling.md`：118-127；`end-checklist.md`：29
- `README.md`：48；`Makefile`：15/17/20/24/28/36
- `.github/workflows/ci.yml`：34-54
- `tests/test_kt.py`：42 个用例；`tests/test_engagement_e2e.py`：无 kt

### 会话日志（JSONL 行号为 0-based）

- 会话 362：第 26（Skill）、44（new_engagement）、66（ledger skill）、532/537（ledger add）、564（kt test 首用）、582（plan_edit）、983/992/1248（kt test）、1249（兜底命令）、1258（ledger 重开）、1275（手工 Edit plan.md）
- 对照会话：第 44（new_engagement）、64（ledger skill）、589（kt test）

### 安装

- `~/.claude/skills/pentest-flow/SKILL.md`、`scripts/kt.py`、`scripts/ledger.py`：与仓库一致（mtime 05:47/05:46）
- `~/.codex/skills/pentest-flow/`：06:40 前为 12-11 00:20 旧版（无 kt.py、契约 v2）；06:40 后与仓库一致

### 当前 HEAD（0228cf1，06:52 复审）

- `meta/commands.yaml`：15 条命令 + `legacy` 白名单
- `skills/pentest-flow/SKILL.md:190-214`（生成的统一入口命令块）、`:336-343`（高级/排查入口）
- `skills/pentest-flow/scripts/kt.py:827-958`（14 动词 parser）、`:350-370`（`cmd_new` 不写事件）、`:637-647`（`kt plan` 转发）、`:767-788`（`kt end` 只跑结构检查）
- `skills/pentest-flow/scripts/ledger.py:68-75`（via 常量与 `ENTRY_EVENT_KINDS`）、`:1512-1520`（`render --check` 无流 LEGACY 跳过）、`:1951-1971`（via 统计）
- `skills/pentest-flow/scripts/check_artifacts.py:1146-1200`（结束检查只查状态）、`detect_ledger_entry_via`（WARN）
- `skills/pentest-flow/scripts/plan_edit.py:54/64/150/168`（不写事件）
- `skills/pentest-flow/scripts/new_engagement.py:71-72`（不预创建 ledger.jsonl）
- `Makefile:47-52`（install / sync-check）
- `tools/install_skills.py:147-149`（版本未更新只 WARN）
- `analysis/systemic-fix-2026-12-13.md:6-10`（555 tests / 84.2% / check PASS / sync-check PASS）
