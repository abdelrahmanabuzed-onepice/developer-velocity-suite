"""Conventional commit parser and structured markdown changelog generator."""

import argparse
import json
import os
import re
import subprocess
import sys
from typing import Any, Dict, List, Optional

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
    """Categorize commit lines by conventional commit types."""
    categorized: Dict[str, List[Dict[str, str]]] = {section: [] for section in SECTION_MAPPING.values()}
    categorized["Breaking Changes"] = []

    for msg in commit_messages:
        msg = msg.strip()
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
    """Generate Markdown changelog structured by conventional commit categories.

    Args:
        repo_path: Path to git repository to extract recent commits from.
        commit_list: Explicit list of commit messages.
        version_tag: Version header tag (e.g. 'v1.0.0').
        output_path: Optional destination file for CHANGELOG.md.

    Returns:
        Structured dictionary summarizing parsed commits and generated changelog markdown.
    """
    commits: List[str] = []

    if commit_list:
        commits = commit_list
    elif repo_path and os.path.isdir(os.path.join(repo_path, ".git")):
        cmd = ["git", "log", "-n50", "--pretty=format:%s"]
        try:
            proc = subprocess.run(cmd, cwd=repo_path, capture_output=True, text=True, check=True)
            commits = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
        except Exception as ex:
            raise RuntimeError(f"Git log failed: {ex}")
    else:
        raise ValueError("Must provide either repo_path with .git or commit_list.")

    parsed_sections = _parse_commits(commits)

    # Format Markdown
    md_lines = [
        f"# Changelog",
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
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as out_f:
            out_f.write(changelog_markdown)

    return {
        "status": "success",
        "version": version_tag,
        "total_commits": len(commits),
        "sections": list(parsed_sections.keys()),
        "changelog_markdown": changelog_markdown,
        "output_path": output_path,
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
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
