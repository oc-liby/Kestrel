# 产物格式统一实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让 Kestrel 交战产物格式可生成、可校验、可迁移，消除 `## F1` / 12 项结束检查等格式漂移。

**Architecture:** 新增 `artifact-schema.md` 作为格式唯一权威；`new_engagement.py` 按模板生成骨架；`check_artifacts.py` 移入技能目录并增加严格/骨架/历史三种模式；`normalize_work.py` 对历史 findings 做编号归一化；CI 用三方一致性测试防漂移。

**Tech Stack:** Python 3.11+ 标准库、`unittest`、markdown 技能库、GitHub Actions。

**Spec:** `docs/superpowers/specs/2026-12-02-artifact-format-unification-design.md`

## Global Constraints

- 运行时脚本（`skills/**/scripts/*.py`）只使用 Python 标准库；测试使用 `unittest`。
- 技能安装方式为 `cp -a skills/. <客户端技能目录>`；`tools/` 不随技能安装。
- 运行时脚本按 `Path(__file__).resolve()` 定位技能内资源，不依赖 cwd。
- CI 命令：`python -m unittest discover -s tools -p "test_*.py" -v`。
- 文档与规则使用中文；代码、路径、命令保持原样。
- 结束检查保持 14 项；工具验证写在 `### 验证工具` 子节，不新增编号项。
- 历史产物（`/root/DSH/Work`）在用户确认 `--apply` 前只做 dry-run。
- 提交步骤仅在用户明确授权提交时执行；否则完成到「工作区已修改、测试通过」并在任务结束时报告。

## Review Focus

1. **裸 `## F1`（行尾无字符）**：`normalize_work.py` 必须能转换，`check_artifacts.py` 严格模式必须报 FAIL、`--allow-legacy` 下 WARN。测试归属：Task 1、Task 4。
2. **`### 验证工具` 子节里出现 `FAIL:` 文本**：不得被计入 14 项结束检查，也不得触发「结束检查存在 FAIL 项」。测试归属：Task 1。
3. **已存在 `Work/OC-<target>/` 重跑生成器**：默认拒绝，`--force` 必须备份；不得静默覆盖。测试归属：Task 3。
4. **历史标题变体 `## F1.`、`## F-abc`、`## F-1`**：迁移只转换纯数字编号，其余 WARN 跳过，正文与证据不变。测试归属：Task 4。
5. **任意 cwd 调用脚本**：`new_engagement.py` 必须从 `__file__` 找到模板，在 `/root/DSH/Work` 之类目录运行不报路径错误。测试归属：Task 3、Task 6。

---

## Task 1: 移动并增强 `check_artifacts.py`

**Files:**
- Move: `tools/check_artifacts.py` → `skills/pentest-flow/scripts/check_artifacts.py`
- Create: `tools/check_artifacts.py`（薄封装）
- Modify: `tools/test_check_artifacts.py`

**Interfaces:**
- Produces（模块级常量，供 Task 2 一致性测试）：
  - `REQUIRED_SECTIONS: list[str]`（保持现有 6 项）
  - `END_CHECK_ITEMS: int = 14`
  - `FINDINGS_ID_PATTERN = re.compile(r"^##\s+F-\d{3,}\b")`
  - `LEGACY_FINDINGS_ID_PATTERN = re.compile(r"^##\s+F\d")`
  - `LEDGER_STATUSES`、`CHECK_STATUSES`、`WEB_STATUSES`、`WEB_CATEGORIES`（保持现有值）
- Produces（CLI）：`check_artifacts.py [--skeleton|--allow-legacy] [--check-tmp] <Work/OC-target>`，退出码 0/1/2。

- [ ] **Step 1: 写失败测试**

在 `tools/test_check_artifacts.py` 增加：

```python
def test_findings_requires_f_dash_format(self):
    # 构造含 "## F1 标题" 的 findings.md + 最小 plan.md
    # 严格模式 lint 结果必须包含 "findings 标题格式应为 ## F-001"

def test_allow_legacy_downgrades_findings_format(self):
    # 同一产物在 allow_legacy=True 下 issues 不含标题格式，warnings 含提示

def test_end_check_requires_14_items(self):
    # 13 项编号行 → issues 含 "结束检查必须为 14 项"

def test_end_check_ignores_verification_subsection(self):
    # 14 项全 PASS，另加 "### 验证工具" 子节含 "FAIL: 示例"
    # issues 不得含 "结束检查存在 FAIL 项"

def test_skeleton_accepts_empty_template(self):
    # 骨架 plan（空技能加载、0 条复盘、14 项空状态）在 skeleton=True 下 issues 为空

def test_wrapper_forwards_arguments(self):
    # subprocess 调用 tools/check_artifacts.py --skeleton <骨架>
    # 退出码 0，stdout 含 "SKELETON PASS"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python tools/test_check_artifacts.py -v`
Expected: 上述新测试 FAIL（函数/参数不存在）。

- [ ] **Step 3: 移动实现并实现薄封装**

```bash
git mv tools/check_artifacts.py skills/pentest-flow/scripts/check_artifacts.py
```

`tools/check_artifacts.py` 新内容：用 `runpy.run_path()` 转发到 `skills/pentest-flow/scripts/check_artifacts.py`，保留 `sys.argv`。

- [ ] **Step 4: 实现增强**

在 `skills/pentest-flow/scripts/check_artifacts.py`：

1. 增加上述模块常量；把 findings 标题正则替换为 `FINDINGS_ID_PATTERN`。
2. `lint(work, check_tmp=False, skeleton=False, allow_legacy=False)`。
3. findings 标题检查：严格模式对 `LEGACY_FINDINGS_ID_PATTERN` 命中行报 FAIL；`allow_legacy` 时报 WARN。
4. 结束检查：只解析 `## 结束检查` 下的表格行；要求 14 个编号项且编号连续；每项状态列非空；「不得有 FAIL」只检查表内状态列。
5. `skeleton=True` 时跳过：技能加载非空、复盘 ≥5 条、结束检查 14 项状态、结束检查 FAIL。
6. `allow_legacy=True` 时把 findings 编号格式、结束检查项数降为 WARN。
7. `main()` 解析 `--skeleton`、`--allow-legacy`，分别输出 `SKELETON PASS` / `STRUCTURE PASS`。

- [ ] **Step 5: 运行测试确认通过**

Run: `python tools/test_check_artifacts.py -v`
Expected: 全部 PASS（含原有通道判定测试）。

- [ ] **Step 6: 提交（仅用户授权时）**

```bash
git add skills/pentest-flow/scripts/check_artifacts.py tools/check_artifacts.py tools/test_check_artifacts.py
git commit -m "refactor: move check_artifacts into skill and add skeleton/legacy modes"
```

---

## Task 2: `artifact-schema.md` 与三方一致性测试

**Files:**
- Create: `skills/pentest-flow/references/artifact-schema.md`
- Create: `tools/test_schema_consistency.py`

**Interfaces:**
- Consumes: Task 1 的模块常量。
- Produces: schema JSON 块，字段：
  - `plan_required_sections: list[str]`（与 `REQUIRED_SECTIONS` 相等）
  - `plan_all_sections: list[str]`（含资产基线、假设、权限账本、通道判定等）
  - `status_enums: dict[str, list[str]]`，键：`attack_ledger`、`deep_checklist`、`web_coverage`、`hypothesis`、`env_map`、`attack_path`
  - `end_check_items: int`
  - `findings_id_pattern: str`

- [ ] **Step 1: 写失败测试**

`tools/test_schema_consistency.py`：

```python
SCHEMA = Path(__file__).resolve().parent.parent / "skills/pentest-flow/references/artifact-schema.md"
IMPL = Path(__file__).resolve().parent.parent / "skills/pentest-flow/scripts/check_artifacts.py"

def load_schema_json():  # 用正则提取 ```json 块，json.loads
def test_required_sections_match():  # set(schema[...]) == set(check_artifacts.REQUIRED_SECTIONS)
def test_status_enums_match():  # 每个键与对应常量集合相等
def test_end_check_items_match():  # == check_artifacts.END_CHECK_ITEMS == 14
def test_findings_pattern_match():  # == check_artifacts.FINDINGS_ID_PATTERN.pattern
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python tools/test_schema_consistency.py -v`
Expected: FAIL（schema 文件不存在）。

- [ ] **Step 3: 写 `artifact-schema.md`**

按设计 §9.2 写六部分：产物清单、plan 章节、表头与状态枚举、findings 格式、结束检查格式、历史兼容。末尾附 JSON 块，值与 Task 1 常量一致。状态枚举：

```json
{
  "plan_required_sections": ["## 攻击面账本", "## 技能加载", "## 深度清单", "## 覆盖清单", "## 复盘", "## 结束检查"],
  "status_enums": {
    "attack_ledger": ["untested", "testing", "confirmed", "candidate", "negative", "blocked", "n/a"],
    "deep_checklist": ["todo", "doing", "done", "n/a", "blocked"],
    "web_coverage": ["confirmed", "candidate", "negative", "blocked", "not_applicable"],
    "hypothesis": ["untested", "testing", "confirmed", "negative", "blocked"],
    "env_map": ["untested", "testing", "confirmed", "candidate", "negative", "blocked", "n/a"],
    "attack_path": ["confirmed", "candidate", "blocked", "n/a"]
  },
  "end_check_items": 14,
  "findings_id_pattern": "^##\\s+F-\\d{3,}\\b"
}
```

（`plan_all_sections` 另列全量章节。若与校验器常量不一致，改 schema 或改常量，以设计文档为准。）

- [ ] **Step 4: 运行测试确认通过**

Run: `python tools/test_schema_consistency.py -v`
Expected: PASS。

- [ ] **Step 5: 运行链接检查**

Run: `python tools/check_links.py`
Expected: `PASS: 0 broken link`。

- [ ] **Step 6: 提交（仅用户授权时）**

```bash
git add skills/pentest-flow/references/artifact-schema.md tools/test_schema_consistency.py
git commit -m "docs: add artifact schema with machine-readable consistency block"
```

---

## Task 3: 模板与 `new_engagement.py`

**Files:**
- Create: `skills/pentest-flow/references/templates/plan.md`
- Create: `skills/pentest-flow/references/templates/findings.md`
- Create: `skills/pentest-flow/references/templates/roe.yaml`
- Create: `skills/pentest-flow/scripts/new_engagement.py`
- Create: `tools/test_new_engagement.py`

**Interfaces:**
- Consumes: Task 1 的 `check_artifacts.py`（测试中用 `--skeleton` 验证生成物）。
- Produces:
  - `normalize_target(target: str) -> str`
  - `class EngagementExistsError(Exception)`（目标目录已存在且未给 `--force`）
  - `create_engagement(target: str, cwd: Path, force: bool = False) -> Path`（目录已存在时抛 `EngagementExistsError`）
  - `TEMPLATES_DIR: Path`（`Path(__file__).resolve().parent.parent / "references" / "templates"`）
  - CLI：`new_engagement.py <target> [--cwd <dir>] [--force]`，退出码 0/1/2；捕获 `EngagementExistsError` 后打印错误并返回 1。

- [ ] **Step 1: 写失败测试**

`tools/test_new_engagement.py`：

```python
def test_normalize_target_strips_scheme_port_path():
    assert normalize_target("https://example.com:8443/a/b") == "example.com"
    assert normalize_target("10.0.0.5") == "10.0.0.5"

def test_create_engagement_files():
    # 临时目录生成 → roe.yaml/plan.md/findings.md/evidence/{scripts,src,tokens} 存在
    # 文本中不含 "{{TARGET}}" "{{DATE}}" "{{TIME}}"

def test_existing_directory_rejected():
    # 第二次调用 create_engagement 抛 EngagementExistsError；CLI 返回 1

def test_force_creates_backup():
    # --force 后存在 .new-engagement-backup-* 且含旧 plan.md

def test_generated_plan_passes_skeleton():
    # 子进程运行 check_artifacts.py --skeleton <生成目录>，退出码 0
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python tools/test_new_engagement.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 写三个模板**

`plan.md`：全量章节空表 + 14 项结束检查编号空表 + `{{TARGET}}`/`{{DATE}}`/`{{TIME}}`；不预置技能加载行、不预置复盘。`findings.md`：注释形式的 `## F-001 <标题> — <状态>` 示例。`roe.yaml`：与 SKILL.md 的 RoE 模板一致，target 用占位符。模板中不写相对 `.md` 链接。

- [ ] **Step 4: 实现 `new_engagement.py`**

按设计 §9.4。`force` 备份目录名为 `.new-engagement-backup-<YYYYmmdd-HHMMSS>`；已存在且无 force 时打印错误并 `return 1`。

- [ ] **Step 5: 运行测试确认通过**

Run: `python tools/test_new_engagement.py -v`
Expected: 全部 PASS。

- [ ] **Step 6: 提交（仅用户授权时）**

```bash
git add skills/pentest-flow/references/templates skills/pentest-flow/scripts/new_engagement.py tools/test_new_engagement.py
git commit -m "feat: add engagement scaffold generator and templates"
```

---

## Task 4: `normalize_work.py`

**Files:**
- Create: `tools/normalize_work.py`
- Create: `tools/test_normalize_work.py`

**Interfaces:**
- Produces:
  - `normalize_findings(text: str) -> tuple[str, list[tuple[int, str, str]]]`（行号、旧行、新行）
  - CLI：`normalize_work.py <work_root> [--dry-run|--apply] [--backup-dir <dir>]`，默认 dry-run，退出码 0/1/2。

- [ ] **Step 1: 写失败测试**

`tools/test_normalize_work.py`：

```python
def test_bare_f1_converted():
    # "## F1\n" → "## F-001\n"

def test_f12_and_suffix_preserved():
    # "## F12 标题" → "## F-012 标题"；"## F1. 标题" → "## F-001. 标题"

def test_already_normalized_unchanged():
    # "## F-001 标题"、"## F-abc"、"## F-1" 不变；后两者产生 WARN/跳过记录

def test_idempotent():
    # 二次 normalize 无变更

def test_dry_run_does_not_write(tmp_path):
    # 文件内容不变

def test_apply_creates_backup(tmp_path):
    # .normalize-backup-*/findings.md 存在，内容为原始文本

def test_body_and_evidence_unchanged():
    # 证据路径、状态行、正文逐字不变
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python tools/test_normalize_work.py -v`
Expected: FAIL（模块不存在）。

- [ ] **Step 3: 实现 `normalize_work.py`**

正则 `^##\s+F(\d+)(.*)$`；替换为 `## F-{int(n):03d}{rest}`。只处理 `findings.md`；`--apply` 前逐文件备份；输出统计；`## F-abc` 与 `## F-1` 输出 WARN 跳过。

- [ ] **Step 4: 运行测试确认通过**

Run: `python tools/test_normalize_work.py -v`
Expected: 全部 PASS。

- [ ] **Step 5: 提交（仅用户授权时）**

```bash
git add tools/normalize_work.py tools/test_normalize_work.py
git commit -m "feat: add findings id normalizer for historical work dirs"
```

---

## Task 5: 文档同步

**Files:**
- Modify: `skills/pentest-flow/SKILL.md`
- Modify: `skills/pentest-flow/references/flow.md`
- Modify: `skills/pentest-flow/references/end-checklist.md`
- Modify: `skills/pentest-flow/references/tooling.md`
- Modify: `tools/README.md`
- Modify: `README.md`
- Create: `tools/test_docs_consistency.py`

**Interfaces:**
- Consumes: Task 1–4 的路径与行为。

- [ ] **Step 1: 写失败测试**

`tools/test_docs_consistency.py`：

```python
def test_no_legacy_12_item_wording():
    # 扫描 README.md、tools/README.md、skills/pentest-flow/**/*.md
    # 不得出现 "结束检查 12 条" / "结束检查记录不足 12"

def test_skill_points_to_installed_checker():
    # SKILL.md 含 "scripts/check_artifacts.py" 且不含 "仓库工具，不随技能安装"

def test_end_checklist_has_verification_subsection():
    # end-checklist.md 含 "### 验证工具"

def test_schema_is_referenced():
    # SKILL.md 与 flow.md 含 "artifact-schema.md"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python tools/test_docs_consistency.py -v`
Expected: FAIL（旧措辞仍在）。

- [ ] **Step 3: 修改文档**

按设计 §9.7。重点：

- `SKILL.md`：产物节指向 schema；「定位技能脚本」改为随技能安装；新目标第一步改为 `new_engagement.py`；结束检查增加 `### 验证工具`。
- `flow.md`：状态枚举改为「见 artifact-schema.md」；findings 模板改 `## F-001`。
- `end-checklist.md`：14 项不变；表后加 `### 验证工具`；第 8 项引用 schema。
- `tooling.md`：加两个脚本的定位与调用示例。
- `tools/README.md`：删除 12 条旧说法；说明运行时实现与薄封装。
- `README.md`：核对 14 项提法与工具说明。

- [ ] **Step 4: 运行文档测试与链接检查**

Run: `python tools/test_docs_consistency.py -v && python tools/check_links.py && python tools/check_contracts.py --strict-refs`
Expected: 全部 PASS。

- [ ] **Step 5: 运行路由生成检查**

Run: `python tools/gen_router.py --check`
Expected: PASS（frontmatter 未变）。

- [ ] **Step 6: 提交（仅用户授权时）**

```bash
git add skills/pentest-flow/SKILL.md skills/pentest-flow/references README.md tools/README.md tools/test_docs_consistency.py
git commit -m "docs: align artifact format docs with schema and installed tools"
```

---

## Task 6: 端到端验收与安装同步

**Files:**
- 不新增代码；执行验收命令。

- [ ] **Step 1: 运行完整 CI**

Run:

```bash
python tools/gen_router.py --check
python tools/check_contracts.py --strict-refs
python tools/check_links.py
python tools/build_index.py --check
python tools/check_data.py --check
python tools/check_skill_budget.py
python -m unittest discover -s tools -p "test_*.py" -v
```

Expected: 全部 PASS。

- [ ] **Step 2: 任意 cwd 生成骨架并校验**

```bash
cd /root/OC
python3 /root/OC/Kestrel/skills/pentest-flow/scripts/new_engagement.py 10.0.0.5 --cwd /root/OC/e2e-artifacts
python3 /root/OC/Kestrel/skills/pentest-flow/scripts/check_artifacts.py --skeleton /root/OC/e2e-artifacts/Work/OC-10.0.0.5
```

Expected: `SKELETON PASS`；`Work/OC-10.0.0.5/` 含 `roe.yaml`、`plan.md`、`findings.md`、`evidence/`。

- [ ] **Step 3: 历史产物 dry-run**

```bash
python3 /root/OC/Kestrel/tools/normalize_work.py /root/DSH/Work --dry-run
```

Expected: 报告列出 3 个待变更 findings（camel、lab、xinference），不写文件；再跑一次结果相同（幂等）。

- [ ] **Step 4: 确认历史未变**

```bash
find /root/DSH/Work -name findings.md -newermt "10 minutes ago" -print
```

Expected: 无输出（dry-run 未修改）。

- [ ] **Step 5: 同步安装副本**

```bash
cp -a /root/OC/Kestrel/skills/. /root/.dsh/skills/
ls /root/.dsh/skills/pentest-flow/scripts/{new_engagement.py,check_artifacts.py}
```

Expected: 两个脚本存在；`references/templates/` 存在。

- [ ] **Step 6: 清理端到端临时目录**

```bash
rm -rf /root/OC/e2e-artifacts
```

- [ ] **Step 7: 提交（仅用户授权时）**

```bash
git status --short
# 若前序任务已分别提交，本任务通常无新增改动
```

---

## 自审记录

- **Spec 覆盖**：设计 §9.1 布局 → Task 1/3/4；§9.2 schema → Task 2；§9.3 模板 → Task 3；§9.4 生成器 → Task 3；§9.5 校验增强 → Task 1；§9.6 迁移 → Task 4；§9.7 文档 → Task 5；§9.8 测试 → Task 1–5；§10 验收 → Task 6。
- **Review Focus 落点**：裸 F1 → Task 1/4；验证工具 FAIL 文本 → Task 1；重跑生成器 → Task 3；标题变体 → Task 4；任意 cwd → Task 3/6。
- **类型一致性**：`check_artifacts.py` 常量名在 Task 1 定义、Task 2 消费；`normalize_target`/`create_engagement` 在 Task 3 定义、Task 6 调用；`normalize_findings` 在 Task 4 定义与测试。
- **未决项**：历史迁移 `--apply` 需用户在 Task 6 Step 3 的 dry-run 报告后单独确认，计划不自动执行。
