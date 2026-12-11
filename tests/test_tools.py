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
        r"auth='Authorization: Bearer sk-test-secret-1234567890' path=C:\Users\sampleuser\proj C:\Users\Public\ok"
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


def test_cycle_241_privacy_env_comments_git_utf8_changelog_complexity_and_cli_errors(tmp_path):
    import subprocess
    import pytest
    from developer_velocity_suite.tools._privacy import sanitize_url_and_ips
    from developer_velocity_suite.tools import api_mock_server

    # 1. Privacy regex fixes: dot-extension IPv4, 5-octet OID, malformed port, private_key, 12-char AQ/SG, ';' & <USER>
    raw = (
        r"[--private-key priv_99] auth=AQ.Abcdef123456 sg=SG.Abcdef123456 file=api_203.0.113.5.log "
        r"badport=https://u:pw@203.0.113.9:99999/db oid=1.2.3.4.5 "
        r"PATH=C:\Users\abdelrahman\dev;C:\Users\<USER>\ok;/home/abdelrahman/dev;/home/<USER>/ok"
    )
    cleaned = sanitize_url_and_ips(raw)
    assert sanitize_url_and_ips(cleaned) == cleaned
    for leaked in ("priv_99", "AQ.Abcdef123456", "SG.Abcdef123456", "203.0.113.5", "203.0.113.9", "pw", "abdelrahman"):
        assert leaked not in cleaned
    assert r"--private-key [REDACTED-SECRET]" in cleaned
    assert "[REDACTED-IP].log" in cleaned
    assert "oid=1.2.3.4.5" in cleaned
    assert r"C:\Users\[REDACTED-USER]\dev;C:\Users\<USER>\ok" in cleaned
    assert "/home/[REDACTED-USER]/dev;/home/<USER>/ok" in cleaned

    # 2. env_vault missing file error + inline # comments vs URL fragments
    with pytest.raises(FileNotFoundError):
        execute_env_config_generator_vault(env_path=str(tmp_path / "missing.env"))

    env_cmt = tmp_path / ".env.comments"
    env_cmt.write_text(
        "API_KEY=changeme # harmless placeholder\n"
        "SHORT_AQ=AQ.Abcdef123456\n"
        "DOCS_URL=\"https://example.com/#section1\"\n",
        encoding="utf-8",
    )
    ex_out = tmp_path / ".env.comments.example"
    v_res = execute_env_config_generator_vault(env_path=str(env_cmt), generate_example_path=str(ex_out))
    flagged_keys = {item["key"] for item in v_res["suspicious_hardcoded_secrets"]}
    assert "API_KEY" not in flagged_keys
    assert "SHORT_AQ" in flagged_keys
    assert "https://example.com/#section1" in ex_out.read_text(encoding="utf-8")

    # 3. Git Arabic UTF-8 changelog + secret scrubbing in commit messages + repo_health sanitized path
    repo = tmp_path / "Users" / "abdelrahman" / "ar_git"
    repo.mkdir(parents=True)
    subprocess.run(["git", "-C", str(repo), "init", "-b", "main"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "عبدالرحمن"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "dev@example.com"], check=True, capture_output=True)
    (repo / "app.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "app.py"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "feat(core): دعم العربية مع token=AQ.Abcdef123456"], check=True, capture_output=True)

    clog = execute_semantic_changelog_generator(repo_path=str(repo))
    assert "دعم العربية" in clog["changelog_markdown"]
    assert "AQ.Abcdef123456" not in clog["changelog_markdown"]

    dash = execute_repo_health_dashboard(workspace_dir=str(repo))
    assert dash["total_repositories"] == 1
    assert "203.0.113" not in str(dash["repositories"][0]["path"])

    # 4. code_complexity_analyzer skips .git/.venv and redacts paths; mock_server main handles invalid port cleanly; Dockerfile SEC005
    (repo / ".venv").mkdir()
    (repo / ".venv" / "ignored.py").write_text("x = 1\n", encoding="utf-8")
    comp = execute_code_complexity_analyzer(target_path=str(repo))
    assert comp["files_analyzed"] == 1

    assert api_mock_server.main(["--port", "70000"]) == 1

    df_creds = tmp_path / "Dockerfile.creds"
    df_creds.write_text(
        "FROM python:3.11.9-slim\nCOPY .git-credentials /root/.git-credentials\nUSER appuser\nHEALTHCHECK CMD true\n",
        encoding="utf-8",
    )
    assert any(i["rule"] == "SEC005" for i in execute_dockerfile_linter(dockerfile_path=str(df_creds))["issues"])


def test_cycle_263_privacy_json_bom_env_dockerfile_mock_server_and_semver_prerelease(tmp_path):
    """Verify Cycle #263 JSON privacy boundaries, BOM handling (.env/Dockerfile/routes/SemVer), and mock_server bounds."""
    import json
    import pytest
    from developer_velocity_suite.tools._privacy import sanitize_url_and_ips
    from developer_velocity_suite.tools import (
        api_mock_server,
        dockerfile_linter,
        env_config_generator_vault as env_vault,
        semantic_version_bumper as semver,
    )

    # 1. Privacy brace/quote idempotency + short dotted SG. key
    raw_json = (
        '{"Authorization": "Bearer secret_tok_99", "sg": "SG.PrefixToken123456.s4", '
        '"win": "C:\\Users\\abdelrahman", "nix": "/home/abdelrahman"}'
    )
    cleaned = sanitize_url_and_ips(raw_json)
    assert sanitize_url_and_ips(cleaned) == cleaned
    for leak in ("secret_tok_99", "PrefixToken123456", ".s4", "abdelrahman"):
        assert leak not in cleaned
    assert '"Bearer [REDACTED-SECRET]"' in cleaned
    assert '"/home/[REDACTED-USER]"' in cleaned

    # 2. UTF-8 BOM .env parses first key cleanly without keeping \ufeff and catches short dotted SG. token
    bom_env = tmp_path / ".env.bom"
    bom_env.write_bytes("\ufeffAPI_KEY=SG.PrefixToken123456.s4\n".encode("utf-8"))
    env_res = env_vault.execute_env_config_generator_vault(env_path=str(bom_env))
    assert env_res["suspicious_hardcoded_secrets"][0]["key"] == "API_KEY"
    with pytest.raises(ValueError, match="token_bytes"):
        env_vault.execute_env_config_generator_vault(generate_crypto_token=True, token_bytes=True)  # type: ignore[arg-type]

    # 3. UTF-8 BOM Dockerfile catches FROM :latest (DL3006)
    bom_df = tmp_path / "Dockerfile.bom"
    bom_df.write_bytes("\ufeffFROM python:latest\nUSER nobody\nHEALTHCHECK CMD true\n".encode("utf-8"))
    df_res = dockerfile_linter.execute_dockerfile_linter(dockerfile_path=str(bom_df))
    assert any(i["rule"] == "DL3006" for i in df_res["issues"])

    # 4. API mock server rejects NaN latency / bool duration and loads BOM JSON routes cleanly
    nan_res = api_mock_server.execute_api_mock_server(port=0, latency_ms=float("nan"))  # type: ignore[arg-type]
    assert nan_res["status"] == "error"
    bool_dur = api_mock_server.execute_api_mock_server(port=0, run_duration_sec=True)  # type: ignore[arg-type]
    assert bool_dur["status"] == "error"
    routes_bom = tmp_path / "routes_bom.json"
    routes_bom.write_bytes(("\ufeff" + json.dumps({"/ar": {"status": 200, "response": {"msg": "مرحبا"}}}, ensure_ascii=False)).encode("utf-8"))
    ok_srv = api_mock_server.execute_api_mock_server(port=0, routes_json=str(routes_bom), run_duration_sec=0.05)
    assert ok_srv["status"] == "success" and "/ar" in ok_srv["routes"]

    # 5. SemVer bumper handles BOM manifest with prerelease tag & raises sanitized FileNotFoundError on missing path
    toml_bom = tmp_path / "pyproject.toml"
    toml_bom.write_bytes('\ufeff[project]\nversion = "1.2.3-rc.1"\n'.encode("utf-8"))
    bump_res = semver.execute_semantic_version_bumper(file_path=str(toml_bom), bump_type="patch", apply_update=True)
    assert bump_res["previous_version"] == "1.2.3-rc.1"
    assert bump_res["new_version"] == "1.2.4"
    with pytest.raises(FileNotFoundError) as fnf_exc:
        semver.execute_semantic_version_bumper(file_path=str(tmp_path / "missing_203.0.113.5.toml"))
    assert "203.0.113.5" not in str(fnf_exc.value)


def test_cycle_290_privacy_parens_dockerfile_http_cron_bounds_git_and_license_reparse(tmp_path, capsys):
    """Verify Cycle #290 parens/SG. privacy, Dockerfile ADD http/--allow-unauthenticated, cron bounds, git max_commits, and license reparse guards."""
    import os
    import platform
    import subprocess
    import pytest
    from developer_velocity_suite.tools import (
        cron_expression_explainer as cron_mod,
        dockerfile_linter,
        git_repo_activity_analyzer as git_mod,
        license_header_auditor as lic_mod,
    )
    from developer_velocity_suite.tools._privacy import sanitize_url_and_ips

    # 1. Parenthesized DB URLs/secrets/paths and 8-char SendGrid keys preserve closing ')'
    raw = (
        r"(postgres://u:dbsecret@203.0.113.5/app) (password=pass_99) "
        r"(/home/alice) (C:\Users\alice) sg=SG.abc12345.xyz1234567"
    )
    masked = sanitize_url_and_ips(raw)
    assert sanitize_url_and_ips(masked) == masked
    for leak in ("dbsecret", "203.0.113.5", "pass_99", "alice", "abc12345", "xyz1234567"):
        assert leak not in masked
    assert "(postgres://[REDACTED-SECRET]@[REDACTED-IP]/app)" in masked
    assert "(password=[REDACTED-SECRET])" in masked
    assert "(/home/[REDACTED-USER])" in masked
    assert "(C:\\Users\\[REDACTED-USER])" in masked
    assert "sg=[REDACTED-SECRET]" in masked

    # 2. Dockerfile linter flags plaintext ADD http:// and apt-get --allow-unauthenticated as SEC002
    df = tmp_path / "Dockerfile"
    df.write_text(
        "FROM python:3.12-slim\n"
        "ADD http://example.com/app.tar.gz /app/\n"
        "RUN apt-get install -y --allow-unauthenticated curl\n"
        "USER appuser\n"
        "HEALTHCHECK CMD true\n",
        encoding="utf-8",
    )
    df_res = dockerfile_linter.execute_dockerfile_linter(dockerfile_path=str(df))
    sec2_rules = [i for i in df_res["issues"] if i["rule"] == "SEC002"]
    assert len(sec2_rules) == 2

    # 3. Cron explainer validates non-str & step <= max_v, trims whitespace, and sanitizes CLI stderr
    assert cron_mod.execute_cron_expression_explainer(123)["valid"] is False  # type: ignore[arg-type]
    assert cron_mod.execute_cron_expression_explainer("*/999 * * * *")["valid"] is False
    spaced = cron_mod.execute_cron_expression_explainer("  * * * * *  ")
    assert spaced["valid"] is True
    assert spaced["explanation"] == "Runs every single minute."

    # 4. Git activity analyzer rejects bool / < 1 max_commits and redacts CLI errors
    for bad_commits in (0, -5, True):
        with pytest.raises(ValueError, match="max_commits"):
            git_mod.execute_git_repo_activity_analyzer(repo_path=str(tmp_path), max_commits=bad_commits)  # type: ignore[arg-type]
    assert git_mod.main(["--repo", str(tmp_path), "--max-commits", "0"]) == 1
    assert "max_commits" in capsys.readouterr().err

    # 5. License header auditor skips reparse junctions, handles BOM files, and redacts missing path errors
    outside_dir = tmp_path / "outside_lic"
    outside_dir.mkdir()
    outside_py = outside_dir / "untouched.py"
    outside_py.write_text("x = 1\n", encoding="utf-8")

    proj_dir = tmp_path / "proj"
    proj_dir.mkdir()
    bom_py = proj_dir / "mod.py"
    bom_py.write_bytes("\ufeff# hello\n".encode("utf-8"))

    junction_sub = proj_dir / "ext_junction"
    if platform.system().lower() == "windows":
        subprocess.run(["cmd.exe", "/c", "mklink", "/J", str(junction_sub), str(outside_dir)], check=True, capture_output=True)
    else:
        os.symlink(str(outside_dir), str(junction_sub), target_is_directory=True)

    lic_res = lic_mod.execute_license_header_auditor(target_path=str(proj_dir), apply_fix=True)
    assert lic_res["total_files_audited"] == 1
    assert lic_res["fixed_count"] == 1
    assert "Copyright" not in outside_py.read_text(encoding="utf-8")
    with pytest.raises(FileNotFoundError) as lic_err:
        lic_mod.execute_license_header_auditor(target_path=str(tmp_path / "missing_203.0.113.99"))
    assert "203.0.113.99" not in str(lic_err.value)


def test_cycle309_privacy_0_8_multistage_user_npm_tls_git_timeout_and_symlink_guards(tmp_path, monkeypatch):
    import json
    import pytest
    from developer_velocity_suite.tools import (
        api_mock_server as mock_mod,
        dockerfile_linter as df_mod,
        env_config_generator_vault as env_mod,
    )
    from developer_velocity_suite.tools._privacy import sanitize_url_and_ips

    assert "local=0.1.2.3" in sanitize_url_and_ips("local=0.1.2.3")

    multistage_df = tmp_path / "Dockerfile.multi"
    multistage_df.write_text(
        "FROM python:3.12-slim AS builder\n"
        "USER builder\n"
        "FROM python:3.12-slim\n"
        "ENV NPM_CONFIG_STRICT_SSL=false\n"
        "RUN npm install --strict-ssl=false\n"
        "HEALTHCHECK CMD true\n",
        encoding="utf-8",
    )
    df_res = df_mod.execute_dockerfile_linter(str(multistage_df))
    rules = [i["rule"] for i in df_res["issues"]]
    assert "DL3002" in rules
    assert rules.count("SEC002") == 2

    sym_env = tmp_path / "sym.env"
    monkeypatch.setattr(env_mod.os.path, "islink", lambda p: str(p) == str(sym_env))
    with pytest.raises(ValueError, match="symlink/reparse"):
        env_mod.execute_env_config_generator_vault(env_path=str(sym_env))

    res_srv = mock_mod.execute_api_mock_server(
        port=0,
        routes_json=json.dumps({"/weird": {"status": "bad", "latency_ms": True, "response": {"ok": True}}}),
        run_daemon=False,
    )
    assert res_srv["status"] == "success"

    import http.server
    import threading
    import urllib.error
    import urllib.request

    weird_handler = type(
        "_TestWeirdHandler",
        (mock_mod.MockRequestHandler,),
        {"routes": {"/weird": {"status": "bad", "latency_ms": True, "response": {"ok": True}}}, "default_latency_ms": 0},
    )
    with http.server.HTTPServer(("127.0.0.1", 0), weird_handler) as httpd:
        port = httpd.server_address[1]
        t = threading.Thread(target=httpd.handle_request, daemon=True)
        t.start()
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/weird", timeout=2.0)
            assert False, "Expected HTTPError 500"
        except urllib.error.HTTPError as exc:
            assert exc.code == 500
        t.join(timeout=1.0)


def test_cycle337_reparse_tag_precision_size_cap_atomic_fsync_from_platform_and_tool_guards(
    tmp_path, monkeypatch
):
    import json
    import types
    import pytest
    from developer_velocity_suite.tools import _privacy
    from developer_velocity_suite.tools import (
        api_mock_server as mock_mod,
        code_complexity_analyzer as comp_mod,
        cron_expression_explainer as cron_mod,
        dockerfile_linter as df_mod,
        env_config_generator_vault as env_mod,
        git_repo_activity_analyzer as git_mod,
        license_header_auditor as lic_mod,
        repo_health_dashboard as dash_mod,
        semantic_changelog_generator as chg_mod,
        semantic_version_bumper as sem_mod,
    )

    # 1. Extended _KV_SECRET_RE + [REDACTED-IP] URL idempotency + non-str redact_target_ip
    raw_secret = "x_auth_token=tok1 db_password='secret2' --proxy-pass=px3 smtp_pass: mail4"
    scrubbed = _privacy.sanitize_url_and_ips(raw_secret)
    for leak in ("tok1", "secret2", "px3", "mail4"):
        assert leak not in scrubbed
    assert _privacy.sanitize_url_and_ips(scrubbed) == scrubbed

    u_once = _privacy.sanitize_url_and_ips("https://alice:hunter2@[REDACTED-IP]:8080/v1?x=1")
    assert u_once == "https://[REDACTED-SECRET]@[REDACTED-IP]:8080/v1?x=1"
    assert _privacy.sanitize_url_and_ips(u_once) == u_once
    assert _privacy.sanitize_url_and_ips("https://[REDACTED-IP]:8443/ok") == "https://[REDACTED-IP]:8443/ok"
    assert _privacy.redact_target_ip(123) == "[INVALID]"  # type: ignore[arg-type]

    # 2. Reparse tag precision: dangling symlink + OneDrive cloud tag vs NTFS junction
    dangling = tmp_path / "dangling_sym"
    with monkeypatch.context() as mp:
        mp.setattr(_privacy.os.path, "islink", lambda p: str(p) == str(dangling))
        mp.setattr(
            _privacy.os,
            "lstat",
            lambda p: (_ for _ in ()).throw(OSError("dangling"))
            if str(p) == str(dangling)
            else types.SimpleNamespace(
                st_mode=0o100644,
                st_file_attributes=0x400,
                st_reparse_tag=0x9000101A if "onedrive" in str(p) else (0xA0000003 if "junction" in str(p) else 0),
            ),
        )
        assert _privacy.is_symlink_or_reparse(str(dangling)) is True
        assert _privacy.is_symlink_or_reparse(str(tmp_path / "onedrive.env")) is False
        assert _privacy.is_symlink_or_reparse(str(tmp_path / "junction_dir")) is True

    # 3. Dynamic _MAX_DEV_FILE_BYTES input cap
    big_df = tmp_path / "Dockerfile.big"
    big_df.write_text("FROM python:3.12-slim\n# " + ("x" * 64) + "\nUSER appuser\nHEALTHCHECK CMD true\n", encoding="utf-8")
    with monkeypatch.context() as mp:
        mp.setattr(_privacy, "_MAX_DEV_FILE_BYTES", 24)
        with pytest.raises(ValueError, match="exceeds maximum allowed size"):
            df_mod.execute_dockerfile_linter(str(big_df))

    # 4. atomic_binary_write fsync + rollback safety
    target_atomic = tmp_path / "atomic_dev.json"
    target_atomic.write_bytes(b"KEEP_ME")
    fsync_fds = []
    real_fsync = _privacy.os.fsync
    with monkeypatch.context() as mp:
        mp.setattr(_privacy.os, "fsync", lambda fd: (fsync_fds.append(fd), real_fsync(fd))[1])
        _privacy.atomic_write_text(str(target_atomic), '{"ok": true}')
        assert len(fsync_fds) == 1
        assert target_atomic.read_bytes() == b'{"ok": true}'
    with pytest.raises(RuntimeError, match="abort"):
        with _privacy.atomic_binary_write(str(target_atomic)) as fh:
            fh.write(b"BAD")
            raise RuntimeError("abort")
    assert target_atomic.read_bytes() == b'{"ok": true}'
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".devvel_") and p.name.endswith(".tmp")]

    # 5. Dockerfile FROM --platform flag handling (no false DL3006 on pinned image, catches :latest)
    df_plat_pinned = tmp_path / "Dockerfile.plat_ok"
    df_plat_pinned.write_text(
        "FROM --platform=linux/amd64 python:3.12-slim\nUSER appuser\nHEALTHCHECK CMD true\n",
        encoding="utf-8",
    )
    ok_plat = df_mod.execute_dockerfile_linter(str(df_plat_pinned))
    assert not any(i["rule"] == "DL3006" for i in ok_plat["issues"])

    df_plat_latest = tmp_path / "Dockerfile.plat_latest"
    df_plat_latest.write_text(
        "FROM --platform=linux/amd64 python:latest\nUSER appuser\nHEALTHCHECK CMD true\n",
        encoding="utf-8",
    )
    bad_plat = df_mod.execute_dockerfile_linter(str(df_plat_latest))
    assert any(i["rule"] == "DL3006" for i in bad_plat["issues"])

    # 6. Subprocess timeout enforcement + commit_list/type/ctl/symlink guards across tools
    seen_timeouts = []
    fake_git_dir = tmp_path / "fake_git"
    (fake_git_dir / ".git").mkdir(parents=True)

    def _fake_run(cmd, **kwargs):
        seen_timeouts.append(kwargs.get("timeout"))
        return types.SimpleNamespace(returncode=0, stdout="feat: ok||2026-12-07||abc123\n" if "--pretty=format:%an" in cmd else "app.py\n")

    with monkeypatch.context() as mp:
        mp.setattr(git_mod.subprocess, "run", _fake_run)
        mp.setattr(chg_mod.subprocess, "run", _fake_run)
        git_mod.execute_git_repo_activity_analyzer(repo_path=str(fake_git_dir))
        chg_mod.execute_semantic_changelog_generator(repo_path=str(fake_git_dir))
    assert seen_timeouts == [15, 15, 15]

    with pytest.raises(ValueError, match="commit_list"):
        chg_mod.execute_semantic_changelog_generator(commit_list="feat: bad")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="version_tag"):
        chg_mod.execute_semantic_changelog_generator(commit_list=["feat: ok"], version_tag="v1\x00")
    assert cron_mod.execute_cron_expression_explainer("0 * * * *\x00")["valid"] is False
    with pytest.raises(ValueError, match="year"):
        lic_mod.execute_license_header_auditor(target_path=str(tmp_path), year=True)  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="bump_type"):
        sem_mod.execute_semantic_version_bumper(current_version="1.0.0", bump_type=123)  # type: ignore[arg-type]

    sym_path = tmp_path / "sym_guard_dev"
    with monkeypatch.context() as mp:
        mp.setattr(_privacy.os.path, "islink", lambda p: str(p) == str(sym_path))
        assert mock_mod.execute_api_mock_server(port=0, routes_json=str(sym_path))["status"] == "error"
        for call in (
            lambda: df_mod.execute_dockerfile_linter(str(df_plat_pinned), output_path=str(sym_path)),
            lambda: comp_mod.execute_code_complexity_analyzer(str(sym_path)),
            lambda: env_mod.execute_env_config_generator_vault(output_path=str(sym_path)),
            lambda: git_mod.execute_git_repo_activity_analyzer(repo_path=str(sym_path)),
            lambda: lic_mod.execute_license_header_auditor(target_path=str(sym_path)),
            lambda: dash_mod.execute_repo_health_dashboard(workspace_dir=str(sym_path)),
            lambda: chg_mod.execute_semantic_changelog_generator(commit_list=["feat: x"], output_path=str(sym_path)),
            lambda: sem_mod.execute_semantic_version_bumper(current_version="1.0.0", file_path=str(sym_path)),
            lambda: cron_mod.execute_cron_expression_explainer("* * * * *", output_path=str(sym_path)),
        ):
            with pytest.raises(ValueError, match="symlink/reparse"):
                call()


def test_cycle_364_nonnumeric_port_ancestor_junctions_and_env_patterns(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify nonnumeric-port secret scrubbing, ancestor NTFS junction guards, and extended env key detection."""
    import os
    from types import SimpleNamespace
    import pytest
    from developer_velocity_suite.tools import _privacy
    from developer_velocity_suite.tools.api_mock_server import execute_api_mock_server
    from developer_velocity_suite.tools.env_config_generator_vault import execute_env_config_generator_vault
    from developer_velocity_suite.tools.repo_health_dashboard import execute_repo_health_dashboard

    # 1. Privacy scrubbing for http.client nonnumeric-port leaks, X-Auth/CSRF headers, and non-str inputs
    leaked = (
        "InvalidURL: nonnumeric port: 'devuser:s3cr3t@198.51.100.88' | "
        "X-Auth-Token: hdr_dev1 | X-CSRF-Token: hdr_csrf2 | session_token=sess_dev3"
    )
    scrubbed = _privacy.sanitize_url_and_ips(leaked)
    assert _privacy.sanitize_url_and_ips(scrubbed) == scrubbed
    for secret in ("devuser:s3cr3t", "hdr_dev1", "hdr_csrf2", "sess_dev3", "198.51.100.88"):
        assert secret not in scrubbed
    assert "[REDACTED-SECRET]@" in scrubbed
    assert _privacy.sanitize_url_and_ips(None) == ""  # type: ignore[arg-type]
    assert _privacy.redact_public_ips(None) == ""  # type: ignore[arg-type]
    assert _privacy.is_local_ip(None) is False  # type: ignore[arg-type]
    assert _privacy.is_public_ip(None) is False  # type: ignore[arg-type]

    # 2. Ancestor NTFS junction traversal blocked across privacy validators, mock routes, env vault & repo dashboard
    junc_dir = tmp_path / "junc_root"
    junc_dir.mkdir()
    nested_env = junc_dir / "app.env"
    nested_env.write_text("DB_PASSWD=super_secret_1\n", encoding="utf-8")

    orig_lstat = os.lstat

    def _fake_lstat(p: object):
        if Path(p) == junc_dir:
            return SimpleNamespace(st_mode=0, st_file_attributes=0x400, st_reparse_tag=0xA0000003)
        return orig_lstat(p)

    with monkeypatch.context() as mp:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(os, "lstat", _fake_lstat)
        assert _privacy.has_symlink_or_reparse_ancestor(nested_env) is True
        with pytest.raises(ValueError, match="symlink/reparse"):
            _privacy.validate_safe_input_path(str(nested_env))
        with pytest.raises(ValueError, match="symlink/reparse"):
            _privacy.validate_safe_output_path(str(junc_dir / "sub" / "report.json"))
        with pytest.raises(ValueError, match="symlink/reparse"):
            execute_repo_health_dashboard(workspace_dir=str(junc_dir / "workspace"))
        assert execute_api_mock_server(port=0, routes_json=str(junc_dir / "routes.json"))["status"] == "error"

    # 3. Env vault flags SIGNING_KEY, DB_PASSWD, and ENCRYPTION_KEY in real .env files
    real_env = tmp_path / "prod.env"
    real_env.write_text(
        "DB_PASSWD=realpass99\nSIGNING_KEY=sign9988\nENCRYPTION_KEY=enc7766\n",
        encoding="utf-8",
    )
    audit = execute_env_config_generator_vault(env_path=str(real_env))
    flagged = {item["key"] for item in audit["suspicious_hardcoded_secrets"]}
    assert {"DB_PASSWD", "SIGNING_KEY", "ENCRYPTION_KEY"} <= flagged
    assert audit["is_production_safe"] is False


def test_cycle_392_zone_ipv6_xsrf_dockerfile_imds_tls_and_mock_route_guards(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify bracketed/%zone IPv6 + XSRF scrubbing, Dockerfile SEC006/TLS checks, and mock server port/route guards."""
    import json
    import os
    import stat
    from types import SimpleNamespace
    from developer_velocity_suite.tools import _privacy
    from developer_velocity_suite.tools.api_mock_server import execute_api_mock_server
    from developer_velocity_suite.tools.dockerfile_linter import execute_dockerfile_linter

    # 1. Bracketed/%zone IPv6 + XSRF scrubbing + partial stat S_ISLNK check
    assert _privacy.is_local_ip("[fe80::1%eth0]") is True
    assert _privacy.is_local_ip("[::1]") is True
    assert _privacy.is_public_ip("[2001:db8::1%eth0]") is True
    assert _privacy.is_public_ip("[fe80::1%eth0]") is False

    raw = (
        "peer=[2001:db8::1%eth0] bare=2001:db8::2%wlan0 mapped=::ffff:203.0.113.5%eth0 "
        "local=[fe80::1%eth0] hdr='X-XSRF-Token: xsrf_tok_1' --x-xsrf-token=xsrf_tok_2 csrftoken=csrf_tok_3"
    )
    cleaned = _privacy.sanitize_url_and_ips(raw)
    assert _privacy.sanitize_url_and_ips(cleaned) == cleaned
    for leak in ("2001:db8::1", "2001:db8::2", "203.0.113.5", "xsrf_tok_1", "xsrf_tok_2", "csrf_tok_3", "[[REDACTED-IP]]"):
        assert leak not in cleaned
    assert "local=[fe80::1%eth0]" in cleaned
    assert "peer=[REDACTED-IP]" in cleaned
    assert "bare=[REDACTED-IP]" in cleaned
    assert "mapped=[REDACTED-IP]" in cleaned

    sample_file = tmp_path / "stub.txt"
    sample_file.write_text("ok\n", encoding="utf-8")
    monkeypatch.setattr(os.path, "islink", lambda _p: False)
    monkeypatch.setattr(os, "lstat", lambda _p: SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0))
    assert _privacy.is_symlink_or_reparse(sample_file) is True
    monkeypatch.setattr(os, "lstat", lambda _p: SimpleNamespace(st_file_attributes=0))
    assert _privacy.is_symlink_or_reparse(sample_file) is False
    monkeypatch.undo()

    # 2. Dockerfile linter catches cloud IMDS SSRF (SEC006), python3 pipe, apk --allow-untrusted & git http.sslVerify=false
    bad_df = tmp_path / "Dockerfile"
    bad_df.write_text(
        "FROM python:3.11-slim\n"
        "ENV PIP_TRUSTED_HOST=pypi.org AWS_META=169.254.169.254\n"
        "RUN apk add --no-cache --allow-untrusted curl && git -c http.sslVerify=false clone https://example.com/a.git\n"
        "RUN curl -s https://example.com/setup.py | python3\n"
        "ADD http://168.63.129.16/machine /tmp/meta\n"
        "USER app\n",
        encoding="utf-8",
    )
    lint_res = execute_dockerfile_linter(str(bad_df))
    rules = {iss["rule"] for iss in lint_res["issues"]}
    assert "SEC006" in rules
    assert "SEC002" in rules
    assert "DL4006" in rules
    assert sum(1 for iss in lint_res["issues"] if iss["rule"] == "SEC006") == 2

    # 3. API mock server rejects non-integer port & non-dict route values cleanly
    bad_port_res = execute_api_mock_server(port="notaport")  # type: ignore[arg-type]
    assert bad_port_res["status"] == "error"
    bad_routes_res = execute_api_mock_server(port=0, routes_json=json.dumps({"/ping": "bad-shape"}))
    assert bad_routes_res["status"] == "error"


def test_cycle_416_apikey_secret_value_toctou_bounded_read_and_ancestor_checks(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify ApiKey/Api-Key scrubbing + SECRET_VALUE_RE, fail-closed ancestor + atomic TOCTOU, bounded read_safe_input_bytes, and ancestor symlink checks."""
    import os
    from types import SimpleNamespace
    import pytest
    from developer_velocity_suite.tools import _privacy
    from developer_velocity_suite.tools.dockerfile_linter import execute_dockerfile_linter
    from developer_velocity_suite.tools.env_config_generator_vault import execute_env_config_generator_vault
    from developer_velocity_suite.tools.license_header_auditor import execute_license_header_auditor
    from developer_velocity_suite.tools.semantic_version_bumper import execute_semantic_version_bumper

    # 1. ApiKey / Api-Key scrubbing + idempotence + --api-key separation + SECRET_VALUE_RE HTTP auth schemes
    sample = (
        "Authorization: ApiKey Secret~Key_987654 "
        "Proxy-Authorization: Api-Key Proxy~Secret_1234 "
        "standalone ApiKey standAlone~Key12345 "
        "--api-key cliSecret99 "
        "token=ApiKey [REDACTED-SECRET]"
    )
    once = _privacy.sanitize_url_and_ips(sample)
    assert once == _privacy.sanitize_url_and_ips(once)
    for leak in ("Secret~Key_987654", "Proxy~Secret_1234", "standAlone~Key12345", "cliSecret99"):
        assert leak not in once

    assert _privacy.SECRET_VALUE_RE.search("ApiKey SecretToken_1234") is not None
    assert _privacy.SECRET_VALUE_RE.search("bearer abc/def+ghi=12345") is not None

    # 2. Env vault flags standalone ApiKey / lowercase bearer tokens in custom non-secret keys
    env_file = tmp_path / "app.env"
    env_file.write_text("CUSTOM_HDR=ApiKey SecretToken_1234\nSAFE_FLAGS=--api-key devplaceholder\n", encoding="utf-8")
    env_res = execute_env_config_generator_vault(env_path=str(env_file))
    flagged = {item["key"]: item["reason"] for item in env_res["suspicious_hardcoded_secrets"]}
    assert flagged.get("CUSTOM_HDR") == "value_signature"

    # 3. Fail-closed ancestor guard & pre-os.replace TOCTOU check in atomic_binary_write
    assert _privacy.has_symlink_or_reparse_ancestor(None) is True
    assert _privacy.has_symlink_or_reparse_ancestor("bad\x00path") is True
    out_file = tmp_path / "toctou.json"
    calls = {"n": 0}
    real_has_anc = _privacy.has_symlink_or_reparse_ancestor

    def _toctou_anc(p):
        calls["n"] += 1
        if str(p).endswith("toctou.json") and calls["n"] >= 3:
            return True
        return real_has_anc(p)

    with monkeypatch.context() as mp:
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", _toctou_anc)
        with pytest.raises(ValueError, match="symlink/reparse"):
            _privacy.atomic_write_text(str(out_file), "{}")

    # 4. Bounded TOCTOU read_safe_input_bytes guard across Dockerfile linter & ancestor check in license/semver tools
    df_file = tmp_path / "Dockerfile"
    df_file.write_text("FROM python:3.11\nUSER app\n", encoding="utf-8")
    real_open = open

    class _GrowingDf:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self, n=-1): return b"A" * 65

    with monkeypatch.context() as mp:
        mp.setattr(_privacy, "_MAX_DEV_FILE_BYTES", 64)
        mp.setattr("builtins.open", lambda *a, **k: _GrowingDf() if str(a[0]) == str(df_file) else real_open(*a, **k))
        with pytest.raises(ValueError, match="maximum allowed size"):
            execute_dockerfile_linter(str(df_file))

    junc_dir = tmp_path / "junc"
    junc_dir.mkdir()
    py_in_junc = junc_dir / "mod.py"
    py_in_junc.write_text("x = 1\n", encoding="utf-8")
    toml_in_junc = junc_dir / "pyproject.toml"
    toml_in_junc.write_text('version = "1.0.0"\n', encoding="utf-8")
    real_lstat = os.lstat

    def _junc_lstat(p, *a, **k):
        if str(p) == str(junc_dir):
            return SimpleNamespace(st_mode=0, st_file_attributes=0x400, st_reparse_tag=0xA0000003)
        return real_lstat(p, *a, **k)

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", _junc_lstat)
        with pytest.raises(ValueError, match="symlink/reparse"):
            execute_license_header_auditor(str(py_in_junc))
        with pytest.raises(ValueError, match="symlink/reparse"):
            execute_semantic_version_bumper(file_path=str(toml_in_junc))


def test_cycle_440_hyphen_prose_secret_re_fail_closed_toctou_and_walker_guards(tmp_path: Path, monkeypatch) -> None:
    """Verify hyphenated prose preservation, SECRET_VALUE_RE guard, fail-closed lstat, dual lstat/fstat S_ISREG, and ancestor/lstat guards in complexity and changelog tools."""
    import os
    import stat
    from types import SimpleNamespace
    import pytest
    from developer_velocity_suite.tools import (
        _privacy,
        code_complexity_analyzer,
        semantic_changelog_generator,
    )

    sample = (
        "prose: non-bearer header, non-basic item, non-token value, non-api-key header, non-secret value | "
        "-api-key cliTok1 -token=cliTok2 --secret cliTok3 token=ApiKey Secret~Auth99"
    )
    once = _privacy.sanitize_url_and_ips(sample)
    assert once == _privacy.sanitize_url_and_ips(once)
    for kept in ("non-bearer header", "non-basic item", "non-token value", "non-api-key header", "non-secret value", "token=ApiKey [REDACTED-SECRET]"):
        assert kept in once
    for leak in ("cliTok1", "cliTok2", "cliTok3", "Secret~Auth99"):
        assert leak not in once

    assert _privacy.SECRET_VALUE_RE.search("non-token somethingLong123") is None
    assert _privacy.SECRET_VALUE_RE.search("non-bearer somethingLong123") is None
    assert _privacy.SECRET_VALUE_RE.search("non-basic somethingLong123") is None

    assert _privacy.is_symlink_or_reparse(None) is True
    assert _privacy.is_symlink_or_reparse("   ") is True
    assert _privacy.is_symlink_or_reparse("bad\x00path") is True
    assert _privacy.is_symlink_or_reparse(tmp_path / "missing.py") is False

    py_file = tmp_path / "mod.py"
    py_file.write_text("def f():\n    return 1\n", encoding="utf-8")

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", lambda _p: (_ for _ in ()).throw(PermissionError("denied")))
        assert _privacy.is_symlink_or_reparse(py_file) is True

    fifo_stub = SimpleNamespace(st_mode=stat.S_IFIFO | 0o600, st_file_attributes=0, st_ino=10, st_dev=1, st_size=24)
    reg_stub = SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_file_attributes=0, st_ino=20, st_dev=1, st_size=24)

    with monkeypatch.context() as mp:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(_privacy, "is_symlink_or_reparse", lambda _p: False)
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", lambda _p: False)
        mp.setattr(os, "lstat", lambda _p: fifo_stub)
        with pytest.raises(ValueError, match="non-regular"):
            _privacy.validate_safe_input_path(str(py_file))
        with pytest.raises(ValueError, match="non-regular"):
            _privacy.read_safe_input_bytes(str(py_file))

    with monkeypatch.context() as mp:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(_privacy, "is_symlink_or_reparse", lambda _p: False)
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", lambda _p: False)
        mp.setattr(os, "lstat", lambda _p: reg_stub)
        mp.setattr(os, "fstat", lambda _fd: SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_ino=999, st_dev=1, st_size=24))
        with pytest.raises(ValueError, match="concurrently"):
            _privacy.read_safe_input_bytes(str(py_file))

    with monkeypatch.context() as mp:
        mp.setattr(code_complexity_analyzer, "has_symlink_or_reparse_ancestor", lambda _p: True)
        with pytest.raises(ValueError, match="symlink/reparse"):
            code_complexity_analyzer.execute_code_complexity_analyzer(str(py_file))
        mp.setattr(semantic_changelog_generator, "has_symlink_or_reparse_ancestor", lambda _p: True)
        with pytest.raises(ValueError, match="symlink/reparse"):
            semantic_changelog_generator.execute_semantic_changelog_generator(repo_path=str(tmp_path))


def test_cycle_465_hyphen_prose_kv_dockerfile_setuid_ipv6_imds_and_routes_dir(tmp_path: Path) -> None:
    """Verify hyphenated prose & non-secret KV/SECRET_VALUE_RE guards, Dockerfile setuid/IPv6-IMDS/RDP+VNC expose rules, and routes_json non-regular file refusal."""
    from developer_velocity_suite.tools import (
        _privacy,
        api_mock_server,
        dockerfile_linter,
    )

    sample = (
        "notes: non-bearer check-up, basic check-up complete, token pre-flight passed, "
        "apikey rotation schedule, api-key read-only mode, non-secret=keepme, non-token=safe | "
        "real node[foo-Bearer tokNode88] Basic Secret-Auth99 Api-Key ab_cd12 secret=topSecret12"
    )
    once = _privacy.sanitize_url_and_ips(sample)
    assert once == _privacy.sanitize_url_and_ips(once)
    for kept in (
        "non-bearer check-up",
        "basic check-up complete",
        "token pre-flight passed",
        "apikey rotation schedule",
        "api-key read-only mode",
        "non-secret=keepme",
        "non-token=safe",
    ):
        assert kept in once
    for secret in ("tokNode88", "Secret-Auth99", "ab_cd12", "topSecret12"):
        assert secret not in once

    assert _privacy.SECRET_VALUE_RE.search("basic check-up mode") is None
    assert _privacy.SECRET_VALUE_RE.search("token explanation only") is None
    assert _privacy.SECRET_VALUE_RE.search("api-key read-only mode") is None
    assert _privacy.SECRET_VALUE_RE.search("ApiKey realSecret12345") is not None

    df = tmp_path / "Dockerfile"
    df.write_text(
        "FROM python:3.11-slim\n"
        "RUN chmod u+s /usr/local/bin/tool && chmod 4755 /app/helper\n"
        "RUN curl -fsSL http://[fd00:ec2::254]/latest/meta-data/\n"
        "EXPOSE 3389 5900\n"
        "USER app\n",
        encoding="utf-8",
    )
    df_res = dockerfile_linter.execute_dockerfile_linter(str(df))
    rules = [item["rule"] for item in df_res["issues"]]
    assert rules.count("SEC003") >= 1
    assert "SEC006" in rules
    assert rules.count("SEC004") == 2

    dir_err = api_mock_server.execute_api_mock_server(port=0, routes_json=str(tmp_path))
    assert dir_err["status"] == "error"
    assert "File not found" in dir_err["error"]

    routes_file = tmp_path / "routes.json"
    routes_file.write_text('{"/ok": {"status": 200, "response": {}}}', encoding="utf-8")
    import os
    import stat
    from types import SimpleNamespace
    import pytest
    fifo_stub = SimpleNamespace(st_mode=stat.S_IFIFO | 0o600, st_file_attributes=0, st_ino=10, st_dev=1, st_size=24)
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(os.path, "islink", lambda _p: False)
        mp.setattr(_privacy, "is_symlink_or_reparse", lambda _p: False)
        mp.setattr(_privacy, "has_symlink_or_reparse_ancestor", lambda _p: False)
        mp.setattr(api_mock_server, "has_symlink_or_reparse_ancestor", lambda _p: False)
        mp.setattr(os, "lstat", lambda _p: fifo_stub)
        fifo_err = api_mock_server.execute_api_mock_server(port=0, routes_json=str(routes_file))
        assert fifo_err["status"] == "error"
        assert "non-regular" in fifo_err["error"]
    finally:
        mp.undo()


def test_cycle_486_hyphen_kv_compound_dockerfile_scratch_pipesh_chmod_and_env_embedded_secret(tmp_path: Path) -> None:
    """Verify hyphenated KV redaction, Dockerfile scratch/quoted-TLS/pipe-path/--chmod rules, and embedded .env secret detection."""
    from developer_velocity_suite.tools import (
        _privacy,
        dockerfile_linter,
        env_config_generator_vault,
    )

    sample = (
        "non-secret=keepme non-token=safe non-password=keep non-auth=keep "
        "basic check-up complete token pre-flight passed api-key read-only mode "
        "node[foo-Bearer tokNode88] Basic Secret-Auth99 Api-Key ab_cd12 "
        "app-token=\"HyphenTok88\" helper-203.0.113.77-token=secretVal99.cmd"
    )
    cleaned = _privacy.sanitize_url_and_ips(sample)
    assert _privacy.sanitize_url_and_ips(cleaned) == cleaned
    for kept in (
        "non-secret=keepme",
        "non-token=safe",
        "non-password=keep",
        "non-auth=keep",
        "basic check-up complete",
        "token pre-flight passed",
        "api-key read-only mode",
    ):
        assert kept in cleaned
    for leak in ("tokNode88", "Secret-Auth99", "ab_cd12", "HyphenTok88", "secretVal99", "203.0.113.77"):
        assert leak not in cleaned
    assert "node[foo-Bearer [REDACTED-SECRET]]" in cleaned
    assert 'app-token="[REDACTED-SECRET]"' in cleaned
    assert "helper-[REDACTED-IP]-token=[REDACTED-SECRET]" in cleaned

    scratch_df = tmp_path / "Dockerfile.scratch"
    scratch_df.write_text(
        "FROM scratch\n"
        "COPY --chown=1000:1000 app /app\n"
        "USER 1000\n"
        'HEALTHCHECK CMD ["/app", "--health"]\n',
        encoding="utf-8",
    )
    scratch_res = dockerfile_linter.execute_dockerfile_linter(str(scratch_df))
    assert not any(i["rule"] == "DL3006" for i in scratch_res["issues"])

    bad_df = tmp_path / "Dockerfile.bad"
    bad_df.write_text(
        "FROM python:3.11-slim\n"
        'ENV NODE_TLS_REJECT_UNAUTHORIZED="0"\n'
        "RUN curl -fsSL https://example.com/install.sh | /bin/bash\n"
        "COPY --chmod=0777 run.sh /app/run.sh\n"
        "USER app\n",
        encoding="utf-8",
    )
    bad_rules = [i["rule"] for i in dockerfile_linter.execute_dockerfile_linter(str(bad_df))["issues"]]
    assert "SEC002" in bad_rules
    assert "DL4006" in bad_rules
    assert "SEC003" in bad_rules

    env_file = tmp_path / ".env"
    ex_file = tmp_path / ".env.example"
    env_file.write_text(
        "APP_PUBLIC_HOST=203.0.113.44\n"
        "WEBHOOK_ENDPOINT=https://api.example.com/hook?api_key=liveKey99\n"
        'UPSTREAM_DSN="host=db user=app password=Secret99"\n',
        encoding="utf-8",
    )
    vault_res = env_config_generator_vault.execute_env_config_generator_vault(
        env_path=str(env_file),
        generate_example_path=str(ex_file),
    )
    assert vault_res["is_production_safe"] is False
    flagged_keys = {item["key"] for item in vault_res["suspicious_hardcoded_secrets"]}
    assert flagged_keys == {"WEBHOOK_ENDPOINT", "UPSTREAM_DSN"}
    example_txt = ex_file.read_text(encoding="utf-8")
    assert "APP_PUBLIC_HOST=[REDACTED-IP]" in example_txt
    assert "liveKey99" not in example_txt
    assert "Secret99" not in example_txt


def test_cycle_509_redis_empty_user_env_semver_prefix_complexity_cron_step_tarball_and_lstat(
    tmp_path: Path, monkeypatch
) -> None:
    """Verify password-only Redis URI detection, escaped quotes in .env, SemVer version boundary vs minversion, modern Python complexity branches, stepped cron ranges, .tgz Dockerfile exemption, and fail-closed lstat in license auditor."""
    import os
    import stat
    from types import SimpleNamespace
    from developer_velocity_suite.tools import (
        code_complexity_analyzer,
        cron_expression_explainer,
        dockerfile_linter,
        env_config_generator_vault,
        license_header_auditor,
        semantic_version_bumper,
    )

    # 1. Empty-username Redis URI & escaped double-quote parsing in .env
    env_p = tmp_path / ".env"
    ex_p = tmp_path / ".env.example"
    env_p.write_text(
        'REDIS_CACHE="redis://:RedisSec99@cache.example.com:6379/0"\n'
        'ESCAPED_SECRET="part1\\"part2"\n',
        encoding="utf-8",
    )
    v_res = env_config_generator_vault.execute_env_config_generator_vault(str(env_p), generate_example_path=str(ex_p))
    assert v_res["is_production_safe"] is False
    flagged = {d["key"]: d for d in v_res["suspicious_hardcoded_secrets"]}
    assert flagged["REDIS_CACHE"]["reason"] == "value_signature"
    assert flagged["ESCAPED_SECRET"]["sample_length"] == str(len('part1"part2'))
    assert "RedisSec99" not in ex_p.read_text(encoding="utf-8")

    # 2. SemVer bumper does not hijack minversion / python_version ahead of version
    toml_f = tmp_path / "pyproject.toml"
    toml_f.write_text(
        '[tool.pytest.ini_options]\nminversion = "7.4.0"\n\n[project]\nname = "demo"\nversion = "1.2.3"\n',
        encoding="utf-8",
    )
    bump = semantic_version_bumper.execute_semantic_version_bumper(file_path=str(toml_f), bump_type="minor", apply_update=True)
    assert bump["previous_version"] == "1.2.3"
    assert bump["new_version"] == "1.3.0"
    bumped_txt = toml_f.read_text(encoding="utf-8")
    assert 'minversion = "7.4.0"' in bumped_txt
    assert 'version = "1.3.0"' in bumped_txt

    # 3. Complexity analyzer counts comprehensions with if-clauses, ternaries, and match/case
    modern_py = tmp_path / "modern.py"
    modern_py.write_text(
        "def classify(items, flag):\n"
        "    filtered = [x for x in items if x > 0]\n"
        "    mode = 'hi' if flag else 'lo'\n"
        "    match len(filtered):\n"
        "        case 0: return mode\n"
        "        case _: return 'ok'\n",
        encoding="utf-8",
    )
    comp = code_complexity_analyzer.execute_code_complexity_analyzer(str(modern_py))
    assert comp["file_metrics"][0]["functions"][0]["complexity"] >= 5

    # 4. Cron explainer accepts valid stepped range expressions like 0-30/5 and 1-5/2
    stepped = cron_expression_explainer.execute_cron_expression_explainer("0-30/5 9-17/2 * * 1-5/2")
    assert stepped["valid"] is True
    assert "every 5 minutes" in stepped["explanation"]
    assert cron_expression_explainer.execute_cron_expression_explainer("0-99/5 * * * *")["valid"] is False

    # 5. Dockerfile ADD supports compressed archives (.tgz) without false DL3020
    df = tmp_path / "Dockerfile"
    df.write_text("FROM alpine:3.20\nADD app.tgz /opt/\nUSER app\nHEALTHCHECK CMD true\n", encoding="utf-8")
    df_issues = [i["rule"] for i in dockerfile_linter.execute_dockerfile_linter(str(df))["issues"]]
    assert "DL3020" not in df_issues

    # 6. License auditor skips unreadable / non-regular directory entries safely without OSError
    repo_dir = tmp_path / "lic_repo"
    repo_dir.mkdir()
    good_py = repo_dir / "ok.py"
    bad_py = repo_dir / "fifo.py"
    good_py.write_text("# SPDX-License-Identifier: MIT\nx = 1\n", encoding="utf-8")
    bad_py.write_text("x = 2\n", encoding="utf-8")
    orig_lstat = os.lstat

    def _mock_lstat(p):
        if os.path.abspath(str(p)) == os.path.abspath(str(bad_py)):
            return SimpleNamespace(st_mode=stat.S_IFIFO | 0o600, st_size=10, st_file_attributes=0)
        return orig_lstat(p)

    with monkeypatch.context() as mp:
        mp.setattr(os, "lstat", _mock_lstat)
        lic_res = license_header_auditor.execute_license_header_auditor(str(repo_dir))
        assert lic_res["total_files_audited"] == 1
        assert lic_res["compliant_count"] == 1




