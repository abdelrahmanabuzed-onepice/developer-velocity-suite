"""Environment configuration vault generator, secret leak auditor, and crypto token synthesizer."""

import argparse
import json
import os
import re
import secrets
import sys
from typing import Any, Dict, List, Optional, Tuple

SENSITIVE_KEY_PATTERNS = [
    r"secret",
    r"password",
    r"token",
    r"api[_-]?key",
    r"private[_-]?key",
    r"auth",
    r"credentials",
]


def _parse_env_file(path: str) -> List[Tuple[str, str, Optional[str]]]:
    """Parse .env file returning list of (key, value, comment)."""
    items = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if "=" in stripped:
                k, v = stripped.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                items.append((k, v, None))
    return items


def execute_env_config_generator_vault(
    env_path: Optional[str] = None,
    generate_example_path: Optional[str] = None,
    generate_crypto_token: bool = False,
    token_bytes: int = 32,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Audit environment file for hardcoded secrets and generate sanitized templates.

    Args:
        env_path: Path to source .env file.
        generate_example_path: Destination path for generated .env.example.
        generate_crypto_token: Generate secure random secret keys.
        token_bytes: Number of bytes for generated crypto key.
        output_path: Optional destination to write JSON audit report.

    Returns:
        Structured dictionary reporting secret findings and generated templates.
    """
    entries = []
    suspicious_secrets: List[Dict[str, str]] = []

    if env_path and os.path.isfile(env_path):
        parsed = _parse_env_file(env_path)
        for k, v, _ in parsed:
            is_sensitive = any(re.search(pat, k, re.IGNORECASE) for pat in SENSITIVE_KEY_PATTERNS)
            if is_sensitive and v and not v.startswith(("your_", "change_", "<", "insert_")):
                suspicious_secrets.append({"key": k, "sample_length": str(len(v))})
            entries.append((k, v, is_sensitive))

    generated_example_content = ""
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
                example_lines.append(f"{k}={v}")
        generated_example_content = "\n".join(example_lines) + "\n"

        os.makedirs(os.path.dirname(os.path.abspath(generate_example_path)) or ".", exist_ok=True)
        with open(generate_example_path, "w", encoding="utf-8") as out_f:
            out_f.write(generated_example_content)

    crypto_key_hex = secrets.token_hex(token_bytes) if generate_crypto_token else None

    result = {
        "status": "success",
        "env_path": env_path,
        "variables_scanned": len(entries),
        "suspicious_hardcoded_secrets": suspicious_secrets,
        "is_production_safe": len(suspicious_secrets) == 0,
        "example_template_path": generate_example_path,
        "generated_crypto_token": crypto_key_hex,
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2)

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
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
