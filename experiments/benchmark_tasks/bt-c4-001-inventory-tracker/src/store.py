"""Store — thin facade over Inventory."""

from src.inventory import Inventory


class Store:
    def __init__(self):
        self.inventory = Inventory()

    def restock(self, name: str, qty: int) -> None:
        """Add stock via the inventory layer."""
        self.inventory.add_item(name, qty)

    def sell(self, name: str, qty: int) -> None:
        """Remove stock via the inventory layer."""
        self.inventory.remove_item(name, qty)

    def get_stock(self, name: str) -> int:
        """Return current stock level; -1 for unknown items (BUG: should be 0)."""
        return self.inventory.stock.get(name, -1)
