from src.processor import parse_json, slugify


def test_parse_json_object():
    result = parse_json('{"key": "value"}')
    assert result == {"key": "value"}


def test_slugify():
    assert slugify("Hello World") == "hello-world"


def test_slugify_extra_spaces():
    assert slugify("  foo   bar  ") == "foo-bar"
