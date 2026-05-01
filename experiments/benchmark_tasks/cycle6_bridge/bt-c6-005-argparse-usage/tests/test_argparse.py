from lib.argparse import render_help


def test_help_starts_with_usage():
    assert render_help("tool", "desc").startswith("usage: tool [options]")
