# 贡献指南

本仓库的主流程文档由单一命令源驱动。任何「新增/替换入口」的提交都必须走完下面的清单，否则 CI 会失败或下一次会话仍会走旧路径。

## 入口变更提交清单

1. **改单一命令源**：编辑 `meta/commands.yaml`，给动作添加/更新条目（`id`、`action`、`verb`、`command`、`summary`、`replaces`）。
2. **重新生成**：运行 `python3 tools/gen_router.py`，更新 `skills/pentest-flow/SKILL.md` 的命令块。
3. **旧命令降级**：把旧命令写入 `meta/commands.yaml` 的 `legacy` 段，或直接删除；流程正文的默认动作不再出现底层脚本命令。需要保留的用法只写进「高级/排查入口」小节。
4. **提交信息写映射**：在提交信息里给出「旧命令 → 新命令」，例如 `ledger.py add/start/result → kt test`。
5. **安装更新**：运行 `make install`，提交更新后的 `install-manifest.json`。
6. **验收**：`make check`、`make test`、`make sync-check` 全绿；入口采纳用 `kt audit` 的「入口使用（via）」表确认。

## 判据与边界

- `tools/check_entry_consistency.py` 扫描 `SKILL.md`、`references/`、`README.md`、`tools/README.md`：默认语境出现 legacy 脚本命令或未注册的 `kt` 动词即 FAIL。
- 标题（任一级）含「高级」「排查」「实现层」「底层」「legacy」「诊断」的小节视为排查语境，允许实现层命令。
- `meta/commands.yaml` 的 `command` 必须以 `kt ` 开头；`verb` 必须是 `kt.py` 已注册动词。
- 事件流的 `via` 字段用于度量入口采纳（`kt` / `ledger` / `import_scan` / `bootstrap`），不要手工改写历史事件。

## 本地开发

```bash
make check       # 生成物、契约、文档、索引、数据、入口一致性
make test        # 全量单元测试
make coverage    # 覆盖率（门槛 80）
make lint        # ruff
make install     # 同步到 ~/.claude/skills 与 ~/.codex/skills
make sync-check  # 校验仓库与两端一致
make budget      # 内容策展预算（夜间/手动）
```
