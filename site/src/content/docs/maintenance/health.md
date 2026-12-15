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

Inside Linux, use `top`, `podman stats` and `df -h` for processes, containers and disk. Use `btop` on the Mac. These are not a replacement for admission and qualification.

See the [full operating guide](../../reference/full/operating-guide/) for diagnostics and storage details.
