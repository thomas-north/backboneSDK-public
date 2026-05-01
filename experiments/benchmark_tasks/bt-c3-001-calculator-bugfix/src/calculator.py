"""Calculator built on math_ops primitives."""

from src.math_ops import add, multiply


def compound(a: int, b: int, c: int) -> int:
    """Return add(multiply(a, b), c).

    Example: compound(2, 3, 4) == 10  (2*3 + 4)
    """
    return a + b + c  # bug: should call multiply(a, b) then add(result, c)
