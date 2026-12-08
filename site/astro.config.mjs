import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';

export default defineConfig({
  site: 'https://mahboobmonnamd.github.io',
  base: '/system-setup',
  trailingSlash: 'always',
  redirects: { '/development/remote/': '/system-setup/development/' },
  integrations: [
    starlight({
      title: 'system-setup',
      description: 'A practical developer workstation handbook.',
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
