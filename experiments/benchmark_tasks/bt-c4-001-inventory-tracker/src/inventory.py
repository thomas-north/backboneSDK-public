"""Inventory — tracks stock levels per item."""


class Inventory:
    def __init__(self):
        self.stock = {}

    def add_item(self, name: str, qty: int) -> None:
        """Add qty units of name to stock."""
        # BUG: subtracts instead of adds
        self.stock[name] = self.stock.get(name, 0) - qty

    def remove_item(self, name: str, qty: int) -> None:
        """Remove qty units of name from stock."""
        self.stock[name] = self.stock.get(name, 0) - qty

    def level(self, name: str) -> int:
        return self.stock.get(name, 0)
