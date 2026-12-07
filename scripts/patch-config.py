#!/usr/bin/env python3
"""Apply this repository's default customizations to an extracted AtomDNS config.

Idempotent. Used by build-bundle.sh so CI and local builds ship the same defaults:

1. domestic upstream group gets Tencent DoH + DoT (119.29.29.29) and concurrent=4;
2. a `lan_dns` upstream group pointing at dnsmasq on 127.0.0.1:5353 is added when
   upstream's config_rust.zip does not ship one, and sequence_6666 gets a matcher
   that sends .lan / .local / .home.arpa / .arpa to it — otherwise a fresh install
   cannot resolve LAN names once the procd script moves dnsmasq off :53;
3. the extra direct-DoH domains from config-extra/whitelist.txt are appended to
   rule/whitelist.txt (whitelist -> direct, domestic DNS group).
"""
from __future__ import annotations

import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
EXTRA_WHITELIST = HERE.parent / "config-extra" / "whitelist.txt"

DNSMASQ_LAN = "udp://127.0.0.1:5353"

TENCENT = [
    ("腾讯DOH", "https://doh.pub/dns-query", "119.29.29.29"),
    ("腾讯DOT", "tls://dot.pub", "119.29.29.29"),
]

# Upstream ships neither the group nor the matcher; both are inserted verbatim when
# missing. Kept in sync with the config the maintainer runs on the router.
LAN_GROUP = """
# 内网域名专用上游：atomdns-dnsctl 把 dnsmasq 挪到 127.0.0.1:5353，只有它知道
# DHCP 租约与静态主机名，所以 .lan / .local / .home.arpa 必须问它。
  - tag: lan_dns
    type: aliapi
    args:
      concurrent: 1
      upstreams:
        - tag: dnsmasq
          addr: "udp://127.0.0.1:5353"
"""

LAN_MATCHER = """      - matches: qname domain:lan domain:local domain:home.arpa domain:arpa   #内网域名：直通 dnsmasq（租约与静态主机名只有它知道）
        exec:
          - $lan_dns
          - exit
"""

# 文件头的流程总览（可选补充，锚点变动时静默跳过，不影响功能）。
LAN_OVERVIEW_ANCHOR = "#   1. rewrite 重写（rule/rewrite.txt）"
LAN_OVERVIEW_LINE = (
    "#   0. 内网域名（.lan/.local/.home.arpa/.arpa）  直通 dnsmasq（127.0.0.1:5353）\n"
)


def write_text(path: pathlib.Path, text: str) -> None:
    """Write UTF-8 with LF endings.

    `Path.write_text` follows the platform newline (CRLF on Windows), which would
    make a local build ship configs that differ byte-wise from the CI ones.
    """
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def patch_domestic(config: pathlib.Path) -> list[str]:
    path = config / "sub_config" / "forward_local.yaml"
    text = path.read_text(encoding="utf-8")
    notes: list[str] = []

    if "tag: 腾讯DOH" not in text:
        marker = '          dial_addr: "223.5.5.5"\n'
        if marker not in text:
            raise SystemExit(f"{path}: 找不到 阿里DOH 的 dial_addr 行")
        block = "".join(
            f'        - tag: {tag}\n          addr: "{addr}"\n          dial_addr: "{dial}"\n'
            for tag, addr, dial in TENCENT
        )
        text = text.replace(marker, marker + block, 1)
        notes.append("国内组 +腾讯DOH +腾讯DOT")

    start = text.find("  - tag: domestic")
    if start < 0:
        raise SystemExit(f"{path}: 找不到 domestic 组")
    end = text.find("\n  - tag:", start + 1)
    if end < 0:
        end = len(text)
    head, body = text[:start], text[start:end]
    marker = "      concurrent:"
    pos = body.find(marker)
    if pos < 0:
        raise SystemExit(f"{path}: domestic 组没有 concurrent")
    line_end = body.find("\n", pos)
    if line_end < 0:
        line_end = len(body)
    old_line = body[pos:line_end]
    if not old_line.startswith("      concurrent: 4"):
        body = body[:pos] + "      concurrent: 4" + old_line[len("      concurrent: 2"):] + body[line_end:]
        notes.append("国内组 concurrent=4")
    write_text(path, head + body + text[end:])
    return notes


def ensure_lan_group(path: pathlib.Path) -> list[str]:
    """Make sure forward_local.yaml defines `lan_dns` -> dnsmasq on 5353."""
    text = path.read_text(encoding="utf-8")
    start = text.find("  - tag: lan_dns")
    if start < 0:
        write_text(path, text.rstrip("\n") + "\n" + LAN_GROUP)
        return [f"lan_dns 组新增（dnsmasq {DNSMASQ_LAN}）"]

    end = text.find("\n  - tag:", start + 1)
    if end < 0:
        end = len(text)
    block = text[start:end]
    if DNSMASQ_LAN in block:
        return []
    fixed, count = re.subn(r'addr:\s*"udp://[^"]+"',
                           f'addr: "{DNSMASQ_LAN}"', block, count=1)
    if count != 1:
        raise SystemExit(f"{path}: lan_dns 组里找不到 udp:// 的 addr 行")
    write_text(path, text[:start] + fixed + text[end:])
    return [f"lan_dns -> {DNSMASQ_LAN}"]


def ensure_lan_matcher(path: pathlib.Path) -> list[str]:
    """Make sure sequence_6666 sends LAN names to $lan_dns before anything else."""
    text = path.read_text(encoding="utf-8")
    if "$lan_dns" in text:
        return []

    seq = re.search(r"^  - tag: sequence_6666\b.*$", text, re.M)
    if not seq:
        raise SystemExit(
            f"{path}: 找不到 sequence_6666，无法把内网域名指给 lan_dns"
            "（上游主流程改名了？）"
        )
    block_end = text.find("\n  - tag:", seq.end())
    if block_end < 0:
        block_end = len(text)
    args = text.find("\n    args:\n", seq.end(), block_end)
    if args < 0:
        raise SystemExit(f"{path}: sequence_6666 没有块状 args:，无法插入 lan_dns matcher")
    at = args + len("\n    args:\n")
    text = text[:at] + LAN_MATCHER + text[at:]

    anchor = text.find(LAN_OVERVIEW_ANCHOR)
    if anchor >= 0:
        text = text[:anchor] + LAN_OVERVIEW_LINE + text[anchor:]

    write_text(path, text)
    return ["sequence_6666 +内网域名 matcher"]


def patch_lan_dns(config: pathlib.Path) -> list[str]:
    """LAN names must keep resolving after dnsmasq moves to 127.0.0.1:5353."""
    notes = ensure_lan_group(config / "sub_config" / "forward_local.yaml")
    notes += ensure_lan_matcher(config / "config_custom.yaml")
    return notes


def patch_whitelist(config: pathlib.Path) -> list[str]:
    target = config / "rule" / "whitelist.txt"
    text = target.read_text(encoding="utf-8") if target.exists() else ""
    seen = {line.strip() for line in text.splitlines() if line.strip()}
    added: list[str] = []
    for line in EXTRA_WHITELIST.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and line not in seen:
            seen.add(line)
            added.append(line)
    if added:
        if text and not text.endswith("\n"):
            text += "\n"
        write_text(target, text + "\n".join(added) + "\n")
    return added


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch-config.py <config-dir>", file=sys.stderr)
        return 2
    config = pathlib.Path(sys.argv[1])
    if not (config / "sub_config" / "forward_local.yaml").is_file():
        print(f"not an AtomDNS config dir: {config}", file=sys.stderr)
        return 2

    notes = patch_domestic(config)
    notes += patch_lan_dns(config)
    added = patch_whitelist(config)

    for note in notes:
        print(f"defaults: {note}")
    if added:
        print(f"defaults: whitelist +{len(added)} 条（{', '.join(added)}）")
    if not notes and not added:
        print("defaults: 已是目标状态")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
