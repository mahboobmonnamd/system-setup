---
title: "Native Mac development"
description: "Develop directly on your Mac without installing Lima."
sidebar:
  order: 2
---

Open Seyal or Terminal and keep your source in `~/Developer`. Clone the project using its approved remote and verify your Git identity.

```sh
cd ~/Developer/YOUR_REPO
git status -sb  # Run inside your project checkout
```

From the setup checkout, run `make dev` and open a new Zsh shell, then `make dev-check`. This provisions and validates native Rust, Node, Go and Python defaults without Lima. Use a reviewed project-specific toolchain, then run the project's normal build and test commands. Existing defaults are preserved; project-specific dependencies are still the project's responsibility.

Native macOS is the right environment for:

- Xcode, Apple SDKs, simulators, signing and physical-device testing.
- VPN, internal DNS, employer-approved registries and Kubernetes access.
- Human-operated terminal workflows, including project-specific runtimes.

Xcode and Android Studio are optional, not prerequisites. Install only when a concrete workload requires them. Use native tools for iOS/macOS work instead of an automatic guest-to-host execution bridge.

If you need AI assistance, first read [AI agent environment selection](../../ai-agents/). Native agents do not have the guest's confidentiality boundary.
