---
title: "Language runtimes"
description: "Use the project’s runtime versions instead of global assumptions."
sidebar:
  order: 3
---

**Runs on:** Mac or Linux independently.

On the Mac, [developer profiles](../../mac-setup/profiles/) provision the selected runtimes through mise (Node 24, stable Go, Python 3.13 and Zig latest user defaults) and Rustup (stable Rust, Cargo, Clippy and Rustfmt). The general developer profile does not install language runtimes by default. Existing user defaults are preserved. Open a new Zsh shell and run the project's normal build and tests. The legacy `make dev` / `make dev-check` pair provisions and checks all four runtimes. The optional Linux guest provisions its own mise and tool binaries; install project runtimes separately. Review the project's mise configuration and lockfile before trusting it; never auto-trust every checkout.

Inside the intended project:

```sh
mise --version
mise install
```

For a project using Node:

```sh
mise exec -- node --version
```

Run the project's own build and test commands. Use project-pinned Rust, Go and other toolchains rather than overriding them globally. Rustup selects the version from `rust-toolchain.toml`; do not set a global mise Rust version unless explicitly coordinating the two managers. Use `mise use --global node@24` to select a personal Node default, or `mise use node@24` in a reviewed project when intentionally updating its configuration. A Mac install does not install binaries inside Linux.

See the [full agent workflow](../../reference/full/agent-workflow/) for browser testing, terminal behavior and runtime details.
