# GB Grid Live: notes for agents

Static dashboards of live electricity data for Great Britain and Canada, built from open data and republished as
open data. Hosted on GitHub Pages; `.github/workflows/pages.yml` fetches data and publishes `site/` every few minutes.
Read README.md first.

## Layout
- `fetch_data.py`: entry point. `python3 fetch_data.py [--only gb|canada] [--out DIR]`.
- `gridlive/`: standard library only. Keep it that way: no runtime dependencies.
  - `common.py`: fetching (HTTPS only, size and time limits, `try_fetch` records failures), atomic writes,
    emission factors.
  - `gb.py`, `canada.py`: `urls()`/source constants, pure parser functions, and `build()` that turns decoded
    feeds into published data. Network code stays out of the parsers so tests can use saved responses.
- `site/`: everything public. Plain HTML, CSS and JS; Plotly from cdn.plot.ly with an SRI hash.
  `site/js/common.js` has shared helpers (`GridLive.esc`, tabs, formatting).
- `tests/`: pytest against real responses in `tests/fixtures/` (captured 2026-12-08 20:45 UTC; `conftest.NOW`).

## Rules
- Only `site/` is published. Never put secrets, scripts or config there. Generated files (`site/data.json`,
  `site/canada.json`, `site/api/`) are gitignored.
- Published JSON shapes are a public API (`site/api-docs.html`, `api/index.json`). Add fields freely; don't rename
  or remove existing ones without a note in the pull request. Update api-docs.html and the catalogue in
  fetch_data.py when files are added.
- A failed feed must never publish zeros: missing values are `null`, GB without generation data isn't written, and a
  Canadian province whose feed fails keeps its last snapshot with `stale: true`.
- Treat feed content as untrusted: anything from a feed that reaches `innerHTML` goes through `esc()`; XML with a DTD
  is refused; responses are size-capped.
- The Content-Security-Policy is a `<meta>` tag on each page and must be identical on all of them (a test checks).
  No inline scripts or `on…=` handlers; use `addEventListener`.
- Only use open data that needs no key and whose terms allow republishing; credit it in the page footer,
  api-docs.html and README.md. Note any licence limits (Hydro-Québec is non-commercial).
- Times are stored in UTC ISO 8601. GB settlement periods count from UK local midnight; IESO uses EST all year;
  AESO uses Mountain time.
- Copy on the pages is plain British English for the public: no developer notes or instructions in the UI.

## Checks (all must pass before pushing)
```
pip install -r requirements-dev.txt
ruff format --check . && ruff check . && pytest -q
for f in site/js/*.js; do node --check "$f"; done
python3 fetch_data.py --out /tmp/site    # live smoke test, needs network
python3 scripts/serve.py                 # then look at http://localhost:8097
```
When a feed's format changes, capture a fresh trimmed response into tests/fixtures and add a test for it.
