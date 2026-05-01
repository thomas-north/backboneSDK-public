from lib.pathlib import relpath


def test_relative_to_one_row_like_case():
    assert relpath("pkg/module.py", "pkg") == "module.py"
