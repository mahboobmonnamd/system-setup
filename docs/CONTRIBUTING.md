# Documentation site maintenance

Markdown is the only source. GitHub Pages builds the Starlight site in `site/` with GitHub Actions;
the site is static and served from `/system-setup/`.

## Where to edit

- Task guides, tool cheat sheets and short references: `site/src/content/docs/`.
- Full runbooks and specifications: the Markdown in this repository (`docs/*.md`, `DOTFILES.md`, `vm/SPEC.md`).
  `site/scripts/prepare.py` imports them as *Reference > Full runbooks* and rewrites their links.
- What each setup installs: generated from `brew/profiles.json` by the same script. Do not edit it.
- Generated and ignored: `site/src/content/docs/reference/full/`, `site/src/content/docs/mac-setup/profile-contents.md`,
  `site/dist/`. There is no committed HTML.
- Old `.html` URLs redirect to their new pages; the table is `retired` in `site/astro.config.mjs`.

## Preview and validate

With Node.js 24 and Python 3:

```sh
cd site
npm ci
npm run dev        # preview, including the /system-setup/ prefix
npm run build      # prepare, build and validate
```

The build checks local links, fragment IDs, redirects from retired URLs, the full references and the search index.
`python3 -B -m unittest discover -s tests` also checks that relative Markdown links resolve.
