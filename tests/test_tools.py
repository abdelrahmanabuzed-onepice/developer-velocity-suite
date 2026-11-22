"""Unit tests for all 10 developer velocity suite tools."""

import json
import os
import sys
import tempfile
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from developer_velocity_suite.tools.git_repo_activity_analyzer import execute_git_repo_activity_analyzer
from developer_velocity_suite.tools.env_config_generator_vault import execute_env_config_generator_vault
from developer_velocity_suite.tools.semantic_changelog_generator import execute_semantic_changelog_generator
from developer_velocity_suite.tools.code_complexity_analyzer import execute_code_complexity_analyzer
from developer_velocity_suite.tools.license_header_auditor import execute_license_header_auditor
from developer_velocity_suite.tools.dockerfile_linter import execute_dockerfile_linter
from developer_velocity_suite.tools.cron_expression_explainer import execute_cron_expression_explainer
from developer_velocity_suite.tools.semantic_version_bumper import execute_semantic_version_bumper
from developer_velocity_suite.tools.api_mock_server import execute_api_mock_server
from developer_velocity_suite.tools.repo_health_dashboard import execute_repo_health_dashboard


def test_tool_01_git_activity(tmp_path):
    # Test on a temporary git repo
    repo_dir = tmp_path / "test_repo"
    repo_dir.mkdir()
    os.system(f"git -C \"{repo_dir}\" init -b main && git -C \"{repo_dir}\" config user.name Test && git -C \"{repo_dir}\" config user.email test@test.com")
    dummy = repo_dir / "file.txt"
    dummy.write_text("initial commit", encoding="utf-8")
    os.system(f"git -C \"{repo_dir}\" add . && git -C \"{repo_dir}\" commit -m \"feat: initial\"")

    res = execute_git_repo_activity_analyzer(repo_path=str(repo_dir))
    assert res["status"] == "success"
    assert res["commits_analyzed"] >= 1


def test_tool_02_env_vault(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("PORT=8080\nDB_PASSWORD=SuperSecretPass123!\nAPI_KEY=abcdef1234567890\n", encoding="utf-8")
    ex_file = tmp_path / ".env.example"

    res = execute_env_config_generator_vault(
        env_path=str(env_file),
        generate_example_path=str(ex_file),
        generate_crypto_token=True,
    )
    assert res["status"] == "success"
    assert res["variables_scanned"] == 3
    assert len(res["suspicious_hardcoded_secrets"]) >= 1
    assert res["generated_crypto_token"] is not None
    assert os.path.isfile(str(ex_file))


def test_tool_03_changelog():
    sample_commits = [
        "feat(auth): add OAuth2 token revocation endpoint",
        "fix(db): handle transaction rollback on timeout",
        "docs(readme): update quickstart deployment instructions",
        "feat(core)!: drop legacy python 3.8 support",
    ]
    res = execute_semantic_changelog_generator(
        commit_list=sample_commits,
        version_tag="v1.2.0",
    )
    assert res["status"] == "success"
    assert "Breaking Changes" in res["sections"]
    assert "Features" in res["sections"]
    assert "Bug Fixes" in res["sections"]
    assert "### ⚠ BREAKING CHANGES" in res["changelog_markdown"]


def test_tool_04_complexity(tmp_path):
    code_file = tmp_path / "sample.py"
    code_file.write_text(
        "# Header comment\n"
        "def compute(x, y):\n"
        "    if x > 0 and y > 0:\n"
        "        return x + y\n"
        "    elif x < 0:\n"
        "        return -x\n"
        "    return 0\n",
        encoding="utf-8",
    )
    res = execute_code_complexity_analyzer(target_path=str(code_file))
    assert res["status"] == "success"
    assert res["files_analyzed"] == 1
    assert res["total_functions"] == 1
    assert res["file_metrics"][0]["module_cyclomatic_complexity"] >= 3


def test_tool_05_license_auditor(tmp_path):
    code_file = tmp_path / "mod.py"
    code_file.write_text("def hello(): pass\n", encoding="utf-8")

    # Audit without fix
    res_audit = execute_license_header_auditor(target_path=str(code_file), apply_fix=False)
    assert res_audit["status"] == "success"
    assert res_audit["missing_header_count"] == 1

    # Audit with fix
    res_fix = execute_license_header_auditor(target_path=str(code_file), apply_fix=True)
    assert res_fix["status"] == "success"
    assert res_fix["fixed_count"] == 1
    content = code_file.read_text(encoding="utf-8")
    assert "Copyright" in content


def test_tool_06_dockerfile_linter(tmp_path):
    df = tmp_path / "Dockerfile"
    df.write_text(
        "FROM python:latest\n"
        "RUN apt-get update && apt-get install -y curl\n"
        "COPY . /app\n"
        "CMD [\"python\", \"app.py\"]\n",
        encoding="utf-8",
    )
    res = execute_dockerfile_linter(dockerfile_path=str(df))
    assert res["status"] == "success"
    assert res["is_compliant"] is False
    assert res["warnings_count"] >= 1  # unpinned tag + missing non-root USER


def test_tool_07_cron_explainer():
    res = execute_cron_expression_explainer("*/15 * * * *")
    assert res["status"] == "success"
    assert res["valid"] is True
    assert "15" in res["explanation"]

    res_invalid = execute_cron_expression_explainer("65 * * * *")
    assert res_invalid["valid"] is False


def test_tool_08_semver_bumper(tmp_path):
    manifest = tmp_path / "pyproject.toml"
    manifest.write_text('version = "1.2.3"\n', encoding="utf-8")

    res = execute_semantic_version_bumper(
        file_path=str(manifest),
        bump_type="minor",
        apply_update=True,
    )
    assert res["status"] == "success"
    assert res["previous_version"] == "1.2.3"
    assert res["new_version"] == "1.3.0"
    assert 'version = "1.3.0"' in manifest.read_text(encoding="utf-8")


def test_tool_09_api_mock_server():
    res = execute_api_mock_server(port=8099, run_daemon=False)
    assert res["status"] in ("success", "bind_error")
    assert "routes_count" in res or "error" in res


def test_tool_10_repo_health():
    res = execute_repo_health_dashboard(workspace_dir=".")
    assert res["status"] == "success"
    assert "total_repositories" in res
