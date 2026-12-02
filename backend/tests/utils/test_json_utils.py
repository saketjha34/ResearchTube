"""Unit tests for app.utils.json_utils."""

from app.utils.json_utils import parse_json_dict, parse_json_list


def test_parse_json_list_valid_and_invalid():
    assert parse_json_list('["a", 1, true]') == ["a", 1, True]
    assert parse_json_list(None) == []
    assert parse_json_list("") == []
    assert parse_json_list('{"key": "value"}') == []
    assert parse_json_list("not-json") == []


def test_parse_json_dict_valid_and_invalid():
    assert parse_json_dict('{"a": 1, "b": "two"}') == {"a": 1, "b": "two"}
    assert parse_json_dict(None) == {}
    assert parse_json_dict("") == {}
    assert parse_json_dict("[1, 2, 3]") == {}
    assert parse_json_dict("{bad json") == {}
