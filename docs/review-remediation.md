# PR 12 remediation ledger

Herdr is primary; cmux is the host UI. tmux/sesh are optional, not another agent manager. Herdr inside the guest is the target; installation and remote notification tests remain required.

| Finding | Status / evidence required |
|---|---|
| F01 | Open: enforce host/LAN and egress policy; negative network tests |
| F02 | Partial: plain mode and no mounts configured; inspect effective config and test canary |
| F03 | Partial: named VM scopes; enforce repository/task isolation and separate reviewer |
| F04 | Partial: no automatic SSH loading; scoped token issuance/revocation and effective SSH check required |
| F05 | Partial: removed host Neovim Claude extra, disabled Herdr automatic resume; audit retained GUI tools and MCP |
| F06 | Open: managed worktree lifecycle, locks, dirty/unpushed safety tests |
| F07 | Partial: host admission floor; aggregate allocation and continuous enforcement required |
| F08 | Open: guest agent, Herdr and language provisioning |
| F09 | Open: rootless Docker qualification; removed unusable rootful install |
| F10 | Partial: explicit ssh-add removed; verify signing and existing keys |
| F11 | Partial: host Claude extra removed; reconcile remaining language extras |
| F12 | Open: restore optional infrastructure profile and verify existing workflows |
| F13 | Configured: Lima in work profile; test bootstrap |
| F14 | Open: verify existing effective VM config before admitting agent |
| F15 | Partial: tmux/sesh optional; reconcile Stow and aliases |
| F16 | Configured: inventory includes optional manifests; test |
| F17 | Partial: bootstrap output updated; README and guide still need reconciliation |

No findings are closed by runtime evidence. No real credentials or autonomous workload until F01–F05 and F14 pass. No Mac reset until backup restore and remaining acceptance tests pass. Do not treat the free-space admission floor as a hard quota.
