from lib.pathlib import path_matches


def test_empty_path_does_not_match():
    assert path_matches("foo", "") is False
