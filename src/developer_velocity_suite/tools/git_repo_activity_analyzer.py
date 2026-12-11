"""Git repository commit activity, author velocity, and file churn hotspot analyzer."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from typing import Any, Dict, List, Optional

from developer_velocity_suite.tools._privacy import (
    atomic_write_text,
    has_control_chars,
    has_symlink_or_reparse_ancestor,
    sanitize_url_and_ips,
    validate_safe_output_path,
)


def execute_git_repo_activity_analyzer(
    repo_path: str = ".",
    max_commits: int = 200,
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Inspect Git history to extract author activity, commit frequencies, and churn hotspots.

    Args:
        repo_path: Local git repository directory.
        max_commits: Maximum recent commits to analyze.
        output_path: Optional destination to write JSON audit report.

    Returns:
        Structured dictionary summarizing commit curves and file hotspots.
    """
    if isinstance(max_commits, bool) or not isinstance(max_commits, int) or max_commits < 1:
        raise ValueError("max_commits must be a positive integer.")
    if not isinstance(repo_path, str) or not repo_path.strip() or has_control_chars(repo_path):
        raise ValueError("Invalid empty or control-character repo_path.")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")

    repo_path = os.path.abspath(repo_path)
    if has_symlink_or_reparse_ancestor(repo_path):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse repo_path: {repo_path}"))
    git_dir = os.path.join(repo_path, ".git")
    safe_repo = sanitize_url_and_ips(repo_path)
    if not os.path.isdir(git_dir):
        return {
            "status": "not_a_git_repo",
            "repo_path": safe_repo,
            "commits_analyzed": 0,
            "unique_authors_count": 0,
            "top_authors": [],
            "file_churn_hotspots": [],
            "commit_activity_curve": [],
        }

    # Query commit log: author, timestamp, hash
    log_cmd = ["git", "log", f"-n{max_commits}", "--pretty=format:%an||%ad||%h", "--date=short"]
    try:
        proc = subprocess.run(
            log_cmd,
            cwd=repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=True,
        )
        lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    except Exception as ex:
        return {
            "status": "failed",
            "repo_path": safe_repo,
            "error": sanitize_url_and_ips(f"Failed to execute git log: {ex}"),
            "commits_analyzed": 0,
        }

    authors_counter: Counter = Counter()
    dates_counter: Counter = Counter()
    for line in lines:
        parts = line.split("||")
        if len(parts) >= 3:
            author, date_str, _ = parts[0], parts[1], parts[2]
            authors_counter[author] += 1
            dates_counter[date_str] += 1

    # Query file churn (name-only)
    churn_cmd = ["git", "log", f"-n{max_commits}", "--name-only", "--pretty=format:"]
    file_churn_counter: Counter = Counter()
    try:
        proc_churn = subprocess.run(
            churn_cmd,
            cwd=repo_path,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=True,
        )
        for f in proc_churn.stdout.splitlines():
            f_clean = f.strip()
            if f_clean:
                file_churn_counter[f_clean] += 1
    except Exception:
        pass

    top_authors = [{"author": sanitize_url_and_ips(a), "commits": c} for a, c in authors_counter.most_common(10)]
    top_churn = [{"file": sanitize_url_and_ips(f), "modifications": m} for f, m in file_churn_counter.most_common(10)]
    commit_activity_curve = [{"date": d, "commits": c} for d, c in sorted(dates_counter.items())]

    result = {
        "status": "success",
        "repo_path": safe_repo,
        "commits_analyzed": len(lines),
        "unique_authors_count": len(authors_counter),
        "top_authors": top_authors,
        "file_churn_hotspots": top_churn,
        "commit_activity_curve": commit_activity_curve,
    }

    if output_path:
        atomic_write_text(output_path, json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Git repository commit activity, author velocity, and file churn analyzer."
    )
    parser.add_argument("--repo", "-r", default=".", help="Path to local Git repository")
    parser.add_argument("--max-commits", "-m", type=int, default=200, help="Maximum commits to evaluate")
    parser.add_argument("--output", "-o", help="Path to write JSON report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_git_repo_activity_analyzer(
            repo_path=args.repo,
            max_commits=args.max_commits,
            output_path=args.output,
        )
        print(f"Analyzed {res['commits_analyzed']} commits across {res['unique_authors_count']} authors in {res['repo_path']}")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
