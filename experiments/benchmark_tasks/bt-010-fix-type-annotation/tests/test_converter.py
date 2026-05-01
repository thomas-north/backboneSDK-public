from src.converter import celsius_to_fahrenheit, fahrenheit_to_celsius, km_to_miles


def test_boiling_point():
    assert celsius_to_fahrenheit(100) == 212.0


def test_freezing_point():
    assert fahrenheit_to_celsius(32) == 0.0


def test_km_to_miles():
    assert abs(km_to_miles(1.0) - 0.621371) < 1e-5
