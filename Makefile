# AtomDNS for OpenWrt (apk / apk-tools 3, OpenWrt main & ImmortalWrt SNAPSHOT)
#
# 本包不编译 Rust：CI 用官方 rustup 工具链（aarch64-unknown-linux-musl +
# cargo-zigbuild）编出静态二进制，OpenWrt SDK 只负责把「二进制 + 默认配置 +
# procd 脚本 + LuCI 页面」打成一个 apk。
#
# 用法（详见 README.md）：
#   VERSION=1.2.0 ./build-bundle.sh atomdns-linux-arm64.tar.gz config_rust.zip dist
#   cp dist/atomdns-openwrt-1.2.0-aarch64.tar.gz <sdk>/dl/
#   cp Makefile <sdk>/package/atomdns/Makefile
#   cd <sdk> && make ATOMDNS_VERSION=1.2.0 package/atomdns/compile V=s

include $(TOPDIR)/rules.mk

PKG_NAME:=atomdns
# 包版本；CI 用 ATOMDNS_VERSION=<x.y.z> 传发布 tag（必须与 build-bundle.sh 的
# VERSION 一致，否则 CI 的 apk version 断言会失败），本地默认 1.2.0。
PKG_VERSION:=$(if $(ATOMDNS_VERSION),$(ATOMDNS_VERSION),1.2.0)
PKG_RELEASE:=1

PKG_LICENSE:=GPL-3.0-only
PKG_MAINTAINER:=jasonxtt <https://github.com/jasonxtt/atomdns>

# 目标包架构后缀，也是 apk 的 arch（x86_64 / aarch64_cortex-a53 / aarch64_generic /
# aarch64_cortex-a72 / aarch64_cortex-a76）。CI 用
#   make ATOMDNS_ARCH=<arch> ATOMDNS_VERSION=<x.y.z> PKG_HASH=<该源包的 sha256> package/atomdns/compile
# 覆盖（ATOMDNS_VERSION 必须与 build-bundle.sh 的 VERSION 一致）；本地默认 aarch64。
ATOMDNS_ARCH?=aarch64

# 预编译包：由 build-bundle.sh 生成。CI 会在打包时把真实 sha256 通过 PKG_HASH 传入；
# 本地构建也要先跑 build-bundle.sh 并同步这个值。
PKG_SOURCE:=atomdns-openwrt-$(PKG_VERSION)-$(ATOMDNS_ARCH).tar.gz
PKG_SOURCE_URL:=https://github.com/github-xihe/atomdns-openwrt/releases/download/v$(PKG_VERSION)
PKG_HASH:=0000000000000000000000000000000000000000000000000000000000000000
PKG_BUILD_DIR:=$(BUILD_DIR)/atomdns-openwrt-$(PKG_VERSION)-$(ATOMDNS_ARCH)

include $(INCLUDE_DIR)/package.mk

define Package/atomdns
  SECTION:=net
  CATEGORY:=Network
  SUBMENU:=DNS
  TITLE:=MosDNS-compatible DNS splitter and cache (Rust, static)
  URL:=https://github.com/jasonxtt/atomdns
  # DoH / DoT 上游与在线规则下载要走系统根证书（rustls-native-certs）。
  DEPENDS:=+ca-bundle
endef

define Package/atomdns/description
 AtomDNS is a pure-Rust reimplementation of MosDNS with a WebUI, dedicated
 routing groups, route learning, online rule subscriptions and query audit.
 This package ships the upstream static musl binary, a ready-to-run
 configuration rooted at /etc/atomdns and the LuCI overview page
 (Services -> AtomDNS, JavaScript view). Starting the service takes over DNS
 for the LAN directly (AtomDNS listens on :53, dnsmasq moves to :5353 for
 DHCP names, LAN :53 is pulled back by a static fw4 include); stopping it
 restores the original dnsmasq settings and removes the takeover rules.
endef

define Build/Compile
endef

define Package/atomdns/install
	$(INSTALL_DIR) $(1)/usr/bin
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/atomdns $(1)/usr/bin/atomdns
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/atomdns.init $(1)/etc/init.d/atomdns
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/atomdns-dnsctl $(1)/usr/bin/atomdns-dnsctl
	$(INSTALL_BIN) $(PKG_BUILD_DIR)/files/atomdns-configctl $(1)/usr/bin/atomdns-configctl
	$(INSTALL_DIR) $(1)/etc/apk/protected_paths.d
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/files/protected_paths.list $(1)/etc/apk/protected_paths.d/atomdns.list
	$(INSTALL_DIR) $(1)/etc/atomdns
	$(CP) $(PKG_BUILD_DIR)/config/. $(1)/etc/atomdns/
	$(INSTALL_DIR) $(1)/etc/atomdns/cache $(1)/etc/atomdns/gen
	# 同一个包内置 LuCI 页面（纯 JS 视图，无 Lua CBI）
	$(INSTALL_DIR) $(1)/www/luci-static/resources/view/atomdns
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/luci/htdocs/luci-static/resources/view/atomdns/overview.js \
		$(1)/www/luci-static/resources/view/atomdns/overview.js
	$(INSTALL_DIR) $(1)/usr/share/luci/menu.d
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/luci/root/usr/share/luci/menu.d/luci-app-atomdns.json \
		$(1)/usr/share/luci/menu.d/luci-app-atomdns.json
	$(INSTALL_DIR) $(1)/usr/share/rpcd/acl.d
	$(INSTALL_DATA) $(PKG_BUILD_DIR)/luci/root/usr/share/rpcd/acl.d/luci-app-atomdns.json \
		$(1)/usr/share/rpcd/acl.d/luci-app-atomdns.json
endef

define Package/atomdns/conffiles
/etc/atomdns/config_custom.yaml
/etc/atomdns/sub_config/settings.yaml
/etc/atomdns/sub_config/flags.yaml
endef

define Package/atomdns/postinst
#!/bin/sh
[ -n "$${IPKG_INSTROOT}" ] && exit 0
# 从 1.1.0 及以前升级时，先清掉旧版的动态 nft 表、relay 接管标记与旧开机自启软链
/usr/bin/atomdns-dnsctl cleanup >/dev/null 2>&1
rm -f /etc/rc.d/S99atomdns /etc/rc.d/*atomdns-recover
/etc/init.d/atomdns enable
/etc/init.d/atomdns restart
# 新装的 menu.d / acl.d 需要清缓存并让 rpcd 重新加载 ACL
rm -rf /tmp/luci-modulecache /tmp/luci-indexcache*
/etc/init.d/rpcd restart 2>/dev/null
echo "atomdns: 已启动并接管 DNS（AtomDNS 直接监听 :53，dnsmasq 移到 :5353 只答内网名字）"
echo "atomdns: WebUI http://<router>:9099/，LuCI 页面在「服务 → AtomDNS」"
echo "atomdns: 停止服务会把 dnsmasq 还回 :53 并删除 /etc/nftables.d/20-dns-hijack.nft"
# 升级时 /etc/atomdns/ 属 apk 保护路径，旧文件不会被新包覆盖：从 1.2.0 及更早
# 升上来的配置可能仍缺 lan_dns 组（上游 config_rust.zip 本来就没有），这里只提示。
if grep -q 'tag: domestic' /etc/atomdns/sub_config/forward_local.yaml 2>/dev/null && ! grep -q 'tag: lan_dns' /etc/atomdns/sub_config/forward_local.yaml 2>/dev/null; then
	echo "atomdns: 警告：现有 forward_local.yaml 缺少 lan_dns 组，.lan / .local 可能解析失败"
	echo "atomdns: 新版默认配置已自带该组（udp://127.0.0.1:5353），可对照 /etc/atomdns/ 下对应的 *.apk-new 合并"
fi
exit 0
endef

define Package/atomdns/prerm
#!/bin/sh
[ -n "$${IPKG_INSTROOT}" ] && exit 0
/etc/init.d/atomdns stop
/usr/bin/atomdns-dnsctl restore >/dev/null 2>&1
/etc/init.d/atomdns disable
exit 0
endef

$(eval $(call BuildPackage,atomdns))
