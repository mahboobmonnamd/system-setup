---
title: "Git identities"
sidebar:
  order: 6
---

The **clone URL** picks name, email, SSH key, and signing key — not the folder. Day-to-day staging lives in [lazygit](../lazygit/).

**Check** `git whoami`

## First setup after a Mac reset

The Mac is the trusted human environment; the isolated Linux guest has separate credentials. Do not sign coding agents into the Mac merely to configure Git.

1.  **Mac SSH:** from the setup checkout run `./scripts/git_setup.sh personal`. It links the managed Git and SSH config through GNU Stow (included in the minimal profile; an existing `~/.ssh/config` of yours is kept), creates or reuses the key, and loads it into Apple Keychain. Add only the displayed public key at [GitHub SSH keys](https://github.com/settings/ssh/new) as both Authentication and Signing, then run the printed `ssh -T` verification command. A successful GitHub greeting still exits with status 1.
2.  **Mac identity:** change the HTTPS origin to the appropriate SSH alias using `git remote set-url origin git@github.com:OWNER/REPO.git`. Check `git whoami` and `git fetch origin`. No fallback global author is intentional.
3.  **Mac API access:** `gh auth login --hostname github.com --git-protocol ssh --web`, then `gh auth status`. CLI API credentials are separate from SSH; keep them on the Mac.
4.  **Linux guest:** qualify before enrolling credentials. Set `git config --global user.name "Your Name"` and `git config --global user.email "Your GitHub email"` inside the guest only. Use the verified GitHub email or account-specific noreply address. These set authorship, not authentication.
5.  **Guest HTTPS:** create an expiring [fine-grained token](https://github.com/settings/personal-access-tokens/new) for the actual repository owner, only selected repositories, Contents read/write, Pull requests read/write if needed, Metadata read; add Issues or Actions read only as required (Issues write only when needed). Do not grant Administration, Secrets or Workflows by default. On the Mac run `devctl credentials setup OWNER` for each resource owner (migrate the previous single token with `devctl credentials migrate OWNER`), then `devshell`. Owner-specific PATs are stored in Mac Keychain and transferred over stdin into separate seven-day, memory-only caches by default. Git routes by URL owner; gh uses an explicit owner, --repo or current origin. Refresh from the Mac with `devctl credentials refresh`. The cache lifetime is independent of token expiry and is lost on VM restart or cache-daemon exit. Never embed the token in a URL, tracked file, shell history or agent prompt. Do not copy SSH keys, host CLI credentials or Keychain data. Use `DEVBOX_GITHUB_OWNER=OWNER gh auth status` outside a repository. All agents sharing the guest account can retrieve all cached tokens.
6.  **Cloud integrations:** review Claude and Codex individually at [Installed GitHub Apps](https://github.com/settings/installations) (also the repository owner's organization settings). Choose only selected repositories, review requested permissions, and revoke unused access. App access and local guest Git authentication are independent; one does not constrain the other. Never sync the trusted host gh token to a cloud coding agent.

Use a disposable repository for initial tests. Require PR reviews and CI on protected branches and remove bypass privileges from agent identities where feasible. A PAT inherits the owning user's authority within its selected scope; it does not enforce feature-branch-only writes. All guest agents under the same Linux account can access credentials provided to that account. No credentials belong in this public setup repository.

References: [GitHub tokens](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) · [GitHub App access](https://docs.github.com/en/apps/using-github-apps/reviewing-and-modifying-installed-github-apps) · [gh authentication](https://cli.github.com/manual/gh_auth_login).

## Built-in help

| Command | Action                       |
|--------------------|------------------------------|
| `git help command` | The manual for a git command |
| `git command -h` | Short option list            |
| `gh help` | GitHub CLI help              |
| `tldr git-rebase` | Short examples               |

## Start with these 5

| Command | Action               |
|-----------------|----------------------|
| `git whoami` | Which identity am I? |
| `git remote -v` | Which URL picked it? |
| `gst` | Short status         |
| `git lg` | Graph log            |
| `lg` | lazygit              |

## Next: clone patterns

| Remote URL | Identity    |
|---------------------------------------|-------------|
| `git@github.com:owner/repo.git` | personal    |
| `git@github.com-work:org/repo.git` | work        |

## Commands & safety

| Command / fact | What                                              |
|------------------------|---------------------------------------------------|
| `git whoami` | Print active name + email                         |
| `git lg` | Pretty graph log (alias)                          |
| `git undo` | Soft-reset last commit (keep changes)             |
| `gpr` | `gh pr create --fill`                             |
| SSH signing | `commit.gpgsign` + `user.signingkey` per identity |
| gitleaks hook | Blocks secrets on commit (templateDir)            |
| `git init` in old repo | Adopts the secret-guard hook                      |

HTTPS remotes won’t match includeIf rules — switch to the SSH host alias. Upload each public key twice on GitHub: Authentication *and* Signing. If the GitHub CLI is signed in (`gh auth login`), setup offers to add both for you after naming the account; otherwise it copies the key and opens the GitHub page.

## Common flows

1.  **Clone as the right person**

    Use the host alias in the URL → `git whoami` before the first commit.

2.  **Fix a wrong remote**

    `git remote -v` → set URL to `git@github.com-work:…` → `git whoami` again.

3.  **Daily commit (TUI)**

    `lg` or `Space` `gg` — signing happens automatically when `user.signingkey` is set.

## Reach for this instead

- One global user.email forever → clone URL picks identity
- Guess which key ssh uses → core.sshCommand per identity
- Hope no secrets landed → gitleaks pre-commit

## Drills

- In this repo, run `git whoami` and `git config --get user.signingkey`. Both should resolve via includeIf + identity file.
- Read `git remote -v` and say which identity rule matched — out loud. If none match, commits fail by design.

Config: `stow/git/.gitconfig` · identities: `~/.config/git/identity-*.gitconfig` · setup: `scripts/git_setup.sh`
