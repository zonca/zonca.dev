#!/usr/bin/env python3
"""Validate the Astro build against the baseline URL manifest.

Modes:
  (default)   checks the local dist/ directory
  --live URL  checks a deployed site over HTTP (e.g. https://xxx.workers.dev)

Checks:
  - every public canonical URL from the manifest has a build artifact (or
    returns 200 / a redirect chain ending at 200 when --live)
  - every alias maps to an existing canonical target
  - no duplicate/extra post routes; post counts match the manifest
  - internal absolute links (extensionless or .html) resolve inside dist/
    (or return 200 when --live)
  - the generated _redirects file covers every manifest alias exactly once,
    with its trailing-slash and .html spellings and the .ipynb notebook URLs
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "tests", "baseline", "manifest.json")
ALIASES = os.path.join(ROOT, "tests", "baseline", "aliases.json")

# Live checks re-run a few times because a fresh Workers deployment takes
# seconds to a couple of minutes to reach every Cloudflare edge colo.
LIVE_RETRY_PASSES = 5
LIVE_RETRY_DELAY_SECONDS = 60

failures: list[str] = []


def fail(msg: str):
    failures.append(msg)
    print(f"  FAIL: {msg}")


def check_local(allow_drafts: bool = False):
    manifest = json.load(open(MANIFEST, encoding="utf-8"))
    aliases = json.load(open(ALIASES, encoding="utf-8"))
    dist = os.path.join(ROOT, "dist")
    public_manifest = [r for r in manifest if not r["draft"]]
    print(f"Manifest: {len(public_manifest)} public canonical URLs, {len(aliases)} aliases")

    dist_posts = [
        f for f in os.listdir(os.path.join(dist, "posts"))
        if f.endswith(".html") and not f.startswith(".")
    ]
    expected_posts = sum(1 for r in public_manifest if r["canonical"].startswith("/posts/"))
    if allow_drafts:
        # PR builds intentionally include draft posts that are not in the
        # baseline manifest; the post count is informational only.
        print(f"note: PR build includes drafts (dist={len(dist_posts)} posts, manifest={expected_posts})")
    elif len(dist_posts) != expected_posts:
        fail(f"post count mismatch: dist={len(dist_posts)} manifest={expected_posts}")

    missing = []
    for r in public_manifest:
        path = os.path.join(dist, r["canonical"].lstrip("/"))
        if not os.path.exists(path):
            missing.append(r["canonical"])
    for m in missing[:20]:
        fail(f"missing build artifact for {m}")
    if len(missing) > 20:
        fail(f"... and {len(missing) - 20} more missing artifacts")

    # aliases: target must exist
    for src, target in aliases.items():
        path = os.path.join(dist, target.lstrip("/"))
        if not os.path.exists(path):
            fail(f"alias {src} -> missing target {target}")

    # _redirects: one rule per alias (plus consult rules)
    redirects_path = os.path.join(dist, "_redirects")
    if os.path.exists(redirects_path):
        rules = [l.strip() for l in open(redirects_path, encoding="utf-8") if l.strip()]
        generated = {r.split()[0] for r in rules if not r.startswith("#")}
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        from prepare_pages import redirect_rules
        from generate_redirects import variant_rules

        expected_rules = {s: t for s, t, _ in redirect_rules(aliases, manifest)}
        # The `.html` forms of Astro generated routes (categories, pagination,
        # /search) are added after the build by generate_redirects.py.
        expected_rules.update(dict(variant_rules(dist, set(expected_rules))))
        expected = set(expected_rules)
        missing_rules = expected - generated
        extra_rules = generated - expected
        if missing_rules:
            fail(f"redirects missing {len(missing_rules)} alias rules: {sorted(missing_rules)[:5]}")
        if extra_rules:
            fail(f"redirects contain {len(extra_rules)} unexpected rules: {sorted(extra_rules)[:5]}")
        for r in rules:
            parts = r.split()
            src, target = parts[0], (parts[1] if len(parts) > 1 else "")
            if src in expected_rules and target != expected_rules[src]:
                fail(f"redirect {src} -> {target} does not match manifest {expected_rules[src]}")
        # duplicate sources not allowed
        sources = [r.split()[0] for r in rules]
        dupes = {s for s in sources if sources.count(s) > 1}
        if dupes:
            fail(f"duplicate redirect sources: {sorted(dupes)[:5]}")
        # Cloudflare Workers Static Assets: at most 2000 static redirect rules
        if len(rules) > 2000:
            fail(f"_redirects has {len(rules)} rules, over the Cloudflare limit of 2000")
    else:
        fail("dist/_redirects missing")

    # internal absolute links resolve inside dist: every root-relative URL must
    # match a build artifact directly, through its extensionless page route
    # (/about -> about.html), or through its directory index (/ai/ ->
    # ai/index.html), or be a source covered by _redirects
    def resolve_dist(url: str) -> str | None:
        path = os.path.join(dist, url.lstrip("/"))
        if os.path.isfile(path):
            return path
        if os.path.isfile(path + ".html"):
            return path + ".html"
        if url.endswith("/") and os.path.isfile(os.path.join(path, "index.html")):
            return os.path.join(path, "index.html")
        return None

    redirect_sources: set[str] = set()
    if os.path.exists(redirects_path):
        for line in open(redirects_path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#"):
                redirect_sources.add(line.split()[0])

    href_re = re.compile(r'(?:href|src)="(/[^"#?]*)(?:[?#][^"]*)?"')
    broken: list[str] = []
    seen: set[str] = set()
    for root, _dirs, files in os.walk(dist):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            fp = os.path.join(root, fn)
            if fp in seen:
                continue
            seen.add(fp)
            html = open(fp, encoding="utf-8", errors="replace").read()
            for m in href_re.finditer(html):
                url = m.group(1)
                if resolve_dist(url) is None and url not in redirect_sources:
                    broken.append((os.path.relpath(fp, dist), url))
    if broken:
        fail(f"{len(broken)} broken internal links (first 10):")
        for b in broken[:10]:
            print(f"      {b[0]} -> {b[1]}")

    print(f"Checked {len(seen)} HTML files")


def http_get(url: str, timeout: int = 15):
    req = urllib.request.Request(url, headers={"User-Agent": "zonca-validator"})
    # Follows redirect chains; the final response/URL is what we validate.
    return urllib.request.urlopen(req, timeout=timeout)


def _http_status(base: str, path: str, timeout: int = 10, attempts: int = 3) -> tuple[int, str]:
    for attempt in range(attempts):
        try:
            resp = http_get(base + path, timeout)
            url = resp.geturl()
            status = resp.status
            resp.close()
            return status, url
        except urllib.error.HTTPError as e:
            return e.code, base + path
        except Exception as exc:
            if attempt < attempts - 1:
                time.sleep(1.0 + attempt)
                continue
            return -1, f"ERR:{type(exc).__name__}:{exc}"
    return -1, "ERR:unreachable"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _first_hop(base: str, path: str, timeout: int = 10) -> tuple[int, str]:
    """Status and Location of the first response, without following redirects."""
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(base + path, headers={"User-Agent": "zonca-validator"})
    try:
        resp = opener.open(req, timeout=timeout)
        return resp.status, ""
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Location", "")
    except Exception as exc:
        return -1, f"ERR:{type(exc).__name__}:{exc}"


def check_live(base: str, workers: int = 16):
    from concurrent.futures import ThreadPoolExecutor

    manifest = json.load(open(MANIFEST, encoding="utf-8"))
    aliases = json.load(open(ALIASES, encoding="utf-8"))
    public_manifest = [r for r in manifest if not r["draft"]]
    print(f"Live site: {base}  ({len(public_manifest)} canonical, {len(aliases)} aliases)")

    displayed_errors = 0

    def report_errors(prefix: str, path: str, value):
        nonlocal displayed_errors
        if isinstance(value, str):
            if displayed_errors < 5:
                displayed_errors += 1
                print(f"  [diag] {path}: {value}")

    # Canonical: both /posts/x and /posts/x.html return 200
    canonical_ok = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {}
        for r in public_manifest:
            clean = re.sub(r"\.html$", "", r["canonical"])
            futures[r["canonical"]] = (r["canonical"], pool.submit(_http_status, base, clean), pool.submit(_http_status, base, r["canonical"]))
        for canonical, (_, f1, f2) in futures.items():
            st1, u1 = f1.result()
            st2, u2 = f2.result()
            if st1 == 200 and st2 == 200:
                canonical_ok += 1
            else:
                report_errors("canonical", canonical, u1 if st1 == -1 else u2 if st2 == -1 else st2)
                fail(f"{canonical} extless={st1} .html={st2}")
    print(f"Canonical URLs OK: {canonical_ok}/{len(public_manifest)}")

    # The .html form must redirect permanently (301) in one hop to the clean URL,
    # never with the temporary 307 that Cloudflare html_handling sends.
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from prepare_pages import clean_url

    html_ok = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {r["canonical"]: pool.submit(_first_hop, base, r["canonical"]) for r in public_manifest}
        for canonical, f in futures.items():
            status, location = f.result()
            location = location.replace(base, "")
            if status == 301 and location == clean_url(canonical):
                html_ok += 1
            else:
                fail(f"{canonical} first hop {status} -> {location} (expected 301 -> {clean_url(canonical)})")
    print(f".html permanent redirects OK: {html_ok}/{len(public_manifest)}")

    # Aliases: must end at the canonical target with a 200 (redirect chain ok)
    alias_ok = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            src: (src, target, pool.submit(_http_status, base, src))
            for src, target in aliases.items()
        }
        for src, target, f in futures.values():
            status, final_url = f.result()
            expected = base + clean_url(target)
            if status == 200 and final_url == expected:
                alias_ok += 1
            else:
                report_errors("alias", src, f"{status} -> {final_url}")
                fail(f"alias {src} -> status {status}, landed at {final_url} (expected {expected})")
    print(f"Alias redirects OK: {alias_ok}/{len(aliases)}")

    # The `.html` form of every public URL must answer a PERMANENT 301. A 307
    # from Cloudflare's asset handling consolidates nothing and leaves the
    # duplicate in Google's index (that was the Search Console duplicate
    # cluster for zonca.dev). The sample is drawn from the live sitemap so it
    # covers posts, categories and archive pagination alike.
    def first_status(path: str) -> int:
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        opener = urllib.request.build_opener(NoRedirect)
        try:
            resp = opener.open(urllib.request.Request(base + path, headers={"User-Agent": "zonca-validator"}), timeout=15)
            return resp.status
        except urllib.error.HTTPError as e:
            return e.code
        except Exception:
            return -1

    try:
        sitemap = urllib.request.urlopen(
            urllib.request.Request(base + "/sitemap.xml", headers={"User-Agent": "zonca-validator"}), timeout=20
        ).read().decode("utf-8", "replace")
        locs = re.findall(r"<loc>([^<]+)</loc>", sitemap)
    except Exception as exc:
        locs = []
        fail(f"could not read {base}/sitemap.xml: {exc}")
    if locs:
        if "<lastmod>" not in sitemap:
            fail("sitemap.xml carries no <lastmod>; Google then has no recrawl hint")
        # /search must not be advertised to Google
        if any(u.rstrip("/").endswith("/search") for u in locs):
            fail("sitemap.xml still lists /search, which is noindex")
        variants = [u.replace(base, "") for u in locs if not u.rstrip("/").endswith("/search")]
        sample = variants[:: max(1, len(variants) // 20)][:20]
        bad = [(p2, first_status(p2 + ".html")) for p2 in sample if not p2.endswith("/")]
        for path, status in bad:
            if status != 301:
                fail(f"{path}.html answers {status}, expected a permanent 301")
        print(f".html 301 variants OK: {len(bad) - sum(1 for _, s2 in bad if s2 != 301)}/{len(bad)}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", metavar="URL", help="validate a deployed site over HTTP")
    parser.add_argument("--allow-drafts", action="store_true", help="PR builds include draft posts")
    args = parser.parse_args()
    if args.live:
        # A fresh Workers deployment reaches the Cloudflare edge colos within
        # seconds to a couple of minutes, and the verify job starts as soon as
        # `wrangler deploy` returns. A just-published URL can therefore still
        # answer 404 on the first pass (seen on main on 2026-12-01: the newest
        # post 404'd ~20s after the deploy and was live a few minutes later).
        # Re-check the live site up to LIVE_RETRY_PASSES times before declaring
        # the deploy broken. The last pass decides, so a real failure still
        # fails the run; the extra passes only delay that red signal, they do
        # not extend any outage, because the deploy is already live by then.
        live_passes = LIVE_RETRY_PASSES
        for attempt in range(1, live_passes + 1):
            failures.clear()
            check_live(args.live.rstrip("/"))
            if not failures or attempt == live_passes:
                break
            print(
                f"\n{len(failures)} FAILURES on live pass {attempt} of {live_passes}; "
                "the edge may still be serving the previous deployment, "
                f"retrying in {LIVE_RETRY_DELAY_SECONDS}s"
            )
            time.sleep(LIVE_RETRY_DELAY_SECONDS)
    else:
        check_local(args.allow_drafts)
    if failures:
        print(f"\n{len(failures)} FAILURES")
        return 1
    print("\nAll checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
