"""Semantic Versioning (SemVer 2.0.0) revision bumper for project configuration manifests."""

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

from developer_velocity_suite.tools._privacy import (
    atomic_write_text,
    has_control_chars,
    has_symlink_or_reparse_ancestor,
    read_safe_input_bytes,
    sanitize_url_and_ips,
    validate_safe_output_path,
)

SEMVER_REGEX = re.compile(
    r"^(?P<major>0|[1-9]\d*)\.(?P<minor>0|[1-9]\d*)\.(?P<patch>0|[1-9]\d*)(?:-(?P<prerelease>[0-9A-Za-z.-]+))?(?:\+(?P<build>[0-9A-Za-z.-]+))?$"
)


def _bump_version(current: str, part: str) -> str:
    """Increment major, minor, or patch component of a semantic version string."""
    match = SEMVER_REGEX.match(current.strip())
    if not match:
        raise ValueError(f"Invalid SemVer string: '{current}'")

    major = int(match.group("major"))
    minor = int(match.group("minor"))
    patch = int(match.group("patch"))

    if part == "major":
        return f"{major + 1}.0.0"
    elif part == "minor":
        return f"{major}.{minor + 1}.0"
    elif part == "patch":
        return f"{major}.{minor}.{patch + 1}"
    else:
        raise ValueError(f"Unknown version component: '{part}'. Choose 'major', 'minor', or 'patch'.")


def execute_semantic_version_bumper(
    current_version: Optional[str] = None,
    file_path: Optional[str] = None,
    bump_type: str = "patch",
    apply_update: bool = False,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Calculate and optionally rewrite bumped semantic versions in configuration manifests.

    Args:
        current_version: Direct SemVer string.
        file_path: Path to file containing version (e.g. pyproject.toml, package.json).
        bump_type: Increment target ('major', 'minor', 'patch').
        apply_update: Write the new version directly back to the target file.
        output_path: Optional destination to write JSON result.

    Returns:
        Structured dictionary reporting previous and updated version numbers.
    """
    if not isinstance(bump_type, str) or has_control_chars(bump_type):
        raise ValueError("Invalid bump_type.")
    if current_version is not None and (not isinstance(current_version, str) or has_control_chars(current_version)):
        raise ValueError("Invalid current_version.")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")

    version_found = current_version
    file_content = ""

    if file_path is not None:
        if not isinstance(file_path, str) or not file_path.strip() or has_control_chars(file_path):
            raise ValueError("Invalid empty or control-character file_path.")
        if has_symlink_or_reparse_ancestor(file_path):
            raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse file_path: {file_path}"))
        if not current_version and not os.path.isfile(file_path):
            raise FileNotFoundError(sanitize_url_and_ips(f"Manifest file not found: {file_path}"))

    if file_path and os.path.isfile(file_path):
        file_content = read_safe_input_bytes(file_path, field_name="file_path").decode("utf-8-sig")

        match = re.search(
            r'(?<![A-Za-z0-9_.-])(?:version\s*=\s*|["\']version["\']\s*:\s*)["\']([0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?)["\']',
            file_content,
        )
        if match:
            version_found = match.group(1).strip()

    if not version_found:
        raise ValueError("Could not determine current version. Provide current_version or valid file_path.")

    new_version = _bump_version(version_found, bump_type)

    updated_file = False
    if apply_update and file_path and file_content:
        # Match standalone version field with boundary guard (ignoring minversion / python_version)
        pattern = re.compile(
            r'(?<![A-Za-z0-9_.-])((?:version\s*=\s*|["\']version["\']\s*:\s*)["\'])' + re.escape(version_found) + r'(["\'])'
        )
        new_content = pattern.sub(r"\g<1>" + new_version + r"\g<2>", file_content, count=1)
        atomic_write_text(file_path, new_content, encoding="utf-8", newline="")
        updated_file = True

    result = {
        "status": "success",
        "bump_type": bump_type,
        "previous_version": version_found,
        "new_version": new_version,
        "file_updated": updated_file,
        "file_path": sanitize_url_and_ips(file_path) if file_path else None,
    }

    if output_path:
        atomic_write_text(output_path, json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Semantic Versioning (SemVer 2.0.0) revision bumper for project manifests."
    )
    parser.add_argument("--version", "-v", help="Current semantic version string")
    parser.add_argument("--file", "-f", help="Path to manifest file (e.g. pyproject.toml)")
    parser.add_argument(
        "--bump",
        "-b",
        choices=["major", "minor", "patch"],
        default="patch",
        help="SemVer revision part to increment",
    )
    parser.add_argument("--write", "-w", action="store_true", help="Apply version update directly to file")
    parser.add_argument("--output", "-o", help="Path to write JSON result")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_semantic_version_bumper(
            current_version=args.version,
            file_path=args.file,
            bump_type=args.bump,
            apply_update=args.write,
            output_path=args.output,
        )
        print(f"SemVer {res['bump_type'].upper()} bump: {res['previous_version']} -> {res['new_version']} (File updated: {res['file_updated']})")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
