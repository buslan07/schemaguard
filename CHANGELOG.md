# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[semantic versioning](https://semver.org/).

## [Unreleased]

### Added

- `check`, `rules` and `explain` commands with documented exit codes.
- Twelve rules, SG001 to SG012, for PostgreSQL 10 to 18.
- Text, JSON and SARIF 2.1.0 reports.
- Configuration in `schemaguard.toml` or `pyproject.toml`.
- Inline suppression comments that name a rule.
- A composite GitHub Action and a pre-commit hook.
