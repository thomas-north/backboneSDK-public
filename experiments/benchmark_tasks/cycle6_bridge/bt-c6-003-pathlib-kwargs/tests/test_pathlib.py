from lib.pathlib import make_path


def test_kwargs_suffix_kept():
    assert make_path("usr", "bin", suffix=".py") == "usr/bin.py"
