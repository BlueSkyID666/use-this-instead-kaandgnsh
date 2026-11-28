# Contributing

<p align="right"><b>English</b> · <a href="CONTRIBUTING.tr.md">Türkçe</a></p>

The list is generated from a single source: `data/software_alternatives.json`. Do not edit `README.md`, `README.tr.md` or `docs/index.html` by hand.

## Adding an entry

Add it to the `items` array of the matching category:

```json
{
  "for": "Paid product, optionally a second one",
  "use": "Alternative name",
  "repo": "owner/repo",
  "desc": "One English sentence: what it does and why it is good.",
  "desc_tr": "Aynı cümlenin Türkçesi.",
  "tags": ["self-host", "web"]
}
```

- `repo`: GitHub `owner/repo`. If the project is not on GitHub, use `url` instead (GitLab, Codeberg, KDE Invent…).
- `tags`: any of `self-host`, `web`, `desktop`, `mobile`, `cli`.
- `re: true`: the project was built by reverse engineering a paid product's protocol, file format, driver or engine.
- `for_tr` / `use_tr`: only when the Turkish text differs from the English one.
- Do not write stars, license or activity; the script pulls them from the GitHub API.

## Acceptance rules

- Open source, or source-available and free to use.
- No archived projects. Projects without code for 2 years are flagged as stale.
- A paid product's own SDK, CLI or client library is not an alternative.
- Reverse-engineered projects must be interoperability or clean-room work. No cracks, keygens or DRM removal tools.
- No duplicate project within a category.

## Checking

```sh
python3 scripts/build.py --check                                  # schema check
GITHUB_TOKEN=$(gh auth token) python3 scripts/build.py --verify   # verify repos + regenerate
python3 -m http.server -d docs                                    # preview the site locally
```

`--verify` prints `NOT FOUND`, `MOVED` and `ARCHIVED` lines; moved repos are written back to the source automatically.
