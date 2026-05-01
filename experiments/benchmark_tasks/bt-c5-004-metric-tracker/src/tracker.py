"""Tracker — computes changes between metric readings."""


class Tracker:
    def delta(self, old_value: float, new_value: float) -> float:
        """Return the change from old to new (new - old).

        BUG: subtracts in the wrong direction, returning old - new.
        """
        return old_value - new_value
