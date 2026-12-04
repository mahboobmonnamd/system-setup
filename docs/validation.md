# Qualification record

## Repeatable commands

Run these from the reviewed checkout. Unit fixtures use Python 3.11 or newer. Production host management uses the macOS Command Line Tools Python. ShellCheck is a verification dependency.

```sh
python3 -B -m unittest discover -s tests -p 'test_*.py'
shellcheck scripts/bootstrap.sh vm/accept.sh vm/provision.sh tests/recovery-macos.sh
bash tests/recovery-macos.sh
./scripts/devctl up
./scripts/devctl qualify
python3 tests/live_vm.py --disposable
./scripts/devctl qualify
./scripts/devctl stop
```

Use the live smoke only with an expendable guest: it creates synthetic data and stops and restarts the selected VM. The offline recovery rehearsal creates its own encrypted disk and scratch Git repository. No provider credential is required for either test.

## Operator acceptance

| Gate | Required observation |
| --- | --- |
| Host installation | On a fresh supported Mac, run the reviewed bootstrap twice. Only the host bundle and dependencies are installed. New shells do not automatically start agents or source the old secret environment. |
| Guest boundary | Check identity, groups, denial of sudo, host shares, raw sockets, host credentials and service exposure. Run the live loopback and port probes. Repeat after stop/start. |
| Resource limits | Verify the managed mounted image is 48 GiB, the VM disk 30 GiB, and the VM configured for four CPUs and 8 GiB memory. Check a low-space admission denial and ability to copy a stopped image. |
| Development | Complete local clone, edit, compile, test and export/push on a scratch repo. Enroll a limited provider project in the guest. Run one real agent request, check actual model access, and verify repository credential scope/revocation on the provider. Run project-specific macOS builds externally. |
| Lifecycle | Active work and release grace survive cleanup. Expired caches disappear. Unpublished source, ignored files, stash and local commits survive restart and collection. |
| Recovery | Verify the encrypted synthetic rehearsal, then restore representative personal files, guest data and native application state from the actual external backup. Record results privately. |

## Recorded evidence

Results for the current implementation and remaining operator gates are recorded below.
