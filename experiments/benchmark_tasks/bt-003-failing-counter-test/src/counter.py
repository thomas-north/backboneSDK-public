"""Simple counter with reset."""


class Counter:
    def __init__(self, start: int = 0) -> None:
        self._value = start

    def increment(self) -> None:
        self._value += 1

    def decrement(self) -> None:
        self._value -= 1

    def reset(self) -> None:
        self._value = 0

    @property
    def value(self) -> int:
        return self._value
