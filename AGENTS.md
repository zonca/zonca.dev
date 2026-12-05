# Agent notes

Guidelines for AI coding agents (opencode, Claude Code, Gemini CLI, Copilot,
etc.) working in this repository. The old separate GEMINI.md guidance has been merged
here; there is no GEMINI.md anymore.

## Pre-commit checklist

Before committing any blog post, **always** run these checks:

1. **Validate front matter**: Ensure `title`, `date`, `categories`, and `layout` are present and correct.
2. **Check all links**: run `python3 scripts/check_links.py` (lychee; see "Link checking"
   in `README.md`). It fails on every external link that is broken and not already in
   `tests/baseline/links.json`, so a new or edited post must come out clean: fix the
   link, do not add it to the baseline.
3. **Verify code blocks**: Ensure all fenced code blocks have a language tag and that commands are syntactically valid.
4. **Check for secrets and email addresses**: Scan the post for API keys, tokens, passwords and email addresses (never publish an email address). Never commit secrets to version control.
5. **Accessibility**: `npm run build && npx lhci autorun` runs the Lighthouse audit over
   the representative pages. CI runs the same check on every PR, so a new page type,
   a navigation change or a footer change has to pass it.

## Commit and push workflow

- **Commit and push** every change to `main` after completing the checks; pushing to `main`
  automatically builds, deploys and live-verifies the site (GitHub Actions). `main` is the
  production branch.
- **Commit message format**: Use a concise, descriptive message that explains what changed and why.
- **Never force-push** to `main`.
- `main` is protected by two repository rulesets: `Tests` (requires the `build` and `preview`
  status checks) and `Branch protection` (no deletions, no force pushes). The repository deploy
  key `baseline manifest bot (workflow push to main)` is a bypass actor of `Tests` only, which
  is what lets the `commit-baseline` workflow job push the regenerated `tests/baseline/`
  fixture to `main`; the key still cannot delete or rewrite `main`.
- External link checking is a **separate** workflow, `.github/workflows/links.yml` (see
  "Link checking" in `README.md`), and `links` is one of the required status checks of the
  `Tests` ruleset (with `build` and `preview`). It runs on **every** pull request, so the
  required check always reports, and a PR that adds a dead link cannot be merged. Links
  that were already dead are in `tests/baseline/links.json`, so they never block anything.
- Accessibility is a second **separate** workflow, `.github/workflows/a11y.yml` (see
  "Accessibility" in `README.md`), driven by `lighthouserc.json`. It audits nine
  representative pages against the static build and fails below a score of 1.
- For significant, experimental or multi-step work: push a topic branch and open a PR
  (PRs get a version preview + URL comment, and never touch production).

## Visual and navigation changes

- For any navigation, layout, or CSS change, inspect the rendered page at desktop and mobile widths
  before publishing, then inspect the live page again after publishing. Build success and HTTP checks
  do not replace visual verification. Use the PR preview URL for review.
- Navigation markup must be semantic and structurally match its CSS. Links intended as flex or grid
  items must be direct children of the navigation container, not hidden inside an automatically
  generated paragraph wrapper.
- Verify the global header, page-level navigation, overflow, wrapping, active states, and mobile menu
  behavior on every page type affected by the change.
- If the connected visual browser is unavailable, do not report visual verification as complete. Make
  the source-level fix, publish a preview, and ask Andrea to confirm the rendering before closing the
  visual issue.

## URL integrity

All existing URLs are frozen and verified in CI:

- Post URLs are `/posts/<source-basename>`. They are derived from the source basename,
  **never** from a legacy `slug:` field. The old `/posts/<source-basename>.html` form is kept
  alive as a **permanent 301** to the extensionless URL, because the pre-Astro site published
  those URLs and Google had them indexed.
- Never rename, move or delete a post file. If a slug must change, add the old path as an
  `aliases:` entry in the new front matter — `public/_redirects` is generated from the
  baseline manifest (`tests/baseline/aliases.json`), and `scripts/baseline_manifest.py`
  regenerates it from source front matter.
- `draft: true` posts stay off production but appear in PR previews.
- `scripts/baseline_manifest.py` also derives the old Fastpages URL `/YYYY/MM/<slug>` from each
  post's `slug:` and `date:` (explicit `aliases:` win), and `scripts/prepare_pages.py` writes every
  alias in three spellings (bare, trailing slash, `.html`) plus `/posts/<name>.ipynb` for notebook
  posts, because Cloudflare `_redirects` matches paths exactly. Every redirect target is the final
  extensionless URL, so a redirect is always one hop.
- `scripts/prepare_pages.py` runs **before** the build and can only emit rules for the pages it
  knows from the baseline manifest (posts and root pages). The Astro generated routes
  (`/categories/<category>`, `/page/<n>`, `/search`) are therefore covered by a second pass,
  `scripts/generate_redirects.py`, which runs **after** `astro build`, walks `dist/` and appends
  `<url>.html -> <url> 301` for every built route that has no rule yet. It derives the route list
  from the real build output instead of re-implementing the sitemap logic in Python, so new route
  types are covered automatically. Without it those `.html` URLs answered **307** (Cloudflare
  `html_handling` treats a subdirectory route as a temporary move), which left them in Google's
  index as duplicates. That was the Search Console duplicate cluster fixed on 2026-11-17.
- Trailing slash forms (`/about/`, `/posts/<slug>/`) are **not** redirected by a rule: Cloudflare
  answers them with its own 307 and the URL Inspection API shows Google has never indexed one
  (`/about/`, `/posts/<slug>/`, `/categories/<c>/` all report "URL is unknown to Google"), so
  rules for them would spend half of the `_redirects` budget for nothing.
- `_redirects` budget: Cloudflare allows 2000 static rules. `generate_redirects.py` fails the
  build above 1900 and tells you to move the legacy aliases to Cloudflare Bulk Redirects instead
  of silently shipping a truncated file. Current size is printed on every build.
- CI regenerates and commits the `tests/baseline/` fixture automatically after
  every merge to `main` (the `commit-baseline` job of
  `.github/workflows/astro-deploy.yml`, commit
  `auto: regenerate baseline manifest [skip ci]`); you do not need to do it
  manually for content changes. The push authenticates with the
  `BASELINE_DEPLOY_KEY` secret (a repository deploy key with write access) and
  is a hard failure, there is no silent fallback: if that job is red, the
  fixture was not updated, so regenerate it locally with
  `python3 scripts/baseline_manifest.py` and commit it with your change.
- CI also checks that no published URL disappeared:
  `scripts/check_url_history.py` compares the baseline manifest at the base
  revision with the one regenerated from the sources, and fails if a URL that
  was reachable before is no longer a page and no longer an alias. Run it
  locally on a topic branch with `python3 scripts/check_url_history.py`. If it
  fires, add the old path as an `aliases:` entry of the post that replaces it
  (or restore the deleted file), then push again.

## Site build (Astro + Cloudflare)

- The site is Astro static output served by Cloudflare Workers Static Assets
  (`wrangler.jsonc`, custom domain `www.zonca.dev`, apex 301 → `www`).
- Build pipeline (`npm run build`): `scripts/prepare_notebooks.py` (converts `.ipynb`
  without executing; front matter read from first raw/markdown cell) →
  `scripts/prepare_pages.py` (copies QMD posts, root pages, assets, generates
  `public/_redirects`, `robots.txt`, `llms.txt`/`.well-known`) → `astro build` →
  `scripts/generate_redirects.py` (appends the `.html` 301 rules for the built routes).
  CI runs `npm run build`, so local and production builds cannot drift.
- Validation: `python3 scripts/validate_urls.py` (dist) and `--live https://www.zonca.dev`
  (production; run by CI after every deploy, over every canonical URL and every alias).
- Notebooks: never execute them during builds; stored outputs (text/markdown/HTML/PNG/SVG)
  render as static content. Fix broken notebook output by editing the stored output.
- The previous Quarto site is preserved in the `quarto-with-2026-10-01` release for rollback.

## Search engine hygiene (Search Console)

One source of truth per detail, so Search Console stops reporting duplicates:

- **Canonical URL of every page is the extensionless one** (`/posts/x`, `/about`,
  `/categories/python`, `/page/3`), except `/ai/`, which is a directory route and stays with
  the trailing slash. `<link rel="canonical">`, the sitemap, the internal links and the
  `.html` rules must agree; `validate_urls.py` enforces the first two on every build.
- **Sitemap** (`src/pages/sitemap.xml.ts`): every entry carries `<lastmod>` where an honest
  date exists. Posts use their `date:`, list pages use the date of the newest post they show
  (so publishing a post refreshes exactly the pages that changed), and static pages carry
  none, because an invented build date teaches Google to ignore the field. `/search` is
  deliberately absent.
- **`/search` is `noindex, follow`** (the `noindex` prop of `Base.astro`). It is a client side
  UI with no content of its own, so it must stay out of both the index and the sitemap. Do not
  also disallow it in `robots.txt`: a disallowed URL cannot be recrawled, so Google would never
  see the `noindex`.
- **Structured data**: `Base.astro` emits `WebSite` + `Person` JSON-LD on every page (with a
  `SearchAction` pointing at `/search?q=`). There is no `BlogPosting`, on purpose: Google's
  Article rich result additionally requires a per post `image`, which posts do not have, so it
  would create an enhancement report without producing any enriched result. Add `BlogPosting`
  only together with a real per post image field.
- Verification: `python3 scripts/validate_urls.py --live https://www.zonca.dev` fails if a
  `.html` variant answers anything but `301`, if the sitemap has no `<lastmod>`, or if the
  sitemap still lists `/search`.
- The audit that produced these rules (numbers per coverage state, the URL Inspection
  workflow, the Search Console project number) is kept in Andrea's private notes, not in
  this repository. The invariants it produced are re-checked on every deploy by
  `validate_urls.py --live`, so a regression here fails the pipeline rather than waiting
  for the next audit.

## Creating a new blog post

Blog posts live in the `posts/` directory as Markdown files.

### File naming

```
posts/YYYY-MM-DD-slug.md
```

The slug should be lowercase, hyphenated, and descriptive (e.g., `2026-04-22-deploy-jupyterhub-openstack-magnum-tofu.md`).

### YAML front matter (header)

Every post starts with a YAML front matter block. Required and common fields:

```yaml
---
title: "Your concise post title"
date: YYYY-MM-DD
categories: [category1, category2]
layout: post
---
```

- **title**: Always use quotes. Use sentence case, never title case. Capitalize
  only the first word and proper nouns or acronyms such as ChromeOS and AI.
  Prefer literal, concrete wording that says what the post helps the reader do.
  Avoid vague metaphors such as "giving an agent my browser."
- **date**: Must match the date in the filename.
- **categories**: Use **existing categories only** — do not invent new ones. Common categories: `python`, `kubernetes`, `jupyterhub`, `jetstream`, `linux`, `hpc`, `github`, `git`, `openscience`, `dask`, `singularity`, `nersc`, `sdsc`, `ai`, `llm`, `automation`, `tools`, `documentation`, `events`, `education`, `nbgrader`, `healpy`, `pysm`, `cosmology`, `cloudcomputing`, `openstack`, `jetstream2`, `italian`.
- **description** (optional): One-sentence summary used for SEO, social previews and the post-list summary.
- **layout**: Set to `post` for blog posts.
- **slug** (optional): Only used by the legacy site; new sites derive URLs from the filename. Use `aliases` instead for old URLs.
- **aliases** (optional): Old URLs that should redirect to this post (used to generate `_redirects`).
- **draft**: `true` hides the post from production while keeping it in PR previews.

### Body content and style

- Write in Markdown. The site is built with **Astro** (`litera`-inspired clean theme).
- Use `##` for section headings (the title is rendered separately from the banner block).
- Keep an introductory paragraph right after the front matter that summarizes what the post is about.
- Use bullet points and numbered lists for step-by-step instructions.
- Link to relevant resources (GitHub repos, documentation, gists) inline.
- **Wrap prose under 100 characters per line.** It keeps the Markdown readable in a
  terminal and in review diffs, and it is how the existing posts read. Do not reflow
  paragraphs you are not changing: that turns a one line edit into a whole block diff.
- **Link to another post as `./YYYY-MM-DD-slug.md`**, the relative path to the post source.
  `src/plugins/internal-links.mjs` rewrites it to the canonical extensionless
  `/posts/<slug>` at build time and keeps any `#anchor` and query string. It also accepts
  `foo.md`, `/posts/foo.md`, `/posts/foo.html` and `/posts/foo/`, but the relative source
  form is the convention: never type the final public URL by hand.
- For images, use paths relative to the post's directory (e.g., `img/screenshot.png`). Avoid absolute paths like `/img/...`.
- Use `---` horizontal rules to separate major sections.

### Notebook posts

Notebook posts are `posts/*.ipynb`, converted to Markdown at build time by
`scripts/prepare_notebooks.py` and never executed.

- **Every notebook needs `##` section headings.** Astro turns each heading into
  `<h2 id="...">`, which is the only way to link straight at one part of a long
  notebook. `prepare_notebooks.py` fails the build when a notebook has no `##`
  heading in any of its markdown cells.
- The anchor is the slug of the heading text: lowercase, punctuation dropped,
  spaces turned into hyphens. `## Aperture photometry` gives
  `/posts/2024-05-02-pysm-point-source-pixell#aperture-photometry`.
- Reserve `#` for the notebook's own title, use `##` for sections and `###` for
  subsections. Never mark a section with bold text (`**Setup:**`), it produces no
  anchor at all.
- Notebook posts with two or more sections get a "Contents" index above the body,
  generated from Astro's own heading slugs. Do not hand-write a table of contents
  in a markdown cell, and do not add a plugin for it: `render()` in
  `src/pages/posts/[slug].astro` already returns the same `headings` the page uses.
- Keep section names short and stable: rewording a heading changes its anchor and
  breaks any link already shared to it.
- Do not repeat a heading text inside one notebook. Astro appends `-1` to the
  duplicate, and that suffix shifts whenever a heading is inserted before it.

### Never publish an email address

Never write Andrea's email address (or any email address) in a post. For contact, link his SDSC page:
`https://www.sdsc.edu/research/researcher_spotlight/zonca_andrea.html`. Check for `@` in the post before
committing.

### Scripts and code

- **Multi-line scripts**: Upload to a [GitHub Gist](https://gist.github.com/) and embed it in the post:
  ```html
  <script src="https://gist.github.com/zonca/GIST_ID.js"></script>
  ```
  Also provide a plain-text link to the gist for accessibility.
- **One-liners**: Can stay inline in the post body, for example:
  ```bash
  curl -o ~/.up.sh https://raw.githubusercontent.com/zonca/up/main/up.sh
  ```
- **Code blocks**: Use fenced code blocks with language tags (```` ```bash ````, ```` ```python ````).
- Math (`$...$`, `$$...$$`) is supported and rendered with KaTeX.

### Categories reference

Only use categories that already exist in the blog. To check existing categories, search the `categories:` field across files in `posts/`. Never create new categories unless explicitly instructed.

### Publishing workflow

1. Create the new post file in `posts/` and commit to `main` (or a PR branch).
2. Push to `main` → GitHub Actions builds, deploys to Cloudflare and live-verifies every URL.
3. Push a PR branch → CI builds and comments a version preview URL; `draft: true` posts are visible in the preview.

## Buffer Social Media

### Setup
- Buffer skill located at: `/home/zonca/.agents/skills/buffer/SKILL.md`
- Uses GraphQL API at `https://api.buffer.com`
- Environment variable `BUFFER_KEY` must be set

### Channel IDs (organization: 655270181efd918df3d33eff)
| Platform | Channel ID |
|----------|------------|
| Twitter/X | `6552702d7a6cf4d23f916d5c` |
| LinkedIn | `67c6746b3b85969eafee1ee4` |
| Bluesky | `67c6738e3b85969eafe22a07` |

### Quick post creation
```bash
buffer_query() {
  curl -s -X POST "https://api.buffer.com" \
    -H "Authorization: Bearer $BUFFER_KEY" \
    -H "Content-Type: application/json" \
    -d "{\"query\": \"$1\"}"
}

buffer_query "mutation { createPost(input: { text: \"POST TEXT\", channelId: \"CHANNEL_ID\", schedulingType: automatic, mode: addToQueue }) { ... on PostActionSuccess { post { id text dueAt } } ... on MutationError { message } } }"
```

### Workflow for new blog posts
1. Read the post content
2. Draft 1 announcement post adapted for each platform (Twitter: short + hashtags, LinkedIn: professional with bullet points, Mastodon/Bluesky: similar to Twitter)
3. Show drafts to user for approval
4. Once approved, queue to all 3 channels using Buffer API
