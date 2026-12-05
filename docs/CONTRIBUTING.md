# Documentation site maintenance

GitHub Pages publishes the checked-in `docs/` directory using its existing workflow.
The Markdown sources remain canonical. After editing an article, refresh its generated
HTML (including the navigation) and validate local links:

```sh
python3 -m pip install -r docs/requirements.txt
python3 scripts/build_docs.py --refresh
python3 tests/site_links.py docs
```

Commit the Markdown and refreshed HTML together. The build needs Python 3.9+;
no runtime dependencies or network-loaded rendering libraries are required.
For a separate preview: `python3 scripts/build_docs.py /path/to/new-directory`.
