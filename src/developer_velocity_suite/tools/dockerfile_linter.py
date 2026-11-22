"""Dockerfile static analysis linter auditing root execution, tag pinning, and layer efficiency."""

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional


def _lint_dockerfile_lines(lines: List[str]) -> List[Dict[str, Any]]:
    """Scan Dockerfile instructions for security and optimization anti-patterns."""
    issues: List[Dict[str, Any]] = []

    has_user_instruction = False
    run_apt_without_clean = False
    latest_tag_found = False

    for idx, line in enumerate(lines, 1):
        clean = line.strip()
        if not clean or clean.startswith("#"):
            continue

        instruction = clean.split()[0].upper()

        # Check FROM tag pinning
        if instruction == "FROM":
            image_part = clean.split()[1] if len(clean.split()) > 1 else ""
            if ":" not in image_part or image_part.endswith(":latest"):
                issues.append({
                    "line": idx,
                    "rule": "DL3006",
                    "severity": "WARNING",
                    "message": f"Base image '{image_part}' is unpinned or uses ':latest'. Pin explicit digest or version tag.",
                })

        # Check USER instruction
        if instruction == "USER":
            has_user_instruction = True

        # Check apt-get update without cleaning
        if instruction == "RUN":
            if "apt-get update" in clean and "rm -rf /var/lib/apt/lists" not in clean:
                issues.append({
                    "line": idx,
                    "rule": "DL3009",
                    "severity": "INFO",
                    "message": "apt-get update executed without subsequent cache removal (rm -rf /var/lib/apt/lists/*).",
                })
            if "sudo" in clean:
                issues.append({
                    "line": idx,
                    "rule": "DL3004",
                    "severity": "ERROR",
                    "message": "Do not use 'sudo' inside container RUN commands.",
                })

        # Check ADD instead of COPY for local files
        if instruction == "ADD" and not ("://" in clean or ".tar" in clean):
            issues.append({
                "line": idx,
                "rule": "DL3020",
                "severity": "WARNING",
                "message": "Use 'COPY' instead of 'ADD' for local files and directories.",
            })

    if not has_user_instruction:
        issues.append({
            "line": len(lines),
            "rule": "DL3002",
            "severity": "WARNING",
            "message": "No non-root USER instruction specified. Container will execute as root by default.",
        })

    return issues


def execute_dockerfile_linter(
    dockerfile_path: str,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Execute static linting analysis on a target Dockerfile.

    Args:
        dockerfile_path: Path to target Dockerfile.
        output_path: Optional destination to write JSON lint report.

    Returns:
        Structured dictionary listing detected violations and overall health grade.
    """
    if not os.path.isfile(dockerfile_path):
        raise FileNotFoundError(f"Dockerfile not found: {dockerfile_path}")

    with open(dockerfile_path, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    issues = _lint_dockerfile_lines(lines)

    errors = sum(1 for i in issues if i["severity"] == "ERROR")
    warnings = sum(1 for i in issues if i["severity"] == "WARNING")
    infos = sum(1 for i in issues if i["severity"] == "INFO")

    is_compliant = errors == 0 and warnings == 0

    result = {
        "status": "success",
        "dockerfile_path": dockerfile_path,
        "is_compliant": is_compliant,
        "total_issues": len(issues),
        "errors_count": errors,
        "warnings_count": warnings,
        "info_count": infos,
        "issues": issues,
    }

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, mode="w", encoding="utf-8") as out_f:
            json.dump(result, out_f, indent=2)

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Dockerfile static analysis linter auditing root execution, tag pinning, and layer efficiency."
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
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
