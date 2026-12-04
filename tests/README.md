# tests

仓库回归测试，使用标准库 unittest，不依赖 pytest。

```bash
# 全量
python3 -m unittest discover -s tests -p "test_*.py" -v

# 单文件
python3 tests/test_query_cve.py -v
```

约定：

- 文件名 `test_<被测模块>.py`，与被测模块一一对应。
- 测试数据优先用 `tempfile` 隔离；需要固定 fixture 时放本目录 `fixtures/`。
- 从 `tools/` 或 `skills/**/scripts/` 导入模块时，基于仓库根拼接绝对路径，不依赖当前工作目录。
- 每个测试文件必须能单独运行，不得依赖其他测试先执行（模块导入不要依赖 `sys.modules` 的残留状态）。
