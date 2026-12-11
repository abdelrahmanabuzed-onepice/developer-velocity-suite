"""Multi-repository workspace auditor assessing uncommitted changes, branch tracking, and sync health."""

from __future__ import annotations

import argparse
import json
import logging
import os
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

logger = logging.getLogger(__name__)


_is_reparse_or_symlink = has_symlink_or_reparse_ancestor


def _inspect_git_repo(repo_dir: str) -> Dict[str, Any]:
    """Inspect local git status, active branch, dirty worktree, and sanitized remote URL."""
    try:
        b_res = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=True,
        )
        branch = b_res.stdout.strip() or "HEAD (detached)"

        s_res = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=True,
        )
        status_lines = [l.strip() for l in s_res.stdout.splitlines() if l.strip()]

        staged = sum(1 for l in status_lines if l and l[0] in "MADRC")
        unstaged = sum(1 for l in status_lines if len(l) > 1 and l[1] in "MD")
        untracked = sum(1 for l in status_lines if l.startswith("??"))
        is_clean = len(status_lines) == 0

        r_res = subprocess.run(
            ["git", "config", "--get", "remote.origin.url"],
            cwd=repo_dir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        raw_remote = r_res.stdout.strip() if r_res.returncode == 0 else "None"
        remote_url = sanitize_url_and_ips(raw_remote)

        ahead = 0
        behind = 0
        if branch != "HEAD (detached)":
            try:
                rev_res = subprocess.run(
                    ["git", "rev-list", "--left-right", "--count", f"{branch}...@{{upstream}}"],
                    cwd=repo_dir,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=10,
                    check=True,
                )
                parts = rev_res.stdout.strip().split()
                if len(parts) >= 2:
                    ahead = int(parts[0])
                    behind = int(parts[1])
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                logger.debug("No upstream tracking count for %s: %s", repo_dir, exc)

        safe_path = sanitize_url_and_ips(repo_dir)
        return {
            "name": os.path.basename(repo_dir),
            "path": safe_path,
            "sanitized_path": safe_path,
            "branch": branch,
            "remote": remote_url,
            "is_clean": is_clean,
            "staged_count": staged,
            "unstaged_count": unstaged,
            "untracked_count": untracked,
            "ahead_of_remote": ahead,
            "behind_remote": behind,
            "status": "clean" if is_clean else "dirty",
        }
    except Exception as ex:
        return {
            "name": os.path.basename(repo_dir),
            "path": sanitize_url_and_ips(repo_dir),
            "status": "error",
            "error": sanitize_url_and_ips(str(ex)),
        }


def execute_repo_health_dashboard(
    workspace_dir: str = ".",
    output_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Scan multi-repository workspace directory and compile health status overview.

    Args:
        workspace_dir: Root directory containing Git repositories.
        output_path: Optional destination to write JSON health dashboard report.

    Returns:
        Structured dictionary summarizing health across all discovered repositories.
    """
    if not isinstance(workspace_dir, str) or not workspace_dir.strip() or has_control_chars(workspace_dir):
        raise ValueError("Invalid empty or control-character workspace_dir.")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")
    workspace_dir = os.path.abspath(workspace_dir)
    if _is_reparse_or_symlink(workspace_dir):
        raise ValueError(sanitize_url_and_ips(f"Refusing symlink/reparse workspace_dir: {workspace_dir}"))
    discovered_repos: List[str] = []

    # Check if workspace itself is a git repo
    if os.path.isdir(os.path.join(workspace_dir, ".git")):
        discovered_repos.append(workspace_dir)
    else:
        # Check subdirectories using closed scandir context manager
        try:
            with os.scandir(workspace_dir) as entries:
                for entry in entries:
                    if (
                        entry.is_dir(follow_symlinks=False)
                        and not _is_reparse_or_symlink(entry.path)
                        and os.path.isdir(os.path.join(entry.path, ".git"))
                    ):
                        discovered_repos.append(entry.path)
            discovered_repos.sort()
        except Exception as ex:
            raise RuntimeError(sanitize_url_and_ips(f"Failed to scan workspace directory {workspace_dir}: {ex}"))

    repo_audits = [_inspect_git_repo(r) for r in discovered_repos]

    clean_count = sum(1 for r in repo_audits if r.get("is_clean"))
    dirty_count = len(repo_audits) - clean_count

    result = {
        "status": "success",
        "workspace_dir": sanitize_url_and_ips(workspace_dir),
        "total_repositories": len(repo_audits),
        "clean_repositories": clean_count,
        "dirty_repositories": dirty_count,
        "repositories": repo_audits,
    }

    if output_path:
        atomic_write_text(output_path, json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Multi-repository workspace auditor assessing uncommitted changes and branch tracking."
    )
    parser.add_argument("--workspace", "-w", default=".", help="Root directory containing Git repositories")
    parser.add_argument("--output", "-o", help="Path to write JSON dashboard report")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_repo_health_dashboard(
            workspace_dir=args.workspace,
            output_path=args.output,
        )
        print(f"Workspace Health: {res['total_repositories']} repos discovered ({res['clean_repositories']} clean, {res['dirty_repositories']} dirty)")
        for r in res["repositories"]:
            dirty_str = "CLEAN" if r.get("is_clean") else "DIRTY"
            print(f"  [{dirty_str}] {r['name']} ({r.get('branch', 'unknown')})")
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {sanitize_url_and_ips(str(exc))}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
