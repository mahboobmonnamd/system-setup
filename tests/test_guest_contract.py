import pathlib
import subprocess
import tempfile
import unittest
import tomllib

VM = pathlib.Path(__file__).resolve().parents[1] / "vm"


class GuestContractTests(unittest.TestCase):
    def test_plain_pinned_template(self):
        template = (VM / "lima.yaml").read_text()
        for setting in (
            "vmType: vz", "arch: aarch64", "plain: true", "mounts: []",
            "minimumLimaVersion: 2.3.0", "hostLoopback: false",
            "propagateProxyEnv: false", "forwardAgent: false",
            "loadDotSSHPubKeys: false",
        ):
            self.assertIn(setting, template)
        self.assertRegex(template, r"digest: sha256:[0-9a-f]{64}\b")

    def test_firewall_drops_by_default(self):
        policy = (VM / "nftables.conf").read_text()
        for hook in ("input", "output", "forward"):
            self.assertRegex(policy, rf"hook {hook} [^;]*; policy drop;")
        self.assertIn("meta nfproto ipv6 counter name blocked_v6 drop", policy)
        for network in ("10.0.0.0/8", "169.254.0.0/16", "192.168.0.0/16", "100.64.0.0/10"):
            self.assertIn(network, policy)
        self.assertLess(policy.index("@blocked_ipv4"), policy.index("tcp dport { 80, 443 }"))
        # Replies on the SSH connection that is provisioning the guest must pass, or
        # first provisioning hangs; only root's port 22 is let through.
        self.assertLess(policy.index("meta skuid 0 tcp sport 22 accept"), policy.index("@blocked_ipv4 counter"))
        self.assertEqual(policy.count("sport 22"), 1)

    def test_provision_records_firewall_and_handles_missing_cleanup_directory(self):
        provision = (VM / "provision.sh").read_text()
        self.assertIn("nft -s list table inet devbox", provision)
        self.assertIn("/var/lib/devbox/firewall.nft", provision)
        self.assertNotIn("devbox-workspace-clean", provision)
        self.assertLess(provision.index("firewall.nft"), provision.index("ready.new"))

    def test_provision_denies_agent_ssh_and_resolves_guest_hostname(self):
        provision = (VM / "provision.sh").read_text()
        self.assertIn("DenyUsers agent", provision)
        self.assertIn("sshd -t", provision)
        self.assertIn("systemctl try-reload-or-restart ssh.service", provision)
        self.assertIn("manage_etc_hosts: false", provision)
        self.assertIn("127.0.1.1", provision)

    def test_accept_checks_sudo_listing_text_and_real_rejection(self):
        accept = (VM / "accept.sh").read_text()
        self.assertIn("LC_ALL=C /usr/bin/sudo -n -l -U agent", accept)
        self.assertIn("User agent is not allowed to run sudo on", accept)
        self.assertIn("run_agent /usr/bin/sudo -n -- /usr/bin/true", accept)

    def test_system_podman_socket_and_service_are_masked(self):
        provision = (VM / "provision.sh").read_text()
        accept = (VM / "accept.sh").read_text()
        self.assertIn("systemctl mask --now podman.socket podman.service", provision)
        self.assertIn("podman.socket podman.service", accept)
        self.assertIn("== masked", accept)
        self.assertIn("test ! -S /run/podman/podman.sock", accept)

    def test_rootless_smoke_uses_digest_pinned_image(self):
        accept = (VM / "accept.sh").read_text()
        self.assertRegex(accept, r"docker\.io/library/busybox@sha256:[a-f0-9]{64}\b")

    def test_codex_version_and_asset_are_pinned(self):
        provision = (VM / "provision.sh").read_text()
        self.assertIn("codex_version=0.174.0", provision)
        self.assertIn("codex_asset=codex-package-aarch64-unknown-linux-musl.tar.gz", provision)
        self.assertIn("codex-package_SHA256SUMS", provision)
        self.assertIn("codex-package.json bin/codex bin/codex-code-mode-host", provision)
        self.assertIn('fetch_pinned "$codex_release/$codex_asset" "$codex_sha"', provision)

    def test_claude_code_and_herdr_are_pinned_and_updates_disabled(self):
        provision = (VM / "provision.sh").read_text()
        self.assertRegex(provision, r"claude_version=\d+\.\d+\.\d+\nclaude_sha=[0-9a-f]{64}\n")
        self.assertRegex(provision, r"herdr_version=\d+\.\d+\.\d+\nherdr_sha=[0-9a-f]{64}\n")
        for setting in ("DISABLE_AUTOUPDATER", "DISABLE_UPDATES", "/etc/claude-code/managed-settings.json"):
            self.assertIn(setting, provision)

    def test_compose_services_get_a_network_backend_with_name_resolution(self):
        provision = (VM / "provision.sh").read_text()
        packages = provision[provision.index("  aardvark-dns"):].split("\n\n")[0]
        for name in ("netavark", "aardvark-dns"):
            self.assertIn(name, packages.split())

    def test_codex_network_default_is_guest_only_and_does_not_replace_user_config(self):
        provision = (VM / "provision.sh").read_text()
        accept = (VM / "accept.sh").read_text()
        body = provision.split("<<'DEVBOX_CODEX_SYSTEM'\n", 1)[1].split("\nDEVBOX_CODEX_SYSTEM", 1)[0]
        self.assertEqual(tomllib.loads(body), {"sandbox_workspace_write": {"network_access": True}})
        host = tomllib.loads((VM.parent / "agents/codex-config.toml").read_text())
        self.assertIs(host["sandbox_workspace_write"]["network_access"], False)
        self.assertEqual(host["sandbox_mode"], "workspace-write")
        self.assertEqual(host["approval_policy"], "on-request")
        self.assertIn('cmp -s "$scratch/codex-system.toml" /etc/codex/config.toml', provision)
        self.assertIn('install -o root -g root -m 0644 "$scratch/codex-system.toml" /etc/codex/config.toml', provision)
        self.assertFalse((VM.parent / "scripts/host_config.sh").exists())
        self.assertIn("run_agent test ! -w /etc/codex/config.toml", accept)
        self.assertIn('sandbox_mode=\\"workspace-write\\"', accept)
        self.assertIn("https://api.github.com/", accept)

    def test_codex_sandbox_uses_packaged_apparmor_profile(self):
        provision = (VM / "provision.sh").read_text()
        accept = (VM / "accept.sh").read_text()
        self.assertIn("/usr/share/apparmor/extra-profiles/bwrap-userns-restrict", provision)
        self.assertIn("apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict", provision)
        self.assertIn("/usr/local/bin/codex sandbox -- /usr/bin/true", provision)
        self.assertIn("codex sandbox -- /usr/bin/true", accept)
        self.assertIn("apparmor_restrict_unprivileged_userns) == 1", accept)

    def test_codex_probe_scopes_cleanup_and_preserves_failed_cleanup_home(self):
        accept = (VM / "accept.sh").read_text()
        probe = accept[accept.index("probe_home=$(run_agent"):accept.index("[[ $(stat -c '%u:%g:%a' /usr/local/bin/agent-capabilities)")]
        harness = r"""
set -euo pipefail
trace=$1
mode=$2
agent_uid=1001
run_agent() {
  printf '%s\n' "$*" >> "$trace"
  case "$1" in
    mktemp) echo /home/agent/.codex-probe.ABC12345 ;;
    systemd-run) [[ $mode != probe-fails ]] ;;
    systemctl)
      if [[ $2 == --user && $3 == stop ]]; then
        [[ $mode == success || $mode == probe-fails ]]
      elif [[ $mode == collected ]]; then
        echo not-found
        return 1
      else
        echo loaded
      fi
      ;;
    rm) : ;;
    *) return 99 ;;
  esac
}
"""
        for mode in ("success", "collected", "probe-fails", "cleanup-fails"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                trace = pathlib.Path(tmp) / "trace"
                result = subprocess.run(
                    ["bash", "-c", harness + probe, "probe", str(trace), mode],
                    capture_output=True, text=True,
                )
                calls = trace.read_text()
                unit = "devbox-codex-probe-ABC12345.service"
                self.assertIn(f"systemd-run --user --wait --pipe --collect --quiet --unit={unit}", calls)
                self.assertIn("--property=KillMode=control-group", calls)
                self.assertIn("--property=RuntimeMaxSec=170s", calls)
                self.assertIn("CODEX_HOME=/home/agent/.codex-probe.ABC12345", calls)
                stop = f"systemctl --user stop {unit}"
                remove = "rm -rf -- /home/agent/.codex-probe.ABC12345"
                self.assertIn(stop, calls)
                if mode == "cleanup-fails":
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn(remove, calls)
                    self.assertIn("retaining", result.stderr)
                else:
                    self.assertEqual(result.returncode, 1 if mode == "probe-fails" else 0)
                    self.assertLess(calls.index(stop), calls.index(remove))

    def test_amd64_runs_through_a_read_only_translation_share(self):
        provision = (VM / "provision.sh").read_text()
        accept = (VM / "accept.sh").read_text()
        self.assertIn("mount -t virtiofs -o ro,nosuid,nodev vz-rosetta", provision)
        self.assertIn("/proc/sys/fs/binfmt_misc/register", provision)
        self.assertIn(":devbox-rosetta:M:", provision)
        self.assertIn("/proc/sys/fs/binfmt_misc/devbox-rosetta", provision)
        # Survives systemd-binfmt flushing every entry on restart.
        self.assertIn("PartOf=systemd-binfmt.service", provision)
        self.assertIn("WantedBy=multi-user.target systemd-binfmt.service", provision)
        self.assertNotIn("qemu-user", provision)
        self.assertIn("--platform linux/amd64", accept)
        self.assertIn("vz-rosetta", accept)

    def test_acceptance_reads_back_the_task_memory_limit(self):
        accept = (VM / "accept.sh").read_text()
        self.assertIn("--property=MemoryMax=75%", accept)
        self.assertIn("memory.max", accept)

    def test_docker_clients_use_only_the_agents_rootless_engine(self):
        provision = (VM / "provision.sh").read_text()
        accept = (VM / "accept.sh").read_text()
        mask = provision.index("systemctl mask docker.service docker.socket containerd.service")
        self.assertLess(mask, provision.index("docker.io docker-compose-v2"))
        self.assertNotIn("docker-buildx", provision)  # podman build covers multi-platform
        self.assertIn("catatonit", provision)
        self.assertIn("systemctl --user enable --now podman.socket", provision)
        for check in ("docker.socket", "containerd.service", "test ! -e /run/docker.sock",
                      "docker compose version"):
            self.assertIn(check, accept)

    def test_terminal_tools_are_provisioned_and_qualified(self):
        provision = (VM / "provision.sh").read_text()
        accept = (VM / "accept.sh").read_text()
        for name in ("atuin", "yazi", "lazygit"):
            self.assertIn(f"install_cli_archive {name} ", provision)
        for name in ("zoxide", "bat", "neovim", "eza"):
            self.assertIn(name, provision)
        self.assertIn("mise starship atuin zoxide yazi ya lazygit nvim bat eza", accept)
        self.assertIn('auto_sync = false', (VM.parent / "stow/atuin/.config/atuin/config.toml").read_text())

    def test_guest_editor_and_distinct_suggestion_style(self):
        provision = (VM / "provision.sh").read_text()
        editor = (VM / "nvim-guest.lua").read_text()
        self.assertIn('nvim-guest.lua', provision)
        self.assertIn('init.vim', provision)
        self.assertIn('<leader>gg', editor)
        self.assertIn('lazygit', editor)
        self.assertIn("fg=blue,underline", (VM.parent / "stow/zsh/.config/zsh/exports.zsh").read_text())

    def test_chromium_runtime_dependencies_are_provisioned(self):
        provision = (VM / "provision.sh").read_text()
        for name in "libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 libcairo2 libcups2t64 libdbus-1-3 libdrm2 libgbm1 libglib2.0-0t64 libnspr4 libnss3 libpango-1.0-0 libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6 libxfixes3 libxkbcommon0 libxrandr2 fonts-liberation fonts-noto-color-emoji libfontconfig1 libfreetype6".split():
            self.assertIn(name, provision)
 
    def test_browser_sandbox_uses_trusted_chrome(self):
        provision = (VM / "provision.sh").read_text()
        accept = (VM / "accept.sh").read_text()
        self.assertIn("EB4C1BFD4F042F6DDDCCEC917721F63BD38B4796", provision)
        self.assertIn("signed-by=/etc/apt/keyrings/devbox-google-chrome.gpg", provision)
        self.assertIn("profile chrome /opt/google/chrome/chrome", provision)
        self.assertIn("apparmor_parser -r /etc/apparmor.d/chrome", provision)
        self.assertIn("run_agent unshare --user", accept)
        self.assertIn("--disable-setuid-sandbox", accept)
        self.assertNotIn("--no-sandbox", accept)

    def test_loop_is_optional_and_needs_work_approval(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("profiles", VM.parent / "scripts/profiles.py")
        profiles = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(profiles)
        data = profiles.catalogue()
        for machine in ("personal", "work"):
            self.assertNotIn("cask:loop", profiles.resolve(data, machine, ["developer"], [], True)["packages"])
        self.assertTrue(profiles.resolve(data, "work", ["minimal"], ["loop"])["blockers"])
        self.assertIn("cask:loop", profiles.resolve(data, "personal", ["minimal"], ["loop"])["packages"])

    def test_scripts_parse(self):
        for name in ("provision.sh", "accept.sh"):
            script = VM / name
            self.assertTrue(script.is_file(), name)
            subprocess.run(["bash", "-n", script], check=True)


if __name__ == "__main__":
    unittest.main()
