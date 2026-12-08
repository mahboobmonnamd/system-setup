---
title: "Health and monitoring"
description: "Inspect the workstation and optional guest without changing it."
sidebar:
  order: 2
---

## Mac

From the setup checkout:

```sh
make health
make check PROFILE=personal
```

Use `PROFILE=work` if appropriate. Review disk usage, local worktrees and package inventory.

## Linux guest (optional)

From the Mac:

```sh
devctl status
devctl logs
```

Inside Linux, `ws top` shows live tasks, resource usage, containers and provider usage where supported. It is read-only.

The optional Mac DevMonitor displays guest metrics. See the [desktop monitor guide](../../reference/full/monitor/) for install, status, usage and privacy details. A monitor is not a replacement for admission and qualification.

See the [full operating guide](../../reference/full/operating-guide/) for diagnostics and storage details.
