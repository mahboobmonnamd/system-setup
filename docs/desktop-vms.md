# Desktop OS testing with UTM

UTM is an optional human-operated desktop VM tool for GUI applications, installers, permissions, display/input and OS compatibility. Keep OrbStack for containers and Lima (`make vm`, `devctl`) for the managed agent guest. UTM does not inherit Lima's firewall, credentials or isolation contract. Do not run unattended privileged agents or untrusted malware in these test VMs.

## Install only when needed

On an Apple Silicon Mac in a native ARM64 shell, from the setup checkout:

```sh
make utm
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
