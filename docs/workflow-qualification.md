# Remaining workflow qualification

Run after merging the stacked setup changes locally, with a disposable repository and no production credentials or personal data. Record actual versions, commands, results and failures. This is a runbook, not evidence of completed testing.

## Tools and shell
Run devshell, then atuin --version, zoxide --version, yazi --version, ya --version, lazygit --version, nvim --version, bat --version and eza --version. Exercise Ctrl-R, z, y, lg, nvim, bat, ll and lt in a disposable checkout; confirm histories are separate and Atuin sync is disabled. Stock Neovim is intentional; do not assume Mac plugins are compatible. Repeat provisioning and devqualify. Guest acceptance now executes each tool’s version command and checks ownership of the pinned binaries. CI checks the personal Loop app bundle; it cannot establish Accessibility or shortcut behavior.

## Clipboard isolation
Use plain cmux first, then devshell without Herdr, then Herdr, then Claude and Codex. At each step copy the same harmless fixture with ASCII, Unicode, tabs, multiple lines and Markdown fences, paste into a local plain text file and compare with the expected text. Test manual Shift-drag/Cmd+C and agent copy actions independently. Test multiline paste in an empty editor before an agent prompt. Record the first layer that corrupts text, and exact non-secret bytes (od -An -tx1). Do not execute pasted strings. Test denied clipboard reads and approval for guest clipboard writes using a harmless fixture; stop if the boundary fails. Never relax clipboard rules.

## Claude cloud
Check claude --help and account eligibility, create a cloud session in a disposable branch, monitor in the browser, then teleport to a clean local checkout. Check branch, working tree, tests, and project instructions. Global guest instructions are not assumed to propagate. Use explicitly scoped GitHub app access.

## Browser
Start with a project-pinned Playwright CLI. In a disposable project with a committed dependency lock, run npm ci, npx --no-install playwright install chromium, and npx --no-install playwright test. Test a real form submission, validation error, keyboard navigation, viewport, console/network errors and screenshot/trace collection. Keep the browser in the guest; use matching project container if system libraries are missing. Do not mount Mac browser profiles or expose host sockets. Compare CLI against Playwright MCP only if interactive exploration is insufficient; Chrome DevTools MCP only if network/performance investigation needs it. No global MCP servers by default.

## Loop
On personal Mac run make personal, open Loop and grant Accessibility yourself. Choose a radial trigger in Settings and configure direct actions for left/right halves, two-thirds, maximize and center. Verify no overlap with cmux, Herdr or native shortcuts. Export settings using Loop UI and save a non-sensitive reviewed backup if desired. Company machines require approval. Do not claim permission or shortcut verification from package installation alone.
