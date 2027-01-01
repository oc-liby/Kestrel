<div align="center">

# Kestrel

**AI 驱动的授权渗透测试工作流**

26 个技能模块 · 按需加载 · 产物自包含

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Skills](https://img.shields.io/badge/skills-26-brightgreen.svg)](skills)
[![Clients](https://img.shields.io/badge/clients-4-lightgrey.svg)](#支持的客户端)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](tools)

</div>

---

## 目录

[这是什么](#这是什么) · [核心特点](#核心特点) · [快速开始](#快速开始) · [支持的客户端](#支持的客户端) · [工作流程](#工作流程) · [技能模块](#技能模块) · [授权分级](#授权分级) · [生成的文件](#生成的文件) · [设计原则](#设计原则) · [安全声明](#安全声明) · [许可证](#许可证)

## 这是什么

AI 已经会扫描、会调用工具，但独立做一次渗透测试常常是：扫完就忘、结论没证据、打到一半丢上下文、换人只能重来。

Kestrel 补的不是工具，是**工作纪律**——先写清授权边界再动手，先摸清资产再攻击，每个结论都要有证据，每轮回头查遗漏，最后按清单收尾。26 个技能模块把这条线串成完整流程：按信号加载完整依赖闭包，不预加载，不占上下文。

它能覆盖一次完整授权测试的全流程：从授权规则、资产摸底，到 Web、内网、K8s、云、AI 与客户端 App 测试，再到后渗透、清理收尾和交付报告。所有过程记录落在 `Work/OC-<target>/`，中断能续，换人能接。

> **授权前提**：仅用于你拥有或已获得明确授权的目标。完整边界见[安全声明](#安全声明)。

## 核心特点

| 特点 | 说明 |
|:---|:---|
| **证据驱动** | 工具输出只算线索；标「已确认」必须附原始响应和第二种独立信号，每个结论都能追溯到证据 |
| **可交接** | 所有记录（资产清单、测试项、回顾、清理记录）都落在 `Work/OC-<target>/` 目录——换人接手不用重来，压缩或重启都能续；恢复时按账本/清单重算下一步，不沿用旧列表 |
| **授权可控** | 授权规则写进 `roe.yaml`（RoE，交战规则）文件，按风险分四级；高风险操作逐次授权——边界是文件，不是模型记忆 |
| **按需加载** | 启动只加载 26 个技能模块的名称与用途；需要时查依赖闭包（可选诊断 `skill_gap.py`），按信号加载完整加载包；用不到的模块不占上下文 |
| **离线/在线知识库** | AI 组件漏洞库、注入算子库、Agent 检测清单与攻击链全部内置，断网也能查；联网时接 NVD / OSV（漏洞数据库）补最新数据 |
| **账本可重放** | 账本行带技能、证据与时间；`kt` 统一焦点/待测/暂停；事件流可重放，`freeze` 后冻结受保护章节 |

## 快速开始

```bash
git clone https://github.com/oc-liby/Kestrel.git
cd Kestrel
make install      # 同步到 ~/.claude/skills 与 ~/.codex/skills，并写 install-manifest.json
make sync-check   # 校验仓库与两端一致；任何漂移非零退出
```

`make install` 还会生成 `~/.local/bin/kt`（指向已安装的 `pentest-flow/scripts/kt.py`）。若该目录不在 `PATH`：

```bash
export PATH="$HOME/.local/bin:$PATH"
```

不安装客户端、直接使用仓库脚本时，入口等价于 `python3 skills/pentest-flow/scripts/kt.py`。

技能在会话启动时注入；**运行中的会话需要新会话才能看到更新**。安装清单记录每个技能的版本与内容哈希，`make sync-check` 用它发现漏同步。默认只同步 Claude Code 与 Codex；其他客户端可用 `python3 tools/install_skills.py install --target <技能目录>` 指定。

在任意工作目录启动客户端，直接说目标：

```text
打 10.0.0.5，目标 RCE
```

AI 代理会建立 `Work/OC-10.0.0.5/` 目录，写授权规则，摸清资产，然后按清单推进逐步完成任务目标。

## 支持的客户端

理论上，任何能从技能目录读取 markdown 的 AI 客户端都能用；下面是已实际使用过的客户端：

| 客户端 | 技能目录 |
|:---|:---|
| Claude Code | `~/.claude/skills/` |
| Codex | `~/.codex/skills/` |
| OpenCode | `~/.config/opencode/skills/` |
| DSH | `~/.dsh/skills/` |

26 个技能模块必须整体安装——存在跨模块的 `references/` 引用。

**运行环境**：

| 平台 | 推荐方式 |
|:---|:---|
| **Linux** | Kali Linux（工具齐全、命令与路径一致） |
| **Windows** | WSL Kali 中安装 codeg，Windows 端只作为操作入口（Web 网页或 codeg 客户端） |

## 工作流程

```text
┌──────────────────────────────────────────────────────┐
│ ① 启动                                               │
│    目标 → 授权规则 → 加载技能模块 → 摸清资产         │
│    ⛔ 检查点：全端口扫描完成，每端口一行             │
└──────────────────────────────────────────────────────┘
                           │
                           ▼
┌──────────────────────────────────────────────────────┐
│ ② 测试循环                                           │
│    按资产清单逐项测试 → 记录 → 回顾                  │
│    ⛔ 检查点：待办项全部完成，才算测完               │
└──────────────────────────────────────────────────────┘
                           │
                 5 轮无新发现且全部测完
                           ▼
┌──────────────────────────────────────────────────────┐
│ ③ 结束检查 14 项 → 用户确认 → 交付发现报告           │
└──────────────────────────────────────────────────────┘
```

**阶段是纪律视图，不是调度依据**：技能是否适用由可观察信号决定；需要核对依赖闭包与数据前置时，可运行可选诊断 `skill_gap.py`（不阻塞加载）。利用投递、横移、清理三个高风险节点前，或不确定前置时，可运行可选诊断 `ready_frontier.py`；不需要每次账本更新都跑。并行按 RoE 的 `max_rate` / `scan_rate` 自行分配，不各自跑满。下面的检查点与授权流程不变。

**四个强制检查点，缺一不得进入下一阶段**：

| 检查点 | 位置 | 判断标准 |
|:---|:---|:---|
| **技能加载** | 进入任何阶段前 | 工作记录里必须有「技能加载」表，缺行不得进入 |
| **摸清资产** | 发送任何攻击载荷前 | 全端口扫描完成、每端口一行、资产清单覆盖全部端口 |
| **测试项完整** | 标「已排除」前 | 该方向适用项全部「已完成」或「不适用」，受阻项写明已尝试 |
| **结束检查** | 宣布结束前 | 14 项全过 + 用户确认 |

**关键节点**：

- **账本工作台**：每轮开始先 `kt next` 取前 3 项；测试前 `kt focus` 看焦点与 WIP，写结果用 `kt test`（一步完成开始/结果；多行用 `kt test --from-json <文件|->`，任一项失败整批不写）。离开 `testing` 用 `kt pause`（写恢复点）或标 `blocked`。审计/交付是交付模式：需要时 `kt audit`，交付时 `kt end --deliver`（可选 `--freeze`）一次完成。

- **打进目标后，强制重新画一张环境地图**（`env-map.md`）——从「从外面打进去」切换成「从里面打出去」的视角。地图记下你当前在哪台机器、有什么权限、哪条路已经走通、哪条路还没试过；不重画就等于拿着旧地图打新战场，会漏掉内网和宿主机。接着上次继续打时也一样：记录里已经打进过目标、但没有这张地图或地图过期了，第一件事就是补画，不沿用旧图，也不拿旧的拓扑图顶替。
- **每轮回顾必须带具体对象**（资产清单行号 / 测试项 / 证据路径），空泛的「无新发现」不计入轮次。
- **结束前资产清单里「未测试」必须全部完成**，测试项清单无「待办」/「进行中」。

## 技能模块

| 类别 | 技能模块 | 作用 |
|:---|:---|:---|
| 主流程 | `pentest-flow` | 任何交战先加载：授权、检查点、账本、收尾 |
| 侦察 | `recon` | 端口、子域、目录、技术栈，摸清资产 |
| | `osint-recon` | 公开情报：子域、证书、人员、组织 |
| Web | `web-pentest` | Web 应用测试：认证、上传、注入、业务逻辑 |
| | `web-security-advanced` | Web 进阶方法：协议、逻辑、注入族 |
| | `waf-bypass` | 被 WAF 拦截后的编码变形与绕过 |
| | `tls-attacks` | TLS/SSL：协议、证书、降级、中间人 |
| 漏洞与利用 | `vuln-discovery` | 接口面发现与漏洞类选择 |
| | `cve-triage` | 组件版本匹配 CVE，判断是否适用 |
| | `exploitation` | 漏洞利用：gadget、payload、回连验证 |
| 后渗透 | `post-exploitation` | 拿到 shell 后：通道判定、提权/持久化/横移/清理 |
| | `intranet-pentest-advanced` | 内网、AD/ADCS、Exchange/SharePoint |
| | `redteam-playbooks` | 实战 playbook：K8s、CI-CD、云、竞态等 |
| AI / Agent 安全 | `ai-mcp-security` | Prompt 注入、MCP 投毒、Agent 权限 |
| K8s / 容器 | `k8s-container` | K8s/容器枚举、逃逸、Node/云 |
| CTF | `ctf-web` | CTF Web 题：PHP 绕过、注入链 |
| | `ctf-crypto` | CTF 密码题：RSA、AES、PRNG |
| | `ctf-misc` | CTF 杂项：沙箱逃逸、隐写、编码链 |
| 客户端 | `android-pentest` | 安卓 App 渗透：APK、Hook、抓包 |
| | `client-reverse` | 客户端逆向：签名、加密体还原 |
| | `crypto-toolkit` | 编解码、哈希、加解密、JWT |
| 支撑 | `pentest-tools` | 工具参数与替代方案速查 |
| | `rapid-checklist` | 按场景的 payload 速查卡 |
| | `secknowledge-skill` | 方法论与案例库（WooYun/GAARM） |
| | `hackerone` | HackerOne 众测范围与流程 |
| | `reporting` | 整理 findings.md 交付 |

## 授权分级

按风险从低到高分四级，高风险操作需要逐次授权：

| 等级 | 范围 | 默认 |
|:---|:---|:---|
| **L0–L2** | 被动收集、端口 / 子域扫描、只读验证、默认口令、弱口令 ≤top100 | ✅ 直接做 |
| **L3** | 只新增自己的对象或可回滚的改动 | ✅ 直接做 |
| **L3-⚠️** | 会明显影响他人或留下外部痕迹：数据外带、网络投毒、TLS 降级、账户锁定、改密码 | ⚠️ 逐次授权 |
| **L4** | 改变目标原有状态或不可逆 | 🔴 明确授权后执行 |

**L3-⚠️ 覆盖**：外带到授权环境外的数据（云存储 / 邮件 / VPS / DNS / ICMP 隧道）；ARP / LLMNR / NBT-NS / mDNS 投毒；TLS 降级 / 剥离（中间人）；账户锁定测试；修改账号密码。大字典爆破与密码喷洒不主动提出。

**L3 覆盖**：目录爆破、WAF 绕过、可清理写入、测试上传、网页后门（WebShell）、用户级/系统级持久化驻留、内存后门、systemd（Linux 服务管理器）、修改配置与回滚（有备份）、启停自己创建的服务、固定路径新建、同目标横向移动、数据导出（本地 / 客户环境内）、用户态权限提升、域控制器只读、自建 Pod/Job（K8s 工作负载）、只读 K8s 枚举。

**L4 覆盖**：无法回滚的修改、停止/重启目标原有服务、为生效而重载其配置、重启主机、清防火墙、拒绝服务（DoS）、删除数据、覆盖文件/证书/密钥、同名覆盖、格式化、勒索软件、清日志、内核权限提升、域控制器写入、横向移动到授权范围外、逃逸到 Node（K8s 节点）/宿主机、修改目标/集群级 RBAC（基于角色的访问控制）、etcd（K8s 数据库）、云控制面。

**判断标准**：动自己新增的对象 → L3；动目标原有对象看能否回滚——配置类可回滚 → L3，业务文件 / 证书 / 密钥 → L4；让改动生效所需的重载 / 重启目标服务 → L4；容器 / K8s / 云按同一套判断标准。

完整分级见 `skills/pentest-flow/references/constitution.md`（主宪法）与 `skills/pentest-flow/references/constitution-appendix.md`（§10 通道资源、§14 容器/K8s/云）——它们是授权规则的唯一来源（技能里不再重复这些规则）。

## 生成的文件

```text
Work/OC-<target>/
  roe.yaml          # 授权规则
  plan.md           # 工作记录：资产清单、测试项、覆盖清单、假设、权限记录、回顾、结束检查
  attack-path.md    # 攻击路径：入口 → 最高控制权
  env-map.md        # 环境地图（在哪台机器、有什么权限、哪条路走通、哪条没试；打进目标后重画）
  topology.md       # 可选：资产关联图（给人看，不替代 env-map）
  findings.md       # 发现报告（交付物）
  approvals.md      # ⚠️ 高风险操作授权记录
  cleanup.md        # 清理记录
  notes.md
  challenges.md     # 目标提供挑战列表时
  workbench.md      # 工作台（焦点/待测/服务完成度，由 kt focus --write 生成）
  evidence/
    ledger.jsonl    # 账本事件流（真相源，只追加）
    ledger-report.md# 审计报告（report 生成）
    scripts/        # AI 代理写的脚本
    src/            # 原始输出、源码、攻击载荷
    tokens/         # 凭据
```

不生成 `report.md`——`findings.md` 就是交付。

`kt new` 只创建 `roe.yaml`、`plan.md`、`findings.md` 与 `evidence/{scripts,src,tokens}/`；`evidence/ledger.jsonl` 在首次记账时创建，`evidence/ledger-report.md` 在交付（`kt end --deliver` / report）时生成。

## 设计原则

**一条主线：把纪律写进文件，把判断留给 AI 代理。** 强制检查点只管「不能跳过什么」，不管「下一步做什么」——发现什么、先打哪、何时换路，由 AI 代理在就绪集内根据现场判断。

| 原则 | 一句话 | 实际体现 |
|:---|:---|:---|
| **技能是参考** | 不预加载，按信号与依赖闭包加载 | 启动只读名称与用途；加载前查闭包与数据前置，缺数据先补数据 |
| **依赖驱动** | 硬依赖不抢跑，就绪前沿为可选诊断 | `ready_frontier.py` 在高风险节点或不确定前置时重算；硬依赖（基线→利用、假设→验证、凭据→横移、回连→OOB、通道→清理）不变 |
| **先摸清资产再攻击** | 先画完地图，再决定打哪 | 摸清资产检查点：全端口扫描 + 每端口一行 + 清单覆盖 |
| **线索不是结论** | 单一工具最多算「疑似」 | 「已确认」需原始响应 + 第二种独立信号或可复现回显 |
| **授权写进文件** | 不靠记忆，靠 `roe.yaml` | 四级分级 + 禁止边界，高风险逐次授权 |
| **产物自包含** | 不依赖服务 / 状态机 | `Work/OC-<target>/` 全量落盘，压缩或换人接手都能续 |
| **账本可重放** | 表是工作台，事件流是真相 | 动作后写事件；`render` 生成表；`freeze` 冻结受保护章节 |
| **如实交付** | 打不下来不硬撑 | 卡住时如实交付：不索要凭证、不把「需要爆破」当下一步 |

> **原则靠强制检查点落地，不靠模型记忆**：四道强制检查点写在 `skills/pentest-flow/SKILL.md` 与 `references/` 里——技能加载、摸清资产、测试项完整、结束检查。授权边界由 `roe.yaml` + `constitution.md`（及 `constitution-appendix.md`）强制执行，产物完整性由结束检查逐项核对。

## 安全声明

Kestrel 仅用于**你拥有或已获得明确授权**的目标。未授权扫描、入侵、数据获取或破坏均可能违法，本项目不为此提供任何支持。

使用前必须：

- 确认授权范围、时间窗和排除资产，并写入 `roe.yaml`；
- 遵守授权分级表：L0–L3 直接做（其中 ⚠️ 项逐次授权），L4 经明确授权后执行（授权即执行，无二次确认）；
- 不把工具输出当作授权依据，不越过 `scope`、`exclude_assets`、`time_window`、`max_rate`。

测试产物可能包含凭据、token、业务数据和个人信息。`evidence/tokens/` 与 `findings.md` 应按敏感数据处理，仅保存在授权环境，结束后按约定清理或移交。

## 许可证

本项目采用 Apache License 2.0，全文见 [LICENSE](LICENSE)。

基于 [Tencent AI-Infra-Guard](https://github.com/Tencent/AI-Infra-Guard)（Apache-2.0）；部分红队方法论参考 [Claude-Red](https://github.com/SnailSploit/claude-red)（MIT，Copyright (c) 2024-2025 SnailSploit / Kai Aizen）；内置第三方内容与数据集的来源和许可见 [NOTICE](NOTICE) 与 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

> 注意：内置数据集不全部适用 Apache-2.0。`skills/ai-mcp-security/data/eval-datasets/` 中 2 个数据集未声明许可证、3 个含 CC-BY-NC-4.0 非商业限制；商业分发前请按 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) 处理。

许可证不构成对任何未授权测试的授权。
