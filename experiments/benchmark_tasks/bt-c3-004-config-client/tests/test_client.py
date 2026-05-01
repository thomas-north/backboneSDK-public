"""Tests for client.make_request.

Both src files must be corrected for all tests to pass:
- Fixing only config.py (timeout=30, retries=3): client still multiplies timeout by 1000,
  so test_timeout fails (30000 != 30). test_retries and test_url pass.
- Fixing only client.py (remove *1000): config still returns None, so
  None (no multiplication) != 30 → test_timeout still fails.
Both files must be fixed for test_timeout to pass.
"""

from src.client import make_request


def test_timeout():
    # Fails before fix: None * 1000 raises TypeError.
    # Fails after fixing config only: 30 * 1000 == 30000 != 30.
    # Fails after fixing client only: None != 30.
    result = make_request("http://example.com")
    assert result["timeout"] == 30


def test_retries():
    # Fails before fix: NotImplementedError from config.
    result = make_request("http://example.com")
    assert result["retries"] == 3


def test_url():
    # Fails before fix: TypeError before reaching return (None * 1000).
    result = make_request("http://example.com")
    assert result["url"] == "http://example.com"
