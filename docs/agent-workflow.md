# Light terminal and agent workflow

## Daily use
The Mac and guest use a light Catppuccin Latte terminal palette. A short separator marks each interactive prompt, including after command output. Suggestions are blue, underlined text (red remains reserved for invalid commands); the right arrow accepts the suggestion at the end of the input. Enter runs only the actual buffer. The guest sources the shared Zsh configuration from its existing ~/.zshrc; existing user settings are preserved. Bash remains available via bash and batch commands are unchanged. The guest uses the same terminal palette through cmux. Both use the single tracked Starship configuration, installed into the guest with a checksum-pinned [Starship release](https://github.com/starship/starship/releases/tag/v1.27.0). The prompt includes full directory, Git branch/status, duration (from 500 ms), and red failure indicator. ROOT overrides DEVBOX; DEVBOX overrides SSH; SSH overrides local MAC/LINUX. DEVBOX uses the local provisioned marker and agent identity, not a forwarded environment variable. External servers are never modified automatically; use the shared config only if explicitly installed there. Environment labels are human cues, not security attestations.

Yazi is already installed on the Mac by make dotfiles (Brewfile.shell), with the y alias. The guest now provisions Yazi, Atuin, zoxide, lazygit, Neovim, bat and eza. Atuin uses the shared local-only config on fresh installs; existing user settings are preserved and must be checked for sync. Guest Neovim uses Ubuntu’s stock package with a light, plugin-free configuration and Space-g-g to open Lazygit, matching the Mac shortcut. Existing user init.lua/init.vim files are preserved. Full LazyVim plugin parity is not assumed.

## Mise
Mac: make dev. Guest: devshell provisions the checksum-pinned ARM64 release. The digest is recorded from the [official release](https://github.com/jdx/mise/releases/tag/v2026.12.3). Both environments can use the same reviewed project mise.toml and lockfile, but install their own binaries. Review project configuration before trusting it; never auto-trust every checkout.
```sh
mise --version
mise install
mise exec -- node --version
```

## Claude cloud
From the guest checkout, after signing in and granting the Claude GitHub app only the necessary repositories:
```sh
claude --help
claude --cloud "Run the project tests"
claude --teleport
```
Use https://claude.ai/code to monitor cloud sessions. The cloud environment is independent; teleport brings the session and branch into a local checkout, not SSH access. Check support on the pinned CLI before using these options. Remote Control is a separate feature for steering a local session. See [Claude cloud docs](https://code.claude.com/docs/en/claude-code-on-the-web).

## Browser testing (optional)
Use project-pinned Playwright with the trusted system Chrome in the guest, or a separately reviewed project container. No Mac browser profile, host port forwarding or container socket sharing. In a project already using Playwright:
```sh
npm ci
# First configure channel: 'chrome' and launchOptions: { chromiumSandbox: true }
npx --no-install playwright test
```
The guest provisions Chromium runtime libraries for Ubuntu 24.04 ARM64 using the upstream Playwright dependency list. For sandboxed guest tests use root-owned Google Chrome stable (ARM64), installed via the official signed APT repository and Ubuntu's exact-path Chrome AppArmor profile. It receives security updates through APT; it is not version-pinned to Playwright's bundled browser. Set Playwright use.channel to 'chrome' and use.launchOptions.chromiumSandbox to true (or pass channel and chromiumSandbox to chromium.launch). Bundled browsers in agent-writable caches do not receive a namespace exception. For other browsers or missing libraries, use the project-pinned Playwright container or have the trusted operator review additional system packages. The agent has no sudo; do not run repository commands as the guest administrator. Keep browser sandboxing enabled where supported; don't weaken guest AppArmor or firewall to make testing work. Capture screenshots, traces, console/network errors and assertions for actual user journeys. Native Mac apps need a separate trusted Mac test workflow. [Playwright docs](https://playwright.dev/docs/browsers).

## Windows and clipboard
Loop is installed by default for the personal Mac (`make personal`); work Macs keep it opt-in subject to employer approval. Grant Accessibility manually and enable launch at login if desired. Set a trigger that does not conflict with cmux/Herdr, for example right Control if available; use the radial menu and configure direct shortcuts in Loop Settings. Export keybinds using Loop’s own settings after verifying them; no automatic permission or preference changes. There is no demonstrated need to replace it with Rectangle. On supported macOS versions use Fn+Ctrl+Left/Right for tiling, Ctrl+Up for Mission Control, Cmd+Tab for apps. cmux: Cmd+T new tab, Cmd+D split, Cmd+Shift+D split down, Cmd+Shift+P palette. Herdr: Ctrl-b then ? for help, v or - to split, h/j/k/l to focus, [ for copy mode. Prefer upstream defaults.

Manual clipboard: in a plain cmux tab connected to guest Herdr, hold Shift while dragging, then Cmd+C. Paste with Cmd+V. Claude /copy may request an OSC 52 clipboard write; approve only deliberate writes. Never run guest/SSH from Mac Herdr. Keep clipboard-read=deny and clipboard-write=ask. Do not strip arbitrary text or run escape sequences to repair copying.

## Acceptance before merge
See [workflow qualification](workflow-qualification.md) for the remaining live checks.
- Mac and guest in cmux/Herdr: light background, readable ANSI colors and distinct suggestion before/after acceptance; separator once per interactive prompt; no extra output from devctl exec. Verify MAC (blue), DEVBOX (teal, even over Lima SSH), SSH (amber on an explicitly configured remote), ROOT (red), Git branch/status and command timing. Check Herdr new panes inherit the managed profile; existing servers may need restarting after closing active tasks. Check Ctrl-R, arrows and multiline paste on both platforms.
- Fresh and existing guest: provision twice, qualify, check mise version, Zsh, Herdr pane startup, Bash availability, preserved personal dotfiles, and existing credential flow.
- Copy plain text, multiline code, Unicode and Claude/Codex response into a plain editor; compare exact text. Paste multiline into each agent without unintended submission. Check that guest writes request permission and reads fail; record versions and results. If copied text still corrupts, capture a non-secret reproducible sample and isolate cmux vs Herdr vs agent. Clipboard behavior is not verified merely by this change.
- Run a real Playwright journey and save evidence; verify cloud creation/teleport with a disposable branch.
- Run repository unit tests, ShellCheck and config validators. See workflow-qualification.md for recorded live evidence and remaining checks.
