#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""薄封装：转发到 skills/pentest-flow/scripts/check_artifacts.py。

运行时实现随技能安装；本文件只供仓库与 CI 使用。
回归测试：tests/test_check_artifacts.py、tests/test_hashes.py。
"""

import runpy
import sys
from pathlib import Path

IMPL = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "pentest-flow"
    / "scripts"
    / "check_artifacts.py"
)

if __name__ == "__main__":
    runpy.run_path(str(IMPL), run_name="__main__")
