# Security

Please report security problems privately through GitHub: **Security → Report a vulnerability** on this repository.
Don't open a public issue.

In scope: anything that lets someone run script on the site, read files that shouldn't be public, tamper with
published data, or abuse the Actions workflows or their tokens.

How the site is protected:
- Only `site/` is published; the rest of the repository never reaches GitHub Pages.
- A strict Content-Security-Policy on every page; Plotly is loaded with a Subresource Integrity hash.
- Data from upstream feeds is treated as untrusted: HTTPS only, size and time limits, XML with DTDs refused, and
  text escaped before it reaches the page.
- Workflows use least-privilege permissions, pinned action SHAs and no credentials persisted in checkouts.
  Dependabot keeps actions up to date. CI runs gitleaks, bandit, zizmor and pip-audit.
