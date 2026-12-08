---
title: "Update and upgrade"
description: "Apply the needed updates without interrupting existing work."
sidebar:
  order: 3
---

Inspect local changes before pulling a reviewed revision. Update only the affected component.

| Change | Action |
|---|---|
| Documentation | Pull the change; no provisioning |
| Mac configuration | `make host-config stow`, then reload the affected shell/app |
| Mac monitor | `make monitor`, then relaunch |
| Guest changes | Schedule idle maintenance and run `devctl up` |

## Guest updates (Mac)

Start with:

```sh
devctl status
devctl recover
```

Both are inspection commands. Save work, gracefully close guest workloads and host clients, and only then use the normal maintenance command. `devctl reconnect` never starts or provisions the guest; use an existing connection if appropriate.

If an update is blocked, follow the [maintenance recovery runbook](../../reference/full/maintenance-recovery/). Do not bypass lifecycle checks or force-stop the VM. Requalify before using it for new autonomous work. Before a VM template or major Lima upgrade, [archive and verify your work](../backup/).

See [workspace updates](../../reference/full/guest-workspace/#updates-and-maintenance) and [disposable guest qualification](../../reference/full/development-reliability/) for details.
