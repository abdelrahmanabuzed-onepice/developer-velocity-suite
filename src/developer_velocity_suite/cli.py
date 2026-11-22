import sys
from pathlib import Path
_s = str(Path(__file__).resolve().parent.parent)
if _s not in sys.path:
    sys.path.insert(0, _s)

"""Unified Command Line Interface dispatcher for Developer Velocity Suite."""

import argparse
import sys
from typing import List, Optional

from developer_velocity_suite.tools.git_repo_activity_analyzer import build_parser as parse_git, main as main_git
from developer_velocity_suite.tools.env_config_generator_vault import build_parser as parse_env, main as main_env
from developer_velocity_suite.tools.semantic_changelog_generator import build_parser as parse_change, main as main_change
from developer_velocity_suite.tools.code_complexity_analyzer import build_parser as parse_comp, main as main_comp
from developer_velocity_suite.tools.license_header_auditor import build_parser as parse_lic, main as main_lic
from developer_velocity_suite.tools.dockerfile_linter import build_parser as parse_dock, main as main_dock
from developer_velocity_suite.tools.cron_expression_explainer import build_parser as parse_cron, main as main_cron
from developer_velocity_suite.tools.semantic_version_bumper import build_parser as parse_semver, main as main_semver
from developer_velocity_suite.tools.api_mock_server import build_parser as parse_mock, main as main_mock
from developer_velocity_suite.tools.repo_health_dashboard import build_parser as parse_dash, main as main_dash


def build_parser() -> argparse.ArgumentParser:
    """Build unified multi-command argument parser."""
    parser = argparse.ArgumentParser(
        prog="devvelocity-cli",
        description="Developer Velocity Suite: Engineering CLI productivity toolkit.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available developer velocity subcommands")

    subparsers.add_parser("git-activity", parents=[parse_git()], add_help=False, help="Analyze commit activity and churn hotspots")
    subparsers.add_parser("env-vault", parents=[parse_env()], add_help=False, help="Audit secrets and generate .env templates")
    subparsers.add_parser("changelog", parents=[parse_change()], add_help=False, help="Generate conventional commit CHANGELOG.md")
    subparsers.add_parser("complexity", parents=[parse_comp()], add_help=False, help="Analyze SLOC and cyclomatic complexity")
    subparsers.add_parser("license-audit", parents=[parse_lic()], add_help=False, help="Audit and inject copyright license headers")
    subparsers.add_parser("lint-dockerfile", parents=[parse_dock()], add_help=False, help="Lint Dockerfiles for security and layer efficiency")
    subparsers.add_parser("explain-cron", parents=[parse_cron()], add_help=False, help="Validate and explain cron expressions")
    subparsers.add_parser("bump-version", parents=[parse_semver()], add_help=False, help="Bump SemVer versions in manifest files")
    subparsers.add_parser("mock-api", parents=[parse_mock()], add_help=False, help="Start lightweight JSON API mock server")
    subparsers.add_parser("dashboard", parents=[parse_dash()], add_help=False, help="Audit workspace multi-repo Git health")

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Unified CLI dispatch routine."""
    if argv is None:
        argv = sys.argv[1:]

    parser = build_parser()
    if not argv or argv[0] in ("-h", "--help"):
        parser.print_help()
        return 0

    command_map = {
        "git-activity": main_git,
        "env-vault": main_env,
        "changelog": main_change,
        "complexity": main_comp,
        "license-audit": main_lic,
        "lint-dockerfile": main_dock,
        "explain-cron": main_cron,
        "bump-version": main_semver,
        "mock-api": main_mock,
        "dashboard": main_dash,
    }

    subcommand = argv[0]
    if subcommand in command_map:
        return command_map[subcommand](argv[1:])

    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
