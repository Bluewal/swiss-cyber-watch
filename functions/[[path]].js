// Pages Function: serves the dashboard's data live from Workers KV.
//
// The collector's files (site/data/*.json, feed.xml, feed-incidents.xml, feed-claims.xml) are copied to KV after every
// collection (tools/kv_sync.py), so new data is on the site without a Pages deploy. This Function runs
// only for those paths (site/_routes.json); every other file is served by Pages as before.
//
// Whenever KV cannot answer (binding not set, key missing, KV down, daily request limit reached), the
// copy of the file included in the last deploy is served instead: older, never broken. The response
// header X-Data-Source says which one ("kv" or "deploy").

const KEY = /^(data\/[a-z0-9-]+\.json|feed\.xml|feed-incidents\.xml|feed-claims\.xml)$/;

const TYPES = {
  json: "application/json; charset=utf-8",
  xml: "application/atom+xml; charset=utf-8",
};

// _headers does not apply to a Function's responses: the same security headers, set here.
const SECURITY = {
  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "DENY",
  "Referrer-Policy": "no-referrer",
};

function headersFor(key, source) {
  const h = new Headers(SECURITY);
  h.set("Content-Type", TYPES[key.split(".").pop()]);
  // Data: revalidated on every load (a 304 when unchanged), so the page always gets the latest run.
  // Feeds: feed readers poll on their own schedule; five minutes of caching is plenty.
  h.set("Cache-Control", key.endsWith(".xml") ? "public, max-age=300" : "no-cache");
  h.set("X-Data-Source", source);
  // The homepage section of lucienpannatier.ch reads this file.
  if (key === "data/latest.json") {
    h.set("Access-Control-Allow-Origin", "https://lucienpannatier.ch");
    h.set("Vary", "Origin");
  }
  return h;
}

async function fromDeploy(next, key) {
  const res = await next();
  if (!res.ok && res.status !== 304) return res;
  const h = headersFor(key, "deploy");
  for (const name of ["ETag", "Last-Modified"]) if (res.headers.get(name)) h.set(name, res.headers.get(name));
  return new Response(res.body, { status: res.status, headers: h });
}

export async function onRequest({ request, env, next }) {
  const key = new URL(request.url).pathname.slice(1);
  if (!KEY.test(key) || !["GET", "HEAD"].includes(request.method)) return next();

  let found = null;
  if (env.DATA) {
    try {
      // cacheTtl: each Cloudflare location keeps the value up to a minute, which spares KV reads.
      found = await env.DATA.getWithMetadata(key, { type: "text", cacheTtl: 60 });
    } catch (e) {
      found = null;
    }
  }
  if (!found || found.value === null) return fromDeploy(next, key);

  const h = headersFor(key, "kv");
  const tag = found.metadata && found.metadata.etag;
  if (tag) {
    const etag = `"${tag}"`;
    h.set("ETag", etag);
    const asked = (request.headers.get("If-None-Match") || "").split(",").map((t) => t.trim().replace(/^W\//, ""));
    if (asked.includes(etag)) return new Response(null, { status: 304, headers: h });
  }
  return new Response(request.method === "HEAD" ? null : found.value, { status: 200, headers: h });
}
