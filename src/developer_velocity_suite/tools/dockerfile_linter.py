"""Dockerfile static analysis linter auditing root execution, TLS bypasses, and layer hygiene."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from developer_velocity_suite.tools._privacy import (
    SECRET_VALUE_RE,
    atomic_write_text,
    read_safe_input_bytes,
    sanitize_url_and_ips,
    validate_safe_output_path,
)

_IMAGE_SECRET_KEY_RE = re.compile(
    r"(?i)(?:^|\s)(?:[A-Z0-9_]*_)?(?:PASSWORD|PASSWD|SECRET|API_?KEY|PRIVATE_?KEY|TOKEN|AUTH_?KEY)\s*(?:=|\s+)\S+"
)
_PIPE_SHELL_RE = re.compile(
    r"(?i)(?:curl|wget)\b[^\n|]*\|\s*(?:sudo\s+|env\s+|/(?:usr/)?(?:local/)?bin/)?(?:sh|bash|zsh|ash|dash|ksh|pwsh|powershell|python\d*(?:\.\d+)?)\b"
)
_TLS_BYPASS_RE = re.compile(
    r"(?i)(?:pip\d?\b[^\n]*--trusted-host|\bcurl\b[^\n]*(?:\s-k\b|--insecure\b)|\bwget\b[^\n]*--no-check-certificate\b|\bapt-get\b[^\n]*--allow-unauthenticated\b|\bapk\s+add\b[^\n]*--allow-untrusted\b|\bgit\b[^\n]*http\.sslVerify\s*=\s*[\"']?(?:false|0|no)[\"']?\b|\bnpm\b[^\n]*(?:strict-ssl\s*(?:=|\s+)\s*[\"']?false[\"']?\b))"
)
_ENV_TLS_DISABLE_RE = re.compile(
    r"(?i)(?:\b(?:NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*[\"']?0[\"']?|PYTHONHTTPSVERIFY\s*=\s*[\"']?0[\"']?|GIT_SSL_NO_VERIFY\s*=\s*[\"']?(?:1|true|yes)[\"']?|NPM_CONFIG_STRICT_SSL\s*=\s*[\"']?(?:0|false|no)[\"']?|PIP_TRUSTED_HOST\s*=\s*[\"']?\S+[\"']?)|\b(?:SSL_CERT_FILE|REQUESTS_CA_BUNDLE|CURL_CA_BUNDLE)\s*=\s*(?:\"\"|''|(?:\s|$)))"
)
_IMDS_SSRF_RE = re.compile(
    r"(?i)(?:(?<![\d.])(?:169\.254\.169\.254|168\.63\.129\.16|192\.0\.0\.192|100\.100\.100\.200)(?![\d.])|(?:fd00:ec2::254|::ffff:169\.254\.169\.254)|\bmetadata\.(?:google\.internal|azure\.internal|tencentyun\.com)\b)"
)
_CHMOD_WORLD_RE = re.compile(r"(?i)\bchmod\b[^\n]*(?:\b0?777\b|a\+rwx|\b[246][0-7]{3}\b|[ug]*\+s\b)")
_COPY_UNSAFE_CHMOD_RE = re.compile(r"(?i)--chmod\s*=\s*(?:0?777\b|[246][0-7]{3}\b)")
_SENSITIVE_COPY_RE = re.compile(
    r"(?i)(?:^|\s)(?:\.env(?:\.\w+)?|id_(?:rsa|dsa|ecdsa|ed25519)|\.aws[\\/]credentials|\.docker[\\/]config\.json|\.ssh[\\/]|kubeconfig|[^/\s]+\.(?:pem|pfx|p12|p8|jks|key)|\.npmrc|\.pypirc|\.git-credentials|credentials\.json)(?:\s|$)"
)
_RISKY_EXPOSE_PORTS = {"22": "SSH", "23": "Telnet", "2375": "Unencrypted Docker Daemon", "3389": "RDP", "5900": "VNC"}


def _iter_merged_instructions(lines: List[str]) -> List[Tuple[int, str]]:
    """Join Dockerfile line continuations (trailing '\\') while preserving start line numbers."""
    merged: List[Tuple[int, str]] = []
    buf: List[str] = []
    start_line = 1

    for idx, raw in enumerate(lines, 1):
        clean = raw.strip()
        if not buf:
            if not clean or clean.startswith("#"):
                continue
            start_line = idx
        elif clean.startswith("#"):
            continue

        if clean.endswith("\\"):
            buf.append(clean[:-1].rstrip())
        else:
            buf.append(clean)
            merged.append((start_line, " ".join(part for part in buf if part)))
            buf = []

    if buf:
        merged.append((start_line, " ".join(part for part in buf if part)))
    return merged


def _lint_dockerfile_lines(lines: List[str]) -> List[Dict[str, Any]]:
    """Scan Dockerfile instructions for security and optimization anti-patterns."""
    issues: List[Dict[str, Any]] = []

    has_user_instruction = False
    has_healthcheck = False
    last_user: Optional[str] = None

    for idx, clean in _iter_merged_instructions(lines):
        parts = clean.split()
        if not parts:
            continue
        instruction = parts[0].upper()

        if instruction == "FROM":
            has_user_instruction = False
            last_user = None
            image_part = next((tok for tok in parts[1:] if not tok.startswith("--")), "")
            if image_part.lower() != "scratch" and "@" not in image_part and (":" not in image_part or image_part.endswith(":latest")):
                issues.append({
                    "line": idx,
                    "rule": "DL3006",
                    "severity": "WARNING",
                    "message": f"Base image '{image_part}' is unpinned or uses ':latest'. Pin explicit digest or version tag.",
                })

        if instruction == "USER" and len(parts) > 1:
            has_user_instruction = True
            last_user = parts[1].strip().lower()

        if instruction == "HEALTHCHECK":
            has_healthcheck = True

        if instruction == "EXPOSE":
            for token in parts[1:]:
                port_num = token.split("/", 1)[0]
                if port_num in _RISKY_EXPOSE_PORTS:
                    issues.append({
                        "line": idx,
                        "rule": "SEC004",
                        "severity": "WARNING",
                        "message": f"Exposing port {port_num} ({_RISKY_EXPOSE_PORTS[port_num]}) inside container increases attack surface.",
                    })

        if instruction in ("ENV", "ARG"):
            if _IMAGE_SECRET_KEY_RE.search(clean) or SECRET_VALUE_RE.search(clean):
                issues.append({
                    "line": idx,
                    "rule": "SEC001",
                    "severity": "ERROR",
                    "message": f"Potential hardcoded secret in container {instruction} layer; inject at runtime instead.",
                })
            if _ENV_TLS_DISABLE_RE.search(clean):
                issues.append({
                    "line": idx,
                    "rule": "SEC002",
                    "severity": "ERROR",
                    "message": f"TLS verification globally disabled via {instruction}; keep certificate checks enabled.",
                })
            if _IMDS_SSRF_RE.search(clean):
                issues.append({
                    "line": idx,
                    "rule": "SEC006",
                    "severity": "ERROR",
                    "message": f"Cloud metadata/IMDS endpoint detected in {instruction}; remove cloud instance metadata references from build config.",
                })

        if instruction == "RUN":
            if SECRET_VALUE_RE.search(clean) or _IMAGE_SECRET_KEY_RE.search(clean):
                issues.append({
                    "line": idx,
                    "rule": "SEC001",
                    "severity": "ERROR",
                    "message": "Potential hardcoded secret or API token in container RUN layer; mount via BuildKit --mount=type=secret instead.",
                })
            if "apt-get update" in clean and "rm -rf /var/lib/apt/lists" not in clean:
                issues.append({
                    "line": idx,
                    "rule": "DL3009",
                    "severity": "INFO",
                    "message": "apt-get update executed without subsequent cache removal (rm -rf /var/lib/apt/lists/*).",
                })
            if re.search(r"(?i)\bapk\s+add\b", clean) and "--no-cache" not in clean:
                issues.append({
                    "line": idx,
                    "rule": "DL3018",
                    "severity": "INFO",
                    "message": "Use 'apk add --no-cache' to avoid retaining Alpine package cache inside container layers.",
                })
            if re.search(r"\bsudo\b", clean):
                issues.append({
                    "line": idx,
                    "rule": "DL3004",
                    "severity": "ERROR",
                    "message": "Do not use 'sudo' inside container RUN commands.",
                })
            if _PIPE_SHELL_RE.search(clean):
                issues.append({
                    "line": idx,
                    "rule": "DL4006",
                    "severity": "ERROR",
                    "message": "Avoid unverified curl/wget pipe-to-shell execution in container RUN steps.",
                })
            if _TLS_BYPASS_RE.search(clean):
                issues.append({
                    "line": idx,
                    "rule": "SEC002",
                    "severity": "ERROR",
                    "message": "TLS certificate verification bypass detected (--insecure/--trusted-host/--no-check-certificate).",
                })
            if _CHMOD_WORLD_RE.search(clean):
                issues.append({
                    "line": idx,
                    "rule": "SEC003",
                    "severity": "WARNING",
                    "message": "World-writable chmod 777/a+rwx permissions violate least privilege inside container.",
                })
            if _IMDS_SSRF_RE.search(clean):
                issues.append({
                    "line": idx,
                    "rule": "SEC006",
                    "severity": "ERROR",
                    "message": "Cloud metadata/IMDS endpoint accessed in container RUN step (SSRF/credential exposure risk).",
                })

        if instruction == "ADD" and _IMDS_SSRF_RE.search(clean):
            issues.append({
                "line": idx,
                "rule": "SEC006",
                "severity": "ERROR",
                "message": "Cloud metadata/IMDS endpoint referenced in ADD instruction (SSRF risk).",
            })

        if instruction == "ADD" and re.match(r"(?i)^ADD\s+http://", clean):
            issues.append({
                "line": idx,
                "rule": "SEC002",
                "severity": "ERROR",
                "message": "Plaintext HTTP remote ADD instruction lacks transport encryption (use HTTPS or verified checksum).",
            })
        elif instruction == "ADD" and not (
            "://" in clean or any(arch in clean.lower() for arch in (".tar", ".tgz", ".txz", ".tbz"))
        ):
            issues.append({
                "line": idx,
                "rule": "DL3020",
                "severity": "WARNING",
                "message": "Use 'COPY' instead of 'ADD' for local files and directories.",
            })

        if instruction in ("COPY", "ADD") and _SENSITIVE_COPY_RE.search(clean):
            issues.append({
                "line": idx,
                "rule": "SEC005",
                "severity": "ERROR",
                "message": "Sensitive credential/key artifact copied into image layer; mount via secrets at runtime.",
            })
        if instruction in ("COPY", "ADD") and _COPY_UNSAFE_CHMOD_RE.search(clean):
            issues.append({
                "line": idx,
                "rule": "SEC003",
                "severity": "WARNING",
                "message": "Overly permissive or setuid/setgid --chmod mode on COPY/ADD violates container least privilege.",
            })

        if instruction in ("CMD", "ENTRYPOINT"):
            arg_str = clean[len(instruction):].strip()
            if arg_str and not arg_str.startswith("["):
                issues.append({
                    "line": idx,
                    "rule": "DL3025",
                    "severity": "WARNING",
                    "message": f"Use JSON exec form {instruction} [\"...\"] instead of shell form so signals (SIGTERM) propagate cleanly.",
                })

    if not has_user_instruction:
        issues.append({
            "line": len(lines),
            "rule": "DL3002",
            "severity": "WARNING",
            "message": "No non-root USER instruction specified. Container will execute as root by default.",
        })
    elif last_user in ("root", "0", "root:root", "0:0"):
        issues.append({
            "line": len(lines),
            "rule": "DL3002",
            "severity": "WARNING",
            "message": f"Final USER instruction switches back to '{last_user}'; run final stage as non-root.",
        })

    if not has_healthcheck:
        issues.append({
            "line": len(lines),
            "rule": "DL3057",
            "severity": "INFO",
            "message": "No HEALTHCHECK instruction specified for container readiness monitoring.",
        })

    return issues


def execute_dockerfile_linter(
    dockerfile_path: str,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute static linting analysis on a target Dockerfile."""
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")

    lines = read_safe_input_bytes(dockerfile_path, field_name="dockerfile_path").decode(
        "utf-8-sig", errors="replace"
    ).splitlines(keepends=True)

    issues = _lint_dockerfile_lines(lines)

    errors = sum(1 for i in issues if i["severity"] == "ERROR")
    warnings = sum(1 for i in issues if i["severity"] == "WARNING")
    infos = sum(1 for i in issues if i["severity"] == "INFO")

    is_compliant = errors == 0 and warnings == 0

    result = {
        "status": "success",
        "dockerfile_path": sanitize_url_and_ips(dockerfile_path),
        "is_compliant": is_compliant,
        "total_issues": len(issues),
        "errors_count": errors,
        "warnings_count": warnings,
        "info_count": infos,
        "issues": issues,
    }

    if output_path:
        atomic_write_text(output_path, json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Dockerfile static analysis linter auditing root execution, TLS bypasses, and layer hygiene."
    )
    parser.add_argument("--file", "-f", default="Dockerfile", help="Path to Dockerfile")
    parser.add_argument("--output", "-o", help="Path to write JSON lint report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_dockerfile_linter(
            dockerfile_path=args.file,
            output_path=args.output,
        )
        status_str = "PASSED" if res["is_compliant"] else f"FAILED ({res['errors_count']} errors, {res['warnings_count']} warnings)"
        print(f"Dockerfile Lint: {status_str}")
        for iss in res["issues"]:
            print(f"  Line {iss['line']} [{iss['severity']} - {iss['rule']}]: {iss['message']}")
        return 0 if res["errors_count"] == 0 else 1
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
