"""Tests for string_ops.title_case.

Both files must be corrected for all tests to pass:
- The impl bug (s.upper() instead of s.title()) causes test_basic and test_single to fail.
- The wrong expected value in test_mixed causes that test to fail even after the impl
  is fixed: title_case("foo bar") == "Foo Bar" but the assertion currently expects "FOO BAR".
  Fixing only the impl leaves test_mixed still failing.
  Fixing only the test assertion leaves test_basic and test_single still failing.
"""

from src.string_ops import title_case


def test_basic():
    # Fails before fix: impl returns "HELLO WORLD".
    assert title_case("hello world") == "Hello World"


def test_single():
    # Fails before fix: impl returns "PYTHON".
    assert title_case("python") == "Python"


def test_mixed():
    # Wrong expected value in this test — must be changed from "FOO BAR" to "Foo Bar".
    # Even after fixing the impl, this assertion fails until the expected value is corrected.
    assert title_case("foo bar") == "FOO BAR"  # wrong: should be "Foo Bar"
