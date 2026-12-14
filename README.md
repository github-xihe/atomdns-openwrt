<div align="center">

# AtomDNS for OpenWrt

**单包 APK · LuCI 控制台 · DNS 自动接管/恢复 · 与 HomeProxy 共存**

[![Build](https://github.com/github-xihe/atomdns-openwrt/actions/workflows/build.yml/badge.svg)](https://github.com/github-xihe/atomdns-openwrt/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/github-xihe/atomdns-openwrt?style=flat-square&color=2f81f7&label=release)](https://github.com/github-xihe/atomdns-openwrt/releases)
[![License](https://img.shields.io/badge/license-GPL--3.0-3fb950?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-OpenWrt%2025.12%20%7C%20SNAPSHOT%20%7C%20ImmortalWrt%2025.12%20%7C%20amd64%2Farm64-8957e5?style=flat-square)](#)
[![Rust](https://img.shields.io/badge/rust-1.96%20official%20toolchain-orange?style=flat-square&logo=rust)](#)
[![Upstream](https://img.shields.io/badge/upstream-atomdns%20v0.8.1-555?style=flat-square)](https://github.com/jasonxtt/atomdns)

</div>

---

把 [AtomDNS](https://github.com/jasonxtt/atomdns)（纯 Rust 版 MosDNS）打包成 **一个 OpenWrt apk**：
程序、默认配置、procd 服务、LuCI 页面、DNS 接管/恢复脚本全部在内。
面向 `apk-tools` 3.x 的 **OpenWrt / ImmortalWrt 25.X 与 SNAPSHOT**，覆盖 amd64 与 arm64：

| apk 包架构 | 典型平台 / 设备 | 预编译二进制 |
| --- | --- | --- |
| `x86_64` | x86/64 软路由、虚拟机、NAS | `x86_64-unknown-linux-musl` |
| `aarch64_cortex-a53` | mediatek/filogic（Filogic 820/830）、qualcommax | `aarch64-unknown-linux-musl` |
| `aarch64_generic` | rockchip/armv8、armsr/armv8、bcm4908 等通用 arm64 | `aarch64-unknown-linux-musl` |

> **发布版本 v1.3.0** 是打包版本号；内置程序由上游 AtomDNS **v0.8.1** 源码编译，
> 使用 **rustup 官方工具链**（`x86_64-unknown-linux-musl` / `aarch64-unknown-linux-musl`
> + `cargo-zigbuild`）生成静态 musl 二进制；同一份 arm64 二进制按各 SDK 的包架构分别打 apk。
> OpenWrt SDK 只负责打包，**不在 OpenWrt 里编译 Rust**。
> 不产出 opkg/ipk，因此 **24.10 及更早版本不适用**；也不打 mips、armv7 等 32 位架构。

## ✨ 特性

| | 功能 | 说明 |
| --- | --- | --- |
| 🧩 | **单包安装** | 一个 `.apk` 内含程序、配置、LuCI、接管脚本，无额外依赖 |
| 🔀 | **直接接管 53** | AtomDNS 自己监听 `:53`，dnsmasq 退到 `127.0.0.1:5353` 只答 DHCP 名字 |
| 🏠 | **内网名字可解析** | 默认配置自带 `lan_dns` → dnsmasq `5353`，`.lan` / `.local` / `.home.arpa` 新装即可用 |
| ↩️ | **可逆恢复** | 停止服务后等进程退出，再把 dnsmasq 还回 `:53` 并删除接管规则 |
| 🛡 | **失败安全** | 进程/端口没起来时自动回滚：撤掉 nft、dnsmasq 还回 `:53`，DNS 不断 |
| 🧱 | **静态 nft 规则** | 接管写进 `/etc/nftables.d/20-dns-hijack.nft`，`fw4 reload` 后依然生效 |
| 🧭 | **硬编码 DNS 兜底** | `br-lan` 上任何 53 流量都收回本机，写死 8.8.8.8 的设备也走分流 |
| 🖥 | **LuCI 控制台** | 状态、PID、内存、版本、端口/模式/SOCKS 高级设置 |
| 📜 | **内置日志** | 中文标注 + 按来源/级别细分，不跳转系统日志页 |
| 🚀 | **代理友好** | 默认 RealIP，国外 DoH 经 HomeProxy/sing-box 的 TUN 自动代理 |
| 🧬 | **构建注入** | CI 自动更新 SRS 规则、注入腾讯 DoH/DoT 与直连白名单 |
| 🧪 | **CI 构建** | GitHub Actions：amd64/arm64 二进制一次编译 → 各平台 SDK 打包 → 自动发布 Release |

## 🚀 快速开始

### 1. 确认包架构

每个包架构提供一个通用 apk，文件名形如 `atomdns-1.3.0-r1-<arch>.apk`。
先在路由器上查自己的包架构：

```sh
grep -m1 'DISTRIB_ARCH' /etc/openwrt_release
```

| 查到的 `DISTRIB_ARCH` | 选哪个 apk |
| --- | --- |
| `x86_64` | `atomdns-1.3.0-r1-x86_64.apk` |
| `aarch64_cortex-a53` | `atomdns-1.3.0-r1-aarch64_cortex-a53.apk` |
| `aarch64_generic` | `atomdns-1.3.0-r1-aarch64_generic.apk` |

二进制为静态 musl 链接、其余文件为 shell 与 JS，不依赖系统 libc，统一由 OpenWrt 25.12 SDK
打包，**通用于 OpenWrt 25.12 / SNAPSHOT 与 ImmortalWrt 25.12**（均为 apk-tools 3）。

### 2. 安装

```sh
scp atomdns-1.3.0-r1-aarch64_cortex-a53.apk root@<router>:/tmp/
ssh root@<router>
apk add --allow-untrusted /tmp/atomdns-1.3.0-r1-aarch64_cortex-a53.apk
```

> 自建包没有签名索引，必须带 `--allow-untrusted`。

安装完成后：

- DNS：`<router>:53`（UDP/TCP，AtomDNS 直接监听）
- dnsmasq：自动挪到 `127.0.0.1:5353`，只答 DHCP 名字（`.lan`）
- WebUI：`http://<router>:9099/`
- LuCI：**服务 → AtomDNS**
- 配置目录：`/etc/atomdns/`

### 3. 确认接管状态

```sh
nft list chain inet fw4 dns_hijack      # 两条 redirect to :53
uci get dhcp.@dnsmasq[0].port           # 5353
dig @<router> www.baidu.com +short      # 能出结果
```

> 服务启动时会自动完成上面这些改动（含回滚快照），这里只是确认。

## 🧠 DNS 接管原理

AtomDNS 自己监听 `:53`（上游官方配置本来就是 `:53`），dnsmasq 被挪到
`127.0.0.1:5353` 只负责 DHCP 名字；接管规则是一条**静态 fw4 include**，
不是运行时临时表：

```text
/etc/nftables.d/20-dns-hijack.nft        （fw4 自动 include 进 inet fw4 表）
chain dns_hijack {
    type nat hook prerouting priority dstnat - 5; policy accept;
    iifname "br-lan" udp dport 53 counter redirect to :53
    iifname "br-lan" tcp dport 53 counter redirect to :53
}
```

```text
LAN 客户端 ──:53──▶ nft dns_hijack（dstnat - 5）──▶ AtomDNS :53
                                                     ├── 国内：阿里/腾讯 DoH（直连）
                                                     ├── 国外：Google/Cloudflare DoH（经 sing-box）
                                                     └── lan_dns ──▶ dnsmasq 127.0.0.1:5353
```

为什么用静态 include 而不是脚本建表：`fw4 reload`、防火墙重启、HomeProxy 重新
加载都不会清掉它，只有 `atomdns-dnsctl restore` 才删。priority 取 `dstnat - 5`，
早于 sing-box 的 `dstnat - 1` / `dstnat + 2`，抢不走。

原 dnsmasq 端口、`dns_redirect`、DHCP option 6 的快照在
`/etc/atomdns/dns-takeover.state`，`restore` 时逐项还原。

| 操作 | 行为 |
| --- | --- |
| `start` / 开机 | 先把 dnsmasq 挪到 5353，再拉起 AtomDNS，就绪后写 nft 规则 |
| 启动失败 | AtomDNS 没进程/没监听 53 → 回滚：删 nft、dnsmasq 还回原端口，DNS 不断 |
| `stop` | 等 AtomDNS 退出 → dnsmasq 回 53 → 删除 nft 规则（顺序不可反） |
| `restart` | 先还原再接管（幂等） |
| `disable` + `stop` | 停止并还原，重启后不再接管 |
| 卸载 | `prerm` 先 `stop`（触发还原）再清理 |

## 🖥 LuCI 页面

**服务 → AtomDNS**（纯 JS 视图 + rpcd ACL，不使用 Lua）：

- **服务状态**：运行中/已停止、PID、运行时长、内存/线程、程序/WebUI 版本；
- **DNS 接管**：已接管/未接管、`LAN(br-lan) :53 → AtomDNS :53`、`dnsmasq :5353`；
- **配置 schema**：读 `/api/v1/system/health`，全新安装显示“程序要求 8，已应用 0”；
- **日志**：分四块——接管与服务 / 应用错误 / 应用警告 / 应用信息，
  级别和来源用中文标注（如 `01:38:07 [错误] DNS 接管 · …`），应用日志自动按 OpenWrt
  系统时区换算（与 syslog 同口径），支持一键**清除应用日志**；状态每 5 秒刷新，日志与
  schema 每 30 秒刷新；
- **操作**：启动 / 停止 / 重启 / 停止并禁用自启 / 打开 WebUI；
- **高级设置**：重新接管、AtomDNS 监听端口、RealIP/FakeIP、SOCKS5、保存并重启；
  读取与保存均与 AtomDNS WebUI（`webinfo/settings.json`）保持同步。

> 保存配置时先备份、写后跑 `atomdns check` 校验，失败自动回滚；并发保存已串行化。

## 🧬 构建时默认注入

`build-bundle.sh` 在打包前会执行两个脚本，CI 与本地构建行为一致：

- `scripts/patch-config.py`
  - 国内组默认加入 **腾讯 DoH/DoT**（`doh.pub` / `dot.pub`，`dial_addr 119.29.29.29`），
    `concurrent` 调整为 4；
  - 注入 **`lan_dns`** 上游组（`udp://127.0.0.1:5353`）与 `sequence_6666` 内网域名
    matcher（`.lan` / `.local` / `.home.arpa` / `.arpa`），确保新装即可解析内网主机名；
  - 把 `config-extra/whitelist.txt` 的直连域名追加到 `rule/whitelist.txt`
    （白名单 → 直连 → 国内组），默认包含 8 个游戏/平台域名。
- `scripts/update-rules.py`
  - 读取 `srs/*.json` 里的 `url`，从 MetaCubeX meta-rules-dat / nekolsd sing-geosite
    拉取最新 SRS 分流规则；
  - 校验 `SRS` 魔数后原子替换，内容变化时更新 `last_updated`；
  - 单个规则下载失败只告警，保留随包版本，不阻塞发布（`RULES_STRICT=1` 可改为失败）；
  - 构建记录写入 `webinfo/rules-updated.json`。

> 关闭在线规则更新：`UPDATE_RULES=0 VERSION=1.3.0 ./build-bundle.sh ...`

## 🧱 接管规则为什么不会丢

旧版的保活 watchdog 已经去掉：接管规则写成 `/etc/nftables.d/20-dns-hijack.nft`，
由 fw4 在 `inet fw4` 表上下文里自动 include，**每次 `fw4 reload` 都会重新加载**，
不存在“被重置后要守着修回来”的问题。

```sh
# 查看运行时规则与计数
nft list chain inet fw4 dns_hijack

# 手工重装（例如改过 dnsmasq 端口后）
/usr/bin/atomdns-dnsctl apply

# 手工撤销（会还原 dnsmasq 并删规则；服务在跑且监听 53 时会拒绝）
/usr/bin/atomdns-dnsctl restore
```

`apply` 是幂等的：重复执行只会重写同一个文件并 `fw4 reload`。

## 🧑‍💻 客户端记录与内网名字

只有一种模型，没有 `relay`/`direct` 切换：

- **客户端身份**：LAN 的 53 由 nft 重定向到本机 AtomDNS，审计与查询日志看到的是**真实客户端 IP**；
- **内网名字**：AtomDNS 的 `lan_dns` 上游指向 `127.0.0.1:5353`，即挪过去的 dnsmasq，
  所以 `<host>.lan` 仍能解析（配置里 `.lan` / `.local` / `.home.arpa` / `.arpa` 都送 `lan_dns`）；
- **代理**：`foreign` / `foreignecs` 默认 `use_proxy: true`，填 `main_proxy` 后优先经 SOCKS；
  为空时直连（仍由 sing-box TUN 分流）。

防 DNS 回环的三条约束：

- SOCKS 地址只接受 `IP:端口`（如 HomeProxy 的 `127.0.0.1:5330`），**不接受域名**；
- AtomDNS 自己的 DoH 上游都带 `dial_addr`，连代理不需要再解析域名；
- 代理（HomeProxy/sing-box）的内部 DNS 不要指到 AtomDNS 的 `:53`，
  保持它自己的 bootstrap/DoH 上游。

## 🛠 构建

### CI（推荐）

`.github/workflows/build.yml` 在 **PR**（仅跑 `lint`）、**tag `v*`** 或手动触发时运行，共五个 job：

1. **lint**：校验 shell 脚本（`sh -n` + `shellcheck`）、Python、LuCI JS 与 JSON 配置；
2. **prepare**：解析版本号，并生成 3 个通用包架构的打包矩阵
   （`x86_64` / `aarch64_cortex-a53` / `aarch64_generic`）；
3. **binary**：amd64 与 arm64 各编一次静态 musl 二进制（rustup `1.96.0` +
   `cargo-zigbuild`，按 tag 浅克隆并校验上游提交哈希），作为 artifact 复用，避免每个平台重复编译；
4. **package**：每个架构下载 OpenWrt 25.12 SDK 并校验同目录 `sha256sums`，`build-bundle.sh` 组装源包，
   用 `make ATOMDNS_ARCH=<arch> ATOMDNS_VERSION=<x.y.z> PKG_HASH=<源包 sha256> package/atomdns/compile`
   打包（`ATOMDNS_VERSION` 与发布 tag 一致），校验 apk 的 `arch` 与 `version` 后上传；
5. **release**：tag 构建或 `publish=true` 时汇总全部 apk，重算总 `SHA256SUMS`，
   `gh release create` / 已存在则 `gh release upload --clobber`，并把
   `docs/release-<tag>.md` 同步为 Release 说明。

由于二进制为静态 musl 链接、其余文件为 shell 与 JS，不依赖系统 libc，每个架构只需用 OpenWrt
25.12 SDK 打一次通用 apk，即可通用于 OpenWrt 25.12 / SNAPSHOT 与 ImmortalWrt 25.12。
SDK 按目录实时解析文件名（`openwrt-sdk-*`），小版本升级只需改 `OPENWRT_RELEASE`。

#### 维护：加平台

矩阵定义在 `prepare` 步骤的内联 Python 里，不需要改别处：

- **加一个包架构**：在 `rows` 列表追加一行
  `dict(arch=..., board=..., subtarget=..., binary="amd64"|"arm64", rust=..., sdk_base=sdk_base)`，
  `arch` 必须等于该 SDK 的 `packages/index.json` 里的 `architecture`；
- 新架构若需要新的 CPU 架构二进制，再到 `binary` job 的 matrix 补一项 Rust target。

### 本地

```sh
# 0) 需要：官方 Rust 工具链、zig、cargo-zigbuild、对应平台的 OpenWrt apk SDK
rustup target add x86_64-unknown-linux-musl     # 或 aarch64-unknown-linux-musl
pip install ziglang cargo-zigbuild

# 1) 编译静态二进制（浅克隆上游 tag 并核对提交）
#    ATOMDNS_BUILD_VERSION 是「程序版本」，必须写上游 tag（v0.8.1），不要写包版本：
#    它会进 atomdns version / WebUI「程序版本」/ 更新检查。省略时上游回退到
#    crate 版本，结果同样是 v0.8.1。
git clone --depth 1 --branch v0.8.1 https://github.com/jasonxtt/atomdns.git
cd atomdns
test "$(git rev-parse HEAD)" = e408b3f83a9c6928f9b45f6c9a79b8e668b8cd2a
ATOMDNS_BUILD_VERSION=v0.8.1 cargo zigbuild --locked \
  --manifest-path rust/Cargo.toml -p atomdns-native-host --release --target x86_64-unknown-linux-musl
tar -C rust/target/x86_64-unknown-linux-musl/release \
  --owner=0 --group=0 --numeric-owner -czf /tmp/atomdns-linux-amd64.tar.gz atomdns
cd -

# 2) 组装源包（ARCH 同时决定源包名与 apk 的 arch）
ARCH=x86_64 VERSION=1.3.0 ./build-bundle.sh /tmp/atomdns-linux-amd64.tar.gz \
  /path/to/config_rust.zip dist

# 3) 进 SDK 打包（架构后缀、版本号与 sha256 都从命令行传入，无需改 Makefile）
HASH=$(sha256sum dist/atomdns-openwrt-1.3.0-x86_64.tar.gz | cut -d' ' -f1)
mkdir -p <sdk>/package/atomdns && cp Makefile <sdk>/package/atomdns/
cp dist/atomdns-openwrt-1.3.0-x86_64.tar.gz <sdk>/dl/
cd <sdk> && make defconfig
# ATOMDNS_VERSION 必须与上面 build-bundle.sh 的 VERSION 一致
make ATOMDNS_ARCH=x86_64 ATOMDNS_VERSION=1.3.0 PKG_HASH="$HASH" \
  package/atomdns/compile V=s
```

产物在 `<sdk>/bin/packages/<arch>/base/atomdns-<version>-r<release>.apk`。

## 📦 发布

当前正式版：**[v1.3.0](https://github.com/github-xihe/atomdns-openwrt/releases/tag/v1.3.0)**
（由 CI 自动构建并发布，tag 指向构建提交）

| 资产 | 说明 |
| --- | --- |
| `atomdns-<ver>-r1-<arch>.apk` | 单包（程序 + 配置 + LuCI + 接管脚本），共 3 个通用架构包 |
| `SHA256SUMS` | 全部 apk 的校验和 |

命名规则：`<arch>` ∈ `x86_64` / `aarch64_cortex-a53` / `aarch64_generic`，
通用于 OpenWrt 25.12 / SNAPSHOT 与 ImmortalWrt 25.12（apk-tools 3.x）。

每个 apk 的 `arch` 与 `version` 均由 CI 用 `apk adbdump` 断言后才上传。

版本策略：`vX.Y.Z` 是**打包发布版本**（apk 的 `version` 字段、镜像/清单文件名、WebUI 的
`ui_version`）；**程序版本**（`atomdns version`、WebUI「程序版本」、在线更新检查）固定为
上游源码 tag `v0.8.1`，由 CI 在编译时通过 `ATOMDNS_BUILD_VERSION="${UPSTREAM_TAG}"` 注入，
不随本仓库发布号变化。这样排查问题时不会把「包发到 1.3.x」误当成「程序升到了 1.3」。

## ⚠️ 注意

1. **默认 RealIP**：FakeIP 需要本机 6666/1053 的 FakeIP 上游，没有时不要切回 fakeip。
2. **WebUI/API 默认无认证**：9099 建议仅暴露在内网；上游 `v0.8.1` 起支持通过环境变量 `ATOMDNS_WEB_USER` 与 `ATOMDNS_WEB_PASS` 开启可选 HTTP Basic 认证（默认关闭）。
3. **dnsmasq 会被挪到 5353**：如果该端口被 avahi/mDNS 占用，先停 avahi；
   不建议改回 53，那是 AtomDNS 的监听端口。默认配置的 `sub_config/forward_local.yaml`
   里 `lan_dns` 组指向 `udp://127.0.0.1:5353`，真要改 dnsmasq 端口，这一处必须同步改。
4. `/etc/atomdns/` 在 apk 保护路径内，升级时新默认值会落成 `*.apk-new`，旧配置保留。
5. 程序自带的在线更新只支持 linux/amd64；arm64 设备升级统一走 apk（配置不会被覆盖）。
6. SDK 按目录实时解析文件名并校验 `sha256sums`；每个架构用 OpenWrt 25.12.6 SDK 打一次通用 apk，
   兼容 OpenWrt 25.12 / SNAPSHOT 与 ImmortalWrt 25.12。
7. 只提供 `x86_64` / `aarch64_cortex-a53` / `aarch64_generic` 三个包架构；
   Raspberry Pi 4/5 等 `aarch64_cortex-a72` / `aarch64_cortex-a76` 平台暂未覆盖。

## 📄 许可与上游

本仓库的打包脚本、procd 脚本、DNS 接管脚本与 LuCI 视图均为 **GPL-3.0**（见 [LICENSE](LICENSE)）。
AtomDNS 本体版权归 [jasonxtt/atomdns](https://github.com/jasonxtt/atomdns)（GPL-3.0）；
本仓库不直接分发上游源码，CI 在构建时按固定 tag 浅克隆，并校验提交哈希 `e408b3f`。
