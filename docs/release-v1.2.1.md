# AtomDNS for OpenWrt v1.2.1

上游升级版：内置 [AtomDNS](https://github.com/jasonxtt/atomdns) **v0.8.1** 核心（含 `v0.8.0` 上游 UDP 丢包自动重传、缓存未命中合流、Flush 退还内存与 `v0.8.1` 可选 HTTP Basic 认证），打包为单个 OpenWrt apk，带 LuCI 控制台和可逆的 DNS 接管。

## 本版更新

- **上游核心升级至 `v0.8.1`**（提交 `e408b3f`）：
  - **上游 UDP 丢包自动重传（`v0.8.0`）**：按上游往返时间估算重传时机（约 100–600 ms，最多重传 3 次，不超过请求截止时间），显著降低弱网或丢包场景下的查询超时。
  - **缓存未命中合流（`v0.8.0`）**：同一缓存里同一条目同时未命中时，仅发起一次上游查询，其余请求等待写入缓存后共享结果，避免重复穿透且防止多缓存死锁。
  - **Flush 退还内存与存储优化（`v0.8.0`）**：清空缓存时重建表并主动将空闲内存退还系统，`top_domains` 改为紧凑存储；上游 UDP 套接字池改为 O(1) 查找，双上游竞速不再额外开任务。
  - **WebUI 与管理 API 可选 HTTP Basic 认证（`v0.8.1`）**：默认关闭；同时设置环境变量 `ATOMDNS_WEB_USER` 与 `ATOMDNS_WEB_PASS` 时开启，统一保护 WebUI 页面、`/api/*`、`/plugins/*` 与健康检查接口。
  - **配置 schema 保持为 8**：配置格式、规则语义与接口输出不变，老版本升级无需迁移配置。
- **打包版本**：`1.2.1-r1`；程序版本（`atomdns version` / WebUI「程序版本」）为 `v0.8.1`，WebUI 清单（`/` 与 `/lg/`）注入 `v1.2.1`。

## 资产

共 3 个通用架构 apk，文件名 `atomdns-1.2.1-r1-<arch>.apk`：

| `<arch>` | 适用平台 |
| --- | --- |
| `x86_64` | x86/64 软路由、虚拟机、NAS |
| `aarch64_cortex-a53` | mediatek/filogic、qualcommax 等 |
| `aarch64_generic` | rockchip/armv8、armsr/armv8 等通用 arm64 |

二进制为静态 musl 链接、其余文件为 shell 与 JS，不依赖系统 libc，通用于 OpenWrt 25.12 / SNAPSHOT 与 ImmortalWrt 25.12（apk-tools 3.x）。

- 每个 apk 均为单包（程序 + 默认配置 + procd 服务 + LuCI 页面 + 接管脚本）
- `SHA256SUMS` — 全部 apk 的校验和

## 构成

- 程序：上游 [AtomDNS](https://github.com/jasonxtt/atomdns) **v0.8.1** 源码（提交 `e408b3f`）
- 工具链：**rustup 官方 Rust 1.96.0** + `x86_64-unknown-linux-musl` / `aarch64-unknown-linux-musl` + `cargo-zigbuild`（静态 musl，内置 `mimalloc`）
- 打包：OpenWrt 25.12.6 SDK（apk-tools 3.x，amd64 + arm64 共 3 个通用包架构），**不编译 Rust**

## 安装 / 升级

```sh
# 先查设备包架构：grep -m1 DISTRIB_ARCH /etc/openwrt_release
scp atomdns-1.2.1-r1-aarch64_cortex-a53.apk root@<router>:/tmp/
ssh root@<router>
apk add --allow-untrusted /tmp/atomdns-1.2.1-r1-aarch64_cortex-a53.apk
```

安装后：AtomDNS 直接监听 `:53`（UDP/TCP），dnsmasq 自动移至 `127.0.0.1:5353` 只答内网名字，WebUI `http://<router>:9099/`，LuCI 入口「服务 → AtomDNS」。

> 从旧版本升级时，`/etc/atomdns/` 位于 apk 保护路径内，原有配置会保留，新默认值会以 `*.apk-new` 形式落地。

## 注意

- 默认 RealIP；没有 FakeIP 上游时不要切回 fakeip。
- WebUI/API 默认无认证，9099 建议仅限内网；如需认证，可为服务同时设置环境变量 `ATOMDNS_WEB_USER` 与 `ATOMDNS_WEB_PASS`（注意启用后 LuCI 内置的健康检查探测也会受 Basic 认证限制）。
- dnsmasq 会被挪到 5353；若与 avahi/umdns 冲突，请先停用或调整对应服务。

完整说明见仓库 [README](https://github.com/github-xihe/atomdns-openwrt#readme)。
