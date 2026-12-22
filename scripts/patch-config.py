#!/usr/bin/env python3
"""Apply this repository's default customizations to an extracted AtomDNS config.

Idempotent. Used by build-bundle.sh so CI and local builds ship the same defaults:

1. default DNS mode is set to `realip` in sub_config/flags.yaml AND legacy
   rule/switch17.txt is updated to `B` (realip) — otherwise AtomDNS's first-boot
   switch migration overrides flags.yaml back to fakeip when webinfo/settings.json
   does not yet exist;
2. domestic upstream group gets Tencent DoH + DoT (119.29.29.29) and concurrent=4;
3. a `lan_dns` upstream group pointing at dnsmasq on 127.0.0.1:5353 is added when
   upstream's config_rust.zip does not ship one, and sequence_6666 gets a matcher
   that sends .lan / .local / .home.arpa / .arpa to it — otherwise a fresh install
   cannot resolve LAN names once the procd script moves dnsmasq off :53;
4. missing enabled AdGuard rule files (e.g. httpdns) are seeded from
   config-extra/adguard/ so offline builds and first boot have zero missing-file
   warnings before update-rules.py refreshes them online;
5. the extra direct-DoH domains from config-extra/whitelist.txt are appended to
   rule/whitelist.txt (whitelist -> direct, domestic DNS group).
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
EXTRA_DIR = HERE.parent / "config-extra"
EXTRA_WHITELIST = EXTRA_DIR / "whitelist.txt"
EXTRA_ADGUARD = EXTRA_DIR / "adguard"

DNS_MODE = "realip"
SWITCH17_REALIP = "B"
DNSMASQ_LAN = "udp://127.0.0.1:5353"
DOMESTIC_CONCURRENT = 4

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


def tag_line_re(tag: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?m)^([ \t]*)-[ \t]*tag:[ \t]*{re.escape(tag)}[ \t]*(?:#.*)?$"
    )


def indent_of(line: str) -> str:
    return line[: len(line) - len(line.lstrip(" \t"))]


def find_block_end(lines: list[str], start: int, indent: str) -> int:
    """Return the index right after the list item starting at `lines[start]`.

    A list item ends at the first non-blank, non-comment line indented no deeper
    than the item itself (the next sibling tag). Comments at the item's indent
    are treated as trailing notes for the previous item, so the insertion point
    stays before them.
    """
    j = start + 1
    while j < len(lines):
        raw = lines[j].rstrip("\r\n")
        if raw.strip() == "":
            j += 1
            continue
        if raw.lstrip().startswith("#"):
            break
        if len(indent_of(raw)) <= len(indent):
            break
        j += 1
    return j


def find_tag_block(text: str, tag: str) -> tuple[int, int] | None:
    """Locate `[start, end)` span of a `- tag: <tag>` block by indentation."""
    start_m = tag_line_re(tag).search(text)
    if start_m is None:
        return None
    start = start_m.start()
    base_indent = len(start_m.group(1))
    end = len(text)
    for nxt in re.finditer(r"(?m)^([ \t]*)-[ \t]*tag:", text[start_m.end():]):
        if len(nxt.group(1)) <= base_indent:
            end = start_m.end() + nxt.start()
            break
    return start, end


def patch_domestic(config: pathlib.Path) -> list[str]:
    path = config / "sub_config" / "forward_local.yaml"
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    notes: list[str] = []

    # 每条腾讯上游单独判重，按 阿里DOH 块缩进插入，不依赖单一 dial_addr 文本锚点。
    missing = [
        (tag, addr, dial)
        for tag, addr, dial in TENCENT
        if not tag_line_re(tag).search(text)
    ]
    if missing:
        anchor = None
        for idx, line in enumerate(lines):
            if re.match(
                r"^[ \t]*-[ \t]*tag:[ \t]*阿里DOH[ \t]*(?:#.*)?$",
                line.rstrip("\r\n"),
            ):
                anchor = idx
                break
        if anchor is None:
            raise SystemExit(f"{path}: 找不到 阿里DOH 上游块，无法注入腾讯 DoH/DoT")
        indent = indent_of(lines[anchor].rstrip("\r\n"))
        insert_at = find_block_end(lines, anchor, indent)
        entries = [
            f'{indent}- tag: {tag}\n{indent}  addr: "{addr}"\n{indent}  dial_addr: "{dial}"\n'
            for tag, addr, dial in missing
        ]
        if insert_at > 0 and not lines[insert_at - 1].endswith("\n"):
            lines[insert_at - 1] += "\n"
        lines[insert_at:insert_at] = entries
        text = "".join(lines)
        notes.append("国内组 " + " ".join(f"+{tag}" for tag, _, _ in missing))

    span = find_tag_block(text, "domestic")
    if span is None:
        raise SystemExit(f"{path}: 找不到 domestic 组")
    start, end = span
    head, body = text[:start], text[start:end]

    # 用正则替换数字，避免定长切片在并发数为两位数时截断错位。
    pattern = re.compile(r"(?m)^([ \t]*concurrent:[ \t]*)([0-9]+)([ \t]*(?:#.*)?)$")
    match = pattern.search(body)
    if match is None:
        raise SystemExit(f"{path}: domestic 组没有找到 concurrent 数字行")
    if int(match.group(2)) != DOMESTIC_CONCURRENT:
        body = pattern.sub(
            lambda m: f"{m.group(1)}{DOMESTIC_CONCURRENT}{m.group(3)}",
            body,
            count=1,
        )
        notes.append(f"国内组 concurrent={DOMESTIC_CONCURRENT}")
    write_text(path, head + body + text[end:])
    return notes


def ensure_lan_group(path: pathlib.Path) -> list[str]:
    """Make sure forward_local.yaml defines `lan_dns` -> dnsmasq on 5353."""
    text = path.read_text(encoding="utf-8")
    span = find_tag_block(text, "lan_dns")
    if span is None:
        write_text(path, text.rstrip("\n") + "\n" + LAN_GROUP)
        return [f"lan_dns 组新增（dnsmasq {DNSMASQ_LAN}）"]

    start, end = span
    block = text[start:end]
    if DNSMASQ_LAN in block:
        return []
    fixed, count = re.subn(
        r'addr:\s*"udp://[^"]+"',
        f'addr: "{DNSMASQ_LAN}"',
        block,
        count=1,
    )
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


def patch_dns_mode(config: pathlib.Path) -> list[str]:
    """Set default DNS mode to realip in both flags.yaml and legacy rule/switch17.txt.

    AtomDNS performs a one-time legacy switch migration when webinfo/settings.json
    has no `flags` section: rule/switch17.txt = A forces fakeip, B means realip.
    Keeping switch17.txt in sync ensures fresh installs boot cleanly into realip
    with zero legacy-override warnings.
    """
    notes: list[str] = []
    flags_path = config / "sub_config" / "flags.yaml"
    if not flags_path.is_file():
        raise SystemExit(f"{flags_path}: 找不到 flags.yaml，无法设置默认 dns_mode")
    text = flags_path.read_text(encoding="utf-8")
    span = find_tag_block(text, "dns_mode")
    if span is None:
        raise SystemExit(f"{flags_path}: 找不到 dns_mode feature_flag")
    start, end = span
    head, body = text[:start], text[start:end]
    pattern = re.compile(
        r"(?m)^([ \t]*default:[ \t]*)([A-Za-z0-9_]+)([ \t]*(?:#.*)?)$"
    )
    match = pattern.search(body)
    if match is None:
        raise SystemExit(f"{flags_path}: dns_mode 块里找不到 default 字段")
    if match.group(2) != DNS_MODE:
        body = pattern.sub(
            lambda m: f"{m.group(1)}{DNS_MODE}{m.group(3)}",
            body,
            count=1,
        )
        write_text(flags_path, head + body + text[end:])
        notes.append(f"dns_mode 默认值 -> {DNS_MODE}")

    switch17 = config / "rule" / "switch17.txt"
    if switch17.is_file():
        cur = switch17.read_text(encoding="utf-8").strip()
        if cur != SWITCH17_REALIP:
            write_text(switch17, f"{SWITCH17_REALIP}\n")
            notes.append(f"rule/switch17.txt {cur or '(空)'} -> {SWITCH17_REALIP} ({DNS_MODE})")
    return notes


def patch_adguard_seed(config: pathlib.Path) -> list[str]:
    """Seed missing enabled AdGuard rule files from config-extra/adguard/."""
    manifest = config / "adguard" / "config.json"
    if not manifest.is_file():
        return []
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        return []
    adguard_dir = (config / "adguard").resolve()
    notes: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("enabled"):
            continue
        rule_id = str(entry.get("id") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]+", rule_id):
            continue
        target = (adguard_dir / f"{rule_id}.rules").resolve()
        try:
            target.relative_to(adguard_dir)
        except ValueError:
            continue
        if target.is_file() and target.stat().st_size > 0:
            continue
        seed = EXTRA_ADGUARD / f"{rule_id}.rules"
        if seed.is_file():
            content = seed.read_text(encoding="utf-8").replace("\r\n", "\n")
            if content and not content.endswith("\n"):
                content += "\n"
            write_text(target, content)
            name = entry.get("name") or rule_id
            notes.append(f"adguard 种子补齐 {name} ({target.name})")
    return notes


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch-config.py <config-dir>", file=sys.stderr)
        return 2
    config = pathlib.Path(sys.argv[1])
    if not (config / "sub_config" / "forward_local.yaml").is_file():
        print(f"not an AtomDNS config dir: {config}", file=sys.stderr)
        return 2

    notes = patch_dns_mode(config)
    notes += patch_domestic(config)
    notes += patch_lan_dns(config)
    notes += patch_adguard_seed(config)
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
