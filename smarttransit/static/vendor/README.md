# Local browser libraries

| Library | Version | Runtime files | License |
| --- | --- | --- | --- |
| Bootstrap | 5.3.9 | `bootstrap/bootstrap.min.css`, `bootstrap/bootstrap.bundle.min.js` | MIT, includes Popper in bundle |
| HTMX | 2.0.11 | `htmx/htmx.min.js` | Zero-Clause BSD, see `htmx/LICENSE` |
| Alpine.js | 3.17.6 | `alpine/alpine.min.js` | MIT, see `alpine/LICENSE` |

These are upstream prebuilt browser distributions, downloaded without a package manager or build toolchain. Bootstrap and HTMX download checks were compared with the integrity values published in their documentation. The checked-in `manifest.json` records exact versioned source URLs and SHA-256 file digests for every asset/license. Preserve upstream copyright/license headers.

At runtime, Django serves local files only. CDN/source URLs are provenance, not runtime dependencies. Source map files are not included; browser developer tools may report missing maps if explicitly requested.

For updates, download a chosen exact version from the authoritative project/trusted distribution source, preserve its license, review release notes, update the manifest and version table, and rerun template/browser checks. Do not replace these files with floating CDN links or introduce a Node.js/npm build step.

Upstream references: [Bootstrap](https://getbootstrap.com/docs/5.3/getting-started/introduction/), [HTMX](https://htmx.org/docs/), [Alpine.js](https://alpinejs.dev/essentials/installation).
