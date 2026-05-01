"""Formatter — renders inventory state as human-readable text. (No bugs here.)"""


def format_stock(stock: dict) -> str:
    if not stock:
        return "No items in stock."
    lines = [f"{name}: {qty}" for name, qty in sorted(stock.items())]
    return "\n".join(lines)


def format_summary(store) -> str:
    return format_stock(store.inventory.stock)
