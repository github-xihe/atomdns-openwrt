#!/usr/bin/env python3
"""Refresh the bundled sing-box rule sets (srs/*.srs) from their descriptor URLs.

Every srs/*.json ships one or more descriptors like:

    {"name": "geosite_cn", "type": "geositecn", "files": "srs/geosite-cn.srs",
     "url": "https://.../cn.srs", "enabled": true, ...}

This script downloads each enabled URL, validates the SRS payload, atomically
replaces the file when the content changed, and updates last_updated. Downloads
are fail-soft: a failed rule keeps the bundled file and only logs a warning, so
a flaky upstream never blocks a release (set RULES_STRICT=1 to fail instead).

A build record is written to webinfo/rules-updated.json.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone

USER_AGENT = "atomdns-openwrt-builder/1.0"
MIN_SRS_BYTES = 1024
# 单个规则集合的体积上限：避免描述文件指向异常大响应把构建机内存打满。
MAX_SRS_BYTES = int(os.environ.get("RULES_MAX_BYTES", 32 * 1024 * 1024))
# 可选的下载域名白名单（逗号分隔，空=不启用；统一小写比较）。
ALLOW_HOSTS = [
    h.strip().lower()
    for h in os.environ.get("RULES_ALLOW_HOSTS", "").split(",")
    if h.strip()
]


def write_text(path: pathlib.Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def build_timestamp() -> str:
    """Respect SOURCE_DATE_EPOCH when set for reproducible builds."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch:
        try:
            return datetime.fromtimestamp(int(epoch), timezone.utc).isoformat(
                timespec="seconds"
            )
        except ValueError:
            pass
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def validate_url(url: str, *, context: str = "") -> str:
    parsed = urllib.parse.urlsplit(str(url))
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"{context}不支持的协议 {parsed.scheme!r}（只允许 http/https）")
    host = (parsed.hostname or "").lower()
    allowed = {h.strip().lower() for h in ALLOW_HOSTS if h.strip()}
    if allowed and host not in allowed:
        raise ValueError(f"{context}host {host!r} 不在 RULES_ALLOW_HOSTS 白名单里")
    return str(url)


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Validate every redirect hop before urllib opens the target connection."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        validate_url(resolved, context="重定向目标 ")
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def fetch(url: str) -> bytes:
    validate_url(url)
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener.open(request, timeout=60) as response:
        validate_url(response.geturl(), context="重定向后的 ")
        data = response.read(MAX_SRS_BYTES + 1)
    if len(data) > MAX_SRS_BYTES:
        raise ValueError(f"响应超过体积上限 {MAX_SRS_BYTES} 字节")
    return data


def refresh_adguard(config: pathlib.Path, records: list[dict]) -> int:
    """Refresh enabled AdGuard filter lists declared in adguard/config.json."""
    adguard_dir = (config / "adguard").resolve()
    manifest = adguard_dir / "config.json"
    if not manifest.is_file():
        return 0

    warnings = 0
    try:
        entries = json.loads(manifest.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - report and keep going
        print(f"WARN adguard/config.json: {exc}", file=sys.stderr)
        return 1
    if not isinstance(entries, list):
        return 0

    dirty = False
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("enabled"):
            continue
        url = entry.get("url")
        rule_id = str(entry.get("id") or "").strip()
        if not url or not rule_id:
            continue
        if not re.fullmatch(r"[A-Za-z0-9._-]+", rule_id):
            print(f"WARN adguard/config.json: unsafe id {rule_id!r}", file=sys.stderr)
            warnings += 1
            continue

        target = (adguard_dir / f"{rule_id}.rules").resolve()
        try:
            target.relative_to(adguard_dir)
        except ValueError:
            print(f"WARN adguard/config.json: unsafe path {rule_id}", file=sys.stderr)
            warnings += 1
            continue

        name = str(entry.get("name") or rule_id)
        try:
            raw = fetch(str(url))
            text = raw.decode("utf-8")
        except Exception as exc:  # noqa: BLE001 - fail soft
            print(f"WARN adguard/{name}: download failed: {exc}", file=sys.stderr)
            warnings += 1
            continue

        head = text.lstrip()[:64].lower()
        if head.startswith(("<!doctype", "<html")):
            print(f"WARN adguard/{name}: unexpected HTML response", file=sys.stderr)
            warnings += 1
            continue

        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        if normalized and not normalized.endswith("\n"):
            normalized += "\n"
        rule_count = sum(
            1
            for line in normalized.splitlines()
            if line.strip() and not line.lstrip().startswith(("!", "#"))
        )
        if rule_count == 0:
            print(f"WARN adguard/{name}: empty rule list", file=sys.stderr)
            warnings += 1
            continue

        data = normalized.encode("utf-8")
        old = target.read_bytes() if target.exists() else b""
        changed = sha256(old) != sha256(data)
        if changed:
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + ".tmp")
            temporary.write_bytes(data)
            os.replace(temporary, target)
            entry["rule_count"] = rule_count
            entry["last_updated"] = build_timestamp()
            dirty = True
        elif entry.get("rule_count") != rule_count:
            entry["rule_count"] = rule_count
            dirty = True

        records.append(
            {
                "name": f"adguard:{name}",
                "url": str(url),
                "file": f"adguard/{target.name}",
                "bytes": len(data),
                "sha256": sha256(data),
                "changed": changed,
                "host": urllib.parse.urlsplit(str(url)).hostname or "",
            }
        )
        print(
            f"rules: {'updated  ' if changed else 'unchanged'} adguard:{name} "
            f"{len(data)} bytes ({rule_count} rules) sha256={sha256(data)[:12]}"
        )

    if dirty:
        write_text(
            manifest,
            json.dumps(entries, indent=2, ensure_ascii=False) + "\n",
        )
    return warnings


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: update-rules.py <config-dir>", file=sys.stderr)
        return 2
    config = pathlib.Path(sys.argv[1]).resolve()
    srs_dir = config / "srs"
    if not srs_dir.is_dir():
        print(f"no srs directory in {config}", file=sys.stderr)
        return 2

    records: list[dict] = []
    warnings = 0

    for descriptor in sorted(srs_dir.glob("*.json")):
        if descriptor.name == "rules-updated.json":
            continue
        try:
            entries = json.loads(descriptor.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001 - report and keep going
            print(f"WARN {descriptor.name}: {exc}", file=sys.stderr)
            warnings += 1
            continue
        if not isinstance(entries, list):
            continue

        dirty = False
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            url = entry.get("url")
            rel = entry.get("files")
            if not entry.get("enabled", True) or not url or not rel:
                continue

            target = (config / rel).resolve()
            try:
                target.relative_to(config)
            except ValueError:
                print(f"WARN {descriptor.name}: unsafe path {rel}", file=sys.stderr)
                warnings += 1
                continue

            name = entry.get("name") or target.name
            try:
                data = fetch(str(url))
            except Exception as exc:  # noqa: BLE001 - fail soft
                print(f"WARN {name}: download failed: {exc}", file=sys.stderr)
                warnings += 1
                continue

            if len(data) < MIN_SRS_BYTES or data[:3] != b"SRS":
                print(
                    f"WARN {name}: invalid SRS payload ({len(data)} bytes)",
                    file=sys.stderr,
                )
                warnings += 1
                continue

            old = target.read_bytes() if target.exists() else b""
            changed = sha256(old) != sha256(data)
            if changed:
                target.parent.mkdir(parents=True, exist_ok=True)
                temporary = target.with_name(target.name + ".tmp")
                temporary.write_bytes(data)
                os.replace(temporary, target)
                entry["last_updated"] = build_timestamp()
                dirty = True

            records.append(
                {
                    "name": name,
                    "url": str(url),
                    "file": rel,
                    "bytes": len(data),
                    "sha256": sha256(data),
                    "changed": changed,
                    "host": urllib.parse.urlsplit(str(url)).hostname or "",
                }
            )
            print(
                f"rules: {'updated  ' if changed else 'unchanged'} {name} "
                f"{len(data)} bytes sha256={sha256(data)[:12]}"
            )

        if dirty:
            write_text(
                descriptor,
                json.dumps(entries, indent=2, ensure_ascii=False) + "\n",
            )

    warnings += refresh_adguard(config, records)

    record = {
        "updated_at": build_timestamp(),
        "sources": records,
        "warnings": warnings,
    }
    webinfo = config / "webinfo"
    webinfo.mkdir(parents=True, exist_ok=True)
    write_text(
        webinfo / "rules-updated.json",
        json.dumps(record, indent=2, ensure_ascii=False) + "\n",
    )

    hosts = sorted({r["host"] for r in records if r["host"]})
    print(f"rules: {len(records)} checked, {warnings} warning(s)")
    print(f"rules: 下载来源 {', '.join(hosts) if hosts else '（无）'}")
    if not ALLOW_HOSTS:
        print("rules: 未启用域名白名单（可设 RULES_ALLOW_HOSTS=host1,host2）")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary and records:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("### 分流规则更新\n\n")
            fh.write(f"- 检查 {len(records)} 项，警告 {warnings} 项\n")
            fh.write(f"- 来源：{', '.join(hosts)}\n\n")
            fh.write("| 规则 | 大小 | sha256 | 是否变化 |\n| --- | --- | --- | --- |\n")
            for r in records:
                fh.write(
                    f"| {r['name']} | {r['bytes']} B | `{r['sha256'][:12]}` |"
                    f" {'是' if r['changed'] else '否'} |\n"
                )
    if warnings and os.environ.get("RULES_STRICT") == "1":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
