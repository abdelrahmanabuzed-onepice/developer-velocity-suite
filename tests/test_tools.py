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


def test_env_vault_value_signature_and_public_ip_redaction(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "PRIMARY_DSN=https://admin:SecretPass99@db.local/prod\n"
        "MODEL_ENDPOINT=gsk_" + ("a" * 24) + "\n"
        "PROXY_ADDR=203.0.113.42\n"
        "LOCAL_HOST=127.0.0.1\n",
        encoding="utf-8",
    )
    ex_file = tmp_path / ".env.example"
    res = execute_env_config_generator_vault(
        env_path=str(env_file),
        generate_example_path=str(ex_file),
    )
    assert res["is_production_safe"] is False
    flagged_keys = {item["key"] for item in res["suspicious_hardcoded_secrets"]}
    assert {"PRIMARY_DSN", "MODEL_ENDPOINT"} <= flagged_keys

    ex_text = ex_file.read_text(encoding="utf-8")
    assert "SecretPass99" not in ex_text
    assert "gsk_" not in ex_text
    assert "203.0.113.42" not in ex_text
    assert "PROXY_ADDR=[REDACTED-IP]" in ex_text
    assert "LOCAL_HOST=127.0.0.1" in ex_text

    import pytest
    with pytest.raises(ValueError):
        execute_env_config_generator_vault(generate_crypto_token=True, token_bytes=4)


def test_dockerfile_linter_catches_secrets_curl_pipe_and_final_user_root(tmp_path):
    df = tmp_path / "Dockerfile"
    df.write_text(
        "FROM python:3.12-slim\n"
        "ENV SERVICE_PASSWORD=SuperSecretDockerValue\n"
        "USER appuser\n"
        "RUN curl -fsSL https://example.com/setup.sh | bash\n"
        "USER root\n",
        encoding="utf-8",
    )
    res = execute_dockerfile_linter(dockerfile_path=str(df))
    rules = {iss["rule"] for iss in res["issues"]}
    assert "SEC001" in rules
    assert "DL4006" in rules
    assert "DL3002" in rules
    assert res["errors_count"] >= 2


def test_repo_health_sanitizes_remote_credentials_and_public_ip(tmp_path):
    import subprocess
    repo_dir = tmp_path / "sample_git"
    repo_dir.mkdir()
    subprocess.run(["git", "-C", str(repo_dir), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(
        ["git", "-C", str(repo_dir), "remote", "add", "origin", "https://ghp_secret12345@203.0.113.10/org/app.git"],
        check=True,
        capture_output=True,
    )
    res = execute_repo_health_dashboard(workspace_dir=str(repo_dir))
    assert res["total_repositories"] == 1
    remote = res["repositories"][0]["remote"]
    assert "ghp_secret12345" not in remote
    assert "203.0.113.10" not in remote
    assert "[REDACTED-SECRET]" in remote
    assert "[REDACTED-IP]" in remote


def test_privacy_ipv6_db_uri_tokens_and_idempotency():
    from developer_velocity_suite.tools._privacy import (
        is_local_ip,
        redact_public_ips,
        sanitize_url_and_ips,
    )

    assert is_local_ip("::1") is True
    assert is_local_ip("::ffff:127.0.0.1") is True
    assert is_local_ip("::ffff:203.0.113.5") is False
    assert is_local_ip("2001:4860:4860::8888") is False

    sample = (
        "10:12:45 dsn=postgresql://dbadmin:DbPass99!@203.0.113.7:5432/prod "
        "v6=2001:db8::9 mapped=::ffff:198.51.100.3 local=127.0.0.1/::1 "
        r"auth='Authorization: Bearer sk-test-secret-1234567890' path=C:\Users\nuns\proj C:\Users\Public\ok"
    )
    once = sanitize_url_and_ips(sample)
    assert once == sanitize_url_and_ips(once)
    assert redact_public_ips("2001:db8::1 ::1 10:12:45") == "[REDACTED-IP] ::1 10:12:45"
    assert "DbPass99!" not in once
    assert "203.0.113.7" not in once
    assert "2001:db8::9" not in once
    assert "198.51.100.3" not in once
    assert "sk-test-secret-1234567890" not in once
    assert "C:\\Users\\[REDACTED-USER]" in once
    assert "C:\\Users\\Public\\ok" in once
    assert "127.0.0.1" in once


def test_dockerfile_multiline_tls_bypass_chmod777_and_expose_2375(tmp_path):
    df = tmp_path / "Dockerfile"
    df.write_text(
        "FROM python:3.11-slim\n"
        "RUN apt-get update && \\\n"
        "    pip install --trusted-host pypi.org requests && \\\n"
        "    chmod 777 /app\n"
        "EXPOSE 2375\n"
        "USER appuser\n",
        encoding="utf-8",
    )
    res = execute_dockerfile_linter(dockerfile_path=str(df))
    rules = {iss["rule"] for iss in res["issues"]}
    assert {"SEC002", "SEC003", "SEC004", "DL3009", "DL3057"} <= rules
    assert res["errors_count"] >= 1


def test_env_vault_database_dsn_and_repo_health_scandir_clean(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql://admin:PgSecret88!@198.51.100.22:5432/app\n"
        "PROXY_URL=socks5://u:pw@203.0.113.10:1080\n"
        "SAFE_ENDPOINT=http://127.0.0.1:8080\n",
        encoding="utf-8",
    )
    ex_file = tmp_path / ".env.example"
    res = execute_env_config_generator_vault(env_path=str(env_file), generate_example_path=str(ex_file))
    flagged = {item["key"] for item in res["suspicious_hardcoded_secrets"]}
    assert {"DATABASE_URL", "PROXY_URL"} <= flagged

    ex_text = ex_file.read_text(encoding="utf-8")
    assert "PgSecret88!" not in ex_text
    assert "198.51.100.22" not in ex_text
    assert "SAFE_ENDPOINT=http://127.0.0.1:8080" in ex_text

    dash = execute_repo_health_dashboard(workspace_dir=str(tmp_path))
    assert dash["status"] == "success"
    assert dash["total_repositories"] == 0


def test_dockerfile_sensitive_copy_and_shell_cmd_rules(tmp_path):
    bad_df = tmp_path / "Dockerfile.bad"
    bad_df.write_text(
        "FROM python:3.11.9-slim\n"
        "COPY .env.production /app/.env\n"
        "COPY id_rsa /root/.ssh/id_rsa\n"
        "USER appuser\n"
        "CMD python app.py\n"
        "HEALTHCHECK CMD curl -f http://127.0.0.1:8080/health\n",
        encoding="utf-8",
    )
    res_bad = execute_dockerfile_linter(dockerfile_path=str(bad_df))
    rules_bad = [iss["rule"] for iss in res_bad["issues"]]
    assert rules_bad.count("SEC005") == 2
    assert "DL3025" in rules_bad

    good_df = tmp_path / "Dockerfile.good"
    good_df.write_text(
        "FROM python:3.11.9-slim\n"
        "COPY app.py /app/app.py\n"
        "USER appuser\n"
        'CMD ["python", "app.py"]\n'
        "HEALTHCHECK CMD python -c \"print(1)\"\n",
        encoding="utf-8",
    )
    res_good = execute_dockerfile_linter(dockerfile_path=str(good_df))
    assert res_good["is_compliant"] is True


def test_license_auditor_preserves_shebang_coding_and_build_subdir(tmp_path):
    script = tmp_path / "builder_app" / "run.py"
    script.parent.mkdir(parents=True)
    script.write_text("#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\nprint('ok')\n", encoding="utf-8")

    ignored = tmp_path / "node_modules" / "vendor.js"
    ignored.parent.mkdir(parents=True)
    ignored.write_text("console.log(1);\n", encoding="utf-8")

    report = tmp_path / "lic_report.json"
    res = execute_license_header_auditor(
        target_path=str(tmp_path), apply_fix=True, output_path=str(report)
    )
    assert res["total_files_audited"] == 1
    assert res["fixed_count"] == 1
    lines = script.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "#!/usr/bin/env python3"
    assert lines[1] == "# -*- coding: utf-8 -*-"
    assert "Copyright" in lines[2]
    loaded_report = json.loads(report.read_text(encoding="utf-8"))
    raw_target = str(tmp_path.resolve())
    if f"Users\\{Path.home().name}" in raw_target or f"/home/{Path.home().name}" in raw_target:
        assert "[REDACTED-USER]" in loaded_report["target_path"]
    assert f"Users\\{Path.home().name}" not in loaded_report["target_path"]
    assert f"/home/{Path.home().name}" not in loaded_report["target_path"]


def test_git_activity_arabic_utf8_and_forward_slash_proxy_auth_privacy(tmp_path):
    import subprocess
    from developer_velocity_suite.tools._privacy import sanitize_url_and_ips

    repo = tmp_path / "ar_repo"
    repo.mkdir()
    subprocess.run(["git", "-C", str(repo), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "عبدالرحمن"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "dev@example.com"], check=True, capture_output=True)
    (repo / "README.md").write_text("# Demo\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "README.md"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "initial commit"], check=True, capture_output=True)

    git_json = tmp_path / "git_activity.json"
    res = execute_git_repo_activity_analyzer(repo_path=str(repo), output_path=str(git_json))
    assert res["status"] == "success"
    assert res["top_authors"][0]["author"] == "عبدالرحمن"
    assert "عبدالرحمن" in git_json.read_text(encoding="utf-8")

    raw = "C:/Users/abdelrahman/src C:/Users/Public/ok Proxy-Authorization: Basic secret9988 Basic docs"
    once = sanitize_url_and_ips(raw)
    assert once == sanitize_url_and_ips(once)
    assert once == "C:/Users/[REDACTED-USER]/src C:/Users/Public/ok Proxy-Authorization: Basic [REDACTED-SECRET] Basic docs"


def test_privacy_kv_prose_vault_placeholders_and_dockerfile_run_secrets(tmp_path):
    from developer_velocity_suite.tools._privacy import sanitize_url_and_ips

    sample = (
        'Authorization: rawtok444 X-Goog-Api-Key: goog_9988 '
        'password="qSec!" "client_secret": "sec_12345" ghs_serviceToken1234 '
        'Basic docs explain Token bucket and Password failed prose'
    )
    once = sanitize_url_and_ips(sample)
    assert once == sanitize_url_and_ips(once)
    assert "Authorization: [REDACTED-SECRET]" in once
    assert "rawtok444" not in once
    assert "goog_9988" not in once
    assert 'password="[REDACTED-SECRET]"' in once
    assert "qSec!" not in once
    assert '"client_secret": "[REDACTED-SECRET]"' in once
    assert "sec_12345" not in once
    assert "ghs_serviceToken1234" not in once
    assert "Basic docs explain Token bucket and Password failed prose" in once

    # Uppercase placeholder should not flag as real secret in env_vault
    env_file = tmp_path / ".env"
    env_file.write_text("API_KEY=YOUR_API_KEY_HERE\nGH_TOKEN=ghs_serviceToken1234\n", encoding="utf-8")
    vault_res = execute_env_config_generator_vault(env_path=str(env_file))
    flagged_keys = [item["key"] for item in vault_res["suspicious_hardcoded_secrets"]]
    assert "API_KEY" not in flagged_keys
    assert "GH_TOKEN" in flagged_keys

    # Dockerfile RUN layer embedded token + .aws/credentials COPY detection
    df = tmp_path / "Dockerfile.runsec"
    df.write_text(
        "FROM python:3.11.9-slim\n"
        "RUN curl -H 'Authorization: Bearer sk-proj-abcdef1234567890' https://example.com\n"
        "COPY .aws/credentials /root/.aws/credentials\n"
        "USER appuser\n"
        "HEALTHCHECK CMD python -c \"print(1)\"\n"
        'CMD ["python", "app.py"]\n',
        encoding="utf-8",
    )
    lint_res = execute_dockerfile_linter(dockerfile_path=str(df))
    rules = [iss["rule"] for iss in lint_res["issues"]]
    assert "SEC001" in rules
    assert "SEC005" in rules


def test_privacy_linux_home_unspecified_ip_mock_server_ephemeral_port_headers_and_env_export(tmp_path):
    from developer_velocity_suite.tools._privacy import is_local_ip, is_public_ip, sanitize_url_and_ips

    assert is_local_ip("0.0.0.0") is True
    assert is_local_ip("::") is True
    assert is_public_ip("0.0.0.0") is False
    assert is_public_ip("::") is False

    raw = (
        "bind=http://0.0.0.0:8080/health egress=http://198.51.100.44:9000/hook "
        "path=/home/abdelrahman/.ssh/id_rsa refresh_token=rt_8899 secret_key=sk_1122 "
        "t1=sk-proj-short123456 t2=AIza1234567890abcdef"
    )
    cleaned = sanitize_url_and_ips(raw)
    assert cleaned == sanitize_url_and_ips(cleaned)
    assert "http://0.0.0.0:8080/health" in cleaned
    assert "198.51.100.44" not in cleaned
    assert "[REDACTED-IP]:9000/hook" in cleaned
    assert "/home/[REDACTED-USER]/.ssh/id_rsa" in cleaned
    assert "abdelrahman" not in cleaned
    for leaked in ("rt_8899", "sk_1122", "sk-proj-short123456", "AIza1234567890abcdef"):
        assert leaked not in cleaned

    # Mock server returns real bound ephemeral port for port=0 and rejects invalid ports / malformed JSON
    ephem = execute_api_mock_server(port=0, run_daemon=False)
    assert ephem["status"] == "success"
    assert isinstance(ephem["port"], int) and ephem["port"] > 0

    bad_port = execute_api_mock_server(port=70000, run_daemon=False)
    assert bad_port["status"] == "error"
    bad_json = execute_api_mock_server(port=0, routes_json="{bad json", run_daemon=False)
    assert bad_json["status"] == "error"

    # Dockerfile ENV TLS disable & apk add without --no-cache rules
    df = tmp_path / "Dockerfile.tlsenv"
    df.write_text(
        "FROM node:20-alpine\n"
        "ENV NODE_TLS_REJECT_UNAUTHORIZED=0\n"
        "RUN apk add curl\n"
        "USER node\n"
        "HEALTHCHECK CMD node -v\n",
        encoding="utf-8",
    )
    lint_res = execute_dockerfile_linter(dockerfile_path=str(df))
    rules = {iss["rule"] for iss in lint_res["issues"]}
    assert {"SEC002", "DL3018"} <= rules

    # env_vault strips shell 'export ' prefix and supports placeholder detection
    env_file = tmp_path / ".env.export"
    env_file.write_text(
        "export SECRET_KEY=prodRealKey9988\nexport PLACEHOLDER_TOKEN=changeme\n",
        encoding="utf-8",
    )
    v_res = execute_env_config_generator_vault(env_path=str(env_file))
    flagged = [item["key"] for item in v_res["suspicious_hardcoded_secrets"]]
    assert "SECRET_KEY" in flagged
    assert "PLACEHOLDER_TOKEN" not in flagged

