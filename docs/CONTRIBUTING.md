# Documentation site maintenance

GitHub Pages builds the Starlight site in `site/`, using GitHub Actions. The site is
static and uses the project URL `/system-setup/`. No server or database is needed.

## Edit and preview

- Short task guides and terminal references: `site/src/content/docs/`.
- Full references: edit the original Markdown in this repository (README, DOTFILES,
  docs, desktop or vm). The build copies these and rewrites site links automatically.
- Existing checked-in HTML is retained for offline `make guide` and legacy bookmarks.
  Refresh it if you change the original reference Markdown.

With Node.js 24 and Python 3 installed:

```sh
cd site
npm ci
npm run dev
```

Build and validate the exact Pages artifact with `npm run build`; serve it with
`npm run preview`. The build checks local links, fragment IDs, old URLs and search.
Open the URL printed by Astro (including the `/system-setup/` prefix).

## Keep old documents in sync

From the repository root, when editing the original Markdown:

```sh
python3 -m pip install -r docs/requirements.txt
python3 scripts/build_docs.py --refresh
python3 tests/site_links.py docs
```

Do not edit generated HTML or `site/public`, `site/dist`, or
`site/src/content/docs/reference/full` manually. The legacy documents remain
available at their former URLs; the main page is now the task-oriented homepage.
The full command reference is available at `/system-setup/reference/full/commands/`;
old command-section bookmarks are preserved by the homepage.

Pages builds on pull requests and publishes only from main. Merge authorization
and existing workstation checks remain unchanged.
