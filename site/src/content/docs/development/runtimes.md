---
title: "Language runtimes"
description: "Use the project’s runtime versions instead of global assumptions."
sidebar:
  order: 3
---

**Runs on:** Mac or Linux independently.

On the Mac, `make dev` installs mise. The optional Linux guest provisions its own mise and tool binaries. Review the project's mise configuration and lockfile before trusting it; never auto-trust every checkout.

Inside the intended project:

```sh
mise --version
mise install
```

For a project using Node:

```sh
mise exec -- node --version
```

Run the project's own build and test commands. Use project-pinned Rust, Go and other toolchains rather than overriding them globally. A Mac install does not install binaries inside Linux.

See the [full agent workflow](../../reference/full/agent-workflow/) for browser testing, terminal behavior and runtime details.
