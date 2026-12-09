---
name: tls-attacks
description: TLS/SSL 协议攻击 — 枚举扫描、协议降级、BEAST、CRIME/BREACH、Heartbleed、证书校验绕过、证书固定绕过、HSTS 剥离、TLS 1.3 0-RTT、mTLS
metadata:
  version: "0.1.0"
  entry: false
  requires: [pentest-flow]
  consumes: [asset_baseline]
  produces: [findings]
  triggers:
    - "发现 TLS/SSL 服务，需要测试协议实现/证书/降级"
    - "需要评估证书校验、固定、HSTS 或 mTLS"
  layer: "skill"
  risk: "medium"
  phase: "recon,vuln-discovery,exploitation"
  task_types: "pentest"
  vulnerability_classes: "tls_misconfig,cert_validation,crypto_weakness"
  protocols: "tls,ssl,https,ldaps,smtps,imaps"
  tooling: "testssl.sh,sslscan,tlsx,openssl"
---

# TLS/SSL 攻击

> 来源：Claude-Red（MIT，SnailSploit / Kai Aizen）；本技能为中文精简与授权适配。

<!-- BEGIN GENERATED PREAMBLE -->
> **前置**：本技能不构成授权依据。首次加载先读
> `../pentest-flow/references/constitution.md` §1–§8；产物写入 `Work/OC-<target>/`。
> 路由与门禁见 `../pentest-flow/SKILL.md`。
<!-- END GENERATED PREAMBLE -->

发现 TLS/SSL 服务后加载。覆盖协议层、实现层、证书层、部署层；具体命令与判据见 `references/tls-attacks.md`。

## 何时加载

- 目标有 HTTPS/LDAPS/SMTPS/IMAPS 等 TLS 服务；
- 需要评估协议版本、密码套件、证书链、固定策略、HSTS、mTLS；
- 只在当前 RoE `scope` 内扫描。

## 扫描

先用 `testssl.sh` 做全量枚举（协议/套件/漏洞/证书），再用 `sslscan` 快速复核；批量目标用 `tlsx`。原始输出落 `evidence/src/`。

## 协议降级

检查 SSLv2/SSLv3/TLS 1.0/1.1：POODLE（SSLv3 CBC）、DROWN（SSLv2 或共享 RSA 密钥）、FREAK（RSA_EXPORT）、BEAST（TLS 1.0 CBC）。判据：`testssl.sh --poodle --drown --freak --beast` 的具体输出，不靠工具名猜。

## 实现缺陷

- CRIME：TLS 层压缩；
- BREACH：HTTP 层 gzip/deflate + 反射输入 + 响应含秘密；
- Heartbleed：OpenSSL 1.0.1–1.0.1f 心跳扩展越界读。

## 证书

- 校验绕过：源码/配置里的 `verify=False`、`CERT_NONE`、`TrustAllCerts`、`InsecureSkipVerify`；
- 固定绕过：仅客户端侧，标注「客户端专用，详见 `android-pentest`/`client-reverse`」；
- 证书透明度：crt.sh / certstream 查子域与历史证书。

## 流量与 mTLS

- HSTS 绕过：首次访问、子域未覆盖、NTP 改时钟、隐私窗口；
- TLS 1.3 0-RTT：非幂等端点可重放；
- mTLS：客户端证书缺失 CA 校验、信任域过宽、证书窃取、证书中继。

## 证据与清理

- 每个结论附原始响应/扫描输出；`confirmed` 需第二种独立信号。
- 扫描限速，不中断服务；中间人/降级类动作按宪法 §2 判 L3-⚠️，记 `approvals.md` 与 `cleanup.md`。
- 证书固定绕过属于客户端测试，不改变目标状态。

## 参考

`references/tls-attacks.md` — 完整命令、判据、蓝队视角、交战速查表。
