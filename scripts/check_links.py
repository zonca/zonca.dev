#!/usr/bin/env python3
"""Check external links in the published content with lychee.

This is the link checker behind `.github/workflows/links.yml`. It runs lychee
over the sources of every published page, compares the failures with the
baseline in `tests/baseline/links.json`, and fails only on failures that are
not already in that baseline. The baseline exists because the blog carries
two decades of posts whose links rotted long before this check was introduced:
listing them once keeps CI meaningful, and entries can be removed (or the whole
file regenerated with `--update`) as posts get cleaned up.

Internal links are deliberately out of scope: `scripts/validate_urls.py` and
`scripts/check_url_history.py` already own URL integrity, and lychee cannot
resolve the extensionless canonical URLs locally.

Usage:
    python3 scripts/check_links.py                 # check, exit 1 on new failures
    python3 scripts/check_links.py --update        # rewrite the baseline from this run
    python3 scripts/check_links.py --report out.json --verbose

Requires the `lychee` binary (or LYCHEE_BIN pointing at it).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE = os.path.join(ROOT, "tests", "baseline", "links.json")
DEFAULT_INPUTS = ["posts/*.md", "posts/*.qmd"]
REPORT_NAME = "lychee-report.json"
# A GitHub runner sees the occasional network blip (a connect failure or a
# timeout on a site that answers in a second from elsewhere), so a URL that
# fails is checked once more before it is reported as broken.
CONFIRM_WAIT = 5


def lychee_binary(explicit: str | None = None) -> str:
    for candidate in (explicit, os.environ.get("LYCHEE_BIN"), shutil.which("lychee")):
        if candidate and os.path.exists(candidate):
            return candidate
    sys.exit(
        "lychee not found: install it (https://github.com/lycheeverse/lychee) "
        "or set LYCHEE_BIN"
    )


def run_lychee(binary: str, inputs: list[str], report: str) -> dict:
    cmd = [
        binary,
        "--config", os.path.join(ROOT, "lychee.toml"),
        # Only external links: internal URL integrity has its own checks.
        "--scheme", "http", "--scheme", "https",
        # Resolve root-relative links (`/posts/<name>`) against the sources so
        # lychee does not treat them as unresolvable errors. The md/html
        # fallbacks map `/posts/<name>` to `posts/<name>.md`.
        "--root-dir", ROOT,
        "--fallback-extensions", "md,html",
        "--format", "json",
        "--output", report,
        "--no-progress",
    ]
    shown = list(cmd)
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        # lychee uses the token to query the GitHub API instead of scraping
        # github.com, which is rate limited; never echo it into a CI log.
        cmd += ["--github-token", token]
        shown += ["--github-token", "***"]
    cmd += inputs
    shown += inputs

    print("$ " + " ".join(shown))
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    # lychee exits 2 when it finds broken links; that is a normal outcome here
    # and the JSON report carries the details.
    if proc.returncode not in (0, 2):
        sys.stderr.write(proc.stdout + proc.stderr)
        sys.exit(f"lychee failed with exit code {proc.returncode}")
    if not os.path.exists(report):
        sys.stderr.write(proc.stdout + proc.stderr)
        sys.exit("lychee produced no JSON report")
    with open(report, encoding="utf-8") as fh:
        return json.load(fh)


def confirm_failures(binary: str, failures: dict[str, dict], skip: set[str] = frozenset()) -> dict[str, dict]:
    """Re-check the failing URLs once, keeping only the ones that fail again.

    URLs already in the baseline are skipped: they are expected to fail, and
    re-checking them on every run would only cost time.
    """
    pending = {url: record for url, record in failures.items() if url not in skip}
    if not pending:
        return failures
    time.sleep(CONFIRM_WAIT)
    urls = sorted(pending)
    print(f"re-checking {len(urls)} failed URL(s) after {CONFIRM_WAIT}s")
    handle, scratch = tempfile.mkstemp(prefix="lychee-recheck-", suffix=".txt")
    with os.fdopen(handle, "w", encoding="utf-8") as fh:
        fh.write("\n".join(urls) + "\n")
    handle, report = tempfile.mkstemp(prefix="lychee-recheck-", suffix=".json")
    os.close(handle)
    try:
        again = collect_failures(run_lychee(binary, [scratch], report))
    finally:
        os.unlink(scratch)
        os.unlink(report)
    for url in sorted(set(pending) - set(again)):
        print(f"  flaky, passed on the second attempt: {url}")
    return {url: record for url, record in failures.items() if url not in pending or url in again}


def collect_failures(report: dict) -> dict[str, dict]:
    """Map every failing URL to its status code and where it is linked from."""
    failures: dict[str, dict] = {}
    for section in ("error_map", "timeout_map"):
        for source, entries in report.get(section, {}).items():
            for entry in entries:
                url = entry["url"]
                status = entry.get("status", {})
                record = failures.setdefault(
                    url,
                    {"status": status.get("code"), "detail": status.get("text"), "sources": []},
                )
                span = entry.get("span") or {}
                where = source
                if span.get("line"):
                    where += f":{span['line']}"
                if where not in record["sources"]:
                    record["sources"].append(where)
    return failures


def label(record: dict) -> str:
    """Short human-readable status for a failure record."""
    if record.get("status"):
        return str(record["status"])
    return record.get("detail") or "error"


def load_baseline(path: str = BASELINE) -> dict[str, dict]:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return {entry["url"]: entry for entry in data.get("known_broken", [])}


def write_baseline(failures: dict[str, dict], current: dict[str, dict], path: str = BASELINE) -> None:
    """Rewrite the baseline, keeping any notes already attached to a URL."""
    payload = {
        "_comment": (
            "Known-broken external links, checked by scripts/check_links.py. "
            "CI fails on any broken link that is not listed here. Regenerate "
            "with `python3 scripts/check_links.py --update`; this file should "
            "shrink as old posts are fixed."
        ),
        "updated": date.today().isoformat(),
        "known_broken": [
            {
                "url": url,
                **({"status": failures[url]["status"]} if failures[url].get("status") else {}),
                **({"note": current[url]["note"]} if current.get(url, {}).get("note") else {}),
            }
            for url in sorted(failures)
        ],
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update", action="store_true", help="rewrite the baseline from this run")
    parser.add_argument("--input", nargs="+", metavar="GLOB", default=DEFAULT_INPUTS,
                        help="files or globs to check (default: %(default)s)")
    parser.add_argument("--report", default=os.path.join(ROOT, REPORT_NAME),
                        help="where to write the lychee JSON report (default: %(default)s)")
    parser.add_argument("--lychee", help="path to the lychee binary")
    parser.add_argument("--verbose", action="store_true", help="print every failure")
    parser.add_argument("--from-report", metavar="PATH",
                        help="reuse an existing lychee JSON report instead of running lychee "
                             "(e.g. the CI artifact, whose verdict is the authoritative one)")
    args = parser.parse_args(argv)

    baseline = load_baseline()
    if args.from_report:
        # Trust an existing report, for example the artifact of a CI run: its
        # verdict is authoritative and there is no second pass.
        with open(args.from_report, encoding="utf-8") as fh:
            report = json.load(fh)
        failures = collect_failures(report)
    else:
        binary = lychee_binary(args.lychee)
        report = run_lychee(binary, args.input, args.report)
        failures = confirm_failures(binary, collect_failures(report), skip=set(baseline))

    known = {url: rec for url, rec in failures.items() if url in baseline}
    new = {url: rec for url, rec in failures.items() if url not in baseline}
    fixed = sorted(set(baseline) - set(failures))

    print(
        f"{report.get('total', 0)} links checked "
        f"({report.get('successful', 0)} ok, {report.get('excludes', 0)} excluded): "
        f"{len(failures)} broken, {len(known)} of them already known"
    )

    if args.update:
        write_baseline(failures, baseline)
        print(f"baseline rewritten: {len(failures)} known-broken URLs -> {BASELINE}")
        if fixed:
            print(f"{len(fixed)} previously known URL(s) now resolve, dropped from the baseline")
        return 0

    if args.verbose:
        for url in sorted(known):
            print(f"  known  {label(known[url])}: {url}")

    if fixed:
        print(
            f"{len(fixed)} URL(s) in the baseline resolve now; run "
            "`python3 scripts/check_links.py --update` to drop them:",
            file=sys.stderr,
        )
        for url in fixed:
            print(f"  fixed  {url}", file=sys.stderr)

    if new:
        print(f"\n{len(new)} broken link(s) that are not in {os.path.relpath(BASELINE, ROOT)}:",
              file=sys.stderr)
        for url in sorted(new):
            record = new[url]
            print(f"  {label(record)}: {url}", file=sys.stderr)
            for where in record["sources"]:
                print(f"      from {where}", file=sys.stderr)
        print(
            "\nFix the links, or add them to the baseline with "
            "`python3 scripts/check_links.py --update` if they cannot be fixed.",
            file=sys.stderr,
        )
        return 1

    print("no new broken external links")
    return 0


if __name__ == "__main__":
    sys.exit(main())
