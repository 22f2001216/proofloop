import pytest

from parse_duration import parse_duration


def test_seconds():
    assert parse_duration("90s") == 90


def test_minutes():
    assert parse_duration("2m") == 120


def test_hours():
    assert parse_duration("2h") == 7200


def test_days():
    assert parse_duration("1d") == 86400


def test_compound_hours_minutes():
    assert parse_duration("1h30m") == 5400


def test_compound_with_spaces():
    assert parse_duration("1h 30m 10s") == 5410


def test_zero_seconds():
    assert parse_duration("0s") == 0


def test_leading_trailing_whitespace():
    assert parse_duration(" 45s ") == 45


def test_empty_string_raises():
    with pytest.raises(ValueError) as exc_info:
        parse_duration("")
    assert exc_info.type is ValueError


def test_unknown_unit_raises():
    with pytest.raises(ValueError) as exc_info:
        parse_duration("10w")
    assert "invalid" in str(exc_info.value)


def test_missing_unit_raises():
    with pytest.raises(ValueError) as exc_info:
        parse_duration("42")
    assert "invalid" in str(exc_info.value)


def test_negative_value_raises():
    with pytest.raises(ValueError) as exc_info:
        parse_duration("-5s")
    assert "invalid" in str(exc_info.value)
