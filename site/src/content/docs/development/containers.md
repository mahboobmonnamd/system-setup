---
title: "Containers and Kubernetes"
description: "Use only the engine and credentials allowed in your environment."
sidebar:
  order: 5
---

| Environment | Container tooling | Kubernetes and infrastructure |
|---|---|---|
| Personal Mac | OrbStack | Native kubectl, Helm, OpenTofu |
| Work Mac | Approved engine only, opt-in | Native approved tools, Terraform |
| Isolated Linux | Rootless Podman; Docker CLI and Compose target Podman | No host infrastructure credentials |
| Remote | Provider-managed | Follow employer policy |

Local container engines on macOS use virtualization behind the scenes. An approved container engine does not automatically authorize a general-purpose VM. Check both separately.

**OrbStack licensing:** personal hardware does not make business use free. Check the [application licensing guidance](../../reference/full/applications/) before using OrbStack for employer or client work.

## Work with containers

In the intended environment:

```sh
docker version
docker system df
```

Verify your engine before invoking container commands. The guest supports ARM64 and AMD64 through Rosetta; it does not provide Buildx. Some AMD64 programs require a native remote runner.

Run your normal approved Kubernetes and infrastructure commands from the Mac or an appropriate authorized remote environment. The guest cannot reach private registries, VPN or internal DNS and does not inherit Mac sockets or credentials.

Never delete volumes merely to reclaim disk space. Export and verify important application data using the [backup runbook](../../reference/full/reset/).

See the [full development mode matrix](../../reference/full/development-modes/) and [operating guide](../../reference/full/operating-guide/) for multi-platform builds and container limits.
