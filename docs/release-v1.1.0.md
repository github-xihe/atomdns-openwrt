# AtomDNS for OpenWrt v1.1.0

上游升级版：内置 [AtomDNS](https://github.com/jasonxtt/atomdns) **v0.7.1** 核心（含 `v0.7.0` 性能/内存优化与 `v0.7.1` 配置 schema 8），打包为单个 OpenWrt apk，带 LuCI 控制台和可逆的 DNS 接管。

## 本版更新

- **上游核心升级至 `v0.7.1`**（提交 `e9558b6`）：
  - **性能与内存大幅优化（`v0.7.0`）**：默认内存分配器切换为 `mimalloc`，Linux 监听 UDP 启用 `recvmmsg` / `sendmmsg` 批量收发与上游 UDP 小池复用，缓存命中 QPS 显著提升、负载下内存占用更低。
  - **配置 schema 8 与中国域名污染识别（`v0.7.1`）**：新增 `sub_config/poisoned_ip.yaml` 与 `detect_poison` 开关（默认关闭）；首次正常启动若缺少 `rule/poisoned_ip.txt` 自动写入内置 609 条污染 IP 列表。
  - **可选毛玻璃 WebUI（`/lg/`）**：`config_rust.zip` 内置可选毛玻璃界面，支持在 WebUI 系统管理页与默认 `/` 双向切换；构建脚本已同步将版本号写入 `/lg/` 清单。
- **打包版本**：`1.1.0-r1`；仓库链接迁移至 `github-xihe/atomdns-openwrt`。

## 资产

按「包架构 × 发行线」共 9 个 apk，文件名 `atomdns-1.1.0-r1-<arch>-<distro>.apk`：

| `<arch>` | 适用平台 |
| --- | --- |
| `x86_64` | x86/64 软路由、虚拟机、NAS |
| `aarch64_cortex-a53` | mediatek/filogic、qualcommax 等 |
| `aarch64_generic` | rockchip/armv8、armsr/armv8 等通用 arm64 |

`<distro>` 为 `openwrt-25.12`、`openwrt-snapshot`、`immortalwrt-25.12`，
只表示用哪套 SDK 打包，内容是同一份静态 musl 二进制；同 arch 的包可跨发行线安装。

- 每个 apk 均为单包（程序 + 默认配置 + procd 服务 + LuCI 页面 + 接管脚本）
- `SHA256SUMS` — 全部 apk 的校验和

## 构成

- 程序：上游 [AtomDNS](https://github.com/jasonxtt/atomdns) **v0.7.1** 源码
- 工具链：**rustup 官方 Rust 1.96.0** + `x86_64-unknown-linux-musl` / `aarch64-unknown-linux-musl` + `cargo-zigbuild`（静态 musl，内置 `mimalloc`）
- 打包：OpenWrt / ImmortalWrt apk SDK（apk-tools 3.x，amd64 + arm64 共 3 个包架构），**不编译 Rust**
- 版本号：程序与 WebUI 清单（`/` 与 `/lg/`）均注入 `v1.1.0`

## 安装

```sh
# 先查设备包架构：grep -m1 DISTRIB_ARCH /etc/openwrt_release
scp atomdns-1.1.0-r1-aarch64_cortex-a53-openwrt-25.12.apk root@<router>:/tmp/
ssh root@<router>
apk add --allow-untrusted /tmp/atomdns-1.1.0-r1-aarch64_cortex-a53-openwrt-25.12.apk
```

安装后：DNS 监听 `5335`（UDP/TCP），WebUI `http://<router>:9099/`（可选毛玻璃界面 `/lg/`），
LuCI 入口「服务 → AtomDNS」。

> 从旧版本升级时，`/etc/atomdns/` 位于 apk 保护路径内，原有配置会保留，新默认值会以 `*.apk-new` 形式落地。

## 注意

- 默认 RealIP；没有 FakeIP 上游时不要切回 fakeip。
- WebUI/API 无认证，9099 仅限内网。
- 5353 常被 avahi 占用，因此默认使用 5335。

完整说明见仓库 [README](https://github.com/github-xihe/atomdns-openwrt#readme)。
