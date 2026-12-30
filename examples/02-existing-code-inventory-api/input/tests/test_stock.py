import pytest

from inventory.stock import Item, OutOfStock, take


def test_take_and_reorder():
    item = Item("A1", on_hand=5, reorder_level=3)
    assert take(item, 3) is True
    assert item.on_hand == 2


def test_never_below_zero():
    with pytest.raises(OutOfStock):
        take(Item("A1", on_hand=1, reorder_level=0), 2)
