# 产物格式统一设计

- 日期：2026-12-02
- 状态：待批准
- 范围：`skills/pentest-flow`、`tools/`、产物格式文档与测试

## 1. 背景

对 25 个真实交战目录（`/root/DSH/Work`）的审计发现，产物格式存在结构性漂移：

| 现象 | 数据 |
|---|---|
| findings 标题格式 | 22 个案例用 `## F-`，3 个用 `## F1`（camel、lab、xinference） |
| 结束检查项数 | 规则要求 14 项；1 个规则生效后的案例用了 11 项（192） |
| 校验覆盖 | `check_artifacts.py` 只认 `^## F-`，结束检查只要求「≥12 条非空行」 |
| 规则定义位置 | 分散在 `SKILL.md`、`flow.md`、`end-checklist.md`、`check_artifacts.py` 四处 |
| 工具可见性 | `tools/` 不随技能安装；`/root/.dsh/skills/` 下没有 `check_artifacts.py`，真实交战中从未可调用 |

根因不是模型偶然写错，而是：

1. 格式定义有多个副本，改一处不会同步其他处；
2. 产物结构靠模型手写，没有生成器；
3. 校验工具太松，且不在运行路径里。

## 2. 意图与为什么现在做

目标是让产物格式**可生成、可校验、可迁移**，使「统一」从一次性整理变成持续可维持的状态。

现在做的前提已经具备：

- 结束检查 14 项规则自 2026-11-27 起稳定；
- 25 个真实交战样本足以量化漂移；
- `env-map` 规则生效后取得 exec 的 10/10 案例全部遵循，证明「规则写进文件 + 工具化」的路径在真实使用中有效。

## 3. 目标

1. **单一权威**：新增 `references/artifact-schema.md`，定义章节、标题格式、表格列、状态枚举、结束检查项；其他文档只引用不复制。
2. **源头生成**：`scripts/new_engagement.py` 按模板生成 `Work/OC-<target>/` 骨架，模型只填内容。
3. **运行时校验**：`scripts/check_artifacts.py` 随技能安装，严格校验标题编号、14 项结束检查、状态枚举、证据存在性；新增 `--skeleton` 开局模式与 `--allow-legacy` 历史模式。
4. **历史迁移**：`tools/normalize_work.py` 对历史 `findings.md` 做机械、可逆、幂等的编号归一化，默认 dry-run + 备份。
5. **防回归**：CI 用「schema JSON 块 ↔ 校验器常量 ↔ 生成模板」三方比对，加「生成 → 校验」fixture，保证三者一致。
6. **文档一致**：清除「结束检查 12 条」等旧提法；`check_artifacts.py` 的定位从「仓库工具」改为「随技能安装的运行时工具」。

## 4. 非目标

- 不改变账本、清单、复盘、授权规则的语义。
- 不引入 YAML/JSON 结构化产物；markdown 仍是唯一载体（schema 内的 JSON 块只用于 CI 比对，不是产物）。
- 不修改历史案例的内容、证据、状态、结论。
- 不为历史案例补造结束检查结果。
- 不把 `check_artifacts.py` 重写成新工具；只增强现有校验。
- 不自动修复 FAIL 项。
- 不统一历史 findings 标题的分隔符与状态写法（只归一化编号）。

## 5. 反目标

- 工具对合法产物误报，导致 agent 不敢结束交战。
- 迁移破坏证据路径或 findings 正文。
- 模板、schema、校验器三处再次漂移。
- 新工具依赖非标准库，破坏「零依赖」。
- 安装副本与仓库版本不一致，DSH 里运行旧工具。
- 骨架模式被误用为结束态校验，掩盖未完成项。

## 6. 约束

- 运行时脚本只用 Python 标准库。
- 技能安装方式是 `cp -a skills/. <客户端技能目录>`；`tools/` 不随技能安装。
- agent 的 cwd 是交战工作目录，脚本必须按 `__file__` 定位技能内资源。
- CI 使用 `python -m unittest discover -s tools -p "test_*.py"`；测试可直接加载技能内脚本。
- 规则与文档使用中文；代码与路径保持原样。
- 历史产物位于仓库外（`/root/DSH/Work`），迁移工具必须支持任意路径参数。

## 7. 方案与选择

| 方案 | 内容 | 取舍 |
|---|---|---|
| A. 单点收口 | 只集中格式定义 + 收紧校验 | 半天；不解决模型手写结构的自由度 |
| **B. 收口 + 生成 + 迁移** | A + `new_engagement.py` + `normalize_work.py` + CI fixture | 1–2 天；从源头消除格式自由度，历史可迁移 |
| C. 结构化产物 | 账本/清单改 YAML/JSON 渲染 | 机器校验最彻底，但违背产物自包含、人可读，历史无法平滑迁移 |

**选择 B。** C 的收益不抵迁移成本与可读性损失；A 只治标。

## 8. 已确认决策

### 8.1 工具位置

| 工具 | 仓库位置 | 安装后位置 |
|---|---|---|
| `new_engagement.py` | `skills/pentest-flow/scripts/` | `<skills>/pentest-flow/scripts/` |
| `check_artifacts.py` | `skills/pentest-flow/scripts/`（运行时实现） | `<skills>/pentest-flow/scripts/` |
| `check_artifacts.py` 薄封装 | `tools/check_artifacts.py` | 不安装 |
| `normalize_work.py` | `tools/` | 不安装 |
| 模板 | `skills/pentest-flow/references/templates/` | 随技能安装 |
| 测试 | `tools/test_*.py` | 不安装 |

理由：交战时会运行的工具必须随技能安装；`tools/` 只放仓库治理与 CI 工具。项目已有先例：`query_cve.py` 的实现随 `cve-triage` 安装，仓库内是薄封装。

### 8.2 历史产物迁移

**推荐：默认 dry-run，用户确认后 apply，apply 前逐文件备份。**

- 迁移范围仅限 `findings.md` 的标题编号：纯数字变体 `## F<N>`、`## F-<N>`（位数不足三位）→ `## F-<三位编号>`；`## F-abc` 跳过并 WARN。
- 不修改标题其余部分、结束检查表、正文、证据、状态。
- 保留原文件备份到 `<work>/.normalize-backup-<timestamp>/`。
- 幂等：已符合格式的文件不产生变更。
- 迁移后历史案例仍可能因 11/12/13 项结束检查而不符合 14 项；用 `--allow-legacy` 审计，不补造结果。
- 验收判据是「编号前缀符合 `## F-\d{3}`」，不是完整格式；完整格式是推荐规范，不强制历史标题改写。

### 8.3 工具与结束门禁

**推荐：不新增第 15 个编号项。** 在 `end-checklist.md` 的 14 项表之后增加 `### 验证工具` 子节：

- 结束前必须运行 `check_artifacts.py <Work/OC-<target>>`（结束态模式，默认）；
- 把命令与输出写入 `plan.md` 的 `### 验证工具` 子节；
- `exit 0` 为通过；`exit 1` 必须逐条修复，或对确实属于历史豁免的项写明理由并标 `blocked`；
- 不改变「14 项」的既有计数与 README 提法。

解析约束：`section_lines()` 遇到 `##`/`###` 即停止，因此 `### 验证工具` 的内容不会进入 14 项结束检查的记录集合。校验器的「14 项」与「不得有 FAIL」只解析 `## 结束检查` 下的表格行，不扫描子节文本。

## 9. 详细设计

### 9.1 目录布局

仓库：

```text
skills/pentest-flow/
  SKILL.md
  references/
    artifact-schema.md          # 新增
    templates/
      plan.md                   # 新增
      findings.md               # 新增
      roe.yaml                  # 新增
    ...原有文件
  scripts/
    new_engagement.py           # 新增
    check_artifacts.py          # 新增（从 tools/ 移入并增强）
    shared/encode.py            # 原有

tools/
  check_artifacts.py            # 改为薄封装
  normalize_work.py             # 新增
  test_new_engagement.py        # 新增
  test_normalize_work.py        # 新增
  test_schema_consistency.py    # 新增
  test_check_artifacts.py       # 扩充
```

安装后（DSH 示例）：

```text
/root/.dsh/skills/pentest-flow/
  SKILL.md
  references/
    _shared/
    artifact-schema.md
    templates/{plan.md,findings.md,roe.yaml}
    ...原有文件
  scripts/
    new_engagement.py
    check_artifacts.py
    shared/encode.py
```

### 9.2 `artifact-schema.md`

**覆盖范围（唯一权威）：**

1. **产物文件清单与条件**：哪些文件必有、哪些按条件生成。路径与安全规则引用 `constitution.md` §12，不复制。
2. **plan.md 章节**：资产基线、攻击面账本、深度清单、覆盖清单、假设、权限账本、技能加载、复盘、结束检查；条件章节：通道判定、交接块、环境图摘要、下一步 3 个动作。只定义「存在性与必填性」，模板细节留在 `flow.md`。
3. **各表表头与状态枚举**：按对象分开定义——账本（`untested/testing/confirmed/candidate/negative/blocked/n/a`）、深度清单（`todo/doing/done/n/a/blocked`）、覆盖清单（`confirmed/candidate/negative/blocked/not_applicable`）、假设、env-map、attack-path。
4. **findings 标题**：
   - 机器强制：`^##\s+F-\d{3,}\b`（编号前缀）。
   - 推荐完整格式：`## F-001 <标题> — <状态>`。
   - 状态不新增机器校验；沿用现有「confirmed 必须有证据」检查。历史标题的 `（confirmed，信息收集）`、`F-001.` 等写法在 `--allow-legacy` 下可接受。
5. **结束检查**：14 个编号项，每项有状态列；规则判据以 `end-checklist.md` 为准，schema 只定义格式。
6. **历史兼容**：`--allow-legacy` 的豁免范围与「不补造结果」原则。

**不覆盖（避免新的双副本）：**

- 授权分级、写入判定、证据标准 → `constitution.md`。
- 复盘审计维度判据 → `review-audit.md`。
- 交接块字段 → `handoff.md`。
- attack-path/env-map 的内容判据 → `flow.md` 模板与校验器。
- 播报格式 → `reporting.md`。

**机器可读块：** 文件末尾放一个 ```json 块，定义 `plan_sections`、`status_enums`、`end_check_items`、`findings_id_pattern`。CI 的 `test_schema_consistency.py` 解析它，与 `check_artifacts.py` 的模块级常量、`new_engagement.py` 的生成物比对。JSON 块是 schema 的一部分，不引入运行时解析。

### 9.3 模板

`templates/plan.md`：

- 用 `{{TARGET}}`、`{{DATE}}`、`{{TIME}}` 占位符。
- 包含全部必填章节的空表，表头与 schema 完全一致。
- `## 技能加载` 为空表（不预置行）——保持「加载后立即记录」的纪律，不写与实际加载时间不符的记录。
- `## 复盘` 为空（不预置占位）。
- `## 结束检查` 预置 14 行编号空表，状态列留空。
- 不写相对 `.md` 链接，避免 `check_links.py` 断链。

`templates/findings.md`：

- 文件头 + `## F-001 <标题> — <状态>` 的注释示例（不产生真实 finding）。

`templates/roe.yaml`：

- 与 `SKILL.md` 的 RoE 模板一致，`target` 用 `{{TARGET}}`。

### 9.4 `new_engagement.py`

用法：

```bash
python3 <skill>/scripts/new_engagement.py <target> [--cwd <dir>] [--force]
```

行为：

1. 规范化 target：去掉 scheme、端口、路径，只保留主机名/IP（与 `SKILL.md` 一致）。
2. 目标目录 `<cwd>/Work/OC-<target>/`；`cwd` 默认当前目录。
3. 已存在时默认拒绝并退出 1；`--force` 才覆盖，但覆盖前把已有文件备份到 `.new-engagement-backup-<timestamp>/`。
4. 创建 `evidence/{scripts,src,tokens}/`。
5. 读取 `../references/templates/`（按 `__file__` 定位），替换占位符，写入 `roe.yaml`、`plan.md`、`findings.md`；`{{DATE}}`/`{{TIME}}` 用本机当前时间。
6. 输出创建的路径清单与下一步提示（问用户四件事仍由 `SKILL.md` 流程负责）。
7. 零依赖；Windows 路径兼容。

### 9.5 `check_artifacts.py` 增强

保留现有全部检查，新增/收紧：

1. **findings 标题**：只接受 `^##\s+F-\d{3,}\b`；出现 `^##\s+F\d` 时输出 `FAIL: findings 标题格式应为 ## F-001`，并提示运行 `normalize_work.py`。不强制标题分隔符与状态写法。
2. **结束检查**：
   - 只解析 `## 结束检查` 下的表格行（`### 验证工具` 子节自动排除）；
   - 必须是 14 个编号项（1–14），编号连续，每项有状态列（`PASS / FAIL / N/A / 待`）；
   - 「不得有 FAIL」只检查表内状态列；
   - 缺项、编号不连续、状态为空报 FAIL。
3. **状态枚举**：沿用现有枚举检查，补齐 `假设` 与 `attack-path` 的合法值。
4. **`--skeleton`（开局模式）**：
   - 跳过：技能加载表非空、复盘 ≥5 条、结束检查 14 项状态、结束检查 FAIL；
   - 保留：章节存在、表头存在、`roe.yaml` 存在、`evidence/` 目录、findings 编号格式；
   - 用于 `new_engagement.py` 生成后的自检，退出码 0。
5. **`--allow-legacy`（历史模式）**：
   - 豁免降为 WARN：findings 编号格式（`F1` 非 `F-`）、结束检查项数非 14；
   - 其余检查仍 FAIL。
6. **退出码不变**：0 PASS、1 FAIL、2 参数错误。
7. **提示语**：`STRUCTURE PASS` 后明确「这是结构检查，不是结束门禁」；`--skeleton` 输出 `SKELETON PASS`。

### 9.6 `normalize_work.py`

用法：

```bash
python3 tools/normalize_work.py <Work 根> [--dry-run|--apply] [--backup-dir <dir>]
```

行为：

1. 扫描 `<Work 根>/OC-*/findings.md`。
2. 正则 `^##\s+F(\d+)(.*)$`（编号后可为空）匹配标题行，替换为 `## F-<编号补零到三位>\2`。
   - `## F1` → `## F-001`
   - `## F12 标题` → `## F-012 标题`
   - `## F1. 标题` → `## F-001. 标题`
   - `## F-001`、`## F-abc` 不变；`## F-abc` 输出 WARN 并跳过。
3. 默认 dry-run，打印每个文件的变更前后行与统计。
4. `--apply` 前把原文件复制到 `<work>/.normalize-backup-<timestamp>/findings.md`；备份失败则跳过该文件并报错。
5. 幂等；不修改其他文件、不补造内容、不改标题其余部分。
6. 输出汇总：扫描文件数、变更文件数、变更行数、跳过数。

### 9.7 文档修改清单

| 文件 | 修改 |
|---|---|
| `skills/pentest-flow/SKILL.md` | 产物节指向 `artifact-schema.md`；删除重复的状态枚举与格式细节；「定位技能脚本」改为 `scripts/check_artifacts.py`、`scripts/new_engagement.py` 随技能安装；新目标第一步改为运行 `new_engagement.py`（保留手工 mkdir 作为回退）；结束检查增加 `### 验证工具` 要求 |
| `skills/pentest-flow/references/flow.md` | 状态枚举改为引用 schema；findings 模板改为 `## F-001`；增加模板目录说明；保留表头示例 |
| `skills/pentest-flow/references/end-checklist.md` | 14 项保持不变；表后增加 `### 验证工具` 小节；第 8 项引用 schema |
| `skills/pentest-flow/references/tooling.md` | 增加运行时脚本定位与调用示例 |
| `skills/pentest-flow/references/handoff.md` | 不变（交接块字段仍由本文件定义） |
| `skills/pentest-flow/references/constitution.md` | §12 产物位置保留；schema 引用它，不复制 |
| `tools/README.md` | 删除「结束检查 12 条」；说明运行时实现与薄封装；新增两个工具说明 |
| `README.md` | 核对 14 项提法；工具说明与安装结构同步 |
| `.github/workflows/ci.yml` | 不需要新增步骤；`unittest discover` 自动覆盖新测试 |

### 9.8 CI 测试

`test_new_engagement.py`：

- 生成骨架后文件齐全、占位符已替换、14 项表存在。
- 已存在目录默认拒绝；`--force` 创建备份。
- 生成结果直接通过 `check_artifacts --skeleton`。

`test_check_artifacts.py` 扩充：

- 合法骨架 `--skeleton` PASS。
- 结束态合法产物 PASS。
- `## F1` 在严格模式 FAIL，在 `--allow-legacy` 下 WARN。
- 13 项结束检查 FAIL。
- 非法状态 FAIL。
- 证据缺失 FAIL。
- `### 验证工具` 内含 `FAIL:` 文本不影响 14 项判定。

`test_normalize_work.py`：

- `## F1` → `## F-001`、`## F12` → `## F-012`、裸 `## F1` 也能转换。
- 幂等。
- `--apply` 产生备份；dry-run 不写文件。
- 不改正文与证据路径。

`test_schema_consistency.py`：

- 解析 `artifact-schema.md` 的 JSON 块。
- 与 `check_artifacts.py` 的模块级常量（章节、状态枚举、结束检查项数、findings 正则）比对。
- 与 `new_engagement.py` 生成的骨架章节比对。

## 10. 验收标准

1. 仓库 CI 全绿（现有 7 道 + 新增测试）。
2. `new_engagement.py` 生成的骨架不经修改即通过 `check_artifacts.py --skeleton`；结束态产物通过默认模式。
3. 对 3 个 `## F1` 历史案例 dry-run，输出正确映射；apply 后标题编号全部符合 `## F-\d{3}`，正文与证据不变。
4. `/root/.dsh/skills/pentest-flow/scripts/` 下能看到两个新脚本；模板可读。
5. 文档中不再出现「结束检查 12 条」；`SKILL.md` 不再称 `check_artifacts.py` 为「仓库工具」。
6. 25 个历史目录的 `findings.md` 除标题编号外无内容变化（可用 diff 验证）。
7. `test_schema_consistency.py` 通过，schema、校验器常量、生成模板三方一致。

## 11. 风险与回滚

| 风险 | 应对 |
|---|---|
| 严格校验误报历史产物 | `--allow-legacy`；迁移前 dry-run |
| 骨架模式掩盖未完成项 | 骨架模式只用于开局；结束检查仍要求默认模式 |
| 模板与 schema 漂移 | `test_schema_consistency.py` 三方比对 |
| `--force` 覆盖用户产物 | 默认拒绝；覆盖前备份 |
| 迁移破坏正文 | 正则只匹配标题行；apply 前备份；可 diff 回滚 |
| 安装副本不同步 | 实施时执行一次 `cp -a skills/. /root/.dsh/skills/`；文档写明 |
| 增加流程负担 | 只多一条命令；工具输出直接贴入 plan.md |

回滚：删除新文件、恢复 `tools/check_artifacts.py`、从备份目录还原历史 findings；规则文档的修改可用 git 反向应用。

## 12. 留给构建者的细节

- `artifact-schema.md` 的具体措辞与 JSON 块字段命名。
- 模板占位符的替换实现与转义规则。
- `normalize_work.py` 的报告字段与排序。
- 测试 fixture 的最小合法产物内容。
- 薄封装是否保留命令行参数转发；建议保留。
- 同步命令是否需要封装成 `tools/sync_skills.sh`（当前无同步脚本，可作为后续项）。

实施中确定的边界：历史数据里存在 `## F-01` 这类两位数编号（151、47.243 两个案例共 19 行）。迁移规则已扩展为「纯数字编号一律补零到三位」，`## F-abc` 才跳过；校验器对任何不符合 `F-\d{3,}` 的 `## F` 标题都会报出。
