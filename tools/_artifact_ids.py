# -*- coding: utf-8 -*-
"""consumes/produces 词表（与 meta/artifact-contract.yaml 的表/产物对齐）。

gen_router.py 与 check_contracts.py 共用这一份定义，避免两处硬编码漂移。
新增 artifact id 时先改这里，再同步 artifact-contract.yaml 与技能标注。
"""

ARTIFACT_IDS = {
    "asset_baseline",
    "deep_checklist",
    "hypothesis",
    "permission_ledger",
    "channel",
    "env_map",
    "attack_path",
    "web_coverage",
    "findings",
}
