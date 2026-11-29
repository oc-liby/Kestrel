# TLS/SSL 攻击 — 方法与判据

> 定位：TLS 协议层/实现层/证书层/部署层的测试方法；主流程见 `../SKILL.md`。
> 来源：Claude-Red（MIT，SnailSploit / Kai Aizen）；本文件为中文精简与授权适配。
> 授权：扫描/枚举 L1/L2；降级/剥离（中间人）L3-⚠️；改目标 TLS 配置 L4。按宪法 §2/§5 判定。

## 使用顺序

1. 枚举 TLS 配置：协议、套件、证书链、扩展。
2. 找废弃协议（SSLv2/SSLv3/TLS 1.0/1.1）和弱套件（export/NULL/RC4/DES/3DES）。
3. 查已知协议漏洞：POODLE、DROWN、FREAK、BEAST、Heartbleed。
4. 测压缩 oracle：CRIME（TLS 层）、BREACH（HTTP 层）。
5. 验证证书处理：链校验、主机名匹配、固定、吊销。
6. 评估 TLS 1.3：0-RTT 重放、降级哨兵、支持的组。
7. 移动端：绕过证书固定，抓包。
8. 记录证据与修复优先级。

## 1. 枚举扫描

`testssl.sh` 是主力：只依赖 bash + OpenSSL，输出协议/套件/漏洞/证书。

```bash
# 全量扫描，JSON + HTML
testssl.sh --jsonfile results.json --htmlfile results.html \
  --ip one --sneaky --warnings batch \
  target.com:443

# 只看协议和套件
testssl.sh --protocols --ciphers target.com:443

# 只查漏洞
testssl.sh --heartbleed --ccs-injection --ticketbleed \
  --robot --poodle --beast --crime --breach --drown --freak \
  --logjam --sweet32 target.com:443

# 批量
testssl.sh --file targets.txt --parallel 10 --jsonfile bulk_results.json
```

`sslyze` 用于 Python 集成/CI：

```bash
sslyze --regular target.com
sslyze --json_out results.json target.com
sslyze --heartbleed --openssl_ccs --robot target.com
```

`sslscan` 快速枚举；`tlsx` 批量高速探测：

```bash
sslscan --no-fallback target.com:443
cat hosts.txt | tlsx -p 443,8443,9443 -json -o tls_results.json
cat hosts.txt | tlsx -san -cn -so -json
cat hosts.txt | tlsx -tls-version tls10
cat hosts.txt | tlsx -expired -self-signed -mismatched
```

## 2. 协议降级

### POODLE（CVE-2014-3566）

SSLv3 CBC 填充不校验内容，只校验长度字节；主动攻击者平均每 256 次请求解一个明文字节。

```bash
testssl.sh --poodle target.com:443
openssl s_client -ssl3 -connect target.com:443
```

TLS POODLE 变体：看 `testssl.sh` 输出里是否有 `POODLE, TLS`——表示 TLS 实现仍有 CBC 填充 oracle。

### DROWN（CVE-2016-0800）

跨协议攻击：服务器（或共享同一 RSA 密钥的任一服务器）支持 SSLv2 时，可被动解密 TLS 会话。用 SSLv2 export 套件适配 Bleichenbacher RSA 填充 oracle。

```bash
testssl.sh --drown target.com:443
openssl s_client -ssl2 -connect target.com:443   # 需要启用 SSLv2 的 OpenSSL

# 检查 RSA 密钥复用：提取证书 modulus 哈希，与范围内所有服务器比对
openssl s_client -connect target.com:443 </dev/null 2>/dev/null | \
  openssl x509 -noout -modulus | md5sum
```

### FREAK（CVE-2015-0204）

强制降级到 RSA_EXPORT 套件（512 位 RSA），商品硬件数小时可分解。

```bash
testssl.sh --freak target.com:443
openssl s_client -cipher EXPORT -connect target.com:443
nmap --script ssl-enum-ciphers -p 443 target.com | grep -i export
```

## 3. BEAST（CVE-2011-3389）

TLS 1.0 CBC 的 IV 可预测：每条记录的 IV 是上一条密文的最后一块。攻击者有选择明文能力（浏览器 JS）时可逐块解密。

```bash
testssl.sh --beast target.com:443
openssl s_client -tls1 -cipher 'AES128-SHA' -connect target.com:443
```

判据：`openssl s_client -tls1 -cipher 'ALL:!eNULL'` 能协商出任何 CBC 套件，即具备 BEAST 条件。现代浏览器已用 1/n-1 记录分割缓解；升级 TLS 1.2+ 使用显式 IV。

## 4. CRIME 与 BREACH

### CRIME（CVE-2012-4929）

TLS 层压缩：攻击者注入选择明文并观察压缩后密文长度，逐字节恢复秘密（如会话 cookie）。

```bash
testssl.sh --crime target.com:443
openssl s_client -connect target.com:443 | grep -i compression
# "Compression: NONE" = 不受 CRIME 影响
```

### BREACH

HTTP 层压缩（gzip/deflate）：比 CRIME 常见得多，因为 HTTP 压缩几乎默认开启。响应体中同时含秘密和攻击者反射输入时可恢复秘密。

```bash
testssl.sh --breach target.com:443

# 手工确认：HTTP 压缩是否开启
curl -sI -H "Accept-Encoding: gzip, deflate" https://target.com/ | \
  grep -i content-encoding
# "Content-Encoding: gzip" + 反射输入 + 响应含秘密 = 可利用
```

BREACH 探测思路：对候选字符逐个注入，测量压缩后响应长度；正确字符压缩更好（响应更短）。真实攻击要用原始 socket 测线上字节数，不能用解压后的 `resp.content`。

## 5. Heartbleed（CVE-2014-0160）

OpenSSL 1.0.1–1.0.1f 心跳扩展缓冲区越界读：声明大长度、只发 1 字节，服务器返回最多 64KB 进程内存（私钥、会话、凭据）。

```bash
testssl.sh --heartbleed target.com:443
sslyze --heartbleed target.com
nmap -p 443 --script ssl-heartbleed target.com
openssl s_client -connect target.com:443 -tlsextdebug 2>&1 | grep -i heartbeat
```

重复请求可能从不同内存区域泄露私钥/令牌；手工利用用现成 PoC（heartbleed.py 变体）。

## 6. 证书校验绕过

应用未正确校验证书 → 可中间人。常见缺陷：关闭校验、缺主机名校验、接受自签、链校验不完整。

源码/配置搜索：

```bash
grep -rn "verify=False" --include="*.py" .
grep -rn "CERT_NONE" --include="*.py" .
grep -rn "NODE_TLS_REJECT_UNAUTHORIZED" --include="*.js" .
grep -rn "InsecureTrustManagerFactory" --include="*.java" .
grep -rn "TrustAllCerts\|trustAllCerts\|ALLOW_ALL" --include="*.java" .
grep -rn "AllowAllHostnameVerifier\|NoopHostnameVerifier" --include="*.java" .
grep -rn "ServerCertificateValidationCallback" --include="*.cs" .
grep -rn "InsecureSkipVerify.*true" --include="*.go" .
```

对应模式：

| 语言 | 危险写法 |
|---|---|
| Python requests | `verify=False` |
| Python urllib3 | `disable_warnings(InsecureRequestWarning)` |
| Node.js | `NODE_TLS_REJECT_UNAUTHORIZED=0` |
| Java | `TrustAllCerts` / 空 `checkServerTrusted` |
| cURL | `-k` / `--insecure` |
| Go | `InsecureSkipVerify: true` |
| .NET | `ServerCertificateValidationCallback` 恒返回 true |

## 7. 证书固定绕过（客户端专用）

> 仅用于客户端/移动端测试；服务端 TLS 测试不涉及。移动端细节见 `../../android-pentest/` 与 `../../client-reverse/`。

```bash
# Objection 自动化绕过
objection -g com.target.app explore
# REPL 内：
android sslpinning disable
ios sslpinning disable
```

```bash
# Frida 自定义脚本
frida -U -f com.target.app -l bypass_pinning.js --no-pause
frida -U -f com.target.app --codeshare pcipolloni/universal-android-ssl-pinning-bypass-with-frida
```

Frida 脚本覆盖 OkHttp `CertificatePinner`、自定义 `X509TrustManager`、WebView SSL 错误。

```bash
# Root 设备：把代理 CA 装进系统信任库
openssl x509 -inform PEM -subject_hash_old -in proxy_ca.pem | head -1
cp proxy_ca.pem 9a5ba575.0
adb push 9a5ba575.0 /system/etc/security/cacerts/
adb shell chmod 644 /system/etc/security/cacerts/9a5ba575.0
```

## 8. HSTS 绕过与 TLS 剥离

```bash
curl -sI https://target.com | grep -i strict-transport-security
# 查预加载状态：https://hstspreload.org/?domain=target.com
```

绕过向量：

- **首次访问**：HSTS 是 TOFU；用户没访问过且不在预加载列表时，首次 HTTP 请求可被截获。
- **子域未覆盖**：缺 `includeSubDomains` 时，从 `http://sub.target.com` 入手。
- **NTP 改时钟**：HSTS 条目会过期；本地网络 NTP 欺骗可把缓存策略“变老”。
- **隐私窗口**：部分浏览器隐私会话不持久化 HSTS。

工具：sslstrip2（重写域名避开 HSTS）、mitmproxy：

```bash
mitmproxy --mode transparent --ssl-insecure --set block_global=false
```

> 降级/剥离是 L3-⚠️：与 ARP 投毒同级；只在 `scope` 内；记 `approvals.md` 与 `cleanup.md`。

## 9. TLS 1.3 0-RTT 重放

0-RTT（Early Data）不防重放；服务器对非幂等操作接受 0-RTT 时可重放。

```bash
# 第一次连接保存会话
openssl s_client -connect target.com:443 -tls1_3 -sess_out session.pem
# 第二次带 early data
openssl s_client -connect target.com:443 -tls1_3 -sess_in session.pem \
  -early_data request.txt

testssl.sh --grease target.com:443
```

判据：第二次连接成功且服务器处理 `request.txt`，即接受 0-RTT。攻击者抓一次合法 ClientHello + early data 即可原样重放。目标选非幂等端点（转账、改账户、下单）。

## 10. mTLS 攻击

```bash
# 枚举 mTLS 要求
openssl s_client -connect target.com:443 2>&1 | grep -A5 "Acceptable client"

# 用窃取/自签客户端证书测试
openssl s_client -connect target.com:443 \
  -cert client.pem -key client.key -CAfile ca.pem

# 生成匹配预期 CN/OU 的伪造客户端证书
openssl req -x509 -newkey rsa:2048 -keyout rogue.key -out rogue.pem \
  -days 365 -nodes \
  -subj "/CN=legitimate-service/O=Target Corp/OU=Engineering"

openssl s_client -connect target.com:443 -cert rogue.pem -key rogue.key
```

攻击向量：

- **缺 CA 校验**：服务器接受任意客户端证书，不看签发者。
- **CA 信任过宽**：信任的 CA 也给无关方签发。
- **客户端证书窃取**：keystore、环境变量、CI/CD、容器镜像。
- **证书中继**：把客户端证书挑战转发给合法客户端，中继响应。

## 11. 证书透明度（CT）

CT 日志是侦察金矿：每张公开信任证书都被记录，暴露子域、内部主机名、基础设施变化。

```bash
# crt.sh 查询
curl -s "https://crt.sh/?q=%25.target.com&output=json" | \
  python3 -c "
import json, sys
data = json.load(sys.stdin)
domains = set()
for entry in data:
    for d in entry.get('name_value', '').split('\n'):
        domains.add(d.strip())
for d in sorted(domains):
    print(d)
"

# 实时监控（certstream）
pip install certstream
python3 -c "
import certstream
def callback(message, context):
    if message['message_type'] == 'certificate_update':
        for domain in message['data']['leaf_cert']['all_domains']:
            if 'target.com' in domain:
                print(f'New cert: {domain}')
certstream.listen_for_events(callback, url='wss://certstream.calidog.io/')
"
```

```bash
subfinder -d target.com -sources crtsh
amass enum -d target.com -src -ip
```

## 12. 蓝队视角

| 攻击 | 检测信号 |
|---|---|
| 降级探测 | 现代客户端指纹却协商 SSLv2/SSLv3/TLS 1.0；记录 ClientHello 能力与协商版本不一致 |
| Heartbleed 扫描 | 声明长度大于实际 payload 的心跳请求；同源重复心跳 |
| 压缩 oracle | 对同一端点快速、递增变参请求 + 精确响应长度测量（BREACH/CRIME） |
| 固定绕过 | 移动后端出现已知 App 构建但异常 TLS 客户端指纹（JA3/JA4） |
| 0-RTT 重放 | 应用日志出现重复的非幂等操作 |
| CT 监控 | 监控 CT 日志中未授权的自家域名证书 |

修复优先级：禁用 SSLv2/SSLv3/TLS 1.0/1.1；移除 export/NULL/RC4/DES/3DES；HSTS 带 `includeSubDomains` + `preload`；关闭 TLS 压缩；优先 TLS 1.3；非幂等端点拒绝 0-RTT；证书固定带备份 pin + 上报；启用 OCSP stapling。

## 13. 交战速查表

| 漏洞 | 工具/检查 | 判据 |
|---|---|---|
| POODLE（SSLv3） | `testssl.sh --poodle` | 接受 SSLv3 + CBC |
| DROWN（SSLv2） | `testssl.sh --drown` | 支持 SSLv2 或共享 RSA 密钥 |
| FREAK | `testssl.sh --freak` | 接受 RSA_EXPORT 套件 |
| BEAST | `testssl.sh --beast` | TLS 1.0 + CBC 协商成功 |
| CRIME | `testssl.sh --crime` | TLS 压缩开启 |
| BREACH | `Content-Encoding: gzip` + 反射 | HTTP 压缩 + 秘密 + 反射输入 |
| Heartbleed | `testssl.sh --heartbleed` | OpenSSL 1.0.1–1.0.1f + 心跳 |
| 证书校验 | `grep -rn verify=False` | 源码关闭校验 |
| 证书固定（移动） | objection / Frida | 绕过固定后可代理抓包 |
| HSTS 缺失 | `curl -sI` 查头 | 无 `Strict-Transport-Security` |
| 0-RTT 重放 | `openssl s_client -early_data` | 服务器接受并处理 early data |
| mTLS 弱点 | `openssl s_client -cert` | 接受伪造客户端证书 |

协议风险：SSLv2 灾难性（DROWN）；SSLv3 已破（POODLE）；TLS 1.0 弱（BEAST，RFC 8996 废弃）；TLS 1.1 无已知协议攻击但已废弃；TLS 1.2 配 AEAD 套件安全；TLS 1.3 安全，注意非幂等端点的 0-RTT。

## 14. 证据与清理

- 每个结论附 `testssl.sh`/`openssl` 原始输出，落 `evidence/src/`；`confirmed` 需第二种独立信号（如手工 openssl 复核）。
- 扫描限速，不中断服务；中间人/降级按宪法 §2 判 L3-⚠️，记 `approvals.md`。
- 客户端固定绕过不改变目标状态；测试后恢复代理/证书配置。
- 发现的证书/子域入账本，不把 CT 结果直接当 `confirmed`。
