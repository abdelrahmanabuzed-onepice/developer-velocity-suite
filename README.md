# Developer Velocity Suite

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776ab)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Portfolio Hub](https://img.shields.io/badge/Portfolio-developer--velocity--suite-0ea5e9)](https://abdelrahmanabuzed-onepice.github.io/#developer-velocity-suite)

A suite of productivity, repository telemetry, release automation, and systems governance tools engineered for senior developer workflows.

## Architecture

```text
[ Developer Workstation & Repos ]
  │   ├── Local Multi-Repo Workspaces
  │   ├── Git Commit Histograms & Logs
  │   ├── Environment Configurations (.env)
  │   └── Dockerfiles & Python Source Trees
  ▼
[ Velocity & Governance Engine ]
  │   ├── Git Commit Velocity & File Churn Hotspot Analyzer
  │   ├── Environment Vault & Secret Leak Auditor
  │   ├── Conventional Commit Changelog Generator
  │   ├── SLOC & Cyclomatic Complexity Profiler
  │   ├── License Header Compliance & Notice Injector
  │   ├── Static Dockerfile Security & Layer Linter
  │   ├── 5-Field Cron Schedule Explainer
  │   ├── Semantic Versioning (SemVer) Auto-Bumper
  │   ├── Lightweight HTTP JSON API Mock Server
  │   └── Multi-Repo Workspace Health Dashboard
  ▼
[ Output Artifacts ]
  ├── Markdown CHANGELOGs & Sanitized .env.example Files
  ├── Complexity & Churn Telemetry Reports
  └── Workspace Synchronization & Health Overview
```

## Tool Inventory

| Tool | Module | Description |
|---|---|---|
| Git Activity Analyzer | `git_repo_activity_analyzer.py` | Measures commit frequency, author velocity, and file churn hotspots |
| Env Config Vault | `env_config_generator_vault.py` | Synthesizes sanitized `.env.example` templates and audits secret leaks |
| Semantic Changelog | `semantic_changelog_generator.py` | Parses Conventional Commits into structured Markdown CHANGELOGs |
| Complexity Analyzer | `code_complexity_analyzer.py` | Computes SLOC, comment ratios, and McCabe cyclomatic complexity |
| License Header Auditor | `license_header_auditor.py` | Verifies and injects standard copyright notices across source files |
| Dockerfile Linter | `dockerfile_linter.py` | Audits Dockerfiles for root execution, unpinned tags, and layer bloat |
| Cron Explainer | `cron_expression_explainer.py` | Validates standard 5-field cron strings and translates to plain English |
| SemVer Bumper | `semantic_version_bumper.py` | Increments major, minor, or patch versions across project manifests |
| API Mock Server | `api_mock_server.py` | Serves mock JSON endpoints with simulated latency for integration tests |
| Repo Health Dashboard | `repo_health_dashboard.py` | Audits multi-repo workspaces for uncommitted work and upstream sync |

## Quickstart

### Installation

```bash
git clone https://github.com/abdelrahmanabuzed-onepice/developer-velocity-suite.git
cd developer-velocity-suite
pip install -e .
```

### Usage Examples

Run via unified CLI dispatcher:

```bash
# Display CLI help
devvelocity-cli --help

# Translate a cron schedule to natural language
devvelocity-cli explain-cron --cron "*/15 0 1,15 * *"

# Analyze code complexity across a directory
devvelocity-cli complexity --target src/

# Audit multi-repo workspace health
devvelocity-cli dashboard --workspace ..
```

Or execute individual tool scripts directly:

```bash
python src/developer_velocity_suite/tools/cron_expression_explainer.py --cron "0 0 * * 0"
```

## Testing

Execute the unit test suite:

```bash
pytest tests/
```

## Author & Bilingual Summary (نبذة عربية)

Abdelrahman Abouzed — [GitHub `@abdelrahmanabuzed-onepice`](https://github.com/abdelrahmanabuzed-onepice) • [Portfolio Hub (`#developer-velocity-suite`)](https://abdelrahmanabuzed-onepice.github.io/#developer-velocity-suite) • [everyday-dev-tools](https://github.com/abdelrahmanabuzed-onepice/everyday-dev-tools) • [daily-automations](https://github.com/abdelrahmanabuzed-onepice/daily-automations).

**بالعربية:** حزمة أدوات إنتاجية المطورين لإدارة ملفات البيئة السرية، تدقيق ملفات Docker، فحص صحة مستودعات Git، وأتمتة مهام التطوير اليومية بأمان.
