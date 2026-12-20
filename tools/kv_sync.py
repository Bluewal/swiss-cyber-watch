#!/usr/bin/env python3
"""Copy the dashboard's data files to Cloudflare Workers KV, where the site reads them live.

The site (HTML, CSS, JS) is deployed to Cloudflare Pages only when its code changes. The data the
collector writes (site/data/*.json and the three Atom feeds) goes to a KV namespace instead, after every
run, and a Pages Function (functions/[[path]].js) serves it at the same URLs: a new article is on the
site within a minute of the run, without a deploy.

Only the files whose content changed since the last upload are written (KV allows 1,000 writes a day on
the free plan): the namespace keeps a "manifest" key with the SHA-256 of every file it holds. --all
writes every file again (daily, so a key lost or edited by hand is repaired within a day). A file the
site no longer has (a removed feature) is deleted from KV too: the Function would serve it forever.

Environment: CLOUDFLARE_API_TOKEN (permission Account > Workers KV Storage > Edit),
CLOUDFLARE_ACCOUNT_ID, KV_NAMESPACE_ID. Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"
API = "https://api.cloudflare.com/client/v4/accounts/{account}/storage/kv/namespaces/{namespace}"
MANIFEST = "manifest"
MAX_BYTES = 5 * 1024 * 1024  # far above any data file; a bigger one is a bug, not data
TIMEOUT = 30


class SyncError(Exception):
    pass


def served_files(site: Path = SITE) -> dict[str, bytes]:
    """The files the Pages Function serves from KV, by key (their path on the site, without the slash)."""
    files = {f"data/{p.name}": p for p in sorted((site / "data").glob("*.json"))}
    for name in ("feed.xml", "feed-incidents.xml", "feed-claims.xml"):
        if (site / name).exists():
            files[name] = site / name
    out = {}
    for key, path in files.items():
        data = path.read_bytes()
        if len(data) > MAX_BYTES:
            raise SyncError(f"{key} is {len(data)} bytes, refused")
        out[key] = data
    return out


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def request(method: str, url: str, token: str, body: bytes | None = None) -> bytes | None:
    """Returns the response body, or None on HTTP 404."""
    req = urllib.request.Request(url, data=body, method=method, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        "User-Agent": "swiss-cyber-watch-kv-sync"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as res:
            return res.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        detail = exc.read()[:300].decode("utf-8", "replace")
        raise SyncError(f"{method} {url.rsplit('/', 2)[-1]}: HTTP {exc.code} {detail}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SyncError(f"{method}: {type(exc).__name__}") from None


def plan(files: dict[str, bytes], manifest: dict, everything: bool) -> list[str]:
    """Keys to write: the changed ones, or all of them."""
    return [k for k, data in files.items() if everything or manifest.get(k) != digest(data)]


def sync(files: dict[str, bytes], token: str, account: str, namespace: str, everything: bool = False,
         send=request, skip: tuple = ()) -> list[str]:
    base = API.format(account=account, namespace=namespace)
    raw = send("GET", f"{base}/values/{MANIFEST}", token)
    try:
        manifest = json.loads(raw) if raw else {}
    except ValueError:
        manifest = {}
    if not isinstance(manifest, dict):
        manifest = {}
    keys = [k for k in plan(files, manifest, everything or not manifest) if k not in skip]
    # Keys the manifest lists that the site no longer has: deleted before the manifest stops listing them.
    gone = [k for k in manifest if k not in files and k != MANIFEST]
    if not keys and not gone:
        return []
    for key in gone:
        send("DELETE", f"{base}/values/{urllib.parse.quote(key, safe='')}", token)
    # A skipped key keeps its stored hash, so the manifest still describes what KV holds.
    hashes = {k: (manifest.get(k, "") if k in skip else digest(v)) for k, v in files.items()}
    # One request: the files and the manifest that describes them. The ETag lets browsers revalidate
    # with a 304 instead of downloading an unchanged file again.
    pairs = [{"key": k, "value": files[k].decode("utf-8"), "metadata": {"etag": hashes[k][:20]}} for k in keys]
    pairs.append({"key": MANIFEST, "value": json.dumps(hashes, sort_keys=True)})
    answer = send("PUT", f"{base}/bulk", token, json.dumps(pairs).encode("utf-8"))
    try:
        ok = json.loads(answer or b"{}").get("success")
    except ValueError:
        ok = False
    if not ok:
        raise SyncError(f"bulk write refused: {(answer or b'')[:300]!r}")
    return keys + [f"deleted {k}" for k in gone]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--all", action="store_true", help="write every file, changed or not")
    parser.add_argument("--skip", action="append", default=[], metavar="KEY",
                        help="leave this key as it is in KV (after a code push: data/meta.json, whose time "
                             "and source statuses are those of the last committed run, older than KV's)")
    args = parser.parse_args()
    env = {k: os.environ.get(k, "").strip() for k in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID", "KV_NAMESPACE_ID")}
    missing = [k for k, v in env.items() if not v]
    if missing:
        print(f"::error::kv_sync: {', '.join(missing)} not set", file=sys.stderr)
        return 1
    try:
        written = sync(served_files(), env["CLOUDFLARE_API_TOKEN"], env["CLOUDFLARE_ACCOUNT_ID"],
                       env["KV_NAMESPACE_ID"], everything=args.all, skip=tuple(args.skip))
    except SyncError as exc:
        print(f"::error::kv_sync: {exc}", file=sys.stderr)
        return 1
    print(f"KV: {len(written)} file(s) written" + (f" ({', '.join(written)}) + manifest" if written else ", nothing changed"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
