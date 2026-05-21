# AGENTS.md

Guidance for AI agents (and humans) modifying this project. Read this **before**
touching the code.

## Mental model

This is a single-file app. There is no build step, no `node_modules`, no
bundler, no framework conventions to learn. Everything ships in
[`index.html`](index.html). The two `dev-proxy.*` files are local-only and
should not change in normal customisation work.

If you find yourself reaching for a framework, bundler, or new dependency,
**stop**. The constraint is the value proposition. Drop a comment in the PR
explaining why the existing approach is insufficient before adding tools.

## Files

| File              | Role                                                    | Edit freely? |
|-------------------|---------------------------------------------------------|--------------|
| `index.html`      | The entire app. UI, logic, styles, thumbhash decoder.   | Yes, inside marked zones |
| `dev-proxy.js`    | Local-only Node reverse proxy with CORS for dev.        | Rarely       |
| `dev-proxy.py`    | Same, in Python.                                        | Rarely       |
| `.env.example`    | Template for the gitignored `.env`.                     | Yes          |
| `.env`            | Local secrets (Immich URL + share key). **Gitignored.** | Yes (local)  |
| `README.md`       | User-facing documentation.                              | Yes          |
| `AGENTS.md`       | This file.                                              | Update when zones change |
| `.gitignore`      | Keeps `.env`, OS junk, and local Claude settings out of git. | Yes      |
| `.claude/launch.json` | Preview server entries for Claude Code.             | Yes          |

The committed code contains no personal domain names or share keys. Don't reintroduce them — use `.env` locally and the URL contract (`?base=`, `?key=`, `#hash`) or the `DEFAULTS` zone for production deploys.

## Customisation zones in `index.html`

Each customisable region is wrapped in marker comments:

```
<!-- ## CUSTOMIZE: NAME ## -->
…content…
<!-- ## END NAME ## -->
```

or, in JS:

```
// ## CUSTOMIZE: NAME ##
…content…
// ## END NAME ##
```

**Always keep the markers in place** when editing. Tooling (and future agents)
can locate zones by these markers; renaming or removing them breaks that.

| Zone       | Lives in              | What it controls                                        |
|------------|-----------------------|----------------------------------------------------------|
| `THEME`    | First `<style>` block | CSS variables — colours, gaps, radii, banner/footer paddings. |
| `BANNER`   | First `<header>` in body | Non-sticky bar above the album header. Edit freely. Empty = hidden. |
| `FOOTER`   | Last `<footer>` in body  | Bottom-of-page footer. Edit freely. Empty = hidden.   |
| `DEFAULTS` | Top of `__startApp`   | Default Immich `base` URL and share `key`.              |

Everything else — the grid layout, the lightbox, the download flow, the
thumbhash decoder, the CDN loader — is **not** a customisation point. Touch
those only when fixing a bug or adding a feature, not when re-skinning.

### THEME zone

Override CSS custom properties on `:root`. Don't introduce new selectors here;
add them outside the zone if you need more. Variables exposed today:

```
--bg, --bg-elev, --fg, --fg-dim, --accent
--gap, --radius
--max-width
--banner-bg, --banner-fg, --banner-border, --banner-pad-y, --banner-pad-x
--footer-bg, --footer-fg, --footer-border, --footer-pad-y, --footer-pad-x
```

If you need to deviate from the dark/light auto-switching, override the
`@media (prefers-color-scheme: light)` block or remove it.

### BANNER zone

A plain `<header class="banner">` sibling of `#app`. Static HTML — no Preact,
no templating. Edit the inner markup directly.

Default content: a brand mark (icon + "My Photos" label) and an empty `<nav>`
slot for links. To hide the banner entirely, leave the `<header class="banner">`
element empty — the `:empty` rule will remove it from layout.

The banner is **not sticky** by design. It scrolls away with the page; the
album header below it stays sticky. If you want a sticky site nav, change
`.banner { position: sticky; top: 0; z-index: 11; }` (note: `z-index: 11`
to stay above the album header's `10`) and remember to recalculate the
album header's `top` accordingly.

### FOOTER zone

Same shape as the banner — plain `<footer class="footer">` after `#app`. Edit
the inner markup. Empty footer auto-hides.

Body uses `display: flex; flex-direction: column`, so the footer is pushed to
the bottom of the viewport when the grid is short, and pushed down naturally
when the grid is long.

### DEFAULTS zone

JS object with two keys: `base` (Immich origin, no trailing slash) and `key`
(the share link key). Both default to empty strings — the committed file ships
with no personal data.

Resolution at runtime (first wins):

1. `?base=…` / `?key=…` URL query params, or `#<key>` in the URL hash.
2. `window.__IMMICH_CONFIG__` — populated by the dev proxy from `.env` during
   local development.
3. `DEFAULTS.base` / `DEFAULTS.key` — last resort, baked into the file.

For production you have three choices:
- Edit `DEFAULTS` directly (results in a single static file with your origin /
  key embedded — fine for fully-public shares).
- Leave `DEFAULTS` empty and ship URL-param links (`/?key=…` or `/#…`).
- Run the dev proxy in production (don't — see security note in `dev-proxy.js`).

If nothing resolves a `key`, the app shows a "No share key configured" screen
instead of trying to fetch.

## Stable class names

These class names are public API for CSS overrides. **Don't rename them** —
they're referenced from AGENTS.md and possibly from user CSS:

- `.banner`, `.banner-inner`, `.banner-brand`, `.banner-nav`
- `.header`, `.header-inner`, `.header-title`, `.header-meta`, `.header-actions`
- `.footer`, `.footer-inner`
- `.btn` (used for header download button; safe to reuse in banner/footer)
- `.content`, `.section`, `.section-date`, `.row`, `.tile`
- `.lb`, `.lb-media`, `.lb-btn`, `.lb-meta`
- `.toast`, `.toast-bar`, `.toast-bar-fill`

Everything else may be renamed without notice.

## Things to avoid

- **Don't add runtime dependencies beyond Preact + hooks + htm.** Inlining is
  cheaper than another CDN request and keeps the single-file promise.
- **Don't introduce a build step.** `index.html` must remain directly openable
  in a browser.
- **Don't rename customisation markers** (`## CUSTOMIZE: NAME ##` /
  `## END NAME ##`).
- **Don't move the THEME variables out of `:root`.** Keep them discoverable.
- **Don't break the URL contract** (`?base=`, `?key=`, `#hash`). Documented in
  `README.md` and AGENTS.md.

## Working with the live preview

Both dev proxies are equivalent — pick whichever is convenient:

```sh
node dev-proxy.js          # Node 18+
python3 dev-proxy.py       # Python 3.8+
```

Both read `.env` from the script directory (`IMMICH_UPSTREAM`, `IMMICH_SHARE_KEY`,
`PORT`, `HOST`). They serve `index.html` at `/` with the share key injected via
`window.__IMMICH_CONFIG__` and proxy everything else to `IMMICH_UPSTREAM` with
permissive CORS headers added.

- To test through the proxy: open `http://127.0.0.1:8766/` — the SPA picks up
  the share key from the injected config, and all API requests go through the
  proxy.
- To test direct-to-Immich behind real CORS (production-like): open
  `http://127.0.0.1:8766/?base=https://your-immich.example`. The SPA then
  hits Immich cross-origin and exercises your CORS allow-list.

## Verification checklist before declaring "done"

When you change UI, run through these manually:

- [ ] Album loads, sections render, image count is correct.
- [ ] Lightbox opens, ←/→ navigate, Esc closes.
- [ ] The lightbox spinner disappears on cached images (regression-prone — see
      ref callback in the `Lightbox` component).
- [ ] Single download (lightbox arrow icon) triggers a save.
- [ ] "Download all" starts, the toast appears, Cancel works.
- [ ] Banner appears above the album header and scrolls away when scrolling.
- [ ] Album header sticks to the top once the banner has scrolled past.
- [ ] Footer appears at the bottom when content is long, and at the viewport
      bottom when content is short.
- [ ] Mobile preset (375×812) — banner, header, grid, footer all readable.
- [ ] Light and dark colour schemes both look fine.

## Commit hygiene

Keep customisation commits separate from feature/bugfix commits. If you change
a customisation zone, the diff should be confined to that zone. If you also
change app logic, split the commit.
