"""Tests for the baseline logic in scripts/check_links.py.

Run with: python3 -m pytest tests/test_check_links.py
The lychee run itself is not exercised here: these tests cover the report
parsing and the baseline round trip, which is where the mistakes would live.
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import check_links  # noqa: E402

REPORT = {
    "total": 3,
    "successful": 1,
    "excludes": 0,
    "error_map": {
        "posts/a.md": [
            {
                "url": "https://example.com/gone",
                "status": {"code": 404, "text": "Rejected status code: 404 Not Found"},
                "span": {"line": 4, "column": 1},
            },
            {
                "url": "https://example.com/gone",
                "status": {"code": 404, "text": "Rejected status code: 404 Not Found"},
                "span": {"line": 9, "column": 1},
            },
        ]
    },
    "timeout_map": {
        "about.qmd": [
            {"url": "https://example.com/slow", "status": {"text": "Timeout"}, "span": {"line": 2}}
        ]
    },
}


def test_collect_failures_merges_errors_and_timeouts():
    failures = check_links.collect_failures(REPORT)
    assert set(failures) == {"https://example.com/gone", "https://example.com/slow"}
    assert failures["https://example.com/gone"]["status"] == 404
    assert failures["https://example.com/gone"]["sources"] == ["posts/a.md:4", "posts/a.md:9"]
    assert check_links.label(failures["https://example.com/slow"]) == "Timeout"


def test_write_baseline_keeps_notes_and_round_trips(tmp_path):
    path = str(tmp_path / "links.json")
    current = {"https://example.com/gone": {"url": "https://example.com/gone", "note": "bot wall"}}
    check_links.write_baseline(check_links.collect_failures(REPORT), current, path)

    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    assert [entry["url"] for entry in data["known_broken"]] == [
        "https://example.com/gone",
        "https://example.com/slow",
    ]
    assert data["known_broken"][0]["note"] == "bot wall"

    baseline = check_links.load_baseline(path)
    assert baseline["https://example.com/gone"]["status"] == 404
    # A timeout has no HTTP status; the entry must not claim one.
    assert "status" not in baseline["https://example.com/slow"]


def test_confirm_failures_drops_a_single_blip(monkeypatch):
    """A URL that answers on the second attempt is not reported as broken."""
    monkeypatch.setattr(check_links, "CONFIRM_WAIT", 0)
    second_pass = {
        "error_map": {
            "recheck.txt": [
                {"url": "https://example.com/gone", "status": {"code": 404}, "span": {"line": 1}}
            ]
        }
    }
    monkeypatch.setattr(check_links, "run_lychee", lambda binary, inputs, report: second_pass)

    first_pass = {
        "https://example.com/blip": {"status": None, "detail": "Timeout", "sources": ["posts/a.md:1"]},
        "https://example.com/gone": {"status": 404, "detail": None, "sources": ["posts/a.md:2"]},
    }
    assert set(check_links.confirm_failures("lychee", first_pass)) == {"https://example.com/gone"}


def test_missing_baseline_is_empty(tmp_path):
    assert check_links.load_baseline(str(tmp_path / "nope.json")) == {}
