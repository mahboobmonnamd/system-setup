import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

// The retired static HTML pages keep working through redirects to their Starlight successors.
const reference = ['agent-workflow', 'ai-toolkit', 'ai-video', 'applications', 'desktop-vms', 'development-modes',
  'development-reliability', 'dotfiles', 'guest-contract', 'install', 'isolated-development',
  'maintenance-recovery', 'mcp', 'operating-guide', 'reset', 'workflow-qualification'];
const tools = ['fzf-git', 'git', 'herdr', 'k9s', 'lazydocker', 'lazygit', 'nvim', 'obsidian', 'shell', 'yazi'];
const retired = {
  '/development/remote/': '/system-setup/development/',
  '/commands.html': '/system-setup/reference/full/commands/',
  '/reference.html': '/system-setup/reference/',
  '/start.html': '/system-setup/getting-started/install/',
  '/daily.html': '/system-setup/getting-started/daily/',
  '/recover.html': '/system-setup/maintenance/troubleshooting/',
  '/guide/index.html': '/system-setup/tools/',
  ...Object.fromEntries(reference.map((n) => [`/${n}.html`, `/system-setup/reference/full/${n}/`])),
  ...Object.fromEntries(tools.map((n) => [`/guide/${n}.html`, `/system-setup/tools/${n}/`])),
};

export default defineConfig({
  site: 'https://mahboobmonnamd.github.io',
  base: '/system-setup',
  trailingSlash: 'always',
  redirects: retired,
  integrations: [
    starlight({
      title: 'system-setup',
      description: 'Repeatable Apple Silicon Mac developer setup: Homebrew, GNU Stow dotfiles, mise runtimes, Neovim, Zsh and macOS defaults.',
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/mahboobmonnamd/system-setup' }],
      customCss: ['./src/styles/docs.css'],
      components: { Head: './src/components/Head.astro', MarkdownContent: './src/components/MarkdownContent.astro' },
      sidebar: [
        { label: 'Getting started', items: [{ autogenerate: { directory: 'getting-started' } }] },
        { label: 'Mac setup', collapsed: true, items: [{ autogenerate: { directory: 'mac-setup' } }] },
        { label: 'Development', collapsed: true, items: [{ autogenerate: { directory: 'development' } }] },
        { label: 'AI agents', collapsed: true, items: [{ autogenerate: { directory: 'ai-agents' } }] },
        { label: 'Tools & shortcuts', collapsed: true, items: [{ autogenerate: { directory: 'tools' } }] },
        { label: 'Maintenance & recovery', collapsed: true, items: [{ autogenerate: { directory: 'maintenance' } }] },
        { label: 'Reference', collapsed: true, items: [
          { slug: 'reference' },
          { label: 'Full runbooks & specifications', collapsed: true, items: [{ autogenerate: { directory: 'reference/full' } }] },
        ] },
      ],
    }),
  ],
});
