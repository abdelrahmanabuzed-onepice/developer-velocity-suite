"""License header auditor and copyright notice compliance enforcement tool."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional

from developer_velocity_suite.tools._privacy import sanitize_url_and_ips

_SKIP_DIRS = {"__pycache__", ".git", "venv", ".venv", ".pytest_cache", "build", "dist", "node_modules"}

SUPPORTED_EXTENSIONS = {
    ".py": "#",
    ".sh": "#",
    ".js": "//",
    ".ts": "//",
    ".rs": "//",
    ".go": "//",
    ".c": "//",
    ".cpp": "//",
    ".java": "//",
}


def _has_license_header(content: str) -> bool:
    """Check if header lines contain copyright or license indicators."""
    top_lines = content.splitlines()[:15]
    top_text = " ".join(top_lines).lower()
    return "copyright" in top_text or "license" in top_text or "spdx-license-identifier" in top_text


def execute_license_header_auditor(
    target_path: str,
    license_text: Optional[str] = None,
    apply_fix: bool = False,
    author: str = "Abdelrahman Abouzed",
    year: int = 2026,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Audit repository source files for missing copyright license headers.

    Args:
        target_path: Path to file or directory of source code.
        license_text: Custom license header template.
        apply_fix: Inject missing header directly into affected files.
        author: Copyright holder name.
        year: Copyright publication year.
        output_path: Optional destination to write JSON audit report.

    Returns:
        Structured dictionary listing compliant and non-compliant files.
    """
    target_path = os.path.abspath(target_path)
    files_to_check: List[str] = []

    if os.path.isfile(target_path):
        files_to_check.append(target_path)
    elif os.path.isdir(target_path):
        for root, dirs, filenames in os.walk(target_path):
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
            for f in filenames:
                ext = os.path.splitext(f)[1].lower()
                if ext in SUPPORTED_EXTENSIONS:
                    files_to_check.append(os.path.join(root, f))
    else:
        raise FileNotFoundError(f"Target not found: {target_path}")

    compliant_files: List[str] = []
    missing_files: List[str] = []
    fixed_files: List[str] = []

    for f_path in files_to_check:
        with open(f_path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()

        if _has_license_header(content):
            compliant_files.append(f_path)
        else:
            missing_files.append(f_path)
            if apply_fix:
                ext = os.path.splitext(f_path)[1].lower()
                comment_prefix = SUPPORTED_EXTENSIONS.get(ext, "#")
                default_notice = (
                    f"{comment_prefix} Copyright (c) {year} {author}. All rights reserved.\n"
                    f"{comment_prefix} SPDX-License-Identifier: MIT\n\n"
                )
                header_to_inject = license_text or default_notice
                lines = content.splitlines(keepends=True)
                insert_idx = 0
                if lines and lines[0].startswith("#!"):
                    insert_idx = 1
                if insert_idx < len(lines) and "coding" in lines[insert_idx] and lines[insert_idx].lstrip().startswith("#"):
                    insert_idx += 1
                prefix = "".join(lines[:insert_idx])
                suffix = "".join(lines[insert_idx:])
                new_content = prefix + header_to_inject + suffix
                with open(f_path, "w", encoding="utf-8") as out_f:
                    out_f.write(new_content)
                fixed_files.append(sanitize_url_and_ips(f_path))

    result = {
        "status": "success",
        "target_path": sanitize_url_and_ips(target_path),
        "total_files_audited": len(files_to_check),
        "compliant_count": len(compliant_files),
        "missing_header_count": len(missing_files),
        "fixed_count": len(fixed_files),
        "applied_fixes": apply_fix,
        "missing_files": [sanitize_url_and_ips(p) for p in missing_files],
        "fixed_files": fixed_files,
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2, ensure_ascii=False)

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="License header auditor and copyright notice compliance enforcement tool."
    )
    parser.add_argument("--target", "-t", default=".", help="Source file or directory path")
    parser.add_argument("--fix", "-f", action="store_true", help="Automatically inject missing license headers")
    parser.add_argument("--author", "-a", default="Abdelrahman Abouzed", help="Copyright holder name")
    parser.add_argument("--year", "-y", type=int, default=2026, help="Copyright notice year")
    parser.add_argument("--output", "-o", help="Path to write JSON audit report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_license_header_auditor(
            target_path=args.target,
            apply_fix=args.fix,
            author=args.author,
            year=args.year,
            output_path=args.output,
        )
        print(f"Audited {res['total_files_audited']} files: {res['compliant_count']} compliant, {res['missing_header_count']} missing headers (fixed: {res['fixed_count']})")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
