"""License header auditor and copyright notice compliance enforcement tool."""

from __future__ import annotations

import argparse
import json
import os
import stat
import sys
from typing import Any, Dict, List, Optional

from developer_velocity_suite.tools._privacy import (
    _MAX_DEV_FILE_BYTES,
    atomic_write_text,
    has_control_chars,
    has_symlink_or_reparse_ancestor,
    read_safe_input_bytes,
    sanitize_url_and_ips,
    validate_safe_output_path,
)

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


_is_reparse_or_symlink = has_symlink_or_reparse_ancestor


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
    if not isinstance(target_path, str) or not target_path.strip() or has_control_chars(target_path):
        raise ValueError("Invalid empty or control-character target_path.")
    if not isinstance(author, str) or has_control_chars(author):
        raise ValueError("Invalid author string.")
    if isinstance(year, bool) or not isinstance(year, int):
        raise ValueError("year must be an integer.")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")
    target_path = os.path.abspath(target_path)
    if _is_reparse_or_symlink(target_path):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse target_path: {target_path}"))
    files_to_check: List[str] = []

    if os.path.isfile(target_path):
        st = os.lstat(target_path)
        st_mode = getattr(st, "st_mode", 0)
        if st_mode and not stat.S_ISREG(st_mode):
            raise ValueError(sanitize_url_and_ips(f"Refusing non-regular target_path: {target_path}"))
        if getattr(st, "st_size", 0) > _MAX_DEV_FILE_BYTES:
            raise ValueError(sanitize_url_and_ips(f"Target file exceeds maximum allowed size: {target_path}"))
        files_to_check.append(target_path)
    elif os.path.isdir(target_path):
        for root, dirs, filenames in os.walk(target_path, followlinks=False):
            dirs[:] = [
                d for d in sorted(dirs)
                if d not in _SKIP_DIRS and not _is_reparse_or_symlink(os.path.join(root, d))
            ]
            for f in sorted(filenames):
                fpath = os.path.join(root, f)
                ext = os.path.splitext(f)[1].lower()
                if ext not in SUPPORTED_EXTENSIONS or _is_reparse_or_symlink(fpath):
                    continue
                try:
                    st = os.lstat(fpath)
                except OSError:
                    continue
                st_mode = getattr(st, "st_mode", 0)
                if (not st_mode or stat.S_ISREG(st_mode)) and getattr(st, "st_size", 0) <= _MAX_DEV_FILE_BYTES:
                    files_to_check.append(fpath)
    else:
        raise FileNotFoundError(sanitize_url_and_ips(f"Target not found: {target_path}"))

    compliant_files: List[str] = []
    missing_files: List[str] = []
    fixed_files: List[str] = []

    for f_path in files_to_check:
        content = read_safe_input_bytes(f_path, field_name="target_path").decode("utf-8-sig", errors="replace")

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
                atomic_write_text(f_path, new_content, encoding="utf-8", newline="")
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
        atomic_write_text(output_path, json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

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
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
