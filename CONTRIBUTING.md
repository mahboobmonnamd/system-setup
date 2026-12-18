# Contributing

Small improvements to the existing workstation setup are welcome. Start with a reproducible problem, the affected setup path and a proposed minimal change. Do not add tools solely for catalog coverage.

- Read [repository working rules](AGENTS.md) and [documentation maintenance](docs/CONTRIBUTING.md).
- Use a branch and a focused pull request. Describe affected platforms, configuration changes, failure behavior and validation.
- Keep credentials, personal settings, machine identifiers and private logs out of Git and issue reports. Use local overrides where supported.
- Do not test destructive operations on your primary workstation. Use a disposable environment and follow the recovery guide.
- Run the repository checks in AGENTS.md; for documentation, also build the existing site and validate links as described in the documentation maintenance guide.
- Report actual test results and untested scenarios separately. Do not claim a green CI run proves live isolation.

## Newcomer qualification

We seek five independent developers using supported Apple Silicon Macs. Participation is voluntary; no telemetry is required. Report only sanitized results through GitHub issues.

Record macOS version, architecture, selected profile, reviewed commit, elapsed setup time, failed steps, documentation gaps, and whether a second run preserved intended settings. Verify native runtime smoke tests; for optional VM use, verify guest admission and the documented isolation checks before enrolling credentials. Exercise recovery or removal only on a disposable setup. Never erase a machine for this exercise without verified backups.

Initial targets (not achieved results): five successful installations and repeat runs, no unintended configuration loss, at least three actionable feedback reports, and evidence for two supported configurations.

## Licensing

A repository-wide license has not yet been selected. Do not assume public visibility grants redistribution rights. The maintainer must review existing third-party material and approve the license before the project is promoted as open source.
