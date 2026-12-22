#!/bin/sh
# 组装 OpenWrt 包的源包（二进制 + 默认配置 + procd 脚本），供 OpenWrt SDK 打包。
#
#   ARCH=x86_64 ./build-bundle.sh <atomdns-linux-amd64.tar.gz> <config_rust.zip> [输出目录]
#
# 产出自带架构后缀的 atomdns-openwrt-<version>-<arch>.tar.gz（ARCH 缺省 aarch64），
# 并打印 sha256：把该值当作 PKG_HASH 传给 SDK 的 make，再把文件拷到 SDK 的 dl/ 即可离线编译。
set -eu

BIN_TAR=${1:?需要预编译的 atomdns 二进制 tar.gz（amd64 或 arm64）}
CONF_ZIP=${2:?需要 config_rust.zip}
OUT_DIR=${3:-dist}
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
# 包/发布版本号；CI 传 VERSION=<x.y.z>，本地默认 1.2.1
VERSION=${VERSION:-1.2.1}
case "$VERSION" in
	[0-9]*.[0-9]*.[0-9]*) ;;
	*) echo "VERSION 必须是 x.y.z（当前 '$VERSION'）" >&2; exit 1 ;;
esac
# 目标包架构名，必须与 SDK 的 apk arch 一致：x86_64 / aarch64_cortex-a53 /
# aarch64_generic / aarch64_cortex-a72 / aarch64_cortex-a76 ...
ARCH=${ARCH:-aarch64}
case "$ARCH" in
	''|*[!A-Za-z0-9_+-]*) echo "ARCH 非法（当前 '$ARCH'）" >&2; exit 1 ;;
esac
NAME="atomdns-openwrt-${VERSION}-${ARCH}"

# Windows（Git Bash）下 python 是原生 Windows 程序，不认 MSYS 的 /c/... 路径，
# 需要 cygpath 转成 C:\...；Linux/CI 没有 cygpath，保持原样。
winpath() {
	if command -v cygpath >/dev/null 2>&1; then cygpath -w "$1"; else printf '%s' "$1"; fi
}

TMP=$(mktemp -d)
# Git Bash 的 mktemp 返回 `C:\Users\...\tmp.xxx`，GNU tar 会把开头的 `C:` 当成
# 远程主机（Cannot connect to C:）；转成 /c/... 的 POSIX 形式后所有工具都认。
if command -v cygpath >/dev/null 2>&1; then
	TMP=$(cygpath -u "$TMP")
fi
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/$NAME/config" "$TMP/$NAME/files" "$OUT_DIR"

# 输入文件先复制进临时目录：用户可能传 `C:/...`，而临时目录已是本地可用的路径。
cp "$BIN_TAR" "$TMP/bin.tar.gz"
cp "$CONF_ZIP" "$TMP/config_rust.zip"
tar -xzf "$TMP/bin.tar.gz" -C "$TMP/$NAME" atomdns
chmod 0755 "$TMP/$NAME/atomdns"

# 配置包：README-rust.md 描述的是 Docker/Go 迁移场景，不放进设备配置目录。
command -v unzip >/dev/null 2>&1 || { echo "错误: 需要 unzip 解压配置包" >&2; exit 1; }
unzip -q "$TMP/config_rust.zip" -d "$TMP/conf"
cp -a "$TMP/conf/." "$TMP/$NAME/config/"
rm -f "$TMP/$NAME/config/README-rust.md"
rm -rf "$TMP/$NAME/config/cache" "$TMP/$NAME/config/gen"
mkdir -p "$TMP/$NAME/config/cache" "$TMP/$NAME/config/gen"
: > "$TMP/$NAME/config/cache/.gitkeep"
: > "$TMP/$NAME/config/gen/.gitkeep"

# AtomDNS 直接监听 53（上游官方配置本来就是 :53）；dnsmasq 由 procd 脚本在启动时
# 挪到 5353 只答内网名字，LAN 的 53 由静态 fw4 include 收回本机。这里只做断言，
# 防止上游配置哪天改了默认端口而包里没人发现。
if ! grep -q 'listen: ":53"' "$TMP/$NAME/config/config_custom.yaml"; then
	echo "警告: 配置里没有 listen: \":53\"，请确认上游配置包的默认端口" >&2
else
	grep -n 'listen: ":53"' "$TMP/$NAME/config/config_custom.yaml"
fi

# CI 与本地构建统一由 patch-config.py 注入默认项（realip + switch17=B、国内腾讯 DoH/DoT、
# lan_dns、AdGuard 种子规则与白名单），再由 update-rules.py 拉取最新 SRS 与 AdGuard 规则。
PY=${PYTHON:-}
if [ -z "$PY" ]; then
	for candidate in python3 python; do
		if command -v "$candidate" >/dev/null 2>&1; then PY=$candidate; break; fi
	done
fi
[ -n "$PY" ] || { echo "错误: 需要 python3（或设置 PYTHON=/path/to/python）" >&2; exit 1; }

"$PY" "$(winpath "$HERE/scripts/patch-config.py")" "$(winpath "$TMP/$NAME/config")"

# 断言默认运行模式为 realip，且旧版迁移文件 rule/switch17.txt 同步为 B（RealIP）：
# 若 switch17.txt 仍为 A，首次无 webinfo/settings.json 启动时会被迁移覆写回 fakeip。
if ! awk '
	/^[ \t]*-[ \t]*tag:[ \t]*dns_mode([ \t]*(#.*)?)?$/ { f = 1; next }
	/^[ \t]*-[ \t]*tag:/ { f = 0 }
	f && /^[ \t]*default:[ \t]*realip([ \t]*(#.*)?)?$/ { ok = 1; exit }
	END { exit (ok ? 0 : 1) }
' "$TMP/$NAME/config/sub_config/flags.yaml"; then
	echo "错误: flags.yaml 的 dns_mode 默认值不是 realip（patch-config.py 未生效）" >&2
	exit 1
fi
if [ -f "$TMP/$NAME/config/rule/switch17.txt" ]; then
	SW17=$(tr -d ' \t\r\n' < "$TMP/$NAME/config/rule/switch17.txt")
	if [ "$SW17" != "B" ]; then
		echo "错误: rule/switch17.txt 应为 B（RealIP），实际为 '$SW17'" >&2
		exit 1
	fi
fi
echo "默认运行模式 -> realip（flags.yaml + rule/switch17.txt=B）已校验"

# 默认配置必须自带 lan_dns：procd 脚本把 dnsmasq 挪到 5353 之后，.lan / .local
# 的解析全靠它。上游 config_rust.zip 不含该组与 matcher，由 patch-config.py 补；
# 这里断言补丁真的生效，避免产出一个「新装机器解析不了内网名字」的包。
grep -qF '  - tag: lan_dns' "$TMP/$NAME/config/sub_config/forward_local.yaml" || {
	echo "错误: 默认配置缺少 lan_dns 组（patch-config.py 未生效）" >&2
	exit 1
}
grep -qF 'udp://127.0.0.1:5353' "$TMP/$NAME/config/sub_config/forward_local.yaml" || {
	echo "错误: lan_dns 组没有指向 dnsmasq 的 5353（patch-config.py 未生效）" >&2
	exit 1
}
grep -qF '$lan_dns' "$TMP/$NAME/config/config_custom.yaml" || {
	echo "错误: config_custom.yaml 未把内网域名指给 lan_dns（patch-config.py 未生效）" >&2
	exit 1
}
echo "内网域名 -> lan_dns（dnsmasq 127.0.0.1:5353）已写入默认配置"

if [ "${UPDATE_RULES:-1}" = "1" ]; then
	if ! "$PY" "$(winpath "$HERE/scripts/update-rules.py")" "$(winpath "$TMP/$NAME/config")"; then
		# RULES_STRICT=1 时规则刷新失败必须中止构建，不能被兜底逻辑吞掉退出码。
		if [ "${RULES_STRICT:-0}" = "1" ]; then
			echo "错误: 分流规则在线更新失败（RULES_STRICT=1），中止构建" >&2
			exit 1
		fi
		echo "警告: 分流规则在线更新失败，继续使用随包规则" >&2
	fi
else
	echo "跳过分流规则在线更新（UPDATE_RULES=0）"
fi

# 断言 adguard/config.json 中每个已启用的规则列表都有非空 .rules 文件，
# 避免新装启动时出现 skipping enabled rule / cannot open 警告。
"$PY" - "$(winpath "$TMP/$NAME/config")" <<'PY'
import json, pathlib, sys
cfg = pathlib.Path(sys.argv[1])
manifest = cfg / "adguard" / "config.json"
if manifest.is_file():
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    if isinstance(entries, list):
        missing = []
        for item in entries:
            if isinstance(item, dict) and item.get("enabled") and item.get("id"):
                rules = cfg / "adguard" / f"{item['id']}.rules"
                if not rules.is_file() or rules.stat().st_size == 0:
                    missing.append(f"{item.get('name', item['id'])} ({rules.name})")
        if missing:
            raise SystemExit("错误: 已启用的 AdGuard 规则缺少文件: " + ", ".join(missing))
PY
echo "AdGuard 已启用规则文件已校验"

# 发布版本号写进 WebUI 清单（主界面 + 可选毛玻璃 /lg/ 界面），避免发布新版本时界面仍显示上游版本。
MANIFEST_COUNT=0
for MANIFEST in \
	"$TMP/$NAME/config/ui/main/ui-manifest.json" \
	"$TMP/$NAME/config/ui/lg/ui-manifest.json" \
	"$TMP/$NAME/config/ui/main/bundled-ui/lg/ui-manifest.json"; do
	if [ -f "$MANIFEST" ]; then
		MANIFEST_COUNT=$((MANIFEST_COUNT + 1))
		sed -i 's/"ui_version"[[:space:]]*:[[:space:]]*"[^"]*"/"ui_version": "v'"$VERSION"'"/' "$MANIFEST"
		grep -q "\"ui_version\": \"v$VERSION\"" "$MANIFEST" || {
			echo "错误: $MANIFEST 版本改写失败" >&2
			exit 1
		}
	fi
done
if [ "$MANIFEST_COUNT" -eq 0 ]; then
	echo "警告: 配置包里没有找到 ui-manifest.json，WebUI 版本戳未更新" >&2
fi

cp -a "$HERE/files/." "$TMP/$NAME/files/"
chmod 0755 "$TMP/$NAME/files/atomdns.init" \
	"$TMP/$NAME/files/atomdns-dnsctl" \
	"$TMP/$NAME/files/atomdns-configctl"
chmod 0644 "$TMP/$NAME/files/protected_paths.list"

# LuCI 页面与主程序同一个包：/www 下的 JS 视图 + menu.d + rpcd ACL。
mkdir -p "$TMP/$NAME/luci"
cp -a "$HERE/luci/htdocs" "$TMP/$NAME/luci/htdocs"
cp -a "$HERE/luci/root" "$TMP/$NAME/luci/root"

# 固定 mtime，保证同样的输入得到同样的包（便于核对 PKG_HASH）。
# 用 Python 而不是 find/touch：Windows 下遍历 rule/ 几千个文件时，`-exec {} +`
# 与 xargs 都会因环境块过大报 "environment is too large for exec()"。
"$PY" -c '
import datetime, os, pathlib, sys
stamp = datetime.datetime.strptime(sys.argv[2], "%Y-%m-%d %H:%M:%S")
stamp = stamp.replace(tzinfo=datetime.timezone.utc).timestamp()
root = pathlib.Path(sys.argv[1])
for path in [root, *root.rglob("*")]:
    try:
        os.utime(path, (stamp, stamp), follow_symlinks=False)
    except (OSError, NotImplementedError):
        # Windows 不支持跟随/不跟随符号链接的 utime，退回普通写法
        try:
            os.utime(path, (stamp, stamp))
        except OSError:
            pass
' "$(winpath "$TMP/$NAME")" "2026-11-10 00:00:00"
tar -C "$TMP" --sort=name --owner=0 --group=0 --numeric-owner \
	-czf "$OUT_DIR/$NAME.tar.gz" "$NAME"

echo "==> $OUT_DIR/$NAME.tar.gz"
sha256sum "$OUT_DIR/$NAME.tar.gz"
