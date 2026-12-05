#!/usr/bin/env python3
"""Build the machine-readable baseline URL manifest for a spot-checked production site.

Canonical URL conventions (verified against production, www.zonca.dev):
  - Posts (Markdown/QMD/notebook): /posts/<source-basename>.html
    The manifest tracks the frozen .html URL form (still served via a
    redirect); the public sitemap and <link rel="canonical"> tags use the
    extensionless final URLs.
  - Pages: index.qmd -> /index.html, about.qmd -> /about.html,
    ai/*.qmd -> /ai/<stem>.html, AGENTS.md -> /AGENTS.html,
    GEMINI.md -> /GEMINI.html, skill/SKILL.md -> /skill/SKILL.html
  - Alias URLs (from front matter) are known redirect sources; their target is
    the canonical URL of the source file that declares them.

Outputs:
  tests/baseline/manifest.json   manifest rows for every public page
  tests/baseline/aliases.json    alias source -> canonical target
  tests/baseline/summary.txt     human-readable summary

Draft posts (draft: true) are flagged and excluded from the canonical set:
production currently serves them as an empty HTML shell and omits them from
the sitemap.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
from datetime import datetime, timezone

import yaml

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTS = os.path.join(ROOT, "posts")
OUT_DIR = os.path.join(ROOT, "tests", "baseline")


def read_yaml(text: str) -> dict:
    m = re.match(r"^\s*---\s*\n(.*?)\n\s*---\s*\n?", text, re.S)
    if not m:
        return {}
    try:
        return yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError:
        return {"_yaml_error": True}


def notebook_front_matter(path: str) -> dict:
    """Read YAML front matter from the first raw cell of an .ipynb."""
    try:
        import json as _json

        nb = _json.load(open(path, encoding="utf-8"))
        for cell in nb.get("cells", []):
            if cell.get("cell_type") in ("raw", "markdown"):
                src = "".join(cell.get("source", []))
                if src.lstrip().startswith("---"):
                    fm = read_yaml(src)
                    if fm:
                        return fm
            break
    except Exception as exc:  # malformed JSON etc.
        return {"_parse_error": str(exc)}
    return {}


def collect_posts() -> list[dict]:
    rows = []
    patterns = ["*.md", "*.qmd", "*.ipynb"]
    files = []
    for pat in patterns:
        files.extend(sorted(glob.glob(os.path.join(POSTS, pat))))
    for path in files:
        base = os.path.basename(path)
        if base == "README.md":
            continue
        stem = os.path.splitext(base)[0]
        ext = os.path.splitext(base)[1].lstrip(".")
        if ext == "ipynb":
            fm = notebook_front_matter(path)
        else:
            fm = read_yaml(open(path, encoding="utf-8", errors="replace").read())
        if fm.get("_yaml_error"):
            fm = {}
        title = fm.get("title") or stem
        date = fm.get("date") or ""
        if date:
            date = str(date)[:10]
        rows.append(
            {
                "source": f"posts/{base}",
                "source_type": ext,
                "canonical": f"/posts/{stem}.html",
                "title": title,
                "date": date,
                "categories": fm.get("categories") or [],
                "aliases": list(fm.get("aliases") or []),
                **({"slug": str(fm["slug"])} if fm.get("slug") else {}),
                "draft": bool(fm.get("draft")),
                **({"front_matter_error": True} if fm.get("_yaml_error") else {}),
                **({"parse_error": True} if fm.get("_parse_error") else {}),
            }
        )
    return rows


def collect_pages() -> list[dict]:
    """Public pages that are not posts, with the URL each one publishes.

    The pages are rendered by Astro routes under src/pages/, so there is no
    front matter left to read: the URL table lives here, and so do the aliases
    that used to be declared in the Quarto sources (the one entry below sends
    the unpublished CMB talk post to the home page).
    """
    pages = [
        ("src/pages/index.astro", "/index.html"),
        ("src/pages/about.astro", "/about.html"),
        ("AGENTS.md", "/AGENTS.html"),
        ("skill/SKILL.md", "/skill/SKILL.html"),
        ("src/pages/ai/index/index.astro", "/ai/index.html"),
    ]
    for astro in sorted(glob.glob(os.path.join(ROOT, "src", "pages", "ai", "*.astro"))):
        stem = os.path.splitext(os.path.basename(astro))[0]
        pages.append((f"src/pages/ai/{stem}.astro", f"/ai/{stem}.html"))

    aliases_by_url = {
        "/index.html": ["/posts/2026-11-08-cmb-talk-house-of-italy"],
    }

    rows = []
    for source, canonical in pages:
        text = open(os.path.join(ROOT, source), encoding="utf-8", errors="replace").read()
        # A literal `title="..."` on the Astro page's <Base> is the page title;
        # every page falls back to its URL when the title is dynamic.
        m = re.search(r'<Base[^>]*\btitle="([^"]+)"', text) or re.search(r'^title:\s*"?([^"\n]+)"?', text, re.M)
        rows.append(
            {
                "source": source,
                "source_type": os.path.splitext(source)[1].lstrip("."),
                "canonical": canonical,
                "title": (m.group(1) if m else canonical),
                "date": "",
                "categories": [],
                "aliases": aliases_by_url.get(canonical, []),
                "draft": False,
            }
        )
    return rows


def build_rows() -> list[dict]:
    """Every manifest row, posts and pages, in the order they are written out."""
    return collect_posts() + collect_pages()


def build_aliases(rows: list[dict]) -> dict[str, str]:
    """Alias source -> canonical target, collected from the front matter."""
    aliases: dict[str, str] = {}
    for r in rows:
        for a in r["aliases"]:
            a = str(a).strip()
            if a and not a.startswith("/"):
                a = "/" + a
            norm = a.rstrip("/")
            if not norm:
                continue
            if norm in aliases and aliases[norm] != r["canonical"]:
                print(f"WARNING: conflicting alias {norm} -> {aliases[norm]} vs {r['canonical']}", file=sys.stderr)
            aliases[norm] = r["canonical"]
    for norm, canonical in legacy_slug_aliases(rows, set(aliases)).items():
        aliases.setdefault(norm, canonical)
    return aliases


SAFE_SLUG = re.compile(r"^[A-Za-z0-9._-]+$")


def legacy_slug_aliases(rows: list[dict], declared: set[str]) -> dict[str, str]:
    """Old Fastpages/Jekyll URLs, /YYYY/MM/<slug>, derived from `slug:` + `date:`.

    The pre-Quarto site published every post with a `slug:` at that path, and
    external sites and Google still request them. When two posts claim the same
    path, the one whose file name carries the same year and month wins; if that
    does not settle it, the path is skipped with a warning. Paths already
    declared as explicit `aliases:` are left to the front matter.
    """
    claims: dict[str, list[dict]] = {}
    for r in rows:
        slug, date = r.get("slug"), r.get("date") or ""
        if r.get("draft") or not slug or not re.match(r"^\d{4}-\d{2}", date) or not SAFE_SLUG.match(slug):
            continue
        path = f"/{date[:4]}/{date[5:7]}/{slug}"
        claims.setdefault(path, []).append(r)
    derived: dict[str, str] = {}
    canonicals = {r["canonical"] for r in rows}
    for path, claimants in sorted(claims.items()):
        if path in canonicals or path in declared:
            continue
        if len(claimants) > 1:
            ym = path[1:8].replace("/", "-")
            claimants = [c for c in claimants if os.path.basename(c["source"]).startswith(ym)]
            if len(claimants) != 1:
                print(f"WARNING: legacy slug path {path} is ambiguous, skipped", file=sys.stderr)
                continue
        derived[path] = claimants[0]["canonical"]
    return derived


def main() -> int:
    posts = collect_posts()
    pages = collect_pages()
    all_rows = posts + pages

    canonical_urls = [r["canonical"] for r in all_rows]
    duplicates = sorted({u for u in canonical_urls if canonical_urls.count(u) > 1})

    aliases = build_aliases(all_rows)

    draft_rows = [r for r in all_rows if r["draft"]]
    public_rows = [r for r in all_rows if not r["draft"]]

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(all_rows, fh, indent=2, ensure_ascii=False)
    with open(os.path.join(OUT_DIR, "aliases.json"), "w", encoding="utf-8") as fh:
        json.dump(aliases, fh, indent=2, ensure_ascii=False, sort_keys=True)

    summary = [
        f"Post sources: {len(posts)}  Pages: {len(pages)}",
        f"Public canonical URLs: {len(public_rows)}  Draft (excluded): {len(draft_rows)}",
        f"Aliases: {len(aliases)}",
        f"Duplicate canonical URLs: {len(duplicates)}",
    ]
    for d in duplicates:
        summary.append(f"  DUPLICATE: {d}")
    missing_meta = [r for r in posts if not r["date"]]
    if missing_meta:
        summary.append(f"Posts without a date: {len(missing_meta)}")
        for r in missing_meta:
            summary.append(f"  {r['source']}")
    for r in posts:
        if r.get("front_matter_error") or r.get("parse_error"):
            summary.append(f"PARSE ISSUE: {r['source']}")
    with open(os.path.join(OUT_DIR, "summary.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(summary) + "\n")
    print(f"Generated: {datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')}")
    print("\n".join(summary))
    return 1 if duplicates or missing_meta else 0


if __name__ == "__main__":
    sys.exit(main())
