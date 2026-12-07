# v1.2.0 · 接管模型改为「AtomDNS 直接监听 53」

发布版本 `v1.2.0`（打包版本号）；内置程序仍为上游 AtomDNS **v0.7.1**（`aarch64-unknown-linux-musl` / `x86_64-unknown-linux-musl` 静态编译）。

本次不升级上游程序，只改**接管方式**：去掉 1.1.0 的「dnsmasq 中继 + 动态 nft 表 + 30s 保活 watchdog + recover 开机守卫」，改成和上游官方配置一致的一套做法。

## 接管模型对比

| | v1.1.0 | v1.2.0 |
| --- | --- | --- |
| AtomDNS 监听 | `:5335`（打包时改的） | **`:53`**（上游默认，不再改） |
| dnsmasq | 留在 `:53`，上游改成 `127.0.0.1#5335` | **挪到 `127.0.0.1:5353`**，只答 DHCP 名字 |
| LAN 的 53 | 脚本建 `table inet atomdns` 动态 NAT 表 | **静态 `/etc/nftables.d/20-dns-hijack.nft`**，由 fw4 include |
| nft 优先级 | `dstnat - 10` | `dstnat - 5`（仍早于 sing-box 的 -1 / +2） |
| 客户端记录 | 可选 relay（127.0.0.1）/ direct（真实 IP） | **固定真实 IP**，没有模式切换 |
| 内网名字 | 靠 dnsmasq 在前置解析 | AtomDNS 的 `lan_dns` → `dnsmasq 127.0.0.1:5353` |
| 保活 | procd watchdog 每 30s 自检修回 | **不需要**：规则写在 `/etc/nftables.d`，`fw4 reload` 自动重新加载 |
| 开机守卫 | `atomdns-recover`（S95） | 无 |
| 启动顺位 | `START=99` | `START=95`（早于代理内核） |

## 改了哪些文件

| 文件 | 改动 |
| --- | --- |
| `files/atomdns-dnsctl` | 重写。只剩 `status / prepare / apply / restore / cleanup`：`prepare` 把 dnsmasq 挪到 5353 并快照，`apply` 写 nft include + `fw4 reload` + 校正 DHCP option 6，失败自动回滚（`fail_takeover`），`restore` 反向还原 |
| `files/atomdns.init` | `START=95`；单实例；启动前 `dnsctl prepare`（先腾出 53），拉起后 `dnsctl apply`；还原放在 `service_stopped`（rc.common 先调 `stop_service` 再 `procd_kill`，早还原会让 dnsmasq 抢不到 53） |
| `files/atomdns-recover.init` | 删除 |
| `build-bundle.sh` | 不再把 `listen: ":53"` 改成 5335，改为断言；`VERSION` 默认 1.2.0；不再 chmod recover 脚本 |
| `scripts/patch-config.py` | 新增：把 `lan_dns` 上游固定成 `udp://127.0.0.1:5353` |
| `files/atomdns-configctl` | `logs` 同时尝试 `/tmp/atomdns.log` 与旧版 `/tmp/mosdns.log` |
| `Makefile` | 版本 1.2.0；不再安装 recover；description / postinst / prerm 同步新模型 |
| `luci/.../overview.js` | 状态行显示 `LAN(br-lan) :53 → AtomDNS :53`、`dnsmasq :5353`；高级设置去掉「客户端记录 relay/direct」和「取消接管」，保留「重新接管」 |
| `docs/index.html`、`README.md` | 文案同步：无保活、无模式切换、优先级 -5、`/etc/nftables.d` 静态规则 |

## 接管链路

```text
/etc/nftables.d/20-dns-hijack.nft        （fw4 自动 include 进 inet fw4 表）
chain dns_hijack {
    type nat hook prerouting priority dstnat - 5; policy accept;
    iifname "br-lan" udp dport 53 counter redirect to :53
    iifname "br-lan" tcp dport 53 counter redirect to :53
}
```

```text
LAN 客户端 ──:53──▶ nft dns_hijack ──▶ AtomDNS :53
                                         ├── 国内：阿里/腾讯 DoH（直连）
                                         ├── 国外：Google/Cloudflare DoH（经 sing-box）
                                         └── lan_dns ──▶ dnsmasq 127.0.0.1:5353
```

`fw4 reload`、防火墙重启、HomeProxy 重新加载都不会清掉这条 include，所以不再需要 watchdog。

## 生命周期

| 操作 | 行为 |
| --- | --- |
| `start` / 开机 | `dnsctl prepare`（dnsmasq → 5353）→ 拉起 AtomDNS → 等端口就绪 → 写 nft → `fw4 reload` |
| `stop` | `procd_kill` 后触发 `service_stopped` → dnsmasq 回 53 → 删除 nft 文件 → `fw4 reload` |
| `restart` | 先还原再接管，幂等 |
| `disable` + `stop` | 停止并还原，重启后不再接管 |
| 卸载 | `prerm` 先 `stop`（触发还原）再 disable |

快照文件 `/etc/atomdns/dns-takeover.state` 记录原 dnsmasq 端口、`dns_redirect`、DHCP option 6，`restore` 时逐项还原。

## 失败与竞态处理

新模型必须先让 dnsmasq 离开 53，AtomDNS 才绑得上，所以"挪端口"这一步一定发生在进程就绪之前。为此加了三层兜底：

| 情况 | 行为 |
| --- | --- |
| AtomDNS 15s 内没起来 / 配置里找不到 `listen` / 端口 15s 内没监听 | `fail_takeover`：删 nft（若已写）、按快照把 dnsmasq 还回原端口、删快照。**DNS 保持可用**，只是没有分流 |
| `restore` 时 AtomDNS 还没真正退出、dnsmasq 抢不到 53 | 最多 4 次重启 dnsmasq + 端口占用校验；仍失败则保留快照并提示"先 stop 再 restore"，不会留下无快照的裸状态 |
| 手工 `restore` 且 AtomDNS 正监听 53 | 直接拒绝（dnsmasq 绑不回来），避免制造一个"53 无人应答"的空洞 |

`prepare` 阶段也会校验 dnsmasq 是否真的在 5353 上监听，失败打警告，方便定位（此时 AtomDNS 绑 53 必然失败，随后由上面的回滚兜住）。

## 从 1.1.0 升级

`postinst` 会先跑 `atomdns-dnsctl cleanup`：

1. 删除旧版动态表 `inet atomdns`；
2. 若存在旧格式快照，**先把 dnsmasq 还原成干净状态**（撤销 `noresolv=1` 与 `server=127.0.0.1#5335`）。判定方式是"首行不是 `dnsmasq_port=`"，因此 1.1.0 在「原本既没有 `noresolv` 也没有 `server`」时写出的**空快照文件**同样会被处理——漏掉它的话，升级后 dnsmasq 会一直带着指向 5335 的旧上游。不做这一步的话，新版把 dnsmasq 挪到 5353 后，`.arpa` 这类查询可能形成回环；
3. 删掉 `takeover.wanted` / `takeover.mode`。

`/etc/atomdns/` 在 apk 保护路径内，升级不会覆盖你的 `config_custom.yaml`。注意几点：

- 如果你的配置还是 `listen: ":5335"`，接管依然可用（nft 会把 LAN 的 53 转到 5335），但建议在 LuCI 高级设置里把端口改成 `53`，与官方默认一致、路径最短；
- `/etc/atomdns/sub_config/forward_local.yaml` 同样在保护路径内，升级后请确认其中的 `lan_dns` 上游已改为 `udp://127.0.0.1:5353`，否则 `.lan` 等内网域名会解析失败；
- 防火墙里若还有手工加的 `dnsmasq` 上游或额外 53 规则，建议一并清理，避免与新的 include 重复；
- 若路由器同时安装了 `umdns` 或 `avahi-daemon`（mDNS 默认占用 UDP 5353），可能与 `dnsmasq` 的 5353 端口冲突，请按需停用或调整。

## 验证

```sh
# 1. 监听：AtomDNS 在 53，dnsmasq 在 5353
netstat -lnup | grep -E ':(53|5353)\b'

# 2. 接管链（计数会随查询增长）
nft list chain inet fw4 dns_hijack

# 3. dnsmasq 端口与 DHCP 下发的 DNS
uci get dhcp.@dnsmasq[0].port          # 5353
uci get dhcp.lan.dhcp_option           # 6,<路由器 LAN IP> 或空（默认即路由器）

# 4. 解析：公网 / 内网名字都要通
dig @<router> www.baidu.com +short
dig @<router> <host>.lan +short
```

## 停止与回滚

```sh
# 停止接管（dnsmasq 自动回 53）
/etc/init.d/atomdns stop

# 只想重装一次接管规则
/usr/bin/atomdns-dnsctl apply

# 完整卸载
apk del atomdns
```

需要注意：AtomDNS 正在监听 53 时，`atomdns-dnsctl restore` 会拒绝执行（dnsmasq 无法绑回 53），这是有意的——**先 `stop` 再 restore**。

降级回 1.1.0 的 apk 时，旧脚本会重新建动态表和 relay 上游；建议降级后手动确认 `dnsmasq` 端口已回到 53、`/etc/nftables.d/20-dns-hijack.nft` 已删除。
