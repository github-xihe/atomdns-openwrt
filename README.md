<div align="center">

# AtomDNS for OpenWrt

**单包 APK · LuCI 控制台 · DNS 自动接管/恢复 · 与 HomeProxy 共存**

[![Build](https://github.com/github-xihe/atomdns-openwrt/actions/workflows/build.yml/badge.svg)](https://github.com/github-xihe/atomdns-openwrt/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/github-xihe/atomdns-openwrt?style=flat-square&color=2f81f7&label=release)](https://github.com/github-xihe/atomdns-openwrt/releases)
[![License](https://img.shields.io/badge/license-GPL--3.0-3fb950?style=flat-square)](LICENSE)
[![Platform](https://img.shields.io/badge/platform-OpenWrt%2025.12%20%7C%20SNAPSHOT%20%7C%20ImmortalWrt%2025.12%20%7C%20amd64%2Farm64-8957e5?style=flat-square)](#)
[![Rust](https://img.shields.io/badge/rust-1.96%20official%20toolchain-orange?style=flat-square&logo=rust)](#)
[![Upstream](https://img.shields.io/badge/upstream-atomdns%20v0.7.1-555?style=flat-square)](https://github.com/jasonxtt/atomdns)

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

> **发布版本 v1.1.0** 是打包版本号；内置程序由上游 AtomDNS **v0.7.1** 源码编译，
> 使用 **rustup 官方工具链**（`x86_64-unknown-linux-musl` / `aarch64-unknown-linux-musl`
> + `cargo-zigbuild`）生成静态 musl 二进制；同一份 arm64 二进制按各 SDK 的包架构分别打 apk。
> OpenWrt SDK 只负责打包，**不在 OpenWrt 里编译 Rust**。
> 不产出 opkg/ipk，因此 **24.10 及更早版本不适用**；也不打 mips、armv7 等 32 位架构。

## ✨ 特性

| | 功能 | 说明 |
| --- | --- | --- |
| 🧩 | **单包安装** | 一个 `.apk` 内含程序、配置、LuCI、接管脚本，无额外依赖 |
| 🔀 | **DNS 自动接管** | 启动即把 LAN 的 `:53` 交给 dnsmasq，再转发到 AtomDNS `:5335` |
| ↩️ | **可逆恢复** | 停止服务自动还原 dnsmasq 配置并删除接管规则，断网风险为零 |
| 🛡 | **失败安全** | 进程/端口没起来时不接管，保持原 DNS 不变 |
| 🖥 | **LuCI 控制台** | 状态、PID、内存、版本、接管开关、端口/模式/SOCKS 高级设置 |
| 📜 | **内置日志** | 中文标注 + 按来源/级别细分，不跳转系统日志页 |
| 🚀 | **代理友好** | 默认 RealIP，国外 DoH 经 HomeProxy/sing-box 的 TUN 自动代理 |
| 🔁 | **开机守卫** | 禁用自启后重启，也会自动还原 dnsmasq，不会留下坏配置 |
| 🛡 | **接管保活** | 每 30s 自检 nft 链与 dnsmasq 上游，被 HomeProxy/fw4 重置时自动恢复 |
| 🧑‍💻 | **真实客户端** | 可切 `direct` 模式让审计/日志显示 LAN 真实源 IP |
| 🧬 | **构建注入** | CI 自动更新 SRS 规则、注入腾讯 DoH/DoT 与直连白名单 |
| 🧪 | **CI 构建** | GitHub Actions：amd64/arm64 二进制一次编译 → 各平台 SDK 打包 → 自动发布 Release |

## 🚀 快速开始

### 1. 确认包架构

每个平台 × 发行线各有一个 apk，文件名形如
`atomdns-1.1.0-r1-<arch>-<openwrt-25.12|openwrt-snapshot|immortalwrt-25.12>.apk`。
先在路由器上查自己的包架构：

```sh
grep -m1 'DISTRIB_ARCH' /etc/openwrt_release
```

| 查到的 `DISTRIB_ARCH` | 选哪个 apk |
| --- | --- |
| `x86_64` | `atomdns-1.1.0-r1-x86_64-openwrt-25.12.apk`（或 `-openwrt-snapshot`） |
| `aarch64_cortex-a53` | `atomdns-1.1.0-r1-aarch64_cortex-a53-openwrt-25.12.apk` |
| `aarch64_generic` | `atomdns-1.1.0-r1-aarch64_generic-openwrt-25.12.apk` |

发行线后缀只表示用哪套 SDK 打包，内容是同一份静态 musl 二进制：

- `openwrt-25.12`：OpenWrt 25.12.x 正式版，CI 固定 `OPENWRT_RELEASE=25.12.6`；
- `openwrt-snapshot`：OpenWrt SNAPSHOT（25.12 之后的 main，gcc 15 工具链）；
- `immortalwrt-25.12`：ImmortalWrt 25.12.x，CI 固定 `IMMORTALWRT_RELEASE=25.12.2`。

ImmortalWrt 与 OpenWrt 的包架构名一致、apk 格式同为 apk-tools 3，同 arch 的包可互换安装；
实测 `aarch64_generic` 的 openwrt-25.12 与 immortalwrt-25.12 两个包字节完全相同。

### 2. 安装

```sh
scp atomdns-1.1.0-r1-aarch64_cortex-a53-openwrt-25.12.apk root@<router>:/tmp/
ssh root@<router>
apk add --allow-untrusted /tmp/atomdns-1.1.0-r1-aarch64_cortex-a53-openwrt-25.12.apk
```

> 自建包没有签名索引，必须带 `--allow-untrusted`。

安装完成后：

- DNS：`<router>:5335`（UDP/TCP）
- WebUI：`http://<router>:9099/`
- LuCI：**服务 → AtomDNS**
- 配置目录：`/etc/atomdns/`

### 3. 让 dnsmasq 转发给 AtomDNS

```sh
uci set dhcp.@dnsmasq[0].noresolv='1'
uci -q delete dhcp.@dnsmasq[0].server
uci add_list dhcp.@dnsmasq[0].server='127.0.0.1#5335'
uci commit dhcp
/etc/init.d/dnsmasq restart
```

> 服务启动时也会自动做同样的事（含回滚快照），手动执行只是为了初始化确认。

## 🧠 DNS 接管原理

很多路由器上 HomeProxy/sing-box 会抢先劫持 LAN 的 53 端口：

```text
sing-box prerouting_prematch   priority dstnat - 1
sing-box prerouting            priority dstnat + 2   → LAN :53 DNAT 到 TUN
dnsmasq prerouting             priority dstnat + 5   （被压在后面）
```

所以只改 dnsmasq 上游并不生效。本包在更早的位置插入自己的 nat 链：

```text
table inet atomdns
└── chain prerouting          priority dstnat - 10
    ├── iifname br-lan udp dport 53 redirect to :53
    └── iifname br-lan tcp dport 53 redirect to :53
```

```text
LAN 客户端 ──:53──▶ dnsmasq（本地 DHCP 名字）
                        │
                        └──▶ 127.0.0.1:5335 AtomDNS
                                  ├── 国内：DoH 阿里（直连）
                                  └── 国外：DoH Google/Cloudflare（经 sing-box 代理）
```

- 原 `noresolv` / `server` 快照保存在 `/etc/atomdns/dns-takeover.state`；
- 停止服务时删表、还原快照，LAN 立即回到 HomeProxy 的 DNS；
- 生命周期与失败安全：

| 操作 | 行为 |
| --- | --- |
| `start` / 开机 | 等进程和端口就绪后接管；失败则不改 DNS |
| `stop` | 删除 nft 表、还原 dnsmasq |
| `restart` | 先还原再接管（幂等） |
| `disable` + `stop` | 停止并还原，重启后不再接管 |
| 禁用自启后重启 | `atomdns-recover` 自动还原 |
| 卸载 | `prerm` 先还原再停止 |

## 🖥 LuCI 页面

**服务 → AtomDNS**（纯 JS 视图 + rpcd ACL，不使用 Lua）：

- **服务状态**：运行中/已停止、PID、运行时长、内存/线程、程序/WebUI 版本；
- **DNS 接管**：已接管/未接管、`LAN :53 → dnsmasq → AtomDNS`；
- **配置 schema**：读 `/api/v1/system/health`，全新安装显示“程序要求 8，已应用 0”；
- **日志**：分四块——接管与服务 / 应用错误 / 应用警告 / 应用信息，
  级别和来源用中文标注（如 `01:38:07 [错误] DNS 接管 · …`），日志正文保持原文；
- **操作**：启动 / 停止 / 重启 / 停止并禁用自启 / 打开 WebUI；
- **高级设置**：立即接管、取消接管、DNS 端口、RealIP/FakeIP、SOCKS5、保存并重启。

> 保存配置时先备份、写后跑 `atomdns check` 校验，失败自动回滚；并发保存已串行化。

## 🧬 构建时默认注入

`build-bundle.sh` 在打包前会执行两个脚本，CI 与本地构建行为一致：

- `scripts/patch-config.py`
  - 国内组默认加入 **腾讯 DoH/DoT**（`doh.pub` / `dot.pub`，`dial_addr 119.29.29.29`），
    `concurrent` 调整为 4；
  - 把 `config-extra/whitelist.txt` 的直连域名追加到 `rule/whitelist.txt`
    （白名单 → 直连 → 国内组），默认包含 8 个游戏/平台域名。
- `scripts/update-rules.py`
  - 读取 `srs/*.json` 里的 `url`，从 MetaCubeX meta-rules-dat / nekolsd sing-geosite
    拉取最新 SRS 分流规则；
  - 校验 `SRS` 魔数后原子替换，内容变化时更新 `last_updated`；
  - 单个规则下载失败只告警，保留随包版本，不阻塞发布（`RULES_STRICT=1` 可改为失败）；
  - 构建记录写入 `webinfo/rules-updated.json`。

> 关闭在线规则更新：`UPDATE_RULES=0 VERSION=1.1.0 ./build-bundle.sh ...`

## 🔁 接管保活

服务启动后会运行一个 procd `watchdog` 实例，每 **30 秒**自检：

- `inet atomdns` 接管链是否存在、`redirect` 目标是否与当前模式一致；
- dnsmasq 是否仍为 `noresolv=1` 且唯一上游 `127.0.0.1#5335`。

被 HomeProxy / fw4 / 手工改动重置时自动修回，并写一条 `保活：…` 日志。
只有 `/etc/atomdns/takeover.wanted` 存在（当前处于“已接管”意图）时才动手；
点“取消接管”后不会自己抢回来。LuCI 页面 5 秒轮询并显示保活状态。

## 🧑‍💻 客户端记录

AtomDNS 的客户端身份只取 socket 源地址（不会从 ECS/审计头推断）。因此接管有两种模式：

| 模式 | 路径 | 客户端记录 | 本地 DHCP 名字（`.lan`） |
| --- | --- | --- | --- |
| `relay`（默认） | LAN :53 → dnsmasq → AtomDNS | 统一显示 `127.0.0.1` | ✅ |
| `direct` | LAN :53 → AtomDNS :5335 | **真实客户端 IP** | ❌（需要就写 hosts） |

在 LuCI 高级设置「客户端记录」里切换，立即生效；模式记在 `/etc/atomdns/takeover.mode`。

**国外组与代理**：`foreign` / `foreignecs` 的条目默认 `use_proxy: true`，填写
`main_proxy` 后优先经 SOCKS 代理解析；为空时直连（仍由 sing-box TUN 分流）。
为防止 DNS 回环：

- SOCKS 地址只接受 `IP:端口`（如 HomeProxy 的 `127.0.0.1:5330`），**不接受域名**；
- AtomDNS 自己的上游 DoH 都带 `dial_addr`，连接代理不需要再解析域名；
- 代理（HomeProxy/sing-box）的内部 DNS 不要指到 AtomDNS `5335`，
  保持它自己的 bootstrap/DoH 上游。

## 🛠 构建

### CI（推荐）

`.github/workflows/build.yml` 在 **tag `v*`** 或手动触发时运行，共四个 job：

1. **prepare**：解析版本号，并按「平台 × SDK」生成打包矩阵
   （`x86_64` / `aarch64_cortex-a53` / `aarch64_generic` ×
   `openwrt-25.12` / `openwrt-snapshot` / `immortalwrt-25.12`，共 9 个包）；
2. **binary**：amd64 与 arm64 各编一次静态 musl 二进制（rustup `1.96.0` +
   `cargo-zigbuild`，按 tag 浅克隆并校验上游提交哈希），作为 artifact 复用，避免每个平台重复编译；
3. **package**：每个矩阵项下载对应 SDK，`build-bundle.sh` 组装源包，
   用 `make ATOMDNS_ARCH=<arch> PKG_HASH=<源包 sha256> package/atomdns/compile` 打包，
   校验 apk 的 `arch` 与 `version` 后上传；
4. **release**：tag 构建或 `publish=true` 时汇总全部 apk，重算总 `SHA256SUMS`，
   `gh release create` / 已存在则 `gh release upload --clobber`，并把
   `docs/release-<tag>.md` 同步为 Release 说明。

所有 SDK 均按目录实时解析文件名（`openwrt-sdk-*` / `immortalwrt-sdk-*`），
发行版小版本升级只需改 `OPENWRT_RELEASE` / `IMMORTALWRT_RELEASE` 两个变量。

#### 维护：加平台 / 加发行线

矩阵定义在 `prepare` 步骤的内联 Python 里，不需要改别处：

- **加一个包架构**：在 `platforms` 列表追加一行
  `dict(arch=..., board=..., subtarget=..., binary="amd64"|"arm64", rust=...)`，
  `arch` 必须等于该 SDK 的 `packages/index.json` 里的 `architecture`；
- **加一条发行线**：在 `sources` 列表追加一项 `dict(source=..., sdk_base=...)`；
- 新架构若需要新的 CPU 架构二进制，再到 `binary` job 的 matrix 补一项 Rust target。

### 本地

```sh
# 0) 需要：官方 Rust 工具链、zig、cargo-zigbuild、对应平台的 OpenWrt apk SDK
rustup target add x86_64-unknown-linux-musl     # 或 aarch64-unknown-linux-musl
pip install ziglang cargo-zigbuild

# 1) 编译静态二进制（浅克隆上游 tag 并核对提交；ATOMDNS_BUILD_VERSION 决定程序版本号）
git clone --depth 1 --branch v0.7.1 https://github.com/jasonxtt/atomdns.git
cd atomdns
test "$(git rev-parse HEAD)" = e9558b64dd436695800b8502eff135f1be80004e
ATOMDNS_BUILD_VERSION=v1.1.0 cargo zigbuild --locked \
  --manifest-path rust/Cargo.toml -p atomdns-native-host --release --target x86_64-unknown-linux-musl
tar -C rust/target/x86_64-unknown-linux-musl/release \
  --owner=0 --group=0 --numeric-owner -czf /tmp/atomdns-linux-amd64.tar.gz atomdns
cd -

# 2) 组装源包（ARCH 同时决定源包名与 apk 的 arch）
ARCH=x86_64 VERSION=1.1.0 ./build-bundle.sh /tmp/atomdns-linux-amd64.tar.gz \
  /path/to/config_rust.zip dist

# 3) 进 SDK 打包（架构后缀与 sha256 都从命令行传入，无需改 Makefile）
HASH=$(sha256sum dist/atomdns-openwrt-1.1.0-x86_64.tar.gz | cut -d' ' -f1)
mkdir -p <sdk>/package/atomdns && cp Makefile <sdk>/package/atomdns/
cp dist/atomdns-openwrt-1.1.0-x86_64.tar.gz <sdk>/dl/
cd <sdk> && make defconfig
make ATOMDNS_ARCH=x86_64 PKG_HASH="$HASH" package/atomdns/compile V=s
```

产物在 `<sdk>/bin/packages/<arch>/base/atomdns-<version>-r<release>.apk`。

## 📦 发布

当前正式版：**[v1.1.0](https://github.com/github-xihe/atomdns-openwrt/releases/tag/v1.1.0)**
（由 CI 自动构建并发布，tag 指向构建提交）

| 资产 | 说明 |
| --- | --- |
| `atomdns-1.1.0-r1-<arch>-<发行线>.apk` | 单包（程序 + 配置 + LuCI + 接管脚本），共 9 个 |
| `SHA256SUMS` | 全部 apk 的校验和 |

命名规则：`<arch>` ∈ `x86_64` / `aarch64_cortex-a53` / `aarch64_generic`，
`<发行线>` ∈ `openwrt-25.12` / `openwrt-snapshot` / `immortalwrt-25.12`。

每个 apk 的 `arch` 与 `version` 均由 CI 用 `apk adbdump` 断言后才上传。

版本策略：`vX.Y.Z` 为打包发布版本；内置 AtomDNS 程序版本由
`ATOMDNS_BUILD_VERSION` 注入，WebUI 清单（含可选 `/lg/` 毛玻璃界面）同步为该版本。上游源码固定为 `v0.7.1`。

## ⚠️ 注意

1. **默认 RealIP**：FakeIP 需要本机 6666/1053 的 FakeIP 上游，没有时不要切回 fakeip。
2. **WebUI/API 无认证**：9099 只应暴露在内网。
3. **端口 5335**：5353 通常被 avahi/mDNS 占用；改端口请用 LuCI 高级设置。
4. `/etc/atomdns/` 在 apk 保护路径内，升级时新默认值会落成 `*.apk-new`，旧配置保留。
5. 在线自更新只支持 x86_64；x86_64 以外的设备升级统一走 apk。
6. SDK 按目录实时解析文件名；仅打 OpenWrt 25.12.6、OpenWrt SNAPSHOT、ImmortalWrt 25.12.2 三条发行线。
7. 只提供 `x86_64` / `aarch64_cortex-a53` / `aarch64_generic` 三个包架构；
   Raspberry Pi 4/5 等 `aarch64_cortex-a72` / `aarch64_cortex-a76` 平台暂未覆盖。

## 📄 许可与上游

本仓库的打包脚本、procd 脚本、DNS 接管脚本与 LuCI 视图均为 **GPL-3.0**（见 [LICENSE](LICENSE)）。
AtomDNS 本体版权归 [jasonxtt/atomdns](https://github.com/jasonxtt/atomdns)（GPL-3.0）；
本仓库不直接分发上游源码，CI 在构建时按固定 tag 浅克隆，并校验提交哈希 `e9558b6`。
