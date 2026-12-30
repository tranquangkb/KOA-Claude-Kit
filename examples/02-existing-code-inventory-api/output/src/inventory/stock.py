"""Stock levels and reorder rules."""

from dataclasses import dataclass


class OutOfStock(Exception):
    """Raised when an order would take stock below zero."""


@dataclass
class Item:
    sku: str
    on_hand: int
    reorder_level: int


def take(item: Item, qty: int) -> bool:
    """Remove qty from stock. Returns True when the item now needs a reorder."""
    if qty > item.on_hand:
        raise OutOfStock(item.sku)
    item.on_hand -= qty
    return item.on_hand < item.reorder_level
