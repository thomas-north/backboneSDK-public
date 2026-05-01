"""Unit converter — has missing / incorrect type annotations."""
from __future__ import annotations


def celsius_to_fahrenheit(c):   # missing type annotation
    return c * 9 / 5 + 32


def fahrenheit_to_celsius(f: float) -> int:  # return type wrong: should be float
    return (f - 32) * 5 / 9


def km_to_miles(km: str) -> float:  # param type wrong: should be float
    return km * 0.621371
