"""Conventional commit parser and structured markdown changelog generator."""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional

from developer_velocity_suite.tools._privacy import (
    atomic_write_text,
    has_control_chars,
    has_symlink_or_reparse_ancestor,
    is_symlink_or_reparse,
    sanitize_url_and_ips,
    validate_safe_output_path,
)

# Standard conventional commit regex
# Format: <type>(<scope>): <subject>
CONVENTIONAL_REGEX = re.compile(
    r"^(?P<type>feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(?:\((?P<scope>[a-zA-Z0-9_\-\.]+)\))?(?P<breaking>!)?:\s+(?P<subject>.+)$"
)

SECTION_MAPPING = {
    "feat": "Features",
    "fix": "Bug Fixes",
    "perf": "Performance Improvements",
    "refactor": "Code Refactoring",
    "docs": "Documentation",
    "test": "Tests",
    "build": "Build System",
    "ci": "Continuous Integration",
    "chore": "Maintenance",
    "revert": "Reverts",
}


def _parse_commits(commit_messages: List[str]) -> Dict[str, List[Dict[str, str]]]:
    """Categorize commit lines by conventional commit types and scrub accidental secrets/IPs."""
    categorized: Dict[str, List[Dict[str, str]]] = {section: [] for section in SECTION_MAPPING.values()}
    categorized["Breaking Changes"] = []

    for msg in commit_messages:
        msg = sanitize_url_and_ips(msg.strip())
        if not msg:
            continue
        match = CONVENTIONAL_REGEX.match(msg)
        if match:
            c_type = match.group("type")
            scope = match.group("scope") or ""
            is_breaking = bool(match.group("breaking"))
            subject = match.group("subject").strip()

            entry = {
                "scope": scope,
                "subject": subject,
                "raw": msg,
            }

            section = SECTION_MAPPING.get(c_type, "Maintenance")
            categorized[section].append(entry)

            if is_breaking or "BREAKING CHANGE" in msg:
                categorized["Breaking Changes"].append(entry)
        else:
            # Fallback uncategorized
            categorized["Maintenance"].append({
                "scope": "",
                "subject": msg,
                "raw": msg,
            })

    return {k: v for k, v in categorized.items() if v}


def execute_semantic_changelog_generator(
    repo_path: Optional[str] = None,
    commit_list: Optional[List[str]] = None,
    version_tag: str = "v1.0.0",
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate Markdown changelog structured by conventional commit categories."""
    if not isinstance(version_tag, str) or not version_tag.strip() or has_control_chars(version_tag):
        raise ValueError("Invalid empty or control-character version_tag.")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")

    commits: List[str] = []

    if commit_list is not None:
        if not isinstance(commit_list, (list, tuple)):
            raise ValueError("commit_list must be a list or tuple of commit message strings.")
        commits = [c for c in commit_list if isinstance(c, str)]
    elif repo_path is not None:
        if not isinstance(repo_path, str) or not repo_path.strip() or has_control_chars(repo_path):
            raise ValueError("Invalid empty or control-character repo_path.")
        if is_symlink_or_reparse(repo_path) or has_symlink_or_reparse_ancestor(repo_path):
            raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse repo_path: {repo_path}"))
        if not os.path.isdir(os.path.join(repo_path, ".git")):
            raise ValueError("Must provide either repo_path with .git or commit_list.")
        cmd = ["git", "log", "-n50", "--pretty=format:%s"]
        try:
            proc = subprocess.run(
                cmd,
                cwd=repo_path,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
                check=True,
            )
            commits = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        except Exception as ex:
            raise RuntimeError(sanitize_url_and_ips(f"Git log failed: {ex}"))
    else:
        raise ValueError("Must provide either repo_path with .git or commit_list.")

    parsed_sections = _parse_commits(commits)

    # Format Markdown
    md_lines = [
        "# Changelog",
        "",
        f"## [{version_tag}]",
        "",
    ]

    # Render Breaking Changes first if any
    if "Breaking Changes" in parsed_sections:
        md_lines.append("### ⚠ BREAKING CHANGES")
        for item in parsed_sections["Breaking Changes"]:
            scope_prefix = f"**{item['scope']}**: " if item["scope"] else ""
            md_lines.append(f"- {scope_prefix}{item['subject']}")
        md_lines.append("")

    for section_title, entries in parsed_sections.items():
        if section_title == "Breaking Changes":
            continue
        md_lines.append(f"### {section_title}")
        for item in entries:
            scope_prefix = f"**{item['scope']}**: " if item["scope"] else ""
            md_lines.append(f"- {scope_prefix}{item['subject']}")
        md_lines.append("")

    changelog_markdown = "\n".join(md_lines)

    if output_path:
        atomic_write_text(output_path, changelog_markdown, encoding="utf-8")

    return {
        "status": "success",
        "version": version_tag,
        "total_commits": len(commits),
        "sections": list(parsed_sections.keys()),
        "changelog_markdown": changelog_markdown,
        "output_path": sanitize_url_and_ips(output_path) if output_path else None,
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Conventional commit parser and structured markdown changelog generator."
    )
    parser.add_argument("--repo", "-r", help="Path to local Git repository")
    parser.add_argument("--version-tag", "-v", default="v1.0.0", help="Release version header")
    parser.add_argument("--output", "-o", help="Path to write CHANGELOG.md")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_semantic_changelog_generator(
            repo_path=args.repo or ".",
            version_tag=args.version_tag,
            output_path=args.output,
        )
        print(f"Generated changelog for {res['version']} ({res['total_commits']} commits):\n")
        print(res["changelog_markdown"])
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
