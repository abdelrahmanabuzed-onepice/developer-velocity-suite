"""Environment configuration vault generator, secret leak auditor, and crypto token synthesizer."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
from typing import Any, Dict, List, Optional, Tuple

from developer_velocity_suite.tools._privacy import (
    SECRET_VALUE_RE,
    atomic_write_text,
    contains_embedded_secret,
    has_symlink_or_reparse_ancestor,
    read_safe_input_bytes,
    sanitize_url_and_ips,
    validate_safe_output_path,
)

SENSITIVE_KEY_PATTERNS = [
    r"secret",
    r"password",
    r"passwd",
    r"token",
    r"api[_-]?key",
    r"private[_-]?key",
    r"signing[_-]?key",
    r"encryption[_-]?key",
    r"auth",
    r"credentials",
]


def _parse_env_file(path: str) -> List[Tuple[str, str, Optional[str]]]:
    """Parse .env file returning list of (key, value, comment), stripping optional shell 'export ' prefix."""
    items: List[Tuple[str, str, Optional[str]]] = []
    text = read_safe_input_bytes(path, field_name="env_path").decode("utf-8-sig", errors="replace")
    for line in text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if stripped.lower().startswith("export "):
                stripped = stripped[7:].strip()
            if "=" in stripped:
                k, raw_v = stripped.split("=", 1)
                k = k.strip()
                raw_v = raw_v.strip()
                if len(raw_v) >= 2 and raw_v[0] in ("'", '"'):
                    quote_ch = raw_v[0]
                    q_match = re.match(
                        r'^"((?:\\.|[^"\\])*)"' if quote_ch == '"' else r"^'((?:\\.|[^'\\])*)'",
                        raw_v,
                    )
                    if q_match:
                        v = q_match.group(1).replace(f"\\{quote_ch}", quote_ch)
                    else:
                        v = raw_v.strip("'\"")
                else:
                    # Strip unquoted inline ' # comment' while preserving URL fragments (#anchor)
                    v = re.split(r"\s+#", raw_v, maxsplit=1)[0].strip()
                items.append((k, v, None))
    return items


_is_reparse_or_symlink = has_symlink_or_reparse_ancestor


def execute_env_config_generator_vault(
    env_path: Optional[str] = None,
    generate_example_path: Optional[str] = None,
    generate_crypto_token: bool = False,
    token_bytes: int = 32,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Audit environment file for hardcoded secrets and generate sanitized templates."""
    if generate_crypto_token and (
        isinstance(token_bytes, bool) or not isinstance(token_bytes, int) or token_bytes < 16 or token_bytes > 256
    ):
        raise ValueError("token_bytes must be between 16 and 256 bytes for cryptographic security.")

    entries: List[Tuple[str, str, bool]] = []
    suspicious_secrets: List[Dict[str, str]] = []

    if generate_example_path is not None:
        validate_safe_output_path(generate_example_path, field_name="generate_example_path")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")

    if env_path:
        parsed = _parse_env_file(env_path)
        for k, v, _ in parsed:
            is_sensitive_key = any(re.search(pat, k, re.IGNORECASE) for pat in SENSITIVE_KEY_PATTERNS)
            has_secret_val = bool(v and contains_embedded_secret(v))
            is_placeholder = v.lower().startswith(("your_", "change_", "changeme", "placeholder", "dummy", "<", "insert_", "replace_", "example_", "[redacted"))
            is_sensitive = (is_sensitive_key and not is_placeholder and bool(v)) or has_secret_val

            if is_sensitive:
                reason = "value_signature" if has_secret_val else "sensitive_key_name"
                suspicious_secrets.append({
                    "key": k,
                    "sample_length": str(len(v)),
                    "reason": reason,
                })
            entries.append((k, v, is_sensitive_key or has_secret_val))

    if generate_example_path and entries:
        example_lines = [
            "# Auto-generated sanitized environment configuration template",
            "# Copy to .env and configure specific secrets locally.",
            "",
        ]
        for k, v, is_sens in entries:
            if is_sens:
                example_lines.append(f"{k}=your_{k.lower()}_here")
            else:
                example_lines.append(f"{k}={sanitize_url_and_ips(v)}")
        generated_example_content = "\n".join(example_lines) + "\n"

        atomic_write_text(generate_example_path, generated_example_content, encoding="utf-8")

    crypto_key_hex = secrets.token_hex(token_bytes) if generate_crypto_token else None

    result = {
        "status": "success",
        "env_path": sanitize_url_and_ips(env_path) if env_path else None,
        "variables_scanned": len(entries),
        "suspicious_hardcoded_secrets": suspicious_secrets,
        "is_production_safe": len(suspicious_secrets) == 0,
        "example_template_path": sanitize_url_and_ips(generate_example_path) if generate_example_path else None,
        "generated_crypto_token": crypto_key_hex,
    }

    if output_path:
        atomic_write_text(output_path, json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Environment configuration vault generator, secret leak auditor, and crypto token synthesizer."
    )
    parser.add_argument("--env", "-e", help="Path to input .env configuration file")
    parser.add_argument("--example", "-x", help="Path to write generated .env.example template")
    parser.add_argument("--gen-key", "-k", action="store_true", help="Generate secure crypto secret key")
    parser.add_argument("--bytes", "-b", type=int, default=32, help="Byte length for generated key")
    parser.add_argument("--output", "-o", help="Path to write JSON audit report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_env_config_generator_vault(
            env_path=args.env,
            generate_example_path=args.example,
            generate_crypto_token=args.gen_key,
            token_bytes=args.bytes,
            output_path=args.output,
        )
        if res["generated_crypto_token"]:
            print(f"Generated Cryptographic Secret: {res['generated_crypto_token']}")
        if res["env_path"]:
            status_str = "SAFE" if res["is_production_safe"] else f"WARNING: {len(res['suspicious_hardcoded_secrets'])} hardcoded secrets"
            print(f"Audited {res['variables_scanned']} variables in {res['env_path']}: {status_str}")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
