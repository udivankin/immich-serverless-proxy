# immich-serverless-proxy

A single-file, dependency-free viewer for [Immich](https://immich.app) shared albums. Drop `index.html` on any static host, point it at a share, and get a polished masonry gallery with thumbhash placeholders, a lightbox, and video playback — without running a backend.

It talks directly to your Immich instance over the public share API. There is no proxy, no build step, no JavaScript bundle, and no third-party data flow.

---

## Why

Immich's built-in share page is great, but it carries the full app UI and isn't easy to customize for a public-facing portfolio. This project is the opposite: one HTML file, ~600 lines, that renders a single share. Host it next to your Immich instance, or anywhere else with CORS configured.

## Features

- **Single file** — `index.html` is the entire app. No bundler, no `node_modules`, no service worker.
- **Justified-rows layout** — Immich/Google Photos style. Re-flows on resize.
- **Thumbhash placeholders** — decoded client-side (decoder inlined, no extra request) for a smooth blur-up while previews load.
- **Lightbox** — keyboard (←/→/Esc), click, and touch-swipe navigation; video playback with native controls; date and location strip.
- **Downloads** — single-asset download from the lightbox; album-wide "Download all" with streamed progress, multi-archive support, and cancel.
- **Sections by month** — derived from Immich's timeline buckets.
- **Customisable banner + footer** — non-sticky banner above the album header and a footer at the bottom of the page, both editable as plain HTML. See [`AGENTS.md`](AGENTS.md).
- **Light/dark mode** — follows `prefers-color-scheme`.
- **Reduced-motion aware** — disables tile animations when the user asks for less motion.
- **No analytics, no fonts, no cookies.**

## Runtime dependencies

Loaded from public CDNs at runtime — Cloudflare's [cdnjs](https://cdnjs.com) primary, [jsDelivr](https://www.jsdelivr.com) automatic fallback:

| Library  | Version  | Size      |
|----------|----------|-----------|
| Preact   | 10.19.3  | ~10 KB    |
| Hooks    | 10.19.3  | ~2 KB     |
| HTM      | 3.1.1    | ~1.5 KB   |

Everything else (the [thumbhash](https://evanw.github.io/thumbhash/) decoder, the layout engine, the lightbox) is inlined.

## Quick start

```sh
git clone https://github.com/<you>/immich-serverless-proxy.git
cd immich-serverless-proxy
```

Open `index.html`, find the `## CUSTOMIZE: DEFAULTS ##` block, and set your Immich origin + share key:

```js
const DEFAULTS = {
  base: "https://photo.example.com",                   // your Immich origin
  key:  "tD4Fh50oQSBa...",                             // the share key
};
```

Drop the file anywhere static-hosted (Cloudflare Pages, Netlify, S3, a Caddy `file_server`, GitHub Pages, an Nginx alias…) and open the page. Done.

To customise the banner, footer, or theme, see [`AGENTS.md`](AGENTS.md) — each editable region is wrapped in `## CUSTOMIZE: NAME ##` marker comments.

You can also override the config at the URL level without editing the file:

| URL form                                                | Effect                                        |
|---------------------------------------------------------|-----------------------------------------------|
| `index.html?key=abc123`                                 | Use share key `abc123`                        |
| `index.html?base=https://photo.example.com&key=abc123`  | Override both base and key                    |
| `index.html#abc123`                                     | Same as `?key=abc123` (but the key isn't in browser history / Referer) |

Use the hash form if you don't want the key showing up in HTTP logs.

## Deployment

The cleanest production deployment is **same-origin with Immich** — for example, behind your existing reverse proxy at `https://photo.example.com/gallery/`. Same-origin means no CORS work, no `Vary` headers, and no cross-origin Referer leakage. With Caddy:

```caddy
photo.example.com {
    handle_path /gallery/* {
        root * /var/www/immich-serverless-proxy
        file_server
    }
    reverse_proxy http://192.168.40.100:2283
}
```

If you want to host the SPA on a **different origin** (e.g. `share.example.com`, GitHub Pages, etc.), you need to allow that origin in Immich's CORS headers. Immich itself doesn't emit any, so add them at your reverse proxy. Caddy snippet, with an allow-list:

```caddy
(immich_cors) {
    @api_cors {
        path /api/*
        header_regexp Origin ^https?://((.*\.)?(example\.com|other\.org)|localhost|127\.0\.0\.1)(:\d+)?$
    }
    header @api_cors {
        Access-Control-Allow-Origin "{http.request.header.Origin}"
        Vary "Origin"
        Access-Control-Allow-Methods "GET, HEAD, OPTIONS"
        Access-Control-Allow-Headers "*"
        Access-Control-Expose-Headers "Content-Length, Content-Range"
        Access-Control-Max-Age "86400"
    }

    @api_preflight {
        path /api/*
        method OPTIONS
        header_regexp Origin ^https?://((.*\.)?(example\.com|other\.org)|localhost|127\.0\.0\.1)(:\d+)?$
    }
    respond @api_preflight 204
}

photo.example.com {
    import immich_cors
    reverse_proxy http://192.168.40.100:2283
}
```

The regex matches an origin's apex and any subdomain depth (e.g. `example.com`, `share.example.com`, `a.b.example.com`) but rejects lookalikes (`notexample.com`, `example.com.attacker.com`). Each request gets its `Origin` reflected back; mismatched origins simply receive no `Access-Control-Allow-Origin` header, and the browser blocks the response.

Share-link keys already gate every API request, so the CORS allow-list is a defense in depth, not the primary access control.

## Local development

Two zero-dependency dev proxies are included. They serve `index.html` at `/` and reverse-proxy everything else to your Immich instance with permissive CORS headers — useful when you don't want to enable CORS on production for local testing.

First, copy the example config and fill in your values:

```sh
cp .env.example .env
$EDITOR .env
```

```ini
IMMICH_UPSTREAM=https://photo.example.com   # required
IMMICH_SHARE_KEY=your-share-key             # optional — injected into the served HTML
PORT=8766                                   # optional
```

Then start either proxy:

```sh
node dev-proxy.js          # Node 18+
python3 dev-proxy.py       # Python 3.8+
```

Both read `.env` from the script directory (no dependencies — a ~10-line parser is inlined). They serve `index.html` at `/` with a `<script>window.__IMMICH_CONFIG__ = {...}</script>` tag injected into `<head>`, so the SPA boots with your share key already configured — no URL params needed.

Open `http://127.0.0.1:8766/`.

> **Production warning**: these proxies set `Access-Control-Allow-Origin: *` unconditionally and have no rate limiting, auth, or input validation. They are for **localhost development only**.

## How it works

The SPA hits three Immich endpoints, all using the share key as a `?key=` query parameter:

1. `GET /api/shared-links/me` — resolves the key to an album id.
2. `GET /api/albums/{id}` — album name, owner, asset count.
3. `GET /api/timeline/buckets?albumId=…&order=desc` — list of month buckets, then one `GET /api/timeline/bucket?…&timeBucket=…` per bucket in parallel.

Each bucket comes back in columnar form (parallel arrays per field). The client transposes them into asset records and lays them out into justified rows: greedy pack by aspect ratio until the row width is exceeded, then scale uniformly so the row fits the container width exactly. Last row is left at target height instead of being stretched into oblivion.

Tiles render in two layers: a blurred thumbhash background (decoded to a 32-pixel canvas, blown up with CSS), then the WebP `preview` thumbnail (`/api/assets/{id}/thumbnail?size=preview`) faded over the top. The lightbox uses the same preview for images and the `playback` MP4 for videos.

Total payload: ~30 KB of HTML/CSS/JS for the app, plus the CDN libraries.

## Compatibility

Tested on current Chrome, Firefox, and Safari (desktop + mobile). Uses `ResizeObserver`, `backdrop-filter`, `color-mix()`, and CSS nesting features supported in browsers from 2023 onwards.

## License

MIT. Thumbhash decoder adapted from [evanw/thumbhash](https://github.com/evanw/thumbhash) (MIT, © Evan Wallace).
