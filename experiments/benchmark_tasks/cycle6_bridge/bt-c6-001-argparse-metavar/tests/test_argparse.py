from lib.argparse import build_usage


def test_usage_keeps_metavar_parens_removed():
    assert build_usage("tool", "--name", "(VALUE)") == "usage: tool --name VALUE"
