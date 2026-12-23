# AtomDNS for OpenWrt v1.3.0

上游大版本升级版：内置 [AtomDNS](https://github.com/jasonxtt/atomdns) **v0.9.0** 核心（上游故障快速跳过与自动恢复、TCP/DoT 并行及 DoH/DoQ/DoH3 连接复用、单线程 CLOCK 缓存与 `fat` LTO 内存/体积优化、规则源条件下载与原子写盘、依赖安全更新），打包为单个 OpenWrt apk，带 LuCI 控制台和可逆的 DNS 接管。

## 本版更新

- **上游核心升级至 `v0.9.0`**（提交 `b2a6dab`）：
  - **上游故障处理**：上游持续无应答时自动标记为不可用并跳过，恢复后约 1 秒内重新启用；全部上游均不可用时立即返回 SERVFAIL，不再让客户端干等 5 秒。
  - **上游连接复用与并行**：TCP/DoT 支持单连接并行查询；DoH、DoQ、DoH3 复用连接，DoQ/DoH3 查询被对端关闭连接切断时自动重试一次。
  - **内存与体积显著下降**：缓存切换为单线程 CLOCK slab，审计记录紧凑存储，release 构建启用 `fat` LTO、单代码生成单元与符号剥离，实测压测峰值常驻内存与二进制体积均明显缩小。
  - **规则源条件下载与原子写盘**：规则更新携带 `ETag` / `Last-Modified`，未变化不重复下载与重建规则；设置与规则文件替换统一采用先落盘再原子改名，降低断电残缺风险。
  - **依赖安全更新**：Rust 与 WebUI 锁定依赖升级到无已知安全公告版本；配置 schema 保持为 8，无需迁移配置。
- **打包版本**：`1.3.0-r1`；程序版本（`atomdns version` / WebUI「程序版本」）为 `v0.9.0`，WebUI 清单（`/` 与 `/lg/`）注入 `v1.3.0`。
  - 默认配置延续 RealIP（`flags.yaml` + `rule/switch17.txt=B`）、内网 `lan_dns`（`127.0.0.1:5353`）与内置 `httpdns` AdGuard 规则文件。

## 资产

共 3 个通用架构 apk，文件名 `atomdns-1.3.0-r1-<arch>.apk`：

| `<arch>` | 适用平台 |
| --- | --- |
| `x86_64` | x86/64 软路由、虚拟机、NAS |
| `aarch64_cortex-a53` | mediatek/filogic、qualcommax 等 |
| `aarch64_generic` | rockchip/armv8、armsr/armv8 等通用 arm64 |

二进制为静态 musl 链接、其余文件为 shell 与 JS，不依赖系统 libc，通用于 OpenWrt 25.12 / SNAPSHOT 与 ImmortalWrt 25.12（apk-tools 3.x）。

- 每个 apk 均为单包（程序 + 默认配置 + procd 服务 + LuCI 页面 + 接管脚本）
- `SHA256SUMS` — 全部 apk 的校验和

## 构成

- 程序：上游 [AtomDNS](https://github.com/jasonxtt/atomdns) **v0.9.0** 源码（提交 `b2a6dab`）
- 工具链：**rustup 官方 Rust 1.96.0** + `x86_64-unknown-linux-musl` / `aarch64-unknown-linux-musl` + `cargo-zigbuild`（静态 musl，内置 `mimalloc` 与 `fat` LTO）
- 打包：OpenWrt 25.12.6 SDK（apk-tools 3.x，amd64 + arm64 共 3 个通用包架构），**不编译 Rust**

## 安装 / 升级

```sh
# 先查设备包架构：grep -m1 DISTRIB_ARCH /etc/openwrt_release
scp atomdns-1.3.0-r1-aarch64_cortex-a53.apk root@<router>:/tmp/
ssh root@<router>
apk add --allow-untrusted /tmp/atomdns-1.3.0-r1-aarch64_cortex-a53.apk
```

安装后：AtomDNS 直接监听 `:53`（UDP/TCP），dnsmasq 自动移至 `127.0.0.1:5353` 只答内网名字，WebUI `http://<router>:9099/`，LuCI 入口「服务 → AtomDNS」。

> 从旧版本升级时，`/etc/atomdns/` 位于 apk 保护路径内，原有配置会保留，新默认值会以 `*.apk-new` 形式落地。

## 注意

- **审计设置路径变更（上游 `v0.9.0`）**：审计容量仅从 `webinfo/audit_settings.json` 读取，不再自动迁移更早版本遗留在 `state/` 或配置根目录的旧文件（已运行过 `v1.2.1` / `v0.8.1` 的设备已完成迁移，无需操作）。
- 默认 RealIP；没有 FakeIP 上游时不要切回 fakeip。
- WebUI/API 默认无认证，9099 建议仅限内网；如需认证，可为服务同时设置环境变量 `ATOMDNS_WEB_USER` 与 `ATOMDNS_WEB_PASS`（注意启用后 LuCI 内置的健康检查探测也会受 Basic 认证限制）。
- dnsmasq 会被挪到 5353；若与 avahi/umdns 冲突，请先停用或调整对应服务。

完整说明见仓库 [README](https://github.com/github-xihe/atomdns-openwrt#readme)。
