# Working in this repository

The goal is a reliable, lightweight development workstation, not a platform. Prefer an
established tool or a built-in capability over custom code, and add nothing without a
requirement for it.

General working rules and model roles are in
[agents/global/instructions.md](agents/global/instructions.md), which setup installs for
every project. This file only adds what is specific to this repository.

## Before calling work done

```sh
python3 -B -m unittest discover -s tests
shellcheck vm/*.sh scripts/*.sh
```

Changes to `scripts/devctl`, `scripts/workspace.py` or `vm/` also need a live run on a
disposable guest (`python3 tests/live_vm.py --disposable --home DIR`, where DIR is an empty 0700
directory outside your home, such as one under `/private/tmp`) and its result recorded in the
pull request. Never use the owner's own guest under `~/.devbox` for tests.
