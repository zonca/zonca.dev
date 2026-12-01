"""Tests for the live re-check loop in scripts/validate_urls.py.

Run with: python3 -m pytest tests/test_validate_urls.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import validate_urls  # noqa: E402


def _run_live(monkeypatch, check_live):
    monkeypatch.setattr(validate_urls, "check_live", check_live)
    monkeypatch.setattr(sys, "argv", ["validate_urls.py", "--live", "https://example.com"])
    return validate_urls.main()


def test_live_retries_transient_failures(monkeypatch):
    """A 404 on the first pass that clears on a later pass exits 0."""
    sleeps = []
    monkeypatch.setattr(validate_urls.time, "sleep", lambda s: sleeps.append(s))
    passes = []

    def check_live(base):
        passes.append(base)
        if len(passes) < 3:
            validate_urls.fail("transient 404")

    assert _run_live(monkeypatch, check_live) == 0
    assert passes == ["https://example.com"] * 3
    assert sleeps == [60, 60]
    assert validate_urls.failures == []


def test_live_still_fails_when_errors_persist(monkeypatch):
    """A failure that survives every pass fails the run after 3 passes."""
    sleeps = []
    monkeypatch.setattr(validate_urls.time, "sleep", lambda s: sleeps.append(s))
    passes = []

    def check_live(base):
        passes.append(base)
        validate_urls.fail("still 404")

    assert _run_live(monkeypatch, check_live) == 1
    assert len(passes) == 3
    assert sleeps == [60, 60]
    assert validate_urls.failures == ["still 404"]


def test_live_single_pass_when_clean(monkeypatch):
    """A clean first pass does not sleep or re-check."""
    sleeps = []
    monkeypatch.setattr(validate_urls.time, "sleep", lambda s: sleeps.append(s))
    passes = []

    def check_live(base):
        passes.append(base)

    assert _run_live(monkeypatch, check_live) == 0
    assert len(passes) == 1
    assert sleeps == []
