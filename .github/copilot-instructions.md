# Cosa Local repository instructions

- Cosa Local is a local-only Home Assistant integration. Keep normal operation independent of cloud services. Read `CONTRIBUTING.md` and `SECURITY.md` for project conventions.
- Treat device writes as successful only after reading back the requested state. Do not automatically retry an unconfirmed device write. Run automated tests against fixtures, the Home Assistant test harness, or the synthetic Cosa device.
- Preserve config-entry and statistics migration behavior. Cover changes to stored data with a regression test and keep rollback behavior documented. Keep test diagnostics free of credentials, Wi-Fi details, identifiers, and household data.
- Keep user-facing text in Turkish and English. Update the matching translation keys together. The frontend ships directly from `custom_components/cosa_local/frontend/` without a build step.
- Use the commands in `CONTRIBUTING.md`. Pure Python tests use the Python 3.13 environment; Home Assistant Core tests use the separate Python 3.14 environment. Run the relevant Chromium tests for panel changes. Preserve the names of the required GitHub Actions checks when modifying CI.
- Keep the integration manifest and changelog consistent when preparing a release. Use the existing release workflow for publication after its required tests pass.
