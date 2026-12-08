---
title: "Backup, restore and reset"
description: "Protect personal data and unpublished work before reinstalling or deleting anything."
sidebar:
  order: 5
---

:::danger[Do not erase until a real restore succeeds]
A Git push, green CI run or existence of a backup does not prove you can recover everything. The owner must authorize erasure after a verified restore and required workflow checks. Follow the complete [reset and recovery runbook](../../reference/full/reset/).
:::

## Before a backup

- Save host and guest source, all worktrees, refs, stashes, dirty, ignored and untracked files.
- Inventory personal documents, vaults, databases, container volumes, app data and cloud-only files.
- Retrieve account recovery information, keys, backup passwords and required signing identities securely from another device.
- Save work and stop writers before copying. Export application data and database dumps consistently.

## Prove it works

Restore representative files, complete repositories with linked worktrees and application data to a different location. Compare the results, restore a database into an isolated instance and verify access to critical accounts. Record failures privately and address them before erasure.

Guest work is separate: ordinary clones and conversation data need their own encrypted backup. Managed-task archive procedures and restore rehearsals are in the [workspace guide](../../reference/full/guest-workspace/). A VM disk copy is not a verified restore process.

## Reinstall

Keep the old verified backup disconnected during installation. Use the [Mac installation guide](../../getting-started/install/), restore files selectively and [verify the restored environment](../../getting-started/verify/). Complete a new encrypted backup before retiring the old one.

Follow the detailed [recovery runbook](../../reference/full/reset/) rather than relying on this brief checklist for destructive procedures.
