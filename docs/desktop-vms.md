# Desktop OS testing with UTM

UTM is an optional human-operated desktop VM tool for GUI applications, installers, permissions, display/input and OS compatibility. Keep OrbStack for containers and Lima (the Lima tool, `devctl`) for the managed agent guest. UTM does not inherit Lima's firewall, credentials or isolation contract. Do not run unattended privileged agents or untrusted malware in these test VMs.

## Install only when needed

On an Apple Silicon Mac in a native ARM64 shell, from the setup checkout:

```sh
make setup ADD=utm
brew info --cask utm
utmctl list
open -a UTM
```

This installs the [Homebrew UTM cask](https://formulae.brew.sh/cask/utm), not a VM or OS image. UTM 5.x is the baseline for the GPU and snapshot instructions below; verify the installed version in About UTM. Do not enable login launch. Work Macs need explicit IT approval for general-purpose VMs, independent of container approval.

## On-demand profiles

Create only the VM needed, using UTM's own creation wizard. These are repeatable settings, not downloaded VM appliances. Choose **Virtualize**, not Emulate, and ARM64/aarch64 media. For GPU tests use QEMU (do not enable Apple Virtualization for Linux). Names are suggestions; disks are virtual capacity, not guaranteed host space reservations.

| Profile | CPU | RAM | Disk capacity | Use |
|---|---:|---:|---:|---|
| ubuntu-desktop-arm64 | 4 | 4 GiB | 40 GiB | Linux GUI, Wayland, installers, OpenGL/Vulkan |
| windows-11-arm64 | 4 | 8 GiB | 80 GiB | Windows ARM64 GUI, installers, DirectX |
| fedora-desktop-arm64 (alternative) | 4 | 4 GiB | 40 GiB | RPM, SELinux, newer graphics stack |
| macos-clean (alternative) | 4 | 8 GiB | 80 GiB | Clean macOS installs, permissions, upgrades |

On a 16 GiB Mac, keep at least 6 GiB for the host and run one desktop VM at a time. Stop idle Lima and container workloads yourself if necessary; never stop active work automatically. Check Activity Monitor memory pressure and `df -h` before starting; reserve enough disk for the installer, maximum virtual disk growth and snapshots, plus host working space. Reduce CPU/RAM if needed but respect guest minimum requirements. Shut guests down before changing resources or upgrading UTM. No VM starts automatically.

### Ubuntu Desktop ARM64

1. Download the standard desktop ARM64 ISO from [Ubuntu's 26.04 LTS release directory](https://cdimage.ubuntu.com/releases/26.04/release/), not AMD64 or Raspberry Pi media. Verify the matching SHA256SUMS against its signed SHA256SUMS.gpg using Ubuntu's [verification procedure](https://tutorials.ubuntu.com/tutorial/tutorial-how-to-verify-ubuntu). Do not proceed on a mismatch.
2. UTM → New → Virtualize → Linux. Use the QEMU backend, select the verified ISO as boot media, enter the profile resources and leave the shared directory empty. Save as `ubuntu-desktop-arm64`.
3. With the VM stopped, review settings against the security checklist below. For acceleration select a GPU-capable QEMU display (for example `virtio-gpu-gl-pci`). In UTM preferences select Default or ANGLE (Metal) renderer and enable the Vulkan driver if Vulkan is needed.
4. Start the VM, install Ubuntu Desktop on its virtual disk with a test-only user, eject the installer and reboot. Apply updates, then run the GPU checks below; use VirGL for the desktop itself.

### Windows 11 ARM64

1. Download an ARM64 ISO from [Microsoft](https://www.microsoft.com/en-us/software-download/windows11arm64). On the Mac run `shasum -a 256 PATH_TO_ISO` (quote the actual path) and compare against Microsoft's Verify your download value for the exact edition/language. Obtain a valid Windows licence; the hypervisor does not confer one.
2. UTM → New → Virtualize → Windows. Use the profile resources and verified ISO. Select Windows 10 or higher and install drivers/SPICE tools as in the [UTM Windows guide](https://docs.getutm.app/guides/windows/). Leave the shared directory empty.
3. Review the security checklist. Keep Windows security requirements enabled; do not bypass TPM, Secure Boot or activation requirements. Start the VM and complete normal Windows Setup with a dedicated test identity if required. Eject the installer after installation.
4. Apply Windows updates, install the official UTM guest tools from UTM's virtual CD, and restart. If testing GPU acceleration, choose the experimental graphics driver offered by UTM on a fresh install, use a GPU-supported display and keep the renderer at Default or ANGLE (Metal). Check the actual graphics API before accepting the VM for GPU testing.

### Alternatives

- Fedora: acquire the aarch64 Workstation live ISO from [Fedora](https://fedoraproject.org/workstation/download/) and follow its signed checksum instructions. Use the Ubuntu QEMU profile as a template; install Fedora rather than Ubuntu.
- macOS: use Virtualize → macOS 12+ and UTM's automatic Apple IPSW download; see [macOS guest support](https://docs.getutm.app/guest-support/macos/). Use the Apple virtualization backend, not QEMU. Check Apple licence/host compatibility. Metal availability and snapshot support depend on host/guest versions; do not assume native-equivalent GPU support.

## Security checklist (before first boot and before each test)

These settings are applied manually in UTM; installation alone does not enforce them.

- Network: start with the network device disabled for offline tests. For updates/downloads use Shared Network (NAT), not Bridged, with no port forwards; enable Isolate Guest from Host when available. NAT alone is **not** a host or LAN security boundary; disconnect again before running a build that should not reach the host/LAN. Do not rely on Host Only to protect the host.
- Disable shared directories, clipboard sharing, USB redirection and any guest-to-host integration not needed. Never map the home directory, source checkout, SSH agent, container socket or credentials.
- For artifact transfer prefer a verified read-only ISO or a temporary dedicated read-only share if supported. Unshare before testing. Never expose credentials; use synthetic test data and separate non-production accounts. Clipboard tests use a temporary non-secret value and explicitly enable/disable sharing as needed.
- Keep host and guest patched, retain OS security features and guest firewalls. Do not disable Gatekeeper or install arbitrary guest driver packages. A desktop VM is not a hardened sandbox for hostile code.

See [UTM network](https://docs.getutm.app/settings-qemu/devices/network/network/) and [sharing](https://docs.getutm.app/settings-qemu/sharing/) settings.

## GPU qualification

A virtual GPU can use the host GPU; it is not native passthrough. UTM 5.x supports VirGL OpenGL and Venus Vulkan 1.3 with compatible Linux drivers, and experimental Windows DirectX via guest tools (DX11 DXMT; DX12 D3DMetal only where available; D3DMetal requires Rosetta on Apple Silicon). See [display](https://docs.getutm.app/settings-qemu/devices/display/), [Linux guest drivers](https://docs.getutm.app/guest-support/linux/) and [5.x release notes](https://docs.getutm.app/updates/v5.0/). A GPU-capable card is necessary but not sufficient.

Ubuntu (inside guest):

```sh
uname -m
sudo apt update
sudo apt install mesa-utils vulkan-tools
glxinfo -B
vulkaninfo --summary
```

Confirm aarch64, an accelerated VirGL renderer for OpenGL, and a usable Venus/VirtIO Vulkan GPU if the application requires Vulkan. Reject CPU/software devices such as llvmpipe, lavapipe or SwiftShader for GPU qualification, even if an API is listed. Vulkan desktop rendering is not currently supported by UTM; use VirGL desktop rendering and test Vulkan at application level.

Windows (inside guest): check Settings → System → About for ARM64, Device Manager → Display adapters for the installed virtual graphics driver, and run `dxdiag`. Confirm the required Direct3D feature level and that the application selects a hardware-accelerated adapter rather than WARP/Microsoft Basic Render Driver. A listed API or driver alone is insufficient.

Run the actual application, record its selected adapter/backend and check resize, HiDPI, keyboard input, font rendering, multiple windows and sustained redraw. Record host/guest OS, UTM and driver versions, profile resources and evidence. If acceleration fails, mark GPU tests blocked; ordinary installer/UX tests may still be useful. Native ARM64/AMD64 hardware remains necessary for release-level GPU/performance claims. No CUDA or native Metal passthrough is promised.

## Clean snapshots and lifecycle

After updates and guest driver checks, shut down the guest normally. Select the VM → Snapshots → New, name it `clean-baseline` and verify it exists. Install the test build, run tests, export only non-secret test results, shut down, and explicitly restore the baseline before the next test. Restore discards changes; save needed work first. Check that the guest boots and the test app is absent. For guests without the Snapshots tab, keep a powered-off VM clone/backup instead; never copy an active VM. Snapshots exclude external/removable drives and are not backups. Keep snapshots bounded; remove only confirmed disposable ones.

See [UTM snapshots](https://docs.getutm.app/advanced/snapshots/) for backend/OS support (QEMU on macOS; Apple backend requires macOS 27+).

Use the UTM GUI to create, edit, start, shut down, snapshot and restore. `utmctl list` is a read-only inventory; use `utmctl --help` for the installed version's lifecycle commands. No ISO downloads, unattended installations, licence acceptance, graphics changes, destructive restores, VM imports or starts are scripted by this repository. VM bundles, images and test artifacts stay outside the checkout. These profiles have not yet been live-qualified on an Apple Silicon Mac; complete the checklist before relying on them.

## Qualification proposal: privileged automated testing

**Status: proposed, not qualified.** Keep the manual-only operating mode above until
the applicable gates below pass on the actual Mac. The goal is to let an agent
administer its disposable guest (including installing services and testing OS
permissions) without giving it authority over the Mac, the managed Lima guest,
containers, or other machines. This is not a sandbox for hostile malware.

Use UTM first, not a second VM manager. It covers macOS via Apple Virtualization
and Linux/Windows ARM64 via QEMU. Keep the existing Lima guest for ordinary
contained Linux development; do not grant its agent root or change its contract.
A desktop VM is a separate trust domain. Do not connect it to the host's
OrbStack engine or Kubernetes cluster, even temporarily.

### Required workloads

| Workload | Qualification environment | Remaining release requirement |
|---|---|---|
| macOS native GUI/terminal, permissions, install/update/uninstall, SSH fixtures | Clean macOS UTM guest, including Accessibility and Screen Recording where required | Native Apple Silicon hardware for GPU, input latency, battery and performance conclusions |
| Backend, root-required services, container/Kubernetes and network integration tests | Disposable Linux UTM guest; self-contained synthetic services and test credentials | Native target-architecture/load tests for release performance |
| Web | Existing Lima for headless builds/tests; graphical Linux/Windows/macOS guests for actual browser UI including Safari on macOS | Supported browser/OS matrix; real devices for mobile browser behavior |
| iOS / iPadOS | macOS UTM guest with supported Xcode and Simulator, if qualified | Test device(s) for hardware, sensors, camera, push, signing and performance |
| Android | Build, lint and unit tests in an appropriate guest; test device or approved device service for instrumentation | Real device coverage; hardware-accelerated Android Emulator inside another VM is not supported |
| Windows/Linux graphical compatibility | ARM64 QEMU guests, only when needed | Actual target architecture and graphics API for release assertions |

Apple documents [Xcode CLI tools](https://developer.apple.com/documentation/xcode/xcode-command-line-tool-reference)
and Google explicitly documents [Android Emulator acceleration restrictions](https://developer.android.com/studio/run/emulator-acceleration).
Nested virtualization support alone does not qualify an emulator. For iOS, use
`xcodebuild` and `xcrun simctl` in the clean guest: install the supported SDK/runtime,
boot a simulator, build and run a sample, execute a UI test, capture a screenshot,
exercise permissions, and restore the baseline. A device list alone is not a pass.
Record the rendering backend and any unavailable capability. Use test-only identities
and signing material; never attach a personal phone or copy production keys to an
agent guest. Increase the macOS guest disk (start with 120–150 GiB virtual capacity
for Xcode) and RAM only as host capacity permits. This is a sizing suggestion,
not a required allocation or a benchmark.

### Security and lifecycle acceptance gates

A privileged guest can change its own firewall, DNS and routes. The restriction
must therefore be enforced **outside** that guest, with a supported host/network
control whose scope is the particular VM and whose failure is closed. Do not
change the Mac's normal networking globally, weaken host security, or share
private host services. Review the actual backend and host version:
[Apple backend networking](https://docs.getutm.app/settings-apple/devices/network/)
and [QEMU networking](https://docs.getutm.app/settings-qemu/devices/network/network/)
have different controls; Shared Network is not a security boundary. A QEMU
host-isolation setting alone does not establish denial of every LAN route.

Use controlled dummy endpoints, not probes of real household/company resources.
Install/update known-good guest software before the test, then detach any import
media and remove integration features. The controller and evidence store remain
outside the test guest; a guest's own log is not proof of its isolation. Treat guest-produced artifacts as untrusted data: bound and validate inputs, never execute them on the host, and redact secrets.

| Gate | Required evidence (each used backend/OS combination) |
|---|---|
| P01 — Clean identity and data | Verify official media and versions; no mounts, writable shares, shared clipboard, USB forwarding, host sockets, SSH agent, host credentials, saved browser sessions or production signing keys. Use unique synthetic canaries and show they are not visible from the guest. |
| P02 — Offline boundary | Disable the virtual network device; guest cannot reach a controlled host/LAN or external endpoint. Reboot/restore and repeat. Offline is a valid limited mode, not proof of online isolation. |
| P03 — Online boundary | Document the specific external deny/allow policy. From an administrator/root test session deny access to controlled endpoints representing host addresses and gateway services (including forwarded loopback), LAN/private ranges, VPN, other VMs, link-local/metadata and management networks over IPv4 and IPv6. Also deny unsolicited inbound connections. Check DNS, direct IP and route changes; exercise synthetic source-address spoofing where the backend supports it. Verify denial with external logs while the guest's own firewall is relaxed and its routes/DNS are changed in the disposable fixture; restore afterwards. |
| P04 — Required egress | With the same P03 policy, demonstrate the selected AI service and required public dependency registries work; deny a separate controlled unapproved public destination. Fail closed for unknown destinations, DNS failures, IPv6, host reboot, VPN/network changes or absent enforcement. Use dedicated least-privilege test/service credentials and a budget; allowed HTTPS destinations can still receive guest data. No secrets or private source beyond what the authorized service may receive. |
| P05 — Guest privilege | Demonstrate administrator/root can install a sample app/service, change guest settings, exercise permissions and uninstall it without changing the host, Lima or other VM policies. Re-run P01–P04 as applicable. |
| P06 — Repeatability | Two clean create/clone, run, collect, shutdown, restore/delete cycles; test interrupted run, failed boot and failed reset. Verify the baseline and other VMs remain unchanged; no automatic destructive action on unrecognized IDs. Verify clean boots and no retained test credential or app. |
| P07 — Automation | Qualify the installed UTM version's documented CLI/scripting for inventory, exact VM identity, start/stop, guest readiness, controlled command/UI test execution, timeout, artifact collection and reset. Use an explicit run target with no host credentials, no host admin prompt available to the agent, and a reviewed controller outside the guest. Record unsupported actions as manual steps rather than bypass security. |
| P08 — Graphics, mobile and resources | Run the workload-specific tests above, including the GPU checks. Measure clean boot/reset time, actual backend/API, responsiveness, host memory pressure and disk growth; preserve host usability. Compare representative performance on reviewed native builds separately. Do not call software rendering or virtual benchmarks native performance. |

For online privileged use, P01–P07 must pass (including online security and
network-change/restart evidence); P08 must pass for each claimed workload. An
offline run must meet the relevant gates with the network disconnected, and cannot
qualify online agents. Do not test unknown/malicious code, expose real endpoints,
or disable host protections to make a gate pass. If evidence is missing, keep
the existing human-operated/offline limitations. Re-qualify following changes to
UTM, host/guest OS, backend, network/VPN, integration or automation settings.

### Automation and decision record

[UTM scripting](https://docs.getutm.app/scripting/scripting/) and
[reference](https://docs.getutm.app/scripting/reference/) describe supported CLI
and AppleScript operations. Check the installed version, rather than assuming
feature parity across backends. Use a powered-off clone when a snapshot or
[disposable session](https://docs.getutm.app/advanced/disposable/) is unsupported;
Apple Virtualization snapshot/disposable support requires a sufficiently new host
as documented by UTM. A clone/reset may still preserve external resources; verify P06.

Record one row per gate and workload: date, exact host/guest/UTM/driver versions,
backend, settings/policy revision, VM ID, resources, synthetic fixtures, expected
and observed outcomes, evidence path, pass/fail/blocked, and limitations. Store
redacted results outside the checkout; never include credentials. No live
qualification results are claimed by this proposal.

Adopt no new VM manager now. If UTM passes the required gates, it remains the
only desktop VM tool. If a required **macOS/Linux** online isolation or automation
gate fails after checking supported controls, evaluate [Tart](https://github.com/openai/tart)
against that same gate set, including its [host-side softnet filter](https://github.com/openai/softnet),
licence, host privileges, resource/clone behavior and maintenance effort. Do not assume
its default rules deny the gateway or arbitrary public egress. Tart is not a Windows
substitute; a required Windows failure needs a separately approved environment.
Do not install both speculatively. If neither qualifies, use a suitably isolated
remote environment instead. No privileged agent provisioning, VM automation,
or guest/host security changes are enabled by this document.
