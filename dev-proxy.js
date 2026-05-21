// Tiny dev-only reverse proxy. Zero dependencies — just Node's standard library.
//
//   node dev-proxy.js
//
// Serves index.html at / and proxies everything else to IMMICH_UPSTREAM with
// permissive CORS headers added. Reads .env from the script directory; the
// served HTML is augmented with a <script>window.__IMMICH_CONFIG__</script>
// tag carrying IMMICH_UPSTREAM/IMMICH_SHARE_KEY so the SPA boots without
// needing URL params. For local development only — in production, host
// index.html same-origin with Immich (or add CORS at your reverse proxy).

import http from "node:http";
import https from "node:https";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.dirname(fileURLToPath(import.meta.url));

function loadDotEnv(filePath) {
  let text;
  try {
    text = fs.readFileSync(filePath, "utf8");
  } catch {
    return;
  }
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const eq = line.indexOf("=");
    if (eq < 1) continue;
    const key = line.slice(0, eq).trim();
    let val = line.slice(eq + 1).trim();
    if ((val.startsWith('"') && val.endsWith('"')) ||
        (val.startsWith("'") && val.endsWith("'"))) {
      val = val.slice(1, -1);
    }
    if (!(key in process.env)) process.env[key] = val;
  }
}

loadDotEnv(path.join(ROOT, ".env"));

const UPSTREAM = (process.env.IMMICH_UPSTREAM || process.env.UPSTREAM || "").replace(/\/$/, "");
const SHARE_KEY = process.env.IMMICH_SHARE_KEY || "";
const PORT = Number(process.env.PORT || 8766);
const HOST = process.env.HOST || "127.0.0.1";

if (!UPSTREAM) {
  console.error(
    "dev-proxy: IMMICH_UPSTREAM is not set.\n" +
    "Create a .env file (see .env.example) or export IMMICH_UPSTREAM."
  );
  process.exit(1);
}

const upstreamUrl = new URL(UPSTREAM);
const upstreamClient = upstreamUrl.protocol === "https:" ? https : http;

function setCors(res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, HEAD, OPTIONS, POST, PUT, DELETE");
  res.setHeader("Access-Control-Allow-Headers", "*");
  res.setHeader("Access-Control-Expose-Headers", "Content-Length, Content-Range");
}

function configScript() {
  const cfg = { base: "", key: SHARE_KEY };
  // Empty base => SPA uses relative URLs, which go through this proxy.
  return `<script>window.__IMMICH_CONFIG__ = ${JSON.stringify(cfg)};</script>`;
}

function serveIndex(res) {
  const file = path.join(ROOT, "index.html");
  fs.readFile(file, "utf8", (err, html) => {
    if (err) {
      res.statusCode = 404;
      setCors(res);
      return res.end("index.html not found next to dev-proxy.js");
    }
    const injected = html.replace("</head>", configScript() + "</head>");
    const buf = Buffer.from(injected, "utf8");
    res.statusCode = 200;
    res.setHeader("Content-Type", "text/html; charset=utf-8");
    res.setHeader("Content-Length", String(buf.length));
    res.setHeader("Cache-Control", "no-store");
    setCors(res);
    res.end(buf);
  });
}

// Headers we never forward to the upstream.
const HOP_BY_HOP = new Set([
  "host", "connection", "keep-alive", "proxy-authenticate",
  "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade",
  "origin", "referer",
]);

function proxy(req, res) {
  const target = upstreamUrl.origin + req.url;
  const headers = {};
  for (const [k, v] of Object.entries(req.headers)) {
    if (HOP_BY_HOP.has(k.toLowerCase())) continue;
    headers[k] = v;
  }
  headers["host"] = upstreamUrl.host;
  headers["user-agent"] = req.headers["user-agent"] || "immich-serverless-proxy/dev";

  const upstream = upstreamClient.request(target, { method: req.method, headers }, (upRes) => {
    res.statusCode = upRes.statusCode || 502;
    for (const [k, v] of Object.entries(upRes.headers)) {
      const lk = k.toLowerCase();
      if (lk === "transfer-encoding" || lk === "connection") continue;
      res.setHeader(k, v);
    }
    setCors(res);
    upRes.pipe(res);
  });

  upstream.on("error", (err) => {
    if (res.headersSent) {
      res.end();
      return;
    }
    res.statusCode = 502;
    setCors(res);
    res.end("Upstream error: " + err.message);
  });

  req.pipe(upstream);
}

const server = http.createServer((req, res) => {
  if (req.method === "OPTIONS") {
    res.statusCode = 204;
    setCors(res);
    return res.end();
  }
  const pathname = req.url.split("?")[0];
  if (pathname === "/" || pathname === "/index.html") {
    return serveIndex(res);
  }
  proxy(req, res);
});

server.listen(PORT, HOST, () => {
  console.log(`Dev proxy on http://${HOST}:${PORT} (upstream ${UPSTREAM})`);
  console.log(`Share key: ${SHARE_KEY ? "(set, injected into HTML)" : "(not set — pass ?key= or #<key>)"}`);
});
