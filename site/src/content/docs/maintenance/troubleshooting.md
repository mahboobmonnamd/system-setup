---
title: "Troubleshooting"
description: "Start with safe diagnostics and the relevant recovery guide."
sidebar:
  order: 4
---

| Symptom | First action |
|---|---|
| Mac tools missing | [Verify setup](../../getting-started/verify/) |
| Guest readiness failure | Mac: `devctl status`, `devctl logs` |
| Empty default Lima instance list | Mac: `devlist` shows the managed guest |
| Maintenance blocked | Mac: `devctl recover`, then the [recovery runbook](../../reference/full/maintenance-recovery/) |
| Detached agent | [Session recovery](../../ai-agents/sessions/) |
| Missing or expired guest GitHub cache | Mac: inspect status and follow [credential renewal](../../reference/full/install/#renew-expired-credentials) |
| Unexpected GitHub 403 | Check the selected owner, token expiry, repository permissions and organization approval |
| Lost files or history | [Restore from backup](../backup/) |

If admission refuses a new shell, do not reset the guest or weaken protections to gain entry. `devctl recover` without options is read-only; termination requires explicit confirmation and can lose unsaved work.

If a provider token is compromised, revoke it at the provider and follow the [full credential recovery procedure](../../reference/full/install/#renew-expired-credentials). Clearing a local cache alone does not revoke the token.

Record exact versions, errors and results without exposing secrets. See [full operating diagnostics](../../reference/full/operating-guide/) and the [command reference](../../reference/full/commands/).
